"""
congestion.py
-------------
Rule-based congestion analysis.

Step 1 - Occupancy:  how long each train sat on its platform
                     (actual arrival -> actual departure)
Step 2 - Conflicts:  two trains on the SAME platform at the SAME time
Step 3 - Windows:    split each day into 1-hour windows per platform and
                     give each window points for warning signs
                     (overlaps, many passengers, long dwell, many trains,
                     delays, disruptions)
Step 4 - Flag:       windows with enough points are flagged as
                     "POSSIBLE congestion - for human review"

IMPORTANT: the thresholds below are OUR OWN project settings, chosen to
suit this station's data. They are NOT official railway standards.
They can be changed here, or passed in through the API.
"""
from datetime import timedelta

import pandas as pd
from sqlalchemy import text

from backend.database import engine

# ---------------------------------------------------------------------------
# ADJUSTABLE RULES  (points are added when a rule is triggered)
# ---------------------------------------------------------------------------
DEFAULT_RULES = {
    "window_minutes": 60,             # length of each time window
    "overlap_points": 30,             # any two trains overlapping on one platform
    "high_passengers": 600,           # passengers (boarding + alighting) in a window
    "high_passengers_points": 20,
    "long_dwell_minutes": 12,         # average dwell time in the window
    "long_dwell_points": 15,
    "high_train_count": 3,            # trains using the platform in the window
    "high_train_count_points": 15,
    "high_delay_minutes": 15,         # average arrival delay in the window
    "high_delay_points": 10,
    "disruption_points": 10,          # a disruption was active on this platform
    "flag_score": 40,                 # flag the window if score >= this
    "missing_end_minutes": 60,        # assumed length of a disruption with no end time
}


# ---------------------------------------------------------------------------
# Read the data we need from the database
# ---------------------------------------------------------------------------
def load_analysis_data():
    performance = pd.read_sql(text("""
        SELECT p.schedule_id, p.train_id, p.service_date, p.actual_platform_id AS platform_id,
               p.scheduled_arrival, p.scheduled_departure,
               p.actual_arrival, p.actual_departure,
               p.arrival_delay_min, p.dwell_time_min,
               COALESCE(c.passengers, 0) AS passengers
        FROM train_performance p
        LEFT JOIN (
            SELECT schedule_id,
                   SUM(COALESCE(boarding_count, 0) + COALESCE(alighting_count, 0)) AS passengers
            FROM passenger_counts GROUP BY schedule_id
        ) c ON c.schedule_id = p.schedule_id
    """), engine)
    disruptions = pd.read_sql(text("SELECT * FROM disruption_reports"), engine)
    return performance, disruptions


# ---------------------------------------------------------------------------
# Step 1 - Occupancy intervals
# ---------------------------------------------------------------------------
def add_occupancy(performance):
    """
    occupied_from / occupied_to = when the train was on the platform.
    If one event is missing we estimate it using the PLANNED dwell time,
    and mark the row as estimated.
    """
    table = performance.copy()
    for column in ["scheduled_arrival", "scheduled_departure", "actual_arrival", "actual_departure"]:
        table[column] = pd.to_datetime(table[column])
    planned_dwell = table["scheduled_departure"] - table["scheduled_arrival"]

    table["occupied_from"] = table["actual_arrival"].fillna(table["actual_departure"] - planned_dwell)
    table["occupied_to"] = table["actual_departure"].fillna(table["actual_arrival"] + planned_dwell)
    table["occupancy_estimated"] = table["actual_arrival"].isna() | table["actual_departure"].isna()
    table["occupancy_min"] = (table["occupied_to"] - table["occupied_from"]).dt.total_seconds() / 60
    return table.dropna(subset=["occupied_from", "occupied_to", "platform_id"])


# ---------------------------------------------------------------------------
# Step 2 - Platform conflicts (overlapping occupancy on the same platform)
# ---------------------------------------------------------------------------
def find_conflicts(occupancy):
    """Return one row for every pair of trains that overlap on the same platform."""
    conflicts = []
    for platform, group in occupancy.groupby("platform_id"):
        group = group.sort_values("occupied_from").reset_index(drop=True)
        for i in range(len(group)):
            first = group.loc[i]
            for j in range(i + 1, len(group)):
                second = group.loc[j]
                if second["occupied_from"] >= first["occupied_to"]:
                    break          # sorted by start time, so no later train can overlap
                overlap_end = min(first["occupied_to"], second["occupied_to"])
                conflicts.append({
                    "platform_id": int(platform),
                    "first_schedule_id": first["schedule_id"],
                    "first_train_id": first["train_id"],
                    "second_schedule_id": second["schedule_id"],
                    "second_train_id": second["train_id"],
                    "overlap_start": second["occupied_from"],
                    "overlap_end": overlap_end,
                    "overlap_min": round((overlap_end - second["occupied_from"]).total_seconds() / 60, 1),
                })
    return pd.DataFrame(conflicts)


