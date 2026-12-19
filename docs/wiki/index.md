# Lookbox Wiki — Index

Entry point for every agent session. One line per page. Load only what the task needs.

Conventions: one fact per page · cite `path:line` or commit · absolute dates ·
link with `[[page-name]]` · append every operation to [log.md](log.md).

## Architecture
- [design-system](design-system.md) — 모든 UI 작업 필수: 공통 토큰·입력/버튼/인증 화면/슬라이더·편집기 통합 레이어 순서
- [large-display-layout](large-display-layout.md) — 로그인 전 화면은 flex spacer로 세로를 나눠 쓴다; 큰 화면은 `.lb-page-cap`으로 상한+가운데 정렬. 메인 앱은 760px 브레이크포인트 셸이 이미 있음
- [mobile-bottom-nav](mobile-bottom-nav.md) — 모바일 하단 메뉴에는 옷장·오늘 코디·룩북·마이만 표시하고 구매 검토는 두지 않는다
- [mobile-ai-mark](mobile-ai-mark.md) — AI 착장 좌측 하단 표시. 작은 카드의 ✦ 크기·정렬 통일, AI 착장 옷 정보·아이콘 hover 설명

## Features
- [feed-live-activation](feed-live-activation.md) — 프로덕션 피드 로드·서비스 세션 소유권·PostgreSQL 영구 저장/초기 스키마·Supabase 이미지·서버 DB 연결 설정 필요
- [feed-search-hashtags](feed-search-hashtags.md) — 별도 해시태그만 검색·본문 #태그 일반 텍스트/빈 게시 차단·계정/태그 자동완성·태그별 그리드·기기 최근 검색/해시태그 영역 간격·모바일16px 여백/제목 스타일·공개 검색 인덱스/24개 커서·이미지 파일 분리/중복 제거·무료 DB 운영 범위
- [closet-background-studio](closet-background-studio.md) — 로컬 구매내역 자동 추출·옷장 저장/앱 종료 후 지속·재시작 복귀, 오늘 코디의 캐릭터 착장 탐색·룩북 저장·피드 편집 연결·공통 앱 레이아웃/버튼·묶음 드롭 생성/남녀 기본 캐릭터·선택 개인화·4:5 단일 배경·공통 닫기 버튼·기본 캐릭터 유지 피드백·PC 묶음 이미지 끌기·모바일 선택 드래그/스크롤 분리·만들기 재료/옷장 혼합 착장·캐릭터 공통 확대 보기·추천 화면 하단 pill 플로팅 진입·고른 코디 PC 모달/확대 뷰어 크기·배경 일치·모자 포함 플랫레이 여백
- [item-outfit-menu](item-outfit-menu.md) — 아이템 메뉴 자연 높이·서버 실제 수량에 맞는 스켈레톤·착장 우선 생성·성별 고정·직접 코디 버튼·불가능한 선택 안내·결과 재개·룩북 저장·DEV 추천 개수 통일/프로필별 선택 캐시/다시 보지 않기 생성 안내
- [ai-model-routing](ai-model-routing.md) — 코디와 착장 실패 분리·중복 호출 방지·상품 공개 정보·운영 키 점검·착장 오류 안내·추천 카드 조합별 모자·상의·아우터 배치와 하단 여백, 기능별 FLUX·Google Lite·로컬 처리와 호출당 추정 원가, 데님 판별, OpenAI 예외와 별도 추천 API
- [model-look-realism-2026-10](model-look-realism-2026-10.md) — 프로필 단독 참조와 공통 바닥 그림자 보정 · 개인화 잔머리 경계 보정 · 전신 89%·개인화 체형·A라인 핏·배경 보정 검수 · 개인화 남녀 스냅 실생성 검수 · 전신 착장 공통 스냅 구도·원단 보존 · 정면 포즈 순환·04 셔츠 재검수 · 무지 셔츠 가로선·포즈 순환 검증 · 데님 착장 Lite 고정·긴바지 핏 적용 · 데님 세 코디 Lite 대조·남성 02 핏 · 남성 02 데님 네 색상 비교 · 데님과 모자 대조 검수 · 다섯 품목 FLUX 검증과 Gemini 분류·추천 · 기본 4인 설정 고정·상품 13개 비교·우하단 RealCloset 로고 확정·남성 02 Lite 기준 확정·원단 복원 전후 3회 비교·워싱과 신발 재검증·FLUX 의상 교체 3건·정면 80%와 동작별 포즈·대표 모델 4명 회색 PNG·웨이브 흑발 m2·해시 검증·FLUX 고정·4인 12상품 비교·01 회색 배경 실험·남성 02 셔츠와 목 뒤 손 포즈 실험·포즈 비교·무신사 AI 코디 35장 중 31장 순환·손 겹침 포즈 제외·남성 목록 오분류 제거, 기존 GPT 실험, 전신 80%·위아래 여백, 실제 서비스 생성 확인·승인한 웜 그레이지 A 배경·고른 확산광·직접 4:5 생성
- [tryon-mask-boundaries](tryon-mask-boundaries.md) — 흰색 합성 목선·옆구리 경계색 복원 · 승인 체크포인트 보호. 9/24 명시 요청으로 tryon22·캐시 PNG 재검증·부분 투명화 거부·정면 자세 강화; 영상 cover·PNG contain 유지
- [image-viewer-gestures](image-viewer-gestures.md) — 이미지 크게 보기는 핀치·더블탭·휠. lookImg는 4:5 스테이지에 cover
- [look-img-flex-min](look-img-flex-min.md) — 착장 img는 절대배치. 4:5 cover, 머리 쪽(center top). 좌우를 키워 자르지 않는다
- [lookbook-card](lookbook-card.md) — 룩북은 캐시 먼저. `saved=1`은 착장 URL만 있으면 옷장 join 없음. 목록은 GPT 아님
- [lookbook-model-look-switch](lookbook-model-look-switch.md) — 정사각 썸네일은 AI 원본을 배경으로 펼치고 전신 원본을 contain으로 표시. 보기 모드 기억, 이미지 카드 진입은 transform 없이 opacity만 변경
- [look-flatlay-overlap](look-flatlay-overlap.md) — 겹침 상품컷과 태그 버튼으로 등록된 브랜드·이름·가격 표시
- [plan-sheet-free-ads](plan-sheet-free-ads.md) — 요금제 시트는 무료 박스만. 항목에 광고 포함. 아래에 작업별 크레딧
- [mypage-usage-in-account](mypage-usage-in-account.md) — 사용량: PC는 계정 카드 안, 모바일은 제 카드. 무료 50크레딧. 캐시 먼저 그림. 어드민 메일만 0이면 50 재지급. 버전은 날짜만
- [account-settings-flow](account-settings-flow.md) — 개인정보와 비밀번호는 하나의 시트 안에서 화면 전환; 중첩 시트 없이 뒤로 복귀
- [outfit-feedback](outfit-feedback.md) — 코디 상세의 엄지 평가를 계정에 저장하고 다음 조합의 아이템·스타일 점수에 반영
- [model-look-toggle](model-look-toggle.md) — AI 착장은 왼쪽 첫 카드 요청부터 작업 표시. model-id33은 목록 밖 액세서리 금지·레퍼런스 대비 다리 길이 소폭 축소
- [model-look-confirm-modal](model-look-confirm-modal.md) — AI 착장 생성 확인은 카드 밖 최상위 레이어·화면 가운데 표시하고 작은 화면에서 내부 스크롤·DEV 마이 선택 코디 자동 생성 옵션/첫 활성화 비용 안내
- [look-latency](look-latency.md) — 상품컷을 먼저 보내고, 오른쪽 제안 아이템과 왼쪽 AI 착장을 병렬 생성한다
- [location-weather](location-weather.md) — 날씨 조회 3/10초 제한·병렬 복구·30분 캐시·재시도, 실패 시 임의 기온 없음
- [coord-clash](coord-clash.md) — 추천 상품컷 코어 슬롯 중복 방지·AI/보충/최종 결과 스타일 충돌 검사·니트/운동용 하의 제외·수량보다 적합성 우선
- [look-plate-shadow](look-plate-shadow.md) — 신발 옆 깨짐은 판 평탄화가 원인. 맞추기 창은 원본 4:5. 가장자리 늘림 없음
- [detail-wide-layout](detail-wide-layout.md) — PC 코디 상세는 항상 왼쪽 사진·오른쪽 레일. 룩북도 오늘과 같다
- [tryon-setup-from-mypage](tryon-setup-from-mypage.md) — PC·모바일 모두 본인·본인 외 안내를 같은 패널 구조로 표시하고 CTA만 생성 상태에 따라 바꾼다([[tryon-mask-boundaries]])
- [tryon-multiple-profiles](tryon-multiple-profiles.md) — 본인·본인 외 전환. 서버 백그라운드 생성·계정별 작업 복귀, 최대 세 번 검증 재시도, 이미지 적용 방식 유지
- [empty-state-center](empty-state-center.md) — 빈 화면 콘텐츠 세로 중앙·편집기 재료 빈 안내/검색 없음 표시 복구·옷장 4단계 미션 복원/모바일 한 줄·중복 상단 + 제외·오늘 코디 잠금 배너 여백/추가 버튼 통일
- [first-entry-flow](first-entry-flow.md) — 첫 진입 3단계 가이드를 제거하고 옷장으로 바로 연결; 회원가입 선호 설정은 유지
- [mobile-page-zoom](mobile-page-zoom.md) — iOS는 13px 검색창 포커스로 페이지를 확대하고 기억한다. 모바일 input 16px, 검색 힌트만 13.5px
- [profile-avatar](profile-avatar.md) — 프사는 스토리지 URL을 계정 prefs에 붙인다. data URL은 기기에만 남아 모바일에 안 보였다·피드 공개 사진은 별도 feedAvatar/기본 빈 이미지/공개 프로필에서 선택
- [profile-height-weight](profile-height-weight.md) — 키·몸무게는 표시/입력 행을 나눔. 성별은 가입·계정 설정 필수. 남성은 원피스·스커트 카테고리 숨김. 조합 추천은 미사용·개인화 착장은 수치 기반 체형 반영
- [personal-model-look](personal-model-look.md) — 동일 합성 인물 158cm 체형 대조 · 개인화 공통 로고·회색 배경·상하 여백 보정 결과·FLUX 개인화 로컬 비교 8장·개인화 기본 off·계정별 사진/수치 저장. 얼굴 정체성 유지·수치 기반 몸 재구성·전신 참조의 체형 복사 방지·설정별 복원·personal-body2 캐시
- [mood-groups](mood-groups.md) — 승인한 무드 18개 로컬·라이브 적용(`efd5831`)·최적화 유지, 스포티 기존 의상에 새 톤·클래식 트위드 조합. 생성 레퍼런스 별도 사용
- [order-import-webview](order-import-webview.md) — 구매내역: 실제 확장은 Chrome 팝업, 샘플은 추가 시트 2열 가상 Chrome. 썸네일 직접 등록·탭 이동 후 유지·선택 후 공용 상세입력. 모바일은 PC 안내
- [store-request-survey](store-request-survey.md) — 지원하지 않는 쇼핑몰은 추가 요청 칩 → 이름·주소 입력 → 단일 CTA로 저장하고, 사용자별 중복을 막아 관리자 API가 집계한다
- [add-item-bulk](add-item-bulk.md) — 정보·owned 상태 단일 저장 요청으로 담고 완료 지연 감소. URL은 최대 20개(추가 시 아래로 스크롤·초과 붙여넣기 안내). +로 칸을 늘림(박스 안 스크롤). 바로 보기·구매내역 박스는 힌트 칸까지(212px)라 탭 높이가 같다. 「담고 완료」는 상세 입력 아래, 정보·owned 상태 단일 저장 요청/서버 저장 중 회전 표시. 직접 입력은 기존 최근 태그와 일치해도 열린 채 유지하고 중복 추가하지 않는다. 여러 URL의 같은 호스트 브랜드 자동 채움·구매처 즉시 최근 태그·서버 저장 확인 후 완료. 구매내역은 칩 선택 후 CTA([[order-import-webview]])
- [item-optional-fields](item-optional-fields.md) — 추가·상세 선택 입력 순서: 계절 → 가격 → 재질 → 구매처 → 메모. 옷 공개 옵션은 등록·상세 메모 바로 아래에서 수정. 가격 입력은 숫자만 허용·기존 숫자 가격은 천 단위 쉼표 표시. URL이면 가격·재질도 HTML에서 채움
- [url-import-fetch](url-import-fetch.md) — URL 등록은 상품컷·브랜드·가격·재질을 페이지에서 읽는다. robots 메타를 차단으로 오인하지 않음
- [studio-cutout-fringe](studio-cutout-fringe.md) — 단독 신발·의류·가방·모자의 경계 투명도 복원과 재등록 · 슬릿 원피스도 FLUX로 확정 · 무지 셔츠 FLUX 색 보정·안경 그림자 보존 · FLUX 13장 신규 검수와 라벨·밑창·안경 렌즈 보정. 신발 요청 시 전신과 하단 확대 동시 분석. 기존 4종 자동 분류와 비교. 추출 v19는 착장 속 신발을 한 켤레의 상품컷으로 재구성한다. 단독 상품은 원본 유지, 착장 의류는 정면 복원. FLUX 추천 상의와 아우터·회색 판과 바지 틈 보정. 어두운 상품컷의 흰 테두리와 저해상도 계단 감소. 상품컷은 side여도 누끼
- [stacked-product-hero](stacked-product-hero.md) — 세로·가로로 붙은 상세컷은 대표 정면 상품컷 한 칸만 선택, 소매 틈·신발 한 쌍 보호

