# -*- coding: utf-8 -*-
"""내 말투 학습함 - 예시 글 저장과 스타일 가이드.

data/style_examples.json 한 파일에 예시 글 목록과 말투 특징 요약을 함께 둔다.

    {
      "version": 2,
      "examples": [{"id": "...", "title": "...", "body": "...", "note": "",
                    "source": "write|link|photo", "source_url": "",
                    "photo_count": 0, "layout": "",
                    "active": true, "created_at": "...", "updated_at": "..."}],
      "style_guide": {"guide": {...}, "text": "...", "updated_at": "...",
                      "model": "...", "count": 3}
    }

예시 글은 세 가지 방법으로 들어온다.
- write : 사용자가 직접 쓴 글, 또는 원고 결과에서 [예시 글로 저장]한 글
- link  : 블로그·웹 글 주소(URL)에서 제목·본문·사진 배치를 읽어 온 글
- photo : 블로그 캡처·리뷰 사진을 제미나이가 읽어 텍스트로 옮긴 글

layout 에는 '사진 4장 · 글 문단 9개 · 사진은 2, 5, 7번째 문단 뒤'처럼
글의 구성(사진 배치 리듬)이 들어간다. 원고를 쓸 때 이 구성도 함께 참고한다.

v1 파일(예전 형식)은 그대로 읽는다. 없는 항목은 source=write, 나머지 빈 값으로 채운다.
"""
from __future__ import annotations

import json
import os
import random
import re
import string
from pathlib import Path

from . import storage

STORE_VERSION = 2
MAX_EXAMPLES = 60
MAX_TITLE = 200
MAX_BODY = 30000
MAX_NOTE = 300
MAX_LAYOUT = 1400
MAX_SOURCE_URL = 2000
SOURCES = ("write", "link", "photo")
# 프롬프트에 넣는 예시 글 수와 글마다 넣는 글자 수 (원고 품질과 요청 크기의 균형)
PROMPT_MAX_EXAMPLES = 5
PROMPT_CHARS_EACH = 1400

_ID_RE = re.compile(r"^[A-Za-z0-9_-]{4,48}$")


def _path() -> Path:
    # 시험에서 storage.DATA_DIR 를 임시 폴더로 바꾸므로 호출할 때마다 만든다.
    return Path(storage.DATA_DIR) / "style_examples.json"


def _now() -> str:
    return storage.now_iso()


def _new_id() -> str:
    stamp = storage.datetime.now().strftime("%Y%m%d%H%M%S")
    tail = "".join(random.choice(string.ascii_lowercase + string.digits) for _ in range(4))
    return "e" + stamp + tail


def _clean_text(value, limit: int) -> str:
    if not isinstance(value, str):
        return ""
    return value.replace("\r\n", "\n").replace("\r", "\n")[:limit]


def _clean_source(value) -> str:
    source = str(value or "").strip().lower()
    return source if source in SOURCES else "write"


def _clean_count(value) -> int:
    try:
        number = int(value or 0)
    except (TypeError, ValueError):
        return 0
    return max(0, min(30, number))


def _clean_example(raw: dict) -> dict | None:
    if not isinstance(raw, dict):
        return None
    example_id = str(raw.get("id") or "").strip()
    if not _ID_RE.match(example_id):
        return None
    body = _clean_text(raw.get("body"), MAX_BODY)
    source = _clean_source(raw.get("source"))
    return {
        "id": example_id,
        "title": _clean_text(raw.get("title"), MAX_TITLE).strip(),
        "body": body,
        "note": _clean_text(raw.get("note"), MAX_NOTE).strip(),
        "source": source,
        "source_url": _clean_text(raw.get("source_url"), MAX_SOURCE_URL).strip(),
        "photo_count": _clean_count(raw.get("photo_count")) if source == "photo" else 0,
        "layout": _clean_text(raw.get("layout"), MAX_LAYOUT).strip(),
        "active": raw.get("active") is not False,
        "created_at": str(raw.get("created_at") or "")[:40],
        "updated_at": str(raw.get("updated_at") or "")[:40],
    }


