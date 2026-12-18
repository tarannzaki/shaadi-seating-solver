"""The front door of the solver on AWS Lambda.

The website sends a POST request with JSON. "action" says what to do:

  {"action": "sample"}
      -> the tables, the sample guest list and the late family (CSV text)
  {"action": "solve", "guests_csv": "..."}
      -> tables, guests, seats and score
  {"action": "replan", "guests_csv": "...", "late_csv": "...", "seats": {...}}
      -> the same, plus who moved, and the plan we'd get by starting over.
         late_csv may be left out, to re-plan after adding a keep-apart pair.

Nothing is stored. Every request carries everything it needs.
"""

import base64
import json

from guest_list import GuestListError, read_guests, write_csv
from sample_data import make_sample
from solver import SeatingError, moved_guests, replan, solve
from venue import build_tables

MAX_BODY = 500_000  # characters; a 400 guest list is about 20,000


class BadRequest(ValueError):
    """The website sent something we cannot use."""


def text_field(data, key):
    value = data.get(key)
    if not isinstance(value, str) or not value.strip():
        raise BadRequest(f"'{key}' is missing.")
    return value


def do_sample(data):
    guests, late = make_sample()
    return {"tables": build_tables(),
            "guests_csv": write_csv(guests), "late_csv": write_csv(late)}


def do_solve(data):
    guests, tables = read_guests(text_field(data, "guests_csv")), build_tables()
    return {"tables": tables, "guests": guests, **solve(guests, tables)}


def do_replan(data):
    tables = build_tables()
    guests = read_guests(text_field(data, "guests_csv"))
    late = []
    if data.get("late_csv"):
        late = read_guests(text_field(data, "late_csv"), first_number=len(guests) + 1)
    seats = check_seats(data.get("seats"), guests, tables)

    everyone = guests + late
    result = replan(everyone, tables, seats)
    fresh = solve(everyone, tables)
    return {"tables": tables, "guests": everyone,
            "late_ids": [g["id"] for g in late],
            "fresh_seats": fresh["seats"],
            "moved_if_started_over": len(moved_guests(seats, fresh["seats"])),
            **result}


def check_seats(seats, guests, tables):
    """Never trust data from outside: make sure the old plan is a real plan."""
    if not isinstance(seats, dict) or set(seats) != {g["id"] for g in guests}:
        raise BadRequest("The old plan does not match the guest list. Solve again first.")
    room = {t["id"]: t["seats"] for t in tables}
    for table in seats.values():
        if not isinstance(table, int) or table not in room:
            raise BadRequest("The old plan uses a table that does not exist.")
        room[table] -= 1
    if min(room.values()) < 0:
        raise BadRequest("The old plan has an over-full table.")
    return seats


ACTIONS = {"sample": do_sample, "solve": do_solve, "replan": do_replan}


def reply(status, body):
    return {"statusCode": status,
            "headers": {"Content-Type": "application/json"},
            "body": json.dumps(body)}


def lambda_handler(event, context):
    """AWS calls this function for every request."""
    try:
        body = event.get("body") or "{}"
        if event.get("isBase64Encoded"):
            body = base64.b64decode(body).decode("utf-8")
        if len(body) > MAX_BODY:
            return reply(413, {"error": "That guest list is too big."})
        data = json.loads(body)
        action = ACTIONS.get(data.get("action")) if isinstance(data, dict) else None
        if action is None:
            raise BadRequest("Unknown action. Use sample, solve or replan.")
        return reply(200, action(data))
    except (BadRequest, GuestListError, SeatingError) as error:
        return reply(400, {"error": str(error)})
    except ValueError:
        return reply(400, {"error": "The request was not valid JSON."})
