# -*- coding: utf-8 -*-
"""외부 키 없이 돌릴 수 있는 단위 테스트.

실행: python3 tests/test_units.py
"""
import base64
import io
import json
import os
import sys
import tempfile
import urllib.error
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE))

from modules import (ai_image, api, cardmaker, examples, factcard, feeds, free_images,  # noqa: E402
                     gemini, keywordboard, linklearn, myblog, naver, prompts, scraper, storage, topic)

passed = 0
failed = 0


def check(name, condition, detail=""):
    global passed, failed
    if condition:
        passed += 1
        print("  OK   %-52s %s" % (name, detail))
    else:
        failed += 1
        print("  FAIL %-52s %s" % (name, detail))


RSS_SAMPLE = b"""<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0"><channel><title>test</title>
<item><title>RSS \xea\xb8\x80</title><link>https://a.example/1</link>
<description>&lt;p&gt;\xec\xa0\x9c\xeb\xaa\xa9\xec\x9e\x85\xeb\x8b\x88\xeb\x8b\xa4&lt;/p&gt;</description>
<pubDate>Sat, 21 Nov 2026 10:00:00 +0900</pubDate></item>
</channel></rss>"""

ATOM_SAMPLE = b"""<?xml version="1.0" encoding="utf-8"?>
<feed xmlns="http://www.w3.org/2005/Atom">
<entry><title>Atom title</title><link href="https://b.example/2"/>
<summary>summary text</summary><updated>2026-11-20T10:00:00Z</updated></entry>
</feed>"""

print("== feeds ==")
items = feeds.parse_feed(RSS_SAMPLE)
check("RSS 2.0 파싱", len(items) == 1 and items[0]["link"] == "https://a.example/1",
      items[0]["title"] if items else "")
check("RSS 설명 HTML 제거", items and items[0]["description"] == "제목입니다", items[0]["description"] if items else "")
atom = feeds.parse_feed(ATOM_SAMPLE)
check("Atom 파싱", len(atom) == 1 and atom[0]["link"] == "https://b.example/2", atom[0]["title"] if atom else "")

url1 = feeds.build_pubdata_url("http://openapi.seoul.go.kr:8088/{KEY}/json/culturalEventInfo/1/20/", "KEY%2BX")
check("{KEY} 자리표시자", "KEY%252BX" in url1, url1)
url2 = feeds.build_pubdata_url("http://openapi.seoul.go.kr:8088/OLDKEY/json/culturalEventInfo/1/20/", "NEWKEY")
check("서울 열린데이터 경로형", ":8088/NEWKEY/json/" in url2, url2)
url3 = feeds.build_pubdata_url("https://apis.data.go.kr/1234/service/getList", "ABC", rows=5)
check("data.go.kr 쿼리형", "serviceKey=" in url3 and "numOfRows=5" in url3, url3)
try:
    feeds.build_pubdata_url("http://x", "")
    check("키 없으면 안내", False)
except scraper.FetchError as exc:
    check("키 없으면 안내", "서비스키" in exc.message, exc.message[:40])

print("== 공공데이터 응답 해석 ==")
json_sample = json.dumps({
    "culturalEventInfo": {"row": [
        {"TITLE": "서울 빛초롱 축제", "STRTDATE": "2026-12-01", "PLACE": "광화문광장", "HOMEPAGE": "http://x"},
        {"TITLE": "겨울 나들이", "DATE": "2026-12-10", "PLACE": "서초구"},
    ]}
}).encode("utf-8")
rows = feeds.parse_pubdata(json_sample)
check("서울시 JSON 항목 추출", len(rows) == 2 and rows[0]["title"] == "서울 빛초롱 축제", str(len(rows)))
xml_sample = """<?xml version="1.0" encoding="UTF-8"?>
<response><body><items><item><title>XML 행사</title><addr>서초구</addr></item></items></body></response>""".encode("utf-8")
rows2 = feeds.parse_pubdata(xml_sample)
check("공공데이터 XML 항목 추출", len(rows2) == 1 and rows2[0]["title"] == "XML 행사", str(len(rows2)))

print("== naver ==")
sig = naver.make_signature("secret", "1700000000000", "GET", "/keywordstool")
check("HMAC 서명 생성", len(sig) == 44 and sig.endswith("="), sig[:12] + "...")
sig2 = naver.make_signature("secret", "1700000000001", "GET", "/keywordstool")
check("서명은 입력에 따라 달라짐", sig != sig2)
check("검색량 숫자 변환", naver._num("< 10") == 9 and naver._num("1,230") == 1230 and naver._num(45) == 45)

print("== 스크랩 ==")
check("cp949 본문 해독", scraper.decode_body("한글 테스트".encode("cp949"), "cp949") == "한글 테스트")
check("태그 제거", scraper.strip_tags("<p>가격 <b>12,900원</b></p>") == "가격 12,900원")


class FakeParser(scraper.PageParser):
    pass


parser = scraper.PageParser()
parser.feed("<html><head><title>테스트 상품</title>"
            "<meta property='og:description' content='설명입니다'>"
            "</head><body><script>var x=1</script><p>용량 500ml</p><p>가격 12,900원</p>"
            "<div>성분: 정제수</div><img></body></html>")
parser.close()
check("HTML 제목/메타", " ".join(parser.title_parts).strip() == "테스트 상품" and
      parser.meta.get("og:description") == "설명입니다")
check("본문에 스크립트 미포함", all("var x" not in line for line in parser.lines), str(parser.lines[:3]))
check("가격 추출", scraper._extract_prices("\n".join(parser.lines), "") == ["12,900원"])
check("스펙 단서", any("성분" in s for s in scraper._extract_specs(parser.lines)))

print("== 내 블로그 관련 글 ==")
fake_cache = {"blog_id": "leehaiji0", "fetched_at": "2026-11-29", "posts": [
    {"title": "설악IC 근처 맛집, 설악막국수 춘천닭갈비 본점 내돈내산 후기", "link": "https://blog.naver.com/x/1",
     "description": "닭갈비와 막국수 후기", "date": "2026.11.19"},
    {"title": "바렌 시어버터 풋크림 솔직후기", "link": "https://blog.naver.com/x/2",
     "description": "겨울 발뒤꿈치 각질", "date": "2026.11.21"},
    {"title": "비밸런스 클렌저 후기", "link": "https://blog.naver.com/x/3",
     "description": "모공 세안", "date": "2026.11.20"},
]}
original_cache = myblog.load_cache
myblog.load_cache = lambda: fake_cache
rel = myblog.related("설악 막국수 닭갈비 맛집 다녀왔어요", limit=3)
check("겹치는 글 우선 추천", rel and rel[0]["link"].endswith("/1"), rel[0]["title"][:30] if rel else "없음")
myblog.load_cache = original_cache
try:
    myblog.rss_url("bad id!")
    check("블로그 아이디 검증", False)
except scraper.FetchError:
    check("블로그 아이디 검증", True)

print("== 글 저장 (임시 폴더) ==")
with tempfile.TemporaryDirectory() as tmp:
    storage.DATA_DIR = Path(tmp)
    storage.POSTS_DIR = Path(tmp) / "posts"
    storage.CONFIG_PATH = Path(tmp) / "config.json"
    record = storage.save_post({"kind": "원고", "title": "테스트", "body": "본문", "tags": ["#테스트"]})
    check("저장과 id 생성", record["id"].startswith("p") and (Path(tmp) / "posts").exists(), record["id"])
    loaded = storage.get_post(record["id"])
    check("다시 읽기", loaded["title"] == "테스트")
    listed = storage.list_posts()
    check("목록", len(listed) == 1 and listed[0]["kind"] == "원고")
    check("삭제", storage.delete_post(record["id"]) and not storage.list_posts())
    try:
        storage.get_post("../../etc/passwd")
        check("잘못된 id 차단", False)
    except ValueError:
        check("잘못된 id 차단", True)
    storage.save_config({"gemini_api_key": "AIzaABCDEFGH1234", "blog_id": "leehaiji0"})
    public = storage.public_config()
    check("키 마스킹", public["has_gemini_api_key"] and "AIzaABCDEFGH1234" not in json.dumps(public),
          public["gemini_api_key_masked"])
    # 설정 파일이 실제로 생겼는지
    check("설정 파일 저장", (Path(tmp) / "config.json").exists())

print("== 원고 프롬프트 ==")
prompt = prompts.build_generate_prompt(
    post_type="review", memo="일곱 살이 쓰기엔 뚜껑이 뻑뻑했어요.", title_hint="어린이 치약",
    material="용량 100그램, 가격 8,900원, 불소 1,000ppm", summary={"one_line": "무난한 어린이 치약"},
    factline=True, chem_view=True, keyword="7세 치약",
    related=[{"title": "예전 치약 후기", "link": "https://blog.naver.com/x/9"}],
    tone_samples=[{"title": "풋크림 후기", "description": "날이 추워지면 발뒤꿈치가 갈라져요"}])
check("팩폭 요약 3줄 형식 포함", "[소소의 3줄 팩폭 요약]" in prompt and "내 지갑 재구매 의사" in prompt)
check("금지 규칙 포함", "이모지" in prompt and "영어 단어" in prompt)
check("키워드/내부링크/말투 반영", "7세 치약" in prompt and "예전 치약 후기" in prompt and "풋크림 후기" in prompt)
check("화공과 지시", "화공과 전공자" in prompt)
prompt2 = prompts.build_generate_prompt(
    post_type="parenting", memo="", title_hint="", material="", summary={},
    factline=False, chem_view=False)
check("팩폭 끄면 미포함", "[소소의 3줄 팩폭 요약]" not in prompt2)

print("== 원고 파싱 (제미나이 응답 흉내) ==")
with tempfile.TemporaryDirectory() as tmp:
    storage.DATA_DIR = Path(tmp)
    storage.POSTS_DIR = Path(tmp) / "posts"
    storage.CONFIG_PATH = Path(tmp) / "config.json"
    storage.ensure_dirs()
    storage.save_config({"gemini_api_key": "AIzaFAKE1234567890"})
    fake_result = {
        "titles": ["제목1", "제목2", "제목3", "제목4", "제목5"],
        "body": "첫 문장이에요.\\n\\n둘째 문장이에요.\\n\n[사진 자리: 욕실 선반]",
        "factcheck": ["불소 함량 확인"],
        "tags": ["#치약", "치약", "#7세", "# ", "#영어tag", "#a", "#b", "#c", "#d", "#e", "#f", "#g"],
        "internal_links": [
            {"title": "가짜", "link": "https://evil.example/x", "where": "아무데나"},
            {"title": "예전 글", "link": "https://blog.naver.com/leehaiji0/1", "where": "마무리"},
        ],
    }
    original_generate = gemini.generate_json
    original_related = myblog.related
    original_cache = myblog.load_cache
    myblog.load_cache = lambda: {"posts": [{"title": "t", "description": "d"}]}
    myblog.related = lambda text, limit=3: [
        {"title": "예전 글", "link": "https://blog.naver.com/leehaiji0/1", "description": "d"}]
    gemini.generate_json = lambda *a, **k: fake_result
    status, payload = api.handle("POST", "/api/generate", {}, json.dumps({
        "type": "review", "memo": "메모", "material": "글감", "keyword": "치약",
    }).encode("utf-8"))
    result = payload.get("result", {})
    check("원고 생성 응답", status == 200 and payload.get("ok"), str(status))
    check("태그 정리(중복/빈값 제거, 10개)", len(result.get("tags", [])) == 10 and
          all(t.startswith("#") for t in result.get("tags", [])), str(result.get("tags")))
    check("줄바꿈 문자 정리", "\\n" not in result.get("body", "").replace("\n", ""), repr(result.get("body", "")[:20]))
    check("없는 링크는 버림", len(result.get("internal_links", [])) == 1 and
          result["internal_links"][0]["link"].endswith("/1"))
    gemini.generate_json = original_generate
    myblog.related = original_related
    myblog.load_cache = original_cache

print("== 사진 멀티모달 요청 (제미나이 payload) ==")
PNG_1PX = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==")
PNG_B64 = base64.b64encode(PNG_1PX).decode("ascii")

parts = gemini.build_parts("프롬프트", [{"mime_type": "image/jpeg", "data": PNG_B64}])
check("텍스트 파트 + 사진 파트", len(parts) == 2 and parts[0]["text"] == "프롬프트")
check("inline_data 형식", parts[1].get("inline_data", {}).get("mime_type") == "image/jpeg" and
      parts[1]["inline_data"]["data"] == PNG_B64)
check("이상한 사진은 빠짐", len(gemini.build_parts("p", [{"mime_type": "image/gif", "data": "xx"},
      {"mime_type": "image/png", "data": ""}, "문자열"])) == 1)
capped = gemini.build_parts("p", [{"mime_type": "image/png", "data": PNG_B64}] * 14)
check("사진은 10장까지만", len(capped) == 11, str(len(capped)))


class FakeHTTPResponse:
    def __init__(self, payload: dict):
        self._raw = json.dumps(payload).encode("utf-8")

    def read(self) -> bytes:
        return self._raw

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


captured = {}


def fake_urlopen(req, timeout=0):
    captured["url"] = req.full_url
    captured["body"] = json.loads(req.data.decode("utf-8"))
    return FakeHTTPResponse({
        "candidates": [{
            "content": {"parts": [{"text": "{\"ok\": 1}"}]},
            "finishReason": "STOP",
            "groundingMetadata": {"groundingChunks": [
                {"web": {"uri": "https://example.com/a", "title": "예시 문서"}}]},
        }]
    })


original_urlopen = gemini.urllib.request.urlopen
gemini.urllib.request.urlopen = fake_urlopen
try:
    out = gemini.generate("AIzaFAKE", "gemini-2.5-flash", "사진을 보고 써라", json_mode=True,
                          images=[{"mime_type": "image/jpeg", "data": PNG_B64}],
                          tools=[{"google_search": {}}])
finally:
    gemini.urllib.request.urlopen = original_urlopen
sent_parts = captured["body"]["contents"][0]["parts"]
check("generate 요청에 사진 포함", len(sent_parts) == 2 and
      sent_parts[1]["inline_data"]["data"] == PNG_B64)
check("구글 검색 tool 전달", captured["body"].get("tools") == [{"google_search": {}}])
check("그라운딩 출처 읽기", gemini.last_sources() and
      gemini.last_sources()[0]["uri"] == "https://example.com/a", str(gemini.last_sources())[:60])
check("응답 텍스트", out.startswith("{"))

print("== 사진 검사 (서버) ==")
images, notes, skipped = api._normalize_images([
    {"mime_type": "image/jpg", "data": "data:image/jpeg;base64," + PNG_B64, "caption": "욕실 선반"},
    {"mime_type": "image/png", "data": PNG_B64},
    {"mime_type": "image/gif", "data": PNG_B64},
    {"mime_type": "image/png", "data": "짧음"},
    "문자열",
])
check("사진 검사/설명 보관", len(images) == 2 and notes[0]["caption"] == "욕실 선반", str(len(images)))
check("jpg 는 jpeg 로 통일", images[0]["mime_type"] == "image/jpeg" and images[1]["mime_type"] == "image/png")
check("dataURL 앞부분 제거", not images[0]["data"].startswith("data:"))
check("못 쓰는 사진 수 세기", skipped == 3, str(skipped))
many = api._normalize_images([{"mime_type": "image/png", "data": PNG_B64}] * 12)
check("사진 10장 제한", len(many[0]) == 10 and many[2] == 2, str(len(many[0])))
original_limit = api.MAX_IMAGE_BYTES
api.MAX_IMAGE_BYTES = 10
try:
    big = api._normalize_images([{"mime_type": "image/png", "data": PNG_B64}])
finally:
    api.MAX_IMAGE_BYTES = original_limit
check("너무 큰 사진 거름", big[0] == [] and big[2] == 1)
check("사진 없으면 빈 목록", api._normalize_images(None) == ([], [], 0))

print("== 원고 프롬프트 (사진) ==")
photo_prompt = prompts.build_generate_prompt(
    post_type="review", memo="", title_hint="", material="", summary={},
    factline=True, chem_view=False,
    photos=[{"index": 1, "caption": "욕실 선반에 올려둔 모습"}, {"index": 2, "caption": ""}])
check("사진 보고 쓰기 지시", "[내가 올린 사진" in photo_prompt and "inline" not in photo_prompt)
check("사진 설명 반영", "욕실 선반에 올려둔 모습" in photo_prompt)
check("사진 번호 자리 지시", "[사진 1:" in photo_prompt and "[사진 2:" in photo_prompt)
check("사진 있을 때 4~6곳 지시는 빠짐", "사진 자리 안내를 4~6곳" not in photo_prompt)
no_photo_prompt = prompts.build_generate_prompt(
    post_type="review", memo="", title_hint="", material="", summary={},
    factline=True, chem_view=False)
check("사진 없을 때 기존 지시 유지", "사진 자리 안내를 4~6곳" in no_photo_prompt)

print("== 이름만으로 글감 ==")
no_key_cfg = {"gemini_api_key": "", "naver_client_id": "", "naver_client_secret": ""}
only_name = topic.search("아이원케어 데이워시 160밀리리터", no_key_cfg)
check("키 없으면 이름을 제목으로", only_name["mode"] == "name" and
      only_name["source"]["title"] == "아이원케어 데이워시 160밀리리터", only_name["mode"])
