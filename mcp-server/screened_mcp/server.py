from collections.abc import Iterator
from contextlib import contextmanager
from datetime import date, datetime
from typing import Annotated, Any

from mcp.server import MCPServer
from mcp.server.mcpserver import Context
from mcp.server.mcpserver.exceptions import ToolError
from mcp.server.transport_security import TransportSecuritySettings
from mcp.types import ToolAnnotations
from pydantic import Field
from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import JSONResponse

from screened_mcp.auth import ApiKeyMiddleware, get_api_key
from screened_mcp.client import ScreenedClient, ScreenedError
from screened_mcp.config import Settings, get_settings
from screened_mcp.films import Film, FilmCandidate, LogResult, WatchedFilms, find_films
from screened_mcp.inputs import IsoDate, ReadableMCPServer

INSTRUCTIONS = """\
Screened is the user's personal log of films they have watched.

To check whether they have seen a film, call find_watched_films. An entry without a watched_on
date was watched on an unknown date: say so, and don't use logged_at as the watched date.

To log a film, call search_films first and pass the tmdb_id of the right match to log_film. If
several matches are plausible, ask the user which one they mean.
"""

MAX_CANDIDATES = 10

MovieId = Annotated[int, Field(ge=1, description="movie_id from find_watched_films.")]
TmdbId = Annotated[int, Field(ge=1, description="tmdb_id from search_films.")]


@contextmanager
def tool_errors() -> Iterator[None]:
    """Let the model read Screened API failures."""
    try:
        yield
    except ScreenedError as exc:
        raise ToolError(str(exc)) from exc


def api_key_from(ctx: Context) -> str:
    # The middleware has already checked this key, and Screened checks it again on each call.
    api_key = get_api_key((ctx.headers or {}).get("authorization"))
    if api_key is None:
        raise ToolError("No Screened API key was sent with this request.")
    return api_key


def release_year(movie: dict[str, Any]) -> int | None:
    release_date = movie.get("release_date")
    return int(release_date[:4]) if release_date else None


def film_fields(details: dict[str, Any]) -> dict[str, Any]:
    fields = {
        "tmdb_id": details["id"],
        "title": details["title"],
        "poster_path": details.get("poster_path"),
    }
    if year := release_year(details):
        fields["year"] = year
    return fields