def _clean_guide(raw) -> dict:
    if not isinstance(raw, dict):
        return {}
    guide = raw.get("guide") if isinstance(raw.get("guide"), dict) else {}
    cleaned = {
        "one_line": _clean_text(guide.get("one_line"), 400).strip(),
        "traits": [str(x).strip()[:300] for x in (guide.get("traits") or []) if str(x).strip()][:8],
        "sentence_rules": [str(x).strip()[:300] for x in (guide.get("sentence_rules") or [])
                           if str(x).strip()][:6],
        "avoid": [str(x).strip()[:300] for x in (guide.get("avoid") or []) if str(x).strip()][:6],
        "opening": [str(x).strip()[:300] for x in (guide.get("opening") or [])
                    if str(x).strip()][:6],
        "structure": [str(x).strip()[:300] for x in (guide.get("structure") or [])
                      if str(x).strip()][:6],
        "closing": [str(x).strip()[:300] for x in (guide.get("closing") or [])
                    if str(x).strip()][:6],
    }
    text = _clean_text(raw.get("text"), 4000).strip()
    if not text and not any(cleaned.values()):
        return {}
    count = 0
    try:
        count = max(0, int(raw.get("count") or 0))
    except (TypeError, ValueError):
        count = 0
    return {
        "guide": cleaned,
        "text": text,
        "updated_at": str(raw.get("updated_at") or "")[:40],
        "model": _clean_text(raw.get("model"), 80).strip(),
        "count": count,
    }


def load_store() -> dict:
    path = _path()
    store = {"version": STORE_VERSION, "examples": [], "style_guide": {}}
    if not path.exists():
        return store
    try:
        with path.open("r", encoding="utf-8") as fp:
            data = json.load(fp)
    except (OSError, ValueError):
        return store
    if not isinstance(data, dict):
        return store
    examples = []
    seen = set()
    for raw in data.get("examples") or []:
        item = _clean_example(raw)
        if item and item["id"] not in seen:
            seen.add(item["id"])
            examples.append(item)
    store["examples"] = examples[:MAX_EXAMPLES]
    store["style_guide"] = _clean_guide(data.get("style_guide"))
    return store


def _save_store(store: dict) -> dict:
    path = _path()
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "version": STORE_VERSION,
        "examples": store.get("examples") or [],
        "style_guide": store.get("style_guide") or {},
    }
    tmp = path.with_suffix(".json.tmp")
    with tmp.open("w", encoding="utf-8") as fp:
        json.dump(payload, fp, ensure_ascii=False, indent=2)
    os.replace(tmp, path)
    return payload


def _public(item: dict) -> dict:
    out = dict(item)
    out["chars"] = len(item.get("body") or "")
    return out


def public_state() -> dict:
    store = load_store()
    examples = [_public(item) for item in store["examples"]]
    active = [item for item in examples if item["active"]]
    guide = store.get("style_guide") or {}
    by_source = {name: 0 for name in SOURCES}
    for item in examples:
        by_source[item.get("source", "write")] = by_source.get(item.get("source", "write"), 0) + 1
    return {
        "examples": examples,
        "style_guide": guide,
        "counts": {"total": len(examples), "active": len(active), "by_source": by_source},
        "limits": {"max_examples": MAX_EXAMPLES, "max_body": MAX_BODY,
                   "max_photo_count": 5},
    }


