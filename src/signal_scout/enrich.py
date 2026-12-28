"""Light enrichment: only facts already present in the job-board responses."""

from collections import Counter
from dataclasses import dataclass

from .models import Job

# TODO(paid enrichment): company size, funding, tech stack and contacts need a paid provider.
# Not started on purpose. Agree on the provider and its cost before adding it here.


@dataclass(frozen=True)
class Enrichment:
    open_roles: int
    departments: dict[str, int]
    locations: dict[str, int]
    remote_share: float | None


def enrich(jobs: list[Job]) -> Enrichment:
    """Summarize all open jobs of one company, not only the GTM ones."""
    departments = Counter(job.department.strip() for job in jobs if job.department)
    locations = Counter(place for job in jobs for place in job.locations)
    return Enrichment(
        open_roles=len(jobs),
        departments=dict(departments.most_common()),
        locations=dict(locations.most_common()),
        remote_share=round(sum(job.remote for job in jobs) / len(jobs), 3) if jobs else None,
    )
