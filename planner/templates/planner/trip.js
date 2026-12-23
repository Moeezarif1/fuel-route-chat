(function () {
  const MCP = "{% url 'mcp' %}";
  const PLANS = "{% url 'route-plan-create' %}";

  const number = (value, digits = 0) =>
    value.toLocaleString("en-US", { minimumFractionDigits: digits, maximumFractionDigits: digits });
  const money = (value) => "$" + number(value, 2);
  const plural = (count, word) => `${number(count)} ${word}${count === 1 ? "" : "s"}`;
  // Every text goes in as text, never as HTML: names come from the station list and from a geocoder.
  const el = (tag, className, ...children) => {
    const node = document.createElement(tag);
    node.className = className;
    node.append(...children);
    return node;
  };

  // The map

  const map = L.map("map", { zoomControl: false }).fitBounds([[25, -124], [49, -67]]);
  L.control.zoom({ position: "bottomright" }).addTo(map);
  L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
    maxZoom: 18,
    attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors, routes by OSRM',
  }).addTo(map);
  const drawn = L.layerGroup().addTo(map);
  const calm = matchMedia("(prefers-reduced-motion: reduce)").matches;

  const pin = (point, text, { kind = "", order = 0 } = {}) => L.marker(point, {
    title: text, zIndexOffset: -1000 * order, icon: L.divIcon({ className: "", iconSize: null, popupAnchor: [0, -8], html: el("div", `pin ${kind}`, text) }),
  }).addTo(drawn);

  function drawRoad(points) {
    L.polyline(points, { color: "#fff", weight: 9 }).addTo(drawn);
    const road = L.polyline(points, { color: "#1f4fa3", weight: 5 }).addTo(drawn).getElement();
    if (!calm) {
      road.setAttribute("pathLength", 1); // the map zooms while the line is drawn, so its length in pixels changes
      road.animate([{ strokeDasharray: 1, strokeDashoffset: 1 }, { strokeDasharray: 1, strokeDashoffset: 0 }],
                   { duration: 900, easing: "ease-in-out" });
    }
  }

  // The sign: a heading, a row per station with its pin on the map, and a foot

  function showSign({ heading, side, about, rows, foot, notes = [] }) {
    const list = el("ol", "");
    rows.forEach((row, index) => {
      // Stations of one town share a point, so the first row's pin lies on top.
      const marker = pin(row.point, row.pin ?? String(index + 1), { order: index })
        .bindPopup(el("div", "", el("b", "", row.name), el("br", ""), "Made up for this demo"));
      const button = el("button", "", el("span", "number", String(index + 1)), el("span", "",
        el("span", "line town", el("span", "", row.title), el("span", "", row.side)),
        el("span", "line detail", el("span", "", row.detail), el("span", "", row.sideDetail))));
      button.type = "button";
      button.addEventListener("click", () => { map.setView(row.point, 10, { animate: !calm }); marker.openPopup(); });
      list.append(el("li", "", button));
    });
    const parts = [
      el("div", "line headline", el("h2", "", heading), el("span", "", side)), el("p", "", about), list, el("p", "total", foot),
    ];
    if (notes.length) {
      parts.push(el("details", "", el("summary", "", "How this is worked out"),
                    el("ul", "", ...notes.map((note) => el("li", "", note)))));
    }
    document.getElementById("face").replaceChildren(...parts);
    document.getElementById("sign").hidden = false;
  }

  // Fits the map around the points, beside the sign where it lies over the map
  function frame(points) {
    const sign = document.getElementById("sign");
    const covered = getComputedStyle(sign).position === "absolute" ? sign.offsetWidth + 20 : 0;
    map.fitBounds(points, { paddingTopLeft: [covered + 40, 40], paddingBottomRight: [40, 40], maxZoom: 10, animate: !calm });
  }

  function drawTrip(plan, isExample = false) {
    const { summary, start, finish } = plan;
    const road = plan.route.geometry.coordinates.map(([lng, lat]) => [lat, lng]);
    drawn.clearLayers();
    drawRoad(road);
    pin([start.lat, start.lng], "Start", { kind: "end" });
    pin([finish.lat, finish.lng], "Finish", { kind: "end" });
    showSign({
      heading: finish.label,
      side: `${number(summary.distance_miles)} mi`,
      about: `${isExample ? "An example trip " : ""}from ${start.label}, ${plural(Math.round(summary.duration_hours), "hour")} of driving`,
      rows: plan.fuel_stops.map((stop) => ({
        title: `${stop.station.city}, ${stop.station.state}`,
        side: `mile ${number(stop.mile)}`,
        detail: `${number(stop.gallons, 1)} gal at ${money(stop.price_per_gallon)}`,
        sideDetail: money(stop.cost),
        name: stop.station.name,
        point: [stop.station.lat, stop.station.lng],
      })),
      foot: plan.fuel_stops.length
        ? `${money(summary.total_fuel_cost)} for ${number(summary.gallons_purchased, 1)} gallons at ${plural(summary.fuel_stops, "stop")}`
        : "No fuel stop needed",
      notes: plan.assumptions.notes,
    });
    frame(road);
  }

  function drawStations(found) {
    if (!found.stations.length) {
      return;
    }
    drawn.clearLayers();
    showSign({
      heading: found.near,
      side: `${number(found.radius_miles)} mi`,
      about: `Cheapest of ${plural(found.stations_in_radius, "station")} within that distance`,
      rows: found.stations.map((station) => ({
        title: station.town,
        side: money(station.price_per_gallon),
        detail: station.name,
        sideDetail: station.miles_away < 1 ? "in town" : `${number(station.miles_away)} mi away`,
        pin: money(station.price_per_gallon),
        name: station.name,
        point: [station.lat, station.lng],
      })),
      foot: `From ${money(found.stations[0].price_per_gallon)} a gallon`,
    });
    frame(found.stations.map((station) => [station.lat, station.lng]));
  }

  // The chat's tools. The site's MCP server lists and runs them. The page passes the calls on itself, in place of the
  // chat's `mcp` attribute, to draw a result as soon as it arrives: the chat element has no event for one.

  let asked = false; // once the visitor asked for something, the example no longer takes the map
  let lastId = 0;
  async function mcp(method, params, signal) {
    const response = await fetch(MCP, {
      method: "POST",
      headers: { "Content-Type": "application/json", Accept: "application/json, text/event-stream" },
      body: JSON.stringify({ jsonrpc: "2.0", id: ++lastId, method, params }),
      signal,
    });
    const { result, error } = await response.json();
    if (error) {
      throw new Error(error.message);
    }
    return result;
  }

  async function drawResult(tool, result) {
    if (tool === "plan_fuel_stops") {
      const response = await fetch(`${PLANS}${result.plan_id}/`); // the whole plan, with the road's points
      drawTrip(await response.json());
    } else if (tool === "search_fuel_stations") {
      drawStations(result);
    }
  }

  document.querySelector("aiconnect-chat").tools = {
    listTools: async ({ signal } = {}) => (await mcp("tools/list", {}, signal)).tools,
    async callTool(name, args, { signal } = {}) {
      asked = true;
      const { content, isError } = await mcp("tools/call", { name, arguments: args }, signal);
      const text = content[0].text;
      if (isError) {
        throw new Error(text); // the model reads it as "Tool error: ..." and explains it
      }
      drawResult(name, JSON.parse(text)).catch(console.error); // the answer does not wait for the map
      return text;
    },
  };

  // The first trip on the map: the stored plan this page was opened on, or the example

  const stored = document.getElementById("plan-data");
  if (stored) {
    drawTrip(JSON.parse(stored.textContent));
  } else {
    fetch("{% url 'example-trip' %}")
      .then((response) => (response.ok ? response.json() : null))
      .then((plan) => { if (plan && !asked) { drawTrip(plan, true); } })
      .catch(console.error);
  }
})();
