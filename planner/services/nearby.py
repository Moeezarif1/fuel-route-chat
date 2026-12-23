"""The cheapest fuel stations around one place."""

import numpy as np

from .locations import LocationResolver
from .station_index import get_station_index


def cheapest_stations_near(near: str, radius_miles: float, limit: int) -> dict:
    location = LocationResolver.from_settings().resolve(near)
    stations = get_station_index()
    # A single point is a route of one point, so the search along a route finds the stations around it.
    found = stations.along_route(np.array([location.point]), np.array([0.0]), radius_miles)
    cheapest_first = np.lexsort((found.off_route, stations.price[found.station]))[:limit]
    return {
        "near": location.label,
        "radius_miles": radius_miles,
        "stations_in_radius": len(found),
        "stations": [
            {
                "name": record["name"],
                "town": f"{record['city']}, {record['state']}",
                "price_per_gallon": round(record["price"], 3),
                "miles_away": round(float(found.off_route[i]), 1),
                "lat": round(record["lat"], 5),
                "lng": round(record["lng"], 5),
            }
            for i, record in ((i, stations.records[found.station[i]]) for i in cheapest_first)
        ],
    }