# ---------------------------------------------------------------------------
# Step 3 + 4 - Score each time window
# ---------------------------------------------------------------------------
def disruption_active(disruptions, platform, start, end, rules):
    for _, d in disruptions.iterrows():
        d_start = pd.to_datetime(d["start_time"])
        d_end = pd.to_datetime(d["end_time"]) if pd.notna(d["end_time"]) \
            else d_start + timedelta(minutes=rules["missing_end_minutes"])
        same_place = bool(d["affects_all_platforms"]) or d["platform_id"] == platform
        if same_place and d_start < end and d_end > start:
            return True
    return False


def score_windows(occupancy, conflicts, disruptions, rules):
    window = timedelta(minutes=rules["window_minutes"])
    first_day = occupancy["occupied_from"].min().floor("D")
    last_day = occupancy["occupied_to"].max().ceil("D")

    results = []
    for platform in sorted(occupancy["platform_id"].unique()):
        trains_here = occupancy[occupancy["platform_id"] == platform]
        conflicts_here = conflicts[conflicts["platform_id"] == platform] if not conflicts.empty else conflicts
        start = first_day
        while start < last_day:
            end = start + window
            in_window = trains_here[(trains_here["occupied_from"] < end) & (trains_here["occupied_to"] > start)]
            if not in_window.empty:
                arriving = in_window[(in_window["occupied_from"] >= start) & (in_window["occupied_from"] < end)]
                overlaps = 0
                if not conflicts_here.empty:
                    overlaps = int(((conflicts_here["overlap_start"] < end) &
                                    (conflicts_here["overlap_end"] > start)).sum())
                passengers = int(arriving["passengers"].sum())
                avg_dwell = in_window["dwell_time_min"].astype(float).mean()
                avg_delay = in_window["arrival_delay_min"].astype(float).mean()
                disrupted = disruption_active(disruptions, platform, start, end, rules)

                score, reasons = 0, []
                if overlaps > 0:
                    score += rules["overlap_points"]
                    reasons.append(f"{overlaps} platform overlap(s)")
                if passengers >= rules["high_passengers"]:
                    score += rules["high_passengers_points"]
                    reasons.append(f"High passenger volume ({passengers})")
                if pd.notna(avg_dwell) and avg_dwell >= rules["long_dwell_minutes"]:
                    score += rules["long_dwell_points"]
                    reasons.append(f"Long average dwell ({avg_dwell:.1f} min)")
                if len(in_window) >= rules["high_train_count"]:
                    score += rules["high_train_count_points"]
                    reasons.append(f"High train traffic ({len(in_window)} trains)")
                if pd.notna(avg_delay) and avg_delay >= rules["high_delay_minutes"]:
                    score += rules["high_delay_points"]
                    reasons.append(f"High average delay ({avg_delay:.1f} min)")
                if disrupted:
                    score += rules["disruption_points"]
                    reasons.append("Disruption active")

                results.append({
                    "platform_id": int(platform),
                    "window_start": start,
                    "window_end": end,
                    "train_count": len(in_window),
                    "passenger_volume": passengers,
                    "overlap_count": overlaps,
                    "avg_dwell_min": None if pd.isna(avg_dwell) else round(avg_dwell, 1),
                    "avg_delay_min": None if pd.isna(avg_delay) else round(avg_delay, 1),
                    "disruption_active": disrupted,
                    "congestion_score": score,
                    "is_flagged": score >= rules["flag_score"],
                    "reasons": "; ".join(reasons) if reasons else None,
                })
            start = end
    return pd.DataFrame(results)


# ---------------------------------------------------------------------------
# MAIN FUNCTION
# ---------------------------------------------------------------------------
def run_congestion_analysis(rule_overrides=None):
    """
    Calculate congestion windows from the data in the database and save them
    to the congestion_analysis table. rule_overrides lets you change any rule,
    e.g. {"flag_score": 50}.
    """
    rules = {**DEFAULT_RULES, **(rule_overrides or {})}
    performance, disruptions = load_analysis_data()
    if performance.empty:
        raise ValueError("No processed train data found. Run the ETL first.")

    occupancy = add_occupancy(performance)
    conflicts = find_conflicts(occupancy)
    windows = score_windows(occupancy, conflicts, disruptions, rules)

    with engine.begin() as connection:
        run_id = connection.execute(
            text("SELECT MAX(run_id) FROM etl_runs WHERE status = 'SUCCESS'")).scalar()
        windows["run_id"] = run_id
        connection.execute(text("DELETE FROM congestion_analysis"))
        windows.to_sql("congestion_analysis", connection, if_exists="append",
                       index=False, method="multi", chunksize=500)

    return {
        "windows_analysed": len(windows),
        "windows_flagged": int(windows["is_flagged"].sum()),
        "platform_conflicts": len(conflicts),
        "rules_used": rules,
    }
