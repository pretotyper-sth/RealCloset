# 무신사 AI 스튜디오 착장 — 2026-10-04

## 2026-12-17 데님 착장 Lite 고정과 기본 모델 긴바지 핏 적용

상의·아우터·하의·스커트·원피스 중 데님 의류가 있으면 품목 수와 관계없이 기본 및 개인화 착장을 Google Lite 1K로 생성한다. 키가 없을 때 다른 모델을 호출하지 않는다. 개인화는 얼굴·체형·구도 입력을 유지한다. 투명 상품컷의 불투명 영역에서 대표색과 밝은 부분을 표본으로 뽑아 해당 입력 번호와 함께 전달한다. 근거는 `backend/app/main.py:5558`, `backend/app/main.py:5605`, `backend/app/look_fit.py:19`, `backend/app/look_fit.py:43`이다.

기본 긴바지는 포즈를 문장으로 전달하고 기준 전신과 상품 사진만 넣는다. 포즈 순환, 머리 크기, 어깨와 다리 비율, 옷의 원래 통과 밑위를 유지하도록 지시한다. 걷기와 정면 포즈를 유지하고 양손을 넣거나 발목을 교차하는 포즈는 완화했다. 기존 캐시와 분리했다. 근거는 `backend/app/main.py:5565`, `backend/app/flux_looks.py:31`, `backend/app/look_fit.py:32`다.

남성 02와 기존 상품 해시를 검증하고 01 진청과 04 블랙을 실제 Lite로 각 한 장 생성했다. 바지 밝기 중앙값은 원본·기존 Lite·새 Lite 순서로 01은 51·43·45, 04는 24·34·27이었다. 04 허벅지 위쪽에 가로 주름이 남았다. 로컬 검수 자료는 `../REALCLOSET-denim-final/compare.png`, `../REALCLOSET-denim-final/detail.png`다.

## 2026-12-17 데님 세 코디 Lite 대조와 남성 02 핏

로컬 검수에서 이전 FLUX와 입력 이미지 해시와 프롬프트가 같은 Google Lite 1K 세 장을 생성했다. 바지 영역 밝기 중앙값을 상품, FLUX, Lite 순서로 보면 01 진청은 51·71·43, 03 중청은 100·125·98, 04 블랙은 24·42·34다. 04는 전신과 포즈를 모두 참고한 FLUX를 대조군으로 썼다. 얼굴 위주로 재시도한 FLUX는 50이다. Lite의 중청은 푸른 기가 약하고 블랙에는 원본에 없는 가로 워싱이 남았다. 밝기만으로 색상 일치를 판단할 수 없다.

이 비교에서 고정한 포즈 사진은 발이 붙고 바지 밑단에 주름이 쌓여 있다. 03은 기본 전신과 세 상품을 유지한 상태로 별도 포즈 사진을 빼고 한 손의 위치와 밑단 주름, 허벅지 묘사를 함께 바꿨다. FLUX와 Lite 각 한 장에서 밑단 겹침이 줄었다. 변경 요인별 효과는 분리하지 않았다. 체형 연장이나 머리 축소는 지시하지 않았다. 기본 인물과 서비스 설정은 유지했다.

근거는 `backend/app/flux_looks.py:31`, `backend/app/main.py:5632`, `backend/app/look_references.py:50`, `backend/assets/look-references/m-25860c066f464e28b54a1cb13c203281.webp`, 로컬 검수 자료 `../REALCLOSET-denim-lite/outfits.png`와 `../REALCLOSET-denim-lite/poses.png`다.

## 2026-12-17 남성 02 데님 네 색상 비교

원본 바탕색과 워싱의 밝은 부분을 프롬프트에 넣어 FLUX로 네 코디를 생성했다. 같은 입력 사진 7장으로 만든 진청 착장의 바지 밝기 중앙값은 이전 94에서 71로 낮아졌다. 원본은 51이다. 흑청은 원본 38과 착장 43으로 가장 가까웠다. 중청은 100에서 125로 밝아지면서 푸른 기가 옅어졌다. 블랙은 원본 24와 착장 42로 갈색 기운이 보였다. 전신 대신 얼굴을 넣고 포즈 사진을 제외한 재시도에서 갈색 기운은 줄었지만 밝기는 50으로 올라갔다. 검수 값은 바지 길이 20~80% 구간의 배경을 제외한 8비트 밝기 근삿값이다. 조명과 주름의 영향도 포함한다.

