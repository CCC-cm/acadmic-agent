# -*- coding: utf-8 -*-
"""应用装配：创建 FastAPI、注册路由与页面入口。"""

from typing import Dict

from fastapi import FastAPI
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles

from src import config
from src.controllers import (
    auth_controller,
    dashboard_controller,
    edu_controller,
    prompt_controller,
    qa_controller,
)
from src.service import prompt_service


def _render_page(name: str) -> HTMLResponse:
    page = config.TEMPLATE_DIR / f"{name}.html"
    if not page.exists():
        return HTMLResponse("<h1>页面缺失</h1>", status_code=404)
    return HTMLResponse(page.read_text(encoding="utf-8"))


def create_app() -> FastAPI:
    app = FastAPI(title="教务政策问答与办事引导智能体", version="1.0.0")

    app.mount("/static", StaticFiles(directory=str(config.STATIC_DIR)), name="static")

    app.include_router(auth_controller.router)
    app.include_router(qa_controller.router)
    app.include_router(prompt_controller.router)
    app.include_router(dashboard_controller.router)
    app.include_router(edu_controller.router)

    # 页面入口
    @app.get("/", response_class=HTMLResponse)
    def index() -> HTMLResponse:
        return _render_page("index")

    @app.get("/login", response_class=HTMLResponse)
    def login_page() -> HTMLResponse:
        return _render_page("login")

    @app.get("/prompts", response_class=HTMLResponse)
    def prompts_page() -> HTMLResponse:
        return _render_page("prompts")

    @app.get("/dashboard", response_class=HTMLResponse)
    def dashboard_page() -> HTMLResponse:
        return _render_page("dashboard")

    @app.get("/api/health")
    def health() -> Dict[str, str]:
        return {"status": "ok"}

    prompt_service.seed_default_prompts()

    return app


app = create_app()
