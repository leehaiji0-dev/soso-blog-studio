#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""소소 블로그 스튜디오 - 자동 업데이트.

`실행하기.bat` 가 server.py 보다 먼저 이 파일을 한 번 돌린다.
  python updater.py            새 버전이 있으면 내려받아 덮어쓰고 끝난다
  python updater.py --check    있는지만 확인하고 내려받지는 않는다

- 파이썬 3.8 이상 표준 라이브러리만 쓴다. git 이 없어도, pip install 없이도 된다.
- 인터넷이 없거나 GitHub 이 느리면 안내만 하고 조용히 끝난다. (프로그램 실행을 막지 않는다)
- data 폴더(설정·키·저장한 글)는 절대 덮어쓰거나 지우지 않는다.
- 지운 파일은 없다. 새로 받은 파일만 덮어쓴다.
"""
from __future__ import annotations

import io
import json
import os
import shutil
import socket
import sys
import zipfile
from pathlib import Path, PurePosixPath
from urllib.error import URLError
from urllib.request import Request, urlopen

REPO = "leehaiji0-dev/soso-blog-studio"
BRANCH = "main"
VERSION_URL = "https://raw.githubusercontent.com/%s/%s/version.json" % (REPO, BRANCH)
ZIP_URL = "https://github.com/%s/archive/refs/heads/%s.zip" % (REPO, BRANCH)
USER_AGENT = "SosoBlogStudioUpdater/1.0 (+local desktop app)"

TIMEOUT_VERSION = 5    # 버전 확인은 짧게. 느리면 그냥 넘어간다.
TIMEOUT_ZIP = 60       # 코드 압축 파일은 넉넉히.

ROOT = Path(__file__).resolve().parent
# 통째로 지키는 폴더 (이름은 대소문자 구분 없이 본다)
PROTECTED = ("data",)
# 절대 덮어쓰지 않는 파일
PROTECTED_FILES = ("data",)
SKIP_DIRS = ("__pycache__",)


# ------------------------------------------------------------------ 출력
def setup_console() -> None:
    """윈도우 검은 창(cmd)에서 한글이 깨지지 않게 출력 인코딩을 맞춘다."""
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[attr-defined]
        except (AttributeError, ValueError):
            pass


def say(text: str = "", out=None) -> None:
    printer = out or print
    try:
        printer(text)
    except UnicodeEncodeError:
        printer(text.encode("utf-8", "replace").decode("utf-8", "replace"))
    try:
        sys.stdout.flush()
    except Exception:  # noqa: BLE001
        pass


def _short_error(exc: BaseException) -> str:
    if isinstance(exc, URLError):
        reason = getattr(exc, "reason", None) or exc
        return str(reason)[:120]
    return str(exc)[:120] or exc.__class__.__name__


# ------------------------------------------------------------------ 버전
def parse_version(text) -> tuple:
    """'4.5.0' -> (4, 5, 0). 'v4.5' -> (4, 5, 0). 숫자가 아니면 그 앞까지만 본다."""
    parts = []
    for piece in str(text or "").strip().lstrip("vV").split("."):
        digits = ""
        for ch in piece:
            if ch.isdigit():
                digits += ch
            else:
                break
        if not digits:
            break
        parts.append(int(digits))
    while len(parts) < 3:
        parts.append(0)
    return tuple(parts[:3])


def read_local_version(root=None) -> str:
    """이 폴더의 version.json 에 적힌 버전. 없거나 깨졌으면 빈 글자."""
    root = Path(root) if root else ROOT
    try:
        raw = (root / "version.json").read_text(encoding="utf-8")
    except OSError:
        return ""
    try:
        data = json.loads(raw)
    except ValueError:
        return ""
    if not isinstance(data, dict):
        return ""
    return str(data.get("version", "")).strip()


def is_newer(remote, local) -> bool:
    """원격 버전이 로컬보다 높은가. 한쪽이라도 비어 있으면 '모른다'로 보고 False."""
    if not str(remote or "").strip() or not str(local or "").strip():
        return False
    return parse_version(remote) > parse_version(local)


# ------------------------------------------------------------------ 내려받기
def _open(url: str, timeout: int):
    request = Request(url, headers={"User-Agent": USER_AGENT, "Cache-Control": "no-cache"})
    return urlopen(request, timeout=timeout)


def fetch_remote_version(url: str = VERSION_URL, timeout: int = TIMEOUT_VERSION) -> str:
    with _open(url, timeout) as response:
        raw = response.read(64 * 1024)
    data = json.loads(raw.decode("utf-8"))
    if not isinstance(data, dict):
        raise ValueError("version.json 형식이 달라요")
    return str(data.get("version", "")).strip()


def download_zip(url: str = ZIP_URL, timeout: int = TIMEOUT_ZIP) -> bytes:
    with _open(url, timeout) as response:
        return response.read()


# ------------------------------------------------------------------ 적용
def _top_folder(names) -> str:
    """GitHub 압축 파일은 'soso-blog-studio-main/' 폴더 하나로 시작한다.
    모든 파일이 같은 폴더 안에 있으면 그 이름을 돌려준다."""
    if not names:
        return ""
    first = names[0].split("/")[0] + "/"
    if all(name.startswith(first) for name in names):
        return first
    return ""


def apply_zip(data: bytes, root=None, protected=PROTECTED) -> list:
    """압축 안의 파일을 root 에 덮어쓴다. 지킬 폴더는 손대지 않고, 파일을 지우지도 않는다.

    돌려주는 값: 새로 쓴 파일 이름 목록 (압축 안 기준 경로)
    """
    root = Path(root) if root else ROOT
    protected = {str(name).lower() for name in protected}
    written = []

    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        names = [name for name in archive.namelist() if not name.endswith("/")]
        prefix = _top_folder(names)
        # version.json 은 맨 마지막에 쓴다.
        #   중간에 실패했을 때 '새 버전'이라고 적히는 일을 막는다.
        ordered = sorted(names, key=lambda name: (name.endswith("version.json"), name))

        for name in ordered:
            relative = name[len(prefix):] if prefix else name
            relative = relative.lstrip("/")
            if not relative:
                continue
            parts = PurePosixPath(relative)
            if parts.is_absolute() or any(piece in ("", ".", "..") for piece in parts.parts):
                continue
            head = parts.parts[0]
            if head.lower() in protected:
                continue
            if any(piece.lower() in SKIP_DIRS for piece in parts.parts):
                continue
            target = root.joinpath(*parts.parts)
            target.parent.mkdir(parents=True, exist_ok=True)
            with archive.open(name) as source, open(target, "wb") as sink:
                shutil.copyfileobj(source, sink)
            # 받은 시각으로 바꿔 둔다. 예전 .pyc 를 새 코드 대신 읽는 일을 막는다.
            try:
                os.utime(target, None)
            except OSError:
                pass
            written.append(relative)
    return written


def clear_pycache(root=None, protected=PROTECTED) -> int:
    """지운 파이썬 캐시(__pycache__) 폴더 수. 지킬 폴더 안은 건드리지 않는다."""
    root = Path(root) if root else ROOT
    protected = {str(name).lower() for name in protected}
    removed = 0
    for path in list(root.rglob("__pycache__")):
        try:
            relative = path.relative_to(root)
        except ValueError:
            continue
        if any(part.lower() in protected for part in relative.parts):
            continue
        if path.is_dir():
            shutil.rmtree(path, ignore_errors=True)
            removed += 1
    return removed


# ------------------------------------------------------------------ 전체 흐름
def update(root=None,
           version_url: str = VERSION_URL,
           zip_url: str = ZIP_URL,
           timeout: int = TIMEOUT_VERSION,
           zip_timeout: int = TIMEOUT_ZIP,
           out=None) -> int:
    """확인 → 내려받기 → 덮어쓰기. 어떤 경우에도 0 을 돌려주고 예외를 밖으로 내보내지 않는다."""
    root = Path(root) if root else ROOT
    local = read_local_version(root)

    say("  버전을 확인합니다... (지금 v%s)" % (local or "알 수 없음"), out)
    try:
        remote = fetch_remote_version(version_url, timeout)
    except Exception as exc:  # noqa: BLE001 - 어떤 오류든 실행을 막지 않는다
        say("  새 버전을 확인하지 못했어요. (%s)" % _short_error(exc), out)
        say("  인터넷이 연결되어 있으면 다음에 다시 확인합니다.", out)
        say("  지금 있는 v%s 그대로 실행합니다." % (local or "버전 미상"), out)
        return 0

    if not remote:
        say("  새 버전 정보를 읽지 못했어요. 지금 버전으로 실행합니다.", out)
        return 0

    if not local:
        say("  이 폴더에는 version.json 이 없어 스스로 업데이트하지 않습니다.", out)
        say("  새로 받은 폴더에서 실행하면 다음부터 자동으로 확인합니다.", out)
        return 0

    if not is_newer(remote, local):
        say("  최신 버전입니다. (v%s)" % local, out)
        return 0

    say("  새 버전 v%s 를 내려받습니다... (지금 v%s)" % (remote, local), out)
    try:
        data = download_zip(zip_url, zip_timeout)
    except Exception as exc:  # noqa: BLE001
        say("  내려받지 못했어요. (%s)" % _short_error(exc), out)
        say("  지금 있는 v%s 로 실행합니다." % local, out)
        return 0

    try:
        written = apply_zip(data, root)
    except Exception as exc:  # noqa: BLE001 - 자물쇠에 걸린 파일이 있어도 실행은 계속
        say("  받은 파일을 풀지 못했어요. (%s)" % _short_error(exc), out)
        say("  지금 있는 v%s 로 실행합니다." % local, out)
        return 0

    cleared = clear_pycache(root)
    say("  파일 %d개를 새로 받았어요.%s" % (len(written), " (파이썬 캐시 %d개 정리)" % cleared if cleared else ""), out)
    say("  업데이트 완료: v%s" % remote, out)
    say("  설정과 저장한 글(data 폴더)은 그대로입니다.", out)
    return 0


def check(root=None, version_url: str = VERSION_URL, timeout: int = TIMEOUT_VERSION, out=None) -> int:
    root = Path(root) if root else ROOT
    local = read_local_version(root)
    say("  지금 버전: v%s" % (local or "알 수 없음"), out)
    try:
        remote = fetch_remote_version(version_url, timeout)
    except Exception as exc:  # noqa: BLE001
        say("  새 버전을 확인하지 못했어요. (%s)" % _short_error(exc), out)
        return 0
    say("  GitHub 최신 버전: v%s" % (remote or "알 수 없음"), out)
    say("  %s" % ("새 버전이 있어요." if is_newer(remote, local) else "이미 최신입니다."), out)
    return 0


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    setup_console()
    try:
        if "--check" in argv:
            return check(out=print)
        return update(out=print)
    except Exception as exc:  # noqa: BLE001 - 실행을 막지 않는 것이 가장 중요하다
        say("  업데이트 확인 중 문제가 있었어요. (%s)" % _short_error(exc))
        say("  지금 있는 버전으로 그대로 실행합니다.")
        return 0


if __name__ == "__main__":
    sys.exit(main())
