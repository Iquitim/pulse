"""Onboarding guiado (SPEC-05).

O checklist de primeiros passos é persistido no backend (não só em
``localStorage``): o estado é derivado dos dados do usuário e a
conclusão pode ser dispensada explicitamente (``SystemSetting`` por
usuário). Meta: um usuário novo publica o primeiro post em até
15 minutos, sem ler o README.
"""

import logging

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.database import (
    get_db,
    AgentConfig,
    LLMServer,
    PostHistory,
    SocialAccount,
    SystemSetting,
    User,
)
from app.routes.dependencies import get_current_user

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/onboarding", tags=["Onboarding"])


def _dismissed(db: Session, user_id: int) -> bool:
    setting = db.query(SystemSetting).filter(
        SystemSetting.key == f"onboarding_completed:{user_id}"
    ).first()
    return bool(setting and setting.value == "1")


def compute_onboarding_status(db: Session, user: User) -> dict:
    """Calcula os 5 passos do checklist a partir dos dados do usuário."""
    llm_connected = (
        db.query(LLMServer)
        .filter(LLMServer.user_id == user.id, LLMServer.is_active.is_(True))
        .count()
        > 0
    )
    social_connected = (
        db.query(SocialAccount)
        .filter(SocialAccount.user_id == user.id, SocialAccount.is_connected.is_(True))
        .count()
        > 0
    )
    config = db.query(AgentConfig).filter(AgentConfig.user_id == user.id).first()
    has_theme = bool(config and config.themes_csv and config.themes_csv.strip())
    first_draft = (
        db.query(PostHistory)
        .filter(PostHistory.user_id == user.id, PostHistory.status == "draft")
        .count()
        > 0
    )
    first_published = (
        db.query(PostHistory)
        .filter(PostHistory.user_id == user.id, PostHistory.status == "success")
        .count()
        > 0
    )
    steps = {
        "llm_connected": llm_connected,
        "social_connected": social_connected,
        "has_theme": has_theme,
        "first_draft": first_draft,
        "first_published": first_published,
    }
    completed = all(steps.values()) or _dismissed(db, user.id)
    return {"steps": steps, "completed": completed}


@router.get("/status")
async def get_onboarding_status(
    current_user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    return compute_onboarding_status(db, current_user)


@router.post("/dismiss")
async def dismiss_onboarding(
    current_user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    key = f"onboarding_completed:{current_user.id}"
    setting = db.query(SystemSetting).filter(SystemSetting.key == key).first()
    if setting:
        setting.value = "1"
    else:
        db.add(SystemSetting(key=key, value="1"))
    db.commit()
    return {"status": "success", "message": "Onboarding concluído."}
