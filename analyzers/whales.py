import httpx
import os
import asyncio
from openai import AsyncOpenAI

ETHERSCAN_API_KEY = os.getenv("ETHERSCAN_API_KEY", "")
ALCHEMY_KEY = os.getenv("ALCHEMY_API_KEY", "")
ai_client = AsyncOpenAI(api_key=os.getenv("OPENAI_API_KEY"))


async def get_token_holders(token_address: str) -> list[dict]:
    """Получаем топ держателей через Etherscan token holders API"""
    holders = []
    try:
        async with httpx.AsyncClient(timeout=15) as client:
            r = await client.get("https://api.etherscan.io/v2/api", params={
                "chainid": "1",
                "module": "token",
                "action": "tokenholderlist",
                "contractaddress": token_address,
                "page": "1",
                "offset": "20",
                "apikey": ETHERSCAN_API_KEY,
            })
            data = r.json()
            if data.get("status") == "1" and isinstance(data.get("result"), list):
                holders = data["result"][:20]
    except Exception:
        pass

    # Fallback: используем Alchemy getTokenBalances если etherscan не дал
    if not holders:
        try:
            async with httpx.AsyncClient(timeout=10) as client:
                r = await client.post(
                    f"https://eth-mainnet.g.alchemy.com/v2/{ALCHEMY_KEY}",
                    json={
                        "jsonrpc": "2.0",
                        "method": "alchemy_getTokenBalances",
                        "params": [token_address],
                        "id": 1
                    }
                )
                data = r.json()
                raw = data.get("result", {}).get("tokenBalances", [])
                # Конвертируем в общий формат
                for item in raw[:20]:
                    try:
                        bal = int(item.get("tokenBalance", "0x0"), 16)
                        if bal > 0:
                            holders.append({
                                "TokenHolderAddress": item.get("contractAddress", item.get("account", "")),
                                "TokenHolderQuantity": str(bal)
                            })
                    except Exception:
                        pass
        except Exception:
            pass

    return holders


async def get_wallet_token_history(wallet: str, token_address: str) -> list[dict]:
    """Получаем историю транзакций кошелька с конкретным токеном"""
    txs = []
    try:
        async with httpx.AsyncClient(timeout=10) as client:
            r = await client.get("https://api.etherscan.io/v2/api", params={
                "chainid": "1",
                "module": "account",
                "action": "tokentx",
                "contractaddress": token_address,
                "address": wallet,
                "page": "1",
                "offset": "50",
                "sort": "desc",
                "apikey": ETHERSCAN_API_KEY,
            })
            data = r.json()
            if isinstance(data.get("result"), list):
                txs = data["result"][:50]
    except Exception:
        pass
    return txs


async def get_wallet_eth_balance(wallet: str) -> float:
    """ETH баланс кошелька"""
    try:
        async with httpx.AsyncClient(timeout=5) as client:
            r = await client.get("https://api.etherscan.io/v2/api", params={
                "chainid": "1",
                "module": "account",
                "action": "balance",
                "address": wallet,
                "apikey": ETHERSCAN_API_KEY,
            })
            data = r.json()
            return int(data.get("result", "0")) / 1e18
    except Exception:
        return 0.0


