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
│       ├── services/           # бизнес-логика: auth, users, ai, vision,
│       │                       #   documents, notes, quizzes, schedule,
│       │                       #   scheduler, stats, goals, study, admin
│       ├── utils/              # PDF-экспорт, SSRF-проверки URL
│       ├── cli.py              # python -m app.cli create-admin
│       └── main.py             # точка входа FastAPI
├── frontend/src/
│   ├── api/                    # API-клиент (fetch, единые ошибки)
│   ├── components/ layouts/ pages/ store/ hooks/ types/ utils/
│   └── App.tsx main.tsx
├── nginx/nginx.conf            # reverse proxy + security headers
├── scripts/                    # backup.sh, restore.sh, backup-cron.example
├── docker-compose.yml
├── .env.example                # шаблон окружения
└── README.md
```

Архитектура backend: **`api (routers) → services → repositories → models`**,
взаимодействие с нейросетями изолировано в слое `services/ai/providers`.

---

## Публичный сайт без сервера: GitHub Codespaces

Проекту нужны Python-бэкенд, PostgreSQL и Redis, поэтому **GitHub Pages его не запустит**
(Pages отдаёт только статические файлы). Самый быстрый способ получить обычный сайт
в отдельной вкладке — GitHub Codespaces: там уже настроен `.devcontainer`.

1. Откройте репозиторий → **Code ▾ → Codespaces → Create codespace on main**.
2. Дождитесь окончания подготовки: контейнер сам выполнит `.devcontainer/start.sh`
   (создаст `.env` со случайными секретами, соберёт образы, поднимет стек).
3. Вкладка **Ports** → порт **8080** → **Open in Browser** (или иконка 🌐).
   Получится адрес вида `https://<имя>-8080.app.github.dev` — открывается в отдельной
   вкладке и на телефоне, cookie работают как на обычном сайте.

Вход администратора по умолчанию: `admin@example.com` / `StudyAdmin123`.

Чтобы заработали ИИ-функции (чат, объяснения, генерация тестов), добавьте ключ
провайдера: **GitHub → Settings → Codespaces → Secrets → New secret** с именем
`AI_API_KEY` (и при необходимости `AI_BASE_URL`, `AI_CHAT_MODEL`). Без ключа всё
остальное — расписание, конспекты, цели, статистика, админка — работает.

Если Codespaces недоступен, тот же результат даёт любой VPS:
`cp .env.example .env` → заполнить секреты → `docker compose up -d --build`
(см. следующий раздел).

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
INITIAL_ADMIN_PASSWORD=Очень_Надёжный_Пароль_123   # минимум 8 символов
```

Bootstrap идемпотентен: если пользователь с таким email уже есть, ему просто
выдаётся роль `admin`. Альтернатива без правки `.env` — CLI (пароль вводится
скрыто и не попадает в логи):

```bash
docker compose exec backend python -m app.cli create-admin \
  --email admin@example.com --name "Администратор"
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
cd backend && pytest -q          # 175 тестов: конфигурация, API, миграции, ИИ-адаптеры
cd frontend && npm run test      # 51 тест Vitest + Testing Library
cd frontend && npm run typecheck # tsc --noEmit
cd frontend && npm run build     # production-сборка Vite
```

Backend-тесты поднимают настоящий PostgreSQL (`pgserver`), накатывают реальные
Alembic-миграции и подменяют Redis на `fakeredis` — внешняя сеть и реальные
ключи ИИ не нужны. ИИ-провайдеры тестируются на `httpx.MockTransport`.

---

## Подключение ИИ по API-ключу (любой провайдер)

### Самый простой путь: один ключ в админке

Откройте **Админка → ИИ** и вставьте ключ в единственное поле. Выбирать
провайдера, адрес API и модель не нужно: они определяются по префиксу ключа,
затем выполняется реальный тестовый запрос — и только если он удался, ключ
сохраняется (зашифрованным, для чата и для фото сразу).

| Префикс ключа | Провайдер | Модели по умолчанию |
|---|---|---|
| `arena-…` | **Arena API** (OpenAI-совместимый шлюз) | подбирается автоматически |
| `AIza…` | Google Gemini | gemini-2.0-flash |
| `gsk_…` | Groq | llama-3.3-70b-versatile / llama-3.2-90b-vision-preview |
| `sk-or-…` | OpenRouter | openai/gpt-4o-mini |
| `sk-ant-…` | Anthropic | claude-3-5-haiku-latest |
| `sk-…` | OpenAI | gpt-4o-mini |
| `xai-…` | xAI | grok-2-latest |

**Arena API.** Ключи вида `arena-…` подключаются тем же полем: адрес по умолчанию
`https://api.arena.ai/v1` (переопределяется переменной `ARENA_BASE_URL`), модель
выбирается автоматически из списка моделей шлюза (`/models`), исключая
embedding/whisper/tts. Если у вашего аккаунта другой адрес — раскройте блок
«Arena API или свой шлюз» под полем ключа и укажите адрес и (необязательно) модель.

