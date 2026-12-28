"""Command line: `signal-scout run`, `signal-scout run --dry-run`, `signal-scout report`."""

import argparse
import logging
import os
import sys
from collections import Counter
from pathlib import Path

import psycopg

from . import pipeline
from .fetch import fetch_all
from .matching import TitleMatcher
from .seed import load_seed

ROOT = Path(__file__).resolve().parents[2]


def connect() -> psycopg.Connection:
    # prepare_threshold=None keeps this working behind Supabase's connection pooler.
    return psycopg.connect(os.environ["SUPABASE_DB_URL"], prepare_threshold=None)


def print_counts(counts: Counter) -> None:
    for name, value in counts.items():
        print(f"{name:20} {value}")


def dry_run(boards, matcher) -> int:
    """Fetch and match for real, but write nothing."""
    results = fetch_all(boards, matcher)
    counts, errors = pipeline.summarize(results)
    print_counts(counts)
    hiring = Counter(r.board.name for r in results for job in r.jobs if job.categories)
    print(f"{'companies_hiring':20} {len(hiring)}")
    for name, roles in hiring.most_common(10):
        print(f"  {roles:3}  {name}")
    for error in errors:
        print("error:", error["board"], error["error"])
    return int(pipeline.run_status(len(boards), counts["boards_failed"], errors) == "failed")


def main() -> int:
    parser = argparse.ArgumentParser(prog="signal-scout", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    run = commands.add_parser("run", help="fetch every board and save the GTM jobs")
    run.add_argument("--dry-run", action="store_true", help="fetch and print, no database")
    commands.add_parser("report", help="print the numbers of the latest run")
    args = parser.parse_args()
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(message)s")

    if not getattr(args, "dry_run", False) and not os.environ.get("SUPABASE_DB_URL"):
        print("SUPABASE_DB_URL is not set. Use --dry-run to try it without a database.")
        return 2

    try:
        if args.command == "report":
            with connect() as conn:
                for _, metric, value in conn.execute((ROOT / "sql/report.sql").read_text("utf-8")):
                    print(f"{metric:40} {value}")
            return 0

        boards = load_seed(ROOT / "companies.csv")
        matcher = TitleMatcher.from_file(ROOT / "config/match_rules.yaml")
        if args.dry_run:
            return dry_run(boards, matcher)
        status, counts, errors = pipeline.run(connect, boards, matcher)
    except psycopg.OperationalError as error:
        # The message can contain the host and user name, and public repos have public logs.
        print(f"Database connection problem ({type(error).__name__}). Check SUPABASE_DB_URL.")
        return 1
    print_counts(counts)
    for error in errors:
        print("error:", error["board"], error["error"])
    print("status:", status)
    return int(status == "failed")


if __name__ == "__main__":
    sys.exit(main())
