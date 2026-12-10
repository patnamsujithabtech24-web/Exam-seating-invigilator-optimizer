-- Allows several exams held at the same time to share a room (mixed seating).
-- Seats are still never duplicated, and a room can never exceed its capacity.
CREATE OR REPLACE FUNCTION trg_seating_check() RETURNS trigger AS $$
DECLARE cap INT; used INT; avail BOOLEAN;
BEGIN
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

-- A shift (same teacher, room and time slot) counts as ONE duty even if several courses share the room
CREATE OR REPLACE VIEW v_faculty_workload AS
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
