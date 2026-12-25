"""A reader of a job result waits for it instead of asking once a second (#343)."""

from types import SimpleNamespace

import pytest
from aiohttp import web

from core_contracts.clock import FakeClock
from core_contracts.work_client import LONGEST_WAIT, WorkClient, wait_preference

JOB = "work/jobs/00000000-0000-4000-8000-000000000001/result"


class Clock(FakeClock):
    """Sleeping passes the time at once."""

    async def sleep(self, seconds):
        self.advance(seconds)


class Session:
    def __init__(self, unfinished):
        self.unfinished = unfinished
        self.asked = 0

    def request(self, method, url, headers):
        self.asked += 1
        return self

    async def __aenter__(self):
        ready = self.asked > self.unfinished
        return SimpleNamespace(status=200 if ready else 202, json=self.job)

    async def __aexit__(self, *_):
        return False

    async def job(self):
        return {"phase": "running"}


def client(monkeypatch, unfinished):
    from datetime import UTC, datetime

    clock = Clock(datetime(2026, 5, 1, tzinfo=UTC))
    work = WorkClient(clock)
    session = Session(unfinished)

    async def connected():
        return session

    async def forward(_request, response):
        return web.json_response({"done": True}, status=response.status)

    monkeypatch.setattr(work, "connected", connected)
    monkeypatch.setattr(work, "forward", forward)
    monkeypatch.setattr(work, "owner", lambda _request: {})
    return work, session, clock


def request(prefer):
    return SimpleNamespace(method="GET", headers={"Prefer": prefer} if prefer else {})


@pytest.mark.parametrize(
    ("prefer", "seconds"),
    [
        ("", 0),
        ("respond-async", 0),
        ("respond-async, wait=5", 5),
        ("wait=2", 2),
        ("respond-async, wait=600", LONGEST_WAIT),
        ("wait=-3", 0),
        ("wait=soon", 0),
    ],
)
def test_the_wait_is_bounded_and_nonsense_is_ignored(prefer, seconds):
    assert wait_preference(request(prefer)) == seconds


async def test_a_quick_result_is_returned_within_the_first_request(monkeypatch):
    work, session, clock = client(monkeypatch, 3)
    before = clock.monotonic()
    response = await work.jobs(request("respond-async, wait=5"), JOB)
    assert response.status == 200 and session.asked == 4
    assert clock.monotonic() - before < 0.3


async def test_a_long_job_answers_in_time_and_says_that_it_waited(monkeypatch):
    work, session, clock = client(monkeypatch, 1000)
    before = clock.monotonic()
    response = await work.jobs(request("respond-async, wait=5"), JOB)
    assert response.status == 202
    assert response.headers["Preference-Applied"] == "respond-async, wait=5"
    assert 4 < clock.monotonic() - before <= 5 and session.asked < 25


async def test_without_the_wish_nothing_waits(monkeypatch):
    work, session, _ = client(monkeypatch, 1000)
    response = await work.jobs(request("respond-async"), JOB)
    assert response.status == 202 and session.asked == 1
    assert response.headers["Preference-Applied"] == "respond-async"
