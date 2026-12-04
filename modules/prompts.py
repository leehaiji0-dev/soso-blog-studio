# -*- coding: utf-8 -*-
"""제미나이에게 보내는 프롬프트. '소소' 블로그의 검수된 문체 기준을 그대로 담는다."""
from __future__ import annotations

STYLE_RULES = """[글쓰기 절대 규칙 - 해지 님이 직접 검수해서 정한 기준]
1. 이모지를 쓰지 않는다. 특수기호도 쓰지 않는다. (예: • · ★ ♥ → ~ ^^ ▶ ■ ※ 등 모두 금지)
2. 본문에 영어 단어와 알파벳을 쓰지 않는다. 브랜드명·제품명도 한글로 풀어 쓴다.
   예: 비타민C는 비타민 시, SPF50은 자외선 차단 지수 50, 500ml는 500밀리리터.
   꼭 필요한 고유 제품명만 예외로 두되 최소화한다.
3. 마크다운 기호를 쓰지 않는다. (#, *, -, >, 1) 같은 번호 목록 금지)
4. 한 문장은 한 줄에 쓴다. 문맥이 바뀌면 빈 줄을 한 번 넣는다. 줄바꿈 문자를 글자로 쓰지 않는다.
5. 설명하는 투가 아니라 이야기하는 투로 쓴다.
   금지: "장점으로는 첫째", "결론적으로", "지금부터 알아보겠습니다", "도움이 되셨길 바랍니다",
        "여러분", "많은 분들이 궁금해하시는", "이상으로", "살펴보았습니다".
6. 30대 엄마가 살림하면서 겪은 일을 풀어놓는 말투로 쓴다. '~요'로 끝내고, 가끔 '~더라고요', '~거든요'를 섞는다.
7. 실명은 쓰지 않는다. 필명은 '소소'다. 아이는 '일곱 살 아들', '예비 초등' 정도로만 표현한다.
8. 글감에 없는 가격, 성분, 효능, 수치는 지어내지 않는다. 확인하지 못한 값은 쓰지 말고
   팩트 체크 목록에 '확인 필요'로 남긴다.
9. 광고성 과장 표현을 쓰지 않는다. '최고', '완벽', '100%' 같은 단정은 근거가 있을 때만 쓴다.
"""

# 원고 길이 선택 (v4.3). 화면의 [원고 길이] 칸과 짝을 이룬다.
LENGTH_PRESETS = {
    "normal": {
        "id": "normal", "label": "보통 (1,500~1,800자)",
        "min": 1500, "floor": 1150, "target": "1,500~1,800자",
        "guide": "문단 8~11개. 소제목 3개. 각 항목은 두세 문장으로 짧게 끊되 빠뜨리지 않는다.",
    },
    "rich": {
        "id": "rich", "label": "넉넉하게 (1,800~2,200자)",
        "min": 1800, "floor": 1450, "target": "1,800~2,200자",
        "guide": "문단 10~15개. 소제목 4~5개. 각 항목마다 겪은 일과 구체적인 숫자·장면을 한두 개씩 붙여 충실하게 쓴다.",
    },
    "long": {
        "id": "long", "label": "아주 길게 (2,400~3,000자)",
        "min": 2400, "floor": 1900, "target": "2,400~3,000자",
        "guide": "문단 13~18개. 소제목 5~6개. 겪은 일을 시간 순서대로 풀고, 비교·대안·꿀팁까지 한 단락씩 더 붙인다.",
    },
}
DEFAULT_LENGTH = "rich"


def length_preset(value) -> dict:
    """화면에서 온 길이 값을 안전하게 하나로 맞춘다."""
    key = str(value or "").strip().lower()
    return LENGTH_PRESETS.get(key, LENGTH_PRESETS[DEFAULT_LENGTH])


# v4.3: 길이와 상관없이 지키는 다섯 단계 구성
DETAIL_PLAN = """① 공감되는 도입과 계기 - 왜 이 제품·장소·정보를 찾게 됐는지, 그날의 상황을 한두 문단으로.
② 특징과 디테일 - 성분·스펙·용량·소재·외관·가격대처럼 확인된 것을 구체적으로. 눈에 보이는 것부터.
③ 실제 사용감과 경험 이야기 - 며칠 써 봤는지, 어떤 순간에 썼는지, 손에 잡히는 장면으로.
④ 장단점과 아쉬운 점 - 좋았던 점만 늘어놓지 않는다. 아쉬웠던 점을 최소 하나, 실제 상황과 함께.
⑤ 추천 대상과 한 줄 요약 - 어떤 사람에게 맞고 어떤 사람에게는 안 맞는지, 소소의 한 줄 정리."""

