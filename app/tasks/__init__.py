"""Celery asynchronous tasks and worker definitions for TempAuth."""

from app.tasks.celery_app import celery_app
from app.tasks.document_tasks import process_document_task, run_document_processing

__all__ = [
    "celery_app",
    "process_document_task",
    "run_document_processing",
]
