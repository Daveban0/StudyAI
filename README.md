# 🎓 Study AI — бесплатный умный онлайн-репетитор

Веб-приложение для школьников, студентов и всех, кто хочет учиться:
ИИ-репетитор, решение заданий по фото/PDF, конспекты, тесты, расписание,
статистика и цели. **Полностью бесплатно**: подписок, Premium-тарифов,
донат-пейволлов и платёжных систем в проекте нет.

> ⚠️ **Уведомление об ИИ:** учебные запросы и загружаемые задания
> обрабатываются подключённым внешним AI-сервисом. Все запросы к ИИ идут
> только через backend; API-ключи никогда не передаются в браузер и не
> попадают в логи.

---

## Стек

| Слой | Технологии |
|---|---|
| Backend | Python 3.12, FastAPI, Uvicorn, SQLAlchemy 2 (async), asyncpg, Alembic, Redis, httpx, APScheduler, Pydantic v2, Argon2, JWT, cryptography (Fernet), sympy |
| Frontend | React 18, TypeScript, Vite, Tailwind CSS, React Router, TanStack Query, Zustand, Vitest |
| Инфраструктура | Docker Compose, Nginx (reverse proxy, SSE без буферизации, security headers), PostgreSQL 16, Redis 7 |

## Структура репозитория

```
study-ai/
├── backend/
│   └── app/
│       ├── api/v1/routers/     # HTTP-слой (только роуты)
│       ├── core/               # config, logging, exceptions, redis
│       ├── database/           # session, base, models/, repositories/
│       ├── schemas/            # Pydantic-схемы
│       ├── services/           # бизнес-логика (auth, ai, notes, tests, …)
│       └── main.py             # точка входа FastAPI
├── frontend/src/
│   ├── api/                    # API-клиент (fetch, единые ошибки)
│   ├── components/ layouts/ pages/ store/ hooks/ types/ utils/
│   └── App.tsx main.tsx
├── nginx/nginx.conf            # reverse proxy + security headers
├── docker-compose.yml
├── .env.example                # шаблон окружения
└── README.md
```

Архитектура backend: **`api (routers) → services → repositories → models`**,
взаимодействие с нейросетями изолировано в слое `services/ai/providers`.

---

## Быстрый старт (Docker)

```bash
git clone <repo-url> && cd study-ai
cp .env.example .env            # заполните секреты и настройки ИИ
docker compose up --build -d
```

Сервисы:

| Сервис | Адрес |
|---|---|
| Сайт (через Nginx) | http://localhost:8080 |
| API (напрямую, для отладки) | http://localhost:8000 |
| Swagger (dev) | http://localhost:8000/api/docs |

Проверка работоспособности:

```bash
curl -s http://localhost:8080/api/v1/health | python3 -m json.tool
# ожидается: status=ok, database=ok, redis=ok, ai.chat_model_configured=true
```

Первый администратор создаётся при первом запуске из `.env`:

```bash
INITIAL_ADMIN_EMAIL=admin@example.com
INITIAL_ADMIN_PASSWORD=Очень_Надёжный_Пароль_123
```

---

## Локальная разработка (без Docker)

Нужны: Python 3.12+, Node 20+, PostgreSQL, Redis.

```bash
# Backend
cd backend
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
export DATABASE_URL=postgresql+asyncpg://studyai:studyai@localhost:5432/studyai
export REDIS_URL=redis://localhost:6379/0
uvicorn app.main:app --reload --port 8000

# Frontend (отдельный терминал)
cd frontend
npm install
npm run dev          # http://localhost:5173, /api проксируется на :8000
```

Тесты:

```bash
cd backend && pytest -q          # unit-тесты конфигурации и API
cd frontend && npm run test      # Vitest + Testing Library
cd frontend && npm run typecheck # проверка типов
```

---

## Подключение ИИ по API-ключу (любой провайдер)

Универсальный слой `Adapter/Strategy + Factory` поддерживает три типа:

| `AI_PROVIDER` | Назначение |
|---|---|
| `openai_compatible` | **Любые** OpenAI-совместимые API: OpenRouter, Groq, DeepSeek, Mistral, Together AI, Fireworks, xAI, OpenAI, OpenAI-совместимый Gemini и др. |
| `gemini` | Нативный Google Gemini (Google AI Studio API) |
| `anthropic` | Нативный Anthropic Claude API |

Текстовая (**chat**) и мультимодальная (**vision**) модели настраиваются
раздельно: `AI_VISION_*` по умолчанию наследуют `AI_*`, но могут отличаться
(другой провайдер, ключ, base URL, модель).

### Примеры `.env`

<details>
<summary><b>Google Gemini</b> (бесплатный тариф Google AI Studio)</summary>

```env
AI_PROVIDER=gemini
AI_BASE_URL=https://generativelanguage.googleapis.com/v1beta
AI_API_KEY=ВАШ_GEMINI_КЛЮЧ
AI_CHAT_MODEL=gemini-2.0-flash
AI_VISION_MODEL=gemini-2.0-flash
```
</details>

<details>
<summary><b>Groq</b> (бесплатный тариф)</summary>

```env
AI_PROVIDER=openai_compatible
AI_BASE_URL=https://api.groq.com/openai/v1
AI_API_KEY=ВАШ_GROQ_КЛЮЧ
AI_CHAT_MODEL=llama-3.3-70b-versatile
AI_VISION_MODEL=llama-3.2-90b-vision-preview
```
</details>