TYPE_GUIDE = {
    "parenting": """[글 유형: 7세 예비초등 육아·생활정보]
- 예비 초등 엄마의 준비 과정, 생활 습관, 아이와 해 본 경험을 중심으로 쓴다.
- 정보는 사실 위주로 또박또박 전하고, 마지막에 엄마로서의 판단을 한두 줄 덧붙인다.
- 다른 엄마가 검색해서 들어왔을 때 바로 쓸 수 있는 팁을 최소 3개 넣는다.""",
    "review": """[글 유형: 제품 리뷰·체험단 (화공과 시선 팩트체크)]
- 내돈내산인지 체험단인지 첫 부분에서 담백하게 밝힌다. (제공 받은 제품이면 그렇게 쓴다)
- 좋았던 점만 늘어놓지 않는다. 아쉬운 점을 최소 하나, 실제로 써 본 상황과 함께 쓴다.
- 성분표, 함량, 규격, 사용 기간처럼 확인 가능한 숫자를 근거로 쓴다.""",
    "place": """[글 유형: 맛집·나들이 후기]
- 위치, 주차, 웨이팅, 아이와 갔을 때의 상황, 주문한 메뉴와 가격을 실제 동선대로 쓴다.
- 맛 표현은 구체적으로 쓴다. (간이 어땠는지, 면이 어떤 식감이었는지)
- 다시 갈지 말지를 솔직하게 적는다.""",
    "info": """[글 유형: 생활 정보·이슈 정리]
- 검색해서 들어온 사람이 바로 이해할 수 있게 핵심부터 쓴다.
- 출처가 있는 내용은 글감에 있는 범위 안에서만 쓴다.""",
}


def _clip(text: str, limit: int) -> str:
    text = (text or "").strip()
    if len(text) <= limit:
        return text
    return text[:limit] + "\n...(뒤는 생략)"


def build_summary_prompt(title: str, url: str, text: str) -> str:
    return f"""너는 블로그 글감을 정리하는 도우미다.
아래는 쇼핑 페이지나 정보 페이지에서 긁어온 내용이다. 블로그 글을 쓰기 좋게 한국어로 정리해라.
없는 내용은 지어내지 말고 빈 배열로 둬라.

{STYLE_RULES}

[글 제목] {title or "(없음)"}
[주소] {url or "(없음)"}
[긁어온 내용]
{_clip(text, 7000)}

아래 JSON 형식으로만 답한다.
{{
  "one_line": "한 줄 요약 (40자 안팎)",
  "key_points": ["꼭 알아야 할 핵심 3~5개"],
  "specs": ["성분·함량·규격·소재·용량 등 확인된 스펙"],
  "value_points": ["가성비·실사용 관점에서 살펴볼 점 2~4개"],
  "cautions": ["주의사항·확인 필요 사항 1~4개"]
}}"""


