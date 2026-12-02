# -*- coding: utf-8 -*-
"""링크(URL)로 말투 학습하기 - 글 제목·본문·사진 구성을 긁어온다.

v4.2 에서 추가했다. 내 말투 학습함에 넣을 예시 글이 되도록, 읽기 좋은
본문만 남기고 사진이 문단 사이 어디에 놓였는지까지 함께 기록한다.

    article = linklearn.extract("https://blog.naver.com/...")
    article["title"], article["body"], article["layout"], article["images"]

네이버 블로그는 PC 주소(blog.naver.com/아이디/글번호)든 모바일 주소
(m.blog.naver.com/...)든 본문 주소(PostView.naver)로 바꿔 부른다.
스마트에디터 본문(se-main-container)과 예전 에디터 본문(postViewArea)을
모두 알아본다. 그 밖의 웹페이지는 본문 후보를 골라 읽는다.

표준 라이브러리만 쓴다. 막힌 사이트는 예외 대신 친절한 안내를 돌려준다.
"""
from __future__ import annotations

import re
from html.parser import HTMLParser
from urllib.parse import parse_qs, urlparse

from . import scraper

MAX_BODY = 30000
MAX_PARAGRAPHS = 500
MAX_IMAGES = 40
MAX_IMAGE_NOTE = 160

NAVER_POST_URL = ("https://blog.naver.com/PostView.naver?blogId=%s&logNo=%s"
                  "&redirect=Dlog&widgetTypeCall=true")

# 본문이 아닌 부분 (메뉴·바닥글·댓글·공유 등)
NOISE_WORDS = ("nav", "menu", "gnb", "lnb", "sidebar", "side-bar", "side_bar", "footer",
               "header", "comment", "reply", "related", "share", "social", "banner",
               "advert", "ad-", "adsby", "promo", "cookie", "popup", "breadcrumb",
               "pagination", "paging", "tag-list", "taglist", "sns", "toolbar", "byline",
               "recommend", "rank", "weather", "login", "subscribe", "newsletter")

SKIP_TAGS = {"script", "style", "noscript", "svg", "template", "select", "option",
             "button", "input", "textarea", "nav", "header", "footer", "aside", "form",
             "iframe", "video", "audio", "canvas", "object", "embed", "map"}

BLOCK_TAGS = {"p", "div", "li", "h1", "h2", "h3", "h4", "h5", "h6", "blockquote",
              "td", "th", "dd", "dt", "pre", "figcaption", "section", "article",
              "figure", "table", "tr", "ul", "ol"}

# 본문이 아니라서 버리는 짧은 줄 (블로그 UI 글자)
NOISE_LINES = {
    "본문 바로가기", "메뉴 바로가기", "블로그 홈", "블로그 메뉴", "내 블로그", "이웃블로그",
    "프롤로그", "블로그", "지도", "서재", "메모", "안부", "글쓰기", "이웃추가", "이웃추가하기",
    "URL 복사", "공유하기", "신고하기", "본문 기타 기능", "첫 댓글을 남겨보세요", "댓글 쓰기",
    "댓글쓰기", "인쇄", "이전", "다음", "전체글 보기", "화면 최상단으로 이동", "블로그 검색",
    "이 블로그에서 검색", "글 검색", "취소", "확인", "더보기", "접기", "펼치기", "동영상",
    "이미지", "사진", "지도", "링크", "파일", "스티커", "구독", "알림", "목록", "홈",
}

ICON_RE = re.compile(
    r"(sp_?icon|ico_|/icon/|/ico/|btn_|sprite|blank\.gif|spacer|pixel\.gif|"
    r"logo|profile|preset|emoji|emoticon|badge|loading|spinner|dot\.)", re.I)
FILE_NAME_RE = re.compile(
    r"^(img|image|photo|kakaotalk|screenshot|screen shot|unnamed|dsc|pxl|"
    r"received|다운로드|캡처|사진)[\s_\-\.]?\d*$", re.I)
EMOJI_RE = re.compile(
    "[\U0001F300-\U0001FAFF\U0001F000-\U0001F2FF\U00002600-\U000027BF"
    "\U0000FE00-\U0000FE0F\U00002B00-\U00002BFF\U0001F900-\U0001F9FF]+")

NAVER_REGION_RES = (
    re.compile(r'<div[^>]*class="[^"]*\bse-main-container\b[^"]*"', re.I),
    re.compile(r'<div[^>]*id="postViewArea"', re.I),
)
DIV_TOKEN_RE = re.compile(r"<(/?)div\b[^>]*>", re.I)


