"""
main.py
-------
Starts the FastAPI application and connects all the routes.

Run on your laptop (from the project folder):
    uvicorn backend.main:app --reload

Then open http://127.0.0.1:8000/docs to see and test every endpoint.
"""
import os

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from backend.routes import analytics_routes, booking_routes, data_routes

app = FastAPI(
    title="Railway Platform and Station Congestion Analysis API",
    description="Backend for Vande Bharat: station analytics (punctuality, dwell, platforms, congestion) "
                "and passenger bookings. Congestion thresholds are adjustable project settings.",
    version="1.0.0",
)

# Allow the website (a different web address) to call this API from the browser.
# ALLOWED_ORIGINS can list the website address(es), separated by commas.
origins = [o.strip() for o in os.getenv("ALLOWED_ORIGINS", "*").split(",") if o.strip()]
app.add_middleware(CORSMiddleware, allow_origins=origins, allow_methods=["*"], allow_headers=["*"])

app.include_router(analytics_routes.router)
app.include_router(data_routes.router)
app.include_router(booking_routes.router)


@app.get("/", tags=["System"])
def home():
    return {"message": "Railway Congestion API is running. Visit /docs for documentation."}
