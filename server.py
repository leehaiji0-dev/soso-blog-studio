#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""소소 블로그 스튜디오 - 로컬 서버.

파이썬 3.8 이상만 있으면 바로 실행된다. pip install 필요 없음.
  python server.py            (포트 8765, 브라우저 자동 열기)
  python server.py --port 9000 --no-browser
"""
from __future__ import annotations

import argparse
import json
import mimetypes
import os
import socket
import sys
import threading
import time
import traceback
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlparse

BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"
# v4.7.0: 카드 글자체(무료 한글 글꼴). 화면이 /fonts/... 로 직접 불러 쓴다.
FONTS_DIR = BASE_DIR / "fonts"
sys.path.insert(0, str(BASE_DIR))

from modules import api, free_images, storage  # noqa: E402
from modules.version import VERSION  # noqa: E402  (version.json 한 곳에서 읽는다)

APP_NAME = "소소 블로그 스튜디오"
DEFAULT_PORT = 8765
PORT_TRIES = 10
# 사진 10장을 함께 보내므로 넉넉히 둔다. (README: 긴 변 1280픽셀 JPEG 로 줄여서 보냄)
MAX_BODY = 24_000_000

MIME_OVERRIDES = {
    ".html": "text/html; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".js": "application/javascript; charset=utf-8",
    ".json": "application/json; charset=utf-8",
    ".svg": "image/svg+xml",
    ".png": "image/png",
    ".woff2": "font/woff2",
    ".woff": "font/woff",
    ".ico": "image/x-icon",
    ".txt": "text/plain; charset=utf-8",
}


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server_version = "SosoBlogStudio/" + VERSION

    # ---------------------------------------------------------- 라우팅
    def do_GET(self):
        self._dispatch("GET")

    def do_HEAD(self):
        self._dispatch("HEAD")

    def do_POST(self):
        self._dispatch("POST")

    def do_PUT(self):
        self._dispatch("PUT")

    def do_DELETE(self):
        self._dispatch("DELETE")

    def do_OPTIONS(self):
        self.send_response(204)
        self.send_header("Allow", "GET, POST, PUT, DELETE, OPTIONS")
        self.send_header("Content-Length", "0")
        self.end_headers()

    def _dispatch(self, method: str):
        parsed = urlparse(self.path)
        path = unquote(parsed.path or "/")
        query = {}
        if parsed.query:
            from urllib.parse import parse_qs
            query = parse_qs(parsed.query)

        if path.startswith("/api/") or path == "/api":
            self._handle_api(method, path, query)
            return
        if method in ("GET", "HEAD"):
            self._serve_static(path, head_only=(method == "HEAD"))
            return
        self._send_json(405, {"ok": False, "error": "지원하지 않는 방식이에요."})

    def _handle_api(self, method: str, path: str, query: dict):
        # 사진 내려받기만 JSON 이 아니라 파일 그대로 돌려준다. (CORS 없이 바로 저장)
        if path == "/api/free-images/download" and method in ("GET", "HEAD"):
            self._serve_free_image(query, head_only=(method == "HEAD"))
            return
        length = 0
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            length = 0
        if length > MAX_BODY:
            self._send_json(413, {"ok": False, "error": "보내는 내용이 너무 커요."})
            return
        raw = self.rfile.read(length) if length else b""
        try:
            status, payload = api.handle(method, path, query, raw)
        except Exception:  # noqa: BLE001
            traceback.print_exc()
            status, payload = 500, {"ok": False, "error": "서버 내부 오류가 났어요."}
        self._send_json(status, payload)

    # ---------------------------------------------------------- 응답
    def _send_json(self, status: int, payload: dict):
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        try:
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def _send_bytes(self, status: int, body: bytes, content_type: str, head_only: bool = False):
        try:
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            if not head_only:
                self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def _serve_free_image(self, query: dict, head_only: bool = False):
        """무료 사진을 내 컴퓨터로 내려받게 해 준다. 허용한 사진 사이트만 거친다."""
        url = (query.get("url") or [""])[0]
        want = (query.get("name") or [""])[0]
        try:
            body, content_type = free_images.fetch_image(url)
        except free_images.ImageError as exc:
            self._send_json(400, {"ok": False, "error": exc.message})
            return
        except Exception:  # noqa: BLE001 - 다운로드가 서버를 죽이지 않게
            traceback.print_exc()
            self._send_json(502, {"ok": False, "error": "사진을 내려받지 못했어요."})
            return
        filename = free_images.safe_filename(want, content_type)
        try:
            self.send_response(200)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Content-Disposition", 'attachment; filename="%s"' % filename)
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            if not head_only:
                self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def _serve_static(self, path: str, head_only: bool = False):
        if path in ("/", ""):
            path = "/index.html"
        if path == "/favicon.ico":
            self._send_bytes(204, b"", "image/x-icon", head_only)
            return
        # 글자체 파일은 static 바깥 fonts/ 폴더에서 내보낸다.
        root = FONTS_DIR if path.startswith("/fonts/") else STATIC_DIR
        relative = path[len("/fonts/"):] if root is FONTS_DIR else path.lstrip("/")
        target = (root / relative).resolve()
        try:
            target.relative_to(root.resolve())
        except ValueError:
            self._send_json(403, {"ok": False, "error": "접근할 수 없는 경로예요."})
            return
        if not target.is_file():
            if root is FONTS_DIR:
                self._send_bytes(404, "글꼴 파일을 찾을 수 없어요.".encode("utf-8"),
                                 "text/plain; charset=utf-8", head_only)
                return
            if not Path(path).suffix:
                target = STATIC_DIR / "index.html"
            if not target.is_file():
                self._send_bytes(404, "파일을 찾을 수 없어요.".encode("utf-8"),
                                 "text/plain; charset=utf-8", head_only)
                return
        try:
            body = target.read_bytes()
        except OSError:
            self._send_bytes(500, b"read error", "text/plain; charset=utf-8", head_only)
            return
        suffix = target.suffix.lower()
        content_type = MIME_OVERRIDES.get(suffix) or mimetypes.guess_type(str(target))[0] or \
            "application/octet-stream"
        self._send_bytes(200, body, content_type, head_only)

    # ---------------------------------------------------------- 로그
    def log_message(self, fmt, *args):
        try:
            sys.stdout.write("  %s %s\n" % (time.strftime("%H:%M:%S"), fmt % args))
            sys.stdout.flush()
        except Exception:  # noqa: BLE001
            pass

    def log_error(self, fmt, *args):
        self.log_message(fmt, *args)


class Server(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True


def find_port(start: int, tries: int = PORT_TRIES) -> int:
    for offset in range(tries):
        port = start + offset
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
            probe.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            try:
                probe.bind(("127.0.0.1", port))
                return port
            except OSError:
                continue
    raise SystemExit("빈 포트를 찾지 못했어요. 다른 프로그램을 닫고 다시 실행해 주세요.")


def main() -> int:
    parser = argparse.ArgumentParser(description=APP_NAME)
    parser.add_argument("--port", type=int, default=DEFAULT_PORT)
    parser.add_argument("--no-browser", action="store_true")
    parser.add_argument("--host", default="127.0.0.1")
    args = parser.parse_args()

    if sys.version_info < (3, 8):
        print("파이썬 3.8 이상이 필요해요. python.org 에서 새로 설치해 주세요.")
        return 1

    storage.ensure_dirs()
    port = find_port(args.port) if args.host in ("127.0.0.1", "localhost") else args.port
    url = "http://%s:%d" % (args.host, port)

    try:
        httpd = Server((args.host, port), Handler)
    except OSError as exc:
        print("서버를 열지 못했어요: %s" % exc)
        return 1

    print("")
    print("  " + "=" * 52)
    print("   %s  v%s" % (APP_NAME, VERSION))
    print("   주소: %s" % url)
    print("   저장 폴더: %s" % storage.DATA_DIR)
    print("   끄려면 이 창에서 Ctrl+C 를 누르거나 창을 닫아 주세요.")
    print("  " + "=" * 52)
    print("")

    if not args.no_browser:
        threading.Timer(1.0, lambda: webbrowser.open(url)).start()

    try:
        httpd.serve_forever(poll_interval=0.3)
    except KeyboardInterrupt:
        print("\n서버를 끕니다. 수고하셨어요.")
    finally:
        httpd.server_close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
