from fastapi import APIRouter, Depends, HTTPException, Header
from sqlalchemy.orm import Session
from sqlalchemy import func
from db import get_db
from models import User, Analysis, AmlAnalysis
from routers.auth import get_current_user

router = APIRouter(prefix="/admin", tags=["admin"])

def require_admin(authorization: str, db: Session) -> User:
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Не авторизован")
    user = get_current_user(authorization[7:], db)
    if not user.is_admin:
        raise HTTPException(status_code=403, detail="Нет прав администратора")
    return user

@router.get("/stats")
def get_stats(db: Session = Depends(get_db), authorization: str = Header(default=None)):
    require_admin(authorization, db)

    total_users = db.query(func.count(User.id)).scalar()
    total_analyses = db.query(func.count(Analysis.id)).scalar()
    total_aml = db.query(func.count(AmlAnalysis.id)).scalar()
    total_tokens = db.query(func.sum(User.tokens_used)).scalar() or 0

    return {
        "total_users": total_users,
        "total_analyses": total_analyses,
        "total_aml_checks": total_aml,
        "total_tokens_used": total_tokens,
    }

@router.get("/users")
def get_users(db: Session = Depends(get_db), authorization: str = Header(default=None)):
    require_admin(authorization, db)
    users = db.query(User).order_by(User.created_at.desc()).all()
    return [
        {
            "id": u.id,
            "full_name": u.full_name,
            "email": u.email,
            "is_admin": u.is_admin,
            "tokens_used": u.tokens_used,
            "created_at": u.created_at.isoformat() if u.created_at else None,
        }
        for u in users
    ]

@router.get("/analyses")
def get_analyses(db: Session = Depends(get_db), authorization: str = Header(default=None)):
    require_admin(authorization, db)
    analyses = db.query(Analysis).order_by(Analysis.created_at.desc()).limit(50).all()
    return analyses

@router.get("/aml-checks")
def get_aml_checks(db: Session = Depends(get_db), authorization: str = Header(default=None)):
    require_admin(authorization, db)
    checks = db.query(AmlAnalysis).order_by(AmlAnalysis.created_at.desc()).limit(50).all()
    return checks