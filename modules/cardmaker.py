# -*- coding: utf-8 -*-
"""완성된 원고를 읽고 초반 카드(정사각형)의 글자와 디자인을 골라 준다 (v4.7.0).

- 제미나이 키가 있으면 본문을 직접 읽고 카드 제목·본문·디자인을 뽑는다.
- 카드 제목은 제품(대상) 이름만 넣는다. 수식어·부제·긴 문장은 본문으로 보낸다. (v4.5.1)
- 키가 없거나 호출이 실패하면 검색어·제목에서 조용히 뽑아 채운다. (화면은 멈추지 않는다)
- 카드 비율은 정사각형(800×800, 저장은 1600×1600)이고, 디자인은 14가지 프리셋 가운데 하나다.
  v4.6.0 에서 레이아웃이 다른 7가지(polaroid·magazine·grid·terracotta·lavender·olive·midnight)를 더했다.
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
    # v4.6.0: 배경색만 다른 게 아니라 레이아웃·프레임이 다른 디자인
    {"id": "polaroid", "label": "폴라로이드", "use": "사진·추억·기념일 기록"},
    {"id": "magazine", "label": "매거진 커버", "use": "트렌드·컬렉션·이슈"},
    {"id": "grid", "label": "모눈 노트", "use": "공부·계획·체크리스트"},
    {"id": "terracotta", "label": "테라코타 아치", "use": "살림·주방·홈카페"},
    {"id": "lavender", "label": "라벤더 소프트", "use": "뷰티·향·선물"},
    {"id": "olive", "label": "올리브 린넨", "use": "식재료·장보기·자연 살림"},
    {"id": "midnight", "label": "미드나잇 실버", "use": "가전·테크·정보"},
)
PRESET_IDS = tuple(item["id"] for item in CARD_PRESETS)
DEFAULT_PRESET = "cream"

TITLE_MAX = 40
BODY_MAX = 90
QUOTE_MAX = 24
# v4.5.1: 카드 제목에는 제품 이름만 넣는다. (긴 문장은 본문으로)
PRODUCT_MAX = 24
PRODUCT_MAX_WORDS = 3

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
    # v4.6.0 새 디자인 — 앞의 7가지가 먼저 걸리도록 뒤에 둔다.
    ("polaroid", ("추억", "기념일", "돌잔치", "생일", "여행기", "앨범", "가족사진", "첫생일")),
    ("magazine", ("트렌드", "컬렉션", "이슈", "신제품", "런칭", "화보", "스타일", "에디션")),
    ("grid", ("공부", "계획", "체크리스트", "스터디", "노트", "루틴", "일정표", "시험대비")),
    ("terracotta", ("주방", "살림", "홈카페", "식기", "그릇", "수납", "정리함", "커피")),
    ("lavender", ("선물", "향", "디퓨저", "무드", "감성", "포장", "소품", "향초")),
    ("olive", ("장보기", "식재료", "채소", "과일", "반찬", "레시피", "친환경 살림")),
    ("midnight", ("테크", "스마트폰", "모니터", "키보드", "충전기", "이어폰", "전자기기")),
)

EMOJI_RE = re.compile(
    "[\U0001F000-\U0001FAFF\u2600-\u27BF\uFE0F\u2B00-\u2BFF\u2190-\u21FF\u25A0-\u25FF\u200B-\u200D]")
DECOR_RE = re.compile(r"^\s*(#+|\*+|-{2,}|>{1,}|\d+[).])\s*")
# 제품 이름에 붙는 군더더기 — 카드 제목에는 남기지 않는다. (v4.5.1)
# 낱말 단위로 지우기 때문에 '정리함'처럼 제품 이름 안에 든 글자는 건드리지 않는다.
TITLE_NOISE_WORDS = frozenset((
    "후기", "솔직", "솔직후기", "리뷰", "사용기", "사용후기", "실사용후기", "써본후기", "내돈내산",
    "체험단", "추천", "비교", "순위", "총정리", "정리", "장단점", "구매", "최저가", "특가",
    "할인", "세일", "무료배송",
))
TITLE_UNIT_RE = re.compile(r"^\d+(?:\.\d+)?(?:개월|주일|주|일|시간|차|번|회|매|개|ml|mL|g|kg|L)$")
# 제품 이름 뒤에 붙는 부제는 버린다. (v4.5.1)
TITLE_SPLIT_RE = re.compile(r"[,|/·:;!?\n]|–|—| - |\(")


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


# v4.7.0: 카드 글자체. fonts/ 폴더에 함께 넣은 무료 글꼴(SIL OFL)을 화면이 직접 불러 쓴다.
#   'system' 은 지금까지처럼 윈도우에 깔린 고딕·명조를 쓴다.
#   files 는 저장소 fonts/ 안의 파일 이름이다. (화면 static/fonts.css 와 같은 이름)
CARD_FONTS = (
    {"id": "system", "label": "기본 글꼴", "use": "윈도우 기본 고딕", "family": "", "files": ()},
    {"id": "gothic", "label": "나눔고딕", "use": "깔끔한 모던 고딕", "family": "Nanum Gothic",
     "files": ("NanumGothic-Regular.woff2", "NanumGothic-Bold.woff2")},
    {"id": "myeongjo", "label": "나눔명조", "use": "감성 명조·바탕", "family": "Nanum Myeongjo",
     "files": ("NanumMyeongjo-Regular.woff2", "NanumMyeongjo-Bold.woff2")},
    {"id": "gowun", "label": "고운바탕", "use": "부드러운 바탕", "family": "Gowun Batang",
     "files": ("GowunBatang-Regular.woff2", "GowunBatang-Bold.woff2")},
    {"id": "jua", "label": "주아체", "use": "동글동글 포인트", "family": "Jua",
     "files": ("Jua-Regular.woff2",)},
    {"id": "pen", "label": "나눔손글씨", "use": "손글씨", "family": "Nanum Pen Script",
     "files": ("NanumPenScript-Regular.woff2",)},
)
FONT_IDS = tuple(item["id"] for item in CARD_FONTS)
DEFAULT_FONT = "system"
# 카드 이미지용 본문은 3줄까지.
CARD_LINE_MAX = 3
CARD_LINE_CHARS = 40


def normalize_font(value) -> str:
    key = str(value or "").strip().lower()
    return key if key in FONT_IDS else ""


def product_name(*values) -> str:
    """카드 제목에 쓸 제품(또는 대상) 이름만 남긴다. (v4.5.1)

    노릴 검색어·글 제목·제미나이가 뽑은 제품 이름을 차례로 보면서
    부제, 후기·추천 같은 군더더기, 용량·기간 표기를 걷어 낸다.
    세 단어를 넘는 문장은 제품 이름이 아니라고 보고 건너뛴다.
    찾지 못하면 빈 문자열을 돌려주고, 부르는 쪽이 원래 제목으로 채운다.
    """
    for value in values:
        text = clean_text(value, 120)
        if not text:
            continue
        head = TITLE_SPLIT_RE.split(text)[0]
        words = [word for word in head.split()
                 if word not in TITLE_NOISE_WORDS and not TITLE_UNIT_RE.match(word)]
        if not words or len(words) > PRODUCT_MAX_WORDS:
            continue
        head = " ".join(words)[:PRODUCT_MAX].strip()
        if len(head) >= 2:
            return head
    return ""


def card_lines(value) -> list:
    """카드 본문을 2~3줄로 나눈다. v4.7.0 [카드 이미지용] 본문 정리에도 쓴다."""
    text = str(value or "").replace("\r", "")
    rows = []
    for raw in re.split(r"\n+", text):
        line = clean_text(raw, CARD_LINE_CHARS)
        if line:
            rows.append(line)
    if len(rows) <= 1 and rows:
        # 한 줄로 붙어 오면 문장 단위로 끊어 2~3줄로 만든다.
        sentences = [clean_text(piece, CARD_LINE_CHARS)
                     for piece in re.split(r"(?<=[.!?。])\s+", rows[0])]
        sentences = [piece for piece in sentences if piece]
        if len(sentences) > 1:
            rows = sentences
    return rows[:CARD_LINE_MAX]


def card_image_text(title, body, keyword: str = "") -> dict:
    """원고와 함께 받은 [카드 이미지용] 제목·본문을 카드에 넣을 모양으로 다듬는다.

    제목은 제품 이름만 남기고(없으면 받은 그대로), 본문은 2~3줄로 나눈다.
    """
    rows = card_lines(body)
    heading = product_name(title) or product_name(keyword) or clean_text(title, PRODUCT_MAX)
    return {"title": heading, "lines": rows,
            "body": "\n".join(rows)[:BODY_MAX],
            "found": bool(heading or rows)}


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
    # v4.5.1: 검색어나 제목에서 제품 이름만 뽑아 카드 제목에 넣는다.
    card_title = product_name(keyword, title)
    if not card_title:
        card_title = clean_text(headline, TITLE_MAX)
        # 제품 이름을 못 찾았을 때만 제목이 너무 길면 단어 경계에서 26자 안으로 줄인다.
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
    # v4.5.1: 제미나이가 뽑은 제품 이름(product)을 먼저 쓰고, 없으면 검색어·제목에서 뽑는다.
    # 카드 제목에는 제품 이름만 넣고, 제미나이가 쓴 설명은 본문으로 넘긴다.
    product = product_name(data.get("product"), keyword, data.get("title"))
    card_title = product or fallback["title"] or clean_text(data.get("title"), TITLE_MAX)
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
