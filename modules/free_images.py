# -*- coding: utf-8 -*-
"""글에 어울리는 '저작권 걱정 없는' 무료 사진 찾기 (v4.1).

- 위키미디어 커먼즈(Wikimedia Commons): API 키 없이 바로 동작.
  CC0 / 퍼블릭 도메인 / CC BY / CC BY-SA 만 통과시키고, NC(비상업)·ND(변형금지)·
  GFDL 단독 같은 사진은 걸러 낸다.
- 펙셀스(Pexels)·픽사베이(Pixabay): 설정에 무료 API 키를 넣으면 함께 검색한다.
  (상업적 이용 가능·출처 표기 불필요)
- 내려받기는 server.py 의 /api/free-images/download 프록시가 맡는다. (CORS 없이 저장)

표준 라이브러리만 쓴다.
"""
from __future__ import annotations

import html
import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request

COMMONS_API = "https://commons.wikimedia.org/w/api.php"
PEXELS_API = "https://api.pexels.com/v1/search"
PIXABAY_API = "https://pixabay.com/api/"

UA = "SosoBlogStudio/4.5.0 (local desktop blog writing app)"
TIMEOUT = 15
DOWNLOAD_TIMEOUT = 30
MAX_IMAGE_BYTES = 12_000_000

# 내려받기 프록시가 열어 줄 곳 (그 밖의 주소는 거절)
DOWNLOAD_HOSTS = ("upload.wikimedia.org", "thumb.wikimedia.org", "commons.wikimedia.org",
                  "images.pexels.com", "cdn.pixabay.com", "pixabay.com")

TAG_RE = re.compile(r"<[^>]+>")

# 사진 제목·설명에 이런 말이 있으면 보여 주지 않는다. (아이와 함께 보는 블로그)
BLOCK_RE = re.compile(
    r"\b(nude|nudity|naked|topless|erotic|porn|pornography|sexual|genital|genitals|"
    r"masturbat\w*|fetish|lingerie|bondage|prostitut\w*|brothel|nazi|swastika|hitler|"
    r"execution|corpse|gore|bloody|wound|autopsy|syringe|overdose|cocaine|heroin|"
    r"marijuana|cannabis|cigarette|smoking|firearm|rifle|handgun)\b",
    re.IGNORECASE)
BLOCK_KO = ("누드", "나체", "음란", "포르노", "성인용", "시체", "흡연", "담배", "총기", "마약")
# 사진이 아니라 도해·로고라서 블로그 사진으로 어울리지 않는 것
SKIP_TITLE_RE = re.compile(
    r"\b(diagram|schematic|screenshot|logo|icon|clipart|infographic|poster|advert\w*|"
    r"chart|graph|banknote|stamp|coat of arms|engraving|lithograph)\b",
    re.IGNORECASE)
# v4.3: 어떤 글이든 뺀다. 지도·도해·문장(엠블럼)·깃발·옛 사진·초상화는 블로그 사진이 아니다.
NEVER_SCENE_RE = re.compile(
    r"\b(portrait of|portrait photograph|portraits?|self-portrait|historical|history of|"
    r"19th|18th|17th|20th|century|old photograph|vintage photograph|black and white|b&w|"
    r"monochrome|engraving|lithograph|woodcut|etching|map|maps|diagram|schematic|logo|"
    r"coat of arms|flag|emblem|seal of|postcard|advertisement|panorama|skyline|cityscape|"
    r"aerial view|aerial photograph|satellite image)\b",
    re.IGNORECASE)
# v4.3: 화장품·제품 글에 건물·거리·풍경 사진이 섞여 나오는 문제를 막는다.
# 여행·장소 글(place)에서는 일부러 허용한다.
BUILDING_SCENE_RE = re.compile(
    r"\b(building|buildings|architecture|architectural|facade|façade|exterior|interior of|"
    r"street|streets|street scene|plaza|museum|church|cathedral|chapel|basilica|palace|"
    r"castle|fortress|bridge|station|railway|train platform|skyscraper|tower|towers|"
    r"monument|memorial|ruins|temple|shrine|downtown|city view|city centre|city center|"
    r"town hall|library building|apartment building|house exterior|lighthouse|cemetery|"
    r"storefront|store front|shop front|shop window|high street|fountain|\bstore\b)\b",
    re.IGNORECASE)
# 커머즈 분류 이름으로도 한 번 더 걸러 낸다. (제목에 안 나와도 분류에 있는 경우)
BUILDING_CATEGORY_RE = re.compile(
    r"(buildings?\b|architecture|churches|cathedrals|museums?|palaces?|castles?|bridges?|"
    r"railway stations?|skyscrapers?|towers?\b|cityscapes?|streets?\b|town halls?|"
    r"monuments? and memorials|ruins\b)",
    re.IGNORECASE)
# 어떤 글에도 안 어울리는 분류 (지도·초상화·엠블럼·깃발·역사 사진)
NEVER_CATEGORY_RE = re.compile(
    r"(maps? of|maps?\b|portraits?\b|coats of arms|flags?\b|historical images|"
    r"history of|(18|19|20)th-century)",
    re.IGNORECASE)