Свой шлюз (DeepSeek, Mistral, внутренний прокси) подключается так же: вставьте
ключ, укажите адрес API — модель подберётся сама. Всё остальное (провайдер,
таймауты, температура) доступно в блоке «Расширенные настройки».

### Ручная настройка через `.env`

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

### Админ-панель (`/app/admin`, роль `admin`)

| Раздел | Что делает |
|---|---|
| Обзор | пользователи (всего / активные за 30 дней / заблокированные), запросы ИИ и тесты за сегодня, состояние PostgreSQL/Redis, планировщика и настроек ИИ, последние 5 ошибок |
| ИИ-провайдер | отдельно для **chat** и **vision**: провайдер, base URL, модель, ключ, таймаут, температура, max tokens, доп. заголовки; кнопки «Сохранить», «Проверить соединение» (реальный запрос к провайдеру) и «Сбросить к .env» |
| Лимиты | дневной/часовой лимит ИИ-запросов на пользователя и лимит попыток входа — сохраняются в `system_settings` и сразу применяются ко всем |
| Пользователи | поиск по имени/email, пагинация, блокировка/разблокировка, выдача и снятие роли администратора |
| Объявления | рассылка всем незаблокированным пользователям (приходит в «колокольчик»), история и включение/выключение |

Правила безопасности админки:

* ключ ИИ возвращается только маской (`sk-a***1234`) и флагом «настроен»;
  в БД хранится шифротекст Fernet (`ENCRYPTION_KEY`);
* при сохранении base URL выполняется SSRF-проверка: только `http/https`,
  запрещены loopback, приватные IP, link-local (169.254.169.254), служебные
  имена (`localhost`, `*.internal`, `*.local`) и логин/пароль в URL;
* администратор не может заблокировать или разжаловать себя;
* «Проверить соединение» использует сохранённые ключи, если поле ключа пустое,
  и ничего не сохраняет при проверке черновика.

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

Сессия устроена так, чтобы работать даже в урезанном окружении (встроенное окно,
жёсткая блокировка cookie):

* основной путь — access-JWT в HttpOnly-куке (`sa_access`, path=/api) + CSRF-защита;
* резерв — refresh-токен в HttpOnly-куке (`sa_refresh`, path=/api). Он хранится в БД
  хешем, отзывается при выходе и ротации, поэтому API принимает его как подтверждение
  сессии, если access-кука не сохранилась. CSRF для POST/PUT/PATCH/DELETE проверяется
  в любом случае (кроме запросов с `X-Auth-Mode: bearer`, который нельзя выставить
  cross-site формой);
* клиент дополнительно умеет работать вообще без cookie: получает токены в теле ответа,
  хранит их в `localStorage`/`sessionStorage`, а если Storage запрещён — в URL-фрагменте
  (`#access=…`, не уходит на сервер), и отправляет `Authorization: Bearer …`.


* JWT (access/refresh, HttpOnly-cookies, ротация, CSRF-защита) — этап 3;
* резервный режим без cookie: `/auth/*` возвращает `access_token`/`refresh_token`
  в теле ответа, клиент хранит их в `localStorage` (fallback `sessionStorage`)
  и отправляет `Authorization: Bearer …`. Нужно для окружений, где браузер
  блокирует cookie внутри iframe (превью). CSRF для таких запросов не нужен:
  кастомный заголовок `X-Auth-Mode: bearer` нельзя выставить cross-site формой;