로컬 검수에서만 FLUX를 사용했다. 서비스의 데님 포함 다섯 품목 분기는 유지했다. 근거는 `backend/app/main.py:5565`, `backend/app/main.py:5632`, `backend/app/flux_looks.py:31`, 로컬 검수 자료 `../REALCLOSET-denim/compare.png`와 `../REALCLOSET-denim/black-test.png`다.

## 2026-12-17 데님과 모자 대조 검수

남성 02에 재킷·폴로셔츠·데님·흰 운동화를 입힌 FLUX와 같은 입력에 볼캡만 추가한 FLUX가 모두 성공했다. 두 결과 모두 워싱이 밝아졌다. 데님·흰 운동화·모자 조합에서 Lite는 이미지 없이 응답했다. 동일한 슬랙스 조합을 두 모델로 대조했을 때 Lite가 챙을 더 낮고 자연스럽게 씌웠고 FLUX는 기준 인물의 머리 모양을 더 유지했다. 이전 FLUX 중단 원인을 데님이나 모자 개수로 특정할 수 없다. 기존 착장 분기는 유지한다. 근거는 `backend/app/main.py:5565`다.

오늘의 코디, 옷장 선택 코디, 고민 중인 옷의 추천은 같은 조합 함수를 공유한다. 옷장 안에서 입을 품목을 조합하는 단계에는 외부 생성 API를 호출하지 않는다. 상품 추가 제안과 착장 이미지 생성은 후속 작업이다. 근거는 `frontend/src/proto/09-app.jsx:2254`, `frontend/src/proto/09-app.jsx:2344`, `frontend/src/proto/09-app.jsx:2793`, `backend/app/main.py:4474`, `backend/app/main.py:9806`이다.

## 2026-12-17 다섯 품목 FLUX 검증과 Gemini 분류·추천

기본 다섯 품목에 하의가 데님인 조합은 Lite를 유지했다. 슬랙스와 흰 운동화로 바꾼 같은 품목 수의 대조군은 FLUX에서 정상 생성됐다. 이전 중단의 원인은 특정할 수 없다. 근거는 `backend/app/main.py:5571`이다.

OpenAI 키가 없을 때 이전 검수용 스크립트에서만 Google로 분류했다. 이제 GEMINI_API_KEY가 있으면 Google 호환 엔드포인트와 Gemini 3.1 Flash-Lite를 우선 사용한다. 2.5 Flash-Lite는 해당 프로젝트에서 404로 응답했다. 분류 2건, 이미지 스타일과 이름 기반 스타일 각 1건, 추천 문장 1건의 표준 단가 추정 합계는 0.0047235달러다. 분석은 API 실호출로 확인했으며 저장소와 DB는 로컬 대역이다. 라이브 옷장 추천은 로컬 규칙을 유지한다. 근거는 `backend/app/main.py:143`, `backend/app/main.py:1356`, `backend/app/main.py:3068`, `backend/app/main.py:3103`, `backend/app/main.py:3256`, `backend/app/main.py:4480`, `backend/app/ai_usage.py:16`이다.

## 2026-12-17 이미지 생성 모델 선택

남녀 기본 네 명의 기준 사진과 포즈 선택, 우하단 로고를 유지한다. 일반 착장·개인화·플랫레이·기준 사진이 없는 경우의 인물 생성은 FLUX다. 기본 착장에 아우터·상의·하의·모자·신발이 모두 있고 서버에 GEMINI_API_KEY가 있으면 처음부터 Lite로 보낸다. 남성 02 세 품목 대조는 FLUX 성공, 다섯 품목 비교의 마지막 FLUX 요청은 Request Moderated였다. 구체적인 원인이나 중단 건의 과금은 확인되지 않았다. 동일한 일곱 입력으로 Lite에서 모두 확인했다. 이 한 조합으로 다른 모든 레이어링의 품질을 보장할 수 없다.

