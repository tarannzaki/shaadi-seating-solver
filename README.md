# Shaadi Seating Solver

Seats 400 wedding guests at 42 tables. When a family of six RSVPs late, it finds them seats by moving only 10 people.

![The hall after a late family arrives. The page says "Moved only 10 guests", and lines show who changed table.](docs/late-rsvp.png)

**Live site:** not online yet. The AWS deployment is in progress.

## The problem

At a December wedding in North India, the hall has warm tables and cold ones, and everyone knows which is which. Grandparents need the warm side. A guest in a wheelchair should be near the entrance, which is also where the cold air comes in. Cousins want to sit together, and two uncles must not.

You finally get it right. Then, the night before, a family of six says they are coming after all.

Solving the whole thing again gives a perfect plan that moves 383 of the 400 guests. Nobody wants to redo every place card. This solver starts from the plan you already have and changes as little as it can.

## What it does

- Seats a guest list from a CSV file, or the 400 sample guests.
- Follows five rules and shows how many checks passed for each:
  1. No table is over-full.
  2. Families sit together.
  3. Grandparents are at warm tables.
  4. Wheelchair users are near the entrance.
  5. People who must be kept apart are at different tables.
- Adds a late family and shows who moved, from which table to which.
- Compares that with starting over.
- Keeps two more people apart after the plan is made.
- Finds any guest by name, and downloads the plan as a CSV file.

On the sample wedding:

| | Checks passed | Guests moved |
|---|---|---|
| First plan, 400 guests | 175 of 175 | |
| Late family of 6 added | 178 of 178 | **10** |
| Same 406 guests, starting over | | 383 |

The sample guests are invented. Other guest lists will not always reach 100%. When a rule can't be kept, the page says which one and for whom.

| The first plan | Starting over |
|---|---|
| ![All 400 guests seated, every rule kept](docs/full-plan.png) | ![Starting over moves 383 guests](docs/starting-over.png) |

## How the solver works

It is plain Python with no libraries. The code is in [backend/solver.py](backend/solver.py).

1. **Greedy start.** Seat the hardest families first (wheelchair users, then grandparents, then big families), each at the best table with room.
2. **Local search.** Try up to 40,000 small changes, such as moving one family and pushing another to a new table. Keep a change if it helps. Early on, sometimes keep a slightly worse one, so the search doesn't get stuck. This is called simulated annealing.
3. **Score.** Check all five rules and explain each one that is broken.

Every broken rule costs points, and the search looks for the cheapest plan:

| What went wrong | Points |
|---|---|
| Wheelchair user far from the entrance | 100 |
| Grandparent at a cold table | 60 |
| Family split over an extra table | 40 |
| Split family sitting far apart | 2 per step |
| Seated guest has to move (late RSVP only) | 3 |

Table size and keep-apart have no price. A change that breaks them is thrown away.

The last row is why a late RSVP is calm: moving someone costs points, so the search only does it when it fixes something bigger.

## Architecture

```mermaid
flowchart LR
    B[Browser] -->|opens the page| A[AWS Amplify Hosting<br>HTML, CSS, JavaScript]
    B -->|sends the guest list| U[Lambda Function URL]
    U --> L[AWS Lambda, Python<br>solver]
    L -->|seats, score, who moved| B
```

This is the design being deployed, in the Mumbai region (ap-south-1).

- **AWS Lambda** runs the solver. It only runs when someone asks for a plan.
- **AWS Amplify Hosting** serves the website.
- There is no database. Each request carries the guest list, and the app doesn't save it.

## Run it on your PC

You need Python 3 and nothing else. It was built and tested on Python 3.14.

```
git clone https://github.com/tarannzaki/shaadi-seating-solver.git
cd shaadi-seating-solver
python local_server.py
```

Open http://localhost:8000 and press **Seat the 400 sample guests**. The local server calls the same handler that Lambda will call.

To see it in the terminal instead:

```
python run_local.py
```

To run the 18 tests:

```
python -m unittest discover -s tests
```

## Use your own guest list

Upload a CSV file with these columns. Only `name` and `family` are required. There is a full example in [sample_data/guests.csv](sample_data/guests.csv).

| Column | What to write |
|---|---|
| `name` | Guest's name |
| `family` | Guests with the same family name sit together |
| `side` | `Bride` or `Groom` |
| `age_group` | `child`, `adult` or `grandparent` |
| `wheelchair` | `yes` or `no` |
| `keep_apart_from` | Names to keep away from, separated by `;` |

The hall itself is fixed for now: 42 tables of 10. To change it, edit [backend/venue.py](backend/venue.py).

## What is in each folder

| Path | What it is |
|---|---|
| `backend/` | The solver, the guest list reader, the hall, and the Lambda handler |
| `frontend/` | The website, with no build step |
| `sample_data/` | 400 sample guests and the late family |
| `tests/` | Tests for the solver and the handler |

## AI tools used

I used **Claude Code** (Anthropic) to plan the project, write and test the code, design the page and draft this README. The solver itself doesn't use AI.

Built by Taran (team Absolute) for AWS Winter Hacks by WeMakeDevs, December 2026.