* Argon2-хеши паролей, rate limit на вход/регистрацию;
* проверка владельца (`user_id`) для каждого ресурса (защита от IDOR);
* санитизация Markdown/HTML, строгий CSP, security headers (Nginx + FastAPI);
* SSRF-защита `AI_BASE_URL` при сохранении через админку;
* API-ключи ИИ: только backend, шифрование Fernet в БД, маскирование, запрет логирования;
* строгая валидация Pydantic на входе, единые ошибки без stack trace;
* проверка типа/размера/сигнатуры файлов, удаление EXIF, защита от path traversal;
* скрипты резервного копирования PostgreSQL — этап 12 (`scripts/backup.sh`, `scripts/restore.sh`).

---

## Резервное копирование

```bash
# копия БД в ./backups (custom-формат pg_dump, сама сжата)
./scripts/backup.sh

# свой каталог и срок хранения
BACKUP_DIR=/mnt/backups RETENTION_DAYS=30 ./scripts/backup.sh

# восстановление (заменит текущие данные!)
docker compose stop backend
./scripts/restore.sh backups/studyai-20261213-033000.dump
docker compose start backend
```

Скрипт сам выбирает способ: `docker compose exec postgres pg_dump` (если
контейнер запущен) или локальный `pg_dump`. Ротация старых копий — по
`RETENTION_DAYS` (по умолчанию 14 дней). Пример cron/systemd — в
`scripts/backup-cron.example`.

---

## Обновление и production-заметки

```bash
git pull
docker compose build
docker compose up -d          # backend сам применит alembic upgrade head
```

* миграции выполняет `backend/docker-entrypoint.sh` после ожидания PostgreSQL,
  поэтому ручной `alembic upgrade` при деплое не нужен;
* для HTTPS поставьте приложение за TLS-прокси и включите `COOKIE_SECURE=true`
  и `ENVIRONMENT=production` (Swagger `/api/docs` в production отключается);
* смените все секреты из `.env.example` (`JWT_SECRET`, `POSTGRES_PASSWORD`,
  `ENCRYPTION_KEY`), уберите порты `5432:5432` и `8000:8000` из
  `docker-compose.yml` в закрытом контуре;
* логи контейнеров ограничены 10 МБ × 3 файла;
* проверка после обновления: `curl -s localhost:8080/api/v1/health`.

---

## Мобильное приложение

Есть два способа «поставить приложение на телефон». Сервер при этом остаётся
один и тот же — оба варианта работают с развёрнутым сайтом.

### 1. Установка как приложение (PWA, работает сразу)

Откройте сайт в Chrome на Android → меню ⋮ → **«Установить приложение»**
(на iPhone: «Поделиться» → «На экран "Домой"»). Появится иконка Study AI,
приложение открывается без адресной строки, поддерживает офлайн-оболочку
(страница откроется даже без сети, данные — из API).

Что внутри: `frontend/public/manifest.webmanifest` (иконки, shortcuts,
standalone-режим) и `frontend/public/sw.js` (кеш оболочки; `/api/**` никогда
не кешируется).

### 2. APK-файл (нативная оболочка, собирается в GitHub Actions)

Android SDK нет в песочнице, поэтому APK собирается на вашем GitHub —
бесплатно и без локальной установки Android Studio:

1. Actions → **Android APK** → **Run workflow**.
2. В поле `app_url` укажите адрес развёрнутого сайта (например
   `https://ваш-код-8080.app.github.dev`), версия — по желанию.
3. Дождитесь зелёной галочки (~5 минут). APK публикуется автоматически в
   **Releases** (тег `apk-v<версия>`) — с телефона скачивается в один тап;
   копия лежит и в **Artifacts** запуска.
4. На телефоне откройте файл и разрешите установку из этого источника.

Готовый APK текущей сборки:
`https://github.com/Daveban0/StudyAI/releases/latest` — файл `study-ai-<версия>.apk`.
Приложение открывает сайт по адресу, указанному при сборке: если Codespace
«уснул», первый запуск может подождать 30–60 секунд, пока он проснётся.

