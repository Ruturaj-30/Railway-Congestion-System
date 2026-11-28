"""
etl.py
------
The ETL pipeline: Extract -> Transform -> Load.

  EXTRACT   : read the 5 CSV files and check they have the right columns
  TRANSFORM : remove duplicates, fix platform labels, fix timestamps,
              match planned trains with actual events, calculate
              delays, dwell time and time-of-day features
  LOAD      : save everything into PostgreSQL inside ONE transaction

Every problem found is written to the data_quality_logs table.
No record is thrown away without a log entry explaining why.
"""
import hashlib
import os

import pandas as pd
from sqlalchemy import text

from backend.database import engine
from backend.services.cleaning import (
    is_blank,
    minutes_between,
    parse_timestamp,
    standardize_platform,
    time_period,
)

# ---------------------------------------------------------------------------
# The files we expect, and the columns each one MUST have
# ---------------------------------------------------------------------------
REQUIRED_COLUMNS = {
    "train_schedule.csv": ["schedule_id", "train_id", "train_name", "train_type",
                           "service_date", "scheduled_arrival", "scheduled_departure",
                           "scheduled_platform"],
    "train_events.csv": ["event_id", "schedule_id", "train_id", "event_type",
                         "event_timestamp", "platform"],
    "platform_assignments.csv": ["assignment_id", "schedule_id", "assigned_platform",
                                 "assignment_type", "assigned_at"],
    "passenger_counts.csv": ["count_id", "schedule_id", "count_timestamp",
                             "boarding_count", "alighting_count"],
    "disruption_reports.csv": ["disruption_id", "disruption_type", "severity",
                               "start_time", "end_time", "affected_platform"],
}
VALID_TRAIN_TYPES = ["Express", "Passenger", "Suburban", "Freight"]
VALID_SEVERITIES = ["Low", "Medium", "High"]


class DataQualityLog:
    """Collects every data problem found during one ETL run."""

    def __init__(self):
        self.issues = []

    def add(self, source_file, record_id, issue_type, details, action):
        self.issues.append({
            "source_file": source_file,
            "record_id": None if is_blank(record_id) else str(record_id),
            "issue_type": issue_type,
            "issue_details": details,
            "action_taken": action,
        })

    def summary(self):
        """Count of issues per type, e.g. {'DUPLICATE_ROW': 23, ...}"""
        counts = {}
        for issue in self.issues:
            counts[issue["issue_type"]] = counts.get(issue["issue_type"], 0) + 1
        return counts


# ===========================================================================
# 1. EXTRACT
# ===========================================================================
def calculate_file_hash(folder):
    """A 'fingerprint' of all 5 files. Same files = same fingerprint."""
    sha = hashlib.sha256()
    for file_name in sorted(REQUIRED_COLUMNS):
        with open(os.path.join(folder, file_name), "rb") as f:
            sha.update(f.read())
    return sha.hexdigest()


def extract(folder):
    """Read all CSV files as text (we clean the types ourselves later)."""
    tables = {}
    for file_name, columns in REQUIRED_COLUMNS.items():
        path = os.path.join(folder, file_name)
        if not os.path.exists(path):
            raise ValueError(f"Missing file: {file_name}")
        table = pd.read_csv(path, dtype=str, keep_default_na=False)
        table.columns = [c.strip().lower() for c in table.columns]
        missing = [c for c in columns if c not in table.columns]
        if missing:
            raise ValueError(f"{file_name} is missing columns: {', '.join(missing)}")
        if table.empty:
            raise ValueError(f"{file_name} has no rows")
        tables[file_name] = table
    return tables


# ===========================================================================
# 2. TRANSFORM - helper used by every table
# ===========================================================================
def remove_duplicates(table, id_column, file_name, log):
    """Remove exact duplicate rows, then rows that reuse an existing ID."""
    exact = table.duplicated(keep="first")
    for record_id in table.loc[exact, id_column]:
        log.add(file_name, record_id, "DUPLICATE_ROW",
                "Exact copy of an earlier row", "Removed duplicate")
    table = table[~exact]

    same_id = table.duplicated(subset=[id_column], keep="first")
    for record_id in table.loc[same_id, id_column]:
        log.add(file_name, record_id, "DUPLICATE_ID",
                f"{id_column} appears more than once with different values",
                "Kept first occurrence")
    return table[~same_id].copy()


