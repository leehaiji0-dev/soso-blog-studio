#!/usr/bin/env bash
# 소소 블로그 스튜디오 로컬 API 테스트
# 사용: bash tests/test_api.sh [port]
set -u
PORT="${1:-8799}"
BASE="http://127.0.0.1:${PORT}"
cd "$(dirname "$0")/.." || exit 1
OUT="$(pwd)/tests/out"
mkdir -p "$OUT"
rm -f "$OUT"/*
# 시험이 진짜 data 폴더를 건드리지 않게 따로 저장한다.
export SOSO_DATA_DIR="$OUT/data"
rm -rf "$SOSO_DATA_DIR"
mkdir -p "$SOSO_DATA_DIR"

python3 server.py --port "$PORT" --no-browser > "$OUT/server.log" 2>&1 &
PID=$!
trap 'kill $PID 2>/dev/null; wait $PID 2>/dev/null' EXIT

for i in $(seq 1 40); do
  if curl -s -o /dev/null "$BASE/api/health"; then break; fi
  sleep 0.25
done

pass=0; fail=0
check() { # name expected_substring file
  local name="$1" needle="$2" file="$3"
  if grep -q -- "$needle" "$file"; then
    pass=$((pass+1)); printf '  OK   %-46s %s\n' "$name" "$needle"
  else
    fail=$((fail+1)); printf '  FAIL %-46s (기대: %s)\n' "$name" "$needle"
    head -c 400 "$file"; echo
  fi
}
get() { curl -s -o "$OUT/$3" -w '%{http_code}' "$BASE$1" ${2:+-X "$2"}; }
post() { # path body outfile
  curl -s -o "$OUT/$3" -w '%{http_code}' -X POST "$BASE$1" -H 'Content-Type: application/json' --data-binary "$2"
}

echo "== 0. 정적 파일 =="
code=$(curl -s -o "$OUT/index.html" -w '%{http_code}' "$BASE/")
echo "  GET / -> $code"
check "GET / (index.html)" "소소 블로그 스튜디오" "$OUT/index.html"
code=$(curl -s -o "$OUT/style.css" -w '%{http_code}' "$BASE/style.css")
check "GET /style.css" "--terra" "$OUT/style.css"
code=$(curl -s -o "$OUT/app.js" -w '%{http_code}' "$BASE/app.js")
check "GET /app.js" "doGenerate" "$OUT/app.js"
check "app.js 에 카드 상단 문구" "cardTopText" "$OUT/app.js"
check "index.html 에 카드 상단 문구 칸" "cardTopChips" "$OUT/index.html"
check "index.html 에 요약 카드 머리말 칸" "factFooter" "$OUT/index.html"
code=$(curl -s -o "$OUT/nope" -w '%{http_code}' "$BASE/../server.py")
echo "  GET /../server.py -> $code (차단 기대)"

echo "== 1. 기본 =="
curl -s "$BASE/api/health" -o "$OUT/health.json"
check "GET /api/health" '"ok": true' "$OUT/health.json"
check "버전 4.7.2" '"version": "4.7.2"' "$OUT/health.json"
check "앱 이름" '"name": "소소 블로그 스튜디오"' "$OUT/health.json"
curl -s "$BASE/api/config" -o "$OUT/config.json"
check "GET /api/config" '"blog_id": "leehaiji0"' "$OUT/config.json"
check "기본 모델은 3.5 라이트" '"model": "gemini-3.5-flash-lite"' "$OUT/config.json"
curl -s "$BASE/api/models" -o "$OUT/models.json"
check "GET /api/models 3.8 플래시" 'gemini-3.8-flash' "$OUT/models.json"
check "GET /api/models 예전 2.5 유지" 'gemini-2.5-flash-lite' "$OUT/models.json"
curl -s "$BASE/api/posts" -o "$OUT/posts0.json"
check "GET /api/posts (처음)" '"posts": \[\]' "$OUT/posts0.json"

echo "== 1-1. 내 말투 학습함 (v4) =="
curl -s "$BASE/api/examples" -o "$OUT/examples0.json"
check "GET /api/examples (처음)" '"total": 0' "$OUT/examples0.json"
post /api/examples '{"title":"테스트 예시 글","body":"요즘 일곱 살 아들이 쓰는 치약을 바꿔 봤어요.\n\n뚜껑이 뻑뻑해서 혼자서는 잘 안 열리더라고요.\n제가 열어 주면 그때는 잘 쓰는데, 아침에는 결국 저를 부르게 돼요."}' example_save.json >/dev/null
check "POST /api/examples 저장" '"total": 1' "$OUT/example_save.json"
check "예시 글 제목" '테스트 예시 글' "$OUT/example_save.json"
check "예시 글 글자수" '"chars": [4-9][0-9]' "$OUT/example_save.json"
EID=$(python3 -c "import json;print(json.load(open('$OUT/example_save.json'))['example']['id'])")
echo "  예시 글 id: $EID"
post /api/examples/active "{\"id\":\"$EID\",\"active\":false}" example_off.json >/dev/null
check "POST /api/examples/active 끄기" '"active": 0' "$OUT/example_off.json"
post /api/examples '{"title":"짧음","body":"짧아요"}' example_short.json >/dev/null
check "짧은 예시 글 400" '20자' "$OUT/example_short.json"
post /api/examples/active "{\"id\":\"$EID\",\"active\":true}" example_on.json >/dev/null
check "POST /api/examples/active 켜기" '"active": 1' "$OUT/example_on.json"
post /api/examples/style-guide '{}' example_guide_nokey.json >/dev/null
check "말투 요약 (키 없음)" 'API 키' "$OUT/example_guide_nokey.json"
code=$(curl -s -o "$OUT/example_del.json" -w '%{http_code}' -X DELETE "$BASE/api/examples/$EID")
check "DELETE /api/examples/{id}" '"deleted": true' "$OUT/example_del.json"
curl -s "$BASE/api/examples" -o "$OUT/examples1.json"
check "예시 글 삭제 후" '"total": 0' "$OUT/examples1.json"

echo "== 2. 1단계 스크랩 =="
post /api/scrape '{"url":"https://example.com"}' scrape.json >/dev/null
check "POST /api/scrape example.com" 'Example Domain' "$OUT/scrape.json"
post /api/scrape '{"url":"https://www.coupang.com/vp/products/123"}' scrape_coupang.json >/dev/null
check "POST /api/scrape 쿠팡(차단 안내)" '"ok": true\|자동 수집' "$OUT/scrape_coupang.json"
post /api/scrape '{"url":"ftp://bad"}' scrape_bad.json >/dev/null
check "POST /api/scrape 잘못된 주소" 'http' "$OUT/scrape_bad.json"
post /api/scrape '{"url":"서초구 예비초등 준비물"}' scrape_name.json >/dev/null
check "POST /api/scrape 이름은 이름 칸 안내" '이름' "$OUT/scrape_name.json"

echo "== 2-1. 이름만으로 글감 (키 없이) =="
post /api/topic-search '{"name":"아이원케어 데이워시 160ml"}' topic_name.json >/dev/null
check "POST /api/topic-search 이름" '"mode": "name"' "$OUT/topic_name.json"
check "이름이 글감 제목" '아이원케어 데이워시 160ml' "$OUT/topic_name.json"
check "키 없어도 2단계 안내" '2단계' "$OUT/topic_name.json"
post /api/topic-search '{}' topic_empty.json >/dev/null
check "POST /api/topic-search 빈 이름" '이름' "$OUT/topic_empty.json"
post /api/topic-search '{"name":"아이원케어 데이워시","images":[]}' topic_ok.json >/dev/null
check "POST /api/topic-search 정상" '"ok": true' "$OUT/topic_ok.json"
post /api/generate '{"type":"review","images":[{"mime_type":"image/jpeg","data":"AAAABBBBCCCCDDDDEEEEFFFFGGGGHHHHIIII","caption":"욕실 선반"}]}' gen_photo_nokey.json >/dev/null
check "POST /api/generate 사진만 (키 없음)" 'API 키' "$OUT/gen_photo_nokey.json"

echo "== 3. 제미나이 없이 호출 (안내 문구 확인) =="
post /api/summarize '{"text":"이 제품은 500밀리리터 용량이고 가격은 12,900원입니다. 성분은 정제수, 글리세린입니다."}' sum_nokey.json >/dev/null
check "POST /api/summarize (키 없음)" 'API 키' "$OUT/sum_nokey.json"
post /api/generate '{"type":"review","memo":"좋아요","material":""}' gen_nokey.json >/dev/null
check "POST /api/generate (키 없음)" 'API 키' "$OUT/gen_nokey.json"
post /api/generate '{"type":"review","memo":"","material":""}' gen_empty.json >/dev/null
check "POST /api/generate (빈 입력)" '글감' "$OUT/gen_empty.json"

echo "== 4. 보관함 저장/조회/삭제 =="
post /api/posts '{"kind":"글감","title":"테스트 글감","source":{"url":"https://example.com","title":"예시","text":"본문"},"tags":[]}' save.json >/dev/null
check "POST /api/posts 저장" '"kind": "글감"' "$OUT/save.json"
PID_SAVED=$(python3 -c "import json;print(json.load(open('$OUT/save.json'))['post']['id'])")
echo "  저장된 id: $PID_SAVED"
curl -s "$BASE/api/posts/$PID_SAVED" -o "$OUT/one.json"
check "GET /api/posts/{id}" '테스트 글감' "$OUT/one.json"
curl -s "$BASE/api/posts" -o "$OUT/posts1.json"
check "GET /api/posts (1건)" '"total": 1' "$OUT/posts1.json"
code=$(curl -s -o "$OUT/del.json" -w '%{http_code}' -X DELETE "$BASE/api/posts/$PID_SAVED")
check "DELETE /api/posts/{id}" '"deleted": true' "$OUT/del.json"
code=$(curl -s -o "$OUT/trav.json" -w '%{http_code}' "$BASE/api/posts/..%2F..%2Fetc")
echo "  GET /api/posts/../../etc -> $code (차단 기대)"

echo "== 5. 2단계 RSS / 공공데이터 =="
curl -s "$BASE/api/sources" -o "$OUT/sources.json"
check "GET /api/sources" '구글뉴스' "$OUT/sources.json"
post /api/feeds/fetch '{"url":"https://news.google.com/rss/search?q=%EC%9C%A1%EC%95%84&hl=ko&gl=KR&ceid=KR:ko","name":"구글뉴스"}' feed_google.json >/dev/null
check "POST /api/feeds/fetch 구글뉴스" '"count": [1-9]' "$OUT/feed_google.json"
post /api/feeds/fetch '{"url":"https://www.yna.co.kr/rss/news.xml","name":"연합뉴스"}' feed_yonhap.json >/dev/null
check "POST /api/feeds/fetch 연합뉴스" '"count": [1-9]' "$OUT/feed_yonhap.json"
post /api/feeds/fetch '{"id":"seoul-culture"}' feed_pubdata_nokey.json >/dev/null
check "POST /api/feeds/fetch 서울시(키 없음)" '서비스키' "$OUT/feed_pubdata_nokey.json"
post /api/sources '{"action":"add","name":"테스트","type":"rss","url":"https://example.com/rss"}' source_add.json >/dev/null
check "POST /api/sources 추가" '테스트' "$OUT/source_add.json"
post /api/sources '{"action":"reset"}' source_reset.json >/dev/null
check "POST /api/sources 기본값 복원" '연합뉴스' "$OUT/source_reset.json"

echo "== 6. 3단계 키워드 (키 없이) =="
post /api/keywords/analyze '{"query":"예비초등 준비물"}' kw_nokey.json >/dev/null
check "POST /api/keywords/analyze (키 없음)" '네이버 Open API' "$OUT/kw_nokey.json"

echo "== 6-1. 네이버 키 종류 (NAVER API HUB / 구 개발자센터) =="
curl -s "$BASE/api/config" -o "$OUT/config_naver.json"
check "키 종류 기본값 자동" '"naver_key_type": "auto"' "$OUT/config_naver.json"
post /api/config '{"naver_key_type":"hub"}' cfg_hub.json >/dev/null
check "키 종류 저장 (HUB)" '"naver_key_type": "hub"' "$OUT/cfg_hub.json"
post /api/config '{"naver_key_type":"???"}' cfg_hub_bad.json >/dev/null
check "이상한 키 종류는 무시" '"naver_key_type": "hub"' "$OUT/cfg_hub_bad.json"
post /api/config '{"naver_key_type":"legacy"}' cfg_legacy.json >/dev/null
check "키 종류 저장 (구 개발자센터)" '"naver_key_type": "legacy"' "$OUT/cfg_legacy.json"
post /api/config '{"naver_key_type":"auto"}' cfg_auto.json >/dev/null
check "키 종류 저장 (자동)" '"naver_key_type": "auto"' "$OUT/cfg_auto.json"
post /api/config/test '{"service":"naver"}' cfg_test_naver.json >/dev/null
check "네이버 연결 테스트 (키 없음)" '네이버 Open API' "$OUT/cfg_test_naver.json"

echo "== 7. 4단계 내 블로그 RSS (실제) =="
post /api/blog/sync '{"blog_id":"leehaiji0","limit":10}' blog_sync.json >/dev/null
check "POST /api/blog/sync leehaiji0" '"ok": true' "$OUT/blog_sync.json"
curl -s "$BASE/api/blog/posts" -o "$OUT/blog_posts.json"
check "GET /api/blog/posts 캐시" '"posts"' "$OUT/blog_posts.json"
post /api/blog/related '{"text":"설악막국수 닭갈비 맛집 후기"}' blog_rel.json >/dev/null
check "POST /api/blog/related" '"related"' "$OUT/blog_rel.json"

echo "== 8. 설정 저장/마스킹 =="
post /api/config '{"gemini_api_key":"AIzaTESTKEY1234567890","naver_client_id":"clientid123"}' cfg_save.json >/dev/null
check "POST /api/config 저장" '"has_gemini_api_key": true' "$OUT/cfg_save.json"
post /api/config '{"model":"gemini-3.8-flash"}' cfg_model.json >/dev/null
check "모델 저장 (3.8 플래시)" '"model": "gemini-3.8-flash"' "$OUT/cfg_model.json"
post /api/config '{"model":"gemini-9-flash"}' cfg_model_bad.json >/dev/null
check "없는 모델 이름은 무시" '"model": "gemini-3.8-flash"' "$OUT/cfg_model_bad.json"
if grep -q 'AIzaTESTKEY1234567890' "$OUT/cfg_save.json"; then
  echo "  FAIL 키 원문이 응답에 노출됨"; fail=$((fail+1))
else
  echo "  OK   키 원문 미노출 / 마스킹 확인"; pass=$((pass+1))
fi
post /api/config/test '{"service":"gemini"}' cfg_test.json >/dev/null
check "POST /api/config/test (가짜 키)" 'API 키\|키가' "$OUT/cfg_test.json"
post /api/config '{"gemini_api_key":"","naver_client_id":""}' cfg_clear.json >/dev/null

echo "== 9. v4.1 무료 이미지 (원고에 맞는 사진) =="
post /api/free-images/suggest '{"title":"어린이 치약 후기","body":"아침마다 뚜껑이 뻑뻑해서 아이를 불러요. 욕실 세면대 위에 세워 두었어요.","tags":["#어린이치약"]}' img_suggest.json >/dev/null
check "POST /api/free-images/suggest" '"ok": true' "$OUT/img_suggest.json"
check "찾을 말 채움" '"keywords"' "$OUT/img_suggest.json"
IMG_KEYS=$(python3 -c "import json;print(len(json.load(open('$OUT/img_suggest.json')).get('keywords') or []))")
echo "  찾을 말 개수: $IMG_KEYS"
IMG_COUNT=$(python3 -c "import json;print(len(json.load(open('$OUT/img_suggest.json')).get('images') or []))")
echo "  고른 사진: ${IMG_COUNT}장"
if [ "$IMG_COUNT" -ge 1 ]; then
  echo "  OK   원고에 맞는 사진 1장 이상"; pass=$((pass+1))
else
  echo "  FAIL 원고에 맞는 사진이 없음"
  head -c 300 "$OUT/img_suggest.json"; echo
  fail=$((fail+1))
fi
check "라이선스 배지 함께" '"badge"' "$OUT/img_suggest.json"
check "어디에 넣을지 안내" '"placement"' "$OUT/img_suggest.json"
post /api/free-images/suggest '{}' img_suggest_empty.json >/dev/null
check "빈 원고는 400" '원고' "$OUT/img_suggest_empty.json"

post /api/free-images/search '{"keywords":["toothbrush"],"limit":6}' img_search.json >/dev/null
check "POST /api/free-images/search" '"ok": true' "$OUT/img_search.json"
check "검색 결과에 커먼즈" '"commons"' "$OUT/img_search.json"
post /api/free-images/search '{"keywords":[]}' img_search_empty.json >/dev/null
check "빈 찾을 말은 400" '찾을 말' "$OUT/img_search_empty.json"

if [ "$IMG_COUNT" -ge 1 ]; then
  IMG_URL=$(python3 -c "import json;print(json.load(open('$OUT/img_suggest.json'))['images'][0]['download_url'])")
  IMG_CODE=$(curl -s -o "$OUT/img_download.bin" -w '%{http_code}' --get \
    --data-urlencode "url=$IMG_URL" --data-urlencode "name=soso-image-test" \
    "$BASE/api/free-images/download")
  IMG_TYPE=$(python3 -c "import json,sys" 2>/dev/null; file -b --mime-type "$OUT/img_download.bin" 2>/dev/null || echo "")
  IMG_BYTES=$(wc -c < "$OUT/img_download.bin" | tr -d ' ')
  echo "  내려받기: $IMG_CODE / $IMG_TYPE / ${IMG_BYTES}바이트"
  if [ "$IMG_CODE" = "200" ] && [ "$IMG_BYTES" -gt 2000 ]; then
    echo "  OK   사진 내려받기 프록시"; pass=$((pass+1))
  else
    echo "  FAIL 사진 내려받기 프록시"; fail=$((fail+1))
  fi
  case "$IMG_TYPE" in
    image/*) echo "  OK   사진 형식 $IMG_TYPE"; pass=$((pass+1)) ;;
    *) echo "  FAIL 사진 형식 ($IMG_TYPE)"; fail=$((fail+1)) ;;
  esac
fi
curl -s -o "$OUT/img_block.json" -w '%{http_code}' \
  "$BASE/api/free-images/download?url=http%3A%2F%2F127.0.0.1%3A${PORT}%2Fapi%2Fhealth" > "$OUT/img_block_code"
check "다른 주소 내려받기 차단" '내려받을 수 없어요' "$OUT/img_block.json"

post /api/free-images/ai '{"scene":"아이 손이 뚜껑을 여는 모습"}' img_ai_nokey.json >/dev/null
check "AI 사진 (키 없음) 안내" 'API 키' "$OUT/img_ai_nokey.json"
post /api/free-images/ai '{}' img_ai_empty.json >/dev/null
check "AI 사진 장면 없으면 400" '장면' "$OUT/img_ai_empty.json"

echo "== 9. v4.2 말투 학습함: 링크·사진 =="
post /api/examples/link '{"url":"not-a-url"}' link_bad.json >/dev/null
check "링크 형식 안내" 'http' "$OUT/link_bad.json"
post /api/examples/link '{"url":"https://example.com/no-such-page-404"}' link_short.json >/dev/null
check "없는 링크 안내" '찾을 수 없어요\|읽지 못했어요' "$OUT/link_short.json"
post /api/examples/link '{"url":"https://blog.naver.com/leehaiji0/224480833376"}' link_naver.json >/dev/null
check "네이버 블로그 링크 학습" '"source": "link"' "$OUT/link_naver.json"
check "링크 본문 읽기" '"image_count"' "$OUT/link_naver.json"
LINK_TITLE=$(python3 -c "import json;d=json.load(open('$OUT/link_naver.json'));print((d.get('article') or {}).get('title',''))" 2>/dev/null || echo "")
echo "  링크 글 제목: ${LINK_TITLE:0:40}"
post /api/examples/photo '{}' photo_empty.json >/dev/null
check "사진 없으면 400" '사진' "$OUT/photo_empty.json"
post /api/examples/photo '{"images":[{"mime_type":"image/jpeg","data":"AAAABBBBCCCCDDDDEEEEFFFFGGGGHHHHIIII"}]}' photo_nokey.json >/dev/null
check "사진 학습 (키 없음) 안내" 'API 키' "$OUT/photo_nokey.json"
curl -s "$BASE/api/examples" -o "$OUT/examples2.json"
check "링크 예시 출처 표시" '"source": "link"' "$OUT/examples2.json"

post /api/keywords/board '{"query":"예비초등 준비물"}' kw_board.json >/dev/null
check "POST /api/keywords/board" '"ok": true' "$OUT/kw_board.json"
check "키 없어도 제목 조합" '"titles"' "$OUT/kw_board.json"
check "키 없어도 안내" '"warnings"' "$OUT/kw_board.json"
post /api/keywords/board '{}' kw_board_empty.json >/dev/null
check "키워드 없으면 400" '키워드' "$OUT/kw_board_empty.json"

post /api/config '{"pexels_api_key":"PEXELS_TEST_KEY_1234"}' cfg_pexels.json >/dev/null
check "펙셀스 키 저장" '"has_pexels_api_key": true' "$OUT/cfg_pexels.json"
if grep -q 'PEXELS_TEST_KEY_1234' "$OUT/cfg_pexels.json"; then
  echo "  FAIL 펙셀스 키 원문 노출"; fail=$((fail+1))
else
  echo "  OK   펙셀스 키 마스킹"; pass=$((pass+1))
fi
post /api/config/test '{"service":"pexels"}' cfg_test_pexels.json >/dev/null
check "펙셀스 연결 테스트 (가짜 키)" '키\|한도' "$OUT/cfg_test_pexels.json"
post /api/config '{"pexels_api_key":""}' cfg_pexels_clear.json >/dev/null

echo "== 10. v4.4 장문·카드·사진 정밀화 =="
post /api/card/from-draft '{"title":"아들 치약 후기","body":"요즘 아들 치약을 바꿔 봤어요. 뚜껑이 뻑뻑해서 혼자 열기 어려웠어요.","tags":["#치약"]}' card_draft.json >/dev/null
check "POST /api/card/from-draft" '"card"' "$OUT/card_draft.json"
check "카드 디자인 7가지" '"preset"' "$OUT/card_draft.json"
python3 - "$OUT/card_draft.json" <<'PY'
import json, sys
data = json.load(open(sys.argv[1]))
assert data["ok"] and data["card"]["title"], data
assert data["card"]["title"] == "아들 치약", data["card"]["title"]
assert len(data["presets"]) == 14, data["presets"]
assert [p["id"] for p in data["presets"]][7:] == ["polaroid", "magazine", "grid", "terracotta", "lavender", "olive", "midnight"], data["presets"]
assert data["card"]["preset"] in [p["id"] for p in data["presets"]]
print("  OK   카드 응답 검사", data["card"]["preset"])
PY
post /api/card/from-draft '{}' card_empty.json >/dev/null
check "빈 카드 요청 400" '원고' "$OUT/card_empty.json"

# v4.5.1: 카드 제목에는 제품 이름만
post /api/card/from-draft '{"title":"로이어 크림 50ml 솔직후기, 두 달 써 봤어요","body":"요즘 아이 크림을 바꿔 봤어요. 향이 은은하고 흡수가 빨랐어요. 뚜껑도 커서 좋았어요.","tags":["#크림"],"keyword":"로이어 크림 50ml 후기"}' card_v451.json >/dev/null
python3 - "$OUT/card_v451.json" <<'PY'
import json, sys
data = json.load(open(sys.argv[1]))
card = data["card"]
assert data["ok"], data
assert card["title"] == "로이어 크림", card["title"]
assert len(card["body"]) > 5, card["body"]
print("  OK   카드 제목은 제품 이름만", card["title"])
PY
curl -s "$BASE/api/card/presets" -o "$OUT/card_presets.json"
check "GET /api/card/presets" '"sand"' "$OUT/card_presets.json"
check "새 디자인도 API 에" '"midnight"' "$OUT/card_presets.json"
post /api/free-images/suggest '{"title":"풋크림 후기","body":"겨울마다 발뒤꿈치가 갈라져서 크림을 바꿨어요.","type":"review"}' img_suggest43.json >/dev/null
check "사진 추천 (제품 글)" '"allow_buildings": false' "$OUT/img_suggest43.json"
post /api/free-images/suggest '{"title":"강릉 바다 여행","body":"동해 바다를 보고 왔어요.","type":"place"}' img_suggest43p.json >/dev/null
check "사진 추천 (여행 글은 건물 허용)" '"allow_buildings": true' "$OUT/img_suggest43p.json"
curl -s "$BASE/" -o "$OUT/index43.html"
check "길이 선택 칸" 'id="lengthSelect"' "$OUT/index43.html"
check "길이 기본값 넉넉하게" '<option value="rich" selected>' "$OUT/index43.html"
check "카드 14가지 디자인" 'data-preset="cream"' "$OUT/index43.html"
check "샌드 디자인도 있음" 'data-preset="sand"' "$OUT/index43.html"
check "폴라로이드 칩" 'data-preset="polaroid"' "$OUT/index43.html"
check "미드나잇 칩" 'data-preset="midnight"' "$OUT/index43.html"
check "정사각형 카드 800x800" '정사각형 카드 800×800' "$OUT/index43.html"
check "카드 캔버스 1600x1600" 'width="1600" height="1600"' "$OUT/index43.html"
check "네이버 끌어다 놓기 팁" '끌어다 놓으세요' "$OUT/index43.html"
check "원고 읽고 카드·사진 버튼" 'btnDraftToCard' "$OUT/index43.html"
check "AI 사진+추천 버튼" 'btnSuggestImagesAi' "$OUT/index43.html"

echo
echo "== 12. v4.7.0 3줄 팩폭 카드 · 글자체 =="
code=$(curl -s -o "$OUT/font_woff2" -w '%{http_code}' "$BASE/fonts/NanumGothic-Regular.woff2")
check "GET /fonts/NanumGothic-Regular.woff2" 'wOF2' "$OUT/font_woff2"
echo "  GET /fonts/NanumGothic-Regular.woff2 -> $code"
ctype=$(curl -s -o /dev/null -w '%{content_type}' "$BASE/fonts/Jua-Regular.woff2")
echo "  주아체 content-type: $ctype"
if [ "$ctype" = "font/woff2" ]; then pass=$((pass+1)); echo "  OK   글꼴 타입 font/woff2"; else fail=$((fail+1)); echo "  FAIL 글꼴 타입 font/woff2 ($ctype)"; fi
code=$(curl -s -o "$OUT/font_missing" -w '%{http_code}' "$BASE/fonts/없는글꼴.woff2")
if [ "$code" = "404" ]; then pass=$((pass+1)); echo "  OK   없는 글꼴은 404"; else fail=$((fail+1)); echo "  FAIL 없는 글꼴은 404 ($code)"; fi
code=$(curl -s -o "$OUT/fonts_traversal" -w '%{http_code}' "$BASE/fonts/../server.py")
if [ "$code" = "403" ] || [ "$code" = "404" ]; then pass=$((pass+1)); echo "  OK   fonts/ 밖으로 나가는 요청 차단 ($code)"; else fail=$((fail+1)); echo "  FAIL fonts/ 밖 차단 ($code)"; fi
curl -s "$BASE/fonts.css" -o "$OUT/fonts.css"
check "GET /fonts.css" "Nanum Pen Script" "$OUT/fonts.css"
curl -s "$BASE/api/card/fonts" -o "$OUT/card_fonts.json"
check "GET /api/card/fonts" '"jua"' "$OUT/card_fonts.json"
check "글자체 6가지" '"pen"' "$OUT/card_fonts.json"
post /api/card/facts '{"title":"아들 치약","body":"본문입니다.\n\n[소소의 3줄 팩폭 요약]\n솔직히 이건 흠: 뚜껑이 뻑뻑해요.\n이런 분은 사지 마세요: 혼자 짜는 아이.\n내 지갑 재구매 의사: 70%"}' card_facts.json >/dev/null
check "POST /api/card/facts" '"percent": "70%"' "$OUT/card_facts.json"
check "세 줄 라벨" '이런 분은 사지 마세요' "$OUT/card_facts.json"
post /api/card/facts '{}' card_facts_empty.json >/dev/null
check "빈 팩폭 요청 400" '원고' "$OUT/card_facts_empty.json"
curl -s "$BASE/" -o "$OUT/index47.html"
check "글자체 고르는 칸" 'id="fontRow"' "$OUT/index47.html"
check "3줄 팩폭 카드 칸" 'id="factCanvas"' "$OUT/index47.html"
check "팩폭 요약 채우기 버튼" 'btnFactFill' "$OUT/index47.html"
check "[카드 이미지용] 블록" 'id="cardImageBlock"' "$OUT/index47.html"
check "글자체 6칸" 'data-font="pen"' "$OUT/index47.html"


tail -n 8 "$OUT/server.log"
echo
echo "결과: 통과 $pass / 실패 $fail"
[ "$fail" -eq 0 ]
