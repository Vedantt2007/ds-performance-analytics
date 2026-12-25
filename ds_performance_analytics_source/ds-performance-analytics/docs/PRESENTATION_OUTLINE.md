# Project Presentation Outline — DS Performance Analytics System

1. **Title & Problem Statement**
   - APSIT Department of CSE (Data Science): fragmented Excel sheets, manual SGPA/KT tracking, delayed defaulter identification, and lack of centralized division/semester insights.
2. **Objectives & Scope**
   - Role-based academic analytics platform for **Admin**, **HOD**, **Faculty**, and **Students** with zero hardcoded exam assumptions and strict data integrity.
3. **System Architecture & Tech Stack**
   - Layered Modular Monolith: Streamlit SaaS UI (Light/Dark) → RBAC Guards → Domain & Import Services → Configurable Exam & Risk Engines → SQLAlchemy 2.0 ORM → MySQL 8.x + Audit Logs.
4. **Normalized Database Design (16 Tables, 3NF)**
   - Separation of `students`, `divisions`, `semesters`, `exam_schemes`, `enrollments`, `marks`, monthly `attendance`, `audit_logs`, and `import_batches`.
5. **Source-of-Truth PDF / Excel / CSV Import & Admin Governance**
   - Live demo: importing the 126-student roster (`25107001`–`25107135`), duplicate prevention, Admin division (`A1`/`A2`/`A3`) & semester configuration.
6. **Faculty & Student Workflows**
   - `ExamScheme`-driven marks & monthly attendance templates, conflict preview, immutable audit trails, and personal Student SGPA/CGPA/attendance portal.
7. **HOD Executive Dashboard, Comparative Analytics & Explainable Risk Engine**
   - Division (`A1`/`A2`/`A3`) comparison, challenging subjects, and transparent rule-based risk flags with mentoring advice.
8. **Reporting, Testing & Future Roadmap**
   - Branded ReportLab PDF & OpenPyXL Excel downloads, 11 automated `pytest` + `AppTest` checks, and departmental rollout.
