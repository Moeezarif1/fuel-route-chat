"""The tools a visitor's AI can call. Each one is a serializer, which checks the arguments, and a function.

A model reads only a tool's name, description and input schema, so what it needs to know is written there. The
input schema is built from the serializer, so the limits the model reads are the limits the server enforces.
"""

import json
from collections.abc import Callable
from dataclasses import dataclass

from django.urls import reverse
from rest_framework import serializers

from planner.api.serializers import StationSearchSerializer, TripSerializer
from planner.services.errors import PlannerError
from planner.services.nearby import cheapest_stations_near
from planner.services.plans import create_route_plan


@dataclass(frozen=True)
class Tool:
    name: str
    title: str
    description: str
    serializer: type[serializers.Serializer]
    run: Callable[..., dict]
    annotations: dict

    def definition(self) -> dict:
        return {
            "name": self.name,
            "title": self.title,
            "description": self.description,
            "inputSchema": input_schema(self.serializer),
            "annotations": self.annotations,
        }

    def call(self, arguments, request) -> dict:
        """The tool's result. A wrong argument or a trip that can't be planned comes back as a result marked
        `isError`, which the model reads, so it can correct itself or tell the visitor what to change."""
        if not isinstance(arguments, dict):
            return _result("arguments must be an object.", is_error=True)
        serializer = self.serializer(data=arguments)
        if unknown := sorted(set(arguments) - set(serializer.fields)):
            return _result(f"Unknown arguments: {', '.join(unknown)}.", is_error=True)
        if not serializer.is_valid():
            problems = (f"{field}: {' '.join(messages)}" for field, messages in serializer.errors.items())
            return _result(" ".join(problems), is_error=True)
        try:
            answer = self.run(request, **serializer.validated_data)
        except PlannerError as exc:
            return _result(exc.message, is_error=True)
        return _result(json.dumps(answer, ensure_ascii=False))


def _result(text: str, is_error: bool = False) -> dict:
    return {"content": [{"type": "text", "text": text}], "isError": is_error}


def input_schema(serializer_class: type[serializers.Serializer]) -> dict:
    """The JSON Schema of a serializer's text and number fields."""
    properties, required = {}, []
    for name, field in serializer_class().fields.items():
        if isinstance(field, serializers.CharField):
            schema = {"type": "string", "minLength": 1, "maxLength": field.max_length}
        else:
            kind = "integer" if isinstance(field, serializers.IntegerField) else "number"
            schema = {"type": kind, "minimum": field.min_value, "maximum": field.max_value}
        if field.required:
            required.append(name)
        else:
            schema["default"] = field.default
        properties[name] = {**schema, "description": field.help_text}
    return {"type": "object", "properties": properties, "required": required, "additionalProperties": False}


def _plan_fuel_stops(request, **trip) -> dict:
    """The stored plan without its 3,000 route points, which the page fetches by `plan_id` to draw the map."""
    plan = create_route_plan(trip)
    summary = plan.result["summary"]
    return {
        "plan_id": str(plan.id),
        "map_url": request.build_absolute_uri(reverse("route-plan-map", args=[plan.id])),
        "start": plan.result["start"]["label"],
        "finish": plan.result["finish"]["label"],
        "distance_miles": summary["distance_miles"],
        "driving_hours": summary["duration_hours"],
        "total_fuel_cost_usd": summary["total_fuel_cost"],
        "gallons_bought": summary["gallons_purchased"],
        "starting_fuel_gallons": summary["starting_fuel_gallons"],
        "fuel_stops": [
            {
                "stop": stop["seq"],
                "mile": stop["mile"],
                "station": stop["station"]["name"],
                "town": f"{stop['station']['city']}, {stop['station']['state']}",
                "price_per_gallon": round(stop["price_per_gallon"], 3),
                "gallons": round(stop["gallons"], 1),
                "cost_usd": stop["cost"],
            }
            for stop in plan.result["fuel_stops"]
        ],
    }


def _search_fuel_stations(request, **search) -> dict:
    return cheapest_stations_near(**search)


_TOOLS = (
    Tool(
        name="plan_fuel_stops",
        title="Plan fuel stops",
        description=(
            "Plan where a truck should buy fuel on a drive between two places in the lower 48 United States, and how "
            "many gallons at each stop, for the lowest fuel cost. The truck has a 50 gallon tank and drives 10 miles "
            "per gallon. Returns the total cost, the stops in driving order and a link to the map. Send only the "
            "options the visitor asked for. The stations and prices are made up for this demo."
        ),
        serializer=TripSerializer,
        run=_plan_fuel_stops,
        # It stores the plan and asks a public routing server for the road, so it is neither read only nor closed.
        annotations={
            "readOnlyHint": False,
            "destructiveHint": False,
            "idempotentHint": False,
            "openWorldHint": True,
        },
    ),
    Tool(
        name="search_fuel_stations",
        title="Search fuel stations",
        description=(
            "List the cheapest truck stops around one place in the lower 48 United States, cheapest first. Use it for "
            "prices near a town, and plan_fuel_stops for a trip. An empty list means there is no station in that "
            "radius: try a larger radius_miles. The stations and prices are made up for this demo."
        ),
        serializer=StationSearchSerializer,
        run=_search_fuel_stations,
        annotations={"readOnlyHint": True, "openWorldHint": False},
    ),
)
TOOLS = {tool.name: tool for tool in _TOOLS}
