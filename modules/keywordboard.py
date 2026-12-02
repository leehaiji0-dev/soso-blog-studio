# -*- coding: utf-8 -*-
"""키워드 분석 탭 (v4.2) - 경쟁 강도 비교와 제목 조합 제안.

네이버 검색광고 API 의 월간 검색량(연관 키워드)과 네이버 블로그 문서수를
나란히 놓아 '검색량 ÷ 문서수' 로 틈새 정도를 계산한다.

    board = keywordboard.build_board("예비초등 준비물", blog, volume, docs_map)
    board["rows"], board["summary"], board["titles"], board["recommended"]

문서수(docs)는 키워드마다 블로그 검색을 한 번 더 불러야 해서,
상위 몇 개만 확인하고 나머지는 경쟁도(compIdx)만 보여 준다.
"""
from __future__ import annotations

import re

from . import naver, scraper

MAX_DOCS_KEYWORDS = 6

# 제목 조합 틀. {k} 는 기준 키워드, {k2} 는 함께 고른 연관 키워드.
TITLE_PATTERNS = (
    "{k} 총정리, 헷갈리면 이 글 하나만 보세요",
    "{k} 솔직후기, 일주일 써 보고 남긴 기록",
    "{k} 고르는 기준 세 가지와 아쉬웠던 점",
    "일곱 살 엄마가 정리한 {k} 준비물",
    "{k} 써 보고 알게 된 장점과 단점",
    "처음 사는 사람이 꼭 확인할 {k} 체크리스트",
    "{k}, 이 가격이면 살 만할까요",
    "{k} vs {k2}, 하나만 고른다면",
    "{k} 하는 분들이 가장 많이 묻는 것",
    "{k} 전에 미리 알아 두면 좋은 것",
)

# '틈새/보통/치열' 경계 (월 검색량 ÷ 블로그 문서수)
GRADE_EDGES = ((0.5, "low", "틈새"), (0.15, "mid", "보통"))


def _clean(text: str) -> str:
    return re.sub(r"\s+", " ", str(text or "")).strip()


def grade(total: int, docs: int | None) -> dict:
    """검색량과 문서수로 경쟁 강도를 매긴다. docs 가 없으면 빈 값."""
    total = max(0, int(total or 0))
    if not docs or docs <= 0:
        return {"docs": 0, "ratio": 0.0, "level": "", "grade_text": "문서수 확인 전"}
    ratio = total / float(docs)
    level, label = "high", "치열"
    for edge, name, text in GRADE_EDGES:
        if ratio >= edge:
            level, label = name, text
            break
    return {
        "docs": docs,
        "ratio": round(ratio, 3),
        "level": level,
        "grade_text": "%s · 검색량이 문서수의 %.2f배" % (label, ratio),
    }


def title_ideas(query: str, keywords: list[dict] | None = None, limit: int = 8) -> list[str]:
    """기준 키워드와 연관 키워드로 제목 조합을 만든다. (기호·이모지 없이)"""
    query = _clean(query)
    if not query:
        return []
    related = [_clean(row.get("keyword")) for row in (keywords or [])
               if _clean(row.get("keyword")).lower() != query.lower()]
    partner = related[0] if related else "다른 하나"
    ideas: list[str] = []
    for pattern in TITLE_PATTERNS:
        title = pattern.format(k=query, k2=partner)
        title = re.sub(r"\s+", " ", title).strip()
        if title and title not in ideas:
            ideas.append(title[:60])
        if len(ideas) >= limit:
            break
    return ideas


def _summary(query: str, rows: list[dict], blog: dict | None) -> dict:
    main = next((row for row in rows if row["keyword"].lower() == query.lower()), None)
    if main is None and rows:
        main = rows[0]
    main = main or {}
    docs = main.get("docs") or 0
    return {
        "keyword": main.get("keyword") or query,
        "volume": main.get("total") or 0,
        "docs": docs,
        "ratio": main.get("ratio") or 0,
        "level": main.get("level") or "",
        "grade_text": main.get("grade_text") or "",
        "blog_total": (blog or {}).get("total") or 0,
        "keyword_count": len(rows),
    }


def build_board(query: str, blog: dict | None, keywords: dict | None,
                docs_map: dict | None = None, warnings: list[str] | None = None) -> dict:
    """분석 결과를 키워드 분석 탭이 바로 그릴 수 있는 모양으로 바꾼다."""
    query = _clean(query)
    docs_map = docs_map or {}
    raw_rows = list((keywords or {}).get("keywords") or [])
    rows: list[dict] = []
    for row in raw_rows:
        keyword = _clean(row.get("keyword"))
        if not keyword:
            continue
        total = int(row.get("total") or 0)
        docs = docs_map.get(keyword)
        info = grade(total, docs)
        rows.append({
            "keyword": keyword,
            "pc": int(row.get("pc") or 0),
            "mobile": int(row.get("mobile") or 0),
            "total": total,
            "competition": row.get("competition") or "-",
            "depth": row.get("depth") or "-",
            "docs": info["docs"],
            "ratio": info["ratio"],
            "level": info["level"],
            "grade_text": info["grade_text"],
            "has_docs": bool(docs),
        })
    rows.sort(key=lambda item: item["total"], reverse=True)

    measured = [row for row in rows if row["has_docs"]]
    if measured:
        recommended = sorted(measured, key=lambda item: (item["ratio"], item["total"]),
                             reverse=True)[:3]
    else:
        recommended = rows[:3]

    tiny = [row["keyword"] for row in rows
            if (row.get("competition") or "").find("낮") >= 0][:6]
    long_tail = [row["keyword"] for row in rows
                 if len(row["keyword"]) >= 6 and row["keyword"] not in tiny][:6]

    return {
        "query": query,
        "rows": rows,
        "summary": _summary(query, rows, blog),
        "recommended": recommended,
        "tiny": tiny,
        "long_tail": long_tail,
        "titles": title_ideas(query, rows),
        "blog": blog,
        "warnings": list(warnings or []),
        "has_docs": bool(measured),
    }


def fetch_docs(cfg: dict, keywords: list[str], limit: int = MAX_DOCS_KEYWORDS,
               key_type: str | None = None) -> tuple[dict, list[str]]:
    """키워드별 네이버 블로그 문서수를 읽어 온다. (키가 없으면 빈 값)"""
    client_id = cfg.get("naver_client_id", "")
    client_secret = cfg.get("naver_client_secret", "")
    key_type = key_type or cfg.get("naver_key_type", "auto")
    words = []
    for word in keywords:
        word = _clean(word)
        if word and word not in words:
            words.append(word)
        if len(words) >= limit:
            break
    docs: dict[str, int] = {}
    warnings: list[str] = []
    if not client_id or not client_secret:
        return docs, warnings
    for word in words:
        try:
            data = naver.blog_search(client_id, client_secret, word, display=1,
                                     key_type=key_type)
        except scraper.FetchError as exc:
            warnings.append("문서수 확인: " + exc.message)
            break
        try:
            docs[word] = int(data.get("total") or 0)
        except (TypeError, ValueError):
            docs[word] = 0
    return docs, warnings
