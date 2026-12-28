"""The three public job-board APIs: where to read them and how to parse them.

Every parser takes the API's own JSON for one job and returns a Job. No network here.
"""

import re
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from .models import Job

Raw = dict[str, Any]


def _clean(values: list[str | None]) -> list[str]:
    """Trim, drop blanks and repeats, keep the order."""
    return list(dict.fromkeys(v.strip() for v in values if v and v.strip()))


def _iso(value: str | None) -> datetime | None:
    return datetime.fromisoformat(value) if value else None


def parse_greenhouse(raw: Raw) -> Job:
    location = (raw.get("location") or {}).get("name") or ""
    departments = [d.get("name") for d in raw.get("departments") or []]
    return Job(
        external_id=str(raw["id"]),
        title=raw["title"].strip(),
        url=raw["absolute_url"],
        locations=_clean(re.split(r"[;|]", location)),
        department=next(iter(_clean(departments)), None),
        # Greenhouse has no remote field, so this is read from the location text.
        remote=bool(re.search(r"\bremote\b", location, re.I)) and "hybrid" not in location.lower(),
        posted_at=_iso(raw.get("first_published")),
        raw=raw,
    )


def parse_lever(raw: Raw) -> Job:
    categories = raw.get("categories") or {}
    created = raw.get("createdAt")
    return Job(
        external_id=raw["id"],
        title=raw["text"].strip(),
        url=raw["hostedUrl"],
        locations=_clean([categories.get("location"), *(categories.get("allLocations") or [])]),
        department=categories.get("department") or categories.get("team"),
        remote=raw.get("workplaceType") == "remote",
        # Lever gives the creation time in milliseconds, not the publication time.
        posted_at=datetime.fromtimestamp(created / 1000, UTC) if created else None,
        raw=raw,
    )


def parse_ashby(raw: Raw) -> Job:
    secondary = [s.get("location") for s in raw.get("secondaryLocations") or []]
    # Ashby also sets isRemote on hybrid jobs, so workplaceType wins when it is filled in.
    workplace = raw.get("workplaceType")
    return Job(
        external_id=raw["id"],
        title=raw["title"].strip(),
        url=raw["jobUrl"],
        locations=_clean([raw.get("location"), *secondary]),
        department=raw.get("department") or raw.get("team"),
        remote=workplace == "Remote" if workplace else bool(raw.get("isRemote")),
        posted_at=_iso(raw.get("publishedAt")),
        raw=raw,
    )


@dataclass(frozen=True)
class Source:
    url: str
    parse: Callable[[Raw], Job]
    delay: float  # seconds between requests to this API
    page_size: int | None = None

    def items(self, payload: Any) -> list[Raw]:
        """The published jobs in one response. Raises if the shape is not the expected one."""
        jobs = payload if isinstance(payload, list) else payload["jobs"]
        return [job for job in jobs if job.get("isListed", True)]


SOURCES = {
    # content=true is what adds departments to the response.
    "greenhouse": Source(
        "https://boards-api.greenhouse.io/v1/boards/{slug}/jobs?content=true",
        parse_greenhouse,
        delay=0.5,
    ),
    # Lever's robots.txt asks for one second between requests.
    "lever": Source(
        "https://api.lever.co/v0/postings/{slug}?mode=json",
        parse_lever,
        delay=1.0,
        page_size=100,
    ),
    "ashby": Source(
        "https://api.ashbyhq.com/posting-api/job-board/{slug}",
        parse_ashby,
        delay=0.5,
    ),
}
