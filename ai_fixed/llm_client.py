#!/usr/bin/env python3
"""Shared stdlib-only LLM HTTP client with SSRF, redirect, proxy, and model-name guards.

Unified transport layer used by both `ai_fixed/evaluator.py` and `ab_eval.py`.
Supports OpenAI, DeepSeek, OpenAI-compatible, Anthropic, and Gemini endpoints
with zero external dependencies.
"""

from __future__ import annotations

import http.client
import ipaddress
import json
import os
import re
import socket
import ssl
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Dict, List, Optional, Tuple

LOCAL_HTTP_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})
_MODEL_NAME_RE = re.compile(r"^[A-Za-z0-9._:/-]{1,128}$")
_GEMINI_MODEL_NAME_RE = re.compile(r"^[A-Za-z0-9._-]{1,128}$")
_NONSTD_IPV4_RE = re.compile(r"^(?:0x[0-9a-f]+|\d+)(?:\.(?:0x[0-9a-f]+|\d+)){0,3}$")
MAX_RESPONSE_BYTES = 10 * 1024 * 1024  # 10 MiB hard cap on LLM HTTP responses

DEFAULT_ENDPOINTS: Dict[str, Tuple[str, str]] = {
    "openai": ("https://api.openai.com/v1/chat/completions", "OPENAI_API_KEY"),
    "deepseek": ("https://api.deepseek.com/v1/chat/completions", "DEEPSEEK_API_KEY"),
    "openai_compatible": ("http://127.0.0.1:11434/v1/chat/completions", "OPENAI_API_KEY"),
    "anthropic": ("https://api.anthropic.com/v1/messages", "ANTHROPIC_API_KEY"),
    "gemini": ("https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent", "GEMINI_API_KEY"),
}


class _NoRedirectHandler(urllib.request.HTTPRedirectHandler):
    """Block HTTP 3xx redirects to prevent SSRF bypass of validate_url."""

    def redirect_request(self, req: Any, fp: Any, code: int, msg: str, headers: Any, newurl: str) -> Any:
        raise ValueError(f"拒绝 HTTP 重定向（{code} -> {newurl}），防止 SSRF 绕过")


def _is_blocked_ip(ip_obj: Any, allow_loopback: bool = True) -> bool:
    ip = getattr(ip_obj, "ipv4_mapped", None) or ip_obj
    if ip.is_loopback:
        return not allow_loopback
    return bool(not ip.is_global or ip.is_reserved or ip.is_multicast or ip.is_unspecified)


def validate_url(url: str) -> str:
    """Validate target endpoint URL against scheme and private/metadata/non-standard IP SSRF."""
    parsed = urllib.parse.urlparse(url)
    host = (parsed.hostname or "").lower()
    if not host:
        raise ValueError(f"非法或非安全 URL（缺少主机名）: {url}")
    if parsed.scheme == "http" and host not in LOCAL_HTTP_HOSTS:
        raise ValueError(f"非法或非安全 URL（仅允许 https:// 或本机环回 http://localhost|127.0.0.1）: {url}")
    if parsed.scheme not in {"https", "http"}:
        raise ValueError(f"非法或非安全 URL（仅允许 https:// 或本机环回 http://localhost|127.0.0.1）: {url}")
    bare_host = host.split("%", 1)[0].rstrip(".")
    if not bare_host:
        raise ValueError(f"非法或非安全 URL（空主机名）: {url}")
    try:
        ip = ipaddress.ip_address(bare_host)
    except ValueError:
        ip = None
    if ip is not None:
        if _is_blocked_ip(ip, allow_loopback=True):
            raise ValueError(f"拒绝非公网/云元数据/保留段 IP 地址（防 SSRF）: {url}")
    elif _NONSTD_IPV4_RE.match(bare_host):
        raise ValueError(f"拒绝非标准数字/十六进制/缩略 IPv4 字面量（防 SSRF）: {url}")
    return url