def build_generate_prompt(*, post_type: str, memo: str, title_hint: str, material: str,
                          summary: dict | None, factline: bool, chem_view: bool,
                          keyword: str = "", related: list[dict] | None = None,
                          tone_samples: list[dict] | None = None,
                          photos: list[dict] | None = None,
                          style_examples: list[dict] | None = None,
                          style_guide: str = "", length: str = "rich") -> str:
    preset = length_preset(length)
    guide = TYPE_GUIDE.get(post_type, TYPE_GUIDE["info"])
    summary = summary or {}
    related = related or []
    tone_samples = tone_samples or []
    photos = photos or []
    style_examples = style_examples or []
    style_guide = (style_guide or "").strip()

    summary_block = ""
    if summary:
        parts = []
        if summary.get("one_line"):
            parts.append("한 줄 요약: " + str(summary["one_line"]))
        for label, key in (("핵심", "key_points"), ("스펙", "specs"),
                           ("가성비 포인트", "value_points"), ("주의", "cautions")):
            values = summary.get(key) or []
            if values:
                parts.append(label + ": " + " / ".join(str(v) for v in values[:6]))
        summary_block = "\n".join(parts)

    related_block = ""
    if related:
        lines = ["- %s (%s)" % (p.get("title", ""), p.get("link", "")) for p in related[:3]]
        related_block = "아래는 내 블로그에 이미 있는 글이다. 본문 흐름에 자연스러울 때만 1~2개를 언급하고, " \
                        "언급할 때는 링크를 본문에 넣지 말고 internal_links 에 따로 적어라.\n" + "\n".join(lines)

    tone_block = ""
    if tone_samples:
        samples = ["- %s: %s" % (p.get("title", ""), _clip(p.get("description", ""), 200))
                   for p in tone_samples[:3]]
        tone_block = "아래는 내가 지금까지 쓴 글이다. 말투와 문장 길이를 여기에 맞춰라.\n" + "\n".join(samples)

    learned_block = ""
    layout_notes = []
    if style_examples:
        parts = []
        for index, sample in enumerate(style_examples[:5], start=1):
            layout = str(sample.get("layout") or "").strip()
            parts.append("[예시 글 %d] %s\n%s" % (index, str(sample.get("title") or "").strip(),
                                                   str(sample.get("body") or "").strip()))
            if layout:
                layout_notes.append("- 예시 글 %d 구성: %s" % (index, layout))
        learned_block = (
            "[내가 직접 고른 예시 글 - 이 글들이 바로 내 말투다. 가장 중요하다]\n"
            + "\n\n".join(parts)
            + "\n\n위 예시 글들의 어조, 문단 호흡(문단 길이와 빈 줄 넣는 방식), 문장 길이, 자주 쓰는 표현 습관,"
              " 말을 시작하고 맺는 방식을 그대로 따라 쓴다.\n"
              "예시 글의 소재·사실·문장을 그대로 베끼지는 않는다. 이번 글의 글감과 메모로 새로 쓴다.\n"
              "예시 글과 아래 글쓰기 절대 규칙이 부딪히면 절대 규칙을 먼저 지킨다."
        )

    structure_block = ""
    if layout_notes:
        structure_block = (
            "[예시 글의 구성과 사진 배치 - 이것도 따라 쓴다]\n"
            + "\n".join(layout_notes)
            + "\n위 구성 메모에서 도입 방식(첫 문단을 여는 방식), 소제목을 쓰는지와 개수,"
              " 사진이 문단 사이에 들어가는 간격, 마무리·요약 코너의 모양을 읽어라.\n"
              "이번 원고도 그 리듬에 맞춰 쓴다. 예시 글이 두세 문단마다 사진을 넣었다면"
              " 이번 글도 비슷한 간격으로 사진 자리를 잡고, 예시 글이 소제목 없이 이어 썼다면"
              " 소제목을 새로 만들지 않는다.\n"
              "사진이 없는 예시 글이면 사진 자리 안내를 최소한으로 넣는다."
        )


    guide_block = ""
    if style_guide:
        guide_block = ("[내 말투 특징 요약 - 내가 학습시켜 둔 스타일 가이드]\n"
                       + _clip(style_guide, 3000)
                       + "\n이 요약을 원고 전체에 일관되게 적용한다.")

    factline_block = """- 본문 마지막 부분에 아래 세 줄을 정확히 이 형식으로 넣는다.
  [소소의 3줄 팩폭 요약]
  솔직히 이건 흠: (한 줄)
  이런 분은 사지 마세요: (한 줄)
  내 지갑 재구매 의사: (숫자)%""" if factline else "- 3줄 팩폭 요약 코너는 넣지 않는다. 대신 마무리에 솔직한 한 줄을 넣는다."

    chem_block = """- 화공과 전공자의 시선으로 성분·원리·수치를 한 단락 넣는다.
  성분 이름과 역할, 왜 그렇게 되는지 원리를 글감에 있는 범위에서 쉽게 풀어 쓴다.
  근거 없는 효능 주장은 하지 않는다.""" if chem_view else "- 전공 지식을 앞세우지 말고 일반 사용자 눈높이로 쓴다."

    keyword_block = "- 이 글에서 자연스럽게 노릴 검색어: %s (제목과 첫 문단에 자연스럽게 녹인다)" % keyword if keyword else ""
    title_block = ("- 제목에 꼭 넣을 말: %s (추천 제목 가운데 최소 두 개에 이 말을 그대로 넣는다)"
                   % str(title_hint or "").strip()[:120]) if str(title_hint or "").strip() else ""

    photos_block = ""
    photo_slot_block = "- 사진 자리 안내를 4~6곳에 넣는다. 형식은 정확히 [사진 자리: 무엇을 어떻게 찍으면 좋을지]."
    if photos:
        lines = []
        for index, photo in enumerate(photos[:6], start=1):
            caption = str(photo.get("caption") or "").strip()
            lines.append("- 사진 %d%s" % (index, (" · 내가 붙인 설명: " + caption) if caption else ""))
        photos_block = """[내가 올린 사진 - 너는 이 사진을 직접 보고 글을 쓴다]
%s
- 사진에 실제로 찍힌 것을 읽어서 본문에 녹인다. 제품명, 성분표, 제조일자와 사용기한, 용량 표기,
  가격표, 사용 환경(욕실 선반, 주방, 아이 손에 쥔 모습 등)처럼 눈으로 확인되는 것만 쓴다.
- 사진에서 읽은 글자는 그대로 옮겨 적는다. 사진에 없거나 흐려서 읽을 수 없는 값은 지어내지 않는다.
- 사진마다 본문에 [사진 1: 그 자리에 어울리는 한 줄] 형식의 자리를 넣는다. 번호는 위 사진 번호와 맞춘다.
- 사진 자리는 글 흐름에 맞는 곳에 놓고, 사진이 6장을 넘으면 중요한 것부터 6곳에만 넣는다.
- 사진 속 내용을 설명할 때는 "사진을 보면 ~라고 적혀 있어요" 처럼 자연스럽게 이어 쓴다.""" % "\n".join(lines)
        photo_slot_block = ("- 위에 올린 사진 수만큼 사진 자리를 넣는다. 형식은 정확히 [사진 1: 한 줄], "
                            "[사진 2: 한 줄] 처럼 번호를 붙인다. 사진이 없는 자리는 만들지 않는다.")

    return f"""너는 30대 엄마가 운영하는 네이버 블로그 '소소한 일상과 리뷰'의 글을 대신 쓰는 필명 '소소' 작가다.
아래 글감과 내 메모를 가지고 네이버 블로그에 바로 붙여넣을 수 있는 원고를 완성해라.

{STYLE_RULES}

{guide}

[글쓰기 형식]
- 추천 제목 5개: 각 20~32자, 실제로 검색할 법한 말을 넣고 낚시성 표현은 뺀다.
- 본문 분량: {preset["target"]}. 이보다 짧으면 글이 덜된 것이다. 마지막까지 채워 쓴다.
  {preset["guide"]}
  한 문단은 두세 문장(두세 줄)으로 끝내고, 문단이 바뀌면 빈 줄을 하나 넣는다.
- 본문은 아래 다섯 단계를 순서대로 갖추되, 소제목은 기호 없이 짧은 한 줄로 쓴다. (소제목 앞뒤로 빈 줄)
{DETAIL_PLAN}
- 글감과 메모에 없는 사실을 길이를 채우려고 지어내지 않는다. 대신 내가 겪은 장면, 비교, 아쉬웠던 점,
  다시 쓴다면 어떻게 할지를 내 이야기로 풀어 길이를 채운다.
{photo_slot_block}
{factline_block}
{chem_block}
{keyword_block}
{title_block}
- 마무리는 짧게. 인사말과 다음 글 예고 한 줄이면 충분하다.

{photos_block}

[팩트 체크]
- 성분·스펙·주의사항에서 독자가 확인해야 할 점 3~5개.
- 글감에 근거가 없어 비워 둔 값이 있으면 '확인 필요'라고 적는다.

[태그]
- 정확히 10개. 각각 앞에 #을 붙인다. 한글 위주로 하고 제품명·상황·지역을 섞는다.

[카드 이미지용] - 태그 밑에 카드 이미지에 넣을 글을 따로 적는다.
- 카드 제목(card_title): 제품(또는 장소·주제) 이름만 2~12자. 수식어·부제·문장·물음표·느낌표는 넣지 않는다.
  예: '로이어 크림', '알레시 티슈케이스', '세인트존스 호텔'
- 카드 본문(card_body): 카드에 넣을 2~3줄 요약. 한 줄에 12~22자로 끊고 줄바꿈으로 나눈다.
  첫 줄은 이 글의 결론이나 가장 기억에 남는 장면, 둘째 줄은 아쉬운 점, 셋째 줄은 누구에게 맞는지.
  예: '향은 좋고 거품은 적었어요 / 뚜껑이 아이 손에는 뻑뻑했고요 / 혼자 양치 연습하는 아이에게 맞아요'
- 이모지·특수기호·영어 단어를 쓰지 않는다. 숫자와 한글만 쓴다.

[내 메모 - 이 내용을 반드시 살린다]
{_clip(memo, 4000) or "(메모 없음. 글감만으로 쓴다.)"}

[글감]
{_clip(material, 7000) or "(글감 없음. 메모만으로 쓴다. 확인되지 않은 정보는 만들지 않는다.)"}

{("[글감 1차 요약] " + chr(10) + summary_block) if summary_block else ""}

{learned_block}

{structure_block}

{guide_block}

{related_block}
{tone_block}

아래 JSON 형식으로만 답한다. body 안에는 실제 줄바꿈을 넣는다.
{{
  "titles": ["제목1", "제목2", "제목3", "제목4", "제목5"],
  "body": "완성된 본문 전체",
  "factcheck": ["확인 포인트"],
  "tags": ["#태그", ... 10개],
  "card_title": "카드 제목 (제품 이름만)",
  "card_body": "카드 본문 2~3줄 (줄바꿈으로 나눔)",
  "internal_links": [{{"title": "내 기존 글 제목", "link": "https://...", "where": "본문 어디에 넣으면 좋을지"}}]
}}"""


