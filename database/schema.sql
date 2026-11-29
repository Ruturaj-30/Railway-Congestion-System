-- =====================================================================
-- Railway Platform and Station Congestion Analysis System
-- Database schema for PostgreSQL (Supabase)
--
-- Safe to run more than once: "IF NOT EXISTS" skips tables that
-- already exist, so your data is never deleted by re-running this file.
-- =====================================================================


-- ---------------------------------------------------------------------
-- GROUP 1: MASTER DATA
-- ---------------------------------------------------------------------

-- Platforms at the station (Platform 1 to 6)
CREATE TABLE IF NOT EXISTS platforms (
    platform_id    INTEGER PRIMARY KEY,
    platform_name  VARCHAR(20) NOT NULL UNIQUE          -- e.g. 'Platform 1'
);

INSERT INTO platforms (platform_id, platform_name) VALUES
    (1, 'Platform 1'), (2, 'Platform 2'), (3, 'Platform 3'),
    (4, 'Platform 4'), (5, 'Platform 5'), (6, 'Platform 6')
ON CONFLICT (platform_id) DO NOTHING;

-- Each train service (the same train runs every day)
CREATE TABLE IF NOT EXISTS trains (
    train_id    VARCHAR(20) PRIMARY KEY,                -- e.g. 'T12001'
    train_name  VARCHAR(100) NOT NULL,
    train_type  VARCHAR(20)  NOT NULL
        CHECK (train_type IN ('Express', 'Passenger', 'Suburban', 'Freight'))
);


-- ---------------------------------------------------------------------
-- GROUP 3 (part 1): ETL RUN TRACKING
-- Created early because other tables point to it.
-- ---------------------------------------------------------------------

-- One row every time the ETL pipeline processes data
CREATE TABLE IF NOT EXISTS etl_runs (
    run_id         SERIAL PRIMARY KEY,
    started_at     TIMESTAMP NOT NULL DEFAULT NOW(),
    finished_at    TIMESTAMP,
    status         VARCHAR(10) NOT NULL DEFAULT 'RUNNING'
        CHECK (status IN ('RUNNING', 'SUCCESS', 'FAILED', 'REPLACED')),
    file_hash      VARCHAR(64) NOT NULL,                -- "fingerprint" of the uploaded files
    rows_read      INTEGER DEFAULT 0,
    rows_loaded    INTEGER DEFAULT 0,
    issues_found   INTEGER DEFAULT 0,
    message        TEXT
);

-- The same set of files can only be loaded successfully ONCE
-- (prevents accidental duplicate ingestion; failed runs can be retried)
CREATE UNIQUE INDEX IF NOT EXISTS uq_etl_runs_success_hash
    ON etl_runs (file_hash) WHERE status = 'SUCCESS';


-- ---------------------------------------------------------------------
-- GROUP 2: DAILY OPERATIONS (cleaned versions of the CSV files)
-- ---------------------------------------------------------------------

-- The plan: when each train should arrive/depart and on which platform
CREATE TABLE IF NOT EXISTS train_schedules (
    schedule_id          VARCHAR(20) PRIMARY KEY,       -- e.g. 'SCH-0001'
    train_id             VARCHAR(20) NOT NULL REFERENCES trains (train_id),
    station_name         VARCHAR(100),
    service_date         DATE        NOT NULL,
    scheduled_arrival    TIMESTAMP   NOT NULL,
    scheduled_departure  TIMESTAMP   NOT NULL,
    platform_id          INTEGER REFERENCES platforms (platform_id),
    CHECK (scheduled_departure >= scheduled_arrival)
);

-- What actually happened: arrival and departure events
-- schedule_id is allowed to be empty for events that match no schedule
-- (they are kept and marked UNMATCHED, never silently discarded)
CREATE TABLE IF NOT EXISTS train_events (
    event_id       VARCHAR(20) PRIMARY KEY,             -- e.g. 'EVT-00001'
    schedule_id    VARCHAR(20) REFERENCES train_schedules (schedule_id),
    train_id       VARCHAR(20) NOT NULL,
    event_type     VARCHAR(10) NOT NULL
        CHECK (event_type IN ('ARRIVAL', 'DEPARTURE')),
    event_time     TIMESTAMP NOT NULL,
    platform_id    INTEGER REFERENCES platforms (platform_id),
    recorded_by    VARCHAR(50),
    match_status   VARCHAR(10) NOT NULL DEFAULT 'MATCHED'
        CHECK (match_status IN ('MATCHED', 'UNMATCHED'))
);

-- Planned platform and any last-minute platform changes
CREATE TABLE IF NOT EXISTS platform_assignments (
    assignment_id    VARCHAR(20) PRIMARY KEY,           -- e.g. 'ASG-0001'
    schedule_id      VARCHAR(20) NOT NULL REFERENCES train_schedules (schedule_id),
    platform_id      INTEGER REFERENCES platforms (platform_id),
    assignment_type  VARCHAR(10) NOT NULL
        CHECK (assignment_type IN ('Planned', 'Change')),
    assigned_at      TIMESTAMP,
    reason           VARCHAR(100)
);

