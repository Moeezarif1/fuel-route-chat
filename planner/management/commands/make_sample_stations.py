"""Write data/sample_stations.csv: made-up truck stops with made-up prices, in real towns.

    python manage.py make_sample_stations

The same seed gives the same file. The file is committed, so this only runs to change the sample.
"""

import csv
import random
from collections import defaultdict
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand

from planner.services.text import census_display_name

FIELDS = ["id", "name", "city", "state", "price", "lat", "lng"]
CHAINS = ["Quillon", "Marrowby", "Corriden", "Wexmoor", "Brindlecove", "Ostermill"]  # none of them exists
# The map is cut into squares of half a degree, about 30 miles wide, with this many stations in each at most, so
# every region has some.
STATIONS_PER_SQUARE = 3

# USD per gallon. Prices differ by region, as real ones do, so there is something to gain from a good plan.
AVERAGE_PRICE = 3.20
SPREAD = 0.12
REGIONS = {
    "CA": 0.90,
    **dict.fromkeys(["WA", "OR", "NV"], 0.45),
    **dict.fromkeys(["AZ", "ID", "UT"], 0.20),
    **dict.fromkeys(["CT", "DC", "DE", "MA", "MD", "ME", "NH", "NJ", "NY", "PA", "RI", "VT"], 0.30),
    **dict.fromkeys(["AR", "LA", "MS", "OK", "TX"], -0.20),
}


def sample_stations(places: list[dict], seed: int) -> list[dict]:
    rng = random.Random(seed)
    squares = defaultdict(list)
    for place in places:
        if place["kind"] == "place":
            squares[int(float(place["lat"]) * 2), int(float(place["lng"]) * 2)].append(place)
    stations = []
    for square in sorted(squares):
        for place in rng.sample(squares[square], min(STATIONS_PER_SQUARE, len(squares[square]))):
            number = len(stations) + 1
            stations.append(
                {
                    "id": number,
                    "name": f"{rng.choice(CHAINS)} Truck Stop {number}",
                    "city": census_display_name(place["name"]),
                    "state": place["state"],
                    "price": f"{AVERAGE_PRICE + REGIONS.get(place['state'], 0) + rng.gauss(0, SPREAD):.3f}",
                    "lat": place["lat"],
                    "lng": place["lng"],
                }
            )
    return stations


class Command(BaseCommand):
    help = "Write a sample of made-up truck stops and prices, in real towns."

    def add_arguments(self, parser):
        parser.add_argument("--seed", type=int, default=2026)
        parser.add_argument("--output", default=str(settings.FUEL_PLANNER["STATIONS_CSV"]))

    def handle(self, *args, **opts):
        with open(settings.FUEL_PLANNER["PLACES_CSV"], newline="", encoding="utf-8") as f:
            stations = sample_stations(list(csv.DictReader(f)), opts["seed"])
        with open(Path(opts["output"]), "w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, FIELDS)
            writer.writeheader()
            writer.writerows(stations)
        self.stdout.write(self.style.SUCCESS(f"Wrote {len(stations)} sample stations to {opts['output']}"))
