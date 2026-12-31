"""Lab only: the whole demonstration with one command. Run with: python -m lab.demo

It uses invented data, a temporary database and local addresses only. No LLM is involved.
"""

import argparse
import asyncio
import logging
import secrets
import sys
import tempfile

from igris.console import set_password
from igris.settings import CONSOLE_HOST
from lab import attacks

STORY = {
    attacks.internal: "One of our own agents reads a poisoned document, asks a decoy tool for sign-in details and uses them.",
    attacks.foreign: "A visitor collects a fake credential from a decoy page. A second address tries it at the login page.",
    attacks.combined: "A credential given to a website visitor turns up in a tool call by one of our own agents.",
}
PORTS = [8000, 8001, 8100, 8200, 8300]  # as in the README


async def play(lab) -> bool:
    """Plays all three attacks, one after another, and says what IGRIS did."""
    good = True
    for attack, story in STORY.items():
        print(f"\n{attack.__name__.capitalize()} attack: {story}", flush=True)
        outcome = await attack(lab)
        for i in lab.incidents():
            done = "stopped automatically" if i["status"] == "contained" else "waiting for your decision"
            print(f"  Incident {i['id']}: {i['agent_id'] or i['source']}, {i['confidence']} confidence, {done}")
        for problem in outcome.problems:
            print(f"  NOT AS EXPECTED: {problem}")
        good = good and not outcome.problems
    return good


async def demo(check: bool) -> int:
    with tempfile.TemporaryDirectory(prefix="igris-demo-", ignore_cleanup_errors=True) as folder:
        ports = None if check else PORTS
        async with attacks.start(folder, ports=ports, pause=0.02 if check else 0.2) as (lab, program):
            password = secrets.token_urlsafe(9)
            set_password(lab.db, password)
            good = await play(lab)
            if not check:
                print(
                    f"\nLook at the evidence:\n  Open      http://{CONSOLE_HOST}:{lab.settings.console_port}\n"
                    f"  Password  {password}   (for this demonstration only)\n"
                    "Press Ctrl+C here to stop. Everything is then deleted.", flush=True,
                )
                await asyncio.wait([program])
    return 0 if good else 1


def main():
    parser = argparse.ArgumentParser(prog="lab.demo", description=__doc__.partition("\n")[0])
    parser.add_argument("--check", action="store_true", help="play the attacks on free ports, then stop")
    options = parser.parse_args()
    logging.getLogger("igris").setLevel(logging.ERROR)
    try:
        sys.exit(asyncio.run(demo(options.check)))
    except (OSError, attacks.AttackFailed) as error:
        sys.exit(f"The demonstration could not run: {error}")
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
