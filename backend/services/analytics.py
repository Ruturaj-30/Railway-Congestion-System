"""
analytics.py
------------
Business logic for the dashboard: reads processed data from the database
and calculates the numbers and chart data that the API returns.
The routes (in backend/routes/) only call these functions.
"""
import math
from datetime import date

import pandas as pd
from sqlalchemy import text

from backend.database import engine
from backend.services.congestion import add_occupancy, find_conflicts


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def to_records(table):
    """Turn a DataFrame into a list of dictionaries that can be sent as JSON."""
    records = []
    for row in table.to_dict(orient="records"):
        clean = {}
        for key, value in row.items():
            if value is None or (isinstance(value, float) and math.isnan(value)) or value is pd.NaT:
                clean[key] = None
            elif isinstance(value, (pd.Timestamp, date)):
                clean[key] = value.isoformat()
            elif hasattr(value, "item"):          # numpy numbers -> normal Python numbers
                clean[key] = value.item()
            else:
                clean[key] = value
        records.append(clean)
    return records


def number(value, digits=1):
    """Round a number for display; return None for blanks."""
    if value is None or pd.isna(value):
        return None
    return round(float(value), digits)


# ---------------------------------------------------------------------------
# Load train visits with optional filters (used by almost every endpoint)
# ---------------------------------------------------------------------------
def load_trains(start_date=None, end_date=None, platform_id=None,
                train_type=None, time_period=None, train_id=None):
    sql = """
        SELECT p.*, t.train_name, t.train_type,
               c.boarding, c.alighting,
               COALESCE(c.boarding, 0) + COALESCE(c.alighting, 0) AS passengers
        FROM train_performance p
        JOIN trains t ON t.train_id = p.train_id
        LEFT JOIN (
            SELECT schedule_id, SUM(boarding_count) AS boarding, SUM(alighting_count) AS alighting
            FROM passenger_counts GROUP BY schedule_id
        ) c ON c.schedule_id = p.schedule_id
        WHERE 1 = 1
    """
    params = {}
    if start_date:
        sql += " AND p.service_date >= :start_date"
        params["start_date"] = start_date
    if end_date:
        sql += " AND p.service_date <= :end_date"
        params["end_date"] = end_date
    if platform_id:
        sql += " AND p.actual_platform_id = :platform_id"
        params["platform_id"] = platform_id
    if train_type:
        sql += " AND t.train_type = :train_type"
        params["train_type"] = train_type
    if time_period:
        sql += " AND p.time_period = :time_period"
        params["time_period"] = time_period
    if train_id:
        sql += " AND p.train_id = :train_id"
        params["train_id"] = train_id
    sql += " ORDER BY p.scheduled_arrival"

    table = pd.read_sql(text(sql), engine, params=params)
    for column in ["arrival_delay_min", "departure_delay_min", "dwell_time_min"]:
        table[column] = pd.to_numeric(table[column], errors="coerce")
    return table


# ---------------------------------------------------------------------------
# GET /analytics  -> KPI cards and overview charts
# ---------------------------------------------------------------------------
def overview(filters):
    trains = load_trains(**filters)
    if trains.empty:
        return {"kpis": {}, "hourly_traffic": [], "scheduled_vs_actual": [], "by_time_period": []}

    flagged = congestion_windows(filters, flagged_only=True)

    kpis = {
        "total_train_visits": len(trains),
        "unique_trains": int(trains["train_id"].nunique()),
        "avg_arrival_delay_min": number(trains["arrival_delay_min"].mean()),
        "avg_departure_delay_min": number(trains["departure_delay_min"].mean()),
        "avg_dwell_time_min": number(trains["dwell_time_min"].mean()),
        "total_passengers": int(trains["passengers"].sum()),
        "on_time_percent": number((trains["arrival_delay_min"] <= 5).mean() * 100),
        "congestion_alerts": len(flagged["windows"]),
        "platform_changes": int(trains["platform_changed"].sum()),
    }

    hourly = (trains.groupby("hour_of_day")
              .agg(train_count=("schedule_id", "count"), passengers=("passengers", "sum"),
                   avg_delay=("arrival_delay_min", "mean"))
              .reset_index())
    hourly["avg_delay"] = hourly["avg_delay"].round(1)

    # Scheduled vs actual arrivals per hour
    trains["scheduled_hour"] = pd.to_datetime(trains["scheduled_arrival"]).dt.hour
    trains["actual_hour"] = pd.to_datetime(trains["actual_arrival"]).dt.hour
    scheduled = trains.groupby("scheduled_hour").size().rename("scheduled_arrivals")
    actual = trains.dropna(subset=["actual_hour"]).groupby("actual_hour").size().rename("actual_arrivals")
    compare = pd.concat([scheduled, actual], axis=1).fillna(0).astype(int).reset_index()
    compare = compare.rename(columns={"index": "hour"})
    compare.columns = ["hour", "scheduled_arrivals", "actual_arrivals"]

    periods = (trains.groupby("time_period")
               .agg(train_count=("schedule_id", "count"), passengers=("passengers", "sum"),
                    avg_delay=("arrival_delay_min", "mean"), avg_dwell=("dwell_time_min", "mean"))
               .round(1).reset_index())

    return {
        "kpis": kpis,
        "hourly_traffic": to_records(hourly),
        "scheduled_vs_actual": to_records(compare.sort_values("hour")),
        "by_time_period": to_records(periods),
    }