class LinkError(scraper.FetchError):
    """링크에서 글을 읽지 못했을 때 (친절한 한국어 메시지)."""


def naver_post_url(url: str) -> str | None:
    """네이버 블로그 주소(PC·모바일·본문)를 본문 주소로 바꾼다."""
    raw = (url or "").strip()
    if not re.match(r"^https?://", raw):
        return None
    parsed = urlparse(raw)
    host = (parsed.netloc or "").lower()
    if not host.endswith("blog.naver.com"):
        return None
    query = parse_qs(parsed.query or "")
    blog_id = (query.get("blogId") or [""])[0].strip()
    log_no = (query.get("logNo") or [""])[0].strip()
    if not blog_id or not log_no:
        match = re.match(r"^/([A-Za-z0-9_\-]+)/(\d{6,})", parsed.path or "")
        if match:
            blog_id, log_no = match.group(1), match.group(2)
    if not re.match(r"^[A-Za-z0-9_\-]{1,40}$", blog_id or "") or not re.match(r"^\d{6,}$", log_no or ""):
        return None
    return NAVER_POST_URL % (blog_id, log_no)


def _region(html: str) -> tuple[str, bool]:
    """네이버 본문 상자를 찾아 그 안쪽만 돌려준다. (본문, 찾았는지)"""
    for pattern in NAVER_REGION_RES:
        match = pattern.search(html)
        if not match:
            continue
        start = match.start()
        depth = 0
        for token in DIV_TOKEN_RE.finditer(html, start):
            text = token.group(0)
            if token.group(1):
                depth -= 1
                if depth == 0:
                    return html[match.end():token.start()], True
            elif not text.rstrip().endswith("/>"):
                depth += 1
        return html[match.end():], True
    return html, False


def _is_noise(tag: str, attrs: dict) -> bool:
    if tag in ("div", "section", "article", "ul", "ol", "span"):
        joined = (attrs.get("class", "") + " " + attrs.get("id", "")).lower()
        if joined.strip() and any(word in joined for word in NOISE_WORDS):
            return True
    return False


