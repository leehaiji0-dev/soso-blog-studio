# -*- coding: utf-8 -*-
"""로컬 서버의 API 라우트.

새 기능은 아래처럼 함수를 등록하면 끝난다.

    @route("POST", "/api/example")
    def example(query, body):
        return {"ok": True, "value": 1}
"""
from __future__ import annotations

import base64
import json
import re
from urllib.parse import unquote

from . import (ai_image, cardmaker, examples, factcard, feeds, free_images, gemini, keywordboard,
               linklearn, myblog, naver, prompts, scraper, storage, topic, version)

VERSION = version.VERSION
ROUTES: dict[tuple[str, str], callable] = {}

MAX_IMAGES = gemini.MAX_IMAGES
MAX_IMAGE_BYTES = gemini.MAX_IMAGE_BYTES
MAX_BODY_BYTES = 24_000_000
# 사진으로 말투 학습: 한 번에 5장까지 (브리프 1~5장)
MAX_LEARN_PHOTOS = 5


class ApiError(Exception):
    def __init__(self, message: str, status: int = 400, code: str = ""):
        super().__init__(message)
        self.message = message
        self.status = status
        self.code = code


def route(method: str, path: str):
    def decorator(fn):
        ROUTES[(method.upper(), path)] = fn
        return fn
    return decorator


def handle(method: str, path: str, query: dict, raw_body: bytes):
    method = method.upper()
    try:
        body = _parse_body(raw_body)
    except ApiError as exc:
        return exc.status, {"ok": False, "error": exc.message, "code": exc.code}

    fn = ROUTES.get((method, path))
    if fn is None:
        dynamic = _match_dynamic(method, path)
        if dynamic is not None:
            fn, params = dynamic
        else:
            return 404, {"ok": False, "error": "없는 주소예요. (" + path + ")", "code": "not_found"}
    else:
        params = {}

    try:
        result = fn(query, body, **params) if params else fn(query, body)
        if isinstance(result, dict) and "ok" in result:
            payload = result
        else:
            payload = {"ok": True, "data": result}
        payload.setdefault("ok", True)
        return 200, payload
    except ApiError as exc:
        return exc.status, {"ok": False, "error": exc.message, "code": exc.code}
    except (gemini.GeminiError,) as exc:
        status = 401 if exc.status in (401, 403) else (429 if exc.status == 429 else 502)
        return status, {"ok": False, "error": exc.message, "code": "gemini"}
    except free_images.ImageError as exc:
        status = 400 if not exc.status else (
            401 if exc.status in (401, 403) else (429 if exc.status == 429 else 502))
        return status, {"ok": False, "error": exc.message, "code": "images"}
    except ai_image.AiImageError as exc:
        status = 400 if exc.code in ("no_key", "bad_request", "no_model") else (
            429 if exc.code == "quota" else 502)
        return status, {"ok": False, "error": exc.message, "code": exc.code or "ai_image"}
    except scraper.FetchError as exc:
        return 400, {"ok": False, "error": exc.message, "code": "fetch"}
    except FileNotFoundError as exc:
        return 404, {"ok": False, "error": str(exc) or "찾을 수 없어요.", "code": "not_found"}
    except ValueError as exc:
        return 400, {"ok": False, "error": str(exc), "code": "bad_request"}
    except Exception as exc:  # noqa: BLE001 - 서버가 죽지 않게 막는다
        import traceback
        traceback.print_exc()
        return 500, {"ok": False, "error": "처리 중 문제가 생겼어요. (%s)" % type(exc).__name__,
                     "code": "server"}


def _parse_body(raw: bytes) -> dict:
    if not raw:
        return {}
    if len(raw) > MAX_BODY_BYTES:
        raise ApiError("보내는 내용이 너무 커요. (24메가바이트 초과) 사진 수를 줄여 주세요.", 413)
    try:
        data = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        raise ApiError("요청 형식이 올바르지 않아요.") from None
    if not isinstance(data, dict):
        raise ApiError("요청 형식이 올바르지 않아요.")
    return data


def _match_dynamic(method: str, path: str):
    match = re.match(r"^/api/posts/([A-Za-z0-9_\-]{4,48})$", path)
    if match:
        post_id = match.group(1)
        if method == "GET":
            return (lambda q, b, **kw: storage.get_post(kw["post_id"])), {"post_id": post_id}
        if method == "DELETE":
            return (lambda q, b, **kw: {"ok": True, "deleted": storage.delete_post(kw["post_id"])}), \
                   {"post_id": post_id}
    match = re.match(r"^/api/examples/([A-Za-z0-9_\-]{4,48})$", path)
    if match:
        example_id = match.group(1)
        if method == "DELETE":
            return (lambda q, b, **kw: {"ok": True,
                                        "deleted": examples.delete_example(kw["example_id"])}), \
                   {"example_id": example_id}
    return None


def _text(body: dict, key: str, limit: int = 20000) -> str:
    value = body.get(key)
    if not isinstance(value, str):
        return ""
    return value[:limit]


# ------------------------------------------------------------------ 기본
@route("GET", "/api/health")
def health(query, body):
    return {"ok": True, "app": "soso-blog-studio", "name": "소소 블로그 스튜디오",
            "version": VERSION, "time": storage.now_iso()}


