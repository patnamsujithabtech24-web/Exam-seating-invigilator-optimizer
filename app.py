"""Exam Seating and Invigilator Allocation Optimizer (Streamlit + psycopg + PostgreSQL)

Run:  streamlit run app.py
The database is set with the environment variable DATABASE_URL,
e.g. postgresql://postgres@localhost:5432/examdb (password in PGPASSWORD).

How the code is organised
-------------------------
- Database helpers .......... get_conn, query, run, delete_by_id
- Data-entry pages .......... Students (incl. Excel upload), Faculty, Rooms, Exams & Registration
- Allocation pages .......... Seating Allocation (uses allocation.py), Invigilator Allocation
- Output pages .............. Seating Map, Seating Notice, Reports, SQL Queries
- Main ...................... login, sidebar menu, page dispatch (bottom of the file)

All business rules (no clashes, capacity, duty limits) are enforced by constraints and
triggers in sql/schema.sql and sql/migration_shared_rooms.sql. The app shows the database's
error message whenever a rule is broken, so the same rules hold for any client, not just this UI.
"""
import os

import pandas as pd
import psycopg
import streamlit as st

import ui
from allocation import NotEnoughSeats, Room, count_same_course_pairs, plan_seats
from report_queries import load_queries, run_query

DSN = os.getenv("DATABASE_URL", "postgresql://postgres:postgres@localhost:5432/examdb")

st.set_page_config(page_title="Exam Optimizer", page_icon=":material/event_seat:", layout="wide")


# ================================================================ database helpers
@st.cache_resource
def _connect():
    """Open one shared connection. Autocommit: each statement is saved at once unless
    it runs inside an explicit `with conn.transaction():` block."""
    return psycopg.connect(DSN, autocommit=True)


def get_conn():
    """Return the shared connection, reconnecting if PostgreSQL was restarted or the link dropped."""
    conn = _connect()
    if conn.closed or conn.broken:
        _connect.clear()
        conn = _connect()
    return conn


def query(sql, params=None) -> pd.DataFrame:
    """Run a SELECT with parameters (%s placeholders, never string formatting) and return a DataFrame."""
    with get_conn().cursor() as cur:
        cur.execute(sql, params)
        cols = [c.name for c in cur.description]
        return pd.DataFrame(cur.fetchall(), columns=cols)


def run(sql, params=None, ok="Done."):
    """Execute a write statement; DB triggers/constraints raise readable errors."""
    try:
        with get_conn().cursor() as cur:
            cur.execute(sql, params)
        ui.ok(ok)
        return True
    except psycopg.Error as e:
        ui.err(e.diag.message_primary or str(e))
        return False


def delete_by_id(table, pk, label):
    """Small 'Delete <label>' expander. `table` and `pk` are fixed names from this file, never user input."""
    df = query(f"SELECT {pk} FROM {table} ORDER BY {pk}")
    if df.empty:
        return
    with st.expander(f"Delete {label}"):
        rid = st.selectbox("ID", df[pk], key=f"del_{table}")
        if st.button("Delete", key=f"btn_{table}"):
            if run(f"DELETE FROM {table} WHERE {pk} = %s", (int(rid),), "Deleted."):
                st.rerun()


# ================================================================ data-entry pages
# Column headings accepted in uploaded Excel/CSV files, mapped to our column names
COLUMN_ALIASES = {
    "roll_no": ["roll no", "roll_no", "rollno", "roll number", "roll", "reg no", "enrollment no"],
    "name": ["name", "student name", "student_name", "student"],
    "branch": ["branch", "department", "dept", "stream"],
    "semester": ["semester", "sem", "term"],
    "section": ["section", "sec", "division", "div"],
}


def normalize_sheet(df: pd.DataFrame, fallback_branch: str) -> pd.DataFrame:
    """Rename flexible column headings to our standard ones and clean values."""
    df = df.copy()
    df.columns = [str(c).strip().lower() for c in df.columns]
    rename = {}
    for std, names in COLUMN_ALIASES.items():
        for c in df.columns:
            if c in names and std not in rename.values():
                rename[c] = std
    df = df.rename(columns=rename)
    if "branch" not in df.columns:
        df["branch"] = fallback_branch          # sheet / file name used as branch
    if "section" not in df.columns:
        df["section"] = "A"
    for col in ["roll_no", "name", "semester"]:
        if col not in df.columns:
            raise ValueError(f"Column for '{col}' not found. Found columns: {list(df.columns)}")
    df = df[["roll_no", "name", "branch", "semester", "section"]].dropna(subset=["roll_no", "name"])
    for col in ["roll_no", "name", "branch", "section"]:
        df[col] = df[col].astype(str).str.strip()
    df["semester"] = pd.to_numeric(df["semester"], errors="coerce")
    return df


