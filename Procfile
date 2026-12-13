bot: python -m app.runner
worker: celery -A app.workers.celery_app:celery_app worker --loglevel=INFO
beat: celery -A app.workers.celery_app:celery_app beat --loglevel=INFO
web: uvicorn app.api:app --host 0.0.0.0 --port $PORT
backup: python -m app.tools.backup --loop
migrate: alembic upgrade head