FLUX 성공 17건 18.3크레딧, Google Lite 성공 5건 22,446토큰이다. 분류와 스타일 분석, 코디 문장 생성은 기존 OpenAI를 유지한다. 결과물은 로컬 검수 폴더 REALCLOSET-FLUX-audit에 두었다. 근거는 `backend/.env.example:3`, `backend/app/main.py:4529`, `backend/app/main.py:5013`, `backend/app/main.py:5552`, `backend/app/main.py:9308`이다.

사용자는 어서옷세요 YouTube·무신사 스냅처럼 인물·표정·포즈·배경이 다양한 자연스러운 착장을 요청했다. 무신사 AI 스튜디오 시안을 승인한 뒤 실제 서비스 생성 경로에 적용하고 위아래 여백을 조금 늘렸다.

변경 전 코드 기본값은 `gpt-image-2`, 착장 품질 기본값은 `medium`이었다. `_model_look_prompt_with_reference`는 같은 사람과 스튜디오 구도를 유지하도록 지시한다. 따라서 다양한 스냅을 만들려면 모델 변경과 함께 기준 사진 선택·구도 지시를 바꿔야 한다.

OpenAI는 2026-09-08 GPT Image 2.5 Flare·Sunburst를 발표했다. 공식 안내는 자연광·질감·레퍼런스 유지 개선을 설명한다. 출처: https://openai.com/index/introducing-chatgpt-images-2-5/

대화 내 생성 도구로 개별 거리·계단 착장 시안을 만들었으나 도구에 모델 선택 인자가 없으므로 특정 2.5 모델의 검증 결과로 취급하지 않는다. 실제 옷장 상품의 디테일 보존도 별도 검증이 필요하다. 바로 보기 체크포인트와는 별개인 추천 AI 착장 검토다.

## 사용자 정정: 무신사는 AI 생성 코디 레퍼런스

사용자는 무신사 쪽은 실제 사람 스냅이 아니라 AI 생성 이미지를 뜻했다고 정정했다. Chrome에 열린 https://www.musinsa.com/snap/1554075079328664012 의 무신사 코디 피드에서 이미지 하단 `AI로 생성`과 `#AI무신사코디`를 확인했다. 피드의 회색 스튜디오 AI 이미지를 직접 확보해 생성 도구의 이미지 입력으로 사용했다. 같은 네이비 가디건 코디에 목 뒤 손·교차한 발·소매 정리의 세 구도를 새 후보로 생성했다. 핵심은 밝고 차가운 회색 배경, 부드러운 조명, 선명한 의류 실루엣과 다양한 모델 자세다. 무신사의 생성 모델이나 후처리 과정은 공개 화면만으로 확인되지 않았다.

## 서비스 적용

Chrome 무신사 공식 AI 코디 프로필에서 37장을 확보했다(남성 16·여성 21). 12장은 1000px 원본, 나머지는 피드 썸네일이다. `backend/assets/look-references/catalog.json`에 실제 이미지 주소·출처 페이지·성별·포즈·수집 날짜·크기를 보관한다. `backend/app/look_references.py:29`는 계정·성별별로 섞은 전체 목록을 소진한 뒤 다시 섞는다. 같은 목록 안에서는 중복 선택하지 않고 다음 목록 첫 장도 직전 장과 겹치지 않는다. 목록은 프로세스 메모리에 있어 서버 재시작 시 초기화된다.

추천 착장 기본값은 `gpt-image-2.5-flare` + `high`(`backend/app/main.py:63`). 개인화 off는 선택한 AI 인물·포즈와 옷장 상품컷, on은 사용자 얼굴·스냅 구도·상품컷 순서로 전달한다(`backend/app/main.py:5282`). 옷장에 없는 레퍼런스 의류·소품과 AI 표시를 제외하고 실제 상품의 로고는 보존하도록 지시한다. 새 캐시 버전 `model-studio1`을 사용하며 저장된 같은 코디는 레퍼런스 선택·AI 호출 전에 반환한다. 이미 저장한 코디를 일괄 재생성하지 않는다.

구도는 78~80% 전신 높이, 위 약 11%·아래 약 9% 여백으로 지시한다(`backend/app/main.py:4720`). 기존 4:5 결과에 `_frame_studio_look`이 비율을 유지하며 축소·중앙 배치·배경 확장을 적용한다(`backend/app/main.py:5190`). 인물을 확대하지 않는다. 바로 보기 모델·마스크·캐시·프레임은 수정하지 않았다.

