# -*- coding: utf-8 -*-
"""1단계: 이름만 넣어도 글감을 만든다.

링크가 아니라 '아이원케어 데이워시 160밀리리터' 처럼 상품명·주제 이름을 넣으면
1) 네이버 Open API 가 있으면 블로그·쇼핑·웹 검색 단서를 모으고
2) 제미나이 키가 있으면 구글 검색 그라운딩으로 사실을 정리해
   글감 본문을 자동으로 채운다.
키가 하나도 없으면 오류 대신 이름을 글감 제목으로 세팅하고 안내만 남긴다.
"""
from __future__ import annotations

import datetime
import re

from . import gemini, naver, prompts

NAME_MAX = 120
GUIDE_LINE = "이름만으로 글감을 만들었어요. 2단계에서 내가 겪은 일을 적으면 원고가 나와요."
GROUNDING_TOOLS = [{"google_search": {}}]


def clean_name(value: str) -> str:
    name = re.sub(r"\s+", " ", str(value or "")).strip()
    name = name.strip(" \t\r\n\"'`")
    return name[:NAME_MAX]


def is_url(value: str) -> bool:
    return bool(re.match(r"^https?://", (value or "").strip(), re.IGNORECASE))


def name_only_source(name: str) -> dict:
    """키가 없어도 2단계로 이어 갈 수 있게 만드는 최소 글감."""
    text = "\n".join([
        "[글감 이름] " + name,
        "",
        "[안내]",
        "- 제미나이 키를 넣으면 이 이름으로 핵심 정보, 성분·스펙, 가격대, 팩트체크 포인트를 자동으로 채워 줘요.",
        "- 지금은 이름만 담았어요. 2단계에 내가 겪은 일과 사진을 더하면 원고까지 바로 쓸 수 있어요.",
        "- 정보를 직접 붙여넣고 싶으면 아래 [직접 붙여넣기] 칸을 써도 돼요.",
    ])
    return {
        "url": "",
        "final_url": "",
        "title": name,
        "description": GUIDE_LINE,
        "text": text,
        "prices": [],
        "specs": [],
        "images": 0,
        "chars": len(text),
        "mode": "name",
        "blocked": False,
    }


def _hints_text(hints: dict) -> str:
    """제미나이에게 함께 보여 줄 네이버 검색 단서."""
    lines = []
    if hints.get("blog"):
        lines.append("[네이버 블로그 상위 글]")
        for item in hints["blog"][:5]:
            lines.append("- %s (%s, %s) %s" % (item.get("title", ""), item.get("blogger", ""),
                                              item.get("date", ""), item.get("link", "")))
    if hints.get("shop"):
        lines.append("[네이버 쇼핑 검색 결과]")
        for item in hints["shop"][:5]:
            price = item.get("price") or 0
            price_text = "{:,}원".format(price) if price else "가격 미확인"
            lines.append("- %s / %s / %s" % (item.get("title", ""), item.get("mall", ""), price_text))
    if hints.get("web"):
        lines.append("[네이버 웹 문서]")
        for item in hints["web"][:5]:
            lines.append("- %s %s" % (item.get("title", ""), item.get("link", "")))
    if not lines:
        return ""
    return "\n[네이버 검색 단서 - 참고만 하고 사실 확인은 따로 해라]\n" + "\n".join(lines)


