import pytest

from tests.test_tools import call_error

pytestmark = pytest.mark.anyio

FORMAT = "must be a date in YYYY-MM-DD format, such as 2026-12-31."


@pytest.mark.parametrize(
    "tool,arguments,message",
    [
        ("find_watched_films", {"watched_since": "01/12/2026"}, f"watched_since {FORMAT}"),
        ("find_watched_films", {"watched_until": "1 Dec 2026"}, f"watched_until {FORMAT}"),
        ("find_watched_films", {"watched_since": ""}, f"watched_since {FORMAT}"),
        # These would otherwise be read as seconds since 1970.
        ("find_watched_films", {"watched_since": "20261201"}, f"watched_since {FORMAT}"),
        ("find_watched_films", {"watched_since": 20261201}, f"watched_since {FORMAT}"),
        (
            "find_watched_films",
            {"watched_since": "2026-02-30"},
            "watched_since is not a real date. Check the month and day.",
        ),
        (
            "find_watched_films",
            {"watched_since": "01/12/2026", "limit": 500},
            f"watched_since {FORMAT} limit must be less than or equal to 100.",
        ),
        ("log_film", {"tmdb_id": 603, "watched_on": "01/12/2026"}, f"watched_on {FORMAT}"),
        ("update_film", {"movie_id": 1, "watched_on": "01/12/2026"}, f"watched_on {FORMAT}"),
        ("log_film", {"tmdb_id": 0}, "tmdb_id must be greater than or equal to 1."),
        ("log_film", {}, "tmdb_id is required."),
    ],
)
async def test_bad_input_is_explained(mcp_client, screened, tool, arguments, message):
    assert await call_error(mcp_client, tool, **arguments) == message
    assert screened.movies == []


async def test_date_fields_show_their_format(mcp_client):
    async with mcp_client() as client:
        tools = {tool.name: tool for tool in (await client.list_tools()).tools}
    for tool, field in [
        ("find_watched_films", "watched_since"),
        ("find_watched_films", "watched_until"),
        ("log_film", "watched_on"),
        ("update_film", "watched_on"),
    ]:
        schema = tools[tool].input_schema["properties"][field]
        assert {"type": "string", "format": "date"} in schema["anyOf"]
        assert "YYYY-MM-DD" in schema["description"]