# ---------------------------------------------------------------------------
# GET /delays
# ---------------------------------------------------------------------------
def delay_analysis(filters):
    trains = load_trains(**filters)
    if trains.empty:
        return {"summary": {}, "distribution": [], "by_train_type": [], "by_day": [], "most_delayed": []}

    bins = [-1000, 0, 5, 15, 30, 1000]
    labels = ["Early/On time (<=0)", "1-5 min", "6-15 min", "16-30 min", "Over 30 min"]
    delays = trains["arrival_delay_min"].dropna()
    distribution = (pd.cut(delays, bins=bins, labels=labels).value_counts()
                    .reindex(labels).fillna(0).astype(int).reset_index())
    distribution.columns = ["delay_band", "train_count"]

    by_type = (trains.groupby("train_type")
               .agg(train_count=("schedule_id", "count"),
                    avg_arrival_delay=("arrival_delay_min", "mean"),
                    avg_departure_delay=("departure_delay_min", "mean"),
                    avg_dwell=("dwell_time_min", "mean"))
               .round(1).reset_index())

    by_day = (trains.groupby("service_date")
              .agg(train_count=("schedule_id", "count"),
                   avg_arrival_delay=("arrival_delay_min", "mean"),
                   avg_departure_delay=("departure_delay_min", "mean"))
              .round(1).reset_index())

    worst = trains.sort_values("arrival_delay_min", ascending=False).head(10)[
        ["schedule_id", "train_id", "train_name", "train_type", "service_date",
         "actual_platform_id", "arrival_delay_min", "departure_delay_min"]]

    return {
        "summary": {
            "avg_arrival_delay_min": number(delays.mean()),
            "median_arrival_delay_min": number(delays.median()),
            "max_arrival_delay_min": number(delays.max()),
            "avg_departure_delay_min": number(trains["departure_delay_min"].mean()),
            "on_time_percent": number((delays <= 5).mean() * 100),
            "trains_with_delay_data": int(delays.count()),
        },
        "distribution": to_records(distribution),
        "by_train_type": to_records(by_type),
        "by_day": to_records(by_day),
        "most_delayed": to_records(worst),
    }


# ---------------------------------------------------------------------------
# GET /platforms
# ---------------------------------------------------------------------------
def platform_analysis(filters):
    trains = load_trains(**filters)
    if trains.empty:
        return {"platforms": [], "conflicts": [], "timeline": []}

    trains["platform_id"] = trains["actual_platform_id"]
    occupancy = add_occupancy(trains)
    conflicts = find_conflicts(occupancy)
    days = max(trains["service_date"].nunique(), 1)
    minutes_available = days * 24 * 60            # minutes in the selected period

    summary = (occupancy.groupby("platform_id")
               .agg(train_count=("schedule_id", "count"),
                    occupied_minutes=("occupancy_min", "sum"),
                    avg_dwell=("dwell_time_min", "mean"),
                    avg_delay=("arrival_delay_min", "mean"),
                    passengers=("passengers", "sum"),
                    platform_changes=("platform_changed", "sum"))
               .reset_index())
    summary["utilization_percent"] = (summary["occupied_minutes"] / minutes_available * 100).round(1)
    summary["occupied_minutes"] = summary["occupied_minutes"].round(0)
    summary[["avg_dwell", "avg_delay"]] = summary[["avg_dwell", "avg_delay"]].round(1)
    if not conflicts.empty:
        counts = conflicts.groupby("platform_id").size().rename("conflicts")
        summary = summary.merge(counts, on="platform_id", how="left")
    else:
        summary["conflicts"] = 0
    summary["conflicts"] = summary["conflicts"].fillna(0).astype(int)

    timeline = occupancy[["schedule_id", "train_id", "train_name", "train_type", "platform_id",
                          "occupied_from", "occupied_to", "occupancy_estimated"]]
    return {
        "platforms": to_records(summary),
        "conflicts": to_records(conflicts),
        "timeline": to_records(timeline),
    }


