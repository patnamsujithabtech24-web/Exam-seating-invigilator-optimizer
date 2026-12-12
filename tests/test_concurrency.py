"""Concurrency test: can two admins working at the SAME moment break a rule?

Each scenario opens two database sessions, A and B. A inserts a row but has not committed yet;
B then tries to insert a conflicting row at the same time. Finally both try to commit.
A correct database must end with only ONE of the two rows saved.

Triggers check rules with SELECT queries. Under PostgreSQL's default READ COMMITTED isolation,
B cannot see A's uncommitted row, so without locking both checks pass and both rows are saved.
sql/migration_concurrency.sql fixes this with row locks (SELECT ... FOR NO KEY UPDATE).

Run from the project folder:   python tests/test_concurrency.py
It creates its own test rows (codes starting with RACE, year 2030) and deletes them at the end.
"""
import os
import threading
import time

import psycopg

DSN = os.getenv("DATABASE_URL", "postgresql://postgres@localhost:5432/examdb")


def connect(autocommit=False):
    """Open a new database connection (each simulated admin gets its own)."""
    return psycopg.connect(DSN, autocommit=autocommit)


def setup(db):
    """Create two rooms, four exams, two teachers and seven students; return their ids."""
    ids = {}
    ids["ra"] = db.execute("INSERT INTO rooms(room_name,num_rows,num_cols,capacity) VALUES ('RACE-A',2,2,4) RETURNING room_id").fetchone()[0]
    ids["rb"] = db.execute("INSERT INTO rooms(room_name,num_rows,num_cols,capacity) VALUES ('RACE-B',2,2,4) RETURNING room_id").fetchone()[0]
    ex = "INSERT INTO exams(course_code,exam_date,start_time,duration_min) VALUES (%s,%s,%s,180) RETURNING exam_id"
    ids["e1"] = db.execute(ex, ("RACE1", "2030-01-01", "10:00")).fetchone()[0]   # e1 and e2 overlap
    ids["e2"] = db.execute(ex, ("RACE2", "2030-01-01", "10:00")).fetchone()[0]
    ids["e3"] = db.execute(ex, ("RACE3", "2030-01-02", "10:00")).fetchone()[0]   # e3 and e4 do not
    ids["e4"] = db.execute(ex, ("RACE4", "2030-01-03", "10:00")).fetchone()[0]
    fac = "INSERT INTO faculty(name,department,max_duties) VALUES (%s,'TEST',%s) RETURNING faculty_id"
    ids["f_free"] = db.execute(fac, ("RACE teacher limit 5", 5)).fetchone()[0]
    ids["f_one"] = db.execute(fac, ("RACE teacher limit 1", 1)).fetchone()[0]
    st = "INSERT INTO students(roll_no,name,branch,semester,section) VALUES (%s,%s,'TEST',1,'A') RETURNING student_id"
    for i in range(1, 8):
        ids[f"s{i}"] = db.execute(st, (f"RACE{i:03d}", f"Race student {i}")).fetchone()[0]
    reg = "INSERT INTO exam_registration(student_id,exam_id) VALUES (%s,%s)"
    seat = "INSERT INTO seating_allocation(exam_id,room_id,student_id,seat_no) VALUES (%s,%s,%s,%s)"
    # rooms that already have students, so duties are allowed there
    for s, e, r, n in (("s1", "e1", "ra", 1), ("s2", "e2", "rb", 1), ("s3", "e3", "ra", 1), ("s4", "e4", "rb", 1)):
        db.execute(reg, (ids[s], ids[e]))
        db.execute(seat, (ids[e], ids[r], ids[s], n))
    return ids


def cleanup(db):
    """Delete the RACE test rows so the database is left as it was."""
    db.execute("DELETE FROM invigilation_duty WHERE exam_id IN (SELECT exam_id FROM exams WHERE course_code LIKE 'RACE%')")
    db.execute("DELETE FROM duty_history WHERE exam_id IN (SELECT exam_id FROM exams WHERE course_code LIKE 'RACE%')")
    db.execute("DELETE FROM exams WHERE course_code LIKE 'RACE%'")          # cascades to registrations and seats
    db.execute("DELETE FROM students WHERE roll_no LIKE 'RACE%'")
    db.execute("DELETE FROM faculty WHERE name LIKE 'RACE teacher%'")
    db.execute("DELETE FROM rooms WHERE room_name LIKE 'RACE-%'")


def race(sql_a, params_a, sql_b, params_b, undo):
    """Run two inserts at the same moment in two sessions; return how many were saved."""
    a, b = connect(), connect()
    saved = []
    a.execute(sql_a, params_a)                 # A has inserted but not committed

    def session_b():
        """The second admin: tries the conflicting insert while the first transaction is still open."""
        try:
            b.execute(sql_b, params_b)         # with row locks this waits for A to finish
            b.commit()
            saved.append("B")
        except psycopg.Error:
            b.rollback()

    t = threading.Thread(target=session_b)
    t.start()
    time.sleep(0.5)                            # let B run its check while A is still open
    a.commit()
    saved.append("A")
    t.join(timeout=15)
    a.close(); b.close()
    with connect(autocommit=True) as db:
        db.execute(undo)
    return len(saved)


def main():
    """Run the four race scenarios and report whether each conflicting second save was refused."""
    db = connect(autocommit=True)
    cleanup(db)
    ids = setup(db)
    duty = "INSERT INTO invigilation_duty(exam_id,room_id,faculty_id) VALUES (%s,%s,%s)"
    seat = "INSERT INTO seating_allocation(exam_id,room_id,student_id,seat_no) VALUES (%s,%s,%s,%s)"
    reg = "INSERT INTO exam_registration(student_id,exam_id) VALUES (%s,%s)"
    db.execute(reg, (ids["s6"], ids["e1"]))   # s6 writes e1, s7 writes e2 (e1 and e2 overlap)
    db.execute(reg, (ids["s7"], ids["e2"]))
    undo_duty = f"DELETE FROM invigilation_duty WHERE faculty_id IN ({ids['f_free']},{ids['f_one']})"
    scenarios = [
        ("Teacher put in two halls at the same time",
         duty, (ids["e1"], ids["ra"], ids["f_free"]), duty, (ids["e2"], ids["rb"], ids["f_free"]), undo_duty),
        ("Teacher with a limit of 1 given two duties",
         duty, (ids["e3"], ids["ra"], ids["f_one"]), duty, (ids["e4"], ids["rb"], ids["f_one"]), undo_duty),
        ("Same seat given to two students of overlapping exams",
         seat, (ids["e1"], ids["ra"], ids["s6"], 2), seat, (ids["e2"], ids["ra"], ids["s7"], 2),
         f"DELETE FROM seating_allocation WHERE room_id={ids['ra']} AND seat_no=2"),
        ("Student registered for two exams at the same time",
         reg, (ids["s5"], ids["e1"]), reg, (ids["s5"], ids["e2"]),
         f"DELETE FROM exam_registration WHERE student_id={ids['s5']} AND exam_id IN ({ids['e1']},{ids['e2']})"),
    ]
    passed = 0
    for name, sa, pa, sb, pb, undo in scenarios:
        n = race(sa, pa, sb, pb, undo)
        ok = n == 1
        passed += ok
        print(f"{'PASS' if ok else 'FAIL'}  {name:<55} -> rows saved = {n} (must be 1)")
    cleanup(db)
    print(f"\n{passed} of {len(scenarios)} concurrency checks passed.")


if __name__ == "__main__":
    main()
