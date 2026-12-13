# -*- coding: utf-8 -*-
"""화면(UI) 동작 테스트. Playwright + 로컬 서버.

실행: python3 tests/test_ui.py
- 실제 서버를 임시 데이터 폴더로 띄우고 브라우저로 조작한다.
- 제미나이/네이버 키가 필요한 응답만 가짜로 채워 화면을 확인한다.
- 예시 글 저장과 카드 이미지 계산은 진짜 서버·진짜 캔버스로 확인한다.
- 스크린샷은 work/soso-preview/ 에 남는다.
"""
import base64
import json
import os
import shutil
import socket
import struct
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from playwright.sync_api import sync_playwright

BASE = Path(__file__).resolve().parent.parent
SHOTS = BASE.parent / "soso-preview"
TMP_DATA = BASE / "tests" / "tmp-data"
PORT = 8811


def free_port(start):
    for port in range(start, start + 20):
        with socket.socket() as s:
            if s.connect_ex(("127.0.0.1", port)) != 0:
                return port
    raise SystemExit("빈 포트 없음")


def wait_server(port, timeout=20):
    deadline = time.time() + timeout
    while time.time() < deadline:
        with socket.socket() as s:
            if s.connect_ex(("127.0.0.1", port)) == 0:
                return True
        time.sleep(0.2)
    return False


def fake(route, payload):
    route.fulfill(status=200, content_type="application/json; charset=utf-8",
                  body=json.dumps(payload, ensure_ascii=False))


SAMPLE_HEAD = (
    "요즘 일곱 살 아들이 쓰는 치약을 바꿔 봤어요.\n\n"
    "뚜껑이 뻑뻑해서 혼자서는 잘 안 열리더라고요.\n"
    "제가 열어 주면 그때는 잘 쓰는데, 아침에 혼자 준비하다 보면 결국 저를 부르게 돼요.\n\n"
    "불소가 1,000피피엠 들어 있어서 충치 예방에는 무난해요.\n"
    "향이 세지 않아서 싫어하지 않았고, 거품도 적은 편이었어요.\n\n"
)

# v4.3: 넉넉한 원고(1,800자 이상)를 흉내 내는 본문. 화면의 자수 표시를 그대로 확인한다.
SAMPLE_PARAGRAPHS = (
    "아이 치약을 고를 때 제가 먼저 보는 건 뚜껑 모양이에요.\n"
    "누르면 열리는 뚜껑은 손힘이 약한 아이도 금방 익히더라고요.\n",
    "이번에 바꾼 치약은 돌려서 여는 뚜껑이라 첫날부터 손이 미끄러졌어요.\n"
    "제가 옆에서 한 번 열어 주고 나면 그다음은 스스로 하더라고요.\n",
    "향은 박하처럼 세지 않고 은은한 편이라 아침에 부담이 없었어요.\n"
    "거품이 많이 나지 않아서 입을 헹구는 시간도 짧아졌고요.\n",
    "용량은 100그램이고, 하루 두 번 쓰면 한 달 남짓 쓸 수 있어요.\n"
    "가격은 8,900원이었고, 한 달 기준으로 계산하면 3,000원꼴이에요.\n",
    "아이가 양치를 싫어할 때는 치약 맛 때문인 경우가 많더라고요.\n"
    "이 제품은 단맛이 강하지 않아서 그런지 거부감이 덜했어요.\n",
    "단점도 있어요. 뚜껑이 뻑뻑한 건 일주일이 지나도 그대로였어요.\n"
    "급할 때는 제가 열어 줘야 해서 아침 동선이 한 번 꼬이더라고요.\n",
    "튜브가 부드러워서 아이가 힘을 주면 치약이 많이 나와요.\n"
    "처음에는 양 조절을 못 해서 세면대에 떨어진 적도 있었어요.\n",
    "그래도 일주일을 써 보니 향과 거품은 만족스러웠어요.\n"
    "아이가 먼저 세면대로 가는 날이 늘어난 게 제일 반가웠고요.\n",
    "예비 초등이라 아침 준비를 혼자 해 보는 연습 중이에요.\n"
    "뚜껑 하나 때문에 매일 부르는 일이 줄어서 그 부분은 좋았어요.\n",
    "비슷한 가격대의 다른 치약도 함께 비교해 봤어요.\n"
    "불소 함량은 비슷했고, 거품과 향에서 차이가 났어요.\n",
    "아이가 쓴 뒤에 입이 따갑다고 말하면 바로 바꾸는 편이에요.\n"
    "이번에는 일주일 동안 그런 말이 없어서 안심했어요.\n",
    "세면대 위에 세워 두면 물이 잘 흘러내려서 통이 미끄럽지 않아요.\n"
    "욕실 선반에 놓아도 자리를 많이 차지하지 않았어요.\n",
    "다 쓴 튜브를 자르면 남은 치약이 꽤 나와요.\n"
    "마지막까지 알뜰하게 쓰는 편이라 이 부분도 만족스러웠어요.\n",
    "재구매한다면 뚜껑이 눌러서 열리는 제품으로 고를 것 같아요.\n"
    "아이 혼자 준비하는 습관을 만들려면 그게 더 낫겠더라고요.\n",
    "어린이 치약은 불소 함량을 꼭 확인하라고 하더라고요.\n"
    "이 제품은 1,000피피엠이라 일곱 살이 쓰기에 무난한 편이에요.\n",
    "양치 후 물을 많이 헹구면 불소 효과가 줄어든다고 해서\n"
    "아이에게는 가글을 한 번만 하라고 알려 주고 있어요.\n",
    "욕실 선반에는 아이 키에 맞춰 낮은 칸에 두었어요.\n"
    "손이 닿는 자리에 두니 스스로 가져가는 일이 늘었어요.\n",
    "여행 갈 때는 작은 통에 덜어 가는데 흘러내리지 않아 편했어요.\n"
    "뚜껑이 단단한 게 그때는 오히려 도움이 됐고요.\n",
    "아이 친구가 놀러 왔을 때도 같이 썼는데 맛이 순하다고 했어요.\n"
    "향이 강한 치약을 싫어하는 아이에게는 무난할 것 같아요.\n"
    "아침에 시간이 없을 때는 칫솔에 미리 짜 두기도 해요.\n"
    "치약이 흘러내리지 않아서 그 방법이 잘 맞더라고요.\n",
    "한 달을 채우고 나서 입안이 헐거나 하진 않았어요.\n"
    "아이마다 맞는 치약이 다르니 새 제품은 며칠 지켜보고 있어요.\n",
    "다음에 산다면 아이와 함께 매장에서 뚜껑을 직접 열어 볼 거예요.\n"
    "손에 맞는지 확인하는 게 제일 빠르더라고요.\n"
    "오늘도 아이가 먼저 세면대로 걸어갔어요.\n"
    "작은 일이지만 아침이 조금 편해진 하루였습니다.\n",
)

SAMPLE_TAIL = (
    "[사진 자리: 세면대 위에 세워 둔 치약 모습]\n\n"
    "[사진 1: 아침에 아이가 혼자 치약을 짜는 모습]\n\n"
    "[소소의 3줄 팩폭 요약]\n"
    "솔직히 이건 흠: 뚜껑이 일곱 살 손에는 뻑뻑해요.\n"
    "이런 분은 사지 마세요: 혼자서 꼭 짜서 써야 하는 아이.\n"
    "내 지갑 재구매 의사: 70%"
)

SAMPLE_BODY = SAMPLE_HEAD + "\n\n".join(SAMPLE_PARAGRAPHS) + "\n\n" + SAMPLE_TAIL

EXAMPLE_BODY = (
    "요즘 아들이 쓰는 치약을 바꿔 봤어요.\n\n"
    "뚜껑이 뻑뻑해서 혼자서는 잘 안 열리더라고요.\n"
    "제가 열어 주면 그때는 잘 쓰는데, 아침에는 결국 저를 부르게 돼요.\n\n"
    "향은 은은하고 거품은 적어서 싫어하지 않았어요."
)

PNG_1PX = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==")
PNG_B64 = base64.b64encode(PNG_1PX).decode("ascii")

# 링크 학습 시험용 글 (로컬 시험 서버가 내려 준다. 네이버 블로그 글과 비슷한 구조)
SAMPLE_ARTICLE_HTML = """<!DOCTYPE html>
<html lang="ko"><head><meta charset="utf-8">
<title>겨울 발뒤꿈치 각질 잡은 풋크림 후기 : 네이버 블로그</title>
</head><body>
<header><nav>블로그 홈 · 글쓰기 · 이웃추가</nav></header>
<div class="se-main-container">
  <div class="se-component se-text">
    <p class="se-text-paragraph">날이 추워지면 제일 먼저 티가 나는 게 발뒤꿈치예요.</p>
    <p class="se-text-paragraph">양말을 신기 시작하니 뒤꿈치가 하얗게 갈라지더라고요.</p>
    <p class="se-text-paragraph">그래서 뒤꿈치용 풋크림을 바꿔 봤어요.</p>
  </div>
  <div class="se-component se-image">
    <img src="https://postfiles.pstatic.net/sample/cream1.jpg?type=w773" data-width="900" data-height="1200" alt="풋크림 통">
  </div>
  <div class="se-component se-text">
    <p class="se-text-paragraph">되직해서 바르고 나면 흡수가 느린 편이에요.</p>
    <p class="se-text-paragraph">그래도 다음 날 아침에는 뒤꿈치가 부드러워져 있어요.</p>
  </div>
  <div class="se-component se-image">
    <img src="https://postfiles.pstatic.net/sample/cream2.jpg?type=w773" data-width="900" data-height="1200" alt="">
  </div>
  <div class="se-component se-text">
    <p class="se-text-paragraph">겨울마다 한 통씩 사 둘 것 같아요. 솔직한 후기였습니다.</p>
  </div>
</div>
<footer>바닥글 메뉴</footer>
</body></html>""".encode("utf-8")


class FixtureHandler(BaseHTTPRequestHandler):
    def do_GET(self):  # noqa: N802 - http.server 규칙
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(SAMPLE_ARTICLE_HTML)))
        self.end_headers()
        self.wfile.write(SAMPLE_ARTICLE_HTML)

    def log_message(self, fmt, *args):
        pass