검증: 추천 착장·레퍼런스 순환·실제 요청 인자/개인화/캐시·바로 보기 회귀 44개 테스트 통과. 실제 서비스 `generate_model_look_image`에 예시 가디건·데님·신발 상품컷을 입력해 Flare high 생성 성공(약 17.3초); 캐시·크레딧·업로드만 로컬 대체했다. 1024×1280 결과에서 전신 높이 약 80%, 손 주머니·교차한 발·측면 시선과 니트/데님 질감을 확인했다. 실제 계정 과금·운영 배포 이후 생성은 별도다.

## 승인된 B 배경 (2026-10-04)

사용자가 비교 시안 B를 선택했다. 새 착장은 #EEE9E0 계열의 옅은 아이보리 벽·매트 바닥·약한 플라스터 질감·은은한 측면광으로 생성한다. 레퍼런스는 인물/포즈/구도에만 사용하며 배경은 복제하지 않는다. 의류의 실제 색·원단·피부 질감과 전신 78~80% 여백은 유지한다. 개인화와 기본 모드 모두 같은 배경을 사용한다. 기존 저장 이미지 URL은 유지하며 새 캐시 model-ivory1로 분리한다.

실제 gpt-image-2.5-flare high 서비스 경로의 1024×1280 생성 성공을 확인했다. 처음의 2:3→4:5 변환과 단색 가장자리 연장은 측면광 배경에 사각 띠를 만들었다. 착장 생성은 4:5를 직접 요청하고, 인물 판별은 좌우 조도 변화를 보간하며 따뜻한 질감 배경을 인물로 오인하지 않는다. 필요한 축소 여백은 인물 밖 배경 패치만 반사·연결하고 경계를 부드럽게 잇는다. 적정 여백이 이미 있는 원본은 그대로 보존한다.

근거: backend/app/main.py의 _model_look_prompt_with_reference, _look_content_box, _pad_look_edges, _frame_studio_look, generate_model_look_image. 회귀: backend/tests/test_model_look.py 및 test_look_reference_pipeline.py. 바로 보기 코드는 변경하지 않았다.

## A 배경으로 변경 (2026-10-05)

사용자가 측면광/그림자 때문에 B 대신 왼쪽 A를 선택했다. 새 기본·개인화 착장은 #D8D2C9 웜 그레이지의 단순한 무광 배경/바닥, 고른 정면 확산광으로 생성한다. 측면 일광·창문 무늬·광선·벽/옷에 드리워지는 그림자·거친 벽 질감은 금지하고 신발 바로 아래 아주 옅은 접지 그림자만 허용한다. 성별 고정·포즈 순환·78~80% 전신 여백·AI 생성 표시·바로 보기는 유지한다. 새 캐시 model-greige-gender2로 B 결과의 재사용을 막으며 저장된 이미지 URL을 일괄 변경하지 않는다. 근거: backend/app/main.py `_model_look_prompt_with_reference`, `_model_look_prompt`, `generate_model_look_image`.

## 남성 레퍼런스 오류 정정 · 2026-10-07

남성 15장 전체를 이미지로 확인한 결과 be57aa6882dd4337ac5bb696e15b6d74가 여성으로 보이는 기준 인물인데 gender=m으로 들어 있었다. 이 항목을 catalog.json에서 제외해 남성 14장·여성 21장으로 정리했다. 이전에 d2373fbb2f만 제외한 뒤 다른 오분류 항목이 남아 있었다. REFERENCE_REV=studio-snap-gender-reviewed-v2로 새 생성은 수정 전 캐시를 사용하지 않는다. 프롬프트의 성별 고정과 성별별 레퍼런스 순환을 함께 유지한다. 기존 저장 이미지를 일괄 삭제하지 않는다. 남성·여성 기본 캐릭터 실제 생성과 결과 이미지 확인 완료. test_look_references의 개수/순환 기대값을 새 목록에 맞추고 해당 오분류 ID 부재를 검증한다.

## 2026-12-16 대표 모델 로컬 실험

