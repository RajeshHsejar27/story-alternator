"""Canonical standalone entry point for both Python and uvicorn main:app."""
import os
import uvicorn
from reader_service import app

if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=int(os.getenv("STORY_PORT", "8000")))
