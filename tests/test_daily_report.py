"""The daily report reads the real API and keeps counts only (design §7)."""

import asyncio
import json
from datetime import timedelta

from core_contracts.api import API
from core_contracts.security import Tokens
from dev import daily_report

from .conftest import activate
from .test_runtime import obs

SECRETS = ("fixture.echo", "sensor.example_1", "source.a", "binding.a")


async def test_report_reads_the_app_and_names_nothing(runtime, config, aiohttp_client, tmp_path):
    await activate(runtime, config)
    await runtime.submit("observation", obs(runtime))
    tokens = Tokens(tmp_path / "secrets")
    client = await aiohttp_client(API(runtime, tokens, "synthetic").application())
    url = f"http://localhost:{client.server.port}"
    out, now = tmp_path / "reports", runtime.clock.now_utc()

    async def once(token=tokens.values["admin"], moment=now):
        return await asyncio.to_thread(daily_report.sample_once, out, url, token, set(), moment)

    first = await once()
    assert first["samples"] == 1 and first["verdict"] == "ok", first
    assert first["errors_max"] == dict.fromkeys(first["errors_max"], 0)
    second = await once(moment=now + timedelta(days=1))
    assert second["clean_days_before"] == 1 and second["restarts"] == 0
    assert second["version"] == first["version"]

    written = "".join(path.read_text(encoding="utf-8") for path in out.iterdir())
    for word in (*SECRETS, runtime.state.epoch_id, *tokens.values.values()):
        assert word not in written


def sample(**system) -> dict:
    return {
        "info": {"version": "2.0.0", "epoch_id": "one"},
        "system": {
            "reasons": [],
            "persistence": "available",
            "ha": "connected",
            "bridge": "connected",
            "mqtt": "not_needed",
            "load": {"state": "normal"},
            "queues": {"ingest": {"depth": 3, "capacity": 10, "overflows": 0}},
            "commits": {"p95_ms": 12},
            "event_loop": {"max_lag_ms": 4},
            "truth_delayed": False,
            "retries": {},
            **system,
        },
        "diagnostics": {"gaps": [], "database_bytes": 1000},
        "problems": {"problems": [], "configuration_problems": []},
    }


def test_errors_are_separated_and_a_fault_probe_in_its_own_contract_is_a_success():
    report, state = daily_report.empty("2030-01-01"), {}
    healthy = sample()
    daily_report.add_sample(report, state, healthy, set())
    troubled = sample(ha="disconnected")
    troubled["diagnostics"]["gaps"] = [{"at": "2030-01-01T10:00:00", "reason": "ha_disconnect"}]
    troubled["problems"]["problems"] = [
        {"contract_id": "a", "reasons": ["input_stale"]},
        {"contract_id": "b", "reasons": ["dependency_unavailable"]},
        {"contract_id": "probe", "reasons": ["python_failed"]},
        {"contract_id": "c", "reasons": ["missing_role:my private room"]},
    ]
    daily_report.add_sample(report, state, troubled, {"probe"})
    assert report["verdict"] == "ok", "missing inputs and HA outages are not Prisma's failure"
    assert report["errors_max"] == {"tool": 0, "input": 1, "ha": 1, "prisma": 0, "other": 1}
    assert report["isolated_probes_max"] == 1 and report["gaps"] == {"ha_disconnect": 1}
    assert "private" not in json.dumps(report)

    failed = sample()
    failed["problems"]["problems"] = [{"contract_id": "a", "reasons": ["python_failed"]}]
    failed["diagnostics"]["gaps"] = [{"at": "2030-01-01T11:00:00", "reason": "db_outage"}]
    daily_report.add_sample(report, state, failed, set())
    assert report["verdict"] == "broken"
    assert set(report["unexpected"]) == {"tool_error", "db_outage"}


def test_an_unreachable_app_breaks_the_day_only_when_it_persists(tmp_path):
    report, state = daily_report.empty("2030-01-01"), {}
    for _ in range(daily_report.UNREACHABLE_LIMIT - 1):
        daily_report.add_unreachable(report, state)
    assert report["verdict"] == "ok"
    daily_report.add_unreachable(report, state)
    assert report["unexpected"] == ["app_unreachable"]
