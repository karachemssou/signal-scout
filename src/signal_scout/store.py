"""All database writes. Each company is saved in its own transaction."""

import hashlib
import json
from collections import Counter
from datetime import timedelta
from typing import Any

import psycopg
from psycopg.types.json import Jsonb

from .enrich import enrich
from .models import Board, BoardResult, Job
from .normalize import normalize_name

# Jobs we could not re-check for this long are closed (dead board, or removed from the seed).
STALE_AFTER = timedelta(days=7)
# A board that had at least this many GTM jobs and suddenly lists no job at all is more likely
# broken than empty. Its jobs then wait for STALE_AFTER instead of closing the same day.
SUSPICIOUS_EMPTY = 3


def start_run(conn: psycopg.Connection, boards_total: int) -> int:
    with conn.transaction():
        row = conn.execute(
            "insert into runs (boards_total) values (%s) returning id", (boards_total,)
        ).fetchone()
    return row[0]


def finish_run(
    conn: psycopg.Connection, run_id: int, status: str, counts: Counter, errors: list[dict]
) -> None:
    with conn.transaction():
        conn.execute(
            """
            update runs set finished_at = clock_timestamp(), status = %s, boards_failed = %s,
                companies_scanned = %s, jobs_found = %s, jobs_matched = %s, jobs_new = %s,
                jobs_reopened = %s, jobs_closed = %s, errors = %s
            where id = %s
            """,
            (
                status,
                counts["boards_failed"],
                counts["companies_scanned"],
                counts["jobs_found"],
                counts["jobs_matched"],
                counts["jobs_new"],
                counts["jobs_reopened"],
                counts["jobs_closed"],
                Jsonb(errors),
                run_id,
            ),
        )


def save_company(
    conn: psycopg.Connection, domain: str, results: list[BoardResult]
) -> tuple[Counter, list[dict[str, Any]]]:
    """Save one company with the results of all its boards. Returns counts and warnings."""
    counts: Counter = Counter()
    warnings: list[dict[str, Any]] = []
    good = [r for r in results if r.error is None]
    with conn.transaction():
        company_id = _upsert_company(conn, domain, [r.board for r in results])
        for result in good:
            board_counts, suspicious = _save_board(conn, company_id, result)
            counts += board_counts
            if suspicious:
                warnings.append({"board": result.board.key, "error": "board is suddenly empty"})
        # With one board missing the totals would be wrong, so keep the previous ones.
        if len(good) == len(results) and not warnings:
            _save_enrichment(conn, company_id, [job for r in good for job in r.jobs])
    return counts, warnings


def close_stale(conn: psycopg.Connection) -> int:
    with conn.transaction():
        return conn.execute(
            """
            update jobs set status = 'closed', closed_at = now()
            where status = 'open' and last_seen < now() - %s
            """,
            (STALE_AFTER,),
        ).rowcount


def _upsert_company(conn: psycopg.Connection, domain: str, boards: list[Board]) -> int:
    name = boards[0].name
    row = conn.execute(
        """
        insert into companies (domain, name, name_normalized, aliases, boards)
        values (%s, %s, %s, %s, %s)
        on conflict (domain) do update set
            name = excluded.name,
            name_normalized = excluded.name_normalized,
            aliases = excluded.aliases,
            boards = excluded.boards,
            last_seen = now()
        returning id
        """,
        (
            domain,
            name,
            normalize_name(name),
            list(dict.fromkeys(b.name for b in boards)),
            [b.key for b in boards],
        ),
    ).fetchone()
    return row[0]


def _save_board(
    conn: psycopg.Connection, company_id: int, result: BoardResult
) -> tuple[Counter, bool]:
    board = result.board
    before = dict(
        conn.execute(
            "select external_id, status from jobs where source = %s and board_slug = %s",
            (board.ats, board.slug),
        ).fetchall()
    )
    matching = [job for job in result.jobs if job.categories]
    for job in matching:
        _upsert_job(conn, company_id, board, job)

    counts: Counter = Counter()
    counts["jobs_new"] = sum(job.external_id not in before for job in matching)
    counts["jobs_reopened"] = sum(before.get(job.external_id) == "closed" for job in matching)

    were_open = sum(status == "open" for status in before.values())
    if not result.jobs and were_open >= SUSPICIOUS_EMPTY:
        return counts, True

    counts["jobs_closed"] = conn.execute(
        """
        update jobs set status = 'closed', closed_at = now()
        where source = %s and board_slug = %s and status = 'open' and external_id <> all(%s)
        """,
        (board.ats, board.slug, [job.external_id for job in matching]),
    ).rowcount
    return counts, False


def _upsert_job(conn: psycopg.Connection, company_id: int, board: Board, job: Job) -> None:
    raw_hash = hashlib.sha256(json.dumps(job.raw, sort_keys=True).encode()).hexdigest()
    conn.execute(
        """
        insert into jobs (company_id, source, board_slug, external_id, title, categories,
            location, department, remote, posted_at, url, raw, raw_hash)
        values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        on conflict (source, board_slug, external_id) do update set
            company_id = excluded.company_id,
            title = excluded.title,
            categories = excluded.categories,
            location = excluded.location,
            department = excluded.department,
            remote = excluded.remote,
            posted_at = excluded.posted_at,
            url = excluded.url,
            -- Rewriting the same large JSON every day would waste free-tier storage.
            raw = case when jobs.raw_hash = excluded.raw_hash then jobs.raw else excluded.raw end,
            raw_hash = excluded.raw_hash,
            status = 'open',
            closed_at = null,
            last_seen = now()
        """,
        (
            company_id,
            board.ats,
            board.slug,
            job.external_id,
            job.title,
            job.categories,
            "; ".join(job.locations) or None,
            job.department,
            job.remote,
            job.posted_at,
            job.url,
            Jsonb(job.raw),
            raw_hash,
        ),
    )


def _save_enrichment(conn: psycopg.Connection, company_id: int, jobs: list[Job]) -> None:
    facts = enrich(jobs)
    conn.execute(
        """
        update companies set open_roles = %s, departments = %s, locations = %s,
            remote_share = %s, enriched_at = now()
        where id = %s
        """,
        (
            facts.open_roles,
            Jsonb(facts.departments),
            Jsonb(facts.locations),
            facts.remote_share,
            company_id,
        ),
    )
