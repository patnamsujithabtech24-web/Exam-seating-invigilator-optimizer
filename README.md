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
| Students of the same course sit side by side | Courses are mixed so neighbours differ |
| Seating lists have to be typed again for the notice board | Printable seating plans are generated automatically |

---

## 2. What the project can do
- **Student, faculty, room and exam management** (add, view, delete, update duty limits, switch rooms on/off).
- **Bulk upload of class lists** from Excel or CSV (one sheet per class or branch).
- **Exam registration** by branch and semester in one click.
- **Mixed-course seating:** several exams in the same time slot share rooms, and courses alternate left-to-right and front-to-back.
- **Automatic invigilator assignment:** one teacher per hall, shared by all courses in that hall; least-loaded teacher first.
- **Reports:** exam summary, faculty workload and ranking, seating chart, invigilation duties, duty history.
- **Seating Map:** a colour-coded grid of every hall (rows x columns) with a "find your seat" list.
- **Seating Notice:** roll-number lookup, one table per room to stick on the door, and one list by roll number for the main notice board; downloadable as HTML (print or save as PDF) and CSV.
- **Login page and dashboard** with a purple theme, plus green (success) and red (validation error) alert cards.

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
| Created by | `schema.sql`: 8 tables, 4 triggers, 4 views and sample data |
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
2. The students of each exam (sorted by roll number) are **interleaved**, one from each course in turn.
3. Seats are filled hall by hall. Inside a hall, each row is rotated by one place more than the row before it, so the same course never sits directly in front of or behind itself.
4. Everything is saved in **one transaction**: if there are not enough seats, nothing is saved.
5. If a rule is broken, the database trigger refuses it and the red alert shows the reason.

**Invigilator algorithm (Invigilator Allocation page)**
1. Only halls that have students are listed.
2. If the same hall already has a teacher for another exam at the same time, that same teacher is reused.
3. Otherwise the teacher with the fewest duties who is free and under the limit is chosen. Each candidate is tried safely; if a trigger refuses, the next candidate is tried.
4. One **shift** (same teacher, same hall, same time slot) counts as **one duty**, even when several courses share the hall.

---

## 5. Project files: what is kept where

```
DBMS_Project/
├── app.py                      # The Streamlit application: all pages and the allocation logic
├── ui.py                       # Purple theme, login page, success/error alert cards
├── schema.sql                  # Creates the 8 tables, triggers, views and a little sample data
├── migration_shared_rooms.sql  # Updates an OLDER database (shared rooms, duty counting)
├── gsv_sample_students.xlsx    # 276 sample students modelled on a real hall seating sheet
├── gsv_demo_setup.sql          # Halls, teachers, 8 exams and registrations for the GSV demo
├── sample_students.xlsx         # Small Excel file for trying the bulk upload
├── test_blocked_cases.py       # Tries to break every rule; checks the database refuses each one
├── verify_gsv_demo.py          # Checks the GSV demo result (seating, neighbours, invigilators)
├── requirements.txt            # Python packages to install
├── .streamlit/config.toml      # Theme colours for Streamlit
├── .gitignore                  # Files Git should ignore (cache, secrets)
└── README.md                   # This file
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

A helper function, `exam_span(exam_id)`, turns an exam's date, time and duration into a time range so overlaps can be detected.

### Four views (the reports)
| View | Shows |
|---|---|
| `v_exam_summary` | Per exam: registered, seated and invigilator counts |
| `v_faculty_workload` | Per teacher: duties, limit, remaining, rank |
| `v_seating_chart` | Every seat with room, row, column, student and course |
| `v_invigilation_details` | Exam, date, time, hall and teacher |

Other database concepts used: primary and foreign keys, joins, aggregates (`COUNT`, `RANK`), transactions with savepoints, and conflict detection.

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
psql -U postgres -d examdb -f schema.sql
```
**Warning:** `schema.sql` deletes and recreates all tables, so run it only on a new or disposable database.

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
| **Dashboard** | See counts (students, faculty, exams, rooms), the upcoming exam, the workflow and each exam's status |
| **Students** | *Add one student* with the form, or *Upload Excel / CSV* for many. Each Excel sheet is one class or branch. Needed columns: Roll No, Name, Semester (Branch and Section are optional; the sheet name is used if Branch is missing). A preview is shown before saving, and students already in the database are skipped |
| **Faculty** | Add teachers with a **Max duties** limit, update the limit, delete |
| **Rooms** | Add halls with rows, columns and capacity. **Toggle availability** marks a hall unusable (for example, under repair); it is then ignored by seating |
| **Exams & Registration** | Add exams (course code, date, start time, duration). Then register students by **branch and semester** in one click. Students with a time clash are skipped and counted |
| **Seating Allocation** | Pick the exams held at the same time and the halls to use, then click **Auto-allocate seats (courses mixed)**. *Clear seating for these exams* lets you redo it |
| **Invigilator Allocation** | Pick an exam and click **Auto-assign**, or use *Manual assignment*. A red alert explains any refused choice |
| **Seating Map** | Choose a date and time to see each hall as a colour-coded grid; download the printable HTML or the CSV |
| **Seating Notice** | Look up a roll number, or view tables by room (for the hall door) or by roll number (for the main notice board) |
| **Reports** | Five tabs: exam summary, faculty workload (with chart), seating chart, invigilation duties, duty history |
├── report_queries.sql git add .
git commit -m "Add software requirements, database configuration and report queries"
git push

