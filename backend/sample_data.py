"""Creates the sample wedding: 400 guests, plus a family that RSVPs late.

All names are made up. Run this file to write the CSVs in sample_data/.
"""

import random
from pathlib import Path

from guest_list import write_csv

GUEST_COUNT = 400

SURNAMES = """Sharma Verma Gupta Kapoor Malhotra Mehta Iyer Nair Reddy Singh
Chopra Bansal Agarwal Joshi Desai Patel Khanna Bhatia Sethi Rao Menon Kulkarni
Banerjee Chatterjee Mishra Pandey Saxena Arora Gill Dhillon""".split()
CITIES = "Delhi Jaipur Lucknow Mumbai Pune Chandigarh Amritsar Bengaluru".split()

MEN = """Rajesh Suresh Amit Vikram Anil Sanjay Rohit Arjun Karan Nikhil Manish
Deepak Rahul Varun Gaurav Ashok Pankaj Sandeep Vivek Harish Naveen Aditya""".split()
WOMEN = """Priya Anjali Sunita Neha Pooja Kavita Ritu Meera Swati Nisha Divya
Shreya Rekha Anita Sneha Preeti Jyoti Seema Aarti Komal Pallavi Isha""".split()
CHILDREN = """Aarav Vivaan Anaya Diya Kabir Ishaan Myra Saanvi Reyansh Aadhya
Vihaan Kiara Arnav Tara Dhruv Navya""".split()
GRANDFATHERS = "Ramesh Mohan Om Hari Kishan Brij Gopal Dev Jagdish Madan".split()
GRANDMOTHERS = "Kamla Savitri Shanti Pushpa Sarla Urmila Vimla Sharda Nirmala Leela".split()

# (how many families, size, grandparents, wheelchair user?)
# "grandparent" means a grandparent uses the wheelchair, "adult" an adult does.
FAMILY_PLAN = [
    (2, 5, 1, "grandparent"), (1, 4, 1, "grandparent"),  # need warm AND near the door
    (1, 6, 0, "adult"), (1, 5, 0, "adult"), (1, 4, 0, "adult"),
    (2, 12, 2, None), (1, 13, 2, None),  # too big for one table
    (4, 8, 2, None), (5, 7, 2, None), (6, 6, 2, None), (6, 5, 1, None), (5, 4, 1, None),
    (2, 9, 0, None), (4, 8, 0, None), (4, 6, 0, None), (3, 5, 0, None), (5, 4, 0, None),
    (6, 3, 0, None), (4, 2, 0, None),
]


def make_name(rng, first_names, surname, used):
    """Pick a full name nobody else has."""
    free = [f"{first} {surname}" for first in first_names
            if f"{first} {surname}" not in used]
    while not free:  # every plain name is taken, so add an initial
        initial = rng.choice("ABCDEFGHIJKLMNOPQRSTUVWXYZ")
        name = f"{rng.choice(first_names)} {initial}. {surname}"
        free = [name] if name not in used else []
    name = rng.choice(free)
    used.add(name)
    return name


def make_family(rng, label, surname, side, size, grandparents, wheelchair, used):
    """Create one family of the given size."""
    children = 0 if size < 3 else min(size - grandparents - 2, rng.randint(1, 3))
    children = max(children, 0)
    guests = []
    for n in range(size):
        if n < grandparents:
            age, names = "grandparent", (GRANDMOTHERS if n == 0 else GRANDFATHERS)
        elif n >= size - children:
            age, names = "child", CHILDREN
        else:
            age, names = "adult", (MEN if (n - grandparents) % 2 == 0 else WOMEN)
        guests.append({
            "name": make_name(rng, names, surname, used),
            "family": label, "side": side, "age_group": age,
            "wheelchair": False, "keep_apart_from": [],
        })
    if wheelchair:
        next(g for g in guests if g["age_group"] == wheelchair)["wheelchair"] = True
    return guests


def make_sample(seed=2026):
    """Return (guests, late_family)."""
    rng = random.Random(seed)
    used = set()
    labels = [(s, f"{s} ({c})") for s in SURNAMES for c in CITIES]
    rng.shuffle(labels)
    # Make sure the famous two uncles exist, whatever the shuffle does.
    for wanted in ("Verma (Lucknow)", "Sharma (Delhi)"):
        labels.sort(key=lambda item: item[1] != wanted)

    shapes = [shape[1:] for shape in FAMILY_PLAN for _ in range(shape[0])]
    rng.shuffle(shapes)
    guests = []
    for (surname, label), (size, old, wheelchair) in zip(labels, shapes):
        side = "Bride" if rng.random() < 0.5 else "Groom"
        guests += make_family(rng, label, surname, side, size, old, wheelchair, used)

    # Fill up to exactly 400 with groups of friends.
    number = 1
    while len(guests) < GUEST_COUNT:
        size = min(5, GUEST_COUNT - len(guests))
        for _ in range(size):
            guests.append({
                "name": make_name(rng, MEN + WOMEN, rng.choice(SURNAMES), used),
                "family": f"College friends {number}", "side": "Both",
                "age_group": "adult", "wheelchair": False, "keep_apart_from": [],
            })
        number += 1
    guests = guests[:GUEST_COUNT]

    # Keep-apart pairs: the two uncles, then four random pairs.
    def adults(label):
        return [g for g in guests if g["family"] == label and g["age_group"] == "adult"]

    adults("Sharma (Delhi)")[0]["keep_apart_from"].append(adults("Verma (Lucknow)")[0]["name"])
    everyone = [g for g in guests if g["age_group"] == "adult"]
    made = 0
    while made < 4:
        a, b = rng.sample(everyone, 2)
        if a["family"] != b["family"] and not a["keep_apart_from"]:
            a["keep_apart_from"].append(b["name"])
            made += 1

    late = make_family(rng, "Kapoor (Shimla)", "Kapoor", "Bride", 6, 1, "adult", used)
    return guests, late


if __name__ == "__main__":
    folder = Path(__file__).resolve().parent.parent / "sample_data"
    folder.mkdir(exist_ok=True)
    sample, late_family = make_sample()
    (folder / "guests.csv").write_text(write_csv(sample), encoding="utf-8")
    (folder / "late_family.csv").write_text(write_csv(late_family), encoding="utf-8")
    print(f"Wrote {len(sample)} guests and a late family of {len(late_family)}.")
