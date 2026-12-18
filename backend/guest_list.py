"""Reads a guest list CSV and turns it into a list of guest dictionaries."""

import csv
import io

COLUMNS = ["name", "family", "side", "age_group", "wheelchair", "keep_apart_from"]
AGE_GROUPS = {"child", "adult", "grandparent"}
YES_WORDS = {"yes", "y", "true", "1"}


class GuestListError(ValueError):
    """Raised when the CSV cannot be used. The message is shown to the user."""


def read_guests(csv_text, first_number=1):
    """Turn CSV text into guests. first_number sets the first guest id."""
    reader = csv.DictReader(io.StringIO(csv_text.lstrip("\ufeff")))
    headers = [(h or "").strip().lower() for h in (reader.fieldnames or [])]
    for needed in ("name", "family"):
        if needed not in headers:
            raise GuestListError(f"The CSV needs a '{needed}' column.")
    reader.fieldnames = headers

    guests = []
    for line, row in enumerate(reader, start=2):
        # Tidy every cell. Missing cells become empty text.
        row = {k: v.strip() for k, v in row.items() if k and isinstance(v, str)}
        if not any(row.values()):
            continue  # skip blank lines
        name = row.get("name", "")
        if not name:
            raise GuestListError(f"Line {line} has no name.")
        age_group = row.get("age_group", "").lower() or "adult"
        if age_group not in AGE_GROUPS:
            raise GuestListError(
                f"Line {line}: age_group must be child, adult or grandparent, "
                f"not '{age_group}'."
            )
        guests.append({
            "id": f"G{first_number + len(guests):03d}",
            "name": name,
            # A guest with no family is treated as a family of one.
            "family": row.get("family") or f"{name} (solo)",
            "side": row.get("side", ""),
            "age_group": age_group,
            "wheelchair": row.get("wheelchair", "").lower() in YES_WORDS,
            "keep_apart_from": [
                n.strip() for n in row.get("keep_apart_from", "").split(";") if n.strip()
            ],
        })
    if not guests:
        raise GuestListError("The CSV has no guests in it.")
    return guests


def write_csv(guests):
    """Turn guests back into CSV text."""
    output = io.StringIO()
    writer = csv.writer(output, lineterminator="\n")
    writer.writerow(COLUMNS)
    for g in guests:
        writer.writerow([
            g["name"], g["family"], g["side"], g["age_group"],
            "yes" if g["wheelchair"] else "no", ";".join(g["keep_apart_from"]),
        ])
    return output.getvalue()


def find_pairs(guests):
    """Match keep_apart_from names to guest ids.

    Returns (pairs, warnings). Names that match nobody become a warning.
    """
    ids_by_name = {}
    for g in guests:
        ids_by_name.setdefault(g["name"].lower(), []).append(g["id"])
    pairs, warnings = set(), []
    for g in guests:
        for other in g["keep_apart_from"]:
            matches = [i for i in ids_by_name.get(other.lower(), []) if i != g["id"]]
            if not matches:
                warnings.append(f"{g['name']}: nobody called '{other}' is on the list.")
            for match in matches:
                pairs.add(tuple(sorted((g["id"], match))))
    return sorted(pairs), warnings
