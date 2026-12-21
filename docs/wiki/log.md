# Log

Append-only. Newest at the bottom. Format: `## [YYYY-MM-DD] ingest|query|lint | title`

## [2026-08-17] lint | wiki bootstrapped
Empty scaffold created. No pages yet. Next: `ingest` the wardrobe and combo-recommendation
subsystems so sessions can start from the index instead of reading `frontend/src/proto/`.

## [2026-09-13] ingest | 코디 다양성·소품 판단·남성 비율·AI 라벨
추천 프롬프트와 fallback에서 상의 베이스 반복을 줄이고 소품을 적합성 기준으로
선택하게 했다. 남성 canonical 착장에는 다리선을 조금 짧게 보정하는 지시를 추가했고,
`✦ AI로 생성` 라벨은 어두운 회색 반투명으로 낮췄다. 근거: `backend/app/main.py`,
`frontend/src/proto/proto.css`.

## [2026-09-13] ingest | 착장 배경선 제거·카드 색 통일
생성 착장 이미지의 벽·바닥 실선을 행별 배경 판정으로 제거하고, 상품컷·옷장 카드와
같은 `#E5E3DE` 배경으로 합성한다. 프롬프트에도 수평선 없는 단색 배경을 명시했다.
근거: `backend/app/main.py` `_normalize_look_background`.

## [2026-09-14] ingest | AI 착장 기준 스튜디오 보존
단색 배경 합성이 인물 주변의 접지 그림자와 스튜디오 질감을 전경으로 오판해 번짐을
만들었다. 해당 후처리를 제거하고 Image 1의 스튜디오·조명을 잠그며, `model-id23`으로
기존 불량 캐시를 우회한다. 근거: `backend/app/main.py` `generate_model_look_image`,
`_model_look_prompt_with_reference`; [[look-plate-shadow]].

## [2026-09-14] ingest | AI 착장 가로 배경선 보정
생성 결과에 남은 벽·바닥의 얇은 직선만 좌우 배경에서 검출해 위아래 배경 픽셀로
보간한다. 인물·신발 픽셀은 같은 줄이어도 건드리지 않으며, `model-id24`로 실선이 든
기존 캐시를 우회한다. 근거: `backend/app/main.py` `_remove_look_background_seams`;
[[look-plate-shadow]].

## [2026-09-14] ingest | AI 착장 실선 검출 보정
실제 카드 캡처의 1픽셀 가로 경계선을 대상으로 검출 기준을 보정했다. 넓은 좌우 배경에서
동시에 감지되는 어두운 직선만 보간하고, 약한 바닥 명암 변화와 인물은 남긴다. 캐시 세대는
`model-id25`다. 근거: `backend/app/main.py` `_remove_look_background_seams`;
[[look-plate-shadow]].

## [2026-09-14] ingest | 추천 플랫레이 가방 크기·구매내역 안내
가방의 작은 투명 캔버스 여백을 상쇄해 상의·하의·신발과 화면 점유율을 맞추고,
오늘 코디 플랫레이 캐시를 `flat8`로 올렸다. 구매내역 안내는 쇼핑몰 선택 뒤 로그인
화면이 열리는 흐름과 주문내역에서 옷을 고르는 실제 단계를 한 줄로 표기한다.
근거: `frontend/src/proto/05-screens-cde.jsx`, `04-screens-ab.jsx`;
[[look-flatlay-overlap]] [[add-item-bulk]].

## [2026-09-14] ingest | 오늘 추천 페이지 제목 통일
오늘 추천의 옷장 수·추천 수 설명을 제거하고, 옷장·룩북·마이페이지와 같은 좌상단
`h1` 구조로 `오늘의 추천 코디`를 표시한다. 날짜·날씨 칩과 다시 받기 동작은 유지한다.
근거: `frontend/src/proto/06-today.jsx`; [[model-look-toggle]].

## [2026-09-14] fix | 오늘 추천 PC 다시 받기 행 정렬
모바일 제목 행은 유지하고, PC의 「오늘 코디 다시 받기」는 날짜·날씨 칩 오른쪽의 같은 행으로 내렸다.
근거: `frontend/src/proto/06-today.jsx`; [[model-look-toggle]].

## [2026-09-14] fix | 오늘 입기 단일 선택
오늘 입기에서 다른 코디를 선택하면 기존 선택을 해제하고 새 코디 하나만 해당 날짜 기록에 남긴다.
근거: `frontend/src/proto/09-app.jsx`; [[model-look-toggle]].

## [2026-09-14] fix | 플랫레이 복사와 가방 여백
코디 상품컷 우클릭은 합성 PNG를 실제 클립보드에 복사한다. 가방은 우하단 구석 대신 안쪽 여백에 배치하고 플랫레이 캐시 세대를 갱신했다.
근거: `frontend/src/proto/05-screens-cde.jsx`; [[look-flatlay-overlap]].

## [2026-09-14] revert | 플랫레이 우클릭 가로채기
코디 상품컷의 우클릭을 앱이 가로채 자동 복사하던 동작을 없애고, 브라우저 기본 이미지 메뉴를 유지한다.
근거: `frontend/src/proto/05-screens-cde.jsx`; [[look-flatlay-overlap]].

## [2026-09-14] fix | 크롬 이미지 복사 붙여넣기
크롬의 「이미지 복사」가 파일형 PNG 대신 HTML `data:image`를 주어도 사진 파일로 변환해 아이템 추가 시트에서 받는다.
근거: `frontend/src/proto/04-screens-ab.jsx`; [[add-item-bulk]].

## [2026-09-14] fix | WebP 상품컷 이미지 복사
상품컷 크게 보기의 WebP를 브라우저에서 PNG로 변환해 표시하여 Chrome 우클릭 복사 결과가 붙여넣기 대상에서 호환되게 한다.
근거: `frontend/src/proto/02-shared.jsx`; [[image-viewer-gestures]].

## [2026-09-15] fix | 추천 코디 소품·외부 아이템·착장 바닥선
플랫레이는 알파 실루엣 bbox로 소품 크기를 정규화하고, 모자는 명백한 스트리트·스포티 조합만 남긴다. 외부 아이템 코디는 항상 우측 끝에 모으며, 착장 배경의 약한 가로 바닥선도 보간한다.
근거: `frontend/src/proto/05-screens-cde.jsx`, `frontend/src/proto/09-app.jsx`, `backend/app/main.py`; [[look-flatlay-overlap]] [[coord-clash]] [[model-look-toggle]] [[look-plate-shadow]].

## [2026-09-15] fix | 플랫레이 소품 보정 범위
전체 콜라주 패킹은 기존 캔버스 여백 기준으로 복원하고, 실제 알파 실루엣이 유난히 작은 소품만 최대 1.32배 보정한다.
근거: `frontend/src/proto/05-screens-cde.jsx`; [[look-flatlay-overlap]].

## [2026-09-15] fix | 플랫레이 소품 여백
가방·소품의 작은 원본 실루엣 보정 상한을 1.25배로 낮추고, 액세서리 후보 좌표를 카드 모서리보다 안쪽으로 옮긴다.
근거: `frontend/src/proto/05-screens-cde.jsx`; [[look-flatlay-overlap]].

## [2026-09-15] fix | 플랫레이 큰 소품 정규화
가방·소품은 작은 원본만 키우지 않고 실제 알파 실루엣을 양방향으로 기준 크기에 맞춰, 큰 원본도 의류와 같은 크기로 커지지 않게 한다.
근거: `frontend/src/proto/05-screens-cde.jsx`; [[look-flatlay-overlap]].

## [2026-09-15] fix | AI 착장 다리 비율
착장 프롬프트가 패션 화보식 다리 연장을 피하고 인심을 전신의 약 2%만 짧게 보여, 과하지 않게 현실적인 성인 비율로 생성한다. 캐시는 `model-id26`이다.
근거: `backend/app/main.py` `_model_look_prompt_with_reference`; [[model-look-toggle]].

## [2026-08-17] ingest | 큰 화면 레이아웃 + 구매처 칩 스크롤
[[large-display-layout]], [[recent-tag-field-scroll]] 작성. 두 건 모두 브라우저 실측으로
확인(1280x1600 랜딩, 390x844 등록 시트). `AI_TEST_MODE=1`로 잠시 바꿔 등록 플로우를
무과금으로 통과한 뒤 `0`으로 복구.

## [2026-08-22] ingest | 모바일 UX 묶음
이미지 뷰어 핀치([[image-viewer-gestures]]), 상세 시트 칩 행 세로 스크롤([[chiprow-sheet-scroll]]),
요금제 무료+광고 카피([[plan-sheet-free-ads]]). 같은 패스에서 홈 FAB·검색 헤더, PTR,
스타일 WebP, 바로보기 문구, 설정 시트 헤더 통일.

## [2026-08-22] query | 요금제 광고 카피
화면에 「광고는 아직 거의 없고…」를 쓰지 않는다. 무료 카드 항목 `광고 포함`만.
[[plan-sheet-free-ads]]

## [2026-08-22] ingest | 마이페이지 사용량 + 옷장 헤더 + 바로 보기
사용량을 계정 카드에 합침([[mypage-usage-in-account]]). 선택 모드 GNB 폭 고정
([[wardrobe-select-header]]). 추가 시트 CTA `옷 대보기` → `바로 보기`.

## [2026-08-23] ingest | 사용량 반응형 + 크레딧 50 + 키/몸무게
사용량 PC 인라인/모바일 카드 분리, 무료 50크레딧([[mypage-usage-in-account]]).
버전은 날짜만. 키·몸무게 행 분리, 착장 프롬프트에서 체형 문구 제거
([[profile-height-weight]]). 같은 사실을 `.cursor/skills/lookbox-mypage`와
`.cursor/rules/mypage-billing.mdc`에 심음(로컬 에이전트용).

## [2026-08-23] ingest | 추천 프롬프트에서도 체형 제거
`_profile_block`의 키·몸무게 문장을 뺀다. 그림뿐 아니라 코디 설명에도 체형을
넣지 않는다. [[profile-height-weight]]

## [2026-08-23] ingest | 무드 6종 추가
블록코어·바디핏·비즈니스 캐주얼 + 여성 전용 걸리시·글램·페미닌.
카드 WebP와 `_STYLE_IDS`를 맞춤([[mood-groups]]).

## [2026-08-23] ingest | Vercel 푸시 메일
푸시 메일은 vercel[bot] GitHub 댓글. `frontend/vercel.json` `github.silent`
([[vercel-github-silent]]).

## [2026-08-23] ingest | 아이템 추가 여러 URL
URL은 한 줄에 하나. 호스트 중복 표시를 없앰. 주문내역 크롬 UX는 앱 밖
`tools/order-collector` ([[add-item-bulk]]).

## [2026-08-23] ingest | URL 상품컷 조회
`robot`이 robots 메타에 걸려 브랜드몰을 차단으로 오인. 카페24 big 컷을
케어가이드보다 앞에 ([[url-import-fetch]]).

## [2026-08-23] ingest | 구매내역 탭
구매내역은 시트에 보인다. 모바일은 PC 안내만, PC는 수집기 명령 + JSON 붙여넣기
([[add-item-bulk]]).

## [2026-08-23] query | Lookbox 리네임 30후보
bin·bag·실사이트·알려진 상표/앱 제외 후 shortlist 30. KIPRIS 공식 전수 아님.
[[rename-candidates-2026-08]].

## [2026-08-23] query | 리네임 2라운드(warm)
cube/rack이 안 와닿아 pocket·drawer·daily·feel 계열 30 추가. 동일 페이지.
[[rename-candidates-2026-08]].

## [2026-08-23] query | 리네임 3라운드(concept)
Look 고정 해제. Softcloset·Moodpocket·Wardhabit 등 페르소나형 30.
[[rename-candidates-2026-08]].

## [2026-08-23] ingest | 상품컷 흰 테두리
어두운 폴로 실루엣에 JPEG 링잉이 불투명 판색으로 남음. 고대비만 혼합대 흡수,
상품컷은 side여도 누끼 ([[studio-cutout-fringe]]).

## [2026-08-23] ingest | 구매내역 원클릭
명령 복사 대신 쇼핑몰 칩 + 버튼. 확장은 로그인될 때까지 기다리고, 로컬 API는
수집기 크롬을 띄운다 ([[add-item-bulk]]).

## [2026-08-23] ingest | URL 탭 단건 + 카페24 중복
URL 탭은 다시 주소 한 칸. `product_no`가 빠지면 포터리 상품이 전부 같은 주소로 보인다.
pending 초안은 옷장 GET에 안 나와도 중복 색인에 남아 재등록을 막았다 ([[url-import-fetch]], [[add-item-bulk]]).

## [2026-08-23] ingest | 추가 시트 탭 높이
사진·URL·구매내역은 168px 스테이지를 공유한다. 구매내역 안내는 한 줄, 푸터는
「내역 확인 후 고른 옷만 옷장에 담아요」 ([[add-item-bulk]]).

## [2026-08-23] ingest | 세로 상세컷 정면 칸
카페24식 앞·뒤·디테일 이어붙인 사진은 정면 전신만 잘라 등록한다 ([[stacked-product-hero]]).

## [2026-08-23] ingest | URL 여러 칸 + 구매내역 연결 시트
URL 탭은 +로 입력칸을 늘리고 박스가 커지면 안에서 스크롤한다. 구매내역 박스는 추출 힌트 자리까지 키운다. 연결 안내는 시트 본문이 아니라 별도 모달에서 허용·저장·확인 버튼만 누른다 ([[add-item-bulk]]).

## [2026-08-23] ingest | URL 탭을 한 줄 입력칸으로
배포본 URL 탭은 여러 줄 textarea였다. 로컬에서 한 줄 `input`(높이 48)으로 되돌리고,
168px 스테이지의 나머지는 테두리 없는 빈 칸으로 둬 탭 전환 때 시트 높이가 안 변하게 했다 ([[add-item-bulk]]).

## [2026-08-23] ingest | 요금제 크레딧 · 착장 · 바로 보기
요금제 시트에 작업별 크레딧을 다시 넣었다([[plan-sheet-free-ads]]). 착장 토글은 무료에서도
장당 5크레딧으로 열리고, 이미 받은 코디에도 lookImg를 채운다([[model-look-toggle]]).
마이페이지 바로 보기는 토스트만 반복하지 않고 설정 시트를 연 채 이미지를 보여 준다([[tryon-setup-from-mypage]]).

## [2026-08-23] ingest | 담기 버튼 복구
URL로 상품이 떠도 `register`에 「담고 완료」가 없었다. `ConnectOrdersModal`을 AddSheet 안에 넣으며 버튼을 지운 탓이다. 바닥에 다시 붙였다 ([[add-item-bulk]]).

## [2026-08-23] ingest | 담기 CTA 독 + 가격·재질
sticky는 시트 안에서 묻혔다. 「담고 완료」·상세 「저장」을 `.lb-sheet-dock`으로 스크롤 밖에 고정했다 ([[add-item-bulk]]). 선택 입력에 가격·재질을 계절과 구매처 사이에 넣었다 ([[item-optional-fields]]).

## [2026-08-23] ingest | CTA 고정을 되돌림
상세 「저장」과 추가 「담고 완료」를 다시 상세 정보 아래(본문 스크롤 안)로 되돌렸다. 독·sticky 없음 ([[add-item-bulk]]).

## [2026-08-23] ingest | URL 가격·재질 프리필
URL 담기는 브랜드처럼 상품 HTML에서 가격·재질을 읽어 등록 칸에 넣는다. JSON-LD·메타·카페24 표. 없으면 빈 칸 ([[item-optional-fields]] [[url-import-fetch]]).

## [2026-08-23] ingest | 바로 보기 공짜 안내 삭제
요금제 시트 작업별 크레딧 아래 「바로 보기 이미지는 크레딧을 쓰지 않아요」를 뺐다 ([[plan-sheet-free-ads]]).

## [2026-08-23] ingest | 바로 보기 설정 팝업 원복
설정 바로 보기는 상의·하의 지우기 시트가 아니라 원래 사진 올리기 탭이다. 프사가 있으면 미리보기만 전신으로 바꾼다. 옷 구멍은 카메라가 뚫어 매장에서 옷을 대 보는 느낌이 나게 한다 ([[tryon-setup-from-mypage]]).

## [2026-08-23] ingest | 바로 보기 빈 칸 + 조합 CTA 여백
바로 보기 탭은 저장된 전신을 미리 넣지 않는다. 조합 추천받기·바로 보기 CTA 아래 빈 힌트 칸을 빼고 입력 단계 하단 패딩을 줄였다 ([[tryon-setup-from-mypage]] [[add-item-bulk]]).

## [2026-08-23] ingest | 착장은 룩북 모델, 배경은 상품 카드 회색
추천 코디 AI 착장은 프로필 얼굴·체형을 쓰지 않고 성별만 맞춘 무신사 룩북 모델로 그린다. 머리·발 여백. 배경은 `--thumb-bg` `#E5E3DE`로 통일하고 두 톤 판을 평탄화한다 ([[model-look-toggle]]).

## [2026-08-24] ingest | 바로 보기 박스 높이 + 설정 정리
바로 보기 업로드 칸을 추출 힌트 줄까지 키워 조합 추천받기 탭 높이를 맞춘다 ([[add-item-bulk]]). 설정에서 룩북 비용 문구와 바로 보기 행을 뺀다. 착장은 프로필이 아니라 룩북 모델이다 ([[tryon-setup-from-mypage]] [[model-look-toggle]]).

## [2026-08-26] ingest | 사용량 캐시 + 어드민 재지급
사용량은 계정 캐시를 먼저 보여 주고 서버 값으로 덮는다. `jsharrykim@gmail.com`만 잔액 0이면 50을 다시 넣는다 ([[mypage-usage-in-account]]).

## [2026-08-26] ingest | 키·몸무게 라벨 굵기
계정 수정 시트에서 키·몸무게만 700이었다. `NumberSlider`를 성별·연령대와 같은 12/600으로 맞춘다 (`02-shared.jsx`). ([[profile-height-weight]])

## [2026-08-26] ingest | 바로 보기는 계정 프사
조합 추천받기 바로 보기 탭은 `prefs.avatar` 원형. PC는 모바일 전용 안내만, 모바일은 프사 있으면 카메라를 연다. 없으면 올리기. 시트 높이는 탭과 같다 ([[tryon-setup-from-mypage]] [[add-item-bulk]]).

## [2026-08-30] ingest | URL 중복은 주소·코드·사진만
이름/브랜드 유사(`same_name` 등)로 등록을 막던 분기를 제거. '이름이 거의 같아요'로 색 변형·별개 상품이 막히던 케이스. 중복은 주소·상품코드·동일 사진만 ([[url-import-fetch]]).

## [2026-08-30] ingest | URL 재질은 숨은 상세·혼용률도
표/JSON에 없어도 본문·상세 팝업 HTML·스크립트에 `Outshell: Cotton 100%` / `면 60%`가 있으면 채운다. AJAX-only 상세는 한계 ([[item-optional-fields]] [[url-import-fetch]]).

## [2026-08-30] ingest | URL 여러 개 후보 목록 복구
URL 2개 이상 제출 시 `bulk`만 세우고 입력칸을 비워 빈 URL 탭+비활성 「N개 담기」로 멈춘 것처럼 보였다. 후보 UI를 URL 탭에도 그리고, 담기 버튼이 `runBulk`를 치게 했다 ([[add-item-bulk]]).

## [2026-08-30] ingest | URL 여러 개는 확인 담기가 기본
후보에서 고른 뒤 기본은 pending 추출 → 사진과 같은 하나씩 확인. 「확인 없이 바로 담기」체크(기본 off)일 때만 일괄 owned. URL 탭 전역 붙여넣기 ([[add-item-bulk]]).

## [2026-08-30] fix | 오늘 코디 4칸·착장 일관성
`06-today.jsx`가 `wish-*` 코디를 옷장 미보유로 걸러 3칸만 보이던 버그 → `filterDailyOutfitsByOwned` 공유. 첫 추천 후 4칸 미만이면 같은 날 top-up. 착장은 참조 모델 캐시·판 평탄화 확장 ([[model-look-toggle]]).

## [2026-08-30] fix | 지난 날짜 코디 히스토리 계정 동기화
히스토리 정본을 서버 `outfits.metadata.for_date`(없으면 `created_at` 보정)로 두고, 로그인 시 `/api/live/outfits`로 날짜별 기록을 채운다. localStorage는 캐시·`wornIds`용. `06-today`는 `dailyTick`으로 서버 동기화 후 캘린더가 갱신된다.

## [2026-08-30] fix | 착장 high 품질·조합 먼저·격자 잔상
착장은 추출 착용컷과 같은 high. 조합 API는 목록만 반환하고 looks를 이어서 병렬 생성. 옷 참고는 상단 스트립, 끊긴 판 조각 평탄화, `[timing] recommend`/`model-look` 로그 ([[model-look-toggle]]).

## [2026-08-30] fix | 착장 카드가 줌에 안 줄어들던 점
`lookImg`를 flex 자식으로 두면 1024px `min-width: auto`가 카드·뷰어 줌을 무시한다. 절대배치 + max 100% ([[look-img-flex-min]]).

## [2026-08-30] fix | 서버에 오늘 코디가 없으면 로컬 캐시를 비운다
`hydrateOutfits`가 오늘 목록이 있을 때만 캐시를 써서, 서버에서 오늘 코디를 지워도 `lb_daily_outfits_v3`와 history merge가 착장을 다시 그렸다. 없으면 DAILY·캐시·그날 히스토리를 덮어쓴다.

## [2026-08-30] fix | AI 착장 토글 켜도 옷 컷아웃만 보이던 점
`refreshLive` 후 `dailyAllowed`가 true면 오늘 탭이 `applyModelLooks`를 스킵했다. `dailyTick` effect로 looks API를 탄다 ([[model-look-toggle]]). 마이페이지 추천 코디 하위 설정은 ㄴ 들여쓰기로 묶음.

## [2026-08-30] fix | 착장 동일 인물·설정 그룹·제안 코디
착장은 기준 모델 한 장을 만든 뒤 옷만 입힌다. 크레딧 잔액으로 장 수를 자르지 않아 4장 중 2장만 나오던 걸 막는다. 설정 하위는 iOS식 안쪽 그룹. 제안 아이템은 필터 전에 ALL에 넣고 모자라면 한 장 더 받는다 ([[model-look-toggle]]).

## [2026-08-30] fix | 추천 코디 하위 설정은 ㄴ 들여쓰기만
박스·세로선 없이 부모 아래 `ㄴ` + 왼쪽 여백 24px. 켜져 있을 때만 보임 (`08-mypage.jsx`).

## [2026-08-30] fix | 착장은 한 장씩 스트림, 점선 박스는 옷 위에 안 겹침
Render가 착장 JSON을 ~100초에 끊어서 서버엔 이미지가 있는데 화면은 컷아웃만 남았다. keepalive SSE로 한 장씩 그린다. 제안 아이템 점선은 우하 칸 ([[model-look-toggle]]).

## [2026-08-30] fix | 착장 URL이 화면 객체에 안 붙던 점
서버 `look_image_url`은 생겼는데 hydrate가 DAILY를 새 객체로 바꿔 컷아웃만 남았다. id로 붙이고, 만드는 중 오버레이 ([[model-look-toggle]]).

## [2026-08-30] fix | 착장 품질 — gpt-image-2 단일 edit, mood 배경
옷 보드 2장 입력이 격자·깨짐을 유발했다. ChatGPT 무드 룩북처럼 기준 인물 1장만 edit하고
옷은 텍스트로 기술. `OPENAI_IMAGE_MODEL_LOOK` 기본 gpt-image-2, 배경 `#ACA7A4`(mood 평균),
캐시 `model-id3-`/`model-id-v3-`, 장당 10크레딧 ([[model-look-toggle]]).

## [2026-08-30] fix | 프사는 계정 스토리지로 동기화
data URL을 metadata에서 빼서 올린 기기에만 보였다. 스토리지에 올리고 `prefs.avatar`에
URL만 붙인다. 기기에 남은 data URL은 로그인 시 한 번 올린다 ([[profile-avatar]]).

## [2026-08-30] query | 바로 보기 원가 구간
비용은 `POST /api/live/tryon/body` `images.edit` 한 번뿐. 오늘 실측 $0.108
(gpt-image-1 medium). 카메라·punchBody $0. 캐시 `tryon2-`·월 5회 ([[tryon-setup-from-mypage]]).

## [2026-08-30] query | 오늘 OpenAI 원가
`ai_usage_logs` 35회(jsharrykim, KST). 실측 $0.26(분류 3·추천 7·바로보기 1).
착장 22+기준인물 2는 usage 없음 → 과거 gpt-image-1 실측으로 추정 $6.07.
합계 약 $6.32. 사진 AI 추출 0건 ([[ai-usage-cost]]).

## [2026-08-30] fix | 모바일 확대·빈 화면 가운데·바로 보기 구멍
iOS가 13px 검색창으로 페이지를 확대하고 기억했다 ([[mobile-page-zoom]]). EmptyState는
가짜 상단바 패딩을 빼 콘텐츠 칸 가운데 ([[empty-state-center]]). 바로 보기 구멍은
옷 픽셀에 맞추고 양옆은 막으며 카메라 전환은 뺀다 ([[tryon-setup-from-mypage]]).

## [2026-08-30] fix | 착장 배경 한 장·무드 인물
옷장·코디 `--thumb-bg`를 `#E5E3DE`로 되돌리고 착장 카드 패딩을 빼 상자 안 상자를
없앤다. 기준 인물은 무드 사진(`backend/assets/look-identity`) edit, 순한 인상·흰 옷
과노출 금지, 캐시 `model-id4-`/`model-id-v4-` ([[model-look-toggle]]).

## [2026-08-30] fix | 무드 원본·옷 실물·wish 쿼타
착장은 무드 JPG를 다시 그리지 않고 옷장 컷을 별도 입력으로 붙인다. 하의 긴 기장.
`wish_combos`는 `_fill_wish_quota`가 추천 시점에 채운다. 캐시 `model-id5-`
([[model-look-toggle]]).

## [2026-08-31] fix | 착장은 outfit replacement — canonical 고정, 옷만 교체
남성 기준 인물을 룩북 전신으로 교체(`look-identity/m.jpg`). 프롬프트는 캐릭터 생성이
아니라 옷 교체. Image 1=인물, Image 2+=옷장 실물. 무드·라벨을 looks API로 넘김.
캐시 `model-id6-` / `model-id-v6-` ([[model-look-toggle]]).

## [2026-08-31] fix | 남·여 canonical을 mood 폴더 예시로 맞춤
`assets/mood/남자 코디 예시.png`·`여자 코디 예시.png`를 look-identity로 쓴다.
댄디·미니멀처럼 남녀 투샷은 인물 입력에서 뺀다. 캐시 `model-id7-` ([[model-look-toggle]] [[mood-groups]]).

