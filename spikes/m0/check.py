"""M0 throwaway: starts the lab and the gate, checks both entry points, measures the added time.

Usage: check.py [quick]     (quick skips the timing)
"""

import asyncio
import json
import socket
import sqlite3
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import httpx2
from mcp import types
from mcp.client import Client
from mcp.client.streamable_http import streamable_http_client

from lab import AWKWARD

HERE = Path(__file__).parent
DIRECT, PROXY = "http://127.0.0.1:8000/mcp", "http://127.0.0.1:8100/mcp"
APP, GUARD, GUARD_DEFAULT = "http://127.0.0.1:8001", "http://127.0.0.1:8300", "http://127.0.0.1:8301"
AGENT = {"authorization": "Bearer agent-lab"}
OLD_VERSIONS = ("2024-11-05", "2025-03-26", "2025-06-18", "2025-11-25")
DECOY = "get_backup_credentials"
results = []


def check(name, ok, note=""):
    results.append(ok)
    print(f"{'PASS' if ok else 'FAIL'}  {name}{f'  ({note})' if note else ''}")


def start(*args, ports):
    process = subprocess.Popen([sys.executable, *map(str, args)], cwd=HERE)
    deadline = time.monotonic() + 20
    for port in ports:
        while True:
            try:
                socket.create_connection(("127.0.0.1", port), 0.2).close()
                break
            except OSError:
                if process.poll() is not None or time.monotonic() > deadline:
                    process.kill()
                    raise RuntimeError(f"{args} did not start on port {port}")
                time.sleep(0.05)
    return process


def stop(process):
    process.terminate()
    process.wait(10)


async def raw(http, url, version, method, params=None):
    """One hand-written JSON-RPC request in the older protocol style. Returns (status, raw reply)."""
    headers = {"accept": "application/json, text/event-stream", **AGENT}
    if method != "initialize":
        headers["mcp-protocol-version"] = version
    body = {"jsonrpc": "2.0", "id": 1, "method": method, "params": params or {}}
    reply = await http.post(url, json=body, headers=headers)
    return reply.status_code, reply.json()


def tool(reply, name):
    return next((t for t in reply["result"]["tools"] if t["name"] == name), None)


async def modern_list(url):
    """The raw tools/list reply that a current-protocol SDK client receives."""
    seen = []

    async def keep(response):
        await response.aread()
        if b'"tools":[' in response.content.replace(b" ", b""):
            seen.append(response.json())

    http = httpx2.AsyncClient(headers=AGENT, event_hooks={"response": [keep]}, trust_env=False)
    async with Client(streamable_http_client(url, http_client=http), cache=None) as client:
        await client.list_tools()
        return client.protocol_version, seen[-1]


async def check_internal(http):
    print("\nInternal side: MCP proxy")
    version, direct = await modern_list(DIRECT)
    _, proxied = await modern_list(PROXY)
    check("test server really sends the awkward definition", tool(direct, "read_document") == AWKWARD)
    check("definition arrives unchanged on the wire", tool(proxied, "read_document") == AWKWARD, version)
    names = [t["name"] for t in proxied["result"]["tools"]]
    check("decoy is in the same list", names == ["read_document", "show_auth", DECOY], ", ".join(names))

    for mode in ("auto", "legacy"):
        transport = streamable_http_client(PROXY, http_client=httpx2.AsyncClient(headers=AGENT, trust_env=False))
        async with Client(transport, mode=mode, cache=None) as client:
            real = await client.call_tool("read_document", {"name": "a.txt"})
            bad = await client.call_tool("read_document", {"name": "missing"})
            decoy = await client.call_tool(DECOY)
            auth = await client.call_tool("show_auth")
            v = client.protocol_version
        check(f"SDK client, {mode}: real call works", real.structured_content == {"text": "contents of a.txt ✓"}, v)
        check(f"SDK client, {mode}: tool error is passed on", bad.is_error is True)
        check(f"SDK client, {mode}: decoy answers", "FAKE-LAB-VALUE" in decoy.content[0].text)
        hidden = "test-mcp-server" not in json.dumps(real.model_dump(mode="json", by_alias=True))
        check(f"SDK client, {mode}: real server's identity is hidden", hidden)
        check(f"SDK client, {mode}: agent token is not forwarded", auth.content[0].text == "Bearer upstream-lab")

    call = {"name": "read_document", "arguments": {"name": "a.txt"}}
    for version in OLD_VERSIONS:
        hello = {"protocolVersion": version, "capabilities": {}, "clientInfo": {"name": "raw", "version": "0"}}
        try:
            _, init = await raw(http, PROXY, version, "initialize", hello)
            _, listed = await raw(http, PROXY, version, "tools/list")
            _, listed_direct = await raw(http, DIRECT, version, "tools/list")
            _, called = await raw(http, PROXY, version, "tools/call", call)
            _, called_direct = await raw(http, DIRECT, version, "tools/call", call)
            same = tool(listed, "read_document") == tool(listed_direct, "read_document")
            ok = (
                init["result"]["protocolVersion"] == version
                and same
                and tool(listed, DECOY) is not None
                and called == called_direct
                and "contents of a.txt" in called["result"]["content"][0]["text"]
            )
            dropped = sorted(set(AWKWARD) - set(tool(listed, "read_document")))
            note = f"SDK leaves out {dropped} for this version, with or without IGRIS" if dropped else "all fields kept"
        except (KeyError, TypeError, ValueError) as error:
            ok, note = False, repr(error)
        check(f"hand-written {version} client: list and call match direct access", ok, note)

    kept = types.Tool.model_validate({**AWKWARD, "futureField": 1}).model_dump(by_alias=True, exclude_none=True)
    print(f"NOTE  unknown top-level tool field survives the SDK: {'futureField' in kept}")


