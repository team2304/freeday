"""Celery application. No tasks yet; extraction arrives in milestone 3."""

from celery import Celery

from app.config import get_settings

celery_app = Celery("freeday", broker=get_settings().redis_url)
celery_app.conf.update(
    task_ignore_result=True,  # job state lives in PostgreSQL
    broker_connection_retry_on_startup=True,
    worker_send_task_events=False,
)