# 글에 맞는 사진이 0~1장일 때 다시 시도할 '안전한' 검색어. (건물·풍경이 거의 없는 것)
SAFE_TOPICS = (
    ("skincare", ("화장품", "크림", "로션", "세럼", "에센스", "앰플", "립", "뷰티", "피부",
                  "클렌징", "선크림", "자외선", "각질", "풋크림", "샴푸", "향수"),
     ("cosmetic jar flatlay", "skincare bottle hand", "cream texture closeup")),
    ("food", ("맛집", "음식", "요리", "국", "반찬", "김치", "빵", "커피", "카페", "식당",
              "메뉴", "도시락", "간식"),
     ("homemade food bowl table", "korean side dish closeup", "coffee cup wooden table")),
    ("parenting", ("육아", "아이", "아들", "딸", "초등", "학교", "가방", "한자", "숙제",
                   "유치원", "학원", "준비물"),
     ("child backpack school", "kids desk study home", "mother child hands craft")),
    ("cleaning", ("청소", "세탁", "정리", "빨래", "수납", "걸레", "먼지"),
     ("folded towels basket", "cleaning spray bottle cloth", "organized shelf home")),
    ("kitchen", ("주방", "설거지", "수세미", "행주", "냉장고", "반찬통", "조리"),
     ("kitchen sink sponge", "lunch box homemade", "kitchen counter utensils")),
    ("winter", ("겨울", "보습", "패딩", "난방", "가습", "온수", "핫팩"),
     ("hand cream tube", "warm blanket home", "winter socks feet")),
)
# 오래된 흑백 사진·판화·광고는 블로그 사진으로 어색해서 뒤로 미룬다.
OLDTIME_RE = re.compile(
    r"(black and white|b&w|monochrome|(18|19)\d\d|engraving|lithograph|woodcut|"
    r"painting|drawing|archive|historic|\bLOC\b|nclc|advertisement|\$[0-9])",
    re.IGNORECASE)
# 분류 이름에 이런 말이 있으면 옛 사진·광고로 본다.
OLD_CATEGORY_RE = re.compile(
    r"((18|19)\d\d|advertisement|black-and-white|historical images|archive|engraving|"
    r"paintings?\b|drawings?\b|oil on canvas|prints?\b)",
    re.IGNORECASE)
# 커먼즈가 직접 고른 '좋은 사진' 분류는 앞으로 당긴다.
GOOD_CATEGORY_RE = re.compile(r"(quality images|featured pictures)", re.IGNORECASE)
# 커먼즈 검색에서 흑백 사진·판화·그림 분류는 아예 빼고 찾는다. (결과 품질이 크게 달라진다)
COMMONS_FILTER = (' filetype:bitmap -incategory:"Black_and_white_photographs"'
                  ' -incategory:"Engravings" -incategory:"Lithographs"'
                  ' -incategory:"Paintings" -incategory:"Drawings" -incategory:"Prints"')

LICENSE_INFO = {
    "cc0": {"id": "cc0", "label": "상업적 이용 가능 · 무료", "badge": "free",
            "short": "CC0", "attribution": False,
            "url": "https://creativecommons.org/publicdomain/zero/1.0/",
            "note": "저작권자가 권리를 모두 내놓은 사진이라 출처를 적지 않아도 됩니다."},
    "pd": {"id": "pd", "label": "상업적 이용 가능 · 무료", "badge": "free",
           "short": "퍼블릭 도메인", "attribution": False,
           "url": "https://commons.wikimedia.org/wiki/Commons:Copyright_tags#Public_domain",
           "note": "저작권 보호 기간이 끝난 사진이라 출처를 적지 않아도 됩니다."},
    "by": {"id": "by", "label": "상업적 이용 가능 · CC BY 출처 표기", "badge": "attr",
           "short": "CC BY", "attribution": True,
           "url": "https://creativecommons.org/licenses/by/4.0/",
           "note": "사진 아래에 '사진: 촬영자 (CC BY)' 처럼 출처를 적어 주세요."},
    "by-sa": {"id": "by-sa", "label": "상업적 이용 가능 · CC BY-SA 출처 표기", "badge": "attr",
              "short": "CC BY-SA", "attribution": True,
              "url": "https://creativecommons.org/licenses/by-sa/4.0/",
              "note": "출처를 적고, 사진을 고쳐 쓸 때는 같은 조건(CC BY-SA)으로 공개해 주세요."},
}

SOURCE_LABELS = {"commons": "위키미디어 커먼즈", "pexels": "펙셀스", "pixabay": "픽사베이"}