def import_students_ui():
    """Bulk upload: read every sheet of every file, preview valid and invalid rows, then insert all
    valid rows in ONE transaction. Roll numbers that already exist are skipped (ON CONFLICT DO NOTHING)."""
    st.write("Upload one or more Excel/CSV files. **Each sheet in an Excel file is treated as one class/branch.** "
             "Needed columns: Roll No, Name, Semester. Optional: Branch, Section "
             "(if Branch is missing, the sheet name is used).")
    files = st.file_uploader("Choose files", type=["xlsx", "csv"], accept_multiple_files=True)
    if not files:
        return
    frames = []
    for f in files:
        try:
            if f.name.lower().endswith(".csv"):
                sheets = {f.name.rsplit(".", 1)[0]: pd.read_csv(f)}
            else:
                sheets = pd.read_excel(f, sheet_name=None)   # all sheets
            for sname, raw in sheets.items():
                frames.append(normalize_sheet(raw, sname))
        except Exception as e:
            ui.err(f"{f.name}: {e}")
    if not frames:
        return
    data = pd.concat(frames, ignore_index=True)
    bad = data[data["semester"].isna() | ~data["semester"].between(1, 8)]
    good = data.drop(bad.index)
    good = good.assign(semester=good["semester"].astype(int)).drop_duplicates("roll_no")
    st.write(f"**Preview:** {len(good)} valid students found across "
             f"{good['branch'].nunique()} branch(es).")
    st.dataframe(good, width="stretch")
    if not bad.empty:
        st.warning(f"{len(bad)} rows skipped (semester missing or not 1-8):")
        st.dataframe(bad, width="stretch")
    if st.button("Import these students", type="primary"):
        added = 0
        try:
            with get_conn().transaction():
                with get_conn().cursor() as cur:
                    for r in good.itertuples():
                        cur.execute("INSERT INTO students(roll_no,name,branch,semester,section) "
                                    "VALUES (%s,%s,%s,%s,%s) ON CONFLICT (roll_no) DO NOTHING",
                                    (r.roll_no, r.name, r.branch, r.semester, r.section))
                        added += cur.rowcount
            ui.ok(f"Imported {added} new students. {len(good) - added} already existed and were skipped.")
        except psycopg.Error as e:
            ui.err(e.diag.message_primary or str(e))


def page_students():
    """Students: add one by one or upload whole classes; list and delete."""
    ui.header("Records", "Students", "Add students one by one, or upload whole class lists from Excel or CSV.", "02")
    tab1, tab2 = st.tabs(["Add one student", "Upload Excel / CSV (many students)"])
    with tab1:
        with st.form("add_student", clear_on_submit=True):
            c = st.columns(5)
            roll, name = c[0].text_input("Roll No"), c[1].text_input("Name")
            branch = c[2].text_input("Branch")
            sem = c[3].number_input("Semester", 1, 8, 1)
            sec = c[4].text_input("Section")
            if st.form_submit_button("Add student") and roll and name:
                run("INSERT INTO students(roll_no,name,branch,semester,section) VALUES (%s,%s,%s,%s,%s)",
                    (roll, name, branch, sem, sec), "Student added.")
    with tab2:
        import_students_ui()
    st.subheader("All students")
    st.dataframe(query("SELECT * FROM students ORDER BY branch, roll_no"), width="stretch")
    delete_by_id("students", "student_id", "student")


def page_faculty():
    """Faculty: add, list, change the maximum invigilation duties, delete."""
    ui.header("Records", "Faculty", "Teachers who can invigilate, and the most duties each one may take.", "03")
    with st.form("add_fac", clear_on_submit=True):
        c = st.columns(4)
        name, dept, email = c[0].text_input("Name"), c[1].text_input("Department"), c[2].text_input("Email")
        mx = c[3].number_input("Max duties", 1, 50, 5)
        if st.form_submit_button("Add faculty") and name:
            run("INSERT INTO faculty(name,department,email,max_duties) VALUES (%s,%s,%s,%s)",
                (name, dept, email or None, mx), "Faculty added.")
    st.dataframe(query("SELECT * FROM faculty ORDER BY faculty_id"), width="stretch")
    with st.expander("Update duty limit"):
        f = query("SELECT faculty_id, name FROM faculty")
        if not f.empty:
            fid = st.selectbox("Faculty", f.faculty_id, format_func=lambda i: f.set_index("faculty_id").name[i])
            new = st.number_input("New max duties", 1, 50, 5)
            if st.button("Update"):
                run("UPDATE faculty SET max_duties=%s WHERE faculty_id=%s", (new, int(fid)), "Updated.")
    delete_by_id("faculty", "faculty_id", "faculty")


def page_rooms():
    """Rooms: add (rows x columns, capacity), list, mark available/unavailable, delete.
    The CHECK constraint capacity <= num_rows * num_cols is enforced by the database."""
    ui.header("Records", "Rooms", "Exam halls with their rows, columns and usable seats.", "04")
    with st.form("add_room", clear_on_submit=True):
        c = st.columns(4)
        name = c[0].text_input("Room name")
        rows, cols = c[1].number_input("Rows", 1, 50, 5), c[2].number_input("Columns", 1, 50, 5)
        cap = c[3].number_input("Capacity", 1, 2500, 25)
        if st.form_submit_button("Add room") and name:
            run("INSERT INTO rooms(room_name,num_rows,num_cols,capacity) VALUES (%s,%s,%s,%s)",
                (name, rows, cols, cap), "Room added.")
    st.dataframe(query("SELECT * FROM rooms ORDER BY room_id"), width="stretch")
    with st.expander("Toggle availability"):
        r = query("SELECT room_id, room_name, available FROM rooms ORDER BY room_id")
        if not r.empty:
            rid = st.selectbox("Room", r.room_id, format_func=lambda i: r.set_index("room_id").room_name[i])
            if st.button("Toggle"):
                run("UPDATE rooms SET available = NOT available WHERE room_id=%s", (int(rid),), "Toggled.")
    delete_by_id("rooms", "room_id", "room")