def check_resolved_host_ips(url: str) -> List[str]:
    """Verify DNS resolution does not map an external hostname onto loopback or blocked IPs (fail-closed).

    Returns the deduplicated list of validated IP strings for transport-time IP pinning.
    """
    parsed = urllib.parse.urlparse(url)
    host = (parsed.hostname or "").lower().rstrip(".")
    if not host or host in LOCAL_HTTP_HOSTS:
        return []
    try:
        infos = socket.getaddrinfo(host, parsed.port or (443 if parsed.scheme == "https" else 80), type=socket.SOCK_STREAM)
    except OSError as exc:
        raise ValueError(f"域名 DNS 解析失败（fail-closed 防 SSRF）: {host} ({exc})") from exc
    if not infos:
        raise ValueError(f"域名 DNS 无解析结果（fail-closed 防 SSRF）: {host}")
    validated: List[str] = []
    seen = set()
    for info in infos:
        addr = info[4][0].split("%", 1)[0]
        try:
            ip = ipaddress.ip_address(addr)
        except ValueError as exc:
            raise ValueError(f"域名解析返回无法识别的地址（fail-closed 防 SSRF）: {addr!r}") from exc
        if _is_blocked_ip(ip, allow_loopback=False):
            raise ValueError(f"域名解析命中非公网/环回/云元数据 IP（{addr}），拒绝请求: {url}")
        if addr not in seen:
            seen.add(addr)
            validated.append(addr)
    return validated


def _make_pinned_opener(pinned_host: str, pinned_ip: str, allow_proxy: bool) -> urllib.request.OpenerDirector:
    """Build a urllib opener whose sockets connect directly to `pinned_ip` (preventing DNS-rebinding TOCTOU)
    while preserving the original `Host` header and TLS SNI `server_hostname`."""

    class _PinnedHTTPConnection(http.client.HTTPConnection):
        def connect(self) -> None:
            self.sock = socket.create_connection((pinned_ip, self.port), self.timeout, self.source_address)
            if self._tunnel_host:
                self._tunnel()

    class _PinnedHTTPSConnection(http.client.HTTPSConnection):
        def connect(self) -> None:
            raw_sock = socket.create_connection((pinned_ip, self.port), self.timeout, self.source_address)
            if self._tunnel_host:
                self.sock = raw_sock
                self._tunnel()
                server_hostname = self._tunnel_host
            else:
                server_hostname = pinned_host
            ctx = getattr(self, "_context", None) or ssl.create_default_context()
            self.sock = ctx.wrap_socket(raw_sock, server_hostname=server_hostname)

    class _PinnedHTTPHandler(urllib.request.HTTPHandler):
        def http_open(self, req: urllib.request.Request) -> Any:
            return self.do_open(_PinnedHTTPConnection, req)

    class _PinnedHTTPSHandler(urllib.request.HTTPSHandler):
        def https_open(self, req: urllib.request.Request) -> Any:
            return self.do_open(_PinnedHTTPSConnection, req, context=self._context)

    handlers: List[Any] = [_NoRedirectHandler(), _PinnedHTTPHandler(), _PinnedHTTPSHandler(context=ssl.create_default_context())]
    if not allow_proxy:
        handlers.append(urllib.request.ProxyHandler({}))
    return urllib.request.build_opener(*handlers)


def _validate_header_value(value: str, field_name: str) -> str:
    """Reject control characters and non-latin-1 values to prevent HTTP header injection."""
    s = str(value)
    if any(ord(ch) < 0x20 or ord(ch) == 0x7F for ch in s):
        raise ValueError(f"非法 HTTP 请求头字段 {field_name}（禁止包含控制字符/换行符）")
    try:
        s.encode("latin-1")
    except UnicodeEncodeError as exc:
        raise ValueError(f"非法 HTTP 请求头字段 {field_name}（含非 Latin-1 字符）") from exc
    return s


