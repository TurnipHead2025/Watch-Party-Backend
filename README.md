# Watch Party — Backend

Watch a stage production beat by beat with an AI agent. This repository holds
the backend: the **Spring Boot API** that stores productions and saved places,
and **WPAserver**, the Flask server that handles sign-in, chat with the AI
agent, and text-to-speech.

## WPAserver

> **Note:** WPAserver is **not** my/an AI agent. It's a stripped-down test server. It has no memory layers, no agentic web browsing, no read/write abilities when deployed. 

The React frontend lives in
[Watch-Party-Frontend](https://github.com/TurnipHead2025/Watch-Party-Frontend).

**Live app:** https://aiui-production-08c43790.up.railway.app

## How it connects


AIUI (React)  ->  WPAserver (Flask)  ->  Spring Boot API  ->  MySQL
                         |
                         +-> AI agent model and text-to-speech


- The browser only talks to **WPAserver**. WPAserver checks who is signed in.
- For Watch Party requests, WPAserver adds a shared secret key
  (`X-Watch-Party-Key`) and the signed-in profile (`X-Watch-Party-Profile`),
  then forwards the request to Spring. The browser never sees the key, so a user
  can't pretend to be another profile.
- Spring rejects `/sessions` requests that don't have the right key.

## What's in this repo

| Folder or file | What it is |
|---|---|
| `src/` | Spring Boot API (Java 17, Maven) |
| `backend/` | WPAserver (Python, Flask) and its tests |
| `MarkdownProductions/` | Productions written as Markdown, ready to import |
| `database/migrations/` | SQL scripts for upgrading an older local database |
| `Dockerfile` | Builds the Spring Boot API image |
| `backend/Dockerfile` | Builds the WPAserver image |
| `compose.yaml` | Runs MySQL, the API, and WPAserver together |
| `.github/workflows/backend-ci.yml` | Runs the tests on every pull request |

## Spring Boot API

A production has scenes, and a scene has beats. Each beat holds the stage
notes (set layout, lighting, blocking) and the script.

| Endpoints | What they do |
|---|---|
| `GET, POST /productions`, `GET, PUT, DELETE /productions/{id}` | Productions (CRUD) |
| `GET, POST /scenes`, `GET, PUT, DELETE /scenes/{id}` | Scenes (CRUD) |
| `GET, POST /beats`, `GET, PUT, DELETE /beats/{id}` | Beats (CRUD) |
| `POST /imports/{productionName}` | Imports a folder from `MarkdownProductions/` |
| `/sessions/...` | Watch Party saved places (needs the internal key) |

Watch Party session endpoints:

| Endpoint | What it does |
|---|---|
| `GET /sessions` | Lists the profile's saved places |
| `GET /sessions/{id}` | Gets one saved place |
| `POST /sessions/production/{productionId}/open` | Opens or resumes a production |
| `GET /sessions/{id}/next-candidate` | Gets the next beat, without moving |
| `GET /sessions/{id}/previous-candidate` | Gets the previous beat, without moving |
| `POST /sessions/{id}/sent` | Saves the place after the AI agent replies |
| `DELETE /sessions/{id}` | Deletes a saved place |

Each profile has **one saved place per production**, and can only see and
change its own.



| Route | What it does |
|---|---|
| `POST /auth/login`, `GET /auth/session`, `POST /auth/logout` | Passcode sign-in and sign-out |
| `POST /chat` | Sends a message (and an optional photo) to the AI agent |
| `GET /history` | Loads the signed-in profile's chat history |
| `POST /speak` | Turns a reply into speech (ElevenLabs) |
| `/watch-party-api/...` | Forwards Watch Party requests to Spring |

- Each profile has its **own chat history**, saved as a JSON file.
- Only the Watch Party playback routes are forwarded. Import and CRUD routes are not reachable from the browser.

## Environment variables

Put these in a `.env` file at the repo root for local runs. **Never commit
`.env`**; it's in `.gitignore`.

| Variable | Used by | What it's for |
|---|---|---|
| `DB_PASSWORD` | API, MySQL | Database password |
| `WATCH_PARTY_INTERNAL_KEY` | API, WPAserver | Shared secret, at least 32 characters. Must match in both. |
| `OPENAI_API_KEY`, `OPENAI_MODEL` | WPAserver | The AI agent's model |
| `ELEVENLABS_API_KEY` | WPAserver | Text-to-speech |
| `AIUI_SESSION_SECRET` | WPAserver | Signs the sign-in cookie, at least 32 characters |
| `AIUI_SHERI_PASSCODE`, `AIUI_INSTRUCTOR_1_PASSCODE`, ... | WPAserver | One passcode per profile. Unset passcodes turn a profile off. |
| `AIUI_COOKIE_SECURE` | WPAserver | Set to `0` only for local HTTP |
| `HISTORY_DIR` | WPAserver | Where chat histories are saved. Defaults to `backend/`. |
| `WATCH_PARTY_API_URL` | WPAserver | Where Spring is. Defaults to `http://localhost:8080`. |
| `GHOST_FILE_TOOL` | WPAserver | Set to `1` to let the AI agent read and write project files. Leave it off when deployed. |

## Run it locally with Docker

1. Create `.env` (see above).
2. Start everything:

   ```powershell
   docker compose up --build
   ```

3. The API is on `http://localhost:8080`, and WPAserver is on
   `http://localhost:5001`.
4. The database starts empty. Import a production:

   ```powershell
   curl.exe -X POST http://localhost:8080/imports/Hamilton
   ```

5. Start the frontend (see the frontend README) and open
   `http://localhost:5174`.

Stop everything with `docker compose down`. Your data stays in the
`mysql_data` volume.

## Tests

| Command | What it tests |
|---|---|
| `mvn test` | Spring Boot API unit tests (JUnit) |
| `python -m unittest discover -s backend -p "test_*.py"` | WPAserver tests |

GitHub Actions runs both on every pull request. The **build** and **WPAserver**
checks must pass before a pull request can be merged into `main`.

## Deployment (Railway)

The app runs on [Railway](https://railway.com) as four services in one project:

| Service | Built from | Public? |
|---|---|---|
| **MySQL** | Railway's MySQL template, with a volume | No |
| **Watch-Party-Backend** (Spring) | This repo's root `Dockerfile` | No |
| **WPAserver** | This repo's `backend/Dockerfile` (Root Directory `backend`) | No |
| **AIUI** | The frontend repo's `aiui/` folder | **Yes** |

- Only the AIUI has a public address. It forwards backend requests to WPAserver
  over Railway's private network.
- Each service has its own variables in Railway. `.env` is never uploaded.
- Spring connects to MySQL with `SPRING_DATASOURCE_URL`, `DB_USERNAME`, and
  `DB_PASSWORD`, using Railway variable references to the MySQL service.
- Spring's `WATCH_PARTY_INTERNAL_KEY` is a reference to WPAserver's
  (`${{WPAserver.WATCH_PARTY_INTERNAL_KEY}}`), so the two can't drift apart.
- WPAserver has a **volume** mounted at `/data`, with `HISTORY_DIR=/data`, so
  chat histories survive redeploys.
- Merging into `main` redeploys automatically.

Spring creates the tables on startup (`ddl-auto=update`).
