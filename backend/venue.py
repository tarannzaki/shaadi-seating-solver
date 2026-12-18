"""The wedding hall: where every table is, and what is special about it.

The hall is a grid of 6 rows x 7 tables. The main entrance is at the bottom,
so winter air blows in on the bottom rows.

    row 0   warm   (furthest from the doors)
    row 1   warm
    row 2   warm
    row 3   cool
    row 4   cool
    row 5   near the entrance, cold - but two tables there have a heater
"""

ROWS = 6
COLUMNS = 7
SEATS_PER_TABLE = 10

WARM_ROWS = {0, 1, 2}
ENTRANCE_ROW = 5
HEATER_COLUMNS = {2, 4}  # heaters stand on both sides of the entrance aisle


def build_tables():
    """Return the list of 42 tables. Each table is a simple dictionary."""
    tables = []
    for row in range(ROWS):
        for column in range(COLUMNS):
            near_entrance = row == ENTRANCE_ROW
            heater = near_entrance and column in HEATER_COLUMNS
            tables.append({
                "id": len(tables) + 1,
                "row": row,
                "column": column,
                "seats": SEATS_PER_TABLE,
                "warm": row in WARM_ROWS or heater,
                "near_entrance": near_entrance,
                "heater": heater,
            })
    return tables
