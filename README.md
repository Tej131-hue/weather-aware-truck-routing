# Weather-Aware Truck Routing

A Django + React app that helps a truck driver pick the safest route given the
weather, the load weight and the travel time.

## Features

- Up to three distinct route options
- Weather checked every 10, 25 or 50 miles **at the truck's estimated arrival time**
- Risk per checkpoint from wind, rain, snow and load rules
- Recommendation with a plain-language reason
- Routes, checkpoints, ETAs and summaries on a Leaflet map
- Corridor heatmap (risk, wind, rain, snow) with a 0-48 h slider

## Run locally

Requires Python 3.11+ and Node 20.19+.

```bash
# API on :8000
cd backend
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python manage.py runserver
```

```bash
# UI on :5173 (proxies /api to :8000)
cd frontend
npm install
npm run dev
```

Tests (no network needed): `cd backend && python manage.py test trips`

Production is a single container: `docker build -t truck . && docker run -p 8000:8000 truck`.
`render.yaml` deploys the same image to Render.

## How it works

```
React (Leaflet)  ->  POST /api/plan     geocode -> routes -> checkpoints + ETAs
                                        -> forecasts -> risk -> ranking
                 ->  POST /api/heatmap  corridor grid -> 49 hourly frames
```

| Module (`backend/trips/services`) | Responsibility |
| --- | --- |
| `routing.py` | Route options, truck speed, distinctness |
| `weather.py` | Batched, cached Open-Meteo forecasts |
| `risk.py` | Thresholds, load rules, ranking key |
| `planner.py` | Checkpoints, ETAs, summaries, recommendation |
| `heatmap.py` | Corridor grid and hourly values |

| Need | Service |
| --- | --- |
| Routing | Valhalla (truck profile), OSRM as fallback |
| Geocoding | Nominatim, Photon as fallback |
| Weather | Open-Meteo |
| Map tiles | OpenStreetMap |

The heatmap loads all 49 hours in one request, so the slider only repaints a
small canvas in the browser.

## Risk and ranking decisions

The brief leaves some points open. These are the choices made:

- A value on a shared boundary takes the higher level (0.25 in/hr rain is High).
- No Travel rain and snow are strictly above 1.00 and 3.0 in/hr.
- Load limits are strict (more than 30,000 lb / 40,000 lb).
- A checkpoint's level is the worst of wind, rain and snow.
- Routes are ordered by No Travel miles, then Severe miles, High miles, average
  risk and driving time. No Travel comes first because it outranks Severe.
- Each checkpoint covers the road halfway to its neighbours. Average risk is
  weighted by those miles (Low = 0 ... No Travel = 4).
- Wind is sustained 10 m wind; gusts are shown but not scored.

## Assumptions and limitations

- Driving time is capped at 62 mph. Rest breaks and hours-of-service rules are
  not modelled, so ETAs on long trips are optimistic.
- The truck router is given the load plus a 35,000 lb empty-truck weight.
- When the truck router cannot supply three routes, detour routes or a car
  profile (flagged in the UI) fill the gap. Detour routes can include awkward
  segments, and some trips have fewer than three sensible options.
- Forecasts share a cell of about 0.1 degrees. The heatmap grid is coarser on
  long trips and is interpolated between points.
- Public demo services are rate limited and have no uptime guarantee. A real
  deployment would self-host routing or use a paid truck-routing API.
