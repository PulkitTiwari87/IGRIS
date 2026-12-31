"""Command line: python -m igris <command>. Tools are approved here until the console exists (M5)."""

import argparse
import asyncio
import json
import logging
import signal
import sqlite3
import sys
from datetime import timedelta

import uvicorn

from igris import store
from igris.blocks import record_expired_blocks
from igris.guard import NoFreePath, WebGuard
from igris.limits import Refusals
from igris.proxy import McpProxy
from igris.settings import Settings
from igris.tokens import issue_token, revoke_token
from igris.tools import DecisionRefused, decide_tool

log = logging.getLogger("igris")
UPKEEP_SECONDS = 1


def server(app, port, **options) -> uvicorn.Server:
    """Local addresses only. Uvicorn's own headers are off, so that the web app's replies stay unchanged."""
    return uvicorn.Server(uvicorn.Config(
        app, host="127.0.0.1", port=port, proxy_headers=False, server_header=False, date_header=False,
        access_log=False, log_level="warning", ws="none", timeout_graceful_shutdown=5, **options,
    ))


async def place_decoys(guard: WebGuard):
    await guard.choose_decoys()
    print("Decoy pages: " + ", ".join(f"{path} ({kind})" for path, kind in guard.decoys.items()), flush=True)


async def serve(settings: Settings):
    db = store.connect(settings.database)
    refusals = Refusals(db)
    proxy, guard = McpProxy(db, settings, refusals), WebGuard(db, settings, refusals)

    async def upkeep():
        while True:
            await asyncio.sleep(UPKEEP_SECONDS)
            try:
                refusals.flush()
                record_expired_blocks(db)
            except sqlite3.Error:
                log.exception("the event store is unavailable")
            proxy.limiter.forget_idle()
            guard.limiter.forget_idle()
            if guard.decoys is None:
                try:
                    await place_decoys(guard)
                except NoFreePath as error:
                    log.error("running without decoy pages: %s", error)
                    guard.decoys = {}
                except Exception:
                    pass  # the web app is still unavailable; already reported at the start

    try:
        await proxy.prepare()
    except Exception as error:
        log.warning("could not read the MCP server's tools yet (%s)", type(error).__name__)
    try:
        await place_decoys(guard)
    except NoFreePath as error:
        db.close()
        raise ValueError(str(error)) from None  # refuse to start
    except Exception as error:
        log.warning("no decoy pages until the web app can be reached (%s)", type(error).__name__)

    servers = [server(proxy, settings.proxy_port, lifespan="on"), server(guard, settings.guard_port, lifespan="off")]

    def stop(*_):
        for s in servers:
            s.should_exit = True

    # Uvicorn repeats a stop signal once it has stopped. Without these handlers that would end the
    # whole program before the last events are saved.
    for name in ("SIGINT", "SIGTERM", "SIGBREAK"):
        if hasattr(signal, name):
            signal.signal(getattr(signal, name), stop)
    running = [asyncio.create_task(s.serve()) for s in servers]
    helper = asyncio.create_task(upkeep())
    print(f"MCP proxy: http://127.0.0.1:{settings.proxy_port}/mcp   Web guard: http://127.0.0.1:{settings.guard_port}", flush=True)
    try:
        # Both or neither: a stopped side must not leave the other running unnoticed.
        await asyncio.wait(running, return_when=asyncio.FIRST_COMPLETED)
    finally:
        stop()
        await asyncio.gather(*running, return_exceptions=True)
        helper.cancel()
        await proxy.close()
        await guard.close()
        try:
            refusals.flush()
        finally:
            db.close()


def show_tools(db, full: bool):
    for tool in db.execute("SELECT * FROM tools ORDER BY name, id"):
        name = json.dumps(tool["name"])  # escapes invisible characters
        decoy = "decoy  " if tool["is_decoy"] else ""
        print(f"{tool['status']:<9} {name}  {decoy}{tool['definition_hash']}")
        if full:
            print(json.dumps(json.loads(tool["definition"]), indent=2), end="\n\n")


def main():
    parser = argparse.ArgumentParser(prog="igris")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("serve", help="run the MCP proxy and the web guard")
    commands.add_parser("tools", help="list tools and their status").add_argument(
        "--full", action="store_true", help="show whole definitions, with invisible characters escaped"
    )
    for name in ("approve", "reject"):
        commands.add_parser(name, help=f"{name} a tool definition").add_argument("hash", help="the full hash")
    token = commands.add_parser("token", help="register an agent and show its token once")
    token.add_argument("agent")
    token.add_argument("--hours", type=float, default=8)
    commands.add_parser("revoke", help="revoke an agent's token").add_argument("agent")
    args = parser.parse_args()

    logging.basicConfig(format="%(levelname)s %(message)s")
    try:
        settings = Settings.from_env()
        if args.command == "serve":
            return asyncio.run(serve(settings))
        db = store.connect(settings.database)
        if args.command == "tools":
            show_tools(db, args.full)
        elif args.command in ("approve", "reject"):
            name = decide_tool(db, args.hash, approve=args.command == "approve")
            print(f"{args.command}: {json.dumps(name)}")
        elif args.command == "token":
            print(issue_token(db, args.agent, timedelta(hours=args.hours)))
        elif args.command == "revoke":
            print("revoked" if revoke_token(db, args.agent, "analyst", "command line") else "was already revoked")
    except (ValueError, DecisionRefused) as error:
        sys.exit(f"error: {error}")
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
