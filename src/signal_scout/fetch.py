"""Read boards politely: one request at a time per API, with retries."""

import logging
import random
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from typing import Any

import httpx

from .matching import TitleMatcher
from .models import Board, BoardResult
from .sources import SOURCES

log = logging.getLogger(__name__)

ATTEMPTS = 4
MAX_WAIT = 60.0
USER_AGENT = "signal-scout/0.1 (reads public job-board APIs once a day)"


def make_client() -> httpx.Client:
    return httpx.Client(headers={"User-Agent": USER_AGENT}, timeout=httpx.Timeout(60, connect=15))


def _wait_time(attempt: int, response: httpx.Response | None) -> float:
    retry_after = response.headers.get("Retry-After", "") if response is not None else ""
    if retry_after.isdigit():
        return min(float(retry_after), MAX_WAIT)
    return min(2.0**attempt + random.random(), MAX_WAIT)


def get_json(client: httpx.Client, url: str, sleep: Callable[[float], None] = time.sleep) -> Any:
    """GET with retries on network errors, 429 and 5xx. Other errors, like 404, fail at once."""
    for attempt in range(1, ATTEMPTS + 1):
        response = None
        try:
            response = client.get(url)
            if response.status_code != 429 and response.status_code < 500:
                response.raise_for_status()
                return response.json()
            problem = f"HTTP {response.status_code}"
        except httpx.TransportError as error:
            problem = type(error).__name__
        if attempt < ATTEMPTS:
            wait = _wait_time(attempt, response)
            log.warning("%s for %s, retrying in %.0fs", problem, url, wait)
            sleep(wait)
    raise RuntimeError(f"{problem} after {ATTEMPTS} attempts")


def fetch_board(
    client: httpx.Client,
    board: Board,
    matcher: TitleMatcher,
    sleep: Callable[[float], None] = time.sleep,
) -> BoardResult:
    """Read one board. A failure is returned, not raised, so the other boards still run."""
    source = SOURCES[board.ats]
    url = source.url.format(slug=board.slug)
    jobs = {}
    try:
        skip = 0
        while True:
            page = f"&skip={skip}&limit={source.page_size}" if source.page_size else ""
            items = source.items(get_json(client, url + page, sleep))
            for raw in items:
                job = source.parse(raw)
                job.categories = matcher.match(job.title)
                if not job.categories:
                    job.raw = None  # only matching jobs are stored, so free the memory
                jobs[job.external_id] = job
            sleep(source.delay)
            if not source.page_size or len(items) < source.page_size:
                break
            skip += source.page_size
    except httpx.HTTPStatusError as error:
        return BoardResult(board, error=f"HTTP {error.response.status_code}")
    except Exception as error:  # an unexpected response shape must not stop the run
        return BoardResult(board, error=f"{type(error).__name__}: {error}"[:300])
    return BoardResult(board, jobs=list(jobs.values()))


def fetch_all(boards: list[Board], matcher: TitleMatcher) -> list[BoardResult]:
    """The three APIs run side by side. Within each one, boards are read one by one."""

    def one_api(ats: str) -> list[BoardResult]:
        with make_client() as client:
            return [fetch_board(client, b, matcher) for b in boards if b.ats == ats]

    with ThreadPoolExecutor(max_workers=len(SOURCES)) as pool:
        return [result for results in pool.map(one_api, SOURCES) for result in results]