check("키 없어도 오류 아님 + 안내", "2단계" in only_name["message"] and only_name["source"]["chars"] > 20)
check("이름 정리", topic.clean_name("  서초구   예비초등 준비물 ") == "서초구 예비초등 준비물")
check("링크는 이름 칸에서 구분", topic.is_url("https://a.b/c") and not topic.is_url("아이원케어 데이워시"))
try:
    topic.search("   ", no_key_cfg)
    check("빈 이름 거절", False)
except ValueError:
    check("빈 이름 거절", True)
try:
    topic.search("https://shop.example/1", no_key_cfg)
    check("이름 칸의 링크 안내", False)
except ValueError as exc:
    check("이름 칸의 링크 안내", "링크" in str(exc), str(exc)[:40])

print("== 이름 + 제미나이 정리 ==")
RESEARCH = {
    "one_line": "아이 손 씻기용으로 나온 약산성 데이워시",
    "key_points": ["160밀리리터", "아이 전용", "거품 적음"],
    "specs": ["약산성", "향료 함유"],
    "prices": ["9,900원~12,900원 (온라인몰 기준)"],
    "cautions": ["성분표 확인 필요"],
    "facts": ["제조일자와 사용기한 확인"],
    "keywords": ["아이데이워시", "어린이 핸드워시"],
}
original_generate_json = gemini.generate
original_sources = gemini.last_sources
gemini.last_sources = lambda: [{"uri": "https://example.com/daily", "title": "제품 소개"}]
gemini.generate = lambda *a, **k: json.dumps(RESEARCH, ensure_ascii=False)
with tempfile.TemporaryDirectory() as tmp:
    storage.DATA_DIR = Path(tmp)
    storage.POSTS_DIR = Path(tmp) / "posts"
    storage.CONFIG_PATH = Path(tmp) / "config.json"
    gemini_cfg = {"gemini_api_key": "AIzaFAKE", "model": "gemini-2.5-flash",
                  "naver_client_id": "", "naver_client_secret": ""}
    found = topic.search("아이원케어 데이워시 160밀리리터", gemini_cfg)
    check("제미나이 모드", found["mode"] == "gemini" and found["used"]["gemini"], found["mode"])
    body = found["source"]["text"]
    check("핵심 정보/성분·스펙/가격대 채움",
          "[핵심 정보]" in body and "[성분·스펙]" in body and "9,900원" in body)
    check("팩트체크 포인트", "[팩트체크 포인트]" in body and "제조일자" in body)
    check("출처 표시", "https://example.com/daily" in body)
    check("가격 칩", found["source"]["prices"] == ["9,900원~12,900원 (온라인몰 기준)"])
    check("검색어 제안", found["source"]["keywords"][0] == "아이데이워시")

    # 그라운딩을 막는 모델이면 도구 없이 다시 시도
    calls = []

    def flaky_generate(*args, **kwargs):
        calls.append(bool(kwargs.get("tools")))
        if kwargs.get("tools"):
            raise gemini.GeminiError("이 모델은 google_search 도구를 쓸 수 없어요.", 400)
        return json.dumps(RESEARCH, ensure_ascii=False)

    gemini.generate = flaky_generate
    retried = topic.search("아이원케어 데이워시", gemini_cfg)
    check("그라운딩 실패하면 도구 없이 재시도", calls == [True, False] and retried["mode"] == "gemini",
          str(calls))

    # 제미나이 오류는 글감을 막지 않고 안내만 남긴다
    def broken_generate(*args, **kwargs):
        raise gemini.GeminiError("무료 사용 한도를 넘었어요.", 429)

    gemini.generate = broken_generate
    broken = topic.search("서초구 예비초등 준비물", gemini_cfg)
    check("제미나이 실패해도 이름 글감", broken["source"]["title"] == "서초구 예비초등 준비물" and
          broken["source"].get("warning"), broken["mode"])

    # 네이버 단서만으로도 글감이 된다
    original_blog = naver.blog_search
    original_shop = naver.shop_search
    original_web = naver.web_search
    naver.blog_search = lambda cid, cs, q, display=5, key_type="auto": {"items": [
        {"title": "아이 데이워시 후기", "link": "https://blog.naver.com/x/1", "description": "d",
         "blogger": "소소맘", "date": "2026.11.20"}], "count": 1}
    naver.shop_search = lambda cid, cs, q, display=5, key_type="auto": {"items": [
        {"title": "아이원케어 데이워시 160밀리리터", "link": "https://shop.example/1", "price": 9900,
         "mall": "브랜드몰"}], "count": 1, "price_min": 9900, "price_max": 12900}
    naver.web_search = lambda cid, cs, q, display=5, key_type="auto": {"items": [], "count": 0}
    gemini.generate = original_generate_json
    try:
        naver_only = topic.search("아이원케어 데이워시", {
            "gemini_api_key": "", "naver_client_id": "cid", "naver_client_secret": "sec"})
    finally:
        naver.blog_search = original_blog
        naver.shop_search = original_shop
        naver.web_search = original_web
    check("네이버 단서만으로 글감", naver_only["mode"] == "naver" and
          "[네이버 블로그 단서]" in naver_only["source"]["text"], naver_only["mode"])
    check("네이버 쇼핑 가격대", "9,900원 ~ 12,900원" in naver_only["source"]["text"] and
          naver_only["source"]["prices"], str(naver_only["source"]["prices"]))

    # API 라우트: 이름만 넣어도 200
    status, payload = api.handle("POST", "/api/topic-search", {},
                                 json.dumps({"name": "서초구 예비초등 준비물"}).encode("utf-8"))
    check("POST /api/topic-search 이름", status == 200 and payload["ok"] and
          payload["source"]["title"] == "서초구 예비초등 준비물", str(status))
    status, payload = api.handle("POST", "/api/topic-search", {}, b"{}")
    check("POST /api/topic-search 빈 이름", status == 400 and "이름" in payload.get("error", ""), str(status))
gemini.generate = original_generate_json
gemini.last_sources = original_sources

print("== 원고 생성에 사진 전달 ==")
with tempfile.TemporaryDirectory() as tmp:
    storage.DATA_DIR = Path(tmp)
    storage.POSTS_DIR = Path(tmp) / "posts"
    storage.CONFIG_PATH = Path(tmp) / "config.json"
    storage.ensure_dirs()
    storage.save_config({"gemini_api_key": "AIzaFAKE1234567890"})
    seen = {}

    def capture_generate(api_key, model, prompt, **kwargs):
        if "prompt" not in seen:
            seen["prompt"] = prompt
            seen["images"] = kwargs.get("images") or []
        return {"titles": ["사진으로 쓴 후기"], "body": "본문이에요.\n\n[사진 1: 세면대 위]\n\n끝.",
                "factcheck": [], "tags": ["#사진후기"], "internal_links": []}

    original_generate = gemini.generate_json
    original_related = myblog.related
    original_cache = myblog.load_cache
    myblog.load_cache = lambda: {"posts": []}
    myblog.related = lambda text, limit=3: []
    gemini.generate_json = capture_generate
    try:
        status, payload = api.handle("POST", "/api/generate", {}, json.dumps({
            "type": "review", "memo": "직접 써 봤어요", "images": [
                {"mime_type": "image/jpeg", "data": PNG_B64, "caption": "아이 손에 쥔 모습"}],
        }).encode("utf-8"))
    finally:
        gemini.generate_json = original_generate
        myblog.related = original_related
        myblog.load_cache = original_cache
    check("사진 있는 원고 생성", status == 200 and payload["ok"], str(status))
    check("사진이 요청에 실림", len(seen.get("images") or []) == 1 and
          seen["images"][0]["mime_type"] == "image/jpeg")
    check("프롬프트에 사진 지시와 설명", "[내가 올린 사진" in seen.get("prompt", "") and
          "아이 손에 쥔 모습" in seen.get("prompt", ""))
    check("사진 장수 응답", payload["meta"]["photos"] == 1, str(payload["meta"]))

print("== 네이버 검색 키 종류 (NAVER API HUB / 구 개발자센터) ==")
url, headers = naver.build_request("blog", "hub", "HUB_ID", "HUB_SECRET", "아이 치약", 5)
check("HUB 블로그 주소", url.startswith("https://naverapihub.apigw.ntruss.com/search/v1/blog?")
      and "format=json" in url, url[:80])
check("HUB 헤더", headers.get("X-NCP-APIGW-API-KEY-ID") == "HUB_ID"
      and headers.get("X-NCP-APIGW-API-KEY") == "HUB_SECRET"
      and "X-Naver-Client-Id" not in headers, str(sorted(headers)))
url, _ = naver.build_request("web", "hub", "id", "sec", "서초구", 3)
check("HUB 웹문서 경로", "/search/v1/webkr?" in url, url[:70])
url, headers = naver.build_request("blog", "legacy", "L_ID", "L_SEC", "아이 치약", 5)
check("구 개발자센터 블로그 주소",
      url.startswith("https://openapi.naver.com/v1/search/blog.json?"), url[:80])
check("구 개발자센터 헤더", headers.get("X-Naver-Client-Id") == "L_ID"
      and headers.get("X-Naver-Client-Secret") == "L_SEC"
      and "X-NCP-APIGW-API-KEY-ID" not in headers, str(sorted(headers)))
check("키 종류 정리", naver.normalize_key_type("HUB") == "hub"
      and naver.normalize_key_type("??") == "auto" and naver.normalize_key_type(None) == "auto")
naver.reset_endpoint_cache()
check("자동은 HUB 먼저", naver.endpoint_order("blog", "auto") == ["hub", "legacy"],
      str(naver.endpoint_order("blog", "auto")))
check("쇼핑은 구 개발자센터만", naver.endpoint_order("shop", "auto") == ["legacy"]
      and naver.endpoint_order("shop", "hub") == [], str(naver.endpoint_order("shop", "auto")))

BLOG_JSON = json.dumps({"total": 2, "items": [
    {"title": "<b>아이</b> 치약 후기", "link": "https://blog.naver.com/x/1", "description": "d",
     "bloggername": "소소맘", "postdate": "2026-11-20"}]}).encode("utf-8")
SHOP_JSON = json.dumps({"total": 1, "items": [
    {"title": "아이원케어 데이워시", "link": "https://shop.example/1", "lprice": "9900",
     "mallName": "브랜드몰"}]}).encode("utf-8")

original_http_get = scraper.http_get
calls = []


def fake_http_get(url, timeout=15, extra_headers=None):
    calls.append(url)
    if "naverapihub" in url:
        raise scraper.FetchError("인증 실패", 401)
    return url, BLOG_JSON, "utf-8"


naver.reset_endpoint_cache()
scraper.http_get = fake_http_get
try:
    data = naver.blog_search("ID", "SEC", "아이 치약", display=3)
    first_calls = len(calls)
    again = naver.blog_search("ID", "SEC", "아이 치약", display=3)
    second_calls = len(calls) - first_calls
finally:
    scraper.http_get = original_http_get
    naver.reset_endpoint_cache()
check("HUB 401이면 구 개발자센터로 폴백", data.get("endpoint") == "legacy" and data["count"] == 1,
      str(data.get("endpoint")))
check("폴백 결과 표시", data.get("endpoint_label") == "구 개발자센터")
check("성공한 곳을 기억", first_calls == 2 and second_calls == 1,
      "%d / %d" % (first_calls, second_calls))
check("폴백해도 두 번째는 정상", again["count"] == 1)

hub_calls = []


def fake_http_get_hub(url, timeout=15, extra_headers=None):
    hub_calls.append(url)
    if "naverapihub" in url:
        return url, BLOG_JSON, "utf-8"
    raise scraper.FetchError("인증 실패", 401)


naver.reset_endpoint_cache()
scraper.http_get = fake_http_get_hub
try:
    hub_data = naver.blog_search("ID", "SEC", "아이 치약")
finally:
    scraper.http_get = original_http_get
    naver.reset_endpoint_cache()
check("HUB 키면 한 번에 연결", hub_data.get("endpoint") == "hub" and len(hub_calls) == 1,
      "%s / %d회" % (hub_data.get("endpoint"), len(hub_calls)))

fixed_calls = []


def fake_http_401(url, timeout=15, extra_headers=None):
    fixed_calls.append(url)
    raise scraper.FetchError("인증 실패", 401)


scraper.http_get = fake_http_401
try:
    try:
        naver.blog_search("ID", "SEC", "아이 치약", key_type="legacy")
        check("키 종류를 고정하면 그곳만", False)
    except scraper.FetchError as exc:
        check("키 종류를 고정하면 그곳만", len(fixed_calls) == 1 and "구 개발자센터" in exc.message,
              "%d회 / %s" % (len(fixed_calls), exc.message[:40]))
    fixed_calls.clear()
    try:
        naver.blog_search("ID", "SEC", "아이 치약")
        check("둘 다 실패하면 안내", False)
    except scraper.FetchError as exc:
        check("둘 다 실패하면 안내", "NAVER API HUB" in exc.message and "2026년 7월" in exc.message,
              exc.message[:70])
    check("둘 다 시도함", len(fixed_calls) == 2, str(len(fixed_calls)))
    fixed_calls.clear()
    try:
        naver.shop_search("ID", "SEC", "데이워시", key_type="hub")
        check("HUB 쇼핑 검색은 없음", False)
    except scraper.FetchError as exc:
        check("HUB 쇼핑 검색은 없음", "쇼핑 상품 검색이 없어요" in exc.message and not fixed_calls,
              exc.message[:50])
finally:
    scraper.http_get = original_http_get

shop_calls = []


def fake_http_shop(url, timeout=15, extra_headers=None):
    shop_calls.append(url)
    return url, SHOP_JSON, "utf-8"


naver.reset_endpoint_cache()
scraper.http_get = fake_http_shop
try:
    shop = naver.shop_search("ID", "SEC", "데이워시")
finally:
    scraper.http_get = original_http_get
    naver.reset_endpoint_cache()
check("쇼핑은 개발자센터로만 호출", shop["endpoint"] == "legacy" and len(shop_calls) == 1
      and "/shop.json" in shop_calls[0], "%s / %s" % (shop["endpoint"], shop_calls[:1]))
check("쇼핑 가격대", shop["price_min"] == 9900 and shop["count"] == 1)

print("== 네이버 키 종류 설정 ==")
with tempfile.TemporaryDirectory() as tmp:
    storage.DATA_DIR = Path(tmp)
    storage.POSTS_DIR = Path(tmp) / "posts"
    storage.CONFIG_PATH = Path(tmp) / "config.json"
    check("기본값은 자동", storage.load_config()["naver_key_type"] == "auto"
          and storage.public_config()["naver_key_type"] == "auto")
    storage.save_config({"naver_key_type": "hub"})
    check("HUB로 저장", storage.public_config()["naver_key_type"] == "hub")
    storage.save_config({"naver_key_type": "legacy"})
    check("개발자센터로 저장", storage.load_config()["naver_key_type"] == "legacy")
    storage.save_config({"naver_key_type": "이상한값"})
    check("이상한 값은 무시", storage.load_config()["naver_key_type"] == "legacy")
    status, payload = api.handle("POST", "/api/config", {},
                                json.dumps({"naver_key_type": "hub"}).encode("utf-8"))
    check("POST /api/config 키 종류", status == 200 and payload["config"]["naver_key_type"] == "hub",
          str(status))
    status, payload = api.handle("POST", "/api/config", {},
                                 json.dumps({"naver_key_type": "??"}).encode("utf-8"))
    check("이상한 키 종류는 그대로", payload["config"]["naver_key_type"] == "hub",
          payload["config"]["naver_key_type"])
    original_blog = naver.blog_search
    naver.blog_search = lambda cid, cs, q, display=5, key_type="auto": {
        "items": [{"title": "t"}], "count": 1, "endpoint": "hub", "endpoint_label": "NAVER API HUB",
        "key_type": key_type}
    try:
        status, payload = api.handle("POST", "/api/config/test", {},
                                     json.dumps({"service": "naver"}).encode("utf-8"))
    finally:
        naver.blog_search = original_blog
    check("연결 테스트에 쓴 곳 표시", "NAVER API HUB" in payload.get("message", "")
          and payload.get("detail", {}).get("endpoint") == "hub",
          payload.get("message", "")[:50])

print("== 제미나이 모델 최신화 (v3.0) ==")
ids = [m["id"] for m in gemini.MODELS]
check("기본 모델은 3.5 플래시 라이트", gemini.DEFAULT_MODEL == "gemini-3.5-flash-lite"
      and ids[0] == "gemini-3.5-flash-lite" and storage.DEFAULT_MODEL == gemini.DEFAULT_MODEL,
      gemini.DEFAULT_MODEL)
check("선택지에 3.8·3.6 플래시", "gemini-3.8-flash" in ids and "gemini-3.6-flash" in ids, str(ids))
check("예전 키용 2.5 는 아래에 유지", "gemini-2.5-flash-lite" in ids and "gemini-2.5-flash" in ids,
      str(ids[-2:]))
check("예전 모델 이름 정리",
      gemini.normalize_model("gemini-2.5-pro") == "gemini-3.8-flash"
      and gemini.normalize_model("gemini-2.0-flash") == "gemini-3.5-flash-lite"
      and gemini.normalize_model("gemini-3.7-flash") == "gemini-3.8-flash"
      and gemini.normalize_model("이상한모델") == gemini.DEFAULT_MODEL
      and gemini.normalize_model("") == gemini.DEFAULT_MODEL
      and gemini.normalize_model("gemini-2.5-flash-lite") == "gemini-2.5-flash-lite")
