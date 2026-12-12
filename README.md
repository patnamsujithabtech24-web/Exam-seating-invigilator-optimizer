# Exam Seating and Invigilator Allocation Optimizer

A database-driven web application that **automatically seats students for exams and assigns invigilators (teachers)**,
while **PostgreSQL itself blocks every clash**: double-booked seats, rooms, teachers or students, and over-loaded faculty.

**Team:** Patnam Sujitha (24AI043) and Pratima Chauhan (24AI045) · B.Tech AI & Data Science · DBMS project

---

## Table of contents
1. [What problem does it solve?](#1-what-problem-does-it-solve)
2. [What the project can do](#2-what-the-project-can-do)
3. [Technologies used (and why)](#3-technologies-used-and-why)
4. [How it works](#4-how-it-works)
5. [Project files: what is kept where](#5-project-files-what-is-kept-where)
6. [Database design](#6-database-design)
7. [How to run it (step by step)](#7-how-to-run-it-step-by-step)
8. [How to use each page](#8-how-to-use-each-page)
9. [Demo with sample data (GSV halls)](#9-demo-with-sample-data-gsv-halls)
10. [How to test and check everything](#10-how-to-test-and-check-everything)
11. [Troubleshooting](#11-troubleshooting)
12. [Limitations and future work](#12-limitations-and-future-work)

---

## 1. What problem does it solve?
Arranging end-semester exams by hand (usually in Excel) is slow and error-prone:

| Manual problem | How this project handles it |
|---|---|
| The same seat, room or teacher gets booked twice | Unique constraints and triggers in PostgreSQL reject it |
| A room is over-filled or half empty | Capacity checks, and seats are filled room by room |
| Some teachers get far more duties than others | Least-loaded teacher is picked first, within a duty limit |
| A student has two exams at the same time | A trigger blocks the second registration |
| Students of the same course sit side by side | A neighbour-aware algorithm keeps the same course apart and reports any pair it cannot avoid |
| Two admins save at the same moment and both pass a check | Each trigger first locks the row it protects, so the second save waits and is then rejected |
| Seating lists have to be typed again for the notice board | Printable seating plans are generated automatically |

---

## 2. What the project can do
- **Student, faculty, room and exam management** (add, view, delete, update duty limits, switch rooms on/off).
- **Bulk upload of class lists** from Excel or CSV (one sheet per class or branch).
- **Exam registration** by branch and semester in one click.
- **Mixed-course seating:** several exams in the same time slot share rooms; each seat goes to a course that is not already beside or in front of it (`allocation.py`).
- **Automatic invigilator assignment:** one teacher per hall, shared by all courses in that hall; least-loaded teacher first.
- **Reports:** exam summary, faculty workload and ranking, seating chart, invigilation duties, duty history.
- **Seating Map:** a colour-coded grid of every hall (rows x columns) with a "find your seat" list.
- **Seating Notice:** roll-number lookup, one table per room to stick on the door, and one list by roll number for the main notice board; downloadable as HTML (print or save as PDF) and CSV.
- **SQL Queries page:** the report queries (SELECT/WHERE, joins, aggregates, subqueries, UPDATE, DELETE) with their live output.
- **Safe when used by several admins at once:** triggers lock the student, room or teacher row before checking a rule.
- **Lavender interface (same colours as the presentation):** login page, grouped menu (Records, Allocate, Publish), a dashboard with a five-step checklist for any sitting, one-click seating and invigilator allocation for a whole sitting, editable tables, a roll-number seat finder, printable hall plans, and green (success) and red (refused by the database) notes.

---

## 3. Technologies used (and why)

| Technology | Role |
|---|---|
| **PostgreSQL 18** | Stores all data and enforces the rules (constraints, triggers, views) |
| **Python 3.11** | Application logic (allocation algorithms) |
| **Psycopg 3** | Connects Python to PostgreSQL; runs SQL and transactions |
| **Streamlit** | Builds the web interface (forms, buttons, tables) |
| **pandas** | Handles tables of data and the Excel/CSV upload |
| **openpyxl** | Lets pandas read `.xlsx` Excel files |
| **Visual Studio Code** | Development environment |
| **Git and GitHub** | Version control and sharing |

### Software requirements
| Software | Version | Purpose |
|---|---|---|
| Operating system | Windows 10/11 (Linux and macOS also work) | Runs everything |
| Python | 3.11 or newer | Runs the application |
| PostgreSQL | 18 (also tested on 16) | The database |
| Python packages | see `requirements.txt` | streamlit, psycopg, pandas, openpyxl |
| Web browser | Chrome or Edge | Opens the app |
| Optional | VS Code, Git | Editing and version control |

### Database configuration
| Setting | Value used |
|---|---|
| Database name | `examdb` |
| User / host / port | `postgres` / `localhost` / `5432` |
| Connection | environment variable `DATABASE_URL` (the password goes in `PGPASSWORD`) |
| Created by | `sql/schema.sql`: 8 tables, 4 triggers, 4 views and sample data |
| App login | `admin` / `admin123` (change with `APP_USER` and `APP_PASS`) |

---

## 4. How it works

```
Admin  ->  Streamlit pages  ->  Python logic  ->  Psycopg  ->  PostgreSQL  ->  Seat plan and reports
(forms)    (7+ pages)           (allocation)      (SQL +        (tables, triggers,
                                                   transactions)  views)
```

**Seating algorithm (Seating Allocation page)**
1. You choose the exams held at the same time and the halls to use.
2. The students of each exam are kept in roll-number order. Seats are filled hall by hall, row by row.
3. Each seat goes to the course with the most students still waiting that is **not already sitting beside or in front of it**. If no such course is left and the halls have spare seats, the seat is left empty as a buffer. The original method (one student from each course in turn, with rows rotated) is also tried, and the plan with fewer same-course neighbours is kept. The app reports any pair it could not avoid. This code is in `allocation.py` and is unit-tested.
4. Everything is saved in **one transaction**: if there are not enough seats, nothing is saved.
5. If a rule is broken, the database trigger refuses it and the red alert shows the reason.

**Invigilator algorithm (Invigilator Allocation page)**
1. Only halls that have students are listed.
2. If the same hall already has a teacher for another exam at the same time, that same teacher is reused.
3. Otherwise the teacher with the fewest duties who is free and under the limit is chosen. Each candidate is tried safely; if a trigger refuses, the next candidate is tried.
4. One **shift** (same teacher, same hall, same time slot) counts as **one duty**, even when several courses share the hall.

**Several admins at the same time**
The triggers check rules with SELECT queries. Under PostgreSQL's default isolation level (READ COMMITTED) one session cannot see another session's unsaved rows, so two admins saving at the same moment could both pass the same check. Each checking trigger therefore starts by locking the row it protects (`SELECT ... FOR NO KEY UPDATE` on the student, room or teacher). The second save waits until the first is finished, then sees it and is rejected. `tests/test_concurrency.py` shows the problem and the fix.

---

## 5. Project files: what is kept where

```
DBMS_Project/
├── app.py                        # The Streamlit application: all pages and database helpers
├── allocation.py                 # Seating algorithm (pure Python, unit-tested)
├── report_queries.py             # Loads and safely runs the report queries
├── ui.py                         # Look and feel: page headers, notes, dashboard pieces, login page
├── requirements.txt              # Python packages to install
├── README.md                     # This file
├── .streamlit/config.toml        # Theme colours and fonts
├── .gitignore                    # Files Git should ignore (cache, secrets)
├── sql/
│   ├── schema.sql                # Creates the 8 tables, triggers, views and a little sample data
│   ├── migration_shared_rooms.sql  # Updates an OLDER database (shared rooms, duty counting)
│   ├── migration_concurrency.sql # Adds the row locks to an OLDER database
│   ├── gsv_demo_setup.sql        # Halls, teachers, 8 exams and registrations for the GSV demo
│   └── report_queries.sql        # The SQL queries used in the report and on the SQL Queries page
├── data/
│   ├── gsv_sample_students.xlsx  # 276 sample students modelled on a real hall seating sheet
│   └── sample_students.xlsx      # Small Excel file for trying the bulk upload
├── tests/
│   ├── test_blocked_cases.py     # Tries to break every rule; checks the database refuses each one
│   ├── verify_gsv_demo.py        # Checks the GSV demo result (seating, neighbours, invigilators)
│   ├── test_concurrency.py       # Two admins saving at the same moment
│   └── test_allocation.py        # Unit tests of the seating algorithm
├── scripts/
│   ├── run_report_queries.py     # Writes docs/query_outputs.md
│   └── compare_seating.py        # Old vs new seating: same-course neighbour pairs
├── docs/
│   ├── er_diagram.png / .mmd     # ER diagram (image and Mermaid source)
│   ├── normalization.md          # 1NF -> 2NF -> 3NF explanation
│   └── query_outputs.md          # Report queries with their results
├── assets/                       # Logo (SVG)
└── static/fonts/                 # Fonts used by the interface (SIL Open Font License), work offline
```

---

## 6. Database design

### Eight tables
| Table | Purpose | Key columns and rules |
|---|---|---|
| `students` | Student records | `roll_no` UNIQUE, `semester` CHECK 1 to 8, branch, section |
| `faculty` | Teachers | `max_duties` CHECK > 0, `email` UNIQUE |
| `rooms` | Exam halls | `capacity` CHECK <= rows x columns, `available` on/off |
| `exams` | Exam schedule | date, start time, `duration_min` CHECK 15 to 480, UNIQUE (course, date, time) |
| `exam_registration` | Which student writes which exam | UNIQUE (student, exam) |
| `seating_allocation` | Student to room and seat | UNIQUE (exam, student) and UNIQUE (exam, room, seat) |
| `invigilation_duty` | Teacher to room for an exam | UNIQUE (exam, room, faculty) |
| `duty_history` | Log of every duty added or removed | action, time (written by a trigger) |

### Four triggers (the rules)
| Trigger | Blocks |
|---|---|
| `registration_check` | A student registered for two exams that overlap in time |
| `seating_check` | Unregistered students, unavailable rooms, seats beyond capacity, a seat already taken by another exam at that time, full rooms |
| `duty_check` | A hall with no students, a teacher in two halls at the same time, a teacher over the duty limit |
| `duty_log` | (Not a block) records each assignment and removal in `duty_history` |

Each of the first three triggers starts by locking the student, room or teacher row it checks, so the rules also hold when several admins save at the same time (see section 4).

A helper function, `exam_span(exam_id)`, turns an exam's date, time and duration into a time range so overlaps can be detected.

### Four views (the reports)
| View | Shows |
|---|---|
| `v_exam_summary` | Per exam: registered, seated and invigilator counts |
| `v_faculty_workload` | Per teacher: duties, limit, remaining, rank |
| `v_seating_chart` | Every seat with room, row, column, student and course |
| `v_invigilation_details` | Exam, date, time, hall and teacher |

Other database concepts used: primary and foreign keys, joins, aggregates (`COUNT`, `RANK`), transactions with savepoints, row locking, and conflict detection.

The ER diagram is in `docs/er_diagram.png` and the normalization (1NF to 3NF) is explained in `docs/normalization.md`.

---

## 7. How to run it (step by step)

### Prerequisites
- **Python 3.11 or newer** (check with `python --version`)
- **PostgreSQL** (this project was built on version 18) and the password you set for the `postgres` user
- **VS Code** (optional) or any terminal

The commands below are for the **Windows PowerShell** terminal in VS Code. Lines starting with `#` are explanations.

### Step 1: Create the database
```powershell
# Let this terminal find PostgreSQL's tools (change 18 if your version differs)
$env:Path += ';C:\Program Files\PostgreSQL\18\bin'

# Give the password to PostgreSQL tools for this terminal (keep the single quotes)
$env:PGPASSWORD='YOUR_PASSWORD'

# Create an empty database called examdb
psql -U postgres -c "CREATE DATABASE examdb;"
```

### Step 2: Load the tables, triggers, views and sample data
```powershell
# Go to the project folder
cd "C:\path\to\DBMS_Project"

# Run the schema file (you will see CREATE TABLE, CREATE TRIGGER, ... lines)
psql -U postgres -d examdb -f sql/schema.sql
```
**Warning:** `sql/schema.sql` deletes and recreates all tables, so run it only on a new or disposable database.

### Step 3: Install the Python packages
```powershell
pip install -r requirements.txt
```

### Step 4: Tell the app where the database is
```powershell
# The password is NOT in this line on purpose; it comes from PGPASSWORD above
$env:DATABASE_URL='postgresql://postgres@localhost:5432/examdb'
```
These settings last only for the current terminal. Set them again in every new terminal.

### Step 5: Start the app
```powershell
streamlit run app.py
```
The browser opens at `http://localhost:8501`. Log in with **admin / admin123** (demo login; change it by setting `APP_USER` and `APP_PASS`). Press **Ctrl + C** in the terminal to stop the app.

---

## 8. How to use each page

Use the sidebar menu. The normal order is: **data, exams, registration, seating, invigilators, reports**.

| Page | What you do there |
|---|---|
| **Dashboard** | Pick a sitting (date and start time). Four figures (exams, students seated, halls in use, halls covered), a **five-step checklist** (records, registration, seating, invigilators, publish) where each step shows its status and an **Open** button, hall occupancy and teachers' duty load. The chosen sitting is remembered on the other pages |
| **Students** | Search the list by roll number or name and filter by branch. *Add one* with the form, or *Upload Excel / CSV* for many. Each Excel sheet is one class or branch. Needed columns: Roll No, Name, Semester (Branch and Section are optional; the sheet name is used if Branch is missing). A preview is shown before saving, and students already in the database are skipped |
| **Faculty** | See each teacher's duties; change **max duties** directly in the table and click *Save*. Add or delete teachers |
| **Rooms** | Add halls with rows, columns and capacity. Untick **available** in the table (and *Save*) to mark a hall unusable, for example under repair; it is then ignored by seating |
| **Exams & Registration** | See every exam with its registered, seated and invigilator counts. Add exams (course code, date, start time, duration). Register students by **branch and semester**: the page shows how many match before you click. Students with a time clash are skipped and counted |
| **Seating** | Pick a sitting: all its exams are seated together. Just enough of the largest halls are suggested (click a hall to add or remove it), with live figures for students waiting and free seats. Click **Seat N students**. *Clear seating* (with a confirmation) lets you redo it |
| **Invigilators** | Pick a sitting and click **Assign invigilators**: every hall gets one teacher. Or use *Assign a teacher by hand*; a red alert shows the database's reason for any refused choice |
| **Seating Map** | Choose a sitting, then all halls or one hall, to see it as a printable plan: front desk at the top, course colour and code on every seat, and a check for same-course neighbours. Download the HTML (one hall per page) or the CSV |
| **Seating Notice** | Type a roll number to get a seat card (hall, seat, row, column, date and time), or view lists by hall (for the door) or by roll number (for the notice board) |
| **Reports** | Five tabs: exam summary, faculty workload (with chart), seating chart, invigilation duties, duty history |
| **SQL Queries** | The queries from `sql/report_queries.sql` with their live output. UPDATE and DELETE are rolled back after showing their effect |

**Green card** = the action worked. **Red card** = the database refused it because a rule would be broken; read the message.

---

## 9. Demo with sample data (GSV halls)
This demo is modelled on a real hall seating sheet: 3 halls of 8 rows x 12 columns, with four different batches and branches side by side in every row. The students' names are placeholders, the time (14:00) is an assumption, and the course codes are made up.

```powershell
# 1. In the app: Students -> Upload Excel / CSV -> choose data/gsv_sample_students.xlsx
#    The preview shows "276 valid students, 4 branches, 0 rows skipped"; click "Import 276 students"

# 2. Create the halls, teachers, 8 exams and registrations (upload the students FIRST)
psql -U postgres -d examdb -f sql/gsv_demo_setup.sql

# 3. In the app -> Seating: pick the sitting "Mon 07 Dec 2026 · 14:00 (8 exams)".
#    The three Manthan halls are suggested; click "Seat 276 students"

# 4. In the app -> Invigilators: same sitting, click "Assign invigilators"

# 5. Check the result
python tests/verify_gsv_demo.py
```
**Expected result:** 276 of 276 students seated (halls hold 96, 96 and 84), no duplicate seats, no same-course neighbours, one teacher per hall, and `9 of 9 checks passed`.

---

## 10. How to test and check everything

| Command | What it does |
|---|---|
| `python tests/test_blocked_cases.py` | Tries to **break every rule** on purpose (30 checks: clashes, duplicate seats, capacity, unavailable rooms, duty limits, invalid data) and checks the database refuses each. It rolls back at the end, so it never changes your data. Run it before allocating seats: some checks expect empty halls |
| `python tests/verify_gsv_demo.py` | After the GSV demo, checks seating, neighbours, invigilators and limits (9 checks). It only reads the database |
| `python tests/test_concurrency.py` | Two sessions save conflicting rows at the same moment (teacher in two halls, over the duty limit, same seat twice, student in two clashing exams); only one may be saved (4 checks). It creates and deletes its own test rows |
| `python tests/test_allocation.py` | Unit tests of the seating algorithm: everyone seated once, no seat reused, same-course neighbours avoided, capacity errors (5 tests, no database needed) |
| `python scripts/run_report_queries.py` | Runs the report queries and writes them with their results to `docs/query_outputs.md` |
| `python scripts/compare_seating.py` | Compares the old round-robin seating with the new method (same-course neighbour pairs; no database needed) |

The database scripts read `DATABASE_URL` (set in Step 4). Expected final lines: `30 of 30 checks passed.`, `9 of 9 checks passed.` and `4 of 4 concurrency checks passed.`

---

## 11. Troubleshooting

| Problem | Cause and fix |
|---|---|
| `'psql' is not recognized` | Add PostgreSQL to the terminal path: `$env:Path += ';C:\Program Files\PostgreSQL\18\bin'` |
| `password authentication failed` | Wrong password. Set it again with `$env:PGPASSWORD='...'`. Keep the password out of `DATABASE_URL` (characters like `@` break the link) |
| "Cannot connect to the database" in the app | The database is not running, or `DATABASE_URL` / `PGPASSWORD` was not set in this terminal |
| `ModuleNotFoundError: openpyxl` (or another package) | Run `pip install -r requirements.txt` |
| `ModuleNotFoundError: ui` (or `allocation`, `report_queries`) | That `.py` file is missing from the folder next to `app.py` |
| Red alert: "Room ... is already used by an overlapping exam" | Your database is from an older version. Run `psql -U postgres -d examdb -f sql/migration_shared_rooms.sql`, then `sql/migration_concurrency.sql` |
| `sql/gsv_demo_setup.sql` shows `INSERT 0 0` for registrations | The students were not uploaded yet. Upload the Excel first, then run the SQL again (it is safe to repeat) |
| Seating used the wrong halls, or too many teachers appear | "Rooms to use" still had old rooms selected. Clear the seating, keep only the 3 Manthan halls, and allocate again |
| Port 8501 already in use | Stop the other Streamlit run (Ctrl + C), or use `streamlit run app.py --server.port 8502` |

---

## 12. Limitations and future work
- When one course is much larger than the others, a few same-course neighbours can be unavoidable; the app reports how many.
- The login is a simple demo (one admin user from settings), not a full user system with roles.
- The seating plan is generated from rules, not a mathematical optimizer; it is fast and conflict-free but not guaranteed to be the best possible.
- Sample data uses placeholder names, an assumed 14:00 time, and made-up course codes.
- Ideas for later: separate admin and teacher roles, PDF export, email or SMS of seat details to students, special arrangements (for example, students who need a front seat), and editing of exams after creation.

---

*Built as a DBMS course project using PostgreSQL, Python and Streamlit.*
