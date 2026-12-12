"""Seating algorithm (pure Python, no database, no Streamlit), so it can be unit-tested.

Idea
----
Seats in a room are numbered row by row: seat 1..num_cols is the first row, and so on.
We walk the seats in that order and, for every free seat, give it to the course that

  1. is NOT already sitting directly to the left, right, in front of or behind that seat, and
  2. has the most students still waiting (so big courses are spread out early).

If every waiting course would sit next to itself and the rooms still have spare seats,
the seat is left empty as a buffer. Only when there is no spare seat left do we accept a
same-course neighbour, and `count_same_course_pairs` reports how many such pairs remain.
"""
from collections import deque
from dataclasses import dataclass


@dataclass(frozen=True)
class Room:
    """A room as the algorithm needs it."""
    room_id: int
    capacity: int      # usable seats: seat numbers 1..capacity
    num_cols: int      # seats per row


class NotEnoughSeats(Exception):
    """Raised when the chosen rooms cannot hold every waiting student."""

    def __init__(self, missing: int):
        """Store the shortfall so the message can say how many seats are missing."""
        super().__init__(f"Not enough capacity: {missing} students would be left without a seat. Nothing saved.")
        self.missing = missing


def _neighbours(seat: int, cols: int, cap: int):
    """Seat numbers to the left, right, front and back of `seat` (only those inside the room)."""
    row, col = divmod(seat - 1, cols)
    out = []
    if col > 0:
        out.append(seat - 1)
    if col < cols - 1 and seat + 1 <= cap:
        out.append(seat + 1)
    if row > 0:
        out.append(seat - cols)
    if seat + cols <= cap:
        out.append(seat + cols)
    return out


def plan_seats(groups, rooms, taken=None):
    """Decide a seat for every student, keeping same-course neighbours to a minimum.

    Two strategies are tried and the plan with fewer same-course neighbour pairs is kept:
    the neighbour-aware greedy fill (`_greedy_plan`) and the original round-robin with
    shifted rows (`_round_robin_plan`). Arguments and return value are as in `_greedy_plan`.
    """
    taken = taken or {}
    best = _greedy_plan(groups, rooms, taken)
    if best[1] > 0:
        other = _round_robin_plan(groups, rooms, taken)
        if other[1] < best[1]:
            best = other
    return best


def shifted_seat_order(cap, cols):
    """Seat numbers in a 'shifted' order: each row is rotated one place more than the row before,
    so a round-robin of courses does not line up the same course front-to-back."""
    order = []
    for r in range(-(-cap // cols)):
        for c in range(cols):
            n = r * cols + (c + r) % cols + 1
            if n <= cap:
                order.append(n)
    return order


def _round_robin_plan(groups, rooms, taken):
    """Original strategy: one student of course A, one of B, one of C ... placed in shifted seat order."""
    from itertools import zip_longest
    mixed = [x for tup in zip_longest(*[[(e, s) for s in ids] for e, ids in groups.items()])
             for x in tup if x is not None]
    free = sum(r.capacity - len(taken.get(r.room_id, {})) for r in rooms)
    if len(mixed) > free:
        raise NotEnoughSeats(len(mixed) - free)
    assignments, layout, i = [], {}, 0
    for room in rooms:
        occupied = dict(taken.get(room.room_id, {}))
        for seat in shifted_seat_order(room.capacity, room.num_cols):
            if i >= len(mixed):
                break
            if seat in occupied:
                continue
            exam, student = mixed[i]
            occupied[seat] = exam
            assignments.append((exam, room.room_id, student, seat))
            i += 1
        layout[room.room_id] = occupied
    return assignments, sum(count_same_course_pairs(layout[r.room_id], r.num_cols) for r in rooms)


def _greedy_plan(groups, rooms, taken):
    """Neighbour-aware greedy fill (see the module docstring).

    groups : {exam_id: [student_id, ...]}  students in roll-number order, per exam (course)
    rooms  : [Room, ...]                    rooms to fill, in the order they should be used
    taken  : {room_id: {seat_no: exam_id}}  seats already occupied in this time slot

    Returns (assignments, same_course_pairs) where assignments is a list of
    (exam_id, room_id, student_id, seat_no) tuples ready to INSERT.
    Raises NotEnoughSeats when the rooms are too small.
    """
    waiting = {e: deque(s) for e, s in groups.items() if s}
    total = sum(len(q) for q in waiting.values())
    free = sum(r.capacity - len(taken.get(r.room_id, {})) for r in rooms)
    if total > free:
        raise NotEnoughSeats(total - free)
    spare = free - total                         # seats we may leave empty as buffers

    order = {e: i for i, e in enumerate(groups)}  # tie-break: keep the caller's exam order
    assignments, layout = [], {}
    for room in rooms:
        occupied = dict(taken.get(room.room_id, {}))  # seat_no -> exam_id in this room
        for seat in range(1, room.capacity + 1):
            if not any(waiting.values()):
                break
            if seat in occupied:
                continue
            near = {occupied.get(n) for n in _neighbours(seat, room.num_cols, room.capacity)}
            ready = [e for e, q in waiting.items() if q]
            safe = [e for e in ready if e not in near]
            if safe:
                pick = max(safe, key=lambda e: (len(waiting[e]), -order[e]))
            elif spare > 0:                       # leave a gap instead of a same-course pair
                spare -= 1
                continue
            else:                                 # no choice left: accept the neighbour
                pick = max(ready, key=lambda e: (len(waiting[e]), -order[e]))
            occupied[seat] = pick
            assignments.append((pick, room.room_id, waiting[pick].popleft(), seat))
        layout[room.room_id] = occupied
    pairs = sum(count_same_course_pairs(layout[r.room_id], r.num_cols) for r in rooms if r.room_id in layout)
    return assignments, pairs


def count_same_course_pairs(occupied, cols):
    """Count left-right and front-back neighbour pairs that share a course.

    occupied : {seat_no: course}   cols : seats per row
    """
    pairs = 0
    for seat, course in occupied.items():
        if (seat - 1) % cols < cols - 1 and occupied.get(seat + 1) == course:
            pairs += 1                            # right-hand neighbour
        if occupied.get(seat + cols) == course:
            pairs += 1                            # neighbour behind
    return pairs
