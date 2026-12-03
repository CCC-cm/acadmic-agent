# -*- coding: utf-8 -*-
"""OpenAI 兼容对话引擎：.env 启用 OPENAI_COMPAT_ENABLED=1 时接入问答链路；urllib 请求，统一返回 (ok, data, msg)，密钥不写死、不落库。"""

import json
import urllib.error
import urllib.request

PROBE_TIMEOUT = 15
CHAT_TIMEOUT = 60
EMBED_TIMEOUT = 60


def _endpoint(base_url: str, path: str) -> str:
    base = (base_url or "").strip().rstrip("/")
    if not base:
        return ""
    return f"{base}/{path.lstrip('/')}"


def _error_text(error: urllib.error.URLError) -> str:
    try:
        text = error.read().decode("utf-8", "replace").strip()  # type: ignore[attr-defined]
    except Exception:
        return str(error)
    return text[:300] or str(error)


def _request(url: str, api_key: str, payload=None, timeout: int = PROBE_TIMEOUT):
    headers = {"Authorization": f"Bearer {api_key or ''}", "Accept": "application/json"}
    data = None
    if payload is not None:
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        headers["Content-Type"] = "application/json; charset=UTF-8"
    request = urllib.request.Request(
        url, data=data, headers=headers, method="POST" if data else "GET"
    )
    with urllib.request.urlopen(request, timeout=timeout) as response:
        body = response.read().decode("utf-8", "replace")
    return json.loads(body)


class CompatEngine:
    """OpenAI 范式兼容服务客户端，供本地 Ollama 与外部兼容服务之间切换。"""

    @staticmethod
    def chat(base_url: str, api_key: str, model_name: str, messages,
             temperature: float = 0.3, timeout: int = CHAT_TIMEOUT):
        """对话调用：返回 (是否成功, 回复正文, usage 字典, 提示信息)。"""
        url = _endpoint(base_url, "chat/completions")
        if not url:
            return False, "", {}, "模型服务地址不能为空"
        if not model_name:
            return False, "", {}, "模型标识不能为空"
        payload = {"model": model_name, "messages": messages,
                   "temperature": temperature, "stream": False}
        try:
            body = _request(url, api_key, payload, timeout)
        except urllib.error.HTTPError as error:
            return False, "", {}, f"服务返回 HTTP {error.code}：{_error_text(error)}"
        except urllib.error.URLError as error:
            return False, "", {}, f"无法连接模型服务：{error.reason}"
        except (TimeoutError, ValueError) as error:
            return False, "", {}, f"响应解析失败：{error}"

        choices = body.get("choices") if isinstance(body, dict) else None
        content = ""
        if isinstance(choices, list) and choices:
            message = choices[0].get("message") if isinstance(choices[0], dict) else None
            if isinstance(message, dict):
                content = (message.get("content") or "").strip()
        if not content:
            return False, "", {}, "模型未返回内容"
        usage = body.get("usage") or {}
        return True, content, usage if isinstance(usage, dict) else {}, ""

    @staticmethod
    def embed(base_url: str, api_key: str, model_name: str, texts,
              timeout: int = EMBED_TIMEOUT):
        """文本向量化：返回 (是否成功, 向量列表, 提示信息)。"""
        url = _endpoint(base_url, "embeddings")
        if not url:
            return False, [], "模型服务地址不能为空"
        if not model_name:
            return False, [], "模型标识不能为空"
        inputs = [str(item or "") for item in (texts or []) if str(item or "").strip()]
        if not inputs:
            return False, [], "待向量化文本不能为空"
        payload = {"model": model_name, "input": inputs}
        try:
            body = _request(url, api_key, payload, timeout)
        except urllib.error.HTTPError as error:
            return False, [], f"服务返回 HTTP {error.code}：{_error_text(error)}"
        except urllib.error.URLError as error:
            return False, [], f"无法连接模型服务：{error.reason}"
        except (TimeoutError, ValueError) as error:
            return False, [], f"响应解析失败：{error}"

        data = body.get("data") if isinstance(body, dict) else None
        if not isinstance(data, list) or len(data) != len(inputs):
            return False, [], "服务返回结构不是 OpenAI 范式的向量列表"
        vectors = []
        for item in data:
            vector = item.get("embedding") if isinstance(item, dict) else None
            if not isinstance(vector, list) or not vector:
                return False, [], "服务返回的向量为空"
            try:
                vectors.append([float(value) for value in vector])
            except (TypeError, ValueError):
                return False, [], "服务返回的向量格式不正确"
        return True, vectors, ""
