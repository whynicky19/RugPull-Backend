from telethon import TelegramClient
from telethon.tl.functions.messages import SearchGlobalRequest
from telethon.tl.types import InputMessagesFilterEmpty, InputPeerEmpty
import httpx
import os

TELEGRAM_API_ID   = int(os.getenv("TELEGRAM_API_ID", "0"))
TELEGRAM_API_HASH = os.getenv("TELEGRAM_API_HASH", "")

async def get_token_symbol(token_address: str) -> str:
    try:
        async with httpx.AsyncClient(timeout=5) as client:
            r = await client.get("https://api.etherscan.io/v2/api", params={
                "chainid": "1",
                "module": "account",
                "action": "tokentx",
                "contractaddress": token_address,
                "page": "1",
                "offset": "1",
                "apikey": os.getenv("ETHERSCAN_API_KEY")
            })
            data = r.json()
            result = data.get("result", [])
            if result and isinstance(result, list) and len(result) > 0:
                symbol = result[0].get("tokenSymbol", "")
                print(f"GOT SYMBOL: {symbol}")
                return symbol
    except Exception as e:
        print(f"SYMBOL ERROR: {e}")
    return ""

async def analyze_social(token_address: str) -> dict:
    score = 0
    flags = []

    symbol = await get_token_symbol(token_address)
    print(f"TOKEN SYMBOL: {symbol}")

    queries = [q for q in [symbol] if q]
    if not queries:
        queries = [token_address]

    try:
        async with TelegramClient('session', TELEGRAM_API_ID, TELEGRAM_API_HASH) as client:
            total = 0
            all_texts = []

            for query in queries:
                print(f"SEARCHING TELEGRAM: {query}")
                results = await client(SearchGlobalRequest(
                    q=query,
                    filter=InputMessagesFilterEmpty(),
                    min_date=None,
                    max_date=None,
                    offset_rate=0,
                    offset_peer=InputPeerEmpty(),
                    offset_id=0,
                    limit=100
                ))
                messages = results.messages
                print(f"FOUND: {len(messages)} messages for {query}")
                total += len(messages)
                all_texts += [m.message for m in messages if hasattr(m, 'message') and m.message]

            if total > 50:
                score += 30
                flags.append(f"Токен упоминается в {total} сообщениях — возможная накрутка")
            elif total > 5:  # ← снизили порог с 10 до 5
                score += 10
                flags.append(f"Токен упоминается в {total} сообщениях")

            unique = len(set(all_texts))
            if total > 0 and len(all_texts) > 0 and unique / len(all_texts) < 0.3:
                score += 40
                flags.append("80%+ сообщений одинаковые — координированный спам")

            if total == 0:
                flags.append("Токен не упоминается в Telegram")

    except Exception as e:
        print(f"TELEGRAM ERROR: {e}")
        flags.append("Не удалось проверить соцсети")

    return {
        "score": min(score, 100),
        "flags": flags
    }