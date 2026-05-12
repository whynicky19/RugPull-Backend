# Rugpull — Backend

API-сервер для анализа крипто-токенов и кошельков на предмет мошенничества (rug pull, скамы, AML-риски).

---

## Что умеет

- **Анализ смарт-контракта** — проверка верификации, наличия mint/blacklist функций, прав owner
- **Onchain-анализ** — активность транзакций, объём торгов, ликвидность
- **Анализ соцсетей** — поиск упоминаний в Telegram, красные флаги
- **Whale-анализ** — концентрация токенов у крупных держателей
- **AI-вердикт** — итоговая оценка риска 0–100 и текстовый вывод через GPT-4o
- **AML-проверка кошельков** — анализ истории транзакций на связь с миксерами и скамами
- **Авторизация** — регистрация и вход пользователей (JWT)
- **История анализов** — сохранение всех проверок в PostgreSQL

---

## Стек

| Слой | Технология |
|------|-----------|
| Фреймворк | FastAPI |
| База данных | PostgreSQL + SQLAlchemy |
| AI-вердикт | OpenAI GPT-4o |
| Blockchain | Etherscan API + Alchemy |
| Telegram | Telethon |
| Авторизация | JWT (PyJWT) + bcrypt |

---

## Быстрый старт

### 1. Клонировать репозиторий

```bash
git clone https://github.com/whynicky19/RugPull-Backend.git
cd rugpull-backend
```

### 2. Создать виртуальное окружение

```bash
python -m venv venv

# Windows
venv\Scripts\activate

# macOS / Linux
source venv/bin/activate
```

### 3. Установить зависимости

```bash
pip install -r requirements.txt
```

### 4. Настроить переменные окружения

Скопируй `.env.example` в `.env` и заполни значения:

```bash
cp .env.example .env
```

```env
DATABASE_URL=postgresql://postgres:password@localhost/rugpull
ETHERSCAN_API_KEY=...       # https://etherscan.io/apis
ALCHEMY_API_KEY=...         # https://www.alchemy.com
TELEGRAM_API_ID=...         # https://my.telegram.org/apps
TELEGRAM_API_HASH=...
OPENAI_API_KEY=...          # https://platform.openai.com/api-keys
SECRET_KEY=...              # любая случайная строка для JWT
```

### 5. Создать базу данных

```bash
# Убедись, что PostgreSQL запущен, затем создай БД:
psql -U postgres -c "CREATE DATABASE rugpull;"
```

Таблицы создадутся автоматически при первом запуске.

### 6. Запустить сервер

```bash
uvicorn main:app --reload
```

Сервер будет доступен по адресу: **http://localhost:8000**

Интерактивная документация: **http://localhost:8000/docs**

---

## Основные эндпоинты

| Метод | Путь | Описание |
|-------|------|----------|
| `POST` | `/analyze/` | Анализ токена по адресу контракта |
| `GET` | `/analyze/history` | История последних 20 анализов |
| `GET` | `/analyze/by-address/{address}` | Поиск анализа по адресу |
| `POST` | `/aml/` | AML-проверка кошелька |
| `POST` | `/auth/register` | Регистрация пользователя |
| `POST` | `/auth/login` | Вход пользователя |

### Пример запроса

```bash
curl -X POST "http://localhost:8000/analyze/?token_address=0xdAC17F958D2ee523a2206206994597C13D831ec7"
```

### Пример ответа

```json
{
  "token_address": "0xdAC17F958D2ee523a2206206994597C13D831ec7",
  "risk_score": 12,
  "verdict": "Токен является верифицированным контрактом с высокой ликвидностью...",
  "flags": [],
  "details": {
    "contract": { "score": 10, "flags": [] },
    "onchain":  { "score": 15, "flags": [] },
    "social":   { "score": 5,  "flags": [] },
    "whales":   { "score": 10, "flags": [] }
  }
}
```

---

## Как считается риск

```
Итоговый риск = контракт × 30% + onchain × 35% + соцсети × 15% + киты × 20%
```

Дополнительные штрафы:
- Контракт не верифицирован **+15**
- Функция блокировки кошельков **+20**
- Неограниченный mint **+10**

Значения: **0–30** низкий риск · **31–60** средний · **61–100** высокий

---

## Структура проекта

```
rugpull-backend/
├── main.py                  # FastAPI приложение, CORS, роутеры
├── models.py                # SQLAlchemy модели (User, Analysis, AmlAnalysis)
├── db.py                    # Подключение к базе данных
├── deps.py                  # Зависимости (get_current_user и др.)
├── requirements.txt
├── .env.example
│
├── routers/
│   ├── analyze.py           # Анализ токенов
│   ├── aml.py               # AML-проверка кошельков
│   ├── auth.py              # Регистрация и вход
│   └── admin.py             # Административные эндпоинты
│
├── analyzers/
│   ├── contract.py          # Анализ смарт-контракта
│   ├── onchain.py           # Onchain-активность
│   ├── social.py            # Анализ Telegram/соцсетей
│   ├── whales.py            # Анализ крупных держателей
│   └── aml.py               # AML-логика
│
└── services/
    ├── ai_verdict.py        # GPT-4o вердикт
    └── history.py           # Поиск похожих скамов в истории
```

> Не является финансовым советом.
