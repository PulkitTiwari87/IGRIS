"""Lab only: load benchmark with IGRIS, each lab server and the load in separate processes.

Run with: python -m lab.bench [--profile FOLDER]. Local addresses and invented data only.
"""

import _thread
import argparse
import asyncio
import cProfile
import json
import os
import signal
import statistics
import subprocess
import sys
import tempfile
import threading
import time
from datetime import datetime, timedelta
from pathlib import Path

import httpx2
from mcp.client import Client
from mcp.client.streamable_http import streamable_http_client

from igris import store
from igris.__main__ import serve, server
from igris.settings import Settings
from igris.tokens import issue_token
from igris.tools import decide_tool, definition_hash
from lab import attacks
from lab.mcp_server import LabMcpServer
from lab.web_app import LabWebApp

LEVELS = {1: 300, 20: 1000, 100: 2000}  # requests in progress: requests in total


# --- a child process: one server ---


def _child(role: str, profile: str | None):
    """The configuration, with its secrets, arrives in the environment, never on the command line."""
    config = json.loads(os.environ["BENCH_CONFIG"])

    def commands():
        for line in sys.stdin:
            if line.strip() != "cpu":
                break
            print(json.dumps({"cpu": time.process_time()}), flush=True)
        _thread.interrupt_main(signal.SIGINT)  # also when the parent has gone

    threading.Thread(target=commands, daemon=True).start()
    if role == "igris":
        def run():
            asyncio.run(serve(Settings(**config)))
    else:
        app = LabMcpServer(config["mcp_token"]) if role == "mcp" else LabWebApp(config["app_secret"])
        port = httpx2.URL(config["mcp_url" if role == "mcp" else "app_url"]).port
        run = server(app, port, lifespan="on" if role == "mcp" else "off").run
    if not profile:
        return run()
    profiler = cProfile.Profile()
    try:
        profiler.runcall(run)
    finally:
        profiler.dump_stats(profile)


class _Process:
    def __init__(self, role, config, log, profile=None):
        command = [sys.executable, "-m", "lab.bench", "--role", role]
        if profile:
            command += ["--profile", profile]
        self.process = subprocess.Popen(
            command, env={**os.environ, "BENCH_CONFIG": json.dumps(config)}, text=True,
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=log,
        )
        self._cpu = asyncio.Queue()
        loop = asyncio.get_running_loop()

        def read():  # also keeps the pipe from filling up
            for line in self.process.stdout:
                if line.startswith("{"):
                    loop.call_soon_threadsafe(self._cpu.put_nowait, json.loads(line)["cpu"])

        threading.Thread(target=read, daemon=True).start()

    def send(self, word):
        self.process.stdin.write(word + "\n")
        self.process.stdin.flush()

    async def cpu_seconds(self) -> float:
        self.send("cpu")
        return await asyncio.wait_for(self._cpu.get(), 30)

    def stop(self):
        try:
            self.send("stop")
            self.process.wait(30)
        except (OSError, subprocess.TimeoutExpired):
            self.process.kill()


async def _listening(port, process):
    while not await attacks._answers(port):
        if process.process.poll() is not None:
            raise OSError("a server did not start")
        await asyncio.sleep(0.05)


# --- the load ---


async def _load(call, at_once: int, total: int):
    """Returns (seconds for each request, seconds altogether). `call` returns True when the answer was right."""
    times, waiting, wrong = [], iter(range(total)), 0

    async def worker():
        nonlocal wrong
        for _ in waiting:
            began = time.perf_counter()
            right = await call()
            times.append(time.perf_counter() - began)
            wrong += not right

    began = time.perf_counter()
    await asyncio.gather(*(worker() for _ in range(at_once)))
    took = time.perf_counter() - began
    if wrong:  # a fast refusal must never count as speed
        raise RuntimeError(f"{wrong} of {total} requests were not answered correctly")
    return times, took


