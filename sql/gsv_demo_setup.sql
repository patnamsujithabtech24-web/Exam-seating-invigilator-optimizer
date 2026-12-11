-- GSV demo data: halls, faculty, 8 exams on 07 Dec 2026 (AN session), and registrations.
-- Run it AFTER uploading data/gsv_sample_students.xlsx in the app. Safe to run twice.
-- psql -U postgres -d examdb -f sql/gsv_demo_setup.sql

INSERT INTO rooms(room_name, num_rows, num_cols, capacity) VALUES
 ('Manthan No.1', 8, 12, 96), ('Manthan No.2', 8, 12, 96), ('Manthan No.3', 8, 12, 96)
ON CONFLICT (room_name) DO NOTHING;

INSERT INTO faculty(name, department, email, max_duties) VALUES
 ('Faculty A', 'ME', 'fa@sample.edu', 3), ('Faculty B', 'EE', 'fb@sample.edu', 3),
 ('Faculty C', 'CE', 'fc@sample.edu', 3), ('Faculty D', 'AIDS', 'fd@sample.edu', 3),
 ('Faculty E', 'ME', 'fe@sample.edu', 3), ('Faculty F', 'EE', 'ff@sample.edu', 3)
ON CONFLICT (email) DO NOTHING;

-- AN session assumed to start at 14:00 (change if your college uses another time)
INSERT INTO exams(course_code, course_name, exam_date, start_time, duration_min) VALUES
 ('ME23','Mechanical 2023 batch (Sem 7)','2026-12-07','14:00',180),
 ('ME24','Mechanical 2024 batch (Sem 5)','2026-12-07','14:00',180),
 ('EE24','Electrical 2024 batch (Sem 5)','2026-12-07','14:00',180),
 ('EE25','Electrical 2025 batch (Sem 3)','2026-12-07','14:00',180),
 ('CE24','Civil 2024 batch (Sem 5)','2026-12-07','14:00',180),
 ('CE23','Civil 2023 batch (Sem 7)','2026-12-07','14:00',180),
 ('AI23','AI and DS 2023 batch (Sem 7)','2026-12-07','14:00',180),
 ('AI24','AI and DS 2024 batch (Sem 5)','2026-12-07','14:00',180)
ON CONFLICT (course_code, exam_date, start_time) DO NOTHING;

-- register every student for the exam of his/her batch + branch (by roll-number prefix)
INSERT INTO exam_registration(student_id, exam_id)
SELECT s.student_id, e.exam_id
FROM students s
JOIN (VALUES
 ('23ME','ME23'),
 ('24ME','ME24'),
 ('24EE','EE24'),
 ('25EE','EE25'),
 ('24CE','CE24'),
 ('23CE','CE23'),
 ('23AI','AI23'),
 ('24AI','AI24')
) m(prefix, code) ON s.roll_no LIKE m.prefix || '%'
JOIN exams e ON e.course_code = m.code AND e.exam_date = '2026-12-07'
ON CONFLICT DO NOTHING;

SELECT e.course_code, COUNT(*) AS registered
FROM exam_registration r JOIN exams e USING (exam_id)
WHERE e.exam_date = '2026-12-07' GROUP BY 1 ORDER BY 1;
