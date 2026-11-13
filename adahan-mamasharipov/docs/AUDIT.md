# FixFlow — рабочий аудит (Фаза 0)

> Рабочий файл. НЕ для сдачи: удалить перед подачей PR (DEL-04 не предусматривает AUDIT.md).
> Дата аудита: 2026-11-13. Источник истины: `FixFlow_Requirements_RU.pdf` v2.0.
> Статусы: **OK** — соответствует и проверено запуском/чтением; **PARTIAL** — есть часть; **MISSING** — нет;
> **WRONG** — есть, но противоречит требованию или не работает.
> Метод: чтение всего кода + фактические запуски (см. «Результаты запусков»). Комментарии/README/docs предыдущего агента за доказательство не считались.

## 0. Результаты запусков (факт)

| Проверка | Результат |
|---|---|
| `docker compose build backend` | **FAIL**: `hatchling: Readme file does not exist: README.md` (Dockerfile копирует только pyproject.toml, затем `uv pip install -e .`). Образ backend не собирается → `docker compose up` невозможен |
| `docker compose build web` | Контекст сборки >540 МБ (нет `.dockerignore`: уходят `node_modules`, `.next`); за 280 с не завершился. Dockerfile ставит `bun install` без `--frozen-lockfile`, bun 1.1 |
| `alembic upgrade head` на чистой БД | PASS (создаётся 1 миграция, включая `btree_gist` и EXCLUDE) |
| `alembic check` (модели ↔ миграция) | **FAIL**: дрейф схемы (см. §2) |
| seed (`python -m app.seed.seed_data`) | PASS, но создаёт: 2 орг., 5 юзеров, 1 техник, 2 категории, 1 объект, 1 оборудование, 2 товара, 1 план, **1 заявка** |
| seed повторно | PASS (пропускает, т.к. «уже есть любая организация») |
| backend `uv sync --frozen` | PASS, но **не ставит ruff/pytest** (они в `[project.optional-dependencies]`, а не в dev-группе) → `uv run ruff` = «program not found» |
| `ruff check` (через uvx) | **FAIL**: 190 ошибок (64 I001, 55 F401, 22 UP017, **21 F821 undefined-name**, 8 E712 …) |
| `ruff format --check` | **FAIL**: 68 из 70 файлов требуют форматирования |
| `ty check` (через uvx; в зависимостях ty нет) | **FAIL**: 36 диагностик |
| `pytest -q` (с `--extra dev`) | PASS: 9 passed, но тесты пустые по смыслу (см. QA-01); без `TEST_DATABASE_URL` |
| web `bun install --frozen-lockfile` | PASS |
| web `bun run lint` | **FAIL**: `next lint` интерактивно спрашивает конфиг ESLint (конфига нет), exit 1 |
| web `bun run typecheck` | PASS |
| web `bun run test:ci` | **FAIL**: `No test files found`, exit 1 (тестов нет вообще) |
| web `bun run build` | PASS (на Next **15.1.0**, а не 16.x) |
| mobile (`flutter pub get/analyze/test/build apk`) | **НЕ ЗАПУЩЕНО**: `flutter`, `dart`, `java` на машине не установлены. Статически: Android-проект неполный (есть только `app/build.gradle` и `AndroidManifest.xml`, нет `settings.gradle`, gradle wrapper, `MainActivity`), `pubspec.lock` отсутствует → сборка APK заведомо невозможна |
| Живое зондирование API (одноразовая БД, 5 ролей) | Результаты вошли в таблицу ниже, пометка «[probe]» |

Живые находки [probe] (порт 8011, БД `fixflow_audit`, удалена после проверки):
1. 12 неверных логинов подряд → 12×401, ограничения частоты нет (SEC-03).
2. `POST /requests` с несуществующими `category_id`/`asset_id` → **500 DATABASE_ERROR** (FK), а не 4xx; чужой `asset_id` из другой орг. прошёл бы (проверки нет) (ASSET-03).
3. Техник видит **все** заявки организации (`total=3`, ничего не назначено) (ROLE-03).
4. Клиент (не техник, не диспетчер) через `POST /requests/{id}/status` перевёл `ACCEPTED→TRIAGED` — **200** (LIFE-01/ROLE-04).
5. Параллельные пересекающиеся назначения одному технику: один 200, второй **409 SCHEDULE_CONFLICT** через БД-ограничение — **работает** (SCHED-03/04).
6. После `ACCEPTED` техником статус записи `assignments.status` остаётся `SCHEDULED` (расхождение request/assignment).
7. Смета создаётся сразу `AWAITING_APPROVAL`; `61 мин × 100001 тыйын/ч` → 101667 (усечение `int(float)`, настоящее 101667.7) (DATA-04/EST-05).
8. **Другой** клиент организации (`cross@`, не автор заявки) одобрил смету → 200 (EST-03/ROLE-03).
9. **Любая** загрузка файла → **500**: `type "file_type_enum" does not exist` (модель ждёт PG ENUM, миграция создала VARCHAR). Перед падением файл уже записан на диск и остаётся сиротой (3 файла найдено) (COMM-05, SEC-04, LIFE-05). Тот же дефект у `notifications.notification_type` → SLA-эскалация упадёт при создании уведомления.
10. Повтор заметки с тем же `client_command_id` и **другим** текстом → 200 со старой заметкой, а не 409 (API-03).
11. `GET /reports/dashboard` возвращает захардкоженные значения (utilization 68.5, «Default Tech», category «Electrical»=5, 14 дней по «2 создано/1 завершено») (REPORT-01..05).
12. `/auth/logout` — 404 (AUTH-01). Неизвестные маршруты возвращают `{"detail": ...}`, а не общий формат ошибки (API-01).
13. `POST /estimates` / `/notes` для несуществующей заявки → 500 (FK) (API-01).

## 1. Таблица по ID требований