# ===========================================================================
# 2a. TRANSFORM - schedule and trains
# ===========================================================================
def transform_schedule(raw, log):
    file_name = "train_schedule.csv"
    table = remove_duplicates(raw, "schedule_id", file_name, log)
    rows = []
    for _, r in table.iterrows():
        sid = r["schedule_id"].strip()
        train_type = r["train_type"].strip().title()
        if train_type not in VALID_TRAIN_TYPES:
            log.add(file_name, sid, "INVALID_TRAIN_TYPE",
                    f"Unknown train type '{r['train_type']}'", "Row excluded")
            continue
        arrival = parse_timestamp(f"{r['service_date'].strip()} {r['scheduled_arrival'].strip()}")
        departure = parse_timestamp(f"{r['service_date'].strip()} {r['scheduled_departure'].strip()}")
        if arrival is None or departure is None:
            log.add(file_name, sid, "INVALID_TIMESTAMP",
                    "Scheduled date/time could not be read", "Row excluded")
            continue
        if departure < arrival:                       # train departs after midnight
            departure = departure + pd.Timedelta(days=1)
        platform = standardize_platform(r["scheduled_platform"])
        if platform is None:
            log.add(file_name, sid, "INVALID_PLATFORM",
                    f"Platform '{r['scheduled_platform']}' not recognised", "Platform left empty")
        rows.append({
            "schedule_id": sid,
            "train_id": r["train_id"].strip(),
            "train_name": r["train_name"].strip(),
            "train_type": train_type,
            "station_name": r.get("station_name", "").strip() or None,
            "service_date": arrival.date(),
            "scheduled_arrival": arrival,
            "scheduled_departure": departure,
            "platform_id": platform,
        })
    schedule = pd.DataFrame(rows)

    # trains table = one row per train_id (master data)
    trains = (schedule[["train_id", "train_name", "train_type"]]
              .drop_duplicates(subset=["train_id"]).reset_index(drop=True))
    schedule = schedule.drop(columns=["train_name", "train_type"])
    return schedule, trains


# ===========================================================================
# 2b. TRANSFORM - platform assignments
# ===========================================================================
def transform_assignments(raw, schedule, log):
    file_name = "platform_assignments.csv"
    table = remove_duplicates(raw, "assignment_id", file_name, log)
    known = set(schedule["schedule_id"])
    rows = []
    for _, r in table.iterrows():
        aid, sid = r["assignment_id"].strip(), r["schedule_id"].strip()
        if sid not in known:
            log.add(file_name, aid, "UNKNOWN_SCHEDULE",
                    f"schedule_id '{sid}' not in schedule", "Row excluded")
            continue
        platform = standardize_platform(r["assigned_platform"])
        if platform is None:
            log.add(file_name, aid, "INVALID_PLATFORM",
                    f"Platform '{r['assigned_platform']}' not recognised", "Platform left empty")
        assigned_at = parse_timestamp(r["assigned_at"])
        if assigned_at is None:
            log.add(file_name, aid, "INVALID_TIMESTAMP",
                    f"assigned_at '{r['assigned_at']}' could not be read", "Time left empty")
        assignment_type = r["assignment_type"].strip().title()
        if assignment_type not in ["Planned", "Change"]:
            log.add(file_name, aid, "INVALID_VALUE",
                    f"Unknown assignment type '{r['assignment_type']}'", "Row excluded")
            continue
        rows.append({
            "assignment_id": aid, "schedule_id": sid, "platform_id": platform,
            "assignment_type": assignment_type, "assigned_at": assigned_at,
            "reason": r.get("reason", "").strip() or None,
        })
    return pd.DataFrame(rows)