check("추천 모델은 최신 라이트", gemini.recommend_model([
    "gemini-2.5-flash", "gemini-3.1-flash-lite", "gemini-3.5-flash-lite",
    "gemini-3.8-flash", "gemini-3.5-flash-lite-tts"]) == "gemini-3.5-flash-lite",
    gemini.recommend_model(["gemini-3.1-flash-lite", "gemini-3.5-flash-lite"]))
check("라이트 없으면 최신 플래시",
      gemini.recommend_model(["gemini-3.6-flash", "gemini-3.8-flash"]) == "gemini-3.8-flash"
      and gemini.recommend_model(["gemini-3.1-flash-lite", "gemini-3.5-flash-lite"])
      == "gemini-3.5-flash-lite")
check("플래시 없으면 프로", gemini.recommend_model(["gemini-2.5-pro"]) == "gemini-2.5-pro")
check("쓸 모델이 없으면 빈 값", gemini.recommend_model([]) == "" and gemini.recommend_model(None) == "")


def _payload_for(model, **kwargs):
    """generate 한 번을 가짜로 보내 요청 JSON 을 들여다본다."""
    captured.clear()
    original = gemini.urllib.request.urlopen
    gemini.urllib.request.urlopen = fake_urlopen
    try:
        gemini.generate("AIzaFAKE", model, "써라", **kwargs)
    finally:
        gemini.urllib.request.urlopen = original
    return captured["url"], captured["body"]


url_new, body_new = _payload_for("gemini-3.5-flash-lite", json_mode=True, max_tokens=4096,
                                 images=[{"mime_type": "image/jpeg", "data": PNG_B64}])
new_cfg = body_new["generationConfig"]
check("3.5 라이트 주소", "gemini-3.5-flash-lite:generateContent" in url_new, url_new[-60:])
check("3.x 에는 temperature/topP 를 보내지 않음",
      "temperature" not in new_cfg and "topP" not in new_cfg, str(sorted(new_cfg)))
check("3.x 사고 설정은 thinkingLevel low", new_cfg.get("thinkingConfig") == {"thinkingLevel": "low"},
      str(new_cfg.get("thinkingConfig")))
check("3.x 출력 한도 넉넉히", new_cfg["maxOutputTokens"] == gemini.MIN_OUTPUT_TOKENS_THINKING,
      str(new_cfg["maxOutputTokens"]))
check("사진은 그대로 전달", len(body_new["contents"][0]["parts"]) == 2
      and body_new["contents"][0]["parts"][1]["inline_data"]["data"] == PNG_B64)
check("JSON 모드 유지", new_cfg.get("responseMimeType") == "application/json")

_, body_25 = _payload_for("gemini-2.5-flash", json_mode=False, max_tokens=4096)
cfg_25 = body_25["generationConfig"]
check("2.5 는 temperature 유지", cfg_25.get("temperature") == 0.9 and cfg_25.get("topP") == 0.95,
      str(sorted(cfg_25)))
check("2.5 는 thinkingBudget 0", cfg_25.get("thinkingConfig") == {"thinkingBudget": 0},
      str(cfg_25.get("thinkingConfig")))
check("2.5 는 출력 한도 그대로", cfg_25["maxOutputTokens"] == 4096, str(cfg_25["maxOutputTokens"]))

_, body_lite = _payload_for("gemini-2.5-flash-lite", max_tokens=2048)
check("2.5 라이트도 thinkingBudget 0",
      body_lite["generationConfig"].get("thinkingConfig") == {"thinkingBudget": 0})

url_pro, body_pro = _payload_for("gemini-2.5-pro", max_tokens=2048)
check("2.5 프로는 3.8 플래시로 보냄", "gemini-3.8-flash:generateContent" in url_pro
      and "thinkingConfig" in body_pro["generationConfig"], url_pro[-44:])
check("2.5 프로 출력 한도 넉넉히", body_pro["generationConfig"]["maxOutputTokens"]
      == gemini.MIN_OUTPUT_TOKENS_THINKING)

_, body_38 = _payload_for("gemini-3.8-flash", max_tokens=2048)
check("3.8 은 minimal 대신 low", body_38["generationConfig"].get("thinkingConfig")
      == {"thinkingLevel": "low"} and "temperature" not in body_38["generationConfig"])

check("사고 설정은 모델 세대별로", gemini.thinking_config("gemini-3.8-flash") == {"thinkingLevel": "low"}
      and gemini.thinking_config("gemini-2.5-flash") == {"thinkingBudget": 0}
      and gemini.thinking_config("gemini-2.5-pro") is None
      and gemini.thinking_config("gemini-3.5-flash-lite", enabled=False) is None)

print("== 404 면 다른 모델로 폴백 ==")


def _http_error(url, code, message, status):
    return urllib.error.HTTPError(url, code, message, {},
                                  io.BytesIO(json.dumps({"error": {"code": code,
                                                                  "message": message,
                                                                  "status": status}}).encode("utf-8")))


fallback_calls = []


def urlopen_old_404(req, timeout=0):
    fallback_calls.append(req.full_url)
    if "gemini-2.5-flash" in req.full_url:
        raise _http_error(req.full_url, 404,
                          "models/gemini-2.5-flash is not found for API version v1beta", "NOT_FOUND")
    return FakeHTTPResponse({"candidates": [{"content": {"parts": [{"text": "폴백 원고"}]},
                                              "finishReason": "STOP"}]})


gemini.clear_last_model()
gemini.urllib.request.urlopen = urlopen_old_404
try:
    fallback_text = gemini.generate("AIzaFAKE", "gemini-2.5-flash", "써라")
finally:
    gemini.urllib.request.urlopen = original_urlopen
check("404 면 3.5 라이트로 재시도", fallback_text == "폴백 원고" and len(fallback_calls) == 2
      and "gemini-3.5-flash-lite" in fallback_calls[-1],
      "%d회 / %s" % (len(fallback_calls), fallback_calls[-1][-40:]))
check("실제로 쓴 모델을 남김", gemini.last_model() == "gemini-3.5-flash-lite", gemini.last_model())

all404_calls = []


def urlopen_all_404(req, timeout=0):
    all404_calls.append(req.full_url)
    raise _http_error(req.full_url, 404, "model is not found", "NOT_FOUND")


gemini.urllib.request.urlopen = urlopen_all_404
try:
    gemini.generate("AIzaFAKE", "gemini-2.0-flash", "써라")
    check("둘 다 404 면 오류", False)
except gemini.GeminiError as exc:
    # 2.0 은 보내기 전에 3.5 라이트로 바꾸므로 3.5 라이트 -> 3.8 플래시 두 번을 시도한다.
    check("둘 다 404 면 마지막 모델까지 시도 후 오류", exc.status == 404 and len(all404_calls) == 2
          and "gemini-3.8-flash" in all404_calls[-1],
          "%d회 / %s" % (len(all404_calls), exc.message[:30]))
finally:
    gemini.urllib.request.urlopen = original_urlopen

rate_calls = []


def urlopen_429(req, timeout=0):
    rate_calls.append(req.full_url)
    raise _http_error(req.full_url, 429, "Resource has been exhausted", "RESOURCE_EXHAUSTED")


gemini.urllib.request.urlopen = urlopen_429
try:
    gemini.generate("AIzaFAKE", "gemini-3.5-flash-lite", "써라")
    check("한도 초과는 폴백하지 않음", False)
except gemini.GeminiError as exc:
    check("한도 초과는 폴백하지 않음", exc.status == 429 and len(rate_calls) == 1,
          "%d회 / %s" % (len(rate_calls), exc.message[:24]))
finally:
    gemini.urllib.request.urlopen = original_urlopen

thinking_calls = []


def urlopen_reject_thinking(req, timeout=0):
    thinking_calls.append(json.loads(req.data.decode("utf-8")))
    if "thinkingConfig" in thinking_calls[-1]["generationConfig"]:
        raise _http_error(req.full_url, 400,
                          'Invalid JSON payload received. Unknown name "thinkingLevel"',
                          "INVALID_ARGUMENT")
    return FakeHTTPResponse({"candidates": [{"content": {"parts": [{"text": "사고 없이"}]},
                                              "finishReason": "STOP"}]})


gemini.urllib.request.urlopen = urlopen_reject_thinking
try:
    no_think_text = gemini.generate("AIzaFAKE", "gemini-3.5-flash-lite", "써라")
finally:
    gemini.urllib.request.urlopen = original_urlopen
check("사고 설정을 모르면 빼고 다시 시도", no_think_text == "사고 없이" and len(thinking_calls) == 2
      and "thinkingConfig" in thinking_calls[0]["generationConfig"]
      and "thinkingConfig" not in thinking_calls[1]["generationConfig"], str(len(thinking_calls)))

original_model_names = gemini.model_names
# 새 키 기준: 2.5 는 목록에 없다.
names = ["gemini-3.5-flash-lite", "gemini-3.8-flash", "gemini-2.5-flash-lite"]
gemini.model_names = lambda key, timeout=20: names
try:
    missing = gemini.test_connection("AIzaFAKE", "gemini-2.5-flash")
    check("연결 확인: 없는 모델은 추천", missing["available"] is False
          and missing["recommended"] == "gemini-3.5-flash-lite"
          and "gemini-3.5-flash-lite" in missing["message"], missing["message"][:70])
    fine = gemini.test_connection("AIzaFAKE", "gemini-3.8-flash")
    check("연결 확인: 쓸 수 있는 모델", fine["available"] is True
          and [m["id"] for m in fine["catalog"]] == names,
          str([m["id"] for m in fine["catalog"]]))
    gemini.model_names = lambda key, timeout=20: []
    empty = gemini.test_connection("AIzaFAKE", "")
    check("연결 확인: 쓸 모델이 없을 때", empty["available"] is False and empty["recommended"] == ""
          and "모델이 없어요" in empty["message"], empty["message"][:40])
finally:
    gemini.model_names = original_model_names

print("== 예전 설정(2.5) 옮기기 ==")
with tempfile.TemporaryDirectory() as tmp:
    storage.DATA_DIR = Path(tmp)
    storage.POSTS_DIR = Path(tmp) / "posts"
    storage.CONFIG_PATH = Path(tmp) / "config.json"
    storage.ensure_dirs()
    storage.CONFIG_PATH.write_text(json.dumps({
        "gemini_api_key": "AIzaOLDKEY1234567890", "model": "gemini-2.5-flash",
        "blog_id": "leehaiji0", "naver_key_type": "auto"}), encoding="utf-8")
    migrated = storage.load_config()
    check("v2 설정 2.5 플래시를 3.5 라이트로", migrated["model"] == "gemini-3.5-flash-lite",
          migrated["model"])
    saved = json.loads(storage.CONFIG_PATH.read_text(encoding="utf-8"))
    check("옮긴 모델을 파일에 반영", saved["model"] == "gemini-3.5-flash-lite"
          and saved.get("config_version") == storage.CONFIG_VERSION,
          str(saved.get("config_version")))
    storage.save_config({"model": "gemini-2.5-flash"})
    check("그 뒤 직접 고른 2.5 는 그대로", storage.load_config()["model"] == "gemini-2.5-flash",
          storage.load_config()["model"])
    storage.CONFIG_PATH.write_text(json.dumps({"gemini_api_key": "k", "model": "gemini-2.5-pro"}),
                                   encoding="utf-8")
    check("2.5 프로는 3.8 플래시로", storage.load_config()["model"] == "gemini-3.8-flash")
    storage.CONFIG_PATH.write_text(json.dumps({"gemini_api_key": "k", "model": "gemini-2.5-flash-lite"}),
                                   encoding="utf-8")
    check("2.5 라이트는 그대로 (계속 쓸 수 있음)",
          storage.load_config()["model"] == "gemini-2.5-flash-lite")

print("== API 모델 설정 ==")
with tempfile.TemporaryDirectory() as tmp:
    storage.DATA_DIR = Path(tmp)
    storage.POSTS_DIR = Path(tmp) / "posts"
    storage.CONFIG_PATH = Path(tmp) / "config.json"
    status, payload = api.handle("GET", "/api/config", {}, b"")
    check("GET /api/config 모델 목록", status == 200
          and payload["models"][0]["id"] == "gemini-3.5-flash-lite"
          and payload.get("default_model") == "gemini-3.5-flash-lite"
          and payload["config"]["model"] == "gemini-3.5-flash-lite", str(status))
    status, payload = api.handle("POST", "/api/config", {},
                                 json.dumps({"model": "gemini-3.8-flash"}).encode("utf-8"))
    check("모델 저장", payload["config"]["model"] == "gemini-3.8-flash",
          payload["config"]["model"])
    status, payload = api.handle("POST", "/api/config", {},
                                 json.dumps({"model": "gemini-9-flash"}).encode("utf-8"))
    check("없는 모델 이름은 무시", payload["config"]["model"] == "gemini-3.8-flash",
          payload["config"]["model"])

    storage.save_config({"gemini_api_key": "AIzaFAKE1234567890", "model": "gemini-3.8-flash"})
    original_json = gemini.generate_json
    original_related = myblog.related
    original_cache = myblog.load_cache
    myblog.load_cache = lambda: {"posts": []}
    myblog.related = lambda text, limit=3: []
    gemini.generate_json = lambda *a, **k: {"titles": ["t"], "body": "본문",
                                            "factcheck": [], "tags": []}
    try:
        status, payload = api.handle("POST", "/api/generate", {},
                                     json.dumps({"memo": "메모"}).encode("utf-8"))
    finally:
        gemini.generate_json = original_json
        myblog.related = original_related
        myblog.load_cache = original_cache
    check("응답에 실제 쓴 모델", status == 200 and payload.get("model") == "gemini-3.8-flash"
          and payload["meta"].get("requested_model") == "gemini-3.8-flash", str(payload.get("model")))

print("== 버전 표시 (v4.7.2) ==")
status, payload = api.handle("GET", "/api/health", {}, b"")
check("GET /api/health 4.7.2", status == 200 and payload.get("version") == "4.7.2",
      str(payload.get("version")))
check("서버 상수도 4.7.2", api.VERSION == "4.7.2")

print("== 내 말투 학습함 (v4) ==")
EXAMPLE_BODY = ("요즘 일곱 살 아들이 쓰는 치약을 바꿔 봤어요.\n\n"
                "뚜껑이 뻑뻑해서 혼자서는 잘 안 열리더라고요.\n"
                "제가 열어 주면 그때는 잘 쓰는데, 아침에는 결국 저를 부르게 돼요.\n\n"
                "향은 은은하고 거품은 적어서 싫어하지 않았어요.")
