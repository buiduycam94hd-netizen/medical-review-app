"""Shared application services for FastAPI route modules."""

from __future__ import annotations

from pathlib import Path

from services.cache_service import CacheService
from services.cleanup_service import CleanupService
from services.project_service import ProjectService
from storage.database import Database
from storage.repository import AppRepository


PROJECT_ROOT = Path(__file__).resolve().parents[1]
WORKSPACE_ROOT = PROJECT_ROOT / "workspace"
DATA_ROOT = PROJECT_ROOT / "data"
PROJECTS_ROOT = WORKSPACE_ROOT / "projects"
CACHE_ROOT = WORKSPACE_ROOT / "cache"
DATABASE_PATH = DATA_ROOT / "medical_review.db"

DATABASE = Database(DATABASE_PATH)
REPOSITORY = AppRepository(DATABASE)
PROJECT_SERVICE = ProjectService(REPOSITORY, PROJECTS_ROOT)
CACHE_SERVICE = CacheService(CACHE_ROOT, DATABASE)
CLEANUP_SERVICE = CleanupService(REPOSITORY, PROJECT_SERVICE)