# ===========================================================================
# 2c. TRANSFORM - train events (reconciliation with the schedule)
# ===========================================================================
def transform_events(raw, schedule, assignments, log):
    file_name = "train_events.csv"
    table = remove_duplicates(raw, "event_id", file_name, log)
    schedule_train = dict(zip(schedule["schedule_id"], schedule["train_id"]))

    # Latest platform given to each schedule (used to fill missing platforms)
    latest_platform = {}
    if not assignments.empty:
        ordered = assignments.dropna(subset=["platform_id"]).sort_values("assigned_at", na_position="first")
        latest_platform = dict(zip(ordered["schedule_id"], ordered["platform_id"]))

    rows = []
    for _, r in table.iterrows():
        eid, sid, tid = r["event_id"].strip(), r["schedule_id"].strip(), r["train_id"].strip()
        event_type = r["event_type"].strip().upper()
        if event_type not in ["ARRIVAL", "DEPARTURE"]:
            log.add(file_name, eid, "INVALID_VALUE",
                    f"Unknown event type '{r['event_type']}'", "Row excluded")
            continue
        event_time = parse_timestamp(r["event_timestamp"])
        if event_time is None:
            log.add(file_name, eid, "INVALID_TIMESTAMP",
                    f"Timestamp '{r['event_timestamp']}' could not be read", "Row excluded")
            continue

        # Reconciliation: does this event belong to a known scheduled train?
        match_status = "MATCHED"
        if sid not in schedule_train:
            log.add(file_name, eid, "UNMATCHED_EVENT",
                    f"Train {tid} has no matching schedule", "Kept as UNMATCHED")
            match_status, sid = "UNMATCHED", None
        elif schedule_train[sid] != tid:
            log.add(file_name, eid, "TRAIN_ID_MISMATCH",
                    f"Event says {tid} but schedule {sid} is {schedule_train[sid]}",
                    "Kept as UNMATCHED")
            match_status, sid = "UNMATCHED", None

        platform = standardize_platform(r["platform"])
        if platform is None:
            if sid is not None and sid in latest_platform:
                platform = int(latest_platform[sid])
                log.add(file_name, eid, "MISSING_PLATFORM",
                        f"Platform '{r['platform']}' blank or invalid",
                        f"Filled with assigned platform {platform}")
            else:
                log.add(file_name, eid, "MISSING_PLATFORM",
                        f"Platform '{r['platform']}' blank or invalid", "Platform left empty")
        rows.append({
            "event_id": eid, "schedule_id": sid, "train_id": tid,
            "event_type": event_type, "event_time": event_time, "platform_id": platform,
            "recorded_by": r.get("recorded_by", "").strip() or None,
            "match_status": match_status,
        })
    events = pd.DataFrame(rows)

    # A train should have only ONE arrival and ONE departure
    matched = events[events["match_status"] == "MATCHED"].sort_values("event_time")
    repeat = matched.duplicated(subset=["schedule_id", "event_type"], keep="first")
    for eid in matched.loc[repeat, "event_id"]:
        log.add(file_name, eid, "REPEATED_EVENT",
                "Second event of the same type for this train visit",
                "Kept in table, earliest used for calculations")
    return events


# ===========================================================================
# 2d. TRANSFORM - passenger counts
# ===========================================================================
def transform_passengers(raw, schedule, log):
    file_name = "passenger_counts.csv"
    table = remove_duplicates(raw, "count_id", file_name, log)
    known = set(schedule["schedule_id"])
    rows = []
    for _, r in table.iterrows():
        cid, sid = r["count_id"].strip(), r["schedule_id"].strip()
        if sid not in known:
            log.add(file_name, cid, "UNKNOWN_SCHEDULE",
                    f"schedule_id '{sid}' not in schedule", "Row excluded")
            continue
        counts = {}
        for column in ["boarding_count", "alighting_count"]:
            value = pd.to_numeric(r[column], errors="coerce")
            if pd.isna(value):
                log.add(file_name, cid, "MISSING_VALUE", f"{column} is blank or not a number",
                        "Left empty, excluded from totals")
                value = None
            elif value < 0:
                log.add(file_name, cid, "INVALID_VALUE", f"{column} is negative ({value})",
                        "Left empty, excluded from totals")
                value = None
            else:
                value = int(value)
            counts[column] = value
        rows.append({
            "count_id": cid, "schedule_id": sid,
            "count_time": parse_timestamp(r["count_timestamp"]),
            "boarding_count": counts["boarding_count"],
            "alighting_count": counts["alighting_count"],
            "counting_method": r.get("counting_method", "").strip() or None,
        })
    return pd.DataFrame(rows)


