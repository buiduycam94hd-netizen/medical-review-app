"""Shared application services for FastAPI route modules."""

from __future__ import annotations

from pathlib import Path

from services.cache_service import CacheService
from services.cleanup_service import CleanupService
from services.figure_studio_service import FigureStudioService
from services.project_service import ProjectService
from services.review_studio_service import ReviewStudioService
from storage.database import Database
from storage.repository import AppRepository
from storage.studio_repository import StudioRepository


PROJECT_ROOT = Path(__file__).resolve().parents[1]
WORKSPACE_ROOT = PROJECT_ROOT / "workspace"
DATA_ROOT = PROJECT_ROOT / "data"
LOG_ROOT = PROJECT_ROOT / "logs"
RUNTIME_ROOT = PROJECT_ROOT / ".runtime"
PROJECTS_ROOT = WORKSPACE_ROOT / "projects"
CACHE_ROOT = WORKSPACE_ROOT / "cache"
DATABASE_PATH = DATA_ROOT / "medical_review.db"

DATABASE = Database(DATABASE_PATH)
REPOSITORY = AppRepository(DATABASE)
STUDIO_REPOSITORY = StudioRepository(DATABASE)
PROJECT_SERVICE = ProjectService(REPOSITORY, PROJECTS_ROOT)
CACHE_SERVICE = CacheService(CACHE_ROOT, DATABASE)
CLEANUP_SERVICE = CleanupService(REPOSITORY, PROJECT_SERVICE)
FIGURE_STUDIO_SERVICE = FigureStudioService(REPOSITORY, STUDIO_REPOSITORY)
REVIEW_STUDIO_SERVICE = ReviewStudioService(REPOSITORY, STUDIO_REPOSITORY)
