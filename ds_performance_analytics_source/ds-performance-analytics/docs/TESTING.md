# Testing Documentation — DS Performance Analytics System

## Automated Test Suite (`pytest`)
All automated tests reside under `tests/` and run against isolated temporary databases (`tmp_path`) so your runtime database is never modified.

### Test Modules
1. **`tests/test_database_phase2.py`**
   - `test_schema_sql_matches_orm_tables`: Confirms `database/schema.sql` and SQLAlchemy `Base.metadata` define the exact same 16 tables.
   - `test_connection_seed_and_idempotency`: Confirms 126-student roster seeding (`25107001`–`25107135`), zero invented marks/attendance/divisions, `bcrypt` hashes, and zero duplicate inserts on re-run.
   - `test_unique_and_check_constraints_prevent_duplicates`: Asserts `IntegrityError` on duplicate `student_uid`, duplicate `(division_id, roll_number)`, duplicate `Mark`, and `lectures_attended > lectures_conducted`.

2. **`tests/test_auth_analytics_phase3.py`**
   - `test_authentication_and_rbac_all_roles`: Tests login & RBAC guards for `Admin`, `HOD`, `Faculty`, and `Student`, plus invalid password rejection.
   - `test_exam_engine_configurable_rules`: Validates configurable IA aggregation (`AVG`), separate component pass checks, CBCS grading, and SGPA computation.
   - `test_analytics_risk_and_audited_updates`: Validates empty initial state, Admin assignment, audited marks/attendance writes, `AuditLog` entries, and bounds validation.

3. **`tests/test_student_import_mgmt.py`**
   - `test_pdf_extraction_validation_and_zero_invented_data`: Generates a 3-page PDF matching `DS Dept.pdf` (126 rows), verifies multi-word name extraction (`Harman Singh Banwait`), duplicate detection, and empty academics.
   - `test_admin_division_and_semester_assignment_and_search`: Verifies `Unassigned` search filtering, `A1` division assignment with roll generation, semester enrollments, and `Awaiting Data` risk state.

4. **`tests/test_reports_bulk_ui.py`**
   - `test_admin_crud_and_bulk_marks_attendance_imports`: Verifies Admin CRUD, bulk CSV marks/attendance validation & conflict detection, ReportLab `%PDF-` export, and OpenPyXL `.xlsx` export.
   - `test_streamlit_app_smoke_login_screen` & `test_all_pages_render_without_exceptions`: Uses `streamlit.testing.v1.AppTest` to render `app.py` and all 9 role-scoped pages with zero exceptions.

### Running Tests
```powershell
.\.venv\Scripts\python.exe -m pytest -v
```
*(Optional: Set `TEST_DATABASE_URL=mysql+pymysql://user:pass@127.0.0.1:3306/ds_test` to run Phase 2 constraint tests directly against MySQL 8.x.)*
