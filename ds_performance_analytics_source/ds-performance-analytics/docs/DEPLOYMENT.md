# Deployment Guide — DS Performance Analytics System

## 1. Pre-Deployment Checklist
- Provision a **MySQL 8.x** server with InnoDB and `utf8mb4` character set.
- Apply `database/schema.sql` to initialize all 16 tables, foreign keys, unique keys, and analytical indexes.
- Set a strong random `APP_SECRET_KEY` and production MySQL credentials in `.env` (never commit `.env` to Git).
- Change default seeded passwords (`Apsit@2026`) immediately after initial onboarding.

## 2. Running in Production (Department Server / VM)
1. Install dependencies in a dedicated `.venv`:
   ```bash
   python -m venv .venv
   source .venv/bin/activate
   pip install -r requirements.txt
   ```
2. Run Streamlit behind a reverse proxy (Nginx / Caddy / IIS) with HTTPS enabled:
   ```bash
   streamlit run app.py --server.port 8501 --server.address 127.0.0.1 --server.headless true
   ```
3. Configure scheduled daily MySQL backups (`mysqldump --single-transaction ds_performance_analytics`).

## 3. Git & GitHub Workflow
- `.gitignore` automatically excludes `.env`, `.venv/`, `*.db`, `__pycache__/`, and `exports/`.
- Verify `git status` before pushing so no institutional student data or credentials are committed to public repositories.
