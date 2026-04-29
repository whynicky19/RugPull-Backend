from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from db import get_db
from models import Analysis
from analyzers.contract import analyze_contract
from analyzers.onchain import analyze_onchain
from analyzers.social import analyze_social
from analyzers.whales import analyze_whales
from services.ai_verdict import get_verdict
from services.history import find_similar
import asyncio
import json
import httpx
import os

router = APIRouter(prefix="/analyze", tags=["analyze"])

@router.post("/")
async def analyze_token(token_address: str, db: Session = Depends(get_db)):

    try:
        async with httpx.AsyncClient(timeout=5) as client:
            r = await client.get("https://api.etherscan.io/v2/api", params={
                "chainid": "1",
                "module": "contract",
                "action": "getabi",
                "address": token_address,
                "apikey": os.getenv("ETHERSCAN_API_KEY"),
            })
            data = r.json()
            if data.get("status") != "1":
                raise HTTPException(
                    status_code=400,
                    detail="Это не токен — введите адрес смарт-контракта. Для проверки кошелька используйте раздел AML."
                )
    except HTTPException:
        raise
    except Exception:
        pass

    # Запускаем все 4 анализатора параллельно
    contract, onchain, social, whales = await asyncio.gather(
        analyze_contract(token_address),
        analyze_onchain(token_address),
        analyze_social(token_address),
        analyze_whales(token_address),
    )

    verdict = await get_verdict(contract, onchain, social, whales)

    similar = find_similar(db, verdict["flags"])

    analysis = Analysis(
        token_address  = token_address,
        risk_score     = verdict["score"],
        contract_score = contract["score"],
        onchain_score  = onchain["score"],
        social_score   = social["score"],
        verdict        = verdict["verdict"],
        flags          = json.dumps(verdict["flags"]),
        similar_scam   = similar,
        user_id        = None,
        tokens_spent   = 0,
    )
    db.add(analysis)
    db.commit()

    return {
        "token_address": token_address,
        "risk_score":    verdict["score"],
        "verdict":       verdict["verdict"],
        "flags":         verdict["flags"],
        "similar_scam":  similar,
        "details": {
            "contract": contract,
            "onchain":  onchain,
            "social":   social,
            "whales":   whales,
        }
    }

@router.get("/history")
def get_history(db: Session = Depends(get_db)):
    return db.query(Analysis).order_by(Analysis.created_at.desc()).limit(20).all()

@router.get("/by-address/{token_address}")
def get_analysis_by_address(token_address: str, db: Session = Depends(get_db)):
    analysis = db.query(Analysis)\
        .filter(Analysis.token_address == token_address)\
        .order_by(Analysis.created_at.desc())\
        .first()
    if not analysis:
        raise HTTPException(status_code=404, detail="Анализ не найден")
    return analysis