with tempfile.TemporaryDirectory() as tmp:
    storage.DATA_DIR = Path(tmp)
    storage.POSTS_DIR = Path(tmp) / "posts"
    storage.CONFIG_PATH = Path(tmp) / "config.json"
    storage.ensure_dirs()
    examples.clear_style_guide()

    empty = examples.public_state()
    check("처음엔 예시 글 없음", empty["counts"]["total"] == 0 and empty["counts"]["active"] == 0
          and empty["style_guide"] == {}, str(empty["counts"]))

    first = examples.save_example({"title": "7세 치약 후기", "body": EXAMPLE_BODY})
    check("예시 글 저장", first["id"].startswith("e") and first["active"] is True
          and first["chars"] == len(EXAMPLE_BODY), first["id"])
    check("예시 글 파일 저장", (Path(tmp) / "style_examples.json").exists())
    state1 = examples.public_state()
    check("학습된 예시 글 1편", state1["counts"]["total"] == 1 and state1["counts"]["active"] == 1,
          str(state1["counts"]))

    examples.set_active(first["id"], False)
    check("끄면 반영에서 빠짐", examples.public_state()["counts"]["active"] == 0)
    examples.set_active(first["id"], True)

    updated = examples.save_example({"id": first["id"], "title": "고친 제목",
                                     "body": EXAMPLE_BODY + "\n\n다음에도 살 것 같아요."})
    check("예시 글 수정", updated["title"] == "고친 제목" and updated["chars"] > first["chars"],
          updated["title"])

    try:
        examples.save_example({"title": "짧음", "body": "짧아요"})
        check("짧은 예시 글 거절", False)
    except ValueError as exc:
        check("짧은 예시 글 거절", "20자" in str(exc), str(exc)[:40])

    second = examples.save_example({"title": "풋크림 후기", "body": "겨울에 발뒤꿈치가 갈라져서 크림을 바꿨어요.\n\n"
                                                              "바르고 자면 다음 날이 다르더라고요. 냄새도 은은해요."})
    material, guide_text = examples.prompt_material()
    check("프롬프트용 예시 글 모음", len(material) == 2 and guide_text == "", str(len(material)))
    check("프롬프트에 본문 포함", "뚜껑이 뻑뻑해서" in material[0]["body"] or
          "뚜껑이 뻑뻑해서" in material[1]["body"])

    prompt_with = prompts.build_generate_prompt(
        post_type="review", memo="메모", title_hint="", material="글감", summary={},
        factline=True, chem_view=False, style_examples=material)
    check("원고 프롬프트에 예시 글 반영", "[내가 직접 고른 예시 글" in prompt_with
          and ("고친 제목" in prompt_with or "풋크림 후기" in prompt_with))
    check("예시 글 말투 지시", "문단 호흡" in prompt_with and "그대로 베끼지는 않는다" in prompt_with)
    prompt_without = prompts.build_generate_prompt(
        post_type="review", memo="메모", title_hint="", material="글감", summary={},
        factline=True, chem_view=False)
    check("예시 글 없으면 지시 없음", "[내가 직접 고른 예시 글" not in prompt_without)

    saved_guide = examples.save_style_guide(
        {"one_line": "짧게 끊고 담백하게 쓰는 말투",
         "traits": ["문단을 두세 문장으로 짧게 끊는다", "아이 이야기를 먼저 꺼낸다"],
         "sentence_rules": ["문장 끝은 ~요로 맺는다"], "avoid": ["감탄사 남발"]},
        "[말투 특징]\n- 짧게 끊는다\n- 담백하게 쓴다", "gemini-3.5-flash-lite", 2)
    check("스타일 가이드 저장", saved_guide["count"] == 2 and "짧게 끊는다" in saved_guide["text"],
          saved_guide["text"][:30])
    material2, guide2 = examples.prompt_material()
    check("가이드가 프롬프트 재료에", "짧게 끊는다" in guide2)
    prompt_guide = prompts.build_generate_prompt(
        post_type="review", memo="메모", title_hint="", material="글감", summary={},
        factline=True, chem_view=False, style_examples=material2, style_guide=guide2)
    check("원고 프롬프트에 스타일 가이드", "[내 말투 특징 요약" in prompt_guide
          and "짧게 끊는다" in prompt_guide)

    status, payload = api.handle("GET", "/api/examples", {}, b"")
    check("GET /api/examples", status == 200 and payload["counts"]["total"] == 2
          and len(payload["examples"]) == 2, str(payload.get("counts")))
    status, payload = api.handle("POST", "/api/examples", {},
                                 json.dumps({"title": "원고에서 저장", "body": EXAMPLE_BODY}).encode("utf-8"))
    check("POST /api/examples 추가", status == 200 and payload["counts"]["total"] == 3,
          str(payload.get("counts")))
    new_id = payload["example"]["id"]
    status, payload = api.handle("POST", "/api/examples/active", {},
                                 json.dumps({"id": new_id, "active": False}).encode("utf-8"))
    check("POST /api/examples/active", status == 200 and payload["counts"]["active"] == 2,
          str(payload.get("counts")))
    status, payload = api.handle("POST", "/api/examples", {},
                                 json.dumps({"title": "너무 짧음", "body": "짧아요"}).encode("utf-8"))
    check("POST /api/examples 짧은 본문 400", status == 400 and "20자" in payload.get("error", ""),
          str(status))
    status, payload = api.handle("DELETE", "/api/examples/" + new_id, {}, b"")
    check("DELETE /api/examples/{id}", status == 200 and payload.get("deleted") is True
          and examples.public_state()["counts"]["total"] == 2, str(status))

    # 스타일 요약 API (제미나이 응답을 가짜로)
    original_generate_json = gemini.generate_json
    gemini.generate_json = lambda *a, **k: {
        "one_line": "짧게 끊어 쓰는 생활 말투",
        "traits": ["문단을 두세 문장으로 끊는다", "아이 이야기를 먼저 꺼낸다", "과장을 쓰지 않는다"],
        "sentence_rules": ["문장 끝은 ~요로 맺는다"],
        "avoid": ["감탄사 반복", "영어 단어"],
    }
    storage.save_config({"gemini_api_key": "AIzaFAKE1234567890"})
    status, payload = api.handle("POST", "/api/examples/style-guide", {}, b"{}")
    gemini.generate_json = original_generate_json
    check("POST /api/examples/style-guide", status == 200
          and "짧게 끊어" in payload["style_guide"]["guide"]["one_line"]
          and payload["count"] == 2, str(status))
    check("스타일 요약이 파일에 저장", "짧게 끊어" in json.loads(
        (Path(tmp) / "style_examples.json").read_text(encoding="utf-8"))["style_guide"]["text"])

    # 원고 생성 때 예시 글이 실제로 프롬프트에 들어가는지
    captured = {}

    def capture_generate(api_key, model, prompt, **kwargs):
        if "prompt" not in captured:
            captured["prompt"] = prompt
        return {"titles": ["제목"], "body": "본문이에요.", "factcheck": [], "tags": [],
                "internal_links": []}

    original_generate = gemini.generate_json
    original_related = myblog.related
    original_cache = myblog.load_cache
    myblog.load_cache = lambda: {"posts": []}
    myblog.related = lambda text, limit=3: []
    gemini.generate_json = capture_generate
    try:
        status, payload = api.handle("POST", "/api/generate", {},
                                     json.dumps({"type": "review", "memo": "메모"}).encode("utf-8"))
    finally:
        gemini.generate_json = original_generate
        myblog.related = original_related
        myblog.load_cache = original_cache
    check("원고 생성에 예시 글 반영", status == 200 and "[내가 직접 고른 예시 글" in captured["prompt"]
          and "뚜껑이 뻑뻑해서" in captured["prompt"], str(payload.get("meta")))
    check("원고 응답에 반영 편수", payload["meta"]["style_examples"] == 2
          and payload["meta"]["has_style_guide"] is True, str(payload.get("meta")))

    guide_before = examples.public_state()["style_guide"]
    status, payload = api.handle("DELETE", "/api/examples/style-guide", {}, b"")
    check("DELETE /api/examples/style-guide", status == 200
          and examples.public_state()["style_guide"] == {}, str(guide_before.get("text", ""))[:30])


print("== v4.1 무료 이미지: 라이선스 거르기 ==")
lic_cc0 = free_images.classify_license({"LicenseShortName": {"value": "CC0"},
                                        "License": {"value": "cc0"}})
check("CC0 는 무료", lic_cc0 and lic_cc0["badge"] == "free" and lic_cc0["attribution"] is False,
      lic_cc0["name"] if lic_cc0 else "없음")
lic_pd = free_images.classify_license({"LicenseShortName": {"value": "Public domain"},
                                       "License": {"value": "pd"}})
check("퍼블릭 도메인은 무료", lic_pd and lic_pd["badge"] == "free" and lic_pd["attribution"] is False,
      lic_pd["name"] if lic_pd else "없음")
lic_by = free_images.classify_license({"LicenseShortName": {"value": "CC BY 2.0"},
                                       "License": {"value": "cc-by-2.0"}})
check("CC BY 는 출처 표기", lic_by and lic_by["badge"] == "attr" and "출처 표기" in lic_by["label"],
      lic_by["label"] if lic_by else "없음")
lic_sa = free_images.classify_license({"LicenseShortName": {"value": "CC BY-SA 4.0"},
                                       "License": {"value": "cc-by-sa-4.0"}})
check("CC BY-SA 는 출처 표기", lic_sa and lic_sa["badge"] == "attr" and "BY-SA" in lic_sa["label"],
      lic_sa["label"] if lic_sa else "없음")
check("비상업(NC)은 거름", free_images.classify_license(
    {"LicenseShortName": {"value": "CC BY-NC 4.0"}, "License": {"value": "cc-by-nc-4.0"}}) is None)
check("변형금지(ND)는 거름", free_images.classify_license(
    {"LicenseShortName": {"value": "CC BY-ND 4.0"}, "License": {"value": "cc-by-nd-4.0"}}) is None)
check("GFDL 단독은 거름", free_images.classify_license(
    {"LicenseShortName": {"value": "GFDL"}, "License": {"value": "gfdl"}}) is None)
check("라이선스 없으면 거름", free_images.classify_license({}) is None)

print("== v4.1 무료 이미지: 검색어 ==")
queries = free_images.normalize_queries(
    [{"query": "child toothbrush", "placement": "뚜껑 대목 뒤", "scene": "아이 양치"},
     "bathroom sink", "child toothbrush", "   "])
check("검색어 다듬기/중복 제거", len(queries) == 2 and queries[0]["placement"] == "뚜껑 대목 뒤",
      str([q["query"] for q in queries]))
check("검색어 3개까지만", len(free_images.normalize_queries(["a", "b", "c", "d"])) == 3)
check("한국어→영어 낱말", free_images.guess_english("욕실 세면대 위 치약") == "bathroom sink toothbrush",
      free_images.guess_english("욕실 세면대 위 치약"))
check("붙여 쓴 한국어도 나눔", free_images.guess_english("어린이치약") == "child toothbrush",
      free_images.guess_english("어린이치약"))
fallback = free_images.fallback_queries("일곱 살이 혼자 쓰기엔 뚜껑이 뻑뻑한 어린이 치약",
                                        ["#어린이치약", "#7세치약"])
check("키 없이 제목·태그로 검색어", 1 <= len(fallback) <= 3 and all(q["query"] for q in fallback),
      str([q["query"] for q in fallback]))
check("아무것도 없어도 한 개", len(free_images.fallback_queries("", [])) == 1)

print("== v4.1 무료 이미지: 커먼즈 응답 읽기 ==")
COMMONS_JSON = {"query": {"pages": [
    {"pageid": 1, "title": "File:Child brushing teeth at home.jpg",
     "categories": [{"title": "Category:Quality images"}],
     "imageinfo": [{"mime": "image/jpeg", "width": 6048, "height": 4032,
                    "url": "https://upload.wikimedia.org/wikipedia/commons/1/11/Child.jpg",
                    "thumburl": "https://thumb.wikimedia.org/wikipedia/commons/thumb/1/11/Child.jpg/1400px-Child.jpg",
                    "descriptionurl": "https://commons.wikimedia.org/wiki/File:Child.jpg",
                    "extmetadata": {
                        "LicenseShortName": {"value": "CC BY 2.0"},
                        "License": {"value": "cc-by-2.0"},
                        "Artist": {"value": "<a href='//commons.wikimedia.org/wiki/User:Bom'>Bom</a>"},
                        "ImageDescription": {"value": "A child brushing teeth <b>at home</b>"}}}]},
    {"pageid": 2, "title": "File:Toothbrush poster 1923.jpg",
     "imageinfo": [{"mime": "image/jpeg", "width": 3000, "height": 4000,
                    "url": "https://upload.wikimedia.org/wikipedia/commons/2/22/Old.jpg",
                    "thumburl": "https://thumb.wikimedia.org/wikipedia/commons/thumb/2/22/Old.jpg/1400px-Old.jpg",
                    "extmetadata": {"LicenseShortName": {"value": "CC BY-NC 4.0"},
                                    "License": {"value": "cc-by-nc-4.0"}}}]},
    {"pageid": 3, "title": "File:Nude child in bath.jpg",
     "imageinfo": [{"mime": "image/jpeg", "width": 2000, "height": 1500,
                    "url": "https://upload.wikimedia.org/wikipedia/commons/3/33/Bad.jpg",
                    "thumburl": "https://thumb.wikimedia.org/wikipedia/commons/thumb/3/33/Bad.jpg/1400px-Bad.jpg",
                    "extmetadata": {"LicenseShortName": {"value": "CC0"},
                                    "License": {"value": "cc0"}}}]},
    {"pageid": 4, "title": "File:Tiny icon.png",
     "imageinfo": [{"mime": "image/png", "width": 120, "height": 120,
                    "url": "https://upload.wikimedia.org/wikipedia/commons/4/44/Tiny.png",
                    "thumburl": "https://upload.wikimedia.org/wikipedia/commons/4/44/Tiny.png",
                    "extmetadata": {"LicenseShortName": {"value": "CC0"},
                                    "License": {"value": "cc0"}}}]},
]}}
original_json = free_images._json
free_images._json = lambda *a, **k: COMMONS_JSON
try:
    found = free_images.search_commons("child brushing teeth")
finally:
    free_images._json = original_json
check("커먼즈: 쓸 수 있는 사진만", len(found) == 1, str(len(found)))
shot = found[0] if found else {}
check("커먼즈: 라이선스 배지", shot.get("license", {}).get("badge") == "attr"
      and "출처 표기" in shot.get("license", {}).get("label", ""), str(shot.get("license")))
check("커먼즈: 썸네일은 작게", "/420px-" in shot.get("thumb_url", ""), shot.get("thumb_url", "")[:70])
check("커먼즈: 원본은 1500 넘으면 썸네일", shot.get("download_url", "").endswith("1400px-Child.jpg"),
      shot.get("download_url", "")[-40:])
check("커먼즈: 작성자 HTML 제거", shot.get("author") == "Bom", shot.get("author", ""))
check("커먼즈: 출처 링크", "commons.wikimedia.org/wiki/File" in shot.get("page_url", ""))
check("커먼즈: 빈 검색어는 요청 안 함", free_images.search_commons("  ") == [])

PEXELS_JSON = {"photos": [
    {"id": 11, "width": 4000, "height": 3000, "url": "https://www.pexels.com/photo/11/",
     "photographer": "Jane Doe", "alt": "child brushing teeth in bathroom",
     "src": {"medium": "https://images.pexels.com/photos/11/medium.jpg",
             "large2x": "https://images.pexels.com/photos/11/large2x.jpg"}},
    {"id": 12, "width": 4000, "height": 3000, "url": "https://www.pexels.com/photo/12/",
     "photographer": "X", "alt": "nude model", "src": {"medium": "https://images.pexels.com/photos/12/m.jpg",
                                                       "large2x": "https://images.pexels.com/photos/12/l.jpg"}},
]}
PIXABAY_JSON = {"hits": [
    {"id": 21, "pageURL": "https://pixabay.com/photos/21/", "tags": "toothbrush, bathroom, morning",
     "webformatURL": "https://cdn.pixabay.com/photo/21_640.jpg",
     "largeImageURL": "https://cdn.pixabay.com/photo/21_1280.jpg",
     "imageWidth": 1280, "imageHeight": 960, "user": "pixuser"},
]}
free_images._json = lambda *a, **k: PEXELS_JSON
try:
    pexels = free_images.search_pexels("KEY", "child toothbrush")
finally:
    free_images._json = original_json
check("펙셀스: 사진 읽기", len(pexels) == 1 and pexels[0]["source"] == "pexels", str(len(pexels)))
check("펙셀스: 라이선스는 무료", pexels and pexels[0]["license"]["badge"] == "free"
      and "Pexels" in pexels[0]["license"]["name"], pexels[0]["license"]["label"] if pexels else "")
free_images._json = lambda *a, **k: PIXABAY_JSON
try:
    pixabay = free_images.search_pixabay("KEY", "toothbrush")
finally:
    free_images._json = original_json
check("픽사베이: 사진 읽기", len(pixabay) == 1 and pixabay[0]["source"] == "pixabay", str(len(pixabay)))
check("픽사베이: 큰 파일로 저장", pixabay and pixabay[0]["download_url"].endswith("21_1280.jpg"))
check("키 없으면 요청 안 함", free_images.search_pexels("", "x") == []
      and free_images.search_pixabay("", "x") == [])

print("== v4.1 무료 이미지: 검색 묶기 ==")
def fake_commons(query, limit=8, lang="", allow_buildings=False):
    return [{"id": "commons:%s-%d" % (query, i), "source": "commons", "source_label": "위키미디어 커먼즈",
             "title": "%s %d" % (query, i), "thumb_url": "https://thumb.wikimedia.org/%s-%d.jpg" % (query, i),
             "download_url": "https://upload.wikimedia.org/%s-%d.jpg" % (query, i), "page_url": "https://c/%s" % query,
             "width": 1600, "height": 1000, "author": "A",
             "license": free_images.LICENSE_INFO["cc0"]} for i in range(3)]

original_commons = free_images.search_commons
free_images.search_commons = fake_commons
try:
    bundled = free_images.search({}, [{"query": "a", "placement": "첫 문단 뒤", "scene": "장면 하나"},
                                       {"query": "b"}, {"query": "c"}], per_query=2, limit=12)
    picked = free_images.pick(bundled["images"], 3)
finally:
    free_images.search_commons = original_commons
check("검색어마다 장면 붙이기", bundled["images"][0]["placement"] == "첫 문단 뒤"
      and bundled["images"][0]["query_index"] == 0, str(bundled["images"][0].get("placement")))
check("사진 6장(검색어 3 × 2)", len(bundled["images"]) == 6, str(len(bundled["images"])))
check("세 장면 고르기", len(picked) == 3 and len({p["query_index"] for p in picked}) == 3,
      str([p["query_index"] for p in picked]))
try:
    free_images.search({}, [])
    check("검색어 없으면 안내", False)
except free_images.ImageError as exc:
    check("검색어 없으면 안내", "찾을 말" in exc.message, exc.message[:30])

print("== v4.1 원고에 맞는 사진 추천 ==")
SCENES = {"images": [
    {"query": "child toothbrush", "query_ko": "아이 양치", "scene": "아이가 세면대에서 양치하는 모습",
     "placement": "뚜껑 이야기 뒤"},
    {"query": "bathroom sink", "query_ko": "욕실 세면대", "scene": "욕실 선반 위 모습", "placement": "사진 자리"},
    {"query": "morning routine", "query_ko": "아침 준비", "scene": "아침 준비 모습", "placement": "마무리"},
]}
original_generate_json = gemini.generate_json
free_images.search_commons = fake_commons
try:
    gemini.generate_json = lambda *a, **k: SCENES
    made = free_images.suggest({"gemini_api_key": "AIzaFAKE", "model": "gemini-3.5-flash-lite"},
                               "어린이 치약 후기", "아침마다 뚜껑 때문에 아이를 불러요.", ["#치약"])
    check("제미나이로 장면 뽑기", made["used_gemini"] is True and len(made["plan"]) == 3,
          str(len(made["plan"])))
    check("장면마다 사진 한 장", len(made["images"]) == 3
          and len({image["query_index"] for image in made["images"]}) == 3, str(len(made["images"])))
    check("어디에 넣을지 함께", made["images"][0]["placement"] == "뚜껑 이야기 뒤",
          made["images"][0]["placement"])
    check("찾을 말 채우기", made["keywords"][0] == "child toothbrush", str(made["keywords"]))
    gemini.generate_json = lambda *a, **k: (_ for _ in ()).throw(gemini.GeminiError("한도 초과", 429))
    fallback_made = free_images.suggest({"gemini_api_key": "AIzaFAKE"}, "어린이 치약 후기", "본문", ["#치약"])
    check("제미나이 실패해도 사진은 나옴", fallback_made["used_gemini"] is False
          and len(fallback_made["images"]) >= 1 and "제목과 태그" in fallback_made["message"],
          fallback_made["message"][:40])
    no_key_made = free_images.suggest({}, "어린이 치약 후기", "본문", ["#치약"])
    check("키 없이도 추천", no_key_made["used_gemini"] is False and len(no_key_made["images"]) >= 1
          and "키가 없어" in no_key_made["message"], no_key_made["message"][:40])