def page_exams():
    """Exams: add and list exams; register all students matching a branch/semester filter.
    Each registration runs in its own savepoint, so a student blocked by the timetable-clash
    trigger is skipped without undoing the others."""
    ui.header("Records", "Exams & registration", "Schedule exams, then register the students who write them.", "05")
    with st.form("add_exam", clear_on_submit=True):
        c = st.columns(5)
        code, cname = c[0].text_input("Course code"), c[1].text_input("Course name")
        d, t = c[2].date_input("Date"), c[3].time_input("Start time")
        dur = c[4].number_input("Duration (min)", 15, 480, 180, step=15)
        if st.form_submit_button("Add exam") and code:
            run("INSERT INTO exams(course_code,course_name,exam_date,start_time,duration_min) VALUES (%s,%s,%s,%s,%s)",
                (code, cname, d, t, dur), "Exam added.")
    st.dataframe(query("SELECT * FROM exams ORDER BY exam_date, start_time"), width="stretch")

    st.subheader("Register students")
    ex = query("SELECT exam_id, course_code, exam_date FROM exams ORDER BY exam_date")
    if ex.empty:
        return
    labels = {r.exam_id: f"{r.course_code} ({r.exam_date})" for r in ex.itertuples()}
    eid = st.selectbox("Exam", ex.exam_id, format_func=labels.get)
    c = st.columns(3)
    branch = c[0].text_input("Branch filter (blank = all)")
    sem = c[1].number_input("Semester filter (0 = all)", 0, 8, 0)
    if c[2].button("Register matching students", type="primary"):
        studs = query("SELECT student_id FROM students WHERE (%s='' OR branch=%s) AND (%s=0 OR semester=%s)",
                      (branch, branch, sem, sem))
        ok = skipped = 0
        for sid in studs.student_id:
            try:
                with get_conn().transaction():  # savepoint per student
                    get_conn().execute("INSERT INTO exam_registration(student_id,exam_id) VALUES (%s,%s) "
                                       "ON CONFLICT DO NOTHING", (int(sid), int(eid)))
                ok += 1
            except psycopg.Error:
                skipped += 1  # time clash trigger fired
        st.info(f"Processed {ok}, skipped {skipped} due to timetable clashes.")
    st.caption("Registered: " + str(query("SELECT COUNT(*) c FROM exam_registration WHERE exam_id=%s",
                                          (int(eid),)).c[0]))
    delete_by_id("exams", "exam_id", "exam")


# ================================================================ allocation pages
def exam_labels():
    """All exams plus a readable label 'CODE | date time' for drop-downs."""
    ex = query("SELECT exam_id, course_code, exam_date, start_time FROM exams ORDER BY exam_date, start_time")
    return ex, {r.exam_id: f"{r.course_code} | {r.exam_date} {str(r.start_time)[:5]}" for r in ex.itertuples()}


