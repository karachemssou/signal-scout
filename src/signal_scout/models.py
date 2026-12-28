from dataclasses import dataclass, field
from datetime import datetime
from typing import Any


@dataclass(frozen=True)
class Board:
    """One line of companies.csv: a company's job board on one ATS."""

    name: str
    domain: str
    ats: str
    slug: str

    @property
    def key(self) -> str:
        return f"{self.ats}:{self.slug}"


@dataclass
class Job:
    external_id: str
    title: str
    url: str
    locations: list[str]
    department: str | None
    remote: bool
    posted_at: datetime | None
    raw: dict[str, Any] | None
    categories: list[str] = field(default_factory=list)


@dataclass
class BoardResult:
    """Every open job on a board, or the reason it could not be read."""

    board: Board
    jobs: list[Job] = field(default_factory=list)
    error: str | None = None
