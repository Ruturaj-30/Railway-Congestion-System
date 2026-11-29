"""
generate_dataset.py
-------------------
Creates the station operations data for DEVL Central (7 days of operations).

The numbers are generated with a fixed random seed, so the same files are
produced every time and the ETL pipeline and analytics can be tested.

The script deliberately adds data-quality problems for the ETL to find and fix:
  * inconsistent platform labels   (P1, PF-1, Platform 1, plat 1 ...)
  * mixed timestamp formats        (2026-11-02 08:15:00, 02/11/2026 08:15 ...)
  * missing values                 (blank platform, blank passenger counts ...)
  * duplicate records              (the same event or count written twice)
  * missing departure events       (train arrived but no departure recorded)
  * unknown train references       (events for trains that are not in the schedule)
  * delays, platform changes and disruptions

Output (5 CSV files) is written to:  data/raw/

Run from the project folder:
    python scripts/generate_dataset.py
"""

import os
import random
from datetime import datetime, timedelta

import pandas as pd

# ---------------------------------------------------------------------------
# 1. SETTINGS - change these to make more or less data
# ---------------------------------------------------------------------------
RANDOM_SEED = 42                 # same seed = same data every time you run it
START_DATE = datetime(2026, 11, 2)
NUMBER_OF_DAYS = 7
TRAINS_PER_DAY = 72              # 72 trains x 7 days = 504 train visits
PLATFORMS = [1, 2, 3, 4, 5, 6]
STATION_NAME = "DEVL Central"

# Where to save the CSV files (data/raw, next to the scripts folder)
PROJECT_FOLDER = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUTPUT_FOLDER = os.path.join(PROJECT_FOLDER, "data", "raw")

random.seed(RANDOM_SEED)

# Each train type has its own usual platforms, stop length and passenger numbers
TRAIN_TYPES = {
    #  type        share  platforms   planned dwell (min)  passengers per visit
    "Express":   {"share": 0.30, "platforms": [1, 2, 3], "dwell": (5, 10), "passengers": (150, 450)},
    "Passenger": {"share": 0.25, "platforms": [2, 3, 4], "dwell": (3, 6),  "passengers": (80, 300)},
    "Suburban":  {"share": 0.35, "platforms": [4, 5, 6], "dwell": (1, 3),  "passengers": (100, 600)},
    "Freight":   {"share": 0.10, "platforms": [6],       "dwell": (10, 20), "passengers": (0, 0)},
}

TRAIN_NAMES = {
    "Express": ["Coastal Express", "Hill Queen Express", "Capital Link", "Sunrise Express",
                "Northern Star", "River Valley Express", "Deccan Arrow", "Golden Plains Express"],
    "Passenger": ["Valley Passenger", "Lakeside Passenger", "Rural Link Passenger",
                  "Market Town Passenger", "Hilltop Passenger"],
    "Suburban": ["City Local", "Harbour Local", "Metro Shuttle", "Ring Local", "Suburb Fast Local"],
    "Freight": ["Container Freight", "Coal Freight", "Cement Freight", "Grain Freight"],
}

DISRUPTION_TYPES = {
    #  type                    possible severities        duration (min)   extra delay (min)
    "Signal failure":        {"severity": ["Medium", "High"], "duration": (20, 60),  "delay": (10, 35)},
    "Track maintenance":     {"severity": ["Low", "Medium"],  "duration": (60, 180), "delay": (3, 12)},
    "Technical fault":       {"severity": ["Medium", "High"], "duration": (15, 45),  "delay": (8, 25)},
    "Overcrowding":          {"severity": ["Low", "Medium"],  "duration": (20, 50),  "delay": (2, 8)},
    "Heavy rain":            {"severity": ["Low", "Medium", "High"], "duration": (45, 120), "delay": (5, 20)},
}
DESCRIPTIONS = {
    "Signal failure":    "Signal failure reported by section controller",
    "Track maintenance": "Planned track maintenance block",
    "Technical fault":   "Train technical fault, rake held at platform",
    "Overcrowding":      "Platform overcrowding, crowd control in place",
    "Heavy rain":        "Heavy rain, speed restrictions on approach",
}