# 제미나이 키가 없을 때도 한국어 말을 영어 검색어로 바꿔 주는 작은 사전.
KO_EN_HINTS = {
    "육아": "parenting", "아이": "child", "아기": "baby", "어린이": "child", "아들": "boy",
    "딸": "girl", "가족": "family", "엄마": "mother", "아빠": "father", "학교": "school",
    "가방": "backpack", "책": "book", "공부": "study", "한자": "chinese characters",
    "치약": "toothbrush", "양치": "brushing teeth", "욕실": "bathroom", "세면대": "sink",
    "화장품": "cosmetics", "크림": "cream", "로션": "lotion", "세안": "face washing",
    "주방": "kitchen", "요리": "cooking", "음식": "food", "밥": "rice", "김치": "kimchi",
    "커피": "coffee", "카페": "cafe", "빵": "bread", "과일": "fruit", "채소": "vegetables",
    "장난감": "toys", "블록": "building blocks", "그림": "drawing", "색연필": "colored pencils",
    "태권도": "taekwondo", "수영": "swimming", "자전거": "bicycle", "공원": "park",
    "놀이터": "playground", "여행": "travel", "바다": "sea", "산": "mountain", "숲": "forest",
    "강릉": "gangneung", "겨울": "winter", "봄": "spring", "여름": "summer", "가을": "autumn",
    "눈": "snow", "비": "rain", "하늘": "sky", "노을": "sunset", "꽃": "flower", "식물": "plant",
    "강아지": "puppy", "개": "dog", "고양이": "cat", "청소": "cleaning", "세탁": "laundry",
    "정리": "organizing", "집": "home", "방": "room", "침실": "bedroom", "거실": "living room",
    "시장": "market", "지하철": "subway", "버스": "bus", "자동차": "car", "병원": "hospital",
    "약": "medicine", "마스크": "mask", "손씻기": "washing hands", "물": "water",
    "우유": "milk", "간식": "snack", "도시락": "lunch box", "김밥": "gimbap",
}


class ImageError(Exception):
    def __init__(self, message: str, status: int = 0):
        super().__init__(message)
        self.message = message
        self.status = status


# ------------------------------------------------------------------ 공통
def _text(value) -> str:
    return re.sub(r"\s+", " ", html.unescape(TAG_RE.sub(" ", str(value or "")))).strip()


def _meta_text(meta: dict, key: str) -> str:
    item = (meta or {}).get(key)
    if isinstance(item, dict):
        item = item.get("value")
    return _text(item)


def _request(url: str, *, headers: dict | None = None, data: bytes | None = None,
             timeout: int = TIMEOUT, max_bytes: int = MAX_IMAGE_BYTES) -> tuple[bytes, str]:
    head = {"User-Agent": UA, "Accept": "*/*", "Connection": "close"}
    if headers:
        head.update(headers)
    req = urllib.request.Request(url, data=data, headers=head,
                                 method="POST" if data is not None else "GET")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read(max_bytes)
            return raw, (resp.headers.get("Content-Type") or "").split(";")[0].strip().lower()
    except urllib.error.HTTPError as exc:
        raise ImageError(_http_message(exc.code), exc.code) from exc
    except urllib.error.URLError as exc:
        reason = str(getattr(exc, "reason", exc))
        if "timed out" in reason.lower():
            raise ImageError("사진 사이트 응답이 너무 늦어요. 잠시 뒤 다시 시도해 주세요.") from exc
        raise ImageError("사진 사이트에 연결하지 못했어요. 인터넷 연결을 확인해 주세요.") from exc
    except TimeoutError as exc:
        raise ImageError("사진 사이트 응답이 너무 늦어요. 잠시 뒤 다시 시도해 주세요.") from exc


def _http_message(status: int) -> str:
    if status == 401:
        return "API 키가 올바르지 않아요. 설정에서 키를 다시 확인해 주세요."
    if status == 403:
        return "이 키로는 사진을 찾을 수 없어요. 사이트에서 키 사용 설정을 확인해 주세요."
    if status == 429:
        return "사진 사이트의 무료 한도를 넘었어요. 잠시 뒤 다시 시도해 주세요."
    if status >= 500:
        return "사진 사이트에 일시적인 문제가 있어요. 잠시 뒤 다시 시도해 주세요."
    return "사진을 가져오지 못했어요. (%d)" % status


def _json(url: str, headers: dict | None = None, timeout: int = TIMEOUT) -> dict:
    raw, _ = _request(url, headers=headers, timeout=timeout, max_bytes=4_000_000)
    try:
        data = json.loads(raw.decode("utf-8", "replace"))
    except ValueError:
        raise ImageError("사진 사이트 응답을 해석하지 못했어요.") from None
    if not isinstance(data, dict):
        raise ImageError("사진 사이트 응답을 해석하지 못했어요.")
    return data


# ------------------------------------------------------------------ 라이선스
def classify_license(meta: dict) -> dict | None:
    """커먼즈 extmetadata 를 보고 '블로그에 써도 되는' 라이선스만 돌려준다."""
    meta = meta or {}
    short = _meta_text(meta, "LicenseShortName")
    code = _meta_text(meta, "License").lower().replace("_", "-")
    usage = _meta_text(meta, "UsageTerms").lower()
    blob = ("%s %s %s" % (short.lower(), code, usage)).strip()
    if not blob:
        return None

    # 비상업(NC)·변형금지(ND)·GFDL 단독은 건너뛴다.
    if "-nc" in blob or re.search(r"\b(nc|non-?commercial)\b", blob):
        return None
    if "-nd" in blob or re.search(r"\b(nd|no-?deriv\w*)\b", blob):
        return None
    if "gfdl" in blob and "cc-" not in blob and "cc " not in blob:
        return None
    if "fair use" in blob:
        return None

    if "cc0" in blob or "cc-zero" in blob or "zero" == code:
        return _license("cc0", short)
    if "public domain" in blob or code.startswith("pd") or "pd-" in code or code == "pd":
        return _license("pd", short)
    if "by-sa" in blob or "by sa" in blob or "share-alike" in blob or "sharealike" in blob:
        return _license("by-sa", short)
    if re.search(r"cc[- ]by", blob) or code.startswith("cc-by"):
        return _license("by", short)
    return None


