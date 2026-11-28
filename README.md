# Warehouse Management System API

Django REST Framework backend for the 5x5 Warehouse Management System.

## Supported Runtime

- **Python:** Tested on Python `3.14.10`. Django 6.1's documented supported Python versions: see the [Django 6.1 release notes](https://docs.djangoproject.com/en/6.1/releases/6.1/).
- **Note for hosting:** Some free hosts ship older default Python runtimes; verify your chosen provider's supported versions before deploying.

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
- `DJANGO_ALLOWED_HOSTS` (defaults to `127.0.0.1,localhost`)
- `CORS_ALLOWED_ORIGINS` (comma-separated origins, e.g. `http://localhost:5173`)
- `SQLITE_PATH` (defaults to `db.sqlite3` at the repo root; missing parent directories are created automatically)

## Database Migration and Run (Local with `DEBUG=True`)

```powershell
$env:DEBUG = "True"
$env:SECRET_KEY = "local-dev-only-secret-key"
python manage.py migrate --noinput
python manage.py runserver 127.0.0.1:8000 --noreload
```

## Evaluator Configuration (`evaluation.json`)

`evaluation.json` configures evaluator environment variables (`DJANGO_ALLOWED_HOSTS`, `CORS_ALLOWED_ORIGINS`), `ready_path` (`/health/`), and `setup_commands` (`python manage.py seed_demo`).

> **Pending note:** `python manage.py seed_demo` currently seeds the three demo users from `EVAL_*` variables, all 25 locations (`A1`–`E5`), and 5 initial sample pallets (only when the pallet table is empty); shuttle and 7-day history seeding will be added in later tickets.
