# REALCLOSET 기능별 AI 모델

2026-12-17 로컬 FastAPI 코드 기준이다. Google과 BFL 키가 설정되고 테스트 모드가 꺼진 경우의 기본값이다. 운영 서버의 환경 변수와 실제 호출 내역은 별도로 확인해야 한다.

저장된 응답 사용량과 표준 요금을 곱했다. [12월 17일 환율](https://rateflow.vercel.app/convert/usd-to-krw)을 반올림해 1달러당 1,354원으로 계산했다. 금액은 세금·환전 수수료·재시도·저장 비용을 제외한 단계별 예시다. 0원은 해당 단계에서 외부 AI 요청이 없다는 뜻이다. 신발 분류는 일반 분류를 대체한다. 두 비용을 더하지 않는다.

| 기능 | 기본 모델 | 호출당 추정 원가 | 적용 조건 |
|---|---| ---: |---|
| 옷장 사진·URL·구매내역의 상품 분류 | Gemini 3.1 Flash-Lite | 1.58원 | 품목, 색상, 소재, 핏, 스타일과 착장 여부를 함께 분석한다. |
| 신발 세부 분석 | Gemini 3.1 Flash-Lite | 2.07원 | 세로 사진에서 신발을 요청하면 원본과 발 부분 확대를 한 요청에 넣는다. |
| 투명하거나 배경이 단순한 단독 상품컷 | 로컬 처리 | 0원 | 단독 상품으로 판정되고 배경 분리가 가능하면 이미지 모델 호출을 생략한다. 최초 분류는 별개다. |
| 복잡한 배경의 상품컷·여러 제품 중 선택 추출 | FLUX 3 Image Klein | 10.83~12.19원 | 마스크만 추정한다. 실제 상품 픽셀은 원본에서 가져온다. |
| 착장 사진에서 의류·신발·소품 추출 | FLUX 3 Image Klein | 12.19원 | 가려진 부분을 보완해 상품컷을 구성한다. 무지 셔츠는 원본색을 추가로 맞춘다. 슬릿 원피스도 포함한다. |
| 오늘 코디·선택 아이템·구매 고민의 조합과 설명 | 로컬 추천 로직 | 0원 | 옷장 속성, 선호, 최근 피드백을 반영한다. 라이브 조합을 고를 때 LLM 호출은 없다. |
| 옷장에 없는 추천 아이템의 상품 이미지 | FLUX 3 Image Klein | 12.19원 | 추천 품목을 정한 후 상품 이미지만 생성한다. |
| 기본 4인·개인화·직접 입혀보기·추천의 전신 착장 | FLUX 3 Image Klein | 14.89원 | 데님 의류가 없는 경우다. 품목 수와 모자 유무는 모델 선택 조건이 아니다. |
| 위 착장에 데님 의류 포함 | Gemini 3.1 Flash-Lite Image | 48.01~49.25원 | 상의·아우터·하의·치마·원피스의 이름이나 소재·세부 분류로 판별한다. 데님 가방이나 모자만으로는 전환하지 않는다. |
| 바로 보기 | Gemini 3.1 Flash-Lite Image | 46.76~46.86원 | 2대3 인물 베이스를 만든다. 마스크와 실시간 카메라 합성은 로컬에서 처리한다. |
| 전신 구도·배경 보정·우측 하단 로고 | 로컬 처리 | 0원 | 생성한 착장에만 적용한다. 로고는 마지막에 한 번 합성한다. |

## 기타 경로

| 기능 | 기본 모델 | 호출당 추정 원가 | 범위 |
|---|---| ---: |---|
| 기존 상품 스타일 속성 보충 | Gemini 3.1 Flash-Lite | 0.73원 / 0.94원 | 사진 1장과 이름 3개 일괄 요청 순서다. 라이브 추천마다 다시 호출하지 않는다. |
| 별도 추천 API의 코디 문장 | Gemini 3.1 Flash-Lite | 1.08원 | `/recommend/daily` 및 `/recommend/purchase-check`에서 코디 두 개를 한 번에 요청한 예시다. |
| 별도 추천 API의 플랫레이 | FLUX 3 Image Klein | 14.89원 | 위 API에서 이미지 생성을 요청할 때 사람 없이 의류를 배치한다. |
| 기준 인물 보충 | FLUX 3 Image Klein | 14.89원 | 입력과 저장된 기준 인물이 없을 때 사용하는 보조 경로다. 기본 4인 사진은 저장된 파일을 읽는다. |

## 단가와 검수 기록

[Google Flash-Lite](https://aistudio.google.com/docs/models/gemini-3.1-flash-lite#pricing)와 [Google Flash-Lite Image](https://aistudio.google.com/docs/models/gemini-3.1-flash-lite-image#pricing)의 표준 입력은 100만 토큰당 0.25달러다. 텍스트와 사고 출력은 1.50달러다. Image의 이미지 출력은 100만 토큰당 30달러다. 1K 한 장은 1,120토큰으로 이미지 출력만 0.0336달러다. [BFL 요금표](https://docs.bfl.ai/quick_start/pricing)에서 1크레딧은 0.01달러다.

- 셔츠 분류는 입력 3,188개와 출력 245개로 0.0011645달러다. 신발 분석은 입력 4,571개와 출력 255개로 0.00152525달러다.
- 데님 1K 스냅 예시는 입력 5,394개, 이미지 1,120개, 나머지 출력 346개로 0.0354675달러다. 이미지 외의 출력은 텍스트·사고 요율로 추정했다. 셔츠 분류 한 번의 약 30.5배다. 같은 작업의 모델별 가격 비교로 해석할 수 없다.
- 단독 상품의 로컬 추출은 셔츠 분류까지 약 1.58원이다. 착장 속 셔츠를 분류하고 펼치면 약 13.76원이다. 착장 속 신발은 확대 분석과 상품컷 생성을 합쳐 약 14.25원이다.
- 원자료는 로컬 검수 폴더 `backend/.local/comparison/`의 `detail/*b.json`, `fresh-flux/01~13.usage`, `review-live/{base,flat,lite,litem}.usage`, `denim-lite/lite*.usage`, `denim-final/*.usage`, `snap-v2/m2.usage`, `personal-snap/{body59,pm}.usage`다.

## 키와 예외

- BFL 이미지 모델 ID는 `flux-3-image-klein`이다. Google 이미지 모델은 `gemini-3.1-flash-lite-image`다. Google 분류·텍스트 기본값은 `gemini-3.1-flash-lite`이며 `GEMINI_TEXT_MODEL`로 바꿀 수 있다.
- Google 분류와 텍스트에 OpenAI 호환 클라이언트를 사용한다. Google과 BFL 키를 모두 설정하면 위 기본 경로에 OpenAI 키가 필요하지 않다.
- 데님 착장은 Google 이미지 키가 필요하다. 데님이 없는 기본 모델 착장은 BFL 키가 필요하다. 두 경로 모두 실패 시 다른 모델로 재결제하지 않는다.
- OpenAI만 별도로 설정한 경우 분류·텍스트에 `gpt-4o`, 일부 상품과 플랫레이에 `OPENAI_IMAGE_MODEL`, 개인화에 `gpt-image-2.5-flare`, 글자 상품과 바로 보기에 `gpt-image-2`를 선택할 수 있는 코드가 남아 있다. 이 표는 환경 변수로 모델을 바꾸기 전의 값이다.
- 동일 사진과 추출 요청이 캐시에 있으면 분류와 추출을 생략한다. 기존 저장 착장은 유지한다. 새 생성은 기본 모델과 개인화의 캐시를 구분한다.
- 목록은 `backend/app`의 서비스 기능을 기준으로 한다. 별도 구형 서버 `server.py`와 개발용 이미지 제작 스크립트는 제외했다.

## 코드 근거

- 분류 및 추출은 `backend/app/main.py:143`, `backend/app/main.py:695`, `backend/app/main.py:1463`, `backend/app/main.py:2552`, `backend/app/main.py:2639`, `backend/app/main.py:6642`, `backend/app/shoe_completion.py:22`, `backend/app/closet_jobs.py:175`에서 확인한다.
- 라이브 추천 및 생성은 `backend/app/main.py:4474`, `backend/app/main.py:9507`, `backend/app/main.py:9834`, `backend/app/main.py:9866`, `backend/app/main.py:9977`, `backend/app/closet_jobs.py:246`에서 확인한다.
- 착장 모델 선택과 구도는 `backend/app/main.py:5586`, `backend/app/main.py:5634`, `backend/app/main.py:5742`, `backend/app/look_fit.py:10`, `backend/app/flux_looks.py:16`에서 확인한다. 바로 보기는 `backend/app/main.py:8872`, `backend/app/lite_images.py:10`에서 확인한다.
- 보조 기능은 `backend/scripts/backfill_style_attrs.py:77`, `backend/app/main.py:3097`, `backend/app/main.py:3339`, `backend/app/main.py:4596`, `backend/app/main.py:5032`, `backend/app/main.py:6096`에서 확인한다.

## 2026-12-17 오늘의 추천 코디 운영 점검

운영 버전 `404c31f`에서 수동 착장 요청 두 번이 설정 오류와 잔액 부족을 구분하지 않는 402로 기록됐다. Render 서비스 변수 목록에는 `GEMINI_API_KEY`가 있고 `BFL_API_KEY`가 없었다. 해당 버전의 `charge_credit`은 항상 True였다. 일반 기본 착장은 FLUX 키가 없으면 생성 전에 중단된다. 데님은 Google Lite 경로를 유지한다.

- `backend/app/main.py:5661`에서 캐시 확인 후 수동 요청만 설정 누락과 크레딧 부족을 구별한다. 스트리밍 응답은 본문의 오류를 확인한다. `frontend/src/proto/09-app.jsx:2008`에서 허용한 안내만 표시한다.
- 배포 시 `backend/app/main.py:5931`의 `/health`에서 `flux`와 `google_lite` 두 값이 true인지 확인한다. 키의 존재만 확인한다. 잔액과 실제 생성 성공 여부는 별도 검증이 필요하다.
- `frontend/src/proto/06-today.jsx:124`의 카드에서만 상품 이미지 하단에 버튼 높이와 여백을 확보한다. `frontend/src/look-layout.js:18`에서 기본 조합의 신발 크기를 유지한다. `frontend/src/proto/05-screens-cde.jsx:339`에서 크기별 배치와 캐시를 구분한다. 착장 원본과 확대 화면은 유지한다.
- 모자나 겉옷을 함께 보여 줄 때는 `frontend/src/look-layout.js:49`의 `productSlots`가 실제 상품 윤곽을 바탕으로 모자·상의·겉옷을 한 열에 배치한다. 바지와 신발은 오른쪽에 둔다. 원피스와 아우터가 함께 있으면 원피스가 오른쪽으로 이동한다. `frontend/tests/look-flatlay.test.mjs:62`에서 6개 조합과 5개 여백 조건으로 겹침을 검사한다.

## 코디와 착장 생성 실패 구분 (2026-12-20)

- 운영 버전 `1f7babd`의 12월 18일 로그에서 코디 4개가 먼저 만들어지고 Google Lite 이미지 요청이 실패했다. 재시도 두 번에도 Lite 실패가 기록됐다. 스트림의 HTTP 200은 생성 성공을 보장하지 않는다. 당시 로그만으로 공급자의 세부 응답 코드는 알 수 없다.
- 개인화 원본이 WebP나 JPEG라면 요청에도 해당 형식을 명시한다. 데님은 Lite, 나머지는 FLUX를 유지한다. 유료 POST는 자동 재호출하지 않는다. 상품컷 다운로드만 일시 오류 때 한 번 더 시도한다. 근거는 `backend/app/lite_images.py:45`, `backend/app/main.py:5402`, `backend/app/main.py:9448`이다.
- 프로필을 읽지 못하거나 착장 생성에 실패해도 코디 목록을 반환한다. 실패한 카드의 진행 상태를 지우고 재시도는 사용자에게 맡긴다. 오류 기록은 모델명, 단계, 상태 코드, 오류 종류와 소요 시간으로 제한한다. 회귀 검사는 `backend/tests/test_live_coordinate_pipeline.py:220`, `frontend/tests/model-look-failure.test.mjs:35`에 있다.
- 공유 코디와 비교 코디, 프로필, 친구 투표에 포함된 상품은 공개 필드만 보낸다. 가격과 브랜드는 상품 정보 공개를 선택한 경우에만 보낸다. 기존 저장 내용에도 조회 시 적용한다. 근거는 `backend/app/style_studio.py:293`이다.