def create_mcp(client: ScreenedClient, settings: Settings) -> MCPServer:
    mcp = ReadableMCPServer("Screened", instructions=INSTRUCTIONS)

    def today() -> date:
        return datetime.now(settings.mcp_timezone).date()

    def check_not_future(watched_on: date | None) -> None:
        if watched_on and watched_on > today():
            raise ToolError(f"watched_on can't be in the future. Today is {today()}.")

    @mcp.tool(annotations=ToolAnnotations(read_only_hint=True, open_world_hint=False))
    async def find_watched_films(
        ctx: Context,
        query: Annotated[
            str | None, Field(description="Part of a title. Leave out to list every film.")
        ] = None,
        watched_since: Annotated[
            IsoDate | None, Field(description="Earliest watched date, as YYYY-MM-DD.")
        ] = None,
        watched_until: Annotated[
            IsoDate | None, Field(description="Latest watched date, as YYYY-MM-DD.")
        ] = None,
        limit: Annotated[int, Field(ge=1, le=100)] = 20,
    ) -> WatchedFilms:
        """Find films in the user's watched log, most recently watched first.

        Use this to answer "have I seen X?" or "what did I watch lately?". To check one film,
        search by title without dates, then compare watched_on with today. If nothing matches,
        try a shorter part of the title before saying the user hasn't seen it.
        """
        api_key = api_key_from(ctx)
        with tool_errors():
            movies = await client.list_movies(api_key)
        return find_films(movies, today(), query, watched_since, watched_until, limit)

    @mcp.tool(annotations=ToolAnnotations(read_only_hint=True, open_world_hint=True))
    async def search_films(
        ctx: Context,
        title: Annotated[str, Field(min_length=1)],
        year: Annotated[int | None, Field(description="Release year, if known.")] = None,
    ) -> list[FilmCandidate]:
        """Search TMDB for a film to get the tmdb_id that log_film and update_film need.

        This searches all films, not the user's log.
        """
        api_key = api_key_from(ctx)
        with tool_errors():
            results = await client.search_tmdb(api_key, title, year)
        return [
            FilmCandidate(
                tmdb_id=result["id"],
                title=result["title"],
                year=release_year(result),
                overview=result.get("overview"),
            )
            for result in results[:MAX_CANDIDATES]
        ]

    @mcp.tool(
        annotations=ToolAnnotations(
            read_only_hint=False,
            destructive_hint=False,
            idempotent_hint=False,
            open_world_hint=False,
        )
    )
    async def log_film(
        ctx: Context,
        tmdb_id: TmdbId,
        watched_on: Annotated[
            IsoDate | None, Field(description="Date watched, as YYYY-MM-DD. Defaults to today.")
        ] = None,
        date_unknown: Annotated[
            bool, Field(description="Log the film without a date, if the user doesn't know it.")
        ] = False,
        allow_duplicate: Annotated[
            bool, Field(description="Set only when the user says this was a rewatch.")
        ] = False,
    ) -> LogResult:
        """Add a film to the user's watched log.

        If the film is already logged, nothing is added and the existing entries are returned.
        Ask the user whether it was a rewatch before calling again with allow_duplicate.
        """
        if date_unknown and watched_on:
            raise ToolError("Pass either watched_on or date_unknown, not both.")
        check_not_future(watched_on)

        api_key = api_key_from(ctx)
        with tool_errors():
            movies = await client.list_movies(api_key)
            existing = [Film.from_api(movie) for movie in movies if movie["tmdb_id"] == tmdb_id]
            if existing and not allow_duplicate:
                return LogResult(
                    logged=False,
                    message="Already in the log, so nothing was added.",
                    film=None,
                    existing_entries=existing,
                )

            details = await client.get_tmdb_movie(api_key, tmdb_id)
            watched = None if date_unknown else watched_on or today()
            created = await client.create_movie(
                api_key,
                {
                    "year": today().year,  # Used only if TMDB has no release date.
                    **film_fields(details),
                    "watched_on": watched.isoformat() if watched else None,
                },
            )
        return LogResult(
            logged=True,
            message="Added to the log.",
            film=Film.from_api(created),
            existing_entries=existing,
        )

    @mcp.tool(
        annotations=ToolAnnotations(
            read_only_hint=False,
            destructive_hint=True,
            idempotent_hint=True,
            open_world_hint=False,
        )
    )
    async def update_film(
        ctx: Context,
        movie_id: MovieId,
        watched_on: Annotated[
            IsoDate | None, Field(description="Corrected watched date, as YYYY-MM-DD.")
        ] = None,
        clear_watched_on: Annotated[
            bool, Field(description="Remove the watched date, making it unknown.")
        ] = False,
        tmdb_id: Annotated[
            int | None,
            Field(
                ge=1,
                description=(
                    "Correct film, from search_films, if the entry is the wrong film. Also "
                    "replaces its title, year and poster."
                ),
            ),
        ] = None,
    ) -> Film:
        """Correct an existing entry: its watched date, or which film it is.

        This overwrites the entry. To record a rewatch, use log_film instead.
        """
        if clear_watched_on and watched_on:
            raise ToolError("Pass either watched_on or clear_watched_on, not both.")
        if not (watched_on or clear_watched_on or tmdb_id):
            raise ToolError("Nothing to change. Pass watched_on, clear_watched_on or tmdb_id.")
        check_not_future(watched_on)

        api_key = api_key_from(ctx)
        changes: dict[str, Any] = {}
        if watched_on or clear_watched_on:
            changes["watched_on"] = watched_on.isoformat() if watched_on else None
        with tool_errors():
            if tmdb_id:
                details = await client.get_tmdb_movie(api_key, tmdb_id)
                changes.update(film_fields(details))
            return Film.from_api(await client.update_movie(api_key, movie_id, changes))

    @mcp.custom_route("/health", methods=["GET"])
    async def health(request: Request) -> JSONResponse:
        return JSONResponse({"status": "ok"})

    return mcp


def create_app(client: ScreenedClient, settings: Settings) -> Starlette:
    app = create_mcp(client, settings).streamable_http_app(
        stateless_http=True,
        json_response=True,
        transport_security=TransportSecuritySettings(allowed_hosts=settings.allowed_hosts),
    )
    app.add_middleware(ApiKeyMiddleware, client=client)
    return app


app = create_app(ScreenedClient(get_settings().screened_api_url), get_settings())
