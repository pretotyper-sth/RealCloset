# REALCLOSET 기능별 AI 모델

2026-12-17 로컬 FastAPI 코드 기준이다. Google과 BFL 키가 설정되고 테스트 모드가 꺼진 경우의 기본값이다. 운영 서버의 환경 변수와 실제 호출 내역은 별도로 확인해야 한다.

| 기능 | 기본 모델 | 적용 조건 |
|---|---|---|
| 옷장 사진·URL·구매내역의 상품 분류 | Gemini 3.1 Flash-Lite | 품목, 색상, 소재, 핏, 스타일과 착장 여부를 함께 분석한다. |
| 신발 세부 분석 | Gemini 3.1 Flash-Lite | 세로 사진에서 신발을 요청하면 원본과 발 부분 확대를 한 요청에 넣는다. |
| 투명하거나 배경이 단순한 단독 상품컷 | 로컬 처리 | 단독 상품으로 판정되고 배경 분리가 가능하면 이미지 모델 호출을 생략한다. 최초 분류는 별개다. |
| 복잡한 배경의 상품컷·여러 제품 중 선택 추출 | FLUX 3 Image Klein | 마스크만 추정한다. 실제 상품 픽셀은 원본에서 가져온다. |
| 착장 사진에서 의류·신발·소품 추출 | FLUX 3 Image Klein | 가려진 부분을 보완해 상품컷을 구성한다. 무지 셔츠는 원본색을 추가로 맞춘다. 슬릿 원피스도 포함한다. |
| 오늘 코디·선택 아이템·구매 고민의 조합과 설명 | 로컬 추천 로직 | 옷장 속성, 선호, 최근 피드백을 반영한다. 라이브 조합을 고를 때 LLM 호출은 없다. |
| 옷장에 없는 추천 아이템의 상품 이미지 | FLUX 3 Image Klein | 추천 품목을 정한 후 상품 이미지만 생성한다. |
| 기본 4인·개인화·직접 입혀보기·추천의 전신 착장 | FLUX 3 Image Klein | 데님 의류가 없는 경우다. 품목 수와 모자 유무는 모델 선택 조건이 아니다. |
| 위 착장에 데님 의류 포함 | Gemini 3.1 Flash-Lite Image | 상의·아우터·하의·치마·원피스의 이름이나 소재·세부 분류로 판별한다. 데님 가방이나 모자만으로는 전환하지 않는다. |
| 바로 보기 | Gemini 3.1 Flash-Lite Image | 2대3 인물 베이스를 만든다. 마스크와 실시간 카메라 합성은 로컬에서 처리한다. |
| 전신 구도·배경 보정·우측 하단 로고 | 로컬 처리 | 생성한 착장에만 적용한다. 로고는 마지막에 한 번 합성한다. |

## 기타 경로

| 기능 | 기본 모델 | 범위 |
|---|---|---|
| 기존 상품 스타일 속성 보충 | Gemini 3.1 Flash-Lite | 이미지 일괄 보충 스크립트 및 텍스트 보충 함수다. 라이브 추천마다 다시 호출하지 않는다. |
| 별도 추천 API의 코디 문장 | Gemini 3.1 Flash-Lite | `/recommend/daily` 및 `/recommend/purchase-check`에서 요청한다. |
| 별도 추천 API의 플랫레이 | FLUX 3 Image Klein | 위 API에서 이미지 생성을 요청할 때 사람 없이 의류를 배치한다. |
| 기준 인물 보충 | FLUX 3 Image Klein | 입력과 저장된 기준 인물이 없을 때 사용하는 보조 경로다. 기본 4인 사진은 저장된 파일을 읽는다. |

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