**Green card** = the action worked. **Red card** = the database refused it because a rule would be broken; read the message.

---

## 9. Demo with sample data (GSV halls)
This demo is modelled on a real hall seating sheet: 3 halls of 8 rows x 12 columns, with four different batches and branches side by side in every row. The students' names are placeholders, the time (14:00) is an assumption, and the course codes are made up.

```powershell
# 1. In the app: Students -> Upload Excel / CSV -> choose gsv_sample_students.xlsx
#    Expect "276 valid students across 4 branch(es)", then click "Import these students"

# 2. Create the halls, teachers, 8 exams and registrations (upload the students FIRST)
psql -U postgres -d examdb -f gsv_demo_setup.sql

# 3. In the app -> Seating Allocation:
#    select the 8 exams of 07 Dec 2026 (ME23, ME24, EE24, EE25, CE24, CE23, AI23, AI24)
#    use ONLY Manthan No.1, 2, 3 (remove R101, R102, R201 from "Rooms to use")
#    click "Auto-allocate seats"

# 4. In the app -> Invigilator Allocation: select each of the 8 exams and click "Auto-assign"

# 5. Check the result
python verify_gsv_demo.py
```
**Expected result:** 276 of 276 students seated (halls hold 96, 96 and 84), no duplicate seats, no same-course neighbours, one teacher per hall, and `9 of 9 checks passed`.

---

## 10. How to test and check everything

| Command | What it does |
|---|---|
| `python test_blocked_cases.py` | Tries to **break every rule** on purpose (30 checks: clashes, duplicate seats, capacity, unavailable rooms, duty limits, invalid data) and checks the database refuses each. It rolls back at the end, so it never changes your data |
| `python verify_gsv_demo.py` | After the GSV demo, checks seating, neighbours, invigilators and limits (9 checks). It only reads the database |

Both read `DATABASE_URL` (set in Step 4). Expected final lines: `30 of 30 checks passed.` and `9 of 9 checks passed.`

---

## 11. Troubleshooting

| Problem | Cause and fix |
|---|---|
| `'psql' is not recognized` | Add PostgreSQL to the terminal path: `$env:Path += ';C:\Program Files\PostgreSQL\18\bin'` |
| `password authentication failed` | Wrong password. Set it again with `$env:PGPASSWORD='...'`. Keep the password out of `DATABASE_URL` (characters like `@` break the link) |
| "Cannot connect to the database" in the app | The database is not running, or `DATABASE_URL` / `PGPASSWORD` was not set in this terminal |
| `ModuleNotFoundError: openpyxl` (or another package) | Run `pip install -r requirements.txt` |
| `ModuleNotFoundError: ui` | `ui.py` is missing from the folder next to `app.py` |
| Red alert: "Room ... is already used by an overlapping exam" | Your database is from an older version. Run `psql -U postgres -d examdb -f migration_shared_rooms.sql` |
| `gsv_demo_setup.sql` shows `INSERT 0 0` for registrations | The students were not uploaded yet. Upload the Excel first, then run the SQL again (it is safe to repeat) |
| Seating used the wrong halls, or too many teachers appear | "Rooms to use" still had old rooms selected. Clear the seating, keep only the 3 Manthan halls, and allocate again |
| Message about `use_container_width` in the terminal | A harmless Streamlit notice; the app works |
| Port 8501 already in use | Stop the other Streamlit run (Ctrl + C), or use `streamlit run app.py --server.port 8502` |

---

## 12. Limitations and future work
- Courses alternate only while several courses still have students left; when one course is much larger, its remaining students sit next to each other.
- The login is a simple demo (one admin user from settings), not a full user system with roles.
- The seating plan is generated from rules, not a mathematical optimizer; it is fast and conflict-free but not guaranteed to be the best possible.
- Sample data uses placeholder names, an assumed 14:00 time, and made-up course codes.
- Ideas for later: separate admin and teacher roles, PDF export, email or SMS of seat details to students, special arrangements (for example, students who need a front seat), and editing of exams after creation.

---

*Built as a DBMS course project using PostgreSQL, Python and Streamlit.*
