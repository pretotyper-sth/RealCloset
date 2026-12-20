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
