# -*- coding: utf-8 -*-
"""2단계: RSS/웹 글감 수집과 공공데이터포털 API 연동.

- RSS 2.0, Atom, RSS 1.0(RDF) 을 모두 읽는다.
- 공공데이터포털/서울 열린데이터광장 응답(JSON 또는 XML)을 항목 목록으로 바꾼다.
"""
from __future__ import annotations

import json
import re
import urllib.parse
import xml.etree.ElementTree as ET
from datetime import datetime

from . import scraper

MAX_ITEMS = 30

DEFAULT_SOURCES = [
    {"id": "google-news-parenting", "name": "구글뉴스 · 육아정책",
     "type": "rss", "url": "https://news.google.com/rss/search?q=%EC%9C%A1%EC%95%84+%EC%A0%95%EC%B1%85&hl=ko&gl=KR&ceid=KR:ko"},
    {"id": "google-news-seocho", "name": "구글뉴스 · 서초구",
     "type": "rss", "url": "https://news.google.com/rss/search?q=%EC%84%9C%EC%B4%88%EA%B5%AC&hl=ko&gl=KR&ceid=KR:ko"},
    {"id": "yonhap-latest", "name": "연합뉴스 · 최신",
     "type": "rss", "url": "https://www.yna.co.kr/rss/news.xml"},
    {"id": "seoul-culture", "name": "서울시 문화행사 (공공데이터 키 필요)",
     "type": "pubdata",
     "url": "http://openapi.seoul.go.kr:8088/{KEY}/json/culturalEventInfo/1/20/"},
]

TITLE_KEYS = ("title", "eventnm", "subject", "name", "cn", "제목", "행사명", "축제명", "사업명")
DATE_KEYS = ("pubdate", "date", "strtdate", "period", "일시", "기간", "작성일", "등록일")
PLACE_KEYS = ("place", "eventplace", "addr", "address", "장소", "주소", "개최장소")
LINK_KEYS = ("link", "url", "orglink", "hompage", "homepage", "링크", "홈페이지")
DESC_KEYS = ("description", "contents", "content", "summary", "program", "내용", "설명", "요약")


# ------------------------------------------------------------------ 소스 목록
def load_sources() -> list[dict]:
    from . import storage
    path = storage.DATA_DIR / "sources.json"
    if path.exists():
        try:
            with path.open("r", encoding="utf-8") as fp:
                data = json.load(fp)
            if isinstance(data, list) and data:
                return [s for s in data if isinstance(s, dict) and s.get("url")]
        except (OSError, ValueError):
            pass
    return [dict(item) for item in DEFAULT_SOURCES]


def save_sources(items: list[dict]) -> list[dict]:
    from . import storage
    storage.ensure_dirs()
    clean = []
    for item in items:
        if not isinstance(item, dict):
            continue
        url = str(item.get("url", "")).strip()
        if not re.match(r"^https?://", url):
            continue
        clean.append({
            "id": re.sub(r"[^a-z0-9\-]", "", str(item.get("id") or "").lower())[:40] or _source_id(url),
            "name": str(item.get("name", "")).strip()[:80] or "이름 없는 소스",
            "type": "pubdata" if item.get("type") == "pubdata" else "rss",
            "url": url[:2000],
        })
        if len(clean) >= 40:
            break
    path = storage.DATA_DIR / "sources.json"
    tmp = path.with_suffix(".json.tmp")
    with tmp.open("w", encoding="utf-8") as fp:
        json.dump(clean, fp, ensure_ascii=False, indent=2)
    import os
    os.replace(tmp, path)
    return clean


def _source_id(url: str) -> str:
    import hashlib
    return "s" + hashlib.md5(url.encode("utf-8")).hexdigest()[:8]


# ------------------------------------------------------------------ RSS
def _local(tag: str) -> str:
    return tag.split("}")[-1].lower()


def _child_text(node, names) -> str:
    for child in node:
        if _local(child.tag) in names and (child.text or "").strip():
            return (child.text or "").strip()
    for child in node:
        if _local(child.tag) == "link" and child.attrib.get("href"):
            return child.attrib["href"].strip()
    return ""


def parse_feed(xml_bytes: bytes) -> list[dict]:
    try:
        root = ET.fromstring(xml_bytes)
    except ET.ParseError:
        text = xml_bytes.decode("utf-8", "replace")
        raise scraper.FetchError("이 주소가 RSS 형식이 아니에요. RSS 주소인지 확인해 주세요.") from None

    items: list[dict] = []
    for node in root.iter():
        if _local(node.tag) not in ("item", "entry"):
            continue
        title = _child_text(node, ("title",))
        link = _child_text(node, ("link", "id", "guid"))
        desc = _child_text(node, ("description", "summary", "content", "encoded", "subtitle"))
        date = _child_text(node, ("pubdate", "published", "updated", "date", "dc:date"))
        if not title and not link:
            continue
        items.append({
            "title": scraper.strip_tags(title)[:300],
            "link": link[:2000],
            "description": scraper.strip_tags(desc)[:1000],
            "date": date[:60],
            "source": "",
        })
        if len(items) >= MAX_ITEMS:
            break
    if not items:
        raise scraper.FetchError("RSS 는 열렸는데 글이 하나도 없어요. 주소를 확인해 주세요.")
    return items


def fetch_rss(url: str, name: str = "", limit: int = MAX_ITEMS) -> dict:
    final_url, raw, charset = scraper.http_get(url, timeout=15)
    items = parse_feed(raw)[:limit]
    for item in items:
        item["source"] = name
    return {"url": final_url, "name": name, "items": items, "count": len(items)}