def naver_hints(name: str, cfg: dict) -> tuple[dict, list[str]]:
    """네이버 키가 있으면 블로그·쇼핑·웹 단서를 모은다. 실패는 안내 문구로만 남긴다."""
    hints: dict = {"blog": [], "shop": [], "web": []}
    warnings: list[str] = []
    client_id = cfg.get("naver_client_id", "")
    client_secret = cfg.get("naver_client_secret", "")
    key_type = cfg.get("naver_key_type", "auto")
    if not (client_id and client_secret):
        return hints, warnings

    for kind, fn in (("blog", naver.blog_search), ("shop", naver.shop_search), ("web", naver.web_search)):
        try:
            data = fn(client_id, client_secret, name, display=5, key_type=key_type)
            hints[kind] = data.get("items", [])
            hints["endpoint"] = data.get("endpoint", "")
            if kind == "shop":
                hints["price_min"] = data.get("price_min", 0)
                hints["price_max"] = data.get("price_max", 0)
        except Exception as exc:  # noqa: BLE001 - 한쪽이 실패해도 글감은 만든다
            warnings.append("네이버 %s 검색을 건너뛰었어요. (%s)" % (
                {"blog": "블로그", "shop": "쇼핑", "web": "웹"}[kind],
                getattr(exc, "message", str(exc))[:100]))
    return hints, warnings


def _research(name: str, cfg: dict, hints: dict, today: str) -> tuple[dict, list[dict]]:
    """제미나이로 사실 정리.

    구글 검색 그라운딩은 JSON 강제 출력과 함께 쓸 수 없는 모델이 있어서
    일반 텍스트로 받은 뒤 JSON 만 골라낸다. 그라운딩 자체가 막히면 도구 없이 한 번 더 시도한다.
    """
    api_key = cfg.get("gemini_api_key", "")
    if not api_key:
        return {}, []
    prompt = prompts.build_topic_prompt(name, _hints_text(hints), today)
    model = gemini.normalize_model(cfg.get("model", gemini.DEFAULT_MODEL))
    try:
        text = gemini.generate(api_key, model, prompt, temperature=0.35, max_tokens=4096,
                               tools=GROUNDING_TOOLS)
        return gemini.load_json(text), gemini.last_sources()
    except gemini.GeminiError as exc:
        # 그라운딩(구글 검색)을 지원하지 않는 모델·키면 도구 없이 한 번 더 시도한다.
        if exc.status not in (400, 404):
            raise
    text = gemini.generate(api_key, model, prompt, temperature=0.35, max_tokens=4096)
    return gemini.load_json(text), []


def _normalize_research(data: dict) -> dict:
    def as_list(value, limit=8):
        if isinstance(value, str):
            value = [value]
        if not isinstance(value, list):
            return []
        out = []
        for item in value:
            if isinstance(item, (str, int, float)) and str(item).strip():
                out.append(str(item).strip()[:300])
            if len(out) >= limit:
                break
        return out

    return {
        "one_line": str(data.get("one_line", "") or "").strip()[:300],
        "key_points": as_list(data.get("key_points"), 8),
        "specs": as_list(data.get("specs"), 12),
        "prices": as_list(data.get("prices"), 6),
        "cautions": as_list(data.get("cautions"), 6),
        "facts": as_list(data.get("facts"), 8),
        "keywords": as_list(data.get("keywords"), 8),
    }


def _price_hint(hints: dict) -> str:
    low = int(hints.get("price_min") or 0)
    high = int(hints.get("price_max") or 0)
    if low and high:
        if low == high:
            return "{:,}원 (네이버 쇼핑 상위 상품 기준)".format(low)
        return "{:,}원 ~ {:,}원 (네이버 쇼핑 상위 상품 기준)".format(low, high)
    if low:
        return "{:,}원부터 (네이버 쇼핑 상위 상품 기준)".format(low)
    return ""


