# DS Performance Analytics System — APSIT CSE (Data Science)

Centralized, database-driven Department Academic Performance Analytics Platform built with **Streamlit**, **SQLAlchemy 2.0**, **MySQL 8.x**, **Pandas**, **Plotly**, **OpenPyXL**, and **ReportLab** for the Department of Computer Science and Engineering (Data Science) at A. P. Shah Institute of Technology (APSIT), Thane.

## Key Features
- **Role-Based Authentication (`bcrypt`):** Distinct workspaces for **Admin**, **HOD / Coordinator**, **Faculty**, and **Student**.
- **PDF / Excel / CSV Roster Import & Management:** Extracts, validates, and deduplicates student records (preserving original student IDs `25107001`–`25107135` and institute emails), with Admin-configured division (`A1`/`A2`/`A3`) and semester assignments. Zero invented marks, attendance, SGPA, CGPA, or divisions.
- **Configurable Exam Engine (`exam_schemes`):** Supports `AVG`/`BEST`/`SUM`/`NONE` IA aggregation, separate component pass requirements, configurable 10-point CBCS grading scale, SGPA, CGPA, and KT tracking.
- **Marks & Monthly Attendance Management:** Single-student and bulk Excel/CSV imports with pre-filled templates, schema validation, conflict preview (no silent overwrites), and immutable audit trails (`audit_logs`).
- **Role Dashboards & Comparative Analytics:** Interactive Light/Dark SaaS UI with Plotly visualizations across divisions, semesters, subjects, and monthly attendance trends.
- **Transparent Rule-Based Risk Engine:** Explainable risk flags (`Critical`, `Watchlist`, `On Track`, `Awaiting Data`) based on configurable thresholds.
- **PDF & Excel Report Exports:** Branded institutional PDFs and multi-sheet `.xlsx` workbooks for students, subjects, divisions, semesters, and the department.

## Quick Start

1. **Create & activate virtual environment:**
   ```powershell
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   pip install -r requirements.txt
   ```
2. **Configure environment (`.env`):**
   - Copy `.env.example` to `.env`.
   - For **MySQL 8.x**, set `DB_DIALECT=mysql+pymysql`, `DB_HOST`, `DB_PORT`, `DB_NAME`, `DB_USER`, `DB_PASSWORD`, and apply `database/schema.sql`.
   - For **local offline SQLite**, set `DB_DIALECT=sqlite` and `DB_NAME=ds_performance_analytics.db`.
3. **Initialize & seed reference data + 126-student roster:**
   ```powershell
   python -m database.seed
   ```
4. **Run automated tests:**
   ```powershell
   pytest -v
   ```
5. **Start the web application:**
   ```powershell
   streamlit run app.py
   ```

## Default Demo Accounts (Password: `Apsit@2026`)
- **Admin:** `admin`
- **HOD:** `hod_ds` (Dr. Priya Deshmukh)
- **Faculty:** `fac_patil`, `fac_sharma`, `fac_kulkarni`, `fac_joshi`
- **Students:** Any Student ID from `25107001`–`25107135` (or `@apsit.edu.in` email)
