# Warehouse Management System API

Django REST Framework backend for the 5x5 Warehouse Management System.

## Supported Runtime

- **Python:** 3.14 (verified with `3.14.10`; check Django 6.1 release notes if running on another Python minor version)

## Local Setup

```bash
python -m venv .venv
# Windows PowerShell:
.\.venv\Scripts\Activate.ps1
# Linux/macOS:
# source .venv/bin/activate

pip install -r requirements.txt
```

## Database Migration and Run

```bash
python manage.py migrate --noinput
python manage.py runserver 127.0.0.1:8000 --noreload
```
