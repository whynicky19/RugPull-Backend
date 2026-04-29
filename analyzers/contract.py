import httpx
import os

ETHERSCAN_KEY = os.getenv("ETHERSCAN_API_KEY")

async def analyze_contract(token_address: str) -> dict:
    score = 0
    flags = []

    try:
        async with httpx.AsyncClient(timeout=10) as client:
            r = await client.get("https://api.etherscan.io/v2/api", params={
                "chainid": "1",
                "module": "contract",
                "action": "getsourcecode",
                "address": token_address,
                "apikey": ETHERSCAN_KEY
            })
            data = r.json()
            print(f"CONTRACT API STATUS: {data.get('status')} MESSAGE: {data.get('message')}")

        result = data.get("result", [])
        if not result or not isinstance(result, list) or not isinstance(result[0], dict):
            source_code = ""
        else:
            source_code = result[0].get("SourceCode", "")
            print(f"SOURCE CODE LENGTH: {len(source_code)}")

    except Exception as e:
        print(f"CONTRACT ERROR: {e}")
        source_code = ""

    if source_code == "":
        score += 40
        flags.append("Код контракта не верифицирован — очень подозрительно")

    if "blacklist" in source_code.lower():
        score += 30
        flags.append("Чёрный список — владелец может заблокировать продажу")

    if "mint" in source_code.lower():
        score += 25
        flags.append("Функция mint — можно создавать новые токены")

    if "setfee" in source_code.lower() or "settax" in source_code.lower():
        score += 20
        flags.append("Изменяемая комиссия — владелец может поднять до 100%")

    if "pause" in source_code.lower():
        score += 15
        flags.append("Функция паузы — можно заморозить все транзакции")

    return {
        "score": min(score, 100),
        "flags": flags
    }