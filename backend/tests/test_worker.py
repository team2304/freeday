"""Configuration only: tests must not need a running Redis."""

from app.config import get_settings
from app.worker import celery_app


def test_worker_uses_the_configured_redis():
    assert celery_app.conf.broker_url == get_settings().redis_url


def test_worker_stores_no_results():
    # PostgreSQL is the source of truth; the queue only carries job ids.
    assert celery_app.conf.result_backend is None
    assert celery_app.conf.task_ignore_result is True