finally:
    gemini.generate_json = original_generate_json
    free_images.search_commons = original_commons

print("== v4.1 내려받기 프록시 ==")
check("커먼즈 주소 허용", free_images.is_allowed_download_url(
    "https://upload.wikimedia.org/wikipedia/commons/1/11/x.jpg"))
check("펙셀스/픽사베이 허용", free_images.is_allowed_download_url(
    "https://images.pexels.com/photos/1/a.jpg")
    and free_images.is_allowed_download_url("https://cdn.pixabay.com/photo/1/a.jpg"))
check("다른 주소 거절", not free_images.is_allowed_download_url("https://evil.example/a.jpg")
      and not free_images.is_allowed_download_url("http://127.0.0.1:8765/api/health")
      and not free_images.is_allowed_download_url("file:///etc/passwd")
      and not free_images.is_allowed_download_url(""))
check("형식 알아보기", free_images.sniff_type(PNG_1PX) == "image/png"
      and free_images.sniff_type(b"\xff\xd8\xff\xe0abc") == "image/jpeg"
      and free_images.sniff_type(b"RIFF0000WEBP") == "image/webp")
check("파일 이름 영문만", free_images.safe_filename("소소 사진 1", "image/jpeg").startswith("soso-image-")
      and free_images.safe_filename("soso-image-1.jpg", "image/jpeg") == "soso-image-1.jpg",
      free_images.safe_filename("soso-image-1.jpg", "image/jpeg"))
check("파일 이름 확장자 맞춤", free_images.safe_filename("pic.jpg", "image/png") == "pic.png",
      free_images.safe_filename("pic.jpg", "image/png"))

print("== v4.1 AI 사진 만들기 ==")
check("AI 프롬프트에 장면·금지어",
      "아이 손" in ai_image.build_prompt("아이 손이 뚜껑을 여는 모습", "어린이 치약")
      and "no text" in ai_image.build_prompt("장면").lower())
check("AI 프롬프트는 영어 지시", "photograph" in ai_image.build_prompt("장면").lower())
original_models = ai_image.list_image_models
ai_image.list_image_models = lambda key, timeout=20: [
    "gemini-3.5-flash-lite", "gemini-2.5-flash-image", "gemini-3.8-flash-image",
    "text-embedding-004", "imagen-4.0-fast-generate-001"]
try:
    ordered = ai_image.choose_models("KEY")
finally:
    ai_image.list_image_models = original_models
check("이미지 모델만 고르기", ordered == ["gemini-3.8-flash-image", "gemini-2.5-flash-image",
                                   "imagen-4.0-fast-generate-001"], str(ordered))

AI_B64 = PNG_B64


def fake_post(url, api_key, payload, timeout):
    fake_post.calls.append((url, payload))
    if ":predict" in url:
        return {"predictions": [{"bytesBase64Encoded": AI_B64, "mimeType": "image/png"}]}
    return {"candidates": [{"content": {"parts": [
        {"text": "여기 사진이요"}, {"inlineData": {"mimeType": "image/png", "data": AI_B64}}]}}]}


fake_post.calls = []
original_post = ai_image._post
original_models = ai_image.list_image_models
ai_image._post = fake_post
ai_image.list_image_models = lambda key, timeout=20: ["gemini-3.5-flash-image",
                                                       "imagen-4.0-generate-001"]
try:
    made_ai = ai_image.generate("KEY", "프롬프트")
    check("Gemini 이미지 모델로 만들기", made_ai["data_url"].startswith("data:image/png;base64,")
          and made_ai["model"] == "gemini-3.5-flash-image", made_ai["model"])
    check("이미지 응답 형식", "responseModalities" in fake_post.calls[0][1]["generationConfig"])
    fake_post.calls.clear()
    ai_image.list_image_models = lambda key, timeout=20: ["imagen-4.0-generate-001"]
    made_imagen = ai_image.generate("KEY", "프롬프트")
    check("Imagen 은 predict 로", ":predict" in fake_post.calls[-1][0]
          and made_imagen["model"] == "imagen-4.0-generate-001", fake_post.calls[-1][0][-32:])

    def text_only(url, api_key, payload, timeout):
        return {"candidates": [{"content": {"parts": [{"text": "글만"}]}}]}

    ai_image._post = text_only
    ai_image.list_image_models = lambda key, timeout=20: ["gemini-3.5-flash-image"]
    try:
        ai_image.generate("KEY", "프롬프트")
        check("그림이 없으면 안내", False)
    except ai_image.AiImageError as exc:
        check("그림이 없으면 안내", "장면" in exc.message or "이미지" in exc.message, exc.message[:40])
    ai_image.list_image_models = lambda key, timeout=20: []
    try:
        ai_image.generate("KEY", "프롬프트")
        check("이미지 모델 없으면 안내", False)
    except ai_image.AiImageError as exc:
        check("이미지 모델 없으면 안내", exc.code == "no_model", exc.message[:40])
    try:
        ai_image.generate("", "프롬프트")
        check("키 없으면 안내", False)
    except ai_image.AiImageError as exc:
        check("키 없으면 안내", exc.code == "no_key", exc.message[:30])
finally:
    ai_image._post = original_post
    ai_image.list_image_models = original_models

print("== v4.1 무료 이미지 API / 설정 ==")
with tempfile.TemporaryDirectory() as tmp:
    storage.DATA_DIR = Path(tmp)
    storage.POSTS_DIR = Path(tmp) / "posts"
    storage.CONFIG_PATH = Path(tmp) / "config.json"
    storage.ensure_dirs()
    status, payload = api.handle("POST", "/api/config", {},
                                 json.dumps({"pexels_api_key": "PEXELS123456789"}).encode("utf-8"))
    check("펙셀스 키 저장", payload["config"]["has_pexels_api_key"] is True
          and "PEXELS123456789" not in json.dumps(payload), str(status))
    check("픽사베이 키 없음 표시", payload["config"]["has_pixabay_api_key"] is False)
    original_test_key = free_images.test_key
    free_images.test_key = lambda service, key: "%s 연결 성공. 사진 3장을 받았어요." % (
        "펙셀스" if service == "pexels" else "픽사베이")
    try:
        status, payload = api.handle("POST", "/api/config/test", {},
                                     json.dumps({"service": "pexels"}).encode("utf-8"))
    finally:
        free_images.test_key = original_test_key
    check("펙셀스 연결 테스트", status == 200 and "펙셀스" in payload.get("message", ""),
          payload.get("message", "")[:40])

    original_suggest = free_images.suggest
    free_images.suggest = lambda cfg, title, body, tags, keyword, count=3, **kwargs: {
        "keywords": ["child toothbrush", "bathroom sink"], "keywords_ko": ["아이 양치", "욕실"],
        "plan": [{"query": "child toothbrush", "query_ko": "아이 양치", "scene": "아이 양치",
                  "placement": "뚜껑 뒤"}],
        "images": [{"id": "commons:1", "source": "commons", "title": "t",
                    "license": {"label": "상업적 이용 가능 · 무료", "badge": "free"}}],
        "used_gemini": True, "message": "3장 골랐어요", "notices": [], "sources": {"commons": 1}}
    try:
        status, payload = api.handle("POST", "/api/free-images/suggest", {},
                                     json.dumps({"title": "어린이 치약", "body": "본문"}).encode("utf-8"))
        check("POST /api/free-images/suggest", status == 200 and payload["keywords"][0] == "child toothbrush"
              and len(payload["images"]) == 1, str(status))
        status, payload = api.handle("POST", "/api/free-images/suggest", {}, b"{}")
        check("빈 원고는 400", status == 400 and "원고" in payload.get("error", ""), str(status))
    finally:
        free_images.suggest = original_suggest

    original_search = free_images.search
    free_images.search = lambda cfg, queries, per_query=4, limit=12, **kwargs: {
        "images": [], "notices": ["펙셀스: 키 오류"], "sources": {}, "queries": [{"query": "a"}],
        "with_caption": False}
    try:
        status, payload = api.handle("POST", "/api/free-images/search", {},
                                     json.dumps({"keywords": ["a"]}).encode("utf-8"))
        check("POST /api/free-images/search", status == 200 and payload["notices"], str(status))
    finally:
        free_images.search = original_search

    original_ai = ai_image.generate
    ai_image.generate = lambda key, prompt, model="", timeout=120: {
        "data_url": "data:image/png;base64," + AI_B64, "mime": "image/png",
        "model": "gemini-2.5-flash-image", "prompt": prompt}
    try:
        status, payload = api.handle("POST", "/api/free-images/ai", {},
                                     json.dumps({"scene": "아이 손", "title": "치약"}).encode("utf-8"))
        check("POST /api/free-images/ai", status == 200
              and payload["image"]["data_url"].startswith("data:image/png")
              and payload["image"]["license"]["badge"] == "ai", str(status))
    finally:
        ai_image.generate = original_ai

    def broken_ai(key, prompt, model="", timeout=120):
        raise ai_image.AiImageError("이 키로는 이미지 모델을 쓸 수 없어요.", "no_model")

    ai_image.generate = broken_ai
    try:
        status, payload = api.handle("POST", "/api/free-images/ai", {},
                                     json.dumps({"scene": "아이 손"}).encode("utf-8"))
        check("AI 안 되면 code 전달", status == 400 and payload.get("code") == "no_model",
              str(payload.get("code")))
    finally:
        ai_image.generate = original_ai

print("== v4.2 링크로 학습: 네이버 주소 바꾸기 ==")
check("PC 주소 -> 본문 주소",
      linklearn.naver_post_url("https://blog.naver.com/myid/123456789") ==
      "https://blog.naver.com/PostView.naver?blogId=myid&logNo=123456789&redirect=Dlog&widgetTypeCall=true")
check("모바일 주소 -> 본문 주소",
      "blogId=myid" in (linklearn.naver_post_url(
          "https://m.blog.naver.com/myid/123456789?categoryNo=1") or ""))
check("PostView 주소 -> 본문 주소",
      "logNo=123456789" in (linklearn.naver_post_url(
          "https://m.blog.naver.com/PostView.naver?blogId=myid&logNo=123456789") or ""))
check("네이버가 아닌 주소는 그대로", linklearn.naver_post_url("https://example.com/a/123456") is None)

NAVER_HTML = """<html><head><title>테스트 글 : 네이버 블로그</title>
<meta property="og:title" content="테스트 글 제목"></head><body>
<div class="blog-header"><a href="/">블로그 홈</a></div>
<div class="se-main-container">
  <div class="se-component se-text"><p class="se-text-paragraph">첫 문단입니다. 오늘은 아이 치약을 바꿔 봤어요.</p>
  <p class="se-text-paragraph">뚜껑이 뻑뻑해서 아이가 혼자 열기 어려웠어요.</p></div>
  <div class="se-component se-image"><a href="#"><img data-lazy-src="https://postfiles.pstatic.net/x/a.jpg?type=w773"
      data-width="800" data-height="600" alt=""></a></div>
  <div class="se-component se-text"><p>향은 은은했고 거품은 적었어요. 다음에 또 살 것 같아요.</p></div>
  <div class="se-component se-image"><a href="#"><img data-lazy-src="https://postfiles.pstatic.net/x/b.jpg?type=w773"
      data-width="800" data-height="600" alt="욕실 선반"></a>
      <span class="se-caption">욕실 선반에 올려둔 모습</span></div>
  <div class="se-component se-text"><p>마무리 문단입니다. 이 글은 테스트로 쓴 글이에요.</p></div>
</div>
<div class="comment">댓글 영역은 본문이 아니에요</div>
</body></html>""".encode("utf-8")
original_http_get = scraper.http_get
scraper.http_get = lambda url, timeout=15, extra_headers=None: (
    "https://blog.naver.com/PostView.naver", NAVER_HTML, "utf-8")
try:
    article = linklearn.extract("https://blog.naver.com/myid/123456789")
finally:
    scraper.http_get = original_http_get
check("링크 글 제목", article["title"] == "테스트 글 제목", article["title"])
check("본문 문단만 모음", "첫 문단" in article["body"] and "마무리 문단" in article["body"]
      and "댓글 영역" not in article["body"], article["body"][:40])
check("사진 2장 읽기", article["image_count"] == 2, str(article["image_count"]))
check("사진 설명(캡션)·alt", article["images"][1]["caption"] == "욕실 선반에 올려둔 모습"
      or article["images"][1]["alt"] == "욕실 선반", str(article["images"][1]))
check("사진 배치 요약", "사진 2장" in article["layout"] and "번째 문단 뒤" in article["layout"],
      article["layout"])
check("문단 사이 사진 위치 기록", article["images"][0]["after_paragraph"] >= 1,
      str(article["images"][0]))
check("사진 없는 글 요약", "사진 없음" in linklearn._layout_text(4, []))

OLD_EDITOR_HTML = """<html><head><title>예전 에디터 글 : 네이버 블로그</title></head><body>
<div id="postViewArea">
  <p>예전 에디터로 쓴 첫 문단입니다. 오늘은 아이와 산책을 다녀왔어요.</p>
  <div class="postImage"><img src="https://postfiles.pstatic.net/old/a.jpg?type=w3" alt=""></div>
  <p>두 번째 문단입니다. 날씨가 좋아서 오래 걸었어요.</p>
  <p>세 번째 문단입니다. 다음에도 이 길로 걸어볼 생각이에요.</p>
</div>
</body></html>""".encode("utf-8")
scraper.http_get = lambda url, timeout=15, extra_headers=None: (url, OLD_EDITOR_HTML, "utf-8")
try:
    old = linklearn.extract("https://blog.naver.com/myid/999999999")
finally:
    scraper.http_get = original_http_get
check("예전 에디터 본문 읽기", "첫 문단" in old["body"] and "세 번째 문단" in old["body"],
      old["body"][:40])
check("예전 에디터 사진 읽기", old["image_count"] == 1 and "사진 1장" in old["layout"],
      old["layout"])

WEB_HTML = ("<html><head><title>블로그 글 제목 | 어떤 사이트</title></head><body>"
            "<header><nav>메뉴 항목</nav></header>"
            "<article><p>본문 첫 문단이에요. 오늘은 비가 왔어요.</p>"
            "<p>두 번째 문단입니다. 우산을 챙겼어요.</p>"
            "<img src='https://img.example.com/photo1.jpg' alt='빗길 풍경'>"
            "<p>세 번째 문단입니다. 집에 일찍 들어왔어요.</p></article>"
            "<footer>바닥글 글자</footer></body></html>").encode("utf-8")
scraper.http_get = lambda url, timeout=15, extra_headers=None: (url, WEB_HTML, "utf-8")
try:
    web = linklearn.extract("https://example.com/blog/post")
finally:
    scraper.http_get = original_http_get
check("일반 웹페이지 본문", "본문 첫 문단" in web["body"] and "바닥글" not in web["body"]
      and "메뉴 항목" not in web["body"], web["body"][:50])
check("일반 웹페이지 사진 alt", web["image_count"] == 1
      and web["images"][0]["alt"] == "빗길 풍경", str(web["images"]))
short_html = "<html><head><title>짧은 글</title></head><body><p>짧아요</p></body></html>".encode("utf-8")
scraper.http_get = lambda url, timeout=15, extra_headers=None: (url, short_html, "utf-8")
try:
    linklearn.extract("https://example.com/short")
    check("짧은 글 안내", False)
except linklearn.LinkError as exc:
    check("짧은 글 안내", "읽지 못했어요" in exc.message, exc.message[:40])
finally:
    scraper.http_get = original_http_get

print("== v4.2 키워드 분석 탭 ==")
g_low = keywordboard.grade(1000, 100)
check("검색량이 많으면 틈새", g_low["level"] == "low" and g_low["ratio"] > 1, str(g_low))
g_high = keywordboard.grade(100, 5000)
check("문서가 많으면 치열", g_high["level"] == "high", str(g_high))
check("문서수 없으면 미확인", keywordboard.grade(100, None)["level"] == "")
ideas = keywordboard.title_ideas("예비초등 준비물", [{"keyword": "초등 입학 준비물"}])
check("제목 조합 8개", len(ideas) == 8 and all("예비초등 준비물" in idea for idea in ideas), str(len(ideas)))
check("제목 조합에 이모지 없음", all(not any(ord(ch) > 0x1F000 for ch in idea) for idea in ideas))
BOARD_ROWS = {"keywords": [
    {"keyword": "예비초등 준비물", "pc": 3000, "mobile": 12000, "total": 15000,
     "competition": "중간", "depth": "-"},
    {"keyword": "7세 준비물", "pc": 500, "mobile": 2000, "total": 2500,
     "competition": "낮음", "depth": "-"},
    {"keyword": "초등 입학 준비물 목록", "pc": 200, "mobile": 900, "total": 1100,
     "competition": "낮음", "depth": "-"},
]}
board = keywordboard.build_board("예비초등 준비물", {"total": 120000}, BOARD_ROWS,
                                 {"예비초등 준비물": 150000, "7세 준비물": 3000})