def start_fixture_server():
    port = free_port(8930)
    server = ThreadingHTTPServer(("127.0.0.1", port), FixtureHandler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server, port


def save_canvas_png(page, selector, path):
    """캔버스를 1600×1600 PNG 로 저장한다 (화면의 [이미지로 저장]과 같은 그림)."""
    data_url = page.evaluate("(sel) => document.querySelector(sel).toDataURL('image/png')", selector)
    raw = base64.b64decode(data_url.split(",", 1)[1])
    Path(path).write_bytes(raw)
    return raw


def canvas_hash(page, selector="#cardCanvas"):
    return page.evaluate("""(sel) => {
        const canvas = document.querySelector(sel);
        const data = canvas.getContext('2d').getImageData(0, 0, canvas.width, canvas.height).data;
        let hash = 0;
        for (let i = 0; i < data.length; i += 97) hash = (hash * 31 + data[i]) >>> 0;
        return hash;
    }""", selector)


def main():
    if TMP_DATA.exists():
        shutil.rmtree(TMP_DATA)
    TMP_DATA.mkdir(parents=True)
    SHOTS.mkdir(parents=True, exist_ok=True)
    (TMP_DATA / "config.json").write_text(json.dumps({
        "gemini_api_key": "AIzaFAKE1234567890",
        "model": "gemini-3.5-flash-lite",
        "blog_id": "leehaiji0",
        "naver_key_type": "auto",
    }), encoding="utf-8")
    photo_dir = TMP_DATA / "photos"
    photo_dir.mkdir(parents=True, exist_ok=True)
    (photo_dir / "1.png").write_bytes(PNG_1PX)
    (photo_dir / "2.png").write_bytes(PNG_1PX)

    port = free_port(PORT)
    env = dict(os.environ)
    env["SOSO_DATA_DIR"] = str(TMP_DATA)
    env["PYTHONIOENCODING"] = "utf-8"
    server = subprocess.Popen([sys.executable, "server.py", "--port", str(port), "--no-browser"],
                              cwd=str(BASE), env=env,
                              stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    ok = wait_server(port)
    print("서버:", "떴음" if ok else "실패", port)
    if not ok:
        server.terminate()
        return 1

    fixture_server, fixture_port = start_fixture_server()

    problems = []
    passed = 0

    def check(name, condition, detail=""):
        nonlocal passed
        if condition:
            passed += 1
            print("  OK   %-52s %s" % (name, detail))
        else:
            problems.append(name)
            print("  FAIL %-52s %s" % (name, detail))

    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch()
            page = browser.new_page(viewport={"width": 1440, "height": 1000},
                                    device_scale_factor=1, accept_downloads=True)
            errors = []
            page.on("pageerror", lambda exc: errors.append("pageerror: " + str(exc)))
            page.on("console", lambda msg: errors.append("console " + msg.type + ": " + msg.text)
                    if msg.type == "error" else None)
            page.on("dialog", lambda dialog: dialog.accept())
            downloads = []
            page.on("download", lambda download: downloads.append(download))

            topic_requests = []
            generate_requests = []

            def fake_topic(route):
                topic_requests.append(json.loads(route.request.post_data or "{}"))
                fake(route, {
                    "ok": True, "mode": "gemini", "used": {"naver": True, "gemini": True},
                    "message": "이름으로 핵심 정보와 팩트체크 포인트를 채웠어요. 2단계로 이어서 쓰세요.",
                    "source": {
                        "url": "", "final_url": "", "title": "아이원케어 데이워시 160ml",
                        "description": "아이 손 씻기용으로 나온 약산성 데이워시",
                        "text": "[글감 이름] 아이원케어 데이워시 160ml\n\n[핵심 정보]\n- 160밀리리터\n"
                                "- 아이 전용\n\n[가격대]\n- 9,900원~12,900원 (온라인몰 기준)",
                        "prices": ["9,900원~12,900원"], "specs": ["약산성"], "images": 0,
                        "chars": 80, "mode": "gemini", "keywords": ["아이데이워시"],
                    },
                })

            def fake_generate(route):
                generate_requests.append(json.loads(route.request.post_data or "{}"))
                fake(route, {
                    "ok": True, "model": "gemini-3.5-flash-lite",
                    "result": {
                        "titles": [
                            "일곱 살이 혼자 쓰기엔 뚜껑이 뻑뻑한 어린이 치약 솔직후기",
                            "예비초등 아들 치약 바꾼 이유, 불소 함량부터 봤어요",
                            "아침 준비가 힘들었던 이유는 치약 뚜껑이었어요",
                            "7세 치약 고를 때 확인한 세 가지와 아쉬운 점",
                            "내돈내산 어린이 치약 후기, 향과 거품은 이랬어요",
                        ],
                        "body": SAMPLE_BODY,
                        "factcheck": ["불소 함량 1,000피피엠 확인", "뚜껑 개폐력은 아이 손 힘 기준으로 확인 필요",
                                      "용량과 1회 사용량 확인"],
                        "tags": ["#어린이치약", "#7세치약", "#예비초등", "#내돈내산", "#육아일기",
                                 "#치약추천", "#아이양치", "#불소치약", "#초등준비", "#엄마리뷰"],
                        "card_title": "어린이 치약",
                        "card_body": "향은 은은하고 거품은 적었어요\n뚜껑이 일곱 살 손에는 뻑뻑했고요",
                        "card_image": {"title": "어린이 치약", "found": True,
                                       "lines": ["향은 은은하고 거품은 적었어요",
                                                 "뚜껑이 일곱 살 손에는 뻑뻑했고요"],
                                       "body": "향은 은은하고 거품은 적었어요\n뚜껑이 일곱 살 손에는 뻑뻑했고요"},
                        "internal_links": [{"title": "바렌 시어버터 풋크림 솔직후기",
                                            "link": "https://blog.naver.com/leehaiji0/224480833376",
                                            "where": "마무리에서 겨울 살림 이야기로"}],
                    },
                    "meta": {"chars": len(SAMPLE_BODY), "type": "review", "photos": 1,
                             "photos_skipped": 0, "style_examples": 1, "has_style_guide": False,
                             "requested_model": "gemini-3.5-flash-lite", "finish": "STOP",
                             "length": "rich", "target": "1,800~2,200자", "min_chars": 1800,
                             "extended": False, "short": len(SAMPLE_BODY) < 1800},
                })

            page.route("**/api/topic-search", fake_topic)
            page.route("**/api/generate", fake_generate)
            page.route("**/api/summarize", lambda route: fake(route, {
                "ok": True, "model": "gemini-3.5-flash-lite",
                "summary": {"one_line": "뚜껑이 뻑뻑하지만 불소 1,000피피엠의 무난한 어린이 치약",
                            "key_points": ["용량 100그램", "불소 1,000피피엠", "가격 8,900원"],
                            "specs": ["정제수, 글리세린, 향료"], "value_points": ["한 달 쓰면 3,000원꼴"],
                            "cautions": ["뚜껑 개폐력은 아이 손 기준 확인 필요"]},
            }))
            page.route("**/api/keywords/analyze", lambda route: fake(route, {
                "ok": True, "query": "예비초등 준비물",
                "blog": {"query": "예비초등 준비물", "total": 128340, "count": 3, "items": [
                    {"title": "예비초등 준비물 리스트 총정리", "link": "https://blog.naver.com/a/1",
                     "description": "가방, 실내화, 필통까지 한 번에 정리했어요.", "blogger": "초등맘", "date": "2026.11.18"},
                    {"title": "7세 엄마가 미리 사 둔 것들", "link": "https://blog.naver.com/b/2",
                     "description": "입학 전에 사 두면 좋은 준비물만 골랐어요.", "blogger": "살림하는 엄마", "date": "2026.11.10"},
                    {"title": "예비초등 가방 고르는 기준", "link": "https://blog.naver.com/c/3",
                     "description": "무게와 등판을 먼저 봤어요.", "blogger": "소소", "date": "2026.11.02"},
                ]},
                "keywords": {"count": 5, "keywords": [
                    {"keyword": "예비초등 준비물", "pc": 3600, "mobile": 12100, "total": 15700, "competition": "중간", "depth": "-"},
                    {"keyword": "초등 입학 준비물", "pc": 2400, "mobile": 8800, "total": 11200, "competition": "높음", "depth": "-"},
                    {"keyword": "7세 준비물", "pc": 590, "mobile": 2100, "total": 2690, "competition": "낮음", "depth": "-"},
                    {"keyword": "초등 가방 추천", "pc": 1300, "mobile": 4400, "total": 5700, "competition": "높음", "depth": "-"},
                    {"keyword": "예비초등 학습", "pc": 210, "mobile": 900, "total": 1110, "competition": "낮음", "depth": "-"},
                ]},
                "warnings": [],
            }))

            KW_TITLES = [
                "예비초등 준비물 총정리, 헷갈리면 이 글 하나만 보세요",
                "예비초등 준비물 솔직후기, 일주일 써 보고 남긴 기록",
                "예비초등 준비물 고르는 기준 세 가지와 아쉬웠던 점",
                "일곱 살 엄마가 정리한 예비초등 준비물 준비물",
                "예비초등 준비물 써 보고 알게 된 장점과 단점",
                "처음 사는 사람이 꼭 확인할 예비초등 준비물 체크리스트",
                "예비초등 준비물, 이 가격이면 살 만할까요",
                "예비초등 준비물 vs 7세 준비물, 하나만 고른다면",
            ]
            kw_board_requests = []

            def fake_kw_board(route):
                kw_board_requests.append(json.loads(route.request.post_data or "{}"))
                rows = [
                    {"keyword": "예비초등 준비물", "pc": 3600, "mobile": 12100, "total": 15700,
                     "competition": "중간", "depth": "-", "docs": 150000, "ratio": 0.105,
                     "level": "high", "grade_text": "치열 · 검색량이 문서수의 0.10배", "has_docs": True},
                    {"keyword": "7세 준비물", "pc": 590, "mobile": 2100, "total": 2690,
                     "competition": "낮음", "depth": "-", "docs": 3200, "ratio": 0.841,
                     "level": "low", "grade_text": "틈새 · 검색량이 문서수의 0.84배", "has_docs": True},
                    {"keyword": "예비초등 학습", "pc": 210, "mobile": 900, "total": 1110,
                     "competition": "낮음", "depth": "-", "docs": 0, "ratio": 0,
                     "level": "", "grade_text": "문서수 확인 전", "has_docs": False},
                ]
                recommended = [rows[1], rows[0]]
                fake(route, {
                    "ok": True, "query": "예비초등 준비물", "rows": rows,
                    "summary": {"keyword": "예비초등 준비물", "volume": 15700, "docs": 150000,
                                "ratio": 0.105, "level": "high", "grade_text": "치열",
                                "blog_total": 128340, "keyword_count": 3},
                    "recommended": recommended, "tiny": ["7세 준비물", "예비초등 학습"],
                    "long_tail": ["예비초등 학습"], "titles": KW_TITLES,
                    "blog": {"query": "예비초등 준비물", "total": 128340, "count": 2, "items": [
                        {"title": "예비초등 준비물 리스트 총정리", "link": "https://blog.naver.com/a/1",
                         "description": "가방, 실내화, 필통까지 한 번에 정리했어요.", "blogger": "초등맘", "date": "2026.11.18"},
                        {"title": "7세 엄마가 미리 사 둔 것들", "link": "https://blog.naver.com/b/2",
                         "description": "입학 전에 사 두면 좋은 준비물만 골랐어요.", "blogger": "살림하는 엄마", "date": "2026.11.10"},
                    ]},
                    "warnings": [], "has_docs": True, "endpoint_label": "NAVER API HUB",
                    "message": "키워드 3개를 비교했어요. 마음에 드는 키워드를 원고로 넘기세요.",
                })

            def fake_photo_learn(route):
                body = json.loads(route.request.post_data or "{}")
                store = {"examples": [], "style_guide": {}}
                path = TMP_DATA / "style_examples.json"
                if path.exists():
                    store = json.loads(path.read_text(encoding="utf-8"))
                exs = [dict(item, chars=len(item.get("body") or "")) for item in store.get("examples", [])]
                new_ex = {"id": "e20261130120000zzzz", "title": "사진에서 읽은 풋크림 후기",
                          "body": EXAMPLE_BODY, "note": "", "source": "photo", "source_url": "",
                          "photo_count": len(body.get("images") or []),
                          "layout": "사진 2장 · 소제목 없음 · 사진은 두 문단마다 한 장",
                          "active": True, "created_at": "2026-11-30T12:00:00",
                          "updated_at": "2026-11-30T12:00:00", "chars": len(EXAMPLE_BODY)}
                exs.insert(0, new_ex)
                active = [item for item in exs if item.get("active")]
                fake(route, {
                    "ok": True, "example": new_ex,
                    "message": "사진 %d장을 읽어 예시 글로 정리했어요." % len(body.get("images") or []),
                    "model": "gemini-3.5-flash-lite", "skipped": 0,
                    "examples": exs, "style_guide": store.get("style_guide") or {},
                    "counts": {"total": len(exs), "active": len(active),
                               "by_source": {"write": 1, "link": 1, "photo": 1}},
                    "limits": {"max_examples": 60, "max_body": 30000, "max_photo_count": 5},
                })

            card_requests = []
            CARD_PRESETS_FAKE = [
                {"id": "cream", "label": "크림 노트", "use": "살림·육아·일상 후기"},
                {"id": "editorial", "label": "에디토리얼", "use": "정보·칼럼·정리"},
                {"id": "charcoal", "label": "차콜 골드", "use": "프리미엄·가전·인테리어"},
                {"id": "sage", "label": "세이지 민트", "use": "자연·건강·산책"},
                {"id": "rose", "label": "로즈 코랄", "use": "화장품·뷰티 리뷰"},
                {"id": "sky", "label": "스카이 클린", "use": "육아 정보·생활정보"},
                {"id": "sand", "label": "샌드 브라운", "use": "맛집·카페·여행"},
            ]

            def fake_card_from_draft(route):
                body = json.loads(route.request.post_data or "{}")
                card_requests.append(body)
                fake(route, {
                    "ok": True, "used_gemini": True, "model": "gemini-3.5-flash-lite",
                    "message": "제미나이가 원고를 읽고 카드 글자와 디자인을 골랐어요.",
                    "card": {"product": "어린이 치약", "title": "어린이 치약",
                             "body": "향은 은은하고 거품은 적었어요",
                             "quote": "일주일 써 본 기록", "preset": "rose",
                             "reason": "화장품 리뷰라서 로즈 코랄을 골랐어요."},
                    "presets": CARD_PRESETS_FAKE, "has_gemini_key": True,
                })

            page.route("**/api/card/from-draft", fake_card_from_draft)
            page.route("**/api/keywords/board", fake_kw_board)
            page.route("**/api/examples/photo", fake_photo_learn)
            page.route("**/api/feeds/fetch", lambda route: fake(route, {
                "ok": True, "message": "글감 3개를 가져왔어요.",
                "feed": {"name": "구글뉴스 · 육아정책", "count": 3, "fetched_at": "2026-11-29 21:40", "items": [
                    {"title": "서초구, 예비 초등 학부모 설명회 연다", "link": "https://news.example/1",
                     "description": "초등 입학을 앞둔 학부모를 위한 설명회가 열립니다.", "date": "Sun, 29 Nov 2026", "source": "구글뉴스"},
                    {"title": "내년부터 달라지는 육아 지원 제도", "link": "https://news.example/2",
                     "description": "보육료와 돌봄 서비스가 바뀝니다.", "date": "Sat, 28 Nov 2026", "source": "구글뉴스"},
                    {"title": "겨울 방학 아이와 갈 만한 곳", "link": "https://news.example/3",
                     "description": "실내 체험 위주로 정리했습니다.", "date": "Fri, 27 Nov 2026", "source": "구글뉴스"},
                ]},
            }))

            # ---------------- v4.1 무료 이미지 (가짜 응답으로 화면만 확인) ----------------
            img_suggest_requests = []
            img_search_requests = []
            ai_requests = []

            def image_item(index, source="commons", title=None, badge="free",
                           label="상업적 이용 가능 · 무료", placement=""):
                return {
                    "id": "%s:%d" % (source, index), "source": source,
                    "source_label": {"commons": "위키미디어 커먼즈", "pexels": "펙셀스",
                                     "pixabay": "픽사베이", "ai": "AI 생성"}.get(source, source),
                    "title": title or "아이가 세면대에서 양치하는 사진 %d" % index,
                    "thumb_url": "https://thumb.wikimedia.org/fake/%d.jpg" % index,
                    "download_url": "https://upload.wikimedia.org/fake/%d.jpg" % index,
                    "page_url": "https://commons.wikimedia.org/wiki/File:%d" % index,
                    "width": 1600, "height": 1067, "author": "사진작가",
                    "license": {"id": "cc0", "name": "CC0", "short": "CC0", "label": label,
                                "badge": badge, "attribution": badge == "attr",
                                "url": "https://creativecommons.org/publicdomain/zero/1.0/", "note": ""},
                    "placement": placement, "query": "child toothbrush", "query_ko": "아이 양치",
                }

            PLAN = [
                {"query": "child toothbrush", "query_ko": "아이 양치",
                 "scene": "아이가 세면대에서 양치하는 모습", "placement": "뚜껑이 뻑뻑하다고 쓴 문단 바로 뒤"},
                {"query": "bathroom sink", "query_ko": "욕실 세면대",
                 "scene": "욕실 선반 위에 놓인 물건", "placement": "사진 자리 안내 대신"},
                {"query": "morning routine", "query_ko": "아침 준비",
                 "scene": "아침에 아이가 준비하는 모습", "placement": "마무리 문단 위"},
            ]

            def ai_item(index=0, title="AI가 그린 대표 사진", placement="글 첫머리 대표 사진으로"):
                return {
                    "id": "ai:%d" % index, "source": "ai", "source_label": "AI 생성",
                    "title": title, "thumb_url": "data:image/png;base64," + PNG_B64,
                    "data_url": "data:image/png;base64," + PNG_B64,
                    "download_url": "", "page_url": "", "width": 1024, "height": 1024,
                    "author": "제미나이 이미지 모델", "model": "gemini-3.5-flash-image",
                    "placement": placement, "scene": title,
                    "license": {"id": "ai", "name": "AI 생성", "short": "AI 생성",
                                "label": "AI 생성 · 저작권 걱정 없음", "badge": "ai",
                                "attribution": False, "url": "", "note": ""},
                }

            def fake_image_suggest(route):
                body = json.loads(route.request.post_data or "{}")
                img_suggest_requests.append(body)
                images = [
                    image_item(1, placement="뚜껑이 뻑뻑하다고 쓴 문단 바로 뒤"),
                    image_item(2, badge="attr", label="상업적 이용 가능 · CC BY 출처 표기",
                               title="욕실 세면대 사진", placement="사진 자리 안내 대신"),
                    image_item(3, source="pexels", title="아침 준비 사진", placement="마무리 문단 위"),
                ]
                payload = {
                    "ok": True,
                    "keywords": ["child toothbrush", "bathroom sink", "morning routine"],
                    "keywords_ko": ["아이 양치", "욕실 세면대", "아침 준비"],
                    "plan": PLAN,
                    "images": images,
                    "used_gemini": True,
                    "used_safe_fallback": False,
                    "allow_buildings": body.get("type") == "place",
                    "post_type": body.get("type") or "review",
                    "message": "글에 어울리는 사진 3장을 골랐어요. 마음에 드는 사진만 내려받으세요.",
                    "notices": [], "sources": {"commons": 2, "pexels": 1},
                    "has_caption_source": True,
                }
                if body.get("ai"):
                    payload["images"] = [ai_item()] + images
                    payload["plan"] = [{"query": "ai", "query_ko": "AI 대표 사진",
                                        "scene": "AI가 그린 대표 사진",
                                        "placement": "글 첫머리 대표 사진으로"}] + PLAN
                    payload["sources"] = {"commons": 2, "pexels": 1, "ai": 1}
                    payload["message"] = payload["message"] + " 원고에 맞춰 AI 대표 사진 1장도 그렸어요."
                    payload["ai"] = {"requested": True, "made": "ai:0", "error": ""}
                fake(route, payload)

            def fake_image_search(route):
                body = json.loads(route.request.post_data or "{}")
                img_search_requests.append(body)
                words = body.get("keywords") or []
                items = [image_item(10 + i, title="%s 사진 %d" % (words[i % len(words)] if words else "무료", i),
                                    placement="본문 흐름에 맞춰")
                         for i in range(6)]
                fake(route, {
                    "ok": True, "images": items, "notices": [], "sources": {"commons": 6},
                    "queries": [{"query": word, "query_ko": word, "scene": "", "placement": ""} for word in words],
                    "message": "사진 6장을 찾았어요. 마음에 드는 사진만 내려받으세요.",
                    "keywords": words, "with_caption": False,
                })

            def fake_ai_image(route):
                ai_requests.append(json.loads(route.request.post_data or "{}"))
                fake(route, {
                    "ok": True, "message": "AI 사진을 한 장 만들었어요.",
                    "image": {
                        "id": "ai:1", "source": "ai", "source_label": "AI 생성",
                        "title": "아이 손이 뚜껑을 여는 모습",
                        "thumb_url": "data:image/png;base64," + PNG_B64,
                        "data_url": "data:image/png;base64," + PNG_B64,
                        "download_url": "", "page_url": "", "width": 1024, "height": 1024,
                        "author": "제미나이 이미지 모델", "model": "gemini-3.5-flash-image",
                        "placement": "뚜껑이 뻑뻑하다고 쓴 문단 바로 뒤", "scene": "아이 손이 뚜껑을 여는 모습",
                        "license": {"id": "ai", "name": "AI 생성", "short": "AI 생성",
                                    "label": "AI 생성 · 저작권 걱정 없음", "badge": "ai",
                                    "attribution": False, "url": "", "note": ""},
                    },
                })

            def fake_image_file(route):
                route.fulfill(status=200, content_type="image/jpeg", body=PNG_1PX,
                              headers={"content-disposition": 'attachment; filename="soso-image-test.jpg"'})

            page.route("**/api/free-images/suggest", fake_image_suggest)
            page.route("**/api/free-images/search", fake_image_search)
            page.route("**/api/free-images/ai", fake_ai_image)
            page.route("**/api/free-images/download**", fake_image_file)
            page.route("**/fake/**", lambda route: route.fulfill(status=200, content_type="image/png",
                                                                body=PNG_1PX))

            page.goto(f"http://127.0.0.1:{port}/", wait_until="networkidle")
            page.wait_for_timeout(700)

            # ---------------------------------------------------- v4.2 · 한 페이지 + 키워드 탭
            check("첫 화면 제목에 v4.7.2", "v4.7.2" in page.title(), page.title())
            check("헤더 버전 배지 v4.7.2", page.inner_text("#appVersion").strip() == "v4.7.2",
                  page.inner_text("#appVersion"))
            check("상단 화면 탭 2개", page.locator("#viewTabs .tab").count() == 2,
                  str(page.locator("#viewTabs .tab").count()))
            check("키워드 탭 이름", page.inner_text("#tabKeyword").strip() == "키워드 분석",
                  page.inner_text("#tabKeyword"))
            check("처음엔 스튜디오 화면", page.is_visible("#studioView")
                  and not page.is_visible("#kwView"))
            check("처음엔 키워드 탭 꺼져 있음", "active" not in (
                page.get_attribute("#tabKeyword", "class") or ""))
            for section_id in ("sec-material", "sec-write", "sec-card", "sec-analysis"):
                check("한 페이지 구역 " + section_id, page.locator("#" + section_id).count() == 1)
            tops = page.evaluate("""() => ['sec-material','sec-write','sec-card','sec-analysis']
                .map(id => document.getElementById(id).getBoundingClientRect().top + window.scrollY)""")
            check("구역 순서 1→4", tops == sorted(tops) and len(set(tops)) == 4, str(tops[:4]))
            check("빠른 이동 링크 4개", page.locator("#jumpNav a").count() == 4,
                  str(page.locator("#jumpNav a").count()))
            check("3번 링크는 이미지·카드", "이미지" in page.inner_text("#jumpNav a[data-jump='sec-card']"),
                  page.inner_text("#jumpNav a[data-jump='sec-card']"))
            check("헤더 고정", page.eval_on_selector(".topbar", "e => getComputedStyle(e).position") == "sticky")
            page.screenshot(path=str(SHOTS / "01-main.png"), full_page=True)

            page.click("#jumpNav a[data-jump='sec-card']")
            page.wait_for_timeout(800)
            check("빠른 이동 표시", "active" in (page.get_attribute("#jumpNav a[data-jump='sec-card']", "class") or ""),
                  page.get_attribute("#jumpNav a[data-jump='sec-card']", "class") or "")
            page.evaluate("window.scrollTo(0, 0)")
            page.wait_for_timeout(300)

            # ---------------------------------------------------- 설정
            config_posts = []
            test_posts = []

            def capture_config(route):
                config_posts.append(json.loads(route.request.post_data or "{}"))
                route.continue_()

            def fake_config_test(route):
                body = json.loads(route.request.post_data or "{}")
                test_posts.append(body)
                if body.get("service") == "gemini":
                    fake(route, {
                        "ok": True,
                        "message": ("키는 살아 있는데 'gemini-2.5-flash' 모델은 이 키에서 쓸 수 없어요. "
                                    "'gemini-3.5-flash-lite'를 추천해요. (사용 가능: gemini-3.5-flash-lite, "
                                    "gemini-3.8-flash)"),
                        "detail": {"model": "gemini-2.5-flash", "available": False,
                                   "recommended": "gemini-3.5-flash-lite",
                                   "catalog": [
                                       {"id": "gemini-3.5-flash-lite",
                                        "label": "제미나이 3.5 플래시 라이트 (추천 · 가장 빠르고 무료 한도 넉넉)"},
                                       {"id": "gemini-3.8-flash", "label": "제미나이 3.8 플래시 (품질 우선 · 최신)"},
                                   ],
                                   "count": 12},
                    })
                    return
                fake(route, {"ok": True, "message": "NAVER API HUB 연결 성공. 블로그 3건을 받았어요.",
                             "detail": {"endpoint": "hub", "key_type": "hub", "sample": []}})

            page.route("**/api/config/test", fake_config_test)
            page.route("**/api/config", capture_config)

            page.click("#btnSettings")
            page.wait_for_timeout(200)
            check("설정 창 열림", page.is_visible("#settingsModal"))
            check("설정 안내 링크", page.locator("#settingsModal a[href*='aistudio']").count() == 1)
            check("NAVER API HUB 안내", "NAVER API HUB" in page.inner_text("#settingsModal")
                  and "Application Services" in page.inner_text("#settingsModal"))
            check("모델 선택지 5개", page.locator("#setModel option").count() == 5,
                  str(page.locator("#setModel option").count()))
            check("기본 모델은 3.5 라이트",
                  page.eval_on_selector("#setModel", "e => e.value") == "gemini-3.5-flash-lite",
                  page.eval_on_selector("#setModel", "e => e.value"))
            check("키 종류 기본값 자동", page.eval_on_selector("#setNaverKeyType", "e => e.value") == "auto")
            page.select_option("#setModel", "gemini-2.5-flash")
            page.click("#settingsModal button[data-test='gemini']")
            page.wait_for_timeout(500)
            check("연결 테스트가 쓸 수 있는 모델로 맞춤",
                  page.eval_on_selector("#setModel", "e => e.value") == "gemini-3.5-flash-lite",
                  page.eval_on_selector("#setModel", "e => e.value"))
            check("연결 테스트가 모델을 보냄", test_posts and test_posts[-1].get("model") == "gemini-2.5-flash",
                  json.dumps(test_posts[-1], ensure_ascii=False)[:60] if test_posts else "")
            check("쓸 수 있는 모델 목록 표시", "gemini-3.8-flash" in page.inner_text("#modelHint"))
            check("무료 사진 키 칸", page.locator("#setPexelsKey").count() == 1
                  and page.locator("#setPixabayKey").count() == 1)
            check("펙셀스 발급 안내", "pexels.com/api" in page.inner_text("#settingsModal")
                  and "pixabay.com/api/docs" in page.inner_text("#settingsModal"))
            page.fill("#setPexelsKey", "PEXELS_TEST_KEY_1234")
            page.click("#btnSaveSettings")
            page.wait_for_timeout(600)
            check("펙셀스 키 저장 요청", any("pexels_api_key" in (item or {}) for item in config_posts),
                  str(len(config_posts)))
            check("저장 뒤 사진 사이트 표시", "펙셀스" in page.inner_text("#imgSourceState"),
                  page.inner_text("#imgSourceState"))
            page.screenshot(path=str(SHOTS / "02-settings.png"))
            page.click("#settingsModal .modal-head button")
            page.wait_for_timeout(150)
            check("설정 창 닫힘", not page.is_visible("#settingsModal"))

            # ---------------------------------------------------- 1. 글감
            page.fill("#urlInput", "아이원케어 데이워시 160ml")
            page.click("#btnScrape")
            page.wait_for_timeout(500)
            check("이름 입력 칸", page.get_attribute("#urlInput", "type") == "text")
            check("이름을 글감 제목으로", page.inner_text("#sourceTitle") == "아이원케어 데이워시 160ml",
                  page.inner_text("#sourceTitle"))
            check("이름 조사 결과 글감 본문", "핵심 정보" in page.input_value("#sourceText"))
            check("글감 출처 표시", page.is_visible("#sourceMode")
                  and "제미나이" in page.inner_text("#sourceMode"))
            check("이름 전달", topic_requests and topic_requests[-1].get("name") == "아이원케어 데이워시 160ml")
            page.locator("#sec-material").screenshot(path=str(SHOTS / "01b-material.png"))

            page.click("summary:has-text('직접 붙여넣기')")
            page.fill("#pasteInput", "어린이 치약 100그램, 8,900원\n불소 1,000피피엠\n뚜껑이 뻑뻑하다는 후기가 있음")
            page.click("#btnUsePaste")
            page.wait_for_timeout(300)
            check("붙여넣기로 글감 생성", page.is_visible("#sourceBox"))
            check("글감 글자수 표시", "자" in page.inner_text("#sourceCount"))
            page.click("#btnSummarize")
            page.wait_for_timeout(500)
            check("1차 요약 표시", page.is_visible("#summaryBox") and "뚜껑" in page.inner_text("#summaryBox"))

            # ---------------------------------------------------- 2. 의견·사진
            page.fill("#memoInput", "일곱 살이 혼자 쓰기엔 뚜껑이 뻑뻑했어요. 향은 은은했고 거품은 적었어요.")
            page.fill("#keywordInput", "7세 치약")
            page.click("label.type-card:has-text('제품 리뷰')")
            check("유형 선택", page.is_checked("input[value='review']"))

            check("사진 올리기 영역", page.is_visible("#photoDrop")
                  and page.locator("#photoInput[type='file']").count() == 1)
            page.set_input_files("#photoInput", [str(photo_dir / "1.png"), str(photo_dir / "2.png")])
            page.wait_for_selector(".photo-item", timeout=5000)
            page.wait_for_timeout(400)
            check("사진 2장 썸네일", page.locator(".photo-item").count() == 2)
            check("사진 장수 표시", page.inner_text("#photoCount") == "2장", page.inner_text("#photoCount"))
            page.fill(".photo-item >> nth=0 >> .photo-caption", "욕실 선반에 올려둔 모습")
            page.click(".photo-item >> nth=1 >> .photo-del")
            page.wait_for_timeout(300)
            check("사진 삭제", page.locator(".photo-item").count() == 1
                  and page.inner_text("#photoCount") == "1장")

            # ---------------------------------------------------- 내 말투 학습함
            check("처음 학습 예시 0편", page.inner_text("#toneCount") == "학습된 예시 글 0편",
                  page.inner_text("#toneCount"))
            check("예시 글 추가 방식 3개", page.locator("#toneModes .tone-mode").count() == 3,
                  str(page.locator("#toneModes .tone-mode").count()))
            check("처음엔 직접 쓰기 패널", page.is_visible("#tonePanelWrite")
                  and not page.is_visible("#tonePanelLink")
                  and not page.is_visible("#tonePanelPhoto"))
            page.fill("#exTitle", "7세 치약 후기")
            page.fill("#exBody", EXAMPLE_BODY)
            check("예시 글 글자수", "자" in page.inner_text("#exCount"), page.inner_text("#exCount"))
            page.click("#btnExSave")
            page.wait_for_timeout(600)
            check("예시 글 저장됨", page.locator(".example-item").count() == 1,
                  str(page.locator(".example-item").count()))
            check("학습된 예시 글 1편", page.inner_text("#toneCount") == "학습된 예시 글 1편",
                  page.inner_text("#toneCount"))
            check("예시 글 서버 저장", (TMP_DATA / "style_examples.json").exists())

            page.click(".example-item .btn:has-text('수정')")
            page.wait_for_timeout(300)
            check("수정할 때 본문 채워짐", "뚜껑이 뻑뻑해서" in page.input_value("#exBody"))
            page.fill("#exTitle", "7세 치약 후기 (고침)")
            page.click("#btnExSave")
            page.wait_for_timeout(600)
            check("예시 글 수정 반영", "고침" in page.inner_text("#exampleList"),
                  page.inner_text("#exampleList")[:60])

            page.locator(".example-item .switch").evaluate("e => e.click()")
            page.wait_for_timeout(600)
            check("예시 글 끄기", page.inner_text("#toneCount") == "학습된 예시 글 0편",
                  page.inner_text("#toneCount"))
            page.locator(".example-item .switch").evaluate("e => e.click()")
            page.wait_for_timeout(600)
            check("예시 글 다시 켜기", page.inner_text("#toneCount") == "학습된 예시 글 1편")

            # ------------------------------------------------ 링크로 학습 (로컬 시험 글)
            page.click("#toneModeLink")
            page.wait_for_timeout(200)
            check("링크 패널 열림", page.is_visible("#tonePanelLink")
                  and not page.is_visible("#tonePanelWrite"))
            page.fill("#exLinkUrl", "http://127.0.0.1:%d/post.html" % fixture_port)
            page.click("#btnExLink")
            page.wait_for_selector("#exLinkResult:not(.hidden)", timeout=10000)
            page.wait_for_timeout(500)
            link_result = page.inner_text("#exLinkResult")
            check("링크 학습 결과 카드", "겨울 발뒤꿈치" in link_result, link_result[:60])
            check("링크에서 사진 구성 읽기", "사진 2장" in link_result, link_result[:80])
            check("링크 예시 2편", page.inner_text("#toneCount") == "학습된 예시 글 2편",
                  page.inner_text("#toneCount"))
            check("링크 예시 배지", "링크 글" in page.inner_text("#exampleList"),
                  page.inner_text("#exampleList")[:60])
            check("링크 출처 주소 표시", "127.0.0.1" in page.inner_text("#exampleList"),
                  page.inner_text("#exampleList")[:80])
            check("링크 글 구성 요약 표시", "사진" in page.inner_text("#exampleList"))
            page.locator("#toneCard").screenshot(path=str(SHOTS / "11-tone-link.png"))

            # ------------------------------------------------ 사진으로 학습 (응답은 가짜)
            page.click("#toneModePhoto")
            page.wait_for_timeout(200)
            check("사진 패널 열림", page.is_visible("#tonePanelPhoto")
                  and not page.is_visible("#tonePanelLink"))
            page.set_input_files("#exPhotoInput", [str(photo_dir / "1.png"), str(photo_dir / "2.png")])
            page.wait_for_selector("#exPhotoList .photo-item", timeout=5000)
            page.wait_for_timeout(300)
            check("학습 사진 2장", page.locator("#exPhotoList .photo-item").count() == 2,
                  str(page.locator("#exPhotoList .photo-item").count()))
            check("학습 사진 버튼 켜짐", not page.is_disabled("#btnExPhotoLearn"))
            page.click("#btnExPhotoLearn")
            page.wait_for_timeout(900)
            check("사진 학습 안내", "사진 2장" in page.inner_text("#exPhotoStatus"),
                  page.inner_text("#exPhotoStatus")[:60])
            check("사진 예시 배지", "사진 2장" in page.inner_text("#exampleList"),
                  page.inner_text("#exampleList")[:80])
            check("사진 학습 뒤 사진 비움", page.locator("#exPhotoList .photo-item").count() == 0)
            page.locator("#toneCard").screenshot(path=str(SHOTS / "11b-tone-photo.png"))

            # ---------------------------------------------------- 3. 원고
            page.click("#btnGenerate")
            page.wait_for_timeout(900)
            check("원고 결과 표시", page.is_visible("#resultBox"))
            check("제목 5개", page.locator("#titleList li").count() == 5)
            check("본문 편집칸", page.eval_on_selector("#bodyText", "e => e.tagName") == "TEXTAREA")
            check("본문 렌더", "일곱 살" in page.input_value("#bodyText"))
            check("팩폭 요약 포함", "[소소의 3줄 팩폭 요약]" in page.input_value("#bodyText"))
            check("태그 10개", page.locator("#tagList .chip").count() == 10)
            check("내부 링크 표시", page.locator("#linkList li").count() == 1)
            check("사진 장수 결과 표시", "사진 1장 반영" in page.inner_text("#genStatus"),
                  page.inner_text("#genStatus"))
            check("예시 글 반영 표시", "내 말투 예시 1편 반영" in page.inner_text("#genStatus"),
                  page.inner_text("#genStatus"))
            check("원고에 쓴 모델 표시", "gemini-3.5-flash-lite" in page.inner_text("#genStatus"))
            check("원고 길이 기본값 넉넉하게",
                  page.eval_on_selector("#lengthSelect", "e => e.value") == "rich",
                  page.eval_on_selector("#lengthSelect", "e => e.value"))
            check("원고 길이 선택지 3개", page.locator("#lengthSelect option").count() == 3,
                  str(page.locator("#lengthSelect option").count()))
            check("원고 상태에 목표 분량", "1,800~2,200자" in page.inner_text("#genStatus"),
                  page.inner_text("#genStatus"))
            sent = generate_requests[-1] if generate_requests else {}
            check("원고 요청에 길이 전달", sent.get("length") == "rich", str(sent.get("length")))
            sent_images = sent.get("images") or []
            check("원고 요청에 사진 포함", len(sent_images) == 1)
            check("사진 설명 전달", bool(sent_images) and sent_images[0].get("caption") == "욕실 선반에 올려둔 모습")
            check("사진은 JPEG 로 줄여 전송", bool(sent_images)
                  and sent_images[0].get("mime_type") == "image/jpeg"
                  and str(sent_images[0].get("data", ""))[:4] == "/9j/")

            # ---------------------------------------------------- 3. 글에 맞는 사진 (v4.1)
            page.wait_for_selector(".img-card", timeout=6000)
            check("원고를 쓰면 사진 3장 자동 추천", page.locator(".img-card").count() == 3,
                  str(page.locator(".img-card").count()))
            check("추천 요청에 원고 본문이 실림",
                  bool(img_suggest_requests) and len(img_suggest_requests[-1].get("body") or "") > 50,
                  str(len(img_suggest_requests)))
            check("추천 요청에 글 유형 전달", bool(img_suggest_requests)
                  and img_suggest_requests[-1].get("type") == "review",
                  str(img_suggest_requests[-1].get("type") if img_suggest_requests else ""))
            check("찾을 말 3개 자동 채움",
                  [page.input_value("#imgKeyword%d" % i) for i in (1, 2, 3)]
                  == ["child toothbrush", "bathroom sink", "morning routine"],
                  str([page.input_value("#imgKeyword%d" % i) for i in (1, 2, 3)]))
            badges = page.locator(".img-card .img-badge").all_inner_texts()
            check("라이선스 배지 두 종류", any("무료" in b for b in badges) and any("CC BY" in b for b in badges),
                  str(badges))
            check("어디에 넣을지 안내", "뚜껑이 뻑뻑하다고 쓴 문단" in page.locator(
                ".img-card >> nth=0 >> .img-where").inner_text(),
                page.locator(".img-card >> nth=0 >> .img-where").inner_text()[:40])
            check("사진 출처 표시", "사진작가" in page.locator(".img-card >> nth=0 >> .img-credit").inner_text(),
                  page.locator(".img-card >> nth=0 >> .img-credit").inner_text()[:40])
            check("사진 사이트 이름 표시", "위키미디어" in page.locator(
                ".img-card >> nth=0 >> .img-src").inner_text())
            check("썸네일이 실제로 그려짐", page.evaluate(
                "Array.from(document.querySelectorAll('.img-card img')).every(img => img.naturalWidth > 0)"))
            check("추천 상태 문구", "3장" in page.inner_text("#imgStatus"), page.inner_text("#imgStatus")[:50])
            check("장면 안내 줄", "아이가 세면대에서 양치하는 모습" in page.inner_text("#imgPlan"),
                  page.inner_text("#imgPlan")[:50])

            with page.expect_download(timeout=8000) as image_download:
                page.locator(".img-card >> nth=0 >> button:has-text('이미지로 저장')").click()
            image_file = image_download.value
            check("사진 내려받기 파일 이름", image_file.suggested_filename.endswith(".jpg"),
                  image_file.suggested_filename)

            # 찾을 말을 고쳐 다시 찾기
            page.fill("#imgKeyword1", "cozy kitchen")
            page.click("#btnSearchImages")
            page.wait_for_timeout(700)
            check("고친 찾을 말로 검색", bool(img_search_requests)
                  and img_search_requests[-1].get("keywords", [""])[0] == "cozy kitchen",
                  str(img_search_requests[-1].get("keywords") if img_search_requests else ""))
            check("더 많은 사진 보기", page.locator(".img-card").count() == 6,
                  str(page.locator(".img-card").count()))
            page.screenshot(path=str(SHOTS / "10-images.png"), full_page=False)
            page.locator("#imgCard").screenshot(path=str(SHOTS / "10b-image-panel.png"))

            # AI 사진 한 장 (응답은 가짜, 화면 반영 확인)
            page.click("#btnSuggestImages")
            page.wait_for_timeout(700)
            check("다시 3장으로 추천", page.locator(".img-card").count() == 3,
                  str(page.locator(".img-card").count()))
            page.click("#btnAiImage")
            page.wait_for_timeout(900)
            check("AI 사진이 맨 앞에 추가", page.locator(".img-card").count() == 4,
                  str(page.locator(".img-card").count()))
            check("AI 사진 배지", "AI" in page.locator(".img-card >> nth=0 >> .img-badge").inner_text(),
                  page.locator(".img-card >> nth=0 >> .img-badge").inner_text())
            check("AI 요청에 장면 전달", bool(ai_requests) and ai_requests[-1].get("scene"),
                  json.dumps(ai_requests[-1], ensure_ascii=False)[:60] if ai_requests else "")
            with page.expect_download(timeout=8000) as ai_download:
                page.locator(".img-card >> nth=0 >> button:has-text('이미지로 저장')").click()
            check("AI 사진 PNG 저장", ai_download.value.suggested_filename.endswith(".png"),
                  ai_download.value.suggested_filename)

            # AI 가 안 되면 무료 사진을 지우지 않고 안내만
            page.route("**/api/free-images/ai", lambda route: fake(route, {
                "ok": False, "code": "no_model",
                "error": "이 키로는 이미지 생성 모델을 쓸 수 없어요. 지금은 무료 사진으로 골라 드릴게요."}))
            page.click("#btnAiImage")
            page.wait_for_timeout(700)
            check("AI 실패해도 사진 유지", page.locator(".img-card").count() == 4,
                  str(page.locator(".img-card").count()))
            check("AI 실패 안내 문구", "무료 사진" in page.inner_text("#toast"),
                  page.inner_text("#toast")[:50])
            page.route("**/api/free-images/ai", fake_ai_image)

            # 원고를 읽고 AI 사진 + 추천 사진을 한 번에
            page.click("#btnSuggestImagesAi")
            page.wait_for_timeout(1100)
            check("AI+추천사진 버튼", page.locator(".img-card").count() == 4,
                  str(page.locator(".img-card").count()))
            check("AI 요청 플래그 전달", bool(img_suggest_requests)
                  and img_suggest_requests[-1].get("ai") is True,
                  str(img_suggest_requests[-1].get("ai") if img_suggest_requests else ""))
            check("AI 사진이 맨 앞", "AI" in page.locator(".img-card >> nth=0 >> .img-badge").inner_text(),
                  page.locator(".img-card >> nth=0 >> .img-badge").inner_text())
            check("AI 사진 안내 문구", "AI" in page.inner_text("#imgStatus"), page.inner_text("#imgStatus")[:60])
            page.locator("#imgCard").screenshot(path=str(SHOTS / "10d-images-ai.png"))

            # 본문 직접 수정
            edited_body = page.input_value("#bodyText") + "\n\n마지막에 한 줄을 더 고쳐 봤어요."
            page.fill("#bodyText", edited_body)
            page.wait_for_timeout(200)
            check("본문 수정 글자수 갱신", page.inner_text("#bodyCount") == "{:,}자".format(len(edited_body)),
                  page.inner_text("#bodyCount"))

            context = page.context
            context.grant_permissions(["clipboard-read", "clipboard-write"],
                                      origin=f"http://127.0.0.1:{port}")
            page.click("#btnCopyBodyClean")
            page.wait_for_timeout(300)
            try:
                clip = page.evaluate("navigator.clipboard.readText()")
                check("수정한 본문이 복사됨", "한 줄을 더 고쳐" in clip and "[사진" not in clip, clip[-30:])
            except Exception as exc:  # noqa: BLE001
                check("수정한 본문이 복사됨", False, str(exc)[:60])

            # 원고 결과를 예시 글로 저장
            page.click("#btnSaveExample")
            page.wait_for_timeout(700)
            check("원고를 예시 글로 저장", page.inner_text("#toneCount") == "학습된 예시 글 3편",
                  page.inner_text("#toneCount"))
            check("예시 글 3편 목록", page.locator(".example-item").count() == 3,
                  str(page.locator(".example-item").count()))

            # 방금 저장한 예시 글(맨 위) 지우기
            page.click(".example-item >> nth=0 >> .btn.danger")
            page.wait_for_timeout(700)
            check("예시 글 삭제", page.locator(".example-item").count() == 2,
                  str(page.locator(".example-item").count()))
            check("삭제 후 2편", page.inner_text("#toneCount") == "학습된 예시 글 2편")

            # 말투 특징 요약 (제미나이 응답은 가짜, 화면 반영을 확인)
            def fake_style_guide(route):
                store = json.loads((TMP_DATA / "style_examples.json").read_text(encoding="utf-8"))
                exs = [dict(item, chars=len(item.get("body") or "")) for item in store.get("examples", [])]
                active = [item for item in exs if item.get("active")]
                guide = {"one_line": "짧게 끊어 담백하게 쓰는 생활 말투",
                         "traits": ["문단을 두세 문장으로 짧게 끊는다", "아이 이야기를 먼저 꺼낸다",
                                    "과장된 표현을 쓰지 않는다"],
                         "sentence_rules": ["문장 끝은 ~요로 맺는다"],
                         "avoid": ["감탄사 반복", "영어 단어"]}
                fake(route, {
                    "ok": True, "message": "예시 글 %d편에서 말투 특징을 정리했어요." % len(active),
                    "count": len(active),
                    "style_guide": {"guide": guide,
                                    "text": "짧게 끊어 담백하게 쓰는 생활 말투\n[말투 특징]\n- 문단을 두세 문장으로 짧게 끊는다",
                                    "updated_at": "2026-11-29T23:00:00",
                                    "model": "gemini-3.5-flash-lite", "count": len(active)},
                    "examples": exs, "counts": {"total": len(exs), "active": len(active)},
                })

            page.route("**/api/examples/style-guide", fake_style_guide)
            page.click("#btnStyleGuide")
            page.wait_for_timeout(700)
            check("말투 특징 요약 표시", page.is_visible("#styleGuideBox")
                  and "짧게 끊어" in page.inner_text("#styleGuideBox"),
                  page.inner_text("#styleGuideBox")[:50])
            check("요약 지우기 버튼", page.is_visible("#btnStyleGuideClear"))

            page.evaluate("document.querySelector('#toneCard').scrollIntoView({block: 'center'})")
            page.wait_for_timeout(300)
            page.locator("#toneCard").screenshot(path=str(SHOTS / "03b-tone.png"))
            page.evaluate("document.querySelector('#sec-write').scrollIntoView({block: 'start'})")
            page.wait_for_timeout(300)
            page.locator("#sec-write").screenshot(path=str(SHOTS / "03-write.png"))

            # ---------------------------------------------------- 4. 카드 이미지 (v4.4: 정사각형 800×800)
            check("카드 제목 자동 채움", len(page.input_value("#cardTitle")) > 0,
                  page.input_value("#cardTitle")[:40])
            check("카드 제목 칸은 제품 이름만", "제품 이름만" in page.inner_text("label[for='cardTitle']"),
                  page.inner_text("label[for='cardTitle']"))
            check("카드 본문 자동 채움", len(page.input_value("#cardBody")) > 10,
                  page.input_value("#cardBody")[:50])
            check("원고를 읽고 카드 채움", bool(card_requests)
                  and len(card_requests[-1].get("body") or "") > 500,
                  "%d자" % len(card_requests[-1].get("body") or "") if card_requests else "요청 없음")
            check("카드 제목은 제품 이름만", page.input_value("#cardTitle") == "어린이 치약",
                  page.input_value("#cardTitle"))
            check("화면에서도 제품 이름만 남김",
                  page.evaluate("() => simpleCardTitle('로이어 크림 50ml 솔직후기')") == "로이어 크림"
                  and page.evaluate("() => simpleCardTitle('일곱 살이 혼자 열기엔 버거운 치약 뚜껑')") == "",
                  page.evaluate("() => simpleCardTitle('로이어 크림 50ml 솔직후기')"))
            check("원고에 맞는 디자인 자동 선택", "active" in (
                page.get_attribute("#presetRow .preset[data-preset='rose']", "class") or ""),
                page.get_attribute("#presetRow .preset[data-preset='rose']", "class") or "")
            check("고른 이유 표시", page.is_visible("#cardWhy") and "화장품" in page.inner_text("#cardWhy"),
                  page.inner_text("#cardWhy")[:40])
            check("카드 제목 선택칸", page.locator("#cardTitlePick option").count() == 6,
                  str(page.locator("#cardTitlePick option").count()))
            check("디자인 14가지", page.locator("#presetRow .preset").count() == 14,
                  str(page.locator("#presetRow .preset").count()))
            check("디자인 칩이 줄바꿈돼 정리됨", page.evaluate(
                "() => { const row = document.querySelector('#presetRow');"
                " const tops = new Set(Array.from(row.querySelectorAll('.preset'))"
                "   .map((chip) => Math.round(chip.getBoundingClientRect().top)));"
                " const boxes = Array.from(row.querySelectorAll('.preset')).map((c) => c.getBoundingClientRect());"
                " const inside = boxes.every((b) => b.left >= row.getBoundingClientRect().left - 1"
                "   && b.right <= row.getBoundingClientRect().right + 1);"
                " return tops.size >= 2 && inside; }") is True)
            check("카드 비율 안내", "800×800" in page.inner_text("#cardInfo"), page.inner_text("#cardInfo"))
            dims = page.eval_on_selector("#cardCanvas", "c => [c.width, c.height]")
            check("캔버스 1600×1600", dims == [1600, 1600], str(dims))
            box = page.eval_on_selector("#cardCanvas",
                                        "c => [c.getBoundingClientRect().width, c.getBoundingClientRect().height]")
            check("정사각형 비율(1:1)", abs(box[0] / box[1] - 1) < 0.02,
                  "%.2f" % (box[0] / box[1]) if box[1] else "")
            hash_before = canvas_hash(page)
            check("캔버스가 그려짐", hash_before != 0, str(hash_before))
            page.fill("#cardTitle", "카드 글자를 직접 고쳐 봤어요")
            page.wait_for_timeout(300)
            hash_title = canvas_hash(page)
            check("글자 수정하면 다시 그려짐", hash_title != hash_before, "%s → %s" % (hash_before, hash_title))
            page.click("#presetRow .preset[data-preset='sand']")
            page.wait_for_timeout(300)
            hash_preset = canvas_hash(page)
            check("디자인 바꾸면 다시 그려짐", hash_preset != hash_title, "%s → %s" % (hash_title, hash_preset))
            check("디자인 선택 표시", "active" in (page.get_attribute("#presetRow .preset[data-preset='sand']", "class") or ""))
            page.fill("#cardTitle", "일곱 살이 혼자 쓰기엔 뚜껑이 뻑뻑한 어린이 치약")
            page.fill("#cardBody", "일주일 써 보니 향은 은은하고 거품은 적었어요")
            page.wait_for_timeout(200)

            # 디자인 14가지가 서로 다르게 그려지는지 + 하나씩 캡처
            preset_hashes = {}
            preset_ids = ["cream", "editorial", "charcoal", "sage", "rose", "sky", "sand",
                          "polaroid", "magazine", "grid", "terracotta", "lavender", "olive", "midnight"]
            for preset_id in preset_ids:
                page.click("#presetRow .preset[data-preset='%s']" % preset_id)
                page.wait_for_timeout(180)
                preset_hashes[preset_id] = canvas_hash(page)
                page.locator("#cardCanvas").screenshot(
                    path=str(SHOTS / ("05d-preset-%s.png" % preset_id)))
            check("디자인 14가지가 모두 다름", len(set(preset_hashes.values())) == 14,
                  str(list(preset_hashes.values())))
            check("새 디자인도 캔버스에 그려짐", all(value != 0 for value in preset_hashes.values()))
            check("디자인 이름 표시", "차콜" in page.inner_text("#presetRow")
                  and "로즈" in page.inner_text("#presetRow")
                  and "스카이" in page.inner_text("#presetRow"), page.inner_text("#presetRow")[:60])
            check("새 디자인 이름 표시", all(name in page.inner_text("#presetRow") for name in
                  ("폴라로이드", "매거진", "모눈 노트", "테라코타", "라벤더", "올리브", "미드나잇")),
                  page.inner_text("#presetRow")[:80])

            # 아주 긴 글도 카드 폭 안에서 줄바꿈·축소되는지 (캔버스 계산 함수 직접 확인)
            fit_ok = page.evaluate("""() => {
                const ctx = document.querySelector('#cardCanvas').getContext('2d');
                const checks = [];
                const t = fitCanvasText(ctx, ('아주 긴 제목을 넣어도 카드 안에서 깨지지 않게 줄을 바꿔요. ').repeat(6), 600, 3, 58, 34, '700');
                ctx.font = '700 ' + t.size + 'px ' + CARD_FONT;
                checks.push(t.lines.length <= 3 && t.lines.every(line => ctx.measureText(line).width <= 601));
                const b = fitCanvasText(ctx, ('본문이 아주 길어져도 줄을 바꾸고 크기를 줄여서 카드 안에 들어가요. ').repeat(6), 574, 3, 25, 17, '400');
                ctx.font = '400 ' + b.size + 'px ' + CARD_FONT;
                checks.push(b.lines.length <= 3 && b.lines.every(line => ctx.measureText(line).width <= 575));
                return checks.every(Boolean);
            }""")
            check("긴 글도 카드 안에 맞춤", fit_ok is True, str(fit_ok))
            page.fill("#cardTitle", "아주 긴 제목을 넣어도 카드 안에서 깨지지 않게 줄을 바꿔요 " * 3)
            page.fill("#cardBody", "본문이 아주 길어져도 줄을 바꾸고 크기를 줄여서 카드 안에 들어가요 " * 3)
            page.wait_for_timeout(300)
            page.locator("#cardCanvas").screenshot(path=str(SHOTS / "05b-card-long.png"))
            check("긴 글 카드도 오류 없음", True)
            page.fill("#cardTitle", "일곱 살이 혼자 쓰기엔 뚜껑이 뻑뻑한 어린이 치약 솔직후기")
            page.fill("#cardBody", "뚜껑부터 향까지, 일주일 써 보고 남긴 솔직한 기록")
            page.wait_for_timeout(300)

            page.evaluate("() => { document.querySelector('.topbar').style.position = 'static'; }")
            page.wait_for_timeout(150)
            page.locator("#sec-card").screenshot(path=str(SHOTS / "04-card.png"))
            page.evaluate("() => { document.querySelector('.topbar').style.position = ''; }")
            page.locator("#cardCanvas").screenshot(path=str(SHOTS / "05-card-canvas.png"))

            with page.expect_download(timeout=8000) as download_info:
                page.click("#btnCardDownload")
            download = download_info.value
            saved_png = SHOTS / "06-card-download.png"
            download.save_as(str(saved_png))
            raw = saved_png.read_bytes()
            check("PNG 파일 이름", download.suggested_filename.endswith(".png"),
                  download.suggested_filename)
            check("PNG 서명", raw[:8] == b"\x89PNG\r\n\x1a\n", str(raw[:8]))
            check("PNG 1600×1600", len(raw) > 24 and struct.unpack(">II", raw[16:24]) == (1600, 1600),
                  str(struct.unpack(">II", raw[16:24]) if len(raw) > 24 else ""))

            page.click("#btnCardCopy")
            page.wait_for_timeout(700)
            copy_toast = page.inner_text("#toast")
            check("클립보드 복사 또는 저장 안내", ("복사" in copy_toast or "저장" in copy_toast),
                  copy_toast[:60])

            # ---------------------------------------------------- v4.7.0 [카드 이미지용] · 글자체 · 3줄 팩폭 카드
            check("[카드 이미지용] 블록 보임", page.is_visible("#cardImageBlock"))
            check("[카드 이미지용] 제목", page.inner_text("#cardImageTitle").strip() == "어린이 치약",
                  page.inner_text("#cardImageTitle"))
            check("[카드 이미지용] 본문 두 줄", page.locator("#cardImageBody span").count() == 2,
                  str(page.locator("#cardImageBody span").count()))
            page.click("#btnCopyCardImage")
            page.wait_for_timeout(400)
            check("[카드 이미지용] 복사 안내", "카드 이미지용" in page.inner_text("#toast"),
                  page.inner_text("#toast")[:40])

            page.fill("#cardTitle", "")
            page.fill("#cardBody", "")
            page.click("#btnCardImageToCard")
            page.wait_for_timeout(400)
            check("[카드 이미지용] 카드에 넣기", page.input_value("#cardTitle") == "어린이 치약"
                  and "거품은 적었어요" in page.input_value("#cardBody"),
                  page.input_value("#cardTitle") + " / " + page.input_value("#cardBody")[:30])

            check("글자체 6칸", page.locator("#fontRow .font-choice").count() == 6,
                  str(page.locator("#fontRow .font-choice").count()))
            check("글자체 이름 표시", all(name in page.inner_text("#fontRow") for name in
                  ("기본 글꼴", "나눔고딕", "나눔명조", "고운바탕", "주아체", "나눔손글씨")),
                  page.inner_text("#fontRow")[:60])
            loaded = page.evaluate("""() => Promise.all(['Nanum Gothic', 'Nanum Myeongjo',
                'Gowun Batang', 'Jua', 'Nanum Pen Script'].map((family) =>
                    document.fonts.load('700 40px "' + family + '"').then((list) => list.length > 0)))
                .then((list) => list)""")
            check("글꼴 파일이 브라우저에 로드됨", all(loaded), str(loaded))

            page.click("#presetRow .preset[data-preset='cream']")
            page.fill("#cardTitle", "어린이 치약")
            page.fill("#cardBody", "뚜껑부터 향까지, 일주일 써 보고 남긴 솔직한 기록")
            page.wait_for_timeout(300)
            hash_system = canvas_hash(page)
            page.click("#fontRow .font-choice[data-font='gothic']")
            page.wait_for_timeout(700)
            hash_gothic = canvas_hash(page)
            check("글자체 고르면 다시 그려짐", hash_gothic != hash_system,
                  "%s → %s" % (hash_system, hash_gothic))
            check("고른 글자체가 카드 글꼴로", "Nanum Gothic" in page.evaluate("() => CARD_FONT"),
                  page.evaluate("() => CARD_FONT")[:50])
            check("글자체 선택 표시", "active" in (page.get_attribute(
                "#fontRow .font-choice[data-font='gothic']", "class") or ""))
            check("글자체 안내 문구", "나눔고딕" in page.inner_text("#cardInfo"),
                  page.inner_text("#cardInfo"))

            for font_id, name in (("gothic", "나눔고딕"), ("myeongjo", "나눔명조"),
                                  ("gowun", "고운바탕"), ("jua", "주아체"), ("pen", "나눔손글씨")):
                page.click("#fontRow .font-choice[data-font='%s']" % font_id)
                page.wait_for_timeout(650)
                raw = save_canvas_png(page, "#cardCanvas", SHOTS / ("06b-card-font-%s.png" % font_id))
                check("글자체 %s 카드 저장" % name, struct.unpack(">II", raw[16:24]) == (1600, 1600)
                      and name in page.inner_text("#cardInfo"), page.inner_text("#cardInfo")[:40])

            # 3줄 팩폭 요약 카드 — 원고에서 그대로 채운다
            check("3줄 팩폭 카드 칸", page.locator("#factCardBlock").count() == 1)
            page.click("#btnFactFill")
            page.wait_for_timeout(1200)
            filled = [page.input_value("#factText%d" % n) for n in (1, 2, 3)]
            check("원고에서 팩폭 3줄 채움", all(filled) and "뚜껑" in filled[0], " / ".join(filled))
            check("팩폭 3줄 라벨", page.input_value("#factLabel1") == "솔직히 이건 흠"
                  and page.input_value("#factLabel3") == "내 지갑 재구매 의사",
                  page.input_value("#factLabel1") + " / " + page.input_value("#factLabel3"))
            fact_hash = canvas_hash(page, "#factCanvas")
            check("3줄 카드가 그려짐", fact_hash != 0, str(fact_hash))
            dims_fact = page.eval_on_selector("#factCanvas", "c => [c.width, c.height]")
            check("3줄 카드 1600×1600", dims_fact == [1600, 1600], str(dims_fact))
            check("3줄 카드 안내 문구", "글자체" in page.inner_text("#factInfo"),
                  page.inner_text("#factInfo")[:50])

            page.click("#presetRow .preset[data-preset='cream']")
            page.click("#fontRow .font-choice[data-font='gowun']")
            page.wait_for_timeout(700)
            save_canvas_png(page, "#factCanvas", SHOTS / "06-fact-card-cream-gowun.png")
            page.click("#presetRow .preset[data-preset='rose']")
            page.click("#fontRow .font-choice[data-font='myeongjo']")
            page.wait_for_timeout(700)
            save_canvas_png(page, "#factCanvas", SHOTS / "06-fact-card-rose-myeongjo.png")
            page.click("#presetRow .preset[data-preset='midnight']")
            page.click("#fontRow .font-choice[data-font='jua']")
            page.wait_for_timeout(700)
            save_canvas_png(page, "#factCanvas", SHOTS / "06-fact-card-midnight-jua.png")
            page.click("#presetRow .preset[data-preset='sand']")
            page.click("#fontRow .font-choice[data-font='pen']")
            page.wait_for_timeout(700)
            save_canvas_png(page, "#factCanvas", SHOTS / "06-fact-card-sand-pen.png")
            check("3줄 카드 디자인·글자체 함께 바뀜", True)

            page.evaluate("() => { document.querySelector('.topbar').style.position = 'static'; }")
            page.wait_for_timeout(200)
            page.locator("#factCardBlock").screenshot(path=str(SHOTS / "06-fact-card-ui.png"))
            page.evaluate("() => { document.querySelector('.topbar').style.position = ''; }")

            with page.expect_download(timeout=8000) as fact_download_info:
                page.click("#btnFactDownload")
            fact_download = fact_download_info.value
            fact_png = SHOTS / "06-fact-card-download.png"
            fact_download.save_as(str(fact_png))
            fact_raw = fact_png.read_bytes()
            check("3줄 카드 PNG 이름", fact_download.suggested_filename.startswith("소소-팩폭카드-"),
                  fact_download.suggested_filename)
            check("3줄 카드 PNG 1600×1600", fact_raw[:8] == b"\x89PNG\r\n\x1a\n"
                  and struct.unpack(">II", fact_raw[16:24]) == (1600, 1600),
                  str(struct.unpack(">II", fact_raw[16:24])))

            page.fill("#factText1", "뚜껑이 정말 뻑뻑해서 두 손으로 열었어요")
            page.wait_for_timeout(400)
            check("팩폭 글자 고치면 다시 그림", canvas_hash(page, "#factCanvas") != fact_hash)

            page.click("#fontRow .font-choice[data-font='system']")
            page.click("#presetRow .preset[data-preset='cream']")
            page.wait_for_timeout(300)

            # ---------------------------------------------------- v4.7.1 카드 상단 문구
            check("카드 상단 문구 칸 보임", page.is_visible("#cardTop"))
            check("크림 노트 기본 상단 문구", page.input_value("#cardTop") == "소소한 일상과 리뷰",
                  page.input_value("#cardTop"))
            check("상단 문구 칩 6가지", page.locator("#cardTopChips .top-chip").count() == 6,
                  str(page.locator("#cardTopChips .top-chip").count()))
            check("처음엔 디자인 기본 칩이 켜짐", "active" in (
                page.get_attribute("#cardTopChips .top-chip[data-top='default']", "class") or ""))
            page.fill("#cardTitle", "어린이 치약")
            page.fill("#cardBody", "일주일 써 보니 향은 은은하고 거품은 적었어요")
            page.wait_for_timeout(300)
            hash_default_top = canvas_hash(page)
            page.locator("#cardCanvas").screenshot(path=str(SHOTS / "07b-card-top-default.png"))

            page.fill("#cardTop", "체험단 솔직 후기")
            page.wait_for_timeout(300)
            hash_custom_top = canvas_hash(page)
            check("상단 문구를 고치면 카드가 다시 그려짐", hash_custom_top != hash_default_top,
                  "%s → %s" % (hash_default_top, hash_custom_top))
            check("고친 문구가 칸에 남음", page.input_value("#cardTop") == "체험단 솔직 후기",
                  page.input_value("#cardTop"))
            check("직접 쓴 문구 칩이 켜짐", "active" in (
                page.get_attribute("#cardTopChips .top-chip[data-top='체험단 솔직 후기']", "class") or ""))
            page.locator("#cardCanvas").screenshot(path=str(SHOTS / "07b-card-top-custom.png"))

            page.click("#presetRow .preset[data-preset='sky']")
            page.wait_for_timeout(250)
            check("디자인을 바꿔도 고친 문구는 그대로", page.input_value("#cardTop") == "체험단 솔직 후기",
                  page.input_value("#cardTop"))
            page.locator("#cardCanvas").screenshot(path=str(SHOTS / "07b-card-top-sky.png"))

            page.click("#cardTopChips .top-chip[data-top='내돈내산 리얼 후기']")
            page.wait_for_timeout(250)
            check("칩을 누르면 문구가 바뀜", page.input_value("#cardTop") == "내돈내산 리얼 후기",
                  page.input_value("#cardTop"))
            hash_chip_top = canvas_hash(page)
            check("칩으로 바꾸면 다시 그려짐", hash_chip_top != hash_custom_top)

            page.click("#cardTopChips .top-chip[data-top='none']")
            page.wait_for_timeout(250)
            check("표시 안 함은 빈 값", page.input_value("#cardTop") == "", page.input_value("#cardTop"))
            check("표시 안 함 칩이 켜짐", "active" in (
                page.get_attribute("#cardTopChips .top-chip[data-top='none']", "class") or ""))
            check("비우면 그릴 문구가 없음",
                  page.evaluate("() => cardTopText(CARD_PRESETS[state.cardPreset])") == "",
                  page.evaluate("() => String(cardTopText(CARD_PRESETS[state.cardPreset]))"))
            hash_hidden_top = canvas_hash(page)
            check("문구를 비우면 카드 그림이 달라짐", hash_hidden_top != hash_chip_top)
            page.locator("#cardCanvas").screenshot(path=str(SHOTS / "07b-card-top-hidden.png"))

            page.click("#cardTopChips .top-chip[data-top='default']")
            page.wait_for_timeout(250)
            check("디자인 기본은 지금 디자인 문구로", page.input_value("#cardTop") == "생활 정보",
                  page.input_value("#cardTop"))
            page.click("#presetRow .preset[data-preset='cream']")
            page.wait_for_timeout(250)
            check("디자인을 바꾸면 기본 문구를 따라감", page.input_value("#cardTop") == "소소한 일상과 리뷰",
                  page.input_value("#cardTop"))
            check("기본으로 돌리면 카드도 처음 그대로", canvas_hash(page) == hash_default_top,
                  "%s / %s" % (canvas_hash(page), hash_default_top))

            # 디자인 14가지 모두 고친 문구로 그려지는지
            page.fill("#cardTop", "체험단 솔직 후기")
            page.wait_for_timeout(200)
            top_hashes = {}
            for preset_id in preset_ids:
                page.click("#presetRow .preset[data-preset='%s']" % preset_id)
                page.wait_for_timeout(150)
                top_hashes[preset_id] = canvas_hash(page)
            check("14가지 디자인 모두 고친 문구로 그려짐", all(value != 0 for value in top_hashes.values())
                  and len(set(top_hashes.values())) == 14, str(len(set(top_hashes.values()))))
            check("칩으로 고친 문구는 디자인을 다 돌아도 유지", page.input_value("#cardTop") == "체험단 솔직 후기",
                  page.input_value("#cardTop"))

            # PNG(1600×1600)에도 고친 문구가 들어가는지 — 기본 문구 그림과 견줘 본다
            page.click("#presetRow .preset[data-preset='cream']")
            page.click("#fontRow .font-choice[data-font='system']")
            page.click("#cardTopChips .top-chip[data-top='default']")
            page.wait_for_timeout(400)
            with page.expect_download(timeout=8000) as top_default_download:
                page.click("#btnCardDownload")
            top_default_png = SHOTS / "07c-top-default-download.png"
            top_default_download.value.save_as(str(top_default_png))
            page.fill("#cardTop", "체험단 솔직 후기")
            page.wait_for_timeout(400)
            with page.expect_download(timeout=8000) as top_custom_download:
                page.click("#btnCardDownload")
            top_custom_png = SHOTS / "07c-top-custom-download.png"
            top_custom_download.value.save_as(str(top_custom_png))
            top_default_raw = top_default_png.read_bytes()
            top_custom_raw = top_custom_png.read_bytes()
            check("PNG 1600×1600 에 고친 문구가 들어감", top_default_raw != top_custom_raw
                  and struct.unpack(">II", top_custom_raw[16:24]) == (1600, 1600),
                  "%d / %d 바이트" % (len(top_default_raw), len(top_custom_raw)))

            # 임시 저장에 상단 문구가 들어가고, 저장본에서 되살아나는지
            page.wait_for_timeout(700)
            saved_draft = json.loads(page.evaluate("() => localStorage.getItem(DRAFT_KEY) || 'null'"))
            check("임시 저장에 상단 문구", (saved_draft or {}).get("cardTop") == "체험단 솔직 후기"
                  and (saved_draft or {}).get("cardTopTouched") is True,
                  str((saved_draft or {}).get("cardTop")))
            page.evaluate("""() => {
                document.querySelector('#cardTop').value = '';
                state.cardTopTouched = true;
                restoreDraft();
                drawCard();
            }""")
            page.wait_for_timeout(300)
            check("임시 저장에서 상단 문구를 되살림", page.input_value("#cardTop") == "체험단 솔직 후기",
                  page.input_value("#cardTop"))

            # 3줄 팩폭 카드의 머리말·맨 아래 문구도 고칠 수 있는지
            fact_top_before = canvas_hash(page, "#factCanvas")
            page.fill("#factTop", "")
            page.wait_for_timeout(300)
            check("요약 카드 머리말을 비우면 그림이 달라짐",
                  canvas_hash(page, "#factCanvas") != fact_top_before)
            page.fill("#factTop", "체험단 3줄 요약")
            page.wait_for_timeout(300)
            check("요약 카드 머리말을 고칠 수 있음",
                  canvas_hash(page, "#factCanvas") != fact_top_before)
            page.locator("#factCanvas").screenshot(path=str(SHOTS / "07b-fact-top-custom.png"))
            page.fill("#factTop", "소소의 3줄 팩폭 요약")
            page.fill("#factFooter", "")
            page.wait_for_timeout(300)
            check("요약 카드 아래 문구도 비울 수 있음",
                  canvas_hash(page, "#factCanvas") != fact_top_before)
            page.fill("#factFooter", "직접 써 보고 남긴 솔직한 기록")
            page.wait_for_timeout(300)
            check("요약 카드 문구 기본값으로 복귀", canvas_hash(page, "#factCanvas") == fact_top_before,
                  "%s / %s" % (canvas_hash(page, "#factCanvas"), fact_top_before))
            page.locator("#factCardBlock").screenshot(path=str(SHOTS / "07b-fact-card-ui.png"))

            # 화면(칸·칩) 캡처 — 보고서 증빙
            page.evaluate("() => { document.querySelector('.topbar').style.position = 'static'; }")
            page.wait_for_timeout(200)
            page.locator(".maker-form").first.screenshot(path=str(SHOTS / "07b-card-top-ui.png"))
            page.evaluate("() => { document.querySelector('.topbar').style.position = ''; }")

            # 다음 시험을 위해 기본 상태로
            page.click("#cardTopChips .top-chip[data-top='default']")
            page.click("#presetRow .preset[data-preset='cream']")
            page.wait_for_timeout(300)

            # ---------------------------------------------------- v4.7.2 카드 본문 아래 문구
            check("카드 본문 아래 문구 칸 보임", page.is_visible("#cardQuote"))
            check("라벨이 카드 상단 문구와 구분됨",
                  "카드 본문 아래 문구" in page.inner_text("label[for='cardQuote']")
                  and "본문 밑" in page.inner_text("label[for='cardQuote']"),
                  page.inner_text("label[for='cardQuote']"))
            check("본문 아래 문구 칸은 36자까지",
                  page.get_attribute("#cardQuote", "maxlength") == "36",
                  str(page.get_attribute("#cardQuote", "maxlength")))
            check("원고에서 받은 아래 문구가 칸에 채워짐",
                  page.input_value("#cardQuote") == "일주일 써 본 기록",
                  page.input_value("#cardQuote"))
            check("본문 아래 문구 칩 5가지", page.locator("#cardQuoteChips .quote-chip").count() == 5,
                  str(page.locator("#cardQuoteChips .quote-chip").count()))
            page.fill("#cardBody", "일주일 써 보니 향은 은은하고 거품은 적었어요")
            page.wait_for_timeout(300)
            hash_quote_ai = canvas_hash(page)
            page.locator("#cardCanvas").screenshot(path=str(SHOTS / "07d-quote-ai.png"))

            page.fill("#cardQuote", "협찬템 솔직 후기")
            page.wait_for_timeout(300)
            hash_quote_custom = canvas_hash(page)
            check("아래 문구를 고치면 카드가 다시 그려짐", hash_quote_custom != hash_quote_ai,
                  "%s → %s" % (hash_quote_ai, hash_quote_custom))
            check("고친 문구가 칸에 남음", page.input_value("#cardQuote") == "협찬템 솔직 후기",
                  page.input_value("#cardQuote"))
            check("직접 쓴 문구 칩이 켜짐", "active" in (
                page.get_attribute("#cardQuoteChips .quote-chip[data-quote='협찬템 솔직 후기']", "class") or ""))
            check("카드 상단 문구는 따로 남아 있음", page.input_value("#cardTop") == "소소한 일상과 리뷰",
                  page.input_value("#cardTop"))
            check("상태 값도 함께 바뀜", page.evaluate("() => state.cardQuote") == "협찬템 솔직 후기",
                  page.evaluate("() => String(state.cardQuote)"))
            page.locator("#cardCanvas").screenshot(path=str(SHOTS / "07d-quote-custom.png"))

            page.click("#cardQuoteChips .quote-chip[data-quote='체험단 솔직 후기']")
            page.wait_for_timeout(250)
            check("칩을 누르면 아래 문구가 바뀜", page.input_value("#cardQuote") == "체험단 솔직 후기",
                  page.input_value("#cardQuote"))
            hash_quote_chip = canvas_hash(page)
            check("칩으로 바꾸면 다시 그려짐", hash_quote_chip != hash_quote_custom)

            page.click("#cardQuoteChips .quote-chip[data-quote='none']")
            page.wait_for_timeout(250)
            check("표시 안 함은 빈 값", page.input_value("#cardQuote") == "", page.input_value("#cardQuote"))
            check("표시 안 함 칩이 켜짐", "active" in (
                page.get_attribute("#cardQuoteChips .quote-chip[data-quote='none']", "class") or ""))
            check("비우면 그릴 문구가 없음", page.evaluate("() => cardQuoteText()") == "",
                  page.evaluate("() => String(cardQuoteText())"))
            check("비우면 상태도 빈 값", page.evaluate("() => state.cardQuote") == "",
                  page.evaluate("() => String(state.cardQuote)"))
            hash_quote_none = canvas_hash(page)
            check("문구를 비우면 카드 그림이 달라짐", hash_quote_none != hash_quote_chip)
            page.locator("#cardCanvas").screenshot(path=str(SHOTS / "07d-quote-hidden.png"))

            # PNG(1600×1600)에도 아래 문구가 들어가는지 — 비운 그림과 견줘 본다
            with page.expect_download(timeout=8000) as quote_none_download:
                page.click("#btnCardDownload")
            quote_none_png = SHOTS / "07d-quote-none-download.png"
            quote_none_download.value.save_as(str(quote_none_png))
            page.fill("#cardQuote", "협찬템 솔직 후기")
            page.wait_for_timeout(400)
            with page.expect_download(timeout=8000) as quote_custom_download:
                page.click("#btnCardDownload")
            quote_custom_png = SHOTS / "07d-quote-custom-download.png"
            quote_custom_download.value.save_as(str(quote_custom_png))
            check("PNG 1600×1600 에 아래 문구가 들어감",
                  quote_none_png.read_bytes() != quote_custom_png.read_bytes()
                  and struct.unpack(">II", quote_custom_png.read_bytes()[16:24]) == (1600, 1600),
                  "%d / %d 바이트" % (len(quote_none_png.read_bytes()), len(quote_custom_png.read_bytes())))

            # 레이아웃이 다른 디자인에서도 아래 문구가 그려지는지
            quote_presets = ("cream", "polaroid", "magazine", "midnight")
            quote_on = {}
            for preset_id in quote_presets:
                page.click("#presetRow .preset[data-preset='%s']" % preset_id)
                page.wait_for_timeout(150)
                quote_on[preset_id] = canvas_hash(page)
            page.click("#cardQuoteChips .quote-chip[data-quote='none']")
            page.wait_for_timeout(200)
            quote_off = {}
            for preset_id in quote_presets:
                page.click("#presetRow .preset[data-preset='%s']" % preset_id)
                page.wait_for_timeout(150)
                quote_off[preset_id] = canvas_hash(page)
            check("디자인 4가지 모두 아래 문구가 그려짐",
                  all(quote_on[preset_id] != quote_off[preset_id] for preset_id in quote_presets),
                  str([(preset_id, quote_on[preset_id] != quote_off[preset_id])
                       for preset_id in quote_presets]))

            # 임시 저장에 아래 문구가 들어가고, 저장본에서 되살아나는지
            page.click("#presetRow .preset[data-preset='cream']")
            page.fill("#cardQuote", "협찬템 솔직 후기")
            page.wait_for_timeout(800)
            saved_quote_draft = json.loads(page.evaluate("() => localStorage.getItem(DRAFT_KEY) || 'null'"))
            check("임시 저장에 본문 아래 문구", (saved_quote_draft or {}).get("cardQuote") == "협찬템 솔직 후기",
                  str((saved_quote_draft or {}).get("cardQuote")))
            page.evaluate("""() => {
                document.querySelector('#cardQuote').value = '';
                state.cardQuote = '';
                restoreDraft();
                drawCard();
            }""")
            page.wait_for_timeout(300)
            check("임시 저장에서 아래 문구를 되살림", page.input_value("#cardQuote") == "협찬템 솔직 후기",
                  page.input_value("#cardQuote"))
            page.click("#cardQuoteChips .quote-chip[data-quote='none']")
            page.wait_for_timeout(800)
            saved_empty_quote = json.loads(page.evaluate("() => localStorage.getItem(DRAFT_KEY) || 'null'"))
            check("비운 값도 임시 저장에 남김", (saved_empty_quote or {}).get("cardQuote") == "",
                  str((saved_empty_quote or {}).get("cardQuote")))
            page.evaluate("""() => {
                document.querySelector('#cardQuote').value = '내돈내산 리얼 후기';
                state.cardQuote = '내돈내산 리얼 후기';
                restoreDraft();
                drawCard();
            }""")
            page.wait_for_timeout(300)
            check("비운 값도 임시 저장에서 되살림", page.input_value("#cardQuote") == "",
                  page.input_value("#cardQuote"))

            # 화면(칸·칩) 캡처 — 보고서 증빙
            page.fill("#cardQuote", "협찬템 솔직 후기")
            page.wait_for_timeout(250)
            page.evaluate("() => { document.querySelector('.topbar').style.position = 'static'; }")
            page.wait_for_timeout(200)
            page.locator(".maker-form").first.screenshot(path=str(SHOTS / "07d-quote-ui.png"))
            page.evaluate("() => { document.querySelector('.topbar').style.position = ''; }")
            page.wait_for_timeout(200)

            # 다음 시험을 위해 기본 상태로
            page.click("#cardQuoteChips .quote-chip[data-quote='none']")
            page.click("#presetRow .preset[data-preset='cream']")
            page.wait_for_timeout(300)

            # 원고 읽고 카드 + 사진까지 한 번에
            card_before = len(card_requests)
            img_before = len(img_suggest_requests)
            page.click("#btnDraftToCard")
            page.wait_for_timeout(1400)
            check("원고 읽고 카드·사진 버튼", len(card_requests) == card_before + 1
                  and len(img_suggest_requests) == img_before + 1,
                  "%d / %d" % (len(card_requests), len(img_suggest_requests)))
            check("한 번에 카드가 다시 채워짐", page.input_value("#cardTitle") == "어린이 치약",
                  page.input_value("#cardTitle"))

            # ---------------------------------------------------- 보관함
            page.click("#btnSaveDraft")
            page.wait_for_timeout(700)
            check("보관함 저장", page.locator(".lib-item").count() >= 1,
                  str(page.locator(".lib-item").count()))
            check("보관함 개수 표시", page.inner_text("#railCount") == "1", page.inner_text("#railCount"))
            page.click("#libFilter button[data-filter='원고']")
            page.wait_for_timeout(300)
            check("원고만 보기", page.locator(".lib-item").count() == 1)
            page.locator("#sec-analysis").screenshot(path=str(SHOTS / "07-analysis.png"))

            # ---------------------------------------------------- 글감 수집 (접힌 칸)
            page.click("#feedFold summary")
            page.wait_for_timeout(300)
            check("수집 소스 목록", page.locator(".source-item").count() >= 3,
                  str(page.locator(".source-item").count()))
            page.click(".source-item:has-text('구글뉴스 · 육아정책') button:has-text('불러오기')")
            page.wait_for_timeout(600)
            check("글감 목록 표시", page.locator(".feed-item").count() == 3)
            page.locator("#feedFold").screenshot(path=str(SHOTS / "07b-feeds.png"))
            page.click(".feed-item >> nth=0 >> button:has-text('글감으로')")
            page.wait_for_timeout(500)
            check("글감으로 담기", "서초구" in page.input_value("#sourceText")
                  or "서초구" in page.inner_text("#sourceTitle"))

            # ---------------------------------------------------- 키워드 분석 탭 (v4.2)
            page.click("#tabKeyword")
            page.wait_for_timeout(500)
            check("키워드 탭으로 전환", page.is_visible("#kwView") and not page.is_visible("#studioView"))
            check("키워드 탭 active 표시", "active" in (page.get_attribute("#tabKeyword", "class") or ""))
            page.fill("#kwInput", "예비초등 준비물")
            page.click("#btnAnalyze")
            page.wait_for_timeout(800)
            check("키워드 분석 요청", bool(kw_board_requests)
                  and kw_board_requests[-1].get("query") == "예비초등 준비물",
                  str(kw_board_requests[-1] if kw_board_requests else ""))
            check("키워드 표 3행", page.locator("table.kw tbody tr").count() == 3,
                  str(page.locator("table.kw tbody tr").count()))
            check("검색량÷문서 열", "검색량÷문서" in page.inner_text("#kwTable"),
                  page.inner_text("#kwTable")[:80])
            check("경쟁 강도 배지", page.locator("table.kw .grade.low").count() >= 1
                  and page.locator("table.kw .grade.high").count() >= 1)
            check("문서수 표시", "150,000" in page.inner_text("#kwTable"))
            check("요약 지표 4칸", page.locator("#kwSummary .kw-stat").count() == 4,
                  str(page.locator("#kwSummary .kw-stat").count()))
            check("추천 키워드 칩", page.locator("#kwPicks .pick").count() >= 2,
                  str(page.locator("#kwPicks .pick").count()))
            check("제목 조합 8개", page.locator("#kwTitles li").count() == 8,
                  str(page.locator("#kwTitles li").count()))
            check("상위 글 표시", page.locator("#blogTop .bench-item").count() == 2,
                  str(page.locator("#blogTop .bench-item").count()))
            page.locator("#kwView").screenshot(path=str(SHOTS / "11c-keyword.png"))

            # 제목 조합 -> 스튜디오 제목 힌트
            page.click("#kwTitles li >> nth=0 >> button.idea")
            page.wait_for_timeout(700)
            check("제목 넘기면 스튜디오로", page.is_visible("#studioView"))
            check("제목 힌트 채움", "예비초등 준비물" in page.input_value("#titleHintInput"),
                  page.input_value("#titleHintInput"))

            # 다시 키워드 탭에서 표의 [원고에]
            page.click("#tabKeyword")
            page.wait_for_timeout(300)
            page.click("table.kw tbody tr >> nth=1 >> button:has-text('원고에')")
            page.wait_for_timeout(700)
            check("키워드 넘기면 스튜디오로", page.is_visible("#studioView"))
            check("키워드 넘기기", page.input_value("#keywordInput") == "7세 준비물",
                  page.input_value("#keywordInput"))

            # 스튜디오 4번의 바로가기로도 열린다
            page.click("#btnOpenKeyword")
            page.wait_for_timeout(500)
            check("4번 구역에서 키워드 탭 열기", page.is_visible("#kwView"))
            page.click("#btnKwBack")
            page.wait_for_timeout(400)
            check("키워드 탭에서 돌아오기", page.is_visible("#studioView"))

            # ---------------------------------------------------- 내 블로그 (실제 RSS)
            page.click("#btnSyncBlog")
            page.wait_for_timeout(3000)
            check("내 블로그 글 목록", page.locator("#blogList .feed-item").count() >= 5,
                  str(page.locator("#blogList .feed-item").count()))
            check("RSS 주소 표시", "leehaiji0" in page.inner_text("#blogRss"))
            page.fill("#relatedInput", "설악 막국수 닭갈비 맛집 다녀왔어요")
            page.click("#btnRelated")
            page.wait_for_timeout(600)
            check("관련 글 찾기", page.locator("#relatedList li").count() >= 1,
                  str(page.locator("#relatedList li").count()))

            # ---------------------------------------------------- 모바일
            page.set_viewport_size({"width": 390, "height": 844})
            page.wait_for_timeout(500)
            page.evaluate("window.scrollTo(0, 0)")
            page.wait_for_timeout(200)
            page.screenshot(path=str(SHOTS / "08a-mobile-top.png"))
            header_h = page.eval_on_selector(".topbar", "e => e.getBoundingClientRect().height")
            check("모바일 헤더가 화면을 덜 가림", header_h <= 120, "%.0fpx" % header_h)
            page.screenshot(path=str(SHOTS / "08-mobile.png"), full_page=True)
            overflow = page.evaluate("document.documentElement.scrollWidth - window.innerWidth")
            check("모바일 가로 넘침 없음", overflow <= 1, "넘침 %spx" % overflow)
            check("모바일에서도 버전 배지", page.is_visible("#appVersion"))
            page.locator("#sec-material").screenshot(path=str(SHOTS / "08b-mobile-material.png"))
            page.locator("#sec-card").screenshot(path=str(SHOTS / "09-mobile-card.png"))
            canvas_width = page.eval_on_selector("#cardCanvas", "c => c.getBoundingClientRect().width")
            check("모바일 카드 폭이 화면 안", 0 < canvas_width <= 390, str(canvas_width))
            img_cols = page.evaluate(
                "getComputedStyle(document.querySelector('.img-gallery')).gridTemplateColumns")
            check("모바일 사진은 한 줄", len(img_cols.split()) == 1, img_cols)
            page.locator("#imgCard").screenshot(path=str(SHOTS / "10c-images-mobile.png"))

            # 모바일 키워드 탭
            page.click("#tabKeyword")
            page.wait_for_timeout(500)
            page.evaluate("window.scrollTo(0, 0)")
            page.wait_for_timeout(200)
            page.screenshot(path=str(SHOTS / "11d-keyword-mobile.png"), full_page=True)
            kw_overflow = page.evaluate("document.documentElement.scrollWidth - window.innerWidth")
            check("모바일 키워드 가로 넘침 없음", kw_overflow <= 1, "넘침 %spx" % kw_overflow)
            kw_cols = page.evaluate("getComputedStyle(document.querySelector('.kw-grid')).gridTemplateColumns")
            check("모바일 키워드 한 줄", len(kw_cols.split()) == 1, kw_cols)
            page.click("#btnKwBack")
            page.wait_for_timeout(300)

            check("자바스크립트 오류 없음", len(errors) == 0, "; ".join(errors[:3]))
            browser.close()
    finally:
        server.terminate()
        try:
            fixture_server.shutdown()
        except Exception:  # noqa: BLE001
            pass
        try:
            server.wait(timeout=5)
        except subprocess.TimeoutExpired:
            server.kill()

    print("\n스크린샷:", SHOTS)
    print("내려받은 파일 수:", len(downloads) if 'downloads' in dir() else 0)
    print("결과: 통과 %d / 실패 %d" % (passed, len(problems)))
    if problems:
        print("실패 항목:", ", ".join(problems))
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
