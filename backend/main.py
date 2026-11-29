"""
main.py
-------
Starts the FastAPI application and connects all the routes.

Run on your laptop (from the project folder):
    uvicorn backend.main:app --reload

Then open http://127.0.0.1:8000/docs to see and test every endpoint.
"""
from fastapi import FastAPI

from backend.routes import analytics_routes, data_routes

app = FastAPI(
    title="Railway Platform and Station Congestion Analysis API",
    description="Backend for analysing SIMULATED railway data for DEVL Central (Simulated). "
                "Thresholds used for congestion are project settings, not official standards.",
    version="1.0.0",
)

app.include_router(analytics_routes.router)
app.include_router(data_routes.router)


@app.get("/", tags=["System"])
def home():
    return {"message": "Railway Congestion API is running. Visit /docs for documentation."}
