from datetime import datetime, timedelta, timezone

import pytest

from tests.conftest import KEY

pytestmark = pytest.mark.anyio

TOKYO_TODAY = lambda: datetime.now(timezone(timedelta(hours=9))).date()  # noqa: E731


async def call(mcp_client, tool, **arguments):
    async with mcp_client() as client:
        result = await client.call_tool(tool, arguments)
    assert not result.is_error, result.content
    return result.structured_content


async def call_error(mcp_client, tool, **arguments):
    async with mcp_client() as client:
        result = await client.call_tool(tool, arguments)
    assert result.is_error
    return result.content[0].text


async def test_tools_never_offer_delete(mcp_client):
    async with mcp_client() as client:
        tools = (await client.list_tools()).tools
    assert {tool.name for tool in tools} == {
        "find_watched_films", "search_films", "log_film", "update_film"
    }


@pytest.mark.parametrize("query", ["amelie", "AMÉLIE", "le fabuleux", "fabuleux destin d'Amélie"])
async def test_title_search_ignores_case_accents_and_punctuation(mcp_client, screened, query):
    screened.add("Le Fabuleux Destin d’Amélie Poulain", "2024-05-01")
    screened.add("Alien")
    result = await call(mcp_client, "find_watched_films", query=query)
    assert result["total_matches"] == 1


@pytest.mark.parametrize("query,expected", [("spiderman", 1), ("?", 0), ("  ", 1)])
async def test_unusual_queries(mcp_client, screened, query, expected):
    screened.add("Spider-Man")
    result = await call(mcp_client, "find_watched_films", query=query)
    assert result["total_matches"] == expected


async def test_films_are_sorted_by_watched_date_with_undated_last(mcp_client, screened):
    screened.add("Undated", None, added_at="2026-01-01T00:00:00")
    screened.add("Older", "2024-01-01")
    screened.add("Newer", "2025-01-01")
    result = await call(mcp_client, "find_watched_films", limit=2)
    assert [film["title"] for film in result["films"]] == ["Newer", "Older"]
    assert result["total_matches"] == 3
    assert result["today"] == TOKYO_TODAY().isoformat()


async def test_date_filter_reports_undated_matches_separately(mcp_client, screened):
    for title, watched_on in [("A", "2024-12-31"), ("B", "2025-01-01"), ("C", "2025-02-01"), ("D", None)]:
        screened.add(title, watched_on)
    result = await call(
        mcp_client, "find_watched_films", watched_since="2025-01-01", watched_until="2025-01-31"
    )
    assert [film["title"] for film in result["films"]] == ["B"]
    assert [film["title"] for film in result["undated_matches"]] == ["D"]
    assert result["total_undated_matches"] == 1


async def test_search_films(mcp_client):
    result = await call(mcp_client, "search_films", title="matrix")
    assert [(film["tmdb_id"], film["year"]) for film in result["result"]] == [(603, 1999), (604, 2003)]


async def test_log_film_uses_tmdb_details_and_todays_date(mcp_client, screened):
    result = await call(mcp_client, "log_film", tmdb_id=603)
    assert result["logged"] is True
    assert result["film"]["title"] == "The Matrix"
    assert result["film"]["year"] == 1999
    assert result["film"]["watched_on"] == TOKYO_TODAY().isoformat()
    assert {request.headers["authorization"] for request in screened.requests} == {f"Bearer {KEY}"}


async def test_log_film_with_given_or_unknown_date(mcp_client):
    dated = await call(mcp_client, "log_film", tmdb_id=603, watched_on="2024-02-29")
    assert dated["film"]["watched_on"] == "2024-02-29"
    unknown = await call(mcp_client, "log_film", tmdb_id=999, date_unknown=True)
    assert unknown["film"]["watched_on"] is None
    assert unknown["film"]["year"] == TOKYO_TODAY().year


async def test_duplicates_need_confirmation(mcp_client, screened):
    screened.add("The Matrix", "2020-01-01", tmdb_id=603)
    first = await call(mcp_client, "log_film", tmdb_id=603)
    assert first["logged"] is False
    assert first["existing_entries"][0]["watched_on"] == "2020-01-01"
    assert len(screened.movies) == 1

    rewatch = await call(mcp_client, "log_film", tmdb_id=603, allow_duplicate=True)
    assert rewatch["logged"] is True
    assert len(screened.movies) == 2


async def test_update_date_only(mcp_client, screened):
    screened.add("The Matrix", tmdb_id=603, year=1999)
    result = await call(mcp_client, "update_film", movie_id=1, watched_on="2024-03-01")
    assert (result["title"], result["watched_on"]) == ("The Matrix", "2024-03-01")
    result = await call(mcp_client, "update_film", movie_id=1, clear_watched_on=True)
    assert result["watched_on"] is None


async def test_update_wrong_match_keeps_date(mcp_client, screened):
    screened.add("The Matrix", "2024-03-01", tmdb_id=603, year=1999)
    result = await call(mcp_client, "update_film", movie_id=1, tmdb_id=604)
    assert (result["title"], result["year"]) == ("The Matrix Reloaded", 2003)
    assert result["watched_on"] == "2024-03-01"

    result = await call(mcp_client, "update_film", movie_id=1, tmdb_id=999)
    assert (result["title"], result["year"]) == ("Unreleased", 2003)


@pytest.mark.parametrize(
    "tool,arguments,message",
    [
        ("log_film", {"tmdb_id": 603, "watched_on": "2999-01-01"}, "future"),
        ("update_film", {"movie_id": 1, "watched_on": "2999-01-01"}, "future"),
        ("log_film", {"tmdb_id": 603, "watched_on": "2024-01-01", "date_unknown": True}, "not both"),
        ("update_film", {"movie_id": 1, "watched_on": "2024-01-01", "clear_watched_on": True}, "not both"),
        ("update_film", {"movie_id": 1}, "Nothing to change"),
        ("update_film", {"movie_id": 42, "watched_on": "2024-01-01"}, "no entry"),
        ("log_film", {"tmdb_id": 12345}, "TMDB lookup failed"),
    ],
)
async def test_errors_are_readable(mcp_client, screened, tool, arguments, message):
    assert message in await call_error(mcp_client, tool, **arguments)
    assert screened.movies == []
