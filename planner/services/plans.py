"""Plan a trip and store the plan. The REST API and the chat's tool both go through here."""

from planner.models import RoutePlan

from .planner import PlanOptions, plan_trip


def create_route_plan(trip: dict) -> RoutePlan:
    """`trip` is the validated data of `TripSerializer`."""
    options = PlanOptions(
        start_fuel_pct=trip["start_fuel_pct"],
        corridor_miles=trip["corridor_miles"],
        stop_penalty_usd=trip["stop_penalty_usd"],
    )
    result = plan_trip(trip["start"], trip["finish"], options)
    return RoutePlan.objects.create(
        start_query=trip["start"],
        finish_query=trip["finish"],
        total_fuel_cost=result["summary"]["total_fuel_cost"],
        distance_miles=result["summary"]["distance_miles"],
        result=result,
    )
