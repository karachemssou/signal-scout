"""Read companies.csv and group its boards into companies."""

import csv
from pathlib import Path

from .models import Board
from .normalize import normalize_domain, normalize_name
from .sources import SOURCES


def load_seed(path: Path) -> list[Board]:
    boards: list[Board] = []
    seen: set[str] = set()
    with path.open(encoding="utf-8", newline="") as handle:
        for line, row in enumerate(csv.DictReader(handle), start=2):
            try:
                board = Board(
                    name=row["name"].strip(),
                    domain=normalize_domain(row["domain"]),
                    ats=row["ats"].strip().lower(),
                    slug=row["board_slug"].strip(),
                )
            except ValueError as error:
                raise ValueError(f"{path.name} line {line}: {error}") from None
            if not board.name or not board.slug or board.ats not in SOURCES:
                raise ValueError(f"{path.name} line {line}: missing value or unknown ats")
            if board.key in seen:
                raise ValueError(f"{path.name} line {line}: {board.key} is listed twice")
            seen.add(board.key)
            boards.append(board)
    return boards


def group_by_company(boards: list[Board]) -> dict[str, list[Board]]:
    """One entry per company. The domain is the identity, whatever name each board uses."""
    companies: dict[str, list[Board]] = {}
    for board in boards:
        companies.setdefault(board.domain, []).append(board)
    return companies


def possible_duplicates(boards: list[Board]) -> dict[str, set[str]]:
    """Same name, different domains. Reported, never merged: they are often two companies
    (Knock the notifications API and Knock the mortgage lender, for example)."""
    domains: dict[str, set[str]] = {}
    for board in boards:
        domains.setdefault(normalize_name(board.name), set()).add(board.domain)
    return {name: found for name, found in domains.items() if len(found) > 1}
