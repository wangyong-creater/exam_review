import json
import os
import shutil
import tempfile


BASE_DIR = os.path.dirname(os.path.abspath(__file__))
IS_VERCEL = os.environ.get("VERCEL") == "1"
DATA_DIR = os.environ.get("DATA_DIR")

if IS_VERCEL:
    RUNTIME_DIR = tempfile.gettempdir()
elif DATA_DIR:
    RUNTIME_DIR = os.path.abspath(DATA_DIR)
else:
    RUNTIME_DIR = BASE_DIR

os.makedirs(RUNTIME_DIR, exist_ok=True)

CONFIG_FILE = os.environ.get("CONFIG_FILE", os.path.join(RUNTIME_DIR, "settings.json"))
config_dir = os.path.dirname(CONFIG_FILE)
if config_dir:
    os.makedirs(config_dir, exist_ok=True)

DEFAULT_SETTINGS = {
    "api_key": os.environ.get("DEEPSEEK_API_KEY", ""),
    "base_url": os.environ.get("DEEPSEEK_BASE_URL", "https://api.deepseek.com/v1"),
    "model": os.environ.get("DEEPSEEK_MODEL", "deepseek-chat"),
}


def load_settings():
    if os.path.exists(CONFIG_FILE):
        try:
            with open(CONFIG_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            pass
    return DEFAULT_SETTINGS.copy()


def save_settings(settings):
    with open(CONFIG_FILE, "w", encoding="utf-8") as f:
        json.dump(settings, f, ensure_ascii=False, indent=2)


_settings = load_settings()
DEEPSEEK_API_KEY = os.environ.get("DEEPSEEK_API_KEY", _settings.get("api_key", ""))
DEEPSEEK_BASE_URL = os.environ.get(
    "DEEPSEEK_BASE_URL",
    _settings.get("base_url", "https://api.deepseek.com/v1"),
)
DEEPSEEK_MODEL = os.environ.get("DEEPSEEK_MODEL", _settings.get("model", "deepseek-chat"))

SECRET_KEY = os.environ.get("SECRET_KEY", "your-secret-key-change-this")
UPLOAD_FOLDER = os.environ.get("UPLOAD_FOLDER", os.path.join(RUNTIME_DIR, "uploads"))
os.makedirs(UPLOAD_FOLDER, exist_ok=True)

BUNDLED_DATABASE_PATH = os.path.join(BASE_DIR, "questions.db")
DATABASE_PATH = os.environ.get(
    "DATABASE_PATH",
    os.path.join(RUNTIME_DIR, "questions.db") if (IS_VERCEL or DATA_DIR) else BUNDLED_DATABASE_PATH,
)

database_dir = os.path.dirname(DATABASE_PATH)
if database_dir:
    os.makedirs(database_dir, exist_ok=True)

if (IS_VERCEL or DATA_DIR) and os.path.exists(BUNDLED_DATABASE_PATH) and not os.path.exists(DATABASE_PATH):
    shutil.copyfile(BUNDLED_DATABASE_PATH, DATABASE_PATH)

MAX_CONTENT_LENGTH = int(os.environ.get("MAX_CONTENT_LENGTH", 16 * 1024 * 1024))
