# -*- coding: utf-8 -*-
"""설정(data/config.json)과 글·글감(data/posts/*.json) 저장 담당.

파이썬 표준 라이브러리만 쓴다. 모든 파일은 utf-8 로 읽고 쓴다.
"""
from __future__ import annotations

import json
import os
import random
import re
import string
import time
from datetime import datetime
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
# 기본은 프로그램 폴더의 data. 테스트나 USB 사용 때는 SOSO_DATA_DIR 로 바꿀 수 있다.
DATA_DIR = Path(os.environ.get("SOSO_DATA_DIR") or (BASE_DIR / "data")).expanduser()
POSTS_DIR = DATA_DIR / "posts"
CONFIG_PATH = DATA_DIR / "config.json"

DEFAULT_MODEL = "gemini-3.5-flash-lite"
# 설정 파일 형식. 3 = 모델 최신화(v3.0)
CONFIG_VERSION = 3

# v2 까지 기본값이던 2.5 모델은 새로 만든 키에서 404 가 나고,
# 구글도 2026-12-01 부터 3.5 라이트 / 3.8 플래시로 자동 연결한다.
# 저장된 설정은 한 번만 옮기고, 그 뒤에는 사용자가 고른 모델을 그대로 둔다.
_MODEL_MIGRATION = {
    "gemini-2.5-flash": "gemini-3.5-flash-lite",
    "gemini-2.5-pro": "gemini-3.8-flash",
    "gemini-2.0-flash": "gemini-3.5-flash-lite",
    "gemini-3.5-flash": "gemini-3.6-flash",
    "gemini-3.7-flash": "gemini-3.8-flash",
    "gemini-3-flash-preview": "gemini-3.6-flash",
    "gemini-3-pro-preview": "gemini-3.8-flash",
}

DEFAULT_CONFIG = {
    "config_version": CONFIG_VERSION,
    "gemini_api_key": "",
    "model": DEFAULT_MODEL,
    # 2단계
    "pubdata_key": "",
    # 3단계
    "naver_client_id": "",
    "naver_client_secret": "",
    # 네이버 검색 키 종류: auto(둘 다 시도) / hub(NAVER API HUB) / legacy(구 개발자센터)
    "naver_key_type": "auto",
    "naver_ad_api_key": "",
    "naver_ad_secret": "",
    "naver_ad_customer_id": "",
    # 4단계
    "blog_id": "leehaiji0",
    # 4.1단계 - 무료 이미지(선택). 없으면 위키미디어 커먼즈만 쓴다.
    "pexels_api_key": "",
    "pixabay_api_key": "",
    "updated_at": "",
}

SECRET_FIELDS = ("gemini_api_key", "pubdata_key", "naver_client_id", "naver_client_secret",
                 "naver_ad_api_key", "naver_ad_secret", "naver_ad_customer_id",
                 "pexels_api_key", "pixabay_api_key")
NAVER_KEY_TYPES = ("auto", "hub", "legacy")

_ID_RE = re.compile(r"^[A-Za-z0-9_-]{4,48}$")


def ensure_dirs() -> None:
    POSTS_DIR.mkdir(parents=True, exist_ok=True)


# ---------------------------------------------------------------- 설정
def load_config() -> dict:
    ensure_dirs()
    cfg = dict(DEFAULT_CONFIG)
    saved: dict = {}
    if CONFIG_PATH.exists():
        try:
            with CONFIG_PATH.open("r", encoding="utf-8") as fp:
                data = json.load(fp)
            if isinstance(data, dict):
                saved = data
                for key, default in DEFAULT_CONFIG.items():
                    if isinstance(default, str) and isinstance(saved.get(key), str):
                        cfg[key] = saved[key]
        except (OSError, ValueError):
            # 깨진 설정 파일은 덮어쓰지 않고 기본값으로만 동작한다.
            saved = {}
    if not cfg.get("model"):
        cfg["model"] = DEFAULT_MODEL
    if cfg.get("naver_key_type") not in NAVER_KEY_TYPES:
        cfg["naver_key_type"] = "auto"

    # v2 -> v3: 예전 기본값이던 2.5 모델을 지금 쓸 수 있는 모델로 한 번만 올린다.
    try:
        stored_version = int(saved.get("config_version") or 0)
    except (TypeError, ValueError):
        stored_version = 0
    if saved and stored_version < CONFIG_VERSION:
        migrated = _MODEL_MIGRATION.get(cfg["model"], cfg["model"])
        if migrated != cfg["model"]:
            cfg["model"] = migrated
            cfg["updated_at"] = now_iso()
            try:
                _write_config(cfg)
            except OSError:
                pass
    cfg["config_version"] = CONFIG_VERSION
    return cfg


