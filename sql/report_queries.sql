-- =====================================================================
-- Report queries: SELECT/WHERE, joins, aggregates, subqueries, UPDATE, DELETE
-- Used by the "SQL Queries" page in the app and by scripts/run_report_queries.py.
-- Each query starts with a "-- @title:" line and a "-- @kind:" line.
-- UPDATE and DELETE are always run inside a transaction that is rolled back,
-- so they demonstrate the effect without changing the real data.
-- =====================================================================

-- @title: Q1. Available rooms that can hold at least 20 students
-- @kind: SELECT + WHERE
SELECT room_name, num_rows, num_cols, capacity
FROM rooms
WHERE available = TRUE AND capacity >= 20
ORDER BY capacity DESC, room_name;

-- @title: Q2. Seating plan of one exam (4-table join)
-- @kind: JOIN
SELECT e.course_code, r.room_name, s.seat_no,
       ((s.seat_no - 1) / r.num_cols) + 1 AS seat_row,
       ((s.seat_no - 1) % r.num_cols) + 1 AS seat_col,
       st.roll_no, st.name
FROM seating_allocation s
JOIN exams    e  ON e.exam_id    = s.exam_id
JOIN rooms    r  ON r.room_id    = s.room_id
JOIN students st ON st.student_id = s.student_id
WHERE e.exam_id = (SELECT MIN(exam_id) FROM seating_allocation)
ORDER BY r.room_name, s.seat_no
LIMIT 10;

-- @title: Q3. Who invigilates which room, and when (join with faculty)
-- @kind: JOIN
SELECT f.name AS faculty, f.department, e.course_code, e.exam_date,
       to_char(e.start_time, 'HH24:MI') AS start_time, r.room_name
FROM invigilation_duty d
JOIN faculty f ON f.faculty_id = d.faculty_id
JOIN exams   e ON e.exam_id    = d.exam_id
JOIN rooms   r ON r.room_id    = d.room_id
ORDER BY e.exam_date, e.start_time, r.room_name, e.course_code;

-- @title: Q4. Students per branch and semester (GROUP BY + HAVING)
-- @kind: AGGREGATE
SELECT branch, semester, COUNT(*) AS students
FROM students
GROUP BY branch, semester
HAVING COUNT(*) >= 20
ORDER BY branch, semester;

-- @title: Q5. Hall utilisation in each time slot (COUNT, ROUND, percentage)
-- @kind: AGGREGATE
SELECT e.exam_date, to_char(e.start_time, 'HH24:MI') AS start_time, r.room_name,
       COUNT(*)                                    AS seated,
       r.capacity,
       ROUND(100.0 * COUNT(*) / r.capacity, 1)     AS utilisation_pct,
       COUNT(DISTINCT e.course_code)               AS courses_mixed
FROM seating_allocation s
JOIN exams e ON e.exam_id = s.exam_id
JOIN rooms r ON r.room_id = s.room_id
GROUP BY e.exam_date, e.start_time, r.room_name, r.capacity
ORDER BY e.exam_date, e.start_time, r.room_name;

-- @title: Q6. Students registered for an exam but not yet seated (NOT EXISTS subquery)
-- @kind: SUBQUERY
SELECT e.course_code, st.roll_no, st.name
FROM exam_registration reg
JOIN exams    e  ON e.exam_id     = reg.exam_id
JOIN students st ON st.student_id = reg.student_id
WHERE NOT EXISTS (SELECT 1 FROM seating_allocation s
                  WHERE s.exam_id = reg.exam_id AND s.student_id = reg.student_id)
ORDER BY e.course_code, st.roll_no;

-- @title: Q7. Faculty whose duty count is above the average (scalar subquery)
-- @kind: SUBQUERY
SELECT name, department, duties, max_duties
FROM v_faculty_workload
WHERE duties > (SELECT AVG(duties) FROM v_faculty_workload)
ORDER BY duties DESC, name;

-- @title: Q8. Give every CSE faculty member one more allowed duty
-- @kind: UPDATE
UPDATE faculty
SET max_duties = max_duties + 1
WHERE department = 'CSE'
RETURNING faculty_id, name, department, max_duties AS new_max_duties;

-- @title: Q9. Cancel all invigilation duties of one exam (the trigger logs each removal)
-- @kind: DELETE
DELETE FROM invigilation_duty
WHERE exam_id = (SELECT MIN(exam_id) FROM invigilation_duty)
RETURNING duty_id, exam_id, room_id, faculty_id;