## [2026-08-31] fix | 데일리 첫 추천 즉시 카드·착장, 추가 coordinate 제거
첫 coordinate 응답으로 컷아웃을 그리고 looks를 바로 시작한다. 부족분·wish 보충용
추가 추천 호출은 뺀다. 전신은 장당 SSE ([[model-look-toggle]]).

## [2026-08-31] fix | 착장 대기 중에도 옷 컷아웃을 가리지 않는다
그리는 중인 카드만 하단 뱃지. 사진 없는 wish 점선 칸은 빼서 옷장 실물만 먼저 보여 준다
([[model-look-toggle]]).

## [2026-08-31] fix | 착장 다리 늘림 제거·카드 4:5 패딩
「다리가 길어 보이게」를 빼고 Image 1 체형·키 비율을 유지. 2:3 생성본을 가장자리
스튜디오색으로 4:5에 맞춰 양옆 `--thumb-bg`가 안 섞이게 함. 캐시 `model-id8-`
([[model-look-toggle]] [[look-img-flex-min]]).

## [2026-08-31] fix | 착장 병렬 + 컷아웃 위 물결만
장당 OpenAI는 그대로고, 순차 대기를 병렬(최대 4)로 줄임. 전환 중 회색 뱃지/레이어
대신 스켈레톤과 같은 `.lb-look-wave` ([[model-look-toggle]]).

## [2026-08-31] fix | 착장 젊게 · 4번째 wish · 오늘 코디 리셋
댄디 옷이 얼굴을 나이 들게 하지 않게 20대 중반으로 읽는다. 첫 추천 마지막 칸에
옷장에 없는 아이템. hydrate가 제안 아이템을 ALL에 넣는다. 오늘 코디 다시 받기
(`daily/reset`). 캐시 `model-id9-` ([[model-look-toggle]]).

## [2026-08-31] fix | 오늘 코디 다시 받기에서 카드가 안 지워지던 것
리셋 전에 캐시가 코디를 되살리고, 저장한 코디·날짜 불일치면 서버 삭제가 0건이었다.
화면을 먼저 비우고 id로 지운다 ([[model-look-toggle]]).

## [2026-08-31] fix | 착장 한 장씩·대기 아이콘·wish 자리 교체
4장 병렬+high를 순차+medium으로 바꿔 첫 장을 앞당긴다. 대기 카드 가운데에
sparkle·인물 원, 좌상단에 작업 문구. 시드는 한 번 젊게 고정(`model-id-v8-`).
다리는 7.5등신, 패딩은 `#E5E3DE`. wish가 같은 자리면 옷장 아이템을 뺀다.
캐시 `model-id10-` ([[model-look-toggle]] [[look-img-flex-min]]).

## [2026-08-31] fix | 착장 카드는 패딩 대신 4:5로 자른다
양옆에 카드색을 덧대지 않는다. 2:3 생성본을 가운데 4:5로 자르고 카드는
cover로 채운다. 캐시 `model-id11-` ([[look-img-flex-min]] [[model-look-toggle]]).

## [2026-08-31] fix | 착장 크롭은 인물을 피하고 여백을 남긴다
프롬프트가 위아래 15% 빈 스튜디오를 요구한다. 자를 때는 인물 박스 기준이고,
창에 안 들어가면 축소해 넣는다. 캐시 `model-id-v9-` / `model-id12-`
([[look-img-flex-min]] [[model-look-toggle]]).

## [2026-08-31] config | 착장 품질 테스트는 1장만
`LOOK_TEST_LIMIT=1`(서버 env + 프론트). 오늘 코디 카드는 여러 개여도 착장
이미지는 한 장만 만든다. 0이면 제한 없음 ([[model-look-toggle]]).

## [2026-09-01] fix | 새로고침마다 네트워크 불안정 토스트
옷장 GET에 JSON 헤더를 붙여 OPTIONS가 Render 슬립에 죽었다. 헤더를 빼고
재시도·/health 깨우기를 넣는다 ([[live-fetch-wake]]).

## [2026-09-02] fix | 착장 대기 문구를 진짜 단계로
2.6초 타이머로 세 문구를 돌리던 걸 걷어냈다. 서버가 `prep/dress/finish/save`를
`_look` 이벤트로 흘리고 카드는 그 키만 그린다. 가운데 픽토그램 두 개는 빼고
sparkle 하나를 문구 앞에 붙였다 ([[model-look-toggle]]).

## [2026-09-02] fix | 신발 옆 깨짐은 프롬프트가 아니라 판 정리였다
`_flatten_look_plate`가 접지 그림자까지 판 색으로 못박아 계단 경계를 만들었다.
밝은 쪽만 못박고 어두운 쪽은 배경 보정량만큼 평행이동한다. 훼손 픽셀 1359→175
([[look-plate-shadow]]).

## [2026-09-02] change | 룩북 모델 키를 낮췄다
7~7.5등신 → 7등신(최대 7.25), "평균 키의 한국 성인, 런웨이 모델 아님".
캐시 `model-id-v10-` / `model-id13-` ([[model-look-toggle]]).

## [2026-09-02] change | 데스크탑 코디 상세 레이아웃
왼쪽 사진 / 오른쪽 가로 한 줄 코디 레일 + 그 아래 품목. 1440x900에서 코디
목록이 접혀 스크롤해야 보이던 걸 없앴다 ([[detail-wide-layout]]).

## [2026-09-02] perf | 착장 지연의 실제 출처를 쟀다
프롬프트(3.9KB)는 범인이 아니다. 입력 이미지 최대 7장 + 1024x1536이 대부분이다.
옷장 사진 다운로드를 병렬로 바꾸고, `[timing] model-look`에 단계별 시간을 붙였다.
`_flatten_look_plate`는 로컬 1.85s — 아직 안 고쳤다 ([[look-latency]]).

## [2026-09-02] fix | 가로 레일 카드가 예전 격자보다 작았다
`width:148px` 고정 → `flex:1 0 148px` + `maxWidth:188px`. 격자의 `1fr`이 칸을
늘려 코디 4개일 때 한 칸이 약 187px였다 ([[detail-wide-layout]]).

## [2026-09-02] fix | 신발 깨짐의 진짜 원인은 판 평탄화 자체였다
앞선 두 번(칠하기 → 평행이동)은 임계값만 옮긴 수정이라 띠 위치만 바뀌었다.
`_flatten_look_plate`를 삭제하고 배경은 레퍼런스 스튜디오를 그대로 둔다.
같은 신발 영역 얼룩 비율 13.6% → 1.9% ([[look-plate-shadow]]).

## [2026-09-02] change | 남성 canonical 레퍼런스를 실제 룩북 컷으로 갈았다
`assets/mood/남자 코디 레퍼런스.png` → `backend/assets/look-identity/m.jpg`.
시드를 한 번 더 젊게 edit하던 단계를 없앴다 — 유료 호출 한 번과 첫 착장 지연이
사라진다. 20대 초중반·7등신 강요 문구도 뺐다. 캐시 `model-id-v11-` / `model-id14-`
([[model-look-toggle]]).

## [2026-09-02] change | 설정·구매내역 안내 문구
새 아이템 포함 코디 힌트는 칸 수와 무관하게 「옷장에 없는 아이템을 넣어요」.
구매내역 유휴 안내는 「먼저 원하는 쇼핑몰을 골라주세요.」 (`08-mypage.jsx`, `04-screens-ab.jsx`).

## [2026-09-02] change | 구매내역 zip 제거, 몰 탭이 곧 세션
`ConnectOrdersModal` zip 설치와 모바일 「컴퓨터에서만」 잠금을 없앴다. 몰을 누르면
`OrderImportSession`이 바로 뜨고, 불러오기가 주문내역을 읽어 그리드에 쌓는다
([[order-import-webview]], `order-import-session.jsx`).

## [2026-09-02] change | 구매내역은 선택 후 CTA, 불러오기는 로그인부터
몰 칩은 고르기만 하고 「주문 내역 가져오기」로 세션을 연다. 세션은 이름+두 줄
안내+불러오기만. 가짜 로고와 동작 없는 뒤로/새로고침은 뺐다. 불러오기는
크롬 로그인 창을 연 뒤에야 옷을 찾는다 ([[order-import-webview]]).

## [2026-09-03] query | 오늘 코디 「최대 10초」는 거짓, 08:20 실측 14.7s+59s
오늘 코디·룩북에서 「최대 10초」 카피를 뺐다. 2026-09-03 08:19 KST 요청은
상품컷 조합 14.7초(옷장 47, 4콤보) 뒤 카드가 한 번에 뜨고, 첫 착장은 +59초.
카드 1개씩 상품컷 스트리밍은 없다. [[look-latency]]

## [2026-09-03] change | 레일 카드 동일 폭, 착장 1장 제한 구멍, 다리 아주 조금
상세 레일은 flex intrinsic 때문에 칸이 제각각이었다. `1 1 148px`+overflow hidden.
`LOOK_TEST_LIMIT`는 오늘 daily 착장 수를 센다(요청마다 have=0이던 구멍).
다리는 패션 일러스트처럼 늘어나면 조금만 짧게. 캐시 `model-id15`. 품질·스튜디오는 그대로.
[[detail-wide-layout]] [[model-look-toggle]]

## [2026-09-03] note | 착장 1장은 품질 테스트용, 실유저는 4장 순차 전환
`LOOK_TEST_LIMIT=1`은 「테스트 종료」 전까지만. 끄면(0) 상품컷 카드마다 대기,
SSE로 끝나는 장부터 착장. 실유저 기본은 4장. [[model-look-toggle]]

## [2026-09-03] change | 바로 보기 구멍·얼굴·배경 단색
양옆은 `#F2F1EE` 고정이 아니라 생성본 모서리 색. 하의 밑단까지 뚫고 마스크 블러.
전신 프롬프트는 얼굴 고정·배경 한 색·비율만 조금. 캐시 `tryon3-`.
[[tryon-setup-from-mypage]]

## [2026-09-11] fix | AI 착장 전신 보존·데일리 코디 다양화
AI 착장은 `model-id18`로 캐시를 갱신했다. 생성본의 정수리·발끝이 경계에 닿으면 한 번 재생성하고, 4:5 카드가 세로로 긴 전신을 만났을 때는 머리 우선 크롭 대신 전체를 축소해 발끝까지 남긴다. 프롬프트는 무드 레퍼런스의 균형 잡힌 전신·매끈한 스튜디오를 강제하며, 장다리·거친 좌우 배경을 금지한다. 데일리 추천은 최근 7일의 상·하의(또는 원피스) 골격을 제외해 신발·가방만 바꾼 반복 코디를 새 추천으로 보지 않는다.
근거: `backend/app/main.py` `_look_needs_reshoot`, `_fit_look_to_card`, `_recent_daily_exclusions`, `fallback_combos`.
[[model-look-toggle]]

## [2026-09-11] fix | AI 픽셀 후처리·레일 크롭 회수
정사각 레일 `cover`는 전신의 머리·발을 잘라서 제거했다. 레일 자체를 4:5로 맞추고
원본을 contain으로 보인다. 배경선을 없애려던 픽셀 단위 평탄화도 결과 질감을 깨뜨릴 수
있어 제거했다. 새 생성은 프롬프트의 매끈한 스튜디오 규칙만 따르고 원본 AI 픽셀을
보존한다. 캐시 `model-id22`.
근거: `frontend/src/proto/05-screens-cde.jsx` `RailCard`·`LookComposite`,
`backend/app/main.py` `_crop_look_to_card`.
[[model-look-toggle]]

## [2026-09-11] fix | AI 착장 배경선·정사각 레일 여백
AI 착장 배경은 원래 연회색 톤을 유지하되, 인물 밖 픽셀만 부드러운 세로 그라데이션으로
정리해 바닥 실선과 자글자글한 노이즈를 없앤다. 생성 인물은 4:5에서 위아래 18% 여백을
두고 다리·전체 키를 아주 조금 줄인다. 이 여백 덕분에 정사각 「오늘의 다른 코디」 레일도
cover로 전신을 채워 좌우 다른 바탕색 띠가 보이지 않는다. 캐시 `model-id21`.
근거: `backend/app/main.py` `_smooth_look_backdrop`, `_model_look_prompt_with_reference`;
`frontend/src/proto/05-screens-cde.jsx` `LookComposite`.
[[model-look-toggle]]

## [2026-09-11] change | 코디 판·AI 착장 원래 색감 복원
흰색 상품판과 AI 착장 배경은 과하게 쨍해 모두 이전의 아이보리 상품판·연회색 스튜디오
색감으로 되돌렸다. 흰 배경 캐시는 다시 쓰지 않도록 `model-id20`으로 분리했다. 전신
보존, 우측 레일 contain, 추가 추천 스켈레톤 분리는 유지한다.
근거: `frontend/src/proto/proto.css`, `05-screens-cde.jsx`, `09-app.jsx`,
`backend/app/main.py` `_model_identity_prompt`·`_model_look_prompt_with_reference`.
[[model-look-toggle]]

## [2026-09-03] change | 바로 보기 구멍은 블러가 아니라 옷 실루엣
블러·4px 팽창을 뺀다. 구멍은 옷 픽셀 그대로, 안쪽 핀홀만 1px closing.
하의는 잡힌 폭 그대로 발 아래까지. [[tryon-setup-from-mypage]]

## [2026-09-03] change | 옷장 상품컷은 GPT 없이 바로
앞 칸은 `recommend_closet`(텍스트 페어링). `_ensure_style_attrs`·gpt-4o는
마지막 wish 카드 뒤에. [[look-latency]]

## [2026-09-03] change | 상세 품목 줄 높이 통일
wish 이유 문장을 줄에서 빼 이름·카테고리 두 줄만. `minHeight: 62`. [[detail-wide-layout]]

## [2026-09-03] change | 레일 선택 테두리는 누르자마자 위까지
호버 리프트와 `scrollIntoView`를 빼 위 테두리가 잘렸다 내려오지 않게. [[detail-wide-layout]]

## [2026-09-04] change | 바로 보기 품질·진행·비교 UX
전신은 `gpt-image-2` high, 흰 티·중청·흰 스니커즈, 캐시 `tryon4-`.
서버가 `body/top/bottom/full` 구멍을 만들고 SSE로 단계를 흘린다.
같은 얼굴 캐시는 한도보다 먼저, 신규 성공만 KST 월 2회.
카메라 2:3, 버튼 재클릭은 기본 착장, 하단 CTA 제거, 우상단 리셋 확인.
근거: `backend/app/main.py` `live_tryon_body` `_tryon_make_assets`;
`frontend/src/proto/10-tryon.jsx` `TryOnCameraOverlay`.
[[tryon-setup-from-mypage]] [[profile-avatar]]

## [2026-09-06] change | 착장 포즈·착용감·AI 생성 표기
시드 정면 포즈와 옷 실루엣을 고정하던 규칙을 뺐다. 3/4 스탠스, 몸에 걸친
원단, 같은 사람의 실사 얼굴. MUSINSA 문구는 생성하지 않고 카드에
`✦ AI로 생성`. 캐시 `model-id16`.
근거: `backend/app/main.py` `_model_look_prompt_with_reference`;
`frontend/src/proto/05-screens-cde.jsx` `LookComposite`. [[model-look-toggle]]

## [2026-09-06] change | 추천 속도·wish 안내·복붙·비상식 코디
스트림을 열기 전에 옷장을 읽던 TTFB를 없앤다. wish 카드는 먼저 붙이고
`제안 아이템을 그리는 중`을 띄운다. 플랫레이는 한 장 이미지라 우클릭 복사.
셔츠+카고+첼시는 감점. [[look-latency]] [[coord-clash]]

## [2026-09-06] change | 바로 보기 얼굴·기본옷·카메라 초회
전신은 프사 본인 실사, 차콜 반팔·중청·흰 스니커, 4% 여백. 캐시 `tryon5-`.
흰 티는 판과 붙어 톱니가 나서 마스크를 차콜 기준으로 바꿨다.
착장 칩은 옷만(카메라 없음). 상의·하의·전체에서만 카메라를 켠다.
근거: `backend/app/main.py` `_TRYON_BODY_PROMPT` `_tryon_seed_component`;
`frontend/src/proto/10-tryon.jsx` `TryOnCameraOverlay`. [[tryon-setup-from-mypage]]

## [2026-09-06] fix | wish 안내 문구는 그리는 중에만
새로고침마다 `제안 아이템을 그리는 중`이 다시 뜨던 건, 이미지 없는 wish를
생성하는 중으로 본 탓이다. 스테이지가 있을 때만 띄우고 `wish-*`는 ALL에서
지우지 않는다. [[model-look-toggle]]

## [2026-09-06] change | 플랫레이 소품은 가방에 묻히지 않게
검정 선글라스가 검정 가방 한가운데에 같은 크기로 앉지 않게. 소품은 작게
모서리로, 같은 톤이 겹치면 테두리. [[look-flatlay-overlap]]

## [2026-09-06] fix | 착장 확대 위아래가 thumb-bg와 붙던 것
뷰어 lookImg는 4:5 스테이지+cover. 생성은 위아래 18% 스튜디오, 크롭 패드 0.12.
`✦ AI로 생성`은 `--ink` 76%라 스튜디오에서도 읽힌다.
근거: `frontend/src/proto/02-shared.jsx` ImageViewer; `backend/app/main.py` `_LOOK_CROP_PAD`.
[[look-img-flex-min]] [[image-viewer-gestures]]

## [2026-09-06] fix | wish 카드 새로고침마다 다시 그리던 것
캐시 복원이 ALL만 봐서 제안 아이템이 빠지고, 서버가 wish id를 바꿔 플랫레이가
다시 조립됐다. 캐시 items를 같이 심고 id를 코디 id에 고정. 오늘 카드는
`추천 코디 N`, 제목 2줄 칸을 없애 부제와 바로 붙인다.
근거: `frontend/src/proto/09-app.jsx` `dailyCacheItemsFromOwned`;
`backend/app/main.py` `persist_combo`. [[model-look-toggle]]

## [2026-09-06] change | 신발은 코디마다 같은 켤레를 반복하지 않는다
댄디·시크에서 첼시만 이기던 건 `max(shoe_score)` 탓이다. 맞는 신발 안에서
이미 쓴 켤레를 감점하고, 격식 충돌이 큰 후보는 돌리지 않는다.
근거: `backend/app/main.py` `_pick_rotating_shoe` `_rebalance_combo_shoes`.
[[coord-clash]]

## [2026-09-06] ops | 오늘 카드 UI는 main에 있어야 실서비스에 보인다
Vercel·Render는 `main`. 피처 브랜치 푸시만으로는 강력 새로고침이 안 먹는다.
[[vercel-github-silent]]

## [2026-09-06] fix | 착장 양끝 띠·추천 번호·룩북 하트
맞추기는 원본 4:5 창. 이미 늘린 이미지는 좌우 9%를 잘라 가린다.
추가 추천은 `추천 코디 5, 6`처럼 이어진다. 룩북 카드는 하트 대신 점 3개로
이름을 고치고, 빼기는 선택 모드만.
근거: `backend/app/main.py` `_fit_look_to_card`;
`frontend/src/proto/06-today.jsx` `dailyLooks`;
`frontend/src/proto/05-screens-cde.jsx` `SavedCard`.
[[look-img-flex-min]] [[lookbook-card]] [[model-look-toggle]]

## [2026-09-06] fix | 착장 여백·확대 가운데·플랫레이 테두리·룩북=옷장
좌우 9% 크롭을 걷어 위아래 스튜디오와 확대 가운데를 되돌렸다. 플랫레이는
자리로만 구분하고 흰 발광을 뺀다. 룩북 그리드는 옷장과 같은 +타일·두 줄 카드.
근거: `frontend/src/proto/02-shared.jsx` ImageViewer;
`frontend/src/proto/05-screens-cde.jsx` `SavedCard` `drawLookCutout`.
[[look-img-flex-min]] [[look-flatlay-overlap]] [[lookbook-card]]

## [2026-09-06] fix | 룩북 더보기 시트를 다른 팝업과 맞춤
썸네일+얇은 테두리 버튼이 옷장 더보기 반쪽처럼 보였다. 오늘 다시 받기와
같이 가운데 제목·채운 버튼·취소.
근거: `frontend/src/proto/05-screens-cde.jsx` `LookbookScreen`. [[lookbook-card]]

## [2026-09-06] fix | 시트 빈 상자·PC 룩북 상세
닫을 때 children을 비우면 손잡이만 남은 상자가 깜빡인다. BottomSheet가
닫히는 동안 마지막 내용을 유지한다. PC 룩북 상세는 오늘과 같이 두 칼럼.
근거: `frontend/src/proto/02-shared.jsx` BottomSheet;
`frontend/src/proto/05-screens-cde.jsx` `DetailScreen`.
[[detail-wide-layout]] [[lookbook-card]]

## [2026-09-06] fix | 룩북 선택 해제 시 기본 화면·더보기 빼기
고른 코디가 없으면 선택 모드를 끄고 +직접 만들기를 다시 보여 준다. 더보기에
「룩북에서 빼기」와 같은 확인 시트.
근거: `frontend/src/proto/05-screens-cde.jsx` `LookbookScreen`. [[lookbook-card]]

## [2026-09-06] fix | 룩북 더보기를 옷장 시트와 맞춤
가운데 제목+채운 버튼 대신 옷장처럼 썸네일 헤더와 테두리/테라코타 버튼.
근거: `frontend/src/proto/05-screens-cde.jsx` `LookbookScreen`;
`frontend/src/proto/02-shared.jsx` `ItemRemoveSheet`. [[lookbook-card]]

## [2026-09-06] fix | 모바일 AI 표기·오늘 카드 부제
모바일 `✦ AI로 생성`은 10px. 오늘 카드 부제는 무드 없이 `N개 조합`.
근거: `frontend/src/proto/proto.css` `.lb-look-ai-mark`;
`frontend/src/proto/06-today.jsx` `TodayCard`. [[model-look-toggle]]

## [2026-09-06] fix | 바로 보기 스켈레톤 원형·실패 문구 두 줄
생성 중 스켈레톤을 불상형(64×96, 윗원 아래각)에서 프사와 같은 80px 원형으로 바꿨다.
실패 문구는 지정한 두 줄. PC `wide`는 생성을 안 돌리고, Chrome 검사 모바일은 `innerWidth`가
줄어 전신 생성이 나간다.
근거: `frontend/src/proto/proto.css` `.lb-tryon-skel`;
`frontend/src/proto/04-screens-ab.jsx` `launchTryOnFromSheet`. [[tryon-setup-from-mypage]]

## [2026-09-06] change | 바로 보기 실패를 이유별 두 줄로
시트는 서버·네트워크·한도·사진 이유를 덮지 않고 그대로 보여 준다. 각 문구는
한 줄이 아니라 `\n` 두 줄. 상품 추출 카피는 쓰지 않는다.
근거: `backend/app/main.py` `_TRYON_FAIL_MSG`;
`frontend/src/proto/09-app.jsx` `formatTryOnErr`. [[tryon-setup-from-mypage]]

## [2026-09-06] fix | 모바일 검색 힌트를 PC 크기로
옷장 검색 placeholder만 13.5px. 입력 글자는 iOS 확대 때문에 16px.
근거: `frontend/src/proto/proto.css` `.lb-search-input`;
`frontend/src/proto/04-screens-ab.jsx` `searchField`. [[mobile-page-zoom]]

## [2026-09-06] fix | 룩북을 옷장처럼 캐시·saved=1로 먼저 그린다
전체 `/outfits`를 기다리다가 실패하면 빈 화면이 남았다. 계정 캐시를 먼저 그리고
저장된 코디만 따로 받는다. IN 목록은 80개씩.
근거: `frontend/src/proto/09-app.jsx` `refreshLive`;
`backend/app/main.py` `live_list_outfits`. [[lookbook-card]]

## [2026-09-06] fix | 오늘·룩북 카드 재입장 애니 제거
사이드 메뉴로 다시 들어가면 `display:none→flex` 때문에 rise 애니가 반복됐다.
TodayCard·SavedCard·OutfitCard에서 `lb-anim-in`을 뺀다.
근거: `frontend/src/proto/06-today.jsx` `TodayCard`;
`frontend/src/proto/05-screens-cde.jsx` `SavedCard`. [[lookbook-card]]

## [2026-09-06] fix | 룩북 첫 페인트에서 전체 outfits를 빼다
저장분(`saved=1`)은 착장 URL만 있으면 옷장 join을 안 한다. 전체 목록은
룩북을 그린 뒤에 받는다. 목록은 무료 모델이 아니다.
근거: `backend/app/main.py` `_lookbook_list_payload`;
`frontend/src/proto/09-app.jsx` `refreshLive`. [[lookbook-card]]

## [2026-09-06] fix | 상품컷 플랫레이 크기를 한 덩어리로 맞춤
3장은 작고 4장은 커 보였다. 그린 뒤 bbox를 카드의 78%로 맞춰 여백을 통일한다.
근거: `frontend/src/proto/05-screens-cde.jsx` `packLookRects`. [[look-flatlay-overlap]]

## [2026-09-06] fix | 지난 추천도 오늘과 같은 버튼 자리
다시 받기·오늘 입기를 빼지 않고 흐리게 둔다. 누르면 같은 토스트.
근거: `frontend/src/proto/06-today.jsx` `TodayScreen`. [[model-look-toggle]]

## [2026-09-06] change | 지난 날 입은 코디는 당일 입었음
잠금·토스트는 같다. 입은 카드만 초록 톤으로 `당일 입었음`.
근거: `frontend/src/proto/06-today.jsx` `TodayCard`. [[model-look-toggle]]

## [2026-09-06] change | 상품컷 덩어리를 옛 2번 카드의 95%로
LOOK_PACK 0.78은 작았다. 0.86으로 올려 통일 전 4개짜리 2번 카드에 가깝게.
캐시 `|flat5`.
근거: `frontend/src/proto/05-screens-cde.jsx` `LOOK_PACK`. [[look-flatlay-overlap]]

## [2026-09-06] change | 룩북 상품컷은 LOOK_PACK을 쓰지 않는다
오늘 코디만 0.86으로 맞춘다. 룩북 `SavedCard`는 패킹 전 크기로 그린다.
근거: `frontend/src/proto/05-screens-cde.jsx` `LookComposite` `pack`. [[look-flatlay-overlap]]

## [2026-09-06] change | 오늘 코디 상품컷을 1.03으로 키움
룩북은 그대로. 오늘만 0.86×1.2. 패킹 전 2번 카드의 약 95%. 캐시 `|flat6`.
근거: `frontend/src/proto/05-screens-cde.jsx` `LOOK_PACK`. [[look-flatlay-overlap]]