@route("GET", "/api/config")
def get_config(query, body):
    cfg = storage.load_config()
    return {"ok": True, "config": storage.public_config(cfg), "models": gemini.MODELS,
            "default_model": gemini.DEFAULT_MODEL,
            "stats": storage.stats()}


@route("POST", "/api/config")
def post_config(query, body):
    allowed = set(storage.SECRET_FIELDS) | {"model", "blog_id", "naver_key_type"}
    patch = {k: v for k, v in body.items() if k in allowed}
    if "model" in patch and not gemini.is_known_model(patch["model"]):
        patch.pop("model", None)
    before = storage.load_config()
    storage.save_config(patch)
    after = storage.load_config()
    if (before.get("naver_client_id") != after.get("naver_client_id")
            or before.get("naver_client_secret") != after.get("naver_client_secret")
            or before.get("naver_key_type") != after.get("naver_key_type")):
        naver.reset_endpoint_cache()
    return {"ok": True, "config": storage.public_config(), "message": "저장했어요."}


@route("POST", "/api/config/test")
def test_config(query, body):
    service = str(body.get("service") or "gemini")
    cfg = storage.load_config()
    patch = {k: v for k, v in body.items()
             if k in storage.SECRET_FIELDS or k in ("model", "naver_key_type")}
    if patch:
        patch = {k: v for k, v in patch.items() if isinstance(v, str) and v.strip()}
        cfg = {**cfg, **patch}

    if service == "gemini":
        info = gemini.test_connection(cfg.get("gemini_api_key", ""), cfg.get("model", ""))
        return {"ok": True, "message": info["message"], "detail": info}
    if service == "pubdata":
        data = feeds.fetch_pubdata(cfg.get("pubdata_key", ""),
                                   "http://openapi.seoul.go.kr:8088/{KEY}/json/culturalEventInfo/1/3/",
                                   "서울시 문화행사", rows=3)
        return {"ok": True, "message": "공공데이터 연결 성공. 예시 %d건을 받았어요." % data["count"],
                "detail": {"sample": [i["title"] for i in data["items"][:3]]}}

    if service == "naver":
        key_type = naver.normalize_key_type(cfg.get("naver_key_type"))
        data = naver.blog_search(cfg.get("naver_client_id", ""), cfg.get("naver_client_secret", ""),
                                 "육아", display=3, key_type=key_type)
        label = data.get("endpoint_label") or "네이버 검색"
        return {"ok": True,
                "message": "%s 연결 성공. 블로그 %d건을 받았어요." % (label, data["count"]),
                "detail": {"endpoint": data.get("endpoint", ""), "key_type": key_type,
                           "sample": [i["title"] for i in data["items"][:3]]}}

    if service == "naver_ad":
        data = naver.keyword_volume(cfg.get("naver_ad_api_key", ""), cfg.get("naver_ad_secret", ""),
                                    cfg.get("naver_ad_customer_id", ""), ["육아"])
        return {"ok": True, "message": "검색광고 연결 성공. 연관 키워드 %d개를 받았어요." % data["count"],
                "detail": {"sample": [k["keyword"] for k in data["keywords"][:3]]}}

    if service == "blog":
        data = myblog.sync(cfg.get("blog_id", myblog.DEFAULT_BLOG_ID), limit=5)
        return {"ok": True, "message": "내 블로그 RSS 연결 성공. 글 %d개를 확인했어요." % len(data["posts"]),
                "detail": {"sample": [p["title"] for p in data["posts"][:3]]}}

    if service in ("pexels", "pixabay"):
        key = cfg.get(service + "_api_key", "")
        message = free_images.test_key(service, key)
        return {"ok": True, "message": message,
                "detail": {"service": service, "has_key": bool(key)}}

    raise ApiError("알 수 없는 서비스예요.")


@route("GET", "/api/models")
def models(query, body):
    return {"ok": True, "models": gemini.MODELS}


# ------------------------------------------------------------------ 1단계
@route("POST", "/api/scrape")
def scrape_url(query, body):
    url = _text(body, "url", 2000).strip()
    if not re.match(r"^https?://", url):
        raise ApiError("주소는 http:// 로 시작해야 해요. 상품명·주제 이름은 왼쪽 칸에 그대로 넣고 "
                       "[글감 찾기]를 눌러 주세요.")
    data = scraper.scrape(url)
    return {"ok": True, "source": data}


@route("POST", "/api/topic-search")
def topic_search(query, body):
    """링크가 아니라 상품명·주제 이름을 넣었을 때 글감을 만든다."""
    name = topic.clean_name(_text(body, "name") or _text(body, "query", 200) or _text(body, "url", 200))
    if not name:
        raise ApiError("상품명이나 주제 이름을 넣어 주세요.")
    if topic.is_url(name):
        data = scraper.scrape(name)
        return {"ok": True, "source": data, "mode": "url"}
    cfg = storage.load_config()
    data = topic.search(name, cfg)
    return {"ok": True, **data}


