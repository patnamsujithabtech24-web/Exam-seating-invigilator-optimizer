# Exam Seating and Invigilator Allocation Optimizer

A database-driven web app that seats students for exams and assigns invigilators, while PostgreSQL
blocks clashes (double-booked seats, rooms, teachers or students) and over-loaded faculty.

**Team:** Patnam Sujitha (24AI043), Pratima Chauhan (24AI045) · B.Tech AI & Data Science · DBMS project

## Features
- Student, faculty, room and exam management (bulk upload of class lists from Excel/CSV)
- Mixed-course seating: several exams in one time slot share rooms; neighbours always differ
- Automatic invigilator assignment (least-loaded teacher first, within duty limits)
- Printable seating plans for hall doors, roll-number lookup, reports and a dashboard
- 8 tables, 4 triggers, 4 views, transactions, primary/foreign/unique/check constraints

## Tech stack
Streamlit · Python · PostgreSQL · Psycopg 3 · pandas · openpyxl

## Setup
1. Install PostgreSQL and create a database: `createdb -U postgres examdb`
2. Load the schema and sample data: `psql -U postgres -d examdb -f schema.sql`
3. Install packages: `pip install -r requirements.txt`
4. Set the connection (PowerShell):
   ```
   $env:PGPASSWORD='YOUR_PASSWORD'
   $env:DATABASE_URL='postgresql://postgres@localhost:5432/examdb'
   ```
5. Run: `streamlit run app.py`  (demo login: `admin` / `admin123`; override with `APP_USER` / `APP_PASS`)

## GSV demo data (3 halls, 276 students, 8 exams)
1. In the app: **Students → Upload Excel / CSV** → `gsv_sample_students.xlsx`
2. `psql -U postgres -d examdb -f gsv_demo_setup.sql`
3. **Seating Allocation:** pick the 8 exams of 07 Dec 2026 and the 3 Manthan halls → Auto-allocate
4. **Invigilator Allocation:** Auto-assign for each exam
5. Check the result: `python verify_gsv_demo.py`

## Tests
`python test_blocked_cases.py` tries to break every rule (clashes, duplicates, limits) and checks the
database refuses each one. It rolls back, so it never changes your data.

## Files
| File | Purpose |
|---|---|
| `schema.sql` | Tables, triggers, views and sample data |
| `migration_shared_rooms.sql` | Update for an older database (shared rooms, duty counting) |
| `app.py`, `ui.py` | Streamlit application and purple theme |
| `gsv_sample_students.xlsx`, `gsv_demo_setup.sql` | Sample data modelled on a real hall seating sheet (names are placeholders) |