def _license(kind: str, short: str) -> dict:
    info = dict(LICENSE_INFO[kind])
    name = re.sub(r"\s+", " ", str(short or "")).strip() or info["short"]
    info["name"] = name[:40]
    return info


def _blocked(*texts, allow_buildings: bool = False) -> bool:
    joined = " ".join(str(t or "") for t in texts)
    if BLOCK_RE.search(joined):
        return True
    if any(word in joined for word in BLOCK_KO):
        return True
    if NEVER_SCENE_RE.search(joined):
        return True
    if not allow_buildings and BUILDING_SCENE_RE.search(joined):
        return True
    return False


def _categories_text(page: dict) -> str:
    return " ".join(str((c or {}).get("title", "")) for c in (page.get("categories") or []))


def scene_allowed(title: str, description: str = "", author: str = "", categories: str = "",
                  allow_buildings: bool = False) -> bool:
    """v4.3: 건물·풍경·지도·옛 사진·초상화를 걷어 낸다. (여행·장소 글은 건물만 허용)"""
    if _blocked(title, description, author, allow_buildings=allow_buildings):
        return False
    cat_text = str(categories or "")
    if cat_text and NEVER_CATEGORY_RE.search(cat_text):
        return False
    if cat_text and not allow_buildings and BUILDING_CATEGORY_RE.search(cat_text):
        return False
    return True


# ------------------------------------------------------------------ 위키미디어 커먼즈
def _strip_query(url: str) -> str:
    parts = urllib.parse.urlsplit(url)
    return urllib.parse.urlunsplit((parts.scheme, parts.netloc, parts.path, "", ""))


def _thumb_variant(url: str, width: int) -> str:
    """커먼즈 썸네일 주소의 .../1400px-이름.jpg 를 .../420px-이름.jpg 로 바꾼다."""
    return re.sub(r"/\d+px-", "/%dpx-" % width, url, count=1)


def _commons_pages(term: str, limit: int) -> list:
    params = {
        "action": "query", "format": "json", "formatversion": "2",
        "generator": "search", "gsrsearch": COMMONS_FILTER.strip() + " " + term,
        "gsrnamespace": "6", "gsrlimit": str(max(6, min(30, int(limit or 8)))),
        "prop": "imageinfo|categories", "iiprop": "url|extmetadata|size|mime",
        "iiurlwidth": "1400", "cllimit": "60", "clshow": "!hidden",
    }
    data = _json(COMMONS_API + "?" + urllib.parse.urlencode(params))
    pages = ((data.get("query") or {}).get("pages") or [])
    if isinstance(pages, dict):  # formatversion=1 로 올 때
        pages = list(pages.values())
    return pages


def search_commons(query: str, limit: int = 8, lang: str = "",
                   allow_buildings: bool = False) -> list[dict]:
    q = str(query or "").strip()
    if not q:
        return []
    words = [word for word in re.split(r"[^0-9A-Za-z가-힣]+", q.lower())
             if len(word) >= 3 and word not in ("the", "and", "with", "for", "from")]
    pages = _commons_pages(q, limit)
    # 낱말이 많은 검색어는 커먼즈가 너무 좁게 찾는다. 없으면 낱말을 줄여 한 번 더.
    for shorter in (" ".join(words[:2]), words[0] if words else ""):
        if pages or not shorter or shorter == q.lower():
            continue
        pages = _commons_pages(shorter, limit)
    out: list[dict] = []
    for page in pages:
        info = (page.get("imageinfo") or [{}])[0] if isinstance(page, dict) else {}
        mime = str(info.get("mime") or "").lower()
        if mime not in ("image/jpeg", "image/png", "image/webp"):
            continue
        width, height = int(info.get("width") or 0), int(info.get("height") or 0)
        if width < 640 or height < 420:
            continue
        meta = info.get("extmetadata") or {}
        license_info = classify_license(meta)
        if not license_info:
            continue
        if _meta_text(meta, "Restrictions"):
            continue
        title = _text(str(page.get("title") or "").replace("File:", ""))
        if not title or SKIP_TITLE_RE.search(title):
            continue
        description = _meta_text(meta, "ImageDescription")[:300]
        author = _meta_text(meta, "Artist")[:80]
        categories = _categories_text(page)
        # v4.3: 건물·거리·지도·옛 사진·초상화는 이 자리에서 버린다.
        if not scene_allowed(title, description, author, categories,
                             allow_buildings=allow_buildings):
            continue
        thumb = _strip_query(info.get("thumburl") or info.get("thumburl_default") or info.get("url") or "")
        original = _strip_query(str(info.get("url") or ""))
        if not thumb or not original:
            continue
        download = original if width <= 1500 else thumb
        score = 6
        if width >= 1600:
            score += 2
        if width > height:
            score += 2
        elif height > width * 1.4:
            score -= 2
        if OLDTIME_RE.search(title + " " + description + " " + author):
            score -= 9
        if OLD_CATEGORY_RE.search(categories):
            score -= 8
        if GOOD_CATEGORY_RE.search(categories):
            score += 4
        # 제목에 찾을 말이 들어 있는 사진을 더 앞으로 (제목 2점, 설명 1점, 최대 +3)
        title_low = title.lower()
        desc_low = description.lower()
        relevance = sum(2 for word in words if word in title_low) \
            + sum(1 for word in words if word in desc_low)
        score += min(3, relevance)
        out.append({
            "id": "commons:%s" % (page.get("pageid") or title[:40]),
            "source": "commons",
            "source_label": SOURCE_LABELS["commons"],
            "title": title[:110],
            "thumb_url": _thumb_variant(thumb, 420) if "/%dpx-" % 1400 in thumb else thumb,
            "download_url": download,
            "page_url": str(info.get("descriptionurl") or "https://commons.wikimedia.org/wiki/File:"
                            + urllib.parse.quote(title.replace(" ", "_"))),
            "width": width, "height": height,
            "author": author or "위키미디어 기여자",
            "license": license_info,
            "score": score,
        })
    # 점수가 높은 사진을 앞으로. 같은 점수면 커먼즈 추천 순서를 지킨다.
    out.sort(key=lambda item: -item["score"])
    for item in out:
        item.pop("score", None)
    return out


