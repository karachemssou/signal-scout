"""One test per API, on real responses saved in December 2026 with descriptions removed."""

import json
from datetime import UTC, datetime
from pathlib import Path

import pytest

from signal_scout.sources import SOURCES

FIXTURES = Path(__file__).parent / "fixtures"


def parse(ats):
    payload = json.loads((FIXTURES / f"{ats}.json").read_text("utf-8"))
    source = SOURCES[ats]
    return [source.parse(raw) for raw in source.items(payload)]


def test_greenhouse():
    job, other = parse("greenhouse")
    assert job.external_id == "8334550"
    assert job.title == "Demand Generation Manager, Startups, APAC"
    assert job.url == "https://stripe.com/jobs/search?gh_jid=8334550"
    assert job.locations == ["Singapore"]
    assert job.department == "2313 Marketing - APAC"
    assert job.remote is False
    assert job.posted_at == datetime(2026, 11, 13, 3, 52, 38, tzinfo=UTC)
    assert other.locations == ["San Francisco, CA"]  # a comma does not split a place


@pytest.mark.parametrize(
    ("location", "places", "remote"),
    [
        ("Remote - US", ["Remote - US"], True),
        ("Berlin; Remote, Germany", ["Berlin", "Remote, Germany"], True),
        ("Hybrid (2 days remote)", ["Hybrid (2 days remote)"], False),
        ("", [], False),
    ],
)
def test_greenhouse_reads_remote_from_the_location(location, places, remote):
    raw = {"id": 1, "title": "x", "absolute_url": "u", "location": {"name": location}}
    job = SOURCES["greenhouse"].parse(raw)
    assert (job.locations, job.remote) == (places, remote)


def test_lever():
    job = parse("lever")[0]
    assert job.external_id == "c9d67492-439a-4f98-b9a2-89bd3853d95d"
    assert job.title == "Account Executive, Commercial"
    assert job.url.startswith("https://jobs.lever.co/outreach/")
    assert job.locations == ["United States"]  # listed twice in the response
    assert job.department == "Sales"
    assert job.remote is True
    assert job.posted_at == datetime.fromtimestamp(1792442441.910, UTC)


def test_ashby():
    hybrid, remote = parse("ashby")
    assert hybrid.raw["isRemote"] is True
    assert hybrid.remote is False  # Ashby marks hybrid jobs as isRemote
    assert hybrid.locations == ["Toronto, ON"]
    assert hybrid.department == "Marketing"
    assert hybrid.posted_at == datetime(2026, 12, 19, 7, 4, 30, 756000, tzinfo=UTC)
    assert remote.remote is True
    assert remote.locations == ["New York, NY (HQ)", "San Francisco, CA", "Remote (US)"]


def test_ashby_unlisted_jobs_are_skipped():
    assert SOURCES["ashby"].items({"jobs": [{"id": "a", "isListed": False}]}) == []


def test_an_unexpected_response_is_an_error_not_an_empty_board():
    with pytest.raises(KeyError):
        SOURCES["greenhouse"].items({"message": "maintenance"})