<details>
<summary><b>OpenRouter</b> (есть бесплатные модели с суффиксом <code>:free</code>)</summary>

```env
AI_PROVIDER=openai_compatible
AI_BASE_URL=https://openrouter.ai/api/v1
AI_API_KEY=ВАШ_OPENROUTER_КЛЮЧ
AI_CHAT_MODEL=openai/gpt-4o-mini
AI_EXTRA_HEADERS={"HTTP-Referer":"https://your-domain.example","X-Title":"Study AI"}
```
</details>

<details>
<summary><b>DeepSeek</b></summary>

```env
AI_PROVIDER=openai_compatible
AI_BASE_URL=https://api.deepseek.com
AI_API_KEY=ВАШ_DEEPSEEK_КЛЮЧ
AI_CHAT_MODEL=deepseek-chat
```
</details>

<details>
<summary><b>Mistral</b></summary>

```env
AI_PROVIDER=openai_compatible
AI_BASE_URL=https://api.mistral.ai/v1
AI_API_KEY=ВАШ_MISTRAL_КЛЮЧ
AI_CHAT_MODEL=mistral-small-latest
```
</details>

<details>
<summary><b>OpenAI</b></summary>

```env
AI_PROVIDER=openai_compatible
AI_BASE_URL=https://api.openai.com/v1
AI_API_KEY=ВАШ_OPENAI_КЛЮЧ
AI_CHAT_MODEL=gpt-4o-mini
AI_VISION_MODEL=gpt-4o-mini
```
</details>

<details>
<summary><b>Anthropic Claude</b></summary>

```env
AI_PROVIDER=anthropic
AI_BASE_URL=https://api.anthropic.com
AI_API_KEY=ВАШ_ANTHROPIC_КЛЮЧ
AI_CHAT_MODEL=claude-3-5-haiku-latest
AI_VISION_MODEL=claude-3-5-haiku-latest
```
</details>

Остальные переменные ИИ: `AI_TIMEOUT`, `AI_MAX_TOKENS`, `AI_TEMPERATURE`,
`AI_EXTRA_HEADERS` (JSON), `ENCRYPTION_KEY` (Fernet-ключ для шифрования
API-ключей в БД при изменении настроек через админ-панель):

```bash
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

> Настройки ИИ можно менять **без пересборки контейнеров** через
> админ-панель (этап 11): значения в БД имеют приоритет над `.env`,
> есть кнопка сброса к `.env`. Ключи в БД хранятся зашифрованными
> и всегда маскируются в интерфейсе и ответах API.

### Если vision-модель не настроена

Разбор **фото** сообщит, что vision-модель не настроена, а разбор
**PDF/TXT/MD** продолжит работать через текстовую модель.

---

## Лимиты и защита от перегрузки

* Дневные/часовые лимиты ИИ-запросов (`AI_DAILY_LIMIT_PER_USER`,
  `AI_HOURLY_LIMIT_PER_USER`) — одинаковые для всех пользователей,
  хранятся/учитываются в Redis; в БД таблица `system_settings`
  имеет приоритет над `.env` (настраивается в админке, этап 11).
* Rate limiting на регистрацию/вход (`AUTH_RATE_LIMIT_PER_MINUTE`).
* Никаких платёжных систем: лимиты **не** зависят от оплаты.

---

## Безопасность

* JWT (access/refresh, HttpOnly-cookies, ротация, CSRF-защита) — этап 3;
* Argon2-хеши паролей, rate limit на вход/регистрацию;
* проверка владельца (`user_id`) для каждого ресурса (защита от IDOR);
* санитизация Markdown/HTML, строгий CSP, security headers (Nginx + FastAPI);
* SSRF-защита `AI_BASE_URL` при сохранении через админку;
* API-ключи ИИ: только backend, шифрование Fernet в БД, маскирование, запрет логирования;
* строгая валидация Pydantic на входе, единые ошибки без stack trace;
* проверка типа/размера/сигнатуры файлов, удаление EXIF, защита от path traversal;
* скрипты резервного копирования PostgreSQL — этап 12 (`scripts/backup.sh`, `scripts/restore.sh`).

---

## Статус этапов

| # | Этап | Статус |
|---|---|---|
| 1 | Каркас монорепозитория, конфигурация, Docker Compose, Nginx | ✅ |
| 2 | PostgreSQL, модели, репозитории, Alembic, Redis | ⏳ |
| 3 | Аутентификация, JWT/CSRF, layout/лендинг/темы | ⏳ |
| 4 | Онбординг, профиль, предметы, настройки | ⏳ |
| 5 | AI-провайдеры + чат репетитора (SSE, KaTeX, sympy) | ⏳ |
| 6 | Решение по фото/PDF/тексту | ⏳ |
| 7 | Конспекты (+ экспорт в PDF) | ⏳ |
| 8 | Тесты и тренировки | ⏳ |
| 9 | Расписание, APScheduler, уведомления | ⏳ |
| 10 | Статистика, цели, дашборд | ⏳ |
| 11 | Админ-панель | ⏳ |
| 12 | Тесты, аудит, бэкапы, документация | ⏳ |

---

## Лицензия

Частный учебный проект.
