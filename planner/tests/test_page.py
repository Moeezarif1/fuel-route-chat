import html
import json
import re

import pytest

from planner import chat
from planner.models import RoutePlan

from .conftest import FALLBACK_ROUTE_URL, PRIMARY_ROUTE_URL, osrm_body

pytestmark = pytest.mark.django_db


def test_home_shows_the_chat_with_its_words(client):
    page = client.get("/").content.decode()
    element = re.search(r"<aiconnect-chat(.*?)>", page, re.S)[1]
    attributes = {name: html.unescape(value) for name, value in re.findall(r'([\w-]+)="(.*?)"', element, re.S)}
    assert attributes["system"] == chat.SYSTEM_PROMPT
    assert json.loads(attributes["suggestions"]) == chat.SUGGESTIONS
    assert json.loads(attributes["tool-labels"]) == chat.TOOL_LABELS


def test_the_example_trip_is_planned_and_not_stored(client, mocked_http):
    mocked_http.get(PRIMARY_ROUTE_URL, json=osrm_body(fixture="osrm_chicago_houston.json"))
    for _ in range(3):
        trip = client.get("/api/v1/example-trip/").json()
    assert trip["finish"]["label"] == "Houston, TX" and trip["fuel_stops"] and trip["route"]["geometry"]
    assert RoutePlan.objects.count() == 0 and len(mocked_http.calls) == 1


def test_the_page_opens_when_the_routing_server_is_down(client, mocked_http):
    mocked_http.get(PRIMARY_ROUTE_URL, status=500)
    mocked_http.get(FALLBACK_ROUTE_URL, status=503)
    assert client.get("/").status_code == 200
    assert client.get("/api/v1/example-trip/").status_code == 502


def test_without_a_site_key_the_page_claims_none(client, settings):
    settings.TENSORPASS_SITE_KEY = ""
    assert "data-site-key" not in client.get("/").content.decode()
    assert client.get("/.well-known/tensorpass-site.txt").status_code == 404


def test_the_site_key_is_on_the_page_and_stated_on_the_domain(client, settings):
    settings.TENSORPASS_SITE_KEY = "tpk_test"
    assert 'data-site-key="tpk_test"' in client.get("/").content.decode()
    proof = client.get("/.well-known/tensorpass-site.txt")
    assert proof["Content-Type"] == "text/plain"
    assert proof.content == b"tensorpass-key=tpk_test\n"