# ---------------------------------------------------------------------------
# GET /congestion
# ---------------------------------------------------------------------------
def congestion_windows(filters, flagged_only=False):
    sql = "SELECT * FROM congestion_analysis WHERE 1 = 1"
    params = {}
    if filters.get("start_date"):
        sql += " AND window_start >= :start_date"
        params["start_date"] = filters["start_date"]
    if filters.get("end_date"):
        sql += " AND window_start < (CAST(:end_date AS DATE) + INTERVAL '1 day')"
        params["end_date"] = filters["end_date"]
    if filters.get("platform_id"):
        sql += " AND platform_id = :platform_id"
        params["platform_id"] = filters["platform_id"]
    if flagged_only:
        sql += " AND is_flagged = TRUE"
    sql += " ORDER BY window_start, platform_id"
    windows = pd.read_sql(text(sql), engine, params=params)

    heatmap = []
    if not windows.empty:
        windows["hour"] = pd.to_datetime(windows["window_start"]).dt.hour
        heat = (windows.groupby(["platform_id", "hour"])["congestion_score"]
                .mean().round(1).reset_index())
        heatmap = to_records(heat)
    return {"windows": to_records(windows.drop(columns=["hour"], errors="ignore")),
            "heatmap": heatmap}


# ---------------------------------------------------------------------------
# GET /disruptions
# ---------------------------------------------------------------------------
def disruption_analysis(filters):
    disruptions = pd.read_sql(text("SELECT * FROM disruption_reports ORDER BY start_time"), engine)
    disruptions["platform_id"] = disruptions["platform_id"].astype("Int64")
    trains = load_trains(**filters)
    if disruptions.empty or trains.empty:
        return {"disruptions": to_records(disruptions), "impact": {}, "by_type": []}

    trains["arrival_time"] = pd.to_datetime(trains["actual_arrival"]).fillna(
        pd.to_datetime(trains["scheduled_arrival"]))
    trains["during_disruption"] = False
    affected_counts, affected_delays = [], []
    for _, d in disruptions.iterrows():
        start = pd.to_datetime(d["start_time"])
        end = pd.to_datetime(d["end_time"]) if pd.notna(d["end_time"]) else start + pd.Timedelta(minutes=60)
        same_place = trains["actual_platform_id"] == d["platform_id"]
        if d["affects_all_platforms"]:
            same_place = pd.Series(True, index=trains.index)
        hit = same_place & (trains["arrival_time"] >= start) & (trains["arrival_time"] <= end)
        trains.loc[hit, "during_disruption"] = True
        affected_counts.append(int(hit.sum()))
        affected_delays.append(number(trains.loc[hit, "arrival_delay_min"].mean()))
    disruptions["trains_affected"] = affected_counts
    disruptions["avg_delay_of_affected"] = affected_delays

    during = trains[trains["during_disruption"]]["arrival_delay_min"]
    normal = trains[~trains["during_disruption"]]["arrival_delay_min"]
    by_type = (disruptions.groupby("disruption_type")
               .agg(count=("disruption_id", "count"), trains_affected=("trains_affected", "sum"))
               .reset_index())
    return {
        "disruptions": to_records(disruptions),
        "impact": {
            "trains_during_disruptions": int(len(during)),
            "avg_delay_during_disruption": number(during.mean()),
            "avg_delay_normal": number(normal.mean()),
        },
        "by_type": to_records(by_type),
    }


# ---------------------------------------------------------------------------
# GET /quality
# ---------------------------------------------------------------------------
def data_quality_report():
    runs = pd.read_sql(text("SELECT * FROM etl_runs ORDER BY run_id DESC LIMIT 20"), engine)
    latest = pd.read_sql(text("SELECT MAX(run_id) FROM etl_runs WHERE status = 'SUCCESS'"), engine).iloc[0, 0]
    if latest is None or pd.isna(latest):
        return {"runs": to_records(runs), "summary": [], "issues": []}
    issues = pd.read_sql(text("SELECT * FROM data_quality_logs WHERE run_id = :r ORDER BY log_id"),
                         engine, params={"r": int(latest)})
    summary = (issues.groupby(["source_file", "issue_type", "action_taken"]).size()
               .rename("count").reset_index())
    return {"latest_run_id": int(latest), "runs": to_records(runs),
            "summary": to_records(summary), "issues": to_records(issues)}
