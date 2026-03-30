"""Project root entry point — use this to run the API from the project root."""
import os
import sys

# Put src/ on the path so relative imports work
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "src"))

from main import app  # noqa: F401 (re-exported for uvicorn)

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8001)