@route("POST", "/api/summarize")
def summarize(query, body):
    cfg = storage.load_config()
    text = _text(body, "text", 20000).strip()
    title = _text(body, "title", 300)
    url = _text(body, "url", 2000)
    if len(text) < 20:
        raise ApiError("요약할 내용이 너무 짧아요. 긁어온 본문이나 붙여넣은 내용을 확인해 주세요.")
    if not cfg.get("gemini_api_key"):
        raise ApiError("제미나이 API 키를 먼저 설정해 주세요.", 400, "no_key")
    prompt = prompts.build_summary_prompt(title, url, text)
    model = gemini.normalize_model(cfg.get("model", storage.DEFAULT_MODEL))
    gemini.clear_last_model()
    data = gemini.generate_json(cfg["gemini_api_key"], model,
                                prompt, temperature=0.4, max_tokens=2048)
    summary = {
        "one_line": str(data.get("one_line", ""))[:600],
        "key_points": _str_list(data.get("key_points"), 6),
        "specs": _str_list(data.get("specs"), 10),
        "value_points": _str_list(data.get("value_points"), 6),
        "cautions": _str_list(data.get("cautions"), 6),
    }
    return {"ok": True, "summary": summary, "model": gemini.last_model() or model}


@route("POST", "/api/generate")
def generate(query, body):
    cfg = storage.load_config()

    post_type = _text(body, "type", 40) or "review"
    if post_type not in prompts.TYPE_GUIDE:
        post_type = "review"
    memo = _text(body, "memo", 8000)
    material = _text(body, "material", 20000)
    keyword = _text(body, "keyword", 80)
    title_hint = _text(body, "title_hint", 200)
    length = prompts.length_preset(body.get("length"))
    summary = body.get("summary") if isinstance(body.get("summary"), dict) else {}
    options = body.get("options") if isinstance(body.get("options"), dict) else {}
    factline = bool(options.get("factline", True))
    chem_view = bool(options.get("chem_view", False))
    images, image_notes, photos_skipped = _normalize_images(body.get("images"))

    if not memo.strip() and not material.strip() and not keyword.strip() and not images:
        raise ApiError("글감이나 메모, 검색어, 사진 중 하나는 넣어 주세요.")
    if not cfg.get("gemini_api_key"):
        raise ApiError("제미나이 API 키를 먼저 설정해 주세요. 설정 버튼에서 넣을 수 있어요.", 400, "no_key")

    search_text = " ".join([keyword, title_hint, memo[:1500], material[:1500]])
    try:
        related = myblog.related(search_text, limit=3)
    except Exception:  # noqa: BLE001 - 내부 링크는 없어도 원고는 쓴다
        related = []

    cache = myblog.load_cache()
    tone_samples = cache.get("posts", [])[:2]
    style_examples, style_guide = examples.prompt_material()

    prompt = prompts.build_generate_prompt(
        post_type=post_type, memo=memo, title_hint=title_hint, material=material,
        summary=summary, factline=factline, chem_view=chem_view, keyword=keyword,
        related=related, tone_samples=tone_samples, photos=image_notes,
        style_examples=style_examples, style_guide=style_guide, length=length["id"],
    )
    model = gemini.normalize_model(cfg.get("model", storage.DEFAULT_MODEL))
    gemini.clear_last_model()
    data = gemini.generate_json(cfg["gemini_api_key"], model, prompt,
                                temperature=0.95, max_tokens=8192, images=images)

    titles = [t.strip() for t in _str_list(data.get("titles"), 5) if t.strip()][:5]
    body_text = str(data.get("body", "")).strip()
    if not body_text:
        raise ApiError("원고가 비어 있어요. 한 번 더 눌러 주세요.", 502, "empty")
    body_text = _tidy_body(body_text)
    # v4.3: 목표 분량에 크게 모자라면 같은 말투로 한 번만 살을 붙인다.
    first_chars = len(body_text)
    extended = False
    if first_chars < length["floor"]:
        try:
            more = gemini.generate_json(
                cfg["gemini_api_key"], model,
                prompts.build_extend_prompt(title=titles[0] if titles else title_hint,
                                            body=body_text, target=length["target"],
                                            min_chars=length["min"], post_type=post_type,
                                            memo=memo),
                temperature=0.9, max_tokens=8192)
            longer = _tidy_body(str(more.get("body") or ""))
            # 형식이 깨지면(팩폭 요약·사진 자리가 사라지면) 처음 원고를 그대로 둔다.
            for marker in ("[소소의 3줄 팩폭 요약]", "[사진"):
                if marker in body_text and marker not in longer:
                    longer = ""
                    break
            if len(longer) > first_chars + 150:
                body_text = longer
                extended = True
        except Exception:  # noqa: BLE001 - 늘리기에 실패해도 원고는 그대로 쓴다
            extended = False
    factcheck = _str_list(data.get("factcheck"), 6)
    tags = _normalize_tags(data.get("tags"))

    known = {p.get("link"): p for p in related}
    links = []
    for item in data.get("internal_links") or []:
        if not isinstance(item, dict):
            continue
        link = str(item.get("link", "")).strip()
        if link in known:
            links.append({"title": known[link].get("title", str(item.get("title", ""))),
                          "link": link, "where": str(item.get("where", ""))[:200]})
    if not links:
        links = [{"title": p.get("title", ""), "link": p.get("link", ""), "where": "본문 중간이나 마무리에서 자연스럽게"} for p in related]

    # v4.7.0: 태그 밑 [카드 이미지용] - 카드 제목(제품 이름)과 본문 2~3줄을 함께 만든다.
    card_image = cardmaker.card_image_text(data.get("card_title"), data.get("card_body"), keyword)
    result = {
        "titles": titles,
        "body": body_text,
        "factcheck": factcheck,
        "tags": tags,
        "card_title": card_image["title"],
        "card_body": card_image["body"],
        "card_image": card_image,
        "internal_links": links[:3],
    }
    used_model = gemini.last_model() or model
    return {"ok": True, "result": result, "model": used_model,
            "meta": {"chars": len(body_text), "type": post_type, "photos": len(images),
                     "photos_skipped": photos_skipped, "requested_model": model,
                     "style_examples": len(style_examples),
                     "has_style_guide": bool(style_guide), "length": length["id"],
                     "target": length["target"], "min_chars": length["min"],
                     "extended": extended, "first_chars": first_chars,
                     "short": len(body_text) < length["min"],
                     "finish": gemini.last_finish_reason()}}


