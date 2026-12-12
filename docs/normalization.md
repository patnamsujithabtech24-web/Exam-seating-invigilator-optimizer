# Normalization of the schema

Notes for Section 4 of the report. The schema is in `sql/schema.sql`; the ER diagram is
`docs/er_diagram.png` (source: `docs/er_diagram.mmd`).

## Starting point: one flat "exam sheet"

A college exam cell usually keeps a single spreadsheet such as:

| roll_no | name | branch | semester | course_code | exam_date | start_time | room | rows | cols | seat | invigilator | inv_dept | inv_max_duties |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|

Problems with this sheet:

- **Repeating groups:** a student who writes three exams appears in three rows, and a room
  with two invigilators needs either two rows or a cell like "Dr. Sharma, Prof. Patil".
- **Update anomaly:** changing a room's size or a teacher's duty limit means editing every row
  that mentions it; missing one leaves the sheet inconsistent.
- **Insertion anomaly:** a new room or teacher cannot be recorded until an exam uses it.
- **Deletion anomaly:** deleting the last exam in a room also deletes the only record of that room.

## 1NF: atomic values, no repeating groups

Every column holds one value and every row is identified by a key. Lists such as several
invigilators in one cell are split into separate rows. All eight tables satisfy 1NF: every
attribute is a single value (`semester INT`, `exam_date DATE`, ...) and every table has a primary key.

## 2NF: no partial dependency on part of a key

In the flat sheet the natural key is (roll_no, course_code, exam_date, start_time), but
`name`, `branch` and `semester` depend on `roll_no` alone, and `start_time`/`duration`
depend only on the exam. These partial dependencies are removed by splitting the data into
`students`, `exams`, `rooms` and `faculty`.

Each table now has a single-column surrogate primary key (`student_id`, `exam_id`, ...), so a
partial dependency is impossible. Natural keys are still enforced with UNIQUE constraints:
`roll_no`, `room_name`, `email`, and `(course_code, exam_date, start_time)`.

## 3NF: no transitive dependency

Facts about a room (rows, columns, capacity), a teacher (department, max_duties) or an exam
(date, time, duration) are stored once in their own table. The linking tables hold only foreign keys:

| Table | Holds | Depends only on its key |
|---|---|---|
| `exam_registration` | student_id, exam_id | yes |
| `seating_allocation` | exam_id, room_id, student_id, seat_no | yes (seat_no is the fact of this allocation) |
| `invigilation_duty` | exam_id, room_id, faculty_id | yes |

Values that can be computed are **not stored**. The seat row and column are derived from
`seat_no` and `num_cols` in the view `v_seating_chart`, and a teacher's duty count comes from
`v_faculty_workload`. This avoids a transitive dependency through stored totals.

## Deliberate exceptions

- **`rooms.capacity`** is stored next to `num_rows × num_cols` because a hall may have broken
  or blocked desks. The CHECK `capacity <= num_rows * num_cols` keeps the two consistent.
- **`duty_history`** has no foreign keys on purpose. It is an audit log written by the
  `duty_log` trigger, so it must keep a record of a duty even after the duty, exam or teacher is deleted.

Result: the schema is in **3NF**, apart from the audit log, which is designed to be append-only.
