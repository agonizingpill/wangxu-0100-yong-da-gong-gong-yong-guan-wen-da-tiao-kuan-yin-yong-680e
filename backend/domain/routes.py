from fastapi import APIRouter

from domain.dialogue_routes import router as dialogue
from domain.policy_routes import router as policies

router = APIRouter()
router.include_router(dialogue)
router.include_router(policies)
