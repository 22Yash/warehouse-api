# Warehouse Management System API

Django REST Framework backend for the 5x5 Warehouse Management System.

## Supported Runtime

- **Python:** `3.12` – `3.15` (official Django 6.1 support range; verified locally on `3.14.10`).
- **Note for hosting:** Some free hosts ship older default runtimes (`3.12`/`3.13`), so verify the provider's supported Python version before deploying.

## Local Setup

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

## Environment Variables

See `.env.example` for placeholders:

- `SECRET_KEY` (required in hosted production; local commands fall back to an ephemeral key if unset)
- `DEBUG` (defaults to `False`; set `True` locally)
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
