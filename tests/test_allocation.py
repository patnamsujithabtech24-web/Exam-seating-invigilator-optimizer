"""Unit tests for the seating algorithm in allocation.py (no database needed).
Run:  python -m pytest tests/test_allocation.py      or      python tests/test_allocation.py
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from allocation import NotEnoughSeats, Room, count_same_course_pairs, plan_seats  # noqa: E402


def make(sizes):
    """Build {exam_id: [student ids]} with the given number of students per exam."""
    groups, sid = {}, 1
    for exam, n in enumerate(sizes, start=1):
        groups[exam] = list(range(sid, sid + n))
        sid += n
    return groups


def layout_of(assignments, room_id):
    """Turn a plan into {seat_no: exam_id} for one room, to count neighbours."""
    return {seat: exam for exam, rid, _, seat in assignments if rid == room_id}


def test_everyone_seated_once():
    """Every student gets exactly one seat and no seat is used twice."""
    groups = make([45, 45, 24, 24, 45, 24, 45, 24])
    rooms = [Room(1, 96, 12), Room(2, 96, 12), Room(3, 96, 12)]
    plan, pairs = plan_seats(groups, rooms)
    students = [s for _, _, s, _ in plan]
    assert len(students) == 276 and len(set(students)) == 276
    seats = [(r, seat) for _, r, _, seat in plan]
    assert len(seats) == len(set(seats))            # no seat used twice
    assert pairs == 0


def test_two_equal_courses_odd_columns():
    """The case the old round-robin got wrong (28 front-back pairs)."""
    plan, pairs = plan_seats(make([20, 20]), [Room(1, 40, 5)])
    assert pairs == 0
    assert count_same_course_pairs(layout_of(plan, 1), 5) == 0


def test_spare_seats_used_as_buffer():
    """30 + 5 students in 40 seats: the 5 spare seats should separate the big course."""
    plan, pairs = plan_seats(make([30, 5]), [Room(1, 40, 5)])
    assert len(plan) == 35
    old_round_robin_pairs = 47                     # measured on the original algorithm
    assert pairs < old_round_robin_pairs


def test_seats_taken_by_other_exam_are_skipped():
    """Seats already used by another exam at the same time are never given out again."""
    taken = {1: {1: 99, 2: 99}}
    plan, _ = plan_seats(make([3]), [Room(1, 6, 3)], taken)
    assert {seat for *_, seat in plan}.isdisjoint({1, 2})


def test_not_enough_seats():
    """Asking for more seats than the halls have raises NotEnoughSeats."""
    try:
        plan_seats(make([10]), [Room(1, 8, 4)])
    except NotEnoughSeats as e:
        assert e.missing == 2
    else:
        raise AssertionError("expected NotEnoughSeats")


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("PASS", name)