def build_style_guide_prompt(examples: list[dict]) -> str:
    """저장된 예시 글들에서 '내 말투 특징 요약'을 뽑는 프롬프트."""
    parts = []
    for index, sample in enumerate(examples[:8], start=1):
        layout = str(sample.get("layout") or "").strip()
        parts.append("[예시 글 %d] %s\n%s%s" % (
            index, str(sample.get("title") or "").strip(),
            str(sample.get("body") or "").strip()[:2500],
            ("\n[이 글의 구성] " + layout) if layout else ""))
    joined = "\n\n".join(parts)
    return f"""너는 한 사람의 글쓰기 말투를 분석하는 도우미다.
아래는 네이버 블로그 '소소한 일상과 리뷰'를 쓰는 사람이 직접 고른 예시 글이다.
이 글들에서 '이 사람만의 말투와 글 구성'을 뽑아, 앞으로 원고를 쓸 때 지킬 스타일 가이드로 정리해라.

{STYLE_RULES}

[예시 글]
{joined}

[정리 원칙]
1. 문장 길이, 문단 길이와 빈 줄 넣는 방식, 즐겨 쓰는 연결 말, 문장을 맺는 방식(~요, ~더라고요, ~거든요 등)을 구체적으로 적는다.
2. 도입 방식(첫 문단을 어떻게 여는지), 소제목 사용 여부와 개수, 사진이 문단 사이에 들어가는 리듬, 마무리·요약 코너의 모양도 적는다.
3. 소재나 사실은 적지 않는다. 말투와 글쓰기 습관만 적는다.
4. 예시 글에서 실제로 보이는 특징만 적는다. 일반적인 블로그 조언을 늘어놓지 않는다.
5. 이모지·특수기호·영어 단어를 쓰지 않는다.

아래 JSON 형식으로만 답한다.
{{
  "one_line": "이 사람의 말투를 한 문장으로 (40자 안팎)",
  "traits": ["말투 특징 4~6개. 예: 문단은 두세 문장으로 짧게 끊고, 사이에 빈 줄을 넣는다"],
  "sentence_rules": ["문장·문단 습관 2~4개"],
  "opening": ["글을 시작하는 방식 1~3개. 예: 계절이나 상황 이야기로 시작한다"],
  "structure": ["소제목·사진 배치 리듬 1~3개. 예: 사진을 두 문단마다 한 장 넣고 소제목은 쓰지 않는다"],
  "closing": ["마무리·요약 스타일 1~2개. 예: 재구매 의사를 숫자로 남긴다"],
  "avoid": ["이 예시 글들에서 쓰지 않는 표현·형식 2~3개"]
}}"""