## [2026-09-06] change | 상품컷 덩어리를 아주 조금만 내린다
기하 가운데가 위로 보였다. 카드 높이의 2.4%만 내려 위아래 여백을 맞춘다.
캐시 `|flat7` `|flat1`.
근거: `frontend/src/proto/05-screens-cde.jsx` `LOOK_NUDGE_Y`. [[look-flatlay-overlap]]

## [2026-09-06] change | 바로 보기 캐시 tryon6, 어드민은 한도 리셋
캐시를 한 번 올린다. `jsharrykim@gmail.com`은 월 2회에 걸려도 횟수를 지우고 다시 만든다.
근거: `backend/app/main.py` `ensure_within_limit` `_reset_free_action_usage`.
[[tryon-setup-from-mypage]] [[mypage-usage-in-account]]

## [2026-09-06] change | 구매내역 웹뷰 로그인 + PC  Dual-pane 담기
세션을 풀스크린에서 가운데 모달 웹뷰로 바꿨다. 로그인 후 주문내역으로 이동하고, CTA를 누르면 옷이 한 줄씩 쌓인다. PC는 왼쪽 웹뷰·오른쪽 카드. 「담기」는 목록이 끝나기 전에 가능하다.
근거: `frontend/src/proto/order-import-session.jsx`, `backend/app/main.py` `ITEM`/`_order`.
[[order-import-webview]]

