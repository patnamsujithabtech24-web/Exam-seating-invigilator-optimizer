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
from datetime import time as dtime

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


# Plain-language hints shown under the database's own error message, so a new user knows what to do.
# Keys are constraint names (from sql/schema.sql) or words from the trigger messages.
HINTS = {
    "rooms_check": "Capacity cannot be more than rows x columns.",
    "rooms_room_name_key": "A room with this name already exists.",
    "students_roll_no_key": "A student with this roll number already exists.",
    "students_semester_check": "Semester must be between 1 and 8.",
    "faculty_email_key": "Another teacher already uses this email.",
    "faculty_max_duties_check": "Max duties must be at least 1.",
    "exams_course_code_exam_date_start_time_key": "This exam is already scheduled at that date and time.",
    "exams_duration_min_check": "Duration must be between 15 and 480 minutes.",
    "_fkey": "This record is still used elsewhere (for example a room that has seats). Remove those first.",
    "clashing exam": "This student already has an exam at that time.",
    "not registered": "Register the student for this exam first.",
    "not available": "Make the hall available on the Rooms page, or choose another hall.",
    "outside room capacity": "Choose a seat number within the hall's capacity.",
    "already taken": "That seat is used by another exam at the same time.",
    "is full": "Add another hall for this sitting.",
    "No students seated": "Seat students in this hall first; only halls with students need a teacher.",
    "overlapping duty": "This teacher is already in another hall at that time. Pick a free teacher.",
    "already invigilates": "This teacher is already in another hall for this exam. Pick a free teacher.",
    "max duty limit": "Raise the teacher's limit on the Faculty page, or pick another teacher.",
}


def explain(e):
    """(message, hint) for a database error: PostgreSQL's own message plus a plain-language hint."""
    msg = e.diag.message_primary or str(e)
    name = e.diag.constraint_name or ""
    # constraint errors carry the constraint's name; trigger errors are matched by words in the message
    hint = next((h for k, h in HINTS.items() if k == name or (k.startswith("_") and name.endswith(k))), "")
    hint = hint or next((h for k, h in HINTS.items() if "_" not in k and k in msg), "")
    return msg, (hint + " " if hint else "") + "Nothing was saved."


def run(sql, params=None, ok="Done."):
    """Execute a write statement; DB triggers/constraints raise readable errors."""
    try:
        with get_conn().cursor() as cur:
            cur.execute(sql, params)
        ui.ok(ok)
        return True
    except psycopg.Error as e:
        msg, hint = explain(e)
        ui.err(msg, hint=hint)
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
    st.caption("Each Excel sheet is one class. Columns needed: Roll No, Name, Semester "
               "(Branch and Section are optional; the sheet name is used as the branch).")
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
    ui.stats([(len(good), "valid students"), (good["branch"].nunique(), "branches"), (len(bad), "rows skipped")])
    st.dataframe(good, width="stretch", hide_index=True, height=260)
    if not bad.empty:
        with st.expander(f"{len(bad)} rows skipped (semester missing or not 1-8)"):
            st.dataframe(bad, width="stretch")
    if st.button(f"Import {len(good)} students", type="primary", icon=":material/upload:"):
        added = 0
        try:
            with get_conn().transaction():
                with get_conn().cursor() as cur:
                    for r in good.itertuples():
                        cur.execute("INSERT INTO students(roll_no,name,branch,semester,section) "
                                    "VALUES (%s,%s,%s,%s,%s) ON CONFLICT (roll_no) DO NOTHING",
                                    (r.roll_no, r.name, r.branch, r.semester, r.section))
                        added += cur.rowcount
            ui.ok(f"{added} new students added. {len(good) - added} were already there.", "Imported")
        except psycopg.Error as e:
            ui.err(e.diag.message_primary or str(e))


