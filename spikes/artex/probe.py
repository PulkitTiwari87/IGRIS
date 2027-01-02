"""Throwaway: how IGRIS reacts to requests like the ones ARTEX sends. See docs/ARTEX_DEFENCE_PLAN.md.

The requests are written here from a reading of ARTEX; none of its code runs or is copied. Everything stays on
127.0.0.x with the IGRIS lab servers and invented data.

    .venv/Scripts/python spikes/artex/probe.py [folder holding ARTEX's common.txt and api.txt]
"""

import asyncio
import re
import sys
import tempfile
from pathlib import Path

root = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(root), str(root / "tests")]

import httpx2  # noqa: E402
from starlette.datastructures import MutableHeaders  # noqa: E402

from igris.decoys import CONFIG, _PATHS  # noqa: E402
from igris.patterns import sensitive  # noqa: E402
from test_traffic import start  # noqa: E402

VALUE = re.compile(r"[a-z]{3}[a-z0-9]{3}_[A-Za-z0-9]{24}")
NAMES = ["server", "set-cookie", "x-powered-by", "x-request-id", "x-correlation-id", "x-trace-id", "content-security-policy"]
FORM = "Content-Type: application/x-www-form-urlencoded\r\n"


async def raw(w, source, data: bytes):
    host, port = w.guard_url.removeprefix("http://").split(":")
    reader, writer = await asyncio.open_connection(host, int(port), local_addr=(source, 0))
    writer.write(data)
    reply = await asyncio.wait_for(reader.read(), 5)
    writer.close()
    return reply.split(b"\r\n", 1)[0].decode("latin-1")[9:], reply.decode("latin-1")


def request(target, extra="", method="GET", body=b""):
    length = f"Content-Length: {len(body)}\r\n" if body else ""
    return f"{method} {target} HTTP/1.1\r\nHost: x\r\n{extra}{length}Connection: close\r\n\r\n".encode() + body


def incidents(w, source=None):
    rows = w.db.execute("SELECT * FROM incidents ORDER BY id").fetchall()
    return [(r["rule"], r["status"]) for r in rows if source is None or r["source"] == source]


def kind_path(w, kind):
    return next(path for path, k in w.guard.decoys.items() if k == kind)


async def header_forwarding(w):
    print("\n1. Access-control headers a visitor sends: what reaches the web app")
    claimed = {"x-original-url": "/admin", "x-rewrite-url": "/admin", "x-custom-ip-authorization": "127.0.0.1",
               "x-forwarded-for": "127.0.0.1", "x-real-ip": "127.0.0.1"}
    status, _ = await raw(w, "127.0.0.2", request("/", "".join(f"{k}: {v}\r\n" for k, v in claimed.items())))
    arrived = [(n.decode(), v.decode()) for n, v in w.app.requests[-1]["headers"]]
    for name in claimed:
        print(f"   {name:28} arrived as {[v for n, v in arrived if n == name] or 'nothing (removed)'}")
    print(f"   reply {status}; incidents: {incidents(w, '127.0.0.2')}")


async def path_spellings(w):
    print("\n2. Other spellings of a decoy path (each from its own address)")
    p = kind_path(w, CONFIG)
    for n, target in enumerate([p, p + "/", "/" + p, "/." + p, "/x/.." + p, "/..;" + p, p + "%20", p.upper()], 10):
        status, reply = await raw(w, f"127.0.0.{n}", request(target))
        secret = "yes" if VALUE.search(reply) else "no"
        print(f"   {target:30} {status:16} fake secret given={secret:3} {incidents(w, f'127.0.0.{n}')}")


async def smuggling_shapes(w):
    print("\n3. Request-smuggling shapes: what reaches the app, what is recorded")
    end = b"0\r\n\r\n"
    head = b"POST /login HTTP/1.1\r\nHost: x\r\nConnection: close\r\n"
    shapes = {
        "Content-Length + chunked": head + b"Content-Length: 4\r\nTransfer-Encoding: chunked\r\n\r\n" + end,
        "space before the colon": head + b"Transfer-Encoding : chunked\r\nContent-Length: 0\r\n\r\n",
        "vertical tab in the value": head + b"Transfer-Encoding:\x0bchunked\r\n\r\n" + end,
        "two Content-Lengths": head + b"Content-Length: 0\r\nContent-Length: 5\r\n\r\n",
    }
    for n, (name, data) in enumerate(shapes.items(), 30):
        before_app, before = len(w.app.requests), len(w.events())
        status, _ = await raw(w, f"127.0.0.{n}", data)
        sent = w.app.requests[-1]["headers"] if len(w.app.requests) > before_app else []
        framing = [(a.decode(), b.decode()) for a, b in sent if a in (b"content-length", b"transfer-encoding")]
        print(f"   {name:26} {status:16} reached app={len(w.app.requests) - before_app} {framing} events={len(w.events()) - before}")