# ------------------------------------------------------------------ 펙셀스 / 픽사베이
def search_pexels(api_key: str, query: str, limit: int = 6,
                  allow_buildings: bool = False) -> list[dict]:
    if not api_key:
        return []
    params = {"query": query, "per_page": str(max(3, min(24, int(limit or 6)))),
              "orientation": "landscape", "locale": "ko-KR"}
    data = _json(PEXELS_API + "?" + urllib.parse.urlencode(params),
                 headers={"Authorization": api_key})
    out = []
    for photo in data.get("photos") or []:
        src = photo.get("src") or {}
        thumb = src.get("medium") or src.get("large") or ""
        download = src.get("large2x") or src.get("original") or thumb
        if not thumb or not download:
            continue
        title = _text(photo.get("alt") or "펙셀스 사진")[:110]
        if not scene_allowed(title, "", "", "", allow_buildings=allow_buildings):
            continue
        out.append({
            "id": "pexels:%s" % photo.get("id"),
            "source": "pexels",
            "source_label": SOURCE_LABELS["pexels"],
            "title": title,
            "thumb_url": thumb,
            "download_url": download,
            "page_url": str(photo.get("url") or "https://www.pexels.com/"),
            "width": int(photo.get("width") or 0), "height": int(photo.get("height") or 0),
            "author": _text(photo.get("photographer") or "펙셀스 작가")[:80],
            "license": dict(LICENSE_INFO["cc0"], id="pexels", short="Pexels 라이선스",
                            name="Pexels 라이선스", badge="free",
                            url="https://www.pexels.com/license/",
                            note="펙셀스 라이선스는 상업적 이용과 출처 표기 생략을 모두 허용합니다."),
        })
    return out


def search_pixabay(api_key: str, query: str, limit: int = 6,
                   allow_buildings: bool = False) -> list[dict]:
    if not api_key:
        return []
    params = {"key": api_key, "q": query, "image_type": "photo", "safesearch": "true",
              "order": "popular", "per_page": str(max(3, min(24, int(limit or 6))))}
    data = _json(PIXABAY_API + "?" + urllib.parse.urlencode(params))
    out = []
    for hit in data.get("hits") or []:
        thumb = hit.get("webformatURL") or ""
        download = hit.get("largeImageURL") or thumb
        if not thumb or not download:
            continue
        title = _text((hit.get("tags") or "").replace(",", " / ")) or "픽사베이 사진"
        if not scene_allowed(title, "", "", "", allow_buildings=allow_buildings):
            continue
        out.append({
            "id": "pixabay:%s" % hit.get("id"),
            "source": "pixabay",
            "source_label": SOURCE_LABELS["pixabay"],
            "title": title[:110],
            "thumb_url": thumb,
            "download_url": download,
            "page_url": str(hit.get("pageURL") or "https://pixabay.com/"),
            "width": int(hit.get("imageWidth") or 0), "height": int(hit.get("imageHeight") or 0),
            "author": _text(hit.get("user") or "픽사베이 작가")[:80],
            "license": dict(LICENSE_INFO["cc0"], id="pixabay", short="Pixabay 라이선스",
                            name="Pixabay 콘텐츠 라이선스", badge="free",
                            url="https://pixabay.com/service/license-summary/",
                            note="픽사베이 라이선스는 상업적 이용과 출처 표기 생략을 모두 허용합니다."),
        })
    return out


