import os
import json
import shutil
import tempfile

# 配置文件路径（用于Web界面修改设置）
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
IS_VERCEL = os.environ.get("VERCEL") == "1"
RUNTIME_DIR = tempfile.gettempdir() if IS_VERCEL else BASE_DIR
CONFIG_FILE = os.path.join(RUNTIME_DIR, "settings.json")

# 默认配置
DEFAULT_SETTINGS = {
    "api_key": os.environ.get("DEEPSEEK_API_KEY", ""),
    "base_url": os.environ.get("DEEPSEEK_BASE_URL", "https://api.deepseek.com/v1"),
    "model": os.environ.get("DEEPSEEK_MODEL", "deepseek-chat")
}


def load_settings():
    """从settings.json加载配置"""
    if os.path.exists(CONFIG_FILE):
        try:
            with open(CONFIG_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            pass
    return DEFAULT_SETTINGS.copy()


def save_settings(settings):
    """保存配置到settings.json"""
    with open(CONFIG_FILE, "w", encoding="utf-8") as f:
        json.dump(settings, f, ensure_ascii=False, indent=2)


# 加载当前设置
_settings = load_settings()
DEEPSEEK_API_KEY = os.environ.get("DEEPSEEK_API_KEY", _settings.get("api_key", ""))
DEEPSEEK_BASE_URL = os.environ.get("DEEPSEEK_BASE_URL", _settings.get("base_url", "https://api.deepseek.com/v1"))
DEEPSEEK_MODEL = os.environ.get("DEEPSEEK_MODEL", _settings.get("model", "deepseek-chat"))

# Flask 配置
SECRET_KEY = "your-secret-key-change-this"
UPLOAD_FOLDER = os.path.join(RUNTIME_DIR, "uploads")
BUNDLED_DATABASE_PATH = os.path.join(BASE_DIR, "questions.db")
DATABASE_PATH = os.path.join(RUNTIME_DIR, "questions.db") if IS_VERCEL else BUNDLED_DATABASE_PATH

if IS_VERCEL and os.path.exists(BUNDLED_DATABASE_PATH) and not os.path.exists(DATABASE_PATH):
    shutil.copyfile(BUNDLED_DATABASE_PATH, DATABASE_PATH)

MAX_CONTENT_LENGTH = 16 * 1024 * 1024  # 16MB 最大上传大小
