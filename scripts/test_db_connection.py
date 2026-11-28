"""Checks that we can connect to the Supabase PostgreSQL database."""
import os

from dotenv import load_dotenv
from sqlalchemy import create_engine, text

# 1. Read the secret DATABASE_URL from the .env file
load_dotenv()
database_url = os.getenv("DATABASE_URL")

if not database_url:
    print("ERROR: DATABASE_URL not found. Check your .env file.")
else:
    # 2. Tell SQLAlchemy to use the psycopg2 driver we installed
    if database_url.startswith("postgresql://"):
        database_url = database_url.replace("postgresql://", "postgresql+psycopg2://", 1)

    # 3. Create a connection "engine" (like opening a door to the database)
    engine = create_engine(database_url)

    # 4. Ask the database two simple questions
    with engine.connect() as connection:
        version = connection.execute(text("SELECT version();")).scalar()
        now = connection.execute(text("SELECT NOW();")).scalar()

    print("SUCCESS: Connected to Supabase PostgreSQL!")
    print("Database version:", version.split(",")[0])
    print("Database time:   ", now)