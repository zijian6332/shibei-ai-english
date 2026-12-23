"""One local OpenAI-compatible configuration for the desktop and scheduled jobs."""

import base64
import ctypes
import ipaddress
import json
import os
from pathlib import Path
import tempfile
import threading
from urllib.parse import urlsplit, urlunsplit

import requests


LOCK = threading.RLock()
PROTOCOLS = ("auto", "deepseek", "qwen", "vllm", "standard")


def settings_path(root):
    return Path(os.environ.get("SHIBEI_LLM_SETTINGS", Path(root) / "config/llm.local.json"))


def _legacy(root):
    return json.loads((Path(root) / "config/daily.json").read_text(encoding="utf-8-sig"))["ai"]


def _secure(value, decrypt=False):
    """Windows DPAPI with current-user scope. Never store an unencrypted API key."""
    from ctypes import wintypes

    class Blob(ctypes.Structure):
        _fields_ = [("size", wintypes.DWORD), ("data", ctypes.POINTER(ctypes.c_ubyte))]

    raw = base64.b64decode(value) if decrypt else value.encode("utf-8")
    buffer = (ctypes.c_ubyte * len(raw)).from_buffer_copy(raw)
    source, dest = Blob(len(raw), buffer), Blob()
    crypt = ctypes.WinDLL("crypt32", use_last_error=True)
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.LocalFree.argtypes = [ctypes.c_void_p]
    kernel.LocalFree.restype = ctypes.c_void_p
    method = crypt.CryptUnprotectData if decrypt else crypt.CryptProtectData
    if not method(ctypes.byref(source), None, None, None, None, 1, ctypes.byref(dest)):
        raise ValueError("Windows 无法读取或保存密钥，请重新填写。")
    try:
        result = ctypes.string_at(dest.data, dest.size)
        return result.decode("utf-8") if decrypt else base64.b64encode(result).decode("ascii")
    finally:
        kernel.LocalFree(dest.data)


def _load(root, legacy=None):
    path = settings_path(root)
    if path.exists():
        cfg = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(cfg, dict) or not all(isinstance(cfg.get(name), str) for name in ("endpoint", "model")):
            raise ValueError("自定义模型配置有误。")
        # An environment key may be retained only for its original endpoint.
        key = _secure(cfg["protected_key"], True) if cfg.get("protected_key") else os.getenv(cfg.get("key_env", ""), "")
        return cfg, key, True
    cfg = _legacy(root) if legacy is None else legacy
    return cfg, os.getenv(cfg["key_env"], ""), False


def current(root, legacy=None):
    cfg, key, _ = _load(root, legacy)
    return cfg, key


def available(cfg, key):
    return cfg.get("enabled") and (bool(key) or cfg.get("keyless") is True)


def headers(key):
    return {"Authorization": "Bearer " + key} if key else {}


def resolved_protocol(cfg):
    if "protocol" not in cfg:
        return "deepseek"
    protocol = cfg["protocol"]
    host = urlsplit(cfg["endpoint"]).hostname or ""
    if protocol == "auto":
        if host == "deepseek.com" or host.endswith(".deepseek.com"):
            protocol = "deepseek"
        elif host == "aliyuncs.com" or host.endswith(".aliyuncs.com"):
            protocol = "qwen"
        else:
            protocol = "standard"
    return protocol


def thinking(cfg):
    protocol = resolved_protocol(cfg)
    enabled = cfg.get("thinking", False)
    if protocol == "deepseek":
        return {"thinking": {"type": "enabled" if enabled else "disabled"}}
    if protocol == "qwen":
        return {"enable_thinking": enabled}
    if protocol == "vllm":
        return {"chat_template_kwargs": {"enable_thinking": enabled}}
    return {}


def cache_scope(root, cfg):
    if "protocol" not in cfg:
        return None
    legacy = _legacy(root)
    if cfg["endpoint"] == endpoint(legacy["endpoint"]) and cfg["model"] == legacy["model"] and thinking(cfg) == thinking(legacy):
        return None
    return [cfg["endpoint"], thinking(cfg)]


def public(root):
    path = settings_path(root)
    try:
        cfg, key, custom = _load(root)
        problem = ""
    except (ValueError, OSError):
        if not path.exists():
            raise
        # A corrupt settings file or a key from another Windows user should
        # remain recoverable through the UI.
        try:
            cfg = json.loads(path.read_text(encoding="utf-8"))
            if not isinstance(cfg, dict) or not all(isinstance(cfg.get(name), str) for name in ("endpoint", "model")):
                cfg = _legacy(root)
        except (ValueError, OSError):
            cfg = _legacy(root)
        key, custom = "", True
        problem = "无法读取自定义配置或密钥，请重新填写或恢复原配置。"
    return dict(endpoint=cfg["endpoint"], model=cfg["model"], enabled=bool(cfg.get("enabled")),
                has_key=bool(key), keyless=bool(cfg.get("keyless")), protocol=cfg.get("protocol", "auto"),
                thinking=bool(cfg.get("thinking")), custom=custom, problem=problem)