# ------------------------------------------------------------------ 검색어 다듬기
def normalize_queries(value, limit: int = 3) -> list[dict]:
    """문자열/목록/dict 무엇이 와도 [{query, placement, scene, query_ko}] 로 맞춘다."""
    items = value
    if isinstance(items, str):
        items = [part for part in re.split(r"[,\n]", items)]
    if not isinstance(items, (list, tuple)):
        items = []
    out: list[dict] = []
    for item in items:
        if isinstance(item, dict):
            query = str(item.get("query") or item.get("q") or item.get("text") or item.get("keyword") or "")
            placement = _text(item.get("placement") or "")[:140]
            scene = _text(item.get("scene") or "")[:140]
            query_ko = _text(item.get("query_ko") or item.get("ko") or "")[:60]
        else:
            query = str(item or "")
            placement, scene, query_ko = "", "", ""
        query = re.sub(r"\s+", " ", query).strip()[:80]
        if not query:
            continue
        if any(existing["query"].lower() == query.lower() for existing in out):
            continue
        out.append({"query": query, "placement": placement, "scene": scene,
                    "query_ko": query_ko or query})
        if len(out) >= max(1, limit):
            break
    return out


def guess_english(text: str) -> str:
    """한국어 말을 작은 사전으로 영어 검색어로 바꾼다. (제미나이 키가 없을 때)

    '어린이치약' 처럼 붙여 쓴 말도 '치약'·'어린이' 를 찾아 영어로 바꾼다.
    """
    value = str(text or "")
    picked: list[str] = []

    def add(word: str) -> None:
        if word and word not in picked:
            picked.append(word)

    for token in re.findall(r"[0-9A-Za-z가-힣]+", value):
        hit = KO_EN_HINTS.get(token)
        if hit:
            add(hit)
        elif re.match(r"^[A-Za-z]{3,}$", token) and token.lower() not in ("the", "and", "for"):
            add(token.lower())

    if len(picked) < 2:  # 붙여 쓴 한국어는 낱말을 찾아 나눈다
        for key in sorted(KO_EN_HINTS, key=len, reverse=True):
            if len(key) < 2:  # 한 글자(약·개·방 등)는 다른 말 속에 우연히 들어가므로 뺀다
                continue
            if key in value:
                add(KO_EN_HINTS[key])
            if len(picked) >= 3:
                break
    return " ".join(picked[:3]).strip()


def fallback_queries(title: str, tags=None, keyword: str = "") -> list[dict]:
    """제미나이 없이 제목·태그에서 찾을 말 2~3개를 고른다."""
    pool: list[str] = []
    for tag in (tags or []):
        tag = str(tag or "").replace("#", "").strip()
        if tag:
            pool.append(tag)
    if keyword:
        pool.append(str(keyword).strip())
    if str(title or "").strip():
        pool.append(str(title).strip())

    out: list[dict] = []
    for text in pool:
        query = guess_english(text) or text[:40]
        query = re.sub(r"\s+", " ", query).strip()[:80]
        if not query or any(item["query"].lower() == query.lower() for item in out):
            continue
        out.append({"query": query, "query_ko": text[:40], "placement": "", "scene": ""})
        if len(out) >= 3:
            break

    if len(out) < 3:  # 모자라면 한 낱말씩 더 찾아 본다
        words: list[str] = []
        for item in list(out):
            words.extend(item["query"].split())
        for text in pool:
            for word in guess_english(text).split():
                if word and word not in words:
                    words.append(word)
        for word in words:
            if len(out) >= 3:
                break
            if any(item["query"].lower() == word.lower() for item in out):
                continue
            out.append({"query": word, "query_ko": word, "placement": "", "scene": ""})

    if not out:
        out = [{"query": "korean home lifestyle", "query_ko": "생활", "placement": "", "scene": ""}]
    return out


# ------------------------------------------------------------------ 검색
def search(cfg: dict, queries, per_query: int = 4, limit: int = 12,
           allow_buildings: bool = False) -> dict:
    """여러 검색어로 커먼즈·펙셀스·픽사베이를 함께 뒤진다.

    한 곳이 실패해도 나머지 결과로 이어 간다. (notices 에 안내만 남긴다)
    allow_buildings 는 여행·장소 글일 때만 참으로 둔다. (건물 사진 허용)
    """
    cfg = cfg or {}
    cleaned = normalize_queries(queries)
    if not cleaned:
        raise ImageError("찾을 말을 하나 이상 넣어 주세요.")

    images: list[dict] = []
    notices: list[str] = []
    used_sources: dict[str, int] = {}
    pexels_key = str(cfg.get("pexels_api_key") or "").strip()
    pixabay_key = str(cfg.get("pixabay_api_key") or "").strip()

    for index, item in enumerate(cleaned):
        query = item["query"]
        groups: dict[str, list[dict]] = {"commons": [], "pexels": [], "pixabay": []}
        try:
            groups["commons"] = search_commons(query, limit=max(8, per_query * 4),
                                               allow_buildings=allow_buildings)
        except ImageError as exc:
            notices.append("위키미디어 커먼즈: " + exc.message)
        if pexels_key:
            try:
                groups["pexels"] = search_pexels(pexels_key, query, limit=per_query + 2,
                                                 allow_buildings=allow_buildings)
            except ImageError as exc:
                notices.append("펙셀스: " + exc.message)
        if pixabay_key:
            try:
                groups["pixabay"] = search_pixabay(pixabay_key, query, limit=per_query + 2,
                                                   allow_buildings=allow_buildings)
            except ImageError as exc:
                notices.append("픽사베이: " + exc.message)

        # 한 검색어 안에서는 사이트를 번갈아 섞어 종류가 겹치지 않게 한다.
        mixed: list[dict] = []
        for round_index in range(max((len(v) for v in groups.values()), default=0)):
            for source in ("pexels", "pixabay", "commons"):
                bucket = groups[source]
                if round_index < len(bucket):
                    mixed.append(bucket[round_index])
        taken = 0
        for image in mixed:
            if taken >= per_query:
                break
            image = dict(image)
            image["query"] = query
            image["query_ko"] = item.get("query_ko") or query
            image["placement"] = item.get("placement", "")
            image["scene"] = item.get("scene", "")
            image["query_index"] = index
            if any(existing["id"] == image["id"] for existing in images):
                continue
            images.append(image)
            used_sources[image["source"]] = used_sources.get(image["source"], 0) + 1
            taken += 1

    return {
        "images": images[:max(1, limit)],
        "notices": _unique(notices)[:4],
        "sources": used_sources,
        "queries": cleaned,
        "with_caption": bool(pexels_key or pixabay_key),
    }