def analyze_wallet_behavior(txs: list[dict], wallet: str) -> dict:
    """Анализируем паттерны поведения кошелька"""
    if not txs:
        return {
            "pattern": "unknown",
            "buy_count": 0,
            "sell_count": 0,
            "last_action": "неизвестно",
            "avg_hold_days": None,
            "is_accumulating": False,
            "recent_sells": 0,
        }

    buys = [tx for tx in txs if tx.get("to", "").lower() == wallet.lower()]
    sells = [tx for tx in txs if tx.get("from", "").lower() == wallet.lower()]

    # Считаем последние 7 дней
    import time
    now = int(time.time())
    week_ago = now - 7 * 86400
    recent_sells = sum(1 for tx in sells if int(tx.get("timeStamp", "0")) > week_ago)
    recent_buys = sum(1 for tx in buys if int(tx.get("timeStamp", "0")) > week_ago)

    # Среднее время удержания
    avg_hold_days = None
    if buys and sells:
        buy_ts = sorted([int(tx.get("timeStamp", "0")) for tx in buys])
        sell_ts = sorted([int(tx.get("timeStamp", "0")) for tx in sells])
        if buy_ts and sell_ts and sell_ts[0] > buy_ts[0]:
            avg_hold_days = round((sell_ts[0] - buy_ts[0]) / 86400, 1)

    # Паттерн
    if len(sells) == 0 and len(buys) > 0:
        pattern = "accumulator"  # только покупает, не продаёт
    elif recent_sells >= 3:
        pattern = "dumping"      # активно продаёт сейчас
    elif len(sells) > len(buys) * 1.5:
        pattern = "seller"       # в основном продаёт
    elif len(buys) > len(sells) * 1.5:
        pattern = "buyer"        # в основном покупает
    elif avg_hold_days and avg_hold_days < 3:
        pattern = "flipper"      # быстрый трейдер
    else:
        pattern = "holder"

    last_tx = txs[0] if txs else None
    if last_tx:
        direction = "купил" if last_tx.get("to", "").lower() == wallet.lower() else "продал"
        import datetime
        ts = int(last_tx.get("timeStamp", "0"))
        dt = datetime.datetime.utcfromtimestamp(ts).strftime("%d.%m.%Y")
        last_action = f"{direction} {dt}"
    else:
        last_action = "нет данных"

    return {
        "pattern": pattern,
        "buy_count": len(buys),
        "sell_count": len(sells),
        "last_action": last_action,
        "avg_hold_days": avg_hold_days,
        "is_accumulating": pattern == "accumulator",
        "recent_sells": recent_sells,
    }


async def ai_predict_whale_action(
    wallet: str,
    balance_pct: float,
    behavior: dict,
    eth_balance: float,
    token_address: str
) -> dict:
    """AI предсказывает следующее действие кита"""

    pattern_descriptions = {
        "accumulator": "только накапливает токены, ни разу не продавал",
        "dumping": "активно продаёт токены в последние 7 дней",
        "seller": "исторически чаще продаёт чем покупает",
        "buyer": "исторически чаще покупает чем продаёт",
        "flipper": "быстрый трейдер, удерживает токены очень мало времени",
        "holder": "долгосрочный держатель с редкими сделками",
        "unknown": "история транзакций недостаточна для анализа",
    }

    pattern_desc = pattern_descriptions.get(behavior["pattern"], "паттерн неизвестен")

    prompt = f"""Ты эксперт по анализу поведения крипто-китов (крупных держателей токенов).

Данные о держателе токена {token_address}:
- Адрес кошелька: {wallet[:10]}...{wallet[-6:]}
- Доля в общем предложении токена: {balance_pct:.1f}%
- ETH баланс: {eth_balance:.2f} ETH
- Поведенческий паттерн: {pattern_desc}
- Всего покупок токена: {behavior['buy_count']}
- Всего продаж токена: {behavior['sell_count']}
- Продаж за последние 7 дней: {behavior['recent_sells']}
- Последнее действие: {behavior['last_action']}
- Среднее время удержания: {f"{behavior['avg_hold_days']} дней" if behavior['avg_hold_days'] else 'неизвестно'}

На основе этих данных:
1. Оцени вероятность продажи/дампа в ближайшие 7-30 дней (0-100%)
2. Дай короткий вердикт о намерениях этого держателя (1-2 предложения)
3. Оцени уровень угрозы: НИЗКИЙ / СРЕДНИЙ / ВЫСОКИЙ

Отвечай строго в формате JSON:
{{
  "dump_probability": <число 0-100>,
  "verdict": "<текст на русском>",
  "threat_level": "<НИЗКИЙ|СРЕДНИЙ|ВЫСОКИЙ>",
  "reasoning": "<краткое обоснование на русском, 1 предложение>"
}}"""

    try:
        response = await ai_client.chat.completions.create(
            model="gpt-4o",
            max_tokens=400,
            messages=[{"role": "user", "content": prompt}],
            response_format={"type": "json_object"}
        )
        import json
        return json.loads(response.choices[0].message.content)
    except Exception as e:
        # Fallback на эвристику
        dump_prob = 0
        if behavior["pattern"] == "dumping":
            dump_prob = 75
        elif behavior["pattern"] == "seller":
            dump_prob = 55
        elif behavior["pattern"] == "flipper":
            dump_prob = 50
        elif behavior["pattern"] == "accumulator":
            dump_prob = 10
        elif behavior["pattern"] == "holder":
            dump_prob = 20
        else:
            dump_prob = 35

        threat = "ВЫСОКИЙ" if dump_prob >= 60 else "СРЕДНИЙ" if dump_prob >= 35 else "НИЗКИЙ"
        return {
            "dump_probability": dump_prob,
            "verdict": "Оценка на основе исторических данных транзакций.",
            "threat_level": threat,
            "reasoning": f"Паттерн: {behavior['pattern']}, продаж за 7 дней: {behavior['recent_sells']}"
        }


