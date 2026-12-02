# -*- coding: utf-8 -*-
"""3단계: 네이버 검색(블로그·쇼핑·웹) + 네이버 검색광고 API(연관 키워드).

검색 API는 두 곳을 지원한다.
- NAVER API HUB (2026년 7월부터 신규 발급 창구)
    https://naverapihub.apigw.ntruss.com/search/v1/blog , /webkr
    헤더 X-NCP-APIGW-API-KEY-ID / X-NCP-APIGW-API-KEY
    (HUB 에는 쇼핑 상품 검색이 없다)
- 구 개발자센터
    https://openapi.naver.com/v1/search/blog.json , /shop.json , /webkr.json
    헤더 X-Naver-Client-Id / X-Naver-Client-Secret

설정에서 키 종류를 고르거나(auto 기본), 한쪽이 401/403/404면 다른 쪽을 자동으로
한 번 더 시도한다. 성공한 쪽은 기억해 두었다가 다음 호출부터 먼저 쓴다.

검색광고 API 는 HMAC-SHA256 서명이 필요하다.
- 서명 문자열: "{timestamp}.{method}.{uri}"
- 헤더: X-Timestamp, X-API-KEY, X-Customer, X-Signature
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import re
import time
import urllib.parse

from . import scraper

LEGACY_HOST = "https://openapi.naver.com/v1/search"
HUB_HOST = "https://naverapihub.apigw.ntruss.com/search/v1"
HUB_DOC_URL = "https://api.ncloud-docs.com/docs/naver-api-hub-overview"
HUB_CONSOLE_URL = "https://console.ncloud.com"

BLOG_SEARCH_URL = LEGACY_HOST + "/blog.json"  # 예전 이름 (호환용)
AD_HOST = "https://api.searchad.naver.com"

# 키 종류: auto(둘 다 시도) / hub / legacy
KEY_TYPES = ("auto", "hub", "legacy")
ENDPOINT_LABELS = {"hub": "NAVER API HUB", "legacy": "구 개발자센터"}
# 검색 종류별 경로. HUB 에는 쇼핑 상품 검색이 없다.
ENDPOINT_PATHS = {
    "hub": {"blog": "/blog", "web": "/webkr"},
    "legacy": {"blog": "/blog.json", "shop": "/shop.json", "web": "/webkr.json"},
}

_RESOLVED: dict[str, str] = {}


def normalize_key_type(value) -> str:
    text = str(value or "auto").strip().lower()
    return text if text in KEY_TYPES else "auto"


def reset_endpoint_cache() -> None:
    """키를 바꿨을 때 기억해 둔 엔드포인트를 지운다."""
    _RESOLVED.clear()


def endpoint_order(kind: str, key_type: str = "auto") -> list[str]:
    """이 검색 종류에서 시도할 엔드포인트 순서."""
    key_type = normalize_key_type(key_type)
    available = [name for name in ("hub", "legacy") if kind in ENDPOINT_PATHS[name]]
    if key_type == "auto":
        remembered = _RESOLVED.get(kind)
        if remembered in available:
            return [remembered] + [name for name in available if name != remembered]
        return available
    return [key_type] if key_type in available else []


def build_request(kind: str, endpoint: str, client_id: str, client_secret: str,
                  query: str, display: int = 10) -> tuple[str, dict]:
    """(주소, 헤더) 를 만든다. 단위 시험에서 그대로 확인한다."""
    path = ENDPOINT_PATHS[endpoint][kind]
    params = {
        "query": query.strip(),
        "display": max(1, min(display, 100)),
        "start": 1,
        "sort": "sim",
    }
    if endpoint == "hub":
        params["format"] = "json"
    url = (HUB_HOST if endpoint == "hub" else LEGACY_HOST) + path + "?" + urllib.parse.urlencode(params)
    if endpoint == "hub":
        headers = {"X-NCP-APIGW-API-KEY-ID": client_id, "X-NCP-APIGW-API-KEY": client_secret}
    else:
        headers = {"X-Naver-Client-Id": client_id, "X-Naver-Client-Secret": client_secret}
    return url, headers


def _clean(text: str) -> str:
    return scraper.strip_tags(text or "")


def _naver_error(code: int, body: str) -> str:
    detail = ""
    try:
        data = json.loads(body)
        if isinstance(data, dict):
            err = data.get("error") if isinstance(data.get("error"), dict) else {}
            detail = str(data.get("errorMessage") or data.get("message") or data.get("errMsg")
                         or err.get("message") or err.get("details") or "")
    except ValueError:
        detail = body[:120]
    if code == 401:
        return ("네이버 인증에 실패했어요. Client ID와 Client Secret(NAVER API HUB 또는 구 개발자센터)을 "
                "확인해 주세요.")
    if code == 403:
        return ("이 API 를 쓸 권한이 없어요. NAVER API HUB Application 에서 검색 API를 켰는지, "
                "구 개발자센터라면 '검색' 사용 설정을 확인해 주세요.")
    if code == 429:
        return "호출 한도를 넘었어요. 잠시 뒤 다시 시도해 주세요."
    return "네이버 API 오류가 났어요. (%d) %s" % (code, detail)


# ------------------------------------------------------------------ 검색 (허브/개발자센터)
def _search_once(kind: str, endpoint: str, client_id: str, client_secret: str,
                 query: str, display: int) -> dict:
    url, headers = build_request(kind, endpoint, client_id, client_secret, query, display)
    try:
        final_url, raw, charset = scraper.http_get(url, timeout=15, extra_headers=headers)
    except scraper.FetchError as exc:
        if exc.status in (401, 403):
            raise scraper.FetchError(_naver_error(exc.status, ""), exc.status) from exc
        raise
    try:
        data = json.loads(raw.decode("utf-8", "replace"))
    except ValueError:
        raise scraper.FetchError("네이버 검색 결과를 해석하지 못했어요.") from None
    if not isinstance(data, dict):
        raise scraper.FetchError("네이버 검색 결과를 해석하지 못했어요.")
    return data


def _search(kind: str, client_id: str, client_secret: str, query: str,
            display: int = 10, key_type: str = "auto") -> dict:
    """NAVER API HUB / 구 개발자센터를 골라 부른다. 결과에 쓴 곳을 표시한다."""
    if not client_id or not client_secret:
        raise scraper.FetchError("네이버 Open API 클라이언트 아이디와 시크릿을 설정창에 넣어 주세요. "
                                 "(NAVER API HUB 또는 구 개발자센터 키)")
    if not (query or "").strip():
        raise scraper.FetchError("검색어를 입력해 주세요.")

    order = endpoint_order(kind, key_type)
    if not order:
        raise scraper.FetchError(
            "NAVER API HUB 에는 쇼핑 상품 검색이 없어요. [설정]에서 키 종류를 '구 개발자센터'로 바꾸거나 "
            "쇼핑 없이 진행해 주세요.")

    last_error = None
    for endpoint in order:
        try:
            data = _search_once(kind, endpoint, client_id, client_secret, query, display)
        except scraper.FetchError as exc:
            last_error = exc
            # 키가 이 창구 것이 아니거나(HUB<->개발자센터), 이 창구에 없는 검색이면 다음 후보로.
            if exc.status in (401, 403, 404) and endpoint != order[-1]:
                continue
            if exc.status in (401, 403, 404):
                break
            raise
        _RESOLVED[kind] = endpoint
        data["endpoint"] = endpoint
        data["endpoint_label"] = ENDPOINT_LABELS[endpoint]
        return data

    tried = " → ".join(ENDPOINT_LABELS[name] for name in order)
    if last_error and last_error.status in (401, 403):
        raise scraper.FetchError(
            "네이버 인증에 실패했어요. (%s 순서로 확인) Client ID·Client Secret을 다시 확인해 주세요. "
            "2026년 7월 31일부터 신규 검색 API는 NAVER API HUB(console.ncloud.com)에서만 발급됩니다."
            % tried, last_error.status)
    raise scraper.FetchError("%s 검색에 실패했어요. %s" % (tried, last_error.message if last_error else ""),
                             last_error.status if last_error else 0)


def _search_meta(data: dict) -> dict:
    endpoint = data.get("endpoint", "")
    return {"endpoint": endpoint, "endpoint_label": ENDPOINT_LABELS.get(endpoint, "")}


# ------------------------------------------------------------------ 블로그 검색
def blog_search(client_id: str, client_secret: str, query: str, display: int = 10,
                key_type: str = "auto") -> dict:
    data = _search("blog", client_id, client_secret, query, display, key_type)
    items = []
    for item in data.get("items", []):
        items.append({
            "title": _clean(item.get("title", ""))[:200],
            "link": item.get("link", ""),
            "description": _clean(item.get("description", ""))[:600],
            "blogger": item.get("bloggername", ""),
            "date": (item.get("postdate", "") or "").replace("-", "."),
        })
    return {"query": query.strip(), "total": data.get("total", 0), "items": items,
            "count": len(items), **_search_meta(data)}


def shop_search(client_id: str, client_secret: str, query: str, display: int = 5,
                key_type: str = "auto") -> dict:
    """이름만 넣었을 때 가격대·판매처 단서를 얻는다. (HUB 에는 쇼핑 검색이 없다)"""
    data = _search("shop", client_id, client_secret, query, display, key_type)
    items = []
    for item in data.get("items", []):
        price = _num(item.get("lprice"))
        items.append({
            "title": _clean(item.get("title", ""))[:200],
            "link": item.get("link", ""),
            "price": price,
            "mall": str(item.get("mallName", ""))[:40],
            "brand": str(item.get("brand", ""))[:40],
            "category": " > ".join(str(item.get(k, "")) for k in
                                   ("category1", "category2", "category3", "category4")
                                   if str(item.get(k, "")).strip())[:120],
        })
    prices = sorted({item["price"] for item in items if item["price"] > 0})
    return {"query": query.strip(), "total": data.get("total", 0), "items": items,
            "count": len(items), "price_min": prices[0] if prices else 0,
            "price_max": prices[-1] if prices else 0, **_search_meta(data)}


def web_search(client_id: str, client_secret: str, query: str, display: int = 5,
               key_type: str = "auto") -> dict:
    data = _search("web", client_id, client_secret, query, display, key_type)
    items = []
    for item in data.get("items", []):
        items.append({
            "title": _clean(item.get("title", ""))[:200],
            "link": item.get("link", ""),
            "description": _clean(item.get("description", ""))[:600],
        })
    return {"query": query.strip(), "total": data.get("total", 0), "items": items,
            "count": len(items), **_search_meta(data)}


# ------------------------------------------------------------------ 검색광고 API
def make_signature(secret: str, timestamp: str, method: str, uri: str) -> str:
    message = "%s.%s.%s" % (timestamp, method, uri)
    digest = hmac.new(secret.encode("utf-8"), message.encode("utf-8"), hashlib.sha256).digest()
    return base64.b64encode(digest).decode("ascii")


def _ad_request(api_key: str, secret: str, customer: str, path: str, params: dict) -> dict:
    if not api_key or not secret or not customer:
        raise scraper.FetchError(
            "네이버 검색광고 API 키·시크릿·고객ID를 설정창에 넣어 주세요. "
            "(searchad.naver.com → 도구 → API 사용 관리)")
    query = urllib.parse.urlencode(params)
    timestamp = str(int(time.time() * 1000))
    headers = {
        "Content-Type": "application/json; charset=UTF-8",
        "X-Timestamp": timestamp,
        "X-API-KEY": api_key,
        "X-Customer": customer,
    }

    last_error = None
    # 서명 대상 uri 는 문서마다 해석이 갈려 두 가지를 순서대로 시도한다.
    for uri_for_sign in ("/keywordstool", "/keywordstool?" + query):
        headers["X-Signature"] = make_signature(secret, timestamp, "GET", uri_for_sign)
        url = AD_HOST + "/keywordstool?" + query
        try:
            final_url, raw, charset = scraper.http_get(url, timeout=20, extra_headers=headers)
            return json.loads(raw.decode("utf-8", "replace"))
        except scraper.FetchError as exc:
            last_error = exc
            if exc.status != 401:
                raise scraper.FetchError(_naver_error(exc.status, "")) from exc
            timestamp = str(int(time.time() * 1000))
            headers["X-Timestamp"] = timestamp
        except ValueError:
            raise scraper.FetchError("검색광고 응답을 해석하지 못했어요.") from None
    raise scraper.FetchError(_naver_error(401, "") if last_error else "검색광고 API 호출에 실패했어요.")


def _num(value) -> int:
    """'< 10' 처럼 오는 값도 숫자로 바꾼다."""
    if isinstance(value, (int, float)):
        return int(value)
    text = str(value or "").replace(",", "").strip()
    match = re.search(r"[0-9]+", text)
    if not match:
        return 0
    number = int(match.group(0))
    if "<" in text:
        return max(0, number - 1)
    return number


def keyword_volume(api_key: str, secret: str, customer: str, keywords: list[str]) -> dict:
    words = [w.strip() for w in keywords if isinstance(w, str) and w.strip()]
    if not words:
        raise scraper.FetchError("키워드를 하나 이상 넣어 주세요.")
    params = {
        "hintKeywords": ",".join(words[:5]),
        "showDetail": "1",
        "includeHintKeywords": "0",
        "biztpId": "",
        "event": "",
        "month": "",
    }
    data = _ad_request(api_key, secret, customer, "/keywordstool", params)
    rows = []
    for item in data.get("keywordList", []) or []:
        keyword = str(item.get("relKeyword", "")).strip()
        if not keyword:
            continue
        pc = _num(item.get("monthlyPcQcCnt"))
        mobile = _num(item.get("monthlyMobileQcCnt"))
        rows.append({
            "keyword": keyword,
            "pc": pc,
            "mobile": mobile,
            "total": pc + mobile,
            "competition": str(item.get("compIdx", "")).strip() or "-",
            "depth": str(item.get("plAvgDepth", "")).strip() or "-",
        })
    rows.sort(key=lambda x: x["total"], reverse=True)
    return {"keywords": rows[:20], "count": len(rows)}


def analyze(query: str, client_id: str, client_secret: str,
            ad_key: str, ad_secret: str, ad_customer: str, key_type: str = "auto") -> dict:
    """블로그 상위글 + 연관 키워드를 한 번에. 한쪽이 실패해도 다른 쪽은 살린다."""
    result = {"query": query.strip(), "blog": None, "keywords": None, "warnings": [],
              "endpoint": "", "endpoint_label": ""}
    try:
        result["blog"] = blog_search(client_id, client_secret, query, display=10, key_type=key_type)
        result["endpoint"] = result["blog"].get("endpoint", "")
        result["endpoint_label"] = result["blog"].get("endpoint_label", "")
    except scraper.FetchError as exc:
        result["warnings"].append("블로그 검색: " + exc.message)
    try:
        volume = keyword_volume(ad_key, ad_secret, ad_customer, [query.strip()])
        result["keywords"] = volume
    except scraper.FetchError as exc:
        result["warnings"].append("연관 키워드: " + exc.message)
    if not result["blog"] and not result["keywords"]:
        raise scraper.FetchError(" / ".join(result["warnings"]) or "키워드 분석에 실패했어요.")
    return result