# Timestamp formats used to make the data messy on purpose
TIMESTAMP_FORMATS = [
    "%Y-%m-%d %H:%M:%S",   # 2026-11-02 08:15:00   (most common)
    "%d/%m/%Y %H:%M",      # 02/11/2026 08:15
    "%d-%b-%Y %I:%M %p",   # 02-Nov-2026 08:15 AM
    "%Y-%m-%dT%H:%M",      # 2026-11-02T08:15
]
TIMESTAMP_WEIGHTS = [60, 20, 10, 10]


# ---------------------------------------------------------------------------
# 2. HELPER FUNCTIONS - small tools that make values messy
# ---------------------------------------------------------------------------
def messy_platform(number):
    """Return a platform number written in one of several inconsistent styles."""
    styles = [f"P{number}", f"PF-{number}", f"Platform {number}", f"plat {number}",
              f"PF{number}", f"{number}"]
    weights = [40, 20, 15, 10, 10, 5]
    return random.choices(styles, weights=weights)[0]


def messy_timestamp(moment):
    """Return a datetime written in one of several inconsistent formats."""
    chosen_format = random.choices(TIMESTAMP_FORMATS, weights=TIMESTAMP_WEIGHTS)[0]
    return moment.strftime(chosen_format)


def chance(probability):
    """Return True with the given probability (0.05 means a 5% chance)."""
    return random.random() < probability


def peak_factor(hour):
    """Morning and evening rush hours have more passengers."""
    if 7 <= hour <= 10 or 17 <= hour <= 20:
        return 1.5
    if hour >= 22 or hour <= 5:
        return 0.5
    return 1.0


