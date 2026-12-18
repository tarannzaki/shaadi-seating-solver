"""The seating solver. Pure Python, no libraries to install.

How it works, in three steps:
  1. GREEDY: seat the hardest families first, each at the best table with room.
  2. LOCAL SEARCH: try thousands of small changes ("move this family there and
     push those people here"). Keep a change when it helps. Early on, sometimes
     keep a slightly worse one too, so we don't get stuck. This trick is called
     simulated annealing.
  3. SCORE: check all five rules and explain every one that is broken.

Every plan has a COST, and lower is better. Breaking a rule adds points.
Table size and keep-apart are never allowed to break, so they have no price:
any change that would break them is thrown away.

For a late RSVP we run the same search, but start from the existing plan and
also charge points for every guest who has to change table.
"""

import math
import random

from guest_list import find_pairs

COST_WHEELCHAIR = 100   # a wheelchair user is not near the entrance
COST_GRANDPARENT = 60   # a grandparent is not at a warm table
COST_SPLIT = 40         # a family uses one more table than it needs
COST_DISTANCE = 2       # a split family sits far apart (per step of distance)
COST_MOVED = 3          # re-planning only: an already seated guest changes table

SEARCH_STEPS = 40_000
MAX_CHAIN = 6           # longest "A pushes B, B pushes C..." we will try


class SeatingError(ValueError):
    """Raised when no plan is possible. The message is shown to the user."""


class Plan:
    """Who sits where, plus quick ways to change it and measure it."""

    def __init__(self, guests, tables, old_seats=None):
        self.guests = {g["id"]: g for g in guests}
        self.tables = {t["id"]: t for t in tables}
        self.old_seats = old_seats or {}
        self.seat = {}                               # guest id -> table id
        self.at_table = {t: set() for t in self.tables}  # table id -> guest ids

        self.families = {}                           # family -> guest ids
        for g in guests:
            self.families.setdefault(g["family"], []).append(g["id"])

        self.enemies = {g["id"]: set() for g in guests}
        self.pairs, self.warnings = find_pairs(guests)
        for a, b in self.pairs:
            self.enemies[a].add(b)
            self.enemies[b].add(a)

        biggest = max(t["seats"] for t in tables)
        self.tables_needed = {
            f: math.ceil(len(members) / biggest) for f, members in self.families.items()
        }

    def place(self, guest, table):
        """Seat a guest. table=None takes them out of their seat."""
        old = self.seat.pop(guest, None)
        if old is not None:
            self.at_table[old].discard(guest)
        if table is not None:
            self.seat[guest] = table
            self.at_table[table].add(guest)

    def room(self, table):
        return self.tables[table]["seats"] - len(self.at_table[table])

    def has_enemy(self, guest, table):
        return not self.enemies[guest].isdisjoint(self.at_table[table])

    def groups_at(self, table):
        """Split the people at one table into their families."""
        groups = {}
        for guest in sorted(self.at_table[table]):
            groups.setdefault(self.guests[guest]["family"], []).append(guest)
        return list(groups.values())

    def family_cost(self, family):
        """Points for everything that is wrong with one family's seats."""
        cost = 0
        used = set()
        for guest in self.families[family]:
            table_id = self.seat.get(guest)
            if table_id is None:
                continue
            used.add(table_id)
            table, info = self.tables[table_id], self.guests[guest]
            if info["wheelchair"] and not table["near_entrance"]:
                cost += COST_WHEELCHAIR
            if info["age_group"] == "grandparent" and not table["warm"]:
                cost += COST_GRANDPARENT
            if self.old_seats.get(guest, table_id) != table_id:
                cost += COST_MOVED
        cost += COST_SPLIT * max(0, len(used) - self.tables_needed[family])
        if len(used) > 1:
            cost += COST_DISTANCE * self._spread(used)
        return cost

    def _spread(self, table_ids):
        """How far a split family's tables are from the first one."""
        first, *others = [self.tables[t] for t in sorted(table_ids)]
        return sum(
            max(abs(first["row"] - t["row"]), abs(first["column"] - t["column"])) - 1
            for t in others
        )

    def total_cost(self):
        return sum(self.family_cost(f) for f in self.families)


# ---------- Step 1: greedy ----------

