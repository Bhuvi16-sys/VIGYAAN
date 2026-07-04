"""
start_service.py

Launches the Road Hazard Detection API.
"""

import os
import sys
import uvicorn

# Current module directory
CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))

# Allow imports like "from core..."
sys.path.insert(0, CURRENT_DIR)

if __name__ == "__main__":

    print("=" * 60)
    print("Starting Road Hazard Detection Service...")
    print("=" * 60)

    uvicorn.run(
        "api.server:app",
        host="0.0.0.0",
        port=5003,
        reload=False
    )