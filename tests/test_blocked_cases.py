"""Tries to BREAK every rule on purpose and checks the database blocks it.
Run:  python tests/test_blocked_cases.py      (uses DATABASE_URL; PGPASSWORD if the URL has no password)
Everything is rolled back at the end, so your data is never changed."""
import os
import psycopg

DSN = os.getenv("DATABASE_URL", "postgresql://postgres@localhost:5432/examdb")
conn = psycopg.connect(DSN)           # one big transaction, rolled back at the end
results = []


def blocked(label, sql, params=(), expect=""):
    """The statement MUST fail; the error text must contain `expect`."""
    try:
        with conn.transaction():      # savepoint
            conn.execute(sql, params)
        results.append((False, label, "NOT blocked!"))
    except psycopg.Error as e:
        msg = e.diag.message_primary or str(e)
        results.append((expect.lower() in msg.lower(), label, msg))


def allowed(label, sql, params=()):
    """The statement MUST succeed."""
    try:
        with conn.transaction():
            conn.execute(sql, params)
        results.append((True, label, "accepted"))
    except psycopg.Error as e:
        results.append((False, label, "wrongly rejected: " + (e.diag.message_primary or str(e))))


def one(sql, params=()):
    """Return the first value of a query (for example an id)."""
    return conn.execute(sql, params).fetchone()[0]


# ---------------------------------------------------------------- setup
S = {r: one("SELECT student_id FROM students WHERE roll_no=%s", (r,)) for r in ("CS001", "CS002", "CS003", "CS004")}
for r in ("TECE1", "TECE2"):
    S[r] = one("INSERT INTO students(roll_no,name,branch,semester,section) VALUES (%s,%s,'ECE',5,'A') RETURNING student_id", (r, r))
F = {n: one("SELECT faculty_id FROM faculty WHERE name LIKE %s", (n + "%",)) for n in ("Dr. Sharma", "Dr. Deshmukh")}
R = {n: one("SELECT room_id FROM rooms WHERE room_name=%s", (n,)) for n in ("R101", "R102", "R201")}


def new_exam(code, day, start="10:00", dur=180):
    """Insert a test exam at the given date and time and return its id."""
    return one("INSERT INTO exams(course_code,exam_date,start_time,duration_min) "
               "VALUES (%s, CURRENT_DATE+%s, %s, %s) RETURNING exam_id", (code, day, start, dur))


A = new_exam("T-A", 30)                 # main exam
B = new_exam("T-B", 30)                 # SAME time as A (shared sitting)
C = new_exam("T-C", 30, "11:00")        # overlaps A partly
D = new_exam("T-D", 31)                 # different day
reg = "INSERT INTO exam_registration(student_id,exam_id) VALUES (%s,%s)"
seat = "INSERT INTO seating_allocation(exam_id,room_id,student_id,seat_no) VALUES (%s,%s,%s,%s)"
duty = "INSERT INTO invigilation_duty(exam_id,room_id,faculty_id) VALUES (%s,%s,%s)"

# ---------------------------------------------------- 1. registration clash
allowed("Register CS001 for exam A", reg, (S["CS001"], A))
blocked("Same student, exam at the SAME time", reg, (S["CS001"], B), "clashing exam")
blocked("Same student, exam OVERLAPPING in time", reg, (S["CS001"], C), "clashing exam")
allowed("Same student, exam on a DIFFERENT day", reg, (S["CS001"], D))
blocked("Register the same student twice for one exam", reg, (S["CS001"], A), "duplicate key")

