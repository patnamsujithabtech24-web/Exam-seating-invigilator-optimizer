# Exam Seating and Invigilator Allocation Optimizer

## Setup
1. Install PostgreSQL and create a database:
   `createdb -U postgres examdb`
2. Load schema and sample data:
   `psql -U postgres -d examdb -f schema.sql`
3. Install dependencies:
   `pip install streamlit "psycopg[binary]" pandas`
4. Set the connection string (optional, default shown):
   - Windows: `set DATABASE_URL=postgresql://postgres:YOUR_PASSWORD@localhost:5432/examdb`
   - Linux/Mac: `export DATABASE_URL=postgresql://postgres:YOUR_PASSWORD@localhost:5432/examdb`
5. Run: `streamlit run app.py`

## Suggested demo flow
Exams & Registration (register all CSE sem 5) → Seating Allocation (auto) → Invigilator Allocation (auto) → Reports.
Then try to break rules: assign one faculty to two overlapping exams, exceed a duty limit, or overfill a room. Triggers will block it.

## Where each requirement lives
| Requirement | Implementation |
|---|---|
| PK/FK/UNIQUE/CHECK | `schema.sql` tables |
| Duplicate seat/student prevention | UNIQUE (exam_id, student_id) and (exam_id, room_id, seat_no) |
| Triggers | registration clash, seating (capacity, room clash), duty (overlap, workload), duty log |
| Views | v_exam_summary, v_faculty_workload (RANK), v_seating_chart, v_invigilation_details |
| Transactions | `conn.transaction()` in seating and invigilation allocation (all-or-nothing, savepoints) |
| Joins and aggregates | all views |
