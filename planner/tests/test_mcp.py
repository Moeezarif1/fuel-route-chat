import json

import pytest
from rest_framework.test import APIClient

from planner import chat
from planner.mcp.protocol import PROTOCOL_VERSIONS
from planner.mcp.tools import TOOLS
from planner.models import RoutePlan

from .conftest import FALLBACK_ROUTE_URL, PRIMARY_ROUTE_URL, osrm_body

pytestmark = pytest.mark.django_db
URL = "/api/mcp"


def send(method, params=None, **headers):
    body = {"jsonrpc": "2.0", "id": 7, "method": method, "params": params or {}}
    return APIClient().post(URL, body, format="json", headers=headers)


def call(tool, **arguments):
    """(text the model reads, whether it is an error)"""
    response = send("tools/call", {"name": tool, "arguments": arguments})
    assert response.status_code == 200
    result = response.json()["result"]
    return result["content"][0]["text"], result["isError"]


@pytest.fixture
def chicago_houston(mocked_http):
    mocked_http.get(PRIMARY_ROUTE_URL, json=osrm_body(fixture="osrm_chicago_houston.json"))
    return mocked_http


# The protocol


@pytest.mark.parametrize(
    ("asked", "answered"),
    [("2025-06-18", "2025-06-18"), ("2025-11-25", "2025-11-25"), ("1999-01-01", PROTOCOL_VERSIONS[0])],
)
def test_initialize_agrees_on_a_version(asked, answered):
    body = send("initialize", {"protocolVersion": asked, "capabilities": {}, "clientInfo": {"name": "t"}}).json()
    assert body["id"] == 7
    assert body["result"]["protocolVersion"] == answered
    assert body["result"]["capabilities"] == {"tools": {}}


def test_a_notification_gets_202_and_no_body():
    response = APIClient().post(URL, {"jsonrpc": "2.0", "method": "notifications/initialized"}, format="json")
    assert response.status_code == 202
    assert response.content == b""


@pytest.mark.parametrize(
    ("body", "code"),
    [
        ("not json", -32700),
        ("[]", -32600),
        ('{"jsonrpc": "2.0", "id": 1}', -32600),
        ('{"jsonrpc": "2.0", "id": 1, "method": "server/discover"}', -32601),
        ('{"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": [1]}', -32602),
        ('{"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "drop_tables"}}', -32602),
    ],
)
def test_protocol_errors(body, code):
    response = APIClient().post(URL, body, content_type="application/json")
    assert response.json()["error"]["code"] == code


@pytest.mark.parametrize("method", ["get", "delete"])
def test_there_is_no_stream_and_no_session(method):
    assert getattr(APIClient(), method)(URL).status_code == 405


def test_another_sites_page_is_refused():
    assert send("tools/list", origin="https://evil.example").status_code == 403
    assert send("tools/list", origin="null").status_code == 403
    assert send("tools/list", origin="http://testserver").status_code == 200


def test_an_unknown_protocol_version_is_refused():
    assert send("tools/list", mcp_protocol_version="2026-07-28").status_code == 400
    assert send("tools/list", mcp_protocol_version="2025-06-18").status_code == 200


# The tools


def test_the_schema_a_model_reads_has_the_limits_the_api_enforces():
    tools = {tool["name"]: tool for tool in send("tools/list").json()["result"]["tools"]}
    assert set(tools) == set(TOOLS) == set(chat.TOOL_LABELS)
    schema = tools["plan_fuel_stops"]["inputSchema"]
    assert schema["required"] == ["start", "finish"]
    assert schema["properties"]["start"]["maxLength"] == 200
    assert schema["properties"]["corridor_miles"] == {
        "type": "number",
        "minimum": 1,
        "maximum": 30,
        "default": 10.0,
        "description": "Consider stations up to this many miles from the route.",
    }
    assert schema["additionalProperties"] is False


def test_plan_fuel_stops_stores_the_plan_and_returns_what_a_model_needs(chicago_houston):
    text, is_error = call("plan_fuel_stops", start="Chicago, IL", finish="Houston, TX", start_fuel_pct=50)
    assert not is_error
    answer = json.loads(text)
    plan = RoutePlan.objects.get()
    assert answer["plan_id"] == str(plan.id)
    assert answer["map_url"] == f"http://testserver/api/v1/route-plans/{plan.id}/map/"
    assert (answer["start"], answer["finish"]) == ("Chicago, IL", "Houston, TX")
    assert answer["starting_fuel_gallons"] == 25
    assert answer["total_fuel_cost_usd"] == float(plan.total_fuel_cost)
    assert answer["total_fuel_cost_usd"] == pytest.approx(sum(s["cost_usd"] for s in answer["fuel_stops"]), abs=0.005)
    assert "geometry" not in text and len(text) < 5000  # the visitor's plan pays for every token
    assert len(chicago_houston.calls) == 1


def test_a_trip_that_cannot_be_planned_is_explained_to_the_model(mocked_http):
    text, is_error = call("plan_fuel_stops", start="Toronto, ON", finish="Houston, TX")
    assert is_error and "outside the covered area" in text
    text, is_error = call("plan_fuel_stops", start="Nowhereville, TX", finish="Houston, TX")
    assert is_error and "Try 'City, ST'" in text
    assert RoutePlan.objects.count() == 0 and len(mocked_http.calls) == 0


def test_routing_down_is_a_tool_error_and_not_a_crash(mocked_http):
    mocked_http.get(PRIMARY_ROUTE_URL, status=500)
    mocked_http.get(FALLBACK_ROUTE_URL, status=503)
    text, is_error = call("plan_fuel_stops", start="Chicago, IL", finish="Houston, TX")
    assert is_error and text


@pytest.mark.parametrize(
    ("arguments", "problem"),
    [
        ({"start": "Chicago, IL"}, "finish: This field is required."),
        ({"start": "Chicago, IL", "finish": " chicago,  il"}, "Finish must be different"),
        ({"start": "Chicago, IL", "finish": "Houston, TX", "start_fuel_pct": 150}, "start_fuel_pct"),
        ({"start": "Chicago, IL", "finish": "Houston, TX", "mpg": 8}, "Unknown arguments: mpg."),
    ],
)
def test_wrong_arguments_come_back_as_text_the_model_can_act_on(mocked_http, arguments, problem):
    text, is_error = call("plan_fuel_stops", **arguments)
    assert is_error and problem in text
    assert len(mocked_http.calls) == 0


def test_search_fuel_stations_lists_the_cheapest_first():
    text, is_error = call("search_fuel_stations", near="Amarillo, TX", radius_miles=60, limit=3)
    assert not is_error
    answer = json.loads(text)
    assert answer["near"] == "Amarillo, TX"
    assert len(answer["stations"]) == 3 <= answer["stations_in_radius"]
    prices = [station["price_per_gallon"] for station in answer["stations"]]
    assert prices == sorted(prices)
    assert all(station["miles_away"] <= 60 for station in answer["stations"])


def test_search_fuel_stations_finds_nothing_where_there_is_nothing():
    text, is_error = call("search_fuel_stations", near="Eureka, CA", radius_miles=1)
    assert not is_error
    assert json.loads(text)["stations"] == []
