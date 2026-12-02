# -*- coding: utf-8 -*-
"""1단계: 상품·정보 페이지에서 제목, 설명, 본문, 가격/스펙 단서를 긁어온다.

표준 라이브러리만 사용한다. 막힌 사이트는 예외 대신 친절한 안내를 돌려준다.
"""
from __future__ import annotations

import gzip
import json
import re
import urllib.error
import urllib.request
import zlib
from html.parser import HTMLParser

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36")

MAX_BYTES = 4_000_000
MAX_TEXT = 12_000

BLOCK_MARKERS = ("access denied", "자동입력 방지", "비정상적인 접근", "잠시만 기다려",
                 "captcha", "보안 확인", "차단")

SPEC_WORDS = ("성분", "전성분", "함량", "용량", "중량", "규격", "소재", "재질", "사이즈",
              "색상", "원산지", "제조국", "제조사", "브랜드", "유통기한", "사용기간",
              "인증", "피부타입", "주의사항", "보관방법", "재료", "원료", "열량",
              "나트륨", "당류", "단백질", "kcal", "칼로리", "구성", "옵션")

NAV_NOISE = {"로그인", "회원가입", "장바구니", "바로가기", "공지사항", "고객센터",
             "이용약관", "개인정보처리방침", "전체메뉴", "카테고리", "검색", "홈"}

PRICE_RE = re.compile(r"([0-9][0-9,]{2,})\s*원")
JSONLD_PRICE_RE = re.compile(r'"price"\s*:\s*"?([0-9]{3,}(?:\.[0-9]+)?)"?')


class FetchError(Exception):
    def __init__(self, message: str, status: int = 0):
        super().__init__(message)
        self.message = message
        self.status = status


def http_get(url: str, timeout: int = 15, extra_headers: dict | None = None) -> tuple[str, bytes, str]:
    """(최종 주소, 본문 바이트, charset) 을 돌려준다."""
    if not re.match(r"^https?://", url or ""):
        raise FetchError("주소는 http:// 또는 https:// 로 시작해야 해요.")
    headers = {
        "User-Agent": UA,
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "ko-KR,ko;q=0.9,en;q=0.6",
        "Accept-Encoding": "gzip",
        "Connection": "close",
    }
    if extra_headers:
        headers.update(extra_headers)
    req = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read(MAX_BYTES)
            encoding = (resp.headers.get("Content-Encoding") or "").lower()
            charset = resp.headers.get_content_charset() or ""
            final_url = resp.geturl()
    except urllib.error.HTTPError as exc:
        raise FetchError(_http_error_message(exc.code), exc.code) from exc
    except urllib.error.URLError as exc:
        reason = str(getattr(exc, "reason", exc))
        if "timed out" in reason.lower() or "timeout" in reason.lower():
            raise FetchError("사이트 응답이 너무 늦어요. 잠시 뒤 다시 시도해 주세요.")
        raise FetchError("주소에 연결하지 못했어요. 인터넷 연결과 주소를 확인해 주세요.") from exc
    except TimeoutError as exc:
        raise FetchError("사이트 응답이 너무 늦어요. 잠시 뒤 다시 시도해 주세요.") from exc
    except Exception as exc:  # noqa: BLE001 - 원인을 사용자 말로 바꾼다
        raise FetchError("페이지를 가져오지 못했어요. (%s)" % type(exc).__name__) from exc

    if encoding == "gzip":
        try:
            raw = gzip.decompress(raw)
        except OSError:
            pass
    elif encoding == "deflate":
        try:
            raw = zlib.decompress(raw, -zlib.MAX_WBITS)
        except zlib.error:
            pass
    return final_url, raw, charset


def _http_error_message(code: int) -> str:
    if code in (401, 403):
        return "이 사이트가 자동 수집을 막고 있어요. 상품명과 설명을 직접 붙여넣어 주세요."
    if code == 404:
        return "페이지를 찾을 수 없어요. 주소가 맞는지 확인해 주세요."
    if code == 429:
        return "이 사이트가 요청을 너무 많이 받았다고 해요. 잠시 뒤 다시 시도해 주세요."
    if code >= 500:
        return "사이트 쪽에 일시적인 문제가 있어요. 잠시 뒤 다시 시도해 주세요."
    return "페이지를 가져오지 못했어요. (오류 %d)" % code


def decode_body(raw: bytes, charset: str = "") -> str:
    candidates = []
    if charset:
        candidates.append(charset)
    head = raw[:4096].decode("ascii", "ignore")
    match = re.search(r'charset\s*=\s*["\']?([A-Za-z0-9_\-]+)', head)
    if match:
        candidates.append(match.group(1))
    candidates.extend(["utf-8", "cp949", "euc-kr"])
    for enc in candidates:
        try:
            return raw.decode(enc)
        except (UnicodeDecodeError, LookupError):
            continue
    return raw.decode("utf-8", "replace")


def strip_tags(fragment: str) -> str:
    fragment = re.sub(r"(?is)<(script|style)[^>]*>.*?</\1>", " ", fragment)
    fragment = re.sub(r"(?s)<[^>]+>", " ", fragment)
    fragment = (fragment.replace("&nbsp;", " ").replace("&amp;", "&")
                .replace("&lt;", "<").replace("&gt;", ">").replace("&quot;", '"')
                .replace("&#39;", "'"))
    return re.sub(r"\s+", " ", fragment).strip()


