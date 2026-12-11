-- Exam Seating and Invigilator Allocation Optimizer
-- Run from the project folder: psql -U postgres -d examdb -f sql/schema.sql

DROP VIEW  IF EXISTS v_exam_summary, v_faculty_workload, v_seating_chart, v_invigilation_details CASCADE;
DROP TABLE IF EXISTS duty_history, invigilation_duty, seating_allocation,
                     exam_registration, exams, rooms, faculty, students CASCADE;

-- ---------------------------------------------------------------- TABLES
CREATE TABLE students (
    student_id SERIAL PRIMARY KEY,
    roll_no    VARCHAR(20) NOT NULL UNIQUE,
    name       VARCHAR(100) NOT NULL,
    branch     VARCHAR(50) NOT NULL,
    semester   INT NOT NULL CHECK (semester BETWEEN 1 AND 8),
    section    VARCHAR(5) NOT NULL
);

CREATE TABLE faculty (
    faculty_id SERIAL PRIMARY KEY,
    name       VARCHAR(100) NOT NULL,
    department VARCHAR(50) NOT NULL,
    email      VARCHAR(100) UNIQUE,
    max_duties INT NOT NULL DEFAULT 5 CHECK (max_duties > 0)
);

CREATE TABLE rooms (
    room_id   SERIAL PRIMARY KEY,
    room_name VARCHAR(30) NOT NULL UNIQUE,
    num_rows  INT NOT NULL CHECK (num_rows > 0),
    num_cols  INT NOT NULL CHECK (num_cols > 0),
    capacity  INT NOT NULL CHECK (capacity > 0),
    available BOOLEAN NOT NULL DEFAULT TRUE,
    CHECK (capacity <= num_rows * num_cols)
);

CREATE TABLE exams (
    exam_id      SERIAL PRIMARY KEY,
    course_code  VARCHAR(20) NOT NULL,
    course_name  VARCHAR(100),
    exam_date    DATE NOT NULL,
    start_time   TIME NOT NULL,
    duration_min INT NOT NULL CHECK (duration_min BETWEEN 15 AND 480),
    UNIQUE (course_code, exam_date, start_time)
);

CREATE TABLE exam_registration (
    reg_id     SERIAL PRIMARY KEY,
    student_id INT NOT NULL REFERENCES students(student_id) ON DELETE CASCADE,
    exam_id    INT NOT NULL REFERENCES exams(exam_id) ON DELETE CASCADE,
    UNIQUE (student_id, exam_id)
);

CREATE TABLE seating_allocation (
    seat_id    SERIAL PRIMARY KEY,
    exam_id    INT NOT NULL REFERENCES exams(exam_id) ON DELETE CASCADE,
    room_id    INT NOT NULL REFERENCES rooms(room_id),
    student_id INT NOT NULL REFERENCES students(student_id) ON DELETE CASCADE,
    seat_no    INT NOT NULL CHECK (seat_no > 0),
    UNIQUE (exam_id, student_id),          -- no duplicate student allocation
    UNIQUE (exam_id, room_id, seat_no)     -- no duplicate seat
);

CREATE TABLE invigilation_duty (
    duty_id    SERIAL PRIMARY KEY,
    exam_id    INT NOT NULL REFERENCES exams(exam_id) ON DELETE CASCADE,
    room_id    INT NOT NULL REFERENCES rooms(room_id),
    faculty_id INT NOT NULL REFERENCES faculty(faculty_id) ON DELETE CASCADE,
    UNIQUE (exam_id, room_id, faculty_id)
);

CREATE TABLE duty_history (
    history_id SERIAL PRIMARY KEY,
    faculty_id INT,
    exam_id    INT,
    room_id    INT,
    action     VARCHAR(10) NOT NULL,
    logged_at  TIMESTAMP NOT NULL DEFAULT now()
);

-- ------------------------------------------------------------- FUNCTIONS
-- Time span of an exam, used for overlap detection
CREATE OR REPLACE FUNCTION exam_span(p_exam INT) RETURNS tsrange AS $$
    SELECT tsrange(exam_date + start_time,
                   exam_date + start_time + duration_min * INTERVAL '1 minute')
    FROM exams WHERE exam_id = p_exam;
$$ LANGUAGE sql STABLE;

-- ------------------------------------------------------------- TRIGGERS
-- 1) Student cannot register for two overlapping exams
CREATE OR REPLACE FUNCTION trg_registration_check() RETURNS trigger AS $$
BEGIN
    -- Lock this student's row first: if two admins save at the same moment, the second
    -- waits here until the first commits, then its checks below see the first row.
    PERFORM 1 FROM students WHERE student_id = NEW.student_id FOR NO KEY UPDATE;
    IF EXISTS (
        SELECT 1 FROM exam_registration r
        WHERE r.student_id = NEW.student_id
          AND r.exam_id <> NEW.exam_id
          AND exam_span(r.exam_id) && exam_span(NEW.exam_id)
    ) THEN
        RAISE EXCEPTION 'Student % has a clashing exam at that time', NEW.student_id;
    END IF;
    RETURN NEW;
