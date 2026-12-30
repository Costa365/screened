"""Data shapes returned by the tools, and the filtering behind find_watched_films."""

import unicodedata
from datetime import date, datetime
from typing import Any

from pydantic import BaseModel, Field


class Film(BaseModel):
    movie_id: int = Field(description="Screened entry ID. Pass it to update_film.")
    title: str
    year: int
    tmdb_id: int
    watched_on: date | None = Field(description="Date watched. Null means the date is unknown.")
    logged_at: datetime = Field(
        description="When the entry was added (UTC). This is not the date it was watched."
    )

    @classmethod
    def from_api(cls, movie: dict[str, Any]) -> "Film":
        return cls(
            movie_id=movie["id"],
            title=movie["title"],
            year=movie["year"],
            tmdb_id=movie["tmdb_id"],
            watched_on=movie["watched_on"],
            logged_at=movie["added_at"],
        )


class WatchedFilms(BaseModel):
    today: date
    total_matches: int = Field(description="All matches, including any beyond the limit.")
    films: list[Film]
    undated_matches: list[Film] = Field(
        description=(
            "Only filled when filtering by date: films that match the title but have no watched "
            "date, so whether they fall in the range is unknown."
        )
    )
    total_undated_matches: int


class FilmCandidate(BaseModel):
    tmdb_id: int
    title: str
    year: int | None
    overview: str | None


class LogResult(BaseModel):
    logged: bool
    message: str
    film: Film | None = Field(description="The new entry, when one was added.")
    existing_entries: list[Film] = Field(description="Earlier entries for the same film.")


def normalize(text: str) -> str:
    """Keep only lowercase letters and digits, so "spiderman" matches "Spider-Man"."""
    decomposed = unicodedata.normalize("NFKD", text.replace("&", " and ")).casefold()
    return "".join(char for char in decomposed if char.isalnum())


def find_films(
    movies: list[dict[str, Any]],
    today: date,
    query: str | None,
    since: date | None,
    until: date | None,
    limit: int,
) -> WatchedFilms:
    films = [Film.from_api(movie) for movie in movies]
    if query and query.strip():
        # A query of only punctuation normalizes to nothing, so compare it as typed.
        wanted = normalize(query)
        if wanted:
            films = [film for film in films if wanted in normalize(film.title)]
        else:
            films = [film for film in films if query.strip() in film.title]

    films.sort(key=lambda film: film.logged_at, reverse=True)
    films.sort(key=lambda film: film.watched_on or date.min, reverse=True)

    undated: list[Film] = []
    if since or until:
        undated = [film for film in films if film.watched_on is None]
        films = [
            film
            for film in films
            if film.watched_on
            and (since is None or film.watched_on >= since)
            and (until is None or film.watched_on <= until)
        ]

    return WatchedFilms(
        today=today,
        total_matches=len(films),
        films=films[:limit],
        undated_matches=undated[:limit],
        total_undated_matches=len(undated),
    )
