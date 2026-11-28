"""
database.py
-----------
One place that creates the connection to the Supabase PostgreSQL database.
Every other file imports `engine` from here, so the connection details
live in only one place.
"""
import os

from dotenv import load_dotenv
from sqlalchemy import create_engine, text

# Read DATABASE_URL from the .env file (on your laptop)
# or from Render's environment variables (when deployed)
load_dotenv()
DATABASE_URL = os.getenv("DATABASE_URL")

if not DATABASE_URL:
    raise RuntimeError("DATABASE_URL is not set. Add it to your .env file.")

# SQLAlchemy 2.1 needs to be told to use the psycopg2 driver we installed
if DATABASE_URL.startswith("postgresql://"):
    DATABASE_URL = DATABASE_URL.replace("postgresql://", "postgresql+psycopg2://", 1)

# pool_pre_ping=True checks the connection is still alive before using it
# (Supabase closes idle connections, so this avoids random errors)
engine = create_engine(DATABASE_URL, pool_pre_ping=True)


def check_connection():
    """Return True if the database answers a simple query."""
    with engine.connect() as connection:
        connection.execute(text("SELECT 1"))
    return True