def _has_active_proxy(url: str) -> bool:
    scheme = (urllib.parse.urlparse(url).scheme or "").lower()
    proxies = urllib.request.getproxies()
    return bool(proxies.get(scheme) or proxies.get("all"))


def _read_bounded_json(resp: Any, max_bytes: int = MAX_RESPONSE_BYTES) -> Any:
    """Read HTTP response with a strict upper bound and normalized decode/JSON error handling."""
    raw = resp.read(max_bytes + 1)
    if len(raw) > max_bytes:
        raise RuntimeError(f"LLM 响应体超过安全上限（>{max_bytes} 字节），已中止读取")
    try:
        return json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise RuntimeError(f"LLM 响应体非合法 UTF-8 JSON: {exc}") from exc


def validate_model_name(model: str, provider: Optional[str] = None) -> str:
    cleaned = (model or "").strip()
    prov = (provider or "").lower().strip()
    pat = _GEMINI_MODEL_NAME_RE if prov == "gemini" else _MODEL_NAME_RE
    if not cleaned or ".." in cleaned or not pat.match(cleaned):
        raise ValueError(f"非法模型名（存在路径/方法注入风险或含非法字符）: {model!r}")
    return cleaned


def parse_provider_reply(provider: str, data: Any) -> str:
    """Extract assistant text content from normalized provider JSON payload."""
    if not isinstance(data, dict):
        raise RuntimeError("LLM 响应根节点非 JSON 对象")
    prov = provider.lower().strip()
    try:
        if prov in {"openai", "deepseek", "openai_compatible"}:
            content = data["choices"][0]["message"]["content"]
            if not isinstance(content, str):
                raise TypeError("message.content is not str")
            return content
        if prov == "anthropic":
            blocks = data["content"]
            if not isinstance(blocks, list) or not blocks:
                raise TypeError("anthropic content is empty")
            texts = [b["text"] for b in blocks if isinstance(b, dict) and isinstance(b.get("text"), str)]
            if not texts:
                raise TypeError("anthropic content has no text blocks")
            return "".join(texts)
        if prov == "gemini":
            parts = data["candidates"][0]["content"]["parts"]
            if not isinstance(parts, list) or not parts:
                raise TypeError("gemini parts is empty")
            texts = [p["text"] for p in parts if isinstance(p, dict) and isinstance(p.get("text"), str)]
            if not texts:
                raise TypeError("gemini parts has no text")
            return "".join(texts)
    except (KeyError, IndexError, TypeError) as exc:
        raise RuntimeError(f"LLM 响应缺少正文内容（可能触发安全拦截或空候选）: {exc}") from exc
    raise ValueError(f"不支持的 provider: `{provider}`")


def _build_request_spec(
    provider: str,
    model: str,
    user_prompt: str,
    system_prompt: Optional[str] = None,
    base_url: Optional[str] = None,
    api_key: Optional[str] = None,
    temperature: float = 0.1,
    max_tokens: int = 1500,
    user_agent: Optional[str] = None,
) -> Tuple[str, Dict[str, Any], Dict[str, str]]:
    prov = provider.lower().strip()
    if prov not in DEFAULT_ENDPOINTS:
        raise ValueError(f"不支持的 provider: `{provider}`（可选 openai / deepseek / openai_compatible / anthropic / gemini）")
    safe_model = validate_model_name(model, provider=prov)
    default_url, env_var = DEFAULT_ENDPOINTS[prov]
    raw_key = api_key if api_key is not None else os.environ.get(env_var, "")
    key = _validate_header_value(raw_key, "api_key").strip()
    if not key and prov != "openai_compatible":
        raise RuntimeError(f"缺少环境变量 {env_var}")

    raw_url = base_url or (default_url.format(model=safe_model) if prov == "gemini" else default_url)
    url = validate_url(raw_url)
    headers: Dict[str, str] = {"Content-Type": "application/json"}
    if user_agent:
        headers["User-Agent"] = _validate_header_value(user_agent, "User-Agent")

    if prov in {"openai", "deepseek", "openai_compatible"}:
        messages = []
        if system_prompt:
            messages.append({"role": "system", "content": system_prompt})
        messages.append({"role": "user", "content": user_prompt})
        body: Dict[str, Any] = {"model": safe_model, "temperature": temperature, "messages": messages}
        if key:
            headers["Authorization"] = f"Bearer {key}"
    elif prov == "anthropic":
        body = {
            "model": safe_model,
            "max_tokens": max_tokens,
            "temperature": temperature,
            "messages": [{"role": "user", "content": user_prompt}],
        }
        if system_prompt:
            body["system"] = system_prompt
        headers["x-api-key"] = key
        headers["anthropic-version"] = "2023-06-01"
    else:
        body = {
            "contents": [{"parts": [{"text": user_prompt}]}],
            "generationConfig": {"temperature": temperature},
        }
        if system_prompt:
            body["systemInstruction"] = {"parts": [{"text": system_prompt}]}
        headers["x-goog-api-key"] = key
    return url, body, headers


