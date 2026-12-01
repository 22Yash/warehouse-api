# Warehouse Management System API

Django REST Framework backend for the 5x5 Warehouse Management System.

## Supported Runtime

- **Python:** Tested on Python `3.14.10`. Django 6.1 officially supports Python `3.12`, `3.13`, and `3.14` per the [Django 6.1 release notes](https://docs.djangoproject.com/en/6.1/releases/6.1/).
- **Note for hosting:** Set the `PYTHON_VERSION` environment variable on Render (`3.14.10`, or the version the Render build log reports if that exact patch is unavailable) instead of committing a `.python-version` file, which could interfere with pyenv-style tools on another machine.

## Local Setup

**PowerShell:**

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

**bash:**

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

## Environment Variables

Django does **not** auto-load a `.env` file; export these variables in your shell before running commands. See `.env.example` for placeholders:

- `SECRET_KEY` (required in hosted production; local commands fall back to an ephemeral key if unset)
- `DEBUG` (defaults to `False`; set `True` locally if needed; Django `/admin/` is mounted only when `DEBUG=True`)
- `DJANGO_ALLOWED_HOSTS` (defaults to `127.0.0.1,localhost`; on Render, use the service hostname only, e.g. `your-api.onrender.com`)
- `CORS_ALLOWED_ORIGINS` (defaults to empty; must be set to the exact comma-separated UI origins with scheme and **no trailing slash** when a browser UI calls the API, e.g. `http://127.0.0.1:5173` locally or `https://your-ui.example.com` in production)
- `SQLITE_PATH` (used when `DATABASE_URL` is unset; defaults to `db.sqlite3` at the repo root, auto-creating missing parent directories)
- `DATABASE_URL` (for hosted PostgreSQL deployment only; leave unset locally so SQLite via `SQLITE_PATH` is used)
- `TRUST_PROXY_SSL` (defaults to `False`; set `true` behind Render's TLS proxy so `SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")` is enabled)
- `EVAL_ADMIN_USERNAME`, `EVAL_ADMIN_PASSWORD`, `EVAL_AUDITOR_USERNAME`, `EVAL_AUDITOR_PASSWORD`, `EVAL_TECHNICIAN_USERNAME`, `EVAL_TECHNICIAN_PASSWORD` (no defaults; all six are required by `python manage.py seed_demo`)

## Database Migration, Demo Seed, and Run (Local with `DEBUG=True`)

Run commands in this order: `migrate` -> `seed_demo` -> `runserver`. `python manage.py seed_demo` requires all six `EVAL_*` variables and fails fast if any is missing or blank. On re-run, `seed_demo` updates the three demo users and the shuttle, keeps all 25 locations, creates the sample pallets only when the pallet table is empty, and refreshes the six `DailyOccupancy` days before today relative to the run date.

**PowerShell:**

```powershell
$env:DEBUG = "True"
$env:SECRET_KEY = "local-dev-only-secret-key"
$env:CORS_ALLOWED_ORIGINS = "http://127.0.0.1:5173"
$env:EVAL_ADMIN_USERNAME = "<admin-username>"
$env:EVAL_ADMIN_PASSWORD = "<admin-password>"
$env:EVAL_AUDITOR_USERNAME = "<auditor-username>"
$env:EVAL_AUDITOR_PASSWORD = "<auditor-password>"
$env:EVAL_TECHNICIAN_USERNAME = "<technician-username>"
$env:EVAL_TECHNICIAN_PASSWORD = "<technician-password>"
python manage.py migrate --noinput
python manage.py seed_demo
python manage.py runserver 127.0.0.1:8000 --noreload
```

**bash:**

```bash
export DEBUG="True"
export SECRET_KEY="local-dev-only-secret-key"
export CORS_ALLOWED_ORIGINS="http://127.0.0.1:5173"
export EVAL_ADMIN_USERNAME="<admin-username>"
export EVAL_ADMIN_PASSWORD="<admin-password>"
export EVAL_AUDITOR_USERNAME="<auditor-username>"
export EVAL_AUDITOR_PASSWORD="<auditor-password>"
export EVAL_TECHNICIAN_USERNAME="<technician-username>"
export EVAL_TECHNICIAN_PASSWORD="<technician-password>"
python manage.py migrate --noinput
python manage.py seed_demo
python manage.py runserver 127.0.0.1:8000 --noreload
```

## Tests and API Overview

Run the 52 Django unit and integration tests locally with:

```bash
python manage.py test
```

Verified routes (`config/urls.py`, `accounts/urls.py`, `accounts/user_urls.py`, `warehouse/urls.py`):

| Method | Path | Who may call it | Success status |
|---|---|---|---|
| `GET` | `/health/` | Anyone (`AllowAny`, DB `SELECT 1`) | `200` (`503` on DB error) |
| `POST` | `/api/auth/login/` | Anyone (`AllowAny`) | `200` |
| `POST` | `/api/auth/logout/` | Any authenticated user | `204` |
| `GET` | `/api/auth/me/` | Any authenticated user | `200` |
| `GET` | `/api/users/` | `ADMIN` only | `200` |
| `POST` | `/api/users/` | `ADMIN` only | `201` |
| `PATCH` | `/api/users/<id>/` | `ADMIN` only | `200` |
| `POST` | `/api/users/<id>/reset-password/` | `ADMIN` only | `200` |
| `GET` | `/api/locations/` | Any authenticated user | `200` |
| `POST` | `/api/pallets/load/` | `TECHNICIAN` or `ADMIN` | `201` |
| `GET` | `/api/pallets/<id>/` | Any authenticated user | `200` |
| `POST` | `/api/pallets/<id>/unload/` | `TECHNICIAN` or `ADMIN` | `200` |
| `GET` | `/api/shuttles/` | Any authenticated user | `200` |
| `GET` | `/api/dashboard/summary/` | `AUDITOR` or `ADMIN` | `200` |
| `GET` | `/api/dashboard/history/` | `AUDITOR` or `ADMIN` | `200` |
| `GET` | `/api/dashboard/pallets/` | `AUDITOR` or `ADMIN` | `200` |
| `GET` | `/api/dashboard/activity/` | `AUDITOR` or `ADMIN` | `200` |

(`/admin/` is mounted only when `DEBUG=True`.) API error responses use `{ "code", "message", "fields" }`.

## Deploying (Render + Neon)

1. **Create the Neon database:** Create a free Neon Postgres project and copy its connection string (including `?sslmode=require`).
2. **Create the Render Web Service:** Connect the public `warehouse-api` repository (root directory `.`, Python runtime; set `PYTHON_VERSION` in Render's environment rather than a `.python-version` file).
   - **Build Command:** `pip install -r requirements.txt` (no `collectstatic` is required because DRF uses `JSONRenderer` only and `/admin/` is disabled when `DEBUG=False`).
   - **Start Command:** `gunicorn config.wsgi:application --bind 0.0.0.0:$PORT`
   - **Health Check Path:** `/health/`
3. **Configure Render Environment Variables (names only — never commit values):**

   Generate a random `SECRET_KEY` with:

   ```bash
   python -c "import secrets; print(secrets.token_urlsafe(50))"
   ```

   | Variable | Notes |
   |---|---|
   | `SECRET_KEY` | Random production secret key |
   | `DEBUG` | `False` |
   | `DATABASE_URL` | Neon Postgres URI (`postgresql://...?sslmode=require`) |
   | `DJANGO_ALLOWED_HOSTS` | Render hostname only (no `https://`, no path), e.g. `your-api.onrender.com` |
   | `CORS_ALLOWED_ORIGINS` | Exact hosted UI `https://` origin with no trailing slash |
   | `TRUST_PROXY_SSL` | `true` |
   | `PYTHON_VERSION` | `3.14.10` (or the version the Render build log reports if that exact patch is unavailable) |

   `EVAL_*` are not needed on Render because `seed_demo` is run once from a developer shell against the hosted database.

4. **Run migrations and `seed_demo` ONCE from your local machine:** Set the variables only in your temporary shell session and unset them afterwards — never write them to a file.

   **PowerShell:**

   ```powershell
   # Run from the warehouse-api repository root
   $env:DATABASE_URL = "<paste-neon-connection-string>"
   $env:EVAL_ADMIN_USERNAME = "demo_admin"
   $env:EVAL_ADMIN_PASSWORD = "<hosted-admin-password>"
   $env:EVAL_AUDITOR_USERNAME = "demo_auditor"
   $env:EVAL_AUDITOR_PASSWORD = "<hosted-auditor-password>"
   $env:EVAL_TECHNICIAN_USERNAME = "demo_technician"
   $env:EVAL_TECHNICIAN_PASSWORD = "<hosted-technician-password>"

   .\.venv\Scripts\python.exe manage.py migrate --noinput
   .\.venv\Scripts\python.exe manage.py seed_demo

   Remove-Item Env:\DATABASE_URL, Env:\EVAL_ADMIN_USERNAME, Env:\EVAL_ADMIN_PASSWORD, Env:\EVAL_AUDITOR_USERNAME, Env:\EVAL_AUDITOR_PASSWORD, Env:\EVAL_TECHNICIAN_USERNAME, Env:\EVAL_TECHNICIAN_PASSWORD
   ```

   **bash:**

   ```bash
   # Run from the warehouse-api repository root
   export DATABASE_URL="<paste-neon-connection-string>"
   export EVAL_ADMIN_USERNAME="demo_admin"
   export EVAL_ADMIN_PASSWORD="<hosted-admin-password>"
   export EVAL_AUDITOR_USERNAME="demo_auditor"
   export EVAL_AUDITOR_PASSWORD="<hosted-auditor-password>"
   export EVAL_TECHNICIAN_USERNAME="demo_technician"
   export EVAL_TECHNICIAN_PASSWORD="<hosted-technician-password>"

   ./.venv/bin/python manage.py migrate --noinput
   ./.venv/bin/python manage.py seed_demo

   unset DATABASE_URL EVAL_ADMIN_USERNAME EVAL_ADMIN_PASSWORD EVAL_AUDITOR_USERNAME EVAL_AUDITOR_PASSWORD EVAL_TECHNICIAN_USERNAME EVAL_TECHNICIAN_PASSWORD
   ```

5. **Disable auto-deploy** on Render after pushing your final submitted commit SHA.
6. **Post-deploy checklist:**
   - `GET https://<render-host>/health/` returns `200 {"status": "ok"}` without login (note Render free-tier cold starts may take tens of seconds).
   - `GET https://<render-host>/admin/` returns `404` (`DEBUG=False`).
   - `POST /api/auth/login/` with JSON body `{"username": "...", "password": "..."}` succeeds for `demo_admin`, `demo_auditor`, and `demo_technician`.
   - Browser requests from the hosted `https://` UI origin succeed with no CORS or mixed-content errors.

## Evaluator Configuration (`evaluation.json`)

`evaluation.json` configures evaluator environment variables (`DJANGO_ALLOWED_HOSTS`, `CORS_ALLOWED_ORIGINS`), `ready_path` (`/health/`), and `setup_commands` (`python manage.py seed_demo`).

## Hosted deployment

- API: https://warehouse-api-yash.onrender.com (Render free web service)
- Database: Neon free Postgres (hosted); SQLite is used locally via `SQLITE_PATH`.
- Free-tier cold start: the first request after about 15 minutes idle can take up to about a minute while the service wakes up. Retry or wait; `/health/` shows `{"status":"ok"}` when ready.
- The hosted database was migrated and seeded once from a developer machine with `seed_demo`; hosted demo passwords are supplied only in the submission form.
- **Local vs hosted:** Local runs use SQLite via `SQLITE_PATH`, may set `DEBUG=True` (`/admin/` enabled), and serve via `runserver --noreload`; hosted runs use Neon Postgres via `DATABASE_URL`, `DEBUG=False`, `gunicorn`, `TRUST_PROXY_SSL=true`, exact `CORS_ALLOWED_ORIGINS`, and are subject to free-tier cold starts. See `DESIGN.md` in [https://github.com/22Yash/warehouse-ui](https://github.com/22Yash/warehouse-ui) for the detailed comparison.