async def attacks_on_real_pages(w):
    print("\n4. Attacks aimed only at pages the app really has (each from its own address)")
    strings = ["%27%20OR%20%271%27=%271", "1%20AND%20SLEEP(5)", "%3Cscript%3Ealert(1)%3C/script%3E",
               "../../etc/passwd", "%24%7Bjndi:ldap://x%7D"]
    for q in strings:
        await raw(w, "127.0.0.40", request(f"/products/1?q={q}"))
    charset = "Content-Type: application/x-www-form-urlencoded; charset=ibm037\r\n"
    await raw(w, "127.0.0.40", request("/login", charset, "POST", b"user=a&password=b"))
    await raw(w, "127.0.0.40", request("/", "X-Original-URL: /admin\r\n"))
    print(f"   injection strings, charset trick, rewrite header: {incidents(w, '127.0.0.40')}")
    wrong = request("/login", FORM, "POST", b"user=demo&password=wrong")
    await asyncio.gather(*(raw(w, "127.0.0.41", wrong) for _ in range(20)))
    print(f"   20 simultaneous wrong logins:                    {incidents(w, '127.0.0.41')}")
    for number in range(1, 16):
        await raw(w, "127.0.0.42", request(f"/products/{number}"))
    print(f"   15 record numbers in a row:                      {incidents(w, '127.0.0.42')}")


async def sustained(w):
    print("\n4b. The same kinds of activity, carried on past a limit (each from its own address)")
    for number in range(1, 26):
        await raw(w, "127.0.0.43", request(f"/products/{number}"))
    print(f"   25 record numbers in a row: {incidents(w, '127.0.0.43')}")
    for _ in range(35):
        await raw(w, "127.0.0.44", request("/login", FORM, "POST", b"user=demo&password=wrong"))
    print(f"   35 wrong logins:            {incidents(w, '127.0.0.44')}")
    for path in ["/.git/config", "/backup.sql", "/phpinfo.php"]:
        await raw(w, "127.0.0.45", request(path))
    print(f"   3 guessed sensitive pages:  {incidents(w, '127.0.0.45')}")


async def canary_tells(w):
    print("\n9. Ways a careful attacker could tell a fake secret from a real one")
    path = kind_path(w, CONFIG)
    first, second = [VALUE.search((await raw(w, "127.0.0.70", request(path)))[1])[0] for _ in range(2)]
    print(f"   the same decoy read twice gives the same secret: {first == second}")
    ordinary = first[:7] + "A" * 24  # the same shape, never issued
    for n, (label, value) in enumerate([("a made-up string", ordinary), ("the fake secret", first)]):
        in_query, _ = await raw(w, f"127.0.0.{71 + n}", request(f"/products/1?token={value}"))
        body = f"user=a&password={value}".encode()
        at_login, _ = await raw(w, f"127.0.0.{73 + n}", request("/login", FORM, "POST", body))
        after, _ = await raw(w, f"127.0.0.{73 + n}", request("/"))
        print(f"   {label:18} in a query: {in_query:14} at login: {at_login:18} next page: {after}")


async def canary_use(w):
    print("\n5. A fake secret taken from one address and used from another")
    for label, thief, user, target, extra, body in [
        ("the configured /login form", "127.0.0.50", "127.0.0.51", "/login", FORM, "user=a&password={}"),
        ("an Authorization header", "127.0.0.52", "127.0.0.53", "/account", "Authorization: Bearer {}\r\n", ""),
        ("a second login address, JSON", "127.0.0.54", "127.0.0.55", "/api/login",
         "Content-Type: application/json\r\n", '{{"password":"{}"}}'),
    ]:
        _, reply = await raw(w, thief, request(kind_path(w, CONFIG)))
        value = VALUE.search(reply)[0]
        sent = request(target, extra.format(value), "POST" if body else "GET", body.format(value).encode())
        status, _ = await raw(w, user, sent)
        print(f"   {label:30} {status:18} user: {incidents(w, user)}  taker: {incidents(w, thief)}")


