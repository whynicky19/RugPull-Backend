import httpx
import os
import time
from collections import defaultdict

ETHERSCAN_API_KEY = os.getenv("ETHERSCAN_API_KEY", "")

# ── Известные рискованные адреса ─────────────────────────────────────────────

KNOWN_MIXERS = {
    "0xd90e2f925da726b50c4ed8d0fb90ad053324f31b",  # Tornado Cash 0.1 ETH
    "0x722122df12d4e14e13ac3b6895a86e84145b6967",  # Tornado Cash 1 ETH
    "0x12d66f87a04a9e220c9d60a8a40da0c773e7bf3f",  # Tornado Cash 10 ETH
    "0x47ce0c6ef4b686bc8c8e523455d2e2f4e5a28ae9",  # Tornado Cash 100 ETH
    "0x910cbd523d972eb0a6f4cae4618ad62622b39dbf",  # Tornado Cash 1000 ETH
    "0xa160cdab225685da1d56aa342ad8841c3b53f291",  # Tornado Cash token
    "0x8589427373d6d84e98730d7795d8f6f8731fda16",  # Tornado Cash USDC
    "0x07687e702b410fa43f4cb4af7fa097918ffd2730",  # Tornado Cash USDT
    "0x23773e65ed146a459667495c8de7b60f8aa8e2c",  # Tornado Cash DAI
    "0x22aaa7720ddd5388a3c0a3333430953c68f1849b",  # Aztec Connect
    "0x4736dcf1b7a3d580672a2befb998514c651f8a5e",  # eXch mixer
    "0x1da5821544e25c636c1417ba96ade4cf6d2f9b5a",  # Sanctioned
    "0x7f367cc41522ce07553e823bf3be79a889debe1b",  # Sanctioned
    "0xd882cfc20f52f2599d84b8e8d58c7fb62cfe344b",  # Sanctioned
    "0x901bb9583b24d97e995513c6778dc6888ab6870e",  # Sanctioned
}

KNOWN_SANCTIONS = {
    "0x7f367cc41522ce07553e823bf3be79a889debe1b",  # OFAC sanctioned
    "0xd882cfc20f52f2599d84b8e8d58c7fb62cfe344b",  # OFAC sanctioned
    "0x901bb9583b24d97e995513c6778dc6888ab6870e",  # OFAC sanctioned
    "0xa7e5d5a720f06526557c513402f2e6b5fa20b008",  # OFAC sanctioned
    "0x8576acc5c05d6ce88f4e49bf65bdf0c62f91353c",  # OFAC sanctioned
}


async def fetch_transactions(client: httpx.AsyncClient, wallet: str) -> list:
    try:
        r = await client.get("https://api.etherscan.io/v2/api", params={
            "chainid": "1", "module": "account", "action": "txlist",
            "address": wallet, "startblock": "0", "endblock": "99999999",
            "page": "1", "offset": "100", "sort": "desc",
            "apikey": ETHERSCAN_API_KEY,
        })
        result = r.json().get("result", [])
        return result if isinstance(result, list) else []
    except Exception:
        return []


async def fetch_internal_txs(client: httpx.AsyncClient, wallet: str) -> list:
    try:
        r = await client.get("https://api.etherscan.io/v2/api", params={
            "chainid": "1", "module": "account", "action": "txlistinternal",
            "address": wallet, "page": "1", "offset": "100",
            "apikey": ETHERSCAN_API_KEY,
        })
        result = r.json().get("result", [])
        return result if isinstance(result, list) else []
    except Exception:
        return []


async def fetch_token_txs(client: httpx.AsyncClient, wallet: str) -> list:
    try:
        r = await client.get("https://api.etherscan.io/v2/api", params={
            "chainid": "1", "module": "account", "action": "tokentx",
            "address": wallet, "page": "1", "offset": "100",
            "apikey": ETHERSCAN_API_KEY,
        })
        result = r.json().get("result", [])
        return result if isinstance(result, list) else []
    except Exception:
        return []


# ── Критерий 1: Множественные быстрые переводы между адресами ────────────────

