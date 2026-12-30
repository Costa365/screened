import pytest

from app.models.api_key import ApiKey
from app.routers import tmdb
from app.schemas.tmdb import TMDBSearchResponse
from tests.conftest import TestingSessionLocal

MOVIE = {"title": "The Matrix", "year": 1999, "tmdb_id": 603}


def bearer(token):
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def api_key(client, auth_headers):
    response = client.post("/api/api-keys", json={"name": " Claude "}, headers=auth_headers)
    assert response.status_code == 201
    return response.json()


@pytest.fixture
def other_headers(client):
    response = client.post(
        "/api/auth/register", json={"email": "other@example.com", "password": "otherpass"}
    )
    return bearer(response.json()["access_token"])


def test_key_is_shown_once_and_stored_hashed(client, auth_headers, api_key):
    assert api_key["key"].startswith("scr_")
    assert api_key["name"] == "Claude"
    assert api_key["last_used_at"] is None

    listed = client.get("/api/api-keys", headers=auth_headers).json()
    assert [item["id"] for item in listed] == [api_key["id"]]
    assert "key" not in listed[0] and "key_hash" not in listed[0]
    assert api_key["key"].startswith(listed[0]["prefix"])

    with TestingSessionLocal() as db:
        stored = db.query(ApiKey).one()
        assert api_key["key"] not in (stored.key_hash, stored.prefix)


@pytest.mark.parametrize("name", ["", "   ", "x" * 101])
def test_invalid_names_are_rejected(client, auth_headers, name):
    response = client.post("/api/api-keys", json={"name": name}, headers=auth_headers)
    assert response.status_code == 422


def test_key_can_read_add_and_edit(client, auth_headers, api_key, monkeypatch):
    async def fake_search(query, year=None):
        return TMDBSearchResponse(results=[], total_results=0)

    monkeypatch.setattr(tmdb, "search_movies", fake_search)
    headers = bearer(api_key["key"])

    assert client.get("/api/auth/me", headers=headers).json()["email"] == "test@example.com"
    created = client.post("/api/movies", json=MOVIE, headers=headers)
    assert created.status_code == 201
    path = f"/api/movies/{created.json()['id']}"
    assert client.patch(path, json={"watched_on": "2026-01-02"}, headers=headers).status_code == 200
    assert client.get("/api/movies", headers=headers).json()[0]["watched_on"] == "2026-01-02"
    assert client.get("/api/tmdb/search?query=x", headers=headers).status_code == 200

    listed = client.get("/api/api-keys", headers=auth_headers).json()
    assert listed[0]["last_used_at"] is not None


def test_key_cannot_delete_import_or_manage_keys(client, auth_headers, api_key):
    headers = bearer(api_key["key"])
    movie_id = client.post("/api/movies", json=MOVIE, headers=headers).json()["id"]

    responses = [
        client.delete(f"/api/movies/{movie_id}", headers=headers),
        client.post("/api/import/csv", files={"file": ("a.csv", "title,year\n")}, headers=headers),
        client.get("/api/api-keys", headers=headers),
        client.post("/api/api-keys", json={"name": "more"}, headers=headers),
        client.delete(f"/api/api-keys/{api_key['id']}", headers=headers),
    ]
    assert [response.status_code for response in responses] == [401] * 5
    assert len(client.get("/api/movies", headers=auth_headers).json()) == 1


def test_revoked_and_unknown_keys_fail(client, auth_headers, api_key):
    path = f"/api/api-keys/{api_key['id']}"
    assert client.delete(path, headers=auth_headers).status_code == 204
    assert client.get("/api/movies", headers=bearer(api_key["key"])).status_code == 401
    assert client.get("/api/movies", headers=bearer("scr_unknown")).status_code == 401
    assert client.delete(path, headers=auth_headers).status_code == 404


def test_keys_are_private_to_their_owner(client, auth_headers, other_headers, api_key):
    client.post("/api/movies", json=MOVIE, headers=other_headers)

    assert client.get("/api/api-keys", headers=other_headers).json() == []
    path = f"/api/api-keys/{api_key['id']}"
    assert client.delete(path, headers=other_headers).status_code == 404
    assert client.get("/api/movies", headers=bearer(api_key["key"])).json() == []