def _write_config(cfg: dict) -> None:
    ensure_dirs()
    tmp = CONFIG_PATH.with_suffix(".json.tmp")
    with tmp.open("w", encoding="utf-8") as fp:
        json.dump(cfg, fp, ensure_ascii=False, indent=2)
    os.replace(tmp, CONFIG_PATH)


def save_config(patch: dict) -> dict:
    ensure_dirs()
    cfg = load_config()
    for field in SECRET_FIELDS:
        if field in patch and isinstance(patch[field], str):
            cfg[field] = patch[field].strip()
    if "model" in patch and isinstance(patch["model"], str) and patch["model"].strip():
        cfg["model"] = patch["model"].strip()
    if "blog_id" in patch and isinstance(patch["blog_id"], str) and patch["blog_id"].strip():
        cfg["blog_id"] = patch["blog_id"].strip().lower()[:30]
    if "naver_key_type" in patch:
        value = str(patch.get("naver_key_type") or "").strip().lower()
        if value in NAVER_KEY_TYPES:
            cfg["naver_key_type"] = value
    cfg["config_version"] = CONFIG_VERSION
    cfg["updated_at"] = now_iso()
    _write_config(cfg)
    return cfg


def _mask(value: str) -> str:
    if not value:
        return ""
    if len(value) <= 8:
        return "저장됨"
    return "끝 " + value[-4:]


def public_config(cfg: dict | None = None) -> dict:
    """키 원문은 브라우저로 보내지 않는다. 끝 4자리만 보여 준다."""
    cfg = cfg or load_config()
    out = {
        "model": cfg.get("model", DEFAULT_MODEL),
        "blog_id": cfg.get("blog_id", "leehaiji0"),
        "naver_key_type": cfg.get("naver_key_type", "auto") if cfg.get("naver_key_type") in NAVER_KEY_TYPES else "auto",
        "updated_at": cfg.get("updated_at", ""),
    }
    for field in SECRET_FIELDS:
        value = cfg.get(field, "")
        out["has_" + field] = bool(value)
        out[field + "_masked"] = _mask(value)
    # 기존 화면과의 호환
    out["has_key"] = bool(cfg.get("gemini_api_key"))
    out["key_masked"] = _mask(cfg.get("gemini_api_key", ""))
    return out


# ---------------------------------------------------------------- 글·글감
def now_iso() -> str:
    return datetime.now().strftime("%Y-%m-%dT%H:%M:%S")


def _new_id() -> str:
    stamp = datetime.now().strftime("%Y%m%d%H%M%S")
    tail = "".join(random.choice(string.ascii_lowercase + string.digits) for _ in range(4))
    return "p" + stamp + tail


def _post_path(post_id: str) -> Path:
    if not _ID_RE.match(post_id or ""):
        raise ValueError("잘못된 글 번호예요.")
    return POSTS_DIR / (post_id + ".json")


def _clean_list(value, limit: int = 30) -> list[str]:
    if not isinstance(value, list):
        return []
    out: list[str] = []
    for item in value:
        if isinstance(item, str) and item.strip():
            out.append(item.strip()[:400])
        if len(out) >= limit:
            break
    return out


def _clean_text(value, limit: int = 60000) -> str:
    if not isinstance(value, str):
        return ""
    return value[:limit]