## [2026-09-06] change | 몰 주문내역 URL 갱신
무신사 첫 주소가 404(`/mypage/orders`)라 아이템 0개였다. [`/order/order-list`](https://www.musinsa.com/order/order-list)로 바꿨다. 29CM·지그재그·W컨셉·SSG·머스트잇도 로그인 리다이렉트가 있는 현재 경로로 맞춤. 더현대 GNB는 비로그인 404.
근거: `frontend/src/proto/order-platforms.js`, `tools/order-collector/platforms.mjs`.
[[order-import-webview]]

## [2026-09-06] fix | 구매내역 창 실패 문구 두 줄·PC 오안내
수집기가 안 열리면 휴대폰용 「컴퓨터에서 다시」가 PC에도 나왔다. 실패는 `\n` 두 줄. PC는 「쇼핑몰 창을 열지 못했어요」. localhost만이 아니라 LAN 주소도 로컬 수집기를 탄다.
근거: `frontend/src/proto/order-import-session.jsx` `formatOrderErr`, `04-screens-ab.jsx` `onThisComputer`.
[[order-import-webview]]

## [2026-09-06] change | 구매내역 로그인을 모달 안에 그림
무신사 로그인은 iframe이 막혀 별도 크롬이 뜨고 있었다. 수집기를 `--embed` 헤드리스로 바꾸고 화면을 모달에 그린다. 클릭·키는 localhost 입력 API로만 전달하고 비밀번호는 저장하지 않는다.
근거: `tools/order-collector/collect.mjs` `--embed`, `backend/app/main.py` `live_orders_input`.
[[order-import-webview]]

## [2026-09-06] fix | 모달 웹뷰 비율·렉
390×720 스크린샷을 contain으로 그려 옆이 비고 잘렸다. 칸 크기로 뷰포트를 맞추고 아이폰 UA, 화면은 로컬 MJPEG로 바로 붙인다. 클릭은 그 포트로 보낸다.
근거: `tools/order-collector/collect.mjs` `startEmbedServer`, `order-import-session.jsx` `/stream`.
[[order-import-webview]]

## [2026-09-06] fix | 모달 웹뷰 스크롤·확대·안내
휠은 커서 위치에서 페이지가 스크롤되게 했다. 핀치/ctrl+휠로 확대. 기본 1.2배. 안내는 「위 화면에서 로그인해 주세요」.
근거: `collect.mjs` `Input.dispatchMouseEvent` mouseWheel, `order-import-session.jsx` footer.
[[order-import-webview]]

## [2026-09-10] change | 바로 보기 확인 단계 + 백그라운드 생성
탭만 누르면 전신을 만들지 않는다. 「프로필 사진으로 전신 바로보기 이미지 만들기」를 본 뒤 칸/CTA를 눌러야 시작한다. 만들던 중 탭·시트를 나가도 요청은 앱에 남고, 다시 들어오면 진행/완료가 보인다. 진행 바 아래 「처음 한 번만 만들면 돼요」. 스켈레톤 원형은 위로 10px.
근거: `04-screens-ab.jsx` `tryOnBodyReady`·`tryOnStayRef`, `09-app.jsx` `tryOnMakingRef`.
[[tryon-setup-from-mypage]]

## [2026-09-10] query | 바로 보기 「다듬지 못했어요」는 타임아웃 아님
실측 화면(2026-09-10 15:49) 「이미지를 다듬지 못했어요」는 OpenAI 생성 후 구멍 마스크 검증 실패. 타임아웃 문구는 「시간이 너무 오래 걸렸어요」. 실패는 캐시되지 않아 구버전은 탭 재진입마다 `images.edit`를 다시 불렀다.
근거: `backend/app/main.py` `_tryon_assets_valid`, 프론트 `timeoutMs: 180000`.
[[tryon-setup-from-mypage]]

## [2026-09-10] change | 바로 보기 92% 실패를 저장으로 바꾸고 시도도 한도에 넣음
구멍 검증이 약해도 전신을 버린다. OpenAI를 부른 요청은 실패여도 월 2회. 같은 계정 동시 요청은 막는다.
근거: `backend/app/main.py` `live_tryon_body` `_TRYON_BUSY`, `note_usage`를 `images.edit` 앞.
[[tryon-setup-from-mypage]]

## [2026-09-10] fix | 바로 보기 품질·일일 실패 + 오늘 코디 버그
구멍 약하면 약 마스크를 저장하지 않고 생성을 한 번 더 한다. 월 2회는 성공만.
실패는 그날 3회. 「추가로 코디」 스켈레톤 2칸은 버튼을 눌렀을 때만. 9월 쪼리 감점.
PC 레일 AI 배지는 ✦만. 착장 4:5는 머리를 남기고, 캐시 `model-id17` / `tryon7`.
근거: `backend/app/main.py` `live_tryon_body`·`_fit_look_to_card`·`_replace_offseason_shoes`;
`06-today.jsx` `fillingMore`.
[[tryon-setup-from-mypage]] [[coord-clash]] [[model-look-toggle]] [[look-img-flex-min]]

## [2026-09-10] query | 착장 얼굴 잘림은 양옆 늘림 제거의 부작용
2026-09-06 `a7f8ddb`가 가장자리 늘림 대신 원본 4:5 창을 쓰면서, 창보다 인물이 크면 발을 맞추러 창을 내렸다. 타이트 생성본에서 얼굴이 잘렸다. 머리 우선으로 바꿨고, 여백이 있으면 다리도 안 자른다.
근거: `backend/app/main.py` `_fit_look_to_card`; 커밋 `a7f8ddb`.
[[look-img-flex-min]] [[look-plate-shadow]]

## [2026-09-11] change | 바로 보기 전신 생성·카메라 화면 정리
바로 보기 생성 캐시를 `tryon8`로 올려 기존 결과를 재사용하지 않게 했다. 생성 프롬프트는 셀카의 기울기를 따르지 않는 정면 포즈와 위아래 6% 여백을 사용한다. 상·하의 투명화 범위를 넓히고 하의 구멍은 신발 윗선 직전에서 멈춘다. 진행 안내를 왼쪽 정렬하고, 카메라 화면의 리셋 아이콘과 하단 설명을 제거했다. 카메라 스트림은 화면을 다시 열 때 재사용해 브라우저 설정 안내가 반복되지 않게 했다.
근거: `frontend/src/proto/04-screens-ab.jsx`, `frontend/src/proto/10-tryon.jsx`, `backend/app/main.py`.
[[tryon-setup-from-mypage]]

## [2026-09-11] fix | 추천 로딩 카드·AI 착장 배경 통일
추가 추천 스켈레톤은 「추가로 코디 추천받기」를 눌러 생긴 상태에서만 보인다. 모든
스켈레톤과 AI 착장 대기 물결은 페이지 공용 시계로 같은 위상을 쓴다. 상품컷·AI 착장은
흰 바탕으로 통일했고, AI 출력은 행 배경을 흰색으로 정리해 벽·바닥 경계선을 없앤다.
우측 정사각 레일은 AI 착장을 contain으로 그려 전신을 자르지 않는다. 캐시 `model-id19`.
근거: `frontend/src/proto/06-today.jsx` `appending`, `proto.css` shimmer clock,
`05-screens-cde.jsx` `LookComposite`, `backend/app/main.py` `_white_look_backdrop`.
[[model-look-toggle]]

## [2026-09-11] fix | 구매내역 네이티브 WebView·선택 후 상세입력
Electron 데스크톱 래퍼가 쇼핑몰 로그인을 실제 WebView에 띄우고 로그인 뒤 주문내역으로 자동 이동한다. 수집한 옷은 직접 저장하지 않고 선택 후 URL 다건 추가와 같은 상세입력 단계로 넘어간다. 쿠팡은 홈의 로그인 링크를 경유하고 데스크톱 Chrome 요청 헤더를 사용하며, 빈 화면인 브랜디는 지원 목록에서 제거했다.
근거: `desktop/main.cjs`, `frontend/src/proto/order-import-session.jsx`, `frontend/src/proto/04-screens-ab.jsx`, `frontend/src/proto/order-platforms.js`, `tools/order-collector/platforms.mjs`.
[[order-import-webview]] [[add-item-bulk]]

## [2026-09-11] fix | 모바일 구매내역 아이콘을 기능 의미로 통일
모바일 구매내역은 선택 가능한 탭인데 잠금 아이콘이 탭·안내 카드에 반복돼 별도 잠금 기능처럼 보였다. 탭, 안내 카드, PC 전용 CTA를 모두 구매내역 의미의 `bag` 아이콘으로 통일했다.
근거: `frontend/src/proto/04-screens-ab.jsx`.
[[add-item-bulk]]

## [2026-09-11] change | 웹 구매내역 Chrome 확장 팝업
일반 웹은 확장 프로그램이 520×760 쇼핑몰 로그인 팝업을 연다. 로그인 뒤 주문내역으로 다시 이동하고 상품을 한 개씩 기존 구매내역 모달에 전달하며, 성공하면 팝업을 자동으로 닫는다. 웹과 확장 사이 이벤트는 요청 ID로 묶고 Lookbox 출처에서 온 요청만 처리한다. 확장이 없으면 설치 후 새로고침 안내를 보여준다.
근거: `extensions/lookbox-orders/background.js`, `lookbox-bridge.js`, `frontend/src/proto/04-screens-ab.jsx`, `order-import-session.jsx`.
[[order-import-webview]]

## [2026-09-11] fix | 쿠팡 확장 로그인 반환 주소
쿠팡 확장은 주문내역 URL을 로그인 반환 주소로 넣지 않고, 실제 Chrome에서 확인한 홈 반환 로그인 주소를 연 뒤 인증 완료 시 주문내역으로 이동한다. Akamai `Access Denied` 화면은 주문내역 준비 완료로 오인하지 않고 즉시 안내한다. Lookbox 모달을 닫으면 열어 둔 로그인 팝업도 함께 닫는다.
근거: `extensions/lookbox-orders/platforms.js`, `extensions/lookbox-orders/background.js`, `extensions/lookbox-orders/extract.js`, `frontend/src/proto/04-screens-ab.jsx`.
[[order-import-webview]]

## [2026-09-11] change | 구매내역 확장 등록 준비·직접 이미지 등록·UX 정리
Chrome 확장 v0.3.0은 로그인된 브라우저에서 주문내역 썸네일을 받아 사진 등록 경로로 전달한다. 상품 페이지 서버 요청이 막혀도 이미지·상품명·가격·구매처·출처 URL을 보존하고, 중복은 저장 전에 검사한다. Chrome 안내 모달은 360×310px로 줄이고 목록 CTA를 「취소 / N개 담기」로 바꿨다. 구매내역은 다른 소스 탭을 다녀와도 유지하며 「다른 쇼핑몰」에서만 비운다. 모바일 웹은 PC 전용 안내를 표시한다. 웹스토어용 아이콘·화면·설명·개인정보 처리방침도 준비했다.
근거: `extensions/lookbox-orders/`, `frontend/src/proto/04-screens-ab.jsx`, `frontend/src/proto/order-import-session.jsx`, `frontend/src/proto/09-app.jsx`, `backend/app/main.py`, `frontend/public/extension-privacy.html`.
[[order-import-webview]] [[add-item-bulk]] [[url-import-fetch]] [[chrome-extension-publish]]

## [2026-09-11] change | 웹스토어 공개 전 구매내역 UX 미리보기
개발 서버와 `?orderDemo=1`은 실제 확장 설치 없이 가짜 로그인·주문내역 6건·선택·순차 상세입력·완료까지 재현한다. 미리보기 데이터는 서버를 호출하거나 옷장에 저장하지 않는다. 로컬 실제 확장 검수는 `?orderReal=1`로 전환한다.
근거: `frontend/src/proto/04-screens-ab.jsx`, `frontend/src/proto/order-import-session.jsx`.
[[order-import-webview]] [[add-item-bulk]]

## [2026-09-11] change | 웹 구매내역 중첩 모달 제거
Chrome 확장은 로그인 창을 브라우저 팝업으로 따로 열기 때문에 Lookbox 안에 URL 바·로그인 상태를 흉내 낸 두 번째 모달을 띄우지 않는다. 기존 아이템 추가 시트가 「쇼핑몰 로그인 / 주문내역 열기 / 옷 가져오기」 3단계로 바뀌고, 수집 뒤 같은 시트에서 상품 썸네일·구매처·가격·구매일 후보 목록을 보여준다. Electron WebView만 실제 로그인 화면이 필요해 기존 세션 UI를 유지한다.
근거: `frontend/src/proto/04-screens-ab.jsx` `startInlineOrder`·`collectInlineOrders`.
[[order-import-webview]] [[add-item-bulk]]

## [2026-09-12] fix | 구매내역 뒤로가기 초기화·모바일 안내 정리
구매내역 후보의 상세 확인에서 입력 화면으로 뒤로 돌아오면 남아 있던 `done` 단계를 초기화해 쇼핑몰 선택 화면을 다시 보여준다. 모바일 PC 전용 안내에서는 단독 가방 픽토그램을 빼고 문구만 남겼다.
근거: `frontend/src/proto/04-screens-ab.jsx` `goBack`·모바일 구매내역 안내.
[[order-import-webview]] [[add-item-bulk]]

## [2026-09-12] change | 샘플 구매내역을 실제 확장 순서로 수동 진행
샘플 구매내역은 첫 CTA 뒤 결과까지 자동 재생하지 않는다. 사용자가 「로그인 완료 → 주문내역 열기 → 옷 가져오기」를 각각 눌러 확장이 로그인 팝업을 열고 주문내역으로 이동한 뒤 상품을 순차 수집하는 전 과정을 확인한다.
근거: `frontend/src/proto/04-screens-ab.jsx` `startInlineOrder`·`onOrderPrimary`.
[[order-import-webview]] [[add-item-bulk]]

## [2026-09-12] change | 샘플 구매내역에 가상 Chrome 로그인 창 추가
단계 문구만 보이던 샘플을 PC 단일 2열 시트로 확장했다. 왼쪽은 Lookbox 연결 단계, 오른쪽은 주소 표시줄·샘플 계정 입력칸·로그인 CTA가 있는 가상 Chrome이며, 로그인 완료 뒤 주문내역 와이어프레임과 상품별 읽기 완료 상태까지 같은 자리에서 보여준다. 실제 계정 입력과 서버 호출은 하지 않는다.
근거: `frontend/src/proto/02-shared.jsx` `BottomSheet.desktopMaxW`, `frontend/src/proto/04-screens-ab.jsx` `OrderDemoBrowser`, `frontend/src/proto/proto.css` `.lb-order-demo-*`.
[[order-import-webview]] [[add-item-bulk]]

## [2026-09-13] fix | 모바일 구매내역 안내·CTA 단순화
모바일 구매내역 안내에서 보조 Chrome 문구와 별도 가방 안내를 제거하고 「구매내역은 PC에서 불러올 수 있어요」만 남겼다. CTA는 PC와 같은 문구·형태를 낮은 대비로 보이게 하되 클릭은 막지 않아, 탭하면 PC 전용 토스트를 띄운다.
근거: `frontend/src/proto/04-screens-ab.jsx` 모바일 `orders` 패널·CTA.
[[order-import-webview]] [[add-item-bulk]]

## [2026-09-13] fix | 소스 탭 전환 시 추가 시트 리듬 고정
사진·URL은 168px 스테이지와 CTA 위·아래 44px 보조 슬롯을 사용하고, 구매내역·바로 보기는 CTA 위 슬롯을 포함한 212px 박스와 CTA 아래 슬롯을 사용하도록 합계를 고정했다. 모바일 구매내역 문구는 바로 보기와 같은 글꼴로 맞췄고, 바로 보기의 전신 이미지 안내는 두 줄로 바꾸며 프사와 텍스트 간격을 넓혔다. 데모 CTA는 실제 서비스와 같은 「주문 내역 가져오기」로 보이게 했고, 전역 토스트는 바텀시트 CTA와 겹치지 않도록 40px 위로 옮겼다.

## [2026-09-13] fix | 바로 보기 대기·생성 중 좌표 동기화
전신 이미지를 만들기 전 프사 원형은 생성 스켈레톤과, 두 줄 안내는 생성 진행 제목과 각각 같은 카드 좌표를 공유한다. 클릭 전·생성 중 상태가 전환되어도 원형과 텍스트의 시작점이 움직이지 않는다.
근거: `frontend/src/proto/04-screens-ab.jsx` 바로 보기 정적·생성 중 패널, `frontend/src/proto/proto.css` `.lb-tryon-*`.
[[tryon-setup-from-mypage]]
근거: `frontend/src/proto/04-screens-ab.jsx` `mobileOrderTab`·스테이지·힌트 슬롯.
[[add-item-bulk]]

## [2026-09-13] change | 바로 보기 전신의 정면 얼굴·은은한 개인 비율
바로 보기 전신은 셀피의 신원만 유지하고 기울기·3/4 각도는 따라 하지 않아, 항상 정면 수평 얼굴과 정면 전신으로 만든다. 계정의 키·몸무게는 사실적인 성인 비율 안에서 다리선이 조금 더 길어 보이도록 느슨하게만 참고하며, 체형을 과장하지 않는다. 기본 착장은 흰 반팔·중청 데님·흰 스니커즈로 바꾸고, 흰 상의가 바로 보기 구멍과 섞이지 않도록 배경·마스크 기준도 쿨그레이와 밝은 상의에 맞췄다. 캐시 세대는 `tryon9`다.
근거: `backend/app/main.py` `_TRYON_BODY_PROMPT`·`_tryon_body_profile_note`·`_tryon_seed_component`, `frontend/src/proto/03-data.jsx` `TRYON_BODY_REV`.
[[tryon-setup-from-mypage]] [[profile-height-weight]]
2026-09-13 — 구매내역 탭은 확장 설치 상태를 먼저 확인하도록 변경. 미설치·구버전이면 설치/새로고침/가져오기 3단계와 설치 CTA를 표시하고, 개발 서버도 `?orderDemo=1`일 때만 샘플 흐름을 사용한다. [[order-import-webview]]
2026-09-13 — 주문내역으로 모은 상품의 확장 이미지 전달이 실패하면 URL 등록으로 폴백하지 않고, 확장 연결을 확인할 수 있는 문구를 보여 준다. [[url-import-fetch]]
2026-09-13 — 구매내역 설치 CTA는 Chrome·Edge 스토어 설치 페이지를 열도록 하고, Safari·미지원 데스크톱 브라우저는 지원 범위와 사진 등록 대안을 명시한다. [[order-import-webview]]

## [2026-09-13] fix | 바로 보기 기본 상의를 검정으로 복구
밝은 흰 티셔츠는 생성 결과의 그림자·반사에 따라 상의 구멍 검증이 불안정해질 수 있어, 배경과 대비가 충분한 무광 검정 반팔로 바꿨다. 검정·중청은 기존 시드 분리 기준에서 안정적으로 갈라진다. 캐시 세대는 `tryon10`으로 올려 흰 티 결과를 다시 쓰지 않는다.
근거: `backend/app/main.py` `_TRYON_BODY_PROMPT`·`_tryon_seed_component`, `frontend/src/proto/03-data.jsx` `TRYON_BODY_REV`.
[[tryon-setup-from-mypage]]
2026-09-13 — 설치 CTA의 임시 웹스토어 검색 이동을 제거. 출시 후 스토어 상세 URL만 연결하며, 확장은 설치 직후 열린 REALCLOSET 탭에도 브리지를 넣어 새로고침 없이 연결 상태를 다시 확인한다. [[order-import-webview]]
2026-09-13 — 로컬 FE 검수용으로 Chrome 웹 스토어 상세 화면·`Chrome에 추가`·브라우저 권한 확인을 가상으로 추가. 설치 완료를 누르면 실제 설치 없이 쇼핑몰 선택과 가상 로그인 흐름으로 이어진다. [[order-import-webview]]
2026-09-13 — 가상 쇼핑몰 로그인 성공 시 별도 「주문내역 열기」 클릭 없이 주문내역 주소로 즉시 이동하도록 변경했다. 왼쪽의 로그인·주문내역 단계는 동시에 완료 표시되며, 추가 시트의 상단 보조 문구는 구매내역 탭에서도 기존 사진 등록 문구로 유지한다. [[order-import-webview]]
2026-09-13 — URL 제한 문구는 URL 탭의 서버 읽기 경로에만 해당하며, 구매내역은 확장 `FETCH_IMAGE`로 받은 주문내역 썸네일을 파일 등록한다는 경계를 문서화했다. 이미지 전달은 확장 0.3.0 이상이 필요하다. [[order-import-webview]]
2026-09-13 — Chrome 확장 실제 연결도 예전 독립 구매내역 모달이 아니라 PC 2열 진행 시트를 사용하도록 통일했다. 실제 로그인은 Chrome 팝업에서 하되 Lookbox에는 현재 주소와 연결 상태만 보여, 가짜 계정 입력 UI를 실제 흐름에 섞지 않는다. [[order-import-webview]]
2026-09-13 — 2열 Chrome 영역은 주문내역 완료 문구에 머물지 않고, 확장이 실제로 읽은 상품명·썸네일·브랜드·가격을 수집 즉시 누적해 보여 주도록 변경했다. 일반 웹에서 쇼핑몰 HTML 자체를 삽입하지 않는 보안 경계도 명시했다. [[order-import-webview]]
2026-09-13 — 확장 로그인 뒤 사용자의 별도 가져오기 클릭을 기다리지 않고 주문내역을 자동 수집해 오른쪽 영역을 실제 추출 목록으로 채운다. 후보 수집·중복 확인은 AI·크레딧 비용이 없고, 선택 확정 후 사진 등록만 비용 경로라는 점을 문서화했다. [[order-import-webview]]
2026-09-13 — 로그인 쿠키가 있는 쇼핑몰 주문내역은 확장이 비활성 탭에서 읽고 닫게 해 별도 Chrome 창을 띄우지 않는다. 로그인 필요할 때만 해당 탭을 앞으로 가져온다. 2열 시트는 닫힘 중 상태를 유지해 동시에 사라지고, 주문 수집·후보 단계부터 바깥 클릭 닫기를 막았다. [[order-import-webview]]
2026-09-13 — 우측 추출 상품 목록을 자체 스크롤로 바꿨고, 보조 정보의 빈 브랜드 때문에 가격 앞에 남던 구분점을 제거했다. 일반 Chrome의 확장 흐름과 Electron의 실제 `<webview>` 로그인 흐름을 구분해 문서화했다. [[order-import-webview]]
2026-09-13 — 이전 로컬 웹앱의 Playwright 화면 스트림 경로를 구매내역 진입점에 복원했다. 로컬에서는 모달 안에서 실제 쇼핑몰 로그인·클릭·입력·스크롤을 처리하고, 확장은 선택한 주문 썸네일을 파일로 넘기는 데만 쓴다. [[order-import-webview]]
2026-09-13 — 구매내역 후보는 이미 선택한 쇼핑몰에서 온 것이므로, 목록 보조 행에서 반복되는 도메인·구매처를 제거하고 가격만 표시한다. [[order-import-webview]]
2026-09-13 — 옷장 캐시를 먼저 그리고 서버에서 갱신하는 동안에도, 캐시에 근거한 조합 추천 안내를 즉시 표시한다. 최신 옷장 응답이 오면 기존 상태 갱신으로 상의·하의 필요 수를 다시 계산한다. [[add-item-bulk]]
2026-09-13 — 네이버페이는 상품 링크가 아니라 결제 카드·버튼 페이지네이션을 사용해 범용 수집에서 누락됐다. 확장 0.3.18에 전용 카드 추출과 최대 60쪽 버튼 순회를 추가했으며, 첫 페이지 후보는 RC에 즉시 보낸 뒤 나머지는 백그라운드에서 누적한다. [[order-import-webview]]
2026-09-13 — 지그재그 신규가입 후 고정 주문 URL로 이동하면서 로그인 실패처럼 멈추던 흐름을, 가입 완료 감지 뒤 마이페이지의 「주문 배송」 메뉴를 직접 여는 방식으로 교체했다. 메뉴를 열 수 없는 경우는 내부 `NEED_LOGIN` 대신 짧은 재로그인 안내를 보인다. [[order-import-webview]]
2026-09-13 — 네이버페이 결제 카드에는 실제 상품 상세 URL이 없을 수 있어 상세 사진을 자동 보완할 수 없다. 후보를 읽은 뒤 이미지 변경 가능 안내를 한 줄 추가했다. [[order-import-webview]]
2026-09-13 — 지그재그에 실제 주문이 없는 경우는 오류가 아니라 빈 주문 상태로 구분한다. 주문 배송 탭은 열어 둔 채 RC로 돌아오며 첫 주문 뒤 재시도 안내를 보인다. [[order-import-webview]]
2026-09-13 — 에이블리 신규가입 뒤에도 마이페이지의 주문 메뉴를 직접 열도록 추가했고, 주문 없음과 로그인/메뉴 진입 실패를 구분해 안내한다. [[order-import-webview]]
2026-09-13 — 에이블리의 실제 주문내역 주소를 `mobile.a-bly.com/orders`로 교체해 마이페이지 메뉴 클릭 우회를 제거했다. [[order-import-webview]]
2026-09-13 — 주문이 없는 상태는 몰별 예외가 아니라 공통 문구 패턴으로 판별하도록 바꿨다. 실제 주문 없음은 모든 몰에서 첫 주문 뒤 재시도 안내로 통일한다. [[order-import-webview]]
2026-09-13 — 쇼핑몰의 빈 주문 문구가 달라 확장 판별을 통과한 경우에도 RC 후보가 0개면 동일한 빈 결과 안내를 표시하도록 최종 처리 문구를 통일했다. [[order-import-webview]]
2026-09-13 — 에이블리 빈 주문 화면의 실제 표기(「검색 결과가 없습니다.」, 배송중·배송완료 0)를 공통 빈 주문 판별에 추가했다. [[order-import-webview]]
2026-09-13 — 빈 주문·후보 0개 관련 모든 RC 흐름의 최종 문구를 「주문내역에 담을 옷이 없어요. 첫 주문 후 다시 불러와 주세요.」로 통일했다. [[order-import-webview]]
2026-09-13 — 구매내역 시작 전 이미 열린 같은 쇼핑몰 탭을 찾아 우선 사용하도록 변경했다. 로그인 상태도 그 탭에서 확인하며, 탭이 없을 때만 새 탭을 연다. [[order-import-webview]]
2026-09-13 — 네이버페이 이미지 변경 안내를 일반 구매내역 하단이 아니라 후보 목록 바로 아래의 안내 문구 자리에 배치했다. [[order-import-webview]]
2026-09-13 — W컨셉 주문 목록에서 메뉴 「카테고리」가 상품으로 섞이는 문제를 차단하고, 현재·이전 두 12개월 기간을 자동 조회해 최대 3년 후보를 합치도록 추가했다. [[order-import-webview]]
2026-09-13 — KREAM 구매내역은 완료 탭(`my/buying?tab=finished`)만 읽도록 고정하고, 지연 로딩 원본 이미지 속성을 우선 사용하도록 변경했다. [[order-import-webview]]
2026-09-13 — 구매내역 오른쪽 추출 목록에 고정 스크롤 트랙과 위치 썸을 추가해, 긴 목록에서도 길이와 현재 위치를 알 수 있게 했다. [[order-import-webview]]
2026-09-13 — SSG·쿠팡·네이버 종합몰 주문은 패션 신호가 있는 상품만 후보로 남기고, 식품·생활·뷰티·서비스 결제를 수집 단계에서 제외하도록 변경했다. [[order-import-webview]]
2026-09-13 — 머스트잇 주문내역 경로를 `/m/mypage/my_buying`으로 통일하고 확장 버전을 0.3.29로 올렸다.
2026-09-13 — 전 쇼핑몰 공통 추출에서 취소·반품·교환·환불 완료/처리/접수 건을 제외하고, 중복 상품은 목록 상단의 유효 구매 건만 유지하도록 확장 0.3.30에 반영했다.
2026-09-13 — 머스트잇은 판매자/채팅 링크가 아닌 주문 카드의 상품 영역에서 상품 이미지·브랜드·옵션을 읽도록 전용 수집기를 추가하고 확장 버전을 0.3.31로 올렸다.
2026-09-13 — 구매내역 연결 시트의 가상 Chrome 상단을 운영체제 중립적인 브라우저 창 아이콘·안전한 연결 표기로 교체했다.
2026-09-13 — 가상 브라우저의 안전한 연결 보조 표기를 제거하고, 전 쇼핑몰 주문 수집에서 브랜드+제품명 기준 중복 제거를 적용해 가격·사이즈·주문번호가 다른 반복 구매를 하나로 묶었다 (확장 0.3.32).
2026-09-13 — 무신사 주문내역 수집 전에 DateSelector 기간을 오늘 기준 최근 3년으로 설정하고 검색하도록 확장 0.3.33에 반영했다.
2026-09-13 — 쿠팡 주문목록의 연도 필터(`requestYear`)를 현재 연도부터 최근 3개 연도까지 순회해 합산하도록 확장 0.3.34에 추가했다.
2026-09-13 — 지그재그 주문·배송 화면의 기간 필터를 최대 5년으로 자동 설정한 뒤 수집하도록 확장 0.3.35에 반영했다.
# 2026-09-13 — KREAM 완료 구매 목록 수집·표기 보정

- `extensions/lookbox-orders/extract.js`: KREAM `/my/buying/<id>` 완료 구매 행 전용 추출기를 추가하고 취소·검수 불합격 건을 제외했다. 상품 이미지를 앱 공통 `thumb` 필드로 전달한다.
- `frontend/src/proto/04-screens-ab.jsx`, `order-import-session.jsx`: 주문 상품의 보조 정보 순서를 브랜드·사이즈·가격·구매일로 통일했다.
- `extensions/lookbox-orders/background.js`: 크림 상품 이미지를 확장에서 데이터 URL로 변환해 미리보기의 외부 이미지 차단을 피하고, 원본 URL은 등록용으로 보존한다.
- `extensions/lookbox-orders/background.js`, `manifest.json`: 확장 버전을 0.3.38로 올렸다.

# 2026-09-13 — 구매내역 모달 높이 조정

- `frontend/src/proto/order-import-session.jsx`, `proto.css`: 넓은 화면의 주문 선택 패널 높이를 왼쪽 안내 카드보다 짧게 조정하고, 내부 목록 스크롤은 유지했다.

# 2026-09-13 — 무신사 주문 기간 조회 보정

- `extensions/lookbox-orders/extract.js`, `background.js`: 기간 검색창을 연 뒤 최근 3년 날짜를 설정하고 조회하도록 무신사 수집 순서를 보정했다.
- `extensions/lookbox-orders/manifest.json`: 확장 버전을 0.3.39로 올렸다.

# 2026-09-13 — 주문 정보 행동 문구 제외

- `extensions/lookbox-orders/extract.js`, `background.js`: 스냅·상세 보기, 배송 조회, 재구매, 후기 작성 등 행동 버튼 문구를 브랜드·상품 후보에서 제거했다.
- `frontend/src/proto/04-screens-ab.jsx`, `order-import-session.jsx`: 이전 확장 결과도 화면과 등록 초안에서 같은 방식으로 정제한다.
- `extensions/lookbox-orders/manifest.json`: 확장 버전을 0.3.40으로 올렸다.

# 2026-09-13 — 주문 상품 담기 중단

- `frontend/src/proto/04-screens-ab.jsx`: 여러 주문 상품을 확인·담는 중 취소할 수 있게 했고, 중단 전 완료된 상품은 확인 단계에 그대로 넘긴다.

# 2026-09-13 — 취소·반품 주문 공통 제외 보정

- `extensions/lookbox-orders/extract.js`: 상품 링크의 상위 주문 행 상태까지 검사해 취소·반품·교환·환불·결제오류·검수불합격·판매취소 건을 모든 공통 수집 대상에서 제외했다.
- `extensions/lookbox-orders/manifest.json`: 확장 버전을 0.3.41로 올렸다.

# 2026-09-13 — 주문 취소 상태 공통 보정

- `extensions/lookbox-orders/extract.js`: 모든 일반 쇼핑몰에서 상품 링크 직전의 마지막 주문 상태를 읽어 카드 앞에 있는 취소·반품·환불 등 상태도 제외했다.
- `extensions/lookbox-orders/manifest.json`: 확장 버전을 0.3.43으로 올렸다.

# 2026-09-13 — 주문 취소 상태 카드 범위 보정

- `extensions/lookbox-orders/extract.js`: 페이지 전체의 이전 주문 상태 때문에 정상 주문이 제외되는 경로를 제거하고, 상품 카드 안의 완료 상태만 판별하도록 좁혔다.
- `extensions/lookbox-orders/manifest.json`: 확장 버전을 0.3.44로 올렸다.

# 2026-09-13 — 주문 취소 상태 인접 판별

- `extensions/lookbox-orders/extract.js`: 취소·반품·교환·환불의 완료 상태만 같은 열의 바로 다음 상품과 연결하도록 해, 무신사처럼 상태와 상품이 분리된 화면도 처리하면서 다른 주문까지 제외하지 않게 했다.
- `extensions/lookbox-orders/manifest.json`: 확장 버전을 0.3.45로 올렸다.
# 2026-09-15 — 미지원 쇼핑몰 추가 요청 서베이

- 구매내역 쇼핑몰 선택 화면에 이름·주소·사용 목적을 입력하는 요청 UI와 실제 접수 완료 피드백을 추가했다.
- `store_requests`에 사용자별 쇼핑몰 중복을 막아 저장하고, 관리자용 API에서 사이트별 요청 수·최근 요청을 집계한다. Supabase 적용 SQL과 RLS 정책을 스키마에 기록했다. [[store-request-survey]]

# 2026-09-15 — 바로 보기 다중 대상 프로필

- `frontend/src/proto/04-screens-ab.jsx`: 바로보기 탭에 본인·본인 외 선택 UI와 본인 외 등록/편집 바텀시트를 추가했다.
- `frontend/src/proto/09-app.jsx`, `03-data.jsx`: 대상별 마지막 선택·사진·전신 이미지 캐시를 유지하고 대상에 맞춰 생성한다.
- `frontend/src/proto/10-tryon.jsx`, `02-shared.jsx`: 두 대상의 전신이 모두 준비되면 카메라 우상단 전환 버튼을 보여준다.
- `backend/app/main.py`: 본인 외 이미지 저장 슬롯과 성별·연령대·키·몸무게 기반 전신 생성 입력을 추가했다. [[tryon-multiple-profiles]]

# 2026-09-16 — AI 착장 개인화 설정

- `frontend/src/proto/08-mypage.jsx`, `09-app.jsx`, `03-data.jsx`: 설정에 개인 얼굴·체형 착장 토글을 추가하고, 사진·키·몸무게 입력 시트와 계정 단위 `다시 열지 않기`를 연결했다. 기본값은 off다.
- `backend/app/main.py`: 개인 프로필 사진과 키·몸무게를 착장 생성에 전달하고, 사진 해시·수치별 캐시 키와 자연스러운 비율 프롬프트를 적용했다. [[personal-model-look]]

# 2026-09-16 — AI 착장 배경·코디 다양성 보정

- `backend/app/main.py`: 착장 이미지를 레퍼런스 배경 복사가 아닌 새 무봉제 스튜디오 장면으로 생성하고, 가로 경계·띠 보정과 새 캐시 버전을 적용했다.
- `backend/app/main.py`, `frontend/src/proto/09-app.jsx`: 같은 카테고리 중복을 차단하고, 서울 실시간 날씨를 추천 프롬프트·규칙 점수에 반영한다. 기존 AI 착장은 새 프롬프트 버전으로 한 번 재생성한다. [[coord-clash]]

# 2026-09-16 — Acloset 경쟁 포지셔닝 검토

- 현재 제품·기획 문서와 Acloset 공식 자료·실사용 캡처를 비교해, Lookbox의 목표 자리를 `범용 AI 옷장`이 아닌 `구매 전 적합성 검증과 구매결정`으로 정리했다.
- 구매/보류/패스, 활용도·중복도·상황 커버리지, 예상 착용당 비용을 차별화 핵심으로 제안하고 현재 IA·문서 부채를 기록했다. [[acloset-positioning-2026-09]]

# 2026-09-20 — 구매 검토 중심 UX 반영

- 첫 탭을 구매 검토로 전환하고, URL·사진 입력 → 조합 근거 → 구매/보류/패스 → 보류함 재검토 흐름을 구현했다. `considering` 상태는 서버에서 다시 읽는다. [[acloset-positioning-2026-09]]

# 2026-09-16 — 바로보기 본인 외 입력 시트 스크롤 보정

- `frontend/src/proto/04-screens-ab.jsx`: 본인 외 입력 시트를 열 때 내부 스크롤을 상단으로 초기화하고 다음 열림에도 같은 동작을 보장했다.
- `frontend/src/proto/proto.css`: 모바일 본인 외 입력 시트 높이를 다른 바로보기 탭과 맞추고, 긴 상세 입력은 시트 내부에서 스크롤하도록 고정했다. [[tryon-multiple-profiles]]
2026-09-16: 착장 생성 함수의 앞선 프롬프트 반환이 뒤의 identity-lock 프롬프트를 가려 새 인물·새 배경 생성 지시가 실행되던 문제를 수정했다. Image 1 기준 인물의 얼굴·비율·피부 질감·스튜디오를 유지하고 의상만 교체하며, 기존 결과와 분리하도록 캐시를 `model-id28-`로 올렸다. 근거: `backend/app/main.py` `_model_look_prompt_with_reference`, `generate_model_look_image`.
2026-09-16: 플랫레이는 여러 상품컷을 캔버스 data URL로 합성하므로, 브라우저 우클릭 기본 복사가 PNG 클립보드 데이터를 비우는 환경에서 실패했다. 합성 이미지의 우클릭을 가로채 `ClipboardItem(image/png)`으로 단일 PNG를 복사하게 했다. 소품 알파 bbox를 CORS 때문에 읽지 못하면 기존 계산이 가방을 0.62배로 줄이던 것도 수정해, 가방은 최소 1.2배·작은 원본은 최대 1.25배로 보정한다. 캐시는 `flat14`. 근거: `frontend/src/proto/05-screens-cde.jsx` `copyCompositePng`, `lookAccentScale`.
2026-09-16: 남성 AI 착장의 Image 1을 `assets/mood/남자 코디 레퍼런스.png`로 고정했다. 실행 프롬프트는 동일 인물 유지·Image 2+ 옷장 아이템 착용·전신 실사 출력·아이템 추가/삭제 금지와 목록만 남겼고, 체형·나이·피부·포즈·무드·배경·기장 관련 추가 지시를 제거했다. 기존 결과와 분리하도록 캐시는 `model-id29-`로 올렸다. 근거: `backend/app/main.py` `_mood_identity_seed`, `_model_look_prompt_with_reference`.
2026-09-16: 여성 AI 착장의 Image 1도 `assets/mood/여자 코디 레퍼런스.png`를 직접 읽도록 맞췄다. 남녀 모두 mood 폴더의 동명 레퍼런스만 교체하면 다음 착장 생성에 반영되며, 기존 여성 결과는 `model-id30-` 캐시 분리로 재사용하지 않는다. 근거: `backend/app/main.py` `_mood_identity_seed`.
2026-09-16: 기본 AI 착장은 mood 레퍼런스의 인물·구도·배경·조명을 함께 따른다. 개인화 착장은 프로필 사진을 Image 1로, 기본 레퍼런스를 Image 2로 전달하고 키·몸무게를 자연스러운 신체 스케일 가이드로만 쓴다. 레퍼런스 파일 해시를 캐시 키에 포함해 파일 교체 뒤 이전 결과가 남지 않게 했다(`model-id31-`). 근거: `backend/app/main.py` `_model_look_prompt_with_reference`, `generate_model_look_image`.
2026-09-16: 바로 보기 탭에서 전신 이미지 생성 전의 두 줄 안내를 12px 내렸다. 프사 원형은 생성 중 스켈레톤과 같은 좌표를 유지한다. 근거: `frontend/src/proto/proto.css` `.lb-tryon-static-copy`.
2026-09-16: 본인 외 바로 보기 대상 입력에서 관계명·이름 필드를 제거했다. 저장·목록·생성 안내는 이름 없이 사진과 기본 신체 정보만 쓴다. 근거: `frontend/src/proto/04-screens-ab.jsx` `TryOnPersonSheet`.
2026-09-16: 바로 보기 생성 전 안내를 내리던 변경을 되돌리고, 텍스트는 생성 진행 제목과 같은 y=121px로 복원했다. 대신 바로 보기 스테이지를 사진·URL과 같은 168px로 줄여 텍스트 아래 빈 여백과 탭별 시트 높이 차이를 없앴다. 근거: `frontend/src/proto/04-screens-ab.jsx` `panelH`, `frontend/src/proto/proto.css` `.lb-tryon-static-copy`.
2026-09-16: 플랫레이 초기 표시에도 가방 기본 1.2배를 적용하고 캐시를 `flat15`로 분리했다. 합성 복사는 응답 MIME을 그대로 PNG로 포장하지 않고 이미지 디코드 후 실제 PNG로 인코딩해 붙여넣기 호환성을 보장한다. 추천 보정 후처리에서 같은 garment slot이 다시 붙으면 첫 아이템만 남긴다. 근거: `frontend/src/proto/05-screens-cde.jsx` `copyCompositePng`, `backend/app/main.py` `_dedupe_combo_garment_slots`.
2026-09-16: AI 착장 생성 실패를 자동 재시도하지 않아 진행 문구가 초단위로 무한 반복되지 않게 했다. 외부 아이템은 최근 7일 이력과 현재 응답 중복을 피하고, 추천 코디는 상의 종류·핏·패턴·소재와 아이템 자체가 다른 조합을 우선한다. 테스트 모드 fallback에도 같은 다양화 규칙을 적용했다. 근거: `frontend/src/proto/09-app.jsx` `lookFailed`, `backend/app/main.py` `_recent_daily_wishes`, `_diversify_combo_bases`.
2026-09-16: 마이페이지의 `내 얼굴·체형에 맞춰 보기` 하위 설정을 `AI 캐릭터 착장 이미지로 보기`가 켜진 경우에만 표시하도록 상위 토글과 동일한 조건으로 맞췄다. 근거: `frontend/src/proto/08-mypage.jsx` `personalModelLookRow`.
2026-09-16: 사진·URL·바로보기 탭의 168px 미디어 스테이지를 유지하면서, 바로보기 생성 전 프사와 생성 중 스켈레톤을 동일한 72px 원형으로 축소해 모달 안쪽 여백을 맞췄다. 근거: `frontend/src/proto/04-screens-ab.jsx` `TRYON_AVATAR_SIZE`, `frontend/src/proto/proto.css` `.lb-tryon-skel`.
2026-09-17: 바로 보기 생성 전 안내를 사진 기준 한 문장으로 줄이고 프사 아래 8px로 당겼다. 프사는 고정한 채 사진·URL과 같은 168px 스테이지 안에서 여백만 조정했다. 근거: `frontend/src/proto/04-screens-ab.jsx` `tryOnGuide`, `frontend/src/proto/proto.css` `.lb-tryon-static-copy`.
2026-09-17: 구매내역의 텍스트형 쇼핑몰 추가 요청을 기존 몰과 같은 `+ 추가 요청하기` 칩으로 바꿨다. 요청 화면은 이름·주소만 큰 입력으로 받고 박스 내부를 스크롤하며, 하단의 주문내역 CTA 자리를 단일 추가 요청 CTA로 교체했다. 근거: `frontend/src/proto/04-screens-ab.jsx` `storeRequestOpen`, `submitStoreRequest`.
2026-09-17: 쇼핑몰 요청 입력 축소 뒤 `resetLocalDraft`에 남은 `setStoreRequestReason` 호출이 화면 렌더를 끊기던 오류를 제거했다. 세 번째 입력·상태·전송 모두 없고, 새 번들로 교체한다. 근거: `frontend/src/proto/04-screens-ab.jsx` `resetLocalDraft`.
2026-09-17: 바로 보기에는 대상 선택 행(68px)이, 사진·URL에는 추출 힌트 행(44px)이 있어 프사 박스를 같은 168px로 두면 모달이 24px 더 커졌다. 바로 보기 프사 스테이지를 144px로 줄여 세 탭의 전체 높이와 CTA 기준선을 통일했다. 근거: `frontend/src/proto/04-screens-ab.jsx` `panelH`.
2026-09-17: 144px 바로 보기 스테이지에서 프사·생성 스켈레톤과 전후 안내를 위로 올렸다. 생성 중 진행은 보조 안내와 같은 12px·보조색·가운데 정렬의 「상태 (퍼센트)」 한 줄로 바꿨다. 근거: `frontend/src/proto/04-screens-ab.jsx` `tryOnProfilePanel`, `frontend/src/proto/proto.css` `.lb-tryon-progress`.
2026-09-17: 쇼핑몰 추가 요청 칩을 다른 몰 칩과 동일하게 맞추고 `+ 추가 요청하기`가 줄바꿈되지 않게 했다. 로그인 대기 중 다른 쇼핑몰을 선택하면 기존 수집 흐름 토큰을 무효화해 이전 로그인 완료 콜백이 자동 전환을 이어가지 못하게 했다. 근거: `frontend/src/proto/04-screens-ab.jsx` `orderFlowTokenRef`, `chooseOtherOrderShop`.
2026-09-17: 쇼핑몰 추가 요청 제목을 선택 화면 제목과 같은 13.5px 결로 낮추고, 주소 아래 남는 칸에 요청 수 기준 검토·반영 안내를 추가했다. 근거: `frontend/src/proto/04-screens-ab.jsx` `storeRequestOpen`.
2026-09-17: 로그인 대기 중 다른 쇼핑몰로 돌아갈 때 이전 흐름 토큰만 무효화하고 `orderBusy`·오류 배너가 남던 문제를 수정했다. 취소 순간 로그인 열기 문구·후보·오류를 함께 초기화한다. 근거: `frontend/src/proto/04-screens-ab.jsx` `chooseOtherOrderShop`.
2026-09-17: 쇼핑몰 요청 제목을 13.5px로 맞춘 뒤 입력을 16px·52px로 남겨 생긴 위계 불균형을 바로잡았다. 이름·주소는 다른 URL 입력과 같은 14px·48px로 통일했다. 근거: `frontend/src/proto/04-screens-ab.jsx` `storeRequestOpen`.
2026-09-17: 쇼핑몰 선택 화면의 「Chrome에 연결됨」 상태 문구를 제거했다. 확장 설치 여부는 설치 CTA·단계에서만 처리하고, 선택 화면에는 로그인 동작만 안내한다. 근거: `frontend/src/proto/04-screens-ab.jsx` 구매내역 선택 안내.
2026-09-18: 바로 보기에서 본인 외 전신 생성 중 본인을 선택해도 본인 캐시 결과가 로딩 화면으로 덮이지 않도록 `tryOnMakingSubject` 기준으로 진행 화면·CTA를 대상별 분기했다. 본인 외로 돌아오면 같은 요청의 진행률을 이어서 보고, 대상 전환이나 시트 닫힘으로 요청을 취소하지 않는다. 모바일 본인 외 수정 아이콘은 카드 타이틀 행 상단으로 옮겼다. 근거: `frontend/src/proto/04-screens-ab.jsx`, `frontend/src/proto/09-app.jsx`, `frontend/src/proto/proto.css`.
2026-09-18: 92% 정체의 원인이 마스크 품질 재시도인데 단조 증가 진행률 때문에 재시도 중에도 92%로 보이던 문제를 확인했다. `tryon_retry` 단계를 추가하고, 전신 마스크 분리를 768px 이하 축소본에서 처리하며 Pillow 기반 검증·4개 PNG 병렬 업로드로 후처리 시간을 줄였다. 근거: `backend/app/main.py` `_tryon_make_assets`, `_tryon_assets_valid`, `live_tryon_body`.
2026-09-18: 오늘 추천을 상품컷 → 오른쪽 제안 아이템 → 왼쪽 AI 착장 한 장의 단일 순서로 재구성했다. 기본 조합은 상의·하의·신발을 각 한 개만 사용하고 소품을 넣지 않으며, 실제 SSE 단계가 온 카드만 스켈레톤·상태 문구를 표시한다. 제안·착장 프롬프트를 최소화하고 착장 재생성도 제거했다. 근거: `backend/app/main.py` `live_coordinate`, `generate_model_look_image`; `frontend/src/proto/09-app.jsx`, `06-today.jsx`, `05-screens-cde.jsx`.
2026-09-18: 첫 일반 상품컷이 스트림으로 도착하면 AI 착장을 즉시 별도 요청해, 오른쪽부터 순차 생성하는 제안 아이템과 병렬로 보이게 했다. 제안 카드에는 기존 옷장 상품컷을 먼저 유지한 채 새 아이템을 붙이고, 합성 코디의 우클릭 복사를 해제했다. 복사는 돋보기 왼쪽의 명시적 버튼에서만 실행한다. 근거: `frontend/src/proto/09-app.jsx`, `frontend/src/proto/05-screens-cde.jsx`, `frontend/src/proto/06-today.jsx`; [[model-look-toggle]] [[image-viewer-gestures]].
2026-09-18: 데일리 추천이 브라우저의 현재 위치 좌표로 Open-Meteo 관측값을 조회하도록 바꿨다. 현재·체감·최고·최저·강수 상태를 추천 점수에 보내며, 좌표는 계정이나 DB에 저장하지 않는다. 권한 거부나 조회 실패 때만 서울 기본값을 쓴다. 근거: `frontend/src/proto/09-app.jsx` `refreshDeviceWeather`; `backend/app/main.py` `_weather_for_location`, `_weather_item_penalty`; [[location-weather]].
2026-09-18: 추천 코디의 AI 착장·제안 아이템 생성 중에는 카드 좌상단 단계 문구를 보이지 않는다. 실제 진행 키는 생성 대상 판별에만 쓰고, 화면은 중앙 sparkle 아이콘과 스켈레톤 물결만 유지한다. 근거: `frontend/src/proto/05-screens-cde.jsx` `LookPendingMarks`; `frontend/src/proto/proto.css`; [[model-look-toggle]].
2026-09-18: 데일리 4개·추가 2개 추천은 같은 셔츠·니트 등 상의 실루엣을 우선 한 번씩만 쓰고, 최근 추천에서 쓴 실루엣도 후순위로 보낸다. 속성 없는 아이템은 이름으로 유형을 판별한다. 실제 기온이 낮은 날의 여름 전용·더운 날의 겨울 전용 옷은 다양성 후보에서도 강하게 감점한다. 근거: `backend/app/main.py` `fallback_combos`, `_visual_garment_family`, `_weather_item_penalty`; [[coord-clash]] [[location-weather]].
2026-09-20: 오늘의 추천 코디에서 새 아이템 포함 수의 상한을 받을 코디 수에 연동하고, 축소 시 함께 제한했다. 바로 보기 `tryon11`은 얼굴·몸 비율 프롬프트와 5px 마스크 closing으로 불완전한 의류 투명화를 보완했다. 근거: `frontend/src/proto/08-mypage.jsx`, `frontend/src/proto/09-app.jsx`, `frontend/src/proto/03-data.jsx`, `backend/app/main.py`; [[tryon-setup-from-mypage]].
2026-09-20: 오늘의 추천은 위치·날씨 조회를 기다리지 않고 즉시 시작한다. 위치는 브라우저에서 날짜별로 한 번만 확인·저장하며, 첫 추천은 계절 기준으로 그리고 이후 추천은 저장한 현재 날씨를 함께 쓴다. 근거: `frontend/src/proto/09-app.jsx`; [[location-weather]].
2026-09-20: 오늘의 추천 설정에서 새 아이템 포함 코디를 0개로 낮출 수 있게 해, 옷장 안의 아이템만으로 추천받을 수 있다. 근거: `frontend/src/proto/08-mypage.jsx`, `frontend/src/proto/09-app.jsx`.
2026-09-20: 추천 SSE가 keep-alive ping만 받으며 결과 없이 멈추는 경우를 45초에 종료해, 무한 스켈레톤 대신 재시도 가능한 오류로 전환했다. 근거: `frontend/src/proto/09-app.jsx`; [[look-latency]].
2026-09-20: 기기 위치 날씨는 좌표를 짧게 역지오코딩해 `현재 위치 28°` 대신 `서울 28°`처럼 시·군 이름을 표시한다. 지명 조회 실패는 추천·기온 조회를 막지 않는다. 근거: `backend/app/main.py` `_weather_city_name`; [[location-weather]].
2026-09-20: 지역명 표시 배포 후 기존 `현재 위치` 날씨 캐시를 재사용하지 않도록 기기 날씨 캐시 키를 v2로 올렸다. 근거: `frontend/src/proto/09-app.jsx` `DEVICE_WEATHER_CACHE_BASE`; [[location-weather]].
2026-09-20: 추천 스트림은 서버가 계속 생성 중일 때 클라이언트만 45초에 끊지 않는다. AI 착장 2:3 전신은 카드에서 전체 구도를 보존하고, 프롬프트는 다리 연장 없는 현실적인 7~7.5등신을 요구한다. 근거: `frontend/src/proto/09-app.jsx`, `backend/app/main.py`; [[look-latency]] [[look-img-flex-min]].
2026-09-20: 데일리 추천은 동일 하의의 과도한 반복을 제한하고, 테일러드 코트·트렌치와 카고·조거를 금지한다. 저장된 선호 핏·팔레트·무드는 실제 페어링 점수에 반영하며, 외부 제안 상품컷은 1024 정사각 저품질 티어로 빠르게 만든다. 근거: `backend/app/main.py`; [[coord-clash]].
2026-09-20: 오늘 추천 카드가 스트림 수신 단위와 무관하게 첫 카드 뒤부터 360ms 간격으로 한 장씩 나타나고, 추가 추천 중에는 스켈레톤 한 장만 보인다. 근거: `frontend/src/proto/09-app.jsx`, `frontend/src/proto/06-today.jsx`, `frontend/src/proto/proto.css`; [[look-latency]].
2026-09-20: `현재 위치`처럼 역지오코딩이 끝나지 않은 날씨는 기기 캐시에 남기지 않아 다음 진입에서 다시 실제 지명을 조회한다. 외부 아이템 보정은 고정 미니 크로스백 대신 빈 이너·하의·신발을 먼저 채우고, 완성된 코디에서는 아우터·시계·벨트·가방을 최근 제안과 겹치지 않게 고른다. 근거: `frontend/src/proto/09-app.jsx`, `backend/app/main.py`; [[location-weather]] [[coord-clash]].
2026-09-20: 날씨 지역명은 역지오코딩 실패 때도 좌표 범위의 시·도명으로 내리고, `현재 위치`를 새 캐시·화면에 남기지 않도록 v4 캐시로 갱신했다. 모바일 오늘 추천은 AI 인물컷 대신 상품컷 조합만 보이고 카드 이미지 복사 버튼을 제거했다. 호스팅 페이지에서는 로컬 Chrome 주문 창 취소 API를 호출하지 않아 403 콘솔 오류를 막는다. 근거: `backend/app/main.py`, `frontend/src/proto/09-app.jsx`, `frontend/src/proto/06-today.jsx`; [[location-weather]].
2026-09-20: 좌표 범위로 서울·시도를 추정하던 보정을 제거했다. 기존 Nominatim 역지오더의 실제 도시명만 쓰고 Open-Meteo 날씨 조회와 병렬 처리하며, 맑음 코드 `0`을 결측치로 처리해 `날씨 정보`가 나오던 오류도 수정했다. 확인되지 않은 위치는 캐시하지 않는다. 근거: `backend/app/main.py`, `frontend/src/proto/09-app.jsx`; [[location-weather]].
2026-09-20: 플랫레이의 아우터·상의은 같은 고정 자리에서 겹치지 않고, 합성 시점에 PNG 알파 실루엣을 읽어 독립 셀 안에 맞춘다. 원본 캔버스 크기·투명 여백이 달라도 실제 옷의 크기로 보정하고, 4개 핵심 아이템은 2×2 배치로 서로 가리지 않는다. 근거: `frontend/src/proto/05-screens-cde.jsx`; [[look-flatlay-overlap]].
2026-09-20: 데일리 추천은 신발·상의·하의 등 카테고리별로 남은 아이템을 우선 배정한다. 신발이 충분하면 한 켤레씩 소진하고, GPT가 같은 신발을 중복해도 후처리에서 안전한 미사용 켤레로 교체한다. 근거: `backend/app/main.py` `_pick_rotating_shoe`, `_rebalance_combo_shoes`, `_diversify_combo_bases`; `backend/tests/test_coord_sense.py` `ShoeRotateTest`.
2026-09-20: 데일리 신발은 잘 어울리면 최대 두 코디까지 유지하되, 한 켤레가 모든 카드를 차지하지 않도록 세 번째부터 안전한 대안으로 교체한다. 상품컷 합성은 2·3·4·5개를 각각 읽기 좋은 독립 셀로 정렬하고, 6개 이상은 균등 그리드로 이어진다. 근거: `backend/app/main.py` `_pick_rotating_shoe`, `_rebalance_combo_shoes`; `frontend/src/proto/05-screens-cde.jsx` `layerSafeCells`.
2026-09-20: 3개 상품컷은 4개와 같은 2×2 구조에서 우하단만 비운다. 이 경우 카드 채우기 재패킹을 멈춰, 셀을 모두 차지하는 넓은 니트·티셔츠도 가장자리로 밀리지 않고 균형을 유지한다. 근거: `frontend/src/proto/05-screens-cde.jsx` `layerSafeCells`, `flattenLookBoard`.
2026-09-20: 바로 보기 생성 실패가 마스크 검증 단계의 `mask` 오류인지 구분되도록 문구를 `옷 경계를 정리하지 못했어요`로 바꾸고, 모든 실패 안내를 카드 안 한 줄 말줄임으로 통일했다. 근거: `backend/app/main.py` `_TRYON_FAIL_MSG`, `frontend/src/proto/09-app.jsx` `formatTryOnErr`, `frontend/src/proto/04-screens-ab.jsx`.
2026-09-20: `tryon13`으로 올려 이전 불량 전신 캐시를 무효화했다. 흰 상·하의가 판색과 붙는 경우를 정면 전신 기하 보조 마스크로 제거하고, 생성 프롬프트에 키보드·문자·소품 복사를 명시적으로 금지했다. 근거: `backend/app/main.py` `_tryon_make_assets`, `_TRYON_BODY_PROMPT`; `frontend/src/proto/03-data.jsx`.
2026-09-20: 바로 보기 생성 비율을 좌표 기준으로 다시 명시하고 `tryon14`로 캐시를 올렸다. 얼굴 입력은 신원만 사용하고 최종 전신은 머리 11–12%, 허리 48%, 가랑이 62%, 발목 90% 위치의 약 8등신 기준을 따른다. 근거: `backend/app/main.py` `_TRYON_BODY_PROMPT`; `frontend/src/proto/03-data.jsx`.
2026-09-21: 바로보기를 `tryon15`로 재구축했다. 상의·하의 마스크가 넓은 포즈 다각형을 배경·소품까지 옷으로 오인하지 않도록 실제 옷 색과 연결 영역만 보조하고, `tryon14-clean` 서버 캐시 키로 기존 불량 결과를 재사용하지 않는다. 위키: [[tryon-setup-from-mypage]].
2026-09-21: 바로보기 상의 구멍이 포즈 다각형·9px 팽창 때문에 옷 주변까지 뚫리던 문제를 `tryon16`에서 고쳤다. 시드에서 이어진 옷 실루엣만 투명화하고, 옷 안 질감 구멍은 메우되 바깥 윤곽은 키우지 않는다. 근거: `backend/app/main.py` `_tryon_make_assets`, `_tryon_soft_hole`; `frontend/src/proto/03-data.jsx` `TRYON_BODY_REV`. 위키: [[tryon-setup-from-mypage]].
2026-09-21: 색 플러드필이 상의 일부만 뚫고 하의는 주름에서 끊기던 문제를 `tryon17`에서 고쳤다. `gpt-image-1` high가 옷만 투명 자른 뒤, 원본 옷 픽셀을 따라 실루엣을 채운다. 근거: `backend/app/main.py` `_tryon_request_garment_masks`, `_tryon_grow_through`. 위키: [[tryon-setup-from-mypage]].
2026-09-21: 바로보기 94% 정체는 상의·하의 추가 이미지 컷이 3분 클라이언트 제한을 넘기기 직전이라 바가 끝에 붙어 있던 것이다. 마스크는 medium으로 받고 프론트 제한을 5분으로 올렸다. 근거: `backend/app/main.py` `OPENAI_IMAGE_QUALITY_TRYON_MASK`, `frontend/src/proto/09-app.jsx` `timeoutMs`. 위키: [[tryon-setup-from-mypage]].
2026-09-21: 바로보기 옷 자르기 추가 이미지 호출이 93%에서 멈추고 실패 문구가 중복되던 문제를 `tryon18`에서 고쳤다. 마스크는 로컬 시드·실루엣 확장만 쓰고, 실패 안내는 한 줄만 남긴다. 근거: `backend/app/main.py` `_tryon_grow_through`, `frontend/src/proto/09-app.jsx` `formatTryOnErr`. 위키: [[tryon-setup-from-mypage]].
2026-09-21: 바로보기 전신을 `tryon19`로 올렸다. 프사 각도를 버리고 정면·8등신 좌표를 다시 강제하고, 상의는 목라인·하의는 발목까지 세로줄로 투명화한다. 흰 티·연청도 같은 구멍을 쓴다. 근거: `backend/app/main.py` `_TRYON_BODY_PROMPT` `_tryon_extend_columns`; `frontend/src/proto/03-data.jsx` `TRYON_BODY_REV`. 위키: [[tryon-setup-from-mypage]].
2026-09-22: 바로보기 전신 생성 중 본인 외·다른 탭을 다녀오면 보간 %가 단계 시작값(8·78)으로 되감기던 문제를 고쳤다. 진행률 훅은 보고 있는 대상이 아니라 `tryOnMaking` 작업에 붙고, 같은 단계를 다시 넣어도 보간 시작 시각을 유지한다. 근거: `frontend/src/proto/04-screens-ab.jsx` `useImportProgress`. 위키: [[tryon-multiple-profiles]] [[tryon-setup-from-mypage]].
2026-09-22: 바로보기 전신을 `tryon20`으로 올렸다. 흰 티·종아리가 스튜디오 판색으로 먹혀 목·발목이 안 뚫리던 문제를 tryon14 기하 보조 마스크와 세로줄 확장으로 되돌렸다. 근거: `backend/app/main.py` `_tryon_geometry_mask` `_tryon_extend_columns`; `frontend/src/proto/03-data.jsx` `TRYON_BODY_REV`. 위키: [[tryon-setup-from-mypage]].
2026-09-20: 바로 보기 전신을 `tryon12`로 올려 이전 캐시를 무효화했다. 생성본의 옷 색이 흔들려도 상의·하의 시드 색을 기준으로 연결 마스크를 만들고, 9px closing으로 내부 질감 구멍을 메운다. 전신 프롬프트는 얼굴을 약 12% 높이·7.5~8등신으로 제한해 큰 얼굴과 짧은 비율을 줄였다. 카메라 착장 모드에서는 비활성화만 하지 않고 트랙을 해제해 브라우저 활성 카메라 표시가 남지 않게 했다. 근거: `backend/app/main.py` `_tryon_seed_component`, `_TRYON_BODY_PROMPT`, `frontend/src/proto/10-tryon.jsx`, `frontend/src/proto/03-data.jsx`.

- 2026-09-22: 바로 보기 tryon21 — 다각형·세로 확장·검증 후 알파 변형 제거, 지정 의류 색의 연결 영역 및 경계 검증, 캐시/준비 상태 갱신, 8등신 좌표 모순 수정. 마스크 12개·프론트 8개·빌드 통과; 기존 HEAD에서 재현한 회귀 3건. 실제 생성/카메라/배포 미검증. [[tryon-mask-boundaries]]

- 2026-09-22: 바로 보기 목·바짓단의 흰 띠는 영상 contain 여백으로 재현. 카메라만 cover로 수정, PNG/캐시 유지. Chromium 영상 비율 3종 합성 픽셀 검증·빌드 통과. Safari 실기기 미검증. [[tryon-mask-boundaries]]

- 2026-09-22: 사용자가 바로 보기 라이브 결과를 의도대로라고 최종 승인하고 다른 작업 중 변경 금지를 요청함. `3d5eef0`을 `checkpoint/tryon-approved-2026-09-22`로 보존하고 루트 AGENTS.md·[[tryon-mask-boundaries]]·index에 보호 범위와 명시적 변경 요청 요건 기록. 기능 코드 변경 없음.

- 2026-09-22: AI 착장 요청 시작부터 왼쪽 카드에 작업 픽토그램을 표시해 오른쪽 외부 아이템 표시가 먼저 뜨는 문제 수정. 서버 단계·완료·실패 처리는 유지. 근거: `frontend/src/proto/09-app.jsx` `applyModelLooks`. [[model-look-toggle]]

- 2026-09-22: AI 코디의 목록 밖 벨트·시계 복제 방지와 레퍼런스 대비 다리 비율 소폭 축소 지시 추가. 착장 캐시 model-id33, 바로 보기 변경 없음. 근거: `backend/app/main.py` `_model_look_outfit_rules`, `_model_look_prompt_with_reference`. [[model-look-toggle]]

- 2026-09-24: 바로보기 명시 수정 요청. tryon22 재생성, 캐시 PNG 검증, 부분 마스크 거부, 검증 응답 필수, 기본 전체 투명화, 한국어 오류 폴백 및 대칭 정면 포즈 지시. backend/tests/test_tryon_body.py 14개·프론트 10개·빌드 통과. 실사진·카메라·배포 미검증. [[tryon-mask-boundaries]]

- 2026-09-24: 최근 본인 외 생성 실패는 서버 마스크 검증 탈락으로 확인. 생성 백그라운드 작업·상태 저장·재접속 복귀, 생성 세 번 및 저장 재시도, 탈락 항목 기록 추가. tryon22·프롬프트·분리·검증 기준·화면 적용 유지. 백엔드 21개·프론트 15개·빌드 통과. [[tryon-multiple-profiles]]
# 2026-09-24 — 룩북·오늘 추천 AI 착장 이미지 전환
정사각 룩북 썸네일은 AI 착장 이미지를 cover로 보여 좌우 빈 배경 띠를 없앴다. 코디 상세와 오늘 추천 카드에 상품컷/AI 착장 전환을 추가하고, AI 착장이 없으면 10크레딧 생성 확인 뒤 기존 모델 착장 API를 호출한다. 명시적 생성은 자동 생성 개수 제한을 우회한다. 근거: `frontend/src/proto/05-screens-cde.jsx` `LookComposite`, `DetailScreen`; `frontend/src/proto/06-today.jsx` `TodayCard`; `frontend/src/proto/09-app.jsx` `applyModelLooks`. [[lookbook-model-look-switch]]
# 2026-09-24 — AI 착장 크기·전환 아이콘·보기 상태 유지
정사각 썸네일 AI 이미지를 92%로 줄였다. 텍스트 버튼을 돋보기와 같은 크기의 `<>`/sparkle 아이콘으로 바꾸고, 코디 ID별 보기 모드를 기억해 상세의 큰 이미지·우측 레일 카드·오늘 추천 카드에 함께 반영한다. [[lookbook-model-look-switch]]
# 2026-09-24 — 전환 아이콘 정렬·의미 개선
전환 버튼을 돋보기 버튼과 같은 하단 기준선·지름으로 맞췄다. `<>` 대신 양방향 화살표 아이콘을 써 이미지 간 전환 의미를 명확히 했다. [[lookbook-model-look-switch]]
# 2026-09-24 — 룩북 AI 전신은 전체 표시·배경색 일치
정사각 카드에서 AI 이미지의 `cover` 크롭을 제거하고 `contain`으로 전신을 표시한다. 이미지 왼쪽 위 픽셀을 읽어 여백 배경색으로 사용한다. [[lookbook-model-look-switch]]
# 2026-09-24 — 룩북 AI 배경을 원본 이미지에서 이어 표시
단일 샘플 픽셀의 단색 추정을 제거했다. AI 원본을 정사각 카드 배경으로 펼치고, 그 위에 원본 비율 이미지 전체를 contain으로 놓아 배경 톤 차이를 없앤다. [[lookbook-model-look-switch]]
# 2026-09-24 — 룩북·오늘 추천에서 직접 AI 착장 생성 동작 수정
직접 생성 요청에 `explicit` 플래그를 붙여 서버의 자동 생성 테스트 장수 제한을 우회한다. 명시 요청 중 생성 실패와 옷장 상품 누락은 성공처럼 삼키지 않고 오류 응답으로 전달한다. 근거: `frontend/src/proto/09-app.jsx` `applyModelLooks`; `backend/app/main.py` `LiveLooks`, `_apply_model_looks`. [[lookbook-model-look-switch]]
# 2026-09-24 — 직접 AI 착장 재시도와 추가 추천 순서
직접 생성을 누르면 이전 자동 실패 기록에 막히지 않고 재시도한다. 오늘 코디 추가 추천 중 스켈레톤 두 장을 보여주며, append 과정에서 기존 wish 코디를 재정렬하지 않고 새 코디만 뒤에 붙인다. 근거: `frontend/src/proto/09-app.jsx` `applyModelLooks`, `liveAppendDaily`; `frontend/src/proto/06-today.jsx` `fillingMore`. [[model-look-toggle]]
# 2026-09-24 — 오늘 카드의 AI 착장 요청 입력 오류 수정
오늘 카드 callback이 단일 코디 객체를 보내던 경로를 확인했다. `applyModelLooks`가 배열만 받으며 `.filter is not a function` 오류가 났으므로 단일 객체와 배열 모두를 정규화한다. 근거: `frontend/src/proto/06-today.jsx` `TodayCard`; `frontend/src/proto/09-app.jsx` `applyModelLooks`. [[model-look-toggle]]
# 2026-09-24 — 상세 우측 코디 레일은 최대 4장 표시
레일 카드 폭을 사용 가능한 너비의 1/4로 고정하고 간격을 반영해, 넓은 화면도 한 번에 최대 네 장만 보이게 했다. 좁은 레일은 최소 폭과 가로 스크롤을 유지한다. [[detail-wide-layout]]

# 2026-09-24 — 룩북 카드 보기 모드와 AI 배경 테두리
룩북 목록이 상세에서 선택한 코디별 보기 모드를 반영해 상품컷/AI 착장 이미지를 유지한다. 작은 카드에는 AI 메타포만 표시하고, 큰 상세 사진의 생성 문구는 유지한다. 정사각 AI 썸네일 배경은 원본 비율을 유지해 펼치고 불필요한 테두리를 제거했다. 근거: `frontend/src/proto/05-screens-cde.jsx` `LookComposite`, `SavedCard`. [[lookbook-model-look-switch]]

# 2026-09-24 — 룩북 썸네일의 중복 배경 제거
정사각 AI 썸네일의 배경을 원본 이미지 그대로 재표시하던 방식을 흐린 확장 레이어로 교체했다. 전신과 신발 아래 그림자가 배경에 한 번 더 비쳐 겹쳐 보이는 현상을 줄인다. 근거: `frontend/src/proto/05-screens-cde.jsx` `LookComposite`. [[lookbook-model-look-switch]]

# 2026-09-24 — 날씨 상태 누락과 실패 캐시 수정
역지오코딩 실패 때문에 유효한 날씨 응답 전체를 버리던 프론트엔드 검사를 제거하고 지역명은 '현재 위치'로 대체한다. '날씨 정보' 상태의 임시 응답은 기기 하루 캐시와 서버 30분 캐시에 넣지 않으며 Open-Meteo 요청 제한 시간을 늘렸다. 근거: `frontend/src/proto/09-app.jsx` `refreshDeviceWeather`; `backend/app/main.py` `_weather_for_location`. [[location-weather]]

# 2026-09-24 — 룩북 배경 경계 일치
흐린 전체 이미지 배경을 제거하고 AI 이미지 좌우 끝 픽셀을 카드의 빈 영역으로 늘려 붙였다. 중심 원본의 좌우 배경과 카드 여백이 같은 세로 색 흐름을 공유하도록 처리했다. 근거: `frontend/src/proto/05-screens-cde.jsx` `LookComposite`. [[lookbook-model-look-switch]]

# 2026-09-24 — 상세 이미지 진입 시 흔들림 제거
상세 큰 사진 컨테이너의 진입 애니메이션을 제거하고 AI 원본을 우선 로드하도록 해 진입·새로고침 때 폭이 움직이는 듯한 느낌을 줄인다. 근거: `frontend/src/proto/05-screens-cde.jsx` `LookComposite`, `DetailScreen`. [[lookbook-model-look-switch]]

# 2026-09-24 — 상세 이미지 디코딩 후 표시
이미지가 디코딩되기 전에 보였다가 크기가 안정되는 현상을 막기 위해 원본 디코딩 완료 전에는 사진 프레임을 유지하고 이미지를 감춘다. 디코딩 완료 후 고정 4:5 프레임 안에서 한 번에 표시한다. [[lookbook-model-look-switch]]

# 2026-09-24 — 상세 이미지 깜빡임 원인 확인 및 되돌림
실제 상세 화면을 관찰하니 프레임 크기는 계속 368×460으로 고정됐지만, 디코딩 대기 opacity 처리로 이미지가 잠시 숨겨졌다 다시 나타났다. 이 처리를 제거해 이미지가 로드되는 즉시 고정 프레임에 직접 표시한다. 근거: `frontend/src/proto/05-screens-cde.jsx` `LookComposite`.
# 2026-09-24 — AI 착장 이미지 가로 깜빡임
- 새로고침 때 오늘 추천 카드 전체에 `translateY` 애니메이션을 적용하면 이미지가 합성 레이어로 이동하며 첫 페인트와 종료 시 폭이 달라 보일 수 있어, 해당 카드 진입을 opacity-only로 변경했다. 상세 이미지는 기존처럼 고정 4:5 프레임이고 진입 transform이 없다.
- 확인: 실제 추천 코디 상세 진입 관찰에서 렌더링된 프레임은 368×460, 원본은 1024×1280으로 안정적이었다. `frontend/src/proto/proto.css`의 카드 진입 transform을 제거하고 프로덕션 빌드를 확인한다.
# 2026-09-26 — 모바일 바로 보기 생성 전후 안내 통일
생성 전과 전신 생성 후의 안내를 「이 사진으로 옷을 바로 비춰 볼 수 있어요」와 「(모바일 전용)」으로 맞췄다. 생성 CTA는 전신 이미지 만들기, 완료 후 CTA는 바로 보기로 유지한다. PC 문구는 그대로 둔다. 근거: `frontend/src/proto/04-screens-ab.jsx` `tryOnGuide`.
# 2026-09-26 — PC·모바일 바로 보기 안내 통일
생성 전후뿐 아니라 PC와 모바일에서도 프로필 사진 안내를 「이 사진으로 옷을 바로 비춰 볼 수 있어요 · (모바일 전용)」로 통일하고 CTA만 상태에 따라 바뀌게 했다. PC의 생성 제한은 유지한다. `frontend/src/proto/04-screens-ab.jsx` `AddSheet`.
# 2026-09-26 — 바로 보기 안내 위치 고정
생성 완료 상태에만 보조 안내에 absolute 위치를 주던 클래스를 제거했다. 생성 전후에 프사 다음 안내, 모바일 전용 표기가 같은 흐름과 위치로 배치되게 했다. 근거: `04-screens-ab.jsx` `AddSheet`, `proto.css`.
# 2026-09-26 — 본인 외 안내를 본인 탭 구조에 맞춤
보조 문구의 기존 absolute 위치 규칙을 복구하고, 전신 생성 전후 모두 프사 패널에서 같은 클래스를 사용한다. 본인 외 대상에도 본인과 같은 안내·보조 문구 위치를 적용한다. `04-screens-ab.jsx` `AddSheet`, `proto.css`.
# 2026-09-26 — 직전 위치 변경 롤백
보조 문구에 조건 없이 위치 클래스를 붙인 변경을 롤백했다. 기존 본인 탭의 조건부 위치 구조를 복원하고, 본인 외 탭은 같은 패널 마크업과 통일된 안내 문구를 쓴다. `04-screens-ab.jsx` `AddSheet`.
# 2026-09-26 — 바로 보기 문구를 이미지 예시대로 통일
본인·본인 외 프로필 패널에서 생성 전후 모두 안내를 「이 사진으로 옷을 바로 비춰볼 수 있어요」와 다음 줄 「(모바일 전용)」으로 표시한다. 근거: `frontend/src/proto/04-screens-ab.jsx` `AddSheet`.
# 2026-09-26 — 바로 보기 안내 레이아웃 재구성
프로필 패널의 프사·주 안내·모바일 전용 문구를 절대 좌표에서 세로 flex 흐름으로 전환했다. 기존에는 두 문구가 각각 별도 `top` 좌표를 가져 모바일 전용 문구가 프사 위로 이동했다. `frontend/src/proto/proto.css`, `frontend/src/proto/04-screens-ab.jsx`.
# 2026-09-26 — 프로필 전용 안내 컨테이너로 재분리
본인 탭의 기존 위치까지 흔들리지 않도록 공용 안내 클래스 대신 프로필 패널 전용 컨테이너와 두 문구 클래스를 사용한다. 프사 아래에 주 안내, 그 아래에 `(모바일 전용)`을 flex 순서로 배치한다. `frontend/src/proto/proto.css`, `frontend/src/proto/04-screens-ab.jsx`.
# 2026-09-26 — 외부 상품컷·AI 착장 생성 순서 정렬
외부 아이템은 오른쪽 끝 슬롯에 유지하되 상품컷 생성은 해당 슬롯의 왼쪽부터 진행한다. 외부 상품컷 작업이 모두 끝난 뒤 AI 착장 생성도 왼쪽부터 시작하도록 프론트의 조기 착장 호출을 제거했다. `backend/app/main.py` `live_coordinate`, `frontend/src/proto/09-app.jsx` `requestDailyOutfits`.
# 2026-09-26 — 최근 외부 아이템 중복 완화
최근 7일 외부 추천 이력에서 같은 아이템뿐 아니라 같은 카테고리·색 계열도 우선 피하고, 옷장 조합과 맞는 새 후보가 없을 때만 기존 후보로 완화한다. `backend/app/main.py` `_gap_wish`.
# 2026-09-26 — 계정 정보와 비밀번호 설정 분리
마이페이지 개인 정보 모달에서는 비밀번호 입력을 제거하고, 별도 비밀번호 변경 시트에서만 새 비밀번호를 입력·확인하도록 분리했다. 개인 정보 저장은 비밀번호와 무관하게 동작하며 Supabase `updateUser`로 비밀번호를 변경한다. `frontend/src/proto/08-mypage.jsx`, `frontend/src/proto/09-app.jsx`, `frontend/src/live-bridge.js`.
# 2026-09-26 — 바로 보기 안내를 기존 레이아웃으로 복귀
프로필 전용 flex 레이아웃 변경을 되돌리고, 두 탭의 보조 문구를 제거했다. 안내 문구는 `모바일에서 옷을 바로 비춰볼 수 있어요`로 통일한다. `frontend/src/proto/04-screens-ab.jsx`, `frontend/src/proto/proto.css`.
# 2026-09-26 — AI 착장 확인창 모바일 중앙 배치
생성 확인창을 모바일에서도 중앙에 표시하고 최대 높이를 제한해 작은 화면에서 내부 스크롤되게 했다. `frontend/src/proto/02-shared.jsx`, `frontend/src/proto/05-screens-cde.jsx`, `frontend/src/proto/06-today.jsx`.
# 2026-09-26 — 모바일 하단 메뉴에서 구매 검토 제거
모바일 하단 메뉴는 핵심 네 탭만 표시하고, 구매 검토 메뉴 항목은 제거했다. 구매 검토 화면과 데스크톱 사이드바는 유지한다. `frontend/src/proto/04-screens-ab.jsx`.
# 2026-09-26 — 모바일 AI 착장 표식을 아이콘으로 축약
AI 착장 이미지의 `AI로 생성` 설명은 넓은 화면에서 유지하고 모바일에서는 숨겨 ✦ 메타포만 남긴다. `frontend/src/proto/05-screens-cde.jsx`, `frontend/src/proto/proto.css`.
# 2026-09-26 — 룩북 모바일 카드의 이미지 진입 크기 고정
정사각 AI 착장 썸네일은 이미지 로드 후 캔버스 배경을 추가하던 흐름을 없애고, 같은 원본을 고정 cover 배경으로 사용해 진입 시 두 단계로 커지는 인상을 제거한다. 모바일 하단 메뉴의 구매 검토 항목 제거도 함께 원격에 반영한다. `frontend/src/proto/05-screens-cde.jsx`, `frontend/src/proto/04-screens-ab.jsx`.
# 2026-09-26 — 오늘 코디·룩북 카드 구조 통일
두 목록을 같은 흰색 카드 표면과 4:5 이미지 프레임으로 맞추고, AI 착장 썸네일의 보조 확대 배경을 제거해 원본 전체가 한 겹으로 보이게 했다. `frontend/src/proto/05-screens-cde.jsx`, `frontend/src/proto/06-today.jsx`, `frontend/src/proto/proto.css`.

- 2026-09-26 설정 화면 오류: 개인 정보 화면의 비밀번호 변경 행에서 존재하지 않는 아이콘 이름을 사용해 공통 아이콘 렌더러가 `undefined.split`으로 중단됐다. `frontend/src/proto/08-mypage.jsx`에서 등록된 `chevR` 아이콘으로 수정.

# 2026-09-26 — 계정 설정 화면 전환
비밀번호 변경을 중첩 바텀시트 대신 기존 개인정보 시트 내부의 별도 화면으로 구성했다. 뒤로 가기로 복귀하면 개인정보 입력값을 유지하고, 성공 후 프로필 화면으로 돌아온다. `frontend/src/proto/08-mypage.jsx`.

# 2026-09-26 — 코디 추천 피드백
코디 상세에만 좋아요/별로예요를 제공하고, 평가는 코디 metadata와 계정의 최근 40개 스타일 피드백 기록에 저장한다. 다음 추천 후보를 평가 이력으로 재정렬해 좋아한 아이템 조합·스타일을 우선하고 싫어한 조합을 낮춘다. `frontend/src/proto/02-shared.jsx`, `05-screens-cde.jsx`, `09-app.jsx`, `backend/app/main.py`. [[outfit-feedback]]

- 2026-10-02 — 사용자 제공 개멋 영상 2개에서 413개 프레임·263개 변화 후보를 검토해 39개 UX 상태로 통합. 한국 App Store 5.0/33 평가·표시 리뷰 10개, Google Play 출시 목록과 리뷰 미표시, Acloset/Whering/Indyx 자료를 비교. 창작·선택 공유·리믹스 가설과 4주 검증안을 `gamut-benchmark-2026-10.md` 및 `docs/research/gamut-2026-10-02/report.html`에 기록. 제품 코드와 기존 포지셔닝 결정은 변경하지 않음.

- 2026-10-02 — 사용자 후속 승인에 따라 포지셔닝맵/시장 진입 전략과 REALCLOSET 창작·선택 공유·영감·리믹스·투표·기록 로컬 체험 구현. 기존 셸/톤/보호된 바로 보기 보존. SQLite 격리, 로컬 API 프록시, 개발 환경 활성화. 빌드/lint 및 6개 테스트 통과, 데스크톱·390×844 모바일 UI·PNG·실제 반응 저장 검증. [[realcloset-style-studio-2026-10]]

- 2026-10-02 — 사용자 후속 요청으로 기존 룩북을 복원하고 창작/공유를 독립 피드로 이동. 둘러보기/내 스타일의 2개 주요 탭, 첫 샘플 안내, 꾸미기→이름 저장→선택 공유의 단계별 흐름, 보관함 아래 영감/기록/프로필. 피드에만 세이지·샌드/부드러운 카드를 적용. 개발 환경 사이드바/모바일 메뉴에 피드 추가. [[realcloset-feed-2026-10]]

- 2026-10-02: [[realcloset-style-lab-2026-10]] — 구매 검토 사이드 메뉴 제거, 스토리형 스타일 편집기와 원본 OpenMoji/GIPHY/펜/콜라주/밈 추가, 저장·공유·PNG 및 모바일 확인. 검색 키/업로드 자동 검증 제약 기록.

- 2026-10-02: [[realcloset-feed-mobile-2026-10]] — 사용자 피드/꾸미기 피드백 반영: 세로 피드, 모바일/PC 구조 분리, 원터치 재료/직접 변형, 원본 스티커·GIF 확대. 모바일 저장·실제 이동/모서리 변형·피드 반응 검증.

- 2026-10-02: [[realcloset-feed-v3-2026-10]] — GIF 530개, 피드 메뉴/댓글/필터 정리, 중앙 탭 순서, 리믹스 아이콘, 사진 중심 예시 6개와 모바일 검증.

- 2026-10-02: [[realcloset-feed-v3-2026-10]] — 편집기 undo/redo SVG, 기본 무드 이미지 제거, 사용자 이미지 기록과 재료 검색·한글 스티커 매칭 추가.

- 2026-10-02: [[realcloset-feed-v3-2026-10]] — 상단 아이콘 메뉴, 단일 캡션, 중복 더보기 제거, 예시 8종의 레이아웃/문장 다양화, 피드 출처 표기 통합.

- 2026-10-02: [[realcloset-feed-v3-2026-10]] — 본문 12px, 작성자 공개 프로필/게시글/옷 목록, 명시적 옷 공개/철회 API와 개인정보 분리 테스트.

- 2026-10-02: [[realcloset-feed-v3-2026-10]] — 피드 작성자 우측 팔로우/언팔로우 원버튼, 새로고침 유지 검증.

- 2026-10-02: [[realcloset-feed-v3-2026-10]] — 내 스타일 카드 동작 통합, 관리 메뉴, 상단 팔로잉 아이콘/프로필 목록/필터 피드 및 빈 상태 검증.

- 2026-10-02: [[realcloset-feed-v3-2026-10]] — PC 두 영역과 중앙 빈 상태, 모바일 상단 고정/화면 전환 스크롤 초기화, 피드 간격/구분선 개선, 만들기 외곽 클릭 닫힘 검증.

- 2026-10-02: [[realcloset-feed-v3-2026-10]] — 피드 작성자 사진/ID/상대 작성일 한 줄, 보조 문구 제거.

- 2026-10-02: [[realcloset-feed-v3-2026-10]] — PC 제목/피드 정렬과 80px 추천 간격, 공개 옷장 짧은 안내, 공유창 단순화와 별도 2~4개 친구 코디 투표·결과/변경/종료 구현 및 UI/9개 서버 테스트 검증.

- 2026-10-02: [[realcloset-feed-v3-2026-10]] — 이름/무드/날짜 선택 저장 단계를 제거해 꾸미기에서 저장 한 번으로 완료. 저장 후 공유 선택 배너 제거, 모바일 저장/배경 유지와 PC 버튼 확인.

- 2026-10-02: [[realcloset-feed-v3-2026-10]] — PC 우측 영역 24px 오른쪽 이동(열 간격 104px).

- 2026-10-03: [[realcloset-feed-v3-2026-10]] — PC 추천 영역 오른쪽 정렬/내 프로필, 샘플 좋아요 저장, 리스타일 아이콘과 앱 내 알림, 옷 등록 기본 공개/비공개 수정과 공개 프로필 동기화, DEV 빈 상태/데이터 표시 수정, 마이페이지 활동 수/목록 구현. 서버 14개·프런트 5개 테스트 및 빌드 통과, PC/모바일과 별도 로컬 방문자 상호작용 검증.

- 2026-10-03: [[realcloset-feed-v3-2026-10]] — 알림/활동 시트 제목·닫기·본문 여백 통일, 리스타일 연필 편집 아이콘, 팔로잉을 계정 목록→프로필 게시글/공개 옷 흐름으로 변경. PC/모바일 UI 확인과 빌드/프런트 5개 테스트 통과.

- 2026-10-03: [[realcloset-feed-v3-2026-10]] — 새 모달을 기존 BottomSheet/lb-sheet-body 구조로 통일(모바일 하단/PC 중앙), 제목/닫기/본문 여백 일치와 body portal로 DEV 겹침 제거. 빈 옷장 모바일 TopBar/+ 제거, 하단 이동 메뉴 유지. PC/모바일 UI와 빌드/프런트 5개 테스트 확인.

- 2026-10-03: [[realcloset-feed-v3-2026-10]] — 프로필 탭 높이 고정/내부 스크롤, ‘꾸미기에 저장’ 상태와 편집기 저장한 옷 삽입, 공개 옷 10개 예시, 프로필 게시글 상세→리스타일/닫기 복귀, 읽기 전용 캔버스 pan-y로 내 스타일 터치 스크롤 수정. 모바일 실제 흐름/빌드/프런트 5개 테스트 확인.

- 2026-10-03: [[realcloset-feed-v3-2026-10]] — 프로필 사진/공개 옷/게시글 클릭을 확대만 수행하도록 변경. 타인의 재료 저장은 이미지 우측 하단 북마크 on/off 토글로 축소, 저장 해제와 편집기 상태 동기화 추가. PC/모바일 확대·서버 저장 토글·빌드/lint/프런트 5개 테스트 확인.
- 2026-10-03: [[realcloset-feed-v3-2026-10]] — 프로필 공개 옷 안내문 제거, 빈 상태를 프로필 노출 뉘앙스로 자연화. 추가 시작 메뉴 공개 옵션 제거, 추출 후 개별 등록/기존 상세 수정에서 설정 유지.
- 2026-10-03: [[empty-state-center]] — 스타일 편집기 옷장 재료의 원본 목록이 비었을 때 탭 아래 빈 상태 메시지를 바로 표시하고, 검색어 불일치 안내와 분리.

- 2026-10-03: [[realcloset-feed-v3-2026-10]] — PC 추천 영역에 32~80px 우측 여유를 추가해 왼쪽으로 이동. 1512px에서 60.5px 이동/오른쪽 여백 92.5px 확인.

- 2026-10-03: [[empty-state-center]] — 빈 옷장 상단에 4단계 상의/하의 등록 미션 복원, 일부 등록 상태도 공통 마일스톤 적용. 모바일 ‘상의 2 · 하의 2 필요’ 한 줄/0/4 진행 표시와 빌드 확인.

- 2026-10-03: [[realcloset-feed-v3-2026-10]] — PC 편집기 undo/redo SVG 중앙 정렬, 닫기를 오른쪽 세 번째 버튼으로 이동, STYLE LAB/제목 여백 확대. PC 좌표 검증 및 빌드 확인.

- 2026-10-03: [[realcloset-feed-v3-2026-10]] — 만들기 이미지 주소 가져오기 제거, 이미지 추가/추천 문구/옷장/내 아이템/저장한 아이템 문구 반영. PC UI와 빌드 확인.

- 2026-10-03: [[realcloset-feed-v3-2026-10]] — 편집기 서브 타이틀 제거/상단 시트 배경 통일, OpenMoji 공식 안내·CC BY-SA 4.0 확인 후 화면 표기를 별도 출처 페이지로 이동. 외부 PNG/GIPHY 표기 유지. UI/빌드/lint 확인.

- 2026-10-03: [[realcloset-feed-v3-2026-10]] — PC 레이어 버튼을 ‘꾸미기 요소’로 변경, 격자 상단 우측 배치/하단 history 행 제거. 목록 토글·좌표·빌드/lint 확인.

- 2026-10-03: [[realcloset-feed-v3-2026-10]] — 사용자 정정: 꾸미기 요소 버튼을 격자 우측 하단에 배치, 캔버스를 중앙에서 16px 왼쪽 이동. PC 좌우 여백/버튼 위치 확인.

- 2026-10-03: [[realcloset-feed-v3-2026-10]] — 요소 버튼/캔버스 하단 정렬, 스티커·GIF 자동 스크롤 묶음 추가, 이미지 빈 상태 간단 문구. 100→200/60→120 로딩·끝선·빌드/lint 확인.

2026-10-03: 편집기 배경 바깥 여백을 누르면 선택과 옷 교체 모드를 해제한다. 요소/꾸미기 요소 버튼 클릭은 유지한다. `frontend/src/style/story-editor.jsx:74`. PC에서 선택 테두리/선택 패널 1→0 확인.

2026-10-03: 피드 헤더를 본문 열 밖으로 분리해 PC 전체 콘텐츠 폭에 배치했다. 상단 아이콘 오른쪽 끝과 추천 영역 오른쪽 끝을 맞추고 프로필/추천은 헤더 다음 행에 둔다. 모바일 단일 열 유지. `frontend/src/style/experience.jsx:89`, `frontend/src/style/social.css`. PC 아이콘/추천 우측 x=1419.5, 본문/추천 상단 y=77 확인, lint 통과.
- 2026-10-03: [[realcloset-feed-mobile-2026-10]] — GIF 태그와 미리보기 이미지 사이 여백을 16px로 늘림.
- 2026-10-03: [[realcloset-style-lab-2026-10]] — 모바일 선택 패널 겹침 완화, 두 손가락 조작 아이콘, 빈 캔버스 탭 선택 해제, 기본 캔버스 텍스트 선택/수정/삭제 지원.
- 2026-10-03: [[realcloset-feed-v3-2026-10]] — PC 피드/내 스타일 헤더 정렬, 팔로잉 검색 페이지·알림 페이지/서버 페이지 조회, 임시 작업 폐기, 기본 피드 게시·공유 간소화, 코디 투표 질문 입력 제거 및 서버 기본 문구. 빌드/프런트 5개/서버 13개 통과.

- 2026-10-03: 저장한 룩 카드의 텍스트 시작 버튼을 제거하고 피드와 공통 좋아요/저장/편집 액션으로 통일. `experience.jsx`의 PostActions/LookCard, realcloset-feed-v3-2026-10 문서 참조.

- 2026-10-03: 피드 팔로잉 목록 진입 제거, 마이페이지 팔로워·팔로잉 전용 2탭 페이지와 탭별 빈 안내 추가. realcloset-feed-v3-2026-10 참조.

- 2026-10-03: 알림 PC 중앙 패널/모바일 전체 폭 목록과 아이콘·제목·설명 빈 안내 추가. social.jsx NotificationPage/social.css, realcloset-feed-v3-2026-10 참조.

- 2026-10-03: 알림 빈 안내는 EmptyState 재사용, 스타일 관리는 StudioSheet 공통 title 헤더와 메뉴 규격으로 통일. 전용 CSS 중복 제거. empty-state-center/realcloset-feed-v3-2026-10 참조.

- 2026-10-03: 코디 투표 title/description 공통 모달 구조 적용, 전용 헤더와 중복 위 여백 제거. realcloset-feed-v3-2026-10 참조.

- 2026-10-03: 편집기 재료 빈 안내를 help 숨김 규칙에서 분리하고 아이템·이미지·스티커·GIF·문구 빈 목록/검색 안내 통일. empty-state-center 참조.

- 2026-10-03: 텍스트 폼/넣기 단계를 캔버스 직접 입력 및 선택 시 작은 서식 도구로 전환. 굵게·기울임 저장/PNG 반영. realcloset-style-lab-2026-10 참조.

- 2026-10-03: 편집기 이미지/내 아이템 빈 안내 부연 문구, 만들기 폐기 버튼, 리스타일 매칭 토스트 제거. empty-state-center/realcloset-feed-v3-2026-10 참조.

- 2026-10-03: 코디 투표 생성 후 7일 만료 적용. 목록 제외·링크 조회/투표 차단, 생성 모달 기간 안내. 기존 생성 시각 미기록 투표는 마이그레이션 기준. [realcloset-feed-v3-2026-10](realcloset-feed-v3-2026-10.md).

- 2026-10-03: DEV 데이터 채우기의 SSE 추천 응답 파싱 수정, 추천 실패가 옷장 표시/리로드를 막지 않도록 분리. 프런트 빌드 통과. [realcloset-feed-v3-2026-10](realcloset-feed-v3-2026-10.md).

## [2026-10-04] query | 추천 AI 착장 실사화 후보
GPT Image 2.5 공식 발표와 현 착장 코드의 동일 인물·스튜디오 고정 지시를 확인했다. 대화 내 거리·계단 시안 생성, 앱 생성 경로 미적용. [[model-look-realism-2026-10]]

## [2026-10-04] ingest | 무신사 AI 코디 레퍼런스로 의도 정정
사용자가 실제 인물 스냅이 아닌 무신사 AI 생성 코디를 뜻했다고 정정했다. 열린 코디 피드의 AI 표시를 확인하고 실제 이미지 입력으로 회색 스튜디오 3구도 시안을 생성했다. [[model-look-realism-2026-10]]

## [2026-10-04] feature | 무신사 AI 스튜디오 착장 적용
공식 AI 코디 37장(남16·여21)을 저장하고 성별·계정별 비중복 순환을 연결했다. 추천 착장 기본 Flare high, 전신 약80%와 위아래 여백, 캐시 우선 재사용. 실제 서비스 함수 생성 17.3초 성공·44개 테스트 통과. [[model-look-realism-2026-10]]

## [2026-10-04] fix | AI 생성 표시 규칙 유지·확대 화면 모바일 보완
좌측 하단 표시·목록/레일 아이콘·데스크톱 상세 문구를 유지하고 확대 화면도 모바일에서는 문구를 숨긴다. 규칙 검사 3개·운영 빌드 통과. 착장 1df8f3c 운영 /health rev와 Vercel 자동 배포 성공 확인. [[mobile-ai-mark]]

## [2026-10-04] audit | AI 착장 개인화 수치 미반영 확인
사진·키·몸무게는 요청/캐시까지 전달되지만 생성 프롬프트는 키·몸무게를 쓰지 않고 스냅 체형을 기준으로 삼는다. 개인화 체형 수치 적용 설명을 정정했다. 랜덤 구도는 개인화에도 연결되어 있으나 실제 사용자 체형 반영은 보완이 필요하다. [[personal-model-look]]

## [2026-10-04] fix | 개인화 착장 체형 4단계 반영
키 대비 몸무게로 시각적 체형 4단계를 선택하고 얼굴은 사용자 사진·스냅은 포즈/구도만 참조하도록 수정했다. 체형 과장 금지·수치 검증·개인화 캐시 personal-body1, 개인화 off와 바로 보기 유지. 48개 테스트 통과. [[personal-model-look]]

## [2026-10-04] UX | 첫 진입 3단계 가이드 제거
첫 진입에서 옷장 UI를 덮던 “처음 시작하기” 안내 팝업과 완료 저장 로직을 제거했다. 사용자는 바로 옷장 빈 화면에서 핵심 행동을 선택한다. 회원가입 선호 설정 단계는 유지한다. `frontend/src/proto/09-app.jsx`. [[first-entry-flow]]

- 2026-10-04: 날씨 고정 실패값/위치 확인 정체 수정(조회 제한·직접 관측 복구·재시도·30분 캐시); 상품컷 flat19 겹침 배치와 태그 정보 토글 구현. [location-weather](location-weather.md), [look-flatlay-overlap](look-flatlay-overlap.md).

- 2026-10-04: 모바일 정보 축소·태그/AI/확대 3개 정렬·전환 아이콘·생성 상품 표기·아이템 메뉴 내 코디 추천과 저장/진행 복귀 구현. 승인 B 아이보리 배경과 4:5 직접 생성, 측면광 배경 여백 연결 적용. [item-outfit-menu](item-outfit-menu.md), [model-look-realism-2026-10](model-look-realism-2026-10.md).

- 2026-10-05: 아이템 코디 메뉴 고정 빈 여백 제거·스켈레톤 목표 수 반영·서버 착장→제안 생성 순서·성별 명시/남성 레퍼런스 정리·직접 코디 선택 버튼·6개/중복/원피스 충돌 안내와 서버 검증. [item-outfit-menu](item-outfit-menu.md).

- 2026-10-05: 선택 코디 후보가 요청 수보다 적을 때도 outfits_ready 확정 개수로 스켈레톤 목표를 보정. [item-outfit-menu](item-outfit-menu.md).

- 2026-10-05: 사용자 선택으로 AI 착장 배경을 B 측면광 아이보리에서 A 웜 그레이지/고른 확산광으로 변경. 기본·개인화 프롬프트와 새 생성 캐시 적용, 기존 이미지 유지. [model-look-realism-2026-10](model-look-realism-2026-10.md).

## [2026-10-06] UX | 신규 피드 샘플 톤 정리
신규 로컬 피드 샘플을 최신 AI 착장 이미지로 교체하고 전신 중심 레이아웃, 뉴트럴 배경, 오렌지 포인트, AI 샘플 라벨을 적용했다. 만들기 버튼과 팔로우 버튼의 톤도 맞췄다. [[realcloset-feed-2026-10]]

## [2026-10-06] UX | 피드 변경 롤백·만들기 컬러 통일
직전 피드 버튼/샘플 태그/뉴트럴 일괄 변경은 요청 오해로 되돌렸다. mood 파생 샘플을 제거하고 현재 서비스 생성 경로의 실제 상품 기반 착장 4장과 상품컷·구매가 기록으로 8개 사용자 스타일을 구성했다. 편집기의 라임 UI를 오렌지/서비스 뉴트럴로 통일하고 실제 코디 착장/브랜드/가격을 만들기·저장·PNG로 연결했다. [[realcloset-feed-2026-10]] [[realcloset-style-lab-2026-10]]

## [2026-10-06] fix | 배포 후 오래 열린 탭의 청크 404 복구
Vite 동적 모듈 로드 실패를 감지하면 세션당 한 번만 페이지를 새로고침해 최신 배포 파일을 받도록 했다. [[stale-vite-chunk]]

## [2026-10-06] UX | 피드 상품 목록과 재료 담기
북마크 옆 목록 아이콘으로 작성자가 입력한 상품 목록/상세를 표시하고, 바깥 클릭으로 닫히는 공통 모달을 적용했다. 아이템은 만들기 재료(type=item)로 담아 저장한 룩(type=look)/내 옷장과 분리한다. 만들기 재료 명칭과 입력 정보 저장 필드를 연결했다. [[realcloset-feed-v3-2026-10]]

- 2026-10-06: 피드 상품 목록 옆 공유 버튼/ShareSheet 추가. 카톡·다른 앱 native 파일 공유, PNG 저장, 링크 복사, 로컬 링크 제한 안내. 기존 이미지 내보내기 렌더러 공용화, 본인 공개 범위 유지. 로컬 모바일 표시 및 lint 확인; 실제 메시지 미전송. [[realcloset-feed-v3-2026-10]]

- 2026-10-06: 피드 상품 샘플을 가격/상세 정보 포함, 일부 정보, 종류만 입력한 예시로 구분. 기존 착장·상품컷 유지. lint 및 로컬 상세 표시 확인. [[realcloset-feed-v3-2026-10]]

- 2026-10-06: 피드 목록 모달 제목을 피드 아이템으로 변경. 안내·개수·빈 상태·상세 복귀·목록 버튼 접근성 문구도 아이템으로 통일. frontend/src/style/product-sheet.jsx, experience.jsx PostActions.

- 2026-10-06: 서비스/피드 공개 사진 분리. feedAvatar 별도 저장·기본 빈 프로필·공개 프로필 선택/삭제·얼굴 없는 이미지 허용. 오늘 코디 잠금 배너를 옷장 빈 화면 구성으로 통일, 배너 추가 버튼 제거. JSX lint 오류 없음(기존 경고), 로컬 공개 프로필/빈 오늘 코디 화면 확인. [[profile-avatar]] [[empty-state-center]]

- 2026-10-06: 저장한 룩 빈 화면 공통 EmptyState 적용. 공개 옷 담기 용도/사용 경로 한 줄과 담김 표시. 공유창 카톡 전용 버튼 제거, 기본 공유·복사·PNG 저장 3개와 복사 시 로컬 제한 안내만 유지. lint/로컬 화면 확인. [[realcloset-feed-v3-2026-10]]

- 2026-10-06: 공개 옷 상시 안내 제거, 저장 성공 시 한 줄 “만들기 재료에 담았어요” 토스트로 변경. 모든 공개 프로필 경로에 적용, 중복 토스트 억제. [[realcloset-feed-v3-2026-10]]

- 2026-10-06: 공유 시트 이중 내부 패딩 제거, 제목/미리보기/공유 버튼 여백 축소 및 내용 높이에 맞춤. 공유 화면에만 적용. frontend/src/style/experience.css rc-studio-sheet:has(>.rc-feed-share).

- 2026-10-06: 본인 공개 프로필 게시글 카드/확대에 편집 버튼, 기존 원본으로 만들기 진입. 내 스타일·공개 피드·관계 목록/검색 단독 빈 화면을 공통 EmptyState로 통일. lint 및 실제 내 스타일 0개 화면 확인. [[realcloset-feed-v3-2026-10]]

- 2026-10-06: 피드 북마크 페이지 이름을 저장한 피드로 통일. 제목/진입 버튼/로딩/빈 안내/저장 접근성·취소 토스트 변경. 빈 안내는 아직 저장한 피드가 없어요. frontend/src/style/experience.jsx.

- 2026-10-06: 본인 게시물 페이지를 내 피드/내가 만든 피드/아직 만든 피드가 없어요 및 피드 만들기로 통일. 내부 섹션 키 유지. 저장한 피드 로딩 조사 수정. frontend/src/style/experience.jsx.

- 2026-10-07: 온보딩/설정 무드 캐주얼·미니멀 시안 2장 생성. 기존 카테고리와 WebP·480px·우선/지연 로딩 유지 조건 기록. 서비스 이미지/코드 적용은 승인 대기. [[mood-groups]]

- 2026-10-07: 코디 배경 아이스 블루 시안 생성, 공통 토큰·앱 기본 TONES·피드/꾸미기 표면을 블루 화이트로 로컬 적용. 빌드 및 실제 모바일 렌더링 확인. 추천 생성 프롬프트/캐시와 바로 보기 유지. [[ice-blue-theme-2026-10]]

- 2026-10-07: 피드/상단의 별도 surface 덮어쓰기를 공통 페이지 토큰으로 연결. 서비스 주요 화면·4개 가상 페르소나·20개 시나리오를 근거별 검토하고 화이트/라벤더 블루 시스템·3팔레트 비교 페이지 작성. 빌드/프런트5 tests 통과, 백엔드10/13 통과(공개 가격 기대값3 불일치). [[design-direction-2026-10]]

- 2026-10-07: 디자인 비교 시안 12조합 이미지/전환·1280px/393px 가로 넘침 없음 확인. 제안 텍스트6 조합 대비 모두4.5 이상. 실제 피드에서 테마/API 표시 확인. [[design-direction-2026-10]]

- 2026-10-07: 사용자 승인한 화이트/라벤더 블루를 공통 root·앱 TONES 기본값·피드/편집기/프로필/친구 투표에 로컬 적용. 빌드/실제 화면 전환/색상 확인. 이미지 로딩·캐시·바로 보기 유지. [[design-direction-2026-10]]

- 2026-10-07: 사용자 요청으로 오늘의 이미지 배경·색상 탐색 및 테마 적용 철회. 공통 토큰/앱 기본값은 기존 아이보리·차콜, 피드/편집기/프로필/친구 투표는 기존 색상으로 복원. 공개 비교 페이지·시안 제거. 추천 생성 설정·원본 이미지·캐시·지연 로딩·바로 보기 유지. 로컬 피드 배경 rgb(250,249,246), root #EFEDE8/강조 #1A1A1A 및 빌드 확인. [[design-direction-2026-10]]

- 2026-10-07: 로컬 구매내역 자동 담기를 SQLite 서버 큐로 분리하고 접수 후 앱 종료/서버 재시작 복귀·진행 표시·옷장 갱신을 추가. 오늘 코디에 직접 입혀보기(옷장/리소스·드래그/탭·자동 생성/포즈·기록·룩북/피드 연결) 적용. 큐 테스트6개/빌드/신규 모듈 lint 통과, 393px 실제 서버 접수·테스트 생성·룩북 DB 저장 확인. 실제 AI 품질 및100개 실몰 수집은 미검증. [[closet-background-studio]]

- 2026-10-07: 직접 입혀보기를 실제 AI 모드로 확인. 회색 티셔츠/검정 카고 슬랙스 착장19.6초 생성·실제 룩북 저장·재진입 시 결과/아이템 복원·피드 편집 연결 확인. 초기 테스트 이미지/저장 레코드 제거, 서버는 AI_TEST_MODE=0 유지. [[closet-background-studio]]

- 2026-10-07: 전체 18개 무드 이미지 개별 생성. 웜 그레이지·전신 구도와 기존 분류 유지, 힙한 스타일링·모델 연출. `frontend/public/mood-preview.html:1`에 전체 비교/확대/원본 다운로드 제공. 480×600 WebP 총 256KB, 기존 서비스 이미지·로딩 로직 미교체. [[mood-groups]]

- 2026-10-07: 사용자 승인으로 무드 카드 WebP 18장 교체, manifest 파일 해시로 캐시 분리. 기존 480px·압축·우선/지연 로딩과 분류 유지. 여성 전용 마지막 3장은 카드이며, 실제 생성용 남녀 레퍼런스는 `_mood_identity_seed`에서 계속 사용하므로 유지. 빌드 및 18개 로컬 응답 해시 확인. [[mood-groups]]

- 2026-10-07: 스포티를 외출용 스포츠 믹스로 수정해 카드·갤러리·원본 ZIP 교체. 윈드브레이커에 치노/스커트와 러닝화 조합, 기존 인물·배경·구도 유지. 480×600 WebP 17,770B·캐시 분리·로컬 응답 확인. [[mood-groups]]

- 2026-10-07: 클래식을 트위드·울·타이·로퍼 중심의 전통적인 조합으로 수정. 기존 모델·스튜디오 구도 유지, 서비스·갤러리·원본 ZIP 반영 및 캐시 분리. 480×600 WebP 15,574B·로컬 응답 확인. [[mood-groups]]

- 2026-10-07: 스포티 의상 재해석을 사용자 지적으로 정정. 최초 서비스 카드의 후드 재킷·남성 반바지·여성 트랙 팬츠·숄더백 그대로 새 시리즈 모델/배경/조명에 맞춤. 서비스·갤러리·ZIP·캐시 반영, 480px WebP 및 로컬 응답 확인. [[mood-groups]]

- 2026-10-07: `efd5831` 무드 카드 18장/manifest만 라이브 배포. Vercel Production Ready, realcloset.vercel.app 이미지 18장 바이트·앱 번들 새 해시 URL 검증 완료. 다른 로컬 변경 제외. [[mood-groups]]

- 2026-10-07: 로컬 전용 마이 AI 착장 ON 하위 선택 코디 자동 생성 옵션(기본 OFF), 최초 활성화 비용 모달/한 줄 설명. 계정별 로컬 저장, 선택 코디 요청과 캐시 모드 분리. JSX lint 오류 없음, 브라우저 모듈 로드 문제로 화면 확인 미완료. [[model-look-confirm-modal]]

- 2026-10-07: 로컬 선택/개별 아이템 코디 개수 및 더 받기를 마이 설정으로 통일. 성별·개인정보·선호·AI 설정 변경 시 선택 작업 캐시 분리. 생성 안내/계정별 기기 다시 보지 않기 추가. JSX lint 오류 없음, 브라우저 로딩 문제로 실생성 미확인. [[item-outfit-menu]]

2026-10-07 — PC 피드 전면 레이아웃 요청: 추천 우측 레일을 제거하고 반응형 갤러리·전체/팔로잉·상세 확대 적용. 서비스 방향에 맞춰 기본 URL과 랜딩 시작을 옷장으로 통일. PC/모바일·새로고침 검증, 빌드/lint 오류 없음/기존 프런트 5 tests 통과. [[feed-desktop-gallery-2026-10]].

2026-10-07: 직접 입혀보기 공통 앱 레이아웃·하단 진입/빈 옷장 숨김·자동 생성 제거·선택 묶음 드롭·포즈 화살표 간격·남녀 기본 캐릭터 실제 생성·얼굴/체형/퍼스널 컬러 선택 개인화·공통 AI pill. 남성 레퍼런스 be57aa6882dd4337ac5bb696e15b6d74 오분류를 이미지 검토로 발견·제거하고 REFERENCE_REV/선택 캐시/스튜디오 복원 버전 분리. 근거: closet-background-studio, model-look-realism-2026-10.

2026-10-07 검증 완료: 남성 레퍼런스 오분류 수정 후 실제 남성 캐릭터·선택 상품컷 착장 생성/PC 화면 확인, 클릭 선택 시 미생성·묶음 드롭 접수 확인. _wardrobe_rows_by_ids storage_path 누락 수정, 실제 재시도 완료. 관련 14개 테스트·lint·빌드 통과.

2026-10-07 — 피드 상세 제목 18px/모바일 17px, 중복 signature 제거·출처 하단 이동·아이템 작은 목록 적용. rc-social-update/탭 복귀/필터 전환 시 follows 갱신 수정. 상세 팔로우→필터 표시→언팔로우 제거 실제 UI 검증, PC/모바일 배치·빌드/lint 확인. [[feed-desktop-gallery-2026-10]].

2026-10-07 — 사용자 요청으로 PC 피드 작성자·팔로우 행을 이미지 위로 이동. [[feed-desktop-gallery-2026-10]].

2026-10-07 — 피드 탐색 안내에 저장 의미 추가, 모바일 한 줄 표시. [[feed-desktop-gallery-2026-10]].

2026-10-07 — 피드 끝 펼침 출처 제거·얇은 끝 안내/맨 위로 배치. OpenMoji/GIPHY 공식 조건 확인, 필요한 게시물에만 출처 연결. PC/모바일 하단과 맨 위로 UI 검증, 빌드/lint 통과. [[feed-desktop-gallery-2026-10]].

2026-10-07 — 새 피드 기본 공개·모바일/PC 공개 범위 폴딩 제거. 선택 범위를 public으로 덮어쓰던 저장 오류 수정·본인 게시물 공유에서도 편집 가능. 기존 비공개 선택/초안 사진 동의 유지. 6 tests/build/lint 및 실제 3범위 저장/재진입 검증. [[feed-desktop-gallery-2026-10]].

2026-10-07 — 코디 투표 목록을 미리보기 카드로 변경·남은 기간/종료 시간 표시·매분 만료 목록 제외. 기존 서버 7일 만료 유지 및 새 만료 테스트 통과. 기존 스냅샷 가격필드 테스트 실패 별도 기록. 모바일 UI/빌드/lint 확인. [[feed-desktop-gallery-2026-10]].

2026-10-07 — 기존 피드 편집을 수정하기/수정 완료로 구분·변경 취소/수정 완료 확인창 추가·미변경 저장 비활성·공개 범위와 별도 초안 유지. 실제 취소 원본 유지/저장 재진입 확인 후 테스트 배경 복원. 빌드/lint 통과. [[feed-desktop-gallery-2026-10]].

- 2026-10-07: 모바일 텍스트 서식 메뉴를 하단으로 이동하고 캔버스 겹침 방지 공간 확보. 옷장 등 재료 닫기 화살표 SVG 통일·중앙 정렬, 실제 메뉴 닫기·모바일 겹침 없음 및 빌드/lint 확인. [[feed-desktop-gallery-2026-10]].

- 2026-10-07: 모바일 요소 선택 패널을 이름/핵심 액션만 있는 48px 한 줄 바로 축소. 반복 제스처 안내 숨김, 실제 모바일 선택/선택 해제 및 빌드 확인. [[feed-desktop-gallery-2026-10]].

- 2026-10-07: 모바일 재료 검색창 sticky 영역을 패널 상단까지 확장해 GIF 등 목록이 검색창 위로 비치는 문제 수정. 실제 GIF 목록 스크롤 및 빌드 확인. [[feed-desktop-gallery-2026-10]].

- 2026-10-07: 피드 끝 안내/맨 위로 버튼을 중앙 세로 배치하고 마지막 카드와 분리 간격 확대. 실제 PC 하단/버튼 및 빌드 확인. [[feed-desktop-gallery-2026-10]].

2026-10-07: 직접 입혀보기 캐릭터 영역을 PC·모바일 모두 4:5로 고정·중앙 정렬. 모바일 contain 양옆의 별도 회색 배경 노출 제거. 근거: frontend/src/style/closet-studio.css .cs-stage, closet-background-studio.

2026-10-07: 직접 입혀보기/캐릭터 변경 닫기 버튼을 공통 IconBtn SVG 디자인으로 통일. 독자 문자 × 및 크기 CSS 제거. 근거: closet-background-studio, frontend/src/style/closet-studio.jsx.

2026-10-07: 캐릭터 변경의 기본 유지/전환을 공통 버튼 액션·현재 사용 중 안내·토스트로 명시. 기본 모드 유지 시 기존 착장/선택 초기화 제거. 근거: closet-background-studio.

- 2026-10-07: 직접 입혀보기 PC 포인터 캡처/이미지 기본 드래그 차단/전체 선택 이미지 포털 미리보기, 만들기 재료 이미지 직접 전달·PNG 정규화로 옷장과 혼합 생성 허용. [[closet-background-studio]]

- 2026-10-07: 직접 입혀보기 기본/생성 캐릭터 이미지 전체 클릭 및 확대 아이콘을 공통 ImageViewer에 연결. [[closet-background-studio]]

- 2026-10-07: 추천 화면 직접 입혀보기 설명 카드를 공통 버튼/pill 플로팅 액션으로 변경, 하단 카드 가림 방지 여백 적용. [[closet-background-studio]]

- 2026-10-07: 발견 피드 카드 아래 리스타일/GIPHY/OpenMoji 문구를 목록 공통 하단 중앙으로 이동, 제공자 중복 제거 및 리스타일 대상 상세 연결. [[feed-desktop-gallery-2026-10]]

- 2026-10-08: 리스타일 원문/캔버스 자동 제목 제거, 만들기 다음 단계에 글 및 공개 범위 작성/게시 추가, 아이템 1개 이상 목록/상세 같은80dvh 높이 적용. JSX lint/프로덕션 빌드 성공. [[feed-desktop-gallery-2026-10]]

- 2026-10-08: GIF 제외 안내/omitEmbeds 제거, 공유·PNG 내보내기에 GIPHY 프레임 및 제공자 표기 합성. [[feed-desktop-gallery-2026-10]]

- 2026-10-08: 만들기/리스타일 기존 텍스트 탭 재편집 및 같은 편집 키 유지, 이동/회전 제스처와 편집 클릭 분리. [[feed-desktop-gallery-2026-10]]

- 2026-10-08: 모바일 만들기 옵션150~220px 통일/내부 스크롤, 헤더·툴바·옵션 실제 공간을 제외한4:5 전체 캔버스 표시. [[feed-desktop-gallery-2026-10]]

- 2026-10-08: 게시 화면 밝은 공통 팔레트, 다음과 같은 주황색 게시 버튼을 우상단에 배치. [[feed-desktop-gallery-2026-10]]

- 2026-10-08: 모바일 옵션 기본40dvh 복원, 공통 드래그 손잡이/56dvh·이미지 최소 공간 제한, 캔버스 전체 표시 연동. [[feed-desktop-gallery-2026-10]]

- 2026-10-08: 개인화 착장은 수치를 기본 전신보다 우선하고 얼굴/구도 참조의 체형 복사를 막는 머리 참조를 사용; personal-body2 캐시·수치 변경/복원 일치 처리. 직접 입혀보기 플로팅 바 PC224×60/모바일200×54로 확대 및 실제 반응형 확인. 생성/파이프라인/작업/보호 바로 보기 테스트57개와 프런트 빌드 통과. [[personal-model-look]], [[closet-background-studio]], [[profile-height-weight]] 업데이트.

- 2026-10-08: 설정 변경 후 개인화 재생성이 하루 착장 테스트 제한으로 막히는 경로를 explicit 요청으로 복구; 생성 카드 수는 기존 첫 한 장 유지. 실제 비교 생성 한 요청 시간 초과 후 재확인 중.

- 2026-10-08: 최종 머리 참조 경로로174cm·60kg/86kg 실제 Flare high 생성 완료, 몸통/팔/허벅지 볼륨 차이 확인. 실제 사용자 사진은 미사용. PC·모바일 진입 크기 확인 및 테스트57개/빌드 성공. [[personal-model-look]].

- 2026-10-08: 로컬 PC 직접 입혀보기 버튼 폭 280px 통일. 추천 AI/보충/최종 조합 공통 스타일 충돌 검사, 니트·운동용 하의/격식 충돌 제외, 보충 품질 하한과 신발·소품 적합성 강화. [[coord-clash]], [[closet-background-studio]].

- 2026-10-08: 모바일 직접 입혀보기 버튼도 추천받기와 동일한 최대 폭 280px·좌우 40px 여백으로 통일.

- 2026-10-08: 직접 입혀보기 모바일 선택 카드/칩 터치 드래그 즉시 시작·포인터 캡처, 드래그 중 스크롤 차단과 종료 복구, 합성 클릭/다중 포인터/취소 처리 수정. [[closet-background-studio]].

- 2026-10-08: 직접 입혀보기 모바일 콘텐츠 flex 축소 방지와 하단 24px+safe-area 여백으로 마지막 버튼/GNB 붙음 수정. [[closet-background-studio]].

- 2026-10-08: 설정 문구를 “고른 옷으로 AI 착장 자동 생성”으로 변경, 한 줄 표시 유지.

- 2026-10-08: 개별 아이템 요청에도 적용한다는 의미로 설정명을 “아이템 코디도 AI 착장 자동 생성”으로 보정, 한 줄 유지.

- 2026-10-08: 아이템 직접 코디 요청의 AI 자동 생성 토글명을 “아이템 코디 요청도 AI 착장 생성”으로 축약, 한 줄 유지.

- 2026-10-08: 사용자 요청으로 설정명 앞에 “개별” 추가: “개별 아이템 코디 요청도 AI 착장 생성”. singleLine 유지.

- 2026-10-08: 개별 아이템 AI 착장 설정 설명을 “고른 옷의 코디도 AI 착장으로 보여줘요”로 변경, 한 줄 유지.

- 2026-10-08: 개별 코디 설정 설명을 “옷장에서 직접 고른 옷도 AI 착장으로 보여줘요”로 수정, 한 줄 표시 유지.

- 2026-10-08: 로컬 피드 해시태그 입력/자동완성·계정/태그 검색·태그별 최신 피드·기기 최근 검색 구현. SQLite 태그/프로필/공개 검색 인덱스·키셋 24개 조회·중복 이미지 파일 분리/기존 데이터 이관. 실제 UI 게시 및 태그 검색 반영 확인, 프런트 빌드 성공. [[feed-search-hashtags]].

- 2026-10-08: 공개 프로필 소개 하단 팔로우·팔로잉 버튼 추가, 기존 follows 저장 및 피드/마이 상태 동기화, 자기 팔로우 차단. [feed v3](realcloset-feed-v3-2026-10.md).

- 2026-10-08: 피드 검색 최근 검색/둘러볼 해시태그 사이 32px 영역 여백 적용, 제목 간격 통일. [검색](feed-search-hashtags.md).

- 2026-10-08: 만들기 PNG 내보내기 제거, PC 캔버스 간격 확대, 게시 이미지 경계/입력 포커스 테두리 잘림 수정. [피드 갤러리](feed-desktop-gallery-2026-10.md).

- 2026-10-08: 검색 상세 프로필·팔로우/이미지/액션/본문/태그 공통 피드 구성, 기존 상세 정보 아래 배치, 피드 구경하기로 변경. [갤러리](feed-desktop-gallery-2026-10.md).

- 2026-10-08: 최근 피드 화면 반응형 간격 점검, 검색 모바일 여백/제목 충돌 수정, 시트 닫기 바깥 마진 제거/44px 통일, 공개 프로필/상세 본문 정렬. [검색](feed-search-hashtags.md).

- 2026-10-08: 탐색→아이템 확인→리스타일 순서로 상세 큰 버튼을 맨 아래 배치, 이 피드의 아이템으로 명칭 변경. [갤러리](feed-desktop-gallery-2026-10.md).

- 2026-10-11: 여러 URL 등록에서 같은 호스트의 누락 브랜드 미리 채움, 다음 상품으로 넘어갈 때 구매처 최근 태그 즉시 갱신, 상세 수정과 owned 상태의 서버 확인 후에만 완료 처리. [[add-item-bulk]].

- 2026-10-11: URL 입력 최대 20개 안내 추가, 주소 행 추가 후 목록 자동 스크롤/포커스, 붙여넣기 초과 경고. 라이브 추출 안내에 소품 포함. [[add-item-bulk]].

- 2026-10-11: 마이 활동·프로필 통계를 게시글·팔로워·팔로잉 순서로 정렬하고 공개 프로필 수정 아이콘을 카드 안에 배치. [[realcloset-feed-v3-2026-10]].

- 2026-10-11: 옷 공개 옵션을 등록·기존 상세 입력 맨 아래에 추가하고 안내를 ‘프로필에 표시’로 축약. 계정 설정 성별 선택을 필수화하고 남성 계정의 원피스·스커트 카테고리를 숨김. [[item-optional-fields]] · [[profile-height-weight]].

- 2026-10-11: 구매처 태그 입력이 기존 값과 일치해도 열린 채 유지하고 최종 옷장 저장 중 스피너/안내를 표시. PC 고른 코디 모달·확대 뷰어를 키우고 확대 배경을 플랫 코디 배경과 맞춤, 모자와 상의의 간격을 조정. [[add-item-bulk]] · [[closet-background-studio]].

- 2026-10-11: 고른 코디 AI 배지를 우측 아이콘과 같은 크기·기준선으로 정렬, AI 착장에 옷 정보와 짧은 아이콘 설명 추가. 생성 확인창을 카드 밖 최상위 레이어로 이동해 겹침 수정. PC 브라우저에서 크기·정보·레이어 검증 및 빌드 통과. [[mobile-ai-mark]] · [[model-look-confirm-modal]].

- 2026-10-11: 상품 상세 이미지의 앞·뒤 가로 배열을 컷별로 분리해 단일 대표 상품컷 추출. 첨부 긴 상세 이미지에서 정면 컷 선택·투명 누끼 확인, 앞뒤 배열 및 신발 한 쌍 보존 확인. [[stacked-product-hero]].

- 2026-10-11: 로컬 피드 끝 샘플 리스타일 출처 링크 제거, 구분선 가까이에 제공자 표시·하단 완료 안내 배치, 만들기 태그 RESTYLE로 변경. 모바일 공개 옷 저장·프로필 카드 버튼/보조 행동 크기 통일. [[feed-desktop-gallery-2026-10]] · [[realcloset-feed-v3-2026-10]].

- 2026-10-11: 로컬 게시 모달 배경 이음새·공통 시트 하단 여백 수정, 글/명시 태그가 모두 비면 게시 차단, 본문 #태그는 텍스트로 처리. 피드 확대를 이미지 전용으로 교체하고 모바일 확대 아이콘 제공. [[feed-desktop-gallery-2026-10]] · [[feed-search-hashtags]].

- 2026-10-11: 라이브 스튜디오 의류 추출을 확대 전후 알파 보정으로 연결, 저해상도 상세 이미지의 목·어깨 톱니 완화. 첨부 이미지 비교에서 실루엣 bbox 동일·면적 변화 0.04% 미만. [[studio-cutout-fringe]].

- 2026-10-11: 라이브 구매처 직접 입력 유지 비교를 trim 값에서 원문으로 변경. 기존 무신사 태그가 있어도 `무신사 온라인/오프라인`을 공백 포함 연속 입력 가능, 중복 태그 강조·포커스 유지 PC/모바일 확인. [[recent-tag-field-scroll]].

- 2026-10-11: 라이브 가격 입력에 천 단위 쉼표 자동 표시 및 커서 유지, 기존 저장 가격·구매내역·일괄 등록 목록 표시 적용. 프런트 빌드 통과. [[item-optional-fields]].

- 2026-10-11: 라이브 구매처 직접 입력 중 중복 태그 강조·현재 값 앞자리 이동 제거. 최근 구매처 저장/다음 아이템 반영 로직 유지. 프런트 빌드 통과. [[recent-tag-field-scroll]].

- 2026-10-11: 라이브 담고 완료의 상세/owned 상태를 단일 PATCH·DB update로 합쳐 두 번째 인증·프로필 저장·상태 update/조회 제거. 기존 서버 전환 호환 경로 및 서버 저장 확인 유지. 프런트 빌드·백엔드 문법 확인. [[add-item-bulk]].

- 2026-10-11: 피드 끝 안내/맨 위로를 한 줄 텍스트 버튼, 제공자 표시 아래 행, 모바일 하단 여백 절반. 본인 표시와 팔로우/팔로잉 색상·관계 목록 버튼 통일. 로컬 변경 메인 반영 및 라이브 활성화 승인에 따라 프로덕션 로드·Supabase 인증·PostgreSQL 전용 스키마/영구 저장·Storage 이미지 연결 구현. 실제 라이브 DB 설정/확인 대기. [[feed-desktop-gallery-2026-10]] · [[feed-live-activation]].

- 2026-10-11: 등록·상세 가격 입력을 숫자 전용으로 제한, 붙여넣기 문자 제거·천 단위 쉼표·커서 유지·모바일 숫자 키패드 적용. 프런트 빌드 통과. [[item-optional-fields]].

2026-10-11: 모바일 문구/옷 공개 순서·태그/날짜 위치/AI 카드 배지/상세 CTA/피드 오류/편집기 연속 펜·패널 축소·텍스트·GIF 수정. 로그인 토큰 refresh 재시도와 개별 AI 생성 설정 라이브 조건 준비. 직접 입혀보기 로컬 서버 의존 확인; 미활성화·미푸시. [[mobile-editing-audit-2026-10]].

2026-10-11: 사용자의 「다 푸시해」 승인으로 모바일 수정·피드 세션 갱신·개별 AI 설정 복구를 main에 커밋/푸시. 직접 입혀보기 서버 작업 저장소 연결은 미구현 상태로 유지. [[mobile-editing-audit-2026-10]].

2026-10-11: 사용자 요청으로 옷장/직접 코디/마이/피드의 유사 보조문구 종결 형태 비교. 설명은 해요체 중심, 제목·버튼과 명사 종결 예외 구분. UI 변경 없이 [[helper-copy-endings]]에 기록.

2026-10-11: 사용자 승인으로 옷장 선택/피드 탐색 안내를 짧은 문장형으로 통일하고 main 푸시. [[helper-copy-endings]].

2026-10-14: 사용자 요청으로 옷 등록·수정 모달의 옷 공개 설정을 계절 다음에서 메모 바로 아래로 이동. [[item-optional-fields]].

2026-10-14: 이미지 저장 구조와 Supabase/S3 서울 공식 요금 비교를 storage-cost-comparison.md에 기록. 실제 사용량은 미확인.

2026-10-14: AI 유료 호출 경로·사용 로그 417건·공식 요금 대조. 비용 기록 210건/미기록 207건 확인. 청구 API 403 및 대시보드 로그인으로 총청구액 미확정. [[ai-usage-cost]].

2026-10-14: 사용자의 누락 로깅 수정/푸시 요청 반영. 공통 호출 감사·사용량/비용 미확정 구분·SQLite outbox·전체 페이지/KST 집계 보완. [[ai-usage-cost]].

2026-10-16 — 기존 AI 착장을 지우던 설정 저장/토글/revision 경로 제거. 추천 이력 3종 조회 병렬화, 품질 설정 유지. 실제 계정 기반 미배포 스타일 예시와 메타데이터 한계 기록: [outfit-settings-preservation](outfit-settings-preservation.md).

2026-10-24: 사용자 요청으로 Supabase realcloset paused 상태 확인 후 Resume. 랜딩 레이어 크로스페이드·로그인 룩북 문구 제거·비밀번호 복구 화면/인증 브리지·실제 DB health probe와 6시간 GitHub keepalive 추가. 근거: [[auth-recovery-keepalive]].

2026-10-24: Supabase 복구 완료 Healthy·인증 HTTP200, Vercel/Render 자동 배포와 DB probe 성공 확인. GitHub keepalive 수동 실행 40068627271 성공. 기존 Redirect URL 허용 범위 확인. Brevo 로그인/Custom SMTP 연결과 실제 재설정 메일 수신은 미완료. 근거: [[auth-recovery-keepalive]].

2026-10-24: 사용자 직접 SMTP 키 저장 후 라이브 비밀번호 재설정 메일 1회 검증. Brevo에서 15:19 KST Sent·Delivered·First opening 확인. 실제 비밀번호 변경은 하지 않음. Render Ungrouped Services 내 lookbox 위치 확인. 근거: [[auth-recovery-keepalive]].

2026-10-24: 인증 화면 공통 AuthPage/LabeledField/Btn 적용, RangeField와 DS 문서·필수 규칙 추가. 편집기 새 옷 맨 위 삽입, 옷·장식 통합 순서/앞뒤 이동과 PNG 순서 통일, 속성 패널·슬라이더 외곽선 제거. 근거: [[design-system]].

- 2026-10-24: 텍스트 선택/빈 텍스트 드래그, 재료 패널 단일 스크롤, 브랜드 표시 상태/위치, 팔로잉 빈 피드 분기, AI 버튼 75% 크기 반영. DS 규칙과 한국어 메일 원본 추가. 빌드·관련 테스트14개·모바일/데스크톱 UI 검증. [디자인 시스템](design-system.md), [인증 복구](auth-recovery-keepalive.md).

- 2026-10-25: 코디 선택/확인 모달, 외부 제안 아이템 혼합, 꾸미기 직접 드래그·변형 아이콘·공통 슬라이더, 모바일 구매내역 안내를 개선하고 UX writing 최종 검토 스킬을 추가했다. 검증/제한은 [concise-outfit-ux](concise-outfit-ux.md).

2026-10-25: 제품 표시명을 REALCLOSET으로 통일(웹/PWA/앱/확장/공유 이미지·파일/메일 템플릿/문서). 조치 안내 모달 제목과 목록 간격을 14→21px로 조정했다. 도메인과 내부 식별자는 변경하지 않았다. GitHub 저장소명은 lookbox이며 설명은 비어 있어 해당 표시명 변경 대상이 없었다.

2026-10-25: 확인 모달 체크박스 두 행을 44→28px로 줄이고 별도 행 간격 없이 배치. 다시 보지 않기는 만들기에서 yes/no를 모두 저장하고 체크 시 모달을 닫지 않는다.

2026-10-25: Supabase 계정 전환 후 운영 SMTP 발신자명과 재설정 메일 제목·본문을 REALCLOSET으로 저장·재조회했다. 다른 인증 템플릿 혼용 검사 완료, 실제 발송/비밀번호 변경 없음. 제목 원본 추가. [auth-recovery-keepalive](auth-recovery-keepalive.md).

2026-10-25: 사용자 요청으로 프로필 얼굴 정체성과 촬영 각도를 분리. 개인화 착장의 전신 포즈 참조 복원, 바로보기 얼굴 재구성 지침만 조정. 마스크/투명화/핏/일반 착장 보존 확인 및 관련 테스트 68개 통과. 수정 전 8aaabfe를 checkpoint/profile-pose-before-2026-10-25 태그로 보존. [profile-face-pose-2026-10](profile-face-pose-2026-10.md).

2026-10-26: 발견/저장한 피드 이미지 바로 아래 가로 아이템 줄 추가. 상품컷·등록 브랜드/이름/가격, 빈 목록 숨김, 기존 ProductSheet 전체 목록 연결 및 목록 버튼 유지. 빌드/컴포넌트 검사 통과. 브라우저 타임아웃으로 실제 스와이프·시각 검증 미완료. [realcloset-feed-v3-2026-10](realcloset-feed-v3-2026-10.md).

2026-11-01: 사용자 요청으로 아이템 자유 스크롤·내용 기준 카드 폭/8px 간격, 꾸미기 제목 왼쪽/텍스트 제목, 레이어 버튼 36px 텍스트 통일, 내 피드 좌우16px 정렬. 코디 CTA와 피드 작성·공유·알림·오류 문구를 피드 용어로 정리. 모바일/PC 격리 UI 확인·관련 테스트6개 통과, 백엔드 로직 동일 AST 검증. [feed-ux-2026-11](feed-ux-2026-11.md).

2026-11-01: c565941 라이브 프런트 새 CTA/문구 및 모바일 자유 스크롤 확인. Render 마지막 성공 배포 c565941/Live 확인. 문구36개 전체 비교 목록은 [feed-ux-2026-11](feed-ux-2026-11.md).

2026-11-01: 후속 요청의 ‘저장하고 내 옷으로 리스타일해 보세요.’ 원문 복원 준비·빌드 통과. allowRemix는 내부 필드/기본 허용만 있고 현재 사용자 토글 없음 확인. 3/4번 동일 기존 문구의 서로 다른 변경값 적용 위치를 질문했으며 답변 전 추가 문구 변경/배포는 보류. [feed-ux-2026-11](feed-ux-2026-11.md).

2026-11-01: 사용자 답변에 따라 재구성 액션의 아이콘 이름/툴팁·공유 상세 버튼을 모두 ‘내 스타일로 재구성하기’로 통일. 공유 소개도 같은 맥락으로 정리하고 탐색 안내 원문 복원·코디 CTA 유지. 재구성 불가 안내는 ‘이 피드는 재구성할 수 없어요.’로 정리, 실제 권한 로직 변경 없음. [feed-ux-2026-11](feed-ux-2026-11.md).

2026-11-01: 후속 UI7개 반영. 아이템212px 고정 폭·공통 텍스트 시트/16색/중복 수정 제거/한 줄 도구·공개 옷 두 줄 제목 정렬·공개 상태 즉시 반영 및 쓰기4→2/실패 복구·날짜 날씨 전체 스크롤·피드 공통 배경/제목. 모의 지연/실패 UI와 모바일/PC·관련 테스트13개 통과. [feed-ux-2026-11](feed-ux-2026-11.md).

2026-11-01: 페이지 진입/메모리·캐시 복원의 자동 AI 이미지 호출을 제거해 API 해제 후 기본 실패 토스트 원인 수정. 피드 관련 로딩 스켈레톤 및 공개 옷 ProductSheet 직접 상세·본인 담기 숨김 추가. 관련16개 테스트·빌드 통과, Work의 로컬 브라우저 사용 비활성으로 화면 조작 검증 미완료. [feed-ux-2026-11](feed-ux-2026-11.md).

2026-11-01: 피드 아이템 텍스트를 브랜드/상품명/가격 고정3행으로 정렬. 없는 정보는 빈 행, 이름 없으면 같은 행에 카테고리만 표시. 세 입력 조합 컴포넌트 검사·lint·빌드 통과, 시각 검증은 브라우저 비활성으로 미완료. [feed-ux-2026-11](feed-ux-2026-11.md).

- 2026-11-01: 피드 아이템192px/PC 빈 영역88px 및 본문 최소 높이 정렬. 구매내역 확장0.3.46 설치 재감지·도구 모음 진입/bridge 중복 방지·ZIP 생성·관련19개 테스트/빌드 통과. 웹스토어 등록은 Chrome Work 연결 차단으로 미완료. [[feed-ux-2026-11]], [[chrome-extension-publish]].

- 2026-11-01: 브라우저 연결 복구. 라이브 PC 피드3개 카드의 아이템88px/반응 버튼 동일 top625px 검증, 모바일390px 가로 넘침 없음 확인. CWS 개발자 등록 계정/항목0개 확인. 스토어는 Chrome 스크립팅 차단·native 작업 충돌로 업로드 대기. 구매내역 예시6개 선택 단계 검증/사진 전용 부제·하단 중복 문구 보정.

- 2026-11-01: 무신사 스냅 상세 확인 후 FeedItems 빈 브랜드·가격 행을 짧은 미등록 문구로 대체. `frontend/src/style/feed-items.jsx:16`, `feed-items.css` 참조.

- 2026-11-01: CWS0.3.46 신규 항목 lkajnibihdnoiogalhngecodcpkjlobc 업로드/메타데이터·이미지·개인정보·심사 안내 제출, 검토 대기 중 확인. 승인 후 자동 게시 설정. 설치 링크는 승인 후 환경 변수 활성화하도록 보류하고 앱에 심사 중 상태 표시. [[chrome-extension-publish]].

- 2026-11-01: live/studio 인증 통신 장애를 만료(401)와 구분(503). 인증 오류 분류 테스트 통과. 운영 세션 설정 확인은 로그인 접근 차단으로 미완료.

- 2026-11-01: 내 피드 공개 옷 상세 하단 공개하기/공개 중 CTA 추가. 기존 공개 전환 함수 재사용. 관련 테스트 7개 및 빌드 통과, 실기기 화면 미확인.

- 2026-11-01: 사용자 요청으로 랜딩 제목을 `실제 내 옷으로 코디하기`로 통일하고 CTA를 아이콘 없는 `시작하기`로 변경·`옷장부터 시작하기` 제거. 로그인 연동 변경과 분리해 배포. [[landing-copy]]

- 2026-11-01: Google/Kakao 활성화 확인 후 로그인 코드 배포 준비. 기존 UUID 유지/신규 소셜 온보딩/이메일 로그인·복구 유지/가입 API 종료. HSB 앱 재사용, 향후 Kakao 앱 분리 시 재연결 필요. [[social-login]]

- 2026-11-01: Social login 9295de2 deployed; live UI/provider settings and backend signup 403 verified. User confirmed Auth hook saved. Final owner login and linked-account data verification remain. [[social-login]]


2026-11-01: After owner-confirmed Google linking, removed email/password UI/APIs and placed provider-logo OAuth actions directly on landing. Preserved account data. [[social-login]], [[landing-copy]], [[design-system]].

- 2026-11-02: 공식 표기를 RealCloset으로 통일. 단일 워드마크·웹/PWA/공유/데스크톱/확장/API 이름·패키지명 갱신, RC 아이콘 유지. GitHub/Supabase 이름 저장 확인, Render 관리 로그인은 승인 검토 차단. [[brand-name]]. 빌드/관련 테스트 4개 통과.

- 2026-11-02: Vercel 프로젝트 `realcloset`(소문자 제약), GitHub 웹사이트, Supabase 복구 메일 제목/본문 저장 완료. PC/390×844 로고 확인. 운영 main push는 자동 승인 검토가 차단해 사용자 승인 대기.

- 2026-11-02: 사용자 운영 배포 승인 후 30d1337 main push 및 Vercel Ready 확인. 최종 점검에서 조사와 붙어 있는 확장 안내/개인정보처리방침/수집기/API 오류 문구 표기와 Analytics 인증창 이름도 보정. Render GitHub 로그인은 배포용 계정이라는 오류로 실패, Google 로그인 전환은 자동 승인 검토에서 별도 승인 요구. Supabase 브라우저가 다른 계정으로 전환돼 SMTP 발신자명은 재확인 불가.

- 2026-11-07: 공통 Wordmark에 Outfit 600과 RealCloset 표기를 적용했다. 근거: `frontend/src/proto/04-screens-ab.jsx:17`.

- 2026-11-07: 피드 중복 조회를 제거하고 503 읽기 요청에 한정해 같은 세션으로 재시도한다. [인증 복구](auth-recovery-keepalive.md)

- 2026-11-07: 코디 확대 화면은 4:5 전체를 중앙에 맞추고 원본 상품 이미지로 1440px 합성하며, 100%에서도 드래그를 허용한다. 근거: `frontend/src/proto/02-shared.jsx` ImageViewer, `frontend/src/proto/05-screens-cde.jsx` LookComposite.

- 2026-11-07: 첫 HTML에 스켈레톤을 표시하고 화면 모듈을 함께 불러온다. 피드는 목록·계정 상태가 오면 표시하고 편집기는 열 때만 로드한다. 근거: `frontend/index.html`, `frontend/src/main.jsx`, `frontend/src/style/experience.jsx`.

- 2026-11-07: 구매내역 확장 0.3.47의 공개 게시 상태를 확인하고 앱 설치 링크를 연결했다. [Chrome 웹스토어](chrome-extension-publish.md)

- 2026-11-07: 로그인 후 새로고침 시 현재 탭 스켈레톤을 표시하고 성공한 소셜 콜백 표식을 지운다. 콜라주 위치 스타일은 편집기와 분리해 피드에서도 즉시 로드한다. 근거: `frontend/index.html`, `frontend/src/proto/09-app.jsx`, `frontend/src/style/collage-canvas.css`.

## [2026-11-15] ingest | 상품 이미지 추출 실패 진단
키 미설정부터 결과 정규화 오류까지 실패 시각, 소요 시간, 원인과 처리 단계를
서버 로그와 기존 진단 원장에 기록한다. [ai-usage-cost](ai-usage-cost.md).

## [2026-11-20] ingest | 데스크톱 전체 폭·타이틀·스켈레톤
피드 최대 1600px, 사람 목록 760px, 검색/알림 720px 제한을 제거하고
공통 페이지 여백을 공유한다. 사람 목록의 이미지형 로딩을 행형으로 바꾸고
피드와 초기 부팅 스켈레톤의 열 수/여백을 화면과 맞췄다.
근거: frontend/src/style/social.css, feed-skeleton.jsx/css, frontend/index.html.

## [2026-12-16] update | 대표 모델 네 장 확정

[기본 착장](model-look-realism-2026-10.md)에 회색 배경 네 장, 흑발 m2와 이미지 해시 검사를 기록했다.

## [2026-12-17] query | FLUX 개인화 착장

[개인화 착장](personal-model-look.md)에 8장의 수치 반영과 원본 구도 한계를 기록했다.

## [2026-12-17] update | 남성 02 기준과 착장 품질

[기본 착장](model-look-realism-2026-10.md)에 Lite 기준 컷, FLUX 상품 재현 한계와 자동 포즈 분포를 기록했다. [개인화 착장](personal-model-look.md)에 8장의 배경과 상하 여백 실측을 추가했다.

## [2026-12-17] query | 남성 02 상품 교체 검증

[기본 착장](model-look-realism-2026-10.md)에 BFL 차단 응답과 의상 교체 3건의 원본 대조 결과를 기록했다.

## [2026-12-17] update | 남성 02 기준 확정과 포즈 다양화

[기본 착장](model-look-realism-2026-10.md)에 동작별 포즈 지시, 워싱과 신발 보완 전후 및 손 위치 재현 한계를 기록했다.

## [2026-12-17] update | 남성 02 원단 지시 복원

[기본 착장](model-look-realism-2026-10.md)에 워싱 제한을 제거한 두 코디의 원단과 신발 비교를 기록했다.

## [2026-12-17] update | 4인 FLUX 설정과 로고 비교

[기본 착장](model-look-realism-2026-10.md)에 확정 설정과 4인 상품 비교, 우측 하단 워드마크 시안의 크기와 위치를 기록했다.

## [2026-12-17] update | 기본·개인화 AI 착장 로고 확정

[기본 착장](model-look-realism-2026-10.md)과 [개인화 착장](personal-model-look.md)에 최종 파일의 로고 규격과 적용 범위를 기록했다.

## [2026-12-17] ingest | FLUX 상품 추출과 추천 의류 비교
[studio-cutout-fringe](studio-cutout-fringe.md)에 착장 재추출 7장, 단독 상품 1장, 추천 의류 2장과 배경색 비교 결과를 기록했다. 기존 추출 방식과 카드 배경을 유지하고 추천 상의·아우터에 FLUX를 적용했다. 근거는 `backend/app/main.py:9360`, `backend/app/flux_looks.py:79`다.

## [2026-12-17] ingest | 상품 추출 v15 원본 보존
[studio-cutout-fringe](studio-cutout-fringe.md)에 투명 원본 재사용, 배경 분리와 착장 영역 표시 검증을 기록했다. 재추출 시 썸네일도 갱신한다. 근거는 `backend/app/product_mask.py:95`와 `backend/app/main.py:7688`이다.

## [2026-12-17] ingest | 착장 사진만 정면 상품컷 복원
[studio-cutout-fringe](studio-cutout-fringe.md)에 v16 분기와 검수 결과를 기록했다. 단독 상품 10장 일치와 착장 4장 재생성을 확인했다. 근거는 `7dd528c`, `backend/app/worn_product.py:11`이다.

## [2026-12-17] ingest | 착장 속 신발은 원본에서만 추출
[studio-cutout-fringe](studio-cutout-fringe.md)에 v17 신발 분기, 원본 RGB와 밑창 경계 검수 결과를 기록했다. 근거는 `backend/app/worn_product.py:8`과 `backend/app/product_mask.py:105`다.

## [2026-12-17] ingest | 착장 신발의 원본 보존과 가림 보완
[studio-cutout-fringe](studio-cutout-fringe.md)에 v18 신발 가림 분기와 로퍼·앵클부츠 비교 결과를 기록했다. 근거는 `backend/app/shoe_completion.py:27`과 `backend/app/main.py:2632`다.

## [2026-12-17] ingest | 착장 신발을 한 켤레의 상품컷으로 재구성
[studio-cutout-fringe](studio-cutout-fringe.md)에 v19 추출 방식과 로퍼·부츠 대조 결과를 기록했다. 근거는 `backend/app/shoe_completion.py:4`와 `backend/app/main.py:2615`다.

## [2026-12-17] ingest | 착장 신발 자동 분류 비교
[studio-cutout-fringe](studio-cutout-fringe.md)에 Gemini 대체 분류와 FLUX 결과 7장, 하단 확대의 한계를 기록했다. 분류와 추출은 `backend/app/main.py:1332`, `backend/app/main.py:6520` 참조.

## [2026-12-17] ingest | 착장 전신과 신발 확대 동시 분석
[studio-cutout-fringe](studio-cutout-fringe.md)에 두 이미지를 한 요청으로 분류한 결과와 문제 사례 2건의 FLUX 비교를 기록했다. 근거는 `backend/app/main.py:683`과 `backend/app/shoe_completion.py:30`이다.

## [2026-12-17] ingest | FLUX 상품 13건 신규 검수
[studio-cutout-fringe](studio-cutout-fringe.md)에 8bda9f1 이후 추출 결과와 추천 상품 적용 범위를 기록했다. 근거는 `backend/app/product_mask.py:131`, `backend/app/main.py:9339`다.

## [2026-12-17] ingest | 착장·추출·바로 보기 모델 비교
[tryon-mask-boundaries](tryon-mask-boundaries.md) · [studio-cutout-fringe](studio-cutout-fringe.md) · [personal-model-look](personal-model-look.md) · [model-look-realism-2026-10](model-look-realism-2026-10.md)에 합성 프로필 검수와 기능별 공급자 선택을 기록했다. 근거는 `backend/app/main.py:2560`, `backend/app/main.py:5552`, `backend/app/main.py:8791`이다.

## [2026-12-17] ingest | 흰색 합성, 무지 셔츠, 체형과 Gemini 실호출
[tryon-mask-boundaries](tryon-mask-boundaries.md) · [studio-cutout-fringe](studio-cutout-fringe.md) · [personal-model-look](personal-model-look.md) · [model-look-realism-2026-10](model-look-realism-2026-10.md)에 후속 결과를 기록했다. 근거는 `backend/app/main.py:143`, `backend/app/product_mask.py:8`, `backend/app/main.py:8452`이다.

## [2026-12-17] ingest | 슬릿 원피스 FLUX 확정과 모자 대조
[studio-cutout-fringe](studio-cutout-fringe.md)와 [model-look-realism-2026-10](model-look-realism-2026-10.md)에 선택 결과와 코디 조합의 범위를 기록했다. 근거는 `backend/app/main.py:2571`, `backend/app/main.py:5565`, `backend/app/main.py:9806`이다.

## [2026-12-17] query | 남성 02 데님 네 색상과 워싱 비교
[[model-look-realism-2026-10]]에 FLUX 신규 5장과 원본의 색 차이를 기록했다. 다섯 품목의 모델 선택은 유지했다. 근거는 `backend/app/main.py:5565`다.

## [2026-12-17] query | 데님 세 코디 Lite 대조와 남성 02 핏
[[model-look-realism-2026-10]]에 동일 입력 Lite 세 장과 중청 포즈·핏 조정 두 장을 기록했다. 근거는 `backend/app/flux_looks.py:31`, `backend/app/main.py:5632`다.

## [2026-12-17] ingest | 데님 착장 Lite 고정과 기본 모델 긴바지 핏 적용
[[model-look-realism-2026-10]]에 데님 분기, 긴바지 핏, 남성 02 두 코디 실호출 결과를 기록했다. 근거는 `backend/app/main.py:5558`, `backend/app/flux_looks.py:31`이다.

## [2026-12-17] query | 무지 셔츠 가로선과 포즈 순환
[[model-look-realism-2026-10]]에 01·04의 고정 포즈, 자동 포즈 모의 검증과 무지 셔츠 자동 분석 문구 보완을 기록했다. 근거는 `backend/app/main.py:4699`다.

## [2026-12-17] ingest | 정면 포즈 다양화와 04 셔츠 대조
[[model-look-realism-2026-10]]에 정면 포즈 순환과 04 실호출 결과를 기록했다. 근거는 `backend/app/look_references.py:68`이다.

## [2026-12-17] ingest | 0732725 이후 스냅 구도 비교
[[model-look-realism-2026-10]]에 네 모델의 크기, 밝은 의류 보존, 대각선 걸음 실험을 기록했다. 근거는 `backend/app/main.py:5488`, `backend/app/flux_looks.py:60`이다.

## [2026-12-17] ingest | 전체 전신 착장 스냅 적용과 기능별 AI 모델
[[ai-model-routing]]에 서비스별 모델과 예외를 정리했다. [[model-look-realism-2026-10]]에 개인화 적용 범위와 저장 응답 재검증 결과를 기록했다. 근거는 `backend/app/main.py:5542`와 `backend/app/main.py:5742`다.

## [2026-12-17] ingest | 개인화 실생성 및 기능별 추정 원가
66af589의 개인화 남녀 결과를 [[model-look-realism-2026-10]]에 추가했다. [[ai-model-routing]]에 표준 요금과 저장된 호출 사용량을 대조해 원화 예시를 기록했다.

## [2026-12-17] ingest | 개인화 체형과 여백 보완
[[model-look-realism-2026-10]]에 FLUX 개인화 남녀 각 한 장과 기본 모델 저장 원본의 배경 검증을 기록했다. 근거는 `backend/app/look_fit.py:10`, `backend/app/main.py:5404`다.

## [2026-12-17] ingest | 개인화 잔머리 회색 번짐 보완
[[model-look-realism-2026-10]]에 개인화 잔머리와 기본 모델 보존 검증을 기록했다. 근거는 `backend/app/look_hair.py:5`다.

## [2026-12-17] fix | 수동 착장 생성 실패와 추천 카드 신발 가림
[[ai-model-routing]]에 운영 `404c31f`의 FLUX 설정 누락과 오류 구분, 추천 카드 전용 상품 배치 검증을 기록했다. 근거는 `backend/app/main.py:5661`과 `frontend/src/look-layout.js:18`이다.

## [2026-12-17] fix | 모자와 상의 정렬 및 아우터 겹침 해소
[[ai-model-routing]]에 조합별 배치와 실제 크기 비교를 기록했다. `frontend/src/look-layout.js:49`와 `frontend/tests/look-flatlay.test.mjs:62` 참조.

## [2026-12-17] fix | 개인화 얼굴 단독 참고와 기본 모델 공통 접지 그림자
[[model-look-realism-2026-10]]에 전신 89% 유지와 포즈 전달 방식을 기록했다. 근거는 `backend/app/look_floor.py:5`와 `frontend/src/look-portrait.js:2`다.

## [2026-12-17] fix | 어두운 신발 단독 상품컷의 가장자리 검수
[[studio-cutout-fringe]]에 원본 혼합 픽셀 복원과 확대 후 미세한 점 제거를 기록했다. `backend/app/product_mask.py:280` 참조.

## [2026-12-17] fix | 단독 상품컷의 경계 복원과 재등록 처리
[[studio-cutout-fringe]]에 신발 승인본 대조와 의류·가방·모자의 적용 범위를 기록했다. 근거는 `backend/app/main.py:6642`와 `backend/tests/test_product_mask.py:424`다.

## [2026-12-20] fix | 코디 결과 보존과 착장 실패 분리, 공유 상품 정보 제한
[[ai-model-routing]]에 운영 로그, 프로필 이미지 형식, 자동 재호출 방지와 상품 공개 필드를 기록했다. 근거는 `backend/app/main.py:9763`과 `backend/app/style_studio.py:293`이다.

## [2026-12-20] fix | 절전 후 초기 접속 복구
[[live-fetch-wake]]에 운영 기동 시간과 초기 조회의 재시도 한도, 코디 생성 중복 방지를 기록했다. 근거는 `frontend/src/live-bridge.js:215`와 `frontend/src/proto/09-app.jsx:752`이다.

## [2026-12-20] fix | 활동 중인 화면에서만 절전 방지
[[live-fetch-wake]]에 12분 간격 상한과 탭 간 중복 방지, 공유 무료 시간 제약을 기록했다. `frontend/src/live-activity.js:5`와 `backend/app/main.py:5958` 참고.

## [2026-12-20] ingest | 무료 서버 상태 확인과 착장 요청 제한 안내

- [live-fetch-wake](live-fetch-wake.md)에 전용 서버 전환 조건, 가동 확인 주기 및 이미지 생성 제한 안내를 추가했다. 근거는 `.github/workflows/service-monitor.yml:6`, `backend/app/lite_images.py:38`, `frontend/src/proto/09-app.jsx:1577`이다.
- 2026-12-21 [상태 점검](live-fetch-wake.md) — Actions 50690036499·50688838554의 502 재시도 연장과 DB 응답 검증 분리.
- 2026-12-21 [상태 점검](live-fetch-wake.md) — 새벽 종료 구간 대조 및 요청 ID 확인.