def page_students():
    """Students: searchable list, add one, or upload whole classes; delete."""
    n = query("SELECT COUNT(*) n, COUNT(DISTINCT branch) b FROM students").iloc[0]
    ui.header("Students", f"{n.n} students in {n.b} branches")
    t_list, t_add, t_up = st.tabs([":material/list: All students", ":material/person_add: Add one",
                                   ":material/upload_file: Upload Excel / CSV"])
    with t_list:
        df = query("SELECT student_id, roll_no, name, branch, semester, section FROM students ORDER BY branch, roll_no")
        c1, c2 = st.columns([2, 1])
        text = c1.text_input("Search", placeholder="Search by roll number or name", label_visibility="collapsed",
                             icon=":material/search:")
        branch = c2.selectbox("Branch", ["All branches"] + sorted(df.branch.dropna().unique()),
                              label_visibility="collapsed")
        if text:
            df = df[df.roll_no.str.contains(text, case=False) | df.name.str.contains(text, case=False)]
        if branch != "All branches":
            df = df[df.branch == branch]
        st.caption(f"{len(df)} shown")
        st.dataframe(df, width="stretch", hide_index=True, height=420)
        delete_by_id("students", "student_id", "student")
    with t_add:
        with st.form("add_student", clear_on_submit=True):
            c = st.columns(5)
            roll, name = c[0].text_input("Roll No"), c[1].text_input("Name")
            branch = c[2].text_input("Branch")
            sem = c[3].number_input("Semester", 1, 8, 1)
            sec = c[4].text_input("Section")
            if st.form_submit_button("Add student", type="primary") and roll and name:
                run("INSERT INTO students(roll_no,name,branch,semester,section) VALUES (%s,%s,%s,%s,%s)",
                    (roll, name, branch, sem, sec), "Student added.")
    with t_up:
        import_students_ui()


def save_edits(table, pk, before, after, cols):
    """Save the cells changed in an editable table, one UPDATE per changed row.
    `table`, `pk` and `cols` are fixed names from this file, never user input."""
    changed = after[(after[cols] != before[cols]).any(axis=1)]
    if changed.empty:
        return
    if st.button(f"Save {len(changed)} change(s)", type="primary", icon=":material/save:"):
        sets = ", ".join(f"{c} = %s" for c in cols)
        for r in changed.itertuples():
            run(f"UPDATE {table} SET {sets} WHERE {pk} = %s",
                tuple(getattr(r, c).item() if hasattr(getattr(r, c), "item") else getattr(r, c) for c in cols)
                + (int(getattr(r, pk)),), f"Saved row {getattr(r, pk)}.")


def page_faculty():
    """Faculty: list with each teacher's load (duty limit editable in the table), add, delete."""
    ui.header("Faculty", "Teachers and how many duties each may take")
    t_list, t_add = st.tabs([":material/list: All faculty", ":material/person_add: Add faculty"])
    with t_list:
        df = query("SELECT f.faculty_id, f.name, f.department, f.email, w.duties, f.max_duties "
                   "FROM faculty f JOIN v_faculty_workload w USING (faculty_id) ORDER BY f.faculty_id")
        st.caption("Change a duty limit in the table, then save.")
        ed = st.data_editor(df, width="stretch", hide_index=True, key="fac_ed",
                            disabled=["faculty_id", "name", "department", "email", "duties"],
                            column_config={"max_duties": st.column_config.NumberColumn("max duties ✎", min_value=1,
                                                                                       max_value=50, step=1)})
        save_edits("faculty", "faculty_id", df, ed, ["max_duties"])
        delete_by_id("faculty", "faculty_id", "faculty")
    with t_add:
        with st.form("add_fac", clear_on_submit=True):
            c = st.columns(4)
            name, dept, email = c[0].text_input("Name"), c[1].text_input("Department"), c[2].text_input("Email")
            mx = c[3].number_input("Max duties", 1, 50, 5)
            if st.form_submit_button("Add faculty", type="primary") and name:
                run("INSERT INTO faculty(name,department,email,max_duties) VALUES (%s,%s,%s,%s)",
                    (name, dept, email or None, mx), "Faculty added.")


def page_rooms():
    """Rooms: list (availability switch in the table), add, delete.
    The CHECK constraint capacity <= num_rows * num_cols is enforced by the database."""
    ui.header("Rooms", "Exam halls and their seats")
    t_list, t_add = st.tabs([":material/list: All rooms", ":material/add_box: Add room"])
    with t_list:
        df = query("SELECT room_id, room_name, num_rows, num_cols, capacity, available FROM rooms ORDER BY room_id")
        st.caption("Tick or untick a hall to make it available, then save.")
        ed = st.data_editor(df, width="stretch", hide_index=True, key="room_ed",
                            disabled=["room_id", "room_name", "num_rows", "num_cols", "capacity"],
                            column_config={"available": st.column_config.CheckboxColumn("available ✎")})
        save_edits("rooms", "room_id", df, ed, ["available"])
        delete_by_id("rooms", "room_id", "room")
    with t_add:
        with st.form("add_room", clear_on_submit=True):
            c = st.columns(4)
            name = c[0].text_input("Room name")
            rows, cols = c[1].number_input("Rows", 1, 50, 5), c[2].number_input("Columns", 1, 50, 5)
            cap = c[3].number_input("Capacity", 1, 2500, 25)
            if st.form_submit_button("Add room", type="primary") and name:
                run("INSERT INTO rooms(room_name,num_rows,num_cols,capacity) VALUES (%s,%s,%s,%s)",
                    (name, rows, cols, cap), "Room added.")