-- Passengers boarding and alighting for each train visit
CREATE TABLE IF NOT EXISTS passenger_counts (
    count_id         VARCHAR(20) PRIMARY KEY,           -- e.g. 'CNT-0001'
    schedule_id      VARCHAR(20) NOT NULL REFERENCES train_schedules (schedule_id),
    count_time       TIMESTAMP,
    boarding_count   INTEGER CHECK (boarding_count  >= 0),   -- empty allowed (missing value)
    alighting_count  INTEGER CHECK (alighting_count >= 0),
    counting_method  VARCHAR(50)
);

-- Operational disruptions
-- platform_id empty + affects_all_platforms = TRUE means "whole station"
CREATE TABLE IF NOT EXISTS disruption_reports (
    disruption_id          VARCHAR(20) PRIMARY KEY,     -- e.g. 'DIS-001'
    disruption_type        VARCHAR(50) NOT NULL,
    severity               VARCHAR(10) NOT NULL
        CHECK (severity IN ('Low', 'Medium', 'High')),
    start_time             TIMESTAMP NOT NULL,
    end_time               TIMESTAMP,                    -- empty = end not recorded
    platform_id            INTEGER REFERENCES platforms (platform_id),
    affects_all_platforms  BOOLEAN NOT NULL DEFAULT FALSE,
    description            TEXT,
    CHECK (end_time IS NULL OR end_time >= start_time)
);


-- ---------------------------------------------------------------------
-- GROUP 3 (part 2): RESULTS CALCULATED BY OUR PYTHON CODE
-- ---------------------------------------------------------------------

-- One row per train visit: plan and reality matched up (reconciliation)
CREATE TABLE IF NOT EXISTS train_performance (
    schedule_id           VARCHAR(20) PRIMARY KEY REFERENCES train_schedules (schedule_id),
    train_id              VARCHAR(20) NOT NULL REFERENCES trains (train_id),
    service_date          DATE NOT NULL,
    scheduled_platform_id INTEGER REFERENCES platforms (platform_id),
    actual_platform_id    INTEGER REFERENCES platforms (platform_id),
    platform_changed      BOOLEAN NOT NULL DEFAULT FALSE,
    scheduled_arrival     TIMESTAMP NOT NULL,
    scheduled_departure   TIMESTAMP NOT NULL,
    actual_arrival        TIMESTAMP,                     -- empty if no arrival event
    actual_departure      TIMESTAMP,                     -- empty if no departure event
    arrival_delay_min     NUMERIC(6,1),                  -- actual - scheduled arrival
    departure_delay_min   NUMERIC(6,1),                  -- actual - scheduled departure
    dwell_time_min        NUMERIC(6,1),                  -- actual departure - actual arrival
    hour_of_day           SMALLINT CHECK (hour_of_day BETWEEN 0 AND 23),
    time_period           VARCHAR(10)
        CHECK (time_period IN ('Morning', 'Afternoon', 'Evening', 'Night')),
    day_name              VARCHAR(10),
    record_status         VARCHAR(20) NOT NULL
        CHECK (record_status IN ('COMPLETE', 'MISSING_ARRIVAL', 'MISSING_DEPARTURE', 'NO_EVENTS'))
);

-- Time windows flagged as POSSIBLY congested (for human review)
CREATE TABLE IF NOT EXISTS congestion_analysis (
    analysis_id        SERIAL PRIMARY KEY,
    run_id             INTEGER REFERENCES etl_runs (run_id),
    platform_id        INTEGER REFERENCES platforms (platform_id),   -- empty = whole station
    window_start       TIMESTAMP NOT NULL,
    window_end         TIMESTAMP NOT NULL,
    train_count        INTEGER  DEFAULT 0,
    passenger_volume   INTEGER  DEFAULT 0,
    overlap_count      INTEGER  DEFAULT 0,      -- trains sharing the platform at the same time
    avg_dwell_min      NUMERIC(6,1),
    avg_delay_min      NUMERIC(6,1),
    disruption_active  BOOLEAN  DEFAULT FALSE,
    congestion_score   NUMERIC(5,1) DEFAULT 0,
    is_flagged         BOOLEAN  DEFAULT FALSE,
    reasons            TEXT,                    -- e.g. 'High passenger volume; Platform overlap'
    created_at         TIMESTAMP NOT NULL DEFAULT NOW(),
    CHECK (window_end > window_start)
);

