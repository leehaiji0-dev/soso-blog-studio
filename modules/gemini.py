# -*- coding: utf-8 -*-
"""Google Gemini 호출 (표준 라이브러리 urllib 만 사용).

generateContent 엔드포인트를 직접 부른다. 키는 URL 이 아니라 헤더로 보낸다.

v3.0 모델 최신화 메모
- 구글은 2026-09-18 부터 새로 만든 프로젝트에서 2.5 Flash/Pro 를 부를 수 없게 했다.
  (새로 발급한 키로 gemini-2.5-flash 를 부르면 404 NOT_FOUND)
  그래서 기본 모델을 gemini-3.5-flash-lite 로 올리고, 예전 모델이 404 를 내면
  gemini-3.5-flash-lite -> gemini-3.8-flash 순서로 한 번 더 시도한다.
- Gemini 3 부터는 temperature/topP 가 무시되고(훗날에는 오류), 사고(thinking)
  설정도 thinkingBudget 대신 thinkingLevel 을 쓴다. 모델 세대에 맞춰 요청을 만든다.
  (gemini-3.8-flash 는 thinkingLevel 'minimal' 을 지원하지 않아 'low' 를 쓴다)
"""
from __future__ import annotations

import json
import re
import urllib.error
import urllib.parse
import urllib.request

from . import scraper

API_ROOT = "https://generativelanguage.googleapis.com/v1beta"

DEFAULT_MODEL = "gemini-3.5-flash-lite"
# 예전 설정(2.5 등)이 404 를 내면 이 순서로 다시 시도한다.
FALLBACK_MODELS = ("gemini-3.5-flash-lite", "gemini-3.8-flash")

MODELS = [
    {"id": "gemini-3.5-flash-lite",
     "label": "제미나이 3.5 플래시 라이트 (추천 · 가장 빠르고 무료 한도 넉넉)"},
    {"id": "gemini-3.8-flash", "label": "제미나이 3.8 플래시 (품질 우선 · 최신)"},
    {"id": "gemini-3.6-flash", "label": "제미나이 3.6 플래시 (중간)"},
    {"id": "gemini-2.5-flash-lite", "label": "제미나이 2.5 플래시 라이트 (예전에 만든 키를 쓸 때만)"},
    {"id": "gemini-2.5-flash", "label": "제미나이 2.5 플래시 (예전 키 전용 · 2026-12-01부터 자동으로 3.5 라이트)"},
]

# 설정에 남아 있을 수 있는 예전 모델 이름 -> 지금 쓸 수 있는 모델
LEGACY_MODELS = {
    "gemini-2.5-flash": "gemini-3.5-flash-lite",   # 구글도 2026-12-01부터 이리로 자동 연결한다
    "gemini-2.5-pro": "gemini-3.8-flash",         # 구글도 2026-12-01부터 이리로 자동 연결한다
    "gemini-2.0-flash": "gemini-3.5-flash-lite",
    "gemini-3.5-flash": "gemini-3.6-flash",
    "gemini-3.7-flash": "gemini-3.8-flash",
    "gemini-3-flash-preview": "gemini-3.6-flash",
    "gemini-3-pro-preview": "gemini-3.8-flash",
}

MAX_IMAGES = 10
IMAGE_MIMES = ("image/jpeg", "image/png", "image/webp")
MAX_IMAGE_BYTES = 4_000_000

# 사고(thinking) 토큰도 출력 한도에 들어가므로 3.x·pro 모델은 넉넉히 잡는다.
MIN_OUTPUT_TOKENS_THINKING = 16384


class GeminiError(Exception):
    def __init__(self, message: str, status: int = 0):
        super().__init__(message)
        self.message = message
        self.status = status


_MODEL_IDS = tuple(m["id"] for m in MODELS)
_VERSION_RE = re.compile(r"^gemini-(\d+)(?:\.(\d+))?")


