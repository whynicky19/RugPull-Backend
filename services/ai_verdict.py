from openai import AsyncOpenAI
import os

client = AsyncOpenAI(api_key=os.getenv("OPENAI_API_KEY"))

async def get_verdict(contract: dict, onchain: dict, social: dict, whales: dict = None) -> dict:
    total_score = (
            contract["score"] * 0.30 +
            onchain["score"] * 0.35 +
            social["score"] * 0.15 +
            (whales["score"] if whales else 0) * 0.20
    )

    if any("не верифицирован" in f for f in contract["flags"]):
        total_score += 15
    if any("заблокировать" in f for f in contract["flags"]):
        total_score += 20
    if any("mint" in f for f in contract["flags"]):
        total_score += 10

    total_score = min(total_score, 100)

    all_flags = contract["flags"] + onchain["flags"] + social["flags"]
    if whales:
        all_flags += whales["flags"]

    whale_section = ""
    if whales:
        whale_section = f"""
Анализ китов (крупных держателей):
- Топ-10 контролируют: {whales.get('top10_concentration', '?')}% токенов
- Риск по китам: {whales['score']}/100
- Флаги по китам: {whales['flags'][:3]}
"""

    prompt = f"""
Ты эксперт по крипто-мошенничеству. Проанализируй токен:

Риск контракта: {contract["score"]}/100
Флаги контракта: {contract["flags"]}

Риск onchain: {onchain["score"]}/100
Флаги onchain: {onchain["flags"]}

Риск соцсетей: {social["score"]}/100
Флаги соцсетей: {social["flags"]}
{whale_section}
Итоговый риск: {int(total_score)}/100

Напиши понятный вердикт на русском языке в 2-3 предложениях.
Скажи безопасен ли токен и почему.
"""

    response = await client.chat.completions.create(
        model="gpt-4o",
        max_tokens=500,
        messages=[{"role": "user", "content": prompt}]
    )

    return {
        "score": int(total_score),
        "verdict": response.choices[0].message.content,
        "flags": all_flags
    }