def build_photo_style_prompt(photo_count: int, captions: list[str] | None = None) -> str:
    """사진(블로그 캡처·리뷰 이미지)을 읽어 말투 예시 글로 옮기는 프롬프트."""
    captions = [str(item).strip() for item in (captions or []) if str(item).strip()]
    caption_block = ""
    if captions:
        caption_block = "[내가 사진에 붙인 설명]\n" + "\n".join(
            "- 사진 %d: %s" % (index + 1, caption) for index, caption in enumerate(captions)) + "\n"
    return f"""너는 블로그 글 화면을 찍은 사진을 읽고, 그 사람의 말투를 학습 재료로 정리하는 도우미다.
아래 사진 {int(photo_count)}장은 블로그 글, 리뷰, 카드뉴스 화면을 찍은 것이다.
사진에 보이는 글을 읽고, 앞으로 원고를 쓸 때 참고할 '예시 글' 하나로 옮겨 적어라.

{STYLE_RULES}

{caption_block}[옮기는 원칙]
1. 사진에 실제로 보이는 글을 위에서 아래로 읽어 본문으로 옮긴다. 사진에 없는 내용은 지어내지 않는다.
2. 잘린 문장은 문맥에 맞게 자연스럽게 잇되, 없는 사실·가격·수치를 더하지 않는다.
3. 문단 호흡을 살린다. 한 문장은 한 줄로 쓰고, 문단이 바뀌면 빈 줄을 하나 넣는다.
4. 사진 속 이모지와 특수기호는 뺀다. 영어 제품명은 한글로 풀어 쓰되 고유 제품명만 남긴다.
5. 여러 장이면 이어지는 한 편의 글로 합친다. 같은 내용이 겹치면 한 번만 쓴다.
6. title 은 사진 속 제목이나 첫 문장에서 40자 안으로 뽑는다.
7. note 에는 사진에서 본 강조 방식(굵은 글씨, 색, 말줄임 등)을 두 줄 이내로 적는다.
8. layout 에는 사진에서 본 구성(소제목 개수, 사진이 문단 사이 어디에 놓였는지)을 한 줄로 적는다.

아래 JSON 형식으로만 답한다. body 안에는 실제 줄바꿈을 넣는다.
{{
  "title": "글 제목 (40자 안)",
  "body": "사진에서 읽은 글 전체",
  "note": "사진에서 본 강조 방식",
  "layout": "사진에서 본 구성 한 줄"
}}"""


