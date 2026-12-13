from celery import Celery
from app.core.config import settings

celery_app = Celery(
    "mail_commander",
    broker=settings.redis_url,
    backend=settings.redis_url,
    include=["app.workers.tasks"],
)
celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone=settings.app_timezone.strip(),
    enable_utc=True,
    task_acks_late=True,
    worker_prefetch_multiplier=1,
    task_reject_on_worker_lost=True,
    beat_schedule={
        "dispatch-due-campaigns-every-minute": {
            "task": "mail_commander.dispatch_due_campaigns",
            "schedule": 60.0,
        },
    },
)