def check_rapid_transfers(txs: list, wallet: str) -> tuple[int, list]:
    score = 0
    flags = []
    if len(txs) < 3:
        return score, flags

    wallet = wallet.lower()
    timestamps = []
    for tx in txs:
        try:
            timestamps.append(int(tx.get("timeStamp", "0")))
        except Exception:
            pass

    if len(timestamps) < 3:
        return score, flags

    # Средний интервал между транзакциями
    diffs = [abs(timestamps[i] - timestamps[i+1]) for i in range(len(timestamps)-1)]
    avg_diff = sum(diffs) / len(diffs)
    min_diff = min(diffs)

    if avg_diff < 60:
        score += 35
        flags.append(f"Критически быстрые транзакции: средний интервал {int(avg_diff)}с — автоматическое отмывание (layering)")
    elif avg_diff < 300:
        score += 20
        flags.append(f"Подозрительно частые транзакции: средний интервал {int(avg_diff//60)} мин")

    if min_diff < 10:
        score += 15
        flags.append(f"Обнаружены транзакции с интервалом менее 10 секунд — признак бота")

    # Один и тот же адрес получает много переводов подряд
    counterparties = []
    for tx in txs[:30]:
        to = tx.get("to", "").lower()
        frm = tx.get("from", "").lower()
        if frm == wallet:
            counterparties.append(to)

    addr_counts = defaultdict(int)
    for addr in counterparties:
        addr_counts[addr] += 1

    repeat_addrs = {addr: cnt for addr, cnt in addr_counts.items() if cnt >= 3}
    if repeat_addrs:
        score += 15
        flags.append(f"Повторяющиеся переводы на {len(repeat_addrs)} адрес(а) — возможная схема перегона средств")

    return score, flags


# ── Критерий 2: Дробление и объединение средств (structuring) ────────────────

def check_structuring(txs: list, wallet: str) -> tuple[int, list]:
    score = 0
    flags = []
    if not txs:
        return score, flags

    wallet = wallet.lower()
    outgoing_values = []
    incoming_values = []

    for tx in txs:
        try:
            val = int(tx.get("value", "0")) / 1e18
            if val == 0:
                continue
            if tx.get("from", "").lower() == wallet:
                outgoing_values.append(val)
            else:
                incoming_values.append(val)
        except Exception:
            pass

    # Дробление: много исходящих транзакций похожего размера
    if len(outgoing_values) >= 5:
        avg_out = sum(outgoing_values) / len(outgoing_values)
        similar = sum(1 for v in outgoing_values if abs(v - avg_out) / avg_out < 0.1)
        if similar >= 5:
            score += 30
            flags.append(f"Дробление средств: {similar} исходящих транзакций похожего размера (~{avg_out:.3f} ETH) — structuring")

    # Объединение: много входящих мелких → одна крупная исходящая
    if len(incoming_values) >= 5 and len(outgoing_values) >= 1:
        total_in = sum(incoming_values)
        max_out = max(outgoing_values)
        if max_out > total_in * 0.7 and len(incoming_values) >= 5:
            score += 25
            flags.append(f"Объединение средств: {len(incoming_values)} входящих платежей консолидированы в крупный исходящий перевод")

    # Круглые суммы — признак ручного structuring
    round_txs = sum(1 for v in outgoing_values if v > 0.01 and abs(v - round(v, 1)) < 0.001)
    if round_txs >= 4:
        score += 10
        flags.append(f"Подозрительно много переводов круглыми суммами ({round_txs} шт.) — возможный structuring")

    return score, flags


# ── Критерий 3: Нетипичные объёмы операций ───────────────────────────────────

def check_unusual_volumes(txs: list, token_txs: list, total_volume: float) -> tuple[int, list]:
    score = 0
    flags = []

    # Резкий скачок объёма — сравниваем первую и вторую половину транзакций
    if len(txs) >= 10:
        mid = len(txs) // 2
        recent_txs = txs[:mid]
        old_txs = txs[mid:]

        recent_vol = sum(int(tx.get("value","0")) / 1e18 for tx in recent_txs)
        old_vol = sum(int(tx.get("value","0")) / 1e18 for tx in old_txs)

        if old_vol > 0 and recent_vol > old_vol * 5:
            score += 25
            flags.append(f"Резкий рост объёма: недавние транзакции в {recent_vol/old_vol:.0f}x крупнее исторических — нетипичное поведение")
        elif old_vol == 0 and recent_vol > 10:
            score += 15
            flags.append(f"Внезапно высокий объём у ранее неактивного кошелька: {recent_vol:.1f} ETH")

    # Очень крупный общий объём
    if total_volume > 1000:
        score += 25
        flags.append(f"Экстремально высокий объём: {total_volume:.0f} ETH — характерно для крупных схем отмывания")
    elif total_volume > 100:
        score += 15
        flags.append(f"Высокий объём транзакций: {total_volume:.1f} ETH")

    # Нетипичное соотношение токен-транзакций к ETH
    if len(token_txs) > 0 and len(txs) > 0:
        ratio = len(token_txs) / len(txs)
        if ratio > 10:
            score += 10
            flags.append(f"Аномальное соотношение токен/ETH транзакций ({ratio:.0f}x) — возможная схема через токены")

    return score, flags


