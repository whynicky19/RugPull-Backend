import httpx
import os

ALCHEMY_KEY = os.getenv("ALCHEMY_API_KEY")

async def analyze_onchain(token_address: str) -> dict:
    score = 0
    flags = []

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

        holders = data.get("result", {}).get("tokenBalances", [])

        if len(holders) < 10:
            score += 30
            flags.append(f"Всего {len(holders)} держателей — очень мало")

        # Известные служебные адреса — биржи, пулы, burn
        KNOWN_SAFE = {
            "0x000000000000000000000000000000000000dead",  # burn
            "0x0000000000000000000000000000000000000000",  # zero
            "0x7a250d5630b4cf539739df2c5dacb4c659f2488d",  # Uniswap V2 Router
            "0x68b3465833fb72a70ecdf485e0e4c7bd8665fc45",  # Uniswap V3 Router
            "0x5c69bee701ef814a2b6a3edd4b1652cb9cc5aa6f",  # Uniswap V2 Factory
            "0x1f98431c8ad98523631ae4a59f267346ea31f984",  # Uniswap V3 Factory
        }

        if len(holders) >= 3:
            balances = []
            for h in holders:
                addr = h.get("contractAddress", h.get("account", "")).lower()
                if addr in KNOWN_SAFE:
                    continue  # пропускаем служебные адреса
                try:
                    bal = int(h.get("tokenBalance", "0x0"), 16)
                    balances.append(bal)
                except:
                    balances.append(0)

            total = sum(balances)
            if total > 0:
                top3 = sum(sorted(balances, reverse=True)[:3])
                percent = top3 / total * 100
                if percent > 80:
                    score += 40
                    flags.append(f"Топ 3 кошелька держат {int(percent)}% токенов — очень опасно")
                elif percent > 60:
                    score += 20
                    flags.append(f"Топ 3 кошелька держат {int(percent)}% токенов — подозрительно")

    except Exception as e:
        flags.append(f"Не удалось проверить onchain данные")

    try:
        async with httpx.AsyncClient(timeout=10) as client:
            r = await client.get("https://api.etherscan.io/api", params={
                "module": "account",
                "action": "txlist",
                "address": token_address,
                "sort": "asc",
                "apikey": os.getenv("ETHERSCAN_API_KEY")
            })
            txs = r.json().get("result", [])

        if len(txs) < 50:
            score += 20
            flags.append(f"Мало транзакций ({len(txs)}) — контракт очень новый")

    except Exception:
        pass

    return {
        "score": min(score, 100),
        "flags": flags
    }