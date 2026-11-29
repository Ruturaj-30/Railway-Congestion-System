# DEVL Rail · Railway Platform and Station Congestion Analysis System

An operations console for the rail operator at **DEVL Central** station. It reconciles train
events with the timetable, calculates dwell and delay intervals, compares platform and
time-of-day patterns, flags possible congestion windows for review, and lets station staff
manage passenger bookings.

## Architecture
```
Operator website (HTML/CSS/JS)  --HTTPS-->  FastAPI backend  --SQLAlchemy-->  Supabase PostgreSQL
  Render static site                         Render web service
                                             ├─ routes/    web endpoints
                                             └─ services/  ETL, congestion, analytics, bookings (Pandas)
```
The website never connects to the database; it only calls the backend API.
Staff sign in with the operator access key (`API_KEY`), which the website sends in the `X-API-Key` header.

## Website pages
| Page | What the operator sees |
|---|---|
| Station Overview | Key numbers, trains per hour, scheduled vs actual arrivals, latest movements, windows needing review |
| Train Movements | Every visit: scheduled vs actual times, delay, dwell, platform changes, match status |
| Punctuality & Delays | On-time %, delay bands, delay by train type and day, most delayed visits |
| Platform Usage | Occupancy, dwell, conflicts (two trains on one platform) per platform |
| Congestion Review | Platform × hour heatmap, scored windows with reasons, adjustable thresholds |
| Disruptions | Incident log and its effect on delays |
| Bookings Management | All passenger bookings: search, new booking, change, cancel, e-ticket, email |
| Data Management | Upload CSVs, run the pipeline, data-quality fixes, run history, CSV reports |

## Data source
Station operations files in `data/raw/` (timetable, train events, platform assignments, passenger
counts, disruption reports) for 2–8 Nov 2026, produced by `scripts/generate_dataset.py`.
Congestion thresholds are project settings in `backend/services/congestion.py`.

## Project structure
```
backend/      main.py, database.py, schemas.py, security.py, routes/, services/
website/      index.html, css/style.css, js/ (config, api, ui, app, pages/)
data/raw/     the 5 station CSV files
database/     schema.sql (all tables), bookings.sql
scripts/      generate_dataset.py, run_etl.py, seed_bookings.py
render.yaml   Render blueprint (backend + website)
```

## API endpoints
| Method | Path | Purpose |
|---|---|---|
| GET | `/health` | API and database status |
| GET | `/analytics` `/trains` `/delays` `/platforms` `/congestion` `/disruptions` | Analytics with filters |
| GET | `/quality`, `/reports/{trains,congestion,quality}` | Data quality and CSV reports |
| POST | `/upload`, `/process` | Upload CSVs, run ETL + congestion (operator key) |
| GET/POST | `/bookings`, `/bookings/trains` | List/search bookings, bookable trains, create booking (operator key) |
| GET/PUT | `/bookings/{ref}` | View or change a booking (operator key) |
| POST | `/bookings/{ref}/cancel`, `/bookings/{ref}/email` | Cancel, email e-ticket (operator key) |
| GET | `/bookings/{ref}/ticket` | Printable e-ticket (operator key) |

Interactive documentation: `/docs` on the backend.

## Run locally (Windows PowerShell, venv active)
Terminal 1 (backend):
```
python -m uvicorn backend.main:app --reload
```
Terminal 2 (website):
```
python -m http.server 5500 --directory website
```
Open http://127.0.0.1:5500 and sign in with the `API_KEY` from your `.env`.

`.env` (never commit it): `DATABASE_URL=...`, `API_KEY=...`, optional `SMTP_HOST`, `SMTP_PORT`,
`SMTP_USER`, `SMTP_PASSWORD` for emailing tickets.

## Deploy (Render)
`render.yaml` creates `devl-rail-backend` (Python) and `devl-rail-website` (static).
Set `DATABASE_URL`, `API_KEY` and `ALLOWED_ORIGINS` (the website address) on the backend.
If the backend address differs from `https://devl-rail-backend.onrender.com`, change `ONLINE_API` in `website/js/config.js`.