def _clean_line(text: str) -> str:
    text = text.replace("\u200b", "").replace("\ufeff", "")
    text = EMOJI_RE.sub(" ", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def _looks_like_caption(attrs: dict) -> bool:
    joined = (attrs.get("class", "") + " " + attrs.get("id", "")).lower()
    return "caption" in joined or "figcaption" in joined


class ArticleParser(HTMLParser):
    """본문 문단과 사진을 문서 순서대로 모은다.

    self.blocks: [{"type": "text", "text": ...} | {"type": "image", ...}]
    """

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.title_parts: list[str] = []
        self.meta: dict[str, str] = {}
        self.blocks: list[dict] = []
        self._buf: list[str] = []
        self._in_title = False
        self._skip_stack: list[str] = []
        self._cap_stack: list[str] = []
        self._cap_buf: list[str] = []
        self.text_count = 0
        self._article_depth = 0

    # -- helpers
    def _flush(self) -> None:
        text = _clean_line("".join(self._buf))
        self._buf = []
        if len(text) < 2:
            return
        if text in NOISE_LINES or text.isdigit():
            return
        if re.fullmatch(r"[\d./\s년월일:]+", text):
            return
        if self.blocks and self.blocks[-1].get("type") == "text" and self.blocks[-1]["text"] == text:
            return
        if sum(1 for b in self.blocks if b["type"] == "text") >= MAX_PARAGRAPHS:
            return
        self.text_count += 1
        self.blocks.append({"type": "text", "text": text})

    def _assign_caption(self) -> None:
        caption = _clean_line("".join(self._cap_buf))
        self._cap_buf = []
        if not caption:
            return
        for block in reversed(self.blocks):
            if block["type"] == "image" and not block.get("caption"):
                block["caption"] = caption[:MAX_IMAGE_NOTE]
                return
        self._buf.append(caption)
        self._flush()

    def _add_image(self, attrs: dict) -> None:
        src = (attrs.get("data-lazy-src") or attrs.get("data-src")
               or attrs.get("data-original") or attrs.get("src") or "").strip()
        if not src or src.startswith("data:") or not re.match(r"^https?://", src):
            return
        if len(src) > 900 or ICON_RE.search(src):
            return
        width = attrs.get("data-width") or attrs.get("width") or ""
        height = attrs.get("data-height") or attrs.get("height") or ""
        try:
            if width and int(re.sub(r"\D", "", width) or 0) < 80:
                return
            if height and int(re.sub(r"\D", "", height) or 0) < 80:
                return
        except ValueError:
            pass
        if len(self._images()) >= MAX_IMAGES:
            return
        alt = _clean_line(attrs.get("alt") or "")
        if FILE_NAME_RE.match(alt) or len(alt) > MAX_IMAGE_NOTE:
            alt = ""
        existing = self._images()
        self.blocks.append({
            "type": "image",
            "index": len(existing) + 1,
            "src": src,
            "alt": alt,
            "caption": "",
            "after_paragraph": self.text_count + (1 if self._buf else 0),
        })

    def _images(self) -> list[dict]:
        return [block for block in self.blocks if block["type"] == "image"]

    # -- HTMLParser hooks
    def handle_starttag(self, tag: str, attrs_list) -> None:
        tag = tag.lower()
        attrs = {k.lower(): (v or "") for k, v in attrs_list}
        if tag in SKIP_TAGS or _is_noise(tag, attrs):
            self._skip_stack.append(tag)
            return
        if self._skip_stack:
            return
        if tag == "meta":
            key = (attrs.get("property") or attrs.get("name") or "").lower()
            if key and attrs.get("content"):
                self.meta.setdefault(key, attrs["content"].strip())
            return
        if tag == "title":
            self._in_title = True
            return
        if tag == "article" or tag == "main":
            self._article_depth += 1
            return
        if _looks_like_caption(attrs) or tag == "figcaption":
            self._cap_stack.append(tag)
            return
        if tag == "img":
            self._add_image(attrs)
            return
        if tag == "br":
            self._flush()
            return
        if tag in BLOCK_TAGS:
            self._flush()

    def handle_startendtag(self, tag: str, attrs_list) -> None:
        tag = tag.lower()
        if tag in ("img", "br", "meta"):
            self.handle_starttag(tag, attrs_list)
            if tag == "img":
                return
        # 스스로 닫히는 태그는 닫는 태그가 오지 않는다.

    def handle_endtag(self, tag: str) -> None:
        tag = tag.lower()
        if self._skip_stack:
            if tag == self._skip_stack[-1] or tag in SKIP_TAGS:
                # 같은 이름이 겹쳐 쌓였을 때는 하나만 닫는다.
                if tag in self._skip_stack:
                    while self._skip_stack:
                        popped = self._skip_stack.pop()
                        if popped == tag:
                            break
            return
        if self._cap_stack:
            if tag == self._cap_stack[-1]:
                self._cap_stack.pop()
                if not self._cap_stack:
                    self._assign_caption()
            return
        if tag == "title":
            self._in_title = False
            return
        if tag in ("article", "main"):
            self._article_depth = max(0, self._article_depth - 1)
            return
        if tag in BLOCK_TAGS:
            self._flush()

    def handle_data(self, data: str) -> None:
        if not data:
            return
        if self._in_title:
            self.title_parts.append(data)
            return
        if self._skip_stack:
            return
        if self._cap_stack:
            self._cap_buf.append(data)
            return
        if data.strip():
            self._buf.append(data)
            if len("".join(self._buf)) > 2000:
                self._flush()

    def close(self) -> None:
        super().close()
        self._flush()
        if self._cap_stack:
            self._assign_caption()


def _layout_text(paragraph_count: int, images: list[dict]) -> str:
    if not images:
        return "사진 없음 · 글 문단 %d개" % paragraph_count
    parts = ["사진 %d장" % len(images), "글 문단 %d개" % paragraph_count]
    positions = [max(0, int(image.get("after_paragraph") or 0)) for image in images]
    parts.append("사진 위치: " + ", ".join(str(pos) for pos in positions) + "번째 문단 뒤")
    captions = [str(image.get("caption") or image.get("alt") or "").strip() for image in images]
    captions = [caption for caption in captions if caption]
    if captions:
        parts.append("사진 설명: " + " / ".join(
            "%d) %s" % (index + 1, caption) for index, caption in enumerate(captions)))
    else:
        parts.append("사진 설명 없음")
    if len(images) >= 2 and paragraph_count:
        gaps = [b - a for a, b in zip([-1] + positions[:-1], positions)]
        average = sum(gaps) / float(len(gaps))
        if average <= 1.5:
            parts.append("사진을 거의 문단마다 한 장씩 자주 넣음")
        elif average <= 3:
            parts.append("사진을 두세 문단마다 한 장씩 넣음")
        else:
            parts.append("사진을 띄엄띄엄 넣음")
    return " · ".join(parts)


def _clean_title(title: str) -> str:
    title = re.sub(r"\s+", " ", str(title or "")).strip()
    title = re.sub(r"\s*[:|\-–]\s*네이버\s*블로그\s*$", "", title)
    title = re.sub(r"\s*[:|\-–]\s*네이버\s*포스트\s*$", "", title)
    return title[:300]


def _title_from(parser: ArticleParser) -> str:
    title = (parser.meta.get("og:title") or "").strip()
    if not title:
        title = " ".join(part.strip() for part in parser.title_parts if part.strip())
    return _clean_title(title)


def _page_title(html: str) -> str:
    """본문 영역 밖의 <title>·og:title 에서 제목을 읽는다. (네이버 블로그용)"""
    parser = scraper.PageParser()
    try:
        parser.feed(html)
        parser.close()
    except Exception:  # noqa: BLE001
        pass
    title = (parser.meta.get("og:title") or "").strip()
    if not title:
        title = " ".join(part.strip() for part in parser.title_parts if part.strip())
    return _clean_title(title)


def extract(url: str, timeout: int = 15) -> dict:
    """링크에서 (제목, 본문, 사진 구성)을 읽어 온다.

    실패하면 scraper.FetchError(친절한 한국어 메시지)를 낸다.
    """
    raw = (url or "").strip()
    if not re.match(r"^https?://", raw):
        raise LinkError("링크는 http:// 또는 https:// 로 시작해야 해요. 예: "
                        "https://blog.naver.com/아이디/123456789")
    naver_url = naver_post_url(raw)
    target = naver_url or raw
    final_url, data, charset = scraper.http_get(target, timeout=timeout)
    html = scraper.decode_body(data, charset)
    page_title = ""

    if naver_url:
        page_title = _page_title(html)
        html, found = _region(html)
        if not found and ("블로그 아이디가 필요해요" in html or "잘못된 접근" in html):
            raise LinkError("네이버 블로그 글을 열지 못했어요. 글 주소가 맞는지 확인하거나, "
                            "휴대폰에서 본 글 주소(m.blog.naver.com/...)를 넣어 주세요.")
    elif len(html) > 2_000_000:
        html = html[:2_000_000]

    parser = ArticleParser()
    try:
        parser.feed(html)
        parser.close()
    except Exception:  # noqa: BLE001 - 깨진 마크업은 모은 만큼만 쓴다
        pass

    paragraphs = [block["text"] for block in parser.blocks if block["type"] == "text"]
    images = [block for block in parser.blocks if block["type"] == "image"]
    body = "\n\n".join(paragraphs)[:MAX_BODY]

    title = _title_from(parser) or page_title
    if not title:
        title = (paragraphs[0][:80] if paragraphs else "")

    result = {
        "url": raw,
        "final_url": naver_url or final_url,
        "kind": "naver" if naver_url else "web",
        "title": title,
        "body": body,
        "paragraphs": len(paragraphs),
        "chars": len(body),
        "images": images,
        "image_count": len(images),
        "layout": _layout_text(len(paragraphs), images),
        "note": "",
        "warning": "",
    }
    result["note"] = ("링크에서 가져온 글 · " + result["layout"])[:300]

    if len(body) < 60:
        hint = ("네이버 블로그 글 주소인지 확인해 주세요. (예: "
                "https://blog.naver.com/아이디/123456789)")
        if not naver_url:
            hint = "본문이 사진만 있거나 자동 수집을 막아 둔 페이지일 수 있어요."
        raise LinkError("글 내용을 충분히 읽지 못했어요. " + hint)

    lowered = body[:1500].lower()
    if any(marker in lowered for marker in ("자동입력 방지", "비정상적인 접근", "captcha")):
        raise LinkError("이 페이지가 자동 수집을 막고 있어요. 글 내용을 직접 복사해 "
                        "[직접 쓰기]로 넣어 주세요.")

    if len(paragraphs) < 3:
        result["warning"] = ("문단이 적게 읽혔어요. 사진으로 된 글이라면 [사진으로 추가]를 "
                             "써 보세요.")
    return result
