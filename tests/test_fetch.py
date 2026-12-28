import httpx
import pytest

from signal_scout.fetch import ATTEMPTS, fetch_board, get_json
from signal_scout.models import Board


def client_for(*responses):
    """A client that gives these responses in order and records the requested URLs."""
    queue = list(responses)
    urls = []

    def handler(request):
        urls.append(str(request.url))
        item = queue.pop(0)
        if isinstance(item, Exception):
            raise item
        return item

    return httpx.Client(transport=httpx.MockTransport(handler)), urls


def test_retries_then_succeeds_and_respects_retry_after():
    waits = []
    client, urls = client_for(
        httpx.Response(429, headers={"Retry-After": "7"}),
        httpx.Response(503),
        httpx.ConnectError("down"),
        httpx.Response(200, json={"jobs": []}),
    )
    assert get_json(client, "https://api.test/x", waits.append) == {"jobs": []}
    assert len(urls) == 4
    assert waits[0] == 7


def test_gives_up_after_the_last_attempt():
    client, urls = client_for(*[httpx.Response(500)] * ATTEMPTS)
    with pytest.raises(RuntimeError, match="HTTP 500"):
        get_json(client, "https://api.test/x", lambda _: None)
    assert len(urls) == ATTEMPTS


def test_missing_board_is_reported_without_retry(matcher):
    client, urls = client_for(httpx.Response(404))
    board = Board("Acme", "acme.com", "ashby", "acme")
    result = fetch_board(client, board, matcher, lambda _: None)
    assert result.error == "HTTP 404"
    assert len(urls) == 1


def lever_job(number):
    return {"id": f"{number}", "text": "GTM Engineer", "hostedUrl": "u", "createdAt": 1}


def test_lever_reads_every_page_and_ignores_repeats(matcher):
    first = [lever_job(n) for n in range(100)]
    second = [lever_job(99), lever_job(100)]  # a job moved to page 2 while we were reading
    client, urls = client_for(httpx.Response(200, json=first), httpx.Response(200, json=second))
    board = Board("Acme", "acme.com", "lever", "acme")
    result = fetch_board(client, board, matcher, lambda _: None)
    assert result.error is None
    assert len(result.jobs) == 101
    assert "skip=100" in urls[1]