def page_seating():
    """Seat the registered students of one or more exams held at the same time.

    Steps: collect waiting students -> read seats already used in that time slot ->
    plan with allocation.plan_seats -> insert every seat in ONE transaction.
    If a trigger rejects any row (capacity, room availability, seat clash) nothing is saved."""
    ui.header("Allocate", "Seating", "Seat every registered student. Courses are mixed so neighbours write different papers.", "06")
    ex, labels = exam_labels()
    rooms = query("SELECT room_id, room_name, capacity, num_cols FROM rooms WHERE available ORDER BY capacity DESC")
    if ex.empty or rooms.empty:
        st.warning("Add exams and available rooms first.")
        return
    rmap = rooms.set_index("room_id")
    eids = [int(e) for e in st.multiselect(
        "Exams in this sitting (pick exams held at the SAME time; their students are mixed together)",
        list(ex.exam_id), format_func=labels.get)]
    chosen = st.multiselect("Rooms to use (filled in order)", list(rooms.room_id), default=list(rooms.room_id),
                            format_func=lambda i: f"{rmap.room_name[i]} (cap {rmap.capacity[i]})")
    if not eids:
        return
    c1, c2 = st.columns(2)
    if c1.button("Auto-allocate seats (courses mixed)", type="primary"):
        # 0. the chosen exams must overlap in time, otherwise they cannot share a sitting
        same_slot = query("SELECT bool_and(exam_span(e) && exam_span(%s)) AS ok FROM unnest(%s::int[]) AS e",
                          (eids[0], eids)).ok[0]
        if not same_slot:
            ui.err("Pick only exams held at the same time. Seat other time slots separately. Nothing was saved.",
                   "Different time slots")
            return
        # 1. waiting students of every chosen exam, in roll-number order
        groups = {e: query("""SELECT r.student_id FROM exam_registration r JOIN students s USING(student_id)
                              WHERE r.exam_id=%s AND NOT EXISTS (SELECT 1 FROM seating_allocation a
                              WHERE a.exam_id=r.exam_id AND a.student_id=r.student_id)
                              ORDER BY s.roll_no""", (e,)).student_id.astype(int).tolist() for e in eids}
        # 2. seats already used in these rooms by any exam held at the same time
        taken = {}
        for rid in chosen:
            t = query("SELECT DISTINCT seat_no, exam_id FROM seating_allocation WHERE room_id=%s "
                      "AND exam_span(exam_id) && exam_span(%s)", (int(rid), eids[0]))
            taken[int(rid)] = dict(zip(t.seat_no.astype(int), t.exam_id.astype(int)))
        rooms_used = [Room(int(r), int(rmap.capacity[r]), int(rmap.num_cols[r])) for r in chosen]
        try:
            # 3. plan in Python (neighbour-aware), then save everything in ONE transaction
            plan, pairs = plan_seats(groups, rooms_used, taken)
            with get_conn().transaction():          # all-or-nothing: a trigger error undoes every insert
                with get_conn().cursor() as cur:
                    cur.executemany("INSERT INTO seating_allocation(exam_id,room_id,student_id,seat_no) "
                                    "VALUES (%s,%s,%s,%s)", plan)
            note = ("No two students of the same course sit side by side or one behind the other."
                    if pairs == 0 else
                    f"{pairs} same-course neighbour pair(s) could not be avoided with these rooms; "
                    "add a room to spread students out.")
            ui.ok(f"Seated {len(plan)} students. {note}", "Allocation completed")
        except NotEnoughSeats as e:
            ui.err(str(e))
        except psycopg.Error as e:
            ui.err(e.diag.message_primary or str(e))
    if c2.button("Clear seating for these exams"):
        run("DELETE FROM seating_allocation WHERE exam_id = ANY(%s)", (eids,), "Seating cleared.")
    st.dataframe(query("SELECT course_code, room_name, seat_no, seat_row, seat_col, roll_no, student_name "
                       "FROM v_seating_chart WHERE exam_id = ANY(%s) ORDER BY room_name, seat_no", (eids,)),
                 width="stretch")


def page_invigilation():
    """Give every room that has students one invigilator.

    Auto-assign tries, for each room: (1) the teacher already in that room for another exam of the
    same sitting, so one teacher covers the whole room; then (2) the least-loaded teachers with
    duties left. The duty_check trigger rejects overlaps and over-limit duties, in which case the
    next candidate is tried. Manual assignment shows the trigger's message if a rule is broken."""
    ui.header("Allocate", "Invigilators", "Give every occupied hall one teacher, fairly and without clashes.", "07")
    ex = query("SELECT exam_id, course_code, exam_date FROM exams ORDER BY exam_date")
    if ex.empty:
        st.warning("No exams yet.")
        return
    labels = {r.exam_id: f"{r.course_code} ({r.exam_date})" for r in ex.itertuples()}
    eid = int(st.selectbox("Exam", ex.exam_id, format_func=labels.get))
    rooms = query("SELECT DISTINCT r.room_id, r.room_name FROM seating_allocation s "
                  "JOIN rooms r USING(room_id) WHERE s.exam_id=%s", (eid,))
    if rooms.empty:
        st.info("Allocate seating first, since only seated rooms need invigilators.")
        return

    if st.button("Auto-assign (least-loaded eligible faculty)", type="primary"):
        assigned = query("SELECT room_id FROM invigilation_duty WHERE exam_id=%s", (eid,)).room_id.tolist()
        for r in rooms.itertuples():
            if r.room_id in assigned:
                continue
            shared = query("SELECT DISTINCT d.faculty_id, f.name FROM invigilation_duty d JOIN faculty f USING(faculty_id) "
                           "WHERE d.room_id=%s AND d.exam_id<>%s AND exam_span(d.exam_id) && exam_span(%s)",
                           (int(r.room_id), eid, eid))   # teacher already in this room for a shared sitting
            general = query("SELECT faculty_id, name FROM v_faculty_workload "
                            "WHERE remaining > 0 ORDER BY duties, faculty_id")
            cands = pd.concat([shared, general]).drop_duplicates("faculty_id")
            done = False
            for c in cands.itertuples():
                try:
                    with get_conn().transaction():
                        get_conn().execute("INSERT INTO invigilation_duty(exam_id,room_id,faculty_id) "
                                           "VALUES (%s,%s,%s)", (eid, int(r.room_id), int(c.faculty_id)))
                    ui.ok(f"{r.room_name} → {c.name}")
                    done = True
                    break
                except psycopg.Error:
                    continue  # clash or limit; try next candidate
            if not done:
                ui.err(f"No eligible faculty for {r.room_name}.")

    with st.expander("Manual assignment"):
        fac = query("SELECT faculty_id, name, duties, max_duties FROM v_faculty_workload ORDER BY name")
        rid = st.selectbox("Room", rooms.room_id, format_func=lambda i: rooms.set_index("room_id").room_name[i])
        fid = st.selectbox("Faculty", fac.faculty_id,
                           format_func=lambda i: f"{fac.set_index('faculty_id').name[i]} "
                                                 f"({fac.set_index('faculty_id').duties[i]}/"
                                                 f"{fac.set_index('faculty_id').max_duties[i]})")
        if st.button("Assign"):
            run("INSERT INTO invigilation_duty(exam_id,room_id,faculty_id) VALUES (%s,%s,%s)",
                (eid, int(rid), int(fid)), "Assigned.")
    if st.button("Remove all duties for this exam"):
        run("DELETE FROM invigilation_duty WHERE exam_id=%s", (eid,), "Removed.")
    st.dataframe(query("SELECT room_name, faculty_name, department FROM v_invigilation_details "
                       "WHERE exam_id=%s ORDER BY room_name", (eid,)), width="stretch")