def normalize_model(model: str) -> str:
    """설정에 남아 있는 모델 이름을 지금 쓸 수 있는 이름으로 맞춘다."""
    name = str(model or "").strip()
    if not name:
        return DEFAULT_MODEL
    if name in _MODEL_IDS:
        return name
    if name in LEGACY_MODELS:
        return LEGACY_MODELS[name]
    return DEFAULT_MODEL


def is_known_model(model: str) -> bool:
    return str(model or "").strip() in _MODEL_IDS


def _version(name: str) -> float:
    match = _VERSION_RE.match(name or "")
    if not match:
        return 0.0
    major = int(match.group(1))
    minor = int(match.group(2) or 0)
    return major + minor / 100.0


def _kind(name: str) -> str:
    """flash-lite / flash / pro 만 글쓰기용 후보로 본다 (이미지·음성 모델 제외)."""
    for kind in ("flash-lite", "flash", "pro"):
        if name.endswith("-" + kind):
            return kind
    return ""


def recommend_model(names: list[str] | None) -> str:
    """models.list 결과에서 우리 용도에 가장 좋은 모델을 고른다.

    무료 한도가 넉넉한 flash-lite 를 가장 먼저 보고, 없으면 flash, 그다음 pro.
    같은 종류면 버전이 높은 쪽(3.8 > 3.5 > 3.1).
    """
    usable = [n for n in (names or []) if n.startswith("gemini-") and _kind(n)]
    for kind in ("flash-lite", "flash", "pro"):
        group = [n for n in usable if _kind(n) == kind]
        if group:
            return max(group, key=lambda n: (_version(n), n))
    return ""


def build_parts(prompt: str, images: list[dict] | None = None) -> list[dict]:
    """텍스트 프롬프트 뒤에 사진(inline_data) 파트를 붙인다.

    images: [{"mime_type": "image/jpeg", "data": "<base64>"}]
    """
    parts: list[dict] = [{"text": prompt or ""}]
    for item in (images or [])[:MAX_IMAGES]:
        if not isinstance(item, dict):
            continue
        mime = str(item.get("mime_type") or item.get("mimeType") or "").strip().lower()
        if mime == "image/jpg":
            mime = "image/jpeg"
        data = item.get("data") if isinstance(item.get("data"), str) else ""
        if not data:
            inline = item.get("inlineData")
            if isinstance(inline, dict) and isinstance(inline.get("data"), str):
                data = inline["data"]
        if mime not in IMAGE_MIMES or not isinstance(data, str) or not data.strip():
            continue
        parts.append({"inline_data": {"mime_type": mime, "data": data.strip()}})
    return parts


def _friendly(status: int, payload: str) -> str:
    detail = ""
    api_status = ""
    try:
        data = json.loads(payload)
        err = data.get("error", {}) if isinstance(data, dict) else {}
        detail = str(err.get("message", ""))[:200]
        api_status = str(err.get("status", ""))
    except ValueError:
        detail = (payload or "")[:160]

    joined = (detail + " " + api_status).lower()
    if "api key not valid" in joined or "api_key_invalid" in joined or status == 401:
        return "API 키가 올바르지 않아요. 설정에서 키를 다시 확인해 주세요."
    if status == 403:
        return "이 키로는 쓸 수 없어요. Google AI Studio 에서 키 상태와 사용 설정을 확인해 주세요."
    if status == 404:
        return ("선택한 모델을 찾을 수 없어요. 설정의 모델을 '%s'로 바꿔 주세요." % DEFAULT_MODEL)
    if status == 429:
        return "무료 사용 한도를 넘었어요. 1분쯤 뒤에 다시 시도해 주세요."
    if status >= 500:
        return "구글 쪽에 일시적인 문제가 있어요. 잠시 뒤 다시 시도해 주세요."
    if status == 400:
        return "요청을 처리하지 못했어요. " + (detail or "입력 내용을 조금 줄여 다시 시도해 주세요.")
    return "제미나이 호출에 실패했어요. (%d) %s" % (status, detail)