def _seat_greedily(plan, families):
    """Give each family the cheapest table that has room."""
    def difficulty(family):
        people = [plan.guests[g] for g in plan.families[family]]
        wheelchairs = sum(p["wheelchair"] for p in people)
        grandparents = sum(p["age_group"] == "grandparent" for p in people)
        return (-wheelchairs, -grandparents, -len(people), family)

    for family in sorted(families, key=difficulty):
        waiting = [g for g in plan.families[family] if g not in plan.seat]
        while waiting:
            best = None
            for table in plan.tables:
                # Sit them down one by one, so that two enemies inside the
                # same family are noticed too.
                fits = []
                for g in waiting:
                    if plan.room(table) > 0 and not plan.has_enemy(g, table):
                        plan.place(g, table)
                        fits.append(g)
                if not fits:
                    continue
                # Seat as many as possible, then as cheaply as possible,
                # then choose the fullest table so big gaps stay open.
                rank = (-len(fits), plan.family_cost(family), plan.room(table), table)
                for g in fits:
                    plan.place(g, None)
                if best is None or rank < best[0]:
                    best = (rank, table, fits)
            if best is None:
                raise SeatingError(
                    f"Could not seat everyone from {family}: the keep-apart "
                    "rules and table sizes leave no seat for them."
                )
            for g in best[2]:
                plan.place(g, best[1])
            waiting = [g for g in waiting if g not in best[2]]


# ---------- Step 2: local search ----------

def _suggest_change(plan, rng, family_names, unhappy):
    """Invent one random change. Returns {guest: new table}, or None."""
    # Half of the time, work on a family that has a problem.
    family = rng.choice(unhappy if unhappy and rng.random() < 0.5 else family_names)
    members = plan.families[family]
    someone = rng.choice(members)
    dice = rng.random()
    if dice < 0.1:
        group = [someone]
    elif dice < 0.55 and plan.tables_needed[family] == 1:
        group = members
    else:
        group = [g for g in members if plan.seat[g] == plan.seat[someone]]

    # When re-planning, often try sending people back to their old table.
    target = plan.old_seats.get(someone) if rng.random() < 0.3 else None
    if target is None:
        target = rng.choice(list(plan.tables))
    moving = [g for g in group if plan.seat[g] != target]
    if not moving or len(group) > plan.tables[target]["seats"]:
        return None

    change = {}
    free = {t: plan.room(t) for t in plan.tables}
    to_seat = [(moving, target)]
    for _ in range(MAX_CHAIN):
        group, table = to_seat.pop()
        for g in group:
            free[change.get(g, plan.seat[g])] += 1
            change[g] = table
        free[table] -= len(group)

        # Not enough room? Push families out, and find each a new table.
        # That table may be full too, which makes a chain of moves.
        others = [g for g in plan.groups_at(table) if g[0] not in change]
        rng.shuffle(others)
        space = free[table]
        while space < 0:
            if not others:
                return None
            pushed = others.pop()
            space += len(pushed)
            options = [t for t in plan.tables if t != table and free[t] >= len(pushed)]
            if not options or rng.random() < 0.1:
                options = [t for t in plan.tables if t != table]
            to_seat.append((pushed, rng.choice(options)))
        if not to_seat:
            return change if min(free.values()) >= 0 else None
    return None  # the chain got too long


def _improve(plan, rng, steps, start_heat):
    """Try many changes and leave the plan at the best version we saw."""
    family_names = sorted(plan.families)
    costs = {f: plan.family_cost(f) for f in family_names}
    cost = best_cost = sum(costs.values())
    best_seat = dict(plan.seat)
    unhappy = [f for f in family_names if costs[f] > 0]

    for step in range(steps):
        if best_cost == 0:
            break
        heat = start_heat * (0.3 / start_heat) ** (step / steps)  # cools down slowly
        change = _suggest_change(plan, rng, family_names, unhappy)
        if change is None:
            continue
        before = {g: plan.seat[g] for g in change}
        for g, table in change.items():
            plan.place(g, table)

        allowed = not any(plan.has_enemy(g, plan.seat[g]) for g in change)
        if allowed:
            touched = {plan.guests[g]["family"] for g in change}
            new_costs = {f: plan.family_cost(f) for f in touched}
            extra = sum(new_costs.values()) - sum(costs[f] for f in touched)
            allowed = extra <= 0 or rng.random() < math.exp(-extra / heat)
        if not allowed:
            for g, table in before.items():  # undo
                plan.place(g, table)
            continue

        costs.update(new_costs)
        cost += extra
        unhappy = [f for f in family_names if costs[f] > 0]
        if cost < best_cost:
            best_cost, best_seat = cost, dict(plan.seat)

    for g, table in best_seat.items():
        plan.place(g, table)