def page_exams():
    """Exams: list with progress, add, register students by branch/semester, delete.
    Each registration runs in its own savepoint, so a student blocked by the timetable-clash
    trigger is skipped without undoing the others."""
    ui.header("Exams", "Schedule exams and register students")
    t_list, t_add, t_reg = st.tabs([":material/list: All exams", ":material/add_box: Add exam",
                                    ":material/how_to_reg: Register students"])
    with t_list:
        st.dataframe(query("SELECT exam_id, course_code, exam_date, start_time, duration_min, registered, seated, "
                           "invigilators FROM v_exam_summary ORDER BY exam_date, start_time, course_code"),
                     width="stretch", hide_index=True)
        delete_by_id("exams", "exam_id", "exam")
    with t_add:
        with st.form("add_exam", clear_on_submit=True):
            c = st.columns(5)
            code, cname = c[0].text_input("Course code"), c[1].text_input("Course name")
            d, t = c[2].date_input("Date"), c[3].time_input("Start time", value=dtime(10, 0), step=900)
            dur = c[4].number_input("Duration (min)", 15, 480, 180, step=15)
            if st.form_submit_button("Add exam", type="primary") and code:
                run("INSERT INTO exams(course_code,course_name,exam_date,start_time,duration_min) VALUES (%s,%s,%s,%s,%s)",
                    (code, cname, d, t, dur), "Exam added.")
    with t_reg:
        ex, labels = exam_labels()
        if ex.empty:
            st.info("Add an exam first.")
            return
        eid = st.selectbox("Exam", ex.exam_id, format_func=labels.get)
        opts = query("SELECT DISTINCT branch, semester FROM students ORDER BY 1, 2")
        c = st.columns(2)
        branch = c[0].selectbox("Branch", ["All"] + sorted(opts.branch.dropna().unique()))
        sem = c[1].selectbox("Semester", ["All"] + sorted(int(s) for s in opts.semester.dropna().unique()))
        b, s = ("" if branch == "All" else branch), (0 if sem == "All" else int(sem))
        studs = query("SELECT student_id FROM students s WHERE (%s='' OR branch=%s) AND (%s=0 OR semester=%s) "
                      "AND NOT EXISTS (SELECT 1 FROM exam_registration r WHERE r.student_id=s.student_id "
                      "AND r.exam_id=%s)", (b, b, s, s, int(eid)))
        already = int(query("SELECT COUNT(*) c FROM exam_registration WHERE exam_id=%s", (int(eid),)).c[0])
        ui.stats([(already, "already registered"), (len(studs), "match and are not registered yet")])
        if st.button(f"Register {len(studs)} students", type="primary", disabled=studs.empty,
                     icon=":material/how_to_reg:"):
            ok = skipped = 0
            for sid in studs.student_id:
                try:
                    with get_conn().transaction():  # savepoint per student
                        get_conn().execute("INSERT INTO exam_registration(student_id,exam_id) VALUES (%s,%s) "
                                           "ON CONFLICT DO NOTHING", (int(sid), int(eid)))
                    ok += 1
                except psycopg.Error:
                    skipped += 1  # time clash trigger fired
            ui.ok(f"{ok} registered. {skipped} skipped because of a timetable clash.", "Registration done")


# ================================================================ sittings (exams held at the same time)
def exam_labels():
    """All exams plus a readable label 'CODE | date time' for drop-downs."""
    ex = query("SELECT exam_id, course_code, exam_date, start_time FROM exams ORDER BY exam_date, start_time")
    return ex, {r.exam_id: f"{r.course_code} | {r.exam_date} {str(r.start_time)[:5]}" for r in ex.itertuples()}


