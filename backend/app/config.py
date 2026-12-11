import os


def _load_dotenv(path: str | None = None) -> None:
    """加载 backend/.env（若存在），仅用于本地开发。不打印、不记录任何值。"""
    if path is None:
        path = os.path.join(os.path.dirname(__file__), "..", ".env")
    try:
        with open(path, "r", encoding="utf-8") as fh:
            for raw in fh:
                line = raw.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                key, val = line.split("=", 1)
                key = key.strip()
                val = val.strip().strip('"').strip("'")
                if key and key not in os.environ:
                    os.environ[key] = val
    except FileNotFoundError:
        pass


_load_dotenv()

# 开发默认使用 SQLite（本机无 PostgreSQL/Docker，临时验证接口用）。
# 接入 PostgreSQL 时设置环境变量：
#   DATABASE_URL=postgresql+psycopg://nengkao:nengkao@localhost:5432/nengkao
DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./nengkao_dev.db")
IS_SQLITE = DATABASE_URL.startswith("sqlite")

COOKIE_NAME = "nengkao_sid"
COOKIE_MAX_AGE = 60 * 60 * 24 * 30
COOKIE_SECURE = os.getenv("COOKIE_SECURE", "0").strip().lower() in ("1", "true", "yes", "on")
DAYS_TO_EXAM = 3

# PDF 原件存储目录：默认 backend/storage/pdfs；Docker 通过 PDF_STORAGE_DIR + 持久卷覆盖。
PDF_STORAGE_DIR = os.path.abspath(
    os.getenv("PDF_STORAGE_DIR", os.path.join(os.path.dirname(__file__), "..", "storage", "pdfs"))
)

_MAAS_BASE_NAMES = ("MAAS_BASE_URL", "HUAWEI_MAAS_BASE_URL", "HUAWEI_MAAS_URL", "MAAS_API_URL")
_MAAS_KEY_NAMES = ("MAAS_API_KEY", "HUAWEI_MAAS_API_KEY")
_MAAS_MODEL_NAMES = ("MAAS_MODEL", "HUAWEI_MAAS_MODEL", "MAAS_MODEL_ID")


def _first_env(names) -> str:
    for name in names:
        value = os.getenv(name)
        if value and value.strip():
            return value.strip()
    return ""


def _timeout() -> float:
    try:
        return float(os.getenv("MAAS_TIMEOUT", "60"))
    except ValueError:
        return 60.0


def _max_tokens() -> int:
    try:
        return max(256, int(os.getenv("MAAS_MAX_TOKENS", "2000")))
    except ValueError:
        return 2000


def _reasoning_effort() -> str:
    value = os.getenv("MAAS_REASONING_EFFORT", "low").strip().lower()
    return value if value in ("low", "medium", "high") else "low"


def maas_config() -> dict:
    return {
        "base_url": _first_env(_MAAS_BASE_NAMES),
        "api_key": _first_env(_MAAS_KEY_NAMES),
        "model": _first_env(_MAAS_MODEL_NAMES),
        "timeout": _timeout(),
        "max_tokens": _max_tokens(),
        "reasoning_effort": _reasoning_effort(),
    }


def maas_configured() -> bool:
    cfg = maas_config()
    return bool(cfg["base_url"] and cfg["api_key"] and cfg["model"])


def maas_config_status() -> dict:
    """仅报告配置项是否存在，绝不返回值。"""
    cfg = maas_config()
    return {
        "base_url": bool(cfg["base_url"]),
        "api_key": bool(cfg["api_key"]),
        "model": bool(cfg["model"]),
    }