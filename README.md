# Screened

[![Tests](https://github.com/costa365/screened/actions/workflows/tests.yml/badge.svg)](https://github.com/costa365/screened/actions/workflows/tests.yml)
[![Lint](https://github.com/costa365/screened/actions/workflows/lint.yml/badge.svg)](https://github.com/costa365/screened/actions/workflows/lint.yml)

A personal movie logging web app with TMDB integration. Track the movies you've watched with automatic poster and metadata fetching. It's available at [screened.costa365.site](https://screened.costa365.site).

## Features

- **Movie Logging**: Add movies by title and year, automatically matched with TMDB
- The watched date defaults to today when logging a movie. You can change or clear it when adding or editing the movie.
- **Movie links**: Open a film’s IMDb page from its poster or its title in table view. TMDB supplies the posters and metadata.
- **CSV Import**: Bulk import movies from a CSV file
- **View Modes**: Large icons, small icons, and table views
- **Edit Support**: Correct TMDB matches by updating the TMDB ID
- **Dark Theme**: Modern dark UI built with TailwindCSS
- **User Accounts**: Register with email and password, per-user movie lists
- **AI access**: Ask Claude whether you've seen a film, or have it log one, through the [MCP server](#mcp-server)

## Tech Stack

- **Frontend**: React 18, TypeScript, Vite, TailwindCSS
- **Backend**: Python, FastAPI, SQLAlchemy
- **Database**: SQLite
- **MCP server**: Python, official MCP SDK
- **Deployment**: Docker

## Quick Start

### Prerequisites

- Docker and Docker Compose
- TMDB API key ([get one here](https://www.themoviedb.org/settings/api))

### Setup

1. Clone the repository:
   ```bash
   git clone <repo-url>
   cd screened
   ```

2. Create your environment file:
   ```bash
   cp .env.example .env
   ```

3. Edit `.env` with your settings:
   ```
   TMDB_API_KEY=your-tmdb-api-key
   SECRET_KEY=your-random-secret-key
   ```

4. Start the application:
   ```bash
   docker compose up -d
   ```

5. Open http://localhost:8080 and register an account.

### Stopping

```bash
docker compose down
```

## Development

### Backend

```bash
cd backend
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload
```

### Frontend

```bash
cd frontend
npm install
npm run dev
```

The frontend dev server proxies API requests to `localhost:8000`.

### Running Tests

```bash
# Backend
cd backend
pytest -v

# MCP server
cd mcp-server
pip install -r requirements-dev.txt
pytest -v
```

### Running Linters

```bash
# Backend (Python/Ruff)
docker run --rm -v $(pwd)/backend:/app -w /app ghcr.io/astral-sh/ruff:0.4.4 check .

# MCP server (Python/Ruff)
docker run --rm -v $(pwd)/mcp-server:/app -w /app ghcr.io/astral-sh/ruff:0.4.4 check .

# Frontend (TypeScript/ESLint)
docker run --rm -v $(pwd)/frontend:/app -w /app node:20-slim bash -c "npm install --silent && npm run lint"
```

## API Endpoints

| Method | Endpoint | Description |
|--------|----------|-------------|
| POST | `/api/auth/register` | Register a new account |
| POST | `/api/auth/login` | Login, returns JWT |
| GET | `/api/auth/me` | Get current user |
| GET | `/api/movies` | List user's movies |
| POST | `/api/movies` | Add a movie |
| PATCH | `/api/movies/{id}` | Update a movie |
| DELETE | `/api/movies/{id}` | Delete a movie |
| GET | `/api/tmdb/search` | Search TMDB |
| GET | `/api/tmdb/movie/{id}` | Get TMDB movie details |
| POST | `/api/import/csv` | Import movies from CSV |
| GET | `/api/api-keys` | List your API keys |
| POST | `/api/api-keys` | Create an API key, shown once |
| DELETE | `/api/api-keys/{id}` | Revoke an API key |

API keys are sent as `Authorization: Bearer scr_...`. They can read, add and update movies and search TMDB. They can't delete movies, import CSV files or manage API keys.

## MCP Server

The MCP server in `mcp-server/` lets Claude work with your movie log. It runs as a separate container and calls the Screened API with your API key, so it only sees your own movies.

| Tool | What it does |
|------|--------------|
| `find_watched_films` | Checks your log by title or watched date |
| `search_films` | Finds a film on TMDB |
| `log_film` | Adds a film, dated today unless you say otherwise |
| `update_film` | Corrects a watched date or a wrong TMDB match |

### Connect Claude

1. In Screened, open **API Keys** and create a key.
2. Connect Claude:
   - **Web, desktop and mobile**: add a custom connector for `https://mcp-screened.costa365.site/mcp`. For sign-in, choose **API key**, paste the key and send it as **Authorization: Bearer**.
   - **Claude Code**:
     ```bash
     claude mcp add --transport http screened https://mcp-screened.costa365.site/mcp --header "Authorization: Bearer scr_..."
     ```

With `docker compose up`, the local server is at `http://localhost:8081/mcp`.

### Settings

| Variable | Description | Default |
|----------|-------------|---------|
| `SCREENED_API_URL` | Address of the Screened app | `http://localhost:8000` |
| `MCP_ALLOWED_HOSTS` | Hostnames the server answers to, separated by commas. Other hosts get a 421 error. | `localhost:*,127.0.0.1:*` |
| `MCP_TIMEZONE` | Time zone that decides what "today" is, such as `Europe/London` | `UTC` |

## CSV Import Format

The optional `watched_on` column accepts a date in YYYY-MM-DD format. Leave it blank for an unknown date.

```csv
title,year,watched_on
The Matrix,1999,2024-02-29
Inception,2010,
Parasite,2019,
```

## License

MIT