def build_topic_prompt(name: str, hints: str = "", today: str = "") -> str:
    """이름만 넣었을 때 글감을 만들기 위한 조사 프롬프트.

    구글 검색 그라운딩(tools)과 함께 부르면 최신 정보를 근거로 정리한다.
    """
    return f"""너는 블로그 글감을 조사하는 도우미다. 아래 이름(상품명 또는 주제)을 검색해서
블로그 원고의 재료가 될 사실만 골라 정리해라.

{STYLE_RULES}

[조사 대상] {name}
[오늘 날짜] {today or "(알 수 없음)"}
{hints}

[조사 원칙]
1. 실제로 확인되는 정보만 적는다. 가격, 성분, 함량, 규격, 효능, 출시일은 근거가 없으면 빈 배열로 둔다.
2. 가격은 '몇 원부터 몇 원 사이'처럼 범위로 적고, 어느 판매처·언제 기준인지 함께 적는다.
   확인하지 못했으면 prices 를 빈 배열로 두고 cautions 에 '가격 확인 필요'라고 적는다.
3. 상품이면 성분·소재·용량·규격·사용 대상·주의사항을, 주제면 정의·대상·시기·준비물·비용을 중심으로 모은다.
4. 블로그에 쓸 때 독자가 직접 확인해야 할 점을 팩트체크 포인트로 3~5개 뽑는다.
5. 광고 문구를 그대로 옮기지 않는다. '최고', '완벽', '100%' 같은 단정은 근거가 있을 때만 쓴다.
6. 이모지와 특수기호를 쓰지 않는다.

아래 JSON 형식으로만 답한다.
{{
  "one_line": "한 줄 요약 (40자 안팎)",
  "key_points": ["핵심 정보 3~5개"],
  "specs": ["성분·소재·용량·규격·사용 대상 등 확인된 스펙"],
  "prices": ["가격대 (판매처·시점 포함)"],
  "cautions": ["주의사항·확인 필요 사항 1~4개"],
  "facts": ["원고 쓰기 전에 확인할 팩트체크 포인트 3~5개"],
  "keywords": ["함께 노릴 만한 검색어 3~6개"]
}}"""


