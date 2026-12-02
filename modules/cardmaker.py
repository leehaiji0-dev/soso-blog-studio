# -*- coding: utf-8 -*-
"""완성된 원고를 읽고 초반 카드(정사각형)의 글자와 디자인을 골라 준다 (v4.4).

- 제미나이 키가 있으면 본문을 직접 읽고 카드 제목·본문·디자인을 뽑는다.
- 키가 없거나 호출이 실패하면 첫 문장과 제목에서 조용히 뽑아 채운다. (화면은 멈추지 않는다)
- 카드 비율은 정사각형(800×800, 저장은 1600×1600)이고, 디자인은 7가지 프리셋 가운데 하나다.
표준 라이브러리만 쓴다.
"""
from __future__ import annotations

import re

from . import gemini, prompts

# 화면(static/app.js CARD_PRESETS)과 같은 id 를 쓴다.
CARD_PRESETS = (
    {"id": "cream", "label": "크림 노트", "use": "살림·육아·일상 후기"},
    {"id": "editorial", "label": "에디토리얼", "use": "정보·칼럼·정리"},
    {"id": "charcoal", "label": "차콜 골드", "use": "프리미엄·가전·인테리어"},
    {"id": "sage", "label": "세이지 민트", "use": "자연·건강·산책"},
    {"id": "rose", "label": "로즈 코랄", "use": "화장품·뷰티 리뷰"},
    {"id": "sky", "label": "스카이 클린", "use": "육아 정보·생활정보"},
    {"id": "sand", "label": "샌드 브라운", "use": "맛집·카페·여행"},
)
PRESET_IDS = tuple(item["id"] for item in CARD_PRESETS)
DEFAULT_PRESET = "cream"

TITLE_MAX = 40
BODY_MAX = 90
QUOTE_MAX = 24

# 글에 이런 말이 있으면 그 분위기의 디자인을 먼저 고른다. (키 없이도 쓸 수 있는 작은 규칙)
PRESET_HINTS = (
    ("rose", ("화장품", "크림", "로션", "세럼", "에센스", "앰플", "립", "메이크업", "뷰티",
              "향수", "클렌징", "선크림", "자외선", "피부", "각질", "풋크림", "샴푸")),
    ("sky", ("육아", "아이", "아들", "딸", "예비초등", "초등", "학교", "가방", "한자", "숙제",
             "학원", "준비물", "교과", "급식", "유치원", "신학기")),
    ("sand", ("맛집", "카페", "여행", "나들이", "숙소", "펜션", "호텔", "강릉", "대관령",
              "시장", "메뉴", "주차", "웨이팅", "브런치", "격자")),
    ("charcoal", ("가전", "인테리어", "노트북", "청소기", "공기청정", "프리미엄", "커튼",
                  "소파", "조명", "주방가전", "무선")),
    ("sage", ("친환경", "유기농", "건강", "산책", "자연", "식물", "텀블러", "다이어트",
              "영양제", "비타민", "홈가드닝", "숲")),
    ("editorial", ("정보", "정리", "정책", "신청", "방법", "절차", "비교", "총정리",
                   "안내", "지원금", "제도", "확인")),
)

EMOJI_RE = re.compile(
    "[\U0001F000-\U0001FAFF\u2600-\u27BF\uFE0F\u2B00-\u2BFF\u2190-\u21FF\u25A0-\u25FF\u200B-\u200D]")
DECOR_RE = re.compile(r"^\s*(#+|\*+|-{2,}|>{1,}|\d+[).])\s*")


def clean_text(value, limit: int = 60) -> str:
    """카드에 넣을 글자에서 이모지·특수기호·마크다운을 걷어 낸다."""
    text = str(value or "").replace("\r", " ")
    text = EMOJI_RE.sub("", text)
    text = DECOR_RE.sub("", text)
    text = text.replace("~", "").replace("^", "").replace("•", " ").replace("·", " ")
    text = re.sub(r"[*_`\[\]{}<>|\\\"']", "", text)
    text = re.sub(r"\s+", " ", text).strip(" .")
    return text[:limit].strip()


def normalize_preset(value) -> str:
    key = str(value or "").strip().lower()
    return key if key in PRESET_IDS else ""


def guess_preset(text: str) -> str:
    """제목·태그·본문 앞부분에서 디자인을 고른다. (제미나이 없이)"""
    value = str(text or "")
    best, best_hits = DEFAULT_PRESET, 0
    for preset, words in PRESET_HINTS:
        hits = sum(1 for word in words if word in value)
        if hits > best_hits:
            best, best_hits = preset, hits
    return best


