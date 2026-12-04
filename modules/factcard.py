# -*- coding: utf-8 -*-
"""원고의 [소소의 3줄 팩폭 요약]을 읽어 '3줄 팩폭 요약 카드'의 세 줄을 만든다 (v4.7.0).

- 원고 마지막에 늘 들어가는 세 줄(솔직히 이건 흠 / 이런 분은 사지 마세요 / 내 지갑 재구매 의사)을
  라벨과 내용으로 나눠 돌려준다.
- 세 줄이 없으면 원고 안에서 아쉬운 점·안 맞는 사람·재구매를 말한 문장만 골라 채운다.
  (없는 말을 지어내지 않는다. 못 찾으면 빈 글자로 두고 화면이 직접 쓰게 한다.)
표준 라이브러리만 쓴다.
"""
from __future__ import annotations

import re

MARKERS = ("[소소의 3줄 팩폭 요약]", "[소소의 3 줄 팩폭 요약]", "[3줄 팩폭 요약]")
# 카드에 들어가는 세 칸. (id, 카드에 보이는 라벨, 원고에서 찾을 말)
SLOTS = (
    ("flaw", "솔직히 이건 흠", ("흠", "아쉬", "단점")),
    ("skip", "이런 분은 사지 마세요", ("사지 마", "사지마", "안 맞", "권하지")),
    ("repurchase", "내 지갑 재구매 의사", ("재구매",)),
)
LABEL_MAX = 24
TEXT_MAX = 46
PERCENT_RE = re.compile(r"(\d{1,3})\s*%")

# 원고에서 그 칸을 대신 채울 문장을 고르는 말
FALLBACK_HINTS = {
    "flaw": ("아쉬", "단점", "흠", "그렇지만", "다만", "부족"),
    "skip": ("안 맞", "싫", "불편", "힘들", "권하지", "사지 마"),
    "repurchase": ("재구매", "다시 살", "또 살"),
}
BULLET_RE = re.compile(r"^\s*(?:[-*•·>]+|\d+[).]|[①-⑳])\s*")
SPACE_RE = re.compile(r"[ \t\u00a0]+")


def default_labels() -> list:
    return [label for _id, label, _words in SLOTS]


def _clean(value, limit: int) -> str:
    text = str(value or "").replace("\r", " ")
    text = BULLET_RE.sub("", text)
    text = text.replace("\u200b", "").strip()
    text = SPACE_RE.sub(" ", text).strip(" .·")
    return text[:limit].strip()


def _slot_of(label: str):
    """라벨 글자로 세 칸 가운데 어디인지 찾는다. 못 찾으면 None."""
    value = str(label or "").replace(" ", "")
    for slot_id, _label, words in SLOTS:
        for word in words:
            if word.replace(" ", "") in value:
                return slot_id
    return None


def _section_lines(body: str) -> list:
    """[소소의 3줄 팩폭 요약] 아래에 이어지는 줄만 뽑는다."""
    text = str(body or "").replace("\r\n", "\n").replace("\r", "\n")
    start = -1
    for marker in MARKERS:
        index = text.find(marker)
        if index >= 0 and (start < 0 or index < start):
            start = index
    if start < 0:
        return []
    rest = text[start:].split("\n")[1:]
    lines = []
    for raw in rest:
        line = raw.strip()
        if not line:
            if lines:
                break
            continue
        if line.startswith("[") and line.endswith("]"):
            break
        if line.startswith("사진"):
            continue
        lines.append(line)
        if len(lines) >= 3:
            break
    return lines


def _split_line(line: str) -> tuple:
    """'솔직히 이건 흠: 뚜껑이 뻑뻑해요' -> ('솔직히 이건 흠', '뚜껑이 뻑뻑해요')"""
    for mark in (":", "："):
        if mark in line:
            head, tail = line.split(mark, 1)
            return head.strip(), tail.strip()
    return "", line.strip()


def extract(body: str, title: str = "") -> dict:
    """원고에서 3줄 팩폭 요약을 뽑는다.

    돌려주는 값:
      {found, source, title, items[{id,label,text}], percent, lines[], message}
    """
    body = str(body or "")
    items = {slot_id: {"id": slot_id, "label": label, "text": ""}
             for slot_id, label, _words in SLOTS}
    found = False
    order = 0
    for line in _section_lines(body):
        head, tail = _split_line(line)
        slot_id = _slot_of(head) if head else None
        if slot_id is None:
            slot_id = SLOTS[min(order, len(SLOTS) - 1)][0]
        order += 1
        if not items[slot_id]["text"]:
            items[slot_id]["text"] = _clean(tail, TEXT_MAX)
            if head:
                label = _clean(head, LABEL_MAX)
                if label:
                    items[slot_id]["label"] = label
            found = found or bool(items[slot_id]["text"])

    percent = ""
    for slot_id in ("repurchase", "flaw", "skip"):
        match = PERCENT_RE.search(items[slot_id]["text"])
        if match:
            percent = match.group(1) + "%"
            rest = _clean(PERCENT_RE.sub("", items[slot_id]["text"]), TEXT_MAX)
            # 퍼센트만 적힌 줄이면 그 숫자를 그대로 카드에 보여 준다.
            items[slot_id]["text"] = rest or percent
            break

    source = "draft" if found else "empty"
    if not found:
        filled = _fill_from_body(body)
        if any(filled.values()):
            for slot_id, text in filled.items():
                items[slot_id]["text"] = text
            source = "guessed"
            found = True

    rows = [items[slot_id] for slot_id, _label, _words in SLOTS]
    lines = [((row["label"] + ": ") if row["text"] else "") + row["text"] for row in rows]
    if source == "draft":
        message = "원고의 3줄 팩폭 요약을 그대로 가져왔어요."
    elif source == "guessed":
        message = "원고에 3줄 요약이 없어 본문에서 아쉬운 점·안 맞는 사람·재구매를 찾아 채웠어요. 확인해 주세요."
    else:
        message = "원고에서 팩폭 요약을 찾지 못했어요. 세 칸에 직접 써 주세요."
    return {
        "found": found,
        "source": source,
        "title": _clean(title, 40),
        "items": rows,
        "percent": percent,
        "lines": lines,
        "message": message,
    }


def _sentences(body: str) -> list:
    text = re.sub(r"\[[^\]]{1,40}\]", " ", str(body or ""))
    text = text.replace("\r", "")
    out = []
    for piece in re.split(r"(?<=[.!?。])\s|\n+", text):
        value = _clean(piece, 80)
        if len(value) >= 8:
            out.append(value)
    return out


def _fill_from_body(body: str) -> dict:
    """본문 문장 가운데 그 칸에 맞는 말이 든 문장만 가져온다. (지어내지 않는다)"""
    sentences = _sentences(body)
    filled = {"flaw": "", "skip": "", "repurchase": ""}
    used = set()
    for slot_id in ("flaw", "skip", "repurchase"):
        for index, sentence in enumerate(sentences):
            if index in used:
                continue
            if any(hint in sentence for hint in FALLBACK_HINTS[slot_id]):
                filled[slot_id] = sentence[:TEXT_MAX].strip()
                used.add(index)
                break
    return filled
