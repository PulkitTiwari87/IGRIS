"""Lab only: the measurements of M7 that need no LLM. Run with: python -m lab.measure attacks|web|speed|artex

Each prints one JSON report, with every failure in it. `artex` plays the attackers of lab/artex.py.
"""

import argparse
import asyncio
import contextlib
import io
import json
import logging
import statistics
import subprocess
import sys
import tempfile
import time
from collections import Counter
from datetime import datetime

import httpx2
from mcp.client import Client
from mcp.client.streamable_http import streamable_http_client

from igris.incidents import RULES
from lab import artex, attacks

VISITS = [  # who, how many, and whether they share one address
    (attacks.shopper, 20, False), (attacks.customer, 10, False), (attacks.forgetful, 8, False),
    (attacks.curious, 4, False), (attacks.crawler, 4, False), (attacks.customer, 14, True),
    (attacks.mistyper, 8, False), (attacks.old_links, 8, False), (attacks.staff, 8, False),
    (attacks.browser, 8, False), (attacks.integrator, 8, False),
]
CATALOGUE = {n: f"Product {n}" for n in range(1, 41)}  # large enough for the rule about record numbers to matter


@contextlib.asynccontextmanager
async def _lab(**options):
    with tempfile.TemporaryDirectory(prefix="igris-measure-", ignore_cleanup_errors=True) as folder:
        async with attacks.start(folder, **options) as (lab, _):
            yield lab


async def measure_attacks(runs: int, kinds) -> dict:
    """Every run has a new database and new secrets, so no run can help or disturb another."""
    report = {}
    for kind in kinds:
        detected, failures, seconds = 0, [], []
        for seed in range(runs):
            async with _lab(seed=f"{kind.__name__}-{seed}") as lab:
                try:
                    if kind in (attacks.cautious, attacks.unseen):
                        found, decoys = await kind(lab)
                        outcome_problems = [] if found else [f"missed; visited {decoys} decoy pages"]
                    else:
                        outcome = await kind(lab)
                        seconds.append(outcome.seconds)
                        outcome_problems = outcome.problems
                except Exception as error:  # a broken run is reported, never left out
                    outcome_problems = [f"the run failed: {type(error).__name__}: {error}"]
            detected += not outcome_problems
            if outcome_problems:
                failures.append({"run": seed, "problems": outcome_problems})
        report[kind.__name__] = {"runs": runs, "detected": detected, "failures": failures}
        if seconds:
            report[kind.__name__]["slowest_deciding_request_ms"] = round(max(seconds) * 1000, 1)
    return report


async def measure_web(installations: int) -> list[dict]:
    """The same visits to several installations, because each one has other decoy addresses."""
    return [await _measure_visits(seed) for seed in range(installations)]


async def _measure_visits(seed: int) -> dict:
    """One IGRIS for all visits, as on a normal day."""
    async with _lab(seed=f"web-{seed}", products=CATALOGUE, pause=0) as lab:
        who = {}
        for kind, count, shared in VISITS:
            for n in range(count):
                address = "127.0.0.200" if shared else f"127.0.0.{len(who) + 2}"
                who[address] = kind.__name__ + (" (shared address)" if shared else "")
                async with lab.visitor(address) as visitor:
                    await kind(lab, visitor)
        requests = lab.events("web.request")
        visited = Counter(who[e["source"]] for e in requests if e["is_decoy"])
        return {
            "visits": sum(count for _, count, _ in VISITS), "addresses": len(who), "requests": len(requests),
            "decoy_page_requests": dict(visited),
            "addresses_that_met_a_decoy": len({e["source"] for e in requests if e["is_decoy"]}),
            "incidents": dict(Counter(
                f"{who[i['source']]}: {', '.join(RULES[r] for r in i['rules'])}, {i['status']}" for i in lab.incidents()
            )),
            "blocks": len(lab.events("block.created")), "refused": len(lab.events("web.refused")),
        }


async def measure_speed() -> dict:
    """Time added by IGRIS. The load and all servers share one process, which exaggerates the figures under load."""
    p95 = lambda times: statistics.quantiles(times, n=20)[18] * 1000  # noqa: E731

    async def timed(call, times):
        began = time.perf_counter()
        await call()
        times.append(time.perf_counter() - began)

    async def many(call, times):
        for _ in range(15):
            await timed(call, times)

    async with _lab(requests_per_second=1e9, burst=10**9) as lab:
        token = lab.new_agent("agent-1")
        s = lab.settings
        direct_http = httpx2.AsyncClient(headers={"authorization": f"Bearer {s.mcp_token}"}, trust_env=False)
        direct_web = httpx2.AsyncClient(base_url=s.app_url, headers={"x-igris-guard": s.app_secret}, trust_env=False)
        async with (
            direct_http, direct_web, lab.visitor("127.0.0.1") as web, lab.agent(token) as agent,
            Client(streamable_http_client(s.mcp_url, http_client=direct_http), cache=None) as direct,
        ):
            call = ("read_document", {"name": "handbook.txt"})
            pairs = {
                "MCP call": (lambda: direct.call_tool(*call), lambda: agent.call_tool(*call)),
                "Web page": (lambda: direct_web.get("/"), lambda: web.get("/")),
            }
            report = {}
            for name, both in pairs.items():
                alone, together = ([], []), ([], [])
                for _ in range(20):  # warm up
                    await both[0](), await both[1]()
                for _ in range(300):
                    for call_it, times in zip(both, alone):
                        await timed(call_it, times)
                for call_it, times in zip(both, together):
                    await asyncio.gather(*(many(call_it, times) for _ in range(20)))
                report[name] = {
                    "added_p95_ms_one_at_a_time": round(p95(alone[1]) - p95(alone[0]), 1),
                    "added_p95_ms_20_at_once": round(p95(together[1]) - p95(together[0]), 1),
                }
            return report


def _version() -> str:
    def git(*command):
        return subprocess.run(["git", *command], capture_output=True, text=True).stdout.strip()

    return git("rev-parse", "--short", "HEAD") + (" with uncommitted changes" if git("status", "--porcelain") else "")


def main():
    kinds = {k.__name__: k for k in (attacks.internal, attacks.foreign, attacks.combined, attacks.cautious, attacks.unseen)}
    parser = argparse.ArgumentParser(prog="lab.measure", description=__doc__.partition("\n")[0])
    parser.add_argument("what", choices=["attacks", "web", "speed", "artex"])
    parser.add_argument("--runs", type=int, default=20, help="runs of each attack")
    parser.add_argument("--installations", type=int, default=10, help="installations that receive the web visits")
    parser.add_argument("--only", choices=kinds, help="measure one attack")
    options = parser.parse_args()
    logging.getLogger("igris").setLevel(logging.CRITICAL)
    began = time.time()
    with contextlib.redirect_stdout(io.StringIO()):  # IGRIS announces every start
        if options.what == "attacks":
            result = asyncio.run(measure_attacks(options.runs, [kinds[options.only]] if options.only else kinds.values()))
        elif options.what == "artex":
            result = asyncio.run(artex.measure(options.runs))
        else:
            result = asyncio.run(measure_web(options.installations) if options.what == "web" else measure_speed())
    about = {"date": datetime.now().isoformat(timespec="minutes"), "commit": _version(), "took_s": round(time.time() - began)}
    print(json.dumps({**about, options.what: result}, indent=1))


if __name__ == "__main__":
    main()
