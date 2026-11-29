"""
bookings.py
-----------
Business logic for passenger bookings: seat availability, fares,
creating, editing and cancelling bookings.
"""
import secrets
import string

import pandas as pd
from sqlalchemy import text

from backend.database import engine
from backend.services.analytics import to_records

# Seats per train visit and fare per seat (project settings for the sample station)
SEAT_CAPACITY = {"Express": 400, "Passenger": 300, "Suburban": 500}      # Freight: no passengers
SECOND_CLASS_FARE = {"Express": 450.0, "Passenger": 150.0, "Suburban": 30.0}
FIRST_CLASS_MULTIPLIER = 2.5


class BookingError(Exception):
    """A booking request that breaks a business rule (shown to the user as a 400 error)."""


def calculate_fare(train_type, travel_class, seats):
    per_seat = SECOND_CLASS_FARE[train_type]
    if travel_class == "First Class":
        per_seat *= FIRST_CLASS_MULTIPLIER
    return round(per_seat * seats, 2)


def new_reference():
    letters = string.ascii_uppercase + string.digits
    return "DV-" + "".join(secrets.choice(letters) for _ in range(6))


# ---------------------------------------------------------------------------
# Trains that can be booked, with seats left
# ---------------------------------------------------------------------------
def bookable_trains(service_date=None):
    sql = """
        SELECT s.schedule_id, s.train_id, t.train_name, t.train_type, s.service_date,
               s.scheduled_arrival, s.scheduled_departure, s.platform_id,
               COALESCE(b.seats_booked, 0) AS seats_booked
        FROM train_schedules s
        JOIN trains t ON t.train_id = s.train_id
        LEFT JOIN (SELECT schedule_id, SUM(seats) AS seats_booked FROM bookings
                   WHERE status = 'CONFIRMED' GROUP BY schedule_id) b ON b.schedule_id = s.schedule_id
        WHERE t.train_type <> 'Freight'
    """
    params = {}
    if service_date:
        sql += " AND s.service_date = :d"
        params["d"] = service_date
    sql += " ORDER BY s.scheduled_departure"
    trains = pd.read_sql(text(sql), engine, params=params)
    trains["capacity"] = trains["train_type"].map(SEAT_CAPACITY)
    trains["seats_left"] = trains["capacity"] - trains["seats_booked"]
    trains["second_class_fare"] = trains["train_type"].map(SECOND_CLASS_FARE)
    trains["first_class_fare"] = trains["second_class_fare"] * FIRST_CLASS_MULTIPLIER
    return to_records(trains)


def seats_left(connection, schedule_id, train_type, ignore_ref=None):
    booked = connection.execute(text("""
        SELECT COALESCE(SUM(seats), 0) FROM bookings
        WHERE schedule_id = :s AND status = 'CONFIRMED' AND booking_ref <> COALESCE(:ref, '')
    """), {"s": schedule_id, "ref": ignore_ref}).scalar()
    return SEAT_CAPACITY[train_type] - int(booked)


# ---------------------------------------------------------------------------
# Read bookings
# ---------------------------------------------------------------------------
def list_bookings(service_date=None, status=None, search=None):
    sql = "SELECT * FROM bookings WHERE 1 = 1"
    params = {}
    if service_date:
        sql += " AND service_date = :d"
        params["d"] = service_date
    if status:
        sql += " AND status = :st"
        params["st"] = status
    if search:
        sql += """ AND (booking_ref ILIKE :q OR passenger_name ILIKE :q
                   OR passenger_email ILIKE :q OR train_id ILIKE :q)"""
        params["q"] = f"%{search}%"
    sql += " ORDER BY created_at DESC"
    bookings = pd.read_sql(text(sql), engine, params=params)
    confirmed = bookings[bookings["status"] == "CONFIRMED"]
    summary = {
        "total_bookings": len(bookings),
        "confirmed": len(confirmed),
        "cancelled": int((bookings["status"] == "CANCELLED").sum()),
        "seats_booked": int(confirmed["seats"].sum()) if not confirmed.empty else 0,
        "revenue": float(confirmed["fare"].astype(float).sum()) if not confirmed.empty else 0.0,
    }
    return {"summary": summary, "bookings": to_records(bookings)}