# ================================================================ output pages
def page_reports():
    """Read-only reports; each tab reads one database view (joins + aggregates live in SQL)."""
    ui.header("Publish", "Reports", "Live summaries read from the database views.", "10")
    t1, t2, t3, t4, t5 = st.tabs(["Exam summary", "Faculty workload", "Seating chart",
                                  "Invigilation duties", "Duty history"])
    t1.dataframe(query("SELECT * FROM v_exam_summary ORDER BY exam_date, start_time"), width="stretch")
    wl = query("SELECT * FROM v_faculty_workload ORDER BY duty_rank, name")
    t2.dataframe(wl, width="stretch")
    if not wl.empty:
        t2.bar_chart(wl.set_index("name")[["duties", "max_duties"]])
    t3.dataframe(query("SELECT * FROM v_seating_chart ORDER BY exam_date, room_name, seat_no"), width="stretch")
    t4.dataframe(query("SELECT * FROM v_invigilation_details ORDER BY exam_date, room_name"), width="stretch")
    t5.dataframe(query("SELECT * FROM duty_history ORDER BY logged_at DESC"), width="stretch")  # trigger-written log


def page_sql_queries():
    """Shows every query from sql/report_queries.sql with its live result (for the report and demo).
    UPDATE / DELETE run inside a rolled-back transaction, so the data is never changed here."""
    ui.header("Publish", "SQL queries", "Queries from sql/report_queries.sql, run live on this database. "
              "UPDATE and DELETE are rolled back after showing their effect.", "11")
    queries = load_queries()
    kinds = ["All"] + sorted({q.kind for q in queries})
    pick = st.segmented_control("Type", kinds, default="All")
    for q in queries:
        if pick not in (None, "All") and q.kind != pick:
            continue
        with st.expander(f"{q.title}  ·  {q.kind}", expanded=False):
            st.code(q.sql + ";", language="sql")
            try:
                cols, rows = run_query(get_conn(), q)
                st.caption(f"{len(rows)} row(s)" + ("  ·  rolled back" if q.kind in ("UPDATE", "DELETE") else ""))
                if cols:
                    st.dataframe(pd.DataFrame(rows, columns=cols), hide_index=True, width="stretch")
            except psycopg.Error as e:
                ui.err(e.diag.message_primary or str(e))


def build_notice_html(df: pd.DataFrame, title: str) -> str:
    """Printable page: one room per printed page, ready for the exam-room door."""
    parts = [f"<html><head><meta charset='utf-8'><title>{title}</title><style>{ui.NOTICE_CSS}</style></head><body>"]
    for room, g in df.groupby("Room"):
        info = g.iloc[0]
        parts.append(f"<div class='pb'><div class='eb'>{title}</div><h1>Room {room}</h1>"
                     f"<h2>{', '.join(g['Course'].unique())} &nbsp;·&nbsp; {info['Date']} &nbsp;·&nbsp; {info['Time']}"
                     f" &nbsp;·&nbsp; {len(g)} students</h2>"
                     + g[["Seat No", "Row", "Column", "Roll No", "Name"]].to_html(index=False, border=0)
                     + "</div>")
    parts.append("</body></html>")
    return "".join(parts)