## Decisions
- [helper-copy-endings](helper-copy-endings.md) — 보조 설명은 해요체 중심·옷장 선택/피드 탐색도 문장형으로 통일·페이지별 비교
- [feed-desktop-gallery-2026-10](feed-desktop-gallery-2026-10.md) — PC 피드 2·3·4열 갤러리/추천 레일 제거·전체/팔로잉·룩 확대, 기본 첫 화면 옷장·랜딩 가입 경로 통일·검색 상세 홈과 동일한 피드 구성/큰 리스타일 버튼 맨 아래/이미지 전용 확대/게시 모달 배경 이음새 제거/출처/아이템 목록 정리·팔로잉 최신 상태 반영·PC 작성자 이미지 위 배치·중앙 끝 안내/맨 위로·목록 샘플 출처 링크 제거/끝 안내/맨 위로 한 줄·아래 제공자 표시·모바일 하단 여백 절반/팔로우 버튼 상태 통일·RESTYLE 태그·이미지 꾸미기→글/공개 범위→게시·리스타일 원문 미복사·아이템 목록/상세 고정 높이·GIF 정지 프레임 공유 이미지 포함·텍스트 탭 재편집 유지/드래그 분리·모바일 옵션 기본40dvh/손잡이 확장/전체 캔버스 표시·밝은 게시 화면/우상단 주황 게시 버튼/이미지 경계·입력 여백/만들기 PNG 제거·PC 캔버스 간격·투표 카드 목록/7일 만료 시각·기존 글 수정 완료/변경 취소 확인·모바일 서식 하단/재료 화살표 정렬·선택 패널 48px 축소·재료 검색 상단 스크롤 가림
- [design-direction-2026-10](design-direction-2026-10.md) — 페르소나·시나리오·색상 검토 이력. 사용자 요청으로 테마 적용 철회, 기존 아이보리·차콜 복원
- [ice-blue-theme-2026-10](ice-blue-theme-2026-10.md) — 아이스 블루 시안 검토 이력. 사용자 요청으로 서비스 테마 적용 철회
- [realcloset-feed-v3-2026-10](realcloset-feed-v3-2026-10.md) — 이미지 아래 스와이프 아이템 줄·기존 목록 시트 연결(10/26)·GIF 530개·스티커/GIF 스크롤 로딩·캔버스 밖 선택 해제·간소화 피드/꾸미기·저장한 옷 활용/북마크 토글·공개 프로필 팔로우·팔로잉 공통 상태/옷 공개 개별 설정·마이페이지 활동 수 순서(게시글·팔로워·팔로잉)·게시글 편집 아이콘 카드 내 배치·PC 공통 헤더/우측 정렬·마이페이지 팔로워·팔로잉 2탭 페이지/알림 반응형 페이지/공통 빈 안내와 페이지네이션·내 스타일 초안 폐기/만들기 헤더 간소화·기본 피드 게시/공유 메뉴 간소화·친구 코디 투표/기본 질문/생성 후 7일 만료·저장한 룩 피드 공통 액션·원터치 저장·리스타일·마이 활동 목록·공통 모달/스타일 관리·피드 상품 목록/상세·만들기 재료 분리·투표 헤더/하단 시트·빈 옷장 상단 제거·터치 스크롤·DEV 데이터 상태/SSE 채우기 오류 수정 · 목록 옆 공유 3개/기본 앱·외부 PNG 공유/복사 시 로컬 제한 안내·빈 저장한 룩/내 스타일/팔로워·팔로잉 공통 UI·본인 공개 게시글 편집 버튼·공개 옷 만들기 재료 용도 안내·모바일 카드/보조 버튼 크기 통일
- [realcloset-feed-mobile-2026-10](realcloset-feed-mobile-2026-10.md) — 세로 단일 피드·모바일 전체 화면 캔버스/재료 서랍·PC 두 패널·직접 변형·원터치 GIPHY/OpenMoji 1,032개
- [realcloset-style-lab-2026-10](realcloset-style-lab-2026-10.md) — 스토리형 편집기·캔버스 직접 텍스트 입력/선택 서식·펜/스티커/이미지/GIF·공유/PNG·모바일 캔버스 선택·수정 패널·빈 캔버스 선택 해제
- [realcloset-feed-2026-10](realcloset-feed-2026-10.md) — 기존 룩북 복원·별도 피드, 서비스 생성 착장·상품컷·기록 가격 8개 샘플, 만들기 컬러 통일·실제 코디 재료 유지
- [realcloset-style-studio-2026-10](realcloset-style-studio-2026-10.md) — 정성적 포지셔닝맵·시장 진입 전략, 기존 레이아웃 유지한 창작/영감/선택 공유/A·B 투표/착용 기록 로컬 체험과 검증
- [gamut-benchmark-2026-10](gamut-benchmark-2026-10.md) — 개멋 실사용 영상 39개 UX 상태·실제 스토어 리뷰·창작/선택적 공유/리믹스 벤치마킹과 Lookbox 검증 순서
- [rename-candidates-2026-08](rename-candidates-2026-08.md) — Lookbox 대체 후보. R3는 Look 고정 해제·컨셉/페르소나형. KIPRIS 미클리어
- [acloset-positioning-2026-09](acloset-positioning-2026-09.md) — Acloset 대비 Lookbox는 범용 AI 옷장이 아니라 구매 전 적합성 검증·구매결정 도구를 차지한다