def pick_sitting(label="Sitting"):
    """Drop-down of sittings (one date + start time, with its number of exams). The choice is kept in
    st.session_state.sit, so every page opens on the sitting chosen last. Returns (date, time) or None."""
    s = query("SELECT e.exam_date, e.start_time, COUNT(*) AS exams, e.exam_date >= CURRENT_DATE AS upcoming, "
              "SUM((SELECT COUNT(*) FROM exam_registration r WHERE r.exam_id = e.exam_id)) > 0 AS has_students "
              "FROM exams e GROUP BY e.exam_date, e.start_time ORDER BY e.exam_date, e.start_time")
    if s.empty:
        st.info("No exams scheduled yet. Add exams first.")
        return None
    opts = list(zip(s.exam_date, s.start_time))
    if st.session_state.get("sit") in opts:
        idx = opts.index(st.session_state.sit)
    else:
        # first choice: the next sitting with registered students; then the latest one with students
        up, busy = s.index[s.upcoming & s.has_students], s.index[s.has_students]
        idx = int(up[0]) if len(up) else int(busy[-1]) if len(busy) else len(s) - 1
    i = st.selectbox(label, range(len(opts)), index=idx, format_func=lambda i: (
        f"{pd.Timestamp(opts[i][0]).strftime('%a %d %b %Y')} · {str(opts[i][1])[:5]}  "
        f"({s.exams[i]} exam{'s' if s.exams[i] != 1 else ''})"))
    st.session_state.sit = opts[i]
    return opts[i]


def sitting_exams(sit):
    """Exams of one sitting with their progress (from v_exam_summary)."""
    return query("SELECT exam_id, course_code, registered, seated, invigilators FROM v_exam_summary "
                 "WHERE exam_date=%s AND start_time=%s ORDER BY course_code", sit)


def sitting_halls(sit):
    """Halls used in one sitting: students seated and the invigilator(s), if any."""
    return query("""SELECT r.room_id, s.room_name, r.capacity, COUNT(DISTINCT s.seat_no) AS seated,
                           string_agg(DISTINCT i.faculty_name, ', ') AS invigilator
                    FROM v_seating_chart s JOIN rooms r ON r.room_name = s.room_name
                    LEFT JOIN v_invigilation_details i ON i.room_name = s.room_name
                         AND i.exam_date = s.exam_date AND i.start_time = s.start_time
                    WHERE s.exam_date=%s AND s.start_time=%s
                    GROUP BY r.room_id, s.room_name, r.capacity ORDER BY s.room_name""", sit)


# ================================================================ allocation pages
def page_seating():
    """Seat every registered student of one sitting in one click.

    Steps: collect waiting students -> read seats already used in that time slot ->
    plan with allocation.plan_seats -> insert every seat in ONE transaction.
    If a trigger rejects any row (capacity, room availability, seat clash) nothing is saved."""
    ui.header("Seating", "Seat a whole sitting in one click; courses are mixed")
    sit = pick_sitting()
    if not sit:
        return
    exams = sitting_exams(sit)
    rooms = query("SELECT room_id, room_name, capacity, num_cols FROM rooms WHERE available ORDER BY room_name")
    if rooms.empty:
        ui.err("No available halls. Add a hall or make one available on the Rooms page.", "No halls")
        return
    rmap = rooms.set_index("room_id")
    with st.expander(f"Exams in this sitting: {', '.join(exams.course_code)}"):
        eids = [int(e) for e in st.multiselect("Exams to seat together", list(exams.exam_id),
                                                default=list(exams.exam_id),
                                                format_func=exams.set_index("exam_id").course_code.get)]
    chosen_ex = exams[exams.exam_id.isin(eids)]
    waiting = int((chosen_ex.registered - chosen_ex.seated).sum())
    used = sitting_halls(sit).room_id.tolist()
    default = [r for r in rooms.room_id if r in used]
    if not default:                                 # suggest just enough of the largest halls
        need = waiting
        for r in rooms.sort_values(["capacity", "room_name"], ascending=[False, True]).itertuples():
            if need <= 0:
                break
            default.append(r.room_id)
            need -= int(r.capacity)
    chosen = st.pills("Halls to use (suggested; click to add or remove)", list(rooms.room_id), selection_mode="multi",
                      default=default, format_func=lambda i: f"{rmap.room_name[i]} · {rmap.capacity[i]} seats",
                      key=f"halls_{sit}") or []
    taken_now = query("SELECT COUNT(*) c FROM seating_allocation a JOIN exams e USING (exam_id) "
                      "WHERE a.room_id = ANY(%s) AND e.exam_date=%s AND e.start_time=%s",
                      ([int(r) for r in chosen], *sit)).c[0]
    free = int(sum(rmap.capacity[r] for r in chosen) - taken_now)
    ui.stats([(int(chosen_ex.registered.sum()), "registered"), (waiting, "waiting for a seat"),
              (free, "free seats in chosen halls"), (int(chosen_ex.seated.sum()), int(chosen_ex.registered.sum()), "seated")])
    if waiting > free:
        ui.err(f"{waiting} students need seats but the chosen halls have {free} free. Add a hall.", "Not enough seats",
               "")
    c1, c2, _ = st.columns([1.3, 1, 2])
    go = c1.button(f"Seat {waiting} students" if waiting else "All seated", type="primary", icon=":material/event_seat:",
                   disabled=(waiting == 0 or not chosen or not eids), width="stretch")
    with c2.popover("Clear seating", icon=":material/delete:", width="stretch", disabled=not eids):
        st.write("Remove every seat of this sitting?")
        if st.button("Yes, clear", type="primary"):
            if run("DELETE FROM seating_allocation WHERE exam_id = ANY(%s)", (eids,), "Seating cleared."):
                st.rerun()
    if go:
        # 0. the chosen exams must overlap in time, otherwise they cannot share a sitting
        same_slot = query("SELECT bool_and(exam_span(e) && exam_span(%s)) AS ok FROM unnest(%s::int[]) AS e",
                          (eids[0], eids)).ok[0]
        if not same_slot:
            ui.err("Pick only exams held at the same time.", "Different time slots")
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
                    f"{pairs} same-course neighbour pair(s) could not be avoided; add a hall to spread students out.")
            st.session_state.seat_msg = (f"Seated {len(plan)} students. {note}", True)
        except NotEnoughSeats as e:
            st.session_state.seat_msg = (str(e), False)
        except psycopg.Error as e:
            st.session_state.seat_msg = (" ".join(explain(e)), False)
        st.rerun()                                  # refresh the figures above
    msg = st.session_state.pop("seat_msg", None)
    if msg:
        if msg[1]:
            ui.ok(msg[0], "Seats allocated")
            st.page_link(PAGES["seat_map"], label="See the hall plan", icon=":material/grid_view:")
        else:
            ui.err(msg[0])
    with st.expander("Seat list"):
        st.dataframe(query("SELECT course_code, room_name, seat_no, seat_row, seat_col, roll_no, student_name "
                           "FROM v_seating_chart WHERE exam_id = ANY(%s) ORDER BY room_name, seat_no", (eids,)),
                     width="stretch", hide_index=True)


