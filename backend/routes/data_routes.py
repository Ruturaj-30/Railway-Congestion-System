"""
data_routes.py
--------------
Endpoints that manage data:
  POST /upload   - upload CSV files           (needs API key)
  POST /process  - run ETL + congestion        (needs API key)
  GET  /quality  - data-quality report
  GET  /reports/{name} - download a processed report as CSV
"""
import io
import os

import pandas as pd
from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from fastapi.responses import StreamingResponse

from backend.schemas import ProcessRequest, ProcessResponse, UploadResponse
from backend.security import require_api_key
from backend.services import analytics
from backend.services.congestion import run_congestion_analysis
from backend.services.etl import REQUIRED_COLUMNS, run_etl

router = APIRouter()

PROJECT_FOLDER = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
RAW_FOLDER = os.path.join(PROJECT_FOLDER, "data", "raw")
MAX_FILE_SIZE = 5 * 1024 * 1024        # 5 MB per file


@router.post("/upload", response_model=UploadResponse, tags=["Data"],
             dependencies=[Depends(require_api_key)])
async def upload(files: list[UploadFile] = File(..., description="One or more of the 5 CSV files")):
    """Upload CSV files. Each file is checked before it is saved."""
    checked = {}
    for file in files:
        name = os.path.basename(file.filename or "")
        if name not in REQUIRED_COLUMNS:
            raise HTTPException(status.HTTP_400_BAD_REQUEST,
                                f"'{name}' is not an expected file. Allowed: {', '.join(REQUIRED_COLUMNS)}")
        content = await file.read()
        if len(content) == 0:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, f"{name} is empty")
        if len(content) > MAX_FILE_SIZE:
            raise HTTPException(status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, f"{name} is larger than 5 MB")
        try:
            table = pd.read_csv(io.BytesIO(content), dtype=str, keep_default_na=False)
        except Exception:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, f"{name} is not a readable CSV file")
        columns = [c.strip().lower() for c in table.columns]
        missing = [c for c in REQUIRED_COLUMNS[name] if c not in columns]
        if missing:
            raise HTTPException(status.HTTP_400_BAD_REQUEST,
                                f"{name} is missing columns: {', '.join(missing)}")
        checked[name] = content

    # Only save once EVERY file has passed the checks
    os.makedirs(RAW_FOLDER, exist_ok=True)
    for name, content in checked.items():
        with open(os.path.join(RAW_FOLDER, name), "wb") as f:
            f.write(content)
    return {"saved_files": list(checked),
            "message": "Files uploaded. Call POST /process to clean and analyse them."}


@router.post("/process", response_model=ProcessResponse, tags=["Data"],
             dependencies=[Depends(require_api_key)])
def process(request: ProcessRequest = ProcessRequest()):
    """Run the ETL pipeline on the uploaded files, then the congestion analysis."""
    try:
        etl_result = run_etl(RAW_FOLDER, force=request.force)
        rules = request.rules.model_dump(exclude_none=True) if request.rules else None
        congestion_result = run_congestion_analysis(rules)
    except ValueError as error:                       # bad or missing files
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(error))
    except Exception as error:
        raise HTTPException(status.HTTP_500_INTERNAL_SERVER_ERROR, f"Processing failed: {error}")
    return {"etl": etl_result, "congestion": congestion_result}


@router.get("/quality", tags=["Data"])
def quality():
    """Data-quality issues found by the latest successful ETL run, plus run history."""
    return analytics.data_quality_report()


@router.get("/reports/{report_name}", tags=["Data"])
def download_report(report_name: str):
    """Download a processed report as a CSV file: trains, congestion or quality."""
    if report_name == "trains":
        table = analytics.load_trains()
    elif report_name == "congestion":
        table = pd.DataFrame(analytics.congestion_windows({})["windows"])
    elif report_name == "quality":
        table = pd.DataFrame(analytics.data_quality_report()["issues"])
    else:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Report must be: trains, congestion or quality")
    csv_text = table.to_csv(index=False)
    return StreamingResponse(
        io.StringIO(csv_text), media_type="text/csv",
        headers={"Content-Disposition": f"attachment; filename={report_name}_report.csv"})
