"""Try the solver in the terminal:  python run_local.py"""

import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "backend"))

from guest_list import read_guests
from solver import moved_guests, replan, solve
from venue import build_tables


def show(title, result, seconds):
    score = result["score"]
    print(f"\n=== {title} ({seconds:.1f} seconds) ===")
    print(f"Score: {score['percent']}%  ({score['satisfied']} of {score['total']} checks)")
    for rule in score["rules"]:
        print(f"  {rule['satisfied']:>3} / {rule['total']:<3} {rule['label']}")
    for problem in score["problems"]:
        print("  ! " + problem["message"])


tables = build_tables()
guests = read_guests((ROOT / "sample_data/guests.csv").read_text(encoding="utf-8"))
late = read_guests((ROOT / "sample_data/late_family.csv").read_text(encoding="utf-8"),
                   first_number=len(guests) + 1)

start = time.perf_counter()
plan = solve(guests, tables)
show(f"{len(guests)} guests seated", plan, time.perf_counter() - start)

start = time.perf_counter()
new_plan = replan(guests + late, tables, plan["seats"])
show(f"Late RSVP: {late[0]['family']}, {len(late)} people", new_plan,
     time.perf_counter() - start)

fresh = solve(guests + late, tables)
names = {g["id"]: g["name"] for g in guests}
print(f"\nMoved only {len(new_plan['moved'])} guests.")
for g in new_plan["moved"]:
    print(f"  {names[g]}: table {plan['seats'][g]} -> {new_plan['seats'][g]}")
print(f"Starting over would have moved {len(moved_guests(plan['seats'], fresh['seats']))}.")