check("보드 줄 3개", len(board["rows"]) == 3, str(len(board["rows"])))
check("문서수와 비율 계산", board["rows"][0]["docs"] == 150000
      and board["rows"][0]["ratio"] == 0.1, str(board["rows"][0]))
check("추천 키워드(비율 순)", board["recommended"] and board["recommended"][0]["keyword"] == "7세 준비물",
      str([row["keyword"] for row in board["recommended"]]))
check("경쟁 낮음·세부 키워드", "7세 준비물" in board["tiny"] and board["long_tail"],
      str(board["tiny"]) + str(board["long_tail"]))
check("보드 요약", board["summary"]["volume"] == 15000 and board["summary"]["docs"] == 150000,
      str(board["summary"]))

print("== v4.2 내 말투 학습함: 링크·사진 예시 ==")
with tempfile.TemporaryDirectory() as tmp:
    storage.DATA_DIR = Path(tmp)
    storage.POSTS_DIR = Path(tmp) / "posts"
    storage.CONFIG_PATH = Path(tmp) / "config.json"
    storage.ensure_dirs()
    link_saved = examples.save_example({
        "title": "링크 글", "body": EXAMPLE_BODY, "source": "link",
        "source_url": "https://blog.naver.com/myid/123456789",
        "layout": "사진 2장 · 글 문단 5개 · 사진 위치: 2, 4번째 문단 뒤",
    })
    check("링크 예시 저장", link_saved["source"] == "link"
          and link_saved["source_url"].endswith("123456789")
          and "사진 2장" in link_saved["layout"], str(link_saved)[:80])
    photo_saved = examples.save_example({
        "title": "사진 글", "body": EXAMPLE_BODY, "source": "photo", "photo_count": 3,
        "layout": "사진 3장에서 옮겨 적음",
    })
    check("사진 예시 저장", photo_saved["source"] == "photo" and photo_saved["photo_count"] == 3)
    state = examples.public_state()
    check("출처별 개수", state["counts"]["by_source"]["link"] == 1
          and state["counts"]["by_source"]["photo"] == 1, str(state["counts"]))
    material, _ = examples.prompt_material()
    check("프롬프트 재료에 구성", any("사진 2장" in (item.get("layout") or "") for item in material),
          str([m.get("layout") for m in material]))

    # 수정할 때 출처가 사라지지 않는다
    edited = examples.save_example({"id": link_saved["id"], "title": "고친 링크 글",
                                   "body": EXAMPLE_BODY + "\n\n한 줄 더."})
    check("수정해도 링크 출처 유지", edited["source"] == "link"
          and edited["source_url"].endswith("123456789"), str(edited)[:60])

    # v1 파일도 그대로 읽는다 (하위 호환)
    legacy = {"version": 1, "examples": [{
        "id": "e20260101000000abcd", "title": "예전 글", "body": EXAMPLE_BODY,
        "note": "", "active": True, "created_at": "2026-01-01T00:00:00",
        "updated_at": "2026-01-01T00:00:00"}], "style_guide": {}}
    (Path(tmp) / "style_examples.json").write_text(
        json.dumps(legacy, ensure_ascii=False), encoding="utf-8")
    old_state = examples.public_state()
    check("v1 예시 글 읽기", old_state["counts"]["total"] == 1
          and old_state["examples"][0]["source"] == "write"
          and old_state["examples"][0]["layout"] == "", str(old_state["examples"][0])[:80])

with tempfile.TemporaryDirectory() as tmp:
    storage.DATA_DIR = Path(tmp)
    storage.POSTS_DIR = Path(tmp) / "posts"
    storage.CONFIG_PATH = Path(tmp) / "config.json"
    storage.ensure_dirs()
    guide = examples.save_style_guide(
        {"one_line": "짧게 끊는 말투", "traits": ["짧게 끊는다"],
         "opening": ["계절 이야기로 시작한다"],
         "structure": ["사진을 두 문단마다 한 장 넣는다"],
         "closing": ["재구매 의사를 숫자로 남긴다"]},
        "", "gemini-3.5-flash-lite", 2)
    check("도입·구성·마무리 저장", guide["guide"]["opening"] and guide["guide"]["structure"]
          and guide["guide"]["closing"], str(guide["guide"])[:80])
    rendered = api._render_style_guide(guide["guide"])
    check("요약 글에 구성 항목", "[구성·사진 배치]" in rendered and "[마무리 방식]" in rendered,
          rendered[:80])

print("== v4.2 프롬프트: 구성·사진 배치 반영 ==")
layout_prompt = prompts.build_generate_prompt(
    post_type="review", memo="메모", title_hint="예비초등 준비물 총정리", material="글감", summary={},
    factline=True, chem_view=False,
    style_examples=[{"title": "링크 글", "body": EXAMPLE_BODY,
                     "layout": "사진 2장 · 글 문단 5개 · 사진 위치: 2, 4번째 문단 뒤"}])
check("예시 글 구성 지시", "[예시 글의 구성과 사진 배치" in layout_prompt
      and "사진 2장" in layout_prompt, layout_prompt[:0])
check("제목 힌트 반영", "제목에 꼭 넣을 말: 예비초등 준비물 총정리" in layout_prompt)
photo_prompt = prompts.build_photo_style_prompt(2, ["첫 장 설명"])
check("사진 학습 프롬프트", "사진 2장" in photo_prompt and '"layout"' in photo_prompt
      and "첫 장 설명" in photo_prompt, photo_prompt[:60])

print("== v4.2 링크·사진 학습 API ==")
with tempfile.TemporaryDirectory() as tmp:
    storage.DATA_DIR = Path(tmp)
    storage.POSTS_DIR = Path(tmp) / "posts"
    storage.CONFIG_PATH = Path(tmp) / "config.json"
    storage.ensure_dirs()

    fake_article = {
        "url": "https://blog.naver.com/myid/123456789",
        "final_url": "https://blog.naver.com/PostView.naver?blogId=myid&logNo=123456789",
        "kind": "naver", "title": "링크에서 온 글", "body": EXAMPLE_BODY,
        "paragraphs": 5, "chars": len(EXAMPLE_BODY), "image_count": 2,
        "images": [{"index": 1, "src": "https://x/a.jpg", "alt": "", "caption": "",
                    "after_paragraph": 2}],
        "layout": "사진 2장 · 글 문단 5개", "note": "링크에서 가져온 글",
    }
    original_extract = linklearn.extract
    linklearn.extract = lambda url, timeout=15: dict(fake_article)
    try:
        status, payload = api.handle("POST", "/api/examples/link", {},
                                     json.dumps({"url": fake_article["url"]}).encode("utf-8"))
    finally:
        linklearn.extract = original_extract
    check("POST /api/examples/link", status == 200 and payload["example"]["source"] == "link"
          and payload["article"]["image_count"] == 2, str(status))
    check("링크 예시 출처 기록", payload["example"]["source_url"].endswith("123456789"))
    status, payload = api.handle("POST", "/api/examples/link", {}, b"{}")
    check("링크 없으면 400", status == 400 and "주소" in payload.get("error", ""), str(status))

    status, payload = api.handle("POST", "/api/examples/photo", {},
                                 json.dumps({"images": [{"mime_type": "image/jpeg",
                                                          "data": PNG_B64}]}).encode("utf-8"))
    check("사진 학습 (키 없음) 안내", status == 400 and payload.get("code") == "no_key",
          str(payload.get("error"))[:40])

    storage.save_config({"gemini_api_key": "AIzaFAKE1234567890"})
    original_generate_json = gemini.generate_json
    captured = {}

    def fake_photo_json(api_key, model, prompt, **kwargs):
        captured["images"] = kwargs.get("images") or []
        captured["prompt"] = prompt
        return {"title": "사진에서 읽은 글", "body": EXAMPLE_BODY,
                "note": "굵은 글씨로 강조", "layout": "소제목 2개 · 사진 3장"}

    gemini.generate_json = fake_photo_json
    try:
        status, payload = api.handle("POST", "/api/examples/photo", {},
                                     json.dumps({"images": [{"mime_type": "image/jpeg",
                                                              "data": PNG_B64}]}).encode("utf-8"))
    finally:
        gemini.generate_json = original_generate_json
    check("POST /api/examples/photo", status == 200 and payload["example"]["source"] == "photo"
          and payload["example"]["photo_count"] == 1, str(status))
    check("사진이 제미나이로 전달", len(captured.get("images") or []) == 1)
    check("사진 예시 구성 저장", payload["example"]["layout"] == "소제목 2개 · 사진 3장")

    gemini.generate_json = lambda *a, **k: {"title": "", "body": "짧음"}
    try:
        status, payload = api.handle("POST", "/api/examples/photo", {},
                                     json.dumps({"images": [{"mime_type": "image/jpeg",
                                                              "data": PNG_B64}]}).encode("utf-8"))
    finally:
        gemini.generate_json = original_generate_json
    check("사진에서 글 못 읽으면 502", status == 502 and payload.get("code") == "empty", str(status))

print("== v4.2 키워드 분석 API ==")
with tempfile.TemporaryDirectory() as tmp:
    storage.DATA_DIR = Path(tmp)
    storage.POSTS_DIR = Path(tmp) / "posts"
    storage.CONFIG_PATH = Path(tmp) / "config.json"
    storage.ensure_dirs()
    original_analyze = naver.analyze
    original_fetch_docs = keywordboard.fetch_docs

    def fake_analyze(query, *args, **kwargs):
        return {"query": query, "blog": {"query": query, "total": 120000, "count": 2,
                                         "items": [{"title": "상위 글", "link": "https://b/1"}]},
                "keywords": BOARD_ROWS, "warnings": [], "endpoint_label": "NAVER API HUB"}

    naver.analyze = fake_analyze
    keywordboard.fetch_docs = lambda cfg, words, limit=6, key_type=None: (
        {"예비초등 준비물": 150000, "7세 준비물": 3000}, [])
    try:
        status, payload = api.handle("POST", "/api/keywords/board", {},
                                     json.dumps({"query": "예비초등 준비물"}).encode("utf-8"))
    finally:
        naver.analyze = original_analyze
        keywordboard.fetch_docs = original_fetch_docs
    check("POST /api/keywords/board", status == 200 and len(payload["rows"]) == 3
          and payload["rows"][0]["docs"] == 150000, str(status))
    check("보드에 제목 조합", len(payload["titles"]) == 8 and payload["titles"][0].startswith("예비초등 준비물"))
    check("보드에 상위 글", payload["blog"] and payload["blog"]["items"][0]["title"] == "상위 글")
    check("보드 응답에 안내 문구", bool(payload.get("message")))

    def broken_analyze(query, *args, **kwargs):
        raise scraper.FetchError("네이버 키를 넣어 주세요.")

    naver.analyze = broken_analyze
    try:
        status, payload = api.handle("POST", "/api/keywords/board", {},
                                     json.dumps({"query": "예비초등 준비물"}).encode("utf-8"))
    finally:
        naver.analyze = original_analyze
    check("키가 없어도 보드 열림", status == 200 and payload["rows"] == []
          and payload["titles"] and payload["warnings"], str(status))
    status, payload = api.handle("POST", "/api/keywords/board", {}, b"{}")
    check("키워드 없으면 400", status == 400 and "키워드" in payload.get("error", ""), str(status))

print("== v4.3 장문 원고·카드 프롬프트 ==")
rich_prompt = prompts.build_generate_prompt(
    post_type="review", memo="메모", title_hint="", material="글감", summary={},
    factline=True, chem_view=False)
check("기본 길이는 넉넉하게(1,800자 이상)", prompts.DEFAULT_LENGTH == "rich"
      and prompts.length_preset("")["id"] == "rich" and "1,800~2,200자" in rich_prompt,
      prompts.length_preset("")["label"])
check("다섯 단계 구성 지시", all(mark in rich_prompt for mark in
      ("① 공감되는 도입", "② 특징과 디테일", "③ 실제 사용감", "④ 장단점과 아쉬운 점", "⑤ 추천 대상")),
      rich_prompt[:40])
check("문단·소제목 수 지시", "문단 10~15개" in rich_prompt and "소제목 4~5개" in rich_prompt)
check("길이 채우려 지어내지 않기", "지어내지 않는다" in rich_prompt)
normal_prompt = prompts.build_generate_prompt(
    post_type="info", memo="", title_hint="", material="x", summary={}, factline=False,
    chem_view=False, length="normal")
long_prompt = prompts.build_generate_prompt(
    post_type="info", memo="", title_hint="", material="x", summary={}, factline=False,
    chem_view=False, length="long")
check("보통 길이 선택", "1,500~1,800자" in normal_prompt and "1,800~2,200자" not in normal_prompt)
check("아주 길게 선택", "2,400~3,000자" in long_prompt)
check("모르는 길이 값은 기본값", prompts.length_preset("huge")["id"] == "rich"
      and prompts.length_preset("LONG")["id"] == "long")
extend_prompt = prompts.build_extend_prompt(title="치약 후기", body="짧은 글", target="1,800~2,200자",
                                           min_chars=1800, post_type="review", memo="메모")
check("늘리기 프롬프트", "빠진 살을 붙여" in extend_prompt and "1,800~2,200자" in extend_prompt
      and "이미 있는 문단은 지우거나" in extend_prompt, extend_prompt[:40])
card_prompt = prompts.build_card_prompt("제목", "본문입니다.", ["#치약"], "7세 치약")
check("카드 프롬프트에 디자인 목록", all(word in card_prompt for word in
      ("cream", "editorial", "charcoal", "sage", "rose", "sky", "sand",
       "polaroid", "magazine", "grid", "terracotta", "lavender", "olive", "midnight")))
check("카드 프롬프트 글자 규칙", "제품 이름만" in card_prompt and "30~60자" in card_prompt
      and '"product"' in card_prompt, card_prompt[:60])
image_prompt = prompts.build_image_query_prompt("치약", "본문", ["#치약"], post_type="review")
check("사진 검색어 프롬프트가 건물 금지", "건물·거리·풍경·지도" in image_prompt
      and "skincare cream jar flatlay" in image_prompt)
place_image_prompt = prompts.build_image_query_prompt("강릉", "본문", [], post_type="place")
check("여행 글만 건물 허용", "여행·나들이·맛집 글" in place_image_prompt
      and "건물·거리·풍경·지도" not in place_image_prompt)

print("== v4.3 초반 카드: 원고에서 뽑기 ==")
check("카드 디자인 14가지", len(cardmaker.CARD_PRESETS) == 14
      and [p["id"] for p in cardmaker.CARD_PRESETS][:3] == ["cream", "editorial", "charcoal"],
      str([p["id"] for p in cardmaker.CARD_PRESETS]))
check("v4.6.0 새 디자인 7가지가 들어 있음",
      [p["id"] for p in cardmaker.CARD_PRESETS][7:] ==
      ["polaroid", "magazine", "grid", "terracotta", "lavender", "olive", "midnight"]
      and len(set(cardmaker.PRESET_IDS)) == 14, str(cardmaker.PRESET_IDS))
check("카드가 없어도 추천 용도가 있다", all(p.get("use") and p.get("label") for p in cardmaker.CARD_PRESETS))
check("화장품 글은 로즈", cardmaker.guess_preset("겨울 풋크림 솔직후기 화장품") == "rose")
check("육아 글은 스카이", cardmaker.guess_preset("예비초등 가방 준비물") == "sky")
check("맛집 글은 샌드", cardmaker.guess_preset("강릉 맛집 다녀온 후기") == "sand")
check("정보 글은 에디토리얼", cardmaker.guess_preset("지원금 신청 방법 총정리") == "editorial")
check("기본은 크림", cardmaker.guess_preset("") == "cream")
check("사진·추억 글은 폴라로이드", cardmaker.guess_preset("첫생일 사진 앨범 정리") == "polaroid",
      cardmaker.guess_preset("첫생일 사진 앨범 정리"))
check("신제품·화보 글은 매거진", cardmaker.guess_preset("신제품 컬렉션 화보") == "magazine",
      cardmaker.guess_preset("신제품 컬렉션 화보"))
check("공부·계획 글은 모눈 노트", cardmaker.guess_preset("공부 계획 노트") == "grid",
      cardmaker.guess_preset("공부 계획 노트"))
check("주방·홈카페 글은 테라코타", cardmaker.guess_preset("홈카페 커피 식기") == "terracotta",
      cardmaker.guess_preset("홈카페 커피 식기"))
check("선물·향 글은 라벤더", cardmaker.guess_preset("선물 포장 향초") == "lavender",
      cardmaker.guess_preset("선물 포장 향초"))
check("장보기 글은 올리브", cardmaker.guess_preset("장보기 채소 반찬") == "olive",
      cardmaker.guess_preset("장보기 채소 반찬"))
check("테크 글은 미드나잇", cardmaker.guess_preset("스마트폰 충전기 리뷰") == "midnight",
      cardmaker.guess_preset("스마트폰 충전기 리뷰"))
fake_card = cardmaker.fallback_card("일곱 살이 혼자 열기엔 버거운 치약 뚜껑",
                                    "요즘 아들 치약을 바꿔 봤어요.\n\n향은 은은했어요.\n================\n",
                                    ["#치약"])