def _headers(api_key: str) -> dict:
    return {
        "Content-Type": "application/json; charset=utf-8",
        "x-goog-api-key": api_key,
    }


def model_names(api_key: str, timeout: int = 20) -> list[str]:
    req = urllib.request.Request(API_ROOT + "/models?pageSize=200",
                                 headers=_headers(api_key), method="GET")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8", "replace"))
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", "replace")
        raise GeminiError(_friendly(exc.code, body), exc.code) from exc
    except urllib.error.URLError as exc:
        raise GeminiError("구글에 연결하지 못했어요. 인터넷 연결을 확인해 주세요.") from exc
    names = []
    for item in data.get("models", []) or []:
        name = str(item.get("name", "")).replace("models/", "")
        methods = item.get("supportedGenerationMethods") or []
        if name and (not methods or "generateContent" in methods):
            names.append(name)
    return names


def friendly_error(status: int, payload: str) -> str:
    """HTTP 오류 본문을 사용자에게 보여 줄 말로 바꾼다. (다른 모듈에서도 쓴다)"""
    return _friendly(status, payload)


# ------------------------------------------------------------------ 요청 만들기
def _supports_sampling(model: str) -> bool:
    """gemini-3 부터는 temperature/topP 가 무시되므로 보내지 않는다.

    (문서: 3.6 Flash·3.5 Flash-Lite 부터 sampling parameter 는 폐기,
     앞으로 나올 모델에서는 이 값을 보내면 400 오류)
    """
    return not model.startswith(("gemini-3", "gemini-4"))


def thinking_config(model: str, enabled: bool = True) -> dict | None:
    """모델 세대에 맞는 사고(thinking) 설정. 필요 없으면 None."""
    if not enabled:
        return None
    if model.startswith(("gemini-3", "gemini-4")):
        # 3.8 Flash 부터는 'minimal' 을 지원하지 않아 'low' 를 쓴다. (모두 지원)
        return {"thinkingLevel": "low"}
    if model.startswith("gemini-2.5") and "pro" not in model:
        return {"thinkingBudget": 0}
    # 2.5 Pro 는 사고를 끌 수 없다.
    return None


def _output_limit(model: str, max_tokens: int) -> int:
    if model.startswith(("gemini-3", "gemini-4")) or "pro" in model:
        return max(max_tokens, MIN_OUTPUT_TOKENS_THINKING)
    return max_tokens


def _generation_config(model: str, *, json_mode: bool, temperature: float, max_tokens: int,
                       thinking: bool = True, thinking_override: dict | None = None) -> dict:
    config: dict = {"maxOutputTokens": _output_limit(model, max_tokens)}
    if _supports_sampling(model):
        config["temperature"] = temperature
        config["topP"] = 0.95
    if json_mode:
        config["responseMimeType"] = "application/json"
    thought = thinking_override if thinking_override is not None else thinking_config(model, thinking)
    if thought:
        config["thinkingConfig"] = thought
    return config


def _should_fallback(exc: GeminiError) -> bool:
    """모델이 없을 때만 다른 모델로 다시 시도한다. 한도 초과·키 오류는 그대로 알린다."""
    if exc.status == 404:
        return True
    if exc.status == 400:
        text = (exc.message or "").lower()
        return any(key in text for key in ("not found", "not supported", "unsupported",
                                           "is not available", "invalid model"))
    return False


def _should_retry_without_thinking(exc: GeminiError) -> bool:
    """모델이 thinkingLevel 을 모르면 사고 설정만 빼고 같은 모델로 한 번 더."""
    if exc.status != 400:
        return False
    text = (exc.message or "").lower()
    return "thinking" in text or "unknown name" in text


