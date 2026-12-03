# 다음 단계를 붙이는 방법

이 프로그램은 `modules/` 안의 파일 하나가 기능 하나를 맡는 구조입니다.
새 기능을 붙일 때 `server.py` 는 건드리지 않아도 됩니다.

## 1. 라우트 추가

`modules/api.py` 맨 아래에 함수를 하나 더하면 끝입니다.

```python
@route("POST", "/api/example")
def example(query, body):
    text = body.get("text", "")
    return {"ok": True, "result": text.upper()}
```

주소에 값이 들어가는 형태는 `_match_dynamic()` 에 정규식을 하나 더 넣습니다.

## 2. 화면 추가

v4 부터는 탭으로 화면을 숨기지 않고 한 페이지에 구역을 이어 붙입니다.
`static/index.html` 의 알맞은 자리에 `<section id="sec-example" class="section">` 를 만들고
`<span class="badge">5</span>` 와 `section-head` 로 제목을 답니다.
빠른 이동에 넣으려면 `<nav class="jump">` 에 `<a href="#sec-example" data-jump="sec-example">` 를 더하고
`static/app.js` 의 `SECTION_IDS` 에도 `"sec-example"` 을 넣습니다.
버튼 동작은 `fetch('/api/example')` 로 연결하고, 다른 구역으로 보낼 때는 `goTo('sec-write')` 를 씁니다.

## 3. 지금 들어 있는 모듈

| 파일 | 하는 일 | 단계 |
| --- | --- | --- |
| `scraper.py` | 상품·정보 페이지 긁기, RSS/XML 파싱 기반 | 1 |
| `topic.py` | 이름만 넣었을 때 네이버 단서 + 제미나이 조사로 글감 만들기 | 1 |
| `feeds.py` | RSS 수집, 공공데이터포털 호출 | 2 |
| `naver.py` | 네이버 블로그·쇼핑·웹 검색, 검색광고 연관 키워드(HMAC 서명) | 1·3 |
| `myblog.py` | 내 블로그 RSS 캐시, 관련 글 찾기 | 4 |
| `examples.py` | 내 말투 학습함(예시 글 CRUD, 출처·구성 저장, 스타일 가이드) | 2 |
| `linklearn.py` | 블로그·웹 글 주소에서 제목·본문·사진 배치 읽기 (v4.2) | 2 |
| `keywordboard.py` | 키워드 검색량·문서수 비교, 틈새 정도, 제목 조합 (v4.2) | 4 |
| `cardmaker.py` | 완성된 원고를 읽고 카드 제목·부제·디자인(14가지) 고르기 (v4.6.0) | 3 |
| `free_images.py` | 원고에 맞는 장면 뽑기, 저작권 무료 사진 검색(커먼즈·펙셀스·픽사베이), 내려받기 | 3 |
| `ai_image.py` | 제미나이 키로 AI 이미지 한 장 만들기(Imagen·Gemini 이미지 모델) | 3 |
| `gemini.py` | 제미나이 호출(사진 inline_data 포함), 오류를 한국어 안내로 변환 | 1~4 |
| `prompts.py` | '소소' 문체 기준, 글감 조사·원고·말투 요약 프롬프트 | 1~4 |
| `storage.py` | 설정·글 저장 (data 폴더) | 공통 |

## 4. 사진(멀티모달) 쓰는 법

`gemini.generate_json(..., images=[{"mime_type": "image/jpeg", "data": "<base64>"}])`
처럼 `images` 를 넘기면 텍스트 뒤에 `inline_data` 파트가 붙습니다.
그림은 서버로 보내기 전에 `static/app.js` 의 `shrinkPhoto()` 가 긴 변 1280픽셀
JPEG 로 줄입니다. 프롬프트에는 `prompts.build_generate_prompt(photos=[...])` 로
"사진을 직접 보고 쓰라"는 지시와 사진별 한 줄 설명을 넣습니다.

## 5. 내 말투 학습함

`modules/examples.py` 가 `data/style_examples.json` 을 읽고 씁니다.
원고를 만들 때 `examples.prompt_material()` 이 켜 둔 예시 글(최근 5편)과
말투 특징 요약을 돌려주고, `prompts.build_generate_prompt(style_examples=..., style_guide=...)`
에 넣습니다. 저장 파일은 `storage.DATA_DIR` 을 호출할 때마다 읽으므로
시험에서 임시 폴더로 바꿔도 그대로 따라갑니다.

v4.2 부터 예시 글에는 `source`(write/link/photo), `source_url`, `photo_count`,
`layout`(사진·문단 구성 메모)이 함께 저장됩니다. v1 파일은 읽을 때 기본값을 채우므로
그대로 호환됩니다. `prompt_material()` 은 `layout` 도 돌려주고,
`build_generate_prompt` 가 "[예시 글의 구성과 사진 배치]" 지시로 넣습니다.

## 5-1. 링크로 학습 (`modules/linklearn.py`)

- `extract(url)` -> `{title, body, paragraphs, images, image_count, layout, ...}`
- 네이버 블로그는 `naver_post_url()` 이 PC·모바일·PostView 주소를 모두 본문 주소로 바꾸고,
  `_region()` 이 `se-main-container`(스마트에디터) 또는 `postViewArea`(예전 에디터)
  안쪽만 잘라 읽습니다. 그 밖의 페이지는 `<article>`/`<main>` 우선, 없으면 전체에서
  메뉴·바닥글·댓글 영역을 걸러 냅니다(ArticleParser).
