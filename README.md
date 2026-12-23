# Fuel Route Chat

Ask for a truck trip in plain words and see the cheapest fuel stops on a map.

**Live demo: https://fuel-route-chat-production.up.railway.app**

The chat answers on the visitor's own AI account through [AI Connect](https://github.com/tensorpass/aiconnect), so the site pays nothing per answer and holds no AI key. The server is Django. There is no Node server and no build step.

The truck stops and their prices are sample data, made up for this demo. The towns, the roads and the fuel math are real.

Try asking:

* Chicago to Houston, starting with half a tank
* New York to Los Angeles with as few stops as possible
* Cheapest fuel near Amarillo, TX

## How it works

1. The page adds the chat with one script tag and one `<aiconnect-chat>` element.
2. The visitor's AI finds two tools at `/api/mcp`: `plan_fuel_stops` and `search_fuel_stations`.
3. A tool call runs the same planner as the REST API and returns the cost and the stops.
4. The page draws the trip as soon as the result arrives, and the AI words the answer from the same numbers.

| File | What it does |
|---|---|
| `planner/mcp/protocol.py` | The JSON RPC part of MCP: agree on a version, list the tools, call one |
| `planner/mcp/tools.py` | The two tools |
| `planner/mcp/views.py` | `POST /api/mcp` as a Django REST Framework view |
| `planner/chat.py` | The instructions, suggestions and labels of the chat |
| `planner/templates/planner/trip.html`, `trip.js` | The page, the map and the sign that lists the stops |

The planner itself is described in [docs/planner.md](docs/planner.md).

## Choices worth explaining

**One set of limits.** Each tool's input schema is built from the serializer that validates the call. The limits the AI reads are the limits the server enforces, and they cannot drift apart.

**Errors the AI can use.** A wrong argument or an impossible trip comes back as a tool result marked as an error, with a sentence that says what to change. The AI can correct itself or tell the visitor.

**Small results.** The AI gets about 650 bytes for a trip with two stops, since every token counts against the visitor's plan. The 3,000 points of the road go to the page only.

**No session.** Every request stands alone, so any worker can answer it.

**Why not the official Python MCP SDK.** Its server is an ASGI app. This site runs on gunicorn, its tools answer in about a second and nothing needs a stream, so the few MCP methods it needs fit in one short file. A tool that runs for minutes would be the reason to change.

**Why the page passes the tool calls on itself.** The `mcp` attribute of `<aiconnect-chat>` would be enough for a chat. This page also has a map to redraw, and the element has no event for a tool's result yet ([issue 597](https://github.com/tensorpass/aiconnect/issues/597)). So the page gives the element a `tools` object of about 20 lines that calls `/api/mcp` and then draws.

## Run it

You need Python 3.12 or newer.

```bash
python3 -m venv .venv
source .venv/bin/activate          # on Windows: .venv\Scripts\activate
pip install -r requirements.txt
python manage.py migrate
python manage.py load_stations
python manage.py runserver
```

Open http://127.0.0.1:8000. The map shows an example trip. To use the chat, connect an AI account with the button it shows.

With a site key, a visitor gets a few free answers with nothing to install. Create one at https://plan.tensorpass.app/sites and start the server with it:

```bash
TENSORPASS_SITE_KEY=tpk_... python manage.py runserver
```

The page then carries the key, and `/.well-known/tensorpass-site.txt` states it for the domain.

## Check it

```bash
pip install -r requirements-dev.txt
pytest
ruff check . && ruff format --check .
```

The tests make no network calls. TensorPass's own checker reviews the tools and calls them against a running server:

```bash
git clone https://github.com/tensorpass/aiconnect
node aiconnect/integrations/claude-code/skills/aiconnect-mcp-tools/scripts/mcp-check.mjs --url http://127.0.0.1:8000/api/mcp --calls docs/mcp_calls.json
```

## Put it online

The `Dockerfile` builds the whole site, data included, so any host that runs a container will do. The live demo runs on [Railway](https://railway.com). Set these variables:

| Variable | Value |
|---|---|
| `DJANGO_SECRET_KEY` | A long random string |
| `DJANGO_ALLOWED_HOSTS` | The site's domain. On Railway, `${{RAILWAY_PUBLIC_DOMAIN}}` fills it in |
| `PORT` | The port the host sends visitors to |
| `USE_X_FORWARDED_PROTO` | `true` when the host ends TLS in front of the app, so links start with https |
| `WEB_CONCURRENCY` | `1` on a small host. Each worker takes about 170 MB |
| `API_RATE_LIMIT` | `240/min`, for example. Behind a host's proxy, all visitors share this limit |
| `TENSORPASS_SITE_KEY` | The key for the site's domain. Create it once the site has its address, then deploy again |

## Limits

* The truck stops and prices are made up. [docs/planner.md](docs/planner.md#the-data) says how to load real ones.
* The truck has a range of 500 miles and drives 10 miles per gallon.
* Roads come from the public OSRM server, which promises no uptime.
* The database is part of the container, so a new deploy breaks older map links.

## Credits

Built with help from Claude. Chat by [AI Connect](https://github.com/tensorpass/aiconnect). Roads by [OSRM](https://project-osrm.org). Map by [OpenStreetMap](https://www.openstreetmap.org/copyright) contributors and [Leaflet](https://leafletjs.com). Towns from the US Census Bureau. The typeface is [Overpass](https://overpassfont.org), drawn from the letters of US highway signs.