def page_notice():
    """Notice-board output: roll-number lookup, per-room tables and a printable page."""
    ui.header("Publish", "Seating notice", "Roll-number lookup and lists for the main notice board.", "09")
    dates = query("SELECT DISTINCT e.exam_date FROM seating_allocation s "
                  "JOIN exams e ON e.exam_id = s.exam_id ORDER BY e.exam_date")
    if dates.empty:
        st.info("No seating yet. Allocate seating first.")
        return

    st.subheader("Student lookup")
    roll = st.text_input("Enter your roll number to find your room and seat")
    if roll:
        r = query("SELECT roll_no AS \"Roll No\", student_name AS \"Name\", course_code AS \"Course\", "
                  "exam_date AS \"Date\", start_time AS \"Time\", room_name AS \"Room\", "
                  "seat_no AS \"Seat No\", seat_row AS \"Row\", seat_col AS \"Column\" "
                  "FROM v_seating_chart WHERE roll_no ILIKE %s ORDER BY exam_date", (roll.strip(),))
        if r.empty:
            st.warning("No seat found.")
        else:
            st.dataframe(r, width="stretch")

    st.divider()
    d = st.selectbox("Exam date", dates.exam_date)
    df = query("SELECT room_name AS \"Room\", course_code AS \"Course\", exam_date AS \"Date\", "
               "start_time AS \"Time\", seat_no AS \"Seat No\", seat_row AS \"Row\", seat_col AS \"Column\", "
               "roll_no AS \"Roll No\", student_name AS \"Name\" "
               "FROM v_seating_chart WHERE exam_date=%s ORDER BY room_name, seat_no", (d,))
    df["Time"] = df["Time"].astype(str).str[:5]
    df["Date"] = df["Date"].astype(str)

    view = st.radio("View", ["By room (stick on room door)", "By roll number (main notice board)"],
                    horizontal=True)
    if view.startswith("By room"):
        for room, g in df.groupby("Room"):
            st.subheader(f"Room {room}: {', '.join(g['Course'].unique())} at {g['Time'].iloc[0]}")
            st.dataframe(g[["Seat No", "Row", "Column", "Roll No", "Name"]], hide_index=True, width="stretch")
    else:
        st.dataframe(df.sort_values("Roll No")[["Roll No", "Name", "Course", "Time", "Room",
                                               "Seat No", "Row", "Column"]],
                     hide_index=True, width="stretch")

    c = st.columns(2)
    c[0].download_button("Download printable page (open and press Ctrl+P)",
                         build_notice_html(df, f"Exam Seating Plan - {d}"),
                         file_name=f"seating_{d}.html", mime="text/html")
    c[1].download_button("Download as CSV", df.to_csv(index=False),
                         file_name=f"seating_{d}.csv", mime="text/csv")


def build_seat_map_html(df, rooms, duty):
    """Printable hall plan: one sheet per room (one room per printed page), drawn like the hall itself,
    with the front desk at the top. Each seat shows row-column, roll number and course code; the course
    colour helps the eye, but the printed code carries the meaning."""
    from datetime import datetime
    from html import escape
    codes = sorted(df.course_code.unique())
    colour = {c: ui.COURSE_COLOURS[i % len(ui.COURSE_COLOURS)] for i, c in enumerate(codes)}
    d0 = df.iloc[0]
    date = pd.to_datetime(d0.exam_date).strftime("%A, %d %B %Y")
    time = datetime.strptime(str(d0.start_time)[:5], "%H:%M").strftime("%I:%M %p").lstrip("0")
    h = [f"<html><head><meta charset='utf-8'><style>{ui.SEATMAP_CSS}</style></head><body>"]
    for rm in rooms.itertuples():
        sub = df[df.room_name == rm.room_name]
        if sub.empty:
            continue
        cells = {(r.seat_row, r.seat_col): r for r in sub.itertuples()}
        inv = escape(", ".join(duty.get(rm.room_name, [])) or "not assigned yet")
        counts = sub.course_code.value_counts()
        legend = "".join(f"<span style='background:{colour[c]}66;border-top:3px solid {colour[c]}'>{escape(c)}"
                         f" <em>{counts[c]}</em></span>" for c in codes if c in counts)
        h.append(f"<div class='sheet'><div class='top'><div><div class='eb'>Hall plan · {date} · {time}</div>"
                 f"<h1>{escape(rm.room_name)}</h1></div><div class='meta'>Invigilator <b>{inv}</b><br>"
                 f"Seated <b>{len(sub)}</b> of {rm.capacity} &nbsp;·&nbsp; {len(counts)} course(s)</div></div>"
                 f"<div class='legend'>{legend}</div><div class='front'>Front · invigilator's desk</div>"
                 f"<div class='grid' style='grid-template-columns:repeat({rm.num_cols},1fr)'>")
        for r in range(1, rm.num_rows + 1):
            for c in range(1, rm.num_cols + 1):
                x = cells.get((r, c))
                if x:
                    col = colour[x.course_code]
                    h.append(f"<div class='seat' style='background:{col}55;border-top-color:{col}'>"
                             f"<small>R{r}·C{c}</small><b>{escape(x.roll_no)}</b><small>{escape(x.course_code)}</small></div>")
                else:
                    h.append(f"<div class='seat empty'><small>R{r}·C{c}</small><b>—</b></div>")
        # real check, not a fixed message: count same-course neighbours in this room
        pairs = count_same_course_pairs(dict(zip(sub.seat_no, sub.course_code)), rm.num_cols)
        check = ("<span class='ok'>No two students of the same course sit side by side or one behind the other.</span>"
                 if pairs == 0 else f"<span class='warn'>{pairs} same-course neighbour pair(s) in this room.</span>")
        h.append(f"</div><div class='foot'>{check}<span>Exam Seating &amp; Invigilation Optimizer</span></div></div>")
    h.append("</body></html>")
    return "".join(h)