def _first_sentence(text: str, limit: int) -> str:
    body = re.sub(r"\[[^\]]{1,40}\]", " ", str(text or ""))
    paragraphs = [re.sub(r"\s+", " ", para).strip() for para in re.split(r"\n{2,}", body)]
    paragraphs = [para for para in paragraphs if para and not para.startswith("사진")]
    for para in paragraphs:
        for sentence in re.findall(r"[^.!?。\n]+[.!?。]?", para):
            sentence = sentence.strip()
            if len(sentence) >= 12:
                return sentence[:limit].strip()
    return (paragraphs[0] if paragraphs else "")[:limit].strip()


def fallback_card(title: str, body: str, tags=None, keyword: str = "") -> dict:
    """제미나이 없이 원고 첫머리에서 카드 글자를 뽑는다."""
    headline = clean_text(title, 160)
    if not headline:
        headline = _first_sentence(body, 60)
    card_title = clean_text(headline, TITLE_MAX)
    # 제목이 너무 길면 단어 경계에서 26자 안으로 줄인다.
    if len(card_title) > 26:
        cut = card_title[:26].rstrip()
        if " " in cut[10:]:
            cut = cut[:cut.rfind(" ")]
        card_title = cut

    card_body = clean_text(_first_sentence(body, BODY_MAX), BODY_MAX)
    if card_body and card_title and card_body[:14] == card_title[:14]:
        # 본문 첫 문장이 제목과 거의 같으면 그다음 문장을 쓴다.
        rest = body.replace(card_body, " ", 1) if card_body in body else body
        card_body = clean_text(_first_sentence(rest, BODY_MAX), BODY_MAX)
    preset = guess_preset(" ".join([str(title or ""), str(keyword or ""), " ".join(tags or []),
                                    str(body or "")[:400]]))
    return {"title": card_title, "body": card_body, "quote": "", "preset": preset,
            "reason": "원고 첫머리에서 뽑았어요."}


def from_draft(cfg: dict, title: str, body: str, tags=None, keyword: str = "",
               post_type: str = "") -> dict:
    """원고를 읽고 카드 글자·디자인을 돌려준다.

    반환: {card: {title, body, quote, preset, reason}, used_gemini, model, message}
    """
    cfg = cfg or {}
    title = str(title or "").strip()
    body = str(body or "").strip()
    if not (title or body):
        raise ValueError("원고가 비어 있어요. 먼저 [원고 쓰기]를 눌러 주세요.")
    if len(body) < 20 and len(title) < 8:
        raise ValueError("카드를 만들려면 원고가 조금 더 필요해요. 본문을 조금 더 써 주세요.")

    fallback = fallback_card(title, body, tags, keyword)
    key = str(cfg.get("gemini_api_key") or "").strip()
    message = ""
    if not key:
        message = "제미나이 키가 없어 원고 첫머리에서 카드 글자를 뽑았어요. 마음에 안 들면 직접 고치세요."
        return {"card": fallback, "used_gemini": False, "model": "", "message": message}

    model = gemini.normalize_model(cfg.get("model", ""))
    try:
        prompt = prompts.build_card_prompt(title, body, tags, keyword)
        data = gemini.generate_json(key, model, prompt, temperature=0.4,
                                    max_tokens=1200, timeout=60)
    except Exception as exc:  # noqa: BLE001 - 카드 때문에 원고가 막히면 안 된다
        message = ("제미나이로 카드 글자를 읽지 못해 원고 첫머리에서 뽑았어요. (%s)"
                   % (getattr(exc, "message", None) or type(exc).__name__))
        return {"card": fallback, "used_gemini": False, "model": model, "message": message}

    if not isinstance(data, dict):
        data = {}
    card_title = clean_text(data.get("title"), TITLE_MAX) or fallback["title"]
    card_body = clean_text(data.get("body"), BODY_MAX) or fallback["body"]
    quote = clean_text(data.get("quote"), QUOTE_MAX)
    preset = normalize_preset(data.get("preset")) or fallback["preset"]
    reason = clean_text(data.get("reason"), 80) or "글 분위기에 맞춰 골랐어요."
    used = bool(card_title and (card_body or card_title != fallback["title"]))
    message = ("제미나이가 원고를 읽고 카드 글자와 디자인을 골랐어요."
               if used else "원고 첫머리에서 카드 글자를 뽑았어요.")
    return {"card": {"title": card_title, "body": card_body, "quote": quote,
                     "preset": preset, "reason": reason},
            "used_gemini": used, "model": gemini.last_model() or model, "message": message}
