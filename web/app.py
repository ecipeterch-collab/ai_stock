from __future__ import annotations

import logging
import socket
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import Depends, FastAPI, Request
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.base import BaseHTTPMiddleware

try:
    from config import config as _web_cfg

    web_port = getattr(_web_cfg, "web_port", 8081)
    web_tunnel_enabled = getattr(_web_cfg, "web_tunnel_enabled", True)
    web_tunnel_provider = getattr(_web_cfg, "web_tunnel_provider", "cloudflared")
    web_public_url = getattr(_web_cfg, "web_public_url", "")
    web_tunnel_name = getattr(_web_cfg, "web_tunnel_name", "")
except ImportError:
    web_port = 8081
    web_tunnel_enabled = True
    web_tunnel_provider = "cloudflared"
    web_public_url = ""
    web_tunnel_name = ""
from trading.dashboard_data import build_dashboard_snapshot
from trading.account_pnl import build_account_summary, format_account_summary_text
from trading.journal_stats import build_daily_summary, build_journal_stats
from pydantic import BaseModel, Field

from web.auth import LoginRequest, TokenResponse, authenticate_user, require_user
from web.commands import get_command_menu, run_command
from web.futures import (
    build_futures_chart,
    build_futures_snapshot,
    request_flatten,
    set_paused,
)
from web.tunnel import get_external_url, start_web_tunnel, stop_web_tunnel

logger = logging.getLogger(__name__)
STATIC_DIR = Path(__file__).resolve().parent / "static"


class DropUnauthDashboardAccessFilter(logging.Filter):
    """로그인 전 차트 폴링이 남기는 GET /api/dashboard 401 액세스 로그를 숨긴다."""

    def filter(self, record: logging.LogRecord) -> bool:
        msg = record.getMessage()
        return not ("GET /api/dashboard" in msg and "401" in msg)


def install_access_log_filters() -> None:
    access = logging.getLogger("uvicorn.access")
    if not any(isinstance(f, DropUnauthDashboardAccessFilter) for f in access.filters):
        access.addFilter(DropUnauthDashboardAccessFilter())


@asynccontextmanager
async def lifespan(app: FastAPI):
    # 대시보드·명령용 봇. 자동매매 루프는 ai-stock-bot 만 기동한다.
    from web.commands import _get_bot

    _get_bot()
    install_access_log_filters()

    if web_tunnel_enabled:
        def on_url(url: str) -> None:
            print("=" * 50)
            print(f"외부 접속: {url}")
            print("웹 로그인: config/local_secrets.py 의 web_username / web_password")
            print("=" * 50)

        start_web_tunnel(
            int(web_port),
            provider=web_tunnel_provider,
            on_url=on_url,
        )
    yield
    stop_web_tunnel()


app = FastAPI(title="AI Stock Dashboard", docs_url=None, redoc_url=None, lifespan=lifespan)


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        response.headers["Permissions-Policy"] = "geolocation=(), microphone=(), camera=()"
        path = request.url.path
        if path == "/" or path.startswith("/static/"):
            response.headers["Cache-Control"] = "no-cache, must-revalidate"
        return response


app.add_middleware(SecurityHeadersMiddleware)


def runtime_host() -> str:
    return socket.gethostname()


@app.api_route("/api/health", methods=["GET", "HEAD"])
def health() -> dict:
    url = get_external_url()
    return {
        "ok": True,
        "host": runtime_host(),
        "external_url": url,
        "tunnel_enabled": web_tunnel_enabled,
    }


@app.post("/api/auth/login", response_model=TokenResponse)
def login(body: LoginRequest, request: Request) -> TokenResponse:
    client_key = request.client.host if request.client else "unknown"
    return authenticate_user(body.username, body.password, client_key=client_key)


@app.get("/api/dashboard")
def dashboard(_user: str = Depends(require_user)) -> dict:
    data = build_dashboard_snapshot()
    data["external_url"] = get_external_url()
    data["runtime_host"] = runtime_host()
    return data


@app.get("/api/journal/stats")
def journal_stats(days: int = 30, _user: str = Depends(require_user)) -> dict:
    if days <= 0:
        return build_journal_stats(days=None)
    return build_journal_stats(days=days)


@app.get("/api/journal/daily")
def journal_daily(_user: str = Depends(require_user)) -> dict:
    return build_daily_summary()


@app.get("/api/account/summary")
def account_summary(_user: str = Depends(require_user)) -> dict:
    return build_account_summary()


@app.get("/api/journal/traded-stocks")
def journal_traded_stocks(
    days: int = 30,
    limit: int = 20,
    _user: str = Depends(require_user),
) -> dict:
    from trading.trade_charts import list_traded_stocks

    return list_traded_stocks(days=max(1, days), limit=max(1, min(limit, 50)))


@app.get("/api/journal/trade-charts/{code}")
def journal_trade_chart(
    code: str,
    days: int = 90,
    _user: str = Depends(require_user),
) -> dict:
    from trading.trade_charts import build_stock_chart

    return build_stock_chart(code, days=max(7, min(days, 365)))


class CommandRunBody(BaseModel):
    text: str = Field(..., min_length=1, max_length=500)


@app.get("/api/commands/menu")
def commands_menu(_user: str = Depends(require_user)) -> dict:
    return get_command_menu()


@app.post("/api/commands/run")
def commands_run(body: CommandRunBody, _user: str = Depends(require_user)) -> dict:
    return run_command(body.text)


class FuturesPauseBody(BaseModel):
    paused: bool


@app.get("/api/futures/status")
def futures_status(_user: str = Depends(require_user)) -> dict:
    return build_futures_snapshot()


@app.get("/api/futures/chart")
def futures_chart(
    symbol: str = "BTC",
    limit: int = 180,
    _user: str = Depends(require_user),
) -> dict:
    return build_futures_chart(symbol, limit=limit)


@app.post("/api/futures/pause")
def futures_pause(body: FuturesPauseBody, _user: str = Depends(require_user)) -> dict:
    return set_paused(body.paused)


@app.post("/api/futures/flatten")
def futures_flatten(_user: str = Depends(require_user)) -> dict:
    return request_flatten()


@app.exception_handler(RuntimeError)
async def runtime_config_error(_request: Request, exc: RuntimeError):
    return JSONResponse(status_code=503, content={"detail": str(exc)})


def render_index_html() -> str:
    """index.html 에 JS/CSS mtime 쿼리를 붙여 브라우저 캐시를 무효화한다."""
    html = (STATIC_DIR / "index.html").read_text(encoding="utf-8")
    js_v = int((STATIC_DIR / "app.js").stat().st_mtime)
    css_v = int((STATIC_DIR / "styles.css").stat().st_mtime)
    return html.replace(
        'href="/static/styles.css"',
        f'href="/static/styles.css?v={css_v}"',
        1,
    ).replace(
        'src="/static/app.js"',
        f'src="/static/app.js?v={js_v}"',
        1,
    )


@app.api_route("/", methods=["GET", "HEAD"])
def index():
    """대시보드 HTML. HEAD는 터널·프리페치 헬스체크용(405 방지)."""
    return HTMLResponse(render_index_html())


app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")