def get_booking(booking_ref):
    table = pd.read_sql(text("SELECT * FROM bookings WHERE booking_ref = :r"), engine,
                        params={"r": booking_ref.strip().upper()})
    if table.empty:
        return None
    return to_records(table)[0]


# ---------------------------------------------------------------------------
# Create / update / cancel
# ---------------------------------------------------------------------------
def create_booking(data):
    with engine.begin() as connection:
        train = connection.execute(text("""
            SELECT s.schedule_id, s.train_id, t.train_name, t.train_type, s.service_date,
                   s.scheduled_departure, s.platform_id
            FROM train_schedules s JOIN trains t ON t.train_id = s.train_id
            WHERE s.schedule_id = :s
        """), {"s": data["schedule_id"]}).mappings().first()
        if train is None:
            raise BookingError("This train does not exist in the schedule.")
        if train["train_type"] not in SEAT_CAPACITY:
            raise BookingError("Freight trains cannot be booked.")
        # Lock this train's bookings so two people cannot take the last seats at once
        connection.execute(text("SELECT 1 FROM bookings WHERE schedule_id = :s FOR UPDATE"),
                           {"s": data["schedule_id"]})
        available = seats_left(connection, data["schedule_id"], train["train_type"])
        if data["seats"] > available:
            raise BookingError(f"Only {available} seats are left on this train.")

        reference = new_reference()
        connection.execute(text("""
            INSERT INTO bookings (booking_ref, schedule_id, train_id, train_name, train_type, service_date,
                departure_time, platform_id, passenger_name, passenger_email, passenger_phone,
                seats, travel_class, fare)
            VALUES (:ref, :schedule_id, :train_id, :train_name, :train_type, :service_date,
                :departure, :platform_id, :name, :email, :phone, :seats, :travel_class, :fare)
        """), {
            "ref": reference, "schedule_id": train["schedule_id"], "train_id": train["train_id"],
            "train_name": train["train_name"], "train_type": train["train_type"],
            "service_date": train["service_date"], "departure": train["scheduled_departure"],
            "platform_id": train["platform_id"], "name": data["passenger_name"].strip(),
            "email": data["passenger_email"].strip().lower(), "phone": data.get("passenger_phone"),
            "seats": data["seats"], "travel_class": data["travel_class"],
            "fare": calculate_fare(train["train_type"], data["travel_class"], data["seats"]),
        })
    return get_booking(reference)


def update_booking(booking_ref, changes):
    booking = get_booking(booking_ref)
    if booking is None:
        return None
    if booking["status"] == "CANCELLED":
        raise BookingError("A cancelled booking cannot be changed.")
    updated = {**booking, **{k: v for k, v in changes.items() if v is not None}}

    with engine.begin() as connection:
        available = seats_left(connection, booking["schedule_id"], booking["train_type"],
                               ignore_ref=booking["booking_ref"])
        if updated["seats"] > available:
            raise BookingError(f"Only {available} seats are left on this train.")
        connection.execute(text("""
            UPDATE bookings SET passenger_name = :name, passenger_email = :email, passenger_phone = :phone,
                seats = :seats, travel_class = :travel_class, fare = :fare, updated_at = NOW()
            WHERE booking_ref = :ref
        """), {
            "name": updated["passenger_name"].strip(), "email": updated["passenger_email"].strip().lower(),
            "phone": updated.get("passenger_phone"), "seats": updated["seats"],
            "travel_class": updated["travel_class"],
            "fare": calculate_fare(booking["train_type"], updated["travel_class"], updated["seats"]),
            "ref": booking["booking_ref"],
        })
    return get_booking(booking_ref)


def cancel_booking(booking_ref):
    booking = get_booking(booking_ref)
    if booking is None:
        return None
    if booking["status"] == "CANCELLED":
        raise BookingError("This booking is already cancelled.")
    with engine.begin() as connection:
        connection.execute(text("UPDATE bookings SET status = 'CANCELLED', updated_at = NOW() "
                                "WHERE booking_ref = :r"), {"r": booking["booking_ref"]})
    return get_booking(booking_ref)


def mark_email_sent(booking_ref):
    with engine.begin() as connection:
        connection.execute(text("UPDATE bookings SET email_sent = TRUE WHERE booking_ref = :r"),
                           {"r": booking_ref})
