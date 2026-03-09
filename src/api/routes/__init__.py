from src.api.routes.config import router as config_router
from src.api.routes.dashboard import router as dashboard_router
from src.api.routes.decisions import router as decisions_router
from src.api.routes.health import router as health_router
from src.api.routes.inbox import router as inbox_router
from src.api.routes.products import router as products_router
from src.api.routes.push_batches import router as push_batches_router
from src.api.routes.tasks import router as tasks_router

__all__ = [
    "config_router",
    "dashboard_router",
    "decisions_router",
    "health_router",
    "inbox_router",
    "products_router",
    "push_batches_router",
    "tasks_router",
]