- 사진은 본문 문단 사이 순서를 `after_paragraph` 로 기록하고, `layout` 에
  "사진 4장 · 글 문단 28개 · 사진 위치: 3, 7, 10 · 사진 설명 없음" 처럼 요약합니다.
- 본문이 60자보다 짧으면 `LinkError`(scraper.FetchError 하위) 로 친절한 안내를 냅니다.
  API 는 `POST /api/examples/link` 입니다.

## 5-2. 사진으로 학습

`POST /api/examples/photo` 가 `_normalize_images()` 로 사진을 검사해(최대 5장)
`prompts.build_photo_style_prompt()` 로 제미나이에 보내고, 돌아온 `title/body/note/layout`
을 `examples.save_example(source="photo")` 로 저장합니다.
키가 없으면 `no_key`, 사진에서 읽은 글이 20자 미만이면 502 `empty` 를 냅니다.

## 5-3. 키워드 분석 탭 (`modules/keywordboard.py`)

- `POST /api/keywords/board` -> `naver.analyze()` 로 검색량·상위 글을 받고
  `fetch_docs()` 로 상위 6개 키워드의 블로그 문서수를 더해 `build_board()` 로 묶습니다.
- `grade(total, docs)` 가 `검색량÷문서수` 로 `low(틈새)/mid(보통)/high(치열)` 을 정합니다.
- `title_ideas()` 는 `TITLE_PATTERNS` 로 제목 8개를 만듭니다. (기호·이모지 없이)
- 키가 없어 `naver.analyze()` 가 실패해도 라우트는 `ok: True` 로 제목 조합과 안내를 돌려줍니다.

## 6. 제미나이 모델을 바꿀 때 (`modules/gemini.py`)

- `MODELS` 목록과 `DEFAULT_MODEL` 만 고치면 설정 화면 선택지와 `/api/config` 응답이 따라옵니다.
  `static/index.html` 의 `<option>` 은 서버 응답이 오기 전 잠시 보이는 기본값이라 같이 고쳐 주세요.
- 설정에 예전 이름이 남아 있을 수 있으면 `LEGACY_MODELS`(gemini.py) 와
  `_MODEL_MIGRATION`(storage.py) 에 "예전 이름 -> 지금 모델" 을 넣습니다.
  storage 쪽은 `config_version` 을 올려 한 번만 옮기는 용도입니다.
- Gemini 3 부터는 `temperature`/`topP` 를 보내면 안 되고(무시되거나 훗날 400 오류),
  사고 설정이 `thinkingBudget` -> `thinkingLevel` 로 바뀝니다.
  `_supports_sampling()` 과 `thinking_config()` 가 모델 이름을 보고 알아서 갈라 줍니다.
  (3.8 Flash 는 `minimal` 미지원 → `low` 사용, 2.5 Pro 는 사고를 끌 수 없음)
- 모델이 404 를 내면 `FALLBACK_MODELS` 순서로 한 번 더 시도하고,
  실제로 응답한 모델을 `gemini.last_model()` 로 남깁니다(화면 표시·응답의 `model`).

## 7. 글에 맞는 사진(무료 이미지) 붙이기

`modules/free_images.py` 가 전부 맡습니다.

- `suggest(cfg, title, body, tags, keyword, count=3)` : 원고를 제미나이에게 읽혀
  장면 3개(`query`·`scene`·`placement`)를 뽑고, 장면마다 사진 한 장을 골라 돌려줍니다.
  제미나이 키가 없거나 실패하면 `fallback_queries()` 가 제목·태그에서 찾을 말을 만듭니다.
- `search(cfg, queries, per_query, limit)` : 커먼즈는 키 없이, 펙셀스·픽사베이는
  `cfg["pexels_api_key"]`/`cfg["pixabay_api_key"]` 가 있을 때만 부릅니다. 한 곳이 실패해도
  나머지 결과로 이어 가고 실패는 `notices` 로만 남깁니다.
- 라이선스는 `classify_license()` 가 커먼즈 `extmetadata` 를 보고 CC0·퍼블릭 도메인·
  CC BY·CC BY-SA 만 통과시킵니다. NC(비상업)·ND(변형금지)·GFDL 단독은 걸러집니다.
  통과한 사진에는 `license.badge`(`free`/`attr`)와 `label`(화면 배지 문구)이 붙습니다.
- 사진 내려받기는 JSON 라우트가 아니라 `server.py` 의 `_serve_free_image()` 가 맡습니다.
  `/api/free-images/download?url=...&name=...` 로 부르면 `free_images.fetch_image()` 가
  `DOWNLOAD_HOSTS`(커먼즈·펙셀스·픽사베이)에 있는 주소만 받아 파일 그대로 흘려보냅니다.
  (브라우저 CORS 없이 저장되고, 다른 주소로는 서버가 대신 요청해 주지 않습니다)
- AI 이미지는 `modules/ai_image.py` 입니다. 키에 열린 모델 목록을 먼저 물어
  `image`/`imagen` 이 들어간 모델만 골라 부르고(`generateContent` 또는 `:predict`),
  안 되면 `AiImageError` 를 냅니다. 화면은 그때 무료 사진으로 대신 채웁니다.

## 8. 키를 하나 더 추가할 때

1. `storage.py` 의 `DEFAULT_CONFIG` 와 `SECRET_FIELDS` 에 항목을 넣습니다.
2. `static/index.html` 설정 창에 입력칸을 만들고 `app.js` 의 `settingsPatch()` 에 연결합니다.
3. `config/test` 라우트에 그 서비스의 연결 확인을 추가합니다.