async def analyze_whales(token_address: str) -> dict:
    """
    Главная функция: анализирует крупных держателей токена.
    Возвращает список топ-китов с предсказанием их поведения.
    """
    score = 0
    flags = []
    whales = []

    holders = await get_token_holders(token_address)

    if not holders:
        return {
            "score": 0,
            "flags": ["Не удалось получить данные о держателях"],
            "whales": [],
            "total_holders": 0,
            "top10_concentration": 0,
        }

    # Считаем общий supply из балансов
    total_supply = 0
    parsed = []
    for h in holders:
        qty_raw = h.get("TokenHolderQuantity", h.get("balance", "0"))
        try:
            qty = int(str(qty_raw).replace(",", ""))
        except Exception:
            qty = 0
        parsed.append({
            "address": h.get("TokenHolderAddress", h.get("address", "")),
            "balance": qty,
        })
        total_supply += qty

    if total_supply == 0:
        return {
            "score": 10,
            "flags": ["Не удалось рассчитать распределение токенов"],
            "whales": [],
            "total_holders": len(holders),
            "top10_concentration": 0,
        }

    # Считаем концентрацию топ-10
    top10_balance = sum(h["balance"] for h in parsed[:10])
    top10_pct = top10_balance / total_supply * 100

    if top10_pct > 80:
        score += 40
        flags.append(f"Топ-10 держателей контролируют {top10_pct:.0f}% токенов — критическая концентрация")
    elif top10_pct > 60:
        score += 20
        flags.append(f"Топ-10 держателей контролируют {top10_pct:.0f}% токенов — высокая концентрация")

    # Анализируем топ-5 китов параллельно
    top_wallets = [h for h in parsed[:5] if h["balance"] > 0]

    async def analyze_single_whale(holder: dict) -> dict | None:
        wallet = holder["address"]
        if not wallet or len(wallet) < 10:
            return None

        pct = holder["balance"] / total_supply * 100

        # Получаем данные параллельно
        txs, eth_bal = await asyncio.gather(
            get_wallet_token_history(wallet, token_address),
            get_wallet_eth_balance(wallet),
            return_exceptions=True
        )

        if isinstance(txs, Exception):
            txs = []
        if isinstance(eth_bal, Exception):
            eth_bal = 0.0

        behavior = analyze_wallet_behavior(txs, wallet)
        prediction = await ai_predict_whale_action(wallet, pct, behavior, eth_bal, token_address)

        return {
            "address": wallet,
            "balance_pct": round(pct, 2),
            "eth_balance": round(eth_bal, 3),
            "behavior": behavior,
            "prediction": prediction,
        }

    whale_tasks = [analyze_single_whale(h) for h in top_wallets]
    results = await asyncio.gather(*whale_tasks, return_exceptions=True)

    for r in results:
        if r and not isinstance(r, Exception):
            whales.append(r)
            # Добавляем в общий скор если кит угрожает дампом
            if r["prediction"]["threat_level"] == "ВЫСОКИЙ":
                score += 15
                flags.append(
                    f"Кит {r['address'][:8]}... ({r['balance_pct']}%) — высокая вероятность продажи ({r['prediction']['dump_probability']}%)"
                )
            elif r["prediction"]["threat_level"] == "СРЕДНИЙ" and r["balance_pct"] > 5:
                score += 7
                flags.append(
                    f"Кит {r['address'][:8]}... ({r['balance_pct']}%) — средняя вероятность продажи"
                )

    score = min(score, 100)

    if not flags:
        flags.append("Концентрация токенов в норме, подозрительной активности китов не обнаружено")

    return {
        "score": score,
        "flags": flags,
        "whales": whales,
        "total_holders": len(holders),
        "top10_concentration": round(top10_pct, 1),
    }
