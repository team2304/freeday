"""Celery application. Its one task, the extraction job, is in app.jobs."""

from celery import Celery

from app.config import get_settings

celery_app = Celery("freeday", broker=get_settings().redis_url)
celery_app.conf.update(
    task_ignore_result=True,  # job state lives in PostgreSQL
    broker_connection_retry_on_startup=True,
    worker_send_task_events=False,
    include=["app.jobs"],  # imported when the worker starts (app.jobs imports this module)
    worker_prefetch_multiplier=1,  # with late acks, hold one job at a time
)
