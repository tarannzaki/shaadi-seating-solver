"""Automatic checks. Run them with:  python -m unittest discover tests"""

import sys
import unittest
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend"))

from guest_list import GuestListError, read_guests, write_csv
from sample_data import make_sample
from solver import SeatingError, replan, solve
from venue import build_tables

HEADER = "name,family,side,age_group,wheelchair,keep_apart_from\n"


class SampleWedding(unittest.TestCase):
    """Checks on the 400 guest sample and the late RSVP."""

    @classmethod
    def setUpClass(cls):
        sample, late = make_sample()
        cls.tables = build_tables()
        cls.guests = read_guests(write_csv(sample))
        cls.late = read_guests(write_csv(late), first_number=401)
        cls.plan = solve(cls.guests, cls.tables)
        cls.new_plan = replan(cls.guests + cls.late, cls.tables, cls.plan["seats"])

    def test_everyone_has_exactly_one_seat(self):
        self.assertEqual(len(self.guests), 400)
        self.assertEqual(set(self.plan["seats"]), {g["id"] for g in self.guests})
        self.assertEqual(len(self.new_plan["seats"]), 406)

    def test_no_table_is_over_full(self):
        # Count by hand instead of trusting the solver's own score.
        for plan in (self.plan, self.new_plan):
            self.assertLessEqual(max(Counter(plan["seats"].values()).values()), 10)

    def test_all_rules_pass(self):
        self.assertEqual(self.plan["score"]["problems"], [])
        self.assertEqual(self.new_plan["score"]["problems"], [])

    def test_the_two_uncles_are_apart(self):
        uncle = next(g for g in self.guests if g["keep_apart_from"]
                     and g["family"] == "Sharma (Delhi)")
        other = next(g for g in self.guests if g["name"] == uncle["keep_apart_from"][0])
        self.assertNotEqual(self.new_plan["seats"][uncle["id"]],
                            self.new_plan["seats"][other["id"]])

    def test_late_family_sits_together_and_few_guests_move(self):
        self.assertEqual(len({self.new_plan["seats"][g["id"]] for g in self.late}), 1)
        self.assertLessEqual(len(self.new_plan["moved"]), 12)

    def test_moved_list_is_true(self):
        old, new = self.plan["seats"], self.new_plan["seats"]
        self.assertEqual(set(self.new_plan["moved"]), {g for g in old if old[g] != new[g]})

    def test_same_input_gives_same_plan(self):
        self.assertEqual(solve(self.guests, self.tables)["seats"], self.plan["seats"])


class TrickyInput(unittest.TestCase):
    def solve_csv(self, rows):
        return solve(read_guests(HEADER + rows), build_tables(), steps=3000)

    def test_too_many_guests(self):
        with self.assertRaises(SeatingError):
            self.solve_csv("".join(f"P{n},F{n},,,,\n" for n in range(421)))

    def test_full_hall_still_works(self):
        result = self.solve_csv("".join(f"P{n},F{n // 5},,,,\n" for n in range(420)))
        self.assertEqual(len(result["seats"]), 420)

    def test_keep_apart_inside_one_family_wins(self):
        result = self.solve_csv("Asha,Rao,,,,Dev\nDev,Rao,,,,\n")
        self.assertNotEqual(result["seats"]["G001"], result["seats"]["G002"])
        self.assertEqual(len(result["score"]["problems"]), 1)  # family is split

    def test_unknown_keep_apart_name_is_a_warning(self):
        self.assertEqual(len(self.solve_csv("Asha,Rao,,,,Nobody\n")["warnings"]), 1)

    def test_impossible_wish_is_reported_not_hidden(self):
        rows = "".join(f"P{n},F{n},,adult,yes,\n" for n in range(75))  # 70 entrance seats
        score = self.solve_csv(rows)["score"]
        self.assertEqual(len(score["problems"]), 5)
        self.assertLess(score["percent"], 100)

    def test_bad_csv_messages(self):
        for text in ("", "name\nAsha\n", HEADER, HEADER + "Asha,Rao,,old,,\n"):
            with self.assertRaises(GuestListError):
                read_guests(text)

    def test_replan_with_nobody_new_moves_nobody(self):
        guests = read_guests(HEADER + "Asha,Rao,,,,\nDev,Rao,,,,\n")
        plan = solve(guests, build_tables())
        self.assertEqual(replan(guests, build_tables(), plan["seats"])["moved"], [])


if __name__ == "__main__":
    unittest.main()
