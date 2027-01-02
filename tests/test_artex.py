"""Defences added after reading the ARTEX agent (docs/ARTEX_DEFENCE_PLAN.md), over real local HTTP connections."""

import json

import pytest

from igris import wording
from igris.blocks import active_block
from igris.explain import FIELDS
from igris.settings import Settings
from test_decoys import canary_from_web
from test_traffic import APP_SECRET, MCP_TOKEN, anyio_backend, start, w  # noqa: F401 (fixtures)

pytestmark = pytest.mark.anyio
TWO_LOGINS = ("/login", "/api/login")


# --- headers that ask for another page, or to be trusted as local ---


@pytest.mark.parametrize("name", [
    "x-original-url", "X-Original-URL", "x_original_url", "x-rewrite-url", "x-custom-ip-authorization",
])
async def test_a_header_that_rewrites_the_request_never_reaches_the_app(w, name):
    plain = name.lower().replace("_", "-")
    async with w.visitor("127.0.0.2") as visitor:
        assert (await visitor.get("/", headers={name: "/somewhere-else"})).status_code == 200
        assert (await visitor.get("/")).status_code == 200
    arrived = [n.decode().replace("_", "-") for n, _ in w.app.requests[0]["headers"]]
    assert plain not in arrived
    marked, ordinary = [e["data"] for e in w.events("web.request")]
    assert marked["rewrite_headers"] == [plain] and "rewrite_headers" not in ordinary
    assert "somewhere-else" not in json.dumps(marked)  # the name is evidence, the value is not kept
    said = [str(wording.sentence(e)) for e in w.events("web.request")]  # what the analyst reads
    assert "another page or more trust" in said[0] and "another page" not in said[1]
    assert "rewrite_headers" in FIELDS["web.request"]  # and what the explainer is given


# --- more than one login address ---


async def test_a_canary_used_at_a_second_login_address_blocks_that_address(tmp_path):
    async with start(tmp_path, login_paths=TWO_LOGINS) as world:
        async with world.visitor("127.0.0.2") as taker, world.visitor("127.0.0.3") as user:
            value = await canary_from_web(taker, world)
            reply = await user.post("/api/login", json={"name": "admin", "password": value})
            assert (reply.status_code, reply.text) == world.settings.login_failed
            assert (await user.get("/")).status_code == 403
        assert active_block(world.db, "127.0.0.3") and not active_block(world.db, "127.0.0.2")
        assert world.app.requests == []  # neither the decoy visit nor the canary reached the app
        used = world.events("canary.used")
        assert [(e["source"], e["data"]["issued_to"]) for e in used] == [("127.0.0.3", "127.0.0.2")]


async def test_every_login_address_is_treated_alike(tmp_path):
    async with start(tmp_path, login_paths=TWO_LOGINS) as world:
        async with world.visitor("127.0.0.2") as visitor:
            for path in TWO_LOGINS:
                forged = await visitor.post(path, data={"user": "a"}, headers={"origin": "http://evil.example"})
                assert forged.status_code == 403
            assert world.app.requests == []
            await visitor.post("/api/login", json={"name": "a", "password": "an ordinary guess"})
            assert [request["path"] for request in world.app.requests] == ["/api/login"]
        assert active_block(world.db, "127.0.0.2") is None


@pytest.mark.parametrize("underscore", ["\\u005f", "\\u005F"])
async def test_a_canary_written_with_json_escapes_is_still_recognised(tmp_path, underscore):
    async with start(tmp_path, login_paths=TWO_LOGINS) as world:
        async with world.visitor("127.0.0.2") as taker, world.visitor("127.0.0.3") as user:
            value = await canary_from_web(taker, world)
            written = value.replace("_", underscore)  # the same text to any JSON reader
            elsewhere = await user.get(f"/products/1?key={written}")
            assert elsewhere.status_code == 403
            body = f'{{"name": "admin", "password": "{written}"}}'
            reply = await user.post("/api/login", content=body, headers={"content-type": "application/json"})
            assert (reply.status_code, reply.text) == world.settings.login_failed
        assert world.app.requests == [] and active_block(world.db, "127.0.0.3")
        saved = json.dumps([tuple(row) for row in world.db.execute("SELECT * FROM events")])
        assert value[-24:] not in saved  # neither as it is nor as it was written


@pytest.mark.parametrize("address", ["/log%20in", "/anmelden/für"])
async def test_a_login_address_is_matched_however_it_is_written(tmp_path, address):
    async with start(tmp_path, login_paths=(address,)) as world:
        async with world.visitor("127.0.0.2") as taker, world.visitor("127.0.0.3") as user:
            value = await canary_from_web(taker, world)
            await user.post(address, data={"password": value})
        assert world.app.requests == [] and active_block(world.db, "127.0.0.3")


def test_several_login_addresses_come_from_one_setting(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)  # so that no .env file of the project is read
    monkeypatch.setenv("IGRIS_MCP_TOKEN", MCP_TOKEN)
    monkeypatch.setenv("IGRIS_APP_SECRET", APP_SECRET)
    monkeypatch.setenv("IGRIS_LOGIN_PATH", "/login, /api/login,")
    assert Settings.from_env().login_paths == TWO_LOGINS


@pytest.mark.parametrize("paths", [(), ("login",), ("/login", "api/login"), "/login"])
def test_login_addresses_must_be_paths(paths):
    with pytest.raises(ValueError):
        Settings(mcp_token=MCP_TOKEN, app_secret=APP_SECRET, login_paths=paths)
