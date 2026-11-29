"""
security.py
-----------
Basic protection for the endpoints that CHANGE data (/upload and /process).
The caller must send the secret API key in a header called X-API-Key.
The key itself is stored in the .env file (or Render settings), never in code.
"""
import os
import secrets

from dotenv import load_dotenv
from fastapi import Header, HTTPException, status

load_dotenv()


def require_api_key(x_api_key: str = Header(None, description="Secret key for upload/process")):
    expected = os.getenv("API_KEY")
    if not expected:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE,
                            "API_KEY is not configured on the server")
    # compare_digest compares safely (protects against timing attacks)
    if not x_api_key or not secrets.compare_digest(x_api_key, expected):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid or missing API key")