로컬 비교 기준은 상위 폴더의 `REALCLOSET-models.json`에 저장했다. 여성은 `REALCLOSET-Lite-studio2.jpg`로 고정한다. 남성은 블랙 폴로·워싱 데님·로퍼를 입은 `REALCLOSET-Lite-male01.jpg` 후보이다. 운영 변경은 없다. 포즈는 `backend/app/main.py:4827,4851`처럼 사진에서 자세·시선·각도를 가져온다. 이번에는 첫 남성 참고 사진을 인물과 포즈에, 여성 기준을 배경·입자·여백에 사용했다. FLUX는 새 남성 Lite와 상품컷 3장을 입력했다. 원본은 모두 928×1152이며 남성 상단 여백이 여성보다 약 20px 좁다. 로컬 근거는 `backend/.local/comparison/black/male01-usage.json:1`, `backend/.local/comparison/black/klein-male01-usage.json:1`이다.

## 2026-12-16 남성 기준 확정

정수님이 남성 Lite 원본도 확정했다. 로컬 기준 파일은 상위 폴더 `REALCLOSET-models.json`의 men_default다. 어깨는 자연스럽게 조금 넓히며 4%는 생성 지시용 목표치다. FLUX에서 남성 Lite, 무신사 AI 포즈 m-8dc7bfa17d60478586e78094d69d839e, 줄무늬 셔츠·브라운 치노·회색 운동화를 차례로 참조했다. 목 뒤로 손을 올린 자세가 반영됐고 머리 위 여백은 Lite와 1px 차이였다. 얼굴과 배경 질감은 미세한 차이가 있다. 운영 미반영. 근거는 `backend/.local/comparison/black/male-pose.txt:1`, `backend/.local/comparison/black/klein-male-pose-usage.json:1`.

## 2026-12-16 대표 모델 4명 · FLUX 고정

기본 착장 생성은 `backend/app/flux_looks.py:14`의 flux-3-image-klein, 928×1152로 고정한다. 서버에 BFL_API_KEY가 필요하다. 기존 남녀 Lite 1번은 얼굴 참조용 원본이다. 2번은 검은 단발 여성과 검은 머리 남성으로 FLUX에서 한 장씩 생성해 전신 여백을 맞췄다. 이번 모델 시안의 응답 비용은 각 1.1크레딧이다.

`backend/app/main.py:5455`에서 캐시 적중 시 기존 사진을 반환한다. 새 기본 착장마다 성별 내 두 명을 같은 확률로 선택하고 포즈는 별도 선택한다. 성별 미지정은 남녀 중 무작위다. 키 누락이나 생성 실패 시 다른 유료 생성기로 전환하지 않는다. 직접 선택한 기본 코디도 같은 경로를 사용한다. 개인화 사진과 바로보기는 기존 처리 유지. `backend/tests/test_flux_looks.py:1`, `backend/tests/test_look_reference_pipeline.py:59`에서 모의 응답으로 검증했다. 서버 미배포.

남성 02 교체. 기존 01과 여성 두 명은 유지했고, 새 02는 부드러운 턱선과 가벼운 앞머리를 사용한다. 원본에 갈색 기가 남아 후속 착장은 흑발을 명시한다. 근거는 `backend/app/flux_looks.py`의 prompt와 `backend/assets/look-models/m2.png`다.

남성 02 최종 로컬 기준은 무신사 AI m-216835d8969d4b64be1b23e0646b36ba와 m-8dfc7520fc2a45b1858ec5cd3fe83f5c에서 새로 만든 Lite 흑발 모델이다. 남성 01은 참조에서 제외했다. 착장은 FLUX 고정. 근거는 `backend/assets/look-models/m2.png`, `backend/.local/comparison/black/male02d.txt:1`과 `backend/.local/comparison/black/klein-man02d-usage.json:1`이다.

## 2026-12-16 남성 02 포즈 재검증

기존 35장 중 소매 조정과 팔짱 4장을 순환에서 제외했다. 남성 12장과 여성 19장을 사용한다. FLUX에 양손을 몸 양쪽에 따로 두도록 지시한다. 생성 결과를 자동으로 검사하지는 않는다. 남성 02 Lite 기준과 같은 상품으로 다시 만든 REALCLOSET-Klein-m02-relaxed.jpg에서 한 손은 주머니에 있고 반대 손은 허벅지 옆에 있다. 로컬 검증만 완료했다.

## 2026-12-16 남성 02 교체 (male02e)

