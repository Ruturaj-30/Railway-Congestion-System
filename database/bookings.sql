-- =====================================================================
-- Bookings table (passenger ticket bookings)
-- Run this once in the Supabase SQL Editor. Safe to run again.
--
-- Bookings keep a copy of the train details (name, date, time) instead of a
-- foreign key, so reloading operational data never deletes customer bookings.
-- =====================================================================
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