def save_example(payload: dict) -> dict:
    """새 예시 글을 넣거나(id 없음) 기존 글을 고친다(id 있음)."""
    if not isinstance(payload, dict):
        raise ValueError("예시 글 형식이 올바르지 않아요.")
    title = _clean_text(payload.get("title"), MAX_TITLE).strip()
    body = _clean_text(payload.get("body"), MAX_BODY).strip()
    note = _clean_text(payload.get("note"), MAX_NOTE).strip()
    example_id = str(payload.get("id") or "").strip()

    if len(body) < 20:
        raise ValueError("예시 글 본문을 20자 이상 넣어 주세요. 내가 쓴 글 그대로가 좋아요.")
    if not title:
        title = body.split("\n", 1)[0].strip()[:60] or "예시 글"

    store = load_store()
    examples = store["examples"]
    now = _now()

    if example_id:
        if not _ID_RE.match(example_id):
            raise ValueError("잘못된 예시 글 번호예요.")
        found = next((item for item in examples if item["id"] == example_id), None)
        if not found:
            raise FileNotFoundError("예시 글을 찾을 수 없어요. 목록을 새로고침해 주세요.")
        found.update({"title": title, "body": body, "note": note, "updated_at": now})
        if "active" in payload:
            found["active"] = payload.get("active") is not False
        # 출처·구성은 넘어온 것만 바꾼다. (직접 고쳐도 링크 출처가 남는다)
        if "source" in payload:
            found["source"] = _clean_source(payload.get("source"))
        if "source_url" in payload:
            found["source_url"] = _clean_text(payload.get("source_url"), MAX_SOURCE_URL).strip()
        if "layout" in payload:
            found["layout"] = _clean_text(payload.get("layout"), MAX_LAYOUT).strip()
        if "photo_count" in payload:
            found["photo_count"] = _clean_count(payload.get("photo_count"))
        saved = found
    else:
        if len(examples) >= MAX_EXAMPLES:
            raise ValueError("예시 글은 %d편까지 저장할 수 있어요. 오래된 글을 지우고 넣어 주세요."
                             % MAX_EXAMPLES)
        source = _clean_source(payload.get("source"))
        saved = {
            "id": _new_id(),
            "title": title,
            "body": body,
            "note": note,
            "source": source,
            "source_url": _clean_text(payload.get("source_url"), MAX_SOURCE_URL).strip(),
            "photo_count": _clean_count(payload.get("photo_count")) if source == "photo" else 0,
            "layout": _clean_text(payload.get("layout"), MAX_LAYOUT).strip(),
            "active": payload.get("active") is not False,
            "created_at": now,
            "updated_at": now,
        }
        examples.insert(0, saved)

    store["examples"] = examples
    _save_store(store)
    return _public(saved)


def set_active(example_id: str, active: bool) -> dict:
    store = load_store()
    found = next((item for item in store["examples"] if item["id"] == example_id), None)
    if not found:
        raise FileNotFoundError("예시 글을 찾을 수 없어요. 목록을 새로고침해 주세요.")
    found["active"] = bool(active)
    found["updated_at"] = _now()
    _save_store(store)
    return _public(found)


def delete_example(example_id: str) -> bool:
    store = load_store()
    before = len(store["examples"])
    store["examples"] = [item for item in store["examples"] if item["id"] != example_id]
    if len(store["examples"]) == before:
        return False
    _save_store(store)
    return True


def active_examples() -> list[dict]:
    return [item for item in load_store()["examples"] if item.get("active")]


def save_style_guide(guide: dict, text: str, model: str, count: int) -> dict:
    store = load_store()
    store["style_guide"] = _clean_guide({
        "guide": guide,
        "text": text,
        "model": model,
        "count": count,
        "updated_at": _now(),
    })
    _save_store(store)
    return store["style_guide"]


def clear_style_guide() -> None:
    store = load_store()
    store["style_guide"] = {}
    _save_store(store)


def prompt_material() -> tuple[list[dict], str]:
    """원고 프롬프트에 넣을 (예시 글, 스타일 가이드 글) 을 만든다."""
    store = load_store()
    active = [item for item in store["examples"] if item.get("active")]
    active.sort(key=lambda item: item.get("updated_at") or item.get("created_at") or "", reverse=True)
    examples = []
    for item in active[:PROMPT_MAX_EXAMPLES]:
        body = (item.get("body") or "").strip()
        if len(body) > PROMPT_CHARS_EACH:
            body = body[:PROMPT_CHARS_EACH] + "\n...(뒤는 생략)"
        examples.append({"title": item.get("title") or "예시 글", "body": body,
                         "layout": item.get("layout") or "",
                         "source": item.get("source") or "write"})
    guide = (store.get("style_guide") or {}).get("text") or ""
    return examples, guide