기존 02 얼굴을 제외하고 남성 01의 목 아래 비율과 스트라이프 셔츠, 브라운 팬츠, 회색 운동화를 참고했다. Lite 1K 한 장을 로컬 남성 02로 교체했다. 기준 파일은 `backend/assets/look-models/m2.png`이고 선택 경로는 `backend/app/flux_looks.py:16`이다. 기존 원본은 REALCLOSET-Lite-male02d-framed.png로 보관했다.

## 2026-12-16 대표 모델 착장 생성과 남성 02 비교

남녀 네 명의 기본 착장 생성기는 FLUX 3 Image Klein으로 유지한다. 기준 사진, 포즈, 상품을 따로 넣고 포즈와 상품을 바꿔 비교한다. 같은 조합의 캐시는 재사용한다. 근거는 `backend/app/flux_looks.py:14`와 `backend/app/main.py:5456`이다. 네 기준 사진의 호출 경로는 모의 응답으로 확인했다.

별도 유료 실험은 남성 02 한 장이다. 밝은 회색 시안에 어깨와 골반·허벅지를 약 5% 키우도록 지시하고, 목 뒤에 손을 댄 포즈와 스트라이프 셔츠, 브라운 치노, 회색 운동화를 적용했다. 포즈와 상하의가 반영됐다. 신발은 상품보다 베이지색에 가깝다. 옷과 자세가 함께 바뀌어 체형 변화율은 확인할 수 없다. 로컬 비교 자료는 `../REALCLOSET-Klein-m02-grey-fit.txt:1`과 `../REALCLOSET-FLUX-m02-fit-compare.png`다. 앱의 기준 사진과 배포 상태는 유지했다.

## 2026-12-16 FLUX 4인 12상품 비교

대표 사진 3장과 별도 남성 02 회색 시안에 서로 다른 상품 3개와 포즈 1개씩 적용했다. FLUX 3 Image Klein 4회 합계 4.4크레딧이다. 여성 01은 귀 옆으로 손을 들었고 여성 02는 걸었다. 남성 01은 발목을 교차했다. 남성 02는 양팔을 내렸지만 요청한 사선보다 정면에 가깝다. 회색 배경을 공통으로 지시해도 01 두 장은 기존의 따뜻한 배경을 유지했다. 실제 착장과 입력 자료는 로컬 `../REALCLOSET-FLUX-four/compare.html:1`, 요청 조건은 `backend/.local/comparison/four-01/generate.py:15`에서 확인한다. 앱의 대표 사진은 유지했다.

## 2026-12-16 남녀 01 회색 배경 실험

기준 사진에서 인물을 분리해 02 배경과 여백에 맞추고 FLUX 3 Image Klein으로 각각 한 장씩 생성했다. 두 장 모두 밝은 회색으로 나왔다. 여성 01은 양손 대신 한 손만 주머니에 넣었다. 남성 01은 걷는 동작과 겹쳐 입은 셔츠를 반영했다. 옷과 포즈도 바꿨으므로 배경만 분리한 대조 실험은 아니다. 앱 등록 사진은 유지했다. 로컬 결과는 `../REALCLOSET-FLUX-grey01/compare.html:1`, 입력 조건은 `backend/.local/comparison/grey-01/generate.py:14`에 있다.

## 2026-12-16 최종 기본 착장 기준

새 기본 착장에서 여성은 f1·f2, 남성은 m1·m2 중 한 장을 선택한다. 모두 928×1152 회색 배경 PNG이며 m2는 웨이브 흑발 시안이다. 기준은 코디가 바뀐 결과 사진이 아닌 얼굴과 체형 참조용 사진이다. `backend/app/flux_looks.py:14`에서 모델과 파일을 지정하고 `backend/tests/test_flux_looks.py:9`에서 이미지 해시를 검사한다. FLUX 3 Image Klein이 상품과 포즈를 별도로 받는다. 캐시 키는 cast-grey-v2로 분리한다. 저장된 룩북과 개인화 경로는 유지한다. 로컬 변경이며 배포하지 않았다.

## 2026-12-17 남성 02 기준 컷과 상품 재현

