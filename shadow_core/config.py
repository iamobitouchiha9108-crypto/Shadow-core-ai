from pathlib import Path
import os

APP_NAME = "SHADOW-CORE-AI"
VERSION = "3.0.0"
OWNER_NAME = "MOHAMMED FAHAD"
BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "shadow_data"
DATA_DIR.mkdir(exist_ok=True)
DB_PATH = DATA_DIR / "shadow_core.db"
HOST = os.getenv("SHADOW_HOST", "127.0.0.1")
PORT = int(os.getenv("SHADOW_PORT", "8000"))