def auto_assign(eid):
    """Give every seated room of one exam an invigilator. For each room it tries (1) the teacher already
    in that room for another exam of the same sitting, so one teacher covers the whole room, then
    (2) the least-loaded teachers with duties left. The duty_check trigger rejects overlaps and
    over-limit duties; then the next candidate is tried. Returns the rooms nobody could take."""
    rooms = query("SELECT DISTINCT r.room_id, r.room_name FROM seating_allocation s JOIN rooms r USING(room_id) "
                  "WHERE s.exam_id=%s AND NOT EXISTS (SELECT 1 FROM invigilation_duty d "
                  "WHERE d.exam_id=s.exam_id AND d.room_id=s.room_id)", (eid,))
    failed = []
    for r in rooms.itertuples():
        shared = query("SELECT DISTINCT d.faculty_id, f.name FROM invigilation_duty d JOIN faculty f USING(faculty_id) "
                       "WHERE d.room_id=%s AND d.exam_id<>%s AND exam_span(d.exam_id) && exam_span(%s)",
                       (int(r.room_id), eid, eid))   # teacher already in this room for a shared sitting
        general = query("SELECT faculty_id, name FROM v_faculty_workload WHERE remaining > 0 ORDER BY duties, faculty_id")
        for c in pd.concat([shared, general]).drop_duplicates("faculty_id").itertuples():
            try:
                with get_conn().transaction():
                    get_conn().execute("INSERT INTO invigilation_duty(exam_id,room_id,faculty_id) VALUES (%s,%s,%s)",
                                       (eid, int(r.room_id), int(c.faculty_id)))
                break
            except psycopg.Error:
                continue  # clash or limit; try next candidate
        else:
            failed.append(r.room_name)
    return failed