| ID | Статус | Где в коде | Что не так | Что сделать |
|---|---|---|---|---|
| PROD-01 | PARTIAL | вся система | Каркас есть, ключевые цепочки (заявка→фото→завершение→отчёты) нерабочие | Довести по фазам |
| PROD-02 | WRONG | reports.py, dispatcher/page.tsx, schedule/page.tsx, mobile | Захардкоженные отчёты, список техников, мобильный клиент-скелет → запрещённые заглушки | Убрать все заглушки, реальные endpoint'ы |
| PROD-03 | PARTIAL | все роутеры фильтруют по `organization_id` | Нет БД-гарантий (составные FK); `asset_id/category_id/request_id` из тела не проверяются на принадлежность орг. (estimates, notes, files, requests, PM); отчёты фейковые | Составные FK/проверки владения + тесты изоляции |
| PROD-04 | PARTIAL | web | UI есть, но не завершён (нет деталей заявки и др.), `alert()` | WEB-фаза |
| PROD-05 | OK | — | Платных сервисов нет | — |
| ROLE-01 | PARTIAL | RoleEnum, web pages | Роли есть; кабинеты неполные; Android — скелет | Фазы web/mobile |
| ROLE-02 | PARTIAL | deps.get_current_membership | Явный `X-Organization-ID` работает; но при одном членстве молча подставляется, `/auth/me.active_organization_id` игнорирует заголовок; JWT несёт `org_id`/`role`, которые не используются | Оставить заголовок как единственный источник, убрать лишние claims |
| ROLE-03 | WRONG | requests.py, notes.py, files.py | Техник видит все заявки орг. [probe]; заметки/файлы по `request_id` без проверки владения (клиент читает публичные заметки/скачивает файлы чужих заявок в своей орг.) | Row-level scope по роли: клиент=автор, техник=назначенные |
| ROLE-04 | WRONG | state_machine.py, estimates.py | Переходы `→TRIAGED`, `→BLOCKED`, `→SCHEDULED` без проверки роли; ACCEPT/START не проверяют, что техник — назначенный; решение по смете без проверки владельца | Матрица прав (переход×роль×владение), 403 вместо 400 |
| ROLE-05 | PARTIAL | deps.get_current_user | Неактивный user отклоняется (проверка на каждом запросе — ок); нет endpoint отключения; новое назначение проверяет `TechnicianProfile.is_active`, но не `membership.is_active` | Endpoint деактивации + тесты |
| TECH-01 | PARTIAL | pyproject.toml | Py3.13/FastAPI/SA2/Alembic/Pydantic2/uv есть; dev-инструменты в extras (не ставятся `uv sync`), `ty` отсутствует, зависимости без верхних границ, `psycopg` лишний | `[dependency-groups] dev`, добавить `ty`, ruff-конфиг, чистка |
| TECH-02 | WRONG | web/package.json | **Next 15.1.0** вместо 16.x; `next lint` без конфига; TS-версия не зафиксирована (`^5.7.2`→5.9.3); нет proxy.ts | Апгрейд на Next 16, flat ESLint config, пиннинг |
| TECH-03 | WRONG | mobile/ | Нет согласованного state management (setState + статические классы); хранилище — SharedPreferences, не БД; Android-проект неполный | Выбрать Riverpod + drift, пересобрать проект (`flutter create`) |
| TECH-04 | WRONG | compose.yaml (×2), Dockerfile'ы | Backend-образ не собирается [запуск]; web-образ без `.dockerignore`; две расходящиеся копии compose (корень и `adahan-mamasharipov/`); миграции/seed не автоматизированы | Починить образы, одна compose.yaml, `alembic upgrade` в entrypoint |
| TECH-05 | PARTIAL | uv.lock, bun.lock есть | Нет `pubspec.lock`; `.env.example` дублируется в корне и в папке; `.env` не закоммичен (ок) | Сгенерировать pubspec.lock, один `.env.example` |
| TECH-06 | PARTIAL | alembic/versions/001 | Одна миграция «на всё», дрейф с моделями (§2); перезапуск БД сохраняет данные (volume) | Пересоздать/исправить миграции, `alembic check` в тестах |
| TECH-07 | PARTIAL | health.py, compose | live/ready есть; ready отдаёт текст исключения БД (SEC-06); `depends_on: service_healthy` без sleep — ок, но backend не собирается | Исправить Dockerfile, убрать утечку |
| TECH-08 | OK | — | Лицензии допустимы | — |
| DATA-01 | PARTIAL | models/ | Все сущности есть, но нет истории состояний заявки/назначений/SLA-событий; в БД типы расходятся с моделями | Добавить `RequestStatusHistory`, `SlaEvent`, `StockMovement` |
| DATA-02 | PARTIAL | models/ | `organization_id` не во всех таблицах (EstimateLine, TechnicianSkill, TechnicianAvailability); нет составных FK, запрещающих межорг. связи; нет истории состояний | Составные FK `(org_id, id)`, history-таблицы |
| DATA-03 | PARTIAL | models, sla_service | `timestamptz` везде — ок; наивные datetime из клиента не отвергаются; TZ-контекст назначения не хранится; невалидный IANA-tz в настройках орг. → 500 в SLA | Валидация tz/aware-datetime, хранить `timezone` в Assignment |
| DATA-04 | WRONG | estimates.py:`int((minutes/60.0)*rate)` | float в расчёте суммы, усечение; нет явной валюты KGS; нет детерминированного округления | Целочисленная арифметика + round-half-up, константа валюты |
| DATA-05 | PARTIAL | миграция | Есть EXCLUDE на назначения и CHECK остатка (проверено); нет: UNIQUE на (plan,date) для PM, «одна активная смета», «одно активное назначение на заявку», межорг. FK, переходы состояний не под `FOR UPDATE` | Добавить ограничения |
| DATA-06 | PARTIAL | models/ | `is_active` есть, но `ondelete=CASCADE` у orgs→audit/requests→assignments/notes/files, assets→history уничтожает историю | RESTRICT/SET NULL, soft-delete |
| AUTH-01 | PARTIAL | auth.py | Login есть; **logout отсутствует** [probe]; сессии не хранятся | Таблица сессий + logout |
| AUTH-02 | PARTIAL | security.py | bcrypt — ок; JWT 240 мин; нет отзыва; дефолтный `SECRET_KEY` зашит в коде | Серверные сессии (jti), обязательный SECRET_KEY |
| AUTH-03 | PARTIAL | deps.py, auth.py:switch-org | Членство проверяется в каждом запросе — ок; `/auth/switch-org` выдаёт токен, который сервер игнорирует (вводит в заблуждение); в web кэш/localStorage не очищается | Переделать на явный заголовок + очистку кэша |
| AUTH-04 | PARTIAL | auth.py:/me | `/auth/me` есть; web/mobile не обрабатывают истечение сессии (web бросает `Error`, mobile глотает) | Единый обработчик 401, сохранение очереди |
| AUTH-05 | PARTIAL | core/audit.py, auth.py | Аудит LOGIN_FAILED/SUCCESS есть (failed — с `organization_id=NULL`, невидим в ленте орг.); нет аудита отключения, смены ролей, отзыва сессий; санитайзер по подстроке ключа поверхностный | Аудит всех перечисленных действий |
| ORG-01 | PARTIAL | organizations.py | Только PUT настроек; нет профилей/навыков техников, активации сотрудников, обновления категорий; `is_active` орг. можно выставить из тела | Полный набор admin-endpoint'ов |
| ORG-02 | PARTIAL | models/organization.py | JSONB без схемы/валидации; **SLA игнорирует** `business_hours` | Типизированная схема интервалов+праздники, использовать в SLA |
| ORG-03 | PARTIAL | category.py | Модель есть; нет update/deactivate; `required_skills` — свободные строки, не связаны с таблицей навыков; новые заявки на неактивную категорию не блокируются | Справочник навыков, правила активности |
| ORG-04 | PARTIAL | organizations.py:POST /members | Добавление по `user_id` (несуществующий → 500), нет смены роли/деактивации; глобальной роли нет — ок | Endpoint'ы смены роли/статуса, валидация |
| ORG-05 | PARTIAL | audit.py | Аудит пишется лишь для части действий; неизменяемость не обеспечена в БД; `limit` не ограничен; нет before/after по категориям/инвентарю | Триггер запрета UPDATE/DELETE, покрытие всех admin-действий, пагинация |
| ASSET-01 | PARTIAL | properties.py | Создание есть; нет редактирования; владелец один (`customer_id`) | Дополнить |
| ASSET-02 | PARTIAL | assets.py | Создание есть; нет update/списания; код уникален (проверка Python + БД) | Update, retire |
| ASSET-03 | WRONG | requests.py:create | Свойство проверяется, **категория и оборудование — нет** (500 или чужая орг. через FK) [probe] | Проверять все ID на орг./объект/активность |
| ASSET-04 | MISSING | AssetServiceHistory | Модель никогда не пишется и не читается; endpoint'а истории нет | Реализовать из назначений/материалов/файлов |
| ASSET-05 | MISSING | — | Нет страницы/endpoint'а оборудования (открытые работы, последнее/следующее ТО) | Реализовать |
| REQ-01 | PARTIAL | requests.py | Нет приёма до 3 изображений; окно визита не валидируется (end>start) | Проверки + загрузка |
| REQ-02 | PARTIAL | schemas/request.py | Серверные пределы 5–120/20–3000 есть; в web не проверено | Единые проверки |
| REQ-03 | PARTIAL | requests.py:triage | Причина смены приоритета не обязательна и не аудируется; `duplicate_of_id`/`category_id` не проверяются на орг.; SLA не пересчитывается | Доработать |
| REQ-04 | PARTIAL | requests.py:list | Пагинация и часть фильтров есть; поиск не по ID/адресу; нет фильтров техник/объект; нет сортировок; `sla_status` — устаревшее хранимое значение | Переписать список |
| REQ-05 | PARTIAL | schemas/request.py | Ответ без техника, визита, сметы, SLA-остатка, материалов, вложений, истории, разрешённых действий | Расширить DTO + timeline |
| REQ-06 | PARTIAL | requests.py | Фильтр клиента по автору — ок; перенос между орг. невозможен (нет endpoint'а) | Тесты |
| LIFE-01 | PARTIAL | state_machine.py:VALID_TRANSITIONS | Карта переходов совпадает с документом; но enforcement обходится (LIFE-02/03/04) | Единый сервис переходов с матрицей прав |
| LIFE-02 | WRONG | requests.py:/status | `TRIAGED→SCHEDULED` доступен без назначения/времени/техника; ACCEPT не проверяет «назначенный» техник; назначение не меняет статус на ACCEPTED [probe] | Переходы только через доменные команды |
| LIFE-03 | WRONG | assignments.py:reject | Отказ идёт мимо state machine и аудита, не пишет причину в историю; нет снятия/переноса диспетчером | Команды reject/unassign/reschedule атомарно |
| LIFE-04 | PARTIAL | state_machine.py | Причина BLOCKED требуется, но роль не проверяется; заметка при BLOCKED→IN_PROGRESS нигде не сохраняется; «принявший» техник не проверяется | Доработать |
| LIFE-05 | WRONG | state_machine.py | Фото-проверка есть, но загрузка фото сломана (500) [probe]; «корректно учтённые материалы» не проверяются | Починить файлы, проверить материалы |
| LIFE-06 | PARTIAL | state_machine.py | Роли close/reopen проверены; `REOPENED→TRIAGED` доступно любой роли | Ограничить диспетчером/админом |
| LIFE-07 | PARTIAL | state_machine.py | Правила отмены/конечности соблюдены; ошибки роли — 400 вместо 403; клиент может отменить только свою (через фильтр) | Коды ошибок |
| LIFE-08 | PARTIAL | state_machine.py | Состояние+аудит в одной транзакции — ок; нет `SELECT … FOR UPDATE`/CAS по исходному статусу → гонки | Блокировка строки заявки |
| LIFE-09 | PARTIAL | web | API не отдаёт разрешённые действия; UI не скрывает недоступные | `allowed_actions` в DTO |
| SCHED-01 | PARTIAL | technician.py | Модели есть; API для профилей/навыков/доступности/отпусков нет | Реализовать |
| SCHED-02 | PARTIAL | schedule_service.py, CHECK | ≥30 мин, end>start, не в прошлом — ок; **доступность и отпуск не проверяются** (в коде лишь комментарий) | Проверка доступности/отсутствий |
| SCHED-03 | OK | миграция:`assignment_no_overlap` | EXCLUDE gist `tstzrange(...,'[)')` по активным статусам, проверено живым запуском [probe] | Сохранить; добавить тест |
| SCHED-04 | OK | БД-ограничение + handler 23P01→409 | Параллельный тест: 200 + 409 [probe]. Замечание: Python-pre-check с `FOR UPDATE` лишний; обработка опирается на подстроку в тексте ошибки | Перевести на явный перехват `ExclusionViolation`; тест на гонку |
| SCHED-05 | MISSING | — | Нет endpoint'а кандидатов (доступность/навыки/нагрузка/причины отказа); нет переноса/снятия; уведомление о назначении не создаётся | Реализовать |
| SCHED-06 | PARTIAL | AssignmentStatusEnum | Статусы REJECTED/CANCELED сохраняются, но потока переназначения нет | Реализовать |
| SCHED-07 | WRONG | dispatcher/schedule/page.tsx | День/неделя есть, но список техников **захардкожен** («Tom Technician») | Данные из API, конфликты |
| EST-01 | PARTIAL | estimates.py | Создание есть; нет DRAFT; не проверяется принадлежность заявки/позиций складу (500) [probe] | Доработать |
| EST-02 | WRONG | estimates.py | Сразу `AWAITING_APPROVAL`; нет DRAFT→submit; `superseded_by_id` не заполняется; новая смета супersедит активную без связи; нет «отозвать» | Полный жизненный цикл сметы |
| EST-03 | WRONG | estimates.py:decision | Решение любого клиента орг. (не владельца) [probe]; нет аудита; нет идемпотентности/проверки версии; `action` — свободная строка | Владение, аудит, enum, идемпотентность |
| EST-04 | PARTIAL | state_machine.py | Блокируется только при AWAITING; REJECTED-смета (должна быть заменена/отозвана) старт не блокирует | Строгая проверка |
| EST-05 | WRONG | estimates.py | float, усечение, KGS не показывается | Целочисленно + представление |
| EST-06 | PARTIAL | estimate.py | Версии и одобривший есть; отклонивший клиент не хранится; связь версий не заполнена | Дополнить |
| INV-01 | PARTIAL | inventory.py | Создание/список есть; редактирования нет | Дополнить |
| INV-02 | PARTIAL | inventory.py:restock | Остаток растёт, но причина/автор/время не записываются (нет таблицы движений) | `StockMovement` |
| INV-03 | PARTIAL | inventory_service.py | Транзакция + статус IN_PROGRESS — ок; не проверяется, что техник назначен на заявку | Проверка назначения |
| INV-04 | PARTIAL | inventory_service.py | `FOR UPDATE` + CHECK(quantity>=0) выглядят верно; конкурентным тестом не подтверждено | Тест на гонку |
| INV-05 | PARTIAL | inventory_service.py | Идемпотентность+hash есть; гонка двух одинаковых команд → IntegrityError → 500; в модели UNIQUE глобальный, в миграции per-org (дрейф) | Атомарный INSERT…ON CONFLICT, единое определение |
| INV-06 | OK | inventory.py | `quantity <= reorder_threshold`, фильтр по орг. | Тест |
| SLA-01 | PARTIAL | sla_service.py | Дефолт Пн–Пт 9–18 и праздники работают; настройки орг. (интервалы по дням) не используются | Использовать `business_hours` |
| SLA-02 | PARTIAL | sla_service.py | Бюджеты 8/24/48 верны для дефолта; deadline считается только при создании | Расчёт из событий |
| SLA-03 | MISSING | request.py:`sla_paused_at` | Поля не используются; пауза на AWAITING_APPROVAL не реализована; истории событий нет | `SlaEvent` + расчёт остатка |
| SLA-04 | WRONG | request.py:`sla_status` | Статус хранится и обновляется только при эскалации; AT_RISK нигде не вычисляется; остатка нет | Вычислять на лету из событий |
| SLA-05 | MISSING | requests.py:triage | Смена приоритета не пересчитывает SLA, не аудируется; результат при завершении не фиксируется | Реализовать |
| SLA-06 | WRONG | sla_service.py | Уведомление уходит только клиенту (не персоналу орг.); создание упадёт из-за PG-enum `notification_type_enum`; дедуп только через `escalated_at` без защиты от гонки; очереди просрочек нет | Исправить, UNIQUE по (request, тип) |
| SLA-07 | MISSING | — | CLI-команды нет (в docs упомянута, в коде отсутствует) | `python -m app.cli sla-scan` |
| PM-01 | PARTIAL | maintenance.py | План создаётся без проверки, что оборудование из орг. и ACTIVE; категория не проверяется | Проверки |
| PM-02 | WRONG | pm_service.py | Дедуп `created_at >= date` ошибочен (после первого запуска остальные даты считаются дубликатами); `customer_id` при отсутствии → `uuid4()` (FK-ошибка); нет ссылки на дату события | Переписать генерацию |
| PM-03 | MISSING | — | Нет UNIQUE(plan_id, event_date); гонка создаёт дубли | Ограничение + `ON CONFLICT DO NOTHING` |
| PM-04 | PARTIAL | pm_service.py | Неактивные планы пропускаются, RETIRED-оборудование пропускается; нет endpoint'а отключения | Дополнить |
| PM-05 | PARTIAL | maintenance.py:/generate | Есть API и кнопка в admin; нет CLI, нет «следующее событие/история» | Дополнить |
| COMM-01 | PARTIAL | notes.py | Видимость для клиента — ок; создание заметок без проверки доступа к заявке/назначения | Проверки по роли |
| COMM-02 | PARTIAL | note.py | Нет вложений к заметкам; неизменяемость де-факто (нет update) | Привязать файлы |
| COMM-03 | MISSING | notifications.py | API чтения есть; создаются только (сломанные) SLA-уведомления; назначения/отказ/смета/завершение/переделка — нет | Генерировать в доменных командах |
| COMM-04 | OK | notifications.py | Фильтр по org и user — верен | Тест |
| COMM-05 | WRONG | files.py | Загрузка 500 [probe]; проверка содержимого — только магические байты (`RIFF` без WEBP); нет проверки размеров изображения (Pillow есть в зависимостях, не используется); читает файл целиком до проверки; расширение берётся из клиентского имени; нет проверки доступа к заявке; нет лимита 3 файлов | Переписать модуль файлов |
| COMM-06 | PARTIAL | files.py:download | Требует аутентификацию и org, но не доступ к заявке (любой клиент орг. скачает чужое) | Проверка по заявке |
| COMM-07 | MISSING | — | Нет timeline-endpoint'а и UI | Реализовать из history-таблиц |
| MOB-01 | MISSING | mobile/ | Есть логин и список; нет выбора орг., деталей, доступности, смены статуса, заметок, фото, материалов, уведомлений, профиля, выхода | Переписать |
| MOB-02 | MISSING | tasks_screen.dart | `onTap` — пустой комментарий; список `/assignments` содержит id и статус без данных заявки | Переписать |
| MOB-03 | PARTIAL | tasks_screen.dart | Есть loading/empty/offline-баннер; нет error/forbidden/session-expired/conflict | Переписать |
| MOB-04 | PARTIAL | offline_storage.dart | Кэш в SharedPreferences (JSON-строка), деталей заявок нет | drift |
| MOB-05 | PARTIAL | sync_queue.dart | Только заметка (без фото); нет UI очереди, retry/delete | Реализовать |
| MOB-06 | MISSING | sync_queue.dart | `clientCommandId` генерируется, **синхронизатора нет** (ни отправки, ни retry) | Реализовать |
| MOB-07 | MISSING | — | Конфликты не обрабатываются | Реализовать |
| MOB-08 | MISSING | — | Онлайн-only действий нет вообще | Реализовать |
| MOB-09 | PARTIAL | api_client.dart | Базовый URL из prefs (10.0.2.2 по умолчанию), UI настройки нет; в login-экране зашиты демо-креды | Экран настроек, убрать креды |
| MOB-10 | WRONG | mobile/android | Android-проект неполный, `pubspec.lock` нет; **не проверено** (Flutter не установлен) | `flutter create`, собрать APK |
| WEB-01 | PARTIAL | web/src/app | Страницы по ролям есть; нет защиты маршрутов (нет proxy.ts), нет role-nav, переключателя орг. | Реализовать |
| WEB-02 | PARTIAL | customer/ | Только список и создание; нет деталей, сметы, сообщений, доказательств, close/reopen, отзыва; фото не отправляются корректно (бэкенд падает) | Реализовать |
| WEB-03 | PARTIAL | dispatcher/ | Список/триаж/назначение, но **техники фейковые** (`catch → Tom Technician`); нет смет, объектов/оборудования, очереди просрочек | Реализовать |
| WEB-04 | PARTIAL | admin/ | Склад/ПМ/аудит/настройки; нет сотрудников/ролей, категорий/навыков, графиков/праздников, SLA-отчётов | Реализовать |
| WEB-05 | WRONG | все формы | Ошибки/успех через `alert()`, нет подтверждений опасных действий, ошибки списков глотаются `console.error` | Единые компоненты форм/тостов |
| WEB-06 | PARTIAL | web | Не проверено; единых компонентов нет, дублирование разметки | Рефакторинг |
| WEB-07 | WRONG | lib/api.ts, login | Токен и org в `localStorage`; нет очистки при смене орг. (переключателя нет); SSR/кэшей нет | Решить, очищать |
| WEB-08 | PARTIAL | pages | Перезапрос после части мутаций; SSE не используется | Клиентский кэш + SSE |
| WEB-09 | MISSING | docs/PRODUCT_DECISIONS.md | Заявлен «Smart dispatch recommendation engine», **в коде его нет** (endpoint'а кандидатов нет, в UI захардкожен техник) — ложное утверждение | Реализовать (кандидаты) и описать |
| REPORT-01 | WRONG | reports.py | Статусы/открытые считаются из БД; просроченные — из устаревшего `sla_status`; визитов и загрузки нет | Переписать |
| REPORT-02 | WRONG | reports.py:daily | Фейковые «2 создано / 1 завершено» на каждый день [probe] | SQL по дням в TZ орг. |
| REPORT-03 | WRONG | reports.py | `68.5` и «Default Tech» зашиты [probe] | Формула из документа |
| REPORT-04 | PARTIAL | reports.py | Суммы из БД, но без периода; «completed_period» = текущее число COMPLETED | Период, фильтры |
| REPORT-05 | WRONG | reports.py | Захардкоженные массивы; нет фильтров | Переписать |
| REPORT-06 | PARTIAL | requests.py | Лимит 100 только у заявок; остальные списки без пагинации | Общая пагинация |
| API-01 | PARTIAL | main.py | `/api/v1`, OpenAPI, единый формат — но FK-ошибки дают 500, нет кодов для 401/403 (все `HTTP_ERROR`), starlette-404 без формата, role-ошибки 400 | Единый обработчик |
| API-02 | PARTIAL | api/v1 | Нет: logout, профили/навыки/доступность, категории update, отзывы, чтение смет, история оборудования, SLA-очередь, кандидаты, timeline | Дополнить |
| API-03 | WRONG | — | Идемпотентность только у материалов; заметки возвращают старую запись при ином payload [probe]; назначение/решение по смете/ПМ — нет | Единый механизм idempotency-key |
| API-04 | PARTIAL | note.py, inventory.py | Уникальные client_command_id есть; в заметках необязателен; дрейф UNIQUE | Сделать обязательным/per-org |
| API-05 | PARTIAL | сервисы | Переходы — атомарны; reject/estimate/assignment без аудита; нет уведомлений в той же транзакции | Через единый сервис |
| API-06 | WRONG | events.py | SSE шлёт только heartbeat, события не публикуются; браузерный EventSource не передаёт Authorization | Реальная шина (Postgres LISTEN/NOTIFY) + токен для SSE |
| API-07 | PARTIAL | models | Индексы по org есть; нет составных под фильтры/расписание; списки без лимитов | Индексы + лимиты |
| API-08 | PARTIAL | health.py | live/ready есть, 503 при отказе БД; текст исключения утекает в ответ | Убрать detail |
| API-09 | PARTIAL | docs/API.md | 90 строк, актуальность и реальные примеры не подтверждены | Переписать по фактическим ответам |
| SEC-01 | PARTIAL | роутеры | Заявки/файлы/уведомления по org фильтруются; крест-орг. ссылки по ID в теле не проверяются; тестов нет | Тесты E2E-09 |
| SEC-02 | PARTIAL | — | ORM везде — ок; невалидные ID → 500; ILIKE без экранирования | Валидация |
| SEC-03 | WRONG | — | Лимита попыток входа нет [probe]; docs утверждают обратное; CORS — явный список (ок); токен не в cookie (CSRF неактуален) | Rate limit на уровне БД/процесса-независимый |
| SEC-04 | WRONG | files.py | Нет лимита тела до чтения, файл-сирота после падения [probe], нет лимита числа файлов | Потоковая запись + atomic rename + cleanup |
| SEC-05 | PARTIAL | compose.yaml | Volumes объявлены; при сломанных образах не проверено | Проверить после починки |
| SEC-06 | PARTIAL | health.py, main.py | Ready падает при отказе БД; мутации дают 500 (не ложный успех) | Убрать утечки |
| SEC-07 | PARTIAL | — | Расписание/склад — на БД-уровне (ок); гонки PM, идемпотентности заметок, переходов, смет не закрыты; один воркер в Dockerfile | Ограничения + тест с несколькими воркерами |
| SEC-08 | WRONG | main.py | Формат логов требует `request_id` в каждой записи → root-логгер без `extra` ломается (KeyError в logging); request_id не привязан к логам автоматически; в лог пишется полный текст DB-исключения с параметрами (могут быть хэши/токены) | contextvar + фильтр, санитизация |
| SEC-09 | WRONG | docs/KNOWN_LIMITATIONS.md | Описывает несуществующую защиту (rate limit, WebSocket), без способа воспроизведения | Переписать честно |
| SEED-01 | WRONG | seed_data.py | Факт: 1/5 клиентов, 2/3 диспетчеров-админов, 1/6 техников, 1/10 объектов, 1/15 оборудования, 2/8 категорий, 2/20 товаров; 2-я орг. пустая | Переписать seed |
| SEED-02 | WRONG | seed_data.py | 1 заявка вместо 50; нет назначений, смет, вложений, отзывов, истории, просрочки, конфликта | Переписать seed |
| SEED-03 | WRONG | seed_data.py | 1 план вместо 3 (один наступил — ок); низкий остаток — ок; пользователь в двух орг. — ок | Дополнить |
| SEED-04 | PARTIAL | seed_data.py | Повтор не дублирует (пропуск по «есть любая орг.»); часть ID `uuid4()` (недетерминированно); пароль один зашит, «demo-only» не помечен | Детерминированные ID (uuid5), пометки |
| SEED-05 | MISSING | scripts/ | Нет команд create/migrate/seed/reset; `verify_step1/2.py` — одноразовые скрипты-мусор | `scripts/dev.sh` (reset с защитой) |
| SEED-06 | MISSING | — | Нет dev-механизма проверки офлайна/конкурентности | Скрипт нагрузки/конкурентности |
| E2E-01 | MISSING | — | Не пройти: фото 500, Android отсутствует, аудит/отчёты фейковые | После фаз API/mobile |
| E2E-02 | PARTIAL | schedule | Backend-часть проходит [probe], теста нет | Автотест |
| E2E-03 | MISSING | estimates | Нет DRAFT/версий/блокировки по REJECTED | После EST |
| E2E-04 | MISSING | mobile | Нет синхронизатора | После mobile |
| E2E-05 | MISSING | mobile | Нет конфликтов | После mobile |
| E2E-06 | PARTIAL | inventory_service | Механизм есть, не проверен тестами | Автотест |
| E2E-07 | MISSING | sla | Нет пауз/праздничного потока/эскалации | После SLA |
| E2E-08 | MISSING | pm | Нет UNIQUE, генерация ломана | После PM |
| E2E-09 | PARTIAL | роутеры | Базовая изоляция заявок подтверждена [probe]; файл/склад/отчёт/поток не проверены | Автотесты |
| E2E-10 | PARTIAL | compose | Volumes есть; образы не собираются; офлайн-черновики Android — не проверяемо | После починки |
| E2E-11 | PARTIAL | requests | Фильтры частично; отчёты фейковые | После REPORT |
| E2E-12 | MISSING | web | Адаптивность/клавиатура не проверялись | Ручная+автопроверка |
| QA-01 | WRONG | tests/ | 9 тестов: 3 SLA-расчёта, 2 тавтологии (хэш/карта переходов), `/health/live`, логин с допуском `status in (401, 500)`; нет БД-тестов, гонок, изоляции, идемпотентности | Переписать на реальный PG |
| QA-02 | MISSING | web | Тестов нет вообще (`test:ci` падает) | Vitest + RTL |
| QA-03 | WRONG | mobile/test | 1 виджет-тест, зависящий от дефолтных кредов | Переписать |
| QA-04 | MISSING | — | Нет сквозных сценарных тестов | Добавить |
| QA-05 | WRONG | scripts/verify-all.sh | `ty` закомментирован, `ruff` не ставится `uv sync`, `lint` интерактивен, проверки не пройдены (см. §0) | Исправить скрипт и инструменты |
| QA-06 | WRONG | web/package.json | `lint` интерактивен/падает, `test:ci` = «нет тестов», exit 1 | Конфиг ESLint, реальные тесты |
| QA-07 | MISSING | tests/conftest.py | `TEST_DATABASE_URL` не используется; тесты идут в dev-БД (login пишет аудит) | Фикстуры с отдельной БД |
| QA-08 | PARTIAL | scripts/smoke.sh | Health+login+один 403; нет жизненного цикла/конфликта; JSON разбирается grep'ом | Переписать |
| QA-09 | WRONG | docs/VERIFICATION.md | Утверждает «Next.js 16», PASS-результаты без доказательств | Переписать после реальных запусков |
| DOC-01 | PARTIAL | docs/ARCHITECTURE.md | 37 строк, часть описанного не реализована | Переписать |
| DOC-02 | PARTIAL | docs/API.md | См. API-09 | Переписать |
| DOC-03 | WRONG | docs/PRODUCT_DECISIONS.md | WEB-09 описан, но не реализован; «CLI check» не существует | Переписать |
| DOC-04 | WRONG | docs/KNOWN_LIMITATIONS.md | Ложные заявления (rate limit, WS) | Переписать |
| DOC-05 | WRONG | docs/VERIFICATION.md | См. QA-09 | Переписать |
| DOC-06 | PARTIAL | docs/AI_USAGE.md | Формально есть; верификация описана шире фактической | Уточнить |
| DOC-07 | PARTIAL | код | В целом английский; UI английский; `Config` классы устарели | Проверить в конце |
| SUBMIT-01 | PARTIAL | — | Сроки: 12–15 ноября 2026; не код | Контроль |
| SUBMIT-02 | PARTIAL | git | Вложенного `.git` нет; папка названа `adahan-mamasharipov` (имя ещё не подтверждено); вне папки лежат лишние файлы: `compose.yaml`, `.env`, `.env.example`, `README.md`, `PROJECT_ROADMAP_PROMPT.md`, `start-all.bat`, `.agent(s)`, `.uv-cache`, `.uv-python` | Перенести всё в `<name-surname>/`, лишнее убрать |
| DEL-01 | PARTIAL | — | README корня/CI принадлежат организаторам; текущий корень репозитория — не shared-repo | Подготовить перенос |
| DEL-02 | PARTIAL | adahan-mamasharipov/ | Папка есть, но имя нужно подтвердить | Запросить имя |
| DEL-03 | MISSING | git | Ветки `submission/name-surname` нет (текущая `master`, main-ветка `main`) | Позже |
| DEL-04 | PARTIAL | структура | Нет `mobile/pubspec.lock`, `backend/tests` пустые по смыслу, `.env.example` дублируется, две compose.yaml | Привести |
| DEL-05 | PARTIAL | README.md | Видео-ссылка — плейсхолдер `DEMO_VIDEO_LINK_PLACEHOLDER` | Видео в конце |
| DEL-06 | MISSING | — | PR не открыт | Позже |
| DEL-07 | MISSING | — | PR не открыт | Позже |
| DEL-08 | PARTIAL | .gitignore | `.env` не закоммичен — ок; `.gitignore` не покрывает `tsconfig.tsbuildinfo`, `*.lock`-политика не определена; `.uv-cache`/`.uv-python` лежат в корне вне папки проекта; Android-исходники неполные | Дополнить |
| README-01 | PARTIAL | README.md | Структура есть, но содержит неверные заявления (Next 16, «работающий» мобильный/offline) | Переписать после фаз |
| README-02 | WRONG | README.md | По инструкции чистый запуск невозможен (backend-образ не собирается) | Починить и проверить с нуля |
| README-03 | MISSING | README.md | Плейсхолдер вместо YouTube | Видео в конце |
| README-04 | MISSING | — | Видео нет | Позже |
| README-05 | MISSING | — | Нет | Позже |
| README-06 | PARTIAL | README.md | Демо-пароль указан; «demo-only» в seed не помечен | Пометить |

## 2. Несостыковки между компонентами

### 2.1 Схема БД ↔ модели SQLAlchemy ↔ миграции (проверено `alembic check`)
- `evidence_files.file_type`: модель — PG ENUM `file_type_enum`, миграция — `VARCHAR(50)` → любая загрузка файла падает (500).
- `notifications.notification_type`: то же (`notification_type_enum`) → создание уведомлений падает.
- `material_usages.client_command_id`: модель — глобальный UNIQUE, миграция — `UNIQUE(organization_id, client_command_id)`.
- `work_notes.client_command_id`: то же расхождение + индекс unique/non-unique.
- `feedbacks`: дубль UNIQUE (`feedbacks_service_request_id_key` vs `uq_request_feedback`) и индекс.
- 21 × F821 (ruff): `relationship("ServiceRequest")` и др. в моделях без импортов под `TYPE_CHECKING` — ty/ruff-ошибки.
- В `alembic/env.py` и конфиге `DATABASE_URL_SYNC` присутствует, но не используется.

### 2.2 Backend ↔ web ↔ mobile
- Web ходит в `/organizations/members` за техниками, но ответ не содержит имён/навыков; при любой ошибке/успехе подставляется захардкоженный «Tom Technician» (`dddddddd-…`).
- Web ожидает `{items,total,page,limit}` от `/requests`, mobile вызывает `/assignments` и показывает только id/статус — данных заявки для техника нет ни в одном endpoint'е.
- Web `types.ts` не содержит смет, назначений, уведомлений, файлов; mobile работает с `dynamic`.
- Ошибки: web читает `errorBody.detail`, а backend отдаёт `{"error":{"code","message",...}}` → пользователь видит «HTTP Error 4xx» вместо сообщения.
- Статусы/enum'ы: названия совпадают во всех трёх слоях (SUBMITTED…REOPENED, LOW/NORMAL/HIGH, ON_TRACK…), но в web нет `AssignmentStatus`, `EstimateStatus`, `NoteVisibility`; mobile строки без enum.
- Логин: JWT содержит `org_id`/`role`, клиенты используют `active_organization_id`/`role` из ответа, а сервер их игнорирует и читает только `X-Organization-ID`.
- SSE (`/events`) никем не публикуется и не потребляется; web использует `fetch` с Bearer — браузерный `EventSource` не умеет заголовков.
- Деньги: везде int тыйын в API, но web/mobile форматирования KGS нет; даты — ISO в UTC на сервере, web строит `datetime-local` через `toISOString().slice(0,16)` (UTC, а не локальное время орг. → сдвиг на 6 часов).
- ID: везде UUID-строки — расхождений нет.

### 2.3 Заглушки, фейки, мёртвый код
- `reports.py` — фейковые метрики (см. REPORT-01…05).
- `dispatcher/page.tsx`, `schedule/page.tsx` — захардкоженный техник; `login/page.tsx` и `login_screen.dart` — предзаполненные демо-логин/пароль.
- `AssetServiceHistory`, `TechnicianAvailability`, `Feedback`, `sla_paused_at`, `sla_total_paused_seconds`, `superseded_by_id`, `desired_visit_window_*` (не используется в назначении) — модели/поля без логики.
- `AssignmentStatusEnum.COMPLETED` никогда не выставляется.
- `PROJECT_ROADMAP_PROMPT.md` (×2), `verify_step1.py`, `verify_step2.py`, `start-all.bat`, `.agent(s)/skills` — не для сдачи.
- Две копии `compose.yaml`, `.env.example`, `README.md`, `PROJECT_ROADMAP_PROMPT.md` (корень и папка).
- Docs утверждают несуществующее (rate limit, WebSocket, CLI SLA-check, recommendation engine, Next 16, PASS-результаты).

## 3. ТОП-10 критичных проблем (по убыванию)

1. **Сломан сквозной сценарий файлов**: PG-enum отсутствует в миграции → любая загрузка = 500; блокирует LIFE-05 (завершение требует фото), REQ-01, COMM-05, E2E-01/04. Плюс файлы-сироты (SEC-04).
2. **Авторизация и владение ресурсом**: любая роль меняет статусы (`→TRIAGED`/`BLOCKED`), любой клиент одобряет чужую смету, техник видит все заявки, заметки/файлы без проверки доступа (ROLE-03/04, EST-03, SEC-01).
3. **Жизненный цикл идёт мимо доменных команд**: `/status` позволяет `TRIAGED→SCHEDULED` без назначения; назначение не синхронизировано со статусом; отказ мимо state machine и аудита (LIFE-02/03, SCHED-05).
4. **Фейковые отчёты** (REPORT-01…05) и захардкоженные данные в web (PROD-02) — прямое нарушение «никаких заглушек».
5. **Проект не запускается и не проверяется**: backend-образ не собирается, `lint`/`test:ci` падают, `uv sync` не ставит инструменты, ruff 190 / format 68 / ty 36 ошибок (TECH-04, QA-05/06, README-02).
6. **Android-приложение — скелет** без синхронизатора, деталей, фото, конфликтов; Android-проект не собирается (MOB-01…10, TECH-03).
7. **SLA не соответствует ТЗ**: нет пауз, событий, AT_RISK, пересчёта, CLI, неверные получатели и падающее уведомление (SLA-03…07).
8. **Деньги и сметы**: float в расчёте, нет DRAFT/версий/блокировки по REJECTED, нет аудита решений (DATA-04, EST-02…06).
9. **Seed не отвечает SEED-01…03** (1 заявка из 50, 1 техник из 6…), поэтому не на чем проверять E2E, фильтры, пагинацию и отчёты.
10. **Дрейф схемы + слабые БД-инварианты**: нет UNIQUE для PM, нет межорг. FK, каскадные удаления рушат аудит/историю; Next 15 вместо 16; тесты тавтологичны и не используют `TEST_DATABASE_URL` (DATA-02/05/06, PM-03, TECH-02, QA-01/07).

## 4. Вердикт по компонентам

| Компонент | Вердикт | Обоснование |
|---|---|---|
| Модель данных + миграции | **Переписать слой миграций, модели чинить** | Модели в целом пригодны (UUID, org_id, тыйыны, EXCLUDE), но дрейф миграции, нет history/stock/session/SLA-event таблиц, нет составных FK, опасные CASCADE. Проще пересоздать единую начальную миграцию из исправленных моделей (БД ещё без продуктивных данных) |
| Авторизация (JWT + deps) | **Переписать** | Нет сессий/logout/отзыва, лишние claims, `switch-org` вводит в заблуждение, нет матрицы прав и row-level scope; фундамент безопасности — на правах заново |
| Доменные сервисы (state machine, schedule, SLA, PM, inventory) | **Переписать state machine/SLA/PM, чинить schedule и inventory** | State machine обходится и неатомарна; SLA без событий; PM-дедуп ошибочен. Исключающее ограничение и `FOR UPDATE` на складе — рабочее ядро, сохранить |
| API-роутеры | **Переписать большинство, сохранить структуру** | Много обходов проверок, 500 вместо 4xx, фейковые отчёты; пагинация/фильтры/DTO — заново |
| Файлы/вложения | **Переписать** | Сломан, небезопасен, без проверки доступа |
| Live-обновления | **Переписать** | События не публикуются |
| Seed | **Переписать** | Не соответствует ни одному количественному требованию |
| Тесты backend | **Переписать с нуля** | Тавтологии, нет БД |
| Web | **Чинить каркас (Next 16, ESLint, Tailwind, структура), экраны переписать на общих компонентах и реальных данных** | Сборка проходит, но данные фейковые, нет guard'ов/деталей/ролей |
| Mobile | **Переписать с нуля** (`flutter create`, Riverpod + drift) | Скелет, нерабочий Android-проект, нет синхронизации |
| Docker/compose/скрипты | **Переписать** | Образ не собирается; одна `compose.yaml`; `.dockerignore`; entrypoint с миграциями |
| Документация | **Переписать после реализации** | Содержит ложные утверждения |

## 5. Ограничения аудита
- Flutter/Dart/Java не установлены → mobile-команды не запускались; выводы по mobile — статические.
- `docker compose up` не выполнялся (чтобы не пересоздавать рабочий контейнер `fixflow-db`); проверена только сборка образов.
- Живое зондирование делалось на временной БД `fixflow_audit` (удалена), без изменения dev-БД `fixflow`. Исключение: `pytest` без `TEST_DATABASE_URL` обращается к dev-БД и записал строку LOGIN_FAILED в аудит.
