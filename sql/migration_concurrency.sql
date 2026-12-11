-- Concurrency fix for an EXISTING database (new databases get it from schema.sql).
-- Run once:  psql -U postgres -d examdb -f sql/migration_concurrency.sql
--
-- Problem: the triggers check rules with SELECT queries. Under PostgreSQL's default
-- READ COMMITTED isolation a session cannot see another session's uncommitted rows, so if
-- two admins save at the same moment both checks pass and both rows are saved
-- (tests/test_concurrency.py showed 4 such cases).
-- Fix: each trigger first locks the row it protects (student, room or teacher) with
-- SELECT ... FOR NO KEY UPDATE. The second session waits, then sees the first row and is rejected.
-- Only the trigger functions change; tables, triggers and data stay as they are.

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