# ------------------------------------------------------------------ 공공데이터
def build_pubdata_url(url: str, key: str, rows: int = 20) -> str:
    """{KEY} 자리표시자, 서울 열린데이터(경로형), data.go.kr(쿼리형) 을 모두 지원."""
    if not key:
        raise scraper.FetchError("공공데이터포털 서비스키를 설정창에 먼저 넣어 주세요.")
    encoded_once = urllib.parse.quote(key, safe="")
    encoded_twice = urllib.parse.quote(encoded_once, safe="")
    if "{KEY}" in url or "{key}" in url:
        return url.replace("{KEY}", encoded_once).replace("{key}", encoded_once)
    if "openapi.seoul.go.kr" in url:
        # http://openapi.seoul.go.kr:8088/인증키/json/서비스명/시작/끝
        marker = None
        for candidate in (":8088/", "/8088/"):
            if candidate in url:
                marker = candidate
                break
        if marker:
            head, rest = url.split(marker, 1)
            parts = rest.split("/")
            if parts and parts[0] not in ("json", "xml", ""):
                parts = parts[1:]      # 기존 키 제거
            elif parts and parts[0] == "":
                parts = parts[1:]      # 빈 키 자리 제거
            return head + marker + encoded_once + "/" + "/".join(parts)
    sep = "&" if "?" in url else "?"
    query = urllib.parse.urlparse(url).query
    param = "serviceKey=" + encoded_twice if "data.go.kr" in url else "serviceKey=" + encoded_twice
    if "serviceKey" in query:
        return url
    tail = ""
    if "numOfRows" not in query:
        tail += "&numOfRows=%d" % rows if query else "numOfRows=%d" % rows
    if "pageNo" not in query:
        tail += "&pageNo=1" if (query or tail) else "pageNo=1"
    return url + sep + param + ("&" + tail if tail else "")


def _pick(obj: dict, names) -> str:
    lowered = {str(k).lower(): v for k, v in obj.items()}
    for name in names:
        if name in lowered:
            value = lowered[name]
            if isinstance(value, (str, int, float)) and str(value).strip():
                return scraper.strip_tags(str(value))[:400]
    for key, value in lowered.items():
        for name in names:
            if name in key and isinstance(value, (str, int, float)) and str(value).strip():
                return scraper.strip_tags(str(value))[:400]
    return ""


def _rows_to_items(rows: list[dict], name: str = "") -> list[dict]:
    items: list[dict] = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        title = _pick(row, TITLE_KEYS)
        if not title:
            continue
        items.append({
            "title": title[:300],
            "link": _pick(row, LINK_KEYS)[:2000],
            "description": " · ".join(x for x in (
                _pick(row, DATE_KEYS), _pick(row, PLACE_KEYS), _pick(row, DESC_KEYS)) if x)[:1000],
            "date": _pick(row, DATE_KEYS)[:60],
            "source": name,
        })
        if len(items) >= MAX_ITEMS:
            break
    return items


def _find_rows(node) -> list[dict]:
    rows: list[dict] = []
    if isinstance(node, list):
        for child in node:
            rows.extend(_find_rows(child))
        return rows
    if isinstance(node, dict):
        if any(isinstance(v, (str, int, float)) for v in node.values()) and len(node) >= 2:
            rows.append(node)
            return rows
        for value in node.values():
            rows.extend(_find_rows(value))
    return rows


def parse_pubdata(raw: bytes) -> list[dict]:
    text = raw.decode("utf-8", "replace").strip()
    if not text:
        raise scraper.FetchError("공공데이터 응답이 비어 있어요. 인증키와 주소를 확인해 주세요.")
    stripped = text.lstrip("\ufeff").strip()
    if stripped[:1] in "[{":
        try:
            data = json.loads(stripped)
        except ValueError:
            raise scraper.FetchError("공공데이터 응답을 해석하지 못했어요. (JSON 형식 오류)") from None
        rows = _find_rows(data)
        items = _rows_to_items(rows)
        if not items:
            raise scraper.FetchError("공공데이터에서 행사 항목을 찾지 못했어요. "
                                     "다른 데이터셋이면 주소를 직접 넣어 주세요.")
        return items
    # XML
    try:
        root = ET.fromstring(stripped.encode("utf-8"))
    except ET.ParseError:
        raise scraper.FetchError("공공데이터 응답을 해석하지 못했어요. (XML 형식 오류)") from None
    rows: list[dict] = []
    for node in root.iter():
        if _local(node.tag) in ("item", "row", "record"):
            row = {}
            for child in node:
                if child.text and child.text.strip():
                    row[_local(child.tag)] = child.text.strip()
            if row:
                rows.append(row)
    items = _rows_to_items(rows)
    if not items:
        message = ""
        for node in root.iter():
            if _local(node.tag) in ("resultmsg", "errmsg", "returnauthmsg"):
                message = (node.text or "").strip()
                break
        raise scraper.FetchError("공공데이터에서 항목을 찾지 못했어요." + (" " + message if message else ""))
    return items


def fetch_pubdata(key: str, url: str, name: str = "공공데이터", rows: int = 20) -> dict:
    target = build_pubdata_url(url, key, rows)
    final_url, raw, charset = scraper.http_get(target, timeout=20)
    items = parse_pubdata(raw)
    for item in items:
        item["source"] = name or "공공데이터"
    return {"url": target, "name": name, "items": items[:MAX_ITEMS], "count": len(items[:MAX_ITEMS])}


def fetch_source(source: dict, pubdata_key: str = "") -> dict:
    kind = source.get("type", "rss")
    url = source.get("url", "")
    name = source.get("name", "")
    if kind == "pubdata":
        return fetch_pubdata(pubdata_key, url, name)
    return fetch_rss(url, name)


def now_human() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M")