def _post(api_key: str, model: str, prompt: str, *, json_mode: bool, temperature: float,
          max_tokens: int, timeout: int, images: list[dict] | None,
          tools: list[dict] | None, thinking: bool = True,
          thinking_override: dict | None = None) -> str:
    url = API_ROOT + "/models/" + urllib.parse.quote(model) + ":generateContent"
    generation_config = _generation_config(model, json_mode=json_mode, temperature=temperature,
                                          max_tokens=max_tokens, thinking=thinking,
                                          thinking_override=thinking_override)
    payload = {
        "contents": [{"role": "user", "parts": build_parts(prompt, images)}],
        "generationConfig": generation_config,
        "safetySettings": [
            {"category": "HARM_CATEGORY_HARASSMENT", "threshold": "BLOCK_ONLY_HIGH"},
            {"category": "HARM_CATEGORY_HATE_SPEECH", "threshold": "BLOCK_ONLY_HIGH"},
            {"category": "HARM_CATEGORY_SEXUALLY_EXPLICIT", "threshold": "BLOCK_ONLY_HIGH"},
            {"category": "HARM_CATEGORY_DANGEROUS_CONTENT", "threshold": "BLOCK_ONLY_HIGH"},
        ],
    }
    if tools:
        payload["tools"] = tools
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(url, data=body, headers=_headers(api_key), method="POST")

    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as exc:
        text = exc.read().decode("utf-8", "replace")
        raise GeminiError(_friendly(exc.code, text), exc.code) from exc
    except urllib.error.URLError as exc:
        raise GeminiError("구글에 연결하지 못했어요. 인터넷 연결을 확인해 주세요.") from exc

    try:
        data = json.loads(raw)
    except ValueError:
        raise GeminiError("응답을 해석하지 못했어요. 다시 시도해 주세요.") from None

    global _LAST_SOURCES, _LAST_MODEL
    _LAST_SOURCES = _grounding_sources(data)
    _LAST_MODEL = model

    candidates = data.get("candidates") or []
    if not candidates:
        feedback = (data.get("promptFeedback") or {}).get("blockReason")
        if feedback:
            raise GeminiError("이 내용은 안전 정책에 걸려 생성되지 않았어요. 표현을 조금 바꿔 주세요.")
        raise GeminiError("응답이 비어 있어요. 다시 시도해 주세요.")

    candidate = candidates[0]
    parts = (candidate.get("content") or {}).get("parts") or []
    text = "".join(str(part.get("text", "")) for part in parts if not part.get("thought"))
    finish = candidate.get("finishReason", "")
    if not text.strip():
        if finish == "MAX_TOKENS":
            raise GeminiError("글이 길어져 잘렸어요. 메모를 줄이거나 다시 한 번 눌러 주세요.")
        raise GeminiError("응답이 비어 있어요. 다시 시도해 주세요.")

    global _LAST_FINISH
    _LAST_FINISH = finish
    return text.strip()


def generate(api_key: str, model: str, prompt: str, *, json_mode: bool = False,
             temperature: float = 0.9, max_tokens: int = 8192, timeout: int = 120,
             images: list[dict] | None = None, tools: list[dict] | None = None) -> str:
    if not api_key:
        raise GeminiError("API 키를 먼저 설정해 주세요.", 0)
    requested = normalize_model(model)
    chain = [requested] + [name for name in FALLBACK_MODELS if name != requested]

    last_error: GeminiError | None = None
    for name in chain:
        try:
            return _post(api_key, name, prompt, json_mode=json_mode, temperature=temperature,
                         max_tokens=max_tokens, timeout=timeout, images=images, tools=tools)
        except GeminiError as exc:
            if _should_retry_without_thinking(exc):
                # 이 모델이 사고 설정을 모르면 사고 없이 같은 모델로 한 번 더.
                try:
                    return _post(api_key, name, prompt, json_mode=json_mode,
                                 temperature=temperature, max_tokens=max_tokens,
                                 timeout=timeout, images=images, tools=tools, thinking=False)
                except GeminiError as inner:
                    last_error = inner
                    if not _should_fallback(inner):
                        raise
                    continue
            last_error = exc
            if not _should_fallback(exc):
                raise
    if last_error is not None:
        raise last_error
    raise GeminiError("제미나이 호출에 실패했어요.")