# ── Критерий 4: Взаимодействие с рискованными адресами ───────────────────────

def check_risk_addresses(txs: list, internal_txs: list, token_txs: list, wallet: str) -> tuple[int, list]:
    score = 0
    flags = []
    wallet = wallet.lower()

    # Прямое взаимодействие с миксерами
    mixer_interactions = set()
    for tx in txs + internal_txs:
        to = tx.get("to", "").lower()
        frm = tx.get("from", "").lower()
        for mixer in KNOWN_MIXERS:
            if to == mixer or frm == mixer:
                mixer_interactions.add(mixer)

    if mixer_interactions:
        score += 50
        flags.append(f"Прямое взаимодействие с {len(mixer_interactions)} миксером(ами) включая Tornado Cash")

    # Санкционные адреса
    sanctioned_interactions = set()
    for tx in txs:
        to = tx.get("to", "").lower()
        frm = tx.get("from", "").lower()
        for addr in KNOWN_SANCTIONS:
            if to == addr or frm == addr:
                sanctioned_interactions.add(addr)

    if sanctioned_interactions:
        score += 60
        flags.append(f"Взаимодействие с {len(sanctioned_interactions)} санкционным(и) адресом(ами) из списка OFAC")

    # Сам адрес является миксером
    if wallet in KNOWN_MIXERS:
        score += 100
        flags.append("ВНИМАНИЕ: Этот адрес является известным миксером (Tornado Cash)")

    if wallet in KNOWN_SANCTIONS:
        score += 100
        flags.append("ВНИМАНИЕ: Этот адрес находится в санкционном списке OFAC")

    # Косвенные связи через токен-транзакции
    indirect_mixer = set()
    for ttx in token_txs:
        to = ttx.get("to", "").lower()
        frm = ttx.get("from", "").lower()
        for mixer in KNOWN_MIXERS:
            if to == mixer or frm == mixer:
                indirect_mixer.add(mixer)

    if indirect_mixer and not mixer_interactions:
        score += 20
        flags.append(f"Косвенное взаимодействие с миксером через токен-транзакции")

    return score, flags


# ── Главная функция ───────────────────────────────────────────────────────────

async def analyze_aml(wallet_address: str) -> dict:
    score = 0
    flags = []
    tx_count = 0
    total_volume = 0.0

    async with httpx.AsyncClient(timeout=15) as client:
        txs, internal_txs, token_txs = await __import__('asyncio').gather(
            fetch_transactions(client, wallet_address),
            fetch_internal_txs(client, wallet_address),
            fetch_token_txs(client, wallet_address),
        )

    tx_count = len(txs)

    # Считаем общий объём
    for tx in txs:
        try:
            total_volume += int(tx.get("value", "0")) / 1e18
        except Exception:
            pass

    # Базовая активность
    if tx_count > 80:
        score += 15
        flags.append(f"Высокая активность: {tx_count}+ транзакций")
    elif tx_count > 40:
        score += 5

    # Уникальные токены
    unique_tokens = {ttx.get("contractAddress", "") for ttx in token_txs}
    if len(unique_tokens) > 30:
        score += 20
        flags.append(f"Взаимодействие с {len(unique_tokens)} различными токенами — признак смешивания активов")
    elif len(unique_tokens) > 15:
        score += 10
        flags.append(f"Широкое взаимодействие с токенами: {len(unique_tokens)} различных контрактов")

    # Применяем все 4 критерия
    s1, f1 = check_rapid_transfers(txs, wallet_address)
    s2, f2 = check_structuring(txs, wallet_address)
    s3, f3 = check_unusual_volumes(txs, token_txs, total_volume)
    s4, f4 = check_risk_addresses(txs, internal_txs, token_txs, wallet_address)

    score += s1 + s2 + s3 + s4
    flags += f1 + f2 + f3 + f4

    score = min(score, 100)

    if score >= 75:
        risk_level = "КРИТИЧЕСКИЙ"
    elif score >= 50:
        risk_level = "ВЫСОКИЙ"
    elif score >= 25:
        risk_level = "СРЕДНИЙ"
    else:
        risk_level = "НИЗКИЙ"

    if not flags:
        flags.append("Подозрительной активности не обнаружено")

    return {
        "score": score,
        "risk_level": risk_level,
        "flags": flags,
        "tx_count": tx_count,
        "total_volume": round(total_volume, 4),
        "details": {
            "rapid_transfers": {"score": s1, "flags": f1},
            "structuring":     {"score": s2, "flags": f2},
            "unusual_volumes": {"score": s3, "flags": f3},
            "risk_addresses":  {"score": s4, "flags": f4},
        }
    }