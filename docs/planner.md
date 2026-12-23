# The planner and its REST API

How a trip is planned, and the REST API behind the chat. [The README](../README.md) covers the chat.

## The API

```bash
curl -s localhost:8000/api/v1/route-plans/ -H 'Content-Type: application/json' \
  -d '{"start": "Chicago, IL", "finish": "Houston, TX", "include_geometry": false}'
```

`/api/docs/` lists every field and lets you try them.

| Field | Default | Meaning |
|---|---|---|
| `start`, `finish` | required | `"Austin, TX"`, `"Austin Texas"`, `"30.2672,-97.7431"` or a street address |
| `start_fuel_pct` | `100` | How full the tank is at the start |
| `corridor_miles` | `10` | Consider stations up to this far from the route, from 1 to 30 |
| `stop_penalty_usd` | `10` | How much extra fuel money the plan may spend to save a stop. `0` gives the cheapest plan |
| `include_geometry` | `true` | Include the line of the road, about 3,000 points |

The answer holds the total, each stop with its mile, price, gallons and cost, the assumptions, and `map_url`, which opens the site's page on that trip. `GET /api/v1/route-plans/{id}/` returns a stored plan with no routing call.

Every error has one shape: `{"error": {"code", "message", "details"}}`.

| Status | `code` | When |
|---|---|---|
| 400 | `invalid_request` | A field is missing or out of range |
| 400 | `location_not_found` | A place cannot be found |
| 400 | `location_outside_coverage` | A place is outside the lower 48 states, such as Toronto or Anchorage |
| 400 | `same_location` | Start and finish are the same place |
| 422 | `fuel_gap` | No station is within reach on part of the road. `details` says where |
| 422 | `no_route` | There is no road between the two places |
| 429 | `throttled` | Too many requests |
| 502 | `routing_unavailable`, `geocoder_unavailable` | A public map service failed |

## How a trip is planned

1. **Places.** "City, ST" and coordinates are found in a Census list of about 46,000 towns, with no network call. Only a street address goes to Nominatim.
2. **Road.** One call to the public [OSRM](https://project-osrm.org) server, with a second server to fall back on. Roads are cached for a week, so a repeated trip makes no call.
3. **Stations near the road.** The road becomes evenly spaced points, about 3,000 for a long trip. A KD tree finds the nearest point to each station, which gives the station's mile and its distance from the road. Chicago to Houston has 76 stations within 10 miles.
4. **Stops.** See below.

A new trip takes about a second, nearly all of it the routing call. A repeated one takes under 25 ms.

### Choosing the stops

The tank holds 50 gallons and the truck can buy any amount at a stop. A station `d` miles from the road costs a detour of `2d` miles.

* **How much to buy.** For a given set of stops, a greedy rule is optimal. If a cheaper stop or the finish is within range, buy just enough to reach it. Otherwise fill the tank.
* **Where to stop.** Dynamic programming over each station and the fuel on arrival, in whole miles from 0 to 500. It minimises the fuel cost, detours included, plus the penalty for each stop. The chosen stops then go through the greedy rule, so the gallons are exact.
* **Why there is a penalty.** The cheapest plan makes many small stops. From Chicago to Houston it stops 4 times for $163.93, and the default plan stops twice for $172.30.

Property tests check that no plan runs dry or overfills. A brute force test compares the plan with every possible set of stops on small random trips.

## The data

| File | What it is |
|---|---|
| `data/us_places.csv` | Towns and their coordinates, from the [Census Gazetteer](https://www.census.gov/geographies/reference-files/time-series/geo/gazetteer-files.html), which is public domain. `python manage.py build_places` rebuilds it |
| `data/sample_stations.csv` | 8,141 made up truck stops with made up prices, each at the centre of a real town. `python manage.py make_sample_stations` rebuilds the same file |

To use real prices, write a CSV with the same columns and load it with `python manage.py load_stations --path your_file.csv`.

## Running it for real

* A plan may reach a stop with an empty tank, because that is cheapest. A fleet would keep a reserve.
* The public OSRM and Nominatim servers promise no uptime. Set `OSRM_BASE_URLS` and `NOMINATIM_URL` to your own.
* Plans keep the start and finish text. `python manage.py prune_route_plans` deletes those older than 30 days.
* Every setting is an environment variable. `env.example` lists them.
