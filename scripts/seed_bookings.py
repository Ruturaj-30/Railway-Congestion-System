"""
seed_bookings.py
----------------
Adds a starting set of passenger bookings so the Bookings Management page
has records to show. It only runs when the bookings table is EMPTY, so it
never touches bookings that already exist.

Run (from the project folder, venv active):
    python scripts/seed_bookings.py
"""
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sqlalchemy import text                                   # noqa: E402

from backend.database import engine                           # noqa: E402
from backend.services import bookings                         # noqa: E402

random.seed(7)
FIRST = ["Aarav", "Priya", "Rohan", "Sneha", "Vikram", "Ananya", "Karan", "Meera", "Arjun", "Isha",
         "Rahul", "Pooja", "Siddharth", "Neha", "Aditya", "Kavya", "Manish", "Riya", "Nikhil", "Tanvi"]
LAST = ["Sharma", "Patel", "Iyer", "Reddy", "Kulkarni", "Gupta", "Nair", "Deshmukh", "Joshi", "Mehta"]
HOW_MANY = 80


def main():
    with engine.connect() as connection:
        existing = connection.execute(text("SELECT COUNT(*) FROM bookings")).scalar()
    if existing:
        print(f"The bookings table already has {existing} bookings. Nothing added.")
        return

    trains = [t for t in bookings.bookable_trains() if t["seats_left"] > 10]
    made = 0
    for _ in range(HOW_MANY):
        train = random.choice(trains)
        first, last = random.choice(FIRST), random.choice(LAST)
        booking = bookings.create_booking({
            "schedule_id": train["schedule_id"],
            "passenger_name": f"{first} {last}",
            "passenger_email": f"{first}.{last}{random.randint(1, 99)}@example.com".lower(),
            "passenger_phone": f"+91 9{random.randint(100000000, 999999999)}",
            "seats": random.choice([1, 1, 1, 2, 2, 3, 4]),
            "travel_class": "First Class" if random.random() < 0.25 else "Second Class",
        })
        if random.random() < 0.1:
            bookings.cancel_booking(booking["booking_ref"])
        made += 1
    print(f"Added {made} passenger bookings.")


if __name__ == "__main__":
    main()
