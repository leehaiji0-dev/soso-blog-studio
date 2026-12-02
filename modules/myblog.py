# -*- coding: utf-8 -*-
"""4단계: 내 블로그(기본 leehaiji0) RSS 연동.

- 최신 글 목록을 받아 data/blog_posts.json 에 캐싱한다.
- 제목·요약이 글감과 겹치는 기존 글 2~3개를 골라 내부 링크 후보로 준다.
"""
from __future__ import annotations

import json
import os
import re
from datetime import datetime

from . import feeds, scraper, storage

DEFAULT_BLOG_ID = "leehaiji0"
CACHE_NAME = "blog_posts.json"
MAX_POSTS = 60


def _cache_path():
    return storage.DATA_DIR / CACHE_NAME


def rss_url(blog_id: str) -> str:
    blog_id = (blog_id or DEFAULT_BLOG_ID).strip().lower()
    if not re.match(r"^[a-z0-9][a-z0-9_\-]{2,30}$", blog_id):
        raise scraper.FetchError("블로그 아이디는 영문 소문자·숫자로 된 네이버 아이디예요. (예: leehaiji0)")
    return "https://rss.blog.naver.com/%s.xml" % blog_id


def load_cache() -> dict:
    path = _cache_path()
    if not path.exists():
        return {"blog_id": "", "fetched_at": "", "posts": []}
    try:
        with path.open("r", encoding="utf-8") as fp:
            data = json.load(fp)
        if isinstance(data, dict) and isinstance(data.get("posts"), list):
            return data
    except (OSError, ValueError):
        pass
    return {"blog_id": "", "fetched_at": "", "posts": []}


def save_cache(blog_id: str, posts: list[dict]) -> dict:
    storage.ensure_dirs()
    data = {
        "blog_id": blog_id,
        "fetched_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "posts": posts[:MAX_POSTS],
    }
    path = _cache_path()
    tmp = path.with_suffix(".json.tmp")
    with tmp.open("w", encoding="utf-8") as fp:
        json.dump(data, fp, ensure_ascii=False, indent=2)
    os.replace(tmp, path)
    return data


def sync(blog_id: str = DEFAULT_BLOG_ID, limit: int = 30) -> dict:
    url = rss_url(blog_id)
    final_url, raw, charset = scraper.http_get(url, timeout=20)
    items = feeds.parse_feed(raw)[:limit]
    posts = []
    for item in items:
        link = item.get("link", "")
        # 모바일 주소(m.blog.naver.com)는 PC 주소로 바꿔 준다.
        link = link.replace("m.blog.naver.com", "blog.naver.com")
        posts.append({
            "title": item.get("title", "")[:200],
            "link": link,
            "description": item.get("description", "")[:600],
            "date": (item.get("date") or "")[:40],
        })
    data = save_cache((blog_id or DEFAULT_BLOG_ID).strip().lower(), posts)
    return data


# ------------------------------------------------------------------ 관련 글 찾기
STOPWORDS = {"그리고", "하지만", "그래서", "정말", "너무", "조금", "그냥", "이번", "오늘",
             "우리", "아이", "아이랑", "있어요", "했어요", "하는", "해서", "같아요", "것 같아요"}


def _tokens(text: str) -> set[str]:
    words = re.findall(r"[가-힣]{2,}|[a-zA-Z]{3,}", (text or "").lower())
    return {w for w in words if w not in STOPWORDS and len(w) >= 2}


def _bigrams(text: str) -> set[str]:
    text = re.sub(r"[^가-힣a-z0-9]", "", (text or "").lower())
    return {text[i:i + 2] for i in range(len(text) - 1)}


def related(text: str, limit: int = 3) -> list[dict]:
    cache = load_cache()
    posts = cache.get("posts", [])
    if not posts:
        return []
    want = _tokens(text)
    want_bi = _bigrams(text)
    scored = []
    for post in posts:
        title = post.get("title", "")
        body = (title + " " + post.get("description", ""))
        have = _tokens(body)
        common = want & have
        token_score = sum(2.0 if token in _tokens(title) else 1.0 for token in common)
        bi = _bigrams(body)
        bi_score = len(want_bi & bi) / (len(want_bi) ** 0.5 + 1) if want_bi else 0
        score = token_score * 2 + bi_score
        if score > 0.9:
            scored.append({**post, "score": round(score, 2)})
    scored.sort(key=lambda x: x["score"], reverse=True)
    picked = scored[:limit]
    if not picked:  # 겹치는 말이 없어도 최신 글을 참고용으로 보여 준다
        picked = [{**post, "score": 0, "fallback": True} for post in posts[:limit]]
    return picked


def summary_for_prompt(limit: int = 3, text: str = "") -> list[dict]:
    matches = related(text, limit=limit) if text else []
    if not matches:
        cache = load_cache()
        matches = cache.get("posts", [])[:limit]
    return [{"title": p.get("title", ""), "link": p.get("link", "")} for p in matches]