Приложение — обёртка Capacitor (`frontend/capacitor.config.ts`), которая
открывает сайт в нативной оболочке. Адрес «зашит» в APK на этапе сборки:
чтобы сменить домен, запустите workflow с новым `app_url`.

Локальная сборка (если установлен Android SDK): `APP_URL="https://…" npm run
build && npx cap add android && cd android && ./gradlew assembleDebug`.

## Статус этапов

| # | Этап | Статус | Проверка |
|---|---|---|---|
| 1 | Каркас монорепозитория, конфигурация, Docker Compose, Nginx | ✅ | сборка/линт, health-эндпоинт |
| 2 | PostgreSQL, модели (20 таблиц), репозитории, Alembic, Redis | ✅ | миграции up/down/up, тесты репозиториев |
| 3 | Аутентификация, JWT/CSRF, layout/лендинг/темы | ✅ | API-тесты, UI-тесты, typecheck |
| 4 | Онбординг, профиль, предметы, настройки | ✅ | API-тесты, UI-тесты |
| 5 | AI-провайдеры + чат репетитора (SSE, KaTeX, sympy) | ✅ | MockTransport-тесты, SSE-тесты |
| 6 | Решение по фото/PDF/тексту | ✅ | тесты загрузки/vision |
| 7 | Конспекты (+ экспорт в PDF) | ✅ | API-тесты, PDF-тест |
| 8 | Тесты и тренировки | ✅ | API-тесты, UI-тесты |
| 9 | Расписание, APScheduler, уведомления | ✅ | API-тесты планировщика |
| 10 | Статистика, цели, дашборд | ✅ | API-тесты, UI-тесты |
| 11 | Админ-панель | ✅ | 33 API-теста + 9 UI-тестов |
| 12 | Тесты, аудит, бэкапы, документация | ✅ | 175 backend + 51 frontend, build, smoke 29/29 |

### Что проверено в этой среде

* **Проверено:** backend-тесты на реальном PostgreSQL 16 с Alembic-миграциями,
  frontend-тесты, `tsc --noEmit`, `vite build`; сквозной smoke на живом стеке
  (PostgreSQL + Redis + backend + Vite-прокси): 29/29 проверок — регистрация,
  чат-сессия, цели, время обучения, конспект + PDF, расписание и напоминания,
  статистика, вход админа, маскировка ключа, SSRF-блокировка, тест соединения,
  сброс к `.env`, лимиты, объявление и его доставка, запрет админки ученику;
  `scripts/backup.sh` и `scripts/restore.sh` проверены на живой базе.
* **Требует проверки на вашем сервере:** `docker compose up --build` и Nginx
  (Docker-демона и бинарника nginx в среде разработки нет), реальные запросы
  к выбранному AI-провайдеру (в песочнице провайдер недоступен — проверка
  соединения честно вернула ошибку сети), HTTPS-куки.
* **Требует проверки на вашем сервере:** `docker compose up --build` и Nginx
  (Docker-демона и бинарника nginx в среде разработки нет), реальные запросы
  к выбранному AI-провайдеру, HTTPS-куки, восстановление из бэкапа.

---

## Устранение неполадок

| Симптом | Причина / решение |
|---|---|
| `health` → `redis: error` | Redis не запущен: `docker compose up -d redis`, проверьте `REDIS_URL` |
| 503 «ИИ не настроен» | не заданы `AI_CHAT_MODEL`/`AI_API_KEY` (или сохранённые в админке) |
| 503 на фото | не задана `AI_VISION_MODEL`; PDF/TXT работают через chat-модель |
| 429 «лимит исчерпан» | поднимите лимиты в админке или дождитесь окна сброса |
| «ENCRYPTION_KEY не настроен» | сгенерируйте Fernet-ключ и перезапустите backend |
| 403 CSRF | фронтенд должен получить `/api/v1/auth/csrf`; проверьте, что домен и порт совпадают |
| пустой PDF | в образе нет шрифтов DejaVu (в Dockerfile они устанавливаются) |

---

## Лицензия

Частный учебный проект.