check("키 없이 제목·본문 뽑기", fake_card["title"] and len(fake_card["body"]) > 5
      and fake_card["preset"] in cardmaker.PRESET_IDS, str(fake_card)[:80])
check("카드 글자에서 특수기호 제거", "=" not in fake_card["body"] and "★" not in fake_card["body"])
check("이모지·마크다운 걷어 내기", cardmaker.clean_text("★ #제목★ 😀 정리", 30).find("★") < 0
      and "#" not in cardmaker.clean_text("# 제목"))

print("== v4.5.1 초반 카드: 제목은 제품 이름만 ==")
check("검색어에서 제품 이름만 뽑기", cardmaker.product_name("로이어 크림 50ml 솔직후기") == "로이어 크림",
      cardmaker.product_name("로이어 크림 50ml 솔직후기"))
check("쉼표 뒤 부제는 버림", cardmaker.product_name("알레시 티슈케이스, 주방이 깔끔해졌어요") == "알레시 티슈케이스",
      cardmaker.product_name("알레시 티슈케이스, 주방이 깔끔해졌어요"))
check("제목에서도 제품 이름", cardmaker.product_name("", "세인트존스 호텔 솔직 후기") == "세인트존스 호텔",
      cardmaker.product_name("", "세인트존스 호텔 솔직 후기"))
check("긴 문장은 제품 이름 아님", cardmaker.product_name("일곱 살이 혼자 열기엔 버거운 치약 뚜껑") == "",
      cardmaker.product_name("일곱 살이 혼자 열기엔 버거운 치약 뚜껑"))
check("제품 이름 속 글자는 건드리지 않음", cardmaker.product_name("알레시 정리함 수납함") == "알레시 정리함 수납함",
      cardmaker.product_name("알레시 정리함 수납함"))
check("제품 이름이 없으면 빈 값", cardmaker.product_name("", "") == "")
product_fallback = cardmaker.fallback_card("로이어 크림 50ml 솔직후기",
                                           "요즘 아이 크림을 바꿔 봤어요. 향이 은은했어요.",
                                           ["#크림"], "로이어 크림 50ml 후기")
check("키 없이도 카드 제목은 제품 이름", product_fallback["title"] == "로이어 크림"
      and len(product_fallback["body"]) > 5, str(product_fallback)[:80])
no_product_fallback = cardmaker.fallback_card("일곱 살이 혼자 쓰기엔 뚜껑이 뻑뻑한 어린이 치약 솔직후기",
                                              "요즘 아들 치약을 바꿔 봤어요.", ["#치약"])
check("제품 이름 못 찾으면 제목을 26자 안으로", no_product_fallback["title"]
      and len(no_product_fallback["title"]) <= 26, no_product_fallback["title"])
no_key_card = cardmaker.from_draft({}, "치약 후기", "요즘 아들 치약을 바꿔 봤어요. 뚜껑이 뻑뻑해요.")
check("키 없어도 카드 채우기", no_key_card["used_gemini"] is False
      and no_key_card["card"]["title"] and "키가 없어" in no_key_card["message"],
      no_key_card["message"][:40])
original_card_json = gemini.generate_json
try:
    gemini.generate_json = lambda *a, **k: {
        "product": "로이어 크림", "title": "일곱 살이 혼자 열기엔 버거운 크림 뚜껑 두 달 써 본 기록",
        "body": "두 달 써 보니 향은 좋고 흡수가 빨랐어요.", "quote": "향은 은은해요",
        "preset": "rose", "reason": "뷰티 리뷰라서"}
    product_card = cardmaker.from_draft({"gemini_api_key": "AIzaFAKE"}, "로이어 크림 두 달 후기",
                                        "요즘 아이 크림을 바꿔 봤어요. 뚜껑이 커서 좋았어요.",
                                        ["#크림"], "로이어 크림 50ml 후기")
    check("제미나이 카드 제목도 제품 이름만", product_card["card"]["title"] == "로이어 크림",
          product_card["card"]["title"])
    check("카드 본문은 그대로", "두 달 써 보니" in product_card["card"]["body"],
          product_card["card"]["body"])
    gemini.generate_json = lambda *a, **k: {
        "title": "일곱 살 손엔 뻑뻑한 치약 뚜껑", "body": "일주일 써 보니 향은 좋고 거품은 적었어요.",
        "quote": "향은 은은해요", "preset": "rose", "reason": "뷰티 리뷰라서"}
    made_card = cardmaker.from_draft({"gemini_api_key": "AIzaFAKE", "model": "gemini-3.5-flash-lite"},
                                     "치약 후기", "요즘 아들 치약을 바꿔 봤어요. 뚜껑이 뻑뻑해요.")
    check("제미나이가 카드 뽑기", made_card["used_gemini"] is True
          and made_card["card"]["preset"] == "rose" and "★" not in made_card["card"]["title"],
          str(made_card["card"])[:80])
    gemini.generate_json = lambda *a, **k: {"title": "카드", "body": "본문", "preset": "보라색"}
    odd_card = cardmaker.from_draft({"gemini_api_key": "AIzaFAKE"}, "아들 치약 후기",
                                    "요즘 아들 치약을 바꿔 봤어요. 뚜껑이 뻑뻑해요.")
    check("없는 디자인은 글로 보고 고름", odd_card["card"]["preset"] in cardmaker.PRESET_IDS
          and odd_card["card"]["preset"] == "sky", odd_card["card"]["preset"])
    gemini.generate_json = lambda *a, **k: (_ for _ in ()).throw(gemini.GeminiError("한도 초과", 429))
    broken_card = cardmaker.from_draft({"gemini_api_key": "AIzaFAKE"}, "아들 치약 후기",
                                       "요즘 아들 치약을 바꿔 봤어요. 뚜껑이 뻑뻑해요.")
    check("카드 실패해도 첫머리로 채움", broken_card["used_gemini"] is False
          and broken_card["card"]["title"] and "읽지 못해" in broken_card["message"],
          broken_card["message"][:40])
finally:
    gemini.generate_json = original_card_json
try:
    cardmaker.from_draft({}, "", "")
    check("빈 원고는 카드 안 만듬", False)
except ValueError as exc:
    check("빈 원고는 카드 안 만듬", "원고" in str(exc), str(exc)[:30])

print("== v4.3 사진: 건물·풍경·옛 사진 걷어 내기 ==")
check("건물 사진은 제품 글에서 제외", not free_images.scene_allowed("Museum of Fine Arts building")
      and not free_images.scene_allowed("Facade of a cathedral")
      and not free_images.scene_allowed("Aerial view of city"))
check("여행 글에서는 건물 허용", free_images.scene_allowed("Museum of Fine Arts building",
                                                        allow_buildings=True)
      and free_images.scene_allowed("A street in Seoul", allow_buildings=True))
check("지도·초상화·옛 사진은 언제나 제외", not free_images.scene_allowed("Map of Seoul")
      and not free_images.scene_allowed("Portrait of a woman")
      and not free_images.scene_allowed("19th century postcard")
      and not free_images.scene_allowed("Satellite image of Korea", allow_buildings=True))
check("사물·질감 사진은 통과", free_images.scene_allowed("Cosmetic cream jar on a wooden shelf")
      and free_images.scene_allowed("Hands applying moisturizer", "", "", "Category:Cosmetics"))
check("건물 분류도 제외", not free_images.scene_allowed("Cream jar", "", "", "Category:Buildings"))

BUILDING_JSON = {"query": {"pages": [
    {"pageid": 11, "title": "File:National Museum building.jpg",
     "categories": [{"title": "Category:Museums"}],
     "imageinfo": [{"mime": "image/jpeg", "width": 3000, "height": 2000,
                    "url": "https://upload.wikimedia.org/museum.jpg",
                    "thumburl": "https://thumb.wikimedia.org/thumb/museum.jpg/1400px-museum.jpg",
                    "descriptionurl": "https://commons.wikimedia.org/wiki/File:museum.jpg",
                    "extmetadata": {"LicenseShortName": {"value": "CC0"},
                                    "License": {"value": "cc0"}}}]},
    {"pageid": 12, "title": "File:Face cream jar on a shelf.jpg",
     "categories": [{"title": "Category:Cosmetics"}],
     "imageinfo": [{"mime": "image/jpeg", "width": 2000, "height": 1400,
                    "url": "https://upload.wikimedia.org/cream.jpg",
                    "thumburl": "https://thumb.wikimedia.org/thumb/cream.jpg/1400px-cream.jpg",
                    "descriptionurl": "https://commons.wikimedia.org/wiki/File:cream.jpg",
                    "extmetadata": {"LicenseShortName": {"value": "CC0"},
                                    "License": {"value": "cc0"}}}]},
]}}
original_json = free_images._json
free_images._json = lambda *a, **k: BUILDING_JSON
try:
    product_shots = free_images.search_commons("cream jar")
    place_shots = free_images.search_commons("cream jar", allow_buildings=True)
finally:
    free_images._json = original_json
check("제품 글 사진은 사물만", len(product_shots) == 1
      and "cream" in product_shots[0]["title"].lower(),
      str([item["title"] for item in product_shots]))
check("여행 글은 박물관도 나옴", len(place_shots) == 2, str(len(place_shots)))

captured_flags = []
def fake_search_for_suggest(cfg, queries, per_query=4, limit=12, allow_buildings=False):
    captured_flags.append(allow_buildings)
    return {"images": [], "notices": [], "sources": {},
            "queries": free_images.normalize_queries(queries), "with_caption": False}

original_search = free_images.search
free_images.search = fake_search_for_suggest
try:
    empty = free_images.suggest({}, "풋크림 후기", "발뒤꿈치가 갈라져서 크림을 바꿨어요.", ["#풋크림"])
    check("제품 글은 건물을 찾지 않음", captured_flags and captured_flags[0] is False,
          str(captured_flags))
    check("사진 0장이면 억지로 안 채움", empty["images"] == []
          and "억지로 넣지 않았어요" in empty["message"], empty["message"][:60])
    captured_flags.clear()
    free_images.suggest({}, "강릉 바다 여행", "동해 바다를 보고 왔어요.", ["#강릉"], post_type="place")
    check("여행 글은 건물 허용", captured_flags and captured_flags[0] is True, str(captured_flags))
finally:
    free_images.search = original_search

SAFE_IMG = {"id": "commons:99", "source": "commons", "source_label": "위키미디어 커먼즈",
            "title": "Hand cream tube on table", "thumb_url": "https://t/99.jpg",
            "download_url": "https://u/99.jpg", "page_url": "https://c/99",
            "width": 1600, "height": 1000, "author": "A",
            "license": free_images.LICENSE_INFO["cc0"]}
calls = {"n": 0}
def fake_search_two_step(cfg, queries, per_query=4, limit=12, allow_buildings=False):
    calls["n"] += 1
    images = [] if calls["n"] == 1 else [dict(SAFE_IMG, query_index=0,
                                             query=queries[0]["query"], placement="")]
    return {"images": images, "notices": [], "sources": {"commons": len(images)},
            "queries": free_images.normalize_queries(queries), "with_caption": False}

original_search = free_images.search
free_images.search = fake_search_two_step
original_gen = gemini.generate_json
free_images._json = original_json
try:
    gemini.generate_json = lambda *a, **k: (_ for _ in ()).throw(gemini.GeminiError("없음", 429))
    safe_made = free_images.suggest({}, "겨울 풋크림", "각질이 심해서 크림을 바꿨어요.", ["#풋크림"])
    check("사진이 모자라면 안전한 검색어로 재시도", safe_made["used_safe_fallback"] is True
          and len(safe_made["images"]) == 1, str(len(safe_made["images"])))
    check("그래도 모자라면 솔직히 적게", "1장만 찾았어요" in safe_made["message"],
          safe_made["message"][:60])
finally:
    free_images.search = original_search
    gemini.generate_json = original_gen

print("== v4.3 원고 길이·늘리기 API ==")
with tempfile.TemporaryDirectory() as tmp:
    storage.DATA_DIR = Path(tmp)
    storage.POSTS_DIR = Path(tmp) / "posts"
    storage.CONFIG_PATH = Path(tmp) / "config.json"
    storage.ensure_dirs()
    storage.save_config({"gemini_api_key": "AIzaFAKE1234567890"})
    original_json_gen = gemini.generate_json
    original_related = myblog.related
    original_cache = myblog.load_cache
    myblog.load_cache = lambda: {"posts": []}
    myblog.related = lambda text, limit=3: []
    prompts_seen = []
    short_body = "짧은 본문이에요.\n\n그래도 써 봤어요."
    long_body = ("짧은 본문이에요.\n\n그래도 써 봤어요.\n\n" + ("빈틈을 채우는 이야기를 더 적어 봅니다. " * 80))

    def two_step(api_key, model, prompt, **kwargs):
        prompts_seen.append(prompt)
        if "빠진 살" in prompt:
            return {"body": long_body}
        return {"titles": ["치약 후기"], "body": short_body, "factcheck": [],
                "tags": ["#치약"], "internal_links": []}

    gemini.generate_json = two_step
    try:
        status, payload = api.handle("POST", "/api/generate", {}, json.dumps({
            "type": "review", "memo": "메모", "material": "글감", "length": "long"}).encode("utf-8"))
    finally:
        gemini.generate_json = original_json_gen
        myblog.related = original_related
        myblog.load_cache = original_cache
    meta = payload.get("meta", {})
    check("길이 값이 응답에 담김", meta.get("length") == "long"
          and meta.get("target") == "2,400~3,000자" and meta.get("min_chars") == 2400, str(meta))
    check("짧으면 한 번 더 채움", meta.get("extended") is True
          and abs(meta.get("chars", 0) - len(long_body)) <= 2, str(meta.get("chars")))
    check("늘리기 요청을 한 번만 보냄", len(prompts_seen) == 2 and "빠진 살" in prompts_seen[1],
          str(len(prompts_seen)))
    check("원고는 목표 분량으로", meta.get("chars", 0) >= 1800, str(meta.get("chars")))

    gemini.generate_json = lambda *a, **k: {"titles": ["t"], "body": short_body,
                                            "factcheck": [], "tags": [], "internal_links": []}
    original_related = myblog.related
    myblog.related = lambda text, limit=3: []
    try:
        status, payload = api.handle("POST", "/api/generate", {}, json.dumps({
            "memo": "메모", "length": "normal"}).encode("utf-8"))
    finally:
        gemini.generate_json = original_json_gen
        myblog.related = original_related
    check("늘리기 실패해도 원고 유지", status == 200 and payload["result"]["body"] == short_body
          and payload["meta"]["short"] is True, str(status))

with tempfile.TemporaryDirectory() as tmp:
    storage.DATA_DIR = Path(tmp)
    storage.POSTS_DIR = Path(tmp) / "posts"
    storage.CONFIG_PATH = Path(tmp) / "config.json"
    storage.ensure_dirs()
    storage.save_config({"gemini_api_key": "AIzaFAKE1234567890"})
    original_gen = gemini.generate_json
    original_related = myblog.related
    original_cache = myblog.load_cache
    myblog.load_cache = lambda: {"posts": []}
    myblog.related = lambda text, limit=3: []
    marked_body = "짧은 본문이에요.\n\n[소소의 3줄 팩폭 요약]\n솔직히 이건 흠: 뚜껑\n이런 분은 사지 마세요: 아이\n내 지갑 재구매 의사: 70%"

    def drop_marker(api_key, model, prompt, **kwargs):
        if "빠진 살" in prompt:
            return {"body": "빈틈만 채운 긴 글이에요. " * 120}
        return {"titles": ["t"], "body": marked_body, "factcheck": [], "tags": [],
                "internal_links": []}

    gemini.generate_json = drop_marker
    try:
        status, payload = api.handle("POST", "/api/generate", {}, json.dumps({
            "memo": "메모", "length": "rich"}).encode("utf-8"))
    finally:
        gemini.generate_json = original_gen
        myblog.related = original_related
        myblog.load_cache = original_cache
    check("형식 깨지는 늘리기는 거절", status == 200 and payload["meta"]["extended"] is False
          and payload["result"]["body"] == marked_body, str(payload["meta"])[:60])
    check("늘리기를 거절해도 원고 유지", "[소소의 3줄 팩폭 요약]" in payload["result"]["body"])