def save_post(payload: dict) -> dict:
    """새로 저장하거나 기존 글을 덮어쓴다. payload['id'] 가 있으면 수정."""
    ensure_dirs()
    post_id = payload.get("id") if isinstance(payload.get("id"), str) else ""
    created = ""
    if post_id:
        existing = get_post(post_id, strict=False)
        if existing:
            created = existing.get("created_at", "")
    if not post_id:
        post_id = _new_id()

    source = payload.get("source") if isinstance(payload.get("source"), dict) else {}
    clean_source = {
        "url": _clean_text(source.get("url"), 2000),
        "title": _clean_text(source.get("title"), 400),
        "description": _clean_text(source.get("description"), 1200),
        "text": _clean_text(source.get("text"), 60000),
        "prices": _clean_list(source.get("prices"), 12),
        "specs": _clean_list(source.get("specs"), 20),
    }

    summary = payload.get("summary") if isinstance(payload.get("summary"), dict) else {}
    clean_summary = {
        "one_line": _clean_text(summary.get("one_line"), 600),
        "key_points": _clean_list(summary.get("key_points"), 20),
        "specs": _clean_list(summary.get("specs"), 20),
        "value_points": _clean_list(summary.get("value_points"), 20),
        "cautions": _clean_list(summary.get("cautions"), 20),
    }

    options = payload.get("options") if isinstance(payload.get("options"), dict) else {}
    record = {
        "id": post_id,
        "kind": "원고" if payload.get("kind") == "원고" else "글감",
        "title": _clean_text(payload.get("title"), 300),
        "titles": _clean_list(payload.get("titles"), 10),
        "body": _clean_text(payload.get("body"), 60000),
        "factcheck": _clean_list(payload.get("factcheck"), 20),
        "tags": _clean_list(payload.get("tags"), 20),
        "card_title": _clean_text(payload.get("card_title"), 40),
        "card_body": _clean_text(payload.get("card_body"), 200),
        "memo": _clean_text(payload.get("memo"), 20000),
        "type": _clean_text(payload.get("type"), 100),
        "options": {
            "factline": bool(options.get("factline", True)),
            "chem_view": bool(options.get("chem_view", False)),
        },
        "model": _clean_text(payload.get("model"), 80),
        "source": clean_source,
        "summary": clean_summary,
        "created_at": created or now_iso(),
        "updated_at": now_iso(),
    }

    path = _post_path(post_id)
    tmp = path.with_suffix(".json.tmp")
    with tmp.open("w", encoding="utf-8") as fp:
        json.dump(record, fp, ensure_ascii=False, indent=2)
    os.replace(tmp, path)
    return record


def get_post(post_id: str, strict: bool = True) -> dict | None:
    try:
        path = _post_path(post_id)
    except ValueError:
        if strict:
            raise
        return None
    if not path.exists():
        if strict:
            raise FileNotFoundError("저장된 글을 찾을 수 없어요.")
        return None
    try:
        with path.open("r", encoding="utf-8") as fp:
            data = json.load(fp)
        if isinstance(data, dict):
            data.setdefault("id", post_id)
            return data
    except (OSError, ValueError):
        if strict:
            raise ValueError("글이 깨져서 읽을 수 없어요.")
    if strict:
        raise ValueError("글이 깨져서 읽을 수 없어요.")
    return None


def list_posts() -> list[dict]:
    ensure_dirs()
    items: list[dict] = []
    for path in POSTS_DIR.glob("*.json"):
        try:
            with path.open("r", encoding="utf-8") as fp:
                data = json.load(fp)
        except (OSError, ValueError):
            continue
        if not isinstance(data, dict):
            continue
        body = data.get("body") or ""
        source = data.get("source") if isinstance(data.get("source"), dict) else {}
        title = (data.get("title") or "").strip()
        if not title:
            if data.get("titles"):
                title = str(data["titles"][0]).strip()
            elif source.get("title"):
                title = str(source["title"]).strip()
        items.append({
            "id": data.get("id") or path.stem,
            "kind": data.get("kind", "글감"),
            "title": title[:120] or "(제목 없음)",
            "type": data.get("type", ""),
            "tags": len(data.get("tags") or []),
            "chars": len(body),
            "created_at": data.get("created_at", ""),
            "updated_at": data.get("updated_at", ""),
        })
    items.sort(key=lambda x: x.get("updated_at") or x.get("created_at") or "", reverse=True)
    return items


def delete_post(post_id: str) -> bool:
    path = _post_path(post_id)
    if not path.exists():
        return False
    path.unlink()
    return True


def stats() -> dict:
    posts = list_posts()
    return {
        "total": len(posts),
        "drafts": sum(1 for p in posts if p["kind"] == "원고"),
        "materials": sum(1 for p in posts if p["kind"] == "글감"),
        "data_dir": str(DATA_DIR),
    }