def pick(images: list[dict], count: int = 3) -> list[dict]:
    """검색어마다 한 장씩 골라 서로 다른 장면 count 장을 만든다."""
    picked: list[dict] = []
    seen: set[str] = set()
    for index in range(len({image.get("query_index") for image in images})):
        for image in images:
            if image.get("query_index") != index or image["id"] in seen:
                continue
            picked.append(image)
            seen.add(image["id"])
            break
        if len(picked) >= count:
            return picked
    for image in images:  # 모자라면 남은 것으로 채운다
        if len(picked) >= count:
            break
        if image["id"] not in seen:
            picked.append(image)
            seen.add(image["id"])
    return picked


def _unique(items: list[str]) -> list[str]:
    out: list[str] = []
    for item in items:
        if item not in out:
            out.append(item)
    return out


def test_key(service: str, api_key: str) -> str:
    """설정의 [연결 테스트] — 아주 작게 한 번 검색해 본다."""
    if not api_key:
        raise ImageError("API 키를 먼저 넣어 주세요.")
    if service == "pexels":
        found = search_pexels(api_key, "home", limit=3)
        label = "펙셀스"
    elif service == "pixabay":
        found = search_pixabay(api_key, "home", limit=3)
        label = "픽사베이"
    else:
        raise ImageError("알 수 없는 서비스예요.")
    return "%s 연결 성공. 사진 %d장을 받았어요." % (label, len(found))


# ------------------------------------------------------------------ 내려받기 프록시
def is_allowed_download_url(url: str) -> bool:
    try:
        parts = urllib.parse.urlsplit(url or "")
    except ValueError:
        return False
    if parts.scheme not in ("http", "https"):
        return False
    host = (parts.hostname or "").lower()
    return any(host == allowed or host.endswith("." + allowed) for allowed in DOWNLOAD_HOSTS)


def sniff_type(raw: bytes) -> str:
    if raw[:3] == b"\xff\xd8\xff":
        return "image/jpeg"
    if raw[:8] == b"\x89PNG\r\n\x1a\n":
        return "image/png"
    if raw[:4] == b"RIFF" and raw[8:12] == b"WEBP":
        return "image/webp"
    if raw[:6] in (b"GIF87a", b"GIF89a"):
        return "image/gif"
    return ""


def fetch_image(url: str) -> tuple[bytes, str]:
    """사진 원본을 받아 (바이트, 형식) 으로 돌려준다. 허용한 사이트만."""
    if not is_allowed_download_url(url):
        raise ImageError("이 주소에서는 사진을 내려받을 수 없어요.")
    raw, content_type = _request(url, timeout=DOWNLOAD_TIMEOUT)
    if not raw:
        raise ImageError("사진이 비어 있어요. 다른 사진을 골라 주세요.")
    kind = sniff_type(raw) or content_type
    if kind not in ("image/jpeg", "image/png", "image/webp", "image/gif"):
        raise ImageError("사진 파일이 아니에요. 다른 사진을 골라 주세요.")
    return raw, kind


EXTENSIONS = {"image/jpeg": ".jpg", "image/png": ".png", "image/webp": ".webp", "image/gif": ".gif"}


def safe_filename(name: str, content_type: str) -> str:
    """내려받을 때 쓸 안전한 파일 이름 (영문·숫자·-·_ 만)."""
    stem = re.sub(r"\.[A-Za-z0-9]{2,5}$", "", str(name or "").strip())
    stem = re.sub(r"[^0-9A-Za-z_-]+", "-", stem).strip("-")[:60]
    if len(stem) < 3:
        stem = "soso-image-" + time.strftime("%Y%m%d-%H%M")
    return stem + EXTENSIONS.get(content_type, ".jpg")


# ------------------------------------------------------------------ 원고에 맞는 세 장면 고르기
def safe_queries(text: str) -> list[dict]:
    """사진이 0~1장뿐일 때 다시 시도할 '건물 없는' 검색어를 고른다."""
    value = str(text or "")
    for name, words, queries in SAFE_TOPICS:
        if any(word in value for word in words):
            return [{"query": query, "query_ko": name, "scene": "", "placement": ""}
                    for query in queries]
    return [{"query": "home lifestyle closeup", "query_ko": "집 안 소품", "scene": "", "placement": ""},
            {"query": "hands holding object", "query_ko": "손에 든 모습", "scene": "", "placement": ""}]