def _compose_text(name: str, research: dict, hints: dict, sources: list[dict]) -> str:
    lines: list[str] = ["[글감 이름] " + name]
    if research.get("one_line"):
        lines += ["", "[한 줄 요약]", research["one_line"]]

    def block(label: str, items: list[str]) -> None:
        if items:
            lines.extend(["", "[" + label + "]"])
            lines.extend("- " + item for item in items)

    block("핵심 정보", research.get("key_points", []))
    block("성분·스펙", research.get("specs", []))

    prices = list(research.get("prices", []))
    if not prices and _price_hint(hints):
        prices = [_price_hint(hints)]
    block("가격대", prices)
    block("팩트체크 포인트", research.get("facts", []))
    block("주의·확인 필요", research.get("cautions", []))

    if hints.get("blog"):
        lines += ["", "[네이버 블로그 단서]"]
        for item in hints["blog"][:5]:
            lines.append("- %s (%s, %s)" % (item.get("title", ""), item.get("blogger", ""),
                                            item.get("date", "")))
    if hints.get("shop"):
        lines += ["", "[네이버 쇼핑 단서]"]
        for item in hints["shop"][:5]:
            price = item.get("price") or 0
            price_text = "{:,}원".format(price) if price else "가격 미확인"
            lines.append("- %s (%s, %s)" % (item.get("title", ""), item.get("mall", ""), price_text))
            if item.get("link"):
                lines.append("  " + item["link"])

    links = []
    for item in hints.get("web", [])[:3]:
        if item.get("link"):
            links.append("- %s %s" % (item.get("title", ""), item["link"]))
    for item in sources:
        line = "- %s %s" % (item.get("title", ""), item.get("uri", ""))
        if item.get("uri") and all(item["uri"] not in existing for existing in links):
            links.append(line)
    if links:
        lines += ["", "[출처]"] + links[:8]

    lines += ["", "[안내]",
              "- 위 내용은 검색으로 모은 단서예요. 원고를 쓰기 전에 가격과 성분은 판매처에서 한 번 더 확인하세요.",
              "- 2단계에서 내가 겪은 일과 사진을 더하면 내 경험이 담긴 원고가 나와요."]
    return "\n".join(lines)


def search(name: str, cfg: dict) -> dict:
    """이름 → 글감. 네이버·제미나이 키 상태에 따라 단계적으로 채운다."""
    name = clean_name(name)
    if not name:
        raise ValueError("상품명이나 주제 이름을 넣어 주세요.")
    if is_url(name):
        raise ValueError("링크는 주소 칸에서 [가져오기]로 불러와 주세요.")

    today = datetime.date.today().strftime("%Y년 %m월 %d일")
    hints, warnings = naver_hints(name, cfg)
    use_naver = bool(hints.get("blog") or hints.get("shop") or hints.get("web"))

    research: dict = {}
    sources: list[dict] = []
    gemini_error = ""
    if cfg.get("gemini_api_key"):
        try:
            data, sources = _research(name, cfg, hints, today)
            research = _normalize_research(data)
        except gemini.GeminiError as exc:
            gemini_error = exc.message
            warnings.append("제미나이 조사를 건너뛰었어요. (%s)" % exc.message)

    text = _compose_text(name, research, hints, sources)
    prices = list(research.get("prices", []))
    price_hint = _price_hint(hints)
    if not prices and price_hint:
        prices = [price_hint]

    if research:
        mode = "gemini"
        message = "이름으로 핵심 정보와 팩트체크 포인트를 채웠어요. 2단계로 이어서 쓰세요."
    elif use_naver:
        mode = "naver"
        message = "네이버 검색 단서로 글감을 채웠어요. 제미나이 키를 넣으면 정보 정리까지 해 줘요."
    else:
        source = name_only_source(name)
        source["warnings"] = warnings
        source["mode"] = "name"
        if gemini_error:
            source["warning"] = gemini_error
        return {"source": source, "mode": "name", "used": {"naver": False, "gemini": False},
                "warnings": warnings,
                "message": GUIDE_LINE}

    source = {
        "url": "",
        "final_url": "",
        "title": name,
        "description": research.get("one_line", "") or (warnings[0] if warnings else ""),
        "text": text,
        "prices": prices[:6],
        "specs": research.get("specs", [])[:10],
        "images": 0,
        "chars": len(text),
        "mode": mode,
        "keywords": research.get("keywords", []),
        "blocked": False,
    }
    if gemini_error:
        source["warning"] = gemini_error
    return {"source": source, "mode": mode,
            "used": {"naver": use_naver, "gemini": bool(research)},
            "warnings": warnings, "message": message}
