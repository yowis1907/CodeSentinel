from fastapi import APIRouter

from app.api.v1 import account_reviews, auth, health, overview, scans

router = APIRouter(prefix="/api/v1")
router.include_router(health.router)
router.include_router(auth.router)
router.include_router(account_reviews.router)
router.include_router(scans.router)
router.include_router(overview.router)