def build_image_query_prompt(title: str, body: str, tags=None, keyword: str = "",
                             section_notes: str = "", post_type: str = "review") -> str:
    """원고를 읽고 '어떤 사진이 어디에 어울리는지' 세 장면을 뽑는 프롬프트."""
    tag_text = " ".join(str(tag) for tag in (tags or [])[:10])
    place_note = ("이 글은 여행·나들이·맛집 글이다. 장소의 건물·거리·풍경 사진도 어울리지만,"
                  " 그래도 글에 나온 그 장소와 관련된 것만 고르고 다른 도시의 건물을 채우지 않는다.")
    product_note = ("이 글은 제품·화장품·생활용품·육아용품 글이다. 건물·거리·풍경·지도·박물관·교회·"
                    "기차역·마천루·옛날 흑백사진·인물 초상화는 절대 고르지 않는다. 사진 검색에 그런 사진이"
                    " 섞여 나오면 글과 전혀 상관없는 사진이 되어 버린다.")
    type_note = place_note if post_type == "place" else product_note
    return f"""너는 네이버 블로그 글에 넣을 사진을 고르는 도우미다.
아래 글을 읽고, 무료 사진 사이트(영어로 검색됨)에서 찾을 수 있는 '사진 장면'을 세 개 골라라.

[글 제목] {str(title or "").strip()[:200]}
[글 유형] {post_type}
[노릴 검색어] {str(keyword or "").strip()[:80]}
[태그] {tag_text[:200]}
[글 본문]
{str(body or "").strip()[:4000]}
{section_notes}

[이 글에 맞는 사진]
{type_note}

[고르는 원칙]
1. query 는 영어로 2~4단어. 사진에 실제로 찍혀 있을 법한 구체적인 사물·질감·손·실내 장면만 쓴다.
   좋은 예: skincare cream jar flatlay, moisturizer texture hand, cosmetic bottle minimalist,
   child toothbrush bathroom, laundry basket folded towels, homemade soup bowl table.
   나쁜 예: cream (건물이 섞임), skin, lotion, foot, store, beauty, life, home (너무 넓어 엉뚱한 사진이 온다),
   abstract, concept, background, architecture, building, city, street, map, history.
2. 추상어·개념어·분위기어만 쓰지 않는다. 반드시 눈에 보이는 물건이나 손, 질감, 실내 모습을 넣는다.
   제품 글은 '제품 통이나 튜브', '손에 덜어 바른 질감', '욕실·주방 선반 위에 놓인 모습'처럼 좁힌다.
3. 세 개는 서로 다른 장면이어야 한다. 같은 낱말을 세 번 쓰지 않는다.
   예: 첫 장면은 대표 사물 클로즈업, 둘째는 손으로 쓰는 모습, 셋째는 집 안에 놓인 모습.
4. 사람 얼굴이 크게 나오는 장면, 병원·주사·상처·술·담배처럼 불편한 장면은 고르지 않는다.
5. 건물·풍경·지도·도해·로고·옛날 사진이 나올 만한 검색어는 쓰지 않는다. (여행·장소 글이 아닌 이상)
6. placement 에는 '이 사진을 글의 어느 부분에 넣으면 좋은지'를 한국어 한 문장으로 적는다.
   예: '뚜껑이 뻑뻑하다고 쓴 문단 바로 뒤', '글 첫머리 대표 사진으로'.
7. scene 에는 어떤 사진인지 한국어로 한 줄 적는다. 예: '욕실 선반 위에 놓인 크림 통'.
8. 이모지와 특수기호를 쓰지 않는다.

아래 JSON 형식으로만 답한다.
{{
  "images": [
    {{"query": "english photo search words", "query_ko": "한국어 검색어", "scene": "장면 한 줄", "placement": "글 어디에 넣을지"}},
    {{"query": "...", "query_ko": "...", "scene": "...", "placement": "..."}},
    {{"query": "...", "query_ko": "...", "scene": "...", "placement": "..."}}
  ]
}}"""