남성 02의 머리를 줄이고 다리를 늘린 이전 보정을 걷어냈다. 원래 머리 크기와 허리 높이를 지키고 어깨·골반·허벅지에 여유를 둔 기준으로 Google Lite에서 파란 셔츠·갈색 치노·샌드색 부츠를 입힌 컷을 만들었다. 이 컷을 무손실 PNG로 변환해 `backend/assets/look-models/m2.png`에 두었다. 여성 두 명과 남성 01의 사진은 그대로다. 기준 컷 변경은 `backend/tests/test_flux_looks.py:9`의 해시로 확인한다.

Lite는 기준 컷 준비 단계에서 사용한다. 일반 착장에서는 FLUX에 기준 컷 한 장과 별도 포즈 한 장, 실제 상품 원본을 각각 보낸다. 모델 사진의 옷을 따라 입지 않도록 하고 카라·단추·주머니·바지 통·신발 앞코와 밑창까지 상품 사진을 따르게 했다. 저장 경로가 있는 상품 사진을 일부만 가져오면 생성을 중단한다. 매번 Google을 호출하거나 실패한 요청을 자동 재시도하지 않는다. 근거는 `backend/app/flux_looks.py:31`과 `backend/app/main.py:5559`다.

비교표는 로컬 `../REALCLOSET-FLUX-natural/m2-compare.png`다. 같은 상품 세 장으로 FLUX에서 바지 폭과 부츠 형태가 개선됐다. 셔츠를 넣는 연출은 유지되지 않았다. 기존 남성 01의 운동화가 구두로 나온 결과와 상하 여백 숫자가 찍힌 남성 02 결과는 채택하지 않았다. 가디건 두 건과 블루종 한 건은 공급자에서 Request Moderated로 끝나 다른 착장의 상품 재현은 확인하지 못했다.

자동 포즈는 프로세스 내 계정·성별별 20회 선택 중 정면 16회, 사선 3회, 걷기 1회다. 같은 종류 안에서 사진을 섞어 순환한다. 직접 선택은 자동 횟수를 소진하지 않는다. 결과 사진에서 실제로 취한 자세의 통계와는 구분한다. 근거는 `backend/app/look_references.py:52`와 `backend/app/closet_jobs.py:246`이다.

## 2026-12-17 남성 02 의상 교체 3건