_LAST_FINISH = ""
_LAST_MODEL = ""
_LAST_SOURCES: list[dict] = []


def last_finish_reason() -> str:
    return _LAST_FINISH


def last_model() -> str:
    """마지막으로 실제 응답을 받은 모델 (폴백으로 바뀌었을 수 있다)."""
    return _LAST_MODEL


def clear_last_model() -> None:
    global _LAST_MODEL
    _LAST_MODEL = ""


def last_sources() -> list[dict]:
    """구글 검색 그라운딩으로 찾은 출처 목록."""
    return list(_LAST_SOURCES)


def _grounding_sources(data: dict) -> list[dict]:
    sources: list[dict] = []
    for candidate in data.get("candidates") or []:
        meta = candidate.get("groundingMetadata") or {}
        for chunk in meta.get("groundingChunks") or []:
            web = chunk.get("web") if isinstance(chunk, dict) else None
            if not isinstance(web, dict):
                continue
            uri = str(web.get("uri", "")).strip()
            title = str(web.get("title", "")).strip()
            if uri and all(item["uri"] != uri for item in sources):
                sources.append({"uri": uri, "title": title[:200]})
            if len(sources) >= 8:
                break
    return sources


def generate_json(api_key: str, model: str, prompt: str, **kwargs) -> dict:
    text = generate(api_key, model, prompt, json_mode=True, **kwargs)
    return load_json(text)


def load_json(text: str) -> dict:
    text = (text or "").strip()
    if text.startswith("```"):
        text = text.strip("`")
        if text.lower().startswith("json"):
            text = text[4:]
    try:
        data = json.loads(text)
        if isinstance(data, dict):
            return data
    except ValueError:
        pass

    start = text.find("{")
    end = text.rfind("}")
    if start >= 0 and end > start:
        chunk = text[start:end + 1]
        try:
            data = json.loads(chunk)
            if isinstance(data, dict):
                return data
        except ValueError:
            pass
    raise GeminiError("생성 결과를 정리하지 못했어요. 한 번 더 눌러 주세요.")


def test_connection(api_key: str, model: str = "") -> dict:
    """키가 살아 있는지 보고, 이 키로 실제 쓸 수 있는 모델을 추천한다."""
    if not api_key:
        raise GeminiError("API 키를 먼저 넣어 주세요.")
    names = model_names(api_key)
    target = normalize_model(model)
    recommended = recommend_model(names)
    catalog = [m for m in MODELS if m["id"] in names]
    result = {
        "model": target,
        "available": target in names,
        "recommended": recommended,
        "catalog": catalog,
        "count": len(names),
    }
    if not names:
        result["message"] = "키는 살아 있는데 이 키로 부를 수 있는 모델이 없어요. 키 사용 설정을 확인해 주세요."
        return result
    if result["available"]:
        message = "연결됐어요. '%s' 모델을 쓸 수 있어요." % target
        if recommended and recommended != target:
            message += " 더 새 모델 '%s'도 쓸 수 있어요." % recommended
        result["message"] = message + " (사용 가능한 모델 %d개)" % len(names)
        return result
    sample = ", ".join(names[:5])
    if recommended:
        result["message"] = ("키는 살아 있는데 '%s' 모델은 이 키에서 쓸 수 없어요. "
                             "'%s'를 추천해요. (사용 가능: %s)" % (target, recommended, sample))
    else:
        result["message"] = ("키는 살아 있는데 '%s' 모델이 목록에 없어요. 사용 가능: %s"
                             % (target, sample))
    return result
