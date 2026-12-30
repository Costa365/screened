from typing import Any

import httpx

# Screened is on the same network, so connecting is quick or not going to happen.
TIMEOUT = httpx.Timeout(15, connect=3)

# The request never reached Screened, so it can't have changed anything.
NOT_SENT = (httpx.ConnectError, httpx.ConnectTimeout, httpx.PoolTimeout)

UNREACHABLE = "Screened can't be reached right now. Try again later."
MAYBE_SAVED = (
    "Screened didn't confirm the change, so it may or may not have been saved. Check the entry "
    "with find_watched_films before trying again."
)


class ScreenedError(Exception):
    """A Screened API call failed. The message is safe to show to the model."""


class InvalidKeyError(ScreenedError):
    pass


class ScreenedClient:
    """Calls the Screened API with the API key of whoever is making the request."""

    def __init__(self, base_url: str, transport: httpx.AsyncBaseTransport | None = None):
        self._base_url = base_url
        self._transport = transport

    async def _request(self, method: str, path: str, api_key: str, **kwargs: Any) -> Any:
        is_read = method == "GET"
        try:
            response = await self._send(method, path, api_key, retry=is_read, **kwargs)
        except NOT_SENT as exc:
            raise ScreenedError(UNREACHABLE) from exc
        except httpx.HTTPError as exc:
            raise ScreenedError(UNREACHABLE if is_read else MAYBE_SAVED) from exc

        if response.status_code == 401:
            raise InvalidKeyError("The Screened API key is invalid or has been revoked.")
        if response.status_code == 404:
            raise ScreenedError("Screened has no entry with that ID.")
        if response.is_server_error and not is_read:
            raise ScreenedError(MAYBE_SAVED)
        if response.is_error:
            if path.startswith("/api/tmdb/"):
                raise ScreenedError("The TMDB lookup failed. Check the ID, or try again later.")
            raise ScreenedError(f"Screened returned an error (HTTP {response.status_code}).")
        try:
            return response.json()
        except ValueError as exc:
            message = "Screened sent an unexpected reply. Try again later."
            raise ScreenedError(message if is_read else MAYBE_SAVED) from exc

    async def _send(
        self, method: str, path: str, api_key: str, retry: bool, **kwargs: Any
    ) -> httpx.Response:
        headers = {"Authorization": f"Bearer {api_key}"}
        async with httpx.AsyncClient(
            base_url=self._base_url, transport=self._transport, timeout=TIMEOUT
        ) as http:
            try:
                return await http.request(method, path, headers=headers, **kwargs)
            except httpx.TransportError as exc:
                # After a read timeout the caller has waited long enough already.
                if not retry or isinstance(exc, httpx.ReadTimeout):
                    raise
                return await http.request(method, path, headers=headers, **kwargs)

    async def check_key(self, api_key: str) -> None:
        await self._request("GET", "/api/auth/me", api_key)

    async def list_movies(self, api_key: str) -> list[dict[str, Any]]:
        return await self._request("GET", "/api/movies", api_key)

    async def create_movie(self, api_key: str, movie: dict[str, Any]) -> dict[str, Any]:
        return await self._request("POST", "/api/movies", api_key, json=movie)

    async def update_movie(
        self, api_key: str, movie_id: int, changes: dict[str, Any]
    ) -> dict[str, Any]:
        return await self._request("PATCH", f"/api/movies/{movie_id}", api_key, json=changes)

    async def search_tmdb(
        self, api_key: str, title: str, year: int | None
    ) -> list[dict[str, Any]]:
        params: dict[str, Any] = {"query": title}
        if year:
            params["year"] = year
        data = await self._request("GET", "/api/tmdb/search", api_key, params=params)
        return data["results"]

    async def get_tmdb_movie(self, api_key: str, tmdb_id: int) -> dict[str, Any]:
        return await self._request("GET", f"/api/tmdb/movie/{tmdb_id}", api_key)