END $$ LANGUAGE plpgsql;

CREATE TRIGGER registration_check BEFORE INSERT ON exam_registration
FOR EACH ROW EXECUTE FUNCTION trg_registration_check();

-- 2) Seating: must be registered, room available, capacity, no room clash
CREATE OR REPLACE FUNCTION trg_seating_check() RETURNS trigger AS $$
DECLARE cap INT; used INT; avail BOOLEAN;
BEGIN
    -- Lock this room's row first: if two admins save at the same moment, the second
    -- waits here until the first commits, then its checks below see the first row.
    PERFORM 1 FROM rooms WHERE room_id = NEW.room_id FOR NO KEY UPDATE;
    IF NOT EXISTS (SELECT 1 FROM exam_registration
                   WHERE student_id = NEW.student_id AND exam_id = NEW.exam_id) THEN
        RAISE EXCEPTION 'Student % is not registered for exam %', NEW.student_id, NEW.exam_id;
    END IF;
    SELECT capacity, available INTO cap, avail FROM rooms WHERE room_id = NEW.room_id;
    IF NOT avail THEN
        RAISE EXCEPTION 'Room % is not available', NEW.room_id;
    END IF;
    IF NEW.seat_no > cap THEN
        RAISE EXCEPTION 'Seat % is outside room capacity (%)', NEW.seat_no, cap;
    END IF;
    -- seat already taken by another exam held at an overlapping time
    IF EXISTS (SELECT 1 FROM seating_allocation s
               WHERE s.room_id = NEW.room_id AND s.seat_no = NEW.seat_no
                 AND s.exam_id <> NEW.exam_id
                 AND exam_span(s.exam_id) && exam_span(NEW.exam_id)) THEN
        RAISE EXCEPTION 'Seat % in room % is already taken by another exam at that time',
                        NEW.seat_no, NEW.room_id;
    END IF;
    -- total students in the room during this time slot (all overlapping exams)
    SELECT COUNT(*) INTO used FROM seating_allocation s
    WHERE s.room_id = NEW.room_id AND exam_span(s.exam_id) && exam_span(NEW.exam_id);
    IF used >= cap THEN
        RAISE EXCEPTION 'Room % is full (capacity %)', NEW.room_id, cap;
    END IF;
    RETURN NEW;
END $$ LANGUAGE plpgsql;

CREATE TRIGGER seating_check BEFORE INSERT ON seating_allocation
FOR EACH ROW EXECUTE FUNCTION trg_seating_check();

-- 3) Invigilation: room must have students, no overlap, workload limit
CREATE OR REPLACE FUNCTION trg_duty_check() RETURNS trigger AS $$
DECLARE mx INT; cnt INT;
BEGIN
    -- Lock this teacher's row first: if two admins save at the same moment, the second
    -- waits here until the first commits, then its checks below see the first row.
    PERFORM 1 FROM faculty WHERE faculty_id = NEW.faculty_id FOR NO KEY UPDATE;
    IF NOT EXISTS (SELECT 1 FROM seating_allocation
                   WHERE exam_id = NEW.exam_id AND room_id = NEW.room_id) THEN
        RAISE EXCEPTION 'No students seated in room % for exam %', NEW.room_id, NEW.exam_id;
    END IF;
    -- overlapping duty in a DIFFERENT room is a clash (same room is fine: shared sitting)
    IF EXISTS (SELECT 1 FROM invigilation_duty d
               WHERE d.faculty_id = NEW.faculty_id AND d.exam_id <> NEW.exam_id
                 AND d.room_id <> NEW.room_id
                 AND exam_span(d.exam_id) && exam_span(NEW.exam_id)) THEN
        RAISE EXCEPTION 'Faculty % has an overlapping duty in another room', NEW.faculty_id;
    END IF;
    IF EXISTS (SELECT 1 FROM invigilation_duty
               WHERE faculty_id = NEW.faculty_id AND exam_id = NEW.exam_id
                 AND room_id <> NEW.room_id) THEN
        RAISE EXCEPTION 'Faculty % already invigilates another room in this exam', NEW.faculty_id;
    END IF;
    -- same teacher, same room, same time slot = the same shift: it does not use up another duty
    IF EXISTS (SELECT 1 FROM invigilation_duty d
               JOIN exams e ON e.exam_id = d.exam_id JOIN exams n ON n.exam_id = NEW.exam_id
               WHERE d.faculty_id = NEW.faculty_id AND d.room_id = NEW.room_id
                 AND e.exam_date = n.exam_date AND e.start_time = n.start_time) THEN
        RETURN NEW;
    END IF;
    SELECT max_duties INTO mx FROM faculty WHERE faculty_id = NEW.faculty_id;
    SELECT COUNT(*) INTO cnt FROM (SELECT DISTINCT e.exam_date, e.start_time, d.room_id
                                   FROM invigilation_duty d JOIN exams e ON e.exam_id = d.exam_id
                                   WHERE d.faculty_id = NEW.faculty_id) shifts;
    IF cnt >= mx THEN
        RAISE EXCEPTION 'Faculty % reached max duty limit (%)', NEW.faculty_id, mx;
    END IF;
    RETURN NEW;