## Operations
- [auth-recovery-keepalive](auth-recovery-keepalive.md) — Supabase 중지 복구·로그인 네트워크 오류·비밀번호 재설정·랜딩 이미지 전환·6시간 DB 연결 확인 · 운영 SMTP 발신자명/재설정 메일 REALCLOSET 표기 저장·재조회 완료(2026-10-25)
- [mobile-editing-audit-2026-10](mobile-editing-audit-2026-10.md) — 모바일 문구/공개 설정/AI 배지/CTA/피드 오류/편집기 수정·DEV 라이브 누락 점검·직접 입혀보기 영구 작업 서버 필요·사용자 푸시 승인
- [ai-usage-cost](ai-usage-cost.md) — 2026-10-14 감사: 417건 중 207건 비용 미기록·저장 $16.906021은 청구 총액 아님. 착장/기준인물/제안 이미지 누락·단가표 불일치. 상품 추출 실패 시각·원인 조회
- [chrome-extension-publish](chrome-extension-publish.md) — 0.3.46 CWS 심사 제출 완료(검토 대기/승인 후 자동 게시)·설치 자동 감지/도구 모음 진입·승인 후 설치 링크 환경 변수 활성화 필요. 웹스토어 게시자명·연락처는 공개. REALCLOSET 전용 Google 계정, 등록비·2FA·Privacy practices 필요
- [vercel-github-silent](vercel-github-silent.md) — 푸시 메일은 vercel[bot] 댓글. `github.silent`로 댓글만 끈다
- [stale-vite-chunk](stale-vite-chunk.md) — 배포 후 열린 탭의 이전 해시 청크가 404면 Vite preload 오류에서 탭당 한 번 새로고침

