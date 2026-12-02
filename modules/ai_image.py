# -*- coding: utf-8 -*-
"""글에 어울리는 AI 이미지 한 장 만들기 (v4.1, 선택 기능).

사용자가 가진 제미나이 API 키로 이미지 생성 모델을 부른다.
- Gemini 이미지 모델(...-image): generateContent + responseModalities ["TEXT", "IMAGE"]
- Imagen(...imagen...): :predict
키에 어떤 모델이 열려 있는지 먼저 물어보고, 되는 모델로만 시도한다.
안 되면 AiImageError 로 알리고, 화면은 무료 사진으로 대신 채운다.

표준 라이브러리만 쓴다.
"""
from __future__ import annotations

import base64
import json
import re
import urllib.error
import urllib.parse
import urllib.request

from . import gemini

API_ROOT = gemini.API_ROOT
TIMEOUT = 120

# 이 이름이 들어간 모델만 이미지 생성용으로 본다.
IMAGE_MODEL_HINTS = ("image", "imagen")
# 있으면 이 순서로 먼저 시도한다. (없으면 키에 열린 모델 중에서 고른다)
PREFERRED_MODELS = (
    "gemini-3.8-flash-image",
    "gemini-3.5-flash-image",
    "gemini-2.5-flash-image",
    "imagen-4.0-generate-001",
    "imagen-4.0-fast-generate-001",
    "imagen-4.0-ultra-generate-001",
    "imagen-3.0-generate-002",
)
NEGATIVE = "text, letters, words, watermark, logo, brand name, blurry, deformed hands, extra fingers"


class AiImageError(Exception):
    def __init__(self, message: str, code: str = "", status: int = 0):
        super().__init__(message)
        self.message = message
        self.code = code
        self.status = status


def _headers(api_key: str) -> dict:
    return {"Content-Type": "application/json; charset=utf-8", "x-goog-api-key": api_key}


