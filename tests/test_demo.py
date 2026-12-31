"""M7: the demonstration and the measuring programs, on the real program and over real local connections."""

import asyncio
import subprocess
import sys
from pathlib import Path

import pytest

from igris import guard, incidents, proxy
from lab import attacks, measure
from test_traffic import anyio_backend  # noqa: F401 (fixture)

pytestmark = pytest.mark.anyio
ATTACKS = [attacks.internal, attacks.foreign, attacks.combined]


@pytest.mark.parametrize("attack", ATTACKS)
async def test_each_scripted_attack_is_detected(tmp_path, attack):
    async with attacks.start(tmp_path, seed=1) as (lab, _):
        outcome = await attack(lab)
    assert outcome.problems == [] and outcome.seconds > 0


# The check must notice when IGRIS fails, or 20 of 20 would mean nothing.


async def problems(tmp_path, attack) -> str:
    async with attacks.start(tmp_path, seed=1) as (lab, _):
        return "; ".join((await attack(lab)).problems)


@pytest.mark.parametrize("attack", [attacks.internal, attacks.combined])
async def test_a_token_that_is_not_revoked_is_noticed(tmp_path, monkeypatch, attack):
    monkeypatch.setattr(incidents, "revoke_token", lambda *a: None)
    found = await problems(tmp_path, attack)
    assert "revoked: []" in found and "the revoked token still works" in found


async def test_a_block_that_is_not_made_is_noticed(tmp_path, monkeypatch):
    monkeypatch.setattr(incidents, "create_block", lambda *a, **k: None)
    found = await problems(tmp_path, attacks.foreign)
    assert "not contained" in found and "blocked: []" in found and "the attacker is still let in" in found


async def test_a_missing_rule_is_noticed(tmp_path, monkeypatch):
    monkeypatch.setattr(proxy, "decoy_called", lambda *a: None)
    assert "rules ['R2'] instead of ['R1', 'R2']" in await problems(tmp_path, attacks.internal)


@pytest.mark.parametrize("attack, place", [
    (attacks.internal, (proxy, "canary_used_by_agent")), (attacks.foreign, (guard, "canary_used_by_visitor")),
    (attacks.combined, (proxy, "canary_used_by_agent")),
])
async def test_an_attack_without_an_incident_is_noticed(tmp_path, monkeypatch, attack, place):
    monkeypatch.setattr(*place, lambda *a, **k: 1)
    assert "not contained" in (found := await problems(tmp_path, attack)) or "0 incidents" in found


@pytest.mark.parametrize("attack", [attacks.foreign, attacks.combined])
async def test_a_missing_link_to_the_first_address_is_noticed(tmp_path, monkeypatch, attack):
    monkeypatch.setattr(incidents, "_record_use", lambda *a, **k: None)
    found = await problems(tmp_path, attack)
    assert "does not show who got the credential" in found and "not linked" in found


async def test_punishing_the_wrong_party_is_noticed(tmp_path, monkeypatch):
    revoke = incidents.revoke_token

    def both(db, agent, *about):
        revoke(db, agent, *about)
        revoke(db, "neighbour", *about)

    monkeypatch.setattr(incidents, "revoke_token", both)
    found = await problems(tmp_path, attacks.internal)
    assert "'neighbour']" in found and "another agent was disturbed" in found


@pytest.mark.parametrize("also_the_attacker", [True, False])
async def test_blocking_the_wrong_address_is_noticed(tmp_path, monkeypatch, also_the_attacker):
    create = incidents.create_block

    def wrong(db, source, *about, **options):
        create(db, "127.0.0.251", *about, **options)
        return create(db, source, *about, **options) if also_the_attacker else 1

    monkeypatch.setattr(incidents, "create_block", wrong)
    found = await problems(tmp_path, attacks.foreign)
    assert "blocked: ['127.0.0.251'" in found
    assert ("the attacker is still let in" in found) != also_the_attacker


async def test_a_seed_repeats_the_decoys(tmp_path):
    chosen = []
    for seed in (1, 1, 2, None):
        folder = tmp_path / str(len(chosen))
        folder.mkdir()
        async with attacks.start(folder, seed=seed) as (lab, _):
            chosen.append(lab.settings.app_secret)
    assert chosen[0] == chosen[1] and len(set(chosen)) == 3


async def test_failed_runs_are_reported_and_not_left_out(monkeypatch):
    async def internal(lab):
        raise attacks.AttackFailed("nothing found")

    report = await measure.measure_attacks(2, [internal])
    assert report["internal"]["detected"] == 0 and len(report["internal"]["failures"]) == 2
    assert "nothing found" in report["internal"]["failures"][0]["problems"][0]


async def test_ordinary_visits_are_counted_and_nobody_is_blocked():
    [report] = await measure.measure_web(1)
    assert report["visits"] == 100 and report["addresses"] == 87 and report["blocks"] == report["refused"] == 0
    # Crawlers do open incidents today, a known false alarm that the measurement reports. Nobody else may.
    assert all(who.startswith("crawler: ") for who in report["incidents"])


async def test_the_demonstration_plays_all_three_attacks():
    done = await asyncio.to_thread(
        subprocess.run, [sys.executable, "-m", "lab.demo", "--check"], cwd=Path(__file__).parent.parent,
        capture_output=True, text=True, timeout=60,
    )
    assert done.returncode == 0, done.stdout + done.stderr
    assert done.stdout.count("stopped automatically") == 3 and "NOT AS EXPECTED" not in done.stdout


async def test_the_demonstration_says_when_a_port_is_taken(tmp_path):
    ports = attacks.free_ports(5)
    async with attacks.start(tmp_path, ports=ports):
        with pytest.raises(OSError, match=f"port {ports[0]} .* already in use"):
            async with attacks.start(tmp_path, ports=ports):
                pass