## Gotchas
- [recent-tag-field-scroll](recent-tag-field-scroll.md) — 직접 입력은 공백 포함 원문 유지·중복 태그 강조/재정렬 없음·새 구매처는 다음 아이템에서 최근순. 구매처 칩 토글로 시트 높이가 바뀌면 scrollTop/gap을 잡아 `useLayoutEffect`에서 되돌림
- [chiprow-sheet-scroll](chiprow-sheet-scroll.md) — `.lb-chiprow`의 pan-x가 상세 시트 세로 스크롤을 가로챘다. pan-x pan-y + 시트 fixed
- [live-fetch-wake](live-fetch-wake.md) — 새로고침 토스트 '네트워크가 불안정해요'는 Render 첫 OPTIONS 실패. GET에 JSON 헤더를 붙이지 않고 재시도한다

- [storage-cost-comparison](storage-cost-comparison.md) — Supabase Storage vs S3 서울 저장·전송 단가, Pro 기본료와 이전 판단

- [outfit-settings-preservation](outfit-settings-preservation.md) — 기존 AI 착장 보존·다음 요청부터 설정 반영·최근 기록 3종 병렬 조회·개인화 품질 점검 한계

- [concise-outfit-ux](concise-outfit-ux.md) — 짧은 선택 오류·부족 카테고리 목록·외부 제안 코디·공통 체크박스·직접 드래그·정수 표시·UX 문구 검토 스킬