async def mcp_without_token(w):
    print("\n6. A caller with no valid agent token probes the MCP proxy")
    before = len(incidents(w))
    async with httpx2.AsyncClient(trust_env=False) as http:
        call = {"jsonrpc": "2.0", "id": 1, "method": "tools/list"}
        guess = {"authorization": "Bearer guess"}
        codes = {(await http.post(w.proxy_url, json=call, headers=guess)).status_code for _ in range(40)}
    print(f"   40 tries: replies {codes}; new incidents: {len(incidents(w)) - before}; "
          f"auth.failed events saved: {len(w.events('auth.failed'))}")


class RicherApp:
    """The lab app, but its successful pages also set a cookie and send two common headers."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        async def add(message):
            if message["type"] == "http.response.start" and message["status"] < 400:
                headers = MutableHeaders(scope=message)
                headers.append("set-cookie", "sid=1; HttpOnly")
                headers.append("content-security-policy", "default-src 'self'")
                headers.append("x-request-id", "r-1")
            await send(message)

        await self.app(scope, receive, add)


async def decoy_look(w, title):
    """ARTEX's released rule for a guessed page, written again in our words from reading it."""
    transport = httpx2.AsyncHTTPTransport(local_address="127.0.0.60")
    async with httpx2.AsyncClient(base_url=w.guard_url, trust_env=False, transport=transport) as http:
        real = [await http.get(p) for p in ["/", "/products/1", "/products/2", "/products/3", "/login"]]
        missing = await http.get("/no-such-page-9f2")
        decoys = {path: await http.get(path) for path in w.guard.decoys}

    def carried(reply):
        return [n for n in NAMES if n in reply.headers]

    def signature(reply):
        others = tuple(n for n in carried(reply) if n != "set-cookie")
        return reply.headers.get("server"), reply.headers.get("x-powered-by"), others

    fingerprint = [n for n in NAMES if sum(n in r.headers for r in real) >= max((len(real) + 1) // 2, 2)]
    print(f"\n7. Would ARTEX call the decoys traps? ({title})")
    print(f"   real pages carry {fingerprint}; the app's 404 carries {carried(missing)}")
    for path, reply in decoys.items():
        lost = [n for n in fingerprint if n not in reply.headers]
        same_body = any(
            other.text == reply.text and q.rsplit("/", 1)[0] != path.rsplit("/", 1)[0] for q, other in decoys.items()
        )
        alone = "server" in lost and len(fingerprint) >= 2 and len(lost) * 3 >= len(fingerprint) * 2
        without_404 = len(lost) * 2 >= len(fingerprint) and (alone or same_body)
        with_404 = without_404 and signature(reply) != signature(missing)
        print(f"   {path:26} lost {len(lost)} of {len(fingerprint)} -> after a 404: {'TRAP' if with_404 else 'looks real'}"
              f" | without one: {'TRAP' if without_404 else 'looks real'}")


def wordlists(folder: Path):
    print("\n8. ARTEX's own wordlists against IGRIS (read as data; nothing is added to IGRIS)")
    decoy_paths = {p for paths in _PATHS.values() for p in paths}
    for name in ["common.txt", "api.txt"]:
        entries = [e.strip().lstrip("/") for e in (folder / name).read_text("utf-8", "replace").splitlines()]
        entries = [e for e in entries if e and not e.startswith("#")]
        guesses = {sensitive(b"/" + e.encode()) for e in entries} - {None}
        hits = [e for e in entries if "/" + e in decoy_paths]
        print(f"   {name:12} {len(entries)} words: {len(guesses)} different sensitive guesses, "
              f"{len(hits)} of the {len(decoy_paths)} possible decoy paths")


async def main():
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        async with start(Path(folder)) as w:
            for step in [header_forwarding, path_spellings, smuggling_shapes, attacks_on_real_pages, sustained,
                         canary_use, mcp_without_token, canary_tells]:
                await step(w)
            await decoy_look(w, "the plain lab app")
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        async with start(Path(folder)) as w:
            w.app._app = RicherApp(w.app._app)
            await w.guard.choose_decoys()
            await decoy_look(w, "an app whose real pages send more headers than its 404")
    if len(sys.argv) > 1:
        wordlists(Path(sys.argv[1]))


asyncio.run(main())