# ---------- Step 3: score ----------

def score_plan(plan):
    """Check all five rules. Returns the score and a list of problems."""
    problems = []

    def rule(key, label, checks):
        """checks is a list of (is it ok?, message if it is not)."""
        bad = [message for ok, message in checks if not ok]
        problems.extend({"rule": key, "message": m} for m in bad)
        return {"key": key, "label": label,
                "satisfied": len(checks) - len(bad), "total": len(checks)}

    def table_of(guest):
        return plan.tables[plan.seat[guest]]

    people = list(plan.guests.values())
    name = {g["id"]: g["name"] for g in people}
    families = []
    for f, members in plan.families.items():
        if len(members) > 1:
            count = len({plan.seat[g] for g in members})
            families.append((count <= plan.tables_needed[f],
                             f"{f} is split across {count} tables."))

    rules = [
        rule("size", "No table is over-full", [
            (plan.room(t) >= 0, f"Table {t} has too many guests.") for t in plan.tables]),
        rule("family", "Families sit together", families),
        rule("grandparent", "Grandparents are at warm tables", [
            (table_of(g["id"])["warm"],
             f"{g['name']} is at table {plan.seat[g['id']]}, which is not warm.")
            for g in people if g["age_group"] == "grandparent"]),
        rule("wheelchair", "Wheelchair users are near the entrance", [
            (table_of(g["id"])["near_entrance"],
             f"{g['name']} is at table {plan.seat[g['id']]}, far from the entrance.")
            for g in people if g["wheelchair"]]),
        rule("apart", "Keep-apart pairs are at different tables", [
            (plan.seat[a] != plan.seat[b], f"{name[a]} and {name[b]} share a table.")
            for a, b in plan.pairs]),
    ]
    satisfied = sum(r["satisfied"] for r in rules)
    total = sum(r["total"] for r in rules)
    # Round down, so 100% always means every single check passed.
    return {"percent": math.floor(1000 * satisfied / total) / 10,
            "satisfied": satisfied, "total": total,
            "rules": rules, "problems": problems}


# ---------- The two functions the rest of the app uses ----------

def _check_space(guests, tables):
    seats = sum(t["seats"] for t in tables)
    if len(guests) > seats:
        raise SeatingError(f"There are {len(guests)} guests but only {seats} seats.")


def _result(plan):
    return {"seats": dict(sorted(plan.seat.items())),
            "score": score_plan(plan), "warnings": plan.warnings}


def solve(guests, tables, seed=2, steps=SEARCH_STEPS):
    """Seat everybody from scratch."""
    _check_space(guests, tables)
    plan = Plan(guests, tables)
    _seat_greedily(plan, plan.families)
    _improve(plan, random.Random(seed), steps, start_heat=30)
    return _result(plan)


def replan(guests, tables, old_seats, seed=2, steps=SEARCH_STEPS, tries=3):
    """Seat new guests while moving as few already seated guests as possible.

    guests is everyone, old and new. old_seats is the plan we already had.
    We search a few times and keep the cheapest plan found.
    """
    _check_space(guests, tables)
    best = None
    for attempt in range(tries):
        plan = Plan(guests, tables, old_seats)
        for guest in plan.guests:
            if guest in old_seats:
                plan.place(guest, old_seats[guest])
        # A new keep-apart pair may share a table in the old plan: one gets up.
        for a, b in plan.pairs:
            if a in plan.seat and plan.seat[a] == plan.seat.get(b):
                plan.place(b, None)
        newcomers = {g["family"] for g in guests if g["id"] not in plan.seat}
        _seat_greedily(plan, newcomers)
        _improve(plan, random.Random(seed + attempt), steps // tries, start_heat=15)
        cost = plan.total_cost()
        if best is None or cost < best[0]:
            best = (cost, plan)
    result = _result(best[1])
    result["moved"] = moved_guests(old_seats, result["seats"])
    return result


def moved_guests(old_seats, new_seats):
    """Ids of guests who were already seated and now have a different table."""
    return [g for g, table in old_seats.items() if new_seats.get(g, table) != table]