def _post(url: str, api_key: str, payload: dict, timeout: int) -> dict:
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(url, data=body, headers=_headers(api_key), method="POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as exc:
        text = exc.read().decode("utf-8", "replace")
        raise AiImageError(gemini.friendly_error(exc.code, text), _code_for(exc.code), exc.code) from exc
    except urllib.error.URLError as exc:
        raise AiImageError("구글에 연결하지 못했어요. 인터넷 연결을 확인해 주세요.", "network") from exc
    except TimeoutError as exc:
        raise AiImageError("이미지를 만드는 데 시간이 너무 오래 걸려요. 한 번 더 눌러 주세요.",
                           "timeout") from exc
    try:
        data = json.loads(raw)
    except ValueError:
        raise AiImageError("이미지 응답을 해석하지 못했어요.", "parse") from None
    if not isinstance(data, dict):
        raise AiImageError("이미지 응답을 해석하지 못했어요.", "parse")
    return data


def _code_for(status: int) -> str:
    if status in (401, 403):
        return "no_key"
    if status == 429:
        return "quota"
    if status == 404:
        return "no_model"
    return "ai_failed"


def list_image_models(api_key: str, timeout: int = 20) -> list[str]:
    """이 키로 부를 수 있는 모델 이름을 모두 받아 이미지용만 골라 돌려준다."""
    if not api_key:
        raise AiImageError("AI 이미지는 제미나이 API 키가 있어야 만들 수 있어요.", "no_key")
    req = urllib.request.Request(API_ROOT + "/models?pageSize=200",
                                 headers={"x-goog-api-key": api_key}, method="GET")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8", "replace"))
    except urllib.error.HTTPError as exc:
        text = exc.read().decode("utf-8", "replace")
        raise AiImageError(gemini.friendly_error(exc.code, text), _code_for(exc.code), exc.code) from exc
    except urllib.error.URLError as exc:
        raise AiImageError("구글에 연결하지 못했어요. 인터넷 연결을 확인해 주세요.", "network") from exc

    names: list[str] = []
    for item in data.get("models") or []:
        name = str(item.get("name", "")).replace("models/", "")
        if not name:
            continue
        lowered = name.lower()
        if any(hint in lowered for hint in IMAGE_MODEL_HINTS) and "embedding" not in lowered:
            names.append(name)
    return names


def choose_models(api_key: str, model: str = "") -> list[str]:
    names = list_image_models(api_key)
    if model and model in names:
        return [model] + [name for name in names if name != model]
    ordered = [name for name in PREFERRED_MODELS if name in names]
    rest = [name for name in names if name not in ordered
            and any(hint in name.lower() for hint in IMAGE_MODEL_HINTS)]
    return ordered + rest


def build_prompt(scene: str, title: str = "") -> str:
    """장면 설명을 이미지 모델이 잘 알아듣는 영어 지시문으로 만든다."""
    subject = re.sub(r"\s+", " ", str(scene or "")).strip()[:200]
    context = re.sub(r"\s+", " ", str(title or "")).strip()[:120]
    parts = ["A natural lifestyle photograph for a Korean mom's blog post."]
    if subject:
        parts.append("Scene: %s." % subject)
    if context:
        parts.append("Article topic: %s." % context)
    parts.append("Soft daylight from a window, warm calm tone, real home in Korea, "
                 "shallow depth of field, tidy and cosy, editorial photo, square 1:1 framing.")
    parts.append("If a person appears, show only hands or from behind; no close-up of faces.")
    parts.append("No text, no letters, no watermark, no logo, no brand names.")
    return " ".join(parts)


def _pick_inline(parts) -> tuple[str, str]:
    for part in parts or []:
        if not isinstance(part, dict):
            continue
        inline = part.get("inlineData") or part.get("inline_data") or {}
        data = inline.get("data") if isinstance(inline, dict) else ""
        mime = (inline.get("mimeType") or inline.get("mime_type") or "image/png") if isinstance(inline, dict) else "image/png"
        if isinstance(data, str) and data.strip():
            return data.strip(), str(mime)
    return "", ""


def _from_predict(data: dict) -> tuple[str, str]:
    for item in data.get("predictions") or []:
        if not isinstance(item, dict):
            continue
        image = item.get("image") if isinstance(item.get("image"), dict) else item
        raw = image.get("bytesBase64Encoded") or image.get("bytes_base64_encoded") or ""
        mime = image.get("mimeType") or image.get("mime_type") or "image/png"
        if isinstance(raw, str) and raw.strip():
            return raw.strip(), str(mime)
    return "", ""


def generate(api_key: str, prompt: str, model: str = "", timeout: int = TIMEOUT) -> dict:
    """이미지 한 장을 만들어 data URL 로 돌려준다."""
    if not str(api_key or "").strip():
        raise AiImageError("AI 이미지는 제미나이 API 키가 있어야 만들 수 있어요. "
                           "설정에서 키를 넣으면 무료 사진 대신 AI 사진도 만들 수 있어요.", "no_key")
    if not str(prompt or "").strip():
        raise AiImageError("어떤 사진을 만들지 알려 주세요.", "bad_request")

    models = choose_models(api_key, model)
    if not models:
        raise AiImageError("이 키로는 이미지 생성 모델을 쓸 수 없어요. 지금은 무료 사진으로 골라 드릴게요.",
                           "no_model")

    last: AiImageError | None = None
    for name in models[:4]:
        try:
            if "imagen" in name.lower():
                payload = {"instances": [{"prompt": prompt}],
                           "parameters": {"sampleCount": 1, "aspectRatio": "1:1",
                                          "negativePrompt": NEGATIVE}}
                data = _post(API_ROOT + "/models/" + urllib.parse.quote(name) + ":predict",
                             api_key, payload, timeout)
                raw, mime = _from_predict(data)
            else:
                payload = {"contents": [{"role": "user", "parts": [{"text": prompt}]}],
                           "generationConfig": {"responseModalities": ["TEXT", "IMAGE"]}}
                data = _post(API_ROOT + "/models/" + urllib.parse.quote(name) + ":generateContent",
                             api_key, payload, timeout)
                candidates = data.get("candidates") or []
                parts = ((candidates[0] or {}).get("content") or {}).get("parts") if candidates else []
                raw, mime = _pick_inline(parts)
            if raw:
                if not re.match(r"^[A-Za-z0-9+/=\s]+$", raw):
                    raw = ""
                else:
                    try:
                        base64.b64decode(raw[:400])
                    except (ValueError, TypeError):
                        raw = ""
            if not raw:
                raise AiImageError("이미지 모델이 그림 대신 글만 돌려줬어요.", "empty", 0)
            mime = mime if mime in ("image/png", "image/jpeg", "image/webp") else "image/png"
            return {"data_url": "data:%s;base64,%s" % (mime, raw), "mime": mime,
                    "model": name, "prompt": prompt}
        except AiImageError as exc:
            last = exc
            if exc.status in (401, 403, 429):
                raise
            continue
    if last is not None:
        if last.code == "empty":
            raise AiImageError("이미지를 만들지 못했어요. 장면 설명을 조금 바꿔 다시 눌러 주세요.",
                               "empty")
        raise last
    raise AiImageError("이미지를 만들지 못했어요. 잠시 뒤 다시 눌러 주세요.", "ai_failed")