# ===========================================================================
# 2e. TRANSFORM - disruptions
# ===========================================================================
def transform_disruptions(raw, log):
    file_name = "disruption_reports.csv"
    table = remove_duplicates(raw, "disruption_id", file_name, log)
    rows = []
    for _, r in table.iterrows():
        did = r["disruption_id"].strip()
        start = parse_timestamp(r["start_time"])
        if start is None:
            log.add(file_name, did, "INVALID_TIMESTAMP",
                    f"start_time '{r['start_time']}' could not be read", "Row excluded")
            continue
        end = parse_timestamp(r["end_time"])
        if end is None:
            log.add(file_name, did, "MISSING_VALUE", "end_time not recorded",
                    "Left empty, analysis assumes 60 min duration")
        elif end < start:
            log.add(file_name, did, "INVALID_TIMESTAMP", "end_time is before start_time",
                    "end_time left empty")
            end = None
        severity = r["severity"].strip().title()
        if severity not in VALID_SEVERITIES:
            log.add(file_name, did, "INVALID_VALUE", f"Unknown severity '{r['severity']}'",
                    "Set to Medium")
            severity = "Medium"
        affects_all = r["affected_platform"].strip().upper() == "ALL"
        platform = None if affects_all else standardize_platform(r["affected_platform"])
        if not affects_all and platform is None:
            log.add(file_name, did, "INVALID_PLATFORM",
                    f"Platform '{r['affected_platform']}' not recognised",
                    "Treated as whole station")
            affects_all = True
        rows.append({
            "disruption_id": did, "disruption_type": r["disruption_type"].strip(),
            "severity": severity, "start_time": start, "end_time": end,
            "platform_id": platform, "affects_all_platforms": affects_all,
            "description": r.get("description", "").strip() or None,
        })
    return pd.DataFrame(rows)


# ===========================================================================
# 2f. TRANSFORM - train performance (plan vs reality, one row per visit)
# ===========================================================================
def build_performance(schedule, events, assignments, log):
    matched = events[events["match_status"] == "MATCHED"].sort_values("event_time")
    first = matched.drop_duplicates(subset=["schedule_id", "event_type"], keep="first")
    arrivals = first[first["event_type"] == "ARRIVAL"].set_index("schedule_id")
    departures = first[first["event_type"] == "DEPARTURE"].set_index("schedule_id")

    changes = assignments[assignments["assignment_type"] == "Change"] if not assignments.empty else assignments
    changed_platform = {}
    if not changes.empty:
        ordered = changes.dropna(subset=["platform_id"]).sort_values("assigned_at", na_position="first")
        changed_platform = dict(zip(ordered["schedule_id"], ordered["platform_id"]))

    rows = []
    for _, s in schedule.iterrows():
        sid = s["schedule_id"]
        actual_arrival = arrivals["event_time"].get(sid)
        actual_departure = departures["event_time"].get(sid)

        # Which platform did the train really use? Best evidence first.
        actual_platform = None
        for candidate in [arrivals["platform_id"].get(sid), departures["platform_id"].get(sid),
                          changed_platform.get(sid), s["platform_id"]]:
            if candidate is not None and not pd.isna(candidate):
                actual_platform = int(candidate)
                break

        dwell = minutes_between(actual_departure, actual_arrival)
        if dwell is not None and dwell < 0:
            log.add("train_events.csv", sid, "INVALID_DWELL",
                    "Departure recorded before arrival", "Dwell time left empty")
            dwell = None

        if actual_arrival is None and actual_departure is None:
            status = "NO_EVENTS"
        elif actual_arrival is None:
            status = "MISSING_ARRIVAL"
        elif actual_departure is None:
            status = "MISSING_DEPARTURE"
        else:
            status = "COMPLETE"
        if status != "COMPLETE":
            log.add("train_events.csv", sid, status,
                    "Train visit is missing recorded events", "Delay/dwell left empty where unknown")

        reference_time = actual_arrival if actual_arrival is not None else s["scheduled_arrival"]
        scheduled_platform = None if pd.isna(s["platform_id"]) else int(s["platform_id"])
        rows.append({
            "schedule_id": sid,
            "train_id": s["train_id"],
            "service_date": s["service_date"],
            "scheduled_platform_id": scheduled_platform,
            "actual_platform_id": actual_platform,
            "platform_changed": (scheduled_platform is not None and actual_platform is not None
                                 and scheduled_platform != actual_platform),
            "scheduled_arrival": s["scheduled_arrival"],
            "scheduled_departure": s["scheduled_departure"],
            "actual_arrival": actual_arrival,
            "actual_departure": actual_departure,
            "arrival_delay_min": minutes_between(actual_arrival, s["scheduled_arrival"]),
            "departure_delay_min": minutes_between(actual_departure, s["scheduled_departure"]),
            "dwell_time_min": dwell,
            "hour_of_day": reference_time.hour,
            "time_period": time_period(reference_time.hour),
            "day_name": reference_time.strftime("%A"),
            "record_status": status,
        })
    return pd.DataFrame(rows)


# ===========================================================================
# 3. LOAD
# ===========================================================================
# Delete order matters: child tables first (they point to parent tables)
TABLES_TO_CLEAR = ["congestion_analysis", "train_performance", "passenger_counts",
                   "platform_assignments", "train_events", "train_schedules",
                   "disruption_reports", "trains"]