print("== v4.3 카드·사진 API ==")
with tempfile.TemporaryDirectory() as tmp:
    storage.DATA_DIR = Path(tmp)
    storage.POSTS_DIR = Path(tmp) / "posts"
    storage.CONFIG_PATH = Path(tmp) / "config.json"
    storage.ensure_dirs()
    status, payload = api.handle("POST", "/api/card/from-draft", {},
                                 json.dumps({"title": "아들 치약 후기",
                                             "body": "요즘 아들 치약을 바꿔 봤어요. 뚜껑이 뻑뻑해요.",
                                             "tags": ["#치약"]}).encode("utf-8"))
    check("POST /api/card/from-draft", status == 200 and payload["card"]["title"]
          and payload["card"]["preset"] in cardmaker.PRESET_IDS, str(status))
    check("카드 API 에 디자인 목록", len(payload.get("presets") or []) == 14)
    status, payload = api.handle("POST", "/api/card/from-draft", {}, b"{}")
    check("빈 카드 요청은 400", status == 400 and "원고" in payload.get("error", ""), str(status))
    status, payload = api.handle("GET", "/api/card/presets", {}, b"")
    check("GET /api/card/presets", status == 200 and payload["default"] == "cream"
          and len(payload["presets"]) == 14, str(status))

    original_suggest = free_images.suggest
    original_ai = ai_image.generate

    def fake_suggest(cfg, title, body, tags, keyword, count=3, post_type="review", allow_buildings=None):
        return {"keywords": ["cream jar"], "keywords_ko": ["크림"],
                "plan": [{"query": "cream jar", "query_ko": "크림", "scene": "크림 통",
                          "placement": "첫 문단 뒤"}],
                "images": [{"id": "commons:1", "source": "commons", "title": "t",
                            "license": {"label": "무료", "badge": "free"}}],
                "used_gemini": True, "message": "1장 골랐어요", "notices": [],
                "sources": {"commons": 1}}

    free_images.suggest = fake_suggest
    ai_image.generate = lambda key, prompt, model="", timeout=120: {
        "data_url": "data:image/png;base64," + AI_B64, "mime": "image/png",
        "model": "gemini-3.5-flash-image", "prompt": prompt}
    try:
        status, payload = api.handle("POST", "/api/free-images/suggest", {},
                                     json.dumps({"title": "풋크림", "body": "본문", "ai": True,
                                                 "type": "review"}).encode("utf-8"))
    finally:
        free_images.suggest = original_suggest
        ai_image.generate = original_ai
    check("AI+추천사진 한 번에", status == 200 and payload["images"][0]["source"] == "ai"
          and payload["ai"]["made"], str(status))
    check("AI 사진 뒤에 무료 사진", len(payload["images"]) == 2 and payload["images"][1]["source"] == "commons")

    def broken_ai(key, prompt, model="", timeout=120):
        raise ai_image.AiImageError("이 키로는 이미지 모델을 쓸 수 없어요.", "no_model")

    free_images.suggest = fake_suggest
    ai_image.generate = broken_ai
    try:
        status, payload = api.handle("POST", "/api/free-images/suggest", {},
                                     json.dumps({"title": "풋크림", "body": "본문", "ai": True}).encode("utf-8"))
    finally:
        free_images.suggest = original_suggest
        ai_image.generate = original_ai
    check("AI 실패해도 무료 사진 유지", status == 200 and len(payload["images"]) == 1
          and "무료 사진만" in payload["message"], payload["message"][-40:])

print("== v4.7.0 3줄 팩폭 요약 카드 ==")
DRAFT_WITH_FACTS = (
    "요즘 일곱 살 아들이 쓰는 치약을 바꿔 봤어요.\n\n"
    "뚜껑이 뻑뻑해서 혼자서는 잘 안 열리더라고요.\n\n"
    "[사진 1: 아침에 아이가 혼자 치약을 짜는 모습]\n\n"
    "[소소의 3줄 팩폭 요약]\n"
    "솔직히 이건 흠: 뚜껑이 일곱 살 손에는 뻑뻑해요.\n"
    "이런 분은 사지 마세요: 혼자서 꼭 짜서 써야 하는 아이.\n"
    "내 지갑 재구매 의사: 70%\n"
)
facts = factcard.extract(DRAFT_WITH_FACTS, "아들 치약 후기")
check("세 줄을 라벨·내용으로 나눔",
      [row["text"] for row in facts["items"]] == ["뚜껑이 일곱 살 손에는 뻑뻑해요",
                                                  "혼자서 꼭 짜서 써야 하는 아이", "70%"],
      str([row["text"] for row in facts["items"]]))
check("라벨이 카드 칸 이름으로", [row["label"] for row in facts["items"]]
      == ["솔직히 이건 흠", "이런 분은 사지 마세요", "내 지갑 재구매 의사"],
      str([row["label"] for row in facts["items"]]))
check("재구매 퍼센트를 따로", facts["percent"] == "70%", facts["percent"])
check("원고에서 그대로 가져옴", facts["source"] == "draft" and facts["found"])
check("사진 자리 안내는 안 가져옴", "사진" not in " ".join(facts["lines"]))

facts2 = factcard.extract(
    "[소소의 3줄 팩폭 요약]\n- 솔직히 이건 흠：향이 제 취향은 아니었어요\n"
    "- 이런 분은 사지 마세요: 향에 예민한 분\n- 내 지갑 재구매 의사: 다시 살 의사 40%")
check("불릿·전각 콜론도 읽음", facts2["items"][0]["text"] == "향이 제 취향은 아니었어요"
      and facts2["items"][1]["text"] == "향에 예민한 분"
      and facts2["percent"] == "40%", str([r["text"] for r in facts2["items"]]))

facts3 = factcard.extract("[소소의 3줄 팩폭 요약]\n솔직히 이건 흠: 뚜껑이 뻑뻑해요\n\n[태그]\n#치약 #육아")
check("다음 섹션 앞에서 멈춤", len([r for r in facts3["items"] if r["text"]]) == 1
      and "#치약" not in " ".join(facts3["lines"]), str(facts3["lines"]))

facts4 = factcard.extract("본문만 있어요. 그런데 뚜껑이 아쉬웠어요. 혼자 쓰기는 불편했어요.")
check("3줄이 없으면 본문에서 찾음", facts4["source"] == "guessed"
      and facts4["items"][0]["text"] and "아쉬" in facts4["items"][0]["text"],
      facts4["items"][0]["text"])
check("못 찾으면 빈 채로 두고 안내", factcard.extract("짧은 글")["source"] == "empty"
      and "직접" in factcard.extract("짧은 글")["message"])

print("== v4.7.0 카드 글자체 ==")
font_ids = [item["id"] for item in cardmaker.CARD_FONTS]
check("글자체 기본 + 무료 5가지", font_ids == ["system", "gothic", "myeongjo", "gowun", "jua", "pen"],
      str(font_ids))
check("기본 글자체 id", cardmaker.DEFAULT_FONT == "system" and cardmaker.normalize_font("JUA") == "jua")
check("없는 글자체는 빈 값", cardmaker.normalize_font("comic") == "")
font_dir = BASE / "fonts"
missing = []
for item in cardmaker.CARD_FONTS:
    for name in item["files"]:
        path = font_dir / name
        if not path.is_file() or path.read_bytes()[:4] != b"wOF2":
            missing.append(name)
check("글꼴 파일이 fonts/ 에 woff2 로 있음", not missing, str(missing))
check("글꼴마다 라이선스 문서", all((font_dir / ("OFL-%s.txt" % fam)).is_file()
                              for fam in ("nanumgothic", "nanummyeongjo", "gowunbatang", "jua",
                                          "nanumpenscript")))
css = (BASE / "static" / "fonts.css").read_text(encoding="utf-8")
check("fonts.css 에 8개 @font-face", css.count("@font-face") == 8, str(css.count("@font-face")))
check("fonts.css 가 fonts/ 를 가리킴", "../fonts/NanumGothic-Regular.woff2" in css
      and "../fonts/Jua-Regular.woff2" in css)
html = (BASE / "static" / "index.html").read_text(encoding="utf-8")
check("화면에 글자체 6칸", html.count('class="font-choice') == 6
      and 'id="fontRow"' in html, str(html.count('class="font-choice')))
check("화면이 fonts.css 를 불러옴", 'href="/fonts.css"' in html)
app_js = (BASE / "static" / "app.js").read_text(encoding="utf-8")
check("화면 글자체 id 가 서버와 같음", all(("  %s: {" % key) in app_js for key in
                                   ("system", "gothic", "myeongjo", "gowun", "jua", "pen")))
check("고른 글자체가 카드 두 종류에 적용",
      "CARD_FONT = stacks.sans" in app_js and "CARD_SERIF = stacks.serif" in app_js
      and "function drawFactCard" in app_js and "fontReady(id)" in app_js)
check("3줄 카드 화면 요소", all(tag in html for tag in ("factCanvas", "btnFactFill", "factText1")))

with tempfile.TemporaryDirectory() as tmp:
    storage.DATA_DIR = Path(tmp)
    storage.POSTS_DIR = Path(tmp) / "posts"
    storage.CONFIG_PATH = Path(tmp) / "config.json"
    status, payload = api.handle("GET", "/api/card/fonts", {}, b"")
    check("GET /api/card/fonts", status == 200 and len(payload.get("fonts") or []) == 6
          and payload.get("default") == "system", str(status))
    status, payload = api.handle("GET", "/api/card/presets", {}, b"")
    check("presets 응답에도 글자체", status == 200 and len(payload.get("fonts") or []) == 6)
    status, payload = api.handle("POST", "/api/card/facts", {},
                                 json.dumps({"title": "치약", "body": DRAFT_WITH_FACTS}).encode("utf-8"))
    check("POST /api/card/facts", status == 200 and payload["facts"]["percent"] == "70%",
          str(status))
    status, payload = api.handle("POST", "/api/card/facts", {}, b"{}")
    check("빈 팩폭 요청은 400", status == 400 and "원고" in payload.get("error", ""), str(status))

print("== v4.7.0 [카드 이미지용] ==")
prompt = prompts.build_generate_prompt(post_type="review", memo="메모", title_hint="", material="글감",
                                       summary={}, factline=True, chem_view=False)
check("원고 프롬프트에 [카드 이미지용]", "[카드 이미지용]" in prompt)
check("카드 제목·본문을 JSON 으로 받음", '"card_title"' in prompt and '"card_body"' in prompt)
check("태그 밑에 적으라고 함", prompt.index("[카드 이미지용]") < prompt.index("[내 메모 - 이 내용을 반드시 살린다]"))
image_text = cardmaker.card_image_text("로이어 크림 후기", "향은 좋고 거품은 적었어요\n뚜껑이 뻑뻑했고요\n연습하는 아이에게 맞아요")
check("카드 이미지용 제목은 제품 이름만", image_text["title"] == "로이어 크림", image_text["title"])
check("카드 본문은 세 줄", len(image_text["lines"]) == 3, str(image_text["lines"]))
check("긴 본문도 세 줄까지만", len(cardmaker.card_image_text("크림", "\n".join("줄%d" % i for i in range(1, 6)))["lines"]) == 3)

with tempfile.TemporaryDirectory() as tmp:
    storage.DATA_DIR = Path(tmp)
    storage.POSTS_DIR = Path(tmp) / "posts"
    storage.CONFIG_PATH = Path(tmp) / "config.json"
    storage.save_config({"gemini_api_key": "AIzaFAKE1234567890", "model": "gemini-3.8-flash"})
    original_json = gemini.generate_json
    original_related = myblog.related
    original_cache = myblog.load_cache
    myblog.load_cache = lambda: {"posts": []}
    myblog.related = lambda text, limit=3: []
    gemini.generate_json = lambda *a, **k: {
        "titles": ["아들 치약 후기"], "body": "본문입니다. " * 200, "factcheck": [], "tags": ["#치약"],
        "card_title": "로이어 크림 후기", "card_body": "향은 좋고 거품은 적었어요\n뚜껑이 뻑뻑했고요"}
    try:
        status, payload = api.handle("POST", "/api/generate", {},
                                     json.dumps({"memo": "메모", "keyword": "로이어 크림"}).encode("utf-8"))
    finally:
        gemini.generate_json = original_json
        myblog.related = original_related
        myblog.load_cache = original_cache
    result = payload.get("result") or {}
    check("원고 응답에 [카드 이미지용] 제목", status == 200 and result.get("card_title") == "로이어 크림",
          str(result.get("card_title")))
    check("원고 응답에 [카드 이미지용] 본문 두 줄", result.get("card_body", "").count("\n") == 1
          and result.get("card_image", {}).get("lines"), repr(result.get("card_body")))

    storage.CONFIG_PATH.write_text(json.dumps({"gemini_api_key": "k"}), encoding="utf-8")
    gemini.generate_json = lambda *a, **k: {"titles": ["t"], "body": "본문입니다. " * 200,
                                            "factcheck": [], "tags": []}
    try:
        status, payload = api.handle("POST", "/api/generate", {},
                                     json.dumps({"memo": "메모"}).encode("utf-8"))
    finally:
        gemini.generate_json = original_json
    result = payload.get("result") or {}
    check("카드 글 없이도 원고는 나옴", status == 200 and result.get("card_title") == ""
          and result.get("card_body") == "", str(status))

print("== v4.7.1 카드 상단 문구 ==")
ui_html = (BASE / "static" / "index.html").read_text(encoding="utf-8")
ui_js = (BASE / "static" / "app.js").read_text(encoding="utf-8")
check("화면에 카드 상단 문구 칸", 'id="cardTop"' in ui_html and 'for="cardTop"' in ui_html)
check("상단 문구 칸은 24자까지", 'id="cardTop" type="text" maxlength="24"' in ui_html)
check("처음 값은 크림 노트 기본 문구", 'value="소소한 일상과 리뷰"' in ui_html)
top_chips = ("디자인 기본", "내돈내산 리얼 후기", "체험단 솔직 후기", "솔직 사용 후기",
             "직접 사용 리뷰", "표시 안 함")
check("상단 문구 칩 6가지", ui_html.count('class="chip top-chip') == 6
      and all(('>' + chip + '</button>') in ui_html for chip in top_chips[1:]),
      str(ui_html.count('class="chip top-chip')))
check("칩에 디자인 기본·표시 안 함이 있음", 'data-top="default"' in ui_html and 'data-top="none"' in ui_html)
check("추천 칩에 내돈내산 리얼 후기", 'data-top="내돈내산 리얼 후기"' in ui_html)
check("요약 카드 머리말·아래 문구 칸", 'id="factTop"' in ui_html and 'id="factFooter"' in ui_html)
check("요약 카드 기본 문구는 그대로", 'value="소소의 3줄 팩폭 요약"' in ui_html
      and 'value="직접 써 보고 남긴 솔직한 기록"' in ui_html)
check("상단 문구 함수", all(name in ui_js for name in ("function cardTopText(", "function cardTopDefault(",
                                                  "function setCardTop(", "function fitCardTop(")))
check("카드 그리는 곳마다 상단 문구를 씀", ui_js.count("cardTopText(preset)") >= 8,
      str(ui_js.count("cardTopText(preset)")))
preset_top_labels = ("소소한 일상과 리뷰", "에디토리얼", "오늘의 기록", "뷰티 리뷰", "생활 정보",
                     "소소의 기록", "POLAROID · 2026", "DECEMBER STORY", "체크 노트", "살림의 기록",
                     "소프트 무드", "오늘의 장보기", "TECH NOTE")
check("디자인마다 기본 상단 문구가 있음",
      all(("label: '%s'" % label) in ui_js or ("topText: '%s'" % label) in ui_js
          for label in preset_top_labels),
      str([label for label in preset_top_labels
           if ("label: '%s'" % label) not in ui_js and ("topText: '%s'" % label) not in ui_js]))
check("디자인을 바꾸면 기본 문구를 따라감",
      "state.cardTopTouched" in ui_js and ui_js.count("cardTopTouched") >= 4,
      str(ui_js.count("cardTopTouched")))
check("임시 저장에 상단 문구가 들어감", "cardTop: (" in ui_js and "draft.cardTop" in ui_js
      and "factTop: (" in ui_js and "draft.factFooter" in ui_js)
check("빈 문구도 되살림", "typeof draft.cardTop === 'string'" in ui_js)
check("버전 4.7.2", (BASE / "version.json").read_text(encoding="utf-8").count('"4.7.2"') == 1
      and "v4.7.2" in ui_html)

print("== v4.7.2 카드 본문 아래 문구 ==")
check("화면에 카드 본문 아래 문구 칸", 'id="cardQuote"' in ui_html and 'for="cardQuote"' in ui_html)
check("본문 아래 문구 칸은 36자까지", 'id="cardQuote" type="text" maxlength="36"' in ui_html)
check("칸 안내 문구", 'placeholder="예) 협찬 솔직 후기 · 비우면 표시 안 함"' in ui_html)
quote_chips = ("내돈내산 리얼 후기", "협찬템 솔직 후기", "체험단 솔직 후기", "직접 사용 리뷰", "표시 안 함")
check("본문 아래 문구 칩 5가짐", ui_html.count('class="chip quote-chip') == 5
      and all(('>' + chip + '</button>') in ui_html for chip in quote_chips),
      str(ui_html.count('class="chip quote-chip')))
check("칩에 표시 안 함이 있음", 'data-quote="none"' in ui_html)
# 칸 순서: 카드 본문 → 카드 본문 아래 문구 → 하단 서명
check("칸이 본문과 서명 사이에 있음",
      ui_html.index('id="cardBody"') < ui_html.index('id="cardQuote"') < ui_html.index('id="cardSign"'))
check("본문 아래 문구 함수", all(name in ui_js for name in ("function cardQuoteText(", "function putCardQuote(",
                                                     "function markCardQuoteChips(")))
check("카드 그리는 곳마다 본문 아래 문구를 씀", ui_js.count("cardQuoteText()") >= 4,
      str(ui_js.count("cardQuoteText()")))
check("원고에서 받은 문구를 칸에 함께 채움", "putCardQuote(card.quote || '', { quiet: true })" in ui_js)
check("임시 저장에 본문 아래 문구가 들어감", "cardQuote: cardQuoteText()," in ui_js
      and "typeof draft.cardQuote === 'string'" in ui_js)
check("빈 값도 되살림", "putCardQuote(draft.cardQuote, { quiet: true })" in ui_js)
ui_css = (BASE / "static" / "style.css").read_text(encoding="utf-8")
check("칩 모양 CSS", '.chip.quote-chip' in ui_css and '.quote-chips' in ui_css)
check("설명서에 본문 아래 문구 안내", "카드 본문 아래 문구" in (BASE / "README.txt").read_text(encoding="utf-8"))

print("\n결과: 통과 %d / 실패 %d" % (passed, failed))
sys.exit(1 if failed else 0)