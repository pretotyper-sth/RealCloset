# 새로고침마다 '네트워크가 불안정해요'가 뜨던 이유

토스트 문구는 `liveJSON`이 `fetch` 자체에서 예외를 받았을 때다
(`frontend/src/proto/09-app.jsx`). HTTP 4xx가 아니라 연결이 안 된 것이다.

접속 직후 `GET /api/live/wardrobe`에 `Content-Type: application/json`을 붙여
CORS preflight(OPTIONS)가 나갔다. Render가 잠든 뒤 그 OPTIONS가 실패하면
옷장 로드가 바로 그 토스트로 끝났다(2026-09-01).

고침: 본문 없는 요청에는 JSON 헤더를 안 붙인다. `Failed to fetch`는 두 번
더 재시도한다. 앱 시작 때 `/health`로 API를 깨운다. CORS 기본 origin에
`https://realcloset.vercel.app`을 넣는다.

근거: `frontend/src/proto/09-app.jsx` `liveJSON`;
`frontend/src/live-bridge.js` `initLiveBridge`;
`backend/app/main.py` `FRONTEND_ORIGINS`.

## 2026-12-20 운영 재점검

운영 버전 `1f7babd`에서 Render가 15:47에 종료된 뒤 16:27에 다시 기동했다. 첫 DB 상태 확인은 40.1초 뒤 HTTP 200이었다. 이후 허용된 운영 도메인의 사전 요청과 로그인한 옷장·코디·이용량 조회는 정상 응답했다. Aside에서는 별도 `/health` 요청이 한 차례 `ERR_BLOCKED_BY_CLIENT`로 끝났다. 사용자 탭에서 발생한 개별 오류의 코드는 확인하지 못했다.

- 기존에는 즉시 실패할 때 0.8초와 1.6초 후에만 재시도했다. `frontend/src/live-bridge.js:215`에서 옷장·코디 목록·이용량 GET은 연결 예외나 502·503·504일 때만 같은 세션에서 간격을 늘려 재시도한다. 재시도 대기 합계는 최대 58초이고 60초를 넘길 다음 대기는 시작하지 않는다. 진행 중인 요청 시간은 별도다.
- `/health` 성공을 전제로 하지 않는다. 오프라인·세션 변경·취소 시 추가 조회를 중단한다. 정상일 때는 대기하지 않는다.
- `frontend/src/proto/09-app.jsx:752`에서 복구가 끝난 조회를 다시 반복하지 않는다. 코디와 착장 생성 POST도 연결 오류로 자동 반복하지 않는다. `frontend/tests/auth-read-recovery.test.mjs`에서 40초 기동과 장애 지속, 계정 전환을 모의 검증한다.

## 2026-12-20 무료 인스턴스 이용 중 절전 방지

- Render 무료 인스턴스는 15분 동안 요청이 없으면 절전 상태가 된다. 워크스페이스당 매월 750시간을 공유한다. [Render 무료 인스턴스 안내](https://render.com/docs/free)
- RealCloset과 love-alarm-server가 같은 워크스페이스를 쓴다. love-alarm의 GitHub Actions 모니터는 5분 간격으로 설정되어도 실행이 지연될 수 있다. RealCloset은 상시 예약을 추가하지 않는다. 기존 6시간 간격 DB 점검은 유지한다.
- 첫 진입, 탭 복귀, 클릭·키보드·스크롤·터치 조작 시 화면이 보이고 온라인이면 마지막 요청 시각을 확인한다. 12분 이상 지났으면 인증 없는 HEAD 요청을 한 번 보낸다. 주기 타이머는 없다. 다른 탭과 마지막 시각만 공유한다. 저장소를 쓸 수 없을 때만 탭 단위로 제한한다. 실패한 요청도 12분 안에 반복하지 않는다. 기존 API 성공도 활동으로 센다.
- 공개 상태 확인 경로는 그대로 둔다. 앱 전용 HEAD /api/live/awake 응답은 204이며 본문·DB·AI 호출이 없다. 이 방식은 이미 절전 중인 서버의 첫 기동 시간까지 없애지 않는다.
- 근거는 `frontend/src/live-activity.js:5`, `frontend/src/live-bridge.js:211`, `backend/app/main.py:5958`, `frontend/tests/live-activity.test.mjs:1`이다.

## 2026-12-20 전용 서버 전환과 착장 오류 분리

- 전용 무료 워크스페이스의 싱가포르 서버는 https://realcloset-api.onrender.com 이다. Vercel의 VITE_API_BASE_URL과 `server.py:998`에서 같은 주소를 사용한다. 기존 DB와 버킷은 유지한다.
- `.github/workflows/service-monitor.yml:6`에서 5분 간격으로 본문 없는 HEAD 요청을 보내 204를 확인한다. 실행이 지연되면 절전 가능성이 남는다. `.github/workflows/supabase-keepalive.yml:12`의 DB 확인은 같은 서버에서 6시간 간격을 유지한다.
- `backend/app/lite_images.py:38`에서 429 사유를 고정된 분류명으로만 기록한다. 응답에 근거가 없으면 unknown으로 남긴다. `backend/app/main.py:5838`에서 자동·수동 모두 일시 제한을 안내한다. 추가 이미지 호출은 없다. 일반 알림은 2.9초, 긴 안내는 5초다. 근거는 `frontend/src/proto/09-app.jsx:1577`이다.

## 2026-12-21 상태 점검 재시도

Actions 실행 50690036499와 50688838554에서 HTTP 502가 반복됐다. 서버 측 원인은 미확인이다. `.github/workflows/service-monitor.yml:28`과 `.github/workflows/supabase-keepalive.yml:24`는 15초 간격으로 최대 180초 동안 재시도를 시작한다. 마지막 요청은 별도 제한 시간까지 진행될 수 있다. DB 응답은 curl 성공 후에만 읽는다. 각 점검 파일을 main에 반영하면 해당 점검이 실행된다.

## 2026-12-21 Render 로그 대조 (한국 시간)

RealCloset 전용 Render 서비스에서 00:51:37 종료 후 다음 기동 완료는 10:00:50이다. Actions 50669361317, 50688838554, 50690036499 실행 중 기동 기록은 없다. 예약 점검은 절전 방지 수단으로 보장되지 않는다. 요청 로그는 비활성 상태여서 502를 발행한 프록시는 미확인이다. 두 점검의 curl 응답에서 시각, HTTP 상태, Cloudflare와 Render 요청 ID, 원본 서버 이름만 출력한다.
