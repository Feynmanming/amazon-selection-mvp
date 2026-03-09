from __future__ import annotations

from fastapi import FastAPI

from src.api.routes import (
    config_router,
    dashboard_router,
    decisions_router,
    health_router,
    inbox_router,
    products_router,
    push_batches_router,
    tasks_router,
)


def create_app() -> FastAPI:
    app = FastAPI(
        title="Amazon Selection MVP API",
        version="0.1.0",
        description="Backend skeleton for the Amazon selection MVP.",
    )
    app.include_router(health_router)
    app.include_router(dashboard_router)
    app.include_router(inbox_router)
    app.include_router(tasks_router)
    app.include_router(products_router)
    app.include_router(decisions_router)
    app.include_router(config_router)
    app.include_router(push_batches_router)
    return app


app = create_app()