-- Every data problem found by the ETL, and what was done about it
CREATE TABLE IF NOT EXISTS data_quality_logs (
    log_id         SERIAL PRIMARY KEY,
    run_id         INTEGER REFERENCES etl_runs (run_id),
    source_file    VARCHAR(50) NOT NULL,        -- e.g. 'train_events.csv'
    record_id      VARCHAR(50),                 -- e.g. 'EVT-00123'
    issue_type     VARCHAR(50) NOT NULL,        -- e.g. 'DUPLICATE', 'INVALID_TIMESTAMP'
    issue_details  TEXT,
    action_taken   VARCHAR(100),                -- e.g. 'Removed duplicate', 'Kept as UNMATCHED'
    logged_at      TIMESTAMP NOT NULL DEFAULT NOW()
);


-- ---------------------------------------------------------------------
-- INDEXES: make common dashboard filters fast (by date, platform, train)
-- ---------------------------------------------------------------------
CREATE INDEX IF NOT EXISTS idx_schedules_date       ON train_schedules (service_date);
CREATE INDEX IF NOT EXISTS idx_schedules_train      ON train_schedules (train_id);
CREATE INDEX IF NOT EXISTS idx_events_schedule      ON train_events (schedule_id);
CREATE INDEX IF NOT EXISTS idx_events_time          ON train_events (event_time);
CREATE INDEX IF NOT EXISTS idx_assignments_schedule ON platform_assignments (schedule_id);
CREATE INDEX IF NOT EXISTS idx_passengers_schedule  ON passenger_counts (schedule_id);
CREATE INDEX IF NOT EXISTS idx_disruptions_start    ON disruption_reports (start_time);
CREATE INDEX IF NOT EXISTS idx_performance_date     ON train_performance (service_date);
CREATE INDEX IF NOT EXISTS idx_performance_platform ON train_performance (actual_platform_id);
CREATE INDEX IF NOT EXISTS idx_congestion_window    ON congestion_analysis (window_start);
CREATE INDEX IF NOT EXISTS idx_quality_run          ON data_quality_logs (run_id);


-- ---------------------------------------------------------------------
-- SECURITY: turn on Row Level Security (RLS) for every table.
-- Supabase also offers a public web API to your tables. With RLS on and
-- no policies, that public API cannot read or change anything.
-- Our FastAPI backend connects as the database owner, so it still works.
-- ---------------------------------------------------------------------
ALTER TABLE platforms            ENABLE ROW LEVEL SECURITY;
ALTER TABLE trains               ENABLE ROW LEVEL SECURITY;
ALTER TABLE etl_runs             ENABLE ROW LEVEL SECURITY;
ALTER TABLE train_schedules      ENABLE ROW LEVEL SECURITY;
ALTER TABLE train_events         ENABLE ROW LEVEL SECURITY;
ALTER TABLE platform_assignments ENABLE ROW LEVEL SECURITY;
ALTER TABLE passenger_counts     ENABLE ROW LEVEL SECURITY;
ALTER TABLE disruption_reports   ENABLE ROW LEVEL SECURITY;
ALTER TABLE train_performance    ENABLE ROW LEVEL SECURITY;
ALTER TABLE congestion_analysis  ENABLE ROW LEVEL SECURITY;
ALTER TABLE data_quality_logs    ENABLE ROW LEVEL SECURITY;


-- ---------------------------------------------------------------------
-- BOOKINGS (passenger tickets). Keeps a copy of train details instead of a
-- foreign key, so reloading operational data never deletes bookings.
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS bookings (
    booking_id       SERIAL PRIMARY KEY,
    booking_ref      VARCHAR(12)  NOT NULL UNIQUE,            -- e.g. 'DV-7K2Q9M'
    schedule_id      VARCHAR(20)  NOT NULL,
    train_id         VARCHAR(20)  NOT NULL,
    train_name       VARCHAR(100) NOT NULL,
    train_type       VARCHAR(20)  NOT NULL,
    service_date     DATE         NOT NULL,
    departure_time   TIMESTAMP    NOT NULL,
    platform_id      INTEGER,
    passenger_name   VARCHAR(100) NOT NULL,
    passenger_email  VARCHAR(150) NOT NULL,
    passenger_phone  VARCHAR(20),
    seats            INTEGER      NOT NULL CHECK (seats BETWEEN 1 AND 10),
    travel_class     VARCHAR(20)  NOT NULL CHECK (travel_class IN ('Second Class', 'First Class')),
    fare             NUMERIC(10,2) NOT NULL CHECK (fare >= 0),
    status           VARCHAR(10)  NOT NULL DEFAULT 'CONFIRMED'
        CHECK (status IN ('CONFIRMED', 'CANCELLED')),
    email_sent       BOOLEAN      NOT NULL DEFAULT FALSE,
    created_at       TIMESTAMP    NOT NULL DEFAULT NOW(),
    updated_at       TIMESTAMP    NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_bookings_schedule ON bookings (schedule_id);
CREATE INDEX IF NOT EXISTS idx_bookings_date     ON bookings (service_date);
CREATE INDEX IF NOT EXISTS idx_bookings_email    ON bookings (passenger_email);

ALTER TABLE bookings ENABLE ROW LEVEL SECURITY;