def _normalize_images(value) -> tuple[list[dict], list[dict], int]:
    """올린 사진을 검사해 (제미나이 images, 프롬프트용 설명, 건너뛴 장수) 로 나눈다.

    PNG·JPG·WEBP 만 받고, 최대 10장·장당 4메가바이트까지 쓴다.
    잘못된 항목은 조용히 건너뛰어 원고 생성 자체가 막히지 않게 한다.
    """
    if not isinstance(value, list):
        return [], [], 0
    images: list[dict] = []
    notes: list[dict] = []
    for item in value:
        if len(images) >= MAX_IMAGES:
            break
        if not isinstance(item, dict):
            continue
        mime = str(item.get("mime_type") or item.get("mimeType") or "").strip().lower()
        if mime == "image/jpg":
            mime = "image/jpeg"
        data = item.get("data")
        ok = mime in gemini.IMAGE_MIMES and isinstance(data, str) and bool(data.strip())
        if ok:
            data = data.strip()
            if data.startswith("data:"):
                comma = data.find(",")
                ok = comma >= 0
                data = data[comma + 1:] if ok else ""
        if ok and len(data) >= 32:
            try:
                raw = base64.b64decode(data, validate=False)
            except (ValueError, TypeError):
                raw = b""
            ok = bool(raw) and len(raw) <= MAX_IMAGE_BYTES
        else:
            ok = False
        if not ok:
            continue
        number = len(images) + 1
        images.append({"mime_type": mime, "data": data})
        notes.append({"index": number, "caption": str(item.get("caption") or "").strip()[:200]})
    return images, notes, max(0, len(value) - len(images))


def _str_list(value, limit: int) -> list[str]:
    if isinstance(value, str):
        value = [value]
    if not isinstance(value, list):
        return []
    out = []
    for item in value:
        if isinstance(item, (str, int, float)) and str(item).strip():
            out.append(str(item).strip()[:600])
        if len(out) >= limit:
            break
    return out


def _normalize_tags(value) -> list[str]:
    tags = []
    for item in _str_list(value, 30):
        tag = re.sub(r"\s+", "", item).lstrip("#")
        tag = re.sub(r"[^0-9A-Za-z가-힣_]", "", tag)
        if 1 <= len(tag) <= 20 and ("#" + tag) not in tags:
            tags.append("#" + tag)
        if len(tags) >= 10:
            break
    return tags