async def _compare(igris, direct, through) -> dict:
    def p95(times):
        return statistics.quantiles(times, n=20)[18] * 1000

    report = {}
    await _load(direct, 5, 50)  # warm up
    await _load(through, 5, 50)
    for at_once, total in LEVELS.items():
        alone, alone_took = await _load(direct, at_once, total)
        cpu, own = await igris.cpu_seconds(), time.process_time()
        together, took = await _load(through, at_once, total)
        own = time.process_time() - own
        cpu = await igris.cpu_seconds() - cpu
        report[f"{at_once} at once"] = {
            "added_p95_ms": round(p95(together) - p95(alone), 1),
            "per_second": round(total / took),
            "per_second_without_igris": round(total / alone_took),
            "igris_cpu_ms_per_request": round(cpu * 1000 / total, 2),
            "igris_cores_busy": round(cpu / took, 2),
            "load_generator_cores_busy": round(own / took, 2),  # near 1 means it, not IGRIS, was the limit
        }
    return report


async def benchmark(folder: Path, profile: str | None) -> dict:
    ports = attacks.free_ports(5)
    config = {
        "mcp_token": os.urandom(24).hex(), "app_secret": os.urandom(24).hex(),
        "mcp_url": f"http://127.0.0.1:{ports[0]}/mcp", "app_url": f"http://127.0.0.1:{ports[1]}",
        "proxy_port": ports[2], "console_port": ports[3], "guard_port": ports[4],
        "database": str(folder / "igris.db"),
        "requests_per_second": 1e9, "burst": 10**9,  # measure the cost, not the limit
    }
    processes = []
    with open(folder / "servers.log", "w") as log:  # IGRIS reports every rule it applies
        try:
            for role, port in (("mcp", ports[0]), ("web", ports[1])):
                processes.append(_Process(role, config, log))
                await _listening(port, processes[-1])
            igris = _Process("igris", config, log, profile)
            processes.append(igris)
            for port in ports[2:]:
                await _listening(port, igris)
            db = store.connect(config["database"])
            for tool in LabMcpServer(config["mcp_token"]).tools:
                decide_tool(db, definition_hash(tool), approve=True)
            token = issue_token(db, "bench", timedelta(hours=1))
            db.close()

            def client(**options):
                limits = httpx2.Limits(max_connections=200, max_keepalive_connections=200)
                return httpx2.AsyncClient(trust_env=False, limits=limits, timeout=60, **options)

            async with (
                client(headers={"authorization": f"Bearer {config['mcp_token']}"}) as to_server,
                client(headers={"authorization": f"Bearer {token}"}) as to_proxy,
                client(base_url=config["app_url"], headers={"x-igris-guard": config["app_secret"]}) as to_app,
                client(base_url=f"http://127.0.0.1:{ports[4]}") as to_guard,
            ):
                proxy_url = f"http://127.0.0.1:{ports[2]}/mcp"
                async with (
                    Client(streamable_http_client(config["mcp_url"], http_client=to_server), cache=None) as direct,
                    Client(streamable_http_client(proxy_url, http_client=to_proxy), cache=None) as through,
                ):
                    def tool(mcp):
                        async def call():
                            return not (await mcp.call_tool("read_document", {"name": "handbook.txt"})).is_error
                        return call

                    def page(http):
                        async def call():
                            return (await http.get("/")).status_code == 200
                        return call

                    return {
                        "MCP call": await _compare(igris, tool(direct), tool(through)),
                        "Web page": await _compare(igris, page(to_app), page(to_guard)),
                    }
        finally:
            for process in reversed(processes):
                process.stop()


def main():
    parser = argparse.ArgumentParser(prog="lab.bench", description=__doc__.partition("\n")[0])
    parser.add_argument("--role", choices=["igris", "mcp", "web"], help=argparse.SUPPRESS)
    parser.add_argument("--profile", help="folder for a profile of the IGRIS process (slows it down)")
    options = parser.parse_args()
    if options.role:
        return _child(options.role, options.profile)
    profile = options.profile and str(Path(options.profile).resolve() / "igris.prof")
    with tempfile.TemporaryDirectory(prefix="igris-bench-", ignore_cleanup_errors=True) as folder:
        result = asyncio.run(benchmark(Path(folder), profile))
    print(json.dumps({
        "date": datetime.now().isoformat(timespec="minutes"), "processors": os.cpu_count(),
        "profiled": bool(profile), "results": result,
    }, indent=1))


if __name__ == "__main__":
    main()
