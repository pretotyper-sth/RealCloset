import base64
import hashlib
import html as html_lib
import inspect
import io
import json
import os
import re
import subprocess
import tempfile
import threading
import time
import uuid
import zipfile
from collections import deque
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable, Iterator, Literal
from urllib.parse import parse_qs, urljoin, urlparse
from urllib.request import Request as UrlRequest, urlopen

import requests
import truststore

from dotenv import load_dotenv

from .ai_usage import call_ai, configure_usage, get_ledger, tokens_from_usage, usage_json, estimate_cost, PRICES

# HTTPS 검증에 OS 신뢰 저장소를 쓴다. 사내 프록시가 TLS를 가로채는 망에서는 인증서
# 체인에 사설 루트가 끼는데, certifi 번들만 보는 httpx는 이걸 모른다. 그러면 Supabase·
# OpenAI 호출이 전부 CERTIFICATE_VERIFY_FAILED로 끊기고, 토큰 검증 실패로 이어져
# 화면에는 멀쩡한 세션이 invalid_session으로 보인다. 클라이언트를 만들기 전에 실행해야 한다.
truststore.inject_into_ssl()
from fastapi import Depends, FastAPI, File, Form, Header, HTTPException, Query, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, Response, StreamingResponse
from openai import APIConnectionError, APITimeoutError, OpenAI
from PIL import Image, ImageChops, ImageDraw, ImageFilter
from pydantic import BaseModel
from supabase import Client, create_client

from . import flux_looks, lite_images, look_fit, look_floor, look_hair, product_mask, shoe_completion, worn_product
from .look_branding import stamp_look
from .look_references import REFERENCE_REV, choose_studio_reference

load_dotenv()

SUPABASE_URL = os.environ.get("SUPABASE_URL", "")
SUPABASE_ANON_KEY = os.environ.get("SUPABASE_ANON_KEY", "")
SUPABASE_SERVICE_ROLE_KEY = os.environ.get("SUPABASE_SERVICE_ROLE_KEY", "")
SUPABASE_BUCKET = os.environ.get("SUPABASE_BUCKET", "wardrobe")
OPENAI_API_KEY = os.environ.get("OPENAI_API_KEY", "")
OPENAI_VISION_MODEL = os.environ.get("OPENAI_VISION_MODEL", "gpt-4o")
# 분류 전용(기본=비전과 동일). 싸게 A/B할 때만 OPENAI_CLASSIFY_MODEL로 덮어쓰기.
OPENAI_CLASSIFY_MODEL = os.environ.get("OPENAI_CLASSIFY_MODEL") or OPENAI_VISION_MODEL
OPENAI_IMAGE_MODEL = os.environ.get("OPENAI_IMAGE_MODEL", "gpt-image-1")
# 옷에 인쇄 텍스트/로고가 있을 때만 쓰는 상위 모델·품질 (비용↑, 글자 보존↑)
# 로고·글자가 있는 옷을 '다시 그려야' 할 때 쓰는 모델. 실측 비교(같은 원본, medium):
# gpt-image-1은 "IAB"의 B를 뭉갠 글자로 그렸고(25초), gpt-image-2는 철자·자간을 그대로
# 살렸다(39초). 대신 gpt-image-2는 background="transparent"를 거부하므로(400
# invalid_value·param=background) 불투명으로 받아 우리 컷아웃을 돌린다.
# 상품컷이면 애초에 다시 그리지 않고 배경만 지우니(studio cutout) 이 경로는 재생성이
# 꼭 필요한 사진에만 쓰인다.
OPENAI_IMAGE_MODEL_TEXT = os.environ.get("OPENAI_IMAGE_MODEL_TEXT", "gpt-image-2")
# 추천 착장 전용. 상품컷·바로 보기 모델 설정과 독립적으로 선택한다.
OPENAI_IMAGE_MODEL_LOOK = os.environ.get("OPENAI_IMAGE_MODEL_LOOK") or "gpt-image-2.5-flare"
# 바로 보기 전신은 한 장만 만들므로 최고 품질. gpt-image-2는 input_fidelity를 받지 않는다.
OPENAI_IMAGE_MODEL_TRYON = os.environ.get("OPENAI_IMAGE_MODEL_TRYON", "gpt-image-2")
# 투명 배경을 지원하지 않는 모델. 이 모델을 쓰면 불투명 결과를 받아 우리 컷아웃을 돌린다.
_NO_TRANSPARENT_MODELS = ("gpt-image-2",)


def _supports_transparent(model: str) -> bool:
    return not any(m in (model or "") for m in _NO_TRANSPARENT_MODELS)
# GPT Image 1 medium 1024x1536 출력은 약 $0.063이며 입력 이미지·텍스트 비용은 별도다.
# 재추출/이미지 변경은 high(출력 약 $0.25 + 입력 비용). 로컬 컷아웃은 AI 미호출.
OPENAI_IMAGE_QUALITY = os.environ.get("OPENAI_IMAGE_QUALITY", "medium")
# gpt-image-2는 medium에서도 글자를 정확히 그리고 high(93초)보다 훨씬 빠르다(39초).
OPENAI_IMAGE_QUALITY_TEXT = os.environ.get("OPENAI_IMAGE_QUALITY_TEXT", "medium")
OPENAI_IMAGE_QUALITY_RETRY = os.environ.get("OPENAI_IMAGE_QUALITY_RETRY", "high")
# 착용컷·스크린샷처럼 배경이 지저분한 소스는 medium이면 질감이 뭉개져 재시도만 유발 → 처음부터 high
OPENAI_IMAGE_QUALITY_HARD = os.environ.get("OPENAI_IMAGE_QUALITY_HARD", "high")
# 스냅 착장은 피부·니트·데님 질감을 보존하는 high를 기본으로 쓴다.
OPENAI_IMAGE_QUALITY_LOOK = os.environ.get("OPENAI_IMAGE_QUALITY_LOOK") or "high"
OPENAI_IMAGE_QUALITY_TRYON = os.environ.get("OPENAI_IMAGE_QUALITY_TRYON", "high")
OPENAI_IMAGE_QUALITY_WISH = os.environ.get("OPENAI_IMAGE_QUALITY_WISH", "low")
# UX/UI 테스트용 저비용 모드: 켜면 이미지 생성·추천 등 비싼 OpenAI 호출은 폴백.
# 패션 여부 분류(classify_item)는 키가 있으면 그대로 돌려 고양이 등 비패션을 거른다.
# 켜기: .env에 AI_TEST_MODE=1  /  끄기: 지우거나 0
AI_TEST_MODE = os.environ.get("AI_TEST_MODE", "").strip().lower() in ("1", "true", "yes", "on")
# 착장 품질 테스트: 오늘 코디 묶음에서 착장 이미지를 최대 N장만 만든다. 0이면 제한 없음.
# 다시 4장 쓰라고 하기 전까지 기본 1.
try:
    LOOK_TEST_LIMIT = int(os.environ.get("LOOK_TEST_LIMIT", "1").strip() or "1")
except ValueError:
    LOOK_TEST_LIMIT = 1
DEFAULT_IMAGE_CREDITS = int(os.environ.get("DEFAULT_IMAGE_CREDITS", "25"))
FRONTEND_ORIGINS = [
    origin.strip()
    for origin in os.environ.get(
        "FRONTEND_ORIGINS",
        "http://localhost:5173,http://127.0.0.1:5173,https://lookbox.vercel.app,https://realcloset.vercel.app",
    ).split(",")
    if origin.strip()
]

if not SUPABASE_URL or not SUPABASE_ANON_KEY or not SUPABASE_SERVICE_ROLE_KEY:
    raise RuntimeError("Supabase environment variables are required")

supabase_user: Client = create_client(SUPABASE_URL, SUPABASE_ANON_KEY)
supabase_admin: Client = create_client(SUPABASE_URL, SUPABASE_SERVICE_ROLE_KEY)
configure_usage(lambda row: supabase_admin.table("ai_usage_logs").upsert(row, on_conflict="id").execute())
# 일반 추출은 60초 안에 끝내고, 실제 고난도 케이스만 120초 예산을 준다.
# 에러 코드(상태코드·OpenAI 에러코드·request_id)를 사용자 화면에 붙일지. 라이브(production)에서는
# 감추고 로그·ai_usage_logs에만 남긴다. 로컬·스테이징에서는 그대로 보여 디버깅에 쓴다.
SHOW_ERROR_CODES = os.environ.get("APP_ENV", "dev").strip().lower() not in ("production", "prod", "live")
OPENAI_IMAGE_TIMEOUT = float(os.environ.get("OPENAI_IMAGE_TIMEOUT", "120"))
OPENAI_IMAGE_TIMEOUT_FAST = float(os.environ.get("OPENAI_IMAGE_TIMEOUT_FAST", "60"))
OPENAI_IMAGE_TIMEOUT_TRYON = float(os.environ.get("OPENAI_IMAGE_TIMEOUT_TRYON", "150"))
# 분류·로고 감지(비전 채팅)는 평소 2~8초짜리 호출 — 이미지 생성용 130초를 공유하면
# OpenAI가 느린 날 분류에서만 몇 분을 태워 전체 요청이 프론트 제한(210초)을 넘는다.
OPENAI_VISION_TIMEOUT = float(os.environ.get("OPENAI_VISION_TIMEOUT", "25"))
openai_client = (
    OpenAI(api_key=OPENAI_API_KEY, timeout=OPENAI_IMAGE_TIMEOUT, max_retries=0)
    if OPENAI_API_KEY
    else None
)
if AI_TEST_MODE:
    print("=" * 60, flush=True)
    print("[AI_TEST_MODE] ON — 이미지 생성·추천 등 고비용 호출 폴백 (과금 최소)", flush=True)
    print("  패션 여부 분류(classify)는 API 키가 있으면 그대로 실행됩니다.", flush=True)
    print("  끄려면 .env에서 AI_TEST_MODE 삭제/0 후 서버 재시작", flush=True)
    print("=" * 60, flush=True)
if LOOK_TEST_LIMIT > 0:
    print(f"[LOOK_TEST_LIMIT] {LOOK_TEST_LIMIT} — 착장 품질 테스트, 장 수 제한 (0이면 제한 없음)", flush=True)

# LOOK_TEST_LIMIT는 품질 테스트 게이트다. 실유저는 0(오늘 코디 전부, 한 장씩 전환).
# 「테스트 종료」 전까지 1. 프론트가 빈 카드만 다시 보내면 요청마다 have=0이 되어
# 장이 더 만들어지던 구멍을, 오늘 코디 전체 개수로 막는다.
_LOOK_FILLING: set[str] = set()
_LOOK_FILLING_LOCK = threading.Lock()
_TRYON_BUSY: set[str] = set()
_TRYON_BUSY_LOCK = threading.Lock()


# Gemini의 호환 엔드포인트를 사용하므로 Google 키만으로 텍스트와 비전 요청이 가능하다.
GEMINI_TEXT_MODEL = os.getenv("GEMINI_TEXT_MODEL") or "gemini-3.1-flash-lite"
text_client = OpenAI(
    api_key=os.environ["GEMINI_API_KEY"].strip(),
    base_url="https://generativelanguage.googleapis.com/v1beta/openai/",
    max_retries=0, timeout=OPENAI_VISION_TIMEOUT,
) if lite_images.configured() else openai_client
TEXT_PROVIDER = "google" if lite_images.configured() else "openai"
CLASSIFY_MODEL = GEMINI_TEXT_MODEL if TEXT_PROVIDER == "google" else OPENAI_CLASSIFY_MODEL
TEXT_MODEL = GEMINI_TEXT_MODEL if TEXT_PROVIDER == "google" else OPENAI_VISION_MODEL


def _vision_client():
    """짧은 타임아웃의 분류/감지용 클라이언트. 타임아웃 시 각자 폴백으로 진행."""
    return text_client.with_options(timeout=OPENAI_VISION_TIMEOUT)

app = FastAPI(title="RealCloset API")
from .style_studio import router as style_studio_router
app.include_router(style_studio_router)
app.add_middleware(
    CORSMiddleware,
    allow_origins=FRONTEND_ORIGINS,
    allow_origin_regex=r"https://.*\.vercel\.app",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.exception_handler(HTTPException)
async def http_exception_handler(request: Request, exc: HTTPException) -> JSONResponse:
    # The ported prototype reads error messages from `data.error`.
    return JSONResponse(status_code=exc.status_code, content={"error": exc.detail})


# 업로드 진행 단계. (라벨, 시작 %, 끝 %, 이 단계의 평소 소요 초).
# 시작/끝 %는 서버가 확정하고, 그 사이 % 움직임은 프론트가 eta로 보간한다 —
# AI 추출은 내부 진행률을 알 수 없어서, 단계 경계만 사실로 두는 편이 정직하다.
# 구간은 프론트의 send 단계(0~10)에 이어서 빈틈 없이 붙인다. 한 단계의 끝 %가
# 다음 단계의 시작 %보다 크면, 앞 단계가 끝까지 차오른 뒤 다음 이벤트가 오는 순간
# 진행률이 뒤로 간다 (예: send가 10까지 갔는데 fetch가 2에서 시작).
_IMPORT_STEPS: dict[str, tuple[str, int, int, int]] = {
    "fetch": ("상품 페이지를 읽고 있어요", 10, 16, 6),
    "cache": ("전에 본 사진인지 확인하고 있어요", 16, 20, 1),
    "classify": ("어떤 옷인지 알아보고 있어요", 20, 40, 8),
    "upload": ("원본 사진을 보관하고 있어요", 40, 48, 3),
    "cutout": ("배경에서 옷만 오려내고 있어요", 48, 88, 55),
    "polish": ("테두리를 깔끔하게 다듬고 있어요", 88, 95, 2),
    # 이 단계에서 옷장에 확정되는 게 아니다 — 사용자가 확인 화면에서 담기로
    # 결정해야 반영된다. 이미지 변경은 commit=false라 아예 저장하지 않는다.
    "save": ("결과를 정리하고 있어요", 95, 99, 3),
    "look": ("AI 착장을 만들고 있어요", 10, 90, 40),
    "tryon_profile": ("프로필을 확인하고 있어요", 0, 8, 3),
    "tryon_generate": ("기본 착장을 만들고 있어요", 8, 78, 70),
    "tryon_segment": ("옷 경계를 정리하고 있어요", 78, 92, 8),
    "tryon_retry": ("결과를 한 번 더 확인하고 있어요", 92, 98, 70),
    "tryon_save": ("바로 보기를 준비하고 있어요", 92, 99, 3),
    "open": ("쇼핑몰 로그인 창을 열고 있어요", 8, 20, 4),
    "need_login": ("열린 창에서 로그인해 주세요", 20, 35, 90),
    "orders_ready": ("주문내역으로 이동했어요", 35, 40, 4),
    "collect": ("주문내역에서 옷을 찾고 있어요", 40, 90, 30),
}


def stream_with_keepalive(work) -> StreamingResponse:
    """오래 걸리는 작업(AI 추출 등)을 SSE 스트리밍 응답으로 감싼다.

    Render 프록시는 응답이 시작되지 않은 요청을 ~100초에 끊지만, 스트리밍은
    100분까지 허용한다. 작업이 도는 동안 진행 단계를 흘려 연결을 유지하고
    (`data: {"_step": ...}`), 끝나면 마지막 이벤트로 결과 JSON을 보낸다.
    스트림 시작 후엔 상태코드를 바꿀 수 없으므로 에러는 {"error": ...} 본문으로
    전달한다 (프론트 liveJSON이 던져줌).

    text/event-stream을 쓰는 이유: 이 서비스는 Cloudflare 뒤에 있고, 일반
    content-type + 압축이 걸린 응답은 프록시가 버퍼링해서 단계 이벤트가 작업이
    끝난 뒤 한꺼번에 도착한다(진행률이 0%에서 100%로 점프). SSE는 버퍼링 대상이
    아니고, no-transform으로 압축까지 끄고, 앞에 패딩 코멘트를 흘려 남은 고정
    버퍼도 밀어낸다.

    work가 인자를 하나 받으면 `report(step_key)`를 넘겨준다.
    """
    def gen():
        result: dict[str, Any] = {}
        error: list[str] = []
        steps: deque[str] = deque()
        wants_report = bool(inspect.signature(work).parameters)

        def run() -> None:
            try:
                result["data"] = work(steps.append) if wants_report else work()
            except HTTPException as exc:
                error.append(str(exc.detail))
            except Exception as exc:  # noqa: BLE001
                # 예상 못한 예외도 어떤 종류였는지는 알려준다 — 문구만 보고는
                # 사용자도, 우리도 원인을 좁힐 수 없다(호스팅 로그를 봐야 했다).
                print(f"[stream] work failed: {type(exc).__name__}: {exc}", flush=True)
                detail = f" (코드: {type(exc).__name__})" if SHOW_ERROR_CODES else ""
                error.append(f"처리 중 문제가 생겼어요{detail}. 잠시 후 다시 시도해 주세요.")

        def event(payload: dict[str, Any]) -> str:
            return "data: " + json.dumps(payload, ensure_ascii=False, default=str) + "\n\n"

        def drain() -> Iterator[str]:
            while steps:
                key = steps.popleft()
                if isinstance(key, dict):
                    yield event(key)
                    continue
                spec = _IMPORT_STEPS.get(key)
                if not spec:
                    continue
                label, pct, until, eta = spec
                yield event(
                    {"_step": {"key": key, "label": label, "pct": pct, "until": until, "eta": eta}}
                )

        yield ": " + " " * 2048 + "\n\n"  # 프록시 고정 버퍼 밀어내기
        t = threading.Thread(target=run, daemon=True)
        t.start()
        idle = 0.0
        while t.is_alive():
            t.join(timeout=0.05 if steps else 0.4)
            had = bool(steps)
            yield from drain()
            idle = 0.0 if had else idle + 0.4
            if t.is_alive() and idle >= 10:
                idle = 0.0
                yield ": ping\n\n"  # 단계 변화가 없어도 연결 유지
        yield from drain()
        yield event({"error": error[0]} if error else (result.get("data") or {}))

    return StreamingResponse(
        gen(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache, no-transform",
            "X-Accel-Buffering": "no",
        },
    )


CATEGORY_KO = {
    "top": "상의",
    "bottom": "하의",
    "outer": "아우터",
    "dress": "원피스",
    "skirt": "스커트",
    "shoes": "신발",
    "bag": "가방",
    "hat": "모자",
    "misc": "소품",
}
CATEGORY_EN = {v: k for k, v in CATEGORY_KO.items()}
# 구버전 데이터 호환: 이전엔 가방·모자·소품을 전부 'accessory' 하나로 저장했음.
# CATEGORY_KO에는 안 넣는다 — 넣으면 KO 값이 겹쳐 CATEGORY_EN 역매핑이 애매해짐.
_LEGACY_CATEGORY_KO = {"accessory": "소품"}


def _category_display(category: str | None) -> str:
    cat = category or ""
    return CATEGORY_KO.get(cat) or _LEGACY_CATEGORY_KO.get(cat) or cat or "상의"


def _category_key(category: str | None) -> str:
    cat = (category or "").strip()
    if cat in CATEGORY_KO:
        return cat
    if cat in CATEGORY_EN:
        return CATEGORY_EN[cat]
    if cat in _LEGACY_CATEGORY_KO:
        return "misc"
    return cat or "misc"

# 계절(다중 선택 가능) — 마이페이지 퍼스널컬러의 'autumn' 표기와 맞춤(fall 아님)
SEASON_KO = {
    "spring": "봄",
    "summer": "여름",
    "autumn": "가을",
    "winter": "겨울",
}
VALID_SEASONS = set(SEASON_KO)


def _clean_seasons(value: Any) -> list[str]:
    if not isinstance(value, list):
        return []
    seen: set[str] = set()
    out: list[str] = []
    for v in value:
        s = str(v or "").strip().lower()
        if s in VALID_SEASONS and s not in seen:
            seen.add(s)
            out.append(s)
    return out


class UserContext(BaseModel):
    id: str
    email: str | None = None


class StoreRequestIn(BaseModel):
    store_name: str
    store_url: str | None = None
    reason: str | None = None


class WardrobeUpdate(BaseModel):
    name: str | None = None
    category: str | None = None
    color: str | None = None
    status: str | None = None
    note: str | None = None


class RecommendRequest(BaseModel):
    anchor_id: str | None = None
    style: str = "dandy"
    max_combos: int = 4
    make_images: bool = True


class OutfitAction(BaseModel):
    saved: bool | None = None
    worn: bool | None = None


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def normalize_store_request_name(value: str) -> str:
    return re.sub(r"\s+", " ", (value or "").strip().lower())[:120]


def require_supabase() -> None:
    if not SUPABASE_URL or not SUPABASE_SERVICE_ROLE_KEY:
        raise HTTPException(status_code=500, detail="서버 설정이 아직 안 됐어요. 잠시 후 다시 시도해 주세요.")


def authentication_error(exc: Exception) -> HTTPException:
    # Only explicit credential rejection means expiry; outages must preserve sessions.
    status = getattr(exc, 'status', None) or getattr(exc, 'status_code', None)
    if str(status) in ('400', '401', '403'):
        return HTTPException(status_code=401, detail="로그인이 만료됐어요. 다시 로그인해 주세요.")
    return HTTPException(status_code=503, detail="로그인 상태를 확인하지 못했어요. 잠시 후 다시 시도해 주세요.")


async def current_user(authorization: str | None = Header(default=None)) -> UserContext:
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(status_code=401, detail="로그인이 필요해요.")
    token = authorization.split(" ", 1)[1]
    try:
        result = supabase_user.auth.get_user(token)
        user = result.user
    except Exception as exc:
        raise authentication_error(exc) from exc
    if not user:
        raise HTTPException(status_code=401, detail="로그인이 만료됐어요. 다시 로그인해 주세요.")
    upsert_profile(user.id, user.email)
    return UserContext(id=user.id, email=user.email)


def upsert_profile(user_id: str, email: str | None) -> None:
    supabase_admin.table("profiles").upsert(
        {"id": user_id, "email": email, "updated_at": now_iso()}
    ).execute()


def _patch_user_prefs(user_id: str, patch: dict[str, Any]) -> None:
    """user_metadata.prefs에 키만 얹는다. 통째로 갈아끼우면 다른 기기 설정이 지워진다."""
    try:
        res = supabase_admin.auth.admin.get_user_by_id(user_id)
        user = getattr(res, "user", None) or res
        meta = dict(getattr(user, "user_metadata", None) or {})
        prefs = dict(meta.get("prefs") or {})
        for key, value in patch.items():
            if isinstance(value, dict) and isinstance(prefs.get(key), dict):
                prefs[key] = {**prefs[key], **value}
            else:
                prefs[key] = value
        meta["prefs"] = prefs
        supabase_admin.auth.admin.update_user_by_id(user_id, {"user_metadata": meta})
    except Exception as exc:  # noqa: BLE001
        print(f"[profile] prefs patch skip: {exc}", flush=True)


def _record_style_feedback(
    user_id: str, outfit_id: str, feedback: int, item_ids: list[str], styles: list[str],
) -> None:
    """Keep recent outfit feedback on the account so it survives daily outfit cleanup."""
    res = supabase_admin.auth.admin.get_user_by_id(user_id)
    user = getattr(res, "user", None) or res
    meta = dict(getattr(user, "user_metadata", None) or {})
    rows = [
        r for r in (meta.get("style_feedback") or [])
        if isinstance(r, dict) and r.get("outfit_id") != outfit_id
    ]
    if feedback:
        rows.insert(0, {
            "outfit_id": outfit_id,
            "feedback": feedback,
            "item_ids": [str(item_id) for item_id in item_ids if item_id],
            "styles": [str(style) for style in styles if style],
            "updated_at": now_iso(),
        })
    meta["style_feedback"] = rows[:40]
    supabase_admin.auth.admin.update_user_by_id(user_id, {"user_metadata": meta})


def public_url(path: str) -> str:
    return supabase_admin.storage.from_(SUPABASE_BUCKET).get_public_url(path)


def upload_bytes(path: str, data: bytes, content_type: str) -> str:
    supabase_admin.storage.from_(SUPABASE_BUCKET).upload(
        path,
        data,
        # 파일명이 UUID로 고정(불변)이라 장기 캐시 안전 → 새로고침마다 재다운로드/깜빡임 방지.
        # 값은 초 단위만 넣는다(라이브러리가 max-age=<값>으로 감쌈). 1년 = 31536000초.
        file_options={
            "content-type": content_type,
            "upsert": "true",
            "cache-control": "31536000",
        },
    )
    return public_url(path)


def to_webp(png_bytes: bytes, max_side: int = 1024, quality: int = 82) -> bytes:
    """제품 컷을 WebP(알파 유지)로 변환 → 용량 대폭 축소로 로딩 버퍼 감소."""
    img = Image.open(io.BytesIO(png_bytes)).convert("RGBA")
    if max(img.size) > max_side:
        img.thumbnail((max_side, max_side))
    out = io.BytesIO()
    img.save(out, format="WEBP", quality=quality, method=6)
    return out.getvalue()


# 옷장 그리드는 한 칸이 140~200px인데 지금까지 1024px 원본을 그대로 내려받았다.
# 옷이 늘수록 첫 화면이 느려지는 가장 큰 이유라, 목록용 썸네일을 따로 만들어 둔다.
_THUMB_SIDE = 360
_THUMB_QUALITY = 72


def make_thumb(webp_bytes: bytes) -> bytes | None:
    try:
        img = Image.open(io.BytesIO(webp_bytes)).convert("RGBA")
        img.thumbnail((_THUMB_SIDE, _THUMB_SIDE), Image.LANCZOS)
        out = io.BytesIO()
        img.save(out, format="WEBP", quality=_THUMB_QUALITY, method=4)
        return out.getvalue()
    except Exception as exc:  # noqa: BLE001
        print(f"[thumb] failed: {exc}", flush=True)
        return None


def save_product_image(user_id: str, product_bytes: bytes) -> tuple[str, str]:
    """제품 컷을 WebP로 저장하고 (storage_path, public_url) 반환."""
    data = to_webp(product_bytes)
    path = f"{user_id}/items/{uuid.uuid4().hex}.webp"
    return path, upload_bytes(path, data, "image/webp")


def save_product_image_set(user_id: str, product_bytes: bytes) -> tuple[str, str, str]:
    """제품 컷 + 목록용 썸네일을 함께 저장하고 (storage_path, url, thumb_url) 반환."""
    data = to_webp(product_bytes)
    key = uuid.uuid4().hex
    path = f"{user_id}/items/{key}.webp"
    url = upload_bytes(path, data, "image/webp")
    thumb = make_thumb(data)
    thumb_url = ""
    if thumb:
        try:
            thumb_url = upload_bytes(f"{user_id}/items/{key}_t.webp", thumb, "image/webp")
        except Exception as exc:  # noqa: BLE001
            print(f"[thumb] upload failed: {exc}", flush=True)
    return path, url, thumb_url


def _pick_hero_panel(img: Image.Image) -> Image.Image:
    """상품 상세 이미지의 세로·가로 배열에서 대표 상품컷 한 장만 남긴다.

    앞·뒤·넥·프린트·원단·스펙이 흰 간격으로 이어진 한 장으로 들어오는 경우가 많다.
    통째로 누끼하면 카드에 영수증처럼 길쭉한 조각이 올라간다. 밝은(또는 검은)
    가로·세로 거터로 칸을 나누고, 전신 실루엣에 가깝고 가슴 쪽 정보가 많은 칸을 고른다.
    거터가 없거나 칸이 하나면 원본을 그대로 둔다.
    """
    w, h = img.size
    if w < 40 or h < 80:
        return img
    rgb = img.convert("RGB")
    px = rgb.load()
    step = max(1, w // 80)
    gutter = []
    for y in range(h):
        s = s2 = n = 0
        for x in range(0, w, step):
            r, g, b = px[x, y]
            v = (r + g + b) / 3
            s += v
            s2 += v * v
            n += 1
        mean = s / n
        std = (max(0.0, s2 / n - mean * mean)) ** 0.5
        gutter.append((std < 5.5 and mean > 250) or (std < 5.5 and mean < 14))
    min_gap = max(3, int(h * 0.004))
    i = 0
    while i < h:
        if not gutter[i]:
            i += 1
            continue
        j = i
        while j < h and gutter[j]:
            j += 1
        if j - i < min_gap:
            for k in range(i, j):
                gutter[k] = False
        i = j
    panels: list[tuple[int, int]] = []
    y = 0
    while y < h:
        if gutter[y]:
            y += 1
            continue
        start = y
        while y < h and not gutter[y]:
            y += 1
        if y - start >= max(24, int(w * 0.4)):
            panels.append((start, y))
    cells: list[tuple[int, int, int, int]] = []
    for y0, y1 in panels:
        columns = []
        for x in range(w):
            values = [(sum(px[x, yy]) / 3) for yy in range(y0, y1, max(1, (y1 - y0) // 80))]
            mean = sum(values) / len(values)
            std = (sum((v - mean) ** 2 for v in values) / len(values)) ** 0.5
            columns.append(std < 5.5 and (mean > 250 or mean < 14))
        x = 0
        while x < w:
            if not columns[x]:
                x += 1
                continue
            end = x
            while end < w and columns[end]:
                end += 1
            if end - x < max(3, int(w * 0.004)):
                columns[x:end] = [False] * (end - x)
            x = end
        spans = []
        x = 0
        while x < w:
            if columns[x]:
                x += 1
                continue
            start = x
            while x < w and not columns[x]:
                x += 1
            if x - start >= max(24, int(w * 0.15)):
                spans.append((start, x))
        # 흰 배경 위 신발 한 쌍·소매 사이의 빈 공간을 별도 사진으로 자르지 않는다.
        framed = len(spans) > 1
        for x0, x1 in spans:
            inset = max(1, min(x1 - x0, y1 - y0) // 40)
            corners = [px[x, yy] for x in (x0 + inset, x1 - 1 - inset)
                       for yy in (y0 + inset, y1 - 1 - inset)]
            if sum(14 < sum(c) / 3 < 250 for c in corners) < 3:
                framed = False
                break
        if framed:
            cells.extend((x0, y0, x1, y1) for x0, x1 in spans)
        else:
            cells.append((0, y0, w, y1))
    if len(cells) < 2:
        return img

    def score(bounds: tuple[int, int, int, int], index: int) -> float:
        x0, y0, x1, y1 = bounds
        w, ph = x1 - x0, y1 - y0
        crop = rgb.crop(bounds)
        cp = crop.load()
        border: list[tuple[int, int, int]] = []
        inset = max(1, min(w, ph) // 40)
        for x in range(0, w, max(1, w // 40)):
            border.append(cp[x, inset])
            border.append(cp[x, ph - 1 - inset])
        for yy in range(0, ph, max(1, ph // 40)):
            border.append(cp[inset, yy])
            border.append(cp[w - 1 - inset, yy])
        br = sorted(c[0] for c in border)[len(border) // 2]
        bg = sorted(c[1] for c in border)[len(border) // 2]
        bb = sorted(c[2] for c in border)[len(border) // 2]
        samp = max(1, w // 36)
        fg = tot = ink = 0
        luma_sum = luma_sq = inner_n = 0
        ix0, ix1 = int(w * 0.28), int(w * 0.72)
        iy0, iy1 = int(ph * 0.22), int(ph * 0.72)
        for yy in range(0, ph, samp):
            for x in range(0, w, samp):
                r, g, b = cp[x, yy]
                tot += 1
                luma = (r + g + b) / 3
                if abs(r - br) + abs(g - bg) + abs(b - bb) > 48:
                    fg += 1
                if luma < 48:
                    ink += 1
                if ix0 <= x < ix1 and iy0 <= yy < iy1:
                    luma_sum += luma
                    luma_sq += luma * luma
                    inner_n += 1
        fill = fg / tot if tot else 0.0
        aspect = ph / max(w, 1)
        inner_std = 0.0
        if inner_n:
            mu = luma_sum / inner_n
            inner_std = (max(0.0, luma_sq / inner_n - mu * mu)) ** 0.5
        if fill > 0.58:
            return -8.0 + fill
        if fill < 0.08:
            return -6.0
        if ink / tot > 0.09 and fill < 0.38:
            return -5.0  # 스펙·케어라벨 텍스트 칸
        fill_s = 1.0 - min(abs(fill - 0.28) / 0.28, 1.0)
        aspect_s = 1.0 - min(abs(aspect - 1.0) / 0.55, 1.0)
        struct_s = min(inner_std, 40.0) / 40.0
        early = 1.0 / (1.0 + index * 0.12)
        return (3.0 * fill_s + 2.2 * struct_s + aspect_s) * early

    best = max(range(len(cells)), key=lambda i: score(cells[i], i))
    x0, y0, x1, y1 = cells[best]
    if (x1 - x0) * (y1 - y0) >= w * h * 0.88:
        return img
    box = (x0, y0, x1, y1)
    print(f"[hero] detail grid → panel {box} of {w}x{h} ({len(cells)} cells)", flush=True)
    return img.crop(box)


def read_image_as_png_bytes(path: str, max_side: int = 1024) -> bytes:
    image = _pick_hero_panel(Image.open(path).convert("RGBA"))
    if max(image.size) > max_side:
        image.thumbnail((max_side, max_side))
    out = io.BytesIO()
    image.save(out, format="PNG")
    return out.getvalue()


def _vision_jpeg(image: Image.Image, max_side: int = 768) -> str:
    if max(image.size) > max_side:
        image.thumbnail((max_side, max_side))
    out = io.BytesIO()
    image.save(out, format="JPEG", quality=80)
    return "data:image/jpeg;base64," + base64.b64encode(out.getvalue()).decode("ascii")


def _classification_content(path: str, prompt: str, hint: str) -> list[dict]:
    with Image.open(path) as photo:
        image = _pick_hero_panel(photo.convert("RGB"))
    # 분류용 축소 전에 자른다. 확대 영역 밖의 발도 전체 사진에서 볼 수 있어야 한다.
    detail = shoe_completion.footwear_detail(image, hint)
    if detail is not None:
        prompt += shoe_completion.DUAL_VIEW_INSTRUCTIONS
    content = [{"type": "text", "text": prompt},
               {"type": "image_url", "image_url": {"url": _vision_jpeg(image)}}]
    if detail is not None:
        content.append({"type": "image_url", "image_url": {"url": _vision_jpeg(detail, 640)}})
    return content


# ---- 요금제 · 크레딧 ------------------------------------------------------------
# AI를 쓰는 작업마다 실측 원가가 다르다(아래 주석의 값은 이 저장소에서 직접 잰 것).
# 사용자에게는 '크레딧 N개'라는 한 가지 단위로만 보여주고, 무거운 작업일수록 많이 깎는다.
#
#   상품컷 URL 등록      분류 $0.0055 + 로컬 컷아웃 $0        → 1
#   사진 등록            분류 $0.0055 + AI 추출 $0.07~0.25    → 2
#   이미지 다시 만들기    위와 동일                            → 2
#   코디 추천 1회        gpt-4o $0.010 (여러 벌 한 번에)       → 1
#   AI 착장 이미지        gpt-image-2 high ~$0.35              → 10
#
# 크레딧당 원가는 가벼운 작업 $0.006, 무거운 작업 $0.05 수준이다. 요금은 '평균 사용'을
# 기준으로 잡았고(등록은 초반에 몰리고 그 뒤엔 추천 위주), 크레딧 상한이 손실의 뚜껑 역할을 한다.
CREDIT_COSTS = {
    "import_url": 1,
    "import_photo": 2,
    "replace_image": 2,
    "coordinate": 1,
    "model_look": 10,
}
# 크레딧을 받지 않는 작업 중 원가가 있는 것(바로 보기 전신 이미지)은 횟수만 막는다.
# 요금제에 넣으면 '카메라로 대보는 기능이 유료'처럼 보이는데, 실제로 그 기능은 기기에서
# 돌고 API를 부르지 않는다. 정상 사용은 한두 번이면 끝나므로 상한만 두면 충분하다.
MONTHLY_LIMITS = {
    "tryon_body": 2,
}
# 실패는 고객 월 한도에 넣지 않는다. 같은 날 반복 실패는 제품 버그이므로 일일로만 막는다.
DAILY_FAIL_LIMITS = {
    "tryon_body": 3,
}
CREDIT_LABELS = {
    "import_url": "URL·구매내역으로 옷 등록",
    "import_photo": "사진으로 옷 등록",
    "replace_image": "옷 사진 다시 만들기",
    "coordinate": "코디 추천",
    "model_look": "AI 착장 이미지",
}

# 요금제는 둘이면 충분하다. 세 단계로 나눠 봤자 실질 차이는 크레딧 수뿐이라
# 고르는 데 시간만 든다. 착장 이미지도 무료에서 쓸 수 있고, 장당 크레딧으로
# 막는다. 매달 주어지는 양만 요금제마다 다르다.
PLANS: dict[str, dict[str, Any]] = {
    "free": {
        "id": "free",
        "name": "무료",
        "price_krw": 0,
        "credits": 50,
        "model_look": True,
        "blurb": "가볍게 시작",
    },
    "pro": {
        "id": "pro",
        "name": "프로",
        "price_krw": 9900,
        "credits": 400,
        "model_look": True,
        "blurb": "넉넉하게 쓰기",
    },
    # 예전에 베이직을 쓰던 계정이 남아 있을 수 있어 정의만 유지한다(목록에는 안 보인다).
    "basic": {
        "id": "basic",
        "name": "베이직",
        "price_krw": 5900,
        "credits": 250,
        "model_look": False,
        "blurb": "",
        "hidden": True,
    },
}
DEFAULT_PLAN = "free"

# 테스트용 어드민. 이 계정만 잔액이 0이 되면 이번 달 지급분(50)을 다시 넣는다.
# 바로 보기 월 한도에 걸려도 횟수를 지우고 다시 만들 수 있다.
# 차감은 그대로 보여 주고, 막혀서 실험을 못 하는 일만 막는다.
ADMIN_CREDIT_EMAILS = frozenset({"jsharrykim@gmail.com"})


def plan_perks(plan: dict[str, Any]) -> list[str]:
    """요금제 카드에 쓸 문장. '크레딧 N개'만으로는 얼마인지 감이 안 오니,
    그 크레딧으로 실제로 뭘 몇 번 할 수 있는지로 바꿔 적는다."""
    credits = plan["credits"]
    photos = credits // CREDIT_COSTS["import_photo"]
    links = credits // CREDIT_COSTS["import_url"]
    coords = credits // CREDIT_COSTS["coordinate"]
    perks = [
        f"매달 {credits}크레딧",
        f"사진 {photos}벌 · 링크 {links}벌",
        f"코디 추천 {coords}번",
    ]
    if not plan.get("price_krw"):
        perks.append("광고 포함")
    else:
        perks.append("광고 없음")
    return perks


def _period_key(now: datetime | None = None) -> str:
    """크레딧이 초기화되는 주기(달). 달력은 KST."""
    kst = timezone(timedelta(hours=9))
    d = now or datetime.now(timezone.utc)
    if d.tzinfo is None:
        d = d.replace(tzinfo=timezone.utc)
    local = d.astimezone(kst)
    return f"{local.year:04d}-{local.month:02d}"


def _day_key(now: datetime | None = None) -> str:
    """KST 달력 날짜(YYYY-MM-DD). 실패 일일 한도에 쓴다."""
    kst = timezone(timedelta(hours=9))
    d = now or datetime.now(timezone.utc)
    if d.tzinfo is None:
        d = d.replace(tzinfo=timezone.utc)
    return d.astimezone(kst).date().isoformat()


def _day_start(day: str) -> str:
    kst = timezone(timedelta(hours=9))
    year, month, date = (int(x) for x in day.split("-"))
    return datetime(year, month, date, tzinfo=kst).isoformat()


def _period_end(period: str) -> str:
    kst = timezone(timedelta(hours=9))
    year, month = (int(x) for x in period.split("-"))
    nxt = datetime(year + (month // 12), (month % 12) + 1, 1, tzinfo=kst)
    return nxt.isoformat()


def _period_start(period: str) -> str:
    kst = timezone(timedelta(hours=9))
    year, month = (int(x) for x in period.split("-"))
    return datetime(year, month, 1, tzinfo=kst).isoformat()


def _ledger_rows(user_id: str, period: str | None = None) -> list[dict[str, Any]]:
    """이번 달 것만 필요하면 period를 넘겨 서버 쪽에서 걸러 받는다(원장이 쌓일수록 빨라진다)."""
    try:
        q = supabase_admin.table("credit_ledger").select("id,delta,reason,metadata,created_at").eq("user_id", user_id)
        if period:
            q = q.gte("created_at", _period_start(period))
        return q.order("created_at", desc=False).limit(5000).execute().data or []
    except Exception as exc:  # noqa: BLE001
        print(f"[billing] ledger read failed: {exc}", flush=True)
        return []


def _current_plan(user_id: str) -> str:
    """가장 최근 'plan' 기록 하나만 조회한다 — 전체 원장을 훑지 않는다."""
    try:
        rows = (
            supabase_admin.table("credit_ledger")
            .select("metadata")
            .eq("user_id", user_id)
            .eq("reason", "plan")
            .order("created_at", desc=True)
            .limit(1)
            .execute()
            .data
            or []
        )
        candidate = str((rows[0].get("metadata") or {}).get("plan") or "") if rows else ""
        return candidate if candidate in PLANS else DEFAULT_PLAN
    except Exception as exc:  # noqa: BLE001
        print(f"[billing] plan read failed: {exc}", flush=True)
        return DEFAULT_PLAN


def _is_admin_credit_email(email: str | None) -> bool:
    return (email or "").strip().lower() in ADMIN_CREDIT_EMAILS


def _profile_email(user_id: str) -> str:
    try:
        rows = (
            supabase_admin.table("profiles")
            .select("email")
            .eq("id", user_id)
            .limit(1)
            .execute()
            .data
            or []
        )
        return ((rows[0].get("email") if rows else None) or "").strip().lower()
    except Exception as exc:  # noqa: BLE001
        print(f"[billing] profile email failed: {exc}", flush=True)
        return ""


def _grant_window(rows: list[dict[str, Any]], period: str) -> tuple[int, list[dict[str, Any]]]:
    """가장 최근 grant 이후만 이번 잔액으로 본다. 어드민 재지급이 예전에 쓴 양을 분모에 쌓지 않게."""
    grants = [
        r for r in rows
        if r.get("reason") == "grant" and (r.get("metadata") or {}).get("period") == period
    ]
    if not grants:
        return 0, []
    latest = max(
        enumerate(grants),
        key=lambda ir: (str(ir[1].get("created_at") or ""), ir[0]),
    )[1]
    since = str(latest.get("created_at") or "")
    granted = int(latest.get("delta") or 0)
    used_rows = [
        r for r in rows
        if int(r.get("delta") or 0) < 0
        and (r.get("metadata") or {}).get("period") == period
        and (not since or str(r.get("created_at") or "") >= since)
    ]
    return granted, used_rows


def _insert_admin_topup(user_id: str, plan_id: str, period: str) -> dict[str, Any]:
    row = {
        "user_id": user_id,
        "delta": PLANS[plan_id]["credits"],
        "reason": "grant",
        "metadata": {"period": period, "plan": plan_id, "admin_topup": True},
        "created_at": now_iso(),
    }
    supabase_admin.table("credit_ledger").insert({
        "user_id": row["user_id"],
        "delta": row["delta"],
        "reason": row["reason"],
        "metadata": row["metadata"],
    }).execute()
    return row


def billing_state(user_id: str, email: str | None = None) -> dict[str, Any]:
    """이번 달 크레딧 상태. 달이 바뀌면 첫 조회 때 자동으로 새 크레딧을 넣는다."""
    period = _period_key()
    plan_id = _current_plan(user_id)
    plan = PLANS[plan_id]
    rows = _ledger_rows(user_id, period)

    grants = [
        r for r in rows
        if r.get("reason") == "grant" and (r.get("metadata") or {}).get("period") == period
    ]
    granted_sum = sum(int(r.get("delta") or 0) for r in grants)
    if granted_sum <= 0:
        # 이번 달 지급분이 없다 → 지금 넣는다(월초 배치 없이도 정확히 동작한다).
        try:
            stamp = now_iso()
            supabase_admin.table("credit_ledger").insert({
                "user_id": user_id,
                "delta": plan["credits"],
                "reason": "grant",
                "metadata": {"period": period, "plan": plan_id},
            }).execute()
            rows.append({
                "delta": plan["credits"], "reason": "grant",
                "metadata": {"period": period, "plan": plan_id},
                "created_at": stamp,
            })
        except Exception as exc:  # noqa: BLE001
            print(f"[billing] grant failed: {exc}", flush=True)
            rows.append({
                "delta": plan["credits"], "reason": "grant",
                "metadata": {"period": period, "plan": plan_id},
                "created_at": now_iso(),
            })
    else:
        # 요금제 크레딧이 바뀌면 이번 달(재지급이 아닌) 지급분을 맞춘다.
        # 어드민 재지급이 있으면 합이 50이 아니어도 예전 행을 건드리지 않는다.
        plain = [r for r in grants if not (r.get("metadata") or {}).get("admin_topup")]
        plain_sum = sum(int(r.get("delta") or 0) for r in plain)
        if len(plain) == 1 and plain_sum != plan["credits"] and plain[0].get("id"):
            try:
                supabase_admin.table("credit_ledger").update(
                    {"delta": plan["credits"]}
                ).eq("id", plain[0]["id"]).eq("user_id", user_id).execute()
                plain[0]["delta"] = plan["credits"]
            except Exception as exc:  # noqa: BLE001
                print(f"[billing] grant adjust failed: {exc}", flush=True)

    granted, used_rows = _grant_window(rows, period)
    if granted <= 0:
        granted = plan["credits"]
    used = -sum(int(r.get("delta") or 0) for r in used_rows)
    remaining = max(0, granted - used)
    if remaining <= 0 and used > 0:
        em = (email or "").strip().lower() or _profile_email(user_id)
        if _is_admin_credit_email(em):
            try:
                rows.append(_insert_admin_topup(user_id, plan_id, period))
                granted, used_rows = _grant_window(rows, period)
                used = -sum(int(r.get("delta") or 0) for r in used_rows)
                remaining = max(0, granted - used)
            except Exception as exc:  # noqa: BLE001
                print(f"[billing] admin topup failed: {exc}", flush=True)

    by_action: dict[str, dict[str, int]] = {}
    for r in used_rows:
        key = r.get("reason") or "etc"
        slot = by_action.setdefault(key, {"count": 0, "credits": 0})
        slot["count"] += 1
        slot["credits"] += -int(r.get("delta") or 0)
    return {
        "plan": plan_id,
        "planName": plan["name"],
        "priceKrw": plan["price_krw"],
        "modelLook": plan["model_look"],
        "granted": granted,
        "used": used,
        "remaining": remaining,
        "period": period,
        "resetsAt": _period_end(period),
        "byAction": [
            {"action": k, "label": CREDIT_LABELS.get(k, k), **v}
            for k, v in sorted(by_action.items(), key=lambda kv: -kv[1]["credits"])
        ],
    }


def monthly_count(user_id: str, action: str) -> int:
    """이번 달에 이 작업을 몇 번 했는지(크레딧이 0인 작업도 원장에 기록해 둔다)."""
    period = _period_key()
    return sum(
        1 for r in _ledger_rows(user_id, period)
        if r.get("reason") == action and (r.get("metadata") or {}).get("period") == period
    )


def _reset_free_action_usage(user_id: str, action: str) -> None:
    """이번 달 무료 횟수 기록을 지운다. 어드민 바로 보기 재시험용."""
    period = _period_key()
    try:
        ids = [
            r.get("id") for r in _ledger_rows(user_id, period)
            if r.get("id")
            and r.get("reason") == action
            and (r.get("metadata") or {}).get("period") == period
        ]
        for rid in ids:
            supabase_admin.table("credit_ledger").delete().eq("id", rid).execute()
    except Exception as exc:  # noqa: BLE001
        print(f"[billing] reset {action} failed: {exc}", flush=True)


def ensure_within_limit(user_id: str, action: str, email: str | None = None) -> None:
    """무료지만 원가가 있는 작업의 월 상한. 넘으면 막는다(어뷰징 차단용)."""
    limit = MONTHLY_LIMITS.get(action, 0)
    if not limit:
        return
    em = (email or "").strip().lower() or _profile_email(user_id)
    if action == "tryon_body" and _is_admin_credit_email(em):
        if monthly_count(user_id, action) >= limit:
            _reset_free_action_usage(user_id, action)
        return
    if monthly_count(user_id, action) >= limit:
        raise HTTPException(
            status_code=429,
            detail=(
                f"한 달에 {limit}번까지예요.\n"
                f"{_reset_day(billing_state(user_id))}부터 다시 만들 수 있어요."
            ),
        )


def note_usage(user_id: str, action: str, metadata: dict[str, Any] | None = None) -> None:
    """크레딧이 들지 않는 작업의 사용 기록. 상한 계산에만 쓴다."""
    try:
        supabase_admin.table("credit_ledger").insert({
            "user_id": user_id, "delta": 0, "reason": action,
            "metadata": {**(metadata or {}), "period": _period_key(), "free": True},
        }).execute()
    except Exception as exc:  # noqa: BLE001
        print(f"[billing] note failed ({action}): {exc}", flush=True)


def daily_fail_count(user_id: str, action: str) -> int:
    """오늘(KST) 이 작업이 몇 번 실패했는지."""
    day = _day_key()
    reason = f"{action}_fail"
    try:
        rows = (
            supabase_admin.table("credit_ledger")
            .select("id, metadata")
            .eq("user_id", user_id)
            .eq("reason", reason)
            .gte("created_at", _day_start(day))
            .limit(50)
            .execute()
            .data
            or []
        )
    except Exception as exc:  # noqa: BLE001
        print(f"[billing] daily fail read failed ({action}): {exc}", flush=True)
        return 0
    return sum(1 for r in rows if (r.get("metadata") or {}).get("day") == day)


def note_fail(user_id: str, action: str, metadata: dict[str, Any] | None = None) -> None:
    """실패만 따로 적는다. 월 성공 한도와 섞이지 않게 reason을 가른다."""
    try:
        supabase_admin.table("credit_ledger").insert({
            "user_id": user_id, "delta": 0, "reason": f"{action}_fail",
            "metadata": {**(metadata or {}), "day": _day_key(), "free": True},
        }).execute()
    except Exception as exc:  # noqa: BLE001
        print(f"[billing] fail note failed ({action}): {exc}", flush=True)


def ensure_within_daily_fail(user_id: str, action: str, email: str | None = None) -> None:
    """같은 날 실패가 반복되면 멈춘다. 고객 월 한도가 아니라 운영 감지용."""
    limit = DAILY_FAIL_LIMITS.get(action, 0)
    if not limit:
        return
    em = (email or "").strip().lower() or _profile_email(user_id)
    if action == "tryon_body" and _is_admin_credit_email(em):
        return
    if daily_fail_count(user_id, action) >= limit:
        raise HTTPException(
            status_code=429,
            detail="오늘은 더 시도하지 않아요.\n문제가 반복되면 알려 주세요.",
        )


def _reset_day(state: dict[str, Any]) -> str:
    """'9월 1일'처럼 언제 다시 채워지는지. 문구에 날짜가 있어야 기다릴지 결정할 수 있다."""
    try:
        d = datetime.fromisoformat(str(state.get("resetsAt")).replace("Z", "+00:00"))
        return f"{d.month}월 {d.day}일"
    except Exception:  # noqa: BLE001
        return "다음 달"


class CreditError(HTTPException):
    """크레딧이 모자랄 때. 프론트가 요금제 안내를 띄울 수 있게 상태를 함께 들고 다닌다."""

    def __init__(self, action: str, state: dict[str, Any], need: int | None = None):
        need = CREDIT_COSTS.get(action, 1) if need is None else need
        upgrade = "" if state.get("plan") != DEFAULT_PLAN else " 지금 이어서 쓰려면 프로로 바꾸면 돼요."
        super().__init__(
            status_code=402,
            detail=f"이번 달 크레딧을 다 썼어요. {_reset_day(state)}에 다시 채워져요.{upgrade}",
        )
        self.action = action
        self.state = state


def ensure_credits(user_id: str, action: str, email: str | None = None) -> dict[str, Any]:
    """작업 전에 잔액을 확인한다. 모자라면 402로 막는다(돈이 나가기 전에)."""
    need = CREDIT_COSTS.get(action, 1)
    state = billing_state(user_id, email=email)
    if state["remaining"] < need:
        em = (email or "").strip().lower() or _profile_email(user_id)
        if _is_admin_credit_email(em):
            try:
                _insert_admin_topup(user_id, state["plan"], state["period"])
                state = billing_state(user_id, email=em)
            except Exception as exc:  # noqa: BLE001
                print(f"[billing] admin topup failed: {exc}", flush=True)
        if state["remaining"] < need:
            raise CreditError(action, state, need)
    return state


def spend_credits(user_id: str, action: str, metadata: dict[str, Any] | None = None) -> None:
    """성공한 작업만 차감한다. 실패한 요청에까지 돈을 물리지 않는다.

    """
    need = CREDIT_COSTS.get(action, 1)
    if need <= 0:
        return
    try:
        supabase_admin.table("credit_ledger").insert({
            "user_id": user_id,
            "delta": -need,
            "reason": action,
            "metadata": {**(metadata or {}), "period": _period_key()},
        }).execute()
    except Exception as exc:  # noqa: BLE001
        # 기록에 실패해도 사용자 요청은 이미 성공했다. 막지 않는다(수익보다 신뢰).
        print(f"[billing] spend failed ({action}): {exc}", flush=True)


def plan_allows(user_id: str, feature: str) -> bool:
    state = billing_state(user_id)
    return bool(PLANS[state["plan"]].get(feature))


def credit_balance(user_id: str) -> int:
    rows = (
        supabase_admin.table("credit_ledger")
        .select("delta")
        .eq("user_id", user_id)
        .execute()
        .data
        or []
    )
    return DEFAULT_IMAGE_CREDITS + sum(int(row.get("delta") or 0) for row in rows)


def charge_credit(user_id: str, reason: str, metadata: dict[str, Any] | None = None) -> bool:
    # BM/유료화 전까지 크레딧 제한·차감 비활성. 나중에 다시 켤 때 아래 블록 복구.
    # if credit_balance(user_id) <= 0:
    #     return False
    # supabase_admin.table("credit_ledger").insert(
    #     {"user_id": user_id, "delta": -1, "reason": reason, "metadata": metadata or {}}
    # ).execute()
    return True


# 1M 토큰당 USD. gpt-image-1은 입력 텍스트·입력 이미지·출력 이미지 단가가 다르다.
_AI_PRICES = PRICES


def _usage_dict(usage: Any) -> dict[str, int] | None:
    return tokens_from_usage(usage_json(usage))


def _ai_cost_usd(model: str, tokens: dict[str, int]) -> float | None:
    return estimate_cost(model, tokens)


def log_ai_usage(
    user_id: str | None, feature: str, model: str, metadata: dict[str, Any], usage: Any = None
) -> None:
    """AI 호출 1건 기록. usage를 넘기면 실제 토큰 수와 비용까지 함께 남긴다.

    비용을 추산하려면 대시보드에서 호출 수 × 가정 단가를 곱해야 했는데, 이미지
    생성은 입력 이미지 토큰이 원본 크기와 input_fidelity에 따라 크게 달라져서
    추산 오차가 그대로 총액 오차가 됐다. 응답의 usage를 그대로 저장해 둔다.
    """
    payload: dict[str, Any] = {**metadata, "event_type": "diagnostic"}
    if usage is not None:
        tokens = _usage_dict(usage)
        payload.update(tokens=tokens, raw_usage=usage_json(usage), cost_usd=_ai_cost_usd(model, tokens))
    get_ledger().save({"id": str(uuid.uuid4()), "user_id": user_id, "feature": feature,
                       "model": model, "metadata": payload,
                       "created_at": datetime.now(timezone.utc).isoformat()})


_TIMING_EXTRA_OK = True


def _record_extraction_timing(
    user_id: str | None, source: str, item_count: int, duration_ms: float, details: dict[str, Any] | None = None
) -> None:
    """추출(사진·URL) 소요시간 기록 — 개수별 평균 산출용. 실패해도 요청은 계속."""
    ms = int(duration_ms)
    base = {"user_id": user_id, "source": source, "item_count": int(item_count), "duration_ms": ms}
    extra: dict[str, Any] = {}
    if details:
        extra = {
            "classify_ms": int(details.get("classify_ms") or 0),
            "extract_ms": int(details.get("extract_ms") or 0),
            "cache_hit": bool(details.get("cache_hit")),
            "policy": details.get("policy") or {},
        }
    # 확장 컬럼은 schema.sql에는 있지만 라이브 DB에 적용되지 않은 환경이 있다. 그 경우
    # insert가 통째로 실패해 소요시간이 아예 안 남았다. 한 번 실패하면 기본 컬럼만으로
    # 다시 넣고, 이후 호출은 시도하지 않는다 (마이그레이션 후엔 자동으로 다시 붙는다).
    global _TIMING_EXTRA_OK
    for payload in ([{**base, **extra}] if (extra and _TIMING_EXTRA_OK) else []) + [base]:
        try:
            supabase_admin.table("extraction_timings").insert(payload).execute()
            return
        except Exception as exc:  # noqa: BLE001
            if payload is base:
                print(f"[timing] record failed: {exc}", flush=True)
            else:
                _TIMING_EXTRA_OK = False
                print(f"[timing] 확장 컬럼 없음 → 기본 컬럼만 기록 ({exc})", flush=True)
    print(f"[timing] source={source} items={item_count} duration_ms={ms} ({ms / 1000:.1f}s)", flush=True)


def _record_recommendation_timing(
    user_id: str | None,
    pool_size: int,
    combo_count: int,
    duration_ms: float,
    details: dict[str, Any] | None = None,
) -> None:
    """코디 추천(live_coordinate) 소요시간 기록 — 옷장 크기별 평균 산출용. 실패해도 요청은 계속."""
    ms = int(duration_ms)
    try:
        supabase_admin.table("recommendation_timings").insert(
            {"user_id": user_id, "pool_size": int(pool_size), "combo_count": int(combo_count), "duration_ms": ms}
        ).execute()
    except Exception as exc:  # noqa: BLE001
        print(f"[timing] recommend record failed: {exc}", flush=True)
    extra = ""
    if details:
        extra = " " + " ".join(f"{k}={v}" for k, v in details.items())
    print(
        f"[timing] recommend pool={pool_size} combos={combo_count} duration_ms={ms} ({ms / 1000:.1f}s){extra}",
        flush=True,
    )


# 코디를 짤 때만 쓰는 숨은 속성. 사용자 화면에는 안 나오고, 추천 프롬프트와
# 규칙 기반 페어링(fallback)에서 쓴다. 이름에 '카고'가 없어도 카고면 카고로 다룬다.
_STYLE_IDS = (
    "dandy", "minimal", "casual", "office", "street", "chic", "sporty",
    "classic", "amekaji", "gorpcore", "hiphop", "y2k", "preppy",
    "blockcore", "bodyfit", "bizcasual", "girlish", "glam", "feminine",
)
_FITS = ("slim", "regular", "relaxed", "oversized", "wide", "crop", "skinny")
_PATTERNS = ("solid", "stripe", "check", "floral", "graphic", "logo", "camo", "dot", "other")
_MATERIALS = (
    "cotton", "denim", "linen", "wool", "knit", "leather", "nylon", "corduroy", "fleece", "blend",
)


def _pick(value: Any, allowed: tuple[str, ...]) -> str:
    v = str(value or "").strip().lower()
    return v if v in allowed else ""


def _clean_style_attrs(raw: Any) -> dict[str, Any]:
    """모델이 준 style 블록을 정해진 값으로만 남긴다. 없는 값은 비워 둔다."""
    if not isinstance(raw, dict):
        return {}
    out: dict[str, Any] = {}
    subtype = str(raw.get("subtype") or "").strip()[:30]
    if subtype:
        out["subtype"] = subtype
    for key, allowed in (("fit", _FITS), ("pattern", _PATTERNS), ("material", _MATERIALS)):
        picked = _pick(raw.get(key), allowed)
        if picked:
            out[key] = picked
    for key, allowed in (
        ("tone", ("warm", "cool", "neutral")),
        ("depth", ("light", "mid", "deep")),
        ("chroma", ("vivid", "muted")),
    ):
        picked = _pick(raw.get(key), allowed)
        if picked:
            out[key] = picked
    try:
        formality = int(raw.get("formality"))
        if 1 <= formality <= 5:
            out["formality"] = formality
    except (TypeError, ValueError):
        pass
    styles = [_pick(s, _STYLE_IDS) for s in (raw.get("styles") or [])]
    styles = [s for s in styles if s][:3]
    if styles:
        out["styles"] = styles
    details = [str(d).strip()[:24] for d in (raw.get("details") or []) if str(d).strip()]
    if details:
        out["details"] = details[:3]
    return out


def classify_item(path: str, extract_hint: str = "", user_id: str | None = None) -> dict[str, Any]:
    fallback = {
        "name": "새로 추가한 옷",
        "category": "top",
        "color": "neutral",
        "tags": [],
        "has_text_logo": False,
        "logo_text": "",
        "seasons": [],
        "other_items": [],
        # AI 없을 때만 통과. 테스트 모드라도 키가 있으면 아래에서 Vision으로 패션 여부를 본다.
        "is_fashion_item": True,
        "reject_code": "",
        "shot": "product",
        "angle": "front",
        "front_ok": True,
        "style": {},
    }
    # 컷아웃·이미지 생성은 AI_TEST_MODE에서 막지만, 패션 거절은 값싼 분류만으로도
    # 가능해야 한다. (바로 보기는 클라 FaceDetector로 거르고, 옷장은 여기가 게이트)
    if not text_client:
        return fallback
    hint = (extract_hint or "").strip()[:500]
    prompt = ""
    if hint:
        prompt += f"""사용자 지시(최우선·반드시 준수):
"{hint}"

위 지시에 해당하는 아이템 1개만 골라 분석하세요. 사람·팔·몸통·다른 옷·지시와 무관한 물건은 무시합니다.

"""
    prompt += """이미지의 패션 아이템을 분석하세요. JSON만 응답하세요.
형식:
{
  "is_fashion_item": true,
  "reject_code": "",
  "name": "한국어 이름",
  "category": "top|bottom|skirt|outer|dress|shoes|bag|hat|misc",
  "color": "대표 색상",
  "tags": ["키워드"],
  "has_text_logo": false,
  "logo_text": "",
  "seasons": ["spring|summer|autumn|winter 중 해당하는 것만, 1~2개"],
  "other_items": ["주 아이템 외에 함께 보이는 착용 아이템의 짧은 한국어 이름"],
  "shot": "product|worn|detail",
  "angle": "front|side|back|unclear",
  "front_ok": true,
  "style": {
    "subtype": "카고 팬츠 · 옥스퍼드 셔츠처럼 옷의 성격을 드러내는 짧은 종류명",
    "fit": "slim|regular|relaxed|oversized|wide|crop|skinny 중 하나",
    "pattern": "solid|stripe|check|floral|graphic|logo|camo|dot|other 중 하나",
    "material": "cotton|denim|linen|wool|knit|leather|nylon|corduroy|fleece|blend 중 하나",
    "tone": "warm|cool|neutral (원단 색의 웜/쿨)",
    "depth": "light|mid|deep (명도)",
    "chroma": "vivid|muted (채도)",
    "formality": 1,
    "styles": ["dandy|minimal|casual|office|street|chic|sporty|classic|amekaji|gorpcore|hiphop|y2k|preppy|blockcore|bodyfit|bizcasual|girlish|glam|feminine 중 이 옷이 실제로 잘 어울리는 무드만 1~3개"],
    "details": ["카고 포켓·와이드 실루엣처럼 코디에 영향을 주는 특징 0~3개"]
  }
}
패션 여부(최우선):
- is_fashion_item true: 상의·하의·원피스·아우터·신발·가방·모자·잡화 등 착용/소지 가능한 패션 아이템이 주 피사체.
  동물·캐릭터 프린트/자수가 옷·가방 등에 있어도 true (예: 고양이 그림 티셔츠).
- is_fashion_item false: 살아 있는 동물, 동물 콜라주/스티커/무드보드, 풍경, 음식, 밈/스크린샷,
  옷 상품컷이 아닌 셀카, 가구·전자기기, 텍스트·낙서가 많은 그래픽 등.
  애매하면 false. 옷이 분명히 주 피사체일 때만 true.
- reject_code: is_fashion_item이 false일 때만 "not_fashion" 또는 "unclear". true면 "".
  not_fashion = 패션이 아님. unclear = 아이템이 너무 작거나 가려져 무엇인지 알기 어려움.
규칙:
- 여러 아이템이 함께 보이면(착용컷 등) '주 아이템' 하나를 기준으로 name/category/color를 정한다.
  주 아이템 = 사진에서 차지하는 면적이 가장 크고 프레이밍의 중심인 것.
  예: 상반신이 프레임에서 잘리고 바지가 화면 대부분이면 주 아이템은 바지 (신발·상의가 아님).
- other_items: 주 아이템 외에 부분적으로라도 보이는 착용 아이템 전부 (예: ["화이트 셔츠", "블랙 부츠"]). 없으면 [].
- color: 패션 음차만 사용 (블랙, 화이트, 그레이, 네이비, 블루, 베이지…). 검정/회색/흰색/남색 같은 일상어·영어(Black) 금지.
- category: 치마·스커트류는 반드시 skirt(하의 bottom과 구분). 원피스·드레스는 dress.
  가방(백팩·크로스백·클러치 등)은 반드시 bag. 모자(캡·버킷햇·비니 등)는 반드시 hat.
  벨트·시계·주얼리·스카프·장갑·양말·선글라스 등 나머지 소품은 misc.
  신발·슬리퍼·쪼리·스니커·샌들이면 반드시 shoes.
- 신발이 한 쌍으로 찍혀 있어도 아이템은 1개(신발 카테고리)로 본다. name에는 보이는 색·소재·제품명만 쓴다.
- has_text_logo: 가슴·등·소매 등 원단 겉면에 읽을 수 있는 브랜드명·슬로건(글자 3자 이상)이 크게 인쇄·자수된 경우만 true.
  false로 둘 것: 안쪽 목·허리의 브랜드 라벨/택, 작은 모노그램/이니셜 1~2자, 케어라벨·사이즈택, 추상 마크(글자 없음), 가격표·워터마크·UI, 애매하면 false.
- logo_text: has_text_logo가 true일 때만 원문 철자 (예: "IAB STUDIO"). 아니면 "".
- seasons: 원단 두께·소재·기장·보온성으로 판단. 반팔/린넨/메시 → summer. 니트/코듀로이/기모 → winter.
  쪼리·슬리퍼·샌들·슬라이드·플립플랍은 summer만. 얇은 셔츠·가디건처럼 여러 계절에 걸치면 2개까지. 판단하기 애매하면 빈 배열 [].
- is_fashion_item이 false여도 JSON 형식은 유지하되 name은 짧은 설명(예: "고양이 사진"), category는 misc.
촬영 형태(원본에서 옷의 경계를 분리하는 데 쓰인다):
- shot: product = 사람 없이 옷만 있는 상품컷·플랫레이. worn = 사람이 입거나 들고 있음(마네킹 포함).
  detail = 원단·디테일 부분 확대라 아이템 전체 형태가 안 보임.
- 신발을 신은 사진도 worn이다. style.subtype에는 앞코·여밈·목 높이로 구별할 수 있는 종류를 적는다(페니 로퍼, 처카 부츠 등). 불확실하면 상위 종류만 쓴다.
- angle: 주 아이템을 보는 방향. shot이 product이면 앞판이 보이면 front.
  살짝 기울거나 좌우가 조금 비대칭인 상품컷도 front다. 완전히 옆모습일 때만 side.
  front = 앞판이 보이고 아이템 전체 실루엣이 드러남.
  side = 측면 프로파일(한쪽 소매만, 옆선이 실루엣, 앞판이 거의 안 보임) 또는 착장 3/4 사선.
  back = 뒷면(등판·뒤포켓 위주). unclear = 접혀 있거나 가려져 방향 판단 불가.
- front_ok: 사진에서 이 아이템의 주요 형태와 경계를 구별할 수 있는지.
  true: 아이템 전체 실루엣과 색·패턴·주요 디테일이 충분히 보인다 (측면·착장이어도 형태가 파악되면 true).
  false: 심하게 가려짐·잘림, 너무 어둡거나 흐림, 부분 확대뿐, 겹쳐 접혀 형태 불명 — 정면 모습을 지어내야 하는 수준.
스타일 속성(style) — 사용자에게 보이지 않고 코디를 짤 때만 쓰는 값이다. 이름에 안 적혀 있어도 이미지로 판단해서 채운다:
- subtype: 이름이 '팬츠'뿐이어도 카고 포켓이 보이면 "카고 팬츠", 주름·센터프레스면 "슬랙스"처럼 성격을 적는다.
- fit: 실루엣 기준. 통이 넓으면 wide, 품이 크면 oversized, 기장이 짧으면 crop.
- formality: 1~5 정수. 1 = 운동복·트레이닝, 2 = 데일리 캐주얼, 3 = 스마트 캐주얼, 4 = 오피스, 5 = 정장·예식.
- tone/depth/chroma: 퍼스널 컬러 매칭에 쓴다. 아이보리·카멜·올리브는 warm, 애쉬·네이비·버건디는 cool, 블랙·화이트·그레이는 neutral.
- styles: 그 옷이 실제로 어울리는 무드만. 애매하면 1개만.
- details: 코디 판단에 영향을 주는 것만 (예: "카고 포켓", "크롭 기장", "광택 소재"). 없으면 [].
"""
    try:
        content = _classification_content(path, prompt, hint)
        response = call_ai(user_id, "classify", _vision_client().chat.completions.create,
            metadata={"hint": bool(extract_hint), "footwear_detail": len(content) == 3},
            provider=TEXT_PROVIDER, model=CLASSIFY_MODEL,
            messages=[
                {
                    "role": "user",
                    "content": content,
                }
            ],
            response_format={"type": "json_object"},
            temperature=0.2,
        )
        data = json.loads(response.choices[0].message.content or "{}")
        if data.get("category") not in CATEGORY_KO:
            data["category"] = fallback["category"]
        data["logo_text"] = str(data.get("logo_text") or "").strip()[:80]
        data["has_text_logo"] = _significant_garment_logo(
            bool(data.get("has_text_logo")), data["logo_text"]
        )
        if not data["has_text_logo"]:
            data["logo_text"] = ""
        data["seasons"] = _clean_seasons(data.get("seasons"))
        shot = str(data.get("shot") or "").strip().lower()
        data["shot"] = shot if shot in ("product", "worn", "detail") else "product"
        angle = str(data.get("angle") or "").strip().lower()
        data["angle"] = angle if angle in ("front", "side", "back", "unclear") else "front"
        raw_front = data.get("front_ok", True)
        data["front_ok"] = (
            raw_front.strip().lower() in ("1", "true", "yes", "y")
            if isinstance(raw_front, str) else bool(raw_front)
        )
        data["style"] = _clean_style_attrs(data.get("style"))
        raw_others = data.get("other_items") if isinstance(data.get("other_items"), list) else []
        data["other_items"] = [str(o).strip()[:40] for o in raw_others if str(o).strip()][:6]
        raw_fashion = data.get("is_fashion_item", True)
        if isinstance(raw_fashion, str):
            data["is_fashion_item"] = raw_fashion.strip().lower() in ("1", "true", "yes", "y")
        else:
            data["is_fashion_item"] = bool(raw_fashion)
        code = str(data.get("reject_code") or "").strip()
        if data["is_fashion_item"]:
            data["reject_code"] = ""
        elif code not in ("not_fashion", "unclear"):
            data["reject_code"] = "not_fashion"
        else:
            data["reject_code"] = code
        return {**fallback, **data}
    except Exception:
        return fallback


_FASHION_REJECT_MSG = {
    "not_fashion": "옷이 잘 보이는 사진으로 올려 주세요.",
    "unclear": "어떤 옷인지 알아보기 어려워요. 옷이 크게 나온 사진으로 다시 올려 주세요.",
    "no_front": "옷 앞모습이 잘 보이는 사진으로 올려 주세요. 지금 사진은 가려지거나 일부만 보여요.",
}


def require_fashion_item(meta: dict[str, Any]) -> None:
    """컷아웃 전에 거절할 이미지를 걸러낸다. 사용자 문구는 서버 고정.

    비패션 외에, '정면 상품컷을 만들 수 없는 원본'도 여기서 막는다. 이미지 생성은
    한 장에 수십 초와 실제 비용이 들기 때문에, 앞모습을 지어내야 하는 수준의
    사진이면 값싼 분류 단계에서 되돌리는 편이 낫다.
    """
    if not meta.get("is_fashion_item", True):
        code = str(meta.get("reject_code") or "not_fashion")
        raise HTTPException(
            status_code=422,
            detail=_FASHION_REJECT_MSG.get(code) or _FASHION_REJECT_MSG["not_fashion"],
        )
    if not meta.get("front_ok", True):
        raise HTTPException(status_code=422, detail=_FASHION_REJECT_MSG["no_front"])


def _significant_garment_logo(has_text_logo: bool, logo_text: str) -> bool:
    """gpt-image-2가 필요한 실질 텍스트 로고만 통과. 애매·미세 텍스트는 제외."""
    if not has_text_logo:
        return False
    chars = re.sub(r"[^A-Za-z0-9가-힣]", "", logo_text or "")
    return len(chars) >= 3


# 스튜디오/순백 판으로 보이는 밝은 배경 → 투명 처리 (코디 합성 시 카드처럼 안 보이게)
_STUDIO_BG = (243, 243, 241)  # #F3F3F1 — 이전에 굽던 연회색도 제거 대상
_RIM_DEPTH = 7  # 스튜디오 컷 경계 띠를 연속 알파로 되찾는 최대 깊이(px)
_ALPHA_RAMP = 110  # 알파 재임계 램프 폭 — 좁으면 계단이 남고, 넓으면 테두리가 번진다
_BLEED_DEPTH = 8  # 리샘플 보간 커널이 닿는 범위를 덮을 만큼 원단 색을 투명 쪽으로 번지게
_BG_NORM_VERSION = "cutout_v11"  # v11: 레터박스 트리밍 + 불투명 결과도 스튜디오 컷아웃
_EXTRACTION_PROFILE = "extract_v19"  # 착장 신발은 한 쌍의 상품컷으로 재구성한다.
_FRINGE_MAX_STEPS = 16  # 어두운 옷 실루엣의 판색 혼합대를 배경으로 흡수하는 최대 깊이(px)

# 추출 컷 정규화 캔버스: 경로·모델마다 여백이 제각각이라 카드 크기가 들쭉날쭉해지는 것 방지.
# 값 = 정사각 캔버스에서 아이템의 긴 변이 차지하는 비율 (같은 카테고리 = 같은 체감 크기)
#
# 주의: 이 값은 옷장 카드가 꽉 차 보이게 맞춘 것이라 실제 옷 크기와는 무관하다
# (그래서 셔츠와 청바지가 캔버스에서 같은 높이로 그려진다). 코디 합성은
# frontend/src/proto/05-screens-cde.jsx의 LOOK_SLOT에서 이 비율을 되돌린 뒤
# 실제 크기로 다시 잡는다. 여기를 고치면 저쪽 size도 같이 맞춰야 한다.
_CANVAS_SIZE = 1024
_CATEGORY_FILL = {
    "top": 0.90,
    "outer": 0.90,
    "dress": 0.9,
    "bottom": 0.9,
    "skirt": 0.8,
    "shoes": 0.62,
    "bag": 0.74,
    "hat": 0.56,
    "misc": 0.66,
    "accessory": 0.66,  # 레거시 키
}


def normalize_product_canvas(png_bytes: bytes, category: str | None, *, trim_ringing: bool = False) -> bytes:
    """추출 컷을 알파 bbox로 트리밍한 뒤 카테고리 비율로 정사각 캔버스에 중앙 배치.

    AI가 작게 그려준 컷은 확대(LANCZOS)까지 해서 채우므로, 어떤 추출 경로를
    타든 같은 카테고리는 옷장 카드·코디 합성에서 같은 크기로 보인다.
    """
    try:
        img = Image.open(io.BytesIO(png_bytes)).convert("RGBA")
        # AI 투명 PNG의 가장자리 알파 노이즈/그림자는 본체 크기에 포함하지 않는다.
        # 같은 셔츠가 경로마다 작아지는 문제를 막기 위해 보이는 본체(알파≥64)만 쓴다.
        bbox = img.getchannel("A").point(lambda a: 255 if a >= 64 else 0).getbbox()
        if bbox:
            pad = 8  # 아래 bleed가 살아남도록 여백을 두고 자른다
            img = img.crop((
                max(0, bbox[0] - pad), max(0, bbox[1] - pad),
                min(img.width, bbox[2] + pad), min(img.height, bbox[3] + pad),
            ))
        # 리샘플 전에 투명 영역 RGB를 원단 색으로 채운다 — 안 하면 LANCZOS가
        # 알파를 무시하고 RGB를 섞어 실루엣 주변에 테두리를 만든다.
        _bleed_edge_colors(img, _BLEED_DEPTH)
        fill = _CATEGORY_FILL.get((category or "").strip(), 0.8)
        target = int(_CANVAS_SIZE * fill)
        w, h = img.size
        scale = target / max(w, h)
        nw, nh = max(1, round(w * scale)), max(1, round(h * scale))
        img = img.resize((nw, nh), Image.LANCZOS)
        if trim_ringing and scale > 1:
            # 확대 보간 뒤 투명부에 남은 약한 링잉만 정리한다. 본체 색과 윤곽은 유지한다.
            img.paste((0, 0, 0, 0), mask=img.getchannel("A").point(lambda a: 255 if a < 10 else 0))
        canvas = Image.new("RGBA", (_CANVAS_SIZE, _CANVAS_SIZE), (0, 0, 0, 0))
        # 마스크를 주면 안 된다: PIL의 masked paste는 RGB와 알파를 캔버스(투명 검정)와
        # 섞어서, 반투명 가장자리 RGB를 검정 쪽으로 끌어내리고 알파는 a²/255로 만든다.
        # 빈 캔버스의 겹치지 않는 자리에 넣는 것이므로 RGBA를 그대로 복사하면 된다.
        canvas.paste(img, ((_CANVAS_SIZE - nw) // 2, (_CANVAS_SIZE - nh) // 2))
        buf = io.BytesIO()
        canvas.save(buf, format="PNG")
        return buf.getvalue()
    except Exception:
        return png_bytes


def make_transparent_cutout(png_bytes: bytes, *, aggressive: bool = False) -> bytes:
    """가장자리에서 이어진 순백·연회색 스튜디오 배경을 투명으로 바꿔 옷만 남김.

    gpt-image-2 등이 불투명 흰 판을 남기는 경우가 있어, aggressive=True면 임계를 더 낮춤.

    흰/오프화이트 옷은 원단 밝기가 배경과 거의 같아서(픽셀 값이 실제로 겹침) 색상만으로는
    옷과 배경을 구분할 방법이 없다 — 그대로 두면 플러드필이 가장자리에서 옷 안쪽까지 그대로
    뚫고 들어가 옷을 거의 다 지워버린다. 그래서 가장자리 기준 진입 깊이(BFS hop)에
    상한(max_depth)을 둬서, 실제 스튜디오 배경 여백보다는 넓지만 옷 내부까지는 못 뚫도록
    막는다. 그 상한 경계에서 생기는 계단(zigzag) 모양은 알파 채널에 약한 미디언 필터로 다듬는다.
    """
    img = Image.open(io.BytesIO(png_bytes)).convert("RGBA")
    w, h = img.size
    if w < 2 or h < 2:
        buf = io.BytesIO()
        img.save(buf, format="PNG")
        return buf.getvalue()
    px = img.load()
    visited = [[False] * w for _ in range(h)]
    q: deque[tuple[int, int, int]] = deque()
    white_floor = 235 if aggressive else 242
    gray_floor = 200 if aggressive else 218
    chroma_max = 18 if aggressive else 14
    # 가장자리에서 이 깊이(픽셀 hop)보다 더 들어가면 배경이 아니라 옷 내부로 본다.
    max_depth = int(min(w, h) * (0.34 if aggressive else 0.30))

    def is_plate(x: int, y: int) -> bool:
        r, g, b, a = px[x, y]
        if a < 18:
            return True
        # 순백·거의 흰색 (image-2 불투명 흰 판)
        if r >= white_floor and g >= white_floor and b >= white_floor:
            return True
        # 밝고 채도 낮은 스튜디오 그레이/아이보리 판
        mx, mn = max(r, g, b), min(r, g, b)
        if mn >= gray_floor and (mx - mn) <= chroma_max:
            return True
        if mn >= 228 and (mx - mn) <= 24:
            return True
        return (
            abs(r - _STUDIO_BG[0]) <= 16
            and abs(g - _STUDIO_BG[1]) <= 16
            and abs(b - _STUDIO_BG[2]) <= 16
        )

    # 테두리 전체를 시드로 — 모서리만이면 얇은 테두리에 막힐 수 있음
    seeds: list[tuple[int, int]] = []
    for x in range(0, w, max(1, w // 64)):
        seeds.append((x, 0))
        seeds.append((x, h - 1))
    for y in range(0, h, max(1, h // 64)):
        seeds.append((0, y))
        seeds.append((w - 1, y))
    for x, y in seeds:
        if 0 <= x < w and 0 <= y < h and is_plate(x, y) and not visited[y][x]:
            visited[y][x] = True
            q.append((x, y, 0))
    while q:
        x, y, depth = q.popleft()
        r, g, b, _a = px[x, y]
        px[x, y] = (r, g, b, 0)
        if depth >= max_depth:
            continue
        for nx, ny in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
            if 0 <= nx < w and 0 <= ny < h and not visited[ny][nx] and is_plate(nx, ny):
                visited[ny][nx] = True
                q.append((nx, ny, depth + 1))
    # max_depth 경계에서 생기는 계단 모양을 완화 (실제 옷 윤곽선은 거의 안 건드림)
    img.putalpha(img.getchannel("A").filter(ImageFilter.MedianFilter(size=7)))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def _edge_plate_ratio(png_bytes: bytes) -> float:
    """가장자리 픽셀 중 불투명 흰/회색 판 비율. 컷아웃 실패 감지용."""
    img = Image.open(io.BytesIO(png_bytes)).convert("RGBA")
    w, h = img.size
    px = img.load()
    samples: list[tuple[int, int]] = []
    step = max(1, min(w, h) // 40)
    for x in range(0, w, step):
        samples.append((x, 0))
        samples.append((x, h - 1))
    for y in range(0, h, step):
        samples.append((0, y))
        samples.append((w - 1, y))
    if not samples:
        return 0.0
    hits = 0
    for x, y in samples:
        r, g, b, a = px[x, y]
        if a < 18:
            continue
        if r >= 235 and g >= 235 and b >= 235:
            hits += 1
            continue
        mx, mn = max(r, g, b), min(r, g, b)
        if mn >= 200 and (mx - mn) <= 18:
            hits += 1
    return hits / len(samples)


# 알파 스무딩 반경(px, 1024~1536 기준). 의류는 2~4px 구조가 없어 넉넉히 뭉갤 수
# 있지만, 시계 브레이슬릿 링크 틈·안경 다리·샌들 스트랩처럼 얇은 구조는 그 반경에
# 지워진다. 그래서 얇은 디테일이 몰려 있는 카테고리는 약하게만 건다.
_ALPHA_SMOOTH_STRONG = frozenset({"top", "outer", "dress", "bottom", "skirt"})
# 가방·신발·모자는 옷보다 윤곽이 작고 곡선이 많아 계단이 더 눈에 띈다. 옷만큼 뭉개면
# 버클·끈 같은 얇은 디테일이 뭉치므로 중간 세기로 둔다.
_ALPHA_SMOOTH_MID = frozenset({"shoes", "bag", "hat", "misc", "accessory"})
# 안경 등 가는 소품은 기존 렌즈와 그림자 처리를 유지한다.
_STUDIO_EDGE_CATEGORIES = _ALPHA_SMOOTH_STRONG | {"shoes", "bag", "hat"}
_STUDIO_EDGE_REV = 1


def _polish_cutout_alpha(png_bytes: bytes, category: str | None = None) -> bytes:
    """컷아웃 알파의 계단을 다듬고 반투명 테두리의 배경색 오염을 없앤다.

    OpenAI가 background="transparent"로 준 알파는 사실상 이진이다(실측: 반투명
    픽셀 0.5%, a=11에서 a=241로 한 픽셀에 점프). 안티에일리어싱이 없는데다 윤곽
    자체가 여러 픽셀짜리 계단으로 그려져서, 옷장 카드나 확대 보기에서 실루엣이
    블록처럼 깨져 보인다. 게다가 그 경계 픽셀은 배경 회색을 그대로 물고 있다.

    계단은 1픽셀짜리가 아니라 서브픽셀 블러나 미디언으로는 안 없어진다. 알파를
    한 번 뭉갠 뒤(GaussianBlur) 128 근처에서 완만한 램프로 다시 세우면
    (soft re-threshold) 블러 반경보다 작은 계단은 사라지고 실루엣과 bbox는 그대로
    남으면서 1~2px 안티에일리어싱이 생긴다. 새로 반투명이 된 픽셀의 색은 안쪽
    불투명 색을 퍼뜨려 덮는다 — 원단 픽셀 자체는 건드리지 않는다.
    """
    try:
        img = Image.open(io.BytesIO(png_bytes)).convert("RGBA")
    except Exception:
        return png_bytes
    alpha = img.getchannel("A")
    if not alpha.getbbox():
        return png_bytes
    w, h = img.size
    cat = (category or "").strip()
    ceiling = 2.4 if cat in _ALPHA_SMOOTH_STRONG else (1.6 if cat in _ALPHA_SMOOTH_MID else 1.0)
    radius = max(1.0, min(ceiling, min(w, h) / 450.0))
    lo, hi = 128 - _ALPHA_RAMP // 2, 128 + _ALPHA_RAMP // 2
    alpha = alpha.filter(ImageFilter.GaussianBlur(radius)).point(
        lambda v: 0 if v <= lo else (255 if v >= hi else int((v - lo) * 255 / (hi - lo)))
    )
    img.putalpha(alpha)
    rim_mask = alpha.point(lambda v: 255 if 0 < v < 250 else 0).tobytes()
    rim = [(i % w, i // w) for i, v in enumerate(rim_mask) if v]
    if rim:
        _repair_rim_colors(img.load(), rim, w, h)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def finalize_cutout(
    png_bytes: bytes,
    *,
    already_transparent: bool = False,
    protect_light_garment: bool = False,
    category: str | None = None,
) -> bytes:
    """1차 컷아웃 후 가장자리에 흰 판이 남으면 더 강하게 한 번 더.

    already_transparent=True는 OpenAI images.edit에 background="transparent"로
    요청해 AI가 이미 알파를 만든 결과라는 뜻. 우리 쪽 색상 기반 플러드필은 흰/
    오프화이트 원단을 배경으로 오인해 옷 자체를 지워버릴 수 있어서(원단과 배경
    밝기가 겹쳐 색으로는 구분이 안 되는 경우), AI가 만든 가장자리가 이미
    깨끗하면 우리가 다시 손대지 않고 그대로 믿는다. gpt-image-2 등이 가끔
    남기는 불투명 판이 실제로 있을 때만(에지에 판이 남아 있을 때만) 복구한다.
    """
    if already_transparent and (protect_light_garment or _edge_plate_ratio(png_bytes) < 0.12):
        print("[cutout] already clean (AI transparent bg) — skip flood-fill repair", flush=True)
        # 플러드필은 건너뛰더라도 알파 경계는 다듬는다 — AI 알파는 이진이라
        # 그대로 두면 확대 단계에서 계단이 그대로 커진다.
        return _polish_cutout_alpha(png_bytes, category)
    # 불투명 결과(예: 투명 배경을 지원하지 않는 모델)는 스튜디오 컷아웃을 먼저 쓴다.
    # 생성된 배경은 균일한 판이라 이 경로가 잘 맞고, 갇힌 배경(밑단 그림자 등)도 지운다.
    try:
        studio = _studio_cutout_from_image(
            _trim_letterbox(Image.open(io.BytesIO(png_bytes)).convert("RGBA")),
            # 밝은 원단은 판과 구분이 안 돼 넓히면 옷이 지워진다. 그 외에는 AI가 깔아 둔
            # 옅은 그림자까지 배경으로 본다.
            tol_boost=0 if protect_light_garment else 16,
            light_on_gray=protect_light_garment,
            trousers=category == "bottom",
        )
    except Exception:  # noqa: BLE001
        studio = None
    if studio:
        print("[cutout] opaque result → studio cutout", flush=True)
        return studio
    out = make_transparent_cutout(png_bytes, aggressive=False)
    if _edge_plate_ratio(out) >= 0.12:
        out = make_transparent_cutout(out, aggressive=True)
    return _polish_cutout_alpha(out, category)


def local_product_cutout(path: str, category: str | None = None) -> bytes | None:
    """AI 추출 실패 시에도 원본 스튜디오 배경을 걷어 카드 톤을 맞춤."""
    try:
        return finalize_cutout(read_image_as_png_bytes(path), category=category)
    except Exception:
        return None


def _line_stats(rgb: Image.Image, index: int, horizontal: bool) -> tuple[tuple[int, int, int], int]:
    """한 줄(행 또는 열)의 대표색과 색 퍼짐 폭."""
    w, h = rgb.size
    box = (0, index, w, index + 1) if horizontal else (index, 0, index + 1, h)
    line = rgb.crop(box)
    ext = line.getextrema()
    mid = tuple((lo + hi) // 2 for lo, hi in ext)
    spread = max(hi - lo for lo, hi in ext)
    return mid, spread  # type: ignore[return-value]


def _trim_letterbox(img: Image.Image) -> Image.Image:
    """사진 가장자리에 붙은 균일한 띠(검은 레터박스·색 패딩)를 잘라낸다.

    쇼핑몰 상품컷을 그대로 저장하면 위아래에 검은 띠가 붙어 있는 경우가 많다.
    그 띠 때문에 '테두리가 균일한 스튜디오 판인가' 판정이 실패해서, 배경만 지우면
    되는 상품컷이 AI 재생성 경로로 넘어갔다. 로고·글자가 있는 옷일수록 손해가 크다
    (다시 그리면 글자가 바뀔 수 있다). 띠만 걷어내고 판정을 다시 받게 한다.
    """
    rgb = img.convert("RGB")
    w, h = rgb.size
    if w < 32 or h < 32:
        return img

    def scan(horizontal: bool, from_end: bool) -> int:
        total = h if horizontal else w
        first = total - 1 if from_end else 0
        edge_color, edge_spread = _line_stats(rgb, first, horizontal)
        if edge_spread > 8:
            return 0                                  # 가장자리가 이미 균일하지 않다
        limit = int(total * 0.4)
        step = -1 if from_end else 1
        k = 0
        idx = first
        while 0 <= idx < total and k < limit:
            color, spread = _line_stats(rgb, idx, horizontal)
            if spread > 8 or max(abs(color[c] - edge_color[c]) for c in range(3)) > 8:
                break
            k += 1
            idx += step
        if k == 0 or k >= limit:
            return 0                                  # 전체가 같은 판이면 띠가 아니다
        if not (0 <= idx < total):
            return 0
        inner, inner_spread = _line_stats(rgb, idx, horizontal)
        # 띠가 끝난 자리도 균일해야 진짜 레터박스다. 단색 판 위에 옷이 놓인 사진은
        # 이 자리에서 옷이 걸려 색이 섞이므로(퍼짐 큼) 자르지 않는다 — 판 여백을
        # 잘라내면 테두리 판정이 옷에 걸려 오히려 스튜디오 경로를 잃는다.
        if inner_spread > 8:
            return 0
        if max(abs(inner[c] - edge_color[c]) for c in range(3)) <= 24:
            return 0                                  # 안쪽과 색이 비슷하면 띠가 아니다
        return k

    top = scan(True, False)
    bottom = scan(True, True)
    left = scan(False, False)
    right = scan(False, True)
    if not (top or bottom or left or right):
        return img
    box = (left, top, w - right, h - bottom)
    if box[2] - box[0] < w * 0.4 or box[3] - box[1] < h * 0.4:
        return img
    print(f"[cutout] letterbox trimmed t={top} b={bottom} l={left} r={right}", flush=True)
    return img.crop(box)


def _open_source_image(path: str) -> Image.Image:
    """컷아웃·판정용으로 원본을 열고 레터박스 띠를 걷어낸다."""
    return _trim_letterbox(Image.open(io.BytesIO(read_image_as_png_bytes(path))).convert("RGBA"))


def _border_bg_stats(
    img: Image.Image, *, light_on_gray: bool = False, generated: bool = False,
) -> tuple[bool, tuple[int, int, int], float]:
    """테두리 픽셀 분석: (스튜디오 판으로 볼 수 있는지, 대표 배경색, 국소 편차 p90).

    예전 판정은 테두리 샘플의 97%가 중앙값 ±10 안에 들 것을 요구했다. 실제
    상품 촬영본은 거의 항상 옅은 비네팅이나 위아래 그라데이션이 있어서 이 조건에
    걸려 탈락했고, 그러면 AI 재생성 경로로 넘어가 원단 잔주름·질감이 뭉개진
    그림이 나왔다. 스튜디오 판에서 중요한 건 '완전히 균일한가'가 아니라
    '매끄러운가' — 옆 샘플과의 차이가 작으면 그라데이션이 있어도 판이다.
    """
    rgb = img.convert("RGB")
    w, h = rgb.size
    px = rgb.load()
    samples: list[tuple[int, int, int]] = []
    step = max(1, min(w, h) // 80)
    for x in range(0, w, step):
        samples.append(px[x, 0])
        samples.append(px[x, h - 1])
    for y in range(0, h, step):
        samples.append(px[0, y])
        samples.append(px[w - 1, y])
    if generated and light_on_gray:
        # 생성한 회색 판은 위아래 밝기가 다를 수 있다. 같은 변의 인접 픽셀끼리 비교한다.
        split = 2 * len(range(0, w, step))
        top, bottom = samples[:split:2], samples[1:split:2]
        left, right = samples[split::2], samples[split + 1::2]
        samples = top + right + bottom[::-1] + left[::-1] + top[:1]
    n = len(samples)
    med = tuple(sorted(s[i] for s in samples)[n // 2] for i in range(3))
    # 국소 편차: 인접 샘플 간 변화량. 그라데이션은 통과, 옷·소품이 테두리에
    # 걸쳐 있으면 큰 점프가 생겨 탈락한다.
    steps = sorted(
        max(abs(samples[i][c] - samples[i - 1][c]) for c in range(3)) for i in range(1, n)
    )
    local = float(steps[int((n - 1) * 0.9)])
    smooth = local <= 8 and steps[-1] <= 42
    # 밝은 판만 대상 (어두운 배경은 옷과 구분이 어려워 AI 경로 유지)
    bright = min(med) >= 216 and (max(med) - min(med)) <= 20
    # 흰 원단용으로 생성된 무채색 판만 허용한다. 원본 사진의 판정 기준은 유지한다.
    # samples는 맞은편 변을 번갈아 담으므로 완만한 좌우 명도차도 local에 포함된다.
    neutral_gray = (
        light_on_gray and 140 <= min(med) < 216 and max(med) - min(med) <= 8
        and local <= 22 and steps[-1] <= 32
    )
    return (smooth and bright) or neutral_gray, med, local


def _estimate_plate(rgb: Image.Image) -> Image.Image:
    """테두리 픽셀만으로 스튜디오 판의 밝기 분포를 추정한다.

    상품 촬영본의 배경은 완전한 단색이 아니라 옅은 비네팅이나 위아래 그라데이션이
    있다. 전역 임계 하나로 재면 한쪽 끝은 배경이 남고 반대쪽은 옷을 파먹는다.
    테두리 네 변의 값을 가로·세로로 이어 붙여(양선형) 판을 추정하면, 판이 실제로
    어떻게 변하는지 따라가면서 옷이 있는 가운데는 테두리 값으로 외삽된다.
    """
    w, h = rgb.size
    # 4변을 얇게 떠서 각각 한 줄/한 칸으로 줄인 뒤 다시 늘려 겹친다
    top = rgb.crop((0, 0, w, max(1, h // 64))).resize((w, 1), Image.BOX)
    bottom = rgb.crop((0, h - max(1, h // 64), w, h)).resize((w, 1), Image.BOX)
    left = rgb.crop((0, 0, max(1, w // 64), h)).resize((1, h), Image.BOX)
    right = rgb.crop((w - max(1, w // 64), 0, w, h)).resize((1, h), Image.BOX)
    vertical = Image.new("RGB", (w, 2))
    vertical.paste(top, (0, 0))
    vertical.paste(bottom, (0, 1))
    horizontal = Image.new("RGB", (2, h))
    horizontal.paste(left, (0, 0))
    horizontal.paste(right, (1, 0))
    return Image.blend(
        vertical.resize((w, h), Image.BILINEAR),
        horizontal.resize((w, h), Image.BILINEAR),
        0.5,
    )


def _bleed_edge_colors(img: Image.Image, depth: int) -> None:
    """불투명 픽셀의 RGB를 투명한 쪽으로 depth px 번지게 한다 (제자리 수정).

    투명 픽셀의 RGB에는 아무 값이나 들어 있다 — OpenAI 투명 PNG는 검정에 가깝고
    (실측 (0,0,0,0)·(43,42,42,0)), 색상 기반 누끼는 배경색을 그대로 남긴다.
    그 상태로 RGBA를 리샘플하면 보간이 알파를 무시하고 RGB를 섞기 때문에,
    normalize_product_canvas의 축소·확대만으로도 실루엣 주변에 어두운(또는 밝은)
    테두리가 다시 생긴다. 미리 원단 색으로 채워두면 무엇과 섞여도 원단 색이라
    테두리가 생기지 않는다. 알파는 건드리지 않으므로 실루엣은 그대로다.
    """
    w, h = img.size
    px = img.load()
    # 시드는 '불투명 경계'만 — 전체 스캔은 백만 픽셀짜리 파이썬 루프가 되므로
    # 침식 차분으로 경계를 C 쪽에서 뽑고 그 좌표만 순회한다.
    opaque = img.getchannel("A").point(lambda v: 255 if v >= 250 else 0)
    edge = ImageChops.difference(opaque, opaque.filter(ImageFilter.MinFilter(3))).tobytes()
    filled = bytearray(opaque.tobytes())  # 불투명 픽셀은 채울 대상이 아니다
    frontier: deque[tuple[int, int, int]] = deque(
        (i % w, i // w, 0) for i, v in enumerate(edge) if v
    )
    while frontier:
        x, y, dep = frontier.popleft()
        if dep >= depth:
            continue
        r, g, b, _a = px[x, y]
        for nx, ny in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
            if not (0 <= nx < w and 0 <= ny < h) or filled[ny * w + nx]:
                continue
            filled[ny * w + nx] = 1
            px[nx, ny] = (r, g, b, px[nx, ny][3])
            frontier.append((nx, ny, dep + 1))


def _is_plate_fringe(
    r: int, g: int, b: int, d: int, local_plate: float, body_luma: float, max_d: int
) -> bool:
    """판과 어두운 원단 사이 혼합/링잉 픽셀이면 True. 라벨·유채색 디테일은 False."""
    luma = (r + g + b) / 3.0
    if luma >= local_plate + 8:
        return False
    if max(r, g, b) - min(r, g, b) > 36 and d > 20:
        return False
    luma_cut = body_luma + 0.28 * (local_plate - body_luma)
    return d <= max_d and luma >= luma_cut


def _fill_enclosed_bg(
    mask: bytes | bytearray,
    bg_set: bytearray,
    hole_set: bytearray,
    boundary: deque,
    w: int,
    h: int,
    obj_area: int,
    reach: int,
    hole_cap: int,
    holes_total: int,
) -> int:
    """mask가 표시한 픽셀 중 테두리에 안 닿는 작은 연결 성분을 배경 구멍으로 넣는다."""
    for _pass in (0, 1):
        shrink = 4
        sw, sh = max(1, w // shrink), max(1, h // shrink)
        near = (
            Image.frombytes("L", (w, h), bytes(bg_set))
            .point(lambda v: 255 if v else 0)
            .resize((sw, sh), Image.BOX)
            .point(lambda v: 255 if v else 0)
        )
        for _ in range(max(1, (reach // shrink + 1) // 2)):
            near = near.filter(ImageFilter.MaxFilter(5))
        near_bytes = near.resize((w, h), Image.NEAREST).tobytes()
        seen = bytearray(w * h)
        found = 0
        for idx, v in enumerate(mask):
            if not v or bg_set[idx] or seen[idx]:
                continue
            comp = [idx]
            seen[idx] = 1
            touches_border = False
            dq: deque[int] = deque(comp)
            while dq:
                i = dq.popleft()
                ix, iy = i % w, i // w
                if ix == 0 or iy == 0 or ix == w - 1 or iy == h - 1:
                    touches_border = True
                for nx, ny in ((ix + 1, iy), (ix - 1, iy), (ix, iy + 1), (ix, iy - 1)):
                    if not (0 <= nx < w and 0 <= ny < h):
                        continue
                    j = ny * w + nx
                    if seen[j] or bg_set[j] or not mask[j]:
                        continue
                    seen[j] = 1
                    comp.append(j)
                    dq.append(j)
            if touches_border or len(comp) < 12 or len(comp) > hole_cap:
                continue
            if holes_total + len(comp) > obj_area * 0.2:
                continue
            if not any(near_bytes[i] for i in comp):
                continue
            holes_total += len(comp)
            found += len(comp)
            for i in comp:
                bg_set[i] = 1
                hole_set[i] = 1
                boundary.append((i % w, i // w, 0))
        if not found:
            break
    return holes_total


def _absorb_plate_fringe(
    px: Any,
    bg_set: bytearray,
    diff_px: Any,
    bgmap_px: Any,
    w: int,
    h: int,
) -> None:
    """어두운 옷 실루엣에 남은 판색 혼합 픽셀을 배경으로 흡수한다 (제자리).

    스튜디오 플러드필의 tol은 판 노이즈에 맞춘 값이다. 어두운 원단과 밝은 판
    사이 JPEG 링잉·안티에일리어싱 혼합대는 tol을 넘어 '옷'으로 남고, 카드·확대
    보기에서 지글거리는 흰 테두리가 된다. 밝은 원단은 판과 값이 겹치므로
    건드리지 않는다. 판보다 밝은 픽셀(라벨·흰 스티치)도 보호한다.
    """
    step = max(1, min(w, h) // 90)
    body_lumas: list[float] = []
    body_diffs: list[int] = []
    plate_lumas: list[float] = []
    for y in range(0, h, step):
        for x in range(0, w, step):
            pr, pg, pb = bgmap_px[x, y]
            plate_lumas.append((pr + pg + pb) / 3.0)
            if bg_set[y * w + x]:
                continue
            r, g, b, _a = px[x, y]
            body_lumas.append((r + g + b) / 3.0)
            body_diffs.append(int(diff_px[x, y]))
    if len(body_lumas) < 8 or not plate_lumas:
        return
    body_luma = sorted(body_lumas)[len(body_lumas) // 2]
    sep = sorted(body_diffs)[len(body_diffs) // 2]
    plate_luma = sorted(plate_lumas)[len(plate_lumas) // 2]
    # 밝은 니트·흰 셔츠는 판과 원단이 겹친다. 혼합대 흡수는 고대비일 때만.
    if sep < 70 or plate_luma - body_luma < 60:
        return

    frontier: deque[tuple[int, int, int]] = deque()
    seen = bytearray(w * h)
    for i, is_bg in enumerate(bg_set):
        if not is_bg:
            continue
        x, y = i % w, i // w
        for nx, ny in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
            if 0 <= nx < w and 0 <= ny < h and not bg_set[ny * w + nx]:
                frontier.append((x, y, 0))
                break

    max_d = max(24, int(sep * 0.45))
    while frontier:
        x, y, dep = frontier.popleft()
        if dep >= _FRINGE_MAX_STEPS:
            continue
        for nx, ny in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
            if not (0 <= nx < w and 0 <= ny < h):
                continue
            j = ny * w + nx
            if bg_set[j] or seen[j]:
                continue
            seen[j] = 1
            r, g, b, _a = px[nx, ny]
            pr, pg, pb = bgmap_px[nx, ny]
            local_plate = (pr + pg + pb) / 3.0
            d = int(diff_px[nx, ny])
            if _is_plate_fringe(r, g, b, d, local_plate, body_luma, max_d):
                bg_set[j] = 1
                frontier.append((nx, ny, dep + 1))


def _repair_rim_colors(px: Any, rim: list[tuple[int, int]], w: int, h: int) -> None:
    """반투명 경계 픽셀의 RGB를 안쪽 불투명 픽셀 색으로 채운다.

    경계 픽셀의 원래 색은 원단과 배경이 섞인 값이다. 그대로 두면 밝은 배경색이
    테두리로 번지고, 배경색을 역산하면 알파가 작을수록 노이즈가 증폭돼 어두운
    실선이 생긴다. 둘 다 피하려면 색을 추정하지 말고 이웃한 원단 색을 그대로
    가져오면 된다 — 알파가 실루엣을 만들고 색은 원단과 이어진다.
    """
    pending = set(rim)
    frontier: deque[tuple[int, int]] = deque()
    for x, y in rim:
        for nx, ny in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
            if 0 <= nx < w and 0 <= ny < h and px[nx, ny][3] >= 250:
                r, g, b, _a = px[nx, ny]
                px[x, y] = (r, g, b, px[x, y][3])
                pending.discard((x, y))
                frontier.append((x, y))
                break
    while frontier and pending:
        x, y = frontier.popleft()
        r, g, b, _a = px[x, y]
        for nx, ny in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
            if (nx, ny) in pending:
                pending.discard((nx, ny))
                px[nx, ny] = (r, g, b, px[nx, ny][3])
                frontier.append((nx, ny))


def studio_product_cutout(path: str, *, image: Image.Image | None = None, category: str | None = None) -> bytes | None:
    """밝고 균일한 스튜디오 배경의 '흰/밝은 옷 상품컷'은 AI 재생성 없이
    원본 픽셀 그대로 배경만 제거한다.

    images.edit는 이미지를 다시 그리기 때문에 흰 셔츠에서 칼라가 들리거나
    포켓·실루엣이 미묘하게 달라지는 왜곡을 프롬프트로 완전히 못 막는다.
    배경이 진짜 단색 판이면 색상 기반 제거가 원본을 100% 보존한다.

    흰 원단은 배경과 픽셀 값이 부분적으로 겹쳐 단순 플러드필은 옷 안으로
    샌다(스트릭 형태 구멍). 그래서 배경 후보 마스크를 침식(MinFilter)해
    좁은 누수 통로를 끊은 뒤 테두리에서 플러드필하고, 침식으로 깎인 경계
    띠는 제한 팽창(≤RIM_DEPTH)으로 복원한다. 판정이 애매하면 None → 기존 AI 경로.

    경계 처리가 품질을 좌우한다. 고정 임계(tol=3) + 이진 알파는 실제 촬영본에서
    두 가지 잔상을 남겼다: (1) 센서 노이즈·JPEG 링잉·비네팅 때문에 배경인데도
    임계를 넘는 픽셀이 옷 주변에 얼룩덜룩 불투명하게 남고, (2) 드롭섀도가
    임계에서 막혀 옷 실루엣이 회색 유령처럼 한 겹 더 보인다. 그래서
    임계를 테두리에서 측정한 실제 노이즈(spread)에 맞춰 적응시키고, 경계 띠는
    0/255가 아니라 배경 거리에 비례한 연속 알파로 되찾는다.

    다만 그 알파 램프의 상한(hi)이 원단이 배경에서 떨어진 거리(sep)보다 넓으면
    원단 픽셀이 램프 중간에 걸려 반투명해지고, 원단 노이즈 때문에 알파가
    위아래로 튀면서 실루엣이 지글거린다(글리치). 그래서 hi를 sep에서 역산해
    램프가 항상 원단보다 안쪽에서 끝나게 한다. 그 상한(tol+16)은 어두운 옷의
    JPEG 링잉 혼합대보다 좁아서, 혼합 픽셀이 불투명 흰 테두리로 남는다. 고대비
    상품컷에서는 실루엣의 판색 혼합대를 배경으로 한 번 더 흡수한다. 반투명
    픽셀의 색은 배경색을 역산하지 않는다 — 알파가 작을수록 노이즈가 증폭돼
    실루엣에 어두운 실선이 생기기 때문. 대신 안쪽 불투명 원단 색을 밖으로
    퍼뜨려(color repair) 채운다.
    """
    try:
        img = image if image is not None else _open_source_image(path)
    except OSError:
        return None
    cat = _category_key(category)
    return _studio_cutout_from_image(
        img, light_on_gray=True, trousers=cat == "bottom",
        refine_edges=cat in _STUDIO_EDGE_CATEGORIES,
    )


def _studio_cutout_from_image(
    img: Image.Image, tol_boost: int = 0, *, light_on_gray: bool = False, trousers: bool = False,
    preserve_print: bool = False, open_frame: bool = False, generated: bool = False, light_shoes: bool = False,
    refine_edges: bool = False,
) -> bytes | None:
    """studio_product_cutout의 본체. 이미 열려 있는(그리고 레터박스를 걷어낸) 이미지용.

    AI가 만들어 준 불투명 결과(투명 배경을 지원하지 않는 모델)도 같은 알고리즘으로
    자를 수 있게 분리했다. 생성된 배경판은 균일해서 이 경로가 특히 잘 맞는다 —
    옛 플러드필과 달리 밑단 그림자처럼 갇힌 배경까지 지운다.

    tol_boost: 배경으로 볼 색 차이를 넓힌다. AI가 그린 판에는 옷 밑에 옅은 그림자가
    깔려 있어서(판 색에서 10~20 정도 어두운 회색) 촬영본 기준 임계로는 그 그림자가
    옷으로 남고, 임계선을 오가며 픽셀이 번갈아 지워져 체크무늬처럼 보였다.
    밝은 원단은 이 값을 올리면 옷이 지워질 수 있으므로 호출부에서 0을 준다.
    """
    clean, _bg, local = _border_bg_stats(img, light_on_gray=light_on_gray, generated=generated)
    if not clean:
        return None
    w, h = img.size
    if w < 16 or h < 16:
        return None
    # tol: 확신 배경(연결성 판정용). hi는 본체 거리(sep)를 재고 나서 정한다.
    tol = max(3, min(9, int(local) + 3)) + max(0, int(tol_boost))

    # 배경색과 거의 같은 픽셀 마스크(255=배경 후보) → 침식으로 누수 통로 차단.
    # 비네팅·그라데이션이 있는 판은 전역 임계 하나로는 한쪽 끝이 잘려나가므로,
    # 판정 기준을 테두리에서 추정한 국소 배경(bgmap)으로 둔다.
    rgb = img.convert("RGB")
    bgmap = _estimate_plate(rgb)
    gray_plate = min(_bg) < 216
    # 짙은 회색 판의 그림자는 빼고, 연회색 판에서는 밝은 원단의 가는 밑단까지 살린다.
    dark_plate = min(_bg) < 184
    difference = ImageChops.subtract if dark_plate else ImageChops.difference
    diff_bands = difference(rgb, bgmap).split()
    maxdiff = ImageChops.lighter(ImageChops.lighter(diff_bands[0], diff_bands[1]), diff_bands[2])
    if dark_plate:
        # 색상은 그대로 둔 채 마스크의 좁은 틈만 닫아 니트 골로 배경 제거가 새지 않게 한다.
        size = 2 * max(1, min(4, min(w, h) // 256)) + 1
        maxdiff = maxdiff.filter(ImageFilter.MaxFilter(size)).filter(ImageFilter.MinFilter(size))
        tol += 4
        if light_shoes:
            maxdiff = product_mask.protect_light_sole(rgb, maxdiff, tol)
    diff_px = maxdiff.load()
    # 밝은 옷은 누수 통로를 끊기 위해 침식을 강하게. 어두운 옷은 소매·칼라 틈의
    # 판까지 침식에 막혀 섬으로 남고, 그 섬이 흰 덩어리로 카드에 보인다.
    center = [
        diff_px[x, y]
        for y in range(h // 4, 3 * h // 4, max(1, h // 40))
        for x in range(w // 4, 3 * w // 4, max(1, w // 40))
    ]
    center_sep = int(sorted(center)[len(center) // 2]) if center else 0
    if gray_plate:
        # 판보다 충분히 밝은 원단일 때만 회색 배경을 제거한다.
        center_rgb = rgb.crop((w // 4, h // 4, 3 * w // 4, 3 * h // 4))
        if min(center_rgb.resize((1, 1), Image.Resampling.BOX).getpixel((0, 0))) < max(_bg) + 18:
            return None
    cand = maxdiff.point(lambda v: 255 if v <= tol else 0)
    core = cand.filter(ImageFilter.MinFilter(5 if center_sep < 55 else 3))

    core_px = core.load()
    visited = bytearray(w * h)
    q: deque[tuple[int, int]] = deque()

    def seed(x: int, y: int) -> None:
        if core_px[x, y] and not visited[y * w + x]:
            visited[y * w + x] = 1
            q.append((x, y))

    for x in range(w):
        seed(x, 0)
        seed(x, h - 1)
    for y in range(h):
        seed(0, y)
        seed(w - 1, y)
    bg_set = bytearray(w * h)
    boundary: deque[tuple[int, int, int]] = deque()
    while q:
        x, y = q.popleft()
        bg_set[y * w + x] = 1
        boundary.append((x, y, 0))
        for nx, ny in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
            if 0 <= nx < w and 0 <= ny < h and not visited[ny * w + nx] and core_px[nx, ny]:
                visited[ny * w + nx] = 1
                q.append((nx, ny))
    if not boundary:
        return None

    # 테두리와 이어지지 않은 배경 — 토트백 손잡이 안쪽, 링·팔찌 가운데처럼 제품이
    # 둘러싼 흰 구멍은 위 플러드필로는 남는다(상품컷인데 가운데에 흰 판이 그대로).
    # 흰 프린트·로고를 구멍으로 오인하면 옷에 구멍이 뚫리므로 조건을 좁게 잡는다:
    #   ① 판 색과 거의 정확히 같고(tol-4), ② 사방이 막혀 있고(테두리에 닿지 않음),
    #   ③ 본체보다 충분히 작고, ④ 진짜 배경에서 reach px 안에 있을 때만.
    # ④는 손잡이 끈 두께만큼만 떨어진 구멍과, 옷 한복판에 박힌 프린트를 가른다.
    hole_set = bytearray(w * h)
    obj_area = (w * h) - sum(bg_set)
    # 펼친 상의는 흰 체크와 인쇄까지 배경으로 뚫지 않도록 바깥과 연결된 영역만 지운다.
    if obj_area > 0 and not preserve_print:
        hole_tol = max(2, tol - 4)
        tight_bytes = maxdiff.point(lambda v: 255 if v <= hole_tol else 0).tobytes()
        hole_cap = int(obj_area * 0.15)
        reach = max(5, int(min(w, h) * 0.03))
        holes_total = _fill_enclosed_bg(
            tight_bytes, bg_set, hole_set, boundary, w, h, obj_area, reach, hole_cap, 0
        )
    else:
        hole_cap = 0
        reach = 0
        holes_total = 0

    px = img.load()
    bgmap_px = bgmap.load()
    _absorb_plate_fringe(px, bg_set, diff_px, bgmap_px, w, h)

    # 침식에 막혀 섬이 된 소매 틈·칼라 안쪽 판. 라벨은 판보다 밝아 마스크에 안 들어간다.
    if obj_area > 0 and center_sep >= 70 and not preserve_print:
        step = max(1, min(w, h) // 90)
        body_lumas = [
            sum(px[x, y][:3]) / 3.0
            for y in range(0, h, step)
            for x in range(0, w, step)
            if not bg_set[y * w + x]
        ]
        if len(body_lumas) >= 8:
            body_luma = sorted(body_lumas)[len(body_lumas) // 2]
            max_d = max(24, int(center_sep * 0.45))
            fringe = bytearray(w * h)
            for i in range(w * h):
                if bg_set[i]:
                    continue
                x, y = i % w, i // w
                r, g, b, _a = px[x, y]
                pr, pg, pb = bgmap_px[x, y]
                if _is_plate_fringe(r, g, b, int(diff_px[x, y]), (pr + pg + pb) / 3.0, body_luma, max_d):
                    fringe[i] = 255
            _fill_enclosed_bg(
                fringe, bg_set, hole_set, boundary, w, h, obj_area, reach, hole_cap, holes_total
            )

    # 안경테 안쪽의 투명한 렌즈도 배경판이 보인다.
    if open_frame:
        for i, value in enumerate(maxdiff.tobytes()):
            if value <= tol:
                bg_set[i] = 1
    removed = 0
    for y in range(h):
        base = y * w
        for x in range(w):
            if bg_set[base + x]:
                r, g, b, _a = px[x, y]
                px[x, y] = (r, g, b, 0)
                removed += 1

    # sep: 본체 원단이 배경색에서 떨어진 대표 거리. 램프 상한을 이 안쪽에 두어야
    # 원단이 반투명해지지 않는다. 경계 띠는 본체에서 아주 작은 비중이라 중앙값이면 충분.
    body = [
        diff_px[x, y]
        for y in range(0, h, max(1, min(w, h) // 90))
        for x in range(0, w, max(1, min(w, h) // 90))
        if not bg_set[y * w + x]
    ]
    if not body:
        return None
    sep = sorted(body)[len(body) // 2]
    hi = max(tol + 2, min(tol + 16, max(int(sep * 0.6), tol + 2)))
    span = float(hi - tol)
    soft_px = maxdiff.point(lambda v: 255 if v <= hi else 0).load()

    # 제한 팽창: 침식으로 깎인 경계 띠 복원 (옷 쪽으로는 최대 RIM_DEPTH px).
    # 이진 0이 아니라 배경 거리 비례 알파를 준다. 색은 여기서 건드리지 않고,
    # 아래 color repair에서 안쪽 원단 색으로 채운다.
    rim: list[tuple[int, int]] = []
    while boundary:
        x, y, dep = boundary.popleft()
        if dep >= _RIM_DEPTH:
            continue
        for nx, ny in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
            if not (0 <= nx < w and 0 <= ny < h) or bg_set[ny * w + nx] or not soft_px[nx, ny]:
                continue
            bg_set[ny * w + nx] = 1
            boundary.append((nx, ny, dep + 1))
            a = int(max(0.0, min(1.0, (diff_px[nx, ny] - tol) / span)) * 255)
            r, g, b, _a = px[nx, ny]
            px[nx, ny] = (r, g, b, a)
            if a < 128:
                removed += 1
            if a > 0:
                rim.append((nx, ny))

    # color repair: 반투명 픽셀의 색을 안쪽 불투명 원단 색으로 덮는다. 배경색을
    # 역산(unpremultiply)하면 알파가 작을 때 노이즈가 증폭돼 어두운 실선이 생긴다.
    _repair_rim_colors(px, rim, w, h)

    # ---- 검증: 실패로 보이면 None을 돌려 기존 AI 경로로 넘긴다 ----
    fg_frac = 1.0 - removed / (w * h)
    if not ((0.015 if open_frame else 0.06) <= fg_frac <= 0.9):
        return None
    alpha = img.getchannel("A")
    bbox = alpha.getbbox()
    if not bbox:
        return None
    # 옷 중심부가 뚫려 있으면(배경 제거가 원단으로 샌 흔적) 신뢰하지 않는다
    bx0, by0, bx1, by1 = bbox
    cw, ch = bx1 - bx0, by1 - by0
    hole = 0
    total_c = 0
    step_c = max(1, min(cw, ch) // 60)
    for y in range(by0 + ch // 4, by1 - ch // 4, step_c):
        # 바짓가랑이 사이로 이어지는 배경은 누수가 아니다. 위쪽과 양쪽 원단은 계속 검사한다.
        split = (
            trousers and y >= by0 + ch // 3
            and px[bx0 + cw // 4, y][3] >= 128 and px[bx1 - cw // 4 - 1, y][3] >= 128
            and bg_set[y * w + bx0 + cw // 2]
        )
        for x in range(bx0 + cw // 4, bx1 - cw // 4, step_c):
            if split and abs(x - (bx0 + cw // 2)) <= cw // 5:
                continue
            total_c += 1
            if px[x, y][3] < 128 and not hole_set[y * w + x]:
                hole += 1
    if not open_frame and total_c and hole / total_c > 0.1:
        return None

    # 알파만 정리: 미디언으로 1px 톱니·튀는 점을 없애고(실루엣은 유지) 살짝 흐려
    # 안티에일리어싱을 준다. 색은 이미 원단 색이므로 번짐이 생기지 않는다.
    # 미디언은 1px 톱니를 없애주지만, 손잡이 사이처럼 폭이 2~3px인 투명한 틈도 주변
    # 불투명 픽셀이 다수라 다시 메워버린다(가운데 흰 선이 남던 원인). 그래서 미디언
    # 뒤에 '지운 배경은 지운 채로' 다시 눌러주고, 블러는 그 다음에 걸어 경계만 부드럽게 한다.
    # 블러 반경은 이미지 크기에 맞춘다 — 0.6 고정은 큰 원본(1024px+)에서 계단이 남았다.
    alpha_before = img.getchannel("A")
    alpha_out = alpha_before.filter(ImageFilter.MedianFilter(3))
    # 미디언이 지운 배경(소매 틈·1px 구멍)을 다시 메우지 못하게 0은 0으로 유지.
    alpha_out = ImageChops.darker(
        alpha_out,
        alpha_before.point(lambda v: 0 if v == 0 else 255),
    )
    if any(hole_set):
        alpha_out = ImageChops.darker(
            alpha_out,
            Image.frombytes("L", (w, h), bytes(hole_set)).point(lambda v: 0 if v else 255),
        )
    img.putalpha(alpha_out.filter(ImageFilter.GaussianBlur(max(0.6, min(1.3, min(w, h) / 900.0)))))
    # 블러가 투명(판색 RGB) 픽셀 쪽으로 알파를 밀어 넣는다. 그 픽셀의 색을
    # 원단으로 덮지 않으면 1px짜리 흰 헤일로가 다시 생긴다.
    px = img.load()
    rim_bytes = img.getchannel("A").point(lambda v: 255 if 0 < v < 250 else 0).tobytes()
    blur_rim = [(i % w, i // w) for i, v in enumerate(rim_bytes) if v]
    if blur_rim:
        _repair_rim_colors(px, blur_rim, w, h)
    if refine_edges and center_sep >= 120 and min(_bg) >= 225:
        product_mask.refine_dark_edges(rgb, bgmap, img)
    bbox = img.getchannel("A").getbbox() or bbox
    pad = round(0.04 * max(w, h))
    img = img.crop((
        max(0, bbox[0] - pad), max(0, bbox[1] - pad),
        min(w, bbox[2] + pad), min(h, bbox[3] + pad),
    ))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def _source_is_whiteish(path: str) -> bool:
    """원본 중앙부(옷이 있을 자리)가 대체로 밝고 채도 낮은지 — 흰 옷 판정 휴리스틱."""
    try:
        rgb = _pick_hero_panel(Image.open(path).convert("RGB"))
    except Exception:
        return False
    rgb.thumbnail((160, 160))
    w, h = rgb.size
    px = rgb.load()
    x0, y0, x1, y1 = int(w * 0.2), int(h * 0.2), int(w * 0.8), int(h * 0.8)
    light = 0
    total = 0
    for y in range(y0, y1):
        for x in range(x0, x1):
            r, g, b = px[x, y]
            total += 1
            if (r + g + b) >= 3 * 180 and (max(r, g, b) - min(r, g, b)) <= 32:
                light += 1
    return total > 0 and light / total >= 0.5


def _fast_extract_triage(path: str, hint: str, category: str | None = None) -> dict[str, Any]:
    """투명 PNG와 스튜디오 단독 컷은 원본을 우선한다."""
    clean_plate = False
    whiteish = _source_is_whiteish(path)
    studio = None
    transparent = None
    try:
        img = _open_source_image(path)
        alpha = img.getchannel("A")
        if not hint and alpha.getextrema() == (0, 255):
            histogram = alpha.histogram()
            if min(histogram[0], histogram[255]) > img.width * img.height * 0.02:
                transparent = read_image_as_png_bytes(path)
        clean_plate = _border_bg_stats(img, light_on_gray=True)[0]
        if not hint and not transparent and clean_plate:
            studio = studio_product_cutout(path, image=img, category=category)
    except (OSError, ValueError):
        pass
    return {
        "clean_plate": clean_plate,
        "messy_background": not clean_plate,
        "whiteish": whiteish,
        "studio": studio,
        "transparent": transparent,
    }


def _resolve_extract_policy(meta: dict[str, Any], triage: dict[str, Any], hint: str) -> dict[str, Any]:
    """기본은 medium, 로고·사용자 지시·복잡한 배경만 고품질로 승격한다."""
    has_text = bool(meta.get("has_text_logo"))
    override = str(meta.get("_quality_override") or "").strip()
    messy_background = bool(triage.get("messy_background"))
    shot = meta.get("shot") or "product"
    task = "source_mask"
    if worn_product.should_unfold(meta):
        task = "shoe_catalog" if worn_product.is_footwear(meta) else "reframe_front"
    if override:
        tier, quality, timeout = "retry", override, OPENAI_IMAGE_TIMEOUT
    elif has_text:
        tier, quality, timeout = "text", OPENAI_IMAGE_QUALITY_TEXT, OPENAI_IMAGE_TIMEOUT
    elif shot != "product":
        tier, quality, timeout = task, OPENAI_IMAGE_QUALITY_HARD, OPENAI_IMAGE_TIMEOUT
    elif hint:
        tier, quality, timeout = "hint", OPENAI_IMAGE_QUALITY_HARD, OPENAI_IMAGE_TIMEOUT
    elif messy_background:
        tier, quality, timeout = "hard_background", OPENAI_IMAGE_QUALITY_HARD, OPENAI_IMAGE_TIMEOUT
    else:
        tier, quality, timeout = "standard", OPENAI_IMAGE_QUALITY, OPENAI_IMAGE_TIMEOUT_FAST
    return {
        "tier": tier,
        "model": OPENAI_IMAGE_MODEL_TEXT if has_text else OPENAI_IMAGE_MODEL,
        "quality": quality,
        "timeout_s": timeout,
        "difficulty": [name for name, enabled in (
            ("text", has_text),
            ("hint", bool(hint)),
            ("messy_background", messy_background),
            ("light", bool(triage.get("whiteish"))),
            (task, shot != "product"),
        ) if enabled],
    }


def generate_product_image(
    user_id: str, path: str, meta: dict[str, Any], triage: dict[str, Any] | None = None
) -> bytes | None:
    """단독 상품은 원본을 유지하고 착장은 상품컷으로 재구성한다."""
    hint = str(meta.get("extract_hint") or "").strip()[:500]
    name = str(meta.get("name") or "패션 아이템")
    others = [str(o).strip() for o in (meta.get("other_items") or []) if str(o).strip()][:6]
    if not hint and not others and (meta.get("shot") or "product") == "product":
        triage = triage or _fast_extract_triage(path, hint, meta.get("category"))
        for key, mode in (("transparent", "source_alpha"), ("studio", "studio_cutout")):
            if triage.get(key):
                meta["_extract_mode"] = mode
                meta["_extract_policy"] = {"tier": key, "quality": "local", "timeout_s": 0}
                return triage[key]
    if AI_TEST_MODE:
        meta["_extract_mode"] = "test_local_cutout"
        meta["_extract_policy"] = {"tier": "test", "quality": "local", "timeout_s": 0}
        return local_product_cutout(path, meta.get("category"))

    use_flux = flux_looks.configured()
    if not use_flux and not openai_client:
        meta["_extract_fail"] = "no_openai"
        return None
    charge_credit(user_id, "product_image", {"name": name})
    policy = _resolve_extract_policy(meta, triage or {}, hint)
    unfold = worn_product.should_unfold(meta)
    if use_flux:
        policy.update(model=flux_looks.MODEL, quality="1024x1024" if unfold else "mask")
    meta["_extract_policy"] = policy
    data = read_image_as_png_bytes(path, max_side=1152)
    transparent = unfold and not use_flux and _supports_transparent(policy["model"])
    if unfold:
        size = (1024, 1024)
        prompt = worn_product.prompt(meta, transparent=transparent)
    else:
        source = Image.open(io.BytesIO(data)).convert("RGBA")
        data, size, box = product_mask.prepare(source, use_flux)
        magenta = product_mask.marker(source)
        prompt = product_mask.prompt(name, hint, others, magenta, footwear=worn_product.is_footwear(meta))
    if not use_flux and not unfold:
        # 기존 추출 지시 중 상품의 디테일과 대상을 보존하는 부분만 계승한다.
        prompt += f"""
여기 있는 {name}만 추출하기 위한 위치 표시다. 배경과 사람, 다른 옷은 칠하지 마.
- 원본 실루엣과 핏, 포켓, 단추 개수와 위치, 라벨, 스티치, 밑단과 커프스 경계를 그대로 따라가.
- 원단의 워싱, 니트 조직, 체크, 로고와 자수 부분도 빠짐없이 같은 표시색으로 덮어.
- 신발이 두 짝이면 두 짝 모두, 한 짝이면 한 짝 그대로. 바지와 스커트는 밑단에서 끝내.
- 사진에 가려진 부분을 만들거나 상품을 펼치거나 이동하지 마."""
    metadata = {"model": policy["model"], "size": f"{size[0]}x{size[1]}", "tier": policy["tier"],
                "has_text_logo": bool(meta.get("has_text_logo")), "mask_only": not unfold}
    started = time.monotonic()
    for attempt in range(1 if use_flux else 2):
        try:
            if use_flux:
                generate = flux_looks.unfold_product if unfold else flux_looks.mark_product
                args = (data, prompt) if unfold else (data, prompt, *size)
                result = call_ai(user_id, "product_image", generate, *args, metadata=metadata, provider="bfl")
                raw = result.png
            else:
                buf = io.BytesIO(data)
                buf.name = "source.png"
                kwargs = dict(model=policy["model"], image=buf, prompt=prompt,
                              size=metadata["size"], quality=policy["quality"])
                if transparent:
                    kwargs["background"] = "transparent"
                if "gpt-image-2" not in policy["model"]:
                    kwargs["input_fidelity"] = "high"
                result = call_ai(user_id, "product_image",
                                 openai_client.with_options(timeout=policy["timeout_s"]).images.edit,
                                 metadata={**metadata, "attempt": attempt}, **kwargs)
                raw = base64.b64decode(result.data[0].b64_json)
        except (APITimeoutError, APIConnectionError, TimeoutError) as exc:
            meta["_extract_fail"] = "network" if isinstance(exc, APIConnectionError) and not isinstance(exc, APITimeoutError) else "timeout"
            meta["_extract_fail_info"] = _openai_error_info(exc)
            return None
        except Exception as exc:  # noqa: BLE001
            info = _openai_error_info(exc)
            key = _openai_fail_key(info)
            if transparent and info.get("param") == "background" and attempt == 0:
                transparent = False
                prompt = worn_product.prompt(meta)
                continue
            if not use_flux and key in ("rate_limit", "upstream") and attempt == 0 and time.monotonic() - started < 45:
                time.sleep(3)
                continue
            meta["_extract_fail"] = key
            meta["_extract_fail_info"] = info
            return None
        try:
            with Image.open(io.BytesIO(raw)) as image:
                if image.size != size:
                    raise ValueError("Unexpected product image dimensions")
                if unfold:
                    cut = _finish_worn_product(image, meta)
                    if use_flux and worn_product.solid_shirt(meta):
                        cut = product_mask.match_shirt_color(cut, data)
                else:
                    aligned = image.crop(box).resize(source.size, Image.Resampling.BILINEAR)
                    cut = product_mask.extract(
                        source, aligned, magenta, footwear=worn_product.is_footwear(meta),
                        garment=meta.get("category") in ("top", "outer", "bottom", "dress", "skirt"),
                        single=meta.get("shot") == "product" and not others,
                    )
        except (OSError, ValueError) as exc:
            meta["_extract_fail"] = "cutout_processing"
            meta["_extract_fail_info"] = {"type": type(exc).__name__}
            return None
        if unfold:
            meta["_extract_mode"] = "shoe_catalog" if worn_product.is_footwear(meta) else "worn_front"
        else:
            meta["_extract_mode"] = "source_mask"
        return cut
    return None


def _finish_worn_product(image: Image.Image, meta: dict[str, Any]) -> bytes:
    """복원 결과의 배경만 걷어낸다. 판이 남거나 옷이 비면 저장하지 않는다."""
    img = image.convert("RGBA")
    category = meta.get("category")
    if img.getchannel("A").getextrema()[0] < 128:
        buf = io.BytesIO()
        img.save(buf, format="PNG")
        cut = finalize_cutout(buf.getvalue(), already_transparent=True, category=category)
    elif (worn_product.is_eyewear(meta) and not worn_product.light_fabric(meta)
          and min(_border_bg_stats(img)[1]) >= 240):
        cut = product_mask.dark_frames_on_white(img)
    else:
        light = worn_product.light_fabric(meta)
        preserve = category in ("top", "outer", "dress") or (light and category == "shoes")
        boost = 14 if light and min(_border_bg_stats(img)[1]) < 184 else (0 if light or preserve else 16)
        cut = _studio_cutout_from_image(
            img, tol_boost=boost, light_on_gray=light, trousers=category == "bottom", preserve_print=preserve,
            open_frame=worn_product.is_eyewear(meta), generated=True,
            light_shoes=light and category == "shoes",
        )
    if not cut:
        raise ValueError("Unusable product background")
    with Image.open(io.BytesIO(cut)) as result:
        mask = result.getchannel("A").point(lambda a: 255 if a >= 128 else 0)
        box = mask.getbbox()
        if not box or min(box[0], box[1], result.width - box[2], result.height - box[3]) < 2:
            raise ValueError("Empty or cropped product")
    return cut


def _openai_error_info(exc: Exception) -> dict[str, Any]:
    """OpenAI 예외에서 사람이 읽을 수 있는 정보를 뽑는다.

    지금까지는 실패를 전부 'api_error' 하나로 뭉개고 원문은 서버 로그에만 남겨서,
    사용자가 '오류가 났어요'를 보고 물어와도 이유를 알 수 없었다(호스팅 로그를
    봐야 했다). 상태코드·코드·request_id를 남겨 화면과 DB 양쪽에서 확인한다.
    """
    status = getattr(exc, "status_code", None)
    body = getattr(exc, "body", None)
    # SDK는 {"error": {...}} 로 감싼 형태와 error 객체를 그대로 준 형태가 둘 다 나온다.
    err: dict[str, Any] = {}
    if isinstance(body, dict):
        err = body.get("error") if isinstance(body.get("error"), dict) else body
    return {
        "type": type(exc).__name__,
        "status": int(status) if isinstance(status, int) else None,
        "code": str(err.get("code") or err.get("type") or "") or None,
        "param": str(err.get("param") or "") or None,
        "request_id": getattr(exc, "request_id", None),
        "message": str(err.get("message") or getattr(exc, "message", "") or exc)[:300],
    }


def _openai_fail_key(info: dict[str, Any]) -> str:
    """상태코드·에러코드를 사용자 문구 키로 옮긴다."""
    status = info.get("status")
    code = str(info.get("code") or "").lower()
    text = str(info.get("message") or "").lower()
    if "moderation" in code or "content_policy" in code or "safety" in text:
        return "moderation"
    if "insufficient_quota" in code or "billing" in code:
        return "quota"
    if status == 429:
        return "rate_limit"
    if status in (401, 403):
        return "auth"
    if status == 413 or "too_large" in code or "too large" in text:
        return "too_large"
    if isinstance(status, int) and status >= 500:
        return "upstream"
    if status == 400:
        # param이 있으면 사진이 아니라 우리가 보낸 요청이 잘못된 것이다. 사용자에게
        # '다른 사진으로'라고 안내하면 아무리 좋은 사진을 넣어도 계속 실패한다.
        return "bad_setup" if info.get("param") else "bad_request"
    return "api_error"


def _fail_code(info: dict[str, Any]) -> str:
    """사용자가 그대로 옮겨 적을 수 있는 짧은 코드."""
    parts = [str(info.get("status") or info.get("type") or "?")]
    if info.get("code"):
        parts.append(str(info["code"]))
    req = str(info.get("request_id") or "")
    if req:
        parts.append(req[-8:])
    return "·".join(parts)


def _fail_log(info: dict[str, Any]) -> str:
    return (
        f"type={info.get('type')} status={info.get('status')} code={info.get('code')} "
        f"param={info.get('param')} req={info.get('request_id')} msg={info.get('message')}"
    )


# 사용자가 읽고 다음 행동을 정할 수 있는 문구만 둔다. 원인이 우리 쪽이면 사진을
# 바꾸라고 하지 않고(바꿔도 안 되니까) 잠시 후 다시 시도하도록 안내한다.
_EXTRACT_FAIL_MSG = {
    "timeout": "이미지를 만드는 데 너무 오래 걸려서 멈췄어요. 잠시 후 다시 시도해 주세요.",
    "network": "서버에 연결하지 못했어요. 잠시 후 다시 시도해 주세요.",
    "rate_limit": "지금 요청이 몰려 있어요. 1~2분 뒤에 다시 시도해 주세요.",
    "moderation": "이 사진은 처리할 수 없어요. 다른 사진으로 시도해 주세요.",
    "too_large": "사진 용량이 너무 커요. 조금 작은 사진으로 다시 올려 주세요.",
    "cutout_processing": "이 사진에서는 옷을 알아보기 어려웠어요. 옷이 크고 또렷하게 나온 사진으로 다시 올려 주세요.",
    "bad_request": "이 사진에서는 옷을 알아보기 어려웠어요. 옷이 크고 또렷하게 나온 사진으로 다시 올려 주세요.",
    "upstream": "이미지 서버가 잠시 불안정해요. 조금 뒤에 다시 시도해 주세요.",
    # 아래는 우리 쪽 문제 — 사진을 바꿔도 해결되지 않으니 그런 말은 하지 않는다.
    "auth": "이미지 추출 실패",
    "quota": "이미지 추출 실패",
    "bad_setup": "이미지 추출 실패",
    "no_openai": "이미지 추출 실패",
    "api_error": "이미지를 만들지 못했어요. 잠시 후 다시 시도해 주세요.",
    "edit_failed": "이미지를 만들지 못했어요. 잠시 후 다시 시도해 주세요.",
}

# 바로 보기 전용. 실패 문구는 한 줄 한국어로만 보낸다.
_TRYON_FAIL_MSG = {
    "timeout": "시간이 너무 오래 걸렸어요. 잠시 후 다시 시도해 주세요.",
    "network": "서버에 연결하지 못했어요. 잠시 후 다시 시도해 주세요.",
    "rate_limit": "지금 요청이 몰려 있어요. 잠시 뒤에 다시 눌러 주세요.",
    "moderation": "이 사진은 처리할 수 없어요. 다른 사진으로 시도해 주세요.",
    "too_large": "사진이 너무 커요. 더 작은 사진으로 올려 주세요.",
    "bad_request": "이 사진으로는 만들지 못했어요. 다른 사진으로 시도해 주세요.",
    "upstream": "이미지 서버가 불안정해요. 조금 뒤에 다시 시도해 주세요.",
    "auth": "지금은 만들 수 없어요. 잠시 후 다시 시도해 주세요.",
    "quota": "지금은 만들 수 없어요. 잠시 후 다시 시도해 주세요.",
    "bad_setup": "지금은 만들 수 없어요. 잠시 후 다시 시도해 주세요.",
    "no_openai": "지금은 만들 수 없어요. 잠시 후 다시 시도해 주세요.",
    "api_error": "이미지를 만들지 못했어요. 잠시 후 다시 시도해 주세요.",
    "edit_failed": "이미지를 만들지 못했어요. 잠시 후 다시 시도해 주세요.",
    "mask": "옷 경계를 정리하지 못했어요. 잠시 후 다시 시도해 주세요.",
    "daily_fail": "오늘은 더 시도하지 않아요. 문제가 반복되면 알려 주세요.",
}


def _record_product_image_failure(
    user_id: str, meta: dict[str, Any], reason: str, stage: str,
    started: float, info: dict[str, Any],
) -> None:
    policy = meta.get("_extract_policy") or {}
    model = policy.get("model") or ("none" if reason == "no_openai" else OPENAI_IMAGE_MODEL)
    entry = {
        "failed_at": now_iso(),
        "fail": reason,
        "stage": stage,
        "duration_ms": int((time.monotonic() - started) * 1000),
        "model": model,
        "mode": meta.get("_extract_mode"),
        "quality": policy.get("quality"),
        "tier": policy.get("tier"),
        "error": {
            field: info[field]
            for field in ("type", "status", "code", "param", "request_id")
            if info.get(field) is not None
        },
    }
    print(f"[extract] product_image_error {json.dumps(entry, ensure_ascii=False)}", flush=True)
    try:
        log_ai_usage(user_id, "product_image_error", model, entry)
    except Exception as exc:  # noqa: BLE001
        print(f"[extract] diagnostic save failed type={type(exc).__name__}", flush=True)


def resolve_product_image(
    user_id: str,
    path: str,
    meta: dict[str, Any],
    triage: dict[str, Any] | None = None,
    report: Callable[[str], None] | None = None,
) -> bytes | None:
    """AI 추출. 실패한 결과를 색상 기반 로컬 컷아웃으로 덮어쓰지 않는다."""
    started = time.monotonic()
    stage = "generate"
    try:
        product = generate_product_image(user_id, path, meta, triage)
        if product:
            stage = "normalize"
            if report:
                report("polish")
            category = meta.get("category")
            studio = meta.get("_extract_mode") == "studio_cutout"
            if studio:
                category = _category_key(category)
            studio_garment = studio and category in _ALPHA_SMOOTH_STRONG
            if studio_garment:
                product = _polish_cutout_alpha(product, category)
            # 의류는 아래의 기존 알파 보정에서 확대 시의 잔점을 정리한다.
            trim = studio and not studio_garment and category in _STUDIO_EDGE_CATEGORIES
            normalized = normalize_product_canvas(product, category, trim_ringing=trim)
            if studio_garment:
                normalized = _polish_cutout_alpha(normalized, category)
            return normalized
    except Exception as exc:  # noqa: BLE001
        _record_product_image_failure(user_id, meta, "processing_error", stage, started, {"type": type(exc).__name__})
        raise

    fail = meta.get("_extract_fail") or "edit_failed"
    msg = _EXTRACT_FAIL_MSG.get(fail, _EXTRACT_FAIL_MSG["edit_failed"])
    info = meta.get("_extract_fail_info") or {}
    # 코드는 개발용이다. 라이브에서는 사용자에게 보여주지 않고 로그·DB에만 남긴다.
    if info and SHOW_ERROR_CODES:
        msg = f"{msg} (코드: {_fail_code(info)})"
    # 흰 옷·저대비 원단은 로컬 색상 제거로 대체하면 결과가 빠르게 나와도 일부가
    # 사라질 수 있다. 원본은 이미 보관되어 있으므로 안전하게 실패를 돌려준다.
    stage = "finalize_cutout" if fail == "cutout_processing" else stage
    _record_product_image_failure(user_id, meta, fail, stage, started, info)
    status = 504 if fail in ("timeout", "network") else (429 if fail == "rate_limit" else 502)
    raise HTTPException(status_code=status, detail=msg)


def item_payload(row: dict[str, Any]) -> dict[str, Any]:
    raw_color = (row.get("color") or "").strip()
    return {
        "id": row["id"],
        "name": row.get("name") or "옷",
        "category": _category_display(row.get("category")),
        "categoryKey": row.get("category"),
        "color": _canonicalize_color(raw_color) if raw_color else "뉴트럴",
        "imageUrl": row.get("image_url"),
        "status": row.get("status"),
        "note": row.get("note") or "",
        "createdAt": row.get("created_at"),
    }


def outfit_payload(row: dict[str, Any], items: list[dict[str, Any]]) -> dict[str, Any]:
    return {
        "id": row["id"],
        "label": row.get("label") or "추천 코디",
        "mood": row.get("mood") or "",
        "type": row.get("type") or "daily",
        "lookImageUrl": row.get("look_image_url"),
        "saved": bool(row.get("saved")),
        "wornAt": row.get("worn_at"),
        "items": [item_payload(item) for item in items],
    }


def _style_tone(style: str) -> str:
    style_map = {
        "dandy": "댄디하고 깔끔한 톤",
        "minimal": "절제된 미니멀 톤",
        "casual": "편한 데일리 캐주얼 톤",
        "office": "출근하기 좋은 오피스 톤",
        "street": "자유로운 스트릿 톤",
        "chic": "모던하고 시크한 톤",
        "sporty": "활동적인 스포티 톤",
        "classic": "격식 있는 클래식 톤",
        "amekaji": "빈티지 아메카지 톤",
        "gorpcore": "기능적인 아웃도어 톤",
        "hiphop": "자유분방한 힙합 톤",
        "y2k": "과감한 Y2K 톤",
        "preppy": "단정한 프레피 톤",
        "blockcore": "져지와 와이드의 블록코어 톤",
        "bodyfit": "몸을 살리는 슬림 애슬레저 톤",
        "bizcasual": "단정한 비즈니스 캐주얼 톤",
        "girlish": "사랑스러운 걸리시 톤",
        "glam": "과감한 섹시·글램 톤",
        "feminine": "부드럽고 여성스러운 페미닌 톤",
    }
    return style_map.get(style) or f"{style} 무드"


# ---- 코디 감각: 숨은 속성 + 사용자 프로필을 추천에 실제로 먹인다 ----
# 지금까지 모델에 준 건 "카테고리 | 색 | 이름" 뿐이었다. 핏·소재·패턴·격식·톤을
# 모르면 정장 슬랙스에 러닝화를 붙이고, 퍼스널 컬러는 아예 반영되지 않았다.

_PC_GUIDE = {
    "spring": ("봄 웜", "warm", "light", "vivid"),
    "summer": ("여름 쿨", "cool", "light", "muted"),
    "autumn": ("가을 웜", "warm", "deep", "muted"),
    "winter": ("겨울 쿨", "cool", "deep", "vivid"),
}
_PALETTE_COLOR_HINTS = {
    "mono": ("블랙", "화이트", "그레이", "차콜", "네이비"),
    "earth": ("브라운", "베이지", "카멜", "올리브", "카키"),
    "navy": ("네이비", "블루", "인디고", "데님"),
    "warm": ("아이보리", "크림", "베이지", "카멜", "브라운", "테라코타"),
    "fresh": ("그린", "올리브", "민트"),
    "vivid": ("레드", "블루", "옐로", "오렌지", "핑크"),
}
_FIT_KO = {
    "slim": "슬림", "regular": "레귤러", "relaxed": "릴랙스", "oversized": "오버사이즈",
    "wide": "와이드", "crop": "크롭", "skinny": "스키니",
}
_SEASON_KO = {"spring": "봄", "summer": "여름", "autumn": "가을", "winter": "겨울"}


def _row_style(row: dict[str, Any]) -> dict[str, Any]:
    meta = row.get("metadata") or {}
    style = meta.get("style")
    return style if isinstance(style, dict) else {}


def _catalog_line(row: dict[str, Any]) -> str:
    """추천 프롬프트에 넣는 한 줄. 숨은 속성까지 붙여 판단 근거를 준다."""
    meta = row.get("metadata") or {}
    st = _row_style(row)
    bits = [
        f"id={row['id']}",
        _category_display(row.get("category")),
        row.get("color") or "뉴트럴",
        (row.get("name") or "옷")[:40],
    ]
    if st.get("subtype"):
        bits.append(st["subtype"])
    attrs = []
    if st.get("fit"):
        attrs.append(f"핏={_FIT_KO.get(st['fit'], st['fit'])}")
    if st.get("material"):
        attrs.append(f"소재={st['material']}")
    if st.get("pattern") and st["pattern"] != "solid":
        attrs.append(f"패턴={st['pattern']}")
    tone_bits = [st.get("tone"), st.get("depth"), st.get("chroma")]
    tone_bits = [t for t in tone_bits if t]
    if tone_bits:
        attrs.append("톤=" + "/".join(tone_bits))
    if st.get("formality"):
        attrs.append(f"격식={st['formality']}")
    if st.get("styles"):
        attrs.append("무드=" + ",".join(st["styles"]))
    seasons = [_SEASON_KO.get(x, x) for x in (meta.get("seasons") or [])]
    if seasons:
        attrs.append("계절=" + ",".join(seasons))
    if st.get("details"):
        attrs.append("특징=" + ",".join(st["details"]))
    if attrs:
        bits.append(" ".join(attrs))
    return " | ".join(bits)


def _profile_block(profile: dict[str, Any] | None) -> str:
    """마이페이지에서 설정한 값 중 코디 판단에 쓰이는 것만 문장으로."""
    p = profile or {}
    lines: list[str] = []
    who = [x for x in (str(p.get("gender") or "").strip(), str(p.get("age") or "").strip()) if x]
    if who:
        lines.append("사용자: " + " · ".join(who))
    pc = _PC_GUIDE.get(str(p.get("personal_color") or "").strip())
    if pc:
        name, tone, depth, chroma = pc
        lines.append(
            f"퍼스널 컬러: {name} — {tone}·{depth}·{chroma} 계열이 잘 맞는다. "
            "얼굴에 닿는 상의·아우터를 여기에 맞추고, 안 맞는 색은 하의·신발로 내린다."
        )
    fit = str(p.get("fit") or "").strip()
    if fit:
        lines.append(f"선호 실루엣: {fit}")
    palettes = [str(x).strip() for x in (p.get("palettes") or []) if str(x).strip()][:5]
    if palettes:
        lines.append("선호 색 계열: " + ", ".join(palettes))
    return ("\n".join(lines) + "\n") if lines else ""


_COORD_RULES = """감각 규칙(이걸 지켜야 '그냥 되는 조합'이 아니라 입을 만한 코디가 된다):
- 색: 한 코디에 3색 이내. 무채색(블랙·화이트·그레이·네이비) 위에 포인트 색 하나가 기본.
  웜톤과 쿨톤을 같이 쓸 땐 뉴트럴 아이템을 사이에 두고, 비슷한 채도끼리 묶는다.
- 격식(formality): 한 코디 안에서 차이가 2를 넘으면 안 된다. 격식 4~5 하의에 격식 1 운동화·트레이닝 금지.
- 신발은 하의의 격식에 맞춘다. 카고·조거·추리닝·스웨트팬츠에는 스니커·러닝화만.
  첼시 부츠·로퍼·구두·더비는 슬랙스·치노·데님·스커트에만.
  옷장에 신발이 여러 켤레면 코디마다 같은 신발을 반복하지 말고 번갈아 쓴다.
- 셔츠·옥스퍼드·블라우스에는 슬랙스·치노·데님. 카고·조거·트레이닝과 붙이지 말 것.
- 니트·스웨터·가디건에는 데님·치노·슬랙스를 우선한다. 카고·조거·트레이닝 하의와 섞지 않는다.
- 이름보다 실제 소재·핏·포켓·격식을 우선하고, 검은색이라는 이유만으로 하의를 슬랙스로 취급하지 않는다.
- 옷장에 자연스러운 조합이 부족하면 요청 개수보다 적게 반환한다. 다양성을 위해 충돌하는 옷을 섞지 않는다.
- '기술적으론 입는다'가 아니라 이 사람이 실제로 입고 나갈 법한지만 본다.
  패션 테러리스트 조합(셔츠+카고+첼시 같은)은 점수를 채워도 내지 말 것.
- 패턴: 패턴 아이템은 코디당 1개. 나머지는 solid로 받친다. 로고/그래픽도 패턴으로 센다.
- 실루엣: 위아래를 모두 오버사이즈/와이드로 두지 않는다. 한쪽이 크면 다른 쪽은 슬림·레귤러.
- 계절: 오늘 계절에 맞는 옷만. 여름 전용(린넨·메시·반팔)과 겨울 전용(니트·기모·코트)을 섞지 않는다.
  쪼리·슬리퍼·샌들·슬라이드는 한여름(6–8월)에만. 봄·가을·겨울 코디에 넣지 말 것.
- 소재: 광택·가죽은 코디당 1개까지. 캐주얼 데님 위에 정장 소재를 얹지 않는다.
- 퍼스널 컬러: 맞는 색은 얼굴 근처(상의·아우터)에, 애매한 색은 하의·신발·가방으로.
- label: 옷 이름을 나열하지 말고 그 코디를 한마디로 (예: "네이비로 정리한 출근룩").
- mood: 왜 어울리는지 한 문장(색·실루엣·격식 중 실제 근거 하나를 짚어서)."""


def _style_attr_prompt(rows: list[dict[str, Any]]) -> str:
    lines = "\n".join(
        f"{row['id']} | {_category_display(row.get('category'))} | {row.get('color') or ''} | {(row.get('name') or '')[:60]}"
        for row in rows
    )
    return f"""아래는 한 사용자의 옷장 목록이다. 각 아이템의 이름·카테고리·색만 보고 코디에 필요한 속성을 채워라.
이름에 단서가 있으면 반영한다 ("와이드"→fit=wide, "울"→material=wool, "카고"→subtype 카고 팬츠).
단서가 없으면 그 카테고리에서 가장 흔한 값을 쓰되, 확신이 없는 필드는 비운다.

목록(id | 카테고리 | 색 | 이름):
{lines}

각 id에 대해 아래 형식으로 JSON만 응답:
{{"items":[{{"id":"...","subtype":"","fit":"slim|regular|relaxed|oversized|wide|crop|skinny","pattern":"solid|stripe|check|floral|graphic|logo|camo|dot|other","material":"cotton|denim|linen|wool|knit|leather|nylon|corduroy|fleece|blend","tone":"warm|cool|neutral","depth":"light|mid|deep","chroma":"vivid|muted","formality":3,"styles":["minimal"],"details":[]}}]}}
- subtype: 한국어 종류명 ("카고 팬츠", "옥스퍼드 셔츠", "첼시 부츠"). 영어로 쓰지 말 것.
- formality: 1 운동복 · 2 데일리 캐주얼 · 3 스마트 캐주얼 · 4 오피스 · 5 정장.
- styles: 그 아이템이 실제로 어울리는 무드만 1~3개, 아이템마다 다르게 판단할 것.
  슬랙스·코트·로퍼 → office/classic/dandy/bizcasual, 데님·티셔츠 → casual/minimal,
  스니커·후디·카고 → street/casual/sporty, 니트·셔츠 → preppy/dandy,
  축구 져지·와이드 → blockcore, 크롭·레깅스·슬림 티 → bodyfit,
  러블리·리본 → girlish, 과감한 노출·광택 → glam, 플로럴·쉬폰 → feminine 처럼 성격에 맞게.
  전부 minimal로 채우지 말 것."""


def style_attrs_from_image(image_url: str, name: str, category: str, color: str,
                           user_id: str | None = None) -> dict[str, Any]:
    """이미 저장된 아이템의 사진을 보고 숨은 스타일 속성을 뽑는다(백필용).

    새로 담는 아이템은 classify(비전)에서 같이 받지만, 예전에 담은 아이템은 이름
    기반 추론뿐이라 '카고'처럼 이름에 없는 성격을 놓친다. 사진을 다시 한 번 보면
    핏·소재·격식·톤이 정확해진다. 아이템당 비전 1회이므로 백필 스크립트에서만 쓴다.
    """
    if not text_client:
        return {}
    prompt = f"""이 사진의 패션 아이템을 보고 코디에 필요한 속성만 채워라. 이름은 참고만 한다.
이름: {name} / 카테고리: {_category_display(category)} / 색: {color}

JSON만 응답:
{{"subtype":"한국어 종류명(예: 카고 팬츠, 옥스퍼드 셔츠, 첼시 부츠)","fit":"slim|regular|relaxed|oversized|wide|crop|skinny","pattern":"solid|stripe|check|floral|graphic|logo|camo|dot|other","material":"cotton|denim|linen|wool|knit|leather|nylon|corduroy|fleece|blend","tone":"warm|cool|neutral","depth":"light|mid|deep","chroma":"vivid|muted","formality":3,"styles":["어울리는 무드 1~3개: dandy|minimal|casual|office|street|chic|sporty|classic|amekaji|gorpcore|hiphop|y2k|preppy|blockcore|bodyfit|bizcasual|girlish|glam|feminine"],"details":["코디에 영향 주는 특징 0~3개"]}}
- 이름에 없어도 사진에서 보이면 반영한다: 카고 포켓, 센터프레스, 워싱, 광택, 크롭 기장, 절개.
- formality: 1 운동복 · 2 데일리 캐주얼 · 3 스마트 캐주얼 · 4 오피스 · 5 정장.
- tone: 원단 색이 웜(아이보리·카멜·올리브)/쿨(애쉬·네이비·버건디)/뉴트럴(블랙·화이트·그레이) 중 어디인지.
- 확신이 없는 필드는 비운다."""
    try:
        response = call_ai(user_id, "style_attrs_image", _vision_client().chat.completions.create, metadata={"backfill": True},
            provider=TEXT_PROVIDER, model=CLASSIFY_MODEL,
            messages=[{"role": "user", "content": [
                {"type": "text", "text": prompt},
                {"type": "image_url", "image_url": {"url": image_url}},
            ]}],
            response_format={"type": "json_object"},
            temperature=0.2,
        )
        return _clean_style_attrs(json.loads(response.choices[0].message.content or "{}"))
    except Exception as exc:  # noqa: BLE001
        print(f"[style-attrs] image read failed: {exc}", flush=True)
        return {}


def _ensure_style_attrs(user_id: str, rows: list[dict[str, Any]], limit: int = 25) -> int:
    """style 속성이 없는 기존 아이템을 이름 기반으로 한 번에 채워 저장한다.

    새로 담는 아이템은 classify(비전)에서 채우지만, 이전에 담아둔 옷에는 없다.
    이미지를 다시 보려면 아이템마다 비전 호출이 필요해 비싸므로, 이름·색·카테고리로
    묶어서 한 번 추론한다("원워시드 와이드 데님"만으로도 fit·material이 나온다).
    한 번 저장하면 다음 추천부터는 호출이 없다. 한 번에 25개까지만 채운다 —
    옷장이 클 때 첫 추천이 통째로 느려지는 것보다, 두세 번에 걸쳐 채우는 게 낫다.
    """
    missing = [r for r in rows if not _row_style(r)][:limit]
    if not missing or not text_client or AI_TEST_MODE:
        return 0
    try:
        response = call_ai(user_id, "style_attrs", text_client.with_options(timeout=45).chat.completions.create, metadata={"count": len(missing)},
            provider=TEXT_PROVIDER, model=TEXT_MODEL,
            messages=[{"role": "user", "content": _style_attr_prompt(missing)}],
            response_format={"type": "json_object"},
            temperature=0.2,
        )
        data = json.loads(response.choices[0].message.content or "{}")
    except Exception as exc:  # noqa: BLE001
        print(f"[style-attrs] failed: {exc}", flush=True)
        return 0
    by_id = {r["id"]: r for r in missing}
    updates: list[tuple[str, dict[str, Any]]] = []
    for entry in data.get("items") or []:
        row = by_id.get(str(entry.get("id") or ""))
        if not row:
            continue
        attrs = _clean_style_attrs(entry)
        if not attrs:
            continue
        meta = dict(row.get("metadata") or {})
        meta["style"] = attrs
        meta["style_source"] = "name"
        row["metadata"] = meta          # 이번 추천에 바로 반영
        updates.append((row["id"], meta))
    if not updates:
        return 0

    def _save(pair: tuple[str, dict[str, Any]]) -> None:
        item_id, meta = pair
        try:
            (
                supabase_admin.table("wardrobe_items")
                .update({"metadata": meta})
                .eq("id", item_id)
                .eq("user_id", user_id)
                .execute()
            )
        except Exception as exc:  # noqa: BLE001
            print(f"[style-attrs] save failed {item_id}: {exc}", flush=True)

    with ThreadPoolExecutor(max_workers=8) as pool:
        list(pool.map(_save, updates))
    print(f"[style-attrs] filled {len(updates)}/{len(missing)} items", flush=True)
    return len(updates)


def _include_note(include_ids: list[str] | None, items: list[dict[str, Any]]) -> str:
    """옷장에서 고른 아이템을 모든 코디에 넣으라는 지시."""
    ids = [str(i) for i in (include_ids or []) if i]
    if not ids:
        return ""
    by_id = {row["id"]: row for row in items}
    named = [f"{by_id[i].get('name')}(id={i})" for i in ids if i in by_id]
    if not named:
        return ""
    return (
        "\n[반드시 포함] 사용자가 옷장에서 고른 아이템: " + ", ".join(named) + "\n"
        "- 이 아이템은 모든 코디에 빠짐없이 넣는다. 이 옷을 살리는 방향으로 나머지를 고른다.\n"
    )


def _wish_note(wish_combos: int, max_combos: int) -> str:
    """옷장에 없는 아이템을 하나 끼운 코디를 몇 개 만들지."""
    n = max(0, min(int(wish_combos or 0), max_combos))
    if not n:
        return "\n- 옷장에 있는 아이템만 쓴다. 없는 아이템을 만들어 넣지 말 것.\n"
    return (
        f"\n[제안 아이템] 반드시 {n}개 코디에 wish를 넣는다. wish가 빠진 채 {n}개를 채우면 실패다.\n"
        f"- {max_combos}개 중 마지막 {n}개에 옷장에 없는 아이템 하나를 더한다. 그 코디에만 wish(name·category·color·reason).\n"
        "- 제안은 실제로 살 수 있는 보편 아이템. 그 코디에 이미 있는 자리(신발·상의·하의·가방)와 겹치지 않게.\n"
        "- 신발이 있으면 다른 신발 금지. 빈 자리(가방·겉옷)나, 같은 자리를 옷장 아이템 대신 바꿀 때만. 모자는 제안 아이템으로 쓰지 말 것.\n"
        "- name·color는 한국어(색은 블랙·아이보리처럼 패션 음차). reason은 왜 필요한지 한 문장.\n"
        f"- 앞쪽 {max_combos - n}개는 옷장만으로. wish 없는 코디에는 wish 키 자체를 생략.\n"
    )


_WISH_CATEGORIES = ("top", "bottom", "skirt", "outer", "dress", "shoes", "bag", "hat", "misc")
_WISH_GAP_ITEMS = (
    {"name": "화이트 스니커즈", "category": "shoes", "color": "화이트",
     "reason": "하의 기장이 정리되고 외출 완성도가 올라간다"},
    {"name": "브라운 레더 로퍼", "category": "shoes", "color": "브라운",
     "reason": "차분한 하의와 자연스럽게 이어져 발끝까지 정돈된다"},
    {"name": "아이보리 파인 게이지 니트", "category": "top", "color": "아이보리",
     "reason": "아우터 안에 단정한 이너를 더해 코디의 중심을 잡아 준다"},
    {"name": "블루 옥스퍼드 셔츠", "category": "top", "color": "블루",
     "reason": "레이어에 선명한 이너 한 겹을 더해 실루엣이 완성된다"},
    {"name": "차콜 테이퍼드 슬랙스", "category": "bottom", "color": "차콜",
     "reason": "상의의 무드를 살리면서 바지 실루엣을 정돈해 준다"},
    {"name": "인디고 스트레이트 데님", "category": "bottom", "color": "네이비",
     "reason": "상의를 받쳐 주는 담백한 하의로 활용도가 높다"},
    {"name": "네이비 라이트 블루종", "category": "outer", "color": "네이비",
     "reason": "기온 차에 대응하면서 코디에 단단한 레이어를 더한다"},
    {"name": "베이지 맥 코트", "category": "outer", "color": "베이지",
     "reason": "간결한 이너 위에 걸쳐 외출용 균형을 완성한다"},
    {"name": "다크 브라운 레더 토트백", "category": "bag", "color": "브라운",
     "reason": "정돈된 소재감으로 코디의 완성도를 높인다"},
    {"name": "블랙 나일론 메신저백", "category": "bag", "color": "블랙",
     "reason": "활동적인 무드에 필요한 수납을 자연스럽게 더한다"},
    {"name": "실버 메탈 시계", "category": "misc", "color": "실버",
     "reason": "과하지 않은 금속 포인트로 손목까지 마무리한다"},
    {"name": "다크 브라운 레더 벨트", "category": "misc", "color": "브라운",
     "reason": "상의와 하의의 경계를 정돈해 전체 비율을 안정시킨다"},
)


def _clean_wish(raw: Any) -> dict[str, Any] | None:
    """모델이 제안한 '옷장에 없는 아이템'을 정리한다. 카테고리가 없으면 버린다."""
    if not isinstance(raw, dict):
        return None
    category = str(raw.get("category") or "").strip().lower()
    if category not in _WISH_CATEGORIES:
        return None
    name = str(raw.get("name") or "").strip()[:40]
    if not name:
        return None
    raw_color = str(raw.get("color") or "").strip()[:20]
    return {
        "name": name,
        "category": category,
        # 옷장 아이템과 같은 표기로 맞춘다 (black → 블랙)
        "color": _canonicalize_color(raw_color) if raw_color else "",
        "reason": str(raw.get("reason") or "").strip()[:120],
        **({
            k: str(raw[k]).strip()
            for k in ("image_url", "storage_path", "thumb_url")
            if str(raw.get(k) or "").strip()
        }),
    }


def _wish_key(wish: dict[str, Any] | None) -> tuple[str, str, str]:
    if not wish:
        return ("", "", "")
    return (
        str(wish.get("category") or "").strip().lower(),
        str(wish.get("name") or "").strip().lower(),
        str(wish.get("color") or "").strip().lower(),
    )


def recommend_text(
    user_id: str,
    anchor: dict[str, Any] | None,
    items: list[dict[str, Any]],
    style: str,
    max_combos: int,
    exclude_item_ids: list[list[str]] | None = None,
    styles: list[str] | None = None,
    profile: dict[str, Any] | None = None,
    include_ids: list[str] | None = None,
    wish_combos: int = 0,
    exclude_wishes: list[dict[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    if not items:
        return []
    catalog = "\n".join(_catalog_line(item) for item in items)
    style_ids = [s for s in (styles or []) if s] or ([style] if style else ["dandy"])
    # 순서 유지하며 중복 제거
    seen_s: set[str] = set()
    uniq_styles: list[str] = []
    for s in style_ids:
        if s in seen_s:
            continue
        seen_s.add(s)
        uniq_styles.append(s)
    tones = [_style_tone(s) for s in uniq_styles]
    tone = " · ".join(tones)
    style_id_note = ", ".join(uniq_styles)
    exclude_keys = {
        tuple(sorted(str(x) for x in ids if x))
        for ids in (exclude_item_ids or [])
        if ids
    }
    by_id = {item["id"]: item for item in items}
    excluded_cores = {
        _combo_core_key([str(x) for x in ids if x], by_id)
        for ids in (exclude_item_ids or [])
        if ids
    }
    excluded_cores.discard(())
    exclude_note = ""
    if exclude_keys:
        lines = [", ".join(k) for k in list(exclude_keys)[:20]]
        exclude_note = "\n이미 보여준 조합(제외):\n" + "\n".join(f"- {ln}" for ln in lines) + "\n"
    print(
        f"[recommend] start pool={len(items)} styles={uniq_styles} max_combos={max_combos} anchor={bool(anchor)}",
        flush=True,
    )
    if not text_client or AI_TEST_MODE:
        print("[recommend] no text client / TEST MODE — fallback ($0)", flush=True)
        combos = fallback_combos(items, anchor, max_combos, tone, exclude_keys, uniq_styles, profile, include_ids)
        combos = _diversify_combo_bases(combos, by_id, max_combos)
        return _finish_combos(combos, items, wish_combos, profile, exclude_wishes)
    prompt = f"""당신은 퍼스널 스타일리스트다. 사용자의 옷장 목록만 사용해 실제로 입고 나갈 만한 코디를 최대 {max_combos}개 만들어라.
사용자가 마이페이지에서 설정한 선호 무드 id: {style_id_note}
선호 무드 설명: {tone}
{_profile_block(profile)}{('기준 아이템 id=' + anchor['id']) if anchor else '기준 아이템 없음'}
{_coord_season_note()}{_coord_weather_note((profile or {}).get("weather"))}

옷장(id | 카테고리 | 색 | 이름 | 종류 | 속성):
{catalog}
{exclude_note}
{_COORD_RULES}
{_include_note(include_ids, items)}{_wish_note(wish_combos, max_combos)}
규칙:
- item_ids에는 위 목록에 있는 id만 넣기
- 한 코디에는 반드시 상의(또는 아우터/원피스)와 하의(또는 스커트/원피스)와 신발을 포함. 상의+하의만, 신발 없는 조합 금지
- 원피스 1벌이면 상의·하의 요건을 충족. 신발은 원피스여도 필수
- 가방·모자·아우터·소품은 필요할 때만 0~1개 더한다. 소품 개수를 채우기 위해 억지로 넣지 말 것
- 코디가 2개 이상이면 상의(또는 원피스/아우터)의 종류와 실루엣을 가능한 한 모두 다르게 한다. 같은 카라티·같은 상의를 반복하지 말고, 옷장에 티셔츠·셔츠·니트·후디·아우터가 있으면 서로 다른 베이스를 우선한다
- 4개 코디를 만들 수 있으면 상의 종류·핏·패턴과 하의 실루엣을 분석해 최소 3개는 다른 베이스로 만든다. 색만 바꾼 같은 카라티+바지 조합을 다른 코디로 세지 말 것
- 모자는 후디·카고·트랙·러닝처럼 스트리트/스포티 근거가 명백할 때만 넣는다. 셔츠·폴로·니트·로퍼·부츠·세미 비즈니스 캐주얼에는 절대 넣지 않는다
- 코디마다 소품을 넣을 필요가 없다. 잘 어울리는 코디에는 가방·모자·아우터 중 최대 1개를 더하고, 나머지는 필수 아이템만으로 완성한다
- 한 코디는 3~5개 구성 (필수 3 + 소품)
- 기준 아이템이 있으면 반드시 포함
- 서로 다른 아이템 조합만. 같은 옷 세트를 반복한 코디는 금지
- 이미 보여준 조합은 절대 다시 쓰지 말 것. 신발·가방만 바뀌고 상의+하의가 같으면 같은 코디로 취급해 제외할 것
- 만들 수 있는 고유 조합이 max보다 적으면 적은 수만큼만 반환 (억지로 채우지 말 것)
- 각 코디는 선호 무드 중 1~2개에만 맞춰 만들고, styles에 그 무드 id만 넣기 (전체 선호 무드를 한 코디에 몰아넣지 말 것)
- 여러 코디가 있으면 선호 무드를 가능한 한 나눠 배정
- mood에는 그 코디의 짧은 분위기 문구(한국어)
- JSON만 응답

형식:
{{"combos":[{{"label":"", "mood":"", "styles":["minimal"], "item_ids":["..."], "wish":{{"name":"","category":"top|bottom|skirt|outer|dress|shoes|bag|hat|misc","color":"","reason":""}}}}]}}
wish는 제안 아이템이 있는 코디에만 넣고, 나머지 코디에서는 아예 생략한다.
"""
    try:
        # 추천은 실패해도 fallback_combos가 있으니, Render 프록시(~100초)보다 짧게 제한
        response = call_ai(user_id, "recommend_text", text_client.with_options(timeout=60).chat.completions.create, metadata={"requested_count": max_combos},
            provider=TEXT_PROVIDER, model=TEXT_MODEL,
            messages=[{"role": "user", "content": prompt}],
            response_format={"type": "json_object"},
            temperature=0.35,
        )
        data = json.loads(response.choices[0].message.content or "{}")
        valid = by_id
        allowed_styles = set(uniq_styles)
        combos = []
        seen: set[tuple[str, ...]] = set(exclude_keys)
        seen_cores = set(excluded_cores)
        must = [str(i) for i in (include_ids or []) if str(i) in valid]
        wish_left = max(0, min(int(wish_combos or 0), max_combos))
        seen_wishes = {
            _wish_key(wish) for wish in (exclude_wishes or [])
            if _wish_key(wish) != ("", "", "")
        }
        for combo in data.get("combos") or []:
            ids = [item_id for item_id in combo.get("item_ids", []) if item_id in valid]
            if anchor and anchor["id"] not in ids:
                ids = [anchor["id"], *ids]
            # 옷장에서 고른 아이템은 빠지면 안 된다. 모델이 빼먹었으면 앞에 되돌려 넣는다.
            for keep in reversed(must):
                if keep not in ids:
                    ids = [keep, *ids]
            ids = ids[: max(5, len(must) + 2)]
            wish = _clean_wish(combo.get("wish")) if wish_left else None
            if wish and _wish_key(wish) in seen_wishes:
                wish = None
            if not ids or (len(ids) < 2 and not wish):
                continue
            if must and not all(keep in ids for keep in must):
                continue
            if not _combo_has_top_and_bottom(ids, valid, wish) or not _combo_has_unique_garment_slots(ids, valid, wish) or not _combo_style_compatible(ids, valid, wish):
                continue
            key = tuple(sorted(ids) + ([f"wish:{wish['category']}:{wish['name']}"] if wish else []))
            core = _combo_core_key(ids, valid)
            if key in seen or (core and core in seen_cores):
                continue
            seen.add(key)
            if core:
                seen_cores.add(core)
            if wish:
                seen_wishes.add(_wish_key(wish))
                wish_left -= 1
            combo_styles = [s for s in (combo.get("styles") or []) if s in allowed_styles][:2]
            if not combo_styles:
                combo_styles = [uniq_styles[len(combos) % len(uniq_styles)]]
            combos.append(
                {
                    "label": combo.get("label") or "추천 코디",
                    "mood": combo.get("mood") or _style_tone(combo_styles[0]),
                    "styles": combo_styles,
                    "item_ids": ids,
                    **({"wish": wish} if wish else {}),
                }
            )
            if len(combos) >= max_combos:
                break
        if not combos:
            print("[recommend] ai returned 0 usable combos — fallback", flush=True)
            combos = fallback_combos(items, anchor, max_combos, tone, exclude_keys, uniq_styles, profile, include_ids)
            combos = _diversify_combo_bases(combos, valid, max_combos)
            return _finish_combos(combos, items, wish_combos, profile, exclude_wishes)
        # 모델이 max_combos개를 돌려줘도 중복·상하의 미충족으로 걸러지면 그만큼 비어 버린다.
        # 옷장에 남은 조합이 있는데 개수가 모자라면 결정적 페어링으로 채운다.
        if len(combos) < max_combos:
            short = max_combos - len(combos)
            for extra in fallback_combos(items, anchor, short, tone, seen, uniq_styles, profile, include_ids):
                key = tuple(sorted(extra["item_ids"]))
                if key in seen:
                    continue
                seen.add(key)
                combos.append(extra)
                if len(combos) >= max_combos:
                    break
            print(f"[recommend] topped up {len(combos) - (max_combos - short)} combo(s) from wardrobe pairs", flush=True)
        combos = _diversify_combo_bases(combos, valid, max_combos)
        combos = _finish_combos(combos, items, wish_combos, profile, exclude_wishes)
        print(f"[recommend] ok via=ai combos={len(combos)}", flush=True)
        return combos
    except Exception as exc:  # noqa: BLE001
        print(f"[recommend] ai call failed: {exc} — fallback", flush=True)
        combos = fallback_combos(items, anchor, max_combos, tone, exclude_keys, uniq_styles, profile, include_ids)
        combos = _diversify_combo_bases(combos, by_id, max_combos)
        return _finish_combos(combos, items, wish_combos, profile, exclude_wishes)


def _item_bucket(item: dict[str, Any]) -> str:
    cat = (item.get("category") or "").lower()
    if cat in ("top", "상의", "outer", "아우터"):
        return "top"
    if cat in ("bottom", "하의", "skirt", "스커트"):
        return "bottom"
    if cat in ("dress", "원피스"):
        return "dress"
    if cat in ("shoes", "신발"):
        return "shoes"
    return "other"


def _combo_has_top_and_bottom(
    ids: list[str], by_id: dict[str, Any], wish: dict[str, Any] | None = None
) -> bool:
    """상의(또는 아우터/원피스) + 하의(또는 원피스) 필수. 제안 아이템도 한 자리로 센다."""
    buckets = [_item_bucket(by_id[i]) for i in ids if i in by_id]
    if wish:
        buckets.append(_item_bucket(wish))
    if "dress" in buckets:
        return True
    return ("top" in buckets) and ("bottom" in buckets)


def _garment_slot(item: dict[str, Any]) -> str:
    """레이어 여부와 무관하게 같은 카테고리 옷은 한 코디에 한 개만 둔다."""
    cat = str(item.get("category") or "").strip().lower()
    slots = {
        "top": "top", "상의": "top", "outer": "outer", "아우터": "outer",
        "bottom": "bottom", "하의": "bottom", "skirt": "skirt", "스커트": "skirt",
        "dress": "dress", "원피스": "dress", "shoes": "shoes", "신발": "shoes",
        "bag": "bag", "가방": "bag", "hat": "hat", "모자": "hat",
        "misc": "misc", "기타": "misc",
    }
    return slots.get(cat, cat or "other")


def _validate_picked_outfit(ids: list[str], by_id: dict[str, Any]) -> None:
    picked = list(dict.fromkeys(ids))
    if not picked:
        return
    if any(item_id not in by_id for item_id in picked):
        raise HTTPException(status_code=400, detail="옷장에 있는 아이템만 골라 주세요. 보관하거나 삭제한 옷은 선택 해제해 주세요.")
    issues = []
    if len(picked) > 6:
        issues.append(f"한 코디에는 최대 6개까지 고를 수 있어요. {len(picked) - 6}개를 선택 해제해 주세요.")
    groups: dict[str, list[dict[str, Any]]] = {}
    for item_id in picked:
        item = by_id[item_id]
        groups.setdefault(_category_key(item.get("category")), []).append(item)
    for category, rows in groups.items():
        if len(rows) > 1:
            issues.append(f"{_category_display(category)} {len(rows)}개 중 1개만 남겨 주세요")
    if "bottom" in groups and "skirt" in groups:
        issues.append("하의와 스커트 중 하나를 선택 해제해 주세요.")
    if "dress" in groups and any(category in groups for category in ("top", "bottom", "skirt")):
        issues.append("원피스로 만들려면 상의·하의·스커트를 선택 해제해 주세요.")
    if issues:
        raise HTTPException(status_code=400, detail="\n\n".join(issues))


def _combo_has_unique_garment_slots(
    ids: list[str], by_id: dict[str, Any], wish: dict[str, Any] | None = None,
) -> bool:
    slots = [_garment_slot(by_id[i]) for i in ids if i in by_id]
    if wish:
        slots.append(_garment_slot(wish))
    return len(slots) == len(set(slots))


def _dedupe_combo_garment_slots(combo: dict[str, Any], by_id: dict[str, Any]) -> None:
    """보정 단계에서 다시 붙은 같은 카테고리 아이템은 첫 아이템만 남긴다."""
    kept: list[str] = []
    seen: set[str] = set()
    for item_id in combo.get("item_ids") or []:
        if item_id not in by_id:
            continue
        slot = _garment_slot(by_id[item_id])
        if slot in seen:
            continue
        seen.add(slot)
        kept.append(item_id)
    combo["item_ids"] = kept


def _combo_core_key(ids: list[str], by_id: dict[str, Any]) -> tuple[str, ...]:
    """소품·신발을 빼고 코디의 골격(상의+하의 또는 원피스)을 비교한다."""
    core = []
    for item_id in ids:
        item = by_id.get(item_id)
        if not item:
            continue
        if _item_bucket(item) in ("top", "bottom", "dress"):
            core.append(str(item_id))
    return tuple(sorted(core))


def _combo_has_shoes(
    ids: list[str], by_id: dict[str, Any], wish: dict[str, Any] | None = None
) -> bool:
    if _combo_has_category(ids, by_id, ("shoes", "신발")):
        return True
    return bool(wish) and _item_bucket(wish) == "shoes"


def _combo_is_wearable(
    ids: list[str], by_id: dict[str, Any], wish: dict[str, Any] | None = None
) -> bool:
    """상의·하의(또는 원피스) + 신발. 옷장에 신발이 있으면 옷장에서, 없으면 wish로."""
    return (
        _combo_has_top_and_bottom(ids, by_id, wish)
        and _combo_has_shoes(ids, by_id, wish)
        and _combo_has_unique_garment_slots(ids, by_id, wish)
        and _combo_style_compatible(ids, by_id, wish)
    )


def _is_accent(item: dict[str, Any] | None) -> bool:
    if not item:
        return False
    cat = str(item.get("category") or "").strip().lower()
    return cat in (
        "bag", "가방", "hat", "모자", "misc", "기타",
        "outer", "아우터", "accessory", "액세서리", "소품",
    )


def _combo_has_category(ids: list[str], by_id: dict[str, Any], keys: tuple[str, ...]) -> bool:
    for i in ids:
        it = by_id.get(i) or {}
        cat = str(it.get("category") or "").lower()
        if cat in keys or _item_bucket(it) in keys:
            return True
    return False


def _wish_slot_key(item: dict[str, Any] | None) -> str:
    """wish가 차지하는 한 자리. 신발끼리·가방끼리만 겹친다."""
    if not item:
        return ""
    return _garment_slot(item)


def _gap_wish(
    ids: list[str], by_id: dict[str, Any], slot: int = 0,
    avoid_wishes: set[tuple[str, str, str]] | None = None,
) -> dict[str, Any]:
    """옷장 조합에서 실제로 비는 스타일링 자리를 채울 제안 아이템."""
    slots = {_garment_slot(by_id[item_id]) for item_id in ids if item_id in by_id}
    if "top" not in slots:
        preferred = "top"
    elif "bottom" not in slots:
        preferred = "bottom"
    elif "shoes" not in slots:
        preferred = "shoes"
    elif "outer" not in slots:
        preferred = "outer"
    elif "misc" not in slots:
        preferred = "misc"
    elif "bag" not in slots:
        preferred = "bag"
    else:
        preferred = ""
    primary = [item for item in _WISH_GAP_ITEMS if item["category"] == preferred]
    ranked = primary[:]
    # 모든 자리가 찬 경우에도 최근 제안과 겹치지 않는 완성도용 아이템을 고른다.
    ranked.extend(x for x in _WISH_GAP_ITEMS if x not in ranked)
    recent = avoid_wishes or set()
    recent_styles = {
        (key[0], key[2]) for key in recent if key and len(key) >= 3
    }
    def is_recent(item: dict[str, Any]) -> bool:
        key = _wish_key(item)
        return key in recent or (key[0], key[2]) in recent_styles
    fresh_primary = [item for item in primary if not is_recent(item)]
    available_primary = [item for item in primary if _wish_key(item) not in recent]
    fresh = [item for item in ranked if not is_recent(item)]
    available = [item for item in ranked if _wish_key(item) not in recent]
    # 같은 역할의 새 아이템을 최우선으로 고르고, 없을 때만 같은 역할의
    # 이름이 다른 후보, 다른 역할의 새 후보, 마지막으로 기존 후보 순서로 완화한다.
    choices = fresh_primary or available_primary or fresh or available or primary or ranked
    seed = sum(ord(ch) for item_id in sorted(map(str, ids)) for ch in item_id)
    pick = choices[(seed + slot) % len(choices)]
    return dict(pick)


def _apply_wish_slot(combo: dict[str, Any], by_id: dict[str, Any]) -> None:
    """wish가 이미 있는 자리면: 상의·하의·신발은 옷장을 지키고 wish를 다른 자리로,
    가방·모자 같은 소품만 옷장 쪽을 뺀다."""
    wish = combo.get("wish")
    if not isinstance(wish, dict):
        return
    ids = list(combo.get("item_ids") or [])
    slot = _wish_slot_key(wish)
    if not slot:
        return
    overlap = [i for i in ids if i in by_id and _wish_slot_key(by_id[i]) == slot]
    if not overlap:
        return
    if slot in ("shoes", "top", "bottom", "dress"):
        alt = _gap_wish(ids, by_id, 0)
        if alt and _wish_slot_key(alt) != slot:
            combo["wish"] = alt
            _apply_wish_slot(combo, by_id)
        else:
            combo.pop("wish", None)
        return
    stripped = [i for i in ids if i not in overlap]
    if _combo_has_top_and_bottom(stripped, by_id, wish):
        combo["item_ids"] = stripped
        return
    alt = _gap_wish(ids, by_id, 0)
    if alt and _wish_slot_key(alt) != slot:
        combo["wish"] = alt
        _apply_wish_slot(combo, by_id)


def _pin_wishes_to_tail(
    combos: list[dict[str, Any]], wish_combos: int, by_id: dict[str, Any],
    exclude_wishes: list[dict[str, Any]] | None = None,
) -> None:
    """wish는 마지막 n장에만. 모델이 앞 카드에 넣었으면 뒤로 옮긴다."""
    collected: list[dict[str, Any]] = []
    for combo in combos:
        wish = combo.pop("wish", None)
        if isinstance(wish, dict):
            collected.append(wish)
    n = max(0, min(int(wish_combos or 0), len(combos)))
    if not n or not combos:
        return
    while len(collected) < n:
        collected.append(_gap_wish(combos[-1].get("item_ids") or [], by_id, len(collected)))
    used = {
        _wish_key(wish) for wish in (exclude_wishes or [])
        if _wish_key(wish) != ("", "", "")
    }
    use: list[dict[str, Any]] = []
    for wish in collected:
        key = _wish_key(wish)
        if key in used:
            continue
        used.add(key)
        use.append(wish)
        if len(use) >= n:
            break
    while len(use) < n:
        wish = _gap_wish(combos[-1].get("item_ids") or [], by_id, len(use), used)
        use.append(wish)
        used.add(_wish_key(wish))
    for i, wish in enumerate(use):
        combo = combos[len(combos) - n + i]
        combo["wish"] = wish
        _apply_wish_slot(combo, by_id)


def _fill_wish_quota(
    combos: list[dict[str, Any]], wish_combos: int, by_id: dict[str, Any],
    exclude_wishes: list[dict[str, Any]] | None = None,
) -> None:
    _pin_wishes_to_tail(combos, wish_combos, by_id, exclude_wishes)


_SHOE_ROTATE_SLACK = 3.0
_SHOE_ROTATE_PENALTY = 3.5
_SHOE_REPEAT_SLACK = 5.0
_SHOE_REPEAT_LIMIT = 2


def _combo_shoe_id(ids: list[str], by_id: dict[str, Any]) -> str | None:
    for item_id in ids:
        it = by_id.get(item_id)
        if it and _item_bucket(it) == "shoes":
            return item_id
    return None


def _shoe_pair_score(
    shoe: dict[str, Any],
    top: dict[str, Any] | None,
    bottom: dict[str, Any] | None,
    profile: dict[str, Any] | None,
    now: datetime | None = None,
) -> float:
    score = 0.0
    if bottom:
        score += _pair_score(bottom, shoe, profile)
    if top:
        score += _pair_score(top, shoe, profile)
    if _offseason_shoe(shoe, now):
        score -= 5.0
    return score


def _pick_rotating_shoe(
    shoes: list[dict[str, Any]],
    top: dict[str, Any] | None,
    bottom: dict[str, Any] | None,
    profile: dict[str, Any] | None,
    used_counts: dict[str, int] | None = None,
) -> dict[str, Any] | None:
    """맞는 신발 중에서 이미 많이 쓴 켤레를 뒤로 미룬다.

    격식 충돌이 큰 후보는 후보에서 빼서, 카고에 첼시를 억지로 넣지 않는다.
    """
    if not shoes:
        return None
    used_counts = used_counts or {}
    ranked = [
        (sh, _shoe_pair_score(sh, top, bottom, profile)) for sh in shoes
        if not any(_pair_is_forbidden(piece, sh) for piece in (top, bottom) if piece)
    ]
    if not ranked:
        return None
    best = max(score for _sh, score in ranked)
    pool = [(sh, score) for sh, score in ranked if score >= best - _SHOE_ROTATE_SLACK]
    in_season = [(sh, score) for sh, score in pool if not _offseason_shoe(sh)]
    if in_season:
        pool = in_season
    # 가장 잘 어울리는 신발은 두 코디까지 허용한다. 다만 세 번째부터는 비슷하게
    # 어울리는 다른 켤레를 먼저 고른다. 매 카드에 다른 신발을 억지로 넣는 대신,
    # 한 켤레가 전부를 차지하는 결과만 막는다.
    rotation_pool = [
        (sh, score) for sh, score in ranked
        if not _offseason_shoe(sh)
        and score >= best - _SHOE_REPEAT_SLACK
        and not any(
            _pair_clash(piece, sh) <= -5.0
            for piece in (top, bottom)
            if piece
        )
    ]
    under_limit = [
        row for row in rotation_pool
        if used_counts.get(row[0]["id"], 0) < _SHOE_REPEAT_LIMIT
    ]
    if under_limit:
        return max(
            under_limit,
            key=lambda row: row[1] - _SHOE_ROTATE_PENALTY * used_counts.get(row[0]["id"], 0),
        )[0]
    return max(
        pool,
        key=lambda row: row[1] - _SHOE_ROTATE_PENALTY * used_counts.get(row[0]["id"], 0),
    )[0]


def _combo_top_bottom(
    ids: list[str], by_id: dict[str, Any],
) -> tuple[dict[str, Any] | None, dict[str, Any] | None]:
    top = next((by_id[i] for i in ids if _item_bucket(by_id[i]) in ("top", "dress", "outer")), None)
    bottom = next((by_id[i] for i in ids if _item_bucket(by_id[i]) in ("bottom", "dress")), None)
    return top, bottom


def _ensure_core_slots(
    combo: dict[str, Any],
    by_id: dict[str, Any],
    extras: list[dict[str, Any]],
    want_accent: bool,
    profile: dict[str, Any] | None = None,
    used_shoes: dict[str, int] | None = None,
) -> None:
    """상의·하의 다음에 신발을 붙이고, 단조로움을 피하려고 소품을 가끔 더한다."""
    ids = [i for i in (combo.get("item_ids") or []) if i in by_id]
    if not _combo_has_category(ids, by_id, ("shoes", "신발")):
        shoes = [it for it in by_id.values() if _item_bucket(it) == "shoes"]
        if shoes:
            top, bottom = _combo_top_bottom(ids, by_id)
            shoe = _pick_rotating_shoe(shoes, top, bottom, profile, used_shoes)
            if shoe and shoe["id"] not in ids:
                ids.append(shoe["id"])
                if used_shoes is not None:
                    used_shoes[shoe["id"]] = used_shoes.get(shoe["id"], 0) + 1
    if want_accent and not any(_is_accent(by_id[i]) for i in ids if i in by_id):
        top, bottom = _combo_top_bottom(ids, by_id)
        if top and bottom:
            extra = _pick_styling_accent(
                [e for e in extras if e.get("id") not in ids],
                top,
                bottom,
                sum(ord(c) for c in "".join(ids)),
            )
            if extra:
                ids.append(extra["id"])
    combo["item_ids"] = ids[:5]


def _rebalance_combo_shoes(
    combos: list[dict[str, Any]],
    by_id: dict[str, Any],
    profile: dict[str, Any] | None,
) -> None:
    """이미 붙은 신발이 한 켤레로 몰리면, 맞는 다른 켤레로 갈아 끼운다."""
    shoes = [it for it in by_id.values() if _item_bucket(it) == "shoes"]
    if len(shoes) < 2:
        return
    used: dict[str, int] = {}
    for combo in combos:
        sid = _combo_shoe_id(combo.get("item_ids") or [], by_id)
        if sid:
            used[sid] = used.get(sid, 0) + 1
    repeat_cap = _SHOE_REPEAT_LIMIT
    for combo in combos:
        ids = [i for i in (combo.get("item_ids") or []) if i in by_id]
        sid = _combo_shoe_id(ids, by_id)
        if not sid or used.get(sid, 0) <= 1:
            continue
        if used[sid] <= repeat_cap:
            continue
        top, bottom = _combo_top_bottom(ids, by_id)
        alt = _pick_rotating_shoe(shoes, top, bottom, profile, used)
        if not alt or alt["id"] == sid:
            continue
        used[sid] -= 1
        used[alt["id"]] = used.get(alt["id"], 0) + 1
        combo["item_ids"] = [alt["id"] if i == sid else i for i in (combo.get("item_ids") or [])]


def _replace_offseason_shoes(
    combos: list[dict[str, Any]],
    by_id: dict[str, Any],
    profile: dict[str, Any] | None,
    used_shoes: dict[str, int],
) -> None:
    """GPT가 쪼리를 골라도, 지금 계절이 여름이 아니면 다른 켤레로 바꾼다."""
    shoes = [it for it in by_id.values() if _item_bucket(it) == "shoes"]
    alts = [sh for sh in shoes if not _offseason_shoe(sh)]
    if not alts:
        return
    for combo in combos:
        ids = [i for i in (combo.get("item_ids") or []) if i in by_id]
        sid = _combo_shoe_id(ids, by_id)
        if not sid or not _offseason_shoe(by_id[sid]):
            continue
        top, bottom = _combo_top_bottom(ids, by_id)
        alt = _pick_rotating_shoe(alts, top, bottom, profile, used_shoes)
        if not alt or alt["id"] == sid:
            continue
        used_shoes[sid] = max(0, used_shoes.get(sid, 1) - 1)
        used_shoes[alt["id"]] = used_shoes.get(alt["id"], 0) + 1
        combo["item_ids"] = [alt["id"] if i == sid else i for i in ids]


def _finish_combos(
    combos: list[dict[str, Any]],
    items: list[dict[str, Any]],
    wish_combos: int,
    profile: dict[str, Any] | None,
    exclude_wishes: list[dict[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    """추천 결과를 입을 수 있는 코디로 맞춘다: 신발 필수, 소품 섞기, wish는 맨 뒤."""
    by_id = {item["id"]: item for item in items}
    extras = [it for it in items if _is_accent(it)]
    used_shoes: dict[str, int] = {}
    for combo in combos:
        sid = _combo_shoe_id(combo.get("item_ids") or [], by_id)
        if sid:
            used_shoes[sid] = used_shoes.get(sid, 0) + 1
    for combo in combos:
        ids = combo.get("item_ids") or []
        want = (sum(ord(c) for c in "".join(ids)) % 3) == 0
        _ensure_core_slots(combo, by_id, extras, want, profile, used_shoes)
        top, bottom = _combo_top_bottom(combo.get("item_ids") or [], by_id)
        if top and bottom:
            combo["item_ids"] = [
                item_id for item_id in (combo.get("item_ids") or [])
                if not (
                    item_id in by_id
                    and _clue_has(_item_clue(by_id[item_id]), ("모자", "캡", "버킷", "비니", "hat"))
                    and _accent_fit_score(by_id[item_id], top, bottom) < 2.0
                )
            ]
            wish = combo.get("wish")
            if (
                isinstance(wish, dict)
                and _clue_has(_item_clue(wish), ("모자", "캡", "버킷", "비니", "hat"))
                and _accent_fit_score(wish, top, bottom) < 2.0
            ):
                combo.pop("wish", None)
        _dedupe_combo_garment_slots(combo, by_id)
    _rebalance_combo_shoes(combos, by_id, profile)
    _replace_offseason_shoes(combos, by_id, profile, used_shoes)
    _fill_wish_quota(combos, wish_combos, by_id, exclude_wishes)
    ok = [
        c for c in combos
        if _combo_is_wearable(c.get("item_ids") or [], by_id, c.get("wish"))
    ]
    return ok


_NEUTRAL_COLORS = ("블랙", "화이트", "그레이", "네이비", "아이보리", "베이지", "차콜")
_SUMMER_SHOE = ("쪼리", "플립플랍", "플립플롭", "샌들", "슬리퍼", "슬라이드")


def _calendar_seasons(now: datetime | None = None) -> set[str]:
    """KST 달력 기준 지금 계절. 9월은 가을로 본다."""
    kst = timezone(timedelta(hours=9))
    d = now or datetime.now(timezone.utc)
    if d.tzinfo is None:
        d = d.replace(tzinfo=timezone.utc)
    month = d.astimezone(kst).month
    if month in (3, 4, 5):
        return {"spring"}
    if month in (6, 7, 8):
        return {"summer"}
    if month in (9, 10, 11):
        return {"autumn"}
    return {"winter"}


def _coord_season_note(now: datetime | None = None) -> str:
    kst = timezone(timedelta(hours=9))
    d = now or datetime.now(timezone.utc)
    if d.tzinfo is None:
        d = d.replace(tzinfo=timezone.utc)
    local = d.astimezone(kst)
    names = {"spring": "봄", "summer": "여름", "autumn": "가을", "winter": "겨울"}
    season = "·".join(names[s] for s in sorted(_calendar_seasons(now)))
    extra = ""
    if "summer" not in _calendar_seasons(now):
        extra = " 쪼리·슬리퍼·샌들·슬라이드는 넣지 말 것."
    return f"오늘(KST) {local.month}월 {local.day}일, 계절 {season}.{extra}\n"


def _coord_weather_note(weather: dict[str, Any] | None = None) -> str:
    """실제 기온이 있으면 계절보다 우선하는 착장 힌트로 쓴다."""
    if not isinstance(weather, dict):
        return ""
    temp, hi, lo = weather.get("temp"), weather.get("hi"), weather.get("lo")
    try:
        temp = round(float(temp))
        hi = round(float(hi))
        lo = round(float(lo))
    except (TypeError, ValueError):
        return ""
    cond = str(weather.get("cond") or "").strip()
    guidance = ""
    if hi >= 25:
        guidance = "낮에는 덥다. 패딩·두꺼운 울·기모·무거운 코트는 피한다."
    elif lo <= 8:
        guidance = "아침·밤이 춥다. 반팔 단독·민소매·얇은 린넨만의 코디는 피한다."
    city = str(weather.get("city") or "현재 위치")
    feels = weather.get("feels")
    try:
        feels_note = f", 체감 {round(float(feels))}°C" if feels is not None else ""
    except (TypeError, ValueError):
        feels_note = ""
    return f"실제 {city} 날씨: 현재 {temp}°C{feels_note}, 최고 {hi}°C, 최저 {lo}°C{(' · ' + cond) if cond else ''}. {guidance}\n"


def _weather_item_penalty(item: dict[str, Any], weather: dict[str, Any] | None) -> float:
    if not isinstance(weather, dict):
        return 0.0
    try:
        temp = float(weather.get("temp"))
        feels = float(weather.get("feels") if weather.get("feels") is not None else temp)
        hi, lo = float(weather.get("hi")), float(weather.get("lo"))
    except (TypeError, ValueError):
        return 0.0
    clue = _item_clue(item)
    daytime = max(temp, feels, hi)
    cond = str(weather.get("cond") or "")
    seasons = {
        str(season).strip().lower()
        for season in ((item.get("metadata") or {}).get("seasons") or [])
        if str(season).strip()
    }
    # 계절 태그가 분명한 옷은 달력보다 실제 체감 기온을 먼저 따른다. 겨울에
    # 여름 전용 옷을 다양성 때문에 끼워 넣거나, 더운 날 겨울 전용 옷을 고르는 일을 막는다.
    if min(lo, feels) <= 12 and seasons == {"summer"}:
        return -9.0
    if daytime >= 24 and seasons == {"winter"}:
        return -9.0
    if daytime >= 25 and _clue_has(clue, ("패딩", "기모", "플리스", "퍼", "두꺼운 울", "헤비", "롱코트")):
        return -8.0
    if min(lo, feels) <= 8 and _clue_has(clue, ("민소매", "나시", "반바지", "숏팬츠", "린넨", "메시")):
        return -8.0
    if any(token in cond for token in ("비", "소나기", "눈", "뇌우")) and _clue_has(
        clue, ("스웨이드", "캔버스", "메쉬", "화이트 스니커", "흰 운동화")
    ):
        return -3.0
    return 0.0


def _is_summer_shoe(item: dict[str, Any]) -> bool:
    seasons = {(str(s) or "").strip().lower() for s in ((item.get("metadata") or {}).get("seasons") or [])}
    seasons.discard("")
    if seasons and seasons <= {"summer"}:
        return True
    return _clue_has(_item_clue(item), _SUMMER_SHOE)


def _offseason_shoe(item: dict[str, Any], now: datetime | None = None) -> bool:
    return "summer" not in _calendar_seasons(now) and _is_summer_shoe(item)


def _pair_score(a: dict[str, Any], b: dict[str, Any], profile: dict[str, Any] | None) -> float:
    """두 아이템이 같은 코디에 들어갈 만한지 점수로 본다(규칙 기반 경로용).

    AI가 실패하거나 개수가 모자랄 때 쓰는 페어링이 '상의 목록 × 하의 목록 첫 조합'
    이어서, 정장 슬랙스에 트레이닝 후디가 붙는 식이었다. 숨은 속성으로 걸러낸다.
    """
    sa, sb = _row_style(a), _row_style(b)
    score = 0.0
    fa, fb = sa.get("formality"), sb.get("formality")
    if isinstance(fa, int) and isinstance(fb, int):
        gap = abs(fa - fb)
        score += 2.0 if gap <= 1 else (-1.0 if gap == 2 else -4.0)
    styles_a, styles_b = set(sa.get("styles") or []), set(sb.get("styles") or [])
    if styles_a and styles_b:
        score += 1.0 if styles_a & styles_b else -1.5
    ta, tb = sa.get("tone"), sb.get("tone")
    if ta and tb:
        score += 1.0 if (ta == tb or "neutral" in (ta, tb)) else -1.5
    pa, pb = sa.get("pattern", "solid"), sb.get("pattern", "solid")
    if pa != "solid" and pb != "solid":
        score -= 2.0
    big = {"oversized", "wide", "relaxed"}
    if sa.get("fit") in big and sb.get("fit") in big:
        score -= 1.0
    seasons_a = set((a.get("metadata") or {}).get("seasons") or [])
    seasons_b = set((b.get("metadata") or {}).get("seasons") or [])
    if seasons_a and seasons_b and not (seasons_a & seasons_b):
        score -= 1.5
    # 퍼스널 컬러는 얼굴에 닿는 쪽(a=상의)만 본다
    pc = _PC_GUIDE.get(str((profile or {}).get("personal_color") or "").strip())
    if pc:
        _name, tone, depth, chroma = pc
        if sa.get("tone") == tone:
            score += 1.0
        if sa.get("depth") == depth:
            score += 0.5
        if sa.get("chroma") == chroma:
            score += 0.5
    fit_pref = {"슬림": "slim", "레귤러": "regular", "오버핏": "oversized"}.get(
        str((profile or {}).get("fit") or "").strip()
    )
    if fit_pref and sa.get("fit"):
        score += 1.0 if sa["fit"] == fit_pref else -0.35
    palette_ids = {str(p).strip() for p in ((profile or {}).get("palettes") or []) if str(p).strip()}
    top_clue = f"{a.get('color') or ''} {_item_clue(a)}"
    if any(_clue_has(top_clue, _PALETTE_COLOR_HINTS.get(p, ())) for p in palette_ids):
        score += 0.75
    # 색이 둘 다 튀면 감점, 한쪽이 무채색이면 가점
    ca, cb = str(a.get("color") or ""), str(b.get("color") or "")
    if any(n in ca for n in _NEUTRAL_COLORS) or any(n in cb for n in _NEUTRAL_COLORS):
        score += 0.5
    score += _pair_clash(a, b)
    score += _weather_item_penalty(a, (profile or {}).get("weather"))
    score += _weather_item_penalty(b, (profile or {}).get("weather"))
    return score


def _pair_style_preference(a: dict[str, Any], b: dict[str, Any], desired: list[str] | None) -> float:
    """선호 무드는 카드 라벨이 아니라 실제 옷장 페어링 순서에 쓴다."""
    wanted = {str(style).strip() for style in (desired or []) if str(style).strip()}
    if not wanted:
        return 0.0
    item_styles = set(_row_style(a).get("styles") or []) | set(_row_style(b).get("styles") or [])
    if not item_styles:
        return 0.0
    matched = len(wanted & item_styles)
    return 1.25 * matched if matched else -0.6


def _item_clue(item: dict[str, Any]) -> str:
    st = _row_style(item)
    details = st.get("details") if isinstance(st.get("details"), list) else []
    return " ".join(
        str(x) for x in (
            item.get("name"), item.get("category"), item.get("brand"),
            st.get("subtype"), st.get("material"), *details,
        ) if x
    ).lower()


def _accent_fit_score(
    accent: dict[str, Any], top: dict[str, Any], bottom: dict[str, Any],
) -> float:
    """소품을 채우지 않고, 해당 골격에 자연스러운지 판단한다."""
    if _pair_is_forbidden(accent, top) or _pair_is_forbidden(accent, bottom):
        return -8.0
    clue = _item_clue(accent)
    base = f"{_item_clue(top)} {_item_clue(bottom)}"
    if _clue_has(clue, ("모자", "캡", "버킷", "비니", "hat")):
        # 데님·스니커만으로는 세미 비즈니스에도 섞여 나온다. 모자는 명백한
        # 스트리트/스포티 근거가 있을 때만 허용한다.
        if not _clue_has(base, ("후디", "후드", "스트리트", "스포티", "카고", "조거", "트랙", "러닝", "그래픽 티")):
            return -5.0
        return 2.5
    if _clue_has(clue, ("가방", "백", "bag")):
        return 1.5 if _clue_has(base, ("캐주얼", "데님", "셔츠", "티셔츠", "니트", "스니커", "운동화")) else 0.5
    if _clue_has(clue, ("아우터", "자켓", "재킷", "코트", "가디건", "점퍼", "outer")):
        return 1.5 if not _clue_has(base, ("반팔", "민소매", "한여름")) else 0.0
    return 0.5


def _pick_styling_accent(
    extras: list[dict[str, Any]], top: dict[str, Any], bottom: dict[str, Any], salt: int,
) -> dict[str, Any] | None:
    ranked = sorted(
        ((item, _accent_fit_score(item, top, bottom)) for item in extras),
        key=lambda row: (-row[1], (salt + sum(ord(c) for c in row[0]["id"])) % 997),
    )
    if not ranked or ranked[0][1] < 1.0:
        return None
    best = [row for row in ranked if row[1] >= ranked[0][1] - 0.5]
    return best[salt % len(best)][0]


_CLASH_DRESS_SHOE = ("첼시", "로퍼", "더비", "구두", "힐", "펌프스", "옥스퍼드화", "워커")
_CLASH_SPORT_SHOE = ("스니커", "운동화", "러닝", "조던", "삼바", "가젤", "슬립온", "캔버스")
_CLASH_ATH_BOTTOM = ("카고", "조거", "추리닝", "스웻", "스웨트", "트레이닝", "트랙 팬츠", "트랙팬츠", "스웻팬츠", "cargo", "jogger", "sweatpants", "track pants")
_CLASH_TAILOR_BOTTOM = ("슬랙스", "수트", "정장", "핀턱", "치노")
_CLASH_DRESS_TOP = ("셔츠", "옥스퍼드", "블라우스", "드레스셔츠")
_CLASH_DRESS_OUTER = ("코트", "트렌치", "블레이저", "재킷", "자켓")
_CLASH_ATH_TOP = ("후디", "후드", "스웻", "트레이닝", "바람막이")


def _clue_has(clue: str, keys: tuple[str, ...]) -> bool:
    return any(k in clue for k in keys)


def _pair_is_forbidden(a: dict[str, Any], b: dict[str, Any]) -> bool:
    ca, cb = _item_clue(a), _item_clue(b)
    sa, sb = _row_style(a), _row_style(b)
    fa, fb = sa.get("formality"), sb.get("formality")
    if isinstance(fa, (int, float)) and isinstance(fb, (int, float)) and abs(fa - fb) > 2:
        return True
    for piece, bottom, clue, bottom_clue in ((a, b, ca, cb), (b, a, cb, ca)):
        bottom_style = _row_style(bottom)
        athletic = _clue_has(bottom_clue, _CLASH_ATH_BOTTOM) or (
            bottom_style.get("formality") == 1
            and "sporty" in (bottom_style.get("styles") or [])
        )
        if _item_bucket(bottom) != "bottom" or not athletic:
            continue
        bucket = _item_bucket(piece)
        if bucket == "shoes" and _clue_has(clue, _CLASH_DRESS_SHOE):
            return True
        if bucket != "top":
            continue
        knit = _clue_has(clue, ("니트", "스웨터", "가디건", "터틀넥", "knit", "sweater", "cardigan"))
        smart_shirt = _clue_has(clue, _CLASH_DRESS_TOP) and not _clue_has(clue, ("티셔츠", "티 셔츠", "t-shirt", "tshirt"))
        if knit or smart_shirt or _clue_has(clue, _CLASH_DRESS_OUTER):
            return True
    return False


def _combo_style_compatible(
    ids: list[str], by_id: dict[str, Any], wish: dict[str, Any] | None = None,
) -> bool:
    pieces = [by_id[i] for i in ids if i in by_id]
    if wish:
        pieces.append(wish)
    return not any(
        _pair_is_forbidden(a, b)
        for index, a in enumerate(pieces)
        for b in pieces[index + 1:]
    )


def _pair_clash(a: dict[str, Any], b: dict[str, Any]) -> float:
    """이름·종류만 봐도 아는 비상식 조합. 속성 비어 있는 옛 옷장도 걸러진다."""
    ca, cb = _item_clue(a), _item_clue(b)
    score = 0.0
    dress_shoe = _clue_has(ca, _CLASH_DRESS_SHOE) or _clue_has(cb, _CLASH_DRESS_SHOE)
    sport_shoe = _clue_has(ca, _CLASH_SPORT_SHOE) or _clue_has(cb, _CLASH_SPORT_SHOE)
    ath_bottom = _clue_has(ca, _CLASH_ATH_BOTTOM) or _clue_has(cb, _CLASH_ATH_BOTTOM)
    tailor_bottom = _clue_has(ca, _CLASH_TAILOR_BOTTOM) or _clue_has(cb, _CLASH_TAILOR_BOTTOM)
    dress_top = _clue_has(ca, _CLASH_DRESS_TOP) or _clue_has(cb, _CLASH_DRESS_TOP)
    dress_outer = _clue_has(ca, _CLASH_DRESS_OUTER) or _clue_has(cb, _CLASH_DRESS_OUTER)
    ath_top = _clue_has(ca, _CLASH_ATH_TOP) or _clue_has(cb, _CLASH_ATH_TOP)
    if dress_shoe and ath_bottom:
        score -= 6.0
    if dress_top and ath_bottom:
        score -= 4.0
    if dress_outer and ath_bottom:
        score -= 8.0
    if ath_top and tailor_bottom:
        score -= 3.0
    if sport_shoe and tailor_bottom:
        score -= 0.5
    return score


def fallback_combos(
    items: list[dict[str, Any]],
    anchor: dict[str, Any] | None,
    max_combos: int,
    mood: str = "내 옷장 기반 추천",
    exclude_keys: set[tuple[str, ...]] | None = None,
    styles: list[str] | None = None,
    profile: dict[str, Any] | None = None,
    include_ids: list[str] | None = None,
) -> list[dict[str, Any]]:
    """상품컷 카드용의 단순한 옷장 조합만 만든다.

    한 카드에는 상의(또는 아우터)·하의·신발을 하나씩만 넣는다. 가방·모자 등은
    상품컷의 배치를 가리고 조합을 불안정하게 만들기 때문에 여기서는 넣지 않는다.
    """
    tops = [i for i in items if _item_bucket(i) == "top"]
    bottoms = [i for i in items if _item_bucket(i) == "bottom"]
    shoes = [i for i in items if _item_bucket(i) == "shoes"]
    by_id = {i["id"]: i for i in items}
    combos: list[dict[str, Any]] = []
    seen: set[tuple[str, ...]] = set(exclude_keys or ())
    style_cycle = [s for s in (styles or []) if s] or []

    must = [str(i) for i in (include_ids or []) if str(i) in by_id]

    def _push(ids: list[str], label: str) -> None:
        if len(ids) < 2:
            return
        if anchor and anchor["id"] not in ids:
            ids = [anchor["id"], *[x for x in ids if x != anchor["id"]]]
        for keep in reversed(must):
            if keep not in ids:
                ids = [keep, *ids]
        if not _combo_has_top_and_bottom(ids, by_id) or not _combo_has_unique_garment_slots(ids, by_id) or not _combo_style_compatible(ids, by_id):
            return
        key = tuple(sorted(ids[:5]))
        if key in seen:
            return
        seen.add(key)
        assigned = [style_cycle[len(combos) % len(style_cycle)]] if style_cycle else []
        combos.append({
            "label": label,
            "mood": (_style_tone(assigned[0]) if assigned else mood),
            "styles": assigned,
            "item_ids": ids[:5],
        })

    # 점수가 높은 페어부터. 같은 상의가 연달아 나오지 않게 살짝 흩는다.
    pairs = [
        (t, b, _pair_score(t, b, profile) + _pair_style_preference(t, b, styles))
        for t in tops
        for b in bottoms
        if t["id"] != b["id"]
        and not _pair_is_forbidden(t, b)
    ]
    pairs.sort(key=lambda x: -x[2])
    decent = [p for p in pairs if p[2] >= -1.5]
    walk = decent
    excluded_cores = {
        _combo_core_key(list(ids), by_id)
        for ids in (exclude_keys or ())
        if ids
    }
    excluded_cores.discard(())
    # 최근 코디와 같은 상·하의는 신발·가방만 달라도 뒤로 미룬다. 다른 골격이
    # 하나라도 있으면 그쪽을 먼저 쓰고, 옷이 정말 부족할 때만 다시 허용한다.
    fresh = [p for p in walk if _combo_core_key([p[0]["id"], p[1]["id"]], by_id) not in excluded_cores]
    stale = [p for p in walk if _combo_core_key([p[0]["id"], p[1]["id"]], by_id) in excluded_cores]
    recent_top_variants = {
        _combo_top_variant_key(by_id[item_id])
        for ids in (exclude_keys or ())
        for item_id in ids
        if item_id in by_id and _item_bucket(by_id[item_id]) in ("top", "dress")
    }

    def prioritise_variants(candidates: list[tuple[dict[str, Any], dict[str, Any], float]]):
        # 정렬 점수는 그대로 보존하되, 첫 패스에서는 다른 상의 실루엣을 한 번씩
        # 먼저 보인다. 예: 차콜 셔츠 두 장보다 셔츠·니트·티를 우선한다.
        first: list[tuple[dict[str, Any], dict[str, Any], float]] = []
        repeated: list[tuple[dict[str, Any], dict[str, Any], float]] = []
        seen_variants: set[tuple[str, ...]] = set()
        for pair in candidates:
            variant = _combo_top_variant_key(pair[0])
            if variant in seen_variants:
                repeated.append(pair)
            else:
                first.append(pair)
                seen_variants.add(variant)
        return first + repeated

    fresh_new = [p for p in fresh if _combo_top_variant_key(p[0]) not in recent_top_variants]
    fresh_seen = [p for p in fresh if _combo_top_variant_key(p[0]) in recent_top_variants]
    walk = prioritise_variants(fresh_new) + prioritise_variants(fresh_seen) + prioritise_variants(stale)
    candidate_limit = max(max_combos * 4, max_combos)
    used_tops: dict[str, int] = {}
    used_shoes: dict[str, int] = {}
    for key in exclude_keys or ():
        for item_id in key:
            it = by_id.get(item_id)
            if it and _item_bucket(it) == "shoes":
                used_shoes[item_id] = used_shoes.get(item_id, 0) + 1
    for t, b, _score in walk:
        seen_count = used_tops.get(t["id"], 0)
        if seen_count and len(combos) < max_combos - 1:
            continue  # 다른 상의를 먼저 보여준다
        ids = [t["id"], b["id"]]
        if shoes:
            shoe = _pick_rotating_shoe(shoes, t, b, profile, used_shoes)
            if shoe:
                ids.append(shoe["id"])
        before = len(combos)
        _push(ids, f"추천 코디 {len(combos) + 1}")
        if len(combos) > before:
            used_tops[t["id"]] = seen_count + 1
            sid = _combo_shoe_id(ids, by_id)
            if sid:
                used_shoes[sid] = used_shoes.get(sid, 0) + 1
        if len(combos) >= candidate_limit:
            return _diversify_combo_bases(combos, by_id, max_combos)

    # 원피스만으로 최소 조합
    dresses = [i for i in items if _item_bucket(i) == "dress"]
    for d in dresses:
        ids = [d["id"]]
        if shoes:
            shoe = _pick_rotating_shoe(shoes, d, d, profile, used_shoes)
            if shoe:
                ids.append(shoe["id"])
        if len(ids) >= 2:
            _push(ids, f"추천 코디 {len(combos) + 1}")
        if len(combos) >= candidate_limit:
            return _diversify_combo_bases(combos, by_id, max_combos)

    return _diversify_combo_bases(combos, by_id, max_combos)


def _combo_top_variant_key(item: dict[str, Any]) -> tuple[str, ...]:
    style = _row_style(item)
    return tuple(
        str(value).strip().lower()
        for value in (
            _garment_slot(item),
            _visual_garment_family(item),
            style.get("subtype"),
            style.get("fit"),
            style.get("pattern"),
            style.get("material"),
        )
        if value
    )


def _visual_garment_family(item: dict[str, Any]) -> str:
    """속성 추출이 비어 있어도 이름으로 같은 셔츠·니트 반복을 가린다."""
    clue = _item_clue(item)
    families = (
        ("셔츠", ("셔츠", "남방", "옥스퍼드", "블라우스")),
        ("폴로", ("폴로", "카라티", "피케")),
        ("니트", ("니트", "스웨터", "터틀넥")),
        ("가디건", ("가디건")),
        ("후디", ("후디", "후드")),
        ("스웨트", ("맨투맨", "스웨트", "크루넥")),
        ("티셔츠", ("티셔츠", "티 ", "반팔", "긴팔")),
        ("재킷", ("재킷", "블레이저", "자켓")),
        ("코트", ("코트", "트렌치")),
        ("데님", ("데님", "청바지")),
        ("슬랙스", ("슬랙스", "치노")),
        ("카고", ("카고", "조거", "트레이닝")),
    )
    for family, words in families:
        if _clue_has(clue, words):
            return family
    return str(_row_style(item).get("subtype") or _item_bucket(item) or "기본").strip().lower()


def _diversify_combo_bases(
    combos: list[dict[str, Any]], by_id: dict[str, Any], max_combos: int,
) -> list[dict[str, Any]]:
    """카드 후보 중 모든 카테고리의 다른 아이템을 먼저 한 번씩 쓴다."""
    if len(combos) < 2:
        return combos
    remaining = list(combos)
    picked: list[dict[str, Any]] = []
    category_ids: dict[str, dict[str, int]] = {}
    category_options: dict[str, set[str]] = {}
    for combo in combos:
        for item_id in combo.get("item_ids") or []:
            item = by_id.get(item_id)
            if not item:
                continue
            slot = _garment_slot(item)
            category_options.setdefault(slot, set()).add(item_id)
    top_variants: set[tuple[str, ...]] = set()

    def parts(combo: dict[str, Any]) -> tuple[str, str, tuple[str, ...], dict[str, str]]:
        ids = combo.get("item_ids") or []
        top_id = next((item_id for item_id in ids if item_id in by_id and _item_bucket(by_id[item_id]) in ("top", "dress")), "")
        bottom_id = next((item_id for item_id in ids if item_id in by_id and _item_bucket(by_id[item_id]) == "bottom"), "")
        top = by_id.get(top_id)
        slots = {
            _garment_slot(by_id[item_id]): item_id
            for item_id in ids
            if item_id in by_id
        }
        return top_id, bottom_id, _combo_top_variant_key(top) if top else (top_id,), slots

    def repeat_cap(slot: str, options: set[str]) -> int:
        if slot == "shoes":
            return _SHOE_REPEAT_LIMIT
        return max(1, (max_combos + len(options) - 1) // len(options))

    def under_cap(slots: dict[str, str]) -> bool:
        for slot, item_id in slots.items():
            options = category_options.get(slot, set())
            if len(options) < 2:
                continue
            cap = repeat_cap(slot, options)
            if category_ids.get(slot, {}).get(item_id, 0) >= cap:
                return False
        return True

    def unused_slots(slots: dict[str, str]) -> bool:
        for slot, item_id in slots.items():
            options = category_options.get(slot, set())
            if len(options) < 2:
                continue
            allowed = _SHOE_REPEAT_LIMIT if slot == "shoes" else 1
            if category_ids.get(slot, {}).get(item_id, 0) >= allowed:
                return False
        return True

    def take(predicate) -> None:
        for combo in list(remaining):
            if len(picked) >= max_combos:
                return
            top_id, bottom_id, variant, slots = parts(combo)
            if not predicate(top_id, bottom_id, variant, slots):
                continue
            picked.append(combo)
            remaining.remove(combo)
            for slot, item_id in slots.items():
                counts = category_ids.setdefault(slot, {})
                counts[item_id] = counts.get(item_id, 0) + 1
            top_variants.add(variant)

    take(lambda _top, _bottom, variant, slots: (
        variant not in top_variants and unused_slots(slots)
    ))
    take(lambda _top, _bottom, variant, slots: (
        variant not in top_variants and under_cap(slots)
    ))
    take(lambda _top, _bottom, _variant, slots: under_cap(slots))
    # 후보 자체가 부족하거나 서로 비슷할 때는 카드 수를 줄이지 않는다.
    take(lambda _top, _bottom, _variant, _slots: True)
    return picked[:max_combos]


def recommend_closet(
    items: list[dict[str, Any]],
    anchor: dict[str, Any] | None,
    max_combos: int,
    style: str,
    exclude_item_ids: list[list[str]] | None,
    styles: list[str] | None,
    profile: dict[str, Any] | None,
    include_ids: list[str] | None,
    feedback: list[dict[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    """옷장 실물만 짝짓는다. GPT를 부르지 않는다 — 상품컷 이미지는 이미 있다."""
    if not items or max_combos < 1:
        return []
    style_ids = [s for s in (styles or []) if s] or ([style] if style else ["dandy"])
    uniq: list[str] = []
    seen: set[str] = set()
    for s in style_ids:
        if s in seen:
            continue
        seen.add(s)
        uniq.append(s)
    tone = " · ".join(_style_tone(s) for s in uniq)
    exclude_keys = {
        tuple(sorted(str(x) for x in ids if x))
        for ids in (exclude_item_ids or [])
        if ids
    }
    candidate_count = min(40, max_combos * 4) if feedback else max_combos
    combos = fallback_combos(
        items, anchor, candidate_count, tone, exclude_keys, uniq, profile, include_ids,
    )
    if feedback:
        def preference_score(combo: dict[str, Any]) -> float:
            ids = set(combo.get("item_ids") or [])
            score = 0.0
            for index, entry in enumerate(feedback[:40]):
                prior = set(entry.get("item_ids") or [])
                if not prior:
                    continue
                weight = max(0.35, 1.0 - index * 0.02)
                shared = len(ids & prior)
                shared_pairs = shared * (shared - 1) / 2
                same_combo = ids == prior
                combo_styles = set(combo.get("styles") or [])
                prior_styles = set(entry.get("styles") or [])
                shared_style = bool(combo_styles & prior_styles)
                score += int(entry.get("feedback") or 0) * weight * (
                    shared * 0.45 + shared_pairs * 1.25 + (2.0 if same_combo else 0.0)
                    + (0.4 if shared_style else 0.0)
                )
            return score

        combos.sort(key=preference_score, reverse=True)
    # 상품컷 추천은 여기서 끝낸다. 후처리의 소품 덧붙이기·GPT 보정은 하지 않아야
    # 한 카드의 카테고리가 겹치지 않고, 즉시 옷장 사진을 보여줄 수 있다.
    return _diversify_combo_bases(combos, {item["id"]: item for item in items}, max_combos)


def look_cache_key(item_ids: list[str]) -> str:
    return hashlib.sha256(",".join(sorted(item_ids)).encode()).hexdigest()[:20]


def generate_look_image(user_id: str, combo: dict[str, Any], items: list[dict[str, Any]]) -> str | None:
    key = look_cache_key(combo["item_ids"])
    use_flux = flux_looks.configured()
    if use_flux:
        key = f"flat-{flux_looks.MODEL}-{key}"
    cached = (
        supabase_admin.table("generated_images")
        .select("*")
        .eq("user_id", user_id)
        .eq("cache_key", key)
        .limit(1)
        .execute()
        .data
        or []
    )
    if cached:
        return cached[0].get("image_url")
    if not AI_TEST_MODE and (
        not (use_flux or openai_client) or not charge_credit(user_id, "look_image", {"cache_key": key})
    ):
        return None
    board = Image.new("RGB", (1024, 1024), (244, 237, 232))
    slots = [(64, 64, 448, 448), (576, 64, 960, 448), (64, 576, 448, 960), (576, 576, 960, 960)]
    thumb = 340
    if use_flux and len(items) > 4:
        # 다섯 번째부터 모자·신발이 누락되지 않도록 한 장 안에 모두 배치한다.
        cols = int((len(items) - 1) ** .5) + 1
        rows = (len(items) + cols - 1) // cols
        side = 1024 // cols
        thumb = int(side * .88)
        slots = [(i % cols * side, i // cols * side, (i % cols + 1) * side, (i // cols + 1) * side)
                 for i in range(rows * cols)]
    for item, (x1, y1, x2, y2) in zip(items, slots):
        try:
            raw = supabase_admin.storage.from_(SUPABASE_BUCKET).download(item["storage_path"])
            image = Image.open(io.BytesIO(raw)).convert("RGBA")
            image.thumbnail((thumb, thumb))
            x = x1 + ((x2 - x1) - image.width) // 2
            y = y1 + ((y2 - y1) - image.height) // 2
            board.paste(image, (x, y), image)
        except Exception:
            if use_flux:
                return None
            continue
    source = io.BytesIO()
    board.save(source, format="PNG")
    source.seek(0)
    source.name = "look-reference.png"
    prompt = """참고 이미지의 의류만 사용해 하나의 깔끔한 패션 플랫레이 코디 이미지를 만드세요.
- 배경은 #EFEDE8 단색
- 사람, 텍스트, 라벨, 카드 프레임, 장식 추가 금지
- 각 옷은 잘리지 않게 자연스럽게 배치
- 쇼핑몰 스타일의 깔끔한 제품 플랫레이
"""
    try:
        if AI_TEST_MODE:
            print("[look] TEST MODE — 로컬 콜라주만, AI 미호출 ($0)", flush=True)
            out = source.getvalue()  # 위에서 만든 콜라주 보드를 그대로 사용
        elif use_flux:
            out = call_ai(
                user_id, "look_image", flux_looks.portrait, [source.getvalue()], prompt,
                provider="bfl", metadata={"model": flux_looks.MODEL, "cache_key": key, "size": "1024x1536"},
            ).png
        else:
            result = call_ai(user_id, "look_image", openai_client.images.edit, metadata={"cache_key": key},
                model=OPENAI_IMAGE_MODEL,
                image=source,
                prompt=prompt,
                size="1024x1536",
                quality=OPENAI_IMAGE_QUALITY,
            )
            out = base64.b64decode(result.data[0].b64_json)
        storage_path = f"{user_id}/looks/{key}.png"
        image_url = upload_bytes(storage_path, out, "image/png")
        supabase_admin.table("generated_images").insert(
            {"user_id": user_id, "cache_key": key, "kind": "look", "storage_path": storage_path, "image_url": image_url}
        ).execute()
        return image_url
    except Exception:
        return None


def _decode_data_url(data_url: str | None) -> bytes | None:
    """data URL → bytes. 예전 기기는 프사를 이렇게만 들고 있었다."""
    if not data_url or "," not in data_url:
        return None
    try:
        return base64.b64decode(data_url.split(",", 1)[1])
    except Exception:
        return None


def _face_image_bytes(src: str | None) -> bytes | None:
    """프사 — 계정에 올린 URL이거나, 아직 안 올린 기기의 data URL."""
    if not src:
        return None
    s = src.strip()
    if s.startswith("data:"):
        return _decode_data_url(s)
    if s.startswith("http://") or s.startswith("https://"):
        return _fetch_bytes(s)
    return None


# 옷장·코디 카드 `--thumb-bg`와 같은 색. 착장 결과도 이 색으로 통일한다.
_LOOK_PLATE_RGB = (229, 227, 222)
_LOOK_IDENTITY_DIR = Path(__file__).resolve().parent.parent / "assets" / "look-identity"


def _look_gender_key(gender: str | None) -> str:
    g = (gender or "").strip().lower()
    if g.startswith("남") or g in ("m", "male", "man"):
        return "m"
    if g.startswith("여") or g in ("f", "female", "woman"):
        return "f"
    return "x"


def _model_look_subject(gender: str | None) -> str:
    """착장 모델은 프로필 사진이 아니라, 성별 canonical 캐릭터."""
    g = (gender or "").strip()
    if g.startswith("남"):
        return "남성 canonical 룩북 캐릭터. 원본 사진 속 바로 그 사람"
    if g.startswith("여"):
        return "여성 canonical 룩북 캐릭터. 원본 사진 속 바로 그 사람"
    return "canonical 룩북 캐릭터. 원본 사진 속 바로 그 사람"


def _model_look_prompt(gender: str | None) -> str:
    wearer = {"m": " The wearer must be an adult man.", "f": " The wearer must be an adult woman."}
    return (_model_identity_prompt(gender) + wearer.get(_look_gender_key(gender), "")
            + "\n" + look_fit.SNAP_FRAME + "\n" + look_fit.SNAP_LIGHT)


def _model_identity_prompt(gender: str | None) -> str:
    return """Return one photorealistic full-body lookbook image."""


_LOOK_SLOT_LABEL = {
    "top": "TOP",
    "dress": "DRESS",
    "outer": "OUTERWEAR",
    "bottom": "BOTTOM",
    "skirt": "SKIRT",
    "shoes": "SHOES",
    "bag": "ACCESSORIES",
    "hat": "ACCESSORIES",
    "misc": "ACCESSORIES",
}
_LOOK_SLOT_ORDER = ("top", "dress", "outer", "bottom", "skirt", "shoes", "bag", "hat", "misc")


def _garment_desc(item: dict[str, Any]) -> str:
    cat = _category_display(item.get("category"))
    name = (item.get("name") or item.get("brand") or "").strip()
    color = (item.get("color") or "").strip()
    bits = [b for b in (color, name, cat) if b]
    meta = item.get("metadata") if isinstance(item.get("metadata"), dict) else {}
    st = meta.get("style") if isinstance(meta.get("style"), dict) else {}
    for key in ("subtype", "material", "fit", "pattern"):
        val = st.get(key)
        if val and val != "solid":
            bits.append(str(val))
    details = st.get("details") if isinstance(st.get("details"), list) else []
    if item.get("storage_path") and worn_product.is_plain_shirt({**item, "style": st}):
        # 착장 원본의 접힌 자국을 절개선으로 분류해도 상품컷에 없는 선은 다시 그리지 않는다.
        details = [d for d in details if not any(
            term in str(d).lower().replace(" ", "") for term in ("가로절개", "수평절개", "horizontalseam")
        )]
        bits.append("Match the plain shirt photo. Keep natural folds, pocket and buttons. "
                    "Only reproduce seams visible in the product photo. No invented horizontal lines.")
    bits.extend(str(d) for d in details[:3] if d)
    return " ".join(bits)


def _model_look_garment_lines(
    items: list[dict[str, Any]], wish: dict[str, Any] | None = None,
) -> str:
    lines = [f"- {_garment_desc(item)}" for item in items]
    if wish:
        bits = [
            wish.get("color") or "",
            wish.get("name") or "",
            _category_display(wish.get("category")) if wish.get("category") else "",
        ]
        desc = " ".join(b for b in bits if b).strip()
        if desc:
            lines.append(f"- (제안 아이템) {desc}")
    return "\n".join(lines) if lines else "- 옷장 코디 조합"


def _model_look_outfit_block(
    items: list[dict[str, Any]], wish: dict[str, Any] | None = None,
) -> str:
    grouped: dict[str, list[str]] = {label: [] for label in (
        "TOP", "DRESS", "OUTERWEAR", "BOTTOM", "SKIRT", "SHOES", "ACCESSORIES",
    )}
    for item in items:
        key = _category_key(item.get("category"))
        label = _LOOK_SLOT_LABEL.get(key, "ACCESSORIES")
        grouped.setdefault(label, []).append(_garment_desc(item))
    if wish:
        bits = [
            wish.get("color") or "",
            wish.get("name") or "",
            _category_display(wish.get("category")) if wish.get("category") else "",
        ]
        desc = " ".join(b for b in bits if b).strip()
        if desc:
            key = _category_key(wish.get("category"))
            label = _LOOK_SLOT_LABEL.get(key, "ACCESSORIES")
            grouped.setdefault(label, []).append(f"(suggested, not in wardrobe photo) {desc}")
    lines: list[str] = []
    for label in ("TOP", "DRESS", "OUTERWEAR", "BOTTOM", "SKIRT", "SHOES", "ACCESSORIES"):
        vals = grouped.get(label) or []
        lines.append(f"{label}:")
        lines.append("\n".join(f"- {v}" for v in vals) if vals else "- none")
        lines.append("")
    return "\n".join(lines).rstrip()


def _bottom_hem_note(
    items: list[dict[str, Any]], seed: str = "", wish: dict[str, Any] | None = None,
) -> str:
    extra = [wish] if wish else []
    blob = " ".join(
        f"{it.get('category') or ''} {it.get('name') or ''} {it.get('brand') or ''}"
        for it in [*items, *extra]
        if it
    ).lower()
    if any(k in blob for k in ("반바지", "숏팬츠", "숏츠", "shorts", "short pants")):
        return "하의는 반바지 기장을 유지한다."
    sneaker = any(k in blob for k in ("스니커", "운동화", "뉴발", "new balance", "nb "))
    cuff = bool(sneaker and seed and (sum(ord(c) for c in seed) % 4 == 0))
    if cuff:
        return (
            "운동화 코디: 바지는 기본적으로 길게. 밑단만 한 단 단정히 접어 발목이 조금 보이게. "
            "정강이에서 끝나는 짧은 앵클/크롭 실루엣 금지."
        )
    return (
        "하의는 발목·신발 입구까지 덮는 긴 기장. 정강이·발목만 오는 짧은 기장 금지. "
        "다리 길이나 체형 비율은 바꾸지 않는다."
    )


def _look_styling_block(
    mood: str = "",
    occasion: str = "",
    styles: list[str] | None = None,
    user_request: str = "",
) -> tuple[str, str, str]:
    tones = [_style_tone(s) for s in (styles or []) if s]
    mood_line = " · ".join(x for x in (*tones, (mood or "").strip()) if x) or "daily / smart casual"
    occasion_line = (occasion or "").strip() or "daily outfit"
    request_line = (user_request or "").strip() or "coordinate from the user's wardrobe"
    return mood_line, occasion_line, request_line


def _model_look_outfit_rules(items: list[dict[str, Any]]) -> str:
    slit = ("Match the visible dress slit on the same side and at the same height as the product. "
            "Show the split naturally with the step. ") if any(worn_product.slit_dress(i) for i in items) else ""
    return (
        "The outfit inventory below is exhaustive. Wear only these listed items. "
        "Reference-person clothing and accessories are not outfit inputs; remove them unless listed. "
        "Do not invent a belt, watch, jewelry, bag, or extra layer. Empty slots mean none. "
        "Belt loops on trousers do not authorize a belt. Preserve integral garment details.\n"
        f"{slit}OUTFIT INVENTORY:\n{_model_look_outfit_block(items)}\n"
    )


def _personal_look_body_note(height: str | None, weight: str | None, gender: str | None = None, *, profile_only: bool = False) -> str:
    identity = (
        "Preserve Image 1's face and hair, not the source photograph's pose. Render the same face "
        "in a level, near-frontal view. Do not copy its head yaw, roll, pitch, clothes, background or crop. "
        "Connect head and neck naturally. "
        + ("" if profile_only else "Image 2 supplies a pose example, not body shape or lighting. ")
    )
    try:
        h, w = float(height or ""), float(weight or "")
    except (TypeError, ValueError):
        return identity + "Measurements are unavailable; preserve the reference body build without guessing measurements. "
    if not (120 <= h <= 230 and 30 <= w <= 220):
        return identity + "Measurements are unavailable; preserve the reference body build without guessing measurements. "
    ratio = w / (h / 100) ** 2
    if ratio < 20:
        build = "slim build with a gently narrower torso and limbs, without an extremely thin silhouette"
    elif ratio < 24:
        build = "average build with balanced torso, waist and limb fullness"
        if ratio >= 23:
            build += ", natural soft waist and substantial upper arms, relaxed abdomen, no narrow model waist"
    elif ratio < 28:
        build = "slightly fuller build with visible fullness at the waist, upper arms and thighs"
    elif ratio >= 32:
        build = ("fuller build with a distinctly broad rounded midsection, naturally full upper arms, "
                 "wide hips and substantial thighs. Give the torso real depth and volume under the clothing")
    else:
        build = "fuller build with a moderately broader torso, visibly thicker waist, soft abdomen, fuller upper arms and thighs, without exaggeration"
    shape = ""
    if _look_gender_key(gender) == "m" and ratio >= 25:
        shape = (
            "An everyday adult man with a solid, moderately stocky build and relaxed upright posture. His torso has real depth, a broad ribcage, "
            "a gently rounded abdomen and a comfortably full waist, slightly narrower than his chest. His upper arms and thighs "
            "are full and proportionate to his trunk. Show a comfortable waistband around the belly, natural "
            "fabric tension over the abdomen and room for the actual thighs. No V taper, pinched waist or athletic posing. "
        )
    return (
        shape + f"The user's recorded height is {h:g} cm and weight is {w:g} kg. "
        f"Use this approximate visual body-build preset: {build}. "
        + ("The measured build takes priority over the portrait. " if profile_only else
           "The measured build takes priority over both reference images. ")
        + "Rebuild the body below the neck "
        "with restrained, believable volume at waist, arms and thighs. Keep garment cuts true to the products. "
        "Represent stature through anatomy, not zoom or crop. This is not an exact body scan or fit prediction. "
        + identity
    )


def _model_look_prompt_with_reference(
    gender: str | None,
    items: list[dict[str, Any]],
    wish: dict[str, Any] | None = None,
    hem_seed: str = "",
    mood: str = "",
    occasion: str = "",
    styles: list[str] | None = None,
    user_request: str = "",
    personal: bool = False,
    height: str | None = None,
    weight: str | None = None,
    profile_only: bool = False,
) -> str:
    if personal:
        reference_lines = look_fit.PROFILE_FACE if profile_only else "Image 1 is facial-identity evidence only. Image 2 is the pose and look framing."
        body_lines = _personal_look_body_note(height, weight, gender, profile_only=profile_only)
    else:
        reference_lines = "Image 1 is the person and look framing."
        body_lines = (
            "Use Image 1 as the body-proportion baseline. "
            "Preserve the original head size, shoulder width, waistline and leg-to-torso ratio of Image 1. "
        )
    a_line = any(_category_key(i.get("category")) == "skirt" and look_fit.is_a_line(i) for i in items)
    pants = any(_category_key(i.get("category")) == "bottom" and look_fit.long_pants(i) for i in items)
    return (
        f"{reference_lines} Images after that are the outfit pieces. "
        + ({"m": "The wearer must be an adult man, matching the user gender setting. Never change the wearer to a woman. ", "f": "The wearer must be an adult woman, matching the user gender setting. Never change the wearer to a man. "}.get(_look_gender_key(gender), ""))
        +
        "Return one photorealistic full-body image of the same person wearing every supplied piece. "
        + (look_fit.A_LINE_FIT + "\n" if a_line else "")
        + (look_fit.PERSONAL_STUDIO + "\n" + look_fit.PERSONAL_LIGHT + "\n" if personal else "")
        + body_lines
        + (("Preserve facial identity only; construct a new full body from the recorded measurements. " if height and weight else
            "Preserve facial identity only; construct a naturally proportioned full body independently of the profile portrait. ")
           if personal else "Keep the person's identity and full body. ")
        + ("Pose the body with the same relaxed, varied fashion-snapshot quality as a non-personalized look. "
           + ("" if profile_only else "Follow Image 2's full-body pose when available. ")
           + "Let the torso, arms and legs move naturally rather than locking them to Image 1. "
           "A front-facing face does not require a stiff, symmetric body; keep the head, neck and shoulders anatomically connected. "
           if personal else
           "Follow Image 1's relaxed pose, expression and gaze. ") +
        f"\n{look_fit.SNAP_FRAME}\n{look_fit.SNAP_HANDS}\n"
        f"{look_fit.SNAP_EXPRESSION}\n"
        + ("" if personal else look_fit.SNAP_LIGHT + "\n") +
        "Preserve true garment colors. Do not copy the reference studio background. "
        "No directional sunlight, window patterns or hard shadows on the wall or clothes. "
        f"{look_fit.PRODUCT_DETAILS}\n"
        + (look_fit.TROUSER_FIT + "\n" if pants else "") +
        "Do not add captions, watermarks, AI badges or reference-image branding. "
        "Preserve logos and lettering that actually belong to the supplied outfit pieces. "
        "Do not raise the waist or shrink the head to simulate longer legs; do not lengthen the legs, narrow the torso, or make a fashion-model silhouette. "
        "Keep a natural 7 to 7.5 head-height body, with the whole person at a relaxed scale and clear studio space above the hair and below the shoes. "
        "Keep the crown and both shoes fully within the frame.\n"
        + _model_look_outfit_rules(items)
        + ("\nRequested pose and personalization: " + user_request if personal and user_request else "")
    )


def _model_identity_cache_key(gender: str | None) -> str:
    if flux_looks.configured():
        return f"model-id-v11-{flux_looks.MODEL}-{_look_gender_key(gender)}"
    return f"model-id-v11-{_look_gender_key(gender)}"


def _mood_identity_seed(gender: str | None) -> tuple[bytes, str] | None:
    key = _look_gender_key(gender)
    if key not in ("m", "f"):
        return None
    mood_name = {
        "m": "남자 코디 레퍼런스.png",
        "f": "여자 코디 레퍼런스.png",
    }.get(key)
    if mood_name:
        source = Path(__file__).resolve().parents[2] / "assets" / "mood" / mood_name
        if source.is_file():
            return source.read_bytes(), f"{key}-look-reference.png"
    for ext in ("jpg", "jpeg", "png", "webp"):
        path = _LOOK_IDENTITY_DIR / f"{key}.{ext}"
        if path.is_file():
            return path.read_bytes(), f"canonical.{ext}"
    return None


def _png_named(data: bytes, name: str) -> io.BytesIO:
    buf = io.BytesIO(data)
    buf.name = name
    buf.seek(0)
    return buf


def _get_model_identity_png(user_id: str, gender: str | None) -> bytes | None:
    key = _model_identity_cache_key(gender)
    cached = (
        supabase_admin.table("generated_images")
        .select("*")
        .eq("user_id", user_id)
        .eq("cache_key", key)
        .limit(1)
        .execute()
        .data
        or []
    )
    if not cached:
        return None
    path = cached[0].get("storage_path")
    if not path:
        return None
    try:
        return supabase_admin.storage.from_(SUPABASE_BUCKET).download(path)
    except Exception:
        return None


def _save_model_identity_png(user_id: str, gender: str | None, png_bytes: bytes) -> None:
    key = _model_identity_cache_key(gender)
    exists = (
        supabase_admin.table("generated_images")
        .select("id")
        .eq("user_id", user_id)
        .eq("cache_key", key)
        .limit(1)
        .execute()
        .data
        or []
    )
    if exists:
        return
    storage_path = f"{user_id}/looks/{key}.png"
    image_url = upload_bytes(storage_path, png_bytes, "image/png")
    supabase_admin.table("generated_images").insert(
        {
            "user_id": user_id,
            "cache_key": key,
            "kind": "model_identity",
            "storage_path": storage_path,
            "image_url": image_url,
        }
    ).execute()


_MODEL_IDENTITY_LOCK = threading.Lock()


def _image_bytes_to_png(data: bytes) -> bytes:
    im = Image.open(io.BytesIO(data)).convert("RGB")
    buf = io.BytesIO()
    im.save(buf, format="PNG")
    return buf.getvalue()


def _ensure_model_identity_png(user_id: str, gender: str | None) -> bytes | None:
    """모든 착장이 공유할 canonical 인물.

    시드 JPG가 곧 캐논이다. 예전에는 시드가 실제 룩북 모델이 아니라 한 번 더
    생성해 젊게 고정했는데, 그 과정이 얼굴·비율을 흔들었다. 시드를 바로 쓰면
    유료 호출 한 번과 첫 착장 지연이 통째로 사라진다(2026-09-02).
    성별을 안 밝힌 경우만 시드가 없어 생성으로 내려간다.
    """
    seed = _mood_identity_seed(gender)
    if seed:
        try:
            return _image_bytes_to_png(seed[0])
        except Exception as exc:  # noqa: BLE001
            print(f"[model-look] mood identity decode skip: {exc}", flush=True)
    cached = _get_model_identity_png(user_id, gender)
    if cached:
        return cached
    with _MODEL_IDENTITY_LOCK:
        cached = _get_model_identity_png(user_id, gender)
        if cached:
            return cached
        return _generate_model_identity_png(user_id, gender)


def _generate_model_identity_png(user_id: str, gender: str | None) -> bytes | None:
    quality = OPENAI_IMAGE_QUALITY_HARD
    t0 = time.perf_counter()
    try:
        if AI_TEST_MODE:
            board = Image.new("RGB", (1024, 1536), _LOOK_PLATE_RGB)
            buf = io.BytesIO()
            board.save(buf, format="PNG")
            out = buf.getvalue()
        elif flux_looks.configured():
            seed = _mood_identity_seed(gender)
            out = call_ai(
                user_id, "model_identity", flux_looks.portrait, [seed[0]] if seed else [],
                _model_look_prompt(gender) + " One fully clothed adult in everyday basics, neutral standing pose, "
                "head and both shoes visible, hands apart, no accessories, no text.",
                provider="bfl", metadata={"model": flux_looks.MODEL, "size": "1024x1536"},
            ).png
        elif not openai_client:
            return None
        else:
            seed = _mood_identity_seed(gender)
            if seed:
                data, fname = seed
                kwargs: dict[str, Any] = {
                    "model": OPENAI_IMAGE_MODEL_LOOK,
                    "image": [_png_named(data, fname)],
                    "prompt": _model_identity_prompt(gender),
                    "size": "1024x1536",
                    "quality": quality,
                }
                if "gpt-image-2" not in OPENAI_IMAGE_MODEL_LOOK:
                    kwargs["input_fidelity"] = "high"
                result = call_ai(user_id, "model_identity", openai_client.with_options(timeout=OPENAI_IMAGE_TIMEOUT).images.edit, metadata={}, **kwargs)
            else:
                result = call_ai(user_id, "model_identity", openai_client.with_options(timeout=OPENAI_IMAGE_TIMEOUT).images.generate, metadata={},
                    model=OPENAI_IMAGE_MODEL_LOOK,
                    prompt=_model_identity_prompt(gender),
                    size="1024x1536",
                    quality=quality,
                )
            out = base64.b64decode(result.data[0].b64_json)
        _save_model_identity_png(user_id, gender, out)
        ms = int((time.perf_counter() - t0) * 1000)
        print(f"[timing] model-identity cache=0 duration_ms={ms}", flush=True)
        return out
    except Exception as exc:  # noqa: BLE001
        ms = int((time.perf_counter() - t0) * 1000)
        print(f"[model-look] identity skip after {ms}ms: {exc}", flush=True)
        return None


def _model_look_composite(reference_png: bytes, board_png: bytes) -> bytes:
    """상단=옷 스트립, 아래=기준 모델. 격자 잔상이 덜 남게 모델을 크게 둔다."""
    board = Image.open(io.BytesIO(board_png)).convert("RGB")
    if board.size != (1024, 1536):
        canvas = Image.new("RGB", (1024, 1536), _LOOK_PLATE_RGB)
        strip = board.copy()
        strip.thumbnail((1024, 220))
        canvas.paste(strip, ((1024 - strip.width) // 2, 16))
    else:
        canvas = board
    ref = Image.open(io.BytesIO(reference_png)).convert("RGB")
    ref.thumbnail((780, 1180))
    canvas.paste(ref, ((1024 - ref.width) // 2, 280))
    buf = io.BytesIO()
    canvas.save(buf, format="PNG")
    return buf.getvalue()


# 착장 생성은 1024x1536(2:3). 오늘 카드는 4:5라 스튜디오 여백만 잘라 칸을 채운다.
_LOOK_CARD_RATIO = 4 / 5
_LOOK_CROP_PAD = 0.12
_LOOK_FRAME_EDGE_MARGIN = 0.055
_LOOK_SEAM_MIN_DARKEN = 4
_LOOK_SEAM_MIN_COVERAGE = 0.35
_LOOK_SEAM_REPAIR_DARKEN = 3


# 배경은 레퍼런스 스튜디오라 위아래로 밝기가 변한다. 고정색과 비교하면 바닥이
# 통째로 인물로 잡히므로, 그 줄의 좌우 끝(항상 배경)을 기준으로 삼는다.
_LOOK_BACKDROP_TOL = 26


def _look_row_backdrop(px, w: int, y: int) -> tuple[int, int, int]:
    edge = [px[x, y] for x in range(6)] + [px[w - 1 - x, y] for x in range(6)]
    n = len(edge)
    return (
        sum(c[0] for c in edge) // n,
        sum(c[1] for c in edge) // n,
        sum(c[2] for c in edge) // n,
    )


def _look_content_box(img: Image.Image) -> tuple[int, int, int, int] | None:
    """스튜디오 배경이 아닌 픽셀(인물)의 박스. 없으면 None."""
    w, h = img.size
    if w < 16:
        return None
    px = img.load()
    step = 2
    y0, y1, x0, x1 = h, -1, w, -1
    for y in range(0, h, step):
        left = tuple(sum(px[ix, y][c] for ix in range(6)) / 6 for c in range(3))
        right = tuple(sum(px[w - 1 - ix, y][c] for ix in range(6)) / 6 for c in range(3))
        # Warm plaster and side light vary more than the former uniform studio plate.
        tolerance = max(_LOOK_BACKDROP_TOL, 90) if left[0] - left[2] > 4 and right[0] - right[2] > 4 else _LOOK_BACKDROP_TOL
        for x in range(0, w, step):
            t = x / max(1, w - 1)
            br, bg, bb = (left[c] * (1 - t) + right[c] * t for c in range(3))
            r, g, b = px[x, y]
            if abs(r - br) + abs(g - bg) + abs(b - bb) <= tolerance:
                continue
            if y < y0:
                y0 = y
            if y > y1:
                y1 = y
            if x < x0:
                x0 = x
            if x > x1:
                x1 = x
    if y1 < 0:
        return None
    return (max(0, x0), max(0, y0), min(w, x1 + step), min(h, y1 + step))


def _remove_look_background_seams(png_bytes: bytes) -> bytes:
    """인물은 건드리지 않고 배경의 수평 경계·띠를 지운다."""
    img = Image.open(io.BytesIO(png_bytes)).convert("RGB")
    w, h = img.size
    if w < 24 or h < 12:
        return png_bytes
    px = img.load()
    left = range(w // 12, max(w // 12 + 1, w * 5 // 12))
    right = range(w * 7 // 12, max(w * 7 // 12 + 1, w * 11 // 12))

    def darken(x: int, y: int) -> tuple[int, tuple[int, int, int]]:
        up, down, now = px[x, y - 2], px[x, y + 2], px[x, y]
        expected = tuple((up[i] + down[i]) // 2 for i in range(3))
        return sum(expected[i] - now[i] for i in range(3)), expected

    seams: list[int] = []
    for y in range(2, h - 2):
        left_hits = sum(darken(x, y)[0] >= _LOOK_SEAM_MIN_DARKEN for x in left)
        right_hits = sum(darken(x, y)[0] >= _LOOK_SEAM_MIN_DARKEN for x in right)
        if (
            left_hits >= len(left) * _LOOK_SEAM_MIN_COVERAGE
            and right_hits >= len(right) * _LOOK_SEAM_MIN_COVERAGE
        ):
            seams.append(y)
    if not seams:
        return png_bytes
    groups: list[tuple[int, int]] = []
    for y in seams:
        if groups and y <= groups[-1][1] + 1:
            groups[-1] = (groups[-1][0], y)
        else:
            groups.append((y, y))
    for first, last in groups:
        above, below = max(0, first - 3), min(h - 1, last + 3)
        for y in range(first, last + 1):
            ratio = (y - above) / max(1, below - above)
            backdrop = _look_row_backdrop(px, w, y)
            for x in range(w):
                distance = sum(abs(px[x, y][i] - backdrop[i]) for i in range(3))
                if distance <= _LOOK_BACKDROP_TOL * 2:
                    px[x, y] = tuple(round(px[x, above][i] * (1 - ratio) + px[x, below][i] * ratio) for i in range(3))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def _look_needs_reshoot(img: Image.Image) -> bool:
    """발끝·정수리가 잘린 생성본은 카드 크롭으로 고칠 수 없으니 다시 만든다."""
    box = _look_content_box(img)
    if not box:
        return False
    _, y0, _, y1 = box
    margin = max(8, int(round(img.height * _LOOK_FRAME_EDGE_MARGIN)))
    return y0 < margin or y1 > img.height - margin


def _fit_look_to_card(
    img: Image.Image, cw: int, ch: int, box: tuple[int, int, int, int], pad: int,
) -> bytes:
    """인물을 4:5 안에 넣되, 양옆은 원본 스튜디오를 그대로 쓴다.

    인물만 잘라 축소하면 좌우가 비고, 그 자리를 가장자리 결로 늘리면
    세로 띠가 생긴다. 원본에서 4:5 창을 잡아 그 픽셀만 쓴다.
    """
    x0, y0, x1, y1 = box
    tx0, ty0 = max(0, x0 - pad), max(0, y0 - pad)
    tx1, ty1 = min(img.width, x1 + pad), min(img.height, y1 + pad)
    person_h = max(1, ty1 - ty0)
    ratio = cw / ch
    need_w = int(round(person_h * ratio))
    if need_w <= img.width:
        cx = (tx0 + tx1) // 2
        nx0 = max(0, min(img.width - need_w, cx - need_w // 2))
        region = img.crop((nx0, ty0, nx0 + need_w, ty1))
    else:
        need_h = int(round(img.width / ratio))
        if need_h <= img.height:
            # 생성본이 카드보다 세로로 길고 인물까지 가득 찼다면 원본을 축소해
            # 전신을 보존한다. 머리만 살리려 세로로 자르면 발·신발을 잃는다.
            region = img.copy()
            region.thumbnail((cw, ch), Image.Resampling.LANCZOS)
            left, top = (cw - region.width) // 2, (ch - region.height) // 2
            canvas = Image.new("RGB", (cw, ch))
            canvas.paste(region, (left, top))
            _pad_look_edges(canvas, left, top, left + region.width, top + region.height)
            buf = io.BytesIO()
            canvas.save(buf, format="PNG")
            return buf.getvalue()
        else:
            region = img.crop((tx0, ty0, tx1, ty1)).copy()
            region.thumbnail((cw, ch))
            left, top = (cw - region.width) // 2, (ch - region.height) // 2
            canvas = Image.new("RGB", (cw, ch))
            canvas.paste(region, (left, top))
            _pad_look_edges(canvas, left, top, left + region.width, top + region.height)
            buf = io.BytesIO()
            canvas.save(buf, format="PNG")
            return buf.getvalue()
    region = region.resize((cw, ch), Image.Resampling.LANCZOS)
    buf = io.BytesIO()
    region.save(buf, format="PNG")
    return buf.getvalue()


def _pad_look_edges(canvas: Image.Image, x0: int, y0: int, x1: int, y1: int, feather: int = 0) -> None:
    """원본에 4:5 창이 없을 때만. 결을 늘리지 않고 맞닿은 색을 흐려 메운다."""
    cw, ch = canvas.size

    span = max(2, feather * 2)
    def _wash(box: tuple[int, int, int, int], size: tuple[int, int], direction) -> Image.Image:
        src = canvas.crop(box)
        if feather:
            src = src.transpose(direction)
        src = src.resize(size, Image.Resampling.LANCZOS)
        return src.filter(ImageFilter.GaussianBlur(2 if feather else 24))

    if y0 > 0:
        canvas.paste(_wash((x0, y0, x1, min(y1, y0 + span)), (x1 - x0, y0), Image.Transpose.FLIP_TOP_BOTTOM), (x0, 0))
    below = ch - y1
    if below > 0:
        canvas.paste(_wash((x0, max(y0, y1 - span), x1, y1), (x1 - x0, below), Image.Transpose.FLIP_TOP_BOTTOM), (x0, y1))
    if x0 > 0:
        canvas.paste(_wash((x0, 0, min(x1, x0 + span), ch), (x0, ch), Image.Transpose.FLIP_LEFT_RIGHT), (0, 0))
    right = cw - x1
    if right > 0:
        canvas.paste(_wash((max(x0, x1 - span), 0, x1, ch), (right, ch), Image.Transpose.FLIP_LEFT_RIGHT), (x1, 0))

    if feather > 0:
        pixels = canvas.load()
        def blend(x, y, reference, weight):
            current = pixels[x, y]
            pixels[x, y] = tuple(round(reference[c] * (1 - weight) + current[c] * weight) for c in range(3))
        if x0 > 0:
            for y in range(y0, y1):
                edge = pixels[x0 - 1, y]
                for dx in range(min(feather, x1 - x0)):
                    blend(x0 + dx, y, edge, (dx + 1) / (feather + 1))
        if x1 < cw:
            for y in range(y0, y1):
                edge = pixels[x1, y]
                for dx in range(min(feather, x1 - x0)):
                    blend(x1 - 1 - dx, y, edge, (dx + 1) / (feather + 1))
        if y0 > 0:
            for x in range(x0, x1):
                edge = pixels[x, y0 - 1]
                for dy in range(min(feather, y1 - y0)):
                    blend(x, y0 + dy, edge, (dy + 1) / (feather + 1))
        if y1 < ch:
            for x in range(x0, x1):
                edge = pixels[x, y1]
                for dy in range(min(feather, y1 - y0)):
                    blend(x, y1 - 1 - dy, edge, (dy + 1) / (feather + 1))


def _crop_look_to_card(png_bytes: bytes) -> bytes:
    """생성본을 카드 비율(4:5)로 맞춘다. 세로 전신은 통째로 보존한다."""
    img = Image.open(io.BytesIO(png_bytes)).convert("RGB")
    w, h = img.size
    if w < 8 or h < 8:
        return png_bytes
    current = w / h
    if abs(current - _LOOK_CARD_RATIO) < 0.02:
        return png_bytes
    box = _look_content_box(img)
    if current < _LOOK_CARD_RATIO:
        new_w, new_h = w, int(round(w / _LOOK_CARD_RATIO))
        if new_h >= h:
            return png_bytes
        # 2:3 전신 원본을 세로로 잘라 4:5에 채우면 다리가 과하게 길고 인물이
        # 커 보인다. 원본 구도를 통째로 줄이고 좌우 스튜디오 결만 자연스럽게 잇는다.
        region = img.copy()
        region.thumbnail((new_w, new_h), Image.Resampling.LANCZOS)
        left, top = (new_w - region.width) // 2, (new_h - region.height) // 2
        canvas = Image.new("RGB", (new_w, new_h))
        canvas.paste(region, (left, top))
        _pad_look_edges(canvas, left, top, left + region.width, top + region.height)
        buf = io.BytesIO()
        canvas.save(buf, format="PNG")
        return buf.getvalue()
    else:
        new_w, new_h = int(round(h * _LOOK_CARD_RATIO)), h
        if new_w >= w:
            return png_bytes
        pad = max(8, int(round(new_w * _LOOK_CROP_PAD)))
        if not box:
            left = max(0, (w - new_w) // 2)
            img = img.crop((left, 0, left + new_w, h))
        else:
            x0, _, x1, _ = box
            if x1 - x0 + 2 * pad > new_w:
                return _fit_look_to_card(img, new_w, new_h, box, pad)
            extra = new_w - (x1 - x0) - 2 * pad
            left = x0 - pad - extra // 2
            left = max(0, min(w - new_w, left))
            if left > x0 or left + new_w < x1:
                return _fit_look_to_card(img, new_w, new_h, box, pad)
            img = img.crop((left, 0, left + new_w, h))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def _model_look_board(items: list[dict[str, Any]]) -> bytes:
    """참고 보드 — 옷은 상단 작은 스트립만. 2×2 격자가 출력에 남는 걸 막는다."""
    board = Image.new("RGB", (1024, 1536), _LOOK_PLATE_RGB)
    n = min(4, max(1, len(items)))
    slot_w = 1024 // n
    for i, item in enumerate(items[:4]):
        try:
            raw = supabase_admin.storage.from_(SUPABASE_BUCKET).download(item["storage_path"])
            image = Image.open(io.BytesIO(raw)).convert("RGBA")
        except Exception:
            continue
        image.thumbnail((slot_w - 24, 200))
        x = i * slot_w + (slot_w - image.width) // 2
        board.paste(image, (x, 20), image)
    buf = io.BytesIO()
    board.save(buf, format="PNG")
    return buf.getvalue()


def _ranked_garments(items):
    order = {slot: i for i, slot in enumerate(_LOOK_SLOT_ORDER)}
    return sorted((i for i in items if i.get("storage_path")),
                  key=lambda i: order.get(_category_key(i.get("category")), 99))


def _garment_edit_images(items: list[dict[str, Any]], start_at: int = 2, *, limit: int = 6) -> list[io.BytesIO]:
    """옷장 실물 컷을 별도 입력으로 넘긴다. 한 장 격자로 붙이면 출력에 칸이 남는다.

    순서는 Image 2+=의류 역할이 드러나게 상의→하의→아우터→신발→소품.
    """
    available = _ranked_garments(items)
    picked = list(enumerate(available[:limit], start=start_at))

    def fetch(n: int, item: dict[str, Any]) -> io.BytesIO | None:
        try:
            store = supabase_admin.storage.from_(SUPABASE_BUCKET)
            try:
                raw = store.download(item["storage_path"])
            except Exception as exc:
                # 읽기 전용 다운로드에서 일시적으로 연결이 끊긴 경우만 한 번 더 받는다.
                status = getattr(exc, "status_code", None) or getattr(exc, "status", None)
                if status and str(status) not in {"408", "429", "500", "502", "503", "504"}:
                    raise
                raw = store.download(item["storage_path"])
            image = Image.open(io.BytesIO(raw)).convert("RGBA")
            image.thumbnail((768, 768))
            buf = io.BytesIO()
            image.save(buf, format="PNG")
            slot = _category_key(item.get("category"))
            return _png_named(buf.getvalue(), f"{n:02d}-{slot}.png")
        except Exception as exc:  # noqa: BLE001
            print(f"[model-look] product input={n} error={type(exc).__name__}", flush=True)
            return None

    if not picked:
        return []
    # 순차로 받으면 Supabase 왕복이 장수만큼 쌓여 OpenAI 호출이 그만큼 늦게 시작한다.
    with ThreadPoolExecutor(max_workers=min(6, len(picked))) as pool:
        got = list(pool.map(lambda pair: fetch(*pair), picked))
    return [f for f in got if f is not None]


def _balance_studio_grey(img: Image.Image, *, warm_studio: bool = False, snap: bool = False,
                         personal: bool = False) -> Image.Image:
    """양쪽 스튜디오와 연결된 밝은 배경만 맞춘다. 옷 내부와 접지 그림자는 보존한다."""
    w, h = img.size
    edge = max(1, w // 16)
    sides = Image.new("RGB", (2, 32))
    for i, x in enumerate((0, w - edge)):
        sides.paste(img.crop((x, 0, x + edge, h)).resize((1, 32), Image.Resampling.BOX), (i, 0))
    # 어두운 모서리 하나만으로 중성 스튜디오 전체를 제외하지 않는다.
    min_side = 128 if snap else (140 if warm_studio else 175)
    if any(min(rgb) < min_side or max(rgb) - min(rgb) > 24 for _, rgb in sides.getcolors()):
        return img
    plate = sides.resize(img.size, Image.Resampling.BILINEAR)
    r, g, b = ImageChops.difference(img, plate).split()
    delta = ImageChops.lighter(ImageChops.lighter(r, g), b)
    # Flood only from the corners at reduced resolution, then protect edges at full resolution.
    red, green, blue = img.split()
    if warm_studio or snap:
        # 배경과 명도가 비슷해도 색 방향이 다른 셔츠와 피부는 제외한다.
        pr, pg, pb = plate.split()

        def channel_gap(a, b, c, d):
            return ImageChops.difference(ImageChops.subtract(a, b, offset=128),
                                         ImageChops.subtract(c, d, offset=128))

        gap = ImageChops.lighter(channel_gap(red, blue, pr, pb), channel_gap(green, blue, pg, pb))
        if snap:
            distance = ImageChops.lighter(delta, gap.point(lambda v: min(255, v * 3)))
        else:
            distance = ImageChops.lighter(delta.point(lambda v: int(v * .64)), gap.point(lambda v: min(255, v * 4)))
    else:
        chroma = ImageChops.subtract(ImageChops.lighter(red, ImageChops.lighter(green, blue)),
                                     ImageChops.darker(red, ImageChops.darker(green, blue)))
        distance = ImageChops.lighter(delta, chroma.point(lambda v: min(255, 2 * v)))
    if snap:
        small = distance.copy()
        small.thumbnail((320, 400), Image.Resampling.BOX)
        sw, sh = small.size
        small = small.filter(ImageFilter.MedianFilter(3))
        # 완만하게 밝아지는 종이는 같은 배경이다. 밝은 원단으로 넘어가는
        # 경계는 이웃 픽셀의 명도·색차 변화로 막고 바깥에서 연결된 부분만 쓴다.
        def local_range(channel):
            plane = channel.resize(small.size, Image.Resampling.BOX).filter(ImageFilter.MedianFilter(3))
            return ImageChops.subtract(plane.filter(ImageFilter.MaxFilter(3)), plane.filter(ImageFilter.MinFilter(3)))

        edge_change = ImageChops.lighter(local_range(img.convert("L")),
                                        local_range(ImageChops.subtract(red, blue, offset=128)))
        smooth = edge_change.point(lambda v: 255 if v <= 7 else 0)
        neutral = gap.resize(small.size, Image.Resampling.BOX).filter(ImageFilter.MedianFilter(3))
        neutral = neutral.point(lambda v: 255 if v <= 6 else 0)
        # 고른 배경에서는 낮은 허용치를 유지해 밝은 원단이 배경으로 새지 않게 한다.
        # 좌우 조도가 다를 때만 밝기 차이에 비례해 허용치를 넓힌다.
        luminance = sides.convert("L").resize((2, sh), Image.Resampling.BILINEAR)
        tolerance = Image.new("L", (1, sh))
        for y in range(sh):
            span = abs(luminance.getpixel((0, y)) - luminance.getpixel((1, y)))
            border = max(0, 1 - y / (.19 * sh), min(1, (y / sh - .76) / .11))
            tolerance.putpixel((0, y), min(46, 10 + max(0, span - 6, round(19 * border))))
        nearby = ImageChops.subtract(small, tolerance.resize(small.size)).point(lambda v: 255 if not v else 0)
        outside = ImageChops.darker(ImageChops.darker(smooth, neutral), nearby)
        for corner in ((0, 0), (sw - 1, 0), (0, sh - 1), (sw - 1, sh - 1)):
            if outside.getpixel(corner) == 255:
                ImageDraw.floodfill(outside, corner, 128)
        blend = outside.point(lambda v: 255 if v == 128 else 0)
        blend = blend.filter(ImageFilter.MaxFilter(3)).filter(ImageFilter.GaussianBlur(.75))
        # 흰 운동화는 바닥과 구별하기 어렵다. 발이 놓이는 중앙 하단은
        # 신발과 접지 그림자가 함께 보존되도록 보정 강도를 부드럽게 내린다.
        strength = distance.point(lambda v: min(242, max(0, (64 - v) * 12)))
        feet = Image.new("L", (1, h))
        feet.putdata([round(255 * min(1, max(0, (y / h - .79) / .08))) for y in range(h)])
        center = Image.new("L", (w, 1))
        center.putdata([round(255 * min(1, max(0, (.37 - abs(x / w - .5)) / .12))) for x in range(w)])
        protect = ImageChops.multiply(center.resize(img.size), feet.resize(img.size))
        strength = ImageChops.multiply(strength, ImageChops.invert(protect))
        mask = ImageChops.multiply(blend.resize(img.size, Image.Resampling.BILINEAR), strength)
        sweep = Image.new("RGB", (1, 4))
        sweep.putdata([(245, 244, 241), (240, 240, 238), (233, 233, 231), (237, 236, 233)])
        background = sweep.resize(img.size, Image.Resampling.BICUBIC)
        result = Image.composite(background, img, mask)
        look_floor.soften(img, result, background)
        if personal:
            look_hair.refine_edges(img, result, background, mask)
        return result
    small = distance.copy()
    small.thumbnail((200, 250), Image.Resampling.BOX)
    mask = small.point(lambda d: 255 if d < 45 else 0)
    for corner in ((0, 0), (mask.width - 1, mask.height - 1)):
        if mask.getpixel(corner) == 255:
            ImageDraw.floodfill(mask, corner, 128)
    connected = mask.point(lambda v: 255 if v == 128 else 0).resize(img.size, Image.Resampling.BILINEAR)
    strength = distance.point(lambda d: max(0, min(227, (45 - d) * 12)))
    if warm_studio:
        strength = distance.filter(ImageFilter.GaussianBlur(2)).point(lambda d: max(0, min(216, (45 - d) * 8)))
    # Preserve contact at the soles, then fade back to the studio floor at the lower edge.
    floor = Image.new("L", (1, h), 255)
    for y in range(round(h * .85), h):
        floor.putpixel((0, y), min(255, round(103 + 3400 * abs(y / h - .91))))
    strength = ImageChops.multiply(strength, floor.resize(img.size))
    grey = Image.new("RGB", (1, 4))
    grey.putdata([(235, 234, 232), (229, 228, 226), (220, 219, 217), (225, 224, 222)])
    return Image.composite(grey.resize(img.size, Image.Resampling.BICUBIC), img,
                           ImageChops.multiply(connected, strength))


def _frame_studio_look(png_bytes: bytes, *, off_white: bool = False, match_grey: bool = False,
                       warm_studio: bool = False, snap: bool = False, personal: bool = False) -> bytes:
    img = Image.open(io.BytesIO(png_bytes)).convert("RGB")
    # Off-white FLUX backgrounds can have a broad side shadow. Keep the camera axis fixed.
    if off_white or match_grey:
        w, h = img.size
        bounds = img.convert("L").point(lambda v: 255 if v < 135 else 0).getbbox()
        box = bounds
        if bounds:
            left, top, right, bottom = bounds
            half = max(w // 2 - left, right - w // 2)
            box = (w // 2 - half, top, w // 2 + half, bottom)
    else:
        box = _look_content_box(img)
    if not box:
        return png_bytes
    x0, y0, x1, y1 = box
    w, h = img.size
    if match_grey and (y1 - y0 < 0.65 * h or x1 - x0 > 0.9 * w):
        return png_bytes
    # 스냅은 프레임 안에서 인물 전체를 균일 배율로 키운다. 신체 부위별 변형은 없다.
    target, center, limit = (look_fit.SNAP_FILL, .502, 1.24) if snap else (.80, .51, 1.08 if match_grey else 1.0)
    scale = min(limit, h * target / max(1, y1 - y0), w * .86 / max(1, x1 - x0))
    if not match_grey and scale >= 0.999 and y0 >= h * 0.09 and y1 <= h * 0.92:
        return png_bytes
    feather = max(0, min(24, int(min(x0, y0, w - x1, h - y1) * scale / 2)))
    if match_grey:
        # Avoid mirroring shoe shadows into the bottom padding.
        feather = 0
    scaled = img.resize(
        (max(1, round(w * scale)), max(1, round(h * scale))), Image.Resampling.LANCZOS,
    )
    left = round(w * 0.5 - (x0 + x1) * 0.5 * scale)
    top = round(h * center - (y0 + y1) * 0.5 * scale)
    canvas = Image.new("RGB", (w, h))
    canvas.paste(scaled, (left, top))
    _pad_look_edges(
        canvas, max(0, left), max(0, top),
        min(w, left + scaled.width), min(h, top + scaled.height), feather=feather,
    )
    if match_grey:
        canvas = _balance_studio_grey(canvas, warm_studio=warm_studio, snap=snap, personal=personal)
    buf = io.BytesIO()
    canvas.save(buf, format="PNG")
    return buf.getvalue()


def _personal_look_framing_reference(png_bytes: bytes) -> bytes:
    image = Image.open(io.BytesIO(png_bytes)).convert('RGB')
    box = _look_content_box(image)
    if not box:
        return png_bytes
    x0, y0, x1, y1 = box
    person_h = y1 - y0
    cx = (x0 + x1) / 2
    crop = image.crop((max(0, int(cx - person_h * .15)), max(0, int(y0 - person_h * .02)),
                       min(image.width, int(cx + person_h * .15)), min(image.height, int(y0 + person_h * .23))))
    buf = io.BytesIO()
    crop.save(buf, format='PNG')
    return buf.getvalue()


def generate_model_look_image(
    user_id: str, item_ids: list[str], items: list[dict[str, Any]], gender: str | None = None,
    reference_png: bytes | None = None,
    composition_reference_png: bytes | None = None,
    wish: dict[str, Any] | None = None,
    mood: str = "",
    occasion: str = "",
    styles: list[str] | None = None,
    user_request: str = "",
    stage: Callable[[str], None] | None = None,
    personal: bool = False,
    explicit: bool = False,
    height: str | None = None,
    weight: str | None = None,
    pose: str = "",
) -> str | None:
    """성별별 스냅 레퍼런스에 옷장 실물을 입힌 전신 컷.

    기본 긴바지 착장은 기준 인물과 상품컷에 포즈 문장을 더한다.
    개인화는 얼굴 사진 + 스냅 구도 + 상품컷을 사용한다. 이전 착장 결과는 쓰지 않는다.

    stage(key)를 주면 실제 단계가 바뀔 때마다 부른다 — 화면 문구가 진짜 진행을
    따라가게. 단계 경계마다 걸린 시간도 로그에 남겨 어디가 느린지 재고 있다.
    """
    marks: list[tuple[str, float]] = []

    def mark(key: str) -> None:
        if marks and marks[-1][0] == key:
            return
        marks.append((key, time.perf_counter()))
        if stage:
            try:
                stage(key)
            except Exception:  # noqa: BLE001
                pass

    def phases() -> str:
        out = []
        for i, (key, at) in enumerate(marks):
            end = marks[i + 1][1] if i + 1 < len(marks) else time.perf_counter()
            out.append(f"{key}={int((end - at) * 1000)}ms")
        return " ".join(out)

    cast_gender = _look_gender_key(gender)
    use_cast = not personal and reference_png is None
    denim = [
        item for item in items
        if _category_key(item.get("category")) in {"top", "outer", "bottom", "skirt", "dress"}
        and look_fit.is_denim(item)
    ]
    use_lite = bool(denim)
    use_flux = not use_lite and flux_looks.configured()
    long_pants = any(
        _category_key(item.get("category")) == "bottom" and look_fit.long_pants(item) for item in items
    )
    trouser_fit = use_cast and composition_reference_png is None and long_pants
    if use_lite:
        look_model, quality = lite_images.MODEL, "1K"
    elif use_cast or use_flux:
        look_model, quality = flux_looks.MODEL, "928x1152"
    else:
        look_model, quality = OPENAI_IMAGE_MODEL_LOOK, OPENAI_IMAGE_QUALITY_LOOK
    hem_seed = look_cache_key(item_ids)
    composition_tag = hashlib.sha256(composition_reference_png or reference_png or b'').hexdigest()[:12]
    if pose:
        composition_tag += "-" + hashlib.sha256(pose.encode()).hexdigest()[:8]
    if use_cast:
        key = f"cast-snap-v2-{look_model}-{hem_seed}-{cast_gender}-{composition_tag}-floor1-{REFERENCE_REV}"
    elif personal:
        identity_tag = hashlib.sha256(reference_png or b'').hexdigest()[:12]
        key = f"model-snap-v2-gender2-{hem_seed}-{cast_gender}-personal-body2-facepose1-hair1-{identity_tag}-{composition_tag}-{str(height or '').strip()}-{str(weight or '').strip()}-{look_model}-{quality}-floor1-{REFERENCE_REV}"
    else:
        key = f"model-snap-v2-gender2-{hem_seed}-{cast_gender}-{composition_tag}-{look_model}-{quality}-floor1-{REFERENCE_REV}"
    t0 = time.perf_counter()
    cached = (
        supabase_admin.table("generated_images")
        .select("*")
        .eq("user_id", user_id)
        .eq("cache_key", key)
        .limit(1)
        .execute()
        .data
        or []
    )
    if cached:
        ms = int((time.perf_counter() - t0) * 1000)
        print(f"[timing] model-look cache=1 key={key[-24:]} duration_ms={ms}", flush=True)
        return cached[0].get("image_url")
    configured = lite_images.configured() if use_lite else (use_flux or (not use_cast and openai_client))
    if not AI_TEST_MODE and not configured:
        print(f"[model-look] provider not configured model={look_model}", flush=True)
        if explicit:
            raise HTTPException(status_code=503, detail="지금은 AI 착장 서비스를 이용할 수 없어요.")
        return None
    if not AI_TEST_MODE and not charge_credit(user_id, "model_look", {"cache_key": key}):
        if explicit:
            raise HTTPException(status_code=402, detail="착장 이미지를 만들 크레딧이 부족해요.")
        return None

    def generate(refs, prompt, products, metadata):
        garments = [product.getvalue() for product in products]
        if use_lite:
            notes = [
                look_fit.denim_color(photo, index)
                for index, (item, photo) in enumerate(zip(_ranked_garments(items), garments), len(refs) + 1)
                if item in denim
            ]
            prompt += "\n" + "\n".join(notes)
        return call_ai(
            user_id, "model_look", lite_images.generate if use_lite else flux_looks.generate,
            [*refs, *garments], prompt, provider="google" if use_lite else "bfl",
            metadata={"model": look_model, "size": quality, "cache_key": key, **metadata},
            **({"ratio": "4:5"} if use_lite else {}),
        ).png

    try:
        mark("prep")
        studio_reference = None
        if use_cast and cast_gender == "x":
            cast_gender = flux_looks.random_gender()
        # 체형만 적용하면 기준 캐릭터를 유지한다. 얼굴 적용 시 포즈는 문장으로만 보낸다.
        profile_only = bool(personal and (use_flux or use_lite) and reference_png
                            and reference_png != composition_reference_png)
        composition = composition_reference_png
        if profile_only or (composition is None and not (reference_png and not personal)) or (personal and pose):
            studio_reference = choose_studio_reference(cast_gender, user_id, pose)
            if studio_reference and composition is None and not trouser_fit and not profile_only:
                composition = _image_bytes_to_png(studio_reference["path"].read_bytes())
        pose_note = ""
        if studio_reference:
            pose_note = look_fit.pose_direction(studio_reference) if long_pants else studio_reference["pose_note"]
        ref_meta = {"reference_id": studio_reference["id"] if studio_reference else None, "reference_rev": REFERENCE_REV}
        if use_cast:
            if trouser_fit:
                pose_note = pose_note or "Face the viewer, weight on one leg."
            elif not composition:
                return None
            model_path = flux_looks.choose_model(cast_gender)
            identity = model_path.read_bytes()
            if AI_TEST_MODE:
                out = _image_bytes_to_png(identity)
            else:
                refs = [identity] if trouser_fit else [identity, composition]
                garments = _garment_edit_images(items, start_at=len(refs) + 1, limit=10 - len(refs))
                if not garments or len(garments) < sum(bool(item.get("storage_path")) for item in items):
                    return None
                mark("dress")
                prompt = flux_looks.prompt(cast_gender, _model_look_outfit_rules(items), model_path.stem,
                                           pose_note, trouser_fit=trouser_fit)
                out = generate(refs, prompt, garments, {**ref_meta, "cast": model_path.stem, "trouser_fit": trouser_fit})
        else:
            composition = composition or reference_png or _ensure_model_identity_png(user_id, gender)
            identity = reference_png or composition
            if personal and not profile_only and height and weight and composition and identity == composition:
                # Body-only personalization keeps the existing cropped default identity path.
                identity = composition = _personal_look_framing_reference(composition)
            prompt = _model_look_prompt_with_reference(
                gender, items, wish, hem_seed,
                mood=mood, occasion=occasion, styles=styles, user_request=user_request,
                personal=personal, height=height, weight=weight, profile_only=profile_only,
            )
            if pose_note:
                prompt += ("\nPose direction: " if profile_only else "\nPose direction takes priority over the example pose. ") + pose_note
            if AI_TEST_MODE:
                print("[model-look] TEST MODE — 기준 인물만, AI 미호출 ($0)", flush=True)
                out = identity or _model_look_board(items)
            elif use_lite or use_flux:
                if not identity or (personal and not composition):
                    return None
                refs = [identity, composition] if personal and not profile_only else [identity]
                garments = _garment_edit_images(items, start_at=len(refs) + 1, limit=10 - len(refs))
                if not garments or len(garments) < sum(bool(i.get("storage_path")) for i in items):
                    return None
                mark("dress")
                out = generate(refs, prompt, garments, {**ref_meta, "personal": personal})
            elif identity:
                images = [_png_named(identity, "01-profile.png" if personal else "01-default-reference.png")]
                if personal and composition:
                    images.append(_png_named(composition, "02-default-look-reference.png"))
                garments = _garment_edit_images(items, start_at=len(images) + 1)
                if personal and len(garments) < sum(bool(item.get("storage_path")) for item in items):
                    return None
                images.extend(garments)
                mark("dress")
                kwargs: dict[str, Any] = {
                    "model": look_model,
                    "image": images,
                    "prompt": prompt,
                    "size": "1024x1280",
                    "quality": quality,
                }
                if "gpt-image-2" not in look_model:
                    kwargs["input_fidelity"] = "high"
                result = call_ai(user_id, "model_look", openai_client.with_options(timeout=OPENAI_IMAGE_TIMEOUT).images.edit, metadata={"reference_id": studio_reference["id"] if studio_reference else None, "reference_rev": REFERENCE_REV, "cache_key": key}, **kwargs)
                out = base64.b64decode(result.data[0].b64_json)
            else:
                board = _model_look_board(items)
                mark("dress")
                result = call_ai(user_id, "model_look", openai_client.with_options(timeout=OPENAI_IMAGE_TIMEOUT).images.edit, metadata={"reference_id": studio_reference["id"] if studio_reference else None, "reference_rev": REFERENCE_REV, "cache_key": key},
                    model=look_model,
                    image=_png_named(board, "clothes.png"),
                    prompt=_model_look_prompt(gender) + "\n" + _model_look_outfit_rules(items)
                    + "Use natural adult proportions, 7 to 7.5 head-heights tall, without elongated fashion-model legs.",
                    size="1024x1280",
                    quality=quality,
                )
                out = base64.b64decode(result.data[0].b64_json)
        mark("finish")
        try:
            out = _remove_look_background_seams(out)
            out = _crop_look_to_card(out)
            out = _frame_studio_look(out, match_grey=True, warm_studio=use_lite, snap=True, personal=personal)
        except Exception as crop_exc:  # noqa: BLE001
            print(f"[model-look] crop skip: {crop_exc}", flush=True)
        out = stamp_look(out)
        mark("save")
        storage_path = f"{user_id}/looks/{key}.png"
        image_url = upload_bytes(storage_path, out, "image/png")
        supabase_admin.table("generated_images").insert(
            {"user_id": user_id, "cache_key": key, "kind": "model_look", "storage_path": storage_path, "image_url": image_url}
        ).execute()
        ms = int((time.perf_counter() - t0) * 1000)
        print(
            f"[timing] model-look cache=0 quality={quality} identity={bool(identity)} "
            f"inputs={len(items)} duration_ms={ms} ({ms / 1000:.1f}s) {phases()}",
            flush=True,
        )
        return image_url
    except Exception as exc:  # noqa: BLE001
        ms = int((time.perf_counter() - t0) * 1000)
        status = getattr(exc, "status_code", None)
        print(f"[model-look] model={look_model} stage={marks[-1][0] if marks else 'start'} "
              f"http={status} error={type(exc).__name__} duration_ms={ms}", flush=True)
        if marks and marks[-1][0] == "dress" and status == 429:
            raise HTTPException(503, "AI 착장 요청이 일시적으로 제한됐어요. 잠시 후 다시 시도해 주세요.") from exc
        if explicit and marks and marks[-1][0] == "dress" and status in (500, 502, 503, 504):
            raise HTTPException(503, "지금은 AI 착장을 만들기 어려워요. 잠시 후 다시 시도해 주세요.") from exc
        return None


DEPLOY_REV = os.environ.get("RENDER_GIT_COMMIT") or os.environ.get("GIT_COMMIT") or "dev"
_WEATHER_CACHE: dict[tuple[float, float], tuple[float, dict[str, Any]]] = {}


def _weather_condition(code: Any) -> str:
    labels = {
        0: "맑음", 1: "대체로 맑음", 2: "구름 조금", 3: "흐림",
        45: "안개", 48: "안개", 51: "이슬비", 53: "이슬비", 55: "이슬비",
        61: "비", 63: "비", 65: "비", 71: "눈", 73: "눈", 75: "눈", 80: "소나기",
        81: "소나기", 82: "소나기", 95: "뇌우",
    }
    return labels.get(int(code) if code is not None else -1, "날씨 정보")


def _weather_city_label(value: Any) -> str:
    return str(value or "").strip().replace("특별자치시", "").replace("특별시", "").replace("광역시", "")


def _weather_city_name(latitude: float, longitude: float) -> str:
    try:
        request = UrlRequest(
            "https://nominatim.openstreetmap.org/reverse"
            f"?format=jsonv2&lat={latitude:.4f}&lon={longitude:.4f}&zoom=10&accept-language=ko",
            headers={"User-Agent": "RealCloset weather location/1.0"},
        )
        with urlopen(request, timeout=10) as response:  # noqa: S310 - fixed public geocoder URL
            address = (json.load(response).get("address") or {})
        return _weather_city_label(
            address.get("city") or address.get("town") or address.get("municipality")
            or address.get("county") or address.get("state") or address.get("state_district")
            or address.get("city_district")
        )
    except Exception:  # noqa: BLE001 - leave the city unresolved rather than guess
        return ""


def _weather_observation(latitude: float, longitude: float) -> tuple[dict[str, Any], dict[str, Any]]:
    url = (
        f"https://api.open-meteo.com/v1/forecast?latitude={latitude:.4f}&longitude={longitude:.4f}"
        "&current=temperature_2m,apparent_temperature,weather_code&daily=temperature_2m_max,temperature_2m_min"
        "&timezone=Asia%2FSeoul&forecast_days=1"
    )
    request = UrlRequest(url, headers={"User-Agent": "RealCloset weather/1.0 (+https://realcloset.vercel.app)"})
    with urlopen(request, timeout=8) as response:  # noqa: S310 - fixed public weather URL
        raw = json.load(response)
    return raw.get("current") or {}, raw.get("daily") or {}


def _weather_for_location(latitude: float | None = None, longitude: float | None = None) -> dict[str, Any]:
    """현재 위치 좌표의 Open-Meteo 관측값을 30분 캐시한다.

    위치 권한이 없을 때만 서울을 안전한 기본값으로 쓴다. 좌표는 요청 처리와 날씨
    조회에만 사용하며 저장하지 않는다.
    """
    has_device_location = (
        isinstance(latitude, (int, float)) and isinstance(longitude, (int, float))
        and -90 <= latitude <= 90 and -180 <= longitude <= 180
    )
    lat = float(latitude) if has_device_location else 37.5665
    lon = float(longitude) if has_device_location else 126.9780
    cache_key = (round(lat, 2), round(lon, 2))
    now = time.monotonic()
    cached = _WEATHER_CACHE.get(cache_key)
    if cached and now - cached[0] < 1800:
        return cached[1]
    city = "서울"
    current: dict[str, Any] = {}
    daily: dict[str, Any] = {}
    weather_error: Exception | None = None
    executor: ThreadPoolExecutor | None = None
    try:
        if has_device_location:
            executor = ThreadPoolExecutor(max_workers=2)
            city_future = executor.submit(_weather_city_name, lat, lon)
            weather_future = executor.submit(_weather_observation, lat, lon)
            city = city_future.result()
            current, daily = weather_future.result()
        else:
            current, daily = _weather_observation(lat, lon)
    except Exception as exc:  # noqa: BLE001
        weather_error = exc
    finally:
        if executor:
            executor.shutdown(wait=False, cancel_futures=True)
    city_resolved = bool(city)
    city = city or "지역 확인 중"
    fallback = {
        "city": city,
        "cityResolved": city_resolved,
        "status": "error", "temp": None, "feels": None, "cond": "날씨 정보", "hi": None, "lo": None,
        "source": "device" if has_device_location else "fallback",
    }
    try:
        if weather_error:
            raise weather_error
        weather = {
            "city": city,
            "cityResolved": city_resolved,
            "status": "ready",
            "temp": round(float(current.get("temperature_2m"))),
            "feels": round(float(current.get("apparent_temperature") if current.get("apparent_temperature") is not None else current.get("temperature_2m"))),
            "cond": _weather_condition(current.get("weather_code")),
            "hi": round(float((daily.get("temperature_2m_max") or [None])[0])),
            "lo": round(float((daily.get("temperature_2m_min") or [None])[0])),
            "source": "device" if has_device_location else "fallback",
        }
    except Exception as exc:  # noqa: BLE001
        print(f"[weather] fetch failed lat={lat:.2f} lon={lon:.2f}: {exc}", flush=True)
        weather = fallback
    if weather.get("cond") != "날씨 정보":
        _WEATHER_CACHE[cache_key] = (now, weather)
    return weather


@app.head("/api/live/awake", include_in_schema=False)
async def live_awake() -> Response:
    """활성 화면의 절전 방지 요청은 인증, DB, AI를 사용하지 않는다."""
    return Response(status_code=204, headers={"Cache-Control": "no-store"})


@app.get("/health")
def health(db: bool = False) -> dict[str, Any]:
    if db:
        try:
            require_supabase()
            supabase_admin.table("profiles").select("id").limit(1).execute()
        except Exception as exc:
            raise HTTPException(status_code=503, detail="Database unavailable") from exc
    return {
        "ok": True,
        "openai": bool(openai_client),
        "supabase": bool(SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY),
        "rev": (DEPLOY_REV or "")[:12],
        "look_test_limit": LOOK_TEST_LIMIT,
        "flux": flux_looks.configured(),
        "google_lite": lite_images.configured(),
        **({"database": True} if db else {}),
    }


@app.get("/api/live/weather")
def live_weather(
    lat: float | None = Query(default=None, ge=-90, le=90),
    lon: float | None = Query(default=None, ge=-180, le=180),
) -> dict[str, Any]:
    return _weather_for_location(lat, lon)


@app.get("/me")
def me(user: UserContext = Depends(current_user)) -> dict[str, Any]:
    return {"user": user.model_dump(), "credits": credit_balance(user.id)}


@app.get("/usage/credits")
def credits(user: UserContext = Depends(current_user)) -> dict[str, Any]:
    return {"remaining": credit_balance(user.id), "included": DEFAULT_IMAGE_CREDITS}


@app.get("/wardrobe")
def list_wardrobe(user: UserContext = Depends(current_user)) -> dict[str, Any]:
    rows = (
        supabase_admin.table("wardrobe_items")
        .select("*")
        .eq("user_id", user.id)
        .neq("status", "deleted")
        .order("created_at", desc=True)
        .execute()
        .data
        or []
    )
    return {"items": [item_payload(row) for row in rows]}


@app.post("/wardrobe/upload")
async def upload_item(
    status: str = "owned",
    file: UploadFile = File(...),
    user: UserContext = Depends(current_user),
) -> dict[str, Any]:
    require_supabase()
    suffix = os.path.splitext(file.filename or "image.jpg")[1] or ".jpg"
    content_type = file.content_type or "image/jpeg"
    raw = await file.read()
    with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as tmp:
        tmp.write(raw)
        tmp_path = tmp.name
    try:
        meta = classify_item(tmp_path)
        require_fashion_item(meta)
        item_name, item_color = _normalize_item_name_color(
            meta.get("name") or "새 옷",
            meta.get("color") or "neutral",
        )
        meta = {**meta, "name": item_name, "color": item_color}
        original_path = f"{user.id}/original/{uuid.uuid4().hex}{suffix}"
        original_url = upload_bytes(original_path, raw, content_type)
        product_bytes = resolve_product_image(user.id, tmp_path, meta)
        image_path = original_path
        image_url = original_url
        item_meta: dict[str, Any] = {
            "tags": meta.get("tags") or [],
            "has_text_logo": bool(meta.get("has_text_logo")),
            "logo_text": str(meta.get("logo_text") or "").strip()[:80],
            "original_path": original_path,
            "original_url": original_url,
        }
        if product_bytes:
            image_path, image_url = save_product_image(user.id, product_bytes)
            item_meta["bg_norm"] = _BG_NORM_VERSION
        row = (
            supabase_admin.table("wardrobe_items")
            .insert(
                {
                    "user_id": user.id,
                    "name": item_name,
                    "category": meta.get("category") or "top",
                    "color": item_color,
                    "image_url": image_url,
                    "storage_path": image_path,
                    "source": "upload",
                    "status": status if status in {"owned", "considering"} else "owned",
                    "metadata": item_meta,
                }
            )
            .execute()
            .data[0]
        )
        return {"item": item_payload(row), "credits": credit_balance(user.id)}
    finally:
        try:
            os.remove(tmp_path)
        except OSError:
            pass


@app.patch("/wardrobe/{item_id}")
def update_item(item_id: str, body: WardrobeUpdate, user: UserContext = Depends(current_user)) -> dict[str, Any]:
    patch = {k: v for k, v in body.model_dump().items() if v is not None}
    if not patch:
        return {"ok": True}
    row = (
        supabase_admin.table("wardrobe_items")
        .update(patch)
        .eq("id", item_id)
        .eq("user_id", user.id)
        .execute()
        .data
    )
    return {"item": item_payload(row[0]) if row else None}


@app.delete("/wardrobe/{item_id}")
def delete_item(item_id: str, user: UserContext = Depends(current_user)) -> dict[str, Any]:
    supabase_admin.table("wardrobe_items").update({"status": "deleted"}).eq("id", item_id).eq("user_id", user.id).execute()
    return {"ok": True}


@app.post("/recommend/daily")
def recommend_daily(body: RecommendRequest, user: UserContext = Depends(current_user)) -> dict[str, Any]:
    return create_recommendations(user, None, body, "daily")


@app.post("/recommend/purchase-check")
def recommend_purchase(body: RecommendRequest, user: UserContext = Depends(current_user)) -> dict[str, Any]:
    if not body.anchor_id:
        raise HTTPException(status_code=400, detail="어떤 옷과 맞춰 볼지 먼저 골라 주세요.")
    anchor_rows = (
        supabase_admin.table("wardrobe_items")
        .select("*")
        .eq("id", body.anchor_id)
        .eq("user_id", user.id)
        .limit(1)
        .execute()
        .data
        or []
    )
    if not anchor_rows:
        raise HTTPException(status_code=404, detail="고민 중인 옷을 찾지 못했어요. 다시 올려 주세요.")
    return create_recommendations(user, anchor_rows[0], body, "purchase")


def create_recommendations(user: UserContext, anchor: dict[str, Any] | None, body: RecommendRequest, rec_type: str) -> dict[str, Any]:
    rows = (
        supabase_admin.table("wardrobe_items")
        .select("*")
        .eq("user_id", user.id)
        .eq("status", "owned")
        .order("created_at", desc=True)
        .execute()
        .data
        or []
    )
    pool = rows[:]
    if anchor:
        pool = [anchor, *pool]
    if len(pool) < 2:
        raise HTTPException(status_code=400, detail="코디를 만들려면 옷장에 옷이 2개 이상 필요해요.")
    combos = recommend_text(user.id, anchor, pool, body.style, min(max(body.max_combos, 1), 10))
    outfits = []
    by_id = {item["id"]: item for item in pool}
    for combo in combos:
        combo_items = [by_id[item_id] for item_id in combo["item_ids"] if item_id in by_id]
        look_url = generate_look_image(user.id, combo, combo_items) if body.make_images else None
        row = (
            supabase_admin.table("outfits")
            .insert(
                {
                    "user_id": user.id,
                    "label": combo["label"],
                    "mood": combo["mood"],
                    "type": rec_type,
                    "item_ids": combo["item_ids"],
                    "look_image_url": look_url,
                    "metadata": {"style": body.style},
                }
            )
            .execute()
            .data[0]
        )
        outfits.append(outfit_payload(row, combo_items))
    return {"outfits": outfits, "credits": credit_balance(user.id)}


@app.get("/outfits")
def list_outfits(user: UserContext = Depends(current_user)) -> dict[str, Any]:
    rows = (
        supabase_admin.table("outfits")
        .select("*")
        .eq("user_id", user.id)
        .order("created_at", desc=True)
        .limit(50)
        .execute()
        .data
        or []
    )
    item_ids = sorted({item_id for row in rows for item_id in (row.get("item_ids") or [])})
    items = []
    if item_ids:
        items = (
            supabase_admin.table("wardrobe_items")
            .select("*")
            .eq("user_id", user.id)
            .in_("id", item_ids)
            .execute()
            .data
            or []
        )
    by_id = {item["id"]: item for item in items}
    return {"outfits": [outfit_payload(row, [by_id[i] for i in row.get("item_ids", []) if i in by_id]) for row in rows]}


@app.post("/outfits/{outfit_id}/save")
def save_outfit(outfit_id: str, body: OutfitAction, user: UserContext = Depends(current_user)) -> dict[str, Any]:
    patch: dict[str, Any] = {}
    if body.saved is not None:
        patch["saved"] = body.saved
    if body.worn is not None:
        patch["worn_at"] = now_iso() if body.worn else None
    if not patch:
        return {"ok": True}
    supabase_admin.table("outfits").update(patch).eq("id", outfit_id).eq("user_id", user.id).execute()
    return {"ok": True}


# ---------------------------------------------------------------------------
# /api/live/* — compatibility layer for the ported prototype UI.
# The prototype expects garment items shaped as { id, serverId, name,
# category(KO), color, img } and outfits as { id, label, mood, itemIds, lookImg }.
# Look images are composed client-side by <LookComposite>, so we skip paid image
# generation here and return lookImg=null to keep the daily flow free.
# ---------------------------------------------------------------------------

LIVE_STATUS_MAP = {
    "owned": "owned",
    "considering": "considering",
    "pending": "pending",
    "archived": "archived",
    "delete": "deleted",
    "deleted": "deleted",
}


class LiveImportUrl(BaseModel):
    url: str
    status: str = "owned"
    extract_hint: str = ""
    # 이미 옷장에 있는 상품이면 추출·저장을 건너뛴다. 일괄 등록에서 특히 중요하다 —
    # 프론트가 걸러 주지 않더라도 여기서 막아야 중복도 비용도 막힌다.
    skip_duplicate: bool = True


class LiveOrderCollect(BaseModel):
    platform: str = "musinsa"
    width: int = 384
    height: int = 520


class LiveOrderInput(BaseModel):
    t: str
    x: float | None = None
    y: float | None = None
    text: str | None = None
    key: str | None = None
    dy: float | None = None


_order_proc: dict[str, subprocess.Popen] = {}


class LiveCoordinate(BaseModel):
    max_combos: int = 4
    style: str = "dandy"
    # 마이페이지 선호 무드(복수 가능). 있으면 style보다 우선해 톤에 반영
    styles: list[str] = []
    anchor_id: str | None = None
    # 이미 보여준 조합(item id 목록) — 더 추천 시 중복 방지
    exclude_item_ids: list[list[str]] = []
    # 마이페이지 'AI 착장 이미지' 토글. 켜져 있으면 코디마다 전신 컷을 만든다(비용 큼).
    model_look: bool = False
    personal_model_look: bool = False
    face_data_url: str | None = None
    # 오늘 코디의 날짜 선택 — 어느 날짜용으로 만든 코디인지 남긴다 (YYYY-MM-DD)
    for_date: str | None = None
    # 옷장에서 고른 아이템 — 모든 코디에 반드시 들어간다 (선택 기반 추천)
    include_item_ids: list[str] = []
    # 옷장에 없는 아이템 하나를 제안으로 끼운 코디 수 (0이면 옷장 안에서만)
    wish_combos: int = 0
    external_only: bool = False
    # 마이페이지 프로필 — 퍼스널 컬러·선호 실루엣·색 계열까지 코디에 반영한다
    personal_color: str | None = None
    fit: str | None = None
    palettes: list[str] = []
    gender: str | None = None
    age: str | None = None
    height: str | None = None
    weight: str | None = None
    weather: dict[str, Any] | None = None


class LiveLookOutfit(BaseModel):
    id: str
    item_ids: list[str] = []
    label: str = ""
    mood: str = ""
    styles: list[str] = []
    wish: dict[str, Any] | None = None


class LiveLooks(BaseModel):
    gender: str | None = None
    personal_model_look: bool = False
    face_data_url: str | None = None
    height: str | None = None
    weight: str | None = None
    explicit: bool = False
    outfits: list[LiveLookOutfit] = []


class LiveDailyReset(BaseModel):
    for_date: str
    ids: list[str] = []


class LiveStatus(BaseModel):
    ids: list[str] = []
    status: str = "owned"


# ---- 중복 감지 -----------------------------------------------------------------
# 이미 등록한 옷을 구매내역에서 또 담으면 옷장이 지저분해지고 추출 비용도 두 번 든다.
# 주소만 비교하면 같은 상품을 다른 경로(모바일 도메인·단축 URL·다른 몰)로 담은 경우를
# 놓치므로, 신호를 여러 개 쓴다. 전부 AI 없이 계산한다(주소·상품코드·이름·사진 해시).

_DUP_STOPWORDS = {
    "유니섹스", "남성", "여성", "공용", "정품", "신상", "무료배송", "단독",
    "기획", "세트", "택배", "국내배송", "새상품", "미착용",
}
_SIZE_TOKEN = re.compile(r"^(xxs|xs|s|m|l|xl|xxl|2xl|3xl|free|\d{2,3}(cm|mm)?)$", re.I)


def _query_key(name: str) -> str:
    """goods_no / productNo → goodsno / productno. 쇼핑몰마다  punct를 다르게 쓴다."""
    return re.sub(r"[^a-z0-9]", "", (name or "").lower())


_PRODUCT_CODE_KEYS = frozenset({"goodsno", "productno", "itemid", "prdno", "productid"})


def _product_code(url: str) -> str:
    """상품 식별자. 쿼리(product_no=…, goodsNo=…)나 경로 끝의 긴 숫자."""
    try:
        u = urlparse(url)
    except Exception:  # noqa: BLE001
        return ""
    q = parse_qs(u.query or "")
    for k, vals in q.items():
        nk = _query_key(k)
        if nk in _PRODUCT_CODE_KEYS and vals and str(vals[0]).strip():
            return f"{nk}:{str(vals[0]).strip()}"
    tail = [seg for seg in (u.path or "").split("/") if seg]
    for seg in reversed(tail):
        if re.fullmatch(r"\d{5,}", seg):
            return f"path:{seg}"
    return ""


def _url_key(url: str) -> str:
    """추적 파라미터·꼬리 슬래시·m. 서브도메인을 떼고 남는 주소."""
    try:
        u = urlparse(url if re.match(r"^https?://", url or "", re.I) else f"https://{url}")
    except Exception:  # noqa: BLE001
        return (url or "").strip().lower()
    host = (u.hostname or "").lower()
    host = re.sub(r"^(www|m|mobile|order|shop|store)\.", "", host)
    code = _product_code(url)
    path = (u.path or "").rstrip("/").lower()
    return f"{host}{path}" + (f"|{code}" if code else "")


def _name_tokens(name: str) -> set[str]:
    """이름을 비교 가능한 토큰으로. 대괄호·색·사이즈·판매문구는 버린다."""
    text = html_lib.unescape(str(name or ""))
    text = re.sub(r"[\[\(\{][^\]\)\}]*[\]\)\}]", " ", text)   # [유니섹스] (단독) 등
    text = text.split("_")[0] if "_" in text else text             # 이름_색상
    text = re.sub(r"[^0-9A-Za-z가-힣]+", " ", text).strip().lower()
    out = set()
    for tok in text.split():
        if len(tok) < 2 or tok in _DUP_STOPWORDS or _SIZE_TOKEN.match(tok):
            continue
        if _norm_color_token(tok) in {_norm_color_token(c) for c in COLOR_WORDS}:
            continue
        out.add(tok)
    return out


def _name_similarity(a: set[str], b: set[str]) -> float:
    """토큰 포함도. 한쪽이 다른 쪽을 거의 담고 있으면 같은 상품으로 본다."""
    if not a or not b:
        return 0.0
    inter = len(a & b)
    return inter / min(len(a), len(b))


def _content_crop(rgb: Image.Image) -> Image.Image:
    """상품컷은 대부분이 빈 배경이라 그대로 지문을 뜨면 서로 다 비슷해진다.
    배경색과 다른 영역(=옷)만 잘라 낸 뒤 비교한다."""
    w, h = rgb.size
    edge = rgb.crop((0, 0, w, max(1, h // 20)))
    ext = edge.getextrema()
    bg = tuple((lo + hi) // 2 for lo, hi in ext)
    diff = ImageChops.difference(rgb, Image.new("RGB", rgb.size, bg)).convert("L")
    box = diff.point(lambda v: 255 if v > 24 else 0).getbbox()
    if not box:
        return rgb
    bw, bh = box[2] - box[0], box[3] - box[1]
    if bw < w * 0.15 or bh < h * 0.15:
        return rgb
    return rgb.crop(box)


_FP_VERSION = 2
_FP_GRID = 16   # dHash 해상도(16×16 = 256bit). 64bit는 '흰 배경 + 어두운 옷'끼리 너무 쉽게 겹쳤다.
_FP_COLOR = 6   # 색 격자(6×6×3 = 108값)


def _image_fingerprint(raw: bytes) -> dict[str, Any] | None:
    """사진 지문: 형태(dHash 256bit) + 색(6×6 평균색).

    상품컷은 대부분 흰 배경이라 저해상도 해시로는 '어두운 상의'끼리 다 비슷해진다.
    해상도를 올리고 색까지 함께 봐야 '같은 옷 다른 색'과 '다른 옷 같은 배경'을 가른다.
    리사이즈·재압축·약한 크롭에는 견딘다."""
    try:
        rgb = _content_crop(Image.open(io.BytesIO(raw)).convert("RGB"))
    except Exception:  # noqa: BLE001
        return None
    gray = rgb.convert("L").resize((_FP_GRID + 1, _FP_GRID), Image.BILINEAR)
    px = gray.load()
    bits = 0
    for y in range(_FP_GRID):
        for x in range(_FP_GRID):
            bits = (bits << 1) | (1 if px[x, y] > px[x + 1, y] else 0)
    cells = rgb.resize((_FP_COLOR, _FP_COLOR), Image.BILINEAR)
    color = list(cells.tobytes())   # RGB 순서로 평탄화된 값
    return {"v": _FP_VERSION, "d": bits, "c": color}


def _hamming(a: int, b: int) -> int:
    return bin(a ^ b).count("1")


def _color_distance(a: list[int], b: list[int]) -> float:
    if not a or not b or len(a) != len(b):
        return 255.0
    return sum(abs(x - y) for x, y in zip(a, b)) / len(a)


def _fp_usable(fp: Any) -> bool:
    return isinstance(fp, dict) and fp.get("v") == _FP_VERSION and isinstance(fp.get("d"), int)


def _fp_match(a: dict[str, Any] | None, b: dict[str, Any] | None) -> str:
    """두 지문이 같은 사진인지. 'same'(확실) / 'near'(비슷) / ''(다름).

    256비트 중 8%(20비트) 이내 + 색 차이 10 이내면 같은 사진으로 본다. 쇼핑몰은 같은
    상품에 같은 사진을 쓰므로 이 정도면 리사이즈·재압축 차이만 흡수한다."""
    if not (_fp_usable(a) and _fp_usable(b)):
        return ""
    shape = _hamming(a["d"], b["d"])
    color = _color_distance(a.get("c") or [], b.get("c") or [])
    if shape <= 20 and color <= 10:
        return "same"
    if shape <= 40 and color <= 18:
        return "near"
    return ""


def _fetch_bytes(url: str, limit: int = 3_000_000) -> bytes | None:
    if not url:
        return None
    try:
        res = requests.get(url, timeout=8, stream=True)
        if res.status_code >= 400:
            return None
        raw = res.raw.read(limit + 1, decode_content=True)
        return raw if raw and len(raw) <= limit else (raw[:limit] if raw else None)
    except Exception:  # noqa: BLE001
        return None


def _wardrobe_dupe_index(user_id: str, with_hashes: bool = True) -> list[dict[str, Any]]:
    """중복 비교용 옷장 색인. 사진 해시는 metadata에 저장해 두고 재사용한다.

    지운 아이템은 넣지 않는다 — 사용자가 지웠으면 다시 담을 수 있어야 한다.
    보관(archived)은 넣는다 — 옷장에 있는 옷이다.
    pending(등록 확인 전 초안)은 빼 둔다. 실패·취소를 새로고침한 뒤에도
    '같은 주소'로 막히면 빈 옷장처럼 보이는데 다시 담지를 못한다.
    """
    rows = (
        supabase_admin.table("wardrobe_items")
        .select("id,name,color,image_url,metadata,status")
        .eq("user_id", user_id)
        .neq("status", "deleted")
        .neq("status", "pending")
        .limit(1000)
        .execute()
        .data
        or []
    )
    index: list[dict[str, Any]] = []
    missing: list[dict[str, Any]] = []
    for row in rows:
        meta = row.get("metadata") or {}
        entry = {
            "id": row["id"],
            "name": row.get("name") or "",
            "tokens": _name_tokens(row.get("name")),
            "color": _norm_color_token(_split_color_from_title(row.get("name") or "")[1] or row.get("color") or ""),
            "brand": str(meta.get("brand") or "").strip().lower(),
            "store": str(meta.get("store") or "").strip().lower(),
            "url_key": _url_key(str(meta.get("source_url") or "")),
            "code": _product_code(str(meta.get("source_url") or "")),
            "fp": meta.get("img_fp") if _fp_usable(meta.get("img_fp")) else None,
            "meta": meta,
        }
        index.append(entry)
        if with_hashes and not _fp_usable(entry["fp"]):
            missing.append(entry)

    if missing:
        # 원본(쇼핑몰에서 받은 사진)을 해시한다. 컷아웃 결과는 배경이 지워져 있어
        # 쇼핑몰 썸네일과 비교되지 않는다.
        def fill(entry: dict[str, Any]) -> None:
            meta = entry["meta"]
            src = meta.get("original_url") or ""
            raw = _fetch_bytes(src)
            fp = _image_fingerprint(raw) if raw else None
            if not fp:
                return
            entry["fp"] = fp
            patch = dict(meta)
            patch["img_fp"] = fp
            try:
                (
                    supabase_admin.table("wardrobe_items")
                    .update({"metadata": patch})
                    .eq("id", entry["id"])
                    .eq("user_id", user_id)
                    .execute()
                )
            except Exception as exc:  # noqa: BLE001
                print(f"[dupe] hash save failed {entry['id']}: {exc}", flush=True)

        with ThreadPoolExecutor(max_workers=8) as pool:
            list(pool.map(fill, missing[:120]))
    return index


def _match_duplicate(
    index: list[dict[str, Any]],
    *,
    url: str = "",
    name: str = "",
    brand: str = "",
    store: str = "",
    color: str = "",
    fp: dict[str, Any] | None = None,
) -> tuple[dict[str, Any], str] | None:
    """후보 하나가 옷장의 어떤 아이템과 같은지 본다. (아이템, 이유) 또는 None.

    주소·상품코드·같은 사진만 본다. 이름/브랜드 유사도는 쓰지 않는다 —
    같은 이름에 색만 다른 별개 상품이 흔하고, 애매한 중복은 사용자가 정리한다.
    brand/store/color는 호출부 호환용으로만 받는다.
    """
    _ = (brand, store, color)
    url_key = _url_key(url) if url else ""
    code = _product_code(url) if url else ""
    tokens = _name_tokens(name)
    for row in index:
        if url_key and row["url_key"] and url_key == row["url_key"]:
            return row, "same_url"
        if code and row["code"] and code == row["code"]:
            return row, "same_code"
        photo = _fp_match(fp, row.get("fp")) if fp else ""
        # 사진이 같아 보여도 이름이 완전히 다르면(공통 토큰 거의 없음) 단정하지 않는다 —
        # 흰 배경 상품컷끼리는 형태가 우연히 닮을 수 있다.
        if photo == "same" and len(tokens) >= 2 and row["tokens"] and _name_similarity(tokens, row["tokens"]) < 0.34:
            photo = "near"
        if photo == "same":
            return row, "same_photo"
    return None


_DUP_REASON_KO = {
    "same_url": "같은 상품 주소예요",
    "same_code": "같은 상품이에요",
    "same_photo": "사진이 같아요",
}


def live_item_payload(row: dict[str, Any]) -> dict[str, Any]:
    meta = row.get("metadata") or {}
    raw_color = (row.get("color") or "").strip()
    return {
        "id": row["id"],
        "serverId": None if row.get("status") == "wish" else row["id"],
        **({"wish": True, "reason": row.get("reason") or ""} if row.get("status") == "wish" else {}),
        "name": row.get("name") or "옷",
        "category": _category_display(row.get("category")),
        "color": _canonicalize_color(raw_color) if raw_color else "",
        "img": row.get("image_url"),
        # 목록용 작은 이미지. 없으면 원본을 쓴다(예전에 담은 아이템).
        "thumb": meta.get("thumb_url") or row.get("image_url"),
        "status": row.get("status"),
        "public": bool(meta.get("public", False)),
        "brand": meta.get("brand") or "",
        "size": meta.get("size") or "",
        "store": meta.get("store") or "",
        "note": row.get("note") or meta.get("note") or "",
        "price": meta.get("price") or "",
        "material": meta.get("material") or "",
        "sourceUrl": meta.get("source_url") or "",
        "extractWarning": meta.get("extract_warning") or "",
        "createdAt": row.get("created_at"),
        "updatedAt": row.get("updated_at"),
        "seasons": _clean_seasons(meta.get("seasons")),
    }


class LiveItemUpdate(BaseModel):
    status: Literal["owned"] | None = None
    name: str | None = None
    color: str | None = None
    brand: str | None = None
    size: str | None = None
    store: str | None = None
    note: str | None = None
    price: str | None = None
    material: str | None = None
    public: bool | None = None
    category: str | None = None  # KO('상의') 또는 EN('top')
    seasons: list[str] | None = None  # ["spring","autumn"] 등, 다중 선택


class ReplaceImageConfirm(BaseModel):
    storage_path: str
    image_url: str
    metadata: dict[str, Any] = {}


def _find_cached_extraction(user_id: str, source_hash: str, hint: str) -> dict[str, Any] | None:
    """같은 원본과 동일한 추출 규격의 성공 결과만 재사용한다."""
    try:
        rows = (
            supabase_admin.table("wardrobe_items")
            .select("name,category,color,image_url,storage_path,metadata")
            .eq("user_id", user_id)
            .neq("status", "deleted")
            .contains(
                "metadata",
                {
                    "source_hash": source_hash,
                    "extract_profile": _EXTRACTION_PROFILE,
                    "extract_hint": hint[:200],
                },
            )
            .order("created_at", desc=True)
            .limit(1)
            .execute()
            .data
            or []
        )
        row = rows[0] if rows else None
        return row if row and row.get("image_url") and row.get("storage_path") else None
    except Exception as exc:  # noqa: BLE001
        print(f"[extract] cache lookup skipped: {exc}", flush=True)
        return None


def _refresh_studio_edges(user_id, path, meta, previous):
    """같은 상품 재등록 시 기존 분류를 재사용하고 이전 단독 상품컷만 로컬에서 갱신한다."""
    if (previous.get("studio_edge_rev") == _STUDIO_EDGE_REV
            or previous.get("extract_mode") not in {"studio_cutout", "cache"}
            or (meta.get("shot") or "product") != "product"
            or meta.get("extract_hint") or meta.get("other_items")
            or _category_key(meta.get("category")) not in _STUDIO_EDGE_CATEGORIES):
        return None
    triage = _fast_extract_triage(path, "", meta["category"])
    if not triage.get("studio") or triage.get("transparent"):
        return None
    return resolve_product_image(user_id, path, meta, triage)


def _store_uploaded_item(
    user_id: str,
    raw: bytes,
    suffix: str,
    content_type: str,
    status: str,
    *,
    source: str = "upload",
    name_override: str | None = None,
    source_url: str | None = None,
    brand: str | None = None,
    store: str | None = None,
    price: str | None = None,
    material: str | None = None,
    color_override: str | None = None,
    extract_hint: str | None = None,
    report: Callable[[str], None] | None = None,
) -> dict[str, Any]:
    step = report or (lambda _key: None)
    hint = (extract_hint or "").strip()[:500]
    source_hash = hashlib.sha256(raw).hexdigest()
    with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as tmp:
        tmp.write(raw)
        tmp_path = tmp.name
    try:
        original_path = f"{user_id}/original/{uuid.uuid4().hex}{suffix}"
        step("cache")
        cached = _find_cached_extraction(user_id, source_hash, hint)
        if cached:
            # 같은 원본은 메타와 제품 컷을 재사용한다. Vision/이미지 생성을 다시
            # 호출하지 않는 것이 캐시의 핵심이며, 원본만 새 아이템에 연결해 둔다.
            cached_meta = dict(cached.get("metadata") or {})
            meta = {
                "name": cached.get("name") or "새 옷",
                "category": cached.get("category") or "top",
                "color": cached.get("color") or "neutral",
                "tags": cached_meta.get("tags") or [],
                "seasons": cached_meta.get("seasons") or [],
                "has_text_logo": bool(cached_meta.get("has_text_logo")),
                "logo_text": str(cached_meta.get("logo_text") or ""),
                "style": cached_meta.get("style") or {},
                "shot": cached_meta.get("shot"),
                "other_items": cached_meta.get("other_items") or [],
                "extract_hint": hint,
                "_extract_mode": "cache",
                "_extract_policy": {"tier": "cache", "quality": "cached", "timeout_s": 0},
            }
            original_url = upload_bytes(original_path, raw, content_type)
            classify_ms = 0
            extract_ms = 0
            triage: dict[str, Any] = {}
            extract_started = time.perf_counter()
            product_bytes = _refresh_studio_edges(user_id, tmp_path, meta, cached_meta)
            if product_bytes:
                extract_ms = int((time.perf_counter() - extract_started) * 1000)
                cached = None
            thumb_url = ""
        else:
            thumb_url = ""
            # 분류로 패션 여부를 먼저 본 뒤, 통과할 때만 업로드·트리아지·컷아웃.
            step("classify")
            classify_started = time.perf_counter()
            meta = classify_item(tmp_path, hint, user_id=user_id)
            classify_ms = int((time.perf_counter() - classify_started) * 1000)
            require_fashion_item(meta)
            step("upload")
            with ThreadPoolExecutor(max_workers=2) as pool:
                triage_future = pool.submit(_fast_extract_triage, tmp_path, hint, meta.get("category"))
                upload_future = pool.submit(upload_bytes, original_path, raw, content_type)
                triage = triage_future.result()
                original_url = upload_future.result()
            # URL 타이틀·비전 분류 모두 `_색상`이 이름에 붙을 수 있어 저장 직전 한 번 더 분리.
            item_name, item_color = _normalize_item_name_color(
                (name_override or "").strip() or meta.get("name") or "새 옷",
                (color_override or "").strip() or meta.get("color") or "neutral",
            )
            meta = {**meta, "name": item_name, "color": item_color, "extract_hint": hint}
            step("cutout")
            extract_started = time.perf_counter()
            product_bytes = resolve_product_image(user_id, tmp_path, meta, triage, report=report)
            extract_ms = int((time.perf_counter() - extract_started) * 1000)
        item_name, item_color = _normalize_item_name_color(
            (name_override or "").strip() or meta.get("name") or "새 옷",
            (color_override or "").strip() or meta.get("color") or "neutral",
        )
        meta["name"], meta["color"] = item_name, item_color
        step("save")
        image_path, image_url = original_path, original_url
        if cached:
            image_path, image_url = cached["storage_path"], cached["image_url"]
            meta["_extract_mode"] = "cache"
        elif product_bytes:
            image_path, image_url, thumb_url = save_product_image_set(user_id, product_bytes)
        # brand/store/source_url은 스키마 변경 없이 metadata(jsonb)에 저장.
        # original_* 는 이미지 재추출 시 원본 소스로 사용.
        item_metadata: dict[str, Any] = {
            "tags": meta.get("tags") or [],
            "shot": meta.get("shot"),
            "other_items": meta.get("other_items") or [],
            "seasons": _clean_seasons(meta.get("seasons")),
            # 코디 추천용 숨은 속성 (화면에는 안 쓴다)
            "style": _clean_style_attrs(meta.get("style")),
            "original_path": original_path,
            "original_url": original_url,
            "has_text_logo": bool(meta.get("has_text_logo")),
            "logo_text": str(meta.get("logo_text") or "").strip()[:80],
            "source_hash": source_hash,
            # 중복 비교용 사진 지문. 지금 원본 바이트를 들고 있으니 여기서 남겨 두면
            # 나중에 비교할 때 이미지를 다시 내려받지 않아도 된다.
            "img_fp": _image_fingerprint(raw),
            "thumb_url": thumb_url if (not cached and product_bytes) else (cached_meta.get("thumb_url") if cached else ""),
            "extract_profile": _EXTRACTION_PROFILE,
            "studio_edge_rev": _STUDIO_EDGE_REV,
            "extraction_timing": {
                "classify_ms": classify_ms,
                "extract_ms": extract_ms,
                "cache_hit": bool(cached),
            },
        }
        if cached or product_bytes:
            item_metadata["bg_norm"] = _BG_NORM_VERSION
            if meta.get("_extract_mode"):
                item_metadata["extract_mode"] = meta["_extract_mode"]
            if meta.get("_extract_warning"):
                item_metadata["extract_warning"] = meta["_extract_warning"]
        item_metadata["extract_hint"] = hint[:200]
        if meta.get("_extract_policy"):
            item_metadata["extract_policy"] = meta["_extract_policy"]
        if (brand or "").strip():
            item_metadata["brand"] = brand.strip()
        if (store or "").strip():
            item_metadata["store"] = store.strip()
        if (price or "").strip():
            item_metadata["price"] = price.strip()[:40]
        if (material or "").strip():
            item_metadata["material"] = material.strip()[:80]
        if (source_url or "").strip():
            item_metadata["source_url"] = source_url.strip()
        row = (
            supabase_admin.table("wardrobe_items")
            .insert(
                {
                    "user_id": user_id,
                    "name": item_name,
                    "category": meta.get("category") or "top",
                    "color": item_color,
                    "image_url": image_url,
                    "storage_path": image_path,
                    "source": source,
                    "status": LIVE_STATUS_MAP.get(status, "owned"),
                    "metadata": item_metadata,
                }
            )
            .execute()
            .data[0]
        )
        return row
    finally:
        try:
            os.remove(tmp_path)
        except OSError:
            pass


# 플랫폼 도메인 → 구매처명. 순서대로 매칭 (더 구체적인 것 먼저).
STORE_DOMAINS = [
    ("musinsa.com", "무신사"),
    ("zigzag.kr", "지그재그"),
    ("29cm.co.kr", "29CM"),
    ("a-bly.com", "에이블리"),
    ("ably.co.kr", "에이블리"),
    ("wconcept.co.kr", "W컨셉"),
    ("kream.co.kr", "KREAM"),
    ("brandi.co.kr", "브랜디"),
    ("ssg.com", "SSG닷컴"),
    ("sivillage.com", "SI빌리지"),
    ("thehyundai.com", "더현대닷컴"),
    ("lookpin.co.kr", "룩핀"),
    ("hiver.co.kr", "하이버"),
    ("oco.kr", "OCO"),
    ("4910.kr", "포켓"),
    ("trenbe.com", "트렌비"),
    ("balaan.co.kr", "발란"),
    ("balaan.com", "발란"),
    ("mustit.co.kr", "머스트잇"),
    ("smartstore.naver.com", "네이버 스마트스토어"),
    ("brand.naver.com", "네이버 브랜드스토어"),
    ("shopping.naver.com", "네이버쇼핑"),
    ("coupang.com", "쿠팡"),
]


def _host_of(page_url: str) -> str:
    host = (urlparse(page_url).hostname or "").lower()
    if host.startswith("www."):
        host = host[4:]
    if host.startswith("m."):
        host = host[2:]
    return host


def _meta_content(html: str, key: str, attr: str = "property") -> str:
    m = re.search(
        rf'<meta[^>]+{attr}=["\']{re.escape(key)}["\'][^>]+content=["\']([^"\']+)["\']',
        html,
        re.I,
    )
    if not m:
        m = re.search(
            rf'<meta[^>]+content=["\']([^"\']+)["\'][^>]+{attr}=["\']{re.escape(key)}["\']',
            html,
            re.I,
        )
    return m.group(1).strip() if m and m.group(1).strip() else ""


def _clean_brand(val: str) -> str:
    return (val or "").strip().strip("|·-–—").strip()[:40]


# 상품명 끝의 '_블루' / '_삭스' 같은 색상 꼬리표 판별용.
COLOR_WORDS = (
    "블랙", "화이트", "오프화이트", "그레이", "라이트그레이", "다크그레이", "그레이지",
    "차콜", "차콜그레이", "네이비", "다크네이비", "블루", "딥블루", "스카이블루",
    "라이트블루", "소라", "삭스", "색스", "베이지", "샌드", "브라운", "카멜", "모카",
    "탄", "카키", "올리브", "세이지", "세이지그린", "그린", "민트", "틸", "터콰이즈",
    "아이보리", "크림", "에크루", "오트밀", "레드", "와인", "버건디", "마룬",
    "핑크", "라이트핑크", "핫핑크", "더스티핑크", "로즈", "코랄", "오렌지",
    "옐로우", "머스타드", "퍼플", "라벤더", "라일락", "코발트",
    "연청", "중청", "진청", "흑청", "데님", "인디고", "멜란지", "카멜색",
    "실버", "골드", "멀티",
    "black", "white", "offwhite", "gray", "grey", "charcoal", "navy", "blue",
    "saxe", "skyblue", "lightblue", "beige", "sand", "brown", "camel", "khaki",
    "olive", "sage", "green", "mint", "teal", "ivory", "cream", "ecru", "oatmeal",
    "red", "wine", "burgundy", "maroon", "pink", "rose", "coral", "orange",
    "yellow", "mustard", "purple", "lavender", "lilac", "denim", "indigo",
    "tan", "mocha", "silver", "gold",
)

# Cafe24 등에서 '_세트', '_남성'처럼 색상이 아닌 꼬리표.
NON_COLOR_TAILS = frozenset({
    "세트", "set", "남", "여", "남성", "여성", "남자", "여자",
    "유니섹스", "unisex", "신상", "베스트", "best", "hot", "new", "sale",
    "프리오더", "preorder", "한정", "시즌", "리오더", "재입고", "outlet",
    "fw", "ss", "ss24", "ss25", "ss26", "fw24", "fw25", "fw26",
})

# '블루 스트라이프'처럼 색 + 패턴 수식
COLOR_MODIFIERS = (
    "스트라이프", "stripe", "striped", "체크", "check", "checked", "도트", "dot", "dotted",
    "솔리드", "solid", "멜란지", "헤링본", "플로럴", "프린트", "print", "페이즐리",
    "카모", "카무플라주", "무지", "단색",
)


def _norm_color_token(s: str) -> str:
    return re.sub(r"\s+", "", (s or "").strip().lower())


# 일상어·영어 → 패션 음차 표기 (블랙/그레이/화이트…)
_COLOR_CANONICAL_RAW: dict[str, str] = {
    "검정": "블랙", "검은색": "블랙", "검정색": "블랙", "흑색": "블랙", "black": "블랙",
    "흰색": "화이트", "하얀색": "화이트", "하양": "화이트", "백색": "화이트", "white": "화이트",
    "회색": "그레이", "쥐색": "그레이", "gray": "그레이", "grey": "그레이",
    "연회색": "라이트그레이", "진회색": "다크그레이", "lightgray": "라이트그레이",
    "lightgrey": "라이트그레이", "darkgray": "다크그레이", "darkgrey": "다크그레이",
    "남색": "네이비", "곤색": "네이비", "navy": "네이비", "navyblue": "네이비",
    "갈색": "브라운", "brown": "브라운",
    "빨강": "레드", "빨간색": "레드", "적색": "레드", "red": "레드",
    "파랑": "블루", "파란색": "블루", "청색": "블루", "blue": "블루",
    "하늘색": "스카이블루", "skyblue": "스카이블루", "lightblue": "라이트블루",
    "초록": "그린", "초록색": "그린", "녹색": "그린", "green": "그린",
    "노랑": "옐로우", "노란색": "옐로우", "황색": "옐로우", "yellow": "옐로우",
    "보라": "퍼플", "보라색": "퍼플", "purple": "퍼플",
    "분홍": "핑크", "분홍색": "핑크", "pink": "핑크",
    "주황": "오렌지", "주황색": "오렌지", "orange": "오렌지",
    "베이지색": "베이지", "beige": "베이지",
    "카키색": "카키", "khaki": "카키",
    "아이보리색": "아이보리", "ivory": "아이보리",
    "크림색": "크림", "cream": "크림",
    "카멜색": "카멜", "camel": "카멜",
    "차콜색": "차콜", "charcoal": "차콜",
    "와인색": "와인", "버건디색": "버건디",
    "멜란지그레이": "멜란지", "melangegray": "멜란지", "melangegrey": "멜란지",
    "neutral": "뉴트럴", "unknown": "뉴트럴", "없음": "뉴트럴", "none": "뉴트럴",
}
_COLOR_CANONICAL = {_norm_color_token(k): v for k, v in _COLOR_CANONICAL_RAW.items()}


def _canonicalize_color(color: str) -> str:
    """검정→블랙, gray→그레이 등 패션 음차로 통일."""
    c = (color or "").strip()
    if not c:
        return "뉴트럴"
    key = _norm_color_token(c)
    if key in _COLOR_CANONICAL:
        return _COLOR_CANONICAL[key]
    # 이미 음차 목록에 있으면 그대로(공백만 정리)
    for w in COLOR_WORDS:
        if _norm_color_token(w) == key and not re.fullmatch(r"[a-z]+", key):
            return w
    # 영어 단일어가 COLOR_WORDS에만 있으면 한글 음차로
    en_map = {
        "offwhite": "오프화이트", "charcoal": "차콜", "beige": "베이지", "sand": "샌드",
        "camel": "카멜", "khaki": "카키", "olive": "올리브", "sage": "세이지",
        "mint": "민트", "teal": "틸", "ivory": "아이보리", "cream": "크림",
        "ecru": "에크루", "oatmeal": "오트밀", "wine": "와인", "burgundy": "버건디",
        "maroon": "마룬", "rose": "로즈", "coral": "코랄", "mustard": "머스타드",
        "lavender": "라벤더", "lilac": "라일락", "denim": "데님", "indigo": "인디고",
        "tan": "탄", "mocha": "모카", "silver": "실버", "gold": "골드",
        "saxe": "삭스", "skyblue": "스카이블루", "lightblue": "라이트블루",
        # 기본 색도 영어로 들어오는 경우가 있다(AI 제안 아이템 등)
        "brown": "브라운", "black": "블랙", "white": "화이트", "grey": "그레이",
        "gray": "그레이", "navy": "네이비", "blue": "블루", "green": "그린",
        "red": "레드", "pink": "핑크", "purple": "퍼플", "yellow": "옐로우",
        "orange": "오렌지", "neutral": "뉴트럴",
    }
    if key in en_map:
        return en_map[key]
    return c


_COLOR_NORM = {_norm_color_token(w) for w in COLOR_WORDS}
_COLOR_MOD_NORM = {_norm_color_token(w) for w in COLOR_MODIFIERS}
_COLOR_NORM_BY_LEN = sorted(_COLOR_NORM, key=len, reverse=True)


def _is_color_tail(tail: str) -> bool:
    """상품명 `_뒤` / 옵션 값이 색상(변형)명으로 보이는지. '블루 스트라이프' 포함."""
    t = (tail or "").strip()
    if not t or len(t) > 28:
        return False
    tn = _norm_color_token(t)
    if not tn or tn in NON_COLOR_TAILS:
        return False
    if tn in _COLOR_NORM:
        return True
    # 사이즈·SKU 제외
    if re.fullmatch(r"(?i)(xxs|xs|s|m|l|xl|xxl|2xl|3xl|4xl|[0-9]{1,2})$", t.strip()):
        return False
    if re.fullmatch(r"[A-Za-z]*\d{2,}[A-Za-z0-9]*", t.strip()):
        return False
    # 알려진 색상으로 시작하고 나머지가 패턴 수식(또는 짧은 한글)인 경우
    for cw in _COLOR_NORM_BY_LEN:
        if tn.startswith(cw) and len(tn) > len(cw):
            rest = tn[len(cw):]
            if rest in _COLOR_MOD_NORM or re.fullmatch(r"[가-힣a-z]{1,12}", rest):
                return True
            break
    # 브랜드몰 관례: '_삭스', '_세이지'처럼 짧은 한글(공백 무시)
    if re.fullmatch(r"[가-힣]{1,12}", tn):
        return True
    return False


def _split_color_from_title(title: str) -> tuple[str, str]:
    """'…셔츠_블루 스트라이프' → ('…셔츠', '블루 스트라이프'). 색상으로 보일 때만 분리."""
    t = html_lib.unescape((title or "").strip())
    t = t.replace("\\_", "_").replace("＿", "_")
    if "_" in t:
        head, _, tail = t.rpartition("_")
        head, tail = head.strip(), tail.strip()
        if head and _is_color_tail(tail):
            return head, tail
    m = re.search(r"^(.*?)[\s]*[\(\[]\s*([^\)\]]{1,28})\s*[\)\]]\s*$", t)
    if m and _is_color_tail(m.group(2)):
        return m.group(1).strip(), m.group(2).strip()
    return t, ""


def _normalize_item_name_color(name: str, color: str) -> tuple[str, str]:
    """저장 직전: 이름에 붙은 `_색상` 꼬리표를 분리. 모델이 통째로 넣어도 방어."""
    n = (name or "").strip() or "새 옷"
    c = (color or "").strip()
    clean, split_c = _split_color_from_title(n)
    if split_c:
        n = clean
        if not c or c.lower() in ("neutral", "unknown", "없음"):
            c = split_c
        elif _norm_color_token(c) == _norm_color_token(split_c):
            c = split_c
        elif split_c and _norm_color_token(split_c) not in _norm_color_token(c):
            # 이름에 있던 꼬리표가 더 구체적이면(블루 스트라이프) 그걸 색으로
            if len(split_c) >= len(c):
                c = split_c
    c = _canonicalize_color(c)
    return n, c


def _extract_page_color(page_html: str) -> str:
    """상세 HTML에서 색상/컬러 필드 추출 (Cafe24 등)."""
    patterns = (
        r"<th[^>]*>\s*(?:색상|컬러|Color)\s*</th>\s*<td[^>]*>\s*([^<]{1,20}?)\s*</td>",
        r"id=[\"']product_color[\"'][^>]*>\s*([^<]{1,20})",
        r"[\"'](?:product_)?color[\"']\s*:\s*[\"']([^\"']{1,20})[\"']",
        r"option_name[\"']?\s*:\s*[\"'](?:색상|컬러|Color)[\"'][^}]{0,200}?option_value[\"']?\s*:\s*[\"']([^\"']{1,20})",
    )
    for pat in patterns:
        m = re.search(pat, page_html, re.I | re.S)
        if not m:
            continue
        c = re.sub(r"\s+", " ", html_lib.unescape(m.group(1))).strip()
        if c and _is_color_tail(c):
            return _canonicalize_color(c)
    return ""


def _brand_from_jsonld(html: str) -> str:
    for block in re.findall(
        r'<script[^>]+type=["\']application/ld\+json["\'][^>]*>(.*?)</script>',
        html,
        re.I | re.S,
    ):
        raw = block.strip()
        if not raw:
            continue
        try:
            data = json.loads(raw)
        except Exception:
            m = re.search(r'"brand"\s*:\s*\{[^{}]*?"name"\s*:\s*"([^"]+)"', raw)
            if m:
                return _clean_brand(m.group(1))
            m = re.search(r'"brand"\s*:\s*"([^"]+)"', raw)
            if m:
                return _clean_brand(m.group(1))
            continue
        stack = [data]
        while stack:
            node = stack.pop()
            if isinstance(node, list):
                stack.extend(node)
            elif isinstance(node, dict):
                if "@graph" in node:
                    stack.extend(node["@graph"] if isinstance(node["@graph"], list) else [node["@graph"]])
                b = node.get("brand")
                if isinstance(b, dict) and b.get("name"):
                    return _clean_brand(str(b["name"]))
                if isinstance(b, str) and b.strip():
                    return _clean_brand(b)
    return ""


def _extract_brand(html: str, page_url: str) -> str:
    """옷 브랜드 추출: JSON-LD brand → meta 태그 → 도메인별 휴리스틱."""
    brand = _brand_from_jsonld(html)
    if brand:
        return brand
    for key, attr in (
        ("product:brand", "property"),
        ("og:brand", "property"),
        ("brand", "name"),
        ("brand", "itemprop"),
    ):
        val = _meta_content(html, key, attr)
        if val:
            return _clean_brand(val)
    if "musinsa" in _host_of(page_url):
        m = re.search(r'<a[^>]+href=["\'][^"\']*/brand[^"\']*["\'][^>]*>([^<]+)</a>', html, re.I)
        if m and m.group(1).strip():
            return _clean_brand(m.group(1))
    return ""


def _jsonld_nodes(html: str) -> list:
    nodes: list = []
    for block in re.findall(
        r'<script[^>]+type=["\']application/ld\+json["\'][^>]*>(.*?)</script>',
        html,
        re.I | re.S,
    ):
        raw = html_lib.unescape((block or "").strip())
        if not raw:
            continue
        try:
            data = json.loads(raw)
        except Exception:
            continue
        stack = [data]
        while stack:
            node = stack.pop()
            if isinstance(node, list):
                stack.extend(node)
            elif isinstance(node, dict):
                if "@graph" in node:
                    graph = node["@graph"]
                    stack.extend(graph if isinstance(graph, list) else [graph])
                nodes.append(node)
    return nodes


def _plain_html(frag: str) -> str:
    text = html_lib.unescape(frag or "")
    text = re.sub(r"<script[\s\S]*?</script>", " ", text, flags=re.I)
    text = re.sub(r"<style[\s\S]*?</style>", " ", text, flags=re.I)
    text = re.sub(r"<[^>]+>", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def _format_krw(val) -> str:
    """상품가 숫자를 '89,000' 형태로. 배송비·0원·비정상 값은 버린다."""
    if val is None or isinstance(val, bool):
        return ""
    if isinstance(val, (int, float)):
        n = int(round(float(val)))
    else:
        raw = html_lib.unescape(str(val)).strip()
        raw = re.sub(r"(?i)(?:₩|원|krw)", "", raw)
        raw = raw.replace(",", "").replace(" ", "")
        raw = re.sub(r"[^\d.]", "", raw)
        if not raw:
            return ""
        try:
            n = int(round(float(raw)))
        except ValueError:
            return ""
    if n < 100 or n > 99_999_999:
        return ""
    return f"{n:,}"


def _price_from_offers(offers) -> str:
    if isinstance(offers, list):
        for offer in offers:
            price = _price_from_offers(offer)
            if price:
                return price
        return ""
    if not isinstance(offers, dict):
        return ""
    for key in ("price", "lowPrice"):
        price = _format_krw(offers.get(key))
        if price:
            return price
    spec = offers.get("priceSpecification")
    if isinstance(spec, dict):
        return _format_krw(spec.get("price"))
    if isinstance(spec, list):
        for row in spec:
            if isinstance(row, dict):
                price = _format_krw(row.get("price"))
                if price:
                    return price
    return ""


def _spec_cell(html: str, labels: tuple[str, ...]) -> str:
    """상품 정보 표의 th/td, dt/dd에서 라벨에 맞는 값을 읽는다."""
    for label in labels:
        inner = (
            rf"(?:<(?:span|strong|b|em|font)[^>]*>\s*)*{re.escape(label)}"
            rf"\s*(?:</(?:span|strong|b|em|font)>\s*)*"
        )
        pats = (
            rf"<th[^>]*>\s*{inner}</th>\s*<td[^>]*>(.*?)</td>",
            rf"<dt[^>]*>\s*{inner}</dt>\s*<dd[^>]*>(.*?)</dd>",
        )
        for pat in pats:
            m = re.search(pat, html, re.I | re.S)
            if not m:
                continue
            text = _plain_html(m.group(1))
            if text:
                return text
    return ""


def _extract_price(html: str) -> str:
    """판매가: JSON-LD offers → product:price meta → 카페24 가격 칸 → 판매가 표."""
    for node in _jsonld_nodes(html):
        price = _price_from_offers(node.get("offers"))
        if price:
            return price
        price = _format_krw(node.get("price"))
        if price:
            return price
    for key, attr in (
        ("product:price:amount", "property"),
        ("og:price:amount", "property"),
        ("product:price:amount", "name"),
        ("price", "itemprop"),
    ):
        price = _format_krw(_meta_content(html, key, attr))
        if price:
            return price
    m = re.search(
        r"""<(?:meta|span)[^>]+itemprop=["']price["'][^>]+content=["']([^"']+)["']""",
        html,
        re.I,
    )
    if m:
        price = _format_krw(m.group(1))
        if price:
            return price
    m = re.search(
        r'id=["\']span_product_price_text["\'][^>]*>(.{0,160}?)</(?:strong|span|div|em|b)',
        html,
        re.I | re.S,
    )
    if m:
        price = _format_krw(_plain_html(m.group(1)))
        if price:
            return price
    labeled = _spec_cell(html, ("할인판매가", "판매가", "가격"))
    if labeled:
        nums = re.findall(r"(?:\d{1,3}(?:,\d{3})+|\d{4,8})", labeled.replace(" ", ""))
        if nums:
            price = _format_krw(nums[-1])
            if price:
                return price
    m = re.search(
        r"""(?:product_price|item_price)\s*[=:]\s*['"]([^'"]+)['"]""",
        html,
        re.I,
    )
    if m:
        return _format_krw(m.group(1))
    return ""


def _clean_material(val) -> str:
    if val is None:
        return ""
    if isinstance(val, list):
        parts = [_clean_material(x) for x in val]
        return ", ".join(p for p in parts if p)[:80]
    if isinstance(val, dict):
        return _clean_material(val.get("name") or val.get("value") or "")
    raw = str(val)
    text = _plain_html(raw) if "<" in raw else html_lib.unescape(raw).strip()
    text = re.sub(r"\s+", " ", text).strip(" |·-–—,/")
    if len(text) < 2 or len(text) > 80:
        return ""
    if re.fullmatch(r"[\d,.]+원?", text):
        return ""
    return text[:80]


def _as_prop_list(val) -> list:
    if isinstance(val, list):
        return val
    if isinstance(val, dict):
        return [val]
    return []


def _html_as_search_text(html: str) -> str:
    """태그·스타일은 버리고, 스크립트 본문은 남긴다(SPA 상세 팝업 문자열용)."""
    text = html_lib.unescape(html or "")
    text = re.sub(r"<style[\s\S]*?</style>", " ", text, flags=re.I)
    text = re.sub(r"</?script[^>]*>", " ", text, flags=re.I)
    text = re.sub(r"<[^>]+>", " ", text)
    text = text.replace("\\n", " ").replace("\\t", " ").replace('\\"', " ")
    return re.sub(r"\s+", " ", text)


def _material_from_body(html: str) -> str:
    """표/JSON에 없을 때 본문·숨은 상세·스크립트 문자열에서 혼용률을 찾는다.

    클릭해야 열리는 팝업도 초기 HTML/JS 페이로드에 들어 있으면 잡는다.
    JS로만 늦게 받아 오는 내용은 서버 파싱으로는 못 본다.
    """
    text = _html_as_search_text(html)
    if not text:
        return ""
    fiber = (
        r"(?:Cotton|코튼|면직?|Wool|울|Cashmere|캐시미어|Linen|린넨|마|"
        r"Nylon|나일론|Polyester|폴리\s*에스터|폴리\s*에스테르|폴리|"
        r"Polyamide|폴리아미드|Rayon|레이온|Viscose|비스코스|Silk|실크|"
        r"Acrylic|아크릴|Elastane|엘라스테인|Spandex|스판(?:덱스)?|"
        r"Polyurethane|폴리우레탄|PU|Tencel|텐셀|Modal|모달|Hemp|헴프|"
        r"Leather|가죽|양모|견)"
    )
    pct = (
        rf"(?:{fiber}\s*\d{{1,3}}\s*%|\d{{1,3}}\s*%\s*{fiber})"
        rf"(?:\s*[/·,＋+&]\s*"
        rf"(?:{fiber}\s*\d{{1,3}}\s*%|\d{{1,3}}\s*%\s*{fiber}))*"
    )
    label = (
        r"(?:Out\s*shell|In\s*shell|Shell|Lining|겉감|안감|소재|재질|원단|"
        r"혼용[률율]|Material|Fabric|Composition)"
    )
    m = re.search(rf"(?i){label}\s*[:：]\s*({pct})", text)
    if m:
        return _clean_material(m.group(1))
    m = re.search(rf"(?i)({pct})", text)
    if m:
        return _clean_material(m.group(1))
    return ""


def _extract_material(html: str) -> str:
    """소재/재질: JSON-LD → meta → 상품정보 표 → 본문/숨은 상세 혼용률."""
    labels = (
        "소재", "재질", "원단", "혼용률", "혼용율", "겉감", "안감",
        "Outshell", "Inshell", "Material", "Fabric", "Composition",
    )
    for node in _jsonld_nodes(html):
        material = _clean_material(node.get("material"))
        if material:
            return material
        for prop in _as_prop_list(node.get("additionalProperty")) + _as_prop_list(
            node.get("additionalProperties")
        ):
            if not isinstance(prop, dict):
                continue
            name = str(prop.get("name") or prop.get("propertyID") or "")
            if not any(label.lower() in name.lower() for label in labels):
                continue
            material = _clean_material(prop.get("value") or prop.get("unitText"))
            if material:
                return material
    for key, attr in (
        ("product:material", "property"),
        ("material", "itemprop"),
        ("material", "name"),
    ):
        material = _clean_material(_meta_content(html, key, attr))
        if material:
            return material
    material = _clean_material(_spec_cell(html, labels))
    if material:
        return material
    return _material_from_body(html)


def _detect_store(page_url: str, brand: str = "") -> str:
    """구매처는 URL(도메인) 기준으로 판별.

    1) 알려진 플랫폼 도메인 → 플랫폼명 (무신사·지그재그·에이블리 등)
    2) 그 외(개별 브랜드몰) → '{브랜드} 공식 홈페이지'
    3) 브랜드도 모르면 → URL 그대로 (클릭해서 직접 확인할 수 있게)

    og:site_name은 사이트마다 제각각(상품명을 넣는 곳도 있음)이라 쓰지 않는다.
    """
    host = _host_of(page_url)
    for dom, name in STORE_DOMAINS:
        if host == dom or host.endswith("." + dom):
            return name
    if brand and brand.strip():
        return f"{brand.strip()} 공식 홈페이지"
    return page_url


# URL로 상품 컷을 못 여는 대표 마켓(봇 차단·SPA). 여기선 실패 전 안내.
_MARKETPLACE_HOSTS = (
    "coupang.com",
    "smartstore.naver.com",
    "brand.naver.com",
    "shopping.naver.com",
    "11st.co.kr",
    "gmarket.co.kr",
    "auction.co.kr",
    "ssg.com",
    "kurly.com",
    "wemakeprice.com",
    "tmon.co.kr",
)
_URL_BLOCKED_MSG = "이미지 불러오기가 제한되는 URL이에요. 사진으로 추가해 주세요."
_URL_NO_IMAGE_MSG = "이 주소에서 상품 사진을 찾지 못했어요. 사진으로 올려 주세요."
_URL_IMAGE_FAIL_MSG = "상품 사진을 불러오지 못했어요. 사진으로 올려 주세요."
# 'robot' 단독은 <meta name="robots"> 에 걸려 멀쩡한 상품 페이지를 차단으로 오인한다.
_BLOCKED_PAGE_HINTS = (
    "access denied",
    "요청이 차단",
    "비정상적인 접근",
    "are you a robot",
    "i'm not a robot",
    "robot check",
    "recaptcha",
    "too many requests",
    "시스템오류",
    "에러페이지",
    "오류페이지",
    "error page",
)
_BROWSER_UA = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
)
_PRODUCT_IMG_SKIP = re.compile(
    r"careguide|care.?guide|/icons?/|favicon|sprite|1x1|spacer|pixel\.gif|blank\.(gif|png)",
    re.I,
)


def _normalize_product_url(url: str) -> str:
    u = (url or "").strip()
    if not u:
        return u
    if not re.match(r"^https?://", u, re.I):
        u = "https://" + u.lstrip("/")
    return u


def _is_marketplace_host(page_url: str) -> bool:
    host = _host_of(page_url)
    return any(host == d or host.endswith("." + d) for d in _MARKETPLACE_HOSTS)


def _page_looks_blocked(status: int, html: str) -> bool:
    if status in (401, 403, 429, 503):
        return True
    low = (html or "")[:12000].lower()
    return any(h in low for h in _BLOCKED_PAGE_HINTS)


def _abs_page_url(page_url: str, src: str) -> str:
    raw = html_lib.unescape((src or "").strip()).replace("\\/", "/")
    if not raw or raw.startswith("data:"):
        return ""
    if raw.startswith("//"):
        raw = "https:" + raw
    # 카페24 스크립트는 가끔 'web/product/big/…'처럼 루트 슬래시 없이 넣는다.
    if re.match(r"web/product/", raw, re.I):
        raw = "/" + raw
    return urljoin(page_url, raw)


def _product_image_score(url: str) -> int:
    low = (url or "").lower()
    if not low or _PRODUCT_IMG_SKIP.search(low):
        return -1
    score = 1
    if "/web/product/extra/" in low or "/product/extra/" in low:
        score += 50
    if "/web/product/big/" in low or "/product/big/" in low:
        score += 40
    if "/web/product/medium/" in low or "/product/medium/" in low:
        score += 20
    if "/tiny/" in low or "/small/" in low:
        score -= 8
    return score


def _product_image_candidates(html: str, page_url: str) -> list[str]:
    """og:image → 카페24 상품컷 경로 → <img>. 케어가이드·아이콘은 버린다."""
    found: list[str] = []

    def add(src: str) -> None:
        u = _abs_page_url(page_url, src)
        if u and u not in found:
            found.append(u)

    for key, attr in (
        ("og:image", "property"),
        ("og:image:url", "property"),
        ("og:image:secure_url", "property"),
        ("twitter:image", "name"),
        ("twitter:image:src", "name"),
    ):
        val = _meta_content(html, key, attr)
        if val:
            add(val)
    for m in re.finditer(
        r"""["']((?:https?:)?//[^"']*web/product/(?:extra|big|medium)/[^"']+)["']""",
        html,
        re.I,
    ):
        add(m.group(1))
    for m in re.finditer(
        r"""["'](/?web/product/(?:extra|big|medium)/[^"']+)["']""",
        html,
        re.I,
    ):
        add(m.group(1))
    # 카페24 상품 페이지는 따옴표 없이 web/product/big/… 를 넣거나
    # product_image_tiny = '202608/hash.jpg' 만 남기는 경우가 있다.
    for m in re.finditer(
        r"(?:https?:)?//[^\s\"'<>]*web/product/(?:extra|big|medium)/[^\s\"'<>]+",
        html,
        re.I,
    ):
        add(m.group(0).rstrip(".,);"))
    for m in re.finditer(
        r"/?web/product/(?:extra|big|medium)/[A-Za-z0-9_./-]+\.(?:jpe?g|png|webp)",
        html,
        re.I,
    ):
        add(m.group(0))
    for m in re.finditer(
        r"""product_image_(tiny|small|medium|big|extra)\s*=\s*['"]([^'"]+\.(?:jpe?g|png|webp))['"]""",
        html,
        re.I,
    ):
        size = m.group(1).lower()
        file = m.group(2).lstrip("/")
        folder = {"tiny": "tiny", "small": "small", "medium": "medium", "big": "big", "extra": "extra"}.get(size, "big")
        if file.startswith("web/product/"):
            add("/" + file)
        else:
            add(f"/web/product/{folder}/{file}")
            if folder not in ("big", "extra"):
                add(f"/web/product/big/{file}")
    for m in re.finditer(r'"image"\s*:\s*"([^"]+)"', html):
        add(m.group(1))
    for m in re.finditer(r'"image"\s*:\s*\[\s*"([^"]+)"', html):
        add(m.group(1))
    for m in re.finditer(
        r"""<img[^>]+src=["']([^"']+\.(?:jpg|jpeg|png|webp)[^"']*)["']""",
        html,
        re.I,
    ):
        add(m.group(1))
    ranked = [(_product_image_score(u), u) for u in found]
    ranked = [(s, u) for s, u in ranked if s >= 0]
    ranked.sort(key=lambda x: -x[0])
    return [u for _, u in ranked]


def _looks_like_image(raw: bytes, content_type: str) -> bool:
    if not raw or len(raw) < 1500:
        return False
    if raw[:3] == b"\xff\xd8\xff" or raw[:8] == b"\x89PNG\r\n\x1a\n" or raw[:4] == b"RIFF":
        return True
    ct = (content_type or "").lower()
    return ct.startswith("image/") and "html" not in ct and "json" not in ct


def _fetch_product_meta(page_url: str) -> tuple[bytes, str, dict[str, str]]:
    """상품 이미지 바이트 + (brand, store, title) 컨텍스트."""
    page_url = _normalize_product_url(page_url)
    headers = {
        "User-Agent": _BROWSER_UA,
        "Accept-Language": "ko-KR,ko;q=0.9,en;q=0.8",
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
    }
    sess = requests.Session()
    sess.headers.update(headers)
    try:
        page = sess.get(page_url, timeout=15, allow_redirects=True)
    except requests.RequestException as exc:
        raise HTTPException(status_code=422, detail=_URL_BLOCKED_MSG) from exc
    # Content-Type에 charset이 없으면 requests는 text/*를 ISO-8859-1로 읽는다. 그러면
    # 한글 상품명이 깨져서(ìì´ë…) 그대로 이름·색으로 저장된다. 본문에서 인코딩을 추정하고,
    # 실패하면 UTF-8로 읽는다 — 국내 쇼핑몰은 사실상 전부 UTF-8이다.
    if "charset" not in (page.headers.get("content-type") or "").lower():
        page.encoding = page.apparent_encoding or "utf-8"
    html = page.text or ""
    if _page_looks_blocked(page.status_code, html):
        raise HTTPException(status_code=422, detail=_URL_BLOCKED_MSG)

    brand = _extract_brand(html, page_url)
    store = _detect_store(page_url, brand)
    price = _extract_price(html)
    material = _extract_material(html)
    title = _meta_content(html, "og:title") or _meta_content(html, "twitter:title", "name")
    tm = re.search(r"<title[^>]*>([^<]+)</title>", html, re.I)
    doc_title = tm.group(1).strip() if tm else ""
    if not title:
        title = doc_title
    # og:title에 색이 없고 <title>에 '_삭스'만 있는 경우도 흡수
    title, color = _split_color_from_title(title)
    if not color and doc_title:
        t2, c2 = _split_color_from_title(doc_title)
        if c2:
            color = c2
            if title.endswith("_" + c2):
                title = title[: -(len(c2) + 1)].strip()
            elif title == doc_title:
                title = t2
    if not color:
        color = _extract_page_color(html)
        if color and title.endswith("_" + color):
            title = title[: -(len(color) + 1)].strip()
    candidates = _product_image_candidates(html, page.url or page_url)
    if not candidates:
        if _is_marketplace_host(page_url):
            raise HTTPException(status_code=422, detail=_URL_BLOCKED_MSG)
        raise HTTPException(status_code=422, detail=_URL_NO_IMAGE_MSG)
    img_headers = {
        "Accept": "image/avif,image/webp,image/apng,image/*,*/*;q=0.8",
        "Referer": page.url or page_url,
    }
    last_exc: Exception | None = None
    for img_url in candidates[:8]:
        try:
            resp = sess.get(img_url, headers=img_headers, timeout=15, allow_redirects=True)
            if resp.status_code >= 400:
                last_exc = requests.HTTPError(f"{resp.status_code} {img_url}")
                continue
            if not _looks_like_image(resp.content, resp.headers.get("content-type", "")):
                continue
            meta = {
                "brand": brand,
                "store": store,
                "title": (title or "")[:120],
                "color": color,
                "price": price,
                "material": material,
            }
            return resp.content, resp.headers.get("content-type", "image/jpeg"), meta
        except requests.RequestException as exc:
            last_exc = exc
            continue
    if _is_marketplace_host(page_url):
        raise HTTPException(status_code=422, detail=_URL_BLOCKED_MSG)
    raise HTTPException(status_code=422, detail=_URL_IMAGE_FAIL_MSG) from last_exc


@app.get("/api/live/extraction-stats")
def live_extraction_stats() -> dict[str, Any]:
    """추출 소요시간 평균 (소스·개수별). 나중에 FE 대기 안내에 사용."""
    try:
        rows = (
            supabase_admin.table("extraction_timings")
            .select("source,item_count,duration_ms,classify_ms,extract_ms,cache_hit,policy")
            .limit(10000)
            .execute()
            .data
            or []
        )
    except Exception as exc:  # noqa: BLE001
        # 코드가 먼저 배포되고 SQL 마이그레이션이 뒤따르는 동안에도 기존 이력은
        # 계속 읽을 수 있어야 한다. 새 세부 컬럼이 없으면 구 스키마로 폴백한다.
        try:
            rows = (
                supabase_admin.table("extraction_timings")
                .select("source,item_count,duration_ms")
                .limit(10000)
                .execute()
                .data
                or []
            )
            print(f"[timing] detailed stats unavailable, using legacy columns: {exc}", flush=True)
        except Exception as fallback_exc:  # noqa: BLE001
            return {"overall": {}, "by_count": [], "by_source": [], "by_policy": [], "error": str(fallback_exc)}
    by_count: dict[tuple[str, int], list[int]] = {}
    by_source: dict[str, list[int]] = {}
    by_policy: dict[str, list[int]] = {}
    all_ms: list[int] = []
    for r in rows:
        src = r.get("source") or "unknown"
        cnt = int(r.get("item_count") or 0)
        ms = int(r.get("duration_ms") or 0)
        by_count.setdefault((src, cnt), []).append(ms)
        by_source.setdefault(src, []).append(ms)
        policy = r.get("policy") or {}
        quality = str(policy.get("quality") or "legacy")
        by_policy.setdefault(quality, []).append(ms)
        all_ms.append(ms)

    def _avg(v: list[int]) -> float:
        return round(sum(v) / len(v), 1) if v else 0.0

    def _p95(v: list[int]) -> float:
        if not v:
            return 0.0
        s = sorted(v)
        return float(s[max(0, int(round(0.95 * (len(s) - 1))))])
    def _p50(v: list[int]) -> float:
        if not v:
            return 0.0
        s = sorted(v)
        return float(s[len(s) // 2])

    return {
        "overall": {
            "n": len(all_ms),
            "avg_ms": _avg(all_ms),
            "p50_ms": _p50(all_ms),
            "p95_ms": _p95(all_ms),
        },
        "by_count": [
            {
                "source": s,
                "item_count": c,
                "n": len(v),
                "avg_ms": _avg(v),
                "p95_ms": _p95(v),
                "max_ms": max(v) if v else 0,
            }
            for (s, c), v in sorted(by_count.items())
        ],
        "by_source": [
            {
                "source": s,
                "n": len(v),
                "avg_ms": _avg(v),
                "p95_ms": _p95(v),
                "max_ms": max(v) if v else 0,
            }
            for s, v in sorted(by_source.items())
        ],
        "by_policy": [
            {"quality": quality, "n": len(v), "avg_ms": _avg(v), "p50_ms": _p50(v), "p95_ms": _p95(v)}
            for quality, v in sorted(by_policy.items())
        ],
    }


@app.get("/api/live/recommend-stats")
def live_recommend_stats() -> dict[str, Any]:
    """코디 추천(live_coordinate) 소요시간 평균 (옷장 크기별) — 대기 안내·성능 판단용."""
    try:
        rows = (
            supabase_admin.table("recommendation_timings")
            .select("pool_size,combo_count,duration_ms")
            .limit(10000)
            .execute()
            .data
            or []
        )
    except Exception as exc:  # noqa: BLE001
        return {"overall": {}, "by_pool_size": [], "error": str(exc)}
    by_pool: dict[int, list[int]] = {}
    all_ms: list[int] = []
    for r in rows:
        pool = int(r.get("pool_size") or 0)
        ms = int(r.get("duration_ms") or 0)
        by_pool.setdefault(pool, []).append(ms)
        all_ms.append(ms)

    def _avg(v: list[int]) -> float:
        return round(sum(v) / len(v), 1) if v else 0.0

    def _p95(v: list[int]) -> float:
        if not v:
            return 0.0
        s = sorted(v)
        return float(s[max(0, int(round(0.95 * (len(s) - 1))))])

    return {
        "overall": {
            "n": len(all_ms),
            "avg_ms": _avg(all_ms),
            "p95_ms": _p95(all_ms),
            "max_ms": max(all_ms) if all_ms else 0,
        },
        "by_pool_size": [
            {
                "pool_size": pool,
                "n": len(v),
                "avg_ms": _avg(v),
                "p95_ms": _p95(v),
                "max_ms": max(v) if v else 0,
            }
            for pool, v in sorted(by_pool.items())
        ],
    }


@app.get("/api/live/wardrobe")
def live_wardrobe(status: str = "owned", user: UserContext = Depends(current_user)) -> dict[str, Any]:
    target = LIVE_STATUS_MAP.get(status, status)
    rows = (
        supabase_admin.table("wardrobe_items")
        .select("*")
        .eq("user_id", user.id)
        .eq("status", target)
        .order("created_at", desc=True)
        .execute()
        .data
        or []
    )
    return {"items": [live_item_payload(row) for row in rows]}


@app.patch("/api/live/items/{item_id}")
def live_update_item(item_id: str, body: LiveItemUpdate, user: UserContext = Depends(current_user)) -> dict[str, Any]:
    rows = (
        supabase_admin.table("wardrobe_items")
        .select("*")
        .eq("id", item_id)
        .eq("user_id", user.id)
        .limit(1)
        .execute()
        .data
        or []
    )
    if not rows:
        raise HTTPException(status_code=404, detail="그 옷을 찾지 못했어요. 목록을 새로고침해 주세요.")
    row = rows[0]
    meta = dict(row.get("metadata") or {})
    patch: dict[str, Any] = {}
    if body.status is not None:
        patch["status"] = body.status
    if body.name is not None:
        patch["name"] = body.name
    if body.color is not None:
        patch["color"] = _canonicalize_color(body.color)
    if body.note is not None:
        patch["note"] = body.note
    if body.category is not None:
        cat = (body.category or "").strip()
        if cat in CATEGORY_KO:
            patch["category"] = cat
        elif cat in CATEGORY_EN:
            patch["category"] = CATEGORY_EN[cat]
    if body.brand is not None:
        meta["brand"] = body.brand
    if body.size is not None:
        meta["size"] = body.size
    if body.store is not None:
        meta["store"] = body.store
    if body.price is not None:
        meta["price"] = body.price
    if body.material is not None:
        meta["material"] = body.material
    if body.public is not None:
        meta["public"] = body.public
    if body.seasons is not None:
        meta["seasons"] = _clean_seasons(body.seasons)
    if (
        body.brand is not None
        or body.size is not None
        or body.store is not None
        or body.seasons is not None
        or body.price is not None
        or body.material is not None
        or body.public is not None
    ):
        patch["metadata"] = meta
    if not patch:
        return {"item": live_item_payload(row)}
    updated = (
        supabase_admin.table("wardrobe_items")
        .update(patch)
        .eq("id", item_id)
        .eq("user_id", user.id)
        .execute()
        .data
        or []
    )
    if body.status is not None and not updated:
        raise HTTPException(status_code=409, detail="옷장 저장을 확인하지 못했어요. 다시 눌러 주세요.")
    return {"item": live_item_payload(updated[0] if updated else {**row, **patch})}


@app.post("/api/live/items/{item_id}/reextract")
def live_reextract_item(item_id: str, user: UserContext = Depends(current_user)) -> StreamingResponse:
    """이름·메타는 유지하고 제품 컷(이미지 추출)만 다시 생성."""
    require_supabase()
    ensure_credits(user.id, "replace_image")
    rows = (
        supabase_admin.table("wardrobe_items")
        .select("*")
        .eq("id", item_id)
        .eq("user_id", user.id)
        .limit(1)
        .execute()
        .data
        or []
    )
    if not rows:
        raise HTTPException(status_code=404, detail="그 옷을 찾지 못했어요. 목록을 새로고침해 주세요.")
    row = rows[0]
    if row.get("status") == "deleted":
        raise HTTPException(status_code=404, detail="그 옷을 찾지 못했어요. 목록을 새로고침해 주세요.")
    meta = dict(row.get("metadata") or {})
    source_path = (meta.get("original_path") or "").strip() or (row.get("storage_path") or "").strip()
    if not source_path:
        raise HTTPException(status_code=400, detail="원본 사진이 없어서 다시 만들 수 없어요. 사진을 새로 올려 주세요.")
    try:
        raw = supabase_admin.storage.from_(SUPABASE_BUCKET).download(source_path)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=400, detail="원본 사진을 불러오지 못했어요. 잠시 후 다시 시도해 주세요.") from exc
    suffix = os.path.splitext(source_path)[1] or ".png"
    with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as tmp:
        tmp.write(raw)
        tmp_path = tmp.name
    uid = user.id

    def work() -> dict[str, Any]:
        try:
            # 구버전에는 촬영 형태가 없었다. 사용자가 재추출한 원본만 다시 판별한다.
            if not meta.get("shot") and meta.get("original_path") and text_client and not AI_TEST_MODE:
                target = meta.get("extract_hint") or row.get("name") or ""
                classified = classify_item(tmp_path, target, user_id=uid)
                require_fashion_item(classified)
                meta["shot"] = classified["shot"]
                meta["style"] = _clean_style_attrs(classified.get("style")) or meta.get("style") or {}
                meta["other_items"] = classified["other_items"]
            gen_meta = {
                "name": row.get("name") or "옷",
                "category": row.get("category") or "top",
                "color": row.get("color") or "",
                "tags": meta.get("tags") or [],
                "shot": meta.get("shot") or "unknown",
                "style": meta.get("style") or {},
                "other_items": meta.get("other_items") or [],
                "extract_hint": meta.get("extract_hint") or "",
                # 첫 추출이 마음에 안 들어 다시 시도하는 경우이므로 고품질로
                "_quality_override": OPENAI_IMAGE_QUALITY_RETRY,
            }
            if "has_text_logo" in meta:
                gen_meta["has_text_logo"] = bool(meta.get("has_text_logo"))
                gen_meta["logo_text"] = str(meta.get("logo_text") or "").strip()[:80]
            product_bytes = resolve_product_image(uid, tmp_path, gen_meta)
            if not product_bytes:
                raise HTTPException(status_code=502, detail="옷만 오려내지 못했어요. 잠시 후 다시 시도해 주세요.")
            new_path, image_url, meta["thumb_url"] = save_product_image_set(uid, product_bytes)
            meta["extract_profile"] = _EXTRACTION_PROFILE
            meta["studio_edge_rev"] = _STUDIO_EDGE_REV
            meta["extract_mode"] = gen_meta.get("_extract_mode")
            meta["extract_policy"] = gen_meta.get("_extract_policy")
            meta["bg_norm"] = _BG_NORM_VERSION
            if "has_text_logo" in gen_meta:
                meta["has_text_logo"] = bool(gen_meta.get("has_text_logo"))
                meta["logo_text"] = str(gen_meta.get("logo_text") or "").strip()[:80]
            if not meta.get("original_path"):
                meta["original_path"] = source_path
            updated = (
                supabase_admin.table("wardrobe_items")
                .update({"image_url": image_url, "storage_path": new_path, "metadata": meta})
                .eq("id", item_id)
                .eq("user_id", uid)
                .execute()
                .data
                or []
            )
            return {"item": live_item_payload(updated[0] if updated else {**row, "image_url": image_url, "storage_path": new_path, "metadata": meta})}
        finally:
            try:
                os.remove(tmp_path)
            except OSError:
                pass

    return stream_with_keepalive(work)


@app.post("/api/live/items/{item_id}/replace-image")
async def live_replace_image(
    item_id: str,
    image: UploadFile | None = File(None),
    url: str | None = Form(None),
    extract_hint: str = Form(""),
    commit: bool = Form(True),
    user: UserContext = Depends(current_user),
) -> StreamingResponse:
    """새 사진/URL로 제품 컷만 교체. 이름·색상·브랜드 등 메타는 유지.

    commit=False면 추출까지만 하고 DB에는 반영하지 않는다 — 프론트에서 결과를
    보여주고 사용자가 "이대로 변경"을 눌러야 /replace-image/confirm으로 실제
    반영된다. 추출 결과가 마음에 안 들 때 옷장의 기존 이미지를 잃지 않기 위함.
    """
    require_supabase()
    rows = (
        supabase_admin.table("wardrobe_items")
        .select("*")
        .eq("id", item_id)
        .eq("user_id", user.id)
        .limit(1)
        .execute()
        .data
        or []
    )
    if not rows:
        raise HTTPException(status_code=404, detail="그 옷을 찾지 못했어요. 목록을 새로고침해 주세요.")
    row = rows[0]
    if row.get("status") == "deleted":
        raise HTTPException(status_code=404, detail="그 옷을 찾지 못했어요. 목록을 새로고침해 주세요.")

    raw: bytes | None = None
    content_type = "image/jpeg"
    suffix = ".jpg"
    if image is not None and image.filename:
        raw = await image.read()
        content_type = image.content_type or "image/jpeg"
        suffix = os.path.splitext(image.filename or "image.jpg")[1] or ".jpg"
    elif (url or "").strip():
        try:
            page_url = _normalize_product_url(url.strip())
            raw, content_type, _meta = _fetch_product_meta(page_url)
            suffix = ".png" if "png" in (content_type or "") else ".jpg"
        except HTTPException:
            raise
        except Exception as exc:  # noqa: BLE001
            raise HTTPException(status_code=400, detail="사진을 불러오지 못했어요. 다시 시도해 주세요.") from exc
    else:
        raise HTTPException(status_code=400, detail="사진이나 상품 주소를 넣어 주세요.")

    if not raw:
        raise HTTPException(status_code=400, detail="사진을 불러오지 못했어요. 다시 시도해 주세요.")

    meta = dict(row.get("metadata") or {})
    hint = (extract_hint or "").strip()[:500]
    with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as tmp:
        tmp.write(raw)
        tmp_path = tmp.name
    uid = user.id
    raw_bytes = raw

    def work(report: Callable[[str], None]) -> dict[str, Any]:
        try:
            report("classify")
            classified = classify_item(tmp_path, hint, user_id=uid)
            require_fashion_item(classified)
            report("upload")
            original_path = f"{uid}/original/{uuid.uuid4().hex}{suffix}"
            original_url = upload_bytes(original_path, raw_bytes, content_type)
            # 새 사진에서 분류한 추출 대상을 사용한다.
            gen_meta = {
                "name": row.get("name") or "옷",
                "category": row.get("category") or "top",
                "color": row.get("color") or "",
                "tags": meta.get("tags") or [],
                "extract_hint": hint,
                "has_text_logo": bool(classified.get("has_text_logo")),
                "logo_text": str(classified.get("logo_text") or "").strip()[:80],
                # 착장 사진에서는 전체 인물을 상품으로 가져오지 않는다.
                "shot": classified.get("shot") or "product",
                "style": _clean_style_attrs(classified.get("style")),
                "angle": classified.get("angle") or "front",
                "other_items": classified.get("other_items") or [],
            }
            report("cutout")
            product_bytes = resolve_product_image(uid, tmp_path, gen_meta, report=report)
            report("save")
            image_path, image_url = original_path, original_url
            if product_bytes:
                image_path, image_url, thumb_url = save_product_image_set(uid, product_bytes)
                meta["thumb_url"] = thumb_url
                meta["bg_norm"] = _BG_NORM_VERSION
            if "has_text_logo" in gen_meta:
                meta["has_text_logo"] = bool(gen_meta.get("has_text_logo"))
                meta["logo_text"] = str(gen_meta.get("logo_text") or "").strip()[:80]
            meta["original_path"] = original_path
            meta["original_url"] = original_url
            meta.update(
                source_hash=hashlib.sha256(raw_bytes).hexdigest(), img_fp=_image_fingerprint(raw_bytes),
                shot=gen_meta["shot"], style=gen_meta["style"],
                other_items=gen_meta["other_items"], extract_hint=hint[:200],
                extract_profile=_EXTRACTION_PROFILE, studio_edge_rev=_STUDIO_EDGE_REV,
                extract_mode=gen_meta.get("_extract_mode"),
                extract_policy=gen_meta.get("_extract_policy"),
            )
            spend_credits(uid, "replace_image", {"item_id": item_id, "commit": commit})
            if not commit:
                # DB는 그대로 두고 미리보기만 반환. pending을 그대로 /confirm에 보내면 반영된다.
                return {
                    "item": live_item_payload({**row, "image_url": image_url, "storage_path": image_path, "metadata": meta}),
                    "pending": {"storagePath": image_path, "imageUrl": image_url, "metadata": meta},
                }
            updated = (
                supabase_admin.table("wardrobe_items")
                .update({"image_url": image_url, "storage_path": image_path, "metadata": meta})
                .eq("id", item_id)
                .eq("user_id", uid)
                .execute()
                .data
                or []
            )
            return {
                "item": live_item_payload(
                    updated[0]
                    if updated
                    else {**row, "image_url": image_url, "storage_path": image_path, "metadata": meta}
                )
            }
        finally:
            try:
                os.remove(tmp_path)
            except OSError:
                pass

    return stream_with_keepalive(work)


@app.post("/api/live/items/{item_id}/replace-image/confirm")
def live_replace_image_confirm(
    item_id: str, body: ReplaceImageConfirm, user: UserContext = Depends(current_user)
) -> dict[str, Any]:
    """replace-image(commit=False) 미리보기를 사용자가 승인했을 때 실제로 반영."""
    require_supabase()
    rows = (
        supabase_admin.table("wardrobe_items")
        .select("*")
        .eq("id", item_id)
        .eq("user_id", user.id)
        .limit(1)
        .execute()
        .data
        or []
    )
    if not rows:
        raise HTTPException(status_code=404, detail="그 옷을 찾지 못했어요. 목록을 새로고침해 주세요.")
    row = rows[0]
    if row.get("status") == "deleted":
        raise HTTPException(status_code=404, detail="그 옷을 찾지 못했어요. 목록을 새로고침해 주세요.")
    patch = {"image_url": body.image_url, "storage_path": body.storage_path, "metadata": body.metadata}
    updated = (
        supabase_admin.table("wardrobe_items")
        .update(patch)
        .eq("id", item_id)
        .eq("user_id", user.id)
        .execute()
        .data
        or []
    )
    return {"item": live_item_payload(updated[0] if updated else {**row, **patch})}


@app.post("/api/live/wardrobe/normalize-bg")
def live_normalize_bg(user: UserContext = Depends(current_user)) -> dict[str, Any]:
    """기존 제품 컷의 흰/연회색 판을 투명 컷아웃으로 정규화."""
    require_supabase()
    rows = (
        supabase_admin.table("wardrobe_items")
        .select("*")
        .eq("user_id", user.id)
        .neq("status", "deleted")
        .execute()
        .data
        or []
    )
    updated = 0
    skipped = 0
    for row in rows:
        meta = dict(row.get("metadata") or {})
        if meta.get("bg_norm") == _BG_NORM_VERSION:
            skipped += 1
            continue
        path = row.get("storage_path")
        if not path:
            skipped += 1
            continue
        try:
            raw = supabase_admin.storage.from_(SUPABASE_BUCKET).download(path)
            # 기존 이미지에는 흰 원단과 배경을 픽셀만으로 구분할 근거가 없다.
            # 마이그레이션이 옷을 지우는 것보다 기존 결과를 보존하는 편이 안전하다.
            fixed = normalize_product_canvas(raw, row.get("category"))
            new_path, image_url = save_product_image(user.id, fixed)
            meta["bg_norm"] = _BG_NORM_VERSION
            meta["cache_hdr"] = "v2"
            supabase_admin.table("wardrobe_items").update(
                {"image_url": image_url, "storage_path": new_path, "metadata": meta}
            ).eq("id", row["id"]).eq("user_id", user.id).execute()
            updated += 1
        except Exception as exc:  # noqa: BLE001
            print(f"[normalize-bg] skip {row.get('id')}: {exc}", flush=True)
            skipped += 1
    return {"updated": updated, "skipped": skipped}


class AuthSignup(BaseModel):
    email: str
    password: str


@app.post("/api/live/auth/signup")
def live_auth_signup(body: AuthSignup) -> dict[str, Any]:
    """기존 클라이언트의 인증 없는 이메일 가입 우회도 차단한다."""
    raise HTTPException(status_code=403, detail="이메일 가입은 종료됐어요. 카카오나 구글로 시작해 주세요.")


ADMIN_TOKEN = os.environ.get("ADMIN_TOKEN", "").strip()


@app.get("/api/live/store-requests")
def list_store_requests(user: UserContext = Depends(current_user)) -> dict[str, Any]:
    """현재 사용자가 접수한 쇼핑몰 요청을 확인한다."""
    require_supabase()
    rows = (
        supabase_admin.table("store_requests")
        .select("id,store_name,store_url,reason,status,created_at,updated_at")
        .eq("user_id", user.id)
        .order("updated_at", desc=True)
        .limit(50)
        .execute()
        .data
        or []
    )
    return {"requests": rows}


@app.post("/api/live/store-requests")
def create_store_request(
    body: StoreRequestIn, user: UserContext = Depends(current_user)
) -> dict[str, Any]:
    """없는 쇼핑몰 요청을 사용자당 몰별 한 건으로 저장·갱신한다."""
    require_supabase()
    name = body.store_name.strip()[:120]
    normalized = normalize_store_request_name(name)
    if len(normalized) < 2:
        raise HTTPException(status_code=400, detail="쇼핑몰 이름을 두 글자 이상 입력해 주세요.")
    url = (body.store_url or "").strip()[:500] or None
    if url and not re.match(r"^https?://", url, re.I):
        url = "https://" + url
    reason = (body.reason or "").strip()[:1000] or None
    row = (
        supabase_admin.table("store_requests")
        .upsert(
            {
                "user_id": user.id,
                "store_name": name,
                "normalized_name": normalized,
                "store_url": url,
                "reason": reason,
                "status": "pending",
                "updated_at": now_iso(),
            },
            on_conflict="user_id,normalized_name",
        )
        .execute()
        .data
        or []
    )
    return {"ok": True, "request": row[0] if row else {"store_name": name, "status": "pending"}}


@app.get("/api/live/admin/store-requests")
def live_admin_store_requests(
    days: int = 365, x_admin_token: str = Header("", alias="X-Admin-Token")
) -> dict[str, Any]:
    """쇼핑몰 요청을 사이트별 투표 수와 최근 요청으로 집계한다."""
    if not ADMIN_TOKEN or x_admin_token != ADMIN_TOKEN:
        raise HTTPException(status_code=404, detail="not_found")
    require_supabase()
    span = max(1, min(int(days or 365), 3650))
    since = (datetime.now(timezone.utc) - timedelta(days=span - 1)).isoformat()
    rows = (
        supabase_admin.table("store_requests")
        .select("id,user_id,store_name,normalized_name,store_url,reason,status,created_at,updated_at")
        .gte("updated_at", since)
        .order("updated_at", desc=True)
        .limit(20000)
        .execute()
        .data
        or []
    )
    grouped: dict[str, dict[str, Any]] = {}
    for row in rows:
        key = row.get("normalized_name") or normalize_store_request_name(row.get("store_name", ""))
        item = grouped.setdefault(key, {
            "store_name": row.get("store_name") or key,
            "store_url": row.get("store_url") or "",
            "requests": 0,
            "latest_at": row.get("updated_at"),
            "statuses": {},
        })
        item["requests"] += 1
        item["store_url"] = item["store_url"] or row.get("store_url") or ""
        status = row.get("status") or "pending"
        item["statuses"][status] = item["statuses"].get(status, 0) + 1
    summary = sorted(grouped.values(), key=lambda item: (-item["requests"], item["store_name"]))
    return {"days": span, "total": len(rows), "sites": summary, "recent": rows[:100]}


@app.get("/api/live/admin/ai-cost")
def live_admin_ai_cost(
    days: int = 30, x_admin_token: str = Header("", alias="X-Admin-Token")
) -> dict[str, Any]:
    """ai_usage_logs를 날짜·기능별 비용으로 집계. 관리자 대시보드용.

    ADMIN_TOKEN이 설정되지 않으면 열지 않는다 (기본 닫힘).
    """
    if not ADMIN_TOKEN or x_admin_token != ADMIN_TOKEN:
        raise HTTPException(status_code=404, detail="not_found")
    require_supabase()
    span = max(1, min(int(days or 30), 365))
    kst = timezone(timedelta(hours=9))
    now = datetime.now(kst)
    since = (now - timedelta(days=span - 1)).replace(hour=0, minute=0, second=0, microsecond=0).astimezone(timezone.utc).isoformat()
    get_ledger().flush()
    rows = []
    offset = 0
    while True:
        page = (supabase_admin.table("ai_usage_logs")
                .select("id,created_at,feature,model,metadata")
                .gte("created_at", since).order("created_at").order("id")
                .range(offset, offset + 999).execute().data or [])
        rows.extend(page)
        if len(page) < 1000:
            break
        offset += len(page)
    by_day: dict[str, dict[str, float]] = {}
    by_feature: dict[str, dict[str, float]] = {}
    total = {"calls": 0, "cost_usd": 0.0, "priced_calls": 0}
    statuses: dict[str, int] = {}
    diagnostics = 0
    for r in rows:
        meta = r.get("metadata") or {}
        if meta.get("event_type") == "diagnostic" or r.get("feature") in ("tryon_validation", "product_image_error"):
            diagnostics += 1
            continue
        status = str(meta.get("status") or "legacy")
        statuses[status] = statuses.get(status, 0) + 1
        cost = float(meta.get("cost_usd") or 0.0)
        day = datetime.fromisoformat(r["created_at"].replace("Z", "+00:00")).astimezone(kst).date().isoformat()
        key = f"{r.get('feature') or 'unknown'} · {r.get('model') or '?'}"
        for bucket, name in ((by_day, day), (by_feature, key)):
            slot = bucket.setdefault(name, {"calls": 0, "cost_usd": 0.0, "priced_calls": 0})
            slot["calls"] += 1
            slot["priced_calls"] += int(meta.get("cost_usd") is not None)
            slot["cost_usd"] = round(slot["cost_usd"] + cost, 6)
        total["calls"] += 1
        total["cost_usd"] = round(total["cost_usd"] + cost, 6)
        if meta.get("cost_usd") is not None:
            total["priced_calls"] += 1
    today = now.date().isoformat()
    return {
        "days": span,
        "total": total,
        "cost_complete": total["calls"] == total["priced_calls"],
        "timezone": "Asia/Seoul",
        "billing_basis": "public_standard_estimate_and_legacy_values_not_invoice",
        "outcomes": statuses,
        "diagnostic_events": diagnostics,
        "unsynced_events": get_ledger().pending_count(),
        # 누락액은 0원이 아니라 미확정이며 total.cost_usd는 기록된 금액의 부분합이다.
        "unpriced_calls": total["calls"] - total["priced_calls"],
        "today": by_day.get(today) or {"calls": 0, "cost_usd": 0.0},
        "by_day": [{"date": k, **v} for k, v in sorted(by_day.items())],
        "by_feature": sorted(
            ({"key": k, **v} for k, v in by_feature.items()),
            key=lambda x: -x["cost_usd"],
        ),
    }


@app.post("/api/live/wardrobe/refresh-cache")
def live_refresh_cache(user: UserContext = Depends(current_user)) -> dict[str, Any]:
    """기존 이미지 오브젝트를 같은 경로에 다시 올려 장기 캐시 헤더를 입힌다(URL 불변, OpenAI 미사용)."""
    require_supabase()
    rows = (
        supabase_admin.table("wardrobe_items")
        .select("id,storage_path,metadata")
        .eq("user_id", user.id)
        .neq("status", "deleted")
        .execute()
        .data
        or []
    )
    updated = 0
    skipped = 0
    for row in rows:
        meta = dict(row.get("metadata") or {})
        if meta.get("cache_hdr") == "v2":
            skipped += 1
            continue
        path = row.get("storage_path")
        if not path:
            skipped += 1
            continue
        try:
            raw = supabase_admin.storage.from_(SUPABASE_BUCKET).download(path)
            # 무거운 PNG → 가벼운 WebP로 재인코딩 + 장기 캐시 헤더 (URL은 바뀌므로 DB 갱신)
            new_path, image_url = save_product_image(user.id, raw)
            meta["cache_hdr"] = "v2"
            supabase_admin.table("wardrobe_items").update(
                {"image_url": image_url, "storage_path": new_path, "metadata": meta}
            ).eq("id", row["id"]).eq("user_id", user.id).execute()
            updated += 1
        except Exception as exc:  # noqa: BLE001
            print(f"[refresh-cache] skip {row.get('id')}: {exc}", flush=True)
            skipped += 1
    return {"updated": updated, "skipped": skipped}


class DupeCandidate(BaseModel):
    url: str = ""
    name: str = ""
    brand: str = ""
    store: str = ""
    color: str = ""
    thumb: str = ""


class DupeCheck(BaseModel):
    items: list[DupeCandidate] = []


@app.post("/api/live/import/check-duplicates")
def live_check_duplicates(body: DupeCheck, user: UserContext = Depends(current_user)) -> dict[str, Any]:
    """구매내역 후보들이 이미 옷장에 있는지 본다. AI를 쓰지 않으므로 비용이 없다.

    주소·상품코드·이름·사진 지문을 함께 본다. 등록 전에 걸러 내면 추출 비용도 아낀다.
    """
    require_supabase()
    cands = (body.items or [])[:200]
    if not cands:
        return {"results": []}
    index = _wardrobe_dupe_index(user.id)

    # 후보 썸네일은 병렬로 받아 지문만 뽑는다(실패는 그냥 건너뛴다).
    def hash_of(c: DupeCandidate) -> int | None:
        raw = _fetch_bytes(c.thumb) if c.thumb else None
        return _image_fingerprint(raw) if raw else None

    with ThreadPoolExecutor(max_workers=8) as pool:
        prints = list(pool.map(hash_of, cands))

    results = []
    for c, fp in zip(cands, prints):
        hit = _match_duplicate(
            index, url=c.url, name=c.name, brand=c.brand, store=c.store, color=c.color, fp=fp
        )
        results.append({
            "url": c.url,
            "duplicate": bool(hit),
            "reason": _DUP_REASON_KO.get(hit[1], "") if hit else "",
            "reasonCode": hit[1] if hit else "",
            "matchedId": hit[0]["id"] if hit else "",
            "matchedName": hit[0]["name"] if hit else "",
        })
    dupes = sum(1 for r in results if r["duplicate"])
    print(f"[dupe] checked={len(results)} duplicate={dupes}", flush=True)
    return {"results": results, "duplicates": dupes}


_TRYON_PLATE_RGB = (242, 241, 238)
def _tryon_garment_mask(rgb: Image.Image, kind: str) -> Image.Image:
    """Only connected pixels of the prescribed black shirt or blue jeans are removable."""
    im = rgb.convert("RGB")
    w, h = im.size
    pixels = im.load()
    candidates = bytearray(w * h)
    y0, y1 = (int(h * 0.20), int(h * 0.60)) if kind == "top" else (int(h * 0.40), int(h * 0.94))
    for y in range(y0, y1):
        for x in range(w):
            r, g, b = pixels[x, y]
            if kind == "top":
                garment = max(r, g, b) < 145 and max(r, g, b) - min(r, g, b) < 32
                garment = garment and not (r > b + 6 and r > g + 4)
            else:
                garment = b > r + 18 and b > g + 8 and g > r + 8
            if garment:
                candidates[y * w + x] = 255

    # Seeds select garments, never paint them. Preserve disconnected trouser legs.
    seed_y0, seed_y1 = (0.34, 0.44) if kind == "top" else (0.60, 0.74)
    seen = bytearray(w * h)
    out = bytearray(w * h)
    for sy in range(int(h * seed_y0), int(h * seed_y1)):
        for sx in range(int(w * 0.38), int(w * 0.62)):
            start = sy * w + sx
            if seen[start] or not candidates[start]:
                continue
            seen[start] = 1
            q = deque([start])
            blob = []
            while q:
                i = q.popleft()
                blob.append(i)
                x, y = i % w, i // w
                for nx, ny in ((x - 1, y), (x + 1, y), (x, y - 1), (x, y + 1)):
                    if not (0 <= nx < w and y0 <= ny < y1):
                        continue
                    j = ny * w + nx
                    if not seen[j] and candidates[j]:
                        seen[j] = 1
                        q.append(j)
            if len(blob) >= w * h * 0.008:
                for i in blob:
                    out[i] = 255
    mask = Image.frombytes("L", (w, h), bytes(out))
    enclosed = ImageChops.invert(mask)
    ImageDraw.floodfill(enclosed, (0, 0), 0)
    # Only tiny, enclosed neutral highlights are fabric texture. Never fill skin.
    if enclosed.histogram()[255] <= max(4, sum(bool(v) for v in out) * 0.01):
        for i, v in enumerate(enclosed.tobytes()):
            if v:
                r, g, b = pixels[i % w, i // w]
                if max(r, g, b) - min(r, g, b) < 12:
                    out[i] = 255
        mask = Image.frombytes("L", (w, h), bytes(out))
    return mask


def _tryon_soft_hole(mask: Image.Image) -> Image.Image:
    # Feather inward only: skin, background and the gap between legs stay opaque.
    binary = mask.convert("L").point(lambda v: 255 if v > 128 else 0)
    return ImageChops.darker(binary, binary.filter(ImageFilter.GaussianBlur(0.6)))


def _tryon_make_assets(png_bytes: bytes) -> dict[str, bytes]:
    """전신 PNG에서 상의·하의·전체 구멍 PNG를 만든다. 신발은 항상 불투명."""
    rgb = Image.open(io.BytesIO(png_bytes)).convert("RGB")
    top_m = _tryon_garment_mask(rgb, "top")
    bot_m = _tryon_garment_mask(rgb, "bottom")

    def png(im: Image.Image) -> bytes:
        buf = io.BytesIO()
        im.save(buf, format="PNG")
        return buf.getvalue()

    def punch(hole: Image.Image, source: Image.Image) -> Image.Image:
        rgba = source.convert("RGBA")
        rgba.putalpha(hole.convert("L").point(lambda v: 255 - v))
        return rgba

    top_h = _tryon_soft_hole(top_m)
    bot_h = _tryon_soft_hole(bot_m)
    full_h = ImageChops.lighter(top_h, bot_h)
    # A dark shirt bleeds into antialiased skin and plate pixels. Recover their
    # local color only at this boundary. Never enlarge the camera opening.
    clean = rgb.copy()
    radius = min(8, max(2, round(rgb.height / 175)))
    rim = ImageChops.subtract(top_m.filter(ImageFilter.MaxFilter(2 * radius + 1)),
                              top_m.filter(ImageFilter.MinFilter(7)))
    rim = ImageChops.subtract(rim, bot_m.filter(ImageFilter.MaxFilter(3)))
    # Normalize by the number of non-shirt samples, so a black shirt cannot
    # darken the color estimate. Leave trousers and very dark regions alone.
    valid = ImageChops.invert(full_h.point(lambda v: 255 if v else 0))
    valid = ImageChops.darker(valid, rgb.convert("L").point(lambda v: 255 if v > 100 else 0))
    outside = Image.composite(rgb, Image.new("RGB", rgb.size), valid)
    def colors(size):
        blur = ImageFilter.BoxBlur(size)
        return valid.filter(blur).load(), outside.filter(blur).load()
    count, sample = colors(radius + 6)
    wide_count, wide_sample = colors(radius * 3)
    pixels, dest, alpha = rgb.load(), clean.load(), top_h.load()
    distance = top_m.filter(ImageFilter.BoxBlur(radius)).load()
    for i, value in enumerate(rim.tobytes()):
        if not value:
            continue
        xy = (i % rgb.width, i // rgb.width)
        n, color = count[xy], sample[xy]
        if n < 42 and wide_count[xy] > n:
            n, color = wide_count[xy], wide_sample[xy]
        r, g, b = pixels[xy]
        if n < 20 or b > r + 12:
            continue
        nearby = [min(255, round(c * 255 / n)) for c in color]
        strength = min(1, distance[xy] / 73)
        if not alpha[xy]:
            strength *= min(1, max(0, (nearby[0] - r) / 46))
        dest[xy] = tuple(round(a + strength * (b - a)) for a, b in zip((r, g, b), nearby))
    return {
        "body": png(rgb.convert("RGBA")),
        "top": png(punch(top_h, clean)),
        "bottom": png(punch(bot_h, rgb)),
        "full": png(punch(full_h, clean)),
    }


def _tryon_assets_valid(assets: dict[str, bytes] | None, reasons: list[str] | None = None) -> bool:
    def reject(reason):
        if reasons is not None:
            reasons.append(reason)
        return False
    if not assets or not all(assets.get(k) for k in ("body", "top", "bottom", "full")):
        return reject('missing_assets')
    try:
        images = {k: Image.open(io.BytesIO(assets[k])).convert("RGBA") for k in ("body", "top", "bottom", "full")}
    except (OSError, ValueError):
        return reject('invalid_image')
    body, top, bottom = (images[k] for k in ("body", "top", "bottom"))
    w, h = body.size
    n = w * h
    if n < 8 or any(im.size != body.size for im in images.values()):
        return reject('image_dimensions')
    for kind, rows in (("top", (0.32, 0.39, 0.47)), ("bottom", (0.60, 0.70, 0.82))):
        alpha = images[kind].getchannel("A")
        # A large hole alone is not evidence of a correctly segmented garment.
        for fy in rows:
            strip = alpha.crop((int(w * 0.40), int(h * fy), int(w * 0.60), int(h * fy) + 1))
            if sum(strip.histogram()[:128]) < strip.width * 0.6:
                return reject('vertical_coverage')
        expected = _tryon_garment_mask(body.convert("RGB"), kind)
        hole = ImageChops.invert(alpha)
        required = _tryon_soft_hole(expected)
        missing = ImageChops.subtract(required, hole)
        if sum(i * count for i, count in enumerate(missing.histogram())) > sum(i * count for i, count in enumerate(required.histogram())) * 0.01:
            return reject('incomplete_garment')
        spill = ImageChops.subtract(hole, expected)
        if spill.getbbox():
            return reject('outside_garment')
    if ImageChops.difference(images["full"].getchannel("A"), ImageChops.darker(
        top.getchannel("A"), bottom.getchannel("A")
    )).getbbox():
        return reject('full_union')
    top_a = top.getchannel("A")
    bot_a = bottom.getchannel("A")
    top_hole = sum(top_a.histogram()[:128])
    bot_hole = sum(bot_a.histogram()[:128])
    if top_hole < n * 0.015 or top_hole > n * 0.35:
        return reject('top_area')
    if bot_hole < n * 0.02 or bot_hole > n * 0.35:
        return reject('bottom_area')
    top_hole_mask = top_a.point(lambda a: 255 if a < 128 else 0)
    bot_hole_mask = bot_a.point(lambda a: 255 if a < 128 else 0)
    overlap = ImageChops.multiply(top_hole_mask, bot_hole_mask).histogram()[255]
    # 상의·하의 경계의 1~2px 페더가 겹치는 것은 정상이다. 이 값을 실패로 보면
    # 실제로는 쓸 수 있는 전신 결과도 mask 실패로 재생성하게 된다.
    if overlap > n * 0.01:
        return reject('overlap')
    shoe_y0 = int(h * 0.88)
    x0, x1 = int(w * 0.25), int(w * 0.75)
    shoe = bot_a.crop((x0, shoe_y0, x1, h))
    shoe_n = shoe.width * shoe.height
    shoe_ok = sum(shoe.histogram()[200:])
    return shoe_n == 0 or (shoe_ok / shoe_n) >= 0.7 or reject("shoe_preservation")


def _tryon_cached_assets_valid(assets: dict[str, str]) -> bool:
    if not all(assets.get(k) for k in ("body", "top", "bottom", "full")):
        return False
    try:
        with ThreadPoolExecutor(max_workers=4) as pool:
            blobs = dict(pool.map(
                lambda k: (k, _fetch_bytes(assets[k], limit=20_000_000)),
                ("body", "top", "bottom", "full"),
            ))
        return _tryon_assets_valid(blobs)
    except Exception:
        return False


_TRYON_BODY_PROMPT = """This is a facial identity lock, not a photograph or pose lock.
Image 1 supplies facial-identity evidence of the actual user. Reconstruct that exact face identity in a NEW front view:
preserve distinctive eye shape, nose, lips, jawline, hairline, hair part, hair color, skin tone, moles, and apparent age.
Preserve recognizable likeness rather than copying the reference's two-dimensional placement of features.
Infer the less-visible cheek and eye consistently; do not rotate, stretch, trace or paste the original portrait.
Render the face, neck and body together as one natural photograph, with a relaxed expression and anatomically connected head and shoulders.
Do not replace them with a similar-looking or generic person. Do not beautify into someone else.
A cropped or tilted portrait supplies identity only; create the head anew at the required front-facing angle.

NON-NEGOTIABLE:
The result is a straight-on passport-like standing portrait. Both eyes face the camera naturally,
facial midline vertical and eyes level, no three-quarter view. Hair may cover the ears naturally. Completely ignore Image 1's camera angle, head yaw, tilt, and crop.
Even if the selfie is diagonal or looking aside, the output face looks directly at the lens.
Adult 8-head proportion is mandatory: crown at 6%, chin at 17%, shoulders at 21%, waist at 44%,
crotch at 53%, ankles at 88%, soles at 94% of image height. Long full legs. Never a large head, never short legs, never a distant tiny figure.
The T-shirt is matte black RGB 28 28 32. Forbidden shirt colors: white, gray, cream, heather, light.
The jeans are mid-blue RGB 64 104 150. Forbidden pant colors: white, gray, black, khaki.

FACE:
A sharper, well-lit photograph of the SAME person in Image 1 — not a different model.
Skin must look real: visible pores, subtle texture, faint natural variation.
No CGI, no plastic airbrush, no mannequin skin, no beauty-filter smoothness.
Use the reference only as facial-identity evidence: never inherit its camera angle, head tilt, facial rotation, or pose.

POSE:
Strictly straight-on, front-facing standing pose, shoulders and hips square to the camera.
Face the lens directly: both eyes equally visible, eyes parallel to the horizon, facial midline vertical,
and no head yaw, roll, pitch, or three-quarter view. Keep the head and face naturally level even if
the reference selfie is tilted or diagonal.
Use the same symmetric neutral stance for every person: weight evenly distributed, shoulders level,
arms straight down and ten degrees away from the torso, palms facing thighs, fingers relaxed.
Feet parallel and hip-width apart, toes forward, knees straight, neither leg in front.
No contrapposto, bent elbow, crossed limb, gesture, or head tilt. Redraw the head frontally; never paste the selfie.

FRAMING:
Full body, crown of hair to shoes fully in frame, balanced 2:3 portrait.
Leave about 6% empty studio above the hair and below the shoes.
The garments should fill most of the frame width — tight full-body crop, not a distant figure.
The reference photo is a face-identity reference only, never a body-scale reference. Do not enlarge the face because the
input is a portrait crop. Build a naturally proportioned adult around 8 head-heights tall: crown-to-chin about 11%
of the final image height, crown at 6%, chin at 17%, shoulders around 21%, waist around 44%, crotch around 53%, ankles around 88%, and soles ending
around 94%. The torso must be long enough and the legs must be visibly full-length; never make a short-legged or squat figure.
Never enlarge a cropped profile face, make the body short-legged, or compress the torso and legs to preserve selfie scale.

OUTFIT:
matte black short-sleeve crew-neck T-shirt (about RGB 28 28 32), mid-blue straight-leg denim jeans (clearly blue, about RGB 64 104 150), and white low-top sneakers only.
The T-shirt MUST be solid near-black, clearly darker than the background and darker than skin. Never white, never gray, never cream, never gray-blue, never the same color as the jeans.
The jeans are distinctly blue denim, not charcoal, not black, not white, and not light-wash gray.
Each garment is one solid color with a sharp edge against skin and against the other garment so they can be separated.
No pattern, logo, extra garments, or black leather.
The reference may contain background clutter or objects. Ignore every background object completely:
never copy keyboards, keys, letters, screens, furniture, hands, props, patterns, or text into the clothing.
The shirt and jeans must be visually boring, plain, matte, and uninterrupted so they can be removed cleanly.

- background is ONE continuous solid fill of #F2F1EE from edge to edge.
  no second gray, no side panels, no gradient split, no letterbox of a different color
- Use the face photo only for eyes, nose, mouth, jaw, hair, skin tone, and identity. Discard its original background,
  crop boundaries, camera distance, pose, clothing, objects, and perspective entirely.
- minimal contact shadow under the shoes
- no text, watermark, frame, or other people
"""


class TryOnBody(BaseModel):
    face_data_url: str
    profile: dict[str, Any] | None = None
    request_id: uuid.UUID | None = None


def _tryon_body_profile_note(user_id: str, override: dict[str, Any] | None = None) -> str:
    """계정 또는 선택한 대상의 수치를 전신 프레임의 느슨한 기준으로 쓴다."""
    prefs = override
    try:
        if prefs is None:
            res = supabase_admin.auth.admin.get_user_by_id(user_id)
            account = getattr(res, "user", None) or res
            prefs = dict((getattr(account, "user_metadata", None) or {}).get("prefs") or {})
    except Exception as exc:  # noqa: BLE001
        print(f"[tryon] profile metrics unavailable: {exc}", flush=True)
        return ""

    def metric(value: Any, low: int, high: int) -> int | None:
        try:
            number = int(float(str(value).strip()))
        except (TypeError, ValueError):
            return None
        return number if low <= number <= high else None

    height = metric(prefs.get("height"), 120, 230)
    weight = metric(prefs.get("weight"), 30, 220)
    gender = str(prefs.get("gender") or "").strip()
    age = str(prefs.get("age") or "").strip()
    if height is None and weight is None and not gender and not age:
        return ""
    facts = []
    if gender and gender != "선택 안 함":
        facts.append(f"gender presentation is {gender}")
    if age:
        facts.append(f"age range is {age}")
    if height is not None:
        facts.append(f"recorded height is {height} cm")
    if weight is not None:
        facts.append(f"recorded weight is {weight} kg")
    return (
        "\nPROFILE PROPORTIONS:\n"
        f"The selected person's profile says {', '.join(facts)}. Use this only as a loose, respectful reference "
        "for believable adult body scale. Prioritize a balanced adult 8-head proportion and realistic "
        "anatomy; a profile selfie must never create an oversized head or compressed torso and legs, and its "
        "camera angle is never used. The final image stays straight-on. A subtly "
        "flattering leg line is fine, but do not make the person ultra-thin, change their age, or exaggerate body shape.\n"
    )


class ProfileAvatarIn(BaseModel):
    image_data_url: str
    slot: str = "profile"


@app.post("/api/live/profile/avatar")
def live_profile_avatar(body: ProfileAvatarIn, user: UserContext = Depends(current_user)) -> dict[str, Any]:
    """프로필 사진을 스토리지에 올리고 계정 prefs.avatar에 URL을 붙인다.

    data URL은 user_metadata에 넣기엔 크다. 그래서 기기에만 남고 모바일에서
    안 보였다. URL만 계정에 두면 같은 계정은 어디서 열어도 같다.
    """
    require_supabase()
    raw = _decode_data_url(body.image_data_url)
    if not raw:
        raise HTTPException(status_code=400, detail="프로필 사진을 읽지 못했어요.")
    try:
        webp = to_webp(raw, max_side=1024, quality=90)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=400, detail="프로필 사진을 읽지 못했어요.") from exc
    sig = hashlib.sha256(webp).hexdigest()[:12]
    is_other = body.slot == "tryon_other"
    path = f"{user.id}/profile/{'tryon-other-avatar' if is_other else 'avatar'}-{sig}.webp"
    url = upload_bytes(path, webp, "image/webp")
    _patch_user_prefs(user.id, {"tryOnOther": {"avatar": url}} if is_other else {"avatar": url})
    return {"avatarUrl": url}



def _tryon_job_read(uid: str, job_id: str) -> dict[str, Any] | None:
    rows = (supabase_admin.table("generated_images").select("metadata")
            .eq("user_id", uid).eq("cache_key", f"tryon-job-{job_id}")
            .eq("kind", "tryon_job").limit(1).execute().data or [])
    if not rows:
        return None
    job = rows[0]["metadata"]
    if job.get("status") == "running" and time.time() - job.get("updated", 0) > 1800:
        return {"jobId": job_id, "status": "failed", "failure": "작업이 중단됐어요. 다시 시도해 주세요."}
    return job


def _tryon_job_write(uid: str, job_id: str, job: dict[str, Any]) -> None:
    job = {**job, "jobId": job_id, "updated": time.time()}
    for attempt in range(3):
        try:
            (supabase_admin.table("generated_images").update({"metadata": job})
             .eq("user_id", uid).eq("cache_key", f"tryon-job-{job_id}")
             .eq("kind", "tryon_job").execute())
            return
        except Exception:
            if attempt == 2:
                raise
            time.sleep(attempt + 1)


def _tryon_job_start(uid: str, job_id: str, work: Callable) -> dict[str, Any]:
    job = {"jobId": job_id, "status": "running", "updated": time.time()}
    try:
        supabase_admin.table("generated_images").insert({
            "user_id": uid, "cache_key": f"tryon-job-{job_id}", "kind": "tryon_job",
            "storage_path": "", "image_url": "", "metadata": job,
        }).execute()
    except Exception:
        existing = _tryon_job_read(uid, job_id)
        if existing:
            return existing
        raise

    def run():
        def report(key):
            label, pct, until, eta = _IMPORT_STEPS[key]
            job["step"] = {"key": key, "label": label, "pct": pct, "until": until, "eta": eta}
            try:
                _tryon_job_write(uid, job_id, job)
            except Exception as exc:
                print(f"[tryon] progress save failed: {type(exc).__name__}", flush=True)
        try:
            result = work(report)
            job.update(status="succeeded", result=result)
        except HTTPException as exc:
            job.update(status="failed", failure=str(exc.detail))
        except Exception as exc:
            print(f"[tryon] job failed: {type(exc).__name__}: {exc}", flush=True)
            note_fail(uid, "tryon_body", {"why": "job", "code": type(exc).__name__})
            job.update(status="failed", failure="작업을 마치지 못했어요. 다시 시도해 주세요.")
        try:
            _tryon_job_write(uid, job_id, job)
        except Exception as exc:
            print(f"[tryon] result save failed: {type(exc).__name__}", flush=True)
    threading.Thread(target=run, daemon=True).start()
    return {"jobId": job_id, "status": "running"}


@app.get("/api/live/tryon/jobs/{job_id}")
def live_tryon_job(job_id: uuid.UUID, user: UserContext = Depends(current_user)) -> dict[str, Any]:
    require_supabase()
    job = _tryon_job_read(user.id, str(job_id))
    if not job:
        return {"jobId": str(job_id), "status": "missing"}
    return job


@app.post("/api/live/tryon/body", response_model=None)
def live_tryon_body(body: TryOnBody, user: UserContext = Depends(current_user)):
    """프로필 사진으로 '바로 보기'용 전신과 상의·하의 구멍을 만든다."""
    require_supabase()
    if body.request_id:
        existing = _tryon_job_read(user.id, str(body.request_id))
        if existing:
            return existing
    face = _face_image_bytes(body.face_data_url)
    if not face:
        raise HTTPException(status_code=400, detail="프로필 사진을 먼저 올려 주세요.")
    uid = user.id
    sig = hashlib.sha256(face).hexdigest()[:10]
    profile_note = _tryon_body_profile_note(uid, body.profile)
    profile_sig = hashlib.sha256(profile_note.encode()).hexdigest()[:8]
    key = f"tryon22-{sig}-{profile_sig}-facepose1"

    def work(report: Callable[[str], None]) -> dict[str, Any]:
        report("tryon_profile")
        cached = (
            supabase_admin.table("generated_images")
            .select("image_url, metadata")
            .eq("user_id", uid)
            .eq("cache_key", key)
            .limit(1)
            .execute()
            .data
            or []
        )
        if cached:
            meta = cached[0].get("metadata") or {}
            assets = dict(meta.get("assets") or {})
            body_url = assets.get("body") or cached[0].get("image_url") or ""
            assets["body"] = body_url
            report("tryon_segment")
            if meta.get("mask") == "tryon22" and _tryon_cached_assets_valid(assets):
                return {"imageUrl": body_url, "assets": assets, "cached": True, "validated": True}

        with _TRYON_BUSY_LOCK:
            if uid in _TRYON_BUSY:
                raise HTTPException(
                    status_code=429,
                    detail="이미 만들고 있어요. 잠시 기다려 주세요.",
                )
            _TRYON_BUSY.add(uid)
        try:
            ensure_within_limit(uid, "tryon_body", email=user.email)
            ensure_within_daily_fail(uid, "tryon_body", email=user.email)
            use_lite = lite_images.configured()
            model = lite_images.MODEL if use_lite else OPENAI_IMAGE_MODEL_TRYON
            if not use_lite and not openai_client:
                raise HTTPException(status_code=503, detail=_TRYON_FAIL_MSG["no_openai"])

            last_info = None
            assets_bytes = None
            for attempt in range(3):
                report("tryon_generate" if attempt == 0 else "tryon_retry")
                try:
                    if use_lite:
                        out = call_ai(
                            uid, "tryon_body", lite_images.generate, [_image_bytes_to_png(face)],
                            lite_images.TRYON_PROMPT + profile_note, "2:3", provider="google",
                            metadata={"model": model, "size": "1K", "attempt": attempt, "key": key},
                        ).png
                    else:
                        source = io.BytesIO(face)
                        source.name = "face.png"
                        result = call_ai(uid, "tryon_body", openai_client.with_options(timeout=OPENAI_IMAGE_TIMEOUT_TRYON, max_retries=0).images.edit, metadata={"attempt": attempt, "key": key},
                            model=OPENAI_IMAGE_MODEL_TRYON,
                            image=source,
                            prompt=_TRYON_BODY_PROMPT + profile_note,
                            size="1024x1536",
                            quality=OPENAI_IMAGE_QUALITY_TRYON,
                        )
                        out = base64.b64decode(result.data[0].b64_json)
                except Exception as exc:  # noqa: BLE001
                    last_info = _openai_error_info(exc)
                    print(f"[tryon] body failed: {_fail_log(last_info)}", flush=True)
                    if not use_lite and attempt < 2 and _openai_fail_key(last_info) in ("timeout", "network", "rate_limit", "upstream", "api_error"):
                        time.sleep(2 ** attempt)
                        continue
                    note_fail(uid, "tryon_body", {"key": key, "why": "api", "code": _openai_fail_key(last_info), "attempt": attempt})
                    msg = _TRYON_FAIL_MSG.get(_openai_fail_key(last_info), _TRYON_FAIL_MSG["api_error"])
                    raise HTTPException(
                        status_code=502,
                        detail=msg,
                    ) from exc
                report("tryon_segment")
                try:
                    assets_bytes = _tryon_make_assets(out)
                except (OSError, ValueError):
                    assets_bytes = None
                mask_reasons = []
                if _tryon_assets_valid(assets_bytes, mask_reasons):
                    break
                print(f"[tryon] mask quality weak — retry gen attempt={attempt}", flush=True)
                log_ai_usage(uid, "tryon_validation", model, {"key": key, "attempt": attempt, "reasons": mask_reasons})
                assets_bytes = None
                if attempt < 2:
                    report("tryon_retry")
            if not assets_bytes:
                note_fail(uid, "tryon_body", {"key": key, "why": "mask", "reasons": mask_reasons})
                raise HTTPException(status_code=502, detail=_TRYON_FAIL_MSG["mask"])

            report("tryon_save")
            def save_asset(entry: tuple[str, bytes]) -> tuple[str, str]:
                name, blob = entry
                path = f"{uid}/tryon/{key}-{name}.png"
                for save_attempt in range(3):
                    try:
                        return name, upload_bytes(path, blob, "image/png")
                    except Exception:
                        if save_attempt == 2:
                            raise
                        time.sleep(save_attempt + 1)

            with ThreadPoolExecutor(max_workers=4) as pool:
                urls = dict(pool.map(save_asset, assets_bytes.items()))
            storage_path = f"{uid}/tryon/{key}-body.png"
            try:
                supabase_admin.table("generated_images").upsert({
                    "user_id": uid, "cache_key": key, "kind": "tryon_body",
                    "storage_path": storage_path, "image_url": urls["body"],
                    "metadata": {
                        "model": model,
                        "quality": "1K" if use_lite else OPENAI_IMAGE_QUALITY_TRYON,
                        "mask": "tryon22",
                        "assets": urls,
                    },
                }, on_conflict="user_id,cache_key,kind").execute()
            except Exception as exc:  # noqa: BLE001
                print(f"[tryon] cache save failed: {exc}", flush=True)
            note_usage(uid, "tryon_body", {"key": key})
            return {"imageUrl": urls["body"], "assets": urls, "cached": False, "validated": True}
        finally:
            with _TRYON_BUSY_LOCK:
                _TRYON_BUSY.discard(uid)

    if body.request_id:
        return _tryon_job_start(uid, str(body.request_id), work)
    return stream_with_keepalive(work)


@app.get("/api/live/billing")
def live_billing(user: UserContext = Depends(current_user)) -> dict[str, Any]:
    """마이페이지 '사용량'. 이번 달 크레딧과 요금제, 작업별 사용 내역을 그대로 준다."""
    require_supabase()
    state = billing_state(user.id, email=user.email)
    return {
        **state,
        "plans": [
            {
                "id": p["id"], "name": p["name"], "priceKrw": p["price_krw"],
                "credits": p["credits"], "modelLook": p["model_look"],
                "blurb": p["blurb"], "perks": plan_perks(p),
                "current": p["id"] == state["plan"],
            }
            for p in PLANS.values()
            if not p.get("hidden") or p["id"] == state["plan"]
        ],
        "costs": [
            {"action": k, "label": CREDIT_LABELS.get(k, k), "credits": v}
            for k, v in CREDIT_COSTS.items()
        ],
    }


class PlanChange(BaseModel):
    plan: str
    user_email: str | None = None


@app.post("/api/live/billing/plan")
def live_set_plan(
    body: PlanChange,
    user: UserContext = Depends(current_user),
    x_admin_token: str = Header("", alias="X-Admin-Token"),
) -> dict[str, Any]:
    """요금제 변경. 결제 연동 전이라 관리자 토큰이 있을 때만 바꿀 수 있다 —
    사용자가 스스로 프로로 올릴 수 있으면 요금제가 아니다."""
    require_supabase()
    if body.plan not in PLANS:
        raise HTTPException(status_code=400, detail="없는 요금제예요.")
    if not ADMIN_TOKEN or x_admin_token != ADMIN_TOKEN:
        raise HTTPException(status_code=403, detail="결제는 준비 중이에요. 열리면 바로 알려드릴게요.")
    target = user.id
    if body.user_email:
        found = None
        page = 1
        while page <= 20 and not found:
            res = supabase_admin.auth.admin.list_users(page=page, per_page=200)
            users = res if isinstance(res, list) else getattr(res, "users", [])
            if not users:
                break
            for u in users:
                if (getattr(u, "email", "") or "").lower() == body.user_email.lower():
                    found = u.id
                    break
            page += 1
        if not found:
            raise HTTPException(status_code=404, detail="그 이메일의 계정이 없어요.")
        target = found
    supabase_admin.table("credit_ledger").insert({
        "user_id": target, "delta": 0, "reason": "plan",
        "metadata": {"plan": body.plan, "by": "admin", "period": _period_key()},
    }).execute()
    # 요금제를 바꾸면 이번 달 지급분도 새 요금제 기준으로 맞춘다(차액만 추가 지급).
    state = billing_state(target)
    gap = PLANS[body.plan]["credits"] - state["granted"]
    if gap > 0:
        supabase_admin.table("credit_ledger").insert({
            "user_id": target, "delta": gap, "reason": "grant",
            "metadata": {"period": _period_key(), "plan": body.plan, "topup": True},
        }).execute()
    return billing_state(target)


@app.post("/api/live/import/photo")
async def live_import_photo(
    image: UploadFile = File(...),
    status: str = Form("owned"),
    extract_hint: str = Form(""),
    source_url: str = Form(""),
    name: str = Form(""),
    brand: str = Form(""),
    store: str = Form(""),
    price: str = Form(""),
    material: str = Form(""),
    color: str = Form(""),
    skip_duplicate: bool = Form(False),
    user: UserContext = Depends(current_user),
) -> StreamingResponse:
    require_supabase()
    ensure_credits(user.id, "import_photo")
    suffix = os.path.splitext(image.filename or "image.jpg")[1] or ".jpg"
    content_type = image.content_type or "image/jpeg"
    raw = await image.read()
    uid = user.id

    def work(report: Callable[[str], None]) -> dict[str, Any]:
        t0 = time.perf_counter()
        if skip_duplicate:
            hit = _match_duplicate(
                _wardrobe_dupe_index(uid),
                url=source_url,
                name=name,
                brand=brand,
                store=store,
                color=color,
                fp=_image_fingerprint(raw),
            )
            if hit:
                row, reason = hit
                return {
                    "items": [],
                    "duplicate": True,
                    "reason": _DUP_REASON_KO.get(reason, "이미 옷장에 있어요"),
                    "reasonCode": reason,
                    "matchedId": row["id"],
                    "matchedName": row["name"],
                }
        row = _store_uploaded_item(
            uid,
            raw,
            suffix,
            content_type,
            status,
            source="order" if source_url else "upload",
            name_override=name or None,
            source_url=source_url or None,
            brand=brand or None,
            store=store or None,
            price=price or None,
            material=material or None,
            color_override=color or None,
            extract_hint=extract_hint,
            report=report,
        )
        items = [live_item_payload(row)]
        meta = row.get("metadata") or {}
        timing = dict(meta.get("extraction_timing") or {})
        timing["policy"] = meta.get("extract_policy") or {}
        _record_extraction_timing(uid, "photo", len(items), (time.perf_counter() - t0) * 1000, timing)
        spend_credits(uid, "import_photo", {"items": len(items)})
        return {"items": items, "primary_idx": 0}

    # AI 추출(high)은 100초를 넘을 수 있는데 Render 프록시가 미응답 요청을 끊음 → keep-alive 스트리밍
    return stream_with_keepalive(work)


@app.post("/api/live/import/url")
def live_import_url(body: LiveImportUrl, user: UserContext = Depends(current_user)) -> StreamingResponse:
    require_supabase()
    if not body.url.strip():
        raise HTTPException(status_code=400, detail="상품 주소를 입력해 주세요.")
    url = _normalize_product_url(body.url)
    ensure_credits(user.id, "import_url")
    uid = user.id

    def work(report: Callable[[str], None]) -> dict[str, Any]:
        t0 = time.perf_counter()
        report("fetch")
        raw, content_type, meta = _fetch_product_meta(url)
        suffix = ".png" if "png" in content_type else ".jpg"
        if body.skip_duplicate:
            # 추출·생성 전에 본다. 여기서 걸리면 돈이 한 푼도 안 든다.
            hit = _match_duplicate(
                _wardrobe_dupe_index(uid),
                url=url,
                name=meta.get("title") or "",
                brand=meta.get("brand") or "",
                store=meta.get("store") or "",
                color=meta.get("color") or "",
                fp=_image_fingerprint(raw),
            )
            if hit:
                row, reason = hit
                print(f"[dupe] skip import ({reason}) — {row['name'][:30]}", flush=True)
                return {
                    "items": [],
                    "duplicate": True,
                    "reason": _DUP_REASON_KO.get(reason, "이미 옷장에 있어요"),
                    "reasonCode": reason,
                    "matchedId": row["id"],
                    "matchedName": row["name"],
                }
        row = _store_uploaded_item(
            uid,
            raw,
            suffix,
            content_type,
            body.status,
            source="url",
            name_override=meta.get("title") or None,
            source_url=url,
            brand=meta.get("brand") or None,
            store=meta.get("store") or None,
            price=meta.get("price") or None,
            material=meta.get("material") or None,
            color_override=meta.get("color") or None,
            extract_hint=body.extract_hint,
            report=report,
        )
        items = [live_item_payload(row)]
        item_meta = row.get("metadata") or {}
        timing = dict(item_meta.get("extraction_timing") or {})
        timing["policy"] = item_meta.get("extract_policy") or {}
        _record_extraction_timing(uid, "url", len(items), (time.perf_counter() - t0) * 1000, timing)
        spend_credits(uid, "import_url", {"items": len(items)})
        return {"items": items, "primary_idx": 0}

    return stream_with_keepalive(work)


@app.get("/api/live/orders/extension.zip")
def live_orders_extension_zip(user: UserContext = Depends(current_user)) -> Response:
    """구매내역 연결용 크롬 확장 폴더를 zip으로 내려준다. 설치 안내 문구 대신 버튼이 이 파일을 저장한다."""
    root = os.path.abspath(
        os.path.join(os.path.dirname(__file__), "..", "..", "extensions", "lookbox-orders")
    )
    if not os.path.isdir(root):
        raise HTTPException(status_code=404, detail="연결 파일이 없어요.")
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for dirpath, _dirnames, filenames in os.walk(root):
            for name in filenames:
                if name.startswith("."):
                    continue
                full = os.path.join(dirpath, name)
                rel = os.path.relpath(full, root)
                zf.write(full, os.path.join("RealCloset 구매내역", rel))
    return Response(
        content=buf.getvalue(),
        media_type="application/zip",
        headers={"Content-Disposition": 'attachment; filename="RealCloset-orders.zip"'},
    )


@app.post("/api/live/orders/collect")
def live_orders_collect(
    body: LiveOrderCollect, request: Request, user: UserContext = Depends(current_user)
) -> StreamingResponse:
    """이 컴퓨터에서 쇼핑몰 화면을 모달에 그린다. Render에서는 막는다."""
    host = (request.client.host if request.client else "") or ""
    if host not in ("127.0.0.1", "::1"):
        raise HTTPException(
            status_code=403,
            detail="이 컴퓨터에서 실행 중인 RealCloset에서만 쇼핑몰 창을 열 수 있어요.",
        )
    platform = re.sub(r"[^a-z0-9]", "", (body.platform or "musinsa").lower()) or "musinsa"
    view_w = max(280, min(720, int(body.width or 384)))
    view_h = max(320, min(960, int(body.height or 520)))
    collector = os.path.abspath(
        os.path.join(os.path.dirname(__file__), "..", "..", "tools", "order-collector")
    )
    script = os.path.join(collector, "collect.mjs")
    playwright = os.path.join(collector, "node_modules", "playwright")

    def work(report: Callable[[str], None]) -> dict[str, Any]:
        report("open")
        if not os.path.isfile(script):
            raise HTTPException(status_code=422, detail="NEED_SETUP")
        if not os.path.isdir(playwright):
            raise HTTPException(status_code=422, detail="NEED_SETUP")
        prev = _order_proc.pop(user.id, None)
        if prev and prev.poll() is None:
            prev.kill()
        try:
            proc = subprocess.Popen(
                [
                    "node",
                    script,
                    "--stdout",
                    "--embed",
                    f"--platform={platform}",
                    f"--width={view_w}",
                    f"--height={view_h}",
                    "--login-wait=180000",
                ],
                cwd=collector,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                bufsize=1,
            )
        except FileNotFoundError as exc:
            raise HTTPException(status_code=422, detail="NEED_SETUP") from exc
        _order_proc[user.id] = proc
        err_chunks: list[str] = []
        deadline = time.time() + 210
        try:
            assert proc.stderr is not None
            while True:
                if time.time() > deadline:
                    proc.kill()
                    raise subprocess.TimeoutExpired(proc.args, 210)
                line = proc.stderr.readline()
                if line:
                    if line.startswith("EMBED "):
                        origin = line.strip().split(" ", 1)[-1].strip()
                        if origin.startswith("http://127.0.0.1:"):
                            report({"_embed": {"origin": origin}})
                        continue
                    if line.startswith("VIEW "):
                        continue
                    err_chunks.append(line)
                    if line.startswith("ITEM "):
                        try:
                            item = json.loads(line.strip().split(" ", 1)[-1])
                        except json.JSONDecodeError:
                            continue
                        if isinstance(item, dict) and item.get("url"):
                            report({"_order": item})
                        continue
                    if line.startswith("STEP "):
                        key = line.strip().split(" ", 1)[-1]
                        if key in ("open", "need_login", "orders_ready", "collect"):
                            report(key)
                    continue
                if proc.poll() is not None:
                    break
                time.sleep(0.05)
            leftover = proc.stderr.read()
            if leftover:
                err_chunks.append(leftover)
                for extra in leftover.splitlines():
                    if extra.startswith("VIEW "):
                        continue
                    if extra.startswith("ITEM "):
                        try:
                            item = json.loads(extra.strip().split(" ", 1)[-1])
                        except json.JSONDecodeError:
                            continue
                        if isinstance(item, dict) and item.get("url"):
                            report({"_order": item})
                    elif extra.startswith("STEP "):
                        key = extra.strip().split(" ", 1)[-1]
                        if key in ("open", "need_login", "orders_ready", "collect"):
                            report(key)
            stdout = proc.stdout.read() if proc.stdout else ""
        except subprocess.TimeoutExpired as exc:
            raise HTTPException(
                status_code=422,
                detail="시간이 너무 오래 걸렸어요. 화면에서 로그인한 뒤 다시 눌러 주세요.",
            ) from exc
        finally:
            held = _order_proc.get(user.id)
            if held is proc:
                _order_proc.pop(user.id, None)
        stderr = "".join(err_chunks)
        if proc.returncode == 2:
            raise HTTPException(status_code=422, detail="NEED_LOGIN")
        if proc.returncode != 0:
            print(f"[orders] collect failed: {stderr[-500:]}", flush=True)
            raise HTTPException(status_code=422, detail="주문 내역을 읽지 못했어요.")
        try:
            data = json.loads(stdout or "{}")
        except json.JSONDecodeError as exc:
            raise HTTPException(status_code=422, detail="주문 내역을 읽지 못했어요.") from exc
        items = data.get("items") if isinstance(data, dict) else []
        return {"items": items or []}

    return stream_with_keepalive(work)


def _order_local_only(request: Request) -> None:
    host = (request.client.host if request.client else "") or ""
    if host not in ("127.0.0.1", "::1"):
        raise HTTPException(status_code=403, detail="이 컴퓨터에서만 쓸 수 있어요.")


@app.post("/api/live/orders/input")
def live_orders_input(
    body: LiveOrderInput, request: Request, user: UserContext = Depends(current_user)
) -> dict[str, bool]:
    _order_local_only(request)
    proc = _order_proc.get(user.id)
    if not proc or proc.poll() is not None or not proc.stdin:
        raise HTTPException(status_code=404, detail="쇼핑몰 창이 없어요.")
    payload = {k: v for k, v in body.model_dump().items() if v is not None}
    try:
        proc.stdin.write(json.dumps(payload, ensure_ascii=False) + "\n")
        proc.stdin.flush()
    except BrokenPipeError as exc:
        raise HTTPException(status_code=404, detail="쇼핑몰 창이 없어요.") from exc
    return {"ok": True}


@app.post("/api/live/orders/cancel")
def live_orders_cancel(
    request: Request, user: UserContext = Depends(current_user)
) -> dict[str, bool]:
    _order_local_only(request)
    proc = _order_proc.pop(user.id, None)
    if proc and proc.poll() is None:
        try:
            if proc.stdin:
                proc.stdin.write(json.dumps({"t": "close"}) + "\n")
                proc.stdin.flush()
        except Exception:
            pass
        proc.kill()
    return {"ok": True}


def _filled_daily_looks_today(user_id: str) -> int:
    """오늘 날짜(KST) 데일리 코디 중 착장 URL이 있는 개수.

    LOOK_TEST_LIMIT는 요청 단위가 아니다. 프론트가 lookImg 없는 카드만 다시 보내면
    요청마다 have=0이 되어 장이 더 만들어졌다.
    """
    rows = (
        supabase_admin.table("outfits")
        .select("look_image_url,type,metadata,created_at")
        .eq("user_id", user_id)
        .eq("type", "daily")
        .execute()
        .data
        or []
    )
    today = datetime.now(timezone(timedelta(hours=9))).date().isoformat()
    return sum(1 for r in rows if r.get("look_image_url") and _outfit_for_date(r) == today)


def _apply_model_looks(
    user_id: str,
    outfits: list[dict[str, Any]],
    by_id: dict[str, Any],
    gender: str | None = None,
    report: Callable[[Any], None] | None = None,
    reference_png: bytes | None = None,
    personal: bool = False,
    height: str | None = None,
    weight: str | None = None,
    explicit: bool = False,
) -> None:
    """코디 목록에 성별별 스냅 구도로 착장 이미지를 채운다.

    한 장씩 만들고 끝나는 즉시 persist·report 한다. 4장 병렬은 레이트리밋에
    걸려 첫 장이 더 늦었다. 전부 끝날 때까지 응답을 붙잡으면 Render가 ~100초에
    끊어서, 서버엔 착장이 있는데 화면은 옷 컷아웃만 남았다.
    """
    if not outfits:
        return
    # 비용·품질 확인 중에는 어떤 호출 경로로 들어와도 왼쪽 첫 카드 한 장만 만든다.
    targets = [o for o in outfits if not o.get("lookImg")][:1]
    if not targets:
        return
    claimed = LOOK_TEST_LIMIT > 0 and not explicit
    if claimed:
        with _LOOK_FILLING_LOCK:
            if user_id in _LOOK_FILLING:
                print("[model-look] LOOK_TEST_LIMIT skip — already filling", flush=True)
                return
            _LOOK_FILLING.add(user_id)

    def persist(outfit: dict[str, Any], url: str) -> None:
        outfit["lookImg"] = url
        spend_credits(user_id, "model_look", {"outfit": (outfit.get("label") or "")[:40]})
        oid = outfit.get("id")
        if oid and not str(oid).startswith("live-"):
            try:
                supabase_admin.table("outfits").update(
                    {"look_image_url": url}
                ).eq("id", oid).eq("user_id", user_id).execute()
            except Exception as exc:  # noqa: BLE001
                print(f"[model-look] persist skip: {exc}", flush=True)
        if report:
            report({"_look": {"id": oid, "lookImg": url}})

    def one(outfit: dict[str, Any]) -> tuple[dict[str, Any], str | None]:
        members = [by_id[i] for i in outfit["itemIds"] if i in by_id]
        wish_raw = outfit.get("wish")
        wish = _clean_wish(wish_raw) if wish_raw else None
        if wish and wish.get("storage_path"):
            members.append({
                "id": f"wish-{outfit.get('id') or 'x'}",
                "name": wish.get("name") or "",
                "category": wish.get("category") or "",
                "color": wish.get("color") or "",
                "storage_path": wish["storage_path"],
            })
        if not members:
            if explicit:
                raise ValueError("옷장 상품 정보를 찾지 못했어요. 상품을 확인한 뒤 다시 시도해 주세요.")
            return outfit, None
        oid = outfit.get("id")

        def stage(key: str) -> None:
            if report:
                report({"_look": {"id": oid, "stage": key}})

        return outfit, generate_model_look_image(
            user_id, outfit["itemIds"], members, gender,
            reference_png=reference_png, wish=_clean_wish(outfit.get("wish")),
            mood=outfit.get("mood") or "",
            occasion="daily outfit",
            styles=outfit.get("styles") or [],
            user_request=outfit.get("label") or "",
            stage=stage, explicit=explicit,
            personal=personal, height=height, weight=weight,
        )

    t0 = time.perf_counter()
    try:
        if claimed:
            have = max(_filled_daily_looks_today(user_id), sum(1 for o in outfits if o.get("lookImg")))
            if have >= LOOK_TEST_LIMIT:
                return
        remaining = billing_state(user_id)["remaining"]
        need = CREDIT_COSTS["model_look"] * len(targets)
        if remaining < need:
            print(f"[billing] model_look remaining={remaining} need={need} — still filling all", flush=True)
        if report:
            report("look")
        for outfit in targets:
            try:
                if report:
                    report({"_look": {"id": outfit.get("id"), "stage": "queued"}})
                outfit, url = one(outfit)
                if url:
                    persist(outfit, url)
                else:
                    raise HTTPException(status_code=502, detail="착장 이미지 생성에 실패했어요. 잠시 후 다시 시도해 주세요.")
            except Exception as exc:  # noqa: BLE001
                print(f"[model-look] sequential skip: {type(exc).__name__} http={getattr(exc, 'status_code', None)}", flush=True)
                if report and not explicit:
                    message = exc.detail if isinstance(exc, HTTPException) and exc.status_code == 503 else "AI 착장 이미지를 만들지 못했어요."
                    report({"_look": {"id": outfit.get("id"), "error": message}})
                if explicit:
                    if isinstance(exc, HTTPException):
                        raise
                    raise HTTPException(status_code=500, detail="AI 착장 이미지 생성에 실패했어요. 잠시 후 다시 시도해 주세요.") from exc
    finally:
        if claimed:
            with _LOOK_FILLING_LOCK:
                _LOOK_FILLING.discard(user_id)
    ms = int((time.perf_counter() - t0) * 1000)
    done = sum(1 for o in targets if o.get("lookImg"))
    print(
        f"[timing] model-looks n={len(targets)} filled={done} duration_ms={ms} ({ms / 1000:.1f}s)",
        flush=True,
    )


def generate_wish_product_image(
    user_id: str,
    wish: dict[str, Any],
    mates: list[dict[str, Any]],
    profile: dict[str, Any] | None,
    styles: list[str] | None,
    mood: str,
) -> bytes | None:
    """옷장에 없는 제안 아이템의 단일 상품컷을 그린다."""
    if AI_TEST_MODE:
        return None
    name = str(wish.get("name") or "패션 아이템").strip()
    color = str(wish.get("color") or "").strip()
    cat = _category_display(wish.get("category"))
    category = _category_key(wish.get("category"))
    if flux_looks.configured():
        light = worn_product.light_fabric(wish)
        try:
            result = call_ai(
                user_id, "wish_product_image", flux_looks.generate_wish, name, color, cat, light,
                provider="bfl", metadata={"model": flux_looks.MODEL, "category": cat, "size": "1024x1024"},
            )
            with Image.open(io.BytesIO(result.png)) as image:
                cut = _finish_worn_product(image, {**wish, "category": category})
            # 배경을 분리할 수 없는 컷은 저장하지 않는다. 실패 시 유료 재호출도 하지 않는다.
            return normalize_product_canvas(cut, category) if cut else None
        except Exception as exc:  # noqa: BLE001
            print(f"[wish-product] FLUX failed: {type(exc).__name__}", flush=True)
            return None
    if not openai_client:
        return None
    prompt = (
        f"Single isolated product cut: {color} {name} ({cat}). "
        "Show one complete item, centered, with a transparent background. "
        "No person, mannequin, props, floor, text, logo, or second item."
    )
    model = OPENAI_IMAGE_MODEL
    quality = OPENAI_IMAGE_QUALITY_WISH
    t0 = time.perf_counter()
    try:
        kwargs: dict[str, Any] = {
            "model": model,
            "prompt": prompt,
            "size": "1024x1024",
            "quality": quality,
        }
        if _supports_transparent(model):
            kwargs["background"] = "transparent"
        result = call_ai(user_id, "wish_product_image", openai_client.with_options(timeout=OPENAI_IMAGE_TIMEOUT).images.generate, metadata={"name": name[:40], "category": cat}, **kwargs)
        out = base64.b64decode(result.data[0].b64_json)
        out = finalize_cutout(
            out,
            already_transparent=_supports_transparent(model),
            category=wish.get("category"),
        )
        ms = int((time.perf_counter() - t0) * 1000)
        print(f"[wish-product] ok name={name[:30]!r} duration_ms={ms}", flush=True)
        return out
    except Exception as exc:  # noqa: BLE001
        ms = int((time.perf_counter() - t0) * 1000)
        print(f"[wish-product] fail after {ms}ms: {exc}", flush=True)
        return None


def _wish_live_item(wish_id: str, wish: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": wish_id,
        "serverId": None,
        "name": wish["name"],
        "category": _category_display(wish["category"]),
        "color": wish.get("color") or "",
        "img": wish.get("image_url") or None,
        "thumb": wish.get("thumb_url") or None,
        "status": "wish",
        "wish": True,
        "reason": wish.get("reason") or "",
        "seasons": [],
    }


def _recent_daily_exclusions(user_id: str, for_date: str | None) -> list[list[str]]:
    """오늘 요청 전에 최근 7일 데일리 코디 골격을 제외 대상으로 돌려준다."""
    today = (for_date or "")[:10]
    try:
        cutoff = (datetime.fromisoformat(today).date() - timedelta(days=7)).isoformat()
    except ValueError:
        cutoff = ""
    try:
        rows = (
            supabase_admin.table("outfits")
            .select("item_ids,metadata,created_at")
            .eq("user_id", user_id)
            .eq("type", "daily")
            .order("created_at", desc=True)
            .limit(40)
            .execute()
            .data
            or []
        )
    except Exception as exc:  # noqa: BLE001
        print(f"[coordinate] recent daily read skip: {exc}", flush=True)
        return []
    out: list[list[str]] = []
    for row in rows:
        meta = row.get("metadata") or {}
        day = str(meta.get("for_date") or row.get("created_at") or "")[:10]
        if not day or day == today or (cutoff and day < cutoff):
            continue
        ids = [str(item_id) for item_id in (row.get("item_ids") or []) if item_id]
        if ids:
            out.append(ids)
        if len(out) >= 28:
            break
    return out


def _recent_daily_feedback(user_id: str) -> list[dict[str, Any]]:
    """계정에 저장된 최근 추천 평가 40개를 다음 조합 후보의 취향 점수에 쓴다."""
    try:
        res = supabase_admin.auth.admin.get_user_by_id(user_id)
        user = getattr(res, "user", None) or res
        rows = list((getattr(user, "user_metadata", None) or {}).get("style_feedback") or [])
    except Exception as exc:  # noqa: BLE001
        print(f"[coordinate] feedback read skip: {exc}", flush=True)
        return []
    out: list[dict[str, Any]] = []
    for row in rows:
        vote = row.get("feedback")
        ids = [str(item_id) for item_id in (row.get("item_ids") or []) if item_id]
        if vote in (-1, 1) and ids:
            out.append({
                "feedback": vote,
                "item_ids": ids,
                "styles": [str(style) for style in (row.get("styles") or []) if style],
            })
        if len(out) >= 40:
            break
    return out


def _recent_daily_wishes(user_id: str, for_date: str | None) -> list[dict[str, Any]]:
    """최근 데일리에서 제안한 외부 아이템을 다시 고르지 않게 한다."""
    today = (for_date or "")[:10]
    try:
        cutoff = (datetime.fromisoformat(today).date() - timedelta(days=7)).isoformat()
    except ValueError:
        cutoff = ""
    try:
        rows = (
            supabase_admin.table("outfits")
            .select("metadata,created_at")
            .eq("user_id", user_id)
            .eq("type", "daily")
            .order("created_at", desc=True)
            .limit(40)
            .execute()
            .data
            or []
        )
    except Exception as exc:  # noqa: BLE001
        print(f"[coordinate] recent wish read skip: {exc}", flush=True)
        return []
    out: list[dict[str, Any]] = []
    seen: set[tuple[str, str, str]] = set()
    for row in rows:
        meta = row.get("metadata") or {}
        day = str(meta.get("for_date") or row.get("created_at") or "")[:10]
        if not day or day == today or (cutoff and day < cutoff):
            continue
        wish = _clean_wish(meta.get("wish"))
        key = _wish_key(wish) if wish else None
        if wish and key not in seen:
            out.append(wish)
            seen.add(key)
    return out


def _external_coordinate_items(user_id: str, picked: list[dict[str, Any]], profile: dict[str, Any]) -> list[dict[str, Any]]:
    slots = {_garment_slot(row) for row in picked}
    needed = [] if "dress" in slots else [category for category in ("top", "bottom") if category not in slots and not (category == "top" and "outer" in slots) and not (category == "bottom" and "skirt" in slots)]
    if "shoes" not in slots:
        needed.append("shoes")
    suggestions = [dict(item) for item in _WISH_GAP_ITEMS if item["category"] in needed]
    # External suggestions remain outfit metadata; never add them to the user's closet.
    def external_row(wish):
        png = generate_wish_product_image(user_id, wish, picked, profile, None, "")
        if not png:
            raise HTTPException(status_code=502, detail="외부 아이템을 만들지 못했어요. 다시 시도해 주세요.")
        path, url, thumb = save_product_image_set(user_id, png)
        return {**wish, "id": f"external-{uuid.uuid4().hex}", "status": "wish", "image_url": url, "storage_path": path, "metadata": {"thumb_url": thumb}}
    with ThreadPoolExecutor(max_workers=3) as external_pool:
        return list(external_pool.map(external_row, suggestions))


@app.post("/api/live/coordinate")
def live_coordinate(body: LiveCoordinate, user: UserContext = Depends(current_user)):
    t0 = time.perf_counter()

    def work(report) -> dict[str, Any]:
        ensure_credits(user.id, "coordinate")
        owned = (
            supabase_admin.table("wardrobe_items")
            .select("*")
            .eq("user_id", user.id)
            .eq("status", "owned")
            .order("created_at", desc=True)
            .execute()
            .data
            or []
        )
        anchor = None
        if body.anchor_id:
            anchor_rows = (
                supabase_admin.table("wardrobe_items")
                .select("*")
                .eq("id", body.anchor_id)
                .eq("user_id", user.id)
                .limit(1)
                .execute()
                .data
                or []
            )
            anchor = anchor_rows[0] if anchor_rows else None
        pool = [anchor, *owned] if anchor else owned[:]
        pool = [row for row in pool if row]
        if len(pool) < 2 and not body.external_only:
            raise HTTPException(status_code=400, detail="코디를 만들려면 옷장에 옷이 2개 이상 필요해요.")
        profile = {
            "personal_color": body.personal_color,
            "fit": body.fit,
            "palettes": body.palettes,
            "gender": body.gender,
            "age": body.age,
            "height": body.height,
            "weight": body.weight,
            "weather": body.weather,
        }
        max_combos = min(max(body.max_combos, 1), 10)
        wish_combos = max(0, min(int(body.wish_combos or 0), max_combos))
        by_id = {row["id"]: row for row in pool}
        _validate_picked_outfit(body.include_item_ids, by_id)
        external_ids: set[str] = set()
        if body.external_only:
            if not body.include_item_ids:
                raise HTTPException(status_code=400, detail="함께 코디할 아이템을 골라 주세요.")
            pool = [by_id[item_id] for item_id in dict.fromkeys(body.include_item_ids)]
            external = _external_coordinate_items(user.id, pool, profile)
            external_ids = {row["id"] for row in external}
            pool = [*pool, *external]
            by_id = {row["id"]: row for row in pool}
        with ThreadPoolExecutor(max_workers=3) as history_pool:
            exclusions_job = history_pool.submit(_recent_daily_exclusions, user.id, body.for_date)
            feedback_job = history_pool.submit(_recent_daily_feedback, user.id)
            wishes_job = history_pool.submit(_recent_daily_wishes, user.id, body.for_date)
            recent_exclusions = exclusions_job.result()
            feedback = feedback_job.result()
            recent_wishes = wishes_job.result()
        exclusions = [*(body.exclude_item_ids or []), *recent_exclusions]

        outfits: list[dict[str, Any]] = []
        used: dict[str, Any] = {}
        wish_items: list[dict[str, Any]] = []
        wish_jobs: list[tuple[dict[str, Any], dict[str, Any], dict[str, Any], dict[str, Any]]] = []

        def persist_combo(combo: dict[str, Any], idx: int) -> None:
            ids = [item_id for item_id in combo["item_ids"] if item_id in by_id]
            wish = combo.get("wish") if isinstance(combo.get("wish"), dict) else None
            if not _combo_has_top_and_bottom(ids, by_id, wish) or not _combo_has_unique_garment_slots(ids, by_id, wish):
                return
            for item_id in ids:
                used[item_id] = by_id[item_id]
            wish_item = None
            if wish:
                wish_id = f"wish-{uuid.uuid4().hex[:8]}"
                wish_item = _wish_live_item(wish_id, wish)
                wish_items.append(wish_item)
                ids = [*ids, wish_id]
            outfit = {
                "id": None,
                "label": f"추천 코디 {idx + 1}",
                "mood": combo.get("mood") or "",
                "styles": combo.get("styles") or [],
                "itemIds": ids,
                "lookImg": None,
                **({"wish": wish} if wish else {}),
            }
            try:
                row = (
                    supabase_admin.table("outfits")
                    .insert({
                        "user_id": user.id,
                        "label": outfit["label"],
                        "mood": outfit["mood"],
                        "type": "daily",
                        "item_ids": [i for i in outfit["itemIds"] if not str(i).startswith("wish-") and i not in external_ids],
                        "look_image_url": outfit["lookImg"],
                        "metadata": {
                            "styles": outfit["styles"],
                            "studio_items": [{**live_item_payload(by_id[i]), "storage_path": by_id[i].get("storage_path")} for i in ids if i in external_ids],
                            "for_date": body.for_date or None,
                            **({"wish": outfit["wish"]} if outfit.get("wish") else {}),
                        },
                    })
                    .execute()
                    .data[0]
                )
                outfit["id"] = row["id"]
            except Exception as exc:  # noqa: BLE001
                print(f"[coordinate] outfit persist failed: {exc}", flush=True)
                outfit["id"] = f"live-{uuid.uuid4().hex[:8]}"
            if wish_item and outfit.get("id"):
                stable = f"wish-{str(outfit['id'])[:8]}"
                wish_item["id"] = stable
                outfit["itemIds"] = [
                    stable if str(i).startswith("wish-") else i
                    for i in outfit["itemIds"]
                ]
            outfits.append(outfit)
            piece_items = [live_item_payload(used[i]) for i in ids if i in used]
            if wish_item:
                piece_items.append(wish_item)
            report({"_outfit": {"outfit": outfit, "items": piece_items}})
            if wish and wish_item and outfit.get("id"):
                wish_jobs.append((outfit, combo, wish, wish_item))

        # 기본 상품컷은 외부 생성 없이 전부 먼저 보낸다. 마지막 N장만 새 아이템을
        # 포함하며, 이 카드들은 오른쪽부터 실제 이미지 생성 단계를 진행한다.
        combos = recommend_closet(
            pool, anchor, max_combos, body.style,
            exclusions, body.styles or None, profile,
            body.include_item_ids or None, feedback,
        )
        wish_n = 0 if body.external_only else min(wish_combos, max(0, len(combos) - 1) if body.model_look else len(combos))
        used_wishes = {_wish_key(wish) for wish in recent_wishes if _wish_key(wish) != ("", "", "")}
        for offset in range(wish_n):
            combo = combos[len(combos) - wish_n + offset]
            wish = _gap_wish(combo.get("item_ids") or [], by_id, offset, used_wishes)
            used_wishes.add(_wish_key(wish))
            combo["wish"] = wish
            _apply_wish_slot(combo, by_id)
            if not set(body.include_item_ids).issubset(combo.get("item_ids") or []):
                combo.pop("wish", None)
                combo["item_ids"] = list(dict.fromkeys([*(combo.get("item_ids") or []), *body.include_item_ids]))
        for i, combo in enumerate(combos):
            persist_combo(combo, i)
        print(
            f"[coordinate] product-cuts n={len(outfits)} "
            f"first_ms={int((time.perf_counter() - t0) * 1000)}",
            flush=True,
        )

        report({"_step": {"key": "outfits_ready", "count": len(outfits)}})

        if body.model_look:
            ready = [outfit for outfit in outfits if not outfit.get("wish")]
            try:
                reference = _face_image_bytes(body.face_data_url) if body.personal_model_look else None
                if body.personal_model_look and not reference:
                    raise HTTPException(status_code=400, detail="프로필 사진을 먼저 등록해 주세요.")
                _apply_model_looks(
                    user.id, ready, by_id, body.gender, report=report,
                    reference_png=reference, personal=body.personal_model_look,
                    height=body.height, weight=body.weight, explicit=bool(body.include_item_ids),
                )
            except Exception as exc:  # noqa: BLE001
                print(f"[coordinate] model-look failed: {type(exc).__name__} http={getattr(exc, 'status_code', None)}", flush=True)
                if ready:
                    message = exc.detail if isinstance(exc, HTTPException) and exc.status_code in (400, 402, 503) else "AI 착장 이미지를 만들지 못했어요."
                    report({"_look": {"id": ready[0]["id"], "error": message}})

        # 기본 착장을 먼저 만든 뒤 제안 상품컷을 왼쪽 슬롯부터 생성한다.
        for outfit, combo, wish, wish_item in wish_jobs:
            report({"_wish": {"id": outfit["id"], "stage": "draw"}})
            mates = [by_id[i] for i in combo["item_ids"] if i in by_id]
            png = generate_wish_product_image(user.id, wish, mates, profile, None, "")
            if not png:
                report({"_wish": {"id": outfit["id"]}})
                continue
            report({"_wish": {"id": outfit["id"], "stage": "save"}})
            path, url, thumb = save_product_image_set(user.id, png)
            wish["storage_path"] = path
            wish["image_url"] = url
            wish["thumb_url"] = thumb
            wish_item["img"] = url
            wish_item["thumb"] = thumb
            outfit["wish"] = wish
            try:
                current = (
                    supabase_admin.table("outfits")
                    .select("metadata")
                    .eq("id", outfit["id"])
                    .eq("user_id", user.id)
                    .limit(1)
                    .execute()
                    .data
                    or []
                )
                metadata = dict(current[0].get("metadata") or {}) if current else {}
                metadata.update({
                    "styles": outfit["styles"],
                    "for_date": body.for_date or None,
                    "wish": wish,
                })
                supabase_admin.table("outfits").update({
                    "metadata": metadata,
                }).eq("id", outfit["id"]).eq("user_id", user.id).execute()
            except Exception as exc:  # noqa: BLE001
                print(f"[coordinate] wish persist skip: {exc}", flush=True)
            report({"_wish": {"id": outfit["id"], "item": wish_item, "wish": wish}})

        recommend_ms = int((time.perf_counter() - t0) * 1000)
        _record_recommendation_timing(
            user.id, len(pool), len(outfits), recommend_ms,
            {"recommend_ms": recommend_ms, "model_look": int(bool(body.model_look)), "stream": 1},
        )
        if outfits:
            spend_credits(user.id, "coordinate", {"count": len(outfits)})
        return {
            "outfits": outfits,
            "items": [live_item_payload(row) for row in used.values()] + wish_items,
        }

    return stream_with_keepalive(work)



@app.post("/api/live/coordinate/looks")
def live_coordinate_looks(body: LiveLooks, user: UserContext = Depends(current_user)):
    """이미 받아 둔 코디에 착장 이미지만 채운다. 추천을 다시 돌리지 않는다.

    응답이 시작되기 전에 몇 분을 붙잡지 않는다. keepalive 스트림으로 한 장씩 보낸다.
    """
    require_supabase()
    owned = (
        supabase_admin.table("wardrobe_items")
        .select("*")
        .eq("user_id", user.id)
        .eq("status", "owned")
        .execute()
        .data
        or []
    )
    by_id = {row["id"]: row for row in owned}
    if any(str(item_id).startswith("external-") for row in body.outfits for item_id in row.item_ids):
        saved = (supabase_admin.table("outfits").select("metadata").eq("user_id", user.id)
                 .in_("id", [row.id for row in body.outfits]).execute().data or [])
        for row in saved:
            for item in (row.get("metadata") or {}).get("studio_items", []):
                if isinstance(item, dict) and str(item.get("id", "")).startswith("external-"):
                    by_id[item["id"]] = {**item, "image_url": item.get("img"), "metadata": {"thumb_url": item.get("thumb")}}
    outfits = [
        {
            "id": row.id,
            "itemIds": row.item_ids,
            "label": row.label or "",
            "mood": row.mood or "",
            "styles": row.styles or [],
            "lookImg": None,
            "wish": row.wish,
        }
        for row in (body.outfits or [])
        if row.item_ids
    ]

    def work(report) -> dict[str, Any]:
        reference = _face_image_bytes(body.face_data_url) if body.personal_model_look else None
        if body.personal_model_look and not reference:
            raise HTTPException(status_code=400, detail="프로필 사진을 먼저 등록해 주세요.")
        _apply_model_looks(
            user.id, outfits, by_id, body.gender, report=report,
            reference_png=reference, personal=body.personal_model_look,
            height=body.height, weight=body.weight, explicit=body.explicit,
        )
        return {"outfits": [{"id": o["id"], "lookImg": o.get("lookImg")} for o in outfits]}

    return stream_with_keepalive(work)


def _outfit_for_date(row: dict[str, Any]) -> str | None:
    """데일리 코디의 날짜 키(YYYY-MM-DD). metadata.for_date가 없으면 생성일로 보정한다."""
    meta = row.get("metadata") or {}
    fd = meta.get("for_date")
    if fd:
        return str(fd)[:10]
    if row.get("type") == "daily":
        created = str(row.get("created_at") or "")
        if len(created) >= 10:
            return created[:10]
    return None


@app.post("/api/live/outfits/daily/reset")
def live_reset_daily(body: LiveDailyReset, user: UserContext = Depends(current_user)) -> dict[str, Any]:
    """오늘 받은 데일리 코디를 지운다. 화면의 id와 날짜 둘 다 본다. 저장한 것도 오늘 것이면 지운다."""
    require_supabase()
    day = (body.for_date or "").strip()[:10]
    want = {str(i) for i in (body.ids or []) if i}
    if len(day) != 10 and not want:
        raise HTTPException(status_code=400, detail="날짜가 필요해요.")
    rows = (
        supabase_admin.table("outfits")
        .select("id,type,saved,metadata,created_at")
        .eq("user_id", user.id)
        .eq("type", "daily")
        .execute()
        .data
        or []
    )
    ids = []
    for r in rows:
        rid = r.get("id")
        if not rid:
            continue
        if str(rid) in want or (day and _outfit_for_date(r) == day):
            ids.append(rid)
    deleted = 0
    if ids:
        supabase_admin.table("outfits").delete().eq("user_id", user.id).in_("id", ids).execute()
        deleted = len(ids)
    return {"deleted": deleted}


def _wardrobe_rows_by_ids(user_id: str, item_ids: list[str]) -> list[dict[str, Any]]:
    """IN 목록이 길면 PostgREST가 끊긴다. 80개씩 나눠 읽는다."""
    out: list[dict[str, Any]] = []
    cols = "id,name,category,color,image_url,storage_path,status,note,created_at,updated_at,metadata"
    for i in range(0, len(item_ids), 80):
        chunk = item_ids[i:i + 80]
        out.extend(
            supabase_admin.table("wardrobe_items")
            .select(cols)
            .eq("user_id", user_id)
            .in_("id", chunk)
            .neq("status", "deleted")
            .execute()
            .data
            or []
        )
    return out


@app.get("/api/live/outfits")
def live_list_outfits(
    user: UserContext = Depends(current_user),
    saved: bool | None = Query(None),
) -> dict[str, Any]:
    """저장한 코디(룩북)와 최근 생성된 코디를 아이템까지 함께 돌려준다.

    기기를 옮기거나 다시 로그인해도 룩북과 날짜별 코디가 그대로 보이려면 이게 필요하다.
    프론트는 localStorage 캐시로 먼저 그리고, 여기 응답으로 덮어쓴다.
    saved=1이면 룩북만 — 오늘 코디 전체보다 훨씬 짧다.
    """
    require_supabase()
    q = (
        supabase_admin.table("outfits")
        .select("id,label,mood,item_ids,look_image_url,saved,worn_at,type,created_at,metadata")
        .eq("user_id", user.id)
    )
    if saved:
        q = q.eq("saved", True)
    rows = (
        q.order("created_at", desc=True)
        .limit(200)
        .execute()
        .data
        or []
    )
    if saved:
        # 룩북 카드는 착장 사진만 있으면 된다. 옷장 아이템을 다시 읽으면
        # 첫 페인트가 옷장보다 느려진다.
        return _lookbook_list_payload(user.id, rows)
    item_ids = sorted({i for r in rows for i in (r.get("item_ids") or [])})
    items = _wardrobe_rows_by_ids(user.id, item_ids) if item_ids else []
    return _outfits_with_items(rows, items)


def _outfit_row_payload(
    r: dict[str, Any], ids: list[str], wish: dict[str, Any] | None
) -> dict[str, Any]:
    meta = r.get("metadata") or {}
    return {
        "id": r["id"],
        "label": r.get("label") or "코디",
        "mood": r.get("mood") or "",
        "styles": meta.get("styles") or [],
        "feedback": meta.get("feedback") if meta.get("feedback") in (-1, 1) else 0,
        "itemIds": list(dict.fromkeys([*ids, *[item["id"] for item in meta.get("studio_items", []) if isinstance(item, dict) and item.get("id")]])),
        "lookImg": r.get("look_image_url"),
        "wish": wish,
        "saved": bool(r.get("saved")),
        "wornAt": r.get("worn_at"),
        "forDate": _outfit_for_date(r),
        "manual": r.get("type") == "manual",
        "createdAt": r.get("created_at"),
    }


def _outfits_with_items(rows: list[dict[str, Any]], items: list[dict[str, Any]]) -> dict[str, Any]:
    alive = {i["id"] for i in items}
    out: list[dict[str, Any]] = []
    wish_items: list[dict[str, Any]] = []
    for r in rows:
        studio = [item for item in (r.get("metadata") or {}).get("studio_items", []) if isinstance(item, dict) and item.get("id")]
        wish_items.extend(studio)
        ids = list(dict.fromkeys([*[i for i in (r.get("item_ids") or []) if i in alive], *[item["id"] for item in studio]]))
        wish = _clean_wish((r.get("metadata") or {}).get("wish"))
        if wish:
            wish_id = f"wish-{r['id'][:8]}"
            wish_items.append(_wish_live_item(wish_id, wish))
            ids = [*ids, wish_id]
        if len(ids) < 2:
            continue
        out.append(_outfit_row_payload(r, ids, wish))
    return {"outfits": out, "items": [live_item_payload(i) for i in items] + wish_items}


def _lookbook_list_payload(user_id: str, rows: list[dict[str, Any]]) -> dict[str, Any]:
    """저장된 코디만. 착장이 있으면 옷장 join을 생략한다."""
    need_ids: list[str] = []
    ready: list[tuple[dict[str, Any], list[str], dict[str, Any] | None]] = []
    pending: list[dict[str, Any]] = []
    for r in rows:
        ids = list(r.get("item_ids") or [])
        wish = _clean_wish((r.get("metadata") or {}).get("wish"))
        if wish:
            ids = [*ids, f"wish-{r['id'][:8]}"]
        if r.get("look_image_url"):
            if len(ids) < 1:
                continue
            ready.append((r, ids, wish))
            continue
        need_ids.extend(r.get("item_ids") or [])
        pending.append(r)
    extra = _outfits_with_items(pending, _wardrobe_rows_by_ids(user_id, sorted(set(need_ids))) if need_ids else [])
    out = [_outfit_row_payload(r, ids, wish) for r, ids, wish in ready]
    out.extend(extra["outfits"])
    studio_items = [it for row in rows for it in (row.get("metadata") or {}).get("studio_items", []) if isinstance(it, dict) and it.get("id")]
    return {"outfits": out, "items": extra["items"] + studio_items}


class LiveOutfitState(BaseModel):
    saved: bool | None = None
    worn: bool | None = None
    label: str | None = None
    feedback: int | None = None


@app.post("/api/live/outfits/{outfit_id}/state")
def live_outfit_state(
    outfit_id: str, body: LiveOutfitState, user: UserContext = Depends(current_user)
) -> dict[str, Any]:
    """룩북 저장 여부·착용 기록·이름. 기기와 무관하게 남아야 하는 값이라 서버에 쓴다."""
    require_supabase()
    patch: dict[str, Any] = {}
    if body.saved is not None:
        patch["saved"] = body.saved
    if body.worn is not None:
        patch["worn_at"] = now_iso() if body.worn else None
    if body.label is not None:
        name = str(body.label).strip()[:40]
        if name:
            patch["label"] = name
    if body.feedback is not None:
        if body.feedback not in (-1, 0, 1):
            raise HTTPException(status_code=422, detail="코디 평가는 좋아요 또는 별로예요만 저장할 수 있어요.")
        current = (
            supabase_admin.table("outfits")
            .select("metadata,item_ids,type")
            .eq("id", outfit_id)
            .eq("user_id", user.id)
            .limit(1)
            .execute()
            .data
            or []
        )
        if not current:
            raise HTTPException(status_code=404, detail="그 코디를 찾지 못했어요. 목록을 새로고침해 주세요.")
        row = current[0]
        if row.get("type") != "daily":
            raise HTTPException(status_code=400, detail="추천 코디만 평가할 수 있어요.")
        metadata = dict(row.get("metadata") or {})
        if body.feedback:
            metadata["feedback"] = body.feedback
        else:
            metadata.pop("feedback", None)
        patch["metadata"] = metadata
    if not patch:
        return {"ok": True}
    updated = (
        supabase_admin.table("outfits")
        .update(patch)
        .eq("id", outfit_id)
        .eq("user_id", user.id)
        .execute()
        .data
        or []
    )
    if not updated:
        raise HTTPException(status_code=404, detail="그 코디를 찾지 못했어요. 목록을 새로고침해 주세요.")
    if body.feedback is not None:
        try:
            _record_style_feedback(
                user.id,
                outfit_id,
                body.feedback,
                current[0].get("item_ids") or [],
                metadata.get("styles") or [],
            )
        except Exception as exc:  # noqa: BLE001
            print(f"[coordinate] feedback account history write failed: {exc}", flush=True)
            raise HTTPException(status_code=500, detail="평가를 저장하지 못했어요. 다시 시도해 주세요.") from exc
    return {"ok": True}


class LiveManualOutfit(BaseModel):
    label: str
    item_ids: list[str]


@app.post("/api/live/outfits/manual")
def live_create_manual_outfit(
    body: LiveManualOutfit, user: UserContext = Depends(current_user)
) -> dict[str, Any]:
    """직접 만든 코디도 서버에 남긴다 — 룩북에 담기는 값이라 기기를 넘어가야 한다."""
    require_supabase()
    ids = [i for i in (body.item_ids or []) if i][:6]
    if len(ids) < 2:
        raise HTTPException(status_code=400, detail="옷을 2개 이상 골라 주세요.")
    row = (
        supabase_admin.table("outfits")
        .insert({
            "user_id": user.id,
            "label": (body.label or "").strip() or "직접 만든 코디",
            "mood": "직접 만든 코디",
            "type": "manual",
            "item_ids": ids,
            "saved": True,
            "metadata": {"styles": []},
        })
        .execute()
        .data[0]
    )
    return {"id": row["id"]}


@app.post("/api/live/items/status")
def live_items_status(body: LiveStatus, user: UserContext = Depends(current_user)) -> dict[str, Any]:
    if not body.ids:
        return {"items": []}
    target = LIVE_STATUS_MAP.get(body.status, "owned")
    (
        supabase_admin.table("wardrobe_items")
        .update({"status": target})
        .in_("id", body.ids)
        .eq("user_id", user.id)
        .execute()
    )
    if target == "deleted":
        return {"items": []}
    rows = (
        supabase_admin.table("wardrobe_items")
        .select("*")
        .in_("id", body.ids)
        .eq("user_id", user.id)
        .execute()
        .data
        or []
    )
    return {"items": [live_item_payload(row) for row in rows]}


# ─────────────────────────────────────────────────────────────────────────────
# 로컬 개발용 옷장 시드 — .env의 DEV_SEED_SOURCE_USER가 있을 때만 열린다.
# 로컬은 접속할 때마다 새 익명 유저라 옷장이 비어 있어서, 기준 계정의 owned 아이템을
# 현재 유저 밑으로 복제해 실제 옷장처럼 쓴다(조합 추천·수정·삭제 모두 동작).
# 이 블록과 frontend/src/dev/ 폴더만 지우면 흔적 없이 제거된다.
# ─────────────────────────────────────────────────────────────────────────────
DEV_SEED_SOURCE_USER = os.environ.get("DEV_SEED_SOURCE_USER", "").strip()
_DEV_SEED_COLUMNS = ("name", "category", "color", "image_url", "storage_path", "source", "status", "note", "metadata")


def _dev_seed_source(user: UserContext) -> str:
    if not DEV_SEED_SOURCE_USER:
        raise HTTPException(status_code=404, detail="dev_seed_disabled")
    # 기준 계정 본인이면 원본을 건드릴 수 있으므로 무조건 막는다.
    if user.id == DEV_SEED_SOURCE_USER:
        raise HTTPException(status_code=400, detail="source_account_protected")
    require_supabase()
    return DEV_SEED_SOURCE_USER


@app.post("/api/live/dev/wardrobe/seed")
def dev_seed_wardrobe(user: UserContext = Depends(current_user)) -> dict[str, Any]:
    source = _dev_seed_source(user)
    rows = (
        supabase_admin.table("wardrobe_items")
        .select(",".join(_DEV_SEED_COLUMNS))
        .eq("user_id", source)
        .eq("status", "owned")
        .execute()
        .data
        or []
    )
    supabase_admin.table("wardrobe_items").delete().eq("user_id", user.id).execute()
    # 익명 세션이 바뀔 때마다 복제본이 쌓이지 않도록 지난 세션의 시드도 함께 걷어낸다.
    supabase_admin.table("wardrobe_items").delete().contains(
        "metadata", {"dev_seed": True}
    ).neq("user_id", source).execute()
    if not rows:
        return {"seeded": 0}
    # image_url/storage_path는 그대로 재사용한다. 버킷이 퍼블릭이고, 아이템 삭제가
    # status만 바꾸므로 복제본을 지워도 원본 이미지에는 영향이 없다.
    payload = [
        {
            **{col: row.get(col) for col in _DEV_SEED_COLUMNS},
            "user_id": user.id,
            "metadata": {**(row.get("metadata") or {}), "dev_seed": True},
        }
        for row in rows
    ]
    supabase_admin.table("wardrobe_items").insert(payload).execute()
    return {"seeded": len(payload)}


@app.post("/api/live/dev/wardrobe/clear")
def dev_clear_wardrobe(user: UserContext = Depends(current_user)) -> dict[str, Any]:
    _dev_seed_source(user)
    removed = supabase_admin.table("wardrobe_items").delete().eq("user_id", user.id).execute().data or []
    return {"cleared": len(removed)}


if os.environ.get('STYLE_STUDIO_LOCAL') == '1':
    import sys
    from .closet_jobs import install as install_closet_jobs
    closet_job_store = install_closet_jobs(app, sys.modules[__name__])