class PageParser(HTMLParser):
    """제목, 메타 설명, 본문 텍스트, 이미지 수를 모은다."""

    BLOCK_TAGS = {"p", "div", "br", "li", "tr", "h1", "h2", "h3", "h4", "h5", "h6",
                  "section", "article", "td", "th", "dt", "dd", "ul", "ol", "table",
                  "header", "footer", "aside", "main", "figcaption", "nav"}
    # 머리글·메뉴·바닥글은 본문이 아니라서 건너뛰다 (연합뉴스 같은 사이트의 메뉴 목록 제거)
    SKIP_TAGS = {"script", "style", "noscript", "svg", "template", "iframe", "select",
                 "nav", "header", "footer", "aside"}

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.title_parts: list[str] = []
        self.meta: dict[str, str] = {}
        self.lines: list[str] = []
        self._buf: list[str] = []
        self._skip_depth = 0
        self._in_title = False
        self.image_count = 0

    # -- helpers
    def _flush(self) -> None:
        text = re.sub(r"\s+", " ", "".join(self._buf)).strip()
        self._buf = []
        if len(text) >= 2:
            self.lines.append(text)

    def _handle_meta(self, attrs: dict) -> None:
        key = (attrs.get("property") or attrs.get("name") or attrs.get("itemprop") or "").lower()
        content = attrs.get("content") or ""
        if key and content:
            self.meta.setdefault(key, content.strip())

    # -- HTMLParser hooks
    def handle_starttag(self, tag: str, attrs_list) -> None:
        tag = tag.lower()
        attrs = {k.lower(): (v or "") for k, v in attrs_list}
        if tag in self.SKIP_TAGS:
            self._skip_depth += 1
            return
        if tag == "meta":
            self._handle_meta(attrs)
        elif tag == "title":
            self._in_title = True
        elif tag == "img":
            self.image_count += 1
        elif tag in self.BLOCK_TAGS:
            self._flush()

    def handle_startendtag(self, tag: str, attrs_list) -> None:
        self.handle_starttag(tag, attrs_list)

    def handle_endtag(self, tag: str) -> None:
        tag = tag.lower()
        if tag in self.SKIP_TAGS:
            self._skip_depth = max(0, self._skip_depth - 1)
            return
        if tag == "title":
            self._in_title = False
        elif tag in self.BLOCK_TAGS:
            self._flush()

    def handle_data(self, data: str) -> None:
        if self._in_title:
            self.title_parts.append(data)
        if self._skip_depth:
            return
        if data and data.strip():
            self._buf.append(data)
            if len("".join(self._buf)) > 1500:
                self._flush()

    def close(self) -> None:
        super().close()
        self._flush()


def _extract_prices(text: str, html: str) -> list[str]:
    found: list[str] = []
    for match in PRICE_RE.finditer(text):
        value = match.group(0).replace(" ", "")
        if value not in found:
            found.append(value)
        if len(found) >= 8:
            break
    if len(found) < 2:
        for match in JSONLD_PRICE_RE.finditer(html):
            value = match.group(1)
            try:
                value = "{:,}원".format(int(float(value)))
            except ValueError:
                continue
            if value not in found:
                found.append(value)
            if len(found) >= 8:
                break
    return found[:6]


def _extract_specs(lines: list[str]) -> list[str]:
    specs: list[str] = []
    for line in lines:
        if len(line) > 220:
            continue
        lower = line.lower()
        if any(word.lower() in lower for word in SPEC_WORDS):
            if line not in specs:
                specs.append(line)
        if len(specs) >= 14:
            break
    return specs


def naver_blog_view_url(url: str) -> str | None:
    """네이버 블로그는 본문이 iframe 안에 있어서 글 주소를 본문 주소로 바꿔 준다."""
    match = re.match(r"^https?://(?:m\.)?blog\.naver\.com/([A-Za-z0-9_\-]+)/(\d{6,})", url or "")
    if not match:
        return None
    return ("https://blog.naver.com/PostView.naver?blogId=%s&logNo=%s"
            "&redirect=Dlog&widgetTypeCall=true" % (match.group(1), match.group(2)))


def scrape(url: str, timeout: int = 15) -> dict:
    target = naver_blog_view_url(url) or url
    final_url, raw, charset = http_get(target, timeout=timeout)
    html = decode_body(raw, charset)

    parser = PageParser()
    try:
        parser.feed(html)
        parser.close()
    except Exception:  # noqa: BLE001 - 깨진 마크업은 모은 만큼만 쓴다
        pass

    title = " ".join(part.strip() for part in parser.title_parts if part.strip())
    title = re.sub(r"\s+", " ", title).strip()
    if not title:
        title = parser.meta.get("og:title", "").strip()

    description = (parser.meta.get("og:description")
                   or parser.meta.get("description")
                   or parser.meta.get("twitter:description") or "").strip()

    # 본문 정리: 잡음 제거, 중복 제거
    lines: list[str] = []
    seen: set[str] = set()
    for line in parser.lines:
        stripped = line.strip()
        if stripped in NAV_NOISE or len(stripped) < 2:
            continue
        if stripped.isdigit():
            continue
        if stripped in seen:
            continue
        seen.add(stripped)
        lines.append(stripped)
        if sum(len(x) + 1 for x in lines) > MAX_TEXT:
            break

    text = "\n".join(lines)
    lowered = (title + " " + text[:2000]).lower()
    blocked = any(marker in lowered for marker in BLOCK_MARKERS) and len(text) < 1200

    result = {
        "url": url,
        "final_url": url if target != url else final_url,
        "title": title[:300],
        "description": description[:1200],
        "text": text,
        "prices": _extract_prices(text, html),
        "specs": _extract_specs(lines),
        "images": parser.image_count,
        "chars": len(text),
        "blocked": blocked,
    }
    if blocked or (len(text) < 120 and not description):
        result["warning"] = ("이 사이트가 자동 수집을 막았거나 내용이 거의 없어요. "
                             "상품명과 설명을 아래 칸에 직접 붙여넣어 주세요.")
    return result
