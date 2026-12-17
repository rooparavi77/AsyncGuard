"""Celery application configuration for TempAuth."""

from celery import Celery

from app.config import settings

celery_app = Celery(
    "tempauth",
    broker=settings.CELERY_BROKER_URL,
    backend=settings.CELERY_RESULT_BACKEND,
    include=["app.tasks.document_tasks"],
)

_timeout = settings.CELERY_BROKER_CONNECT_TIMEOUT

celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="UTC",
    enable_utc=True,
    task_track_started=True,
    result_expires=3600,
    broker_connection_retry=False,
    broker_connection_retry_on_startup=False,
    broker_transport_options={
        "max_retries": 1,
        "interval_start": 0,
        "interval_step": 0.1,
        "interval_max": 0.2,
        "socket_connect_timeout": _timeout,
        "socket_timeout": _timeout,
    },
    redis_socket_connect_timeout=_timeout,
    redis_socket_timeout=_timeout,
)
