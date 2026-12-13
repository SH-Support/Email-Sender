from app.workers.celery_app import celery_app

@celery_app.task(name="mail_commander.healthcheck")
def healthcheck() -> dict[str, str]:
    return {"status": "ok", "component": "worker"}