- [design-system](design-system.md) — 제품명은 REALCLOSET 대문자 표기, 도메인·내부 ID는 유지

- [profile-face-pose-2026-10](profile-face-pose-2026-10.md) — 프로필 얼굴 특징·촬영 각도 분리, 자연스러운 전신 포즈 참조, 바로보기 마스크 보호 및 롤백 기준

- [feed-ux-2026-11](feed-ux-2026-11.md) — 192px 고정 폭/브랜드·이름·가격 고정 행 자유 스크롤·PC 아이템0개 영역/반응 버튼 정렬·텍스트 공통 높이/16색/한 줄 도구·공개 옷 정렬/즉시 전환/중복 저장 제거·날짜 날씨 전체 스크롤·피드 공통 배경/제목·복원 자동AI 호출 제거/스켈레톤/공개 옷 정보 시트·문구 변경 전체 목록·탐색 원문 복원·내 스타일로 재구성하기 통일/허용 설정 UI 없음 확인

- 피드 아이템 누락 정보: [design-system](design-system.md) — 브랜드·가격 미등록 보조 문구로 고정 행의 공백 제거.

- 세션 만료 오표시: [auth-recovery-keepalive](auth-recovery-keepalive.md) — 인증 통신 장애는 503, 명시적 인증 거절만 401. 운영 만료 값 확인 대기.

- 공개 옷 상세 CTA: [design-system](design-system.md) — 상세 하단 공개 버튼은 카드와 같은 상태/저장 로직 공유.

- [landing-copy](landing-copy.md) — 랜딩 제목 `실제 내 옷으로 코디하기`·단일 시작하기 버튼

- [social-login](social-login.md) — 카카오·구글 OAuth와 기존 계정 연결·이메일 가입 종료·HSB 앱 재사용

- Social-only entry and email login removal: [social-login](social-login.md), [design-system](design-system.md).

- [brand-name](brand-name.md) — 공식 표기 RealCloset·단일 워드마크·GitHub/Supabase 이름·RC 아이콘 유지
- 데스크톱 반응형: [design-system](design-system.md) — 전체 폭·공통 타이틀 위치·피드 및 사람 목록/초기 스켈레톤 정렬.
