"""Compare the old round-robin seating with the new neighbour-aware seating (no database needed).

Counts same-course neighbour pairs (side by side or one behind the other) for:
  * the GSV demo (276 students, 8 courses, 3 halls of 8 x 12),
  * two equal courses of 20 students in one 8 x 5 hall,
  * 400 random hall setups (2-6 courses, 1-3 halls, random sizes; fixed seed, so the result repeats).

Run:  python scripts/compare_seating.py
"""
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from allocation import Room, _round_robin_plan, plan_seats  # noqa: E402


def make(sizes):
    """{exam_id: [student ids]} with the given number of students per exam."""
    groups, sid = {}, 1
    for exam, n in enumerate(sizes, start=1):
        groups[exam] = list(range(sid, sid + n))
        sid += n
    return groups


def compare(sizes, rooms):
    """(pairs with the old round-robin plan, pairs with the new plan)."""
    groups = make(sizes)
    return _round_robin_plan(groups, rooms, {})[1], plan_seats(groups, rooms)[1]


def random_case(rng):
    """One random hall setup: 1-3 equal halls and 2-6 courses whose sizes fit in the seats."""
    cols, rows = rng.randint(3, 12), rng.randint(3, 9)
    rooms = [Room(i + 1, rows * cols, cols) for i in range(rng.randint(1, 3))]
    cap = sum(r.capacity for r in rooms)
    total, k = rng.randint(cap // 2, cap), rng.randint(2, 6)
    sizes = [max(1, total // k + rng.randint(-3, 3)) for _ in range(k)]
    while sum(sizes) > cap:
        sizes[sizes.index(max(sizes))] -= 1
    return sizes, rooms


if __name__ == "__main__":
    print("GSV demo (276 students, 3 halls):   old %d, new %d"
          % compare([45, 45, 24, 24, 45, 24, 45, 24], [Room(i, 96, 12) for i in (1, 2, 3)]))
    print("Two equal courses, 8 x 5 hall:      old %d, new %d" % compare([20, 20], [Room(1, 40, 5)]))
    rng = random.Random(7)
    old = new = better = same = worse = 0
    for _ in range(400):
        o, n = compare(*random_case(rng))
        old, new = old + o, new + n
        better, same, worse = better + (n < o), same + (n == o), worse + (n > o)
    print(f"400 random hall setups:             old {old}, new {new} "
          f"(new better in {better}, equal in {same}, worse in {worse})")
