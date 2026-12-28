"""Dedupe, first without and then with a real Postgres."""

from decimal import Decimal
from pathlib import Path

import pytest

from signal_scout import pipeline
from signal_scout.models import Board, BoardResult, Job
from signal_scout.seed import group_by_company, load_seed, possible_duplicates
from signal_scout.store import close_stale

ROOT = Path(__file__).resolve().parents[1]

ASHBY = Board("Acme", "acme.com", "ashby", "acme")
LEVER = Board("Acme, Inc.", "acme.com", "lever", "acme-inc")


def job(external_id, title="GTM Engineer", remote=False, department="Sales"):
    return Job(
        external_id, title, "https://x.test", ["Paris"], department, remote, None, {"t": title}
    )


def write_seed(tmp_path, *lines):
    path = tmp_path / "companies.csv"
    path.write_text("\n".join(["name,domain,ats,board_slug", *lines]), "utf-8")
    return path


def test_two_boards_and_two_names_are_one_company(tmp_path):
    path = write_seed(
        tmp_path, "Acme,acme.com,ashby,acme", '"Acme, Inc.",https://www.acme.com/,lever,acme-inc'
    )
    companies = group_by_company(load_seed(path))
    assert list(companies) == ["acme.com"]
    assert [b.key for b in companies["acme.com"]] == ["ashby:acme", "lever:acme-inc"]


def test_same_name_on_two_domains_is_flagged_not_merged():
    boards = [
        Board("Knock", "knock.app", "ashby", "a"),
        Board("Knock Inc", "knock.com", "lever", "b"),
    ]
    assert len(group_by_company(boards)) == 2
    assert possible_duplicates(boards) == {"knock": {"knock.app", "knock.com"}}


@pytest.mark.parametrize(
    "line",
    ["Acme,,ashby,acme", "Acme,acme.com,workday,acme", "Acme,acme.com,ashby,"],
)
def test_bad_seed_line_is_refused(tmp_path, line):
    with pytest.raises(ValueError, match="line 2"):
        load_seed(write_seed(tmp_path, line))


def test_same_board_twice_is_refused(tmp_path):
    line = "Acme,acme.com,ashby,acme"
    with pytest.raises(ValueError, match="listed twice"):
        load_seed(write_seed(tmp_path, line, line))


def test_the_real_seed_file_is_valid():
    boards = load_seed(ROOT / "companies.csv")
    assert len(boards) >= 150
    assert possible_duplicates(boards) == {}


# --- with a database ---


@pytest.fixture
def run(connect, matcher):
    """Run the pipeline with given jobs per board. A string instead of jobs is an error."""

    def run_once(found):
        def fake_fetch(boards, matcher):
            results = []
            for board in boards:
                value = found[board]
                if isinstance(value, str):
                    results.append(BoardResult(board, error=value))
                    continue
                for item in value:
                    item.categories = matcher.match(item.title)
                results.append(BoardResult(board, jobs=value))
            return results

        return pipeline.run(connect, list(found), matcher, fetch=fake_fetch)

    return run_once


@pytest.fixture
def query(connect):
    def fetch(sql):
        with connect() as conn:
            return conn.execute(sql).fetchall()

    return fetch


def test_one_company_row_for_two_boards(run, query):
    run({ASHBY: [job("1", remote=True)], LEVER: [job("1"), job("2", "Cook", department="Food")]})
    assert query("select domain, name, aliases, open_roles, remote_share from companies") == [
        ("acme.com", "Acme", ["Acme", "Acme, Inc."], 3, Decimal("0.333"))
    ]
    # The same id on two different boards is two jobs. The cook is counted but not stored.
    assert query("select source, external_id from jobs order by source") == [
        ("ashby", "1"),
        ("lever", "1"),
    ]
    assert query("select departments from companies") == [({"Sales": 2, "Food": 1},)]


def test_job_seen_again_updates_last_seen(run, query):
    run({ASHBY: [job("1")]})
    before = query("select id, first_seen, last_seen from jobs")[0]
    _, counts, _ = run({ASHBY: [job("1", "Senior GTM Engineer")]})
    [after] = query("select id, first_seen, last_seen, title from jobs")
    assert after[:2] == before[:2]
    assert after[2] > before[2]
    assert after[3] == "Senior GTM Engineer"
    assert counts["jobs_new"] == 0


def test_missing_job_is_closed_then_reopened(run, query):
    run({ASHBY: [job("1"), job("2")]})
    _, counts, _ = run({ASHBY: [job("2")]})
    assert counts["jobs_closed"] == 1
    status = "select external_id, status, closed_at is not null from jobs order by 1"
    assert query(status) == [("1", "closed", True), ("2", "open", False)]
    _, counts, _ = run({ASHBY: [job("1"), job("2")]})
    assert (counts["jobs_reopened"], counts["jobs_new"]) == (1, 0)
    assert query(status) == [("1", "open", False), ("2", "open", False)]


def test_failed_board_closes_nothing_and_keeps_the_old_totals(run, query):
    run({ASHBY: [job("1")], LEVER: [job("2")]})
    status, counts, errors = run({ASHBY: "HTTP 500", LEVER: [job("2")]})
    assert status == "failed"  # 1 of 2 boards is over the limit
    assert counts["jobs_closed"] == 0
    assert errors == [{"board": "ashby:acme", "error": "HTTP 500"}]
    assert query("select count(*) from jobs where status = 'open'") == [(2,)]
    assert query("select open_roles from companies") == [(2,)]


def test_suddenly_empty_board_is_flagged_and_closed_only_when_stale(run, query, connect):
    run({ASHBY: [job("1"), job("2"), job("3")]})
    status, counts, _ = run({ASHBY: []})
    assert (status, counts["jobs_closed"]) == ("partial", 0)
    with connect() as conn:
        conn.execute("update jobs set last_seen = now() - interval '8 days'")
        assert close_stale(conn) == 3


def test_runs_table_and_report(run, query):
    run({ASHBY: [job("1"), job("2", "Cook")], LEVER: [job("3")]})
    assert query(
        "select status, companies_scanned, jobs_found, jobs_matched, jobs_new, errors,"
        " finished_at > started_at from runs"
    ) == [("ok", 1, 3, 2, 2, [], True)]
    report = query((ROOT / "sql/report.sql").read_text("utf-8"))
    assert [row[1:] for row in report] == [
        ("Companies scanned", 1),
        ("Jobs found", 3),
        ("Open GTM jobs", 2),
        ("Companies hiring for GTM", 1),
        ("Top 1: Acme", 2),
    ]


def test_a_crash_is_logged_in_runs(connect, matcher, query):
    def broken(boards, matcher):
        raise ZeroDivisionError

    with pytest.raises(ZeroDivisionError):
        pipeline.run(connect, [ASHBY], matcher, fetch=broken)
    assert query("select status, errors from runs") == [
        ("failed", [{"board": None, "error": "ZeroDivisionError"}])
    ]


def test_init_sql_can_run_twice(connect):
    with connect() as conn:
        conn.execute((ROOT / "sql/001_init.sql").read_text("utf-8"))