이전 가디건 두 건과 블루종 한 건을 다시 조회했다. 모두 Request Moderated이고 세부 사유는 Protected Content였다. 세 요청 모두 같은 회색 운동화 파일을 포함하지만 개별 원인으로 특정할 수 없다. [BFL 안내](https://help.bfl.ai/articles/4212278032-my-prompt-is-getting-moderated)에 따르면 생성 전 입력에 대한 판정이다.

같은 Lite 기준 PNG를 유지하고 코디를 세 번 바꿨다. 헨리넥과 흑청, 체크 셔츠와 연청, 블루종과 워싱 흑청을 FLUX 3 Image Klein으로 생성했다. 세 장 모두 기준 컷의 셔츠·치노·부츠가 눈에 띄게 남지 않았다. 헨리넥 조합이 원본에 가장 가까웠다. 연청과 워싱 흑청의 탈색이 과하고 로퍼 밑창이 두꺼워졌다. 보정 후 928×1152에서 머리 위 127px, 발밑 103~104px다. 근거는 로컬 `backend/.local/comparison/m2-transfer/run.py:11`, `../REALCLOSET-M02-outfits/compare.png`, `../REALCLOSET-M02-outfits/details.png`다.

## 2026-12-17 남성 02 확정과 워싱·신발 재검증

사용자가 승인한 남성 02의 Lite 기준 사진은 `backend/assets/look-models/m2.png`다. 사진 변경 검사는 `backend/tests/test_flux_looks.py:14`를 따른다. 02 체크 셔츠와 03 블루종 코디는 각각 직전 실험과 모델 및 상품 원본 세 장의 해시가 일치한다. FLUX에 데님 바탕색·탈색 범위·신발 갑피와 밑창 두께를 추가로 지시했다(`backend/app/flux_looks.py:56`). 두 코디의 상품 설명도 각각 구체화했다. 실제 서비스에 이 두 상품의 전용 설명을 고정하지 않았다.

전 실험은 정면 지시 한 종류를 세 장에 공통 사용했다. 자동 착장은 정면 80%, 사선 15%, 걷기 5%를 유지하면서 선택한 사진의 동작별 지시를 붙인다(`backend/app/look_references.py:38,83`). 정면 지시는 남성 8종과 여성 13종이다. 로컬에서 남녀 각각 200번 선택해 160·30·10회를 확인했다. 이 수치는 이미지 생성 결과의 분포가 아니다.

이번 시안은 두 동작이 구분되도록 후보군을 나눴다. 02는 손을 머리 뒤로 올렸고 연청의 흰 워싱이 줄었지만 무릎 부근에 밝은 자국이 남았다. 03은 기존과 같은 포즈 참고 사진으로 양손을 주머니에 넣으라고 지시했으나 한 손만 반영됐다. 흑청 밑단이 어두워지고 로퍼 밑창이 얇아졌다. 각 1.1크레딧이다. 로컬 `../REALCLOSET-M02-detail/compare.png`와 `../REALCLOSET-M02-detail/details.png`에서 대조한다.

## 2026-12-17 남성 02 원단 표현 복원

사용자가 직전 시안의 원단이 인위적으로 매끈하다고 판단해 공통 프롬프트의 데님 탈색 위치·대비 제한 두 문장을 제거했다. 상품 사진에서 직조와 색을 따르라는 첫 지시는 유지한다. 신발과 포즈 지시는 직전 설정이다(`backend/app/flux_looks.py:46`, `backend/tests/test_flux_looks.py:77`).

02·03 각각 첫 시안의 바지 설명과 직전 시안의 신발 설명을 조합했다. 직전과 같은 모델·포즈·상품 3장의 해시를 확인했다. 02는 셔츠 주름과 연청 결이 살아났고 샌들 밑창은 조금 두꺼워졌다. 03은 흑청 결이 뚜렷해졌지만 허벅지 워싱이 상품보다 밝고 넓다. 로퍼 밑창도 직전보다 두껍다. 한 장씩 생성했으므로 시안 간 차이에는 생성 편차도 포함된다. 각 1.1크레딧이다. 로컬 `../REALCLOSET-M02-texture/compare.png`와 `../REALCLOSET-M02-texture/details.png`에서 원본과 세 차례의 결과를 비교한다.

## 2026-12-17 기본 4인 설정 고정과 워드마크 시안

원단 지시 복원, 신발 디테일과 포즈 다양화 설정을 기준으로 확정했다. 로컬 `../REALCLOSET-models.json`의 active_settings에 네 기준 사진 해시, 모델별 프롬프트, 포즈별 지시 및 분포를 보관한다. 실제 생성에는 `backend/app/flux_looks.py:31`과 `backend/app/look_references.py:83`을 사용한다. 상품 13개를 중복 없이 네 명에게 배정했다. 여성 02의 연청 조합 두 건은 입력 단계에서 Protected Content로 거절됐다. 이전에 사용한 가디건·흑청·검정 운동화 조합을 새 설정으로 재생성했다. 최종 네 건은 각 1.1크레딧이다. 남성 02의 블루종은 원본보다 갈색이 돌고 옷깃에 손을 대는 동작은 나오지 않았다.

로컬 `../REALCLOSET-FLUX-cast-final/compare.png`와 `wordmark.png`는 검토용이다. `frontend/src/proto/04-screens-ab.jsx:17`의 RealCloset 표기와 Outfit 600을 사용했다. 928×1152에서 워드마크 실제 폭은 125px, 오른쪽 여백은 32px, 아래 여백은 31px다. 로고는 생성 후 별도 사본에만 넣었다. 서비스에는 적용하지 않았다.

## 2026-12-17 AI 착장 워드마크 확정

사용자가 승인한 시안의 글자 모양과 투명도를 `backend/assets/realcloset-wordmark.png`에 보존했다. 기본, 개인화, 직접 입혀보기의 최종 착장에 여백 보정 후 한 번만 합성한다. 928×1152 기준 125×21px, 오른쪽 32px와 아래 31px의 여백을 다른 크기에도 비례 적용한다. 기존 착장 파일, 생성용 기준 사진과 상품 원본은 그대로 유지한다. 근거는 `backend/app/look_branding.py:11`, `backend/app/main.py:5635`와 `backend/tests/test_look_branding.py:9`이다. 새 캐시 버전은 `studio-varied-v4-wm1`이다.
