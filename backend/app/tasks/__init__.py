"""
Background tasks package.
"""

from app.tasks.celery_worker import celery_app

__all__ = ["celery_app"]