def page_invigilation():
    """One invigilator per occupied hall for a whole sitting, in one click; or assign a teacher by hand
    (the duty_check trigger's message is shown if a rule is broken)."""
    ui.header("Invigilators", "One teacher per hall, shared fairly")
    sit = pick_sitting()
    if not sit:
        return
    exams = sitting_exams(sit)
    halls = sitting_halls(sit)
    if halls.empty:
        ui.err("Seat the students of this sitting first; only halls with students need a teacher.",
               "No seated halls", "")
        st.page_link(PAGES["seating"], label="Go to Seating", icon=":material/event_seat:")
        return
    covered = int(halls.invigilator.notna().sum())
    ui.stats([(len(halls), "halls with students"), (covered, len(halls), "halls covered"),
              (int(halls.invigilator.dropna().str.split(", ").explode().nunique()), "teachers on duty")])
    c1, c2, _ = st.columns([1.3, 1, 2])
    if c1.button("Assign invigilators" if covered < len(halls) else "All halls covered", type="primary",
                 icon=":material/supervisor_account:",
                 disabled=covered == len(halls), width="stretch"):
        failed = sorted({room for eid in exams.exam_id for room in auto_assign(int(eid))})
        st.session_state.inv_msg = failed
        st.rerun()
    with c2.popover("Remove duties", icon=":material/delete:", width="stretch"):
        st.write("Remove every duty of this sitting?")
        if st.button("Yes, remove", type="primary"):
            if run("DELETE FROM invigilation_duty WHERE exam_id = ANY(%s)", (list(map(int, exams.exam_id)),),
                   "Duties removed."):
                st.rerun()
    if "inv_msg" in st.session_state:
        failed = st.session_state.pop("inv_msg")
        if failed:
            ui.err(f"No free teacher for: {', '.join(failed)}. Add faculty or raise a duty limit.", "Some halls left", "")
        else:
            ui.ok("Every hall of this sitting has an invigilator.", "Invigilators assigned")
    show = halls.assign(invigilator=halls.invigilator.fillna("— not assigned —"))
    st.dataframe(show[["room_name", "seated", "capacity", "invigilator"]], width="stretch", hide_index=True,
                 column_config={"room_name": "Hall", "seated": "Students", "capacity": "Seats",
                                "invigilator": "Invigilator"})

    with st.expander("Assign a teacher by hand"):
        fac = query("SELECT faculty_id, name, duties, max_duties FROM v_faculty_workload ORDER BY name").set_index("faculty_id")
        c = st.columns([1, 1.4, .8], vertical_alignment="bottom")
        rid = c[0].selectbox("Hall", halls.room_id, format_func=halls.set_index("room_id").room_name.get)
        fid = c[1].selectbox("Teacher", fac.index,
                             format_func=lambda i: f"{fac.name[i]}  ({fac.duties[i]}/{fac.max_duties[i]} duties)")
        if c[2].button("Assign", width="stretch"):
            # one row per exam seated in that hall, all in one transaction: the trigger refuses all or none
            eids = query("SELECT DISTINCT exam_id FROM seating_allocation WHERE room_id=%s AND exam_id = ANY(%s)",
                         (int(rid), list(map(int, exams.exam_id)))).exam_id.astype(int).tolist()
            try:
                with get_conn().transaction():
                    with get_conn().cursor() as cur:
                        cur.executemany("INSERT INTO invigilation_duty(exam_id,room_id,faculty_id) VALUES (%s,%s,%s) "
                                        "ON CONFLICT DO NOTHING", [(e, int(rid), int(fid)) for e in eids])
                ui.ok(f"{fac.name[fid]} assigned.")
            except psycopg.Error as e:
                msg, hint = explain(e)
                ui.err(msg, hint=hint)


# ================================================================ output pages
def page_reports():
    """Read-only reports; each tab reads one database view (joins + aggregates live in SQL)."""
    ui.header("Reports", "Live summaries from the database views")
    t1, t2, t3, t4, t5 = st.tabs(["Exam summary", "Faculty workload", "Seating chart",
                                  "Invigilation duties", "Duty history"])
    t1.dataframe(query("SELECT * FROM v_exam_summary ORDER BY exam_date, start_time"), width="stretch", hide_index=True)
    wl = query("SELECT * FROM v_faculty_workload ORDER BY duty_rank, name")
    if not wl.empty:
        t2.bar_chart(wl.set_index("name")[["duties", "max_duties"]], stack=False, height=260)
    t2.dataframe(wl, width="stretch", hide_index=True)
    t3.dataframe(query("SELECT * FROM v_seating_chart ORDER BY exam_date, room_name, seat_no"), width="stretch",
                 hide_index=True)
    t4.dataframe(query("SELECT * FROM v_invigilation_details ORDER BY exam_date, room_name"), width="stretch",
                 hide_index=True)
    t5.dataframe(query("SELECT * FROM duty_history ORDER BY logged_at DESC"), width="stretch",
                 hide_index=True)  # trigger-written log