# ---------------------------------------------------------- 2. seating
blocked("Seat a student who is NOT registered", seat, (A, R["R101"], S["CS002"], 1), "not registered")
allowed("Seat CS001 in R101 seat 1", seat, (A, R["R101"], S["CS001"], 1))
blocked("Seat the same student twice in one exam", seat, (A, R["R101"], S["CS001"], 2), "duplicate key")
allowed("Register CS002", reg, (S["CS002"], A))
blocked("Two students on the SAME seat", seat, (A, R["R101"], S["CS002"], 1), "duplicate key")
allowed("Register ECE student for exam B (same time as A)", reg, (S["TECE1"], B))
blocked("Seat taken by another exam at the same time", seat, (B, R["R101"], S["TECE1"], 1), "already taken")
allowed("Shared room: exam B uses a free seat in R101", seat, (B, R["R101"], S["TECE1"], 2))
allowed("Register CS003", reg, (S["CS003"], A))
blocked("Seat number beyond room capacity (R102 has 16)", seat, (A, R["R102"], S["CS003"], 17), "outside room capacity")
conn.execute("UPDATE rooms SET available=FALSE WHERE room_id=%s", (R["R201"],))
blocked("Use a room marked unavailable", seat, (A, R["R201"], S["CS003"], 1), "not available")
conn.execute("UPDATE rooms SET available=TRUE WHERE room_id=%s", (R["R201"],))

# ---------------------------------------------------------- 3. invigilation
blocked("Teacher for a room with NO students", duty, (A, R["R102"], F["Dr. Sharma"]), "no students seated")
allowed("Assign Dr. Sharma to R101 for exam A", duty, (A, R["R101"], F["Dr. Sharma"]))
allowed("SAME teacher, same room, shared exam B (allowed)", duty, (B, R["R101"], F["Dr. Sharma"]))
shifts = one("SELECT duties FROM v_faculty_workload WHERE faculty_id=%s", (F["Dr. Sharma"],))
results.append((shifts == 1, "Shared room, 2 exams = ONE duty for the teacher", f"duties counted = {shifts}"))
allowed("Register 2nd ECE student", reg, (S["TECE2"], B))
allowed("Seat 2nd ECE student in R201", seat, (B, R["R201"], S["TECE2"], 1))
blocked("Same teacher at the same time in ANOTHER room", duty, (B, R["R201"], F["Dr. Sharma"]), "overlapping duty")

# max-duty limit: Dr. Deshmukh has max_duties = 2
mx = one("SELECT max_duties FROM faculty WHERE faculty_id=%s", (F["Dr. Deshmukh"],))
for i in range(mx + 1):
    ex = new_exam(f"T-L{i}", 40 + i)
    conn.execute(reg, (S["CS004"], ex))
    conn.execute(seat, (ex, R["R101"], S["CS004"], 1))
    if i < mx:
        allowed(f"Dr. Deshmukh duty {i + 1} of {mx}", duty, (ex, R["R101"], F["Dr. Deshmukh"]))
    else:
        blocked(f"Dr. Deshmukh duty {i + 1} (limit is {mx})", duty, (ex, R["R101"], F["Dr. Deshmukh"]), "max duty limit")

# ---------------------------------------------------------- 4. data rules
blocked("Room capacity bigger than rows x columns",
        "INSERT INTO rooms(room_name,num_rows,num_cols,capacity) VALUES ('BAD',2,2,10)", (), "check")
blocked("Semester 9 (must be 1 to 8)",
        "INSERT INTO students(roll_no,name,branch,semester,section) VALUES ('BAD1','x','CSE',9,'A')", (), "check")
blocked("Duplicate roll number",
        "INSERT INTO students(roll_no,name,branch,semester,section) VALUES ('CS001','x','CSE',5,'A')", (), "duplicate key")

# duty history trigger really logged the assignments
logged = one("SELECT COUNT(*) FROM duty_history WHERE action='ASSIGNED'")
results.append((logged >= 3, "Duty history trigger logged assignments", f"{logged} rows"))

conn.rollback()                         # leave the database exactly as it was
conn.close()

width = max(len(r[1]) for r in results)
for ok, label, msg in results:
    print(("PASS  " if ok else "FAIL  ") + label.ljust(width) + "  ->  " + msg)
passed = sum(r[0] for r in results)
print(f"\n{passed} of {len(results)} checks passed.")
raise SystemExit(0 if passed == len(results) else 1)
