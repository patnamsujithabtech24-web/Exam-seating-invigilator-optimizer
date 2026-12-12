"""Checks the GSV demo (07 Dec 2026) after you have allocated seats and invigilators.
Run:  python tests/verify_gsv_demo.py        (uses DATABASE_URL, default postgresql://postgres@localhost:5432/examdb)
It only READS the database."""
import os
import psycopg

DSN = os.getenv("DATABASE_URL", "postgresql://postgres@localhost:5432/examdb")
DAY = "2026-12-07"
db = psycopg.connect(DSN)
q = lambda sql, p=None: db.execute(sql, p).fetchall()
out = []


def check(label, ok, detail=""):
    """Record the result of one check (passed or not) with its label and details."""
    out.append((ok, label, detail))


# 1. every registered student has a seat
rows = q("SELECT course_code, registered, seated, invigilators FROM v_exam_summary WHERE exam_date=%s ORDER BY 1", (DAY,))
check("Every exam: registered = seated", rows and all(r[1] == r[2] and r[1] > 0 for r in rows),
      ", ".join(f"{r[0]} {r[2]}/{r[1]}" for r in rows))
# 2. no duplicate seats, no room over capacity
check("No duplicate seats", q("SELECT COUNT(*) FROM (SELECT room_id, seat_no FROM seating_allocation GROUP BY 1,2 HAVING COUNT(*)>1) x")[0][0] == 0)
over = q("""SELECT r.room_name, COUNT(*), r.capacity FROM v_seating_chart v JOIN rooms r USING (room_name)
            WHERE v.exam_date=%s GROUP BY r.room_name, r.capacity HAVING COUNT(*) > r.capacity""", (DAY,))
halls = q("SELECT room_name, COUNT(*) FROM v_seating_chart WHERE exam_date=%s GROUP BY 1 ORDER BY 1", (DAY,))
check("No hall over its capacity", not over, ", ".join(f"{h[0]}: {h[1]}" for h in halls))
# 3. neighbours
g = {(r[0], r[1], r[2]): r[3] for r in q("SELECT room_name, seat_row, seat_col, course_code FROM v_seating_chart WHERE exam_date=%s", (DAY,))}
lr = sum(1 for (rm, a, b), c in g.items() if g.get((rm, a, b + 1)) == c)
fb = sum(1 for (rm, a, b), c in g.items() if g.get((rm, a + 1, b)) == c)
check("No same-course neighbours left-right", lr == 0, f"{lr} pairs")
check("No same-course neighbours front-back", fb == 0, f"{fb} pairs")
# 4. invigilators
no_inv = q("""SELECT DISTINCT room_name FROM v_seating_chart v WHERE exam_date=%s AND NOT EXISTS
              (SELECT 1 FROM v_invigilation_details d WHERE d.room_name=v.room_name AND d.exam_date=v.exam_date)""", (DAY,))
check("Every hall that has students has an invigilator", not no_inv, ", ".join(r[0] for r in no_inv))
per = q("""SELECT room_name, STRING_AGG(DISTINCT faculty_name, ', '), COUNT(DISTINCT faculty_name)
           FROM v_invigilation_details WHERE exam_date=%s GROUP BY 1 ORDER BY 1""", (DAY,))
check("One teacher per hall (shared by all courses)", all(r[2] == 1 for r in per),
      "; ".join(f"{r[0]}: {r[1]}" for r in per))
clash = q("""SELECT d1.faculty_id FROM invigilation_duty d1 JOIN invigilation_duty d2
             ON d1.faculty_id = d2.faculty_id AND d1.room_id <> d2.room_id AND exam_span(d1.exam_id) && exam_span(d2.exam_id)""")
check("No teacher in two halls at the same time", not clash)
lim = q("SELECT name, duties, max_duties FROM v_faculty_workload WHERE duties > max_duties")
check("No teacher above the duty limit", not lim)

w = max(len(r[1]) for r in out)
for ok, label, detail in out:
    print(("PASS  " if ok else "FAIL  ") + label.ljust(w) + ("   " + detail if detail else ""))
print(f"\n{sum(r[0] for r in out)} of {len(out)} checks passed.")
