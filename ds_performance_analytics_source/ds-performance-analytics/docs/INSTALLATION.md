# Installation Guide — DS Performance Analytics System

## Prerequisites
- **Python:** 3.11+ (verified on Python 3.14.8)
- **Database:** MySQL 8.0+ (recommended for production) or SQLite (supported for local offline runs)
- **OS:** Windows 10/11, macOS, or Linux

## Step 1: Clone or Open Project Directory
```powershell
cd ds-performance-analytics
```

## Step 2: Create Virtual Environment & Install Dependencies
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```
*(Note: On Windows environments where `pip install` or `SQLAlchemy 2.1.x` Cython extensions encounter Application Control restrictions, `requirements.txt` pins `SQLAlchemy>=2.0.30,<2.1.0` which runs cleanly in pure-Python fallback mode.)*

## Step 3: Configure Database & Environment
Copy `.env.example` to `.env` and choose your backend:

### Option A: MySQL 8.x (Recommended Production Setup)
1. Start MySQL 8.x on `127.0.0.1:3306`.
2. Execute `database/schema.sql` in MySQL Workbench or via `mysql`:
   ```sql
   SOURCE database/schema.sql;
   ```
3. Set `.env`:
   ```env
   DB_DIALECT=mysql+pymysql
   DB_HOST=127.0.0.1
   DB_PORT=3306
   DB_NAME=ds_performance_analytics
   DB_USER=root
   DB_PASSWORD=your_mysql_password
   ```

### Option B: Local SQLite (Zero-Server Quick Launch)
```env
DB_DIALECT=sqlite
DB_NAME=ds_performance_analytics.db
```

## Step 4: Initialize Schema & Load 126-Student Roster
```powershell
python -m database.seed
```
This creates all 16 normalized tables, seeds roles/exam schemes/subjects/staff accounts, and imports the 126 APSIT CSE-DS students with empty division and academic fields.

## Step 5: Launch Streamlit Application
```powershell
streamlit run app.py
```
Open **http://localhost:8501** in your browser.
