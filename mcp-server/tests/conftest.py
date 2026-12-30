import json
from contextlib import asynccontextmanager
from zoneinfo import ZoneInfo

import httpx
import httpx2
import pytest
from mcp import Client
from mcp.client.streamable_http import streamable_http_client

from screened_mcp.client import ScreenedClient
from screened_mcp.config import Settings
from screened_mcp.server import create_app

URL = "https://mcp.example.com"
KEY = "scr_valid"

TMDB = {
    603: {"id": 603, "title": "The Matrix", "release_date": "1999-03-31", "poster_path": "/m.jpg"},
    604: {"id": 604, "title": "The Matrix Reloaded", "release_date": "2003-05-15", "poster_path": None},
    999: {"id": 999, "title": "Unreleased", "release_date": "", "poster_path": None},
}


class FakeScreened:
    """Stands in for the Screened API."""

    def __init__(self):
        self.movies = []
        self.down = False
        self.requests = []
        self.failures = []

    def fail(self, method, path, failure, times=1, after_saving=False):
        """Answer the next matching requests with an exception type or a response."""
        self.failures += [(method, path, failure, after_saving)] * times

    def add(self, title, watched_on=None, tmdb_id=1, year=2000, added_at="2024-01-01T10:00:00"):
        movie = {
            "id": len(self.movies) + 1,
            "title": title,
            "year": year,
            "tmdb_id": tmdb_id,
            "poster_path": None,
            "watched_on": watched_on,
            "position": len(self.movies) + 1,
            "added_at": added_at,
        }
        self.movies.append(movie)
        return movie

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        for index, (method, path, failure, after_saving) in enumerate(self.failures):
            if request.method == method and request.url.path == path:
                del self.failures[index]
                if after_saving:
                    self.respond(request)
                if isinstance(failure, httpx.Response):
                    return failure
                raise failure("failed", request=request)
        return self.respond(request)

    def count(self, method, path):
        return sum(r.method == method and r.url.path == path for r in self.requests)

    def respond(self, request: httpx.Request) -> httpx.Response:
        if self.down:
            raise httpx.ConnectError("down", request=request)
        if request.headers["authorization"] != f"Bearer {KEY}":
            return httpx.Response(401, json={"detail": "Invalid API key"})

        path = request.url.path
        body = json.loads(request.content) if request.content else None
        if path == "/api/auth/me":
            return httpx.Response(200, json={"id": 1, "email": "test@example.com"})
        if path == "/api/movies" and request.method == "GET":
            return httpx.Response(200, json=self.movies)
        if path == "/api/movies":
            body.pop("poster_path")
            return httpx.Response(201, json=self.add(**body))
        if path.startswith("/api/movies/"):
            for movie in self.movies:
                if movie["id"] == int(path.rsplit("/", 1)[1]):
                    movie.update(body)
                    return httpx.Response(200, json=movie)
            return httpx.Response(404, json={"detail": "Movie not found"})
        if path == "/api/tmdb/search":
            query = request.url.params["query"].lower()
            results = [movie for movie in TMDB.values() if query in movie["title"].lower()]
            return httpx.Response(200, json={"results": results, "total_results": len(results)})
        details = TMDB.get(int(path.rsplit("/", 1)[1]))
        if details is None:
            return httpx.Response(500, json={"detail": "TMDB API error"})
        return httpx.Response(200, json=details)


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture
def screened():
    return FakeScreened()


def build_app(screened):
    settings = Settings(mcp_allowed_hosts="mcp.example.com", mcp_timezone=ZoneInfo("Asia/Tokyo"))
    client = ScreenedClient("http://screened", transport=httpx.MockTransport(screened))
    return create_app(client, settings)


@pytest.fixture
def http(screened):
    """Open a plain HTTP client for the running server."""

    @asynccontextmanager
    async def open_http(url=URL, headers=None):
        app = build_app(screened)  # An app can only be started once.
        async with app.router.lifespan_context(app):
            transport = httpx2.ASGITransport(app=app)
            async with httpx2.AsyncClient(transport=transport, base_url=url, headers=headers) as client:
                yield client

    return open_http


@pytest.fixture(params=["auto", "legacy"])
def mcp_client(request, http):
    """Open an MCP client over HTTP, for both current and older protocol versions."""

    @asynccontextmanager
    async def open_mcp():
        async with http(headers={"Authorization": f"Bearer {KEY}"}) as http_client:
            transport = streamable_http_client(f"{URL}/mcp", http_client=http_client)
            async with Client(transport, mode=request.param) as client:
                yield client

    return open_mcp