# ---------------------------------------------------------------------------
# 3. BUILD THE DAILY TIMETABLE (the same trains run every day)
# ---------------------------------------------------------------------------
def build_timetable():
    """Create TRAINS_PER_DAY trains, each with a fixed daily arrival time."""
    # More trains in rush hours: pick arrival minutes with extra weight at peaks
    possible_minutes = list(range(4 * 60, 23 * 60 + 30, 5))      # 04:00 to 23:25
    weights = [peak_factor(m // 60) for m in possible_minutes]
    arrival_minutes = sorted(random.choices(possible_minutes, weights=weights, k=TRAINS_PER_DAY))

    type_names = list(TRAIN_TYPES.keys())
    type_shares = [TRAIN_TYPES[t]["share"] for t in type_names]

    timetable = []
    for index, minute in enumerate(arrival_minutes):
        train_type = random.choices(type_names, weights=type_shares)[0]
        info = TRAIN_TYPES[train_type]
        timetable.append({
            "train_id": f"T{12001 + index * 7}",
            "train_name": random.choice(TRAIN_NAMES[train_type]),
            "train_type": train_type,
            "arrival_minute": minute,
            "planned_dwell": random.randint(*info["dwell"]),
            "platform": random.choice(info["platforms"]),
        })
    return timetable


# ---------------------------------------------------------------------------
# 4. CREATE DISRUPTIONS (generated first, because they cause delays)
# ---------------------------------------------------------------------------
def build_disruptions():
    disruptions = []
    for number in range(1, 15):                       # 14 disruptions in the week
        day = START_DATE + timedelta(days=random.randint(0, NUMBER_OF_DAYS - 1))
        disruption_type = random.choice(list(DISRUPTION_TYPES.keys()))
        info = DISRUPTION_TYPES[disruption_type]
        start = day + timedelta(minutes=random.randrange(5 * 60, 22 * 60, 5))
        end = start + timedelta(minutes=random.randint(*info["duration"]))
        # Heavy rain affects the whole station; others affect one platform
        platform = None if disruption_type == "Heavy rain" else random.choice(PLATFORMS)
        disruptions.append({
            "disruption_id": f"DIS-{number:03d}",
            "disruption_type": disruption_type,
            "severity": random.choice(info["severity"]),
            "start": start,
            "end": end,
            "platform": platform,
            "extra_delay": info["delay"],
        })
    return disruptions


def disruption_delay(platform, arrival_time, disruptions):
    """Extra delay (minutes) for a train that arrives during a disruption."""
    extra = 0
    for d in disruptions:
        same_place = d["platform"] is None or d["platform"] == platform
        during = d["start"] <= arrival_time <= d["end"]
        if same_place and during:
            extra += random.randint(*d["extra_delay"])
    return extra


# ---------------------------------------------------------------------------
# 5. MAIN GENERATION
# ---------------------------------------------------------------------------
def generate():
    timetable = build_timetable()
    disruptions = build_disruptions()

    schedule_rows, event_rows, assignment_rows, passenger_rows = [], [], [], []
    schedule_number = event_number = assignment_number = count_number = 0

    for day_index in range(NUMBER_OF_DAYS):
        service_date = START_DATE + timedelta(days=day_index)

        for train in timetable:
            schedule_number += 1
            schedule_id = f"SCH-{schedule_number:04d}"

            scheduled_arrival = service_date + timedelta(minutes=train["arrival_minute"])
            scheduled_departure = scheduled_arrival + timedelta(minutes=train["planned_dwell"])
            scheduled_platform = train["platform"]

            # ---- train_schedule.csv (the plan) -------------------------------
            schedule_rows.append({
                "schedule_id": schedule_id,
                "train_id": train["train_id"],
                "train_name": train["train_name"],
                "train_type": train["train_type"],
                "station_name": STATION_NAME,
                "service_date": service_date.strftime("%Y-%m-%d"),
                "scheduled_arrival": scheduled_arrival.strftime("%H:%M"),
                "scheduled_departure": scheduled_departure.strftime("%H:%M"),
                "scheduled_platform": messy_platform(scheduled_platform),
            })

            # ---- platform changes (about 8% of visits) -----------------------
            actual_platform = scheduled_platform
            assignment_number += 1
            assignment_rows.append({
                "assignment_id": f"ASG-{assignment_number:04d}",
                "schedule_id": schedule_id,
                "train_id": train["train_id"],
                "assigned_platform": messy_platform(scheduled_platform),
                "assignment_type": "Planned",
                "assigned_at": messy_timestamp(scheduled_arrival - timedelta(hours=random.randint(12, 24))),
                "reason": "Timetable allocation",
            })
            if chance(0.08):
                actual_platform = random.choice([p for p in PLATFORMS if p != scheduled_platform])
                assignment_number += 1
                assignment_rows.append({
                    "assignment_id": f"ASG-{assignment_number:04d}",
                    "schedule_id": schedule_id,
                    "train_id": train["train_id"],
                    "assigned_platform": messy_platform(actual_platform),
                    "assignment_type": "Change",
                    "assigned_at": messy_timestamp(scheduled_arrival - timedelta(minutes=random.randint(5, 40))),
                    "reason": random.choice(["Platform occupied", "Late running", "Maintenance",
                                             "Operational decision"]),
                })

            # ---- actual arrival and departure (with delays) ------------------
            base_delay = random.choices(
                [random.randint(-2, 0), random.randint(1, 5), random.randint(6, 20), random.randint(21, 60)],
                weights=[35, 35, 22, 8])[0]
            arrival_delay = base_delay + disruption_delay(actual_platform, scheduled_arrival, disruptions)
            actual_arrival = scheduled_arrival + timedelta(minutes=arrival_delay)

            # Busy trains wait longer at the platform
            extra_dwell = random.choices([0, random.randint(1, 3), random.randint(4, 12)],
                                         weights=[55, 33, 12])[0]
            dwell = max(1, train["planned_dwell"] + extra_dwell)
            # A train never leaves before its scheduled departure time
            actual_departure = max(scheduled_departure, actual_arrival + timedelta(minutes=dwell))

            # ---- train_events.csv (what actually happened) --------------------
            event_platform = messy_platform(actual_platform)
            if chance(0.03):
                event_platform = ""                   # missing value on purpose

            event_number += 1
            event_rows.append({
                "event_id": f"EVT-{event_number:05d}",
                "schedule_id": schedule_id,
                "train_id": train["train_id"],
                "event_type": "ARRIVAL",
                "event_timestamp": messy_timestamp(actual_arrival),
                "platform": event_platform,
                "recorded_by": random.choice(["Signal log", "Station staff", "Track sensor"]),
            })
            if not chance(0.04):                      # about 4% have no departure recorded
                event_number += 1
                event_rows.append({
                    "event_id": f"EVT-{event_number:05d}",
                    "schedule_id": schedule_id,
                    "train_id": train["train_id"],
                    "event_type": "DEPARTURE",
                    "event_timestamp": messy_timestamp(actual_departure),
                    "platform": messy_platform(actual_platform),
                    "recorded_by": random.choice(["Signal log", "Station staff", "Track sensor"]),
                })

            # ---- passenger_counts.csv (not for freight trains) --------------
            if train["train_type"] != "Freight":
                low, high = TRAIN_TYPES[train["train_type"]]["passengers"]
                total = int(random.randint(low, high) * peak_factor(scheduled_arrival.hour))
                boarding = int(total * random.uniform(0.35, 0.65))
                alighting = total - boarding
                count_number += 1
                passenger_rows.append({
                    "count_id": f"CNT-{count_number:04d}",
                    "schedule_id": schedule_id,
                    "train_id": train["train_id"],
                    "count_timestamp": messy_timestamp(actual_arrival + timedelta(minutes=1)),
                    "boarding_count": "" if chance(0.03) else boarding,      # missing value
                    "alighting_count": "" if chance(0.03) else alighting,    # missing value
                    "counting_method": random.choice(["Ticket gate", "Manual count", "Camera estimate"]),
                })

    # ---- events for trains that are NOT in the schedule (unmatched) ------
    for i in range(6):
        moment = START_DATE + timedelta(days=random.randint(0, NUMBER_OF_DAYS - 1),
                                        minutes=random.randrange(5 * 60, 23 * 60))
        event_number += 1
        event_rows.append({
            "event_id": f"EVT-{event_number:05d}",
            "schedule_id": "",                        # no matching schedule
            "train_id": f"T{99001 + i}",              # train id not in the timetable
            "event_type": random.choice(["ARRIVAL", "DEPARTURE"]),
            "event_timestamp": messy_timestamp(moment),
            "platform": messy_platform(random.choice(PLATFORMS)),
            "recorded_by": "Track sensor",
        })

    # ---- disruption_reports.csv ---------------------------------------
    disruption_rows = []
    for d in disruptions:
        end_text = messy_timestamp(d["end"])
        if chance(0.10):
            end_text = ""                             # end time not recorded
        where = "ALL" if d["platform"] is None else messy_platform(d["platform"])
        disruption_rows.append({
            "disruption_id": d["disruption_id"],
            "disruption_type": d["disruption_type"],
            "severity": d["severity"],
            "start_time": messy_timestamp(d["start"]),
            "end_time": end_text,
            "affected_platform": where,
            "description": DESCRIPTIONS[d["disruption_type"]],
        })

    # ---- convert to DataFrames -----------------------------------------
    schedule = pd.DataFrame(schedule_rows)
    events = pd.DataFrame(event_rows)
    assignments = pd.DataFrame(assignment_rows)
    passengers = pd.DataFrame(passenger_rows)
    disruption_reports = pd.DataFrame(disruption_rows)

    # ---- add duplicate rows on purpose ---------------------------------
    events = pd.concat([events, events.sample(12, random_state=RANDOM_SEED)])
    passengers = pd.concat([passengers, passengers.sample(8, random_state=RANDOM_SEED)])
    schedule = pd.concat([schedule, schedule.sample(3, random_state=RANDOM_SEED)])

    # Shuffle event rows so they are not in perfect time order (like real logs)
    events = events.sample(frac=1, random_state=RANDOM_SEED).reset_index(drop=True)

    return {
        "train_schedule.csv": schedule,
        "train_events.csv": events,
        "platform_assignments.csv": assignments,
        "passenger_counts.csv": passengers,
        "disruption_reports.csv": disruption_reports,
    }


# ---------------------------------------------------------------------------
# 6. SAVE THE FILES
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    os.makedirs(OUTPUT_FOLDER, exist_ok=True)
    print(f"Generating data for {STATION_NAME} ...\n")

    files = generate()
    for file_name, table in files.items():
        path = os.path.join(OUTPUT_FOLDER, file_name)
        table.to_csv(path, index=False)
        print(f"  Saved {file_name:<26} {len(table):>5} rows")

    print(f"\nDone. Files are in: {OUTPUT_FOLDER}")
