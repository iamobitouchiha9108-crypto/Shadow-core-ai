from pathlib import Path
import os

from . import APP_NAME, VERSION

# Owner name is never hardcoded to an assumed personal identity.
# Configure via initial Owner Setup UI or SHADOW_OWNER_NAME env var.
DEFAULT_OWNER_NAME = "Unconfigured Owner"
OWNER_NAME = os.getenv("SHADOW_OWNER_NAME", DEFAULT_OWNER_NAME).strip() or DEFAULT_OWNER_NAME

BASE_DIR = Path(__file__).resolve().parent.parent
STATIC_DIR = Path(__file__).resolve().parent / "static"
PROTECTED_DIR = BASE_DIR / "protected"
MASTER_PROMPT_PATH = PROTECTED_DIR / "MASTER_PROMPT.md"

_env_data_dir = os.getenv("SHADOW_DATA_DIR", "").strip()
DATA_DIR = Path(_env_data_dir).expanduser().resolve() if _env_data_dir else (BASE_DIR / "shadow_data")
BACKUPS_DIR = DATA_DIR / "backups"
UPLOADS_DIR = DATA_DIR / "uploads"
MODULES_STAGING_DIR = DATA_DIR / "modules_staging"
MODULES_ACTIVE_DIR = DATA_DIR / "modules_active"
APPROVED_SCRIPTS_DIR = DATA_DIR / "approved_scripts"
KEY_PATH = DATA_DIR / ".master.key"
DB_PATH = DATA_DIR / "shadow_core.db"

_env_allowed_files = os.getenv("SHADOW_FILES_ROOT", "").strip()
FILES_ROOT = Path(_env_allowed_files).expanduser().resolve() if _env_allowed_files else DATA_DIR

requested_host = os.getenv("SHADOW_HOST", "127.0.0.1").strip() or "127.0.0.1"
allow_external = os.getenv("SHADOW_ALLOW_EXTERNAL", "0") == "1"
HOST = requested_host if allow_external or requested_host in ("127.0.0.1", "::1", "localhost") else "127.0.0.1"
PORT = int(os.getenv("SHADOW_PORT", "8000"))

OPERATING_MODE = os.getenv("SHADOW_MODE", "local").strip().lower()
if OPERATING_MODE not in ("local", "cloud", "hybrid", "server"):
    OPERATING_MODE = "local"

MAX_BODY_BYTES = int(os.getenv("SHADOW_MAX_BODY_BYTES", str(4 * 1024 * 1024)))
LEGACY_MAX_FORM_BYTES = 65536
SESSION_TTL_SECONDS = int(os.getenv("SHADOW_SESSION_TTL", str(12 * 3600)))
MAX_AUTH_ATTEMPTS = 5
AUTH_LOCKOUT_SECONDS = 300


def ensure_dirs():
    for folder in (
        DATA_DIR,
        BACKUPS_DIR,
        UPLOADS_DIR,
        MODULES_STAGING_DIR,
        MODULES_ACTIVE_DIR,
        APPROVED_SCRIPTS_DIR,
    ):
        folder.mkdir(parents=True, exist_ok=True)


ensure_dirs()
