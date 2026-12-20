from pathlib import Path
import os

APP_NAME = "SHADOW-CORE-AI"
VERSION = "3.1.0"
OWNER_NAME = "MOHAMMED FAHAD"
BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "shadow_data"
DATA_DIR.mkdir(exist_ok=True)
DB_PATH = DATA_DIR / "shadow_core.db"
requested_host = os.getenv("SHADOW_HOST", "127.0.0.1")
allow_external = os.getenv("SHADOW_ALLOW_EXTERNAL", "0") == "1"
HOST = requested_host if allow_external or requested_host == "127.0.0.1" else "127.0.0.1"
PORT = int(os.getenv("SHADOW_PORT", "8000"))
