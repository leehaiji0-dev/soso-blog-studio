# -*- coding: utf-8 -*-
"""프로그램 버전을 한 곳(version.json)에서 읽는다.

updater.py 가 새 코드를 받아 오면 version.json 도 함께 바뀌므로,
server.py·API·화면 배지가 모두 같은 번호를 보여 준다.
version.json 이 없거나 깨졌으면 아래 DEFAULT_VERSION 을 쓴다.
"""
from __future__ import annotations

import json
from pathlib import Path

DEFAULT_VERSION = "4.7.0"
VERSION_FILE = Path(__file__).resolve().parent.parent / "version.json"


def read(path=None) -> str:
    try:
        raw = (Path(path) if path else VERSION_FILE).read_text(encoding="utf-8")
    except OSError:
        return DEFAULT_VERSION
    try:
        data = json.loads(raw)
    except ValueError:
        return DEFAULT_VERSION
    if not isinstance(data, dict):
        return DEFAULT_VERSION
    value = str(data.get("version", "")).strip()
    return value or DEFAULT_VERSION


VERSION = read()