def page_seat_map():
    """Visual hall plan for one date + time: every room as a grid, coloured by course, with its invigilator."""
    import streamlit.components.v1 as components
    ui.header("Publish", "Seating map", "The hall plan to print and paste on each door.", "08")
    slots = query("SELECT DISTINCT exam_date, start_time FROM v_seating_chart ORDER BY 1, 2")
    if slots.empty:
        st.info("No seating allocated yet.")
        return
    opts = [(r.exam_date, r.start_time) for r in slots.itertuples()]
    sel = st.selectbox("Exam date and time", opts,
                       format_func=lambda s: f"{pd.Timestamp(s[0]).strftime('%a %d %b %Y')} · {str(s[1])[:5]}")
    df = query("SELECT * FROM v_seating_chart WHERE exam_date=%s AND start_time=%s ORDER BY room_name, seat_no", sel)
    rooms = query("SELECT room_name, num_rows, num_cols, capacity FROM rooms ORDER BY room_name")
    inv = query("SELECT room_name, faculty_name FROM v_invigilation_details WHERE exam_date=%s AND start_time=%s", sel)
    duty = {k: sorted(set(v)) for k, v in inv.groupby("room_name").faculty_name} if not inv.empty else {}
    doc = build_seat_map_html(df, rooms, duty)
    c1, c2 = st.columns(2)
    c1.download_button("Download printable plan (HTML)", doc, file_name=f"seating_{sel[0]}.html", mime="text/html")
    c2.download_button("Download student list (CSV)",
                       df[["roll_no", "student_name", "course_code", "room_name", "seat_row", "seat_col", "seat_no"]]
                       .sort_values("roll_no").to_csv(index=False), file_name=f"seating_{sel[0]}.csv", mime="text/csv")
    st.caption("Open the downloaded HTML in a browser and press Ctrl+P: each room prints on its own page.")
    components.html(doc, height=760, scrolling=True)


def page_dashboard():
    """Home page: one sitting (date + start time) at a glance: its readiness, hall occupancy and duty load.
    The next sitting is shown first; any other sitting can be picked. Every figure comes from a query."""
    from html import escape
    c = query("""SELECT (SELECT COUNT(*) FROM students) s, (SELECT COUNT(DISTINCT branch) FROM students) b,
                        (SELECT COUNT(*) FROM faculty) f,
                        (SELECT COUNT(DISTINCT faculty_id) FROM invigilation_duty) fd,
                        (SELECT COUNT(*) FROM rooms) r, (SELECT COUNT(*) FROM rooms WHERE available) ra,
                        (SELECT COUNT(*) FROM exams) e,
                        (SELECT COUNT(*) FROM exams WHERE exam_date >= CURRENT_DATE) eu,
                        (SELECT COUNT(*) FROM seating_allocation) seated,
                        -- one teacher in one hall in one time slot = one duty (same rule as duty_check)
                        (SELECT COUNT(*) FROM (SELECT DISTINCT d.faculty_id, d.room_id, e.exam_date, e.start_time
                                               FROM invigilation_duty d JOIN exams e USING (exam_id)) x) shifts""").iloc[0]
    sittings = query("""SELECT exam_date, start_time, COUNT(*) AS exams, exam_date >= CURRENT_DATE AS upcoming
                        FROM exams GROUP BY exam_date, start_time ORDER BY exam_date, start_time""")
    today = pd.Timestamp.now().strftime("%A, %d %B %Y")
    head, pick = st.columns([1.55, 1], gap="large", vertical_alignment="bottom")
    head.markdown(f"<div class='mast-l'><div class='eyebrow'><i>01</i>Exam cell · {today}</div>"
                  f"<h1>Every seat<br><em>accounted for.</em></h1><p>{c.seated} students seated · {c.shifts} "
                  f"invigilation duties · {c.eu} upcoming exam(s)</p></div>", unsafe_allow_html=True)
    summ, d, t = pd.DataFrame(), None, None
    with pick:
        if sittings.empty:
            st.markdown("<div class='eyebrow'>Sitting</div><p class='empty'>No exams scheduled yet.</p>",
                        unsafe_allow_html=True)
        else:
            up = sittings.index[sittings.upcoming]
            default = int(up[0]) if len(up) else len(sittings) - 1      # next sitting, else the latest one
            idx = st.selectbox("Sitting", sittings.index, index=default, format_func=lambda i: (
                f"{pd.Timestamp(sittings.exam_date[i]).strftime('%a %d %b %Y')} · {str(sittings.start_time[i])[:5]}"
                f"  ({sittings.exams[i]} exam{'s' if sittings.exams[i] != 1 else ''}"
                f"{', next' if i == default and len(up) else ''})"))
            d, t = sittings.exam_date[idx], sittings.start_time[idx]
            summ = query("SELECT course_code, registered, seated, invigilators FROM v_exam_summary "
                         "WHERE exam_date=%s AND start_time=%s ORDER BY course_code", (d, t))
            st.markdown("<div class='chips'>" + "".join(f"<span>{escape(x)}</span>" for x in summ.course_code)
                        + "</div>", unsafe_allow_html=True)
    st.markdown("<div class='mast-rule'></div>", unsafe_allow_html=True)
    ui.ledger([(c.s, "Students", f"in {c.b} branch(es)"), (c.f, "Faculty", f"{c.fd} on duty"),
               (c.r, "Halls", f"{c.ra} available"), (c.e, "Exams", f"{c.eu} upcoming")])

    left, right = st.columns([1.05, 1], gap="large")
    with left:
        if summ.empty:
            ui.panel("Readiness", "<p class='empty'>Add an exam to see its progress here.</p>")
        else:
            halls = query("SELECT COUNT(DISTINCT room_name) h FROM v_seating_chart WHERE exam_date=%s AND start_time=%s",
                          (d, t)).h[0]
            covered = query("SELECT COUNT(DISTINCT room_name) h FROM v_invigilation_details "
                            "WHERE exam_date=%s AND start_time=%s", (d, t)).h[0]
            rows = [("Seated", "of registered students", int(summ.seated.sum()), int(summ.registered.sum())),
                    ("Halls covered", "with an invigilator", int(covered), int(halls))]
            ui.panel("Readiness", ui.bar_list(rows), f"{len(summ)} exam(s) sharing the halls in this sitting")
        wl = query("SELECT name, department, duties, max_duties FROM v_faculty_workload "
                   "ORDER BY duties DESC, name LIMIT 6")
        if wl.empty:
            ui.panel("Duty load", "<p class='empty'>No faculty added yet.</p>")
        else:
            ui.panel("Duty load", ui.bar_list([(r.name, r.department, int(r.duties), int(r.max_duties))
                                               for r in wl.itertuples()], "capacity"), "Busiest teachers against their limit")
    with right:
        if summ.empty:
            ui.panel("Hall occupancy", "<p class='empty'>No sitting to show yet.</p>")
        else:
            occ = query("""SELECT s.room_name, r.capacity, COUNT(DISTINCT s.seat_no) AS seated,
                                  COALESCE(string_agg(DISTINCT i.faculty_name, ', '), 'no invigilator yet') AS inv
                           FROM v_seating_chart s JOIN rooms r ON r.room_name = s.room_name
                           LEFT JOIN v_invigilation_details i ON i.room_name = s.room_name
                                AND i.exam_date = s.exam_date AND i.start_time = s.start_time
                           WHERE s.exam_date=%s AND s.start_time=%s
                           GROUP BY s.room_name, r.capacity ORDER BY s.room_name""", (d, t))
            body = (ui.bar_list([(r.room_name, r.inv, int(r.seated), int(r.capacity)) for r in occ.itertuples()], "capacity")
                    if not occ.empty else "<p class='empty'>No seats allocated for this sitting yet.</p>")
            ui.panel("Hall occupancy", body, "Seated students against hall capacity")
        st.markdown("<div class='eyebrow' style='margin:.4rem 0 .6rem'>Go to</div>", unsafe_allow_html=True)
        for key in ("students", "exams", "seating", "invigilation", "seat_map"):
            st.page_link(PAGES[key], width="stretch")