def post_json_with_retry(
    url: str,
    body: Dict[str, Any],
    headers: Dict[str, str],
    timeout: int = 60,
    retries: int = 0,
    allow_proxy: bool = False,
) -> Any:
    """POST JSON payload with SSRF URL+DNS check, no-redirect opener, proxy guard, and retry."""
    validate_url(url)
    for hk, hv in headers.items():
        _validate_header_value(hk, "header_name")
        _validate_header_value(hv, hk)
    req = urllib.request.Request(
        url,
        data=json.dumps(body, ensure_ascii=False).encode("utf-8"),
        headers=headers,
        method="POST",
    )
    handlers: List[Any] = [_NoRedirectHandler()]
    if not allow_proxy:
        handlers.append(urllib.request.ProxyHandler({}))
    default_opener = urllib.request.build_opener(*handlers)
    parsed_host = (urllib.parse.urlparse(url).hostname or "").lower().rstrip(".")
    attempts = max(1, int(retries) + 1)
    for attempt in range(attempts):
        active_opener = default_opener
        if not (allow_proxy and _has_active_proxy(url)):
            validated_ips = check_resolved_host_ips(url)
            if validated_ips and parsed_host:
                active_opener = _make_pinned_opener(parsed_host, validated_ips[0], allow_proxy=allow_proxy)
        try:
            with active_opener.open(req, timeout=timeout) as resp:
                return _read_bounded_json(resp)
        except urllib.error.HTTPError as exc:
            if attempt < attempts - 1 and exc.code in (429, 500, 502, 503, 504):
                time.sleep(1.0 * (2 ** attempt))
                continue
            raise
        except (urllib.error.URLError, TimeoutError):
            if attempt < attempts - 1:
                time.sleep(1.0 * (2 ** attempt))
                continue
            raise
    raise RuntimeError("HTTP 请求未返回响应")


def call_chat_completion(
    provider: str,
    model: str,
    user_prompt: str,
    system_prompt: Optional[str] = None,
    base_url: Optional[str] = None,
    api_key: Optional[str] = None,
    temperature: float = 0.1,
    max_tokens: int = 1500,
    timeout: int = 60,
    retries: int = 0,
    user_agent: Optional[str] = None,
    allow_proxy: bool = False,
) -> Tuple[str, float]:
    """Execute a stateless LLM chat completion and return (reply_text, elapsed_ms)."""
    t0 = time.perf_counter()
    url, body, headers = _build_request_spec(
        provider=provider,
        model=model,
        user_prompt=user_prompt,
        system_prompt=system_prompt,
        base_url=base_url,
        api_key=api_key,
        temperature=temperature,
        max_tokens=max_tokens,
        user_agent=user_agent,
    )
    data = post_json_with_retry(
        url, body, headers, timeout=timeout, retries=retries, allow_proxy=allow_proxy
    )
    text = parse_provider_reply(provider, data)
    elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 1)
    return text, elapsed_ms
