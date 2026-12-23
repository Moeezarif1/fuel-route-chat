import csv
import io
import zipfile

import pytest
from django.conf import settings
from django.core.management import call_command

from planner.models import FuelStation
from planner.services.station_index import get_station_index
from planner.services.text import CONTIGUOUS_STATES


def write_zip(path, name, text):
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr(name, text)


def test_build_places_filters_and_orders(tmp_path):
    header = "USPS|GEOID|GEOIDFQ|ANSICODE|NAME|LSAD|FUNCSTAT|ALAND|AWATER|ALAND_SQMI|AWATER_SQMI|INTPTLAT|INTPTLONG\n"
    places = header + (
        "TX|1|x|x|Austin city|25|A|1|0|1|0|30.3|-97.75\n"
        "TX|2|x|x|Pflugerville CDP|57|S|1|0|1|0|30.4|-97.6\n"
        "AK|3|x|x|Anchorage municipality|37|A|1|0|1|0|61.2|-149.9\n"
    )
    cousub_header = "USPS|GEOID|GEOIDFQ|ANSICODE|NAME|FUNCSTAT|ALAND|AWATER|ALAND_SQMI|AWATER_SQMI|INTPTLAT|INTPTLONG\n"
    cousubs = cousub_header + (
        "NH|4|x|x|Hanover town|A|5|0|1|0|43.7|-72.2\n"
        "TX|5|x|x|Pecos CCD|S|9|0|1|0|31.5|-103.7\n"  # statistical area: skipped
        "TX|6|x|x|Austin town|A|9|0|1|0|30.0|-97.0\n"  # same name as a place in the state: skipped
    )
    write_zip(tmp_path / "p.zip", "places.txt", places)
    write_zip(tmp_path / "c.zip", "cousubs.txt", cousubs)
    out = tmp_path / "places.csv"
    call_command(
        "build_places",
        place_zip=str(tmp_path / "p.zip"),
        cousub_zip=str(tmp_path / "c.zip"),
        output=str(out),
        stdout=io.StringIO(),
    )
    rows = list(csv.DictReader(out.open()))
    assert [(r["state"], r["name"], r["kind"]) for r in rows] == [
        ("TX", "Austin city", "place"),
        ("TX", "Pflugerville CDP", "place"),
        ("NH", "Hanover town", "cousub"),
    ]


def test_the_sample_is_the_same_every_time_and_is_the_committed_file(tmp_path):
    out = tmp_path / "stations.csv"
    call_command("make_sample_stations", output=str(out), stdout=io.StringIO())
    assert out.read_text() == settings.FUEL_PLANNER["STATIONS_CSV"].read_text()


def test_the_sample_covers_every_state():
    with open(settings.FUEL_PLANNER["STATIONS_CSV"], newline="") as f:
        stations = list(csv.DictReader(f))
    assert set(CONTIGUOUS_STATES) - {row["state"] for row in stations} <= {"DC"}
    assert all(2 < float(row["price"]) < 5 for row in stations)


@pytest.mark.django_db
def test_load_stations_replaces_rows_and_refreshes_index(tmp_path):
    path = tmp_path / "stations.csv"
    path.write_text("id,name,city,state,price,lat,lng\n1,A,Austin,TX,3.123,30.3,-97.7\n2,B,Dallas,TX,3.2,32.8,-96.8\n")
    call_command("load_stations", path=str(path), stdout=io.StringIO())
    assert FuelStation.objects.count() == 2
    index = get_station_index()
    assert len(index) == 2 and index.price.tolist() == [3.123, 3.2]


@pytest.mark.django_db
def test_prune_route_plans():
    from datetime import timedelta

    from django.utils import timezone

    from planner.models import RoutePlan

    old, new = (
        RoutePlan.objects.create(start_query="a", finish_query="b", total_fuel_cost=1, distance_miles=1, result={})
        for _ in range(2)
    )
    RoutePlan.objects.filter(pk=old.pk).update(created_at=timezone.now() - timedelta(days=31))
    call_command("prune_route_plans", stdout=io.StringIO())
    assert list(RoutePlan.objects.values_list("pk", flat=True)) == [new.pk]