# ================================================================ main: login, menu, dispatch
ui.inject_css()
if not st.session_state.get("auth"):
    ui.login()
    st.stop()

ui.logo()
# every page: (function, title in the menu, Material icon, address in the browser)
PAGES = {key: st.Page(fn, title=title, icon=f":material/{icon}:", url_path=key, default=(key == "dashboard"))
         for key, fn, title, icon in [
             ("dashboard", page_dashboard, "Dashboard", "space_dashboard"),
             ("students", page_students, "Students", "school"),
             ("faculty", page_faculty, "Faculty", "co_present"),
             ("rooms", page_rooms, "Rooms", "meeting_room"),
             ("exams", page_exams, "Exams & registration", "event_note"),
             ("seating", page_seating, "Seating", "event_seat"),
             ("invigilation", page_invigilation, "Invigilators", "supervisor_account"),
             ("seat_map", page_seat_map, "Seating map", "grid_view"),
             ("notice", page_notice, "Seating notice", "campaign"),
             ("reports", page_reports, "Reports", "bar_chart"),
             ("sql", page_sql_queries, "SQL queries", "database")]}
nav = st.navigation({"Overview": [PAGES["dashboard"]],
                     "Records": [PAGES[k] for k in ("students", "faculty", "rooms", "exams")],
                     "Allocate": [PAGES["seating"], PAGES["invigilation"]],
                     "Publish": [PAGES[k] for k in ("seat_map", "notice", "reports", "sql")]})
with st.sidebar:
    st.markdown(f"<div class='side-foot'>Signed in as <b>{st.session_state.get('user', 'admin')}</b><br>"
                "PostgreSQL · Streamlit</div>", unsafe_allow_html=True)
    if st.button("Sign out", icon=":material/logout:", width="stretch"):
        st.session_state.auth = False
        st.rerun()
try:
    nav.run()
except psycopg.OperationalError as e:
    ui.err(f"Cannot connect to the database.\n{e}", "Connection error",
           "Check that PostgreSQL is running and that DATABASE_URL and PGPASSWORD are set.")
