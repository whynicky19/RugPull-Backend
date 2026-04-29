from fastapi import APIRouter, Depends, Header, HTTPException
from sqlalchemy.orm import Session
from db import get_db
from models import AmlAnalysis
from analyzers.aml import analyze_aml
from routers.auth import get_current_user
import json
import httpx
import os

router = APIRouter(prefix="/aml", tags=["aml"])

@router.post("/")
async def check_aml(wallet_address: str, db: Session = Depends(get_db), authorization: str = Header(default=None)):

    # Проверяем что это НЕ контракт, а обычный кошелёк
    try:
        async with httpx.AsyncClient(timeout=5) as client:
            r = await client.get("https://api.etherscan.io/v2/api", params={
                "chainid": "1",
                "module": "contract",
                "action": "getabi",
                "address": wallet_address,
                "apikey": os.getenv("ETHERSCAN_API_KEY"),
            })
            data = r.json()
            if data.get("status") == "1":
                raise HTTPException(
                    status_code=400,
                    detail="Это адрес токена (смарт-контракта). Для проверки токенов используйте Сканер."
                )
    except HTTPException:
        raise
    except Exception:
        pass

    user = None
    user_id = None
    if authorization and authorization.startswith("Bearer "):
        try:
            user = get_current_user(authorization[7:], db)
            user_id = user.id
        except Exception:
            pass

    result = await analyze_aml(wallet_address)

    tokens_spent = 200
    if user:
        user.tokens_used += tokens_spent
        db.commit()

    aml = AmlAnalysis(
        wallet_address=wallet_address,
        risk_score=result["score"],
        risk_level=result["risk_level"],
        verdict=f"Уровень риска: {result['risk_level']}. Обнаружено {len(result['flags'])} индикатора(ов) подозрительной активности.",
        flags=json.dumps(result["flags"]),
        total_volume=result.get("total_volume"),
        tx_count=result.get("tx_count"),
        user_id=user_id,
        tokens_spent=tokens_spent,
    )
    db.add(aml)
    db.commit()

    return {
        "wallet_address": wallet_address,
        "risk_score": result["score"],
        "risk_level": result["risk_level"],
        "flags": result["flags"],
        "tx_count": result["tx_count"],
        "total_volume": result["total_volume"],
    }

@router.get("/history")
def aml_history(db: Session = Depends(get_db)):
    return db.query(AmlAnalysis).order_by(AmlAnalysis.created_at.desc()).limit(20).all()

@router.get("/{aml_id}")
def get_aml(aml_id: int, db: Session = Depends(get_db)):
    aml = db.query(AmlAnalysis).filter(AmlAnalysis.id == aml_id).first()
    if not aml:
        from fastapi import HTTPException
        raise HTTPException(status_code=404, detail="AML анализ не найден")
    return aml