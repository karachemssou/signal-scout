"""One daily run: fetch every board, then save company by company."""

import logging
from collections import Counter
from collections.abc import Callable

import psycopg

from . import store
from .fetch import fetch_all
from .matching import TitleMatcher
from .models import Board, BoardResult
from .seed import group_by_company, possible_duplicates

log = logging.getLogger(__name__)

# Above this share of failed boards the run counts as failed, and GitHub sends an email.
MAX_FAILED_SHARE = 0.2


def summarize(results: list[BoardResult]) -> tuple[Counter, list[dict]]:
    good = [r for r in results if r.error is None]
    counts = Counter(
        boards_failed=len(results) - len(good),
        companies_scanned=len({r.board.domain for r in good}),
        jobs_found=sum(len(r.jobs) for r in good),
        jobs_matched=sum(bool(job.categories) for r in good for job in r.jobs),
    )
    errors = [{"board": r.board.key, "error": r.error} for r in results if r.error is not None]
    return counts, errors


def run_status(boards: int, failed: int, errors: list[dict]) -> str:
    if failed > boards * MAX_FAILED_SHARE:
        return "failed"
    return "partial" if errors else "ok"


def run(
    connect: Callable[[], psycopg.Connection],
    boards: list[Board],
    matcher: TitleMatcher,
    fetch: Callable[[list[Board], TitleMatcher], list[BoardResult]] = fetch_all,
) -> tuple[str, Counter, list[dict]]:
    for name, domains in possible_duplicates(boards).items():
        log.warning("same name, different domains, not merged: %s %s", name, sorted(domains))

    # Two short connections, so none sits idle while the boards are being read.
    with connect() as conn:
        run_id = store.start_run(conn, len(boards))

    counts: Counter = Counter()
    errors: list[dict] = []
    status = "failed"
    try:
        results = {r.board.key: r for r in fetch(boards, matcher)}
        counts, errors = summarize(list(results.values()))
        with connect() as conn:
            for domain, company_boards in group_by_company(boards).items():
                saved, warnings = store.save_company(
                    conn, domain, [results[b.key] for b in company_boards]
                )
                counts += saved
                errors += warnings
            counts["jobs_closed"] += store.close_stale(conn)
        status = run_status(len(boards), counts["boards_failed"], errors)
    except Exception as error:
        errors.append({"board": None, "error": type(error).__name__})
        raise
    finally:
        with connect() as conn:
            store.finish_run(conn, run_id, status, counts, errors)
    return status, counts, errors