END $$ LANGUAGE plpgsql;

CREATE TRIGGER duty_check BEFORE INSERT ON invigilation_duty
FOR EACH ROW EXECUTE FUNCTION trg_duty_check();

-- 4) Duty history log
CREATE OR REPLACE FUNCTION trg_duty_log() RETURNS trigger AS $$
BEGIN
    IF TG_OP = 'INSERT' THEN
        INSERT INTO duty_history(faculty_id, exam_id, room_id, action)
        VALUES (NEW.faculty_id, NEW.exam_id, NEW.room_id, 'ASSIGNED');
    ELSE
        INSERT INTO duty_history(faculty_id, exam_id, room_id, action)
        VALUES (OLD.faculty_id, OLD.exam_id, OLD.room_id, 'REMOVED');
    END IF;
    RETURN NULL;
END $$ LANGUAGE plpgsql;

CREATE TRIGGER duty_log AFTER INSERT OR DELETE ON invigilation_duty
FOR EACH ROW EXECUTE FUNCTION trg_duty_log();

-- ----------------------------------------------------------------- VIEWS
CREATE VIEW v_exam_summary AS
SELECT e.exam_id, e.course_code, e.exam_date, e.start_time, e.duration_min,
       COUNT(DISTINCT r.student_id) AS registered,
       COUNT(DISTINCT s.student_id) AS seated,
       COUNT(DISTINCT d.faculty_id) AS invigilators
FROM exams e
LEFT JOIN exam_registration r ON r.exam_id = e.exam_id
LEFT JOIN seating_allocation s ON s.exam_id = e.exam_id
LEFT JOIN invigilation_duty d ON d.exam_id = e.exam_id
GROUP BY e.exam_id;

CREATE VIEW v_faculty_workload AS
SELECT f.faculty_id, f.name, f.department, f.max_duties,
       COUNT(DISTINCT CASE WHEN d.duty_id IS NULL THEN NULL
             ELSE e.exam_date::text || e.start_time::text || d.room_id::text END) AS duties,
       f.max_duties - COUNT(DISTINCT CASE WHEN d.duty_id IS NULL THEN NULL
             ELSE e.exam_date::text || e.start_time::text || d.room_id::text END) AS remaining,
       RANK() OVER (ORDER BY COUNT(DISTINCT CASE WHEN d.duty_id IS NULL THEN NULL
             ELSE e.exam_date::text || e.start_time::text || d.room_id::text END) DESC) AS duty_rank
FROM faculty f
LEFT JOIN invigilation_duty d ON d.faculty_id = f.faculty_id
LEFT JOIN exams e ON e.exam_id = d.exam_id
GROUP BY f.faculty_id;

CREATE VIEW v_seating_chart AS
SELECT e.exam_id, e.course_code, e.exam_date, e.start_time,
       rm.room_name, s.seat_no,
       ((s.seat_no - 1) / rm.num_cols) + 1 AS seat_row,
       ((s.seat_no - 1) % rm.num_cols) + 1 AS seat_col,
       st.roll_no, st.name AS student_name, st.branch
FROM seating_allocation s
JOIN exams e    ON e.exam_id = s.exam_id
JOIN rooms rm   ON rm.room_id = s.room_id
JOIN students st ON st.student_id = s.student_id;

CREATE VIEW v_invigilation_details AS
SELECT e.exam_id, e.course_code, e.exam_date, e.start_time, e.duration_min,
       rm.room_name, f.name AS faculty_name, f.department
FROM invigilation_duty d
JOIN exams e    ON e.exam_id = d.exam_id
JOIN rooms rm   ON rm.room_id = d.room_id
JOIN faculty f  ON f.faculty_id = d.faculty_id;

-- ------------------------------------------------------------ SAMPLE DATA
INSERT INTO students(roll_no, name, branch, semester, section)
SELECT 'CS' || LPAD(g::text, 3, '0'), 'Student ' || g, 'CSE', 5, CASE WHEN g <= 15 THEN 'A' ELSE 'B' END
FROM generate_series(1, 30) g;

INSERT INTO faculty(name, department, email, max_duties) VALUES
 ('Dr. Sharma', 'CSE', 'sharma@college.edu', 3),
 ('Prof. Patil', 'CSE', 'patil@college.edu', 4),
 ('Dr. Deshmukh', 'ECE', 'deshmukh@college.edu', 2),
 ('Prof. Khan', 'MECH', 'khan@college.edu', 5);

INSERT INTO rooms(room_name, num_rows, num_cols, capacity) VALUES
 ('R101', 5, 4, 20), ('R102', 4, 4, 16), ('R201', 5, 5, 25);

INSERT INTO exams(course_code, course_name, exam_date, start_time, duration_min) VALUES
 ('CS501', 'Database Systems', CURRENT_DATE + 7, '10:00', 180),
 ('CS502', 'Operating Systems', CURRENT_DATE + 8, '10:00', 180);