def suggest(cfg: dict, title: str, body: str, tags=None, keyword: str = "",
            count: int = 3, post_type: str = "review", allow_buildings: bool = None) -> dict:
    """원고 제목·본문을 읽고 장면 3개를 골라 무료 사진을 붙인다.

    - 제미나이 키가 있으면 본문을 읽고 장면과 '어디에 넣을지'까지 뽑는다.
      (키가 없거나 호출이 실패하면 제목·태그에서 찾을 말을 대신 고른다)
    - 사진은 커먼즈(+설정한 펙셀스·픽사베이)에서 장면마다 한 장씩 고른다.
    - v4.3: 화장품·제품 글에서 건물·풍경 사진이 섞이는 것을 막는다.
      (여행·장소 글(post_type=place)만 건물 사진을 허용하고, 사진이 모자라면
       안전한 검색어로 한 번 더 찾은 뒤 그래도 없으면 솔직히 적은 장수만 돌려준다)
    """
    from . import gemini, prompts  # 순환 import 를 피하려고 안에서 부른다

    cfg = cfg or {}
    body = str(body or "")
    title = str(title or "")
    post_type = str(post_type or "").strip() or "review"
    if allow_buildings is None:
        allow_buildings = post_type == "place"
    queries: list[dict] = []
    used_gemini = False
    message = ""

    key = str(cfg.get("gemini_api_key") or "").strip()
    if key and (body.strip() or title.strip()):
        model = gemini.normalize_model(cfg.get("model", ""))
        try:
            prompt = prompts.build_image_query_prompt(title, body, tags, keyword,
                                                      post_type=post_type)
            data = gemini.generate_json(key, model, prompt, temperature=0.5,
                                        max_tokens=1200, timeout=60)
            raw = data.get("images") if isinstance(data, dict) else None
            if isinstance(raw, dict):
                raw = [raw]
            queries = normalize_queries(raw, count)
            used_gemini = bool(queries)
        except Exception as exc:  # noqa: BLE001 - 사진 찾기는 글쓰기를 막지 않는다
            message = "제미나이로 장면을 고르지 못해 제목과 태그에서 찾을 말을 골랐어요. (%s)" % (
                getattr(exc, "message", None) or type(exc).__name__)

    if not queries:
        queries = fallback_queries(title, tags, keyword)
        if not key:
            message = "제미나이 키가 없어 글 제목과 태그에서 찾을 말을 골랐어요. 찾을 말을 고쳐 다시 찾아도 돼요."

    found = search(cfg, queries, per_query=3, limit=max(6, count * 4),
                   allow_buildings=allow_buildings)
    picked = pick(found["images"], count)
    notices = list(found["notices"])
    safe_used = False

    # v4.3: 사진이 모자라면 건물·풍경이 거의 없는 안전한 검색어로 한 번 더 찾는다.
    if len(picked) < count and not allow_buildings:
        extra_queries = safe_queries(" ".join([title, keyword, " ".join(tags or []), body[:600]]))
        existing = {item["query"].lower() for item in queries}
        extra_queries = [item for item in extra_queries if item["query"].lower() not in existing]
        if extra_queries:
            extra_found = search(cfg, extra_queries[:2], per_query=2,
                                 limit=max(4, (count - len(picked)) * 3),
                                 allow_buildings=False)
            taken_ids = {image["id"] for image in picked}
            for image in extra_found["images"]:
                if image["id"] in taken_ids:
                    continue
                image = dict(image)
                image["query_index"] = len(queries) + int(image.get("query_index") or 0)
                picked.append(image)
                taken_ids.add(image["id"])
                if len(picked) >= count:
                    break
            if extra_found["images"]:
                safe_used = True
            notices.extend(extra_found["notices"])

    if not picked:
        message = (message + " " if message else "") + \
            ("이 글에 어울리는 사물·생활 사진을 찾지 못했어요. 건물이나 풍경 사진을 억지로 넣지 않았어요. "
             "찾을 말을 조금 바꾸거나 [AI 사진 1장 만들기]를 눌러 주세요.")
    elif len(picked) < count:
        message = (message + " " if message else "") + \
            ("어울리는 사진을 %d장만 찾았어요. 억지로 다른 사진을 채우지 않았어요. "
             "찾을 말을 바꾸거나 [AI 사진 1장 만들기]를 눌러 보세요." % len(picked))
    elif not message:
        message = "글에 어울리는 사진 %d장을 골랐어요. 마음에 드는 사진만 내려받으세요." % len(picked)

    return {
        "keywords": [item["query"] for item in queries],
        "keywords_ko": [item.get("query_ko") or item["query"] for item in queries],
        "plan": [{"query": item["query"], "query_ko": item.get("query_ko") or item["query"],
                  "scene": item.get("scene", ""), "placement": item.get("placement", "")}
                 for item in queries],
        "images": picked,
        "used_gemini": used_gemini,
        "used_safe_fallback": safe_used,
        "allow_buildings": bool(allow_buildings),
        "post_type": post_type,
        "message": message,
        "notices": _unique(notices)[:4],
        "sources": found["sources"],
    }