def endpoint(value):
    if not isinstance(value, str) or len(value) > 600:
        raise ValueError("请输入有效的 API 地址。")
    parts = urlsplit(value.strip())
    if parts.username or parts.password or parts.query or parts.fragment or not parts.hostname:
        raise ValueError("API 地址应为服务地址或 chat/completions 接口。")
    if parts.scheme == "http":
        try:
            local = ipaddress.ip_address(parts.hostname).is_private
        except ValueError:
            local = parts.hostname == "localhost"
        if not local:
            raise ValueError("公网 API 请使用 HTTPS，本地服务可使用 HTTP。")
    elif parts.scheme != "https":
        raise ValueError("API 地址需要以 https:// 或 http:// 开头。")
    path = parts.path.rstrip("/")
    if not path.endswith("/chat/completions"):
        path += "/chat/completions"
    return urlunsplit((parts.scheme, parts.netloc, path, "", ""))


def _prepare(root, values):
    address = endpoint(values.get("endpoint"))
    model = values.get("model", "")
    model = model.strip() if isinstance(model, str) else ""
    if not model or len(model) > 200:
        raise ValueError("请输入模型名称。")
    protocol = values.get("protocol", "auto")
    if protocol not in PROTOCOLS:
        raise ValueError("请选择接口类型。")
    cfg = dict(endpoint=address, model=model, enabled=values.get("enabled") is True,
               protocol=protocol, thinking=values.get("thinking") is True)
    method = values.get("credential")
    if method == "keep":
        old, old_key, _ = _load(root)
        if address != endpoint(old["endpoint"]):
            raise ValueError("更改 API 地址后，请填写该服务的密钥，或选择无需密钥。")
        if old.get("protected_key"):
            cfg["protected_key"] = old["protected_key"]
        if old.get("key_env"):
            cfg["key_env"] = old["key_env"]
        cfg["keyless"] = bool(old.get("keyless"))
        key = old_key
    elif method == "new":
        key = values.get("key", "")
        key = key.strip() if isinstance(key, str) else ""
        if not key or len(key) > 4096 or "\r" in key or "\n" in key:
            raise ValueError("请输入有效的 API Key。")
        cfg["protected_key"] = _secure(key)
    elif method == "none":
        cfg["keyless"] = True
        key = ""
    else:
        raise ValueError("请选择密钥使用方式。")
    if cfg["enabled"] and not available(cfg, key):
        raise ValueError("当前密钥不可用，请填写密钥或选择无需密钥。")
    return cfg, key


def dispatch(root, values):
    op = values.get("op")
    with LOCK:
        if op == "status":
            return public(root)
        if op == "reset":
            settings_path(root).unlink(missing_ok=True)
            return public(root)
        if op not in ("save", "test"):
            raise ValueError("未知的模型设置操作。")
        cfg, key = _prepare(root, values)
        if op == "save":
            path = settings_path(root)
            path.parent.mkdir(parents=True, exist_ok=True)
            with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent,
                                             delete=False) as file:
                temp = Path(file.name)
                json.dump(cfg, file, ensure_ascii=False, indent=2)
            try:
                os.replace(temp, path)
            finally:
                temp.unlink(missing_ok=True)
            return public(root)
    # The connectivity check sends a short synthetic message and never saves settings.
    try:
        result = requests.post(cfg["endpoint"], headers=headers(key), timeout=(8, 25),
                               allow_redirects=False, json={
                                   "model": cfg["model"], "messages": [
                                       {"role": "user", "content": "Reply with the word OK."}],
                                   "max_tokens": 128, **thinking(cfg)})
        if not result.ok or result.is_redirect:
            raise ValueError(f"连接测试失败（HTTP {result.status_code}），请检查地址、模型和密钥。")
        content = result.json()["choices"][0]["message"].get("content")
        if not isinstance(content, str) or not content.strip():
            raise ValueError("服务已连接，但没有返回可用的文本。")
    except requests.RequestException:
        raise ValueError("连接失败，请检查模型服务或网络。") from None
    except (KeyError, IndexError, TypeError):
        raise ValueError("服务响应不符合 Chat Completions 格式。") from None
    return {"ok": True}
