# Warehouse Management System API

Django REST Framework backend for the 5x5 Warehouse Management System.

## Supported Runtime

- **Python:** Tested on Python `3.14.10`. Django 6.1 officially supports Python `3.12`, `3.13`, and `3.14` per the [Django 6.1 release notes](https://docs.djangoproject.com/en/6.1/releases/6.1/).
- **Note for hosting:** Set the `PYTHON_VERSION` environment variable on Render (`3.14.10`, or the version the Render build log reports if that exact patch is unavailable) instead of committing a `.python-version` file, which could interfere with pyenv-style tools on another machine.

## Local Setup

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

## Environment Variables

See `.env.example` for placeholders:

- `SECRET_KEY` (required in hosted production; local commands fall back to an ephemeral key if unset)
- `DEBUG` (defaults to `False`; set `True` locally if needed; Django `/admin/` is mounted only when `DEBUG=True`)
- `DJANGO_ALLOWED_HOSTS` (defaults to `127.0.0.1,localhost`; on Render, use the service hostname only, e.g. `your-api.onrender.com`)
- `CORS_ALLOWED_ORIGINS` (comma-separated full origins with scheme and **no trailing slash**, e.g. `https://your-ui.example.com`)
- `SQLITE_PATH` (used when `DATABASE_URL` is unset; defaults to `db.sqlite3` at the repo root, auto-creating missing parent directories)
- `DATABASE_URL` (for hosted PostgreSQL deployment only; leave unset locally so SQLite via `SQLITE_PATH` is used)
- `TRUST_PROXY_SSL` (defaults to `False`; set `true` behind Render's TLS proxy so `SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")` is enabled)

## Database Migration, Demo Seed, and Run (Local with `DEBUG=True`)

Run commands in this order: `migrate` -> `seed_demo` -> `runserver`. `python manage.py seed_demo` requires all six `EVAL_*` environment variables (`EVAL_ADMIN_USERNAME`, `EVAL_ADMIN_PASSWORD`, `EVAL_AUDITOR_USERNAME`, `EVAL_AUDITOR_PASSWORD`, `EVAL_TECHNICIAN_USERNAME`, `EVAL_TECHNICIAN_PASSWORD`) and fails fast if any is missing or blank.

**PowerShell:**

```powershell
$env:DEBUG = "True"
$env:SECRET_KEY = "local-dev-only-secret-key"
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

## Deploying (Render + Neon)

1. **Create the Neon database:** Create a free Neon Postgres project and copy its connection string (including `?sslmode=require`).
2. **Create the Render Web Service:** Connect the public `warehouse-api` repository (root directory `.`, Python runtime; set `PYTHON_VERSION` in Render's environment rather than a `.python-version` file).
   - **Build Command:** `pip install -r requirements.txt` (no `collectstatic` is required because DRF uses `JSONRenderer` only and `/admin/` is disabled when `DEBUG=False`).
   - **Start Command:** `gunicorn config.wsgi:application --bind 0.0.0.0:$PORT`
   - **Health Check Path:** `/health/`
3. **Configure Render Environment Variables (names only — never commit values):**

   | Variable | Notes |
   |---|---|
   | `SECRET_KEY` | Random production secret key |
   | `DEBUG` | `False` |
   | `DATABASE_URL` | Neon Postgres URI (`postgresql://...?sslmode=require`) |
   | `DJANGO_ALLOWED_HOSTS` | Render hostname only (no `https://`, no path), e.g. `warehouse-api.onrender.com` |
   | `CORS_ALLOWED_ORIGINS` | Exact hosted UI `https://` origin with no trailing slash |
   | `TRUST_PROXY_SSL` | `true` |
   | `PYTHON_VERSION` | `3.14.10` (or the version the Render build log reports if that exact patch is unavailable) |
   | `EVAL_ADMIN_USERNAME` | Hosted admin username (`demo_admin`) |
   | `EVAL_ADMIN_PASSWORD` | Disposable hosted admin password (12–128 chars, no whitespace) |
   | `EVAL_AUDITOR_USERNAME` | Hosted auditor username (`demo_auditor`) |
   | `EVAL_AUDITOR_PASSWORD` | Disposable hosted auditor password (12–128 chars, no whitespace) |
   | `EVAL_TECHNICIAN_USERNAME` | Hosted technician username (`demo_technician`) |
   | `EVAL_TECHNICIAN_PASSWORD` | Disposable hosted technician password (12–128 chars, no whitespace) |

4. **Run migrations and `seed_demo` ONCE from your local machine** (keeping secrets in your shell session only, never written to a file):

   ```powershell
   cd warehouse-api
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

5. **Disable auto-deploy** on Render after pushing your final submitted commit SHA.
6. **Post-deploy checklist:**
   - `GET https://<render-host>/health/` returns `200 {"status": "ok"}` without login (note Render free-tier cold starts may take tens of seconds).
   - `GET https://<render-host>/admin/` returns `404` (`DEBUG=False`).
   - `POST /api/auth/login/` succeeds for `demo_admin`, `demo_auditor`, and `demo_technician`.
   - Browser requests from the hosted `https://` UI origin succeed with no CORS or mixed-content errors.

## Evaluator Configuration (`evaluation.json`)

`evaluation.json` configures evaluator environment variables (`DJANGO_ALLOWED_HOSTS`, `CORS_ALLOWED_ORIGINS`), `ready_path` (`/health/`), and `setup_commands` (`python manage.py seed_demo`).


## Hosted deployment

- API: https://warehouse-api-yash.onrender.com (Render free web service)
- Database: Neon free Postgres (hosted); SQLite is used locally via `SQLITE_PATH`.
- Free-tier cold start: the first request after about 15 minutes idle can take up to about a minute while the service wakes up. Retry or wait; `/health/` shows `{"status":"ok"}` when ready.
- The hosted database was migrated and seeded once from a developer machine with `seed_demo`; hosted demo passwords are supplied only in the submission form.
- Local vs hosted: see `DESIGN.md` in the UI repository.