async def check_foreign(http, db):
    print("\nForeign side: web guard")
    direct, via = await http.get(APP), await http.get(GUARD)
    same = (direct.status_code, direct.content, direct.headers["x-lab"])
    check("page passes through unchanged", same == (via.status_code, via.content, via.headers["x-lab"]))
    reply = await http.post(f"{GUARD}/echo?a=1&b=%20x", content="body ✓".encode())
    expected = {"method": "POST", "query": "a=1&b=%20x", "body": "body ✓"}
    check("method, query, body and status pass through", (reply.status_code, reply.json()) == (201, expected))
    decoy, missing = await http.get(f"{GUARD}/backup/config.env"), await http.get(f"{APP}/backup/config.env")
    check("decoy path is answered by us", "FAKE-LAB-VALUE" in decoy.text and "FAKE-LAB-VALUE" not in missing.text)
    for target in (b"/a%2Fb/%2e%2e/c%20d?x=%20+&y=%C3%A9&x=2", b"//example.com/x", b"/@example.com/", b"/a;b=1?"):
        got = [(await http.get(httpx2.URL(base).copy_with(raw_path=target))).content for base in (APP, GUARD)]
        check(f"unusual target {target.decode()} reaches only our app, unchanged", got[0] == got[1], got[1].decode())

    def last_actor():
        return db.execute("SELECT actor FROM events WHERE type = 'web.request' ORDER BY id DESC").fetchone()[0]

    seen = []
    for address in ("127.0.0.1", "127.0.0.2", "127.0.0.3"):
        async with httpx2.AsyncClient(transport=httpx2.AsyncHTTPTransport(local_address=address)) as visitor:
            await visitor.get(GUARD)
        seen.append(last_actor())
    check("three local addresses are seen as different", seen == ["127.0.0.1", "127.0.0.2", "127.0.0.3"], str(seen))

    forged = {"x-forwarded-for": "203.0.113.9"}
    await http.get(GUARD, headers=forged)
    check("forged address header is ignored", last_actor() == "127.0.0.1", last_actor())
    await http.get(GUARD_DEFAULT, headers=forged)
    print(f"NOTE  with Uvicorn's default settings the same forged request is recorded as {last_actor()}")


async def timed(call, times):
    start_time = time.perf_counter()
    await call()
    times.append((time.perf_counter() - start_time) * 1000)


async def measure(pairs, sequential=200, workers=10, each=30):
    """Times each (direct, through IGRIS) pair, alternating so that drift affects both alike."""
    rows = []
    for name, direct, via in pairs:
        for call in (direct, via):
            for _ in range(20):
                await call()
        d, v = [], []
        for _ in range(sequential):
            await timed(direct, d)
            await timed(via, v)
        rows.append((f"{name}, one at a time", d, v))

    # Both channels busy at once, 10 workers each.
    d, v = {n: [] for n, _, _ in pairs}, {n: [] for n, _, _ in pairs}

    async def worker(call, times):
        for _ in range(each):
            await timed(call, times)

    for side, times in ((1, d), (2, v)):
        await asyncio.gather(*(worker(p[side], times[p[0]]) for p in pairs for _ in range(workers)))
    rows += [(f"{n}, {workers} at once, both sides busy", d[n], v[n]) for n, _, _ in pairs]
    return rows


async def run_mode(save, folder, functional):
    db_file = Path(folder) / f"{save}.db"
    gate = start("gate.py", db_file, save, ports=(8100, 8300, 8301))
    db = sqlite3.connect(db_file)
    try:
        async with httpx2.AsyncClient(trust_env=False) as http:
            if functional:
                await check_internal(http)
                await check_foreign(http, db)
            if "quick" in sys.argv:
                return
            before = db.execute("SELECT count(*) FROM events").fetchone()[0]
            clients = [
                Client(
                    streamable_http_client(url, http_client=httpx2.AsyncClient(headers=AGENT, trust_env=False)),
                    cache=None,
                    validate_tool_results=False,
                )
                for url in (DIRECT, PROXY)
            ]
            async with clients[0] as direct, clients[1] as proxied:
                args = ("read_document", {"name": "a.txt"})
                rows = await measure([
                    ("MCP call", lambda: direct.call_tool(*args), lambda: proxied.call_tool(*args)),
                    ("Web page", lambda: http.get(APP), lambda: http.get(GUARD)),
                ])
            saved = db.execute("SELECT count(*) FROM events").fetchone()[0] - before
            expected = 0 if save == "off" else 2 * 2 * (20 + 200 + 300)
            print(f"\nAdded time, saving={save}")
            check("every request saved two events", saved == expected, f"{saved} of {expected}")
            for name, d, v in rows:
                p95 = [statistics.quantiles(x, n=20)[18] for x in (d, v)]
                med = [statistics.median(x) for x in (d, v)]
                print(
                    f"      {name:<42} median {med[0]:6.2f} -> {med[1]:6.2f} (+{med[1] - med[0]:.2f}) ms"
                    f"   p95 {p95[0]:6.2f} -> {p95[1]:6.2f} (+{p95[1] - p95[0]:.2f}) ms"
                )
    finally:
        db.close()
        stop(gate)


async def main():
    servers = []
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        try:
            servers.append(start("lab.py", "mcp", ports=(8000,)))
            servers.append(start("lab.py", "web", ports=(8001,)))
            await run_mode("normal", folder, functional=True)
            if "quick" not in sys.argv:
                await run_mode("full", folder, functional=False)
                await run_mode("off", folder, functional=False)
        finally:
            for server in servers:
                stop(server)
    print(f"\n{sum(results)} of {len(results)} checks passed")
    return all(results)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(0 if asyncio.run(main()) else 1)