def _tidy_body(text: str) -> str:
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = text.replace("\\n", "\n")
    text = re.sub(r"[ \t]+\n", "\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


# ------------------------------------------------------------------ 내 말투 학습함 (v4)
@route("GET", "/api/examples")
def get_examples(query, body):
    return {"ok": True, **examples.public_state()}


@route("POST", "/api/examples")
def post_example(query, body):
    payload = {
        "id": _text(body, "id", 48).strip(),
        "title": _text(body, "title", 400),
        "body": body.get("body") if isinstance(body.get("body"), str) else "",
        "note": _text(body, "note", 400),
    }
    if "active" in body:
        payload["active"] = body.get("active") is not False
    saved = examples.save_example(payload)
    returning = "예시 글을 저장했어요. 다음 원고부터 이 말투를 참고해요."
    return {"ok": True, "example": saved, "message": returning, **examples.public_state()}


@route("POST", "/api/examples/active")
def post_example_active(query, body):
    example_id = _text(body, "id", 48).strip()
    if not example_id:
        raise ApiError("어떤 예시 글인지 알려 주세요.")
    active = body.get("active") is not False
    saved = examples.set_active(example_id, active)
    message = "이 예시 글을 원고에 반영해요." if active else "이 예시 글은 잠시 빼 두었어요."
    return {"ok": True, "example": saved, "message": message, **examples.public_state()}


@route("POST", "/api/examples/link")
def post_example_link(query, body):
    """블로그·웹 글 주소에서 제목·본문·사진 구성을 읽어 예시 글로 저장한다."""
    url = _text(body, "url", 2000).strip()
    if not url:
        raise ApiError("학습할 글 주소를 넣어 주세요. 예: https://blog.naver.com/아이디/123456789")
    article = linklearn.extract(url)
    saved = examples.save_example({
        "title": article["title"],
        "body": article["body"],
        "note": article["note"],
        "source": "link",
        "source_url": article["url"],
        "layout": article["layout"],
        "active": body.get("active") is not False,
    })
    photos = article["image_count"]
    message = "링크 글을 내 말투 학습함에 넣었어요. " + (
        "사진 %d장의 배치까지 함께 읽었어요." % photos if photos else "글 구성까지 함께 읽었어요.")
    return {
        "ok": True,
        "example": saved,
        "article": {
            "title": article["title"],
            "url": article["url"],
            "final_url": article["final_url"],
            "kind": article["kind"],
            "paragraphs": article["paragraphs"],
            "chars": article["chars"],
            "image_count": article["image_count"],
            "layout": article["layout"],
            "preview": article["body"][:300],
            "images": article["images"][:6],
            "warning": article.get("warning", ""),
        },
        "message": message,
        **examples.public_state(),
    }


@route("POST", "/api/examples/photo")
def post_example_photo(query, body):
    """사진(글·리뷰 캡처)을 제미나이가 읽어 텍스트 예시 글로 저장한다."""
    images, notes, skipped = _normalize_images(body.get("images"))
    if not images:
        raise ApiError("사진을 1장 이상 올려 주세요. PNG·JPG·WEBP 파일로 최대 %d장까지 돼요."
                       % MAX_LEARN_PHOTOS)
    if len(images) > MAX_LEARN_PHOTOS:
        skipped += len(images) - MAX_LEARN_PHOTOS
        images = images[:MAX_LEARN_PHOTOS]
        notes = notes[:MAX_LEARN_PHOTOS]
    cfg = storage.load_config()
    if not cfg.get("gemini_api_key"):
        raise ApiError("사진을 읽으려면 제미나이 API 키가 필요해요. 설정 버튼에서 키를 먼저 넣어 주세요.",
                       400, "no_key")
    captions = [str(note.get("caption") or "") for note in notes]
    prompt = prompts.build_photo_style_prompt(len(images), captions)
    model = gemini.normalize_model(cfg.get("model", storage.DEFAULT_MODEL))
    gemini.clear_last_model()
    data = gemini.generate_json(cfg["gemini_api_key"], model, prompt,
                                temperature=0.4, max_tokens=4096, images=images)
    title = _clean_value(data.get("title"))[:120]
    body_text = _tidy_body(str(data.get("body") or ""))
    if len(body_text.strip()) < 20:
        raise ApiError("사진에서 읽은 글이 너무 적어요. 글자가 크고 또렷하게 나온 사진으로 "
                       "다시 시도해 주세요.", 502, "empty")
    note = _clean_value(data.get("note"))[:300]
    layout = _clean_value(data.get("layout"))[:1400]
    if not layout:
        layout = "사진 %d장에서 글을 옮겨 적음" % len(images)
    saved = examples.save_example({
        "title": title or body_text.split("\n", 1)[0][:60],
        "body": body_text,
        "note": note,
        "source": "photo",
        "photo_count": len(images),
        "layout": layout,
        "active": body.get("active") is not False,
    })
    message = "사진 %d장을 읽어 예시 글로 정리했어요." % len(images)
    if skipped:
        message += " (형식이 맞지 않거나 5장을 넘은 %d장은 뺐어요)" % skipped
    return {"ok": True, "example": saved, "message": message,
            "model": gemini.last_model() or model, "skipped": skipped,
            **examples.public_state()}


def _clean_value(value) -> str:
    if not isinstance(value, str):
        return ""
    return re.sub(r"\s+", " ", value.replace("\r", "\n").replace("\n", " ")).strip()


@route("POST", "/api/examples/style-guide")
def post_style_guide(query, body):
    cfg = storage.load_config()
    active = examples.active_examples()
    if not active:
        raise ApiError("먼저 예시 글을 1편 이상 넣고 켜 두세요.")
    if not cfg.get("gemini_api_key"):
        raise ApiError("제미나이 API 키를 먼저 설정해 주세요. 설정 버튼에서 넣을 수 있어요.", 400, "no_key")
    samples = [{"title": item.get("title", ""), "body": item.get("body", "")} for item in active]
    prompt = prompts.build_style_guide_prompt(samples)
    model = gemini.normalize_model(cfg.get("model", storage.DEFAULT_MODEL))
    gemini.clear_last_model()
    data = gemini.generate_json(cfg["gemini_api_key"], model, prompt,
                                temperature=0.4, max_tokens=2048)
    guide = {
        "one_line": str(data.get("one_line", "")).strip()[:400],
        "traits": _str_list(data.get("traits"), 8),
        "sentence_rules": _str_list(data.get("sentence_rules"), 6),
        "opening": _str_list(data.get("opening"), 6),
        "structure": _str_list(data.get("structure"), 6),
        "closing": _str_list(data.get("closing"), 6),
        "avoid": _str_list(data.get("avoid"), 6),
    }
    if not (guide["one_line"] or guide["traits"] or guide["sentence_rules"]
            or guide["opening"] or guide["structure"] or guide["closing"]):
        raise ApiError("말투 요약을 만들지 못했어요. 한 번 더 눌러 주세요.", 502, "empty")
    saved = examples.save_style_guide(guide, _render_style_guide(guide),
                                     gemini.last_model() or model, len(active))
    return {"ok": True, "style_guide": saved, "count": len(active),
            "message": "예시 글 %d편에서 말투 특징을 정리했어요. 이제 원고에 함께 반영해요." % len(active),
            **examples.public_state()}


@route("DELETE", "/api/examples/style-guide")
def delete_style_guide(query, body):
    examples.clear_style_guide()
    return {"ok": True, "message": "말투 특징 요약을 지웠어요. 예시 글은 그대로 남아 있어요.",
            **examples.public_state()}


def _render_style_guide(guide: dict) -> str:
    lines = []
    if guide.get("one_line"):
        lines.append(str(guide["one_line"]))
    for label, key in (("말투 특징", "traits"), ("문장·문단 습관", "sentence_rules"),
                       ("도입 방식", "opening"), ("구성·사진 배치", "structure"),
                       ("마무리 방식", "closing"), ("쓰지 않는 표현", "avoid")):
        values = guide.get(key) or []
        if values:
            lines.append("[" + label + "]")
            lines.extend("- " + str(value) for value in values)
    return "\n".join(lines)[:4000]


# ------------------------------------------------------------------ 보관함
@route("GET", "/api/posts")
def list_posts(query, body):
    return {"ok": True, "posts": storage.list_posts(), "stats": storage.stats()}


@route("POST", "/api/posts")
def save_post(query, body):
    record = storage.save_post(body)
    return {"ok": True, "post": record, "message": "보관함에 저장했어요.", "stats": storage.stats()}


# ------------------------------------------------------------------ 2단계
@route("GET", "/api/sources")
def get_sources(query, body):
    return {"ok": True, "sources": feeds.load_sources()}


@route("POST", "/api/sources")
def post_sources(query, body):
    action = str(body.get("action") or "list")
    items = feeds.load_sources()
    if action == "add":
        url = _text(body, "url", 2000).strip()
        if not url:
            raise ApiError("추가할 RSS 주소나 API 주소를 넣어 주세요.")
        items.append({"id": "", "name": _text(body, "name", 80).strip() or url[:60],
                      "type": "pubdata" if body.get("type") == "pubdata" else "rss",
                      "url": url})
    elif action == "delete":
        target = _text(body, "id", 60)
        items = [s for s in items if s.get("id") != target]
    elif action == "reset":
        items = [dict(s) for s in feeds.DEFAULT_SOURCES]
    saved = feeds.save_sources(items)
    return {"ok": True, "sources": saved, "message": "반영했어요."}


@route("POST", "/api/feeds/fetch")
def fetch_feed(query, body):
    cfg = storage.load_config()
    source_id = _text(body, "id", 60)
    url = _text(body, "url", 2000).strip()
    kind = str(body.get("type") or "rss")
    name = _text(body, "name", 80)

    if source_id:
        source = next((s for s in feeds.load_sources() if s.get("id") == source_id), None)
        if not source:
            raise ApiError("소스를 찾지 못했어요. 목록을 새로고침해 주세요.")
    elif url:
        source = {"id": "", "url": url, "name": name or url[:60], "type": kind}
    else:
        raise ApiError("불러올 소스를 선택해 주세요.")

    if source.get("type") == "pubdata":
        data = feeds.fetch_pubdata(cfg.get("pubdata_key", ""), source["url"], source.get("name", ""))
    else:
        data = feeds.fetch_rss(source["url"], source.get("name", ""))
    data["fetched_at"] = feeds.now_human()
    return {"ok": True, "feed": data, "message": "글감 %d개를 가져왔어요." % data["count"]}


@route("GET", "/api/pubdata/presets")
def pubdata_presets(query, body):
    cfg = storage.load_config()
    return {"ok": True, "has_key": bool(cfg.get("pubdata_key")), "presets": [
        {"id": "seoul-culture", "name": "서울시 문화행사",
         "url": "http://openapi.seoul.go.kr:8088/{KEY}/json/culturalEventInfo/1/20/"},
        {"id": "seoul-culture-now", "name": "서울시 문화행사 (이번 달)",
         "url": "http://openapi.seoul.go.kr:8088/{KEY}/json/culturalEventInfo/1/50/"},
    ]}


# ------------------------------------------------------------------ 3단계
@route("POST", "/api/keywords/blog")
def keywords_blog(query, body):
    cfg = storage.load_config()
    data = naver.blog_search(cfg.get("naver_client_id", ""), cfg.get("naver_client_secret", ""),
                             _text(body, "query", 100), display=int(body.get("display") or 10),
                             key_type=cfg.get("naver_key_type", "auto"))
    return {"ok": True, "blog": data}


@route("POST", "/api/keywords/volume")
def keywords_volume(query, body):
    cfg = storage.load_config()
    words = body.get("keywords")
    if isinstance(words, str):
        words = [w.strip() for w in re.split(r"[,\n]", words) if w.strip()]
    if not isinstance(words, list):
        words = []
    data = naver.keyword_volume(cfg.get("naver_ad_api_key", ""), cfg.get("naver_ad_secret", ""),
                                cfg.get("naver_ad_customer_id", ""), words)
    return {"ok": True, "keywords": data["keywords"]}


@route("POST", "/api/keywords/analyze")
def keywords_analyze(query, body):
    cfg = storage.load_config()
    text = _text(body, "query", 100).strip()
    if not text:
        raise ApiError("분석할 키워드를 넣어 주세요.")
    data = naver.analyze(text, cfg.get("naver_client_id", ""), cfg.get("naver_client_secret", ""),
                         cfg.get("naver_ad_api_key", ""), cfg.get("naver_ad_secret", ""),
                         cfg.get("naver_ad_customer_id", ""), key_type=cfg.get("naver_key_type", "auto"))
    return {"ok": True, **data}


@route("POST", "/api/keywords/board")
def keywords_board(query, body):
    """키워드 분석 탭: 검색량·문서수 비교, 추천 키워드, 제목 조합까지."""
    cfg = storage.load_config()
    text = _text(body, "query", 100).strip()
    if not text:
        raise ApiError("분석할 키워드를 넣어 주세요.")
    try:
        data = naver.analyze(text, cfg.get("naver_client_id", ""), cfg.get("naver_client_secret", ""),
                             cfg.get("naver_ad_api_key", ""), cfg.get("naver_ad_secret", ""),
                             cfg.get("naver_ad_customer_id", ""),
                             key_type=cfg.get("naver_key_type", "auto"))
    except scraper.FetchError as exc:
        # 키가 없어도 제목 조합과 화면은 열어 준다.
        data = {"blog": None, "keywords": None, "warnings": [exc.message],
                "endpoint_label": ""}
    warnings = list(data.get("warnings") or [])
    docs_map: dict[str, int] = {}
    keywords = data.get("keywords") or {}
    if keywords.get("keywords"):
        words = [text] + [str(row.get("keyword") or "")
                          for row in keywords["keywords"][:5]]
        docs_map, doc_warnings = keywordboard.fetch_docs(cfg, words, limit=6)
        warnings.extend(doc_warnings)
    board = keywordboard.build_board(text, data.get("blog"), keywords, docs_map, warnings)
    board["endpoint_label"] = data.get("endpoint_label") or ""
    if board["rows"]:
        message = "키워드 %d개를 비교했어요. 마음에 드는 키워드를 원고로 넘기세요." % len(board["rows"])
    else:
        message = "검색량을 불러오지 못했어도 제목 조합은 쓸 수 있어요. 설정에서 네이버 키를 확인해 주세요."
    return {"ok": True, **board, "message": message}


# ------------------------------------------------------------------ 4단계
@route("GET", "/api/blog/posts")
def blog_posts(query, body):
    cfg = storage.load_config()
    cache = myblog.load_cache()
    return {"ok": True, "blog_id": cache.get("blog_id") or cfg.get("blog_id"),
            "fetched_at": cache.get("fetched_at", ""), "posts": cache.get("posts", []),
            "rss": myblog.rss_url(cache.get("blog_id") or cfg.get("blog_id", myblog.DEFAULT_BLOG_ID))}


@route("POST", "/api/blog/sync")
def blog_sync(query, body):
    cfg = storage.load_config()
    blog_id = _text(body, "blog_id", 40).strip() or cfg.get("blog_id") or myblog.DEFAULT_BLOG_ID
    data = myblog.sync(blog_id, limit=int(body.get("limit") or 30))
    if blog_id != cfg.get("blog_id"):
        storage.save_config({"blog_id": blog_id})
    return {"ok": True, "blog_id": data["blog_id"], "fetched_at": data["fetched_at"],
            "posts": data["posts"], "count": len(data["posts"]),
            "message": "내 블로그 글 %d개를 불러왔어요." % len(data["posts"])}


@route("POST", "/api/blog/related")
def blog_related(query, body):
    text = _text(body, "text", 8000)
    matches = myblog.related(text, limit=int(body.get("limit") or 3))
    return {"ok": True, "related": matches, "cached": bool(myblog.load_cache().get("posts"))}


# ------------------------------------------------------------------ v4.3 초반 카드 자동 채우기
@route("POST", "/api/card/from-draft")
def card_from_draft(query, body):
    """완성된 원고를 읽고 카드 제목·부제·디자인을 뽑아 준다."""
    cfg = storage.load_config()
    title = _text(body, "title", 300).strip()
    text = _text(body, "body", 20000).strip()
    tags = _str_list(body.get("tags"), 10)
    keyword = _text(body, "keyword", 80).strip()
    if not (title or text):
        raise ApiError("원고가 비어 있어요. 먼저 [원고 쓰기]를 눌러 주세요.")
    data = cardmaker.from_draft(cfg, title, text, tags, keyword)
    return {"ok": True, **data, "presets": cardmaker.CARD_PRESETS,
            "has_gemini_key": bool(cfg.get("gemini_api_key"))}


@route("POST", "/api/card/facts")
def card_facts(query, body):
    """v4.7.0: 원고의 [소소의 3줄 팩폭 요약]을 카드 세 줄로 뽑는다."""
    text = _text(body, "body", 20000).strip()
    title = _text(body, "title", 300).strip()
    if not text:
        raise ApiError("원고가 비어 있어요. 먼저 [원고 쓰기]를 눌러 주세요.")
    return {"ok": True, "facts": factcard.extract(text, title)}


@route("GET", "/api/card/presets")
def card_presets(query, body):
    return {"ok": True, "presets": cardmaker.CARD_PRESETS, "default": cardmaker.DEFAULT_PRESET,
            "fonts": cardmaker.CARD_FONTS, "default_font": cardmaker.DEFAULT_FONT}


@route("GET", "/api/card/fonts")
def card_fonts(query, body):
    """v4.7.0: 카드에 쓸 수 있는 글자체 목록. (fonts/ 폴더의 무료 글꼴)"""
    return {"ok": True, "fonts": cardmaker.CARD_FONTS, "default": cardmaker.DEFAULT_FONT}


# ------------------------------------------------------------------ v4.1 무료 이미지
@route("POST", "/api/free-images/suggest")
def free_images_suggest(query, body):
    """원고를 읽고 장면 3개를 골라 무료 사진 3장을 붙인다. (원고 뒤 자동 추천·원클릭)"""
    cfg = storage.load_config()
    title = _text(body, "title", 300).strip()
    text = _text(body, "body", 8000).strip()
    tags = _str_list(body.get("tags"), 10)
    keyword = _text(body, "keyword", 80).strip()
    post_type = _text(body, "type", 40).strip() or "review"
    if post_type not in prompts.TYPE_GUIDE:
        post_type = "review"
    count = int(body.get("count") or 3)
    count = max(1, min(6, count))
    if not (title or text or tags or keyword):
        raise ApiError("원고나 제목을 먼저 넣어 주세요. 글이 있어야 어울리는 사진을 고를 수 있어요.")
    data = free_images.suggest(cfg, title, text, tags, keyword, count=count,
                               post_type=post_type)
    ai_info = {"requested": bool(body.get("ai")), "made": None, "error": ""}
    if ai_info["requested"]:
        # v4.3: 원고에서 고른 대표 장면을 AI 사진으로 한 장 그린다. 실패해도 조용히 무료 사진만 남긴다.
        plan = data.get("plan") or []
        scene = ""
        if plan:
            scene = plan[0].get("scene") or plan[0].get("query_ko") or plan[0].get("query") or ""
        scene = scene or title or text[:60]
        placement = (plan[0].get("placement") if plan else "") or "글 첫머리 대표 사진으로"
        try:
            made = ai_image.generate(cfg.get("gemini_api_key", ""),
                                     ai_image.build_prompt(scene, title))
            item = _ai_image_item(made, scene, placement)
            data["images"] = [item] + [image for image in data.get("images", [])
                                       if image.get("source") != "ai"]
            data["plan"] = [{"query": "ai", "query_ko": "AI 대표 사진", "scene": scene,
                             "placement": placement}] + list(plan)
            ai_info["made"] = item["id"]
            data["message"] = (data.get("message", "") + " 원고에 맞춰 AI 대표 사진 1장도 그렸어요.").strip()
        except Exception as exc:  # noqa: BLE001 - AI 는 선택이고 무료 사진은 그대로 둔다
            ai_info["error"] = getattr(exc, "message", None) or "AI 사진을 만들지 못했어요."
            data["message"] = (data.get("message", "") +
                               " AI 사진은 만들지 못해 무료 사진만 보여 드려요.").strip()
    return {"ok": True, **data, "ai": ai_info,
            "has_caption_source": bool(cfg.get("pexels_api_key") or cfg.get("pixabay_api_key"))}


def _ai_image_item(made: dict, scene: str, placement: str = "") -> dict:
    return {
        "id": "ai:" + storage.now_iso().replace(":", "").replace("-", ""),
        "source": "ai",
        "source_label": "AI 생성",
        "title": (scene or "AI 사진")[:110],
        "thumb_url": made["data_url"],
        "download_url": "",
        "page_url": "",
        "width": 1024, "height": 1024,
        "data_url": made["data_url"],
        "author": "제미나이 이미지 모델",
        "model": made["model"],
        "prompt": made["prompt"],
        "placement": placement,
        "scene": scene,
        "license": {"id": "ai", "name": "AI 생성", "short": "AI 생성",
                    "label": "AI 생성 · 저작권 걱정 없음", "badge": "ai",
                    "attribution": False, "url": "",
                    "note": "제미나이 이미지 모델이 이 글을 읽고 새로 그린 사진이라 다른 곳과 겹치지 않습니다."},
    }


@route("POST", "/api/free-images/search")
def free_images_search(query, body):
    """사용자가 고친 찾을 말로 무료 사진을 찾는다."""
    cfg = storage.load_config()
    words = body.get("keywords")
    if isinstance(words, dict):
        words = list(words.values())
    limit = int(body.get("limit") or 12)
    limit = max(1, min(24, limit))
    post_type = _text(body, "type", 40).strip() or "review"
    allow_buildings = post_type == "place"
    data = free_images.search(cfg, words, per_query=3, limit=limit,
                              allow_buildings=allow_buildings)
    message = ""
    if not data["images"]:
        message = ("사진을 찾지 못했어요. 찾을 말을 영어 낱말로 바꿔 보세요. "
                   "(예: moisturizer jar, child toothbrush)")
    else:
        message = "사진 %d장을 찾았어요. 마음에 드는 사진만 내려받으세요." % len(data["images"])
    return {"ok": True, **data, "message": message, "allow_buildings": allow_buildings,
            "keywords": [item["query"] for item in data["queries"]]}


@route("POST", "/api/free-images/ai")
def free_images_ai(query, body):
    """제미나이 키로 AI 사진 한 장을 만든다. (안 되면 화면이 무료 사진으로 대신 채운다)"""
    cfg = storage.load_config()
    scene = _text(body, "scene", 300).strip()
    title = _text(body, "title", 200).strip()
    placement = _text(body, "placement", 200).strip()
    if not (scene or title):
        raise ApiError("어떤 사진을 만들지 알려 주세요. (장면 설명이나 글 제목)")
    prompt = ai_image.build_prompt(scene or title, title)
    made = ai_image.generate(cfg.get("gemini_api_key", ""), prompt)
    return {"ok": True, "image": _ai_image_item(made, scene or title, placement),
            "message": "AI 사진을 한 장 만들었어요."}
