# -*- coding: utf-8 -*-
"""配置读取：.env → 系统环境变量 → 默认值。连接信息统一在这里取，不写死在业务代码里。"""

import os
from pathlib import Path

# 项目根目录：从 src/config.py 往上退 1 级
PROJECT_ROOT = Path(__file__).resolve().parents[1]

# 内置默认值：本机本地开发环境，正式环境用 .env 或环境变量覆盖
_DEFAULTS = {
    # 服务监听
    "APP_HOST": "127.0.0.1",
    "APP_PORT": "8000",
    # 本地 Ollama 对话 / 嵌入服务
    "OLLAMA_HOST": "http://127.0.0.1:11434",
    "CHAT_MODEL": "qwen2.5:3b",
    "EMBED_MODEL": "quentinz/bge-base-zh-v1.5",
    "EMBED_DIM": "768",
    "OLLAMA_TIMEOUT": "60",
    # RAG 检索与记忆召回阈值
    "RAG_TOP_K": "5",
    "RAG_SIMILARITY_THRESHOLD": "0.63",
    "RAG_STRONG_SIMILARITY": "0.65",
    "MEMORY_RECALL_THRESHOLD": "0.55",
    # 只读教务查询超时（秒）
    "EDU_QUERY_TIMEOUT_SECONDS": "3",
    # 人脸识别：权重目录、样张目录与图片限制
    "FACE_MODEL_DIR": "database",
    "FACE_SAMPLE_DIR": "workspace/faces",
    "FACE_CONFIDENCE": "0.5",
    "FACE_MAX_IMAGE_BYTES": "6291456",
    "FACE_MAX_IMAGE_SIDE": "6000",
    "FACE_MAX_IMAGE_PIXELS": "20000000",
    "FACE_SAMPLE_MAX_SIDE": "960",
    # 可选 OpenAI 兼容服务（默认关闭，仍走本地 Ollama；密钥不入库、不进日志）
    "OPENAI_COMPAT_ENABLED": "0",
    "OPENAI_COMPAT_BASE_URL": "",
    "OPENAI_COMPAT_API_KEY": "",
    "OPENAI_COMPAT_MODEL": "",
}

_env_loaded = False

# 运行期固定目录（不读环境变量，避免相对路径漂移）
STATIC_DIR = PROJECT_ROOT / "src" / "views" / "static"
TEMPLATE_DIR = PROJECT_ROOT / "src" / "views" / "templates"
DATA_DIR = PROJECT_ROOT / "data"
OUTPUTS_DIR = PROJECT_ROOT / "outputs"
ACCOUNTS_FILE = DATA_DIR / "accounts.json"
EDU_RECORDS_FILE = DATA_DIR / "edu_records.json"


# 解析 .env：只填充尚未存在的环境变量，忽略空行、注释与非法行
def _load_env_file(path: Path) -> None:
    if not path.is_file():
        return
    try:
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return
    for line in lines:
        text = line.strip()
        if not text or text.startswith("#") or "=" not in text:
            continue
        key, value = text.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


# 首次读取时加载 .env（延迟到真正取值时执行，测试可先设置环境变量）
def _ensure_env() -> None:
    global _env_loaded
    if _env_loaded:
        return
    _env_loaded = True
    _load_env_file(PROJECT_ROOT / ".env")


# 读取字符串配置
def get(key: str, default: str = "") -> str:
    _ensure_env()
    value = os.environ.get(key)
    if value is None or value == "":
        return _DEFAULTS.get(key, default)
    return value


# 读取整数配置，非法值回退默认值
def get_int(key: str, default: int = 0) -> int:
    try:
        return int(str(get(key, str(default))).strip())
    except (TypeError, ValueError):
        return int(default)


# 读取浮点配置，非法值回退默认值
def get_float(key: str, default: float = 0.0) -> float:
    try:
        return float(str(get(key, str(default))).strip())
    except (TypeError, ValueError):
        return float(default)


# 读取布尔配置（1/true/yes/on 视为真）
def get_bool(key: str, default: bool = False) -> bool:
    text = str(get(key, "1" if default else "0")).strip().lower()
    return text in ("1", "true", "yes", "on")


# 服务监听配置
def app_config() -> dict:
    return {
        "host": get("APP_HOST"),
        "port": get_int("APP_PORT", 8000),
    }


# 本地 Ollama 对话 / 嵌入配置
def ollama_config() -> dict:
    return {
        "host": get("OLLAMA_HOST"),
        "chat_model": get("CHAT_MODEL"),
        "embed_model": get("EMBED_MODEL"),
        "embed_dim": max(get_int("EMBED_DIM", 768), 32),
        "timeout": min(max(get_int("OLLAMA_TIMEOUT", 60), 1), 300),
    }


# RAG 检索与记忆召回配置
def rag_config() -> dict:
    return {
        "top_k": min(max(get_int("RAG_TOP_K", 5), 1), 20),
        "similarity_threshold": get_float("RAG_SIMILARITY_THRESHOLD", 0.63),
        "strong_similarity": get_float("RAG_STRONG_SIMILARITY", 0.65),
        "memory_recall_threshold": get_float("MEMORY_RECALL_THRESHOLD", 0.55),
    }


# 只读教务查询配置
def edu_query_config() -> dict:
    return {
        "timeout_seconds": min(max(get_float("EDU_QUERY_TIMEOUT_SECONDS", 3), 0.5), 30),
    }


# 人脸识别配置：目录统一解析到项目根目录下
def face_config() -> dict:
    model_dir = PROJECT_ROOT / get("FACE_MODEL_DIR", "database")
    sample_dir = PROJECT_ROOT / get("FACE_SAMPLE_DIR", "workspace/faces")
    return {
        "model_dir": model_dir,
        "sample_dir": sample_dir,
        "confidence": min(max(get_float("FACE_CONFIDENCE", 0.5), 0.1), 0.99),
        "max_image_bytes": max(get_int("FACE_MAX_IMAGE_BYTES", 6 * 1024 * 1024), 102400),
        "max_image_side": max(get_int("FACE_MAX_IMAGE_SIDE", 6000), 100),
        "max_image_pixels": max(get_int("FACE_MAX_IMAGE_PIXELS", 20_000_000), 100_000),
        "sample_max_side": max(get_int("FACE_SAMPLE_MAX_SIDE", 960), 160),
    }


# 可选 OpenAI 兼容服务：默认关闭；启用时 base_url / api_key / model 由 .env 提供
def openai_compat_config() -> dict:
    return {
        "enabled": get_bool("OPENAI_COMPAT_ENABLED", False),
        "base_url": get("OPENAI_COMPAT_BASE_URL").strip().rstrip("/"),
        "api_key": get("OPENAI_COMPAT_API_KEY").strip(),
        "model": get("OPENAI_COMPAT_MODEL").strip(),
    }


# 页面路由（与 templates 文件名对应）
PAGES = {
    "login": "/login",
    "home": "/",
    "prompts": "/prompts",
    "dashboard": "/dashboard",
}
