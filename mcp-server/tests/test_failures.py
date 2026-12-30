import asyncio
import time

import httpx
import pytest

from screened_mcp import client as client_module
from screened_mcp.client import ScreenedClient, ScreenedError
from tests.conftest import KEY
from tests.test_tools import call, call_error

pytestmark = pytest.mark.anyio

MOVIES = "/api/movies"
HTML = httpx.Response(200, text="<html></html>")
BAD_GATEWAY = httpx.Response(502, text="Bad gateway")


@pytest.mark.parametrize("failure", [httpx.ConnectError, httpx.ConnectTimeout, httpx.RemoteProtocolError])
async def test_reads_are_retried_once(mcp_client, screened, failure):
    screened.add("Alien")
    screened.fail("GET", MOVIES, failure)
    result = await call(mcp_client, "find_watched_films", query="alien")
    assert result["total_matches"] == 1
    assert screened.count("GET", MOVIES) == 2


@pytest.mark.parametrize(
    "failure,message,attempts",
    [
        (httpx.ConnectError, "can't be reached", 2),
        (httpx.ReadTimeout, "can't be reached", 1),
        (BAD_GATEWAY, "HTTP 502", 1),
        (HTML, "unexpected reply", 1),
    ],
)
async def test_failed_reads_are_explained(mcp_client, screened, failure, message, attempts):
    screened.fail("GET", MOVIES, failure, times=2)
    assert message in await call_error(mcp_client, "find_watched_films")
    assert screened.count("GET", MOVIES) == attempts


@pytest.mark.parametrize(
    "failure", [httpx.ReadTimeout, httpx.ReadError, httpx.RemoteProtocolError, BAD_GATEWAY, HTML]
)
async def test_unconfirmed_rewatch_is_not_retried_and_says_to_check(mcp_client, screened, failure):
    screened.add("The Matrix", "2020-01-01", tmdb_id=603)
    screened.fail("POST", MOVIES, failure, after_saving=True)
    error = await call_error(mcp_client, "log_film", tmdb_id=603, allow_duplicate=True)
    assert "may or may not have been saved" in error
    assert "find_watched_films" in error
    assert screened.count("POST", MOVIES) == 1
    assert len(screened.movies) == 2


async def test_unconfirmed_update_says_to_check(mcp_client, screened):
    screened.add("Alien")
    screened.fail("PATCH", f"{MOVIES}/1", httpx.ReadTimeout)
    error = await call_error(mcp_client, "update_film", movie_id=1, watched_on="2024-01-01")
    assert "may or may not have been saved" in error
    assert screened.count("PATCH", f"{MOVIES}/1") == 1


@pytest.mark.parametrize("failure", [httpx.ConnectError, httpx.ConnectTimeout])
async def test_save_that_never_reached_screened_is_a_plain_outage(mcp_client, screened, failure):
    screened.fail("POST", MOVIES, failure)
    error = await call_error(mcp_client, "log_film", tmdb_id=603)
    assert "can't be reached" in error
    assert screened.count("POST", MOVIES) == 1
    assert screened.movies == []


async def test_server_that_never_answers_times_out(monkeypatch):
    monkeypatch.setattr(client_module, "TIMEOUT", httpx.Timeout(0.2))

    async def never_answer(reader, writer):
        try:
            await reader.read()  # Returns once the client gives up.
        finally:
            writer.close()

    server = await asyncio.start_server(never_answer, "127.0.0.1", 0)
    async with server:
        port = server.sockets[0].getsockname()[1]
        started = time.monotonic()
        with pytest.raises(ScreenedError, match="can't be reached"):
            await ScreenedClient(f"http://127.0.0.1:{port}").check_key(KEY)
        assert 0.2 <= time.monotonic() - started < 2