def build_card_prompt(title: str, body: str, tags=None, keyword: str = "") -> str:
    """v4.3: 완성된 원고를 읽고 글 첫머리에 넣을 카드 글자와 디자인을 뽑는다."""
    tag_text = " ".join(str(tag) for tag in (tags or [])[:10])
    return f"""너는 네이버 블로그 글 첫머리에 넣을 '초반 카드 이미지'를 만드는 편집자다.
아래 원고를 처음부터 끝까지 읽고, 글의 맛을 가장 잘 살리는 카드 한 장을 설계해라.

[글 제목] {str(title or "").strip()[:200]}
[노릴 검색어] {str(keyword or "").strip()[:80]}
[태그] {tag_text[:200]}
[원고 본문]
{str(body or "").strip()[:6000]}

[카드 글자 규칙]
1. product: 이 글의 제품(또는 장소·제도·주제) 이름만 적는다. 브랜드와 제품명만, 2~12자.
   수식어·부제·긴 문장·감탄을 붙이지 않는다. 예: '로이어 크림', '알레시 티슈케이스', '세인트존스 호텔'
   제품 이름을 알아낼 수 없으면 빈 문자열로 둔다.
2. title: product 와 똑같이 적는다. 카드 제목 칸에는 제품 이름만 들어간다.
   '일곱 살이 혼자 열기엔 버거운 치약 뚜껑'처럼 설명을 늘어놓은 문장, 물음표·느낌표, 낚시성 표현은 쓰지 않는다.
3. body: 1~2문장, 30~60자. 카드 제목에서 빼낸 느낌과 이 글의 결론이나 내 경험 한 조각을 여기에 담는다.
   예: '일주일 써 보니 향은 좋고 거품은 적었어요'
4. quote: 카드에 작게 넣을 한 마디(선택). 20자 안. 없으면 빈 문자열로 둔다.
5. 이모지·특수기호·영어 단어를 쓰지 않는다. 숫자와 한글만 쓴다.

[디자인 고르기] 글의 분위기에 맞는 preset 을 하나 고른다. 아래 목록의 id 만 쓴다.
- cream: 따뜻한 크림 노트. 살림·육아·일상 후기에 무난하다.
- editorial: 잡지 지면 같은 흑백 에디토리얼. 정보 글·칼럼·정리에 어울린다.
- charcoal: 차콜과 골드의 시크한 톤. 프리미엄 제품·가전·인테리어에 어울린다.
- sage: 소프트 세이지·민트. 자연·친환경·건강·산책 글에 어울린다.
- rose: 로즈 코랄. 화장품·뷰티·리뷰에 어울린다.
- sky: 스카이 블루의 깔끔한 톤. 육아 정보·학교·생활정보에 어울린다.
- sand: 샌드 브라운. 맛집·카페·여행·겨울 살림에 어울린다.
- polaroid: 폴라로이드 사진 프레임. 흰 테두리·테이프·손글씨 캡션. 사진 많은 추억·기념일·가족 기록에 어울린다.
- magazine: 매거진 커버. 이슈 번호·큰 제목·하단 컬러 블록. 트렌드·신제품·컬렉션·스타일 글에 어울린다.
- grid: 모눈 노트. 모눈 격자·인덱스 탭·체크 박스. 공부·계획·체크리스트·정리 노트에 어울린다.
- terracotta: 테라코타 아치. 따뜻한 클레이 아치와 크림 글자. 살림·주방·홈카페·인테리어 소품에 어울린다.
- lavender: 라벤더 소프트. 연보라 그라데이션·둥근 화이트 패널. 뷰티·향·선물·감성 리뷰에 어울린다.
- olive: 올리브 린넨. 올리브 이중 보더·린넨 결·올리브 가지. 식재료·장보기·친환경 살림에 어울린다.
- midnight: 미드나잇 실버. 딥 네이비 배경·실버 라인·기하 코너. 가전·테크·정보·설정 안내에 어울린다.

아래 JSON 형식으로만 답한다.
{{
  "product": "제품 이름만",
  "title": "product 와 같은 제품 이름",
  "body": "카드에 넣을 한두 문장",
  "quote": "작은 한 마디 (없으면 빈 문자열)",
  "preset": "cream|editorial|charcoal|sage|rose|sky|sand|polaroid|magazine|grid|terracotta|lavender|olive|midnight 중 하나",
  "reason": "왜 이 디자인인지 한 줄"
}}"""


def build_extend_prompt(*, title: str, body: str, target: str, min_chars: int,
                        post_type: str = "review", memo: str = "") -> str:
    """v4.3: 원고가 목표보다 짧게 나왔을 때 같은 말투로 살을 붙이는 프롬프트."""
    guide = TYPE_GUIDE.get(post_type, TYPE_GUIDE["info"])
    return f"""너는 필명 '소소' 작가다. 아래 원고가 목표 분량보다 짧다. 이미 쓴 문장은 그대로 두고,
빠진 살을 붙여 {target} 분량으로 완성해라. 새 글을 쓰지 말고 같은 글을 이어서 채운다.

{STYLE_RULES}

{guide}

[지금 원고] 제목: {str(title or "").strip()[:160]}

{str(body or "").strip()[:9000]}
{("[내 메모]" + chr(10) + _clip(memo, 2000)) if str(memo or "").strip() else ""}

[살 붙이는 방법]
1. 이미 있는 문단은 지우거나 순서를 바꾸지 않는다. 문장만 다듬는 것도 안 된다.
2. 아래 다섯 단계 중 지금 원고에 약한 곳을 찾아 문단을 더한다. (최소 {int(min_chars)}자)
{DETAIL_PLAN}
3. 글감과 메모에 없는 가격·성분·수치를 새로 지어내지 않는다. 대신 내가 겪은 장면과 비교, 아쉬웠던 점을 풀어 쓴다.
4. [사진 자리] 표시와 [소소의 3줄 팩폭 요약]이 원고에 있으면 그 자리와 형식을 그대로 둔다.
5. 이모지·특수기호·영어 단어·마크다운 기호를 쓰지 않는다.

아래 JSON 형식으로만 답한다. body 에는 완성된 본문 전체를 다시 담는다.
{{
  "body": "완성된 본문 전체"
}}"""
