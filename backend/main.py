"""Vercel Python Services entrypoint exporting FAULTLINE FastAPI `app`."""

import sys
from pathlib import Path

_BACKEND_DIR = str(Path(__file__).resolve().parent)
if _BACKEND_DIR not in sys.path:
    sys.path.insert(0, _BACKEND_DIR)

from faultline.main import app  # noqa: E402,F401