def page_sql_queries():
    """Shows every query from sql/report_queries.sql with its live result (for the report and demo).
    UPDATE / DELETE run inside a rolled-back transaction, so the data is never changed here."""
    ui.header("SQL queries", "Report queries run live; UPDATE and DELETE are rolled back")
    queries = load_queries()
    kinds = ["All"] + sorted({q.kind for q in queries})
    pick = st.segmented_control("Type", kinds, default="All", label_visibility="collapsed")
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
    """Notice-board output: roll-number lookup, per-hall and per-roll-number lists, printable page."""
    ui.header("Seating notice", "Find a seat, or print the notice-board lists")
    roll = st.text_input("Find my seat", placeholder="Type a roll number, e.g. 23AI001", icon=":material/search:")
    if roll:
        r = query("SELECT roll_no, student_name, course_code, exam_date, start_time, room_name, seat_no, "
                  "seat_row, seat_col FROM v_seating_chart WHERE roll_no ILIKE %s ORDER BY exam_date, start_time",
                  (roll.strip(),))
        if r.empty:
            ui.err(f"No seat found for {roll.strip()}.", "Not found", "Check the roll number, or seating is not done yet.")
        for x in r.itertuples():
            ui.seat_ticket(x.student_name, x.roll_no, x.course_code,
                           f"{x.room_name} · Seat {x.seat_no}  (row {x.seat_row}, column {x.seat_col})",
                           f"{pd.Timestamp(x.exam_date).strftime('%A, %d %B %Y')} · {str(x.start_time)[:5]}")
    st.divider()
    sit = pick_sitting("Lists for the sitting")
    if not sit:
        return
    df = query("SELECT room_name AS \"Room\", course_code AS \"Course\", exam_date AS \"Date\", "
               "start_time AS \"Time\", seat_no AS \"Seat No\", seat_row AS \"Row\", seat_col AS \"Column\", "
               "roll_no AS \"Roll No\", student_name AS \"Name\" FROM v_seating_chart "
               "WHERE exam_date=%s AND start_time=%s ORDER BY room_name, seat_no", sit)
    if df.empty:
        st.info("No seats allocated for this sitting yet.")
        return
    df["Time"] = df["Time"].astype(str).str[:5]
    df["Date"] = df["Date"].astype(str)
    view = st.segmented_control("View", ["By hall (for the door)", "By roll number (notice board)"],
                                default="By hall (for the door)", label_visibility="collapsed")
    if view == "By roll number (notice board)":
        st.dataframe(df.sort_values("Roll No")[["Roll No", "Name", "Course", "Room", "Seat No", "Row", "Column"]],
                     hide_index=True, width="stretch", height=420)
    else:
        for room, g in df.groupby("Room"):
            with st.expander(f"{room} · {len(g)} students · {', '.join(g['Course'].unique())}"):
                st.dataframe(g[["Seat No", "Row", "Column", "Roll No", "Name"]], hide_index=True, width="stretch")
    c = st.columns(2)
    c[0].download_button("Printable lists (open, then Ctrl+P)", build_notice_html(df, f"Exam Seating Plan - {sit[0]}"),
                         file_name=f"seating_{sit[0]}.html", mime="text/html", icon=":material/print:", width="stretch")
    c[1].download_button("Download CSV", df.to_csv(index=False), file_name=f"seating_{sit[0]}.csv", mime="text/csv",
                         icon=":material/download:", width="stretch")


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
        legend = "".join(f"<span style='background:{colour[c]}88'>{escape(c)} <em>{counts[c]}</em></span>"
                         for c in codes if c in counts)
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
                    h.append(f"<div class='seat' style='background:{col}66;border-top-color:{col}'>"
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
    """Visual hall plan for one sitting: every hall as a grid, coloured by course, with its invigilator.
    Pick one hall to see only that one."""
    import streamlit.components.v1 as components
    ui.header("Seating map", "Hall plans to print for each door")
    sit = pick_sitting()
    if not sit:
        return
    df = query("SELECT * FROM v_seating_chart WHERE exam_date=%s AND start_time=%s ORDER BY room_name, seat_no", sit)
    if df.empty:
        st.info("No seats allocated for this sitting yet.")
        st.page_link(PAGES["seating"], label="Go to Seating", icon=":material/event_seat:")
        return
    rooms = query("SELECT room_name, num_rows, num_cols, capacity FROM rooms WHERE room_name = ANY(%s) "
                  "ORDER BY room_name", (sorted(df.room_name.unique()),))
    hall = st.segmented_control("Hall", ["All halls"] + list(rooms.room_name), default="All halls",
                                label_visibility="collapsed")
    if hall not in (None, "All halls"):
        rooms = rooms[rooms.room_name == hall]
    inv = query("SELECT room_name, faculty_name FROM v_invigilation_details WHERE exam_date=%s AND start_time=%s", sit)
    duty = {k: sorted(set(v)) for k, v in inv.groupby("room_name").faculty_name} if not inv.empty else {}
    doc = build_seat_map_html(df, rooms, duty)
    c1, c2, _ = st.columns([1.2, 1.2, 1.6])
    c1.download_button("Printable plan (Ctrl+P)", doc, file_name=f"hall_plan_{sit[0]}.html", mime="text/html",
                       icon=":material/print:", width="stretch")
    c2.download_button("Student list (CSV)",
                       df[["roll_no", "student_name", "course_code", "room_name", "seat_row", "seat_col", "seat_no"]]
                       .sort_values("roll_no").to_csv(index=False), file_name=f"seating_{sit[0]}.csv",
                       mime="text/csv", icon=":material/download:", width="stretch")
    components.html(doc, height=780 if len(rooms) > 1 else 720, scrolling=True)


def page_dashboard():
    """Home page: one sitting (date + start time) at a glance, with a checklist of the five steps
    (each with its status and a button to open it), hall occupancy and duty load.
    Every figure comes from a query."""
    today = pd.Timestamp.now().strftime("%A, %d %B %Y")
    head, pick = st.columns([1.5, 1], vertical_alignment="bottom")
    with head:
        ui.header("Dashboard", today)
    with pick:
        sit = pick_sitting()
    g = query("""SELECT (SELECT COUNT(*) FROM students) s, (SELECT COUNT(*) FROM faculty) f,
                        (SELECT COUNT(*) FROM rooms WHERE available) r, (SELECT COUNT(*) FROM exams) e""").iloc[0]
    if not sit:
        ui.stats([(g.s, "students"), (g.f, "faculty"), (g.r, "halls available"), (g.e, "exams")])
        st.page_link(PAGES["exams"], label="Add the first exam", icon=":material/event_note:")
        return
    exams = sitting_exams(sit)
    halls = sitting_halls(sit)
    reg, seated = int(exams.registered.sum()), int(exams.seated.sum())
    covered = int(halls.invigilator.notna().sum())
    ui.chips(exams.course_code)
    ui.stats([(len(exams), "exams in this sitting"), (seated, reg, "students seated"),
              (len(halls), "halls in use"), (covered, len(halls), "halls with an invigilator")])

    missing = [n for n, v in (("students", g.s), ("faculty", g.f), ("halls", g.r)) if not v]
    no_reg = int((exams.registered == 0).sum())
    steps = [
        ("Add records", "Done" if not missing else "Missing: " + ", ".join(missing), not missing,
         {"students": "students", "faculty": "faculty", "halls": "rooms"}.get(missing[0] if missing else "", "students")),
        ("Register students", f"{reg} registered" if not no_reg else f"{no_reg} exam(s) empty", reg > 0 and not no_reg,
         "exams"),
        ("Seat students", "All seated" if reg and seated == reg else f"{reg - seated} waiting", reg > 0 and seated == reg,
         "seating"),
        ("Assign invigilators", "All covered" if halls.size and covered == len(halls)
         else f"{len(halls) - covered} hall(s) left" if len(halls) else "Seat students first",
         bool(len(halls)) and covered == len(halls), "invigilation"),
        ("Publish plans", "Ready" if reg and seated == reg and len(halls) and covered == len(halls) else "After steps 3-4",
         bool(reg and seated == reg and len(halls) and covered == len(halls)), "seat_map"),
    ]
    st.markdown("<h3 style='margin:.1rem 0 .5rem;color:#3A2872;font-size:1.25rem'>Steps for this sitting</h3>",
                unsafe_allow_html=True)
    for i, (col, (title, status, done, page)) in enumerate(zip(st.columns(5), steps), start=1):
        with col, st.container(key=f"step{i}"):
            ui.step_card(i, title, status, done)
            st.page_link(PAGES[page], label="Open", icon=":material/arrow_forward:", width="stretch")

    st.write("")
    left, right = st.columns(2, gap="medium")
    with left:
        body = (ui.bar_list([(r.room_name, r.invigilator or "no invigilator yet", int(r.seated), int(r.capacity))
                             for r in halls.itertuples()])
                if not halls.empty else "<p class='empty'>No seats allocated for this sitting yet.</p>")
        ui.panel("Hall occupancy", body, "Students seated against hall seats")
    with right:
        wl = query("SELECT name, department, duties, max_duties FROM v_faculty_workload ORDER BY duties DESC, name LIMIT 6")
        body = (ui.bar_list([(r.name, r.department, int(r.duties), int(r.max_duties)) for r in wl.itertuples()],
                            "capacity") if not wl.empty else "<p class='empty'>No faculty added yet.</p>")
        ui.panel("Duty load", body, "Busiest teachers against their limit")
    st.caption(f"In the database: {g.s} students · {g.f} faculty · {g.r} halls available · {g.e} exams")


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