INTEGER_COLUMNS = ["platform_id", "scheduled_platform_id", "actual_platform_id",
                   "boarding_count", "alighting_count", "hour_of_day"]


def to_database_types(table):
    """Make whole-number columns proper integers (pandas uses decimals when blanks exist)."""
    table = table.copy()
    for column in INTEGER_COLUMNS:
        if column in table.columns:
            table[column] = pd.to_numeric(table[column], errors="coerce").astype("Int64")
    return table


def load(connection, cleaned):
    """Replace the old dataset with the new one (parents first, then children)."""
    for table_name in TABLES_TO_CLEAR:
        connection.execute(text(f"DELETE FROM {table_name}"))
    loaded = 0
    for table_name, table in cleaned.items():
        if table.empty:
            continue
        to_database_types(table).to_sql(table_name, connection, if_exists="append",
                                        index=False, method="multi", chunksize=500)
        loaded += len(table)
    return loaded


# ===========================================================================
# MAIN FUNCTION - runs the whole pipeline
# ===========================================================================
def run_etl(folder, force=False):
    """
    Run Extract -> Transform -> Load on the 5 CSV files in `folder`.
    force=True reloads files even if exactly the same files are already loaded.
    Returns a summary dictionary.
    """
    log = DataQualityLog()

    # ---- EXTRACT -------------------------------------------------------
    raw = extract(folder)                    # raises ValueError if files are wrong
    file_hash = calculate_file_hash(folder)
    rows_read = sum(len(t) for t in raw.values())

    # ---- Prevent accidental duplicate ingestion -----------------------
    with engine.begin() as connection:
        current = connection.execute(
            text("SELECT run_id FROM etl_runs WHERE status = 'SUCCESS' AND file_hash = :h"),
            {"h": file_hash}).scalar()
    if current is not None and not force:
        return {"status": "SKIPPED", "run_id": current,
                "message": "These exact files are already loaded. Use force=True to reload."}

    # ---- Record the start of this run ----------------------------------
    with engine.begin() as connection:
        run_id = connection.execute(
            text("INSERT INTO etl_runs (file_hash, rows_read) VALUES (:h, :r) RETURNING run_id"),
            {"h": file_hash, "r": rows_read}).scalar()

    try:
        # ---- TRANSFORM -------------------------------------------------
        schedule, trains = transform_schedule(raw["train_schedule.csv"], log)
        assignments = transform_assignments(raw["platform_assignments.csv"], schedule, log)
        events = transform_events(raw["train_events.csv"], schedule, assignments, log)
        passengers = transform_passengers(raw["passenger_counts.csv"], schedule, log)
        disruptions = transform_disruptions(raw["disruption_reports.csv"], log)
        performance = build_performance(schedule, events, assignments, log)

        cleaned = {   # dictionary order = load order (parents before children)
            "trains": trains,
            "train_schedules": schedule,
            "train_events": events,
            "platform_assignments": assignments,
            "passenger_counts": passengers,
            "disruption_reports": disruptions,
            "train_performance": performance,
        }

        # ---- LOAD (all or nothing) --------------------------------------
        with engine.begin() as connection:
            rows_loaded = load(connection, cleaned)
            if log.issues:
                issues = pd.DataFrame(log.issues)
                issues["run_id"] = run_id
                issues.to_sql("data_quality_logs", connection, if_exists="append",
                              index=False, method="multi", chunksize=500)
            # Older successful runs are now replaced by this one
            connection.execute(
                text("UPDATE etl_runs SET status = 'REPLACED' WHERE status = 'SUCCESS'"))
            connection.execute(
                text("""UPDATE etl_runs SET status = 'SUCCESS', finished_at = NOW(),
                        rows_loaded = :loaded, issues_found = :issues,
                        message = 'ETL completed successfully' WHERE run_id = :id"""),
                {"loaded": rows_loaded, "issues": len(log.issues), "id": run_id})

    except Exception as error:
        with engine.begin() as connection:
            connection.execute(
                text("""UPDATE etl_runs SET status = 'FAILED', finished_at = NOW(),
                        message = :msg WHERE run_id = :id"""),
                {"msg": str(error)[:500], "id": run_id})
        raise

    return {
        "status": "SUCCESS",
        "run_id": run_id,
        "rows_read": rows_read,
        "rows_loaded": rows_loaded,
        "issues_found": len(log.issues),
        "issues_by_type": log.summary(),
        "tables": {name: len(table) for name, table in cleaned.items()},
        "complete_train_visits": int((performance["record_status"] == "COMPLETE").sum()),
    }
