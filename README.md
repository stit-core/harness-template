# harness-template

[![License](https://img.shields.io/badge/license-Apache--2.0-2563eb)](LICENSE)
[![Часть stit-core](https://img.shields.io/badge/stit--core-открытые_шаблоны-6366f1)](https://github.com/stit-core)
[![Version](https://img.shields.io/badge/version-0.3.0-0ea5e9)](.template/version)
[![Agents](https://img.shields.io/badge/Claude_Code_%7C_Codex_%7C_Antigravity-корень_проекта-22c55e)](#что-внутри)

Шаблон корня проекта стандарта `stit-core`. Корень — компактный управляющий репозиторий `<org>/harness`, рабочая копия которого совпадает с единой папкой организации `~/git/<org>/`: внутри него живут карта проекта `CLAUDE.md` (`AGENTS.md -> CLAUDE.md`), общие запреты сессии `.claude/settings.json`, корневые скиллы (`/init-root`, `/root-status`, `/plan-fact` на Python 3.9+ без внешних зависимостей) и мультиагентная обвязка `.agents/`. Из этой папки ИИ-агенты (`Claude Code, Codex, Antigravity`) ведут весь проект — от проектирования до кода и выкатки — через скиллы вложенных репозиториев, строгие гейты, дотошную проверку живого рантайма и чистую архитектуру без хвостов.

> Разработка ведётся в приватном Gitea (`git.stit.tech/stit-core/harness-template`), публичное зеркало — [github.com/stit-core/harness-template](https://github.com/stit-core/harness-template). Полная витрина стандарта — в профиле [stit-core](https://github.com/stit-core).

## Место в проекте и процесс

```text
~/git/<org>/            ← корень проекта <org>/harness: CLAUDE.md, AGENTS.md, .claude/, .agents/, local/
├─ strategy/            ← business-strategy-template: design-time источник истины до кода
├─ infra/               ← project-infra-template-compose: хаб сквозных программ и выкатки (make bump)
├─ backend/             ← go-backend-template: Go-сервис по контрактам strategy/
├─ frontend/            ← spa-frontend-template: кабинет, React SPA
├─ site/                ← seo-frontend-template: индексируемый сайт, Astro
├─ <bot>/ · mobile/     ← telegram-bot-template · mobile-template
└─ .profile/ · .github/ ← профили организации в Gitea и на GitHub
```

Проект развивается от корня к коду в единой папке `~/git/<org>/`: сначала из `harness-template` поднимается корень `<org>/harness`, затем в `strategy/` проектируются продукт, облик, экраны, макет, FSD-карта, домены, паспорта сервисов и ИТ-периметр, а по принятым (`stable`) артефактам стратегии заводятся форки сервисов и выполняется выкатка через хаб `infra/`.

Роль `<org>/harness` — единая точка входа сессии агента для всего проекта: он хранит единственную в корне карту проекта `CLAUDE.md`, защищает все вложенные папки репо базовыми запретами `.claude/settings.json`, сверяет состояние веток, зеркал, тегов, версий шаблонов и гигиену корня через `/root-status` и ведёт учёт сроков задач в `local/plan-fact/` через `/plan-fact`.

Соседние репозитории экосистемы `stit-core`:
- **Канон и проектирование:** справочники [`project-root.md`](https://github.com/stit-core/project-infra-template-compose/blob/main/docs/reference/project-root.md) и [`ecosystem.md`](https://github.com/stit-core/project-infra-template-compose/blob/main/docs/reference/ecosystem.md), стратегия [`business-strategy-template`](https://github.com/stit-core/business-strategy-template) и инфраструктурный хаб [`project-infra-template-compose`](https://github.com/stit-core/project-infra-template-compose).
- **Сервисы и поверхности:** [`go-backend-template`](https://github.com/stit-core/go-backend-template), [`spa-frontend-template`](https://github.com/stit-core/spa-frontend-template), [`seo-frontend-template`](https://github.com/stit-core/seo-frontend-template), [`telegram-bot-template`](https://github.com/stit-core/telegram-bot-template), [`mobile-template`](https://github.com/stit-core/mobile-template).
- **Инфраструктурные киты и живой референс:** библиотеки [`golibinfra`](https://github.com/stit-core/golibinfra) и [`pylibinfra`](https://github.com/stit-core/pylibinfra), живое приложение на этих шаблонах — [`stit-core-app`](https://github.com/stit-core-app).

## Что внутри

Архитектура корня опирается на четыре сквозные гарантии:
- **Единая мультиагентная точка входа:** пара `CLAUDE.md` + симлинк `AGENTS.md -> CLAUDE.md`, папки `.claude/` и симлинки `.agents/{rules,skills}` дают одинаковый контекст в `Claude Code, Codex, Antigravity` без дублирования файлов.
- **Изоляция git-истории и секретов:** белый список `.gitignore` пропускает в git корня только его управляющие файлы (вложенные репо и `local/` игнорируются), а `.claude/settings.json` блокирует обход хуков, разрушительные git/docker-команды, чтение и правку `.env`, `.env.*`, `.agent-session*`, ключей и git-хуков.
- **Дотошная проверка рантайма и сквозных контрактов:** правила корня требуют верифицировать живые процессы и граничные режимы вместо догадок и формальных моков, сверять контракты от `strategy/` до контейнеров и логов и раскручивать сбои до первопричины.
- **Архитектурная и ресурсная гигиена:** запрет ручных SSH-хотфиксов мимо Git, `strategy/` и `infra/`, ресурсная дисциплина контейнеров (`mem_limit`, `zram` `zstd` на VPS), контроль логов без тихих `WARN`/`ERROR` и обязательная уборка временных стендов и отработанных `git worktree`.

| Путь / скилл | Назначение |
|---|---|
| [`CLAUDE.md`](CLAUDE.md), `AGENTS.md` | заготовка карты проекта (`AGENTS.md -> CLAUDE.md`): таблица «Что где», порядок развития проекта и 16 операционных правил работы |
| [`.agents/rules/subrepos.md`](.agents/rules/subrepos.md), `.agents/skills/*` | мультиагентная памятка работы с вложенными репо, запретами сессии и гигиеной + симлинки трёх корневых скиллов |
| [`.claude/settings.json`](.claude/settings.json) | базовые запреты сессии (`permissions.deny`) для всей папки проекта; автопамять отключена |
| [`.gitignore`](.gitignore) | белый список управляющих файлов корня (`/*` по умолчанию скрыт) |
| [`/init-root`](.claude/skills/init-root/SKILL.md) | диагностика окружения, разворот корня `~/git/<org>/`, настройка профилей `.profile` / `.github` и подключение форков по порядку |
| [`/root-status`](.claude/skills/root-status/SKILL.md) | срез по всем репо: ветки, изменения, зеркала `origin↔github`, теги, отставание от шаблонов, сроки и проверка гигиены корня |
| [`/plan-fact`](.claude/skills/plan-fact/SKILL.md) (`pf.py`) | учёт плановых и фактических сроков в `local/plan-fact/` под файловым замком с расчётом медианы похожих задач |
| [`.template/version`](.template/version) | текущая версия `harness-template`, по которой корень проекта отслеживает обновления |
| [`Makefile`](Makefile), [`.claude/plans/backlog.md`](.claude/plans/backlog.md) | гейт самопроверки шаблона (`make check`) и бэклог развития шаблона (снимаются скиллом `/init-root` в корне проекта) |

## Быстрый старт и форк

### 1. Разворот корня проекта

Организацию `<org>` в Gitea (и на GitHub, если проект публичный) создаёт человек. Корень разворачивается прямо в `~/git/<org>/` с немедленной защитой `template` от случайного push:

```bash
# Вариант А: через кнопку Use this template в Gitea (stit-core/harness-template -> <org>/harness)
git clone git@git.stit.tech:<org>/harness.git ~/git/<org>
cd ~/git/<org>
git remote add --no-tags template git@git.stit.tech:stit-core/harness-template.git
git remote set-url --push template no_push

# Вариант Б: прямой клон шаблона (в том числе вне внутренней инфраструктуры — с GitHub)
git clone --no-tags -o template https://github.com/stit-core/harness-template.git ~/git/<org>
cd ~/git/<org>
git remote set-url --push template no_push
git remote add origin <git-url-вашего-репо-harness>
git config branch.main.remote origin
```

При публикации проекта на GitHub добавьте зеркало `git remote add github git@github.com:<org>/harness.git`.

### 2. Первичная привязка (`/init-root`) и подключение форков

Откройте сессию агента (`Claude Code, Codex, Antigravity`) в `~/git/<org>/` и запустите `/init-root`:
1. Скилл проверит окружение (`git`, SSH, `gitleaks`), заполнит плейсхолдеры `<Имя проекта>` и `<org>` в `CLAUDE.md`, создаст `local/` и инициализирует базу сроков `python3 -I .claude/skills/plan-fact/pf.py init`.
2. Удалит файлы, нужные только самому шаблону (`git rm -r README.md Makefile .claude/plans`), и их финальный блок из `.gitignore` (`LICENSE` и `.template/version` остаются в корне).
3. Поднимет профили `.profile/` и `.github/`, затем по порядку подключит вложенные папки репо: первым — клон `strategy/` с историей тегов `business-strategy-template`, на этапе реализации — форки `infra/` и сервисов (у каждого форка сразу выставляется `git remote set-url --push template no_push`).

> **Работа вне внутренней инфраструктуры `stit`:** все публичные шаблоны и библиотеки клонируются напрямую с `https://github.com/stit-core/<репо>.git`. В код-шаблонах на Go и Python зависимости `golibinfra` и `pylibinfra` при необходимости переключаются на `github.com/stit-core/*` по инструкции их `README.md`.

### 3. Штатное обновление корня из `template`

Отставание `.template/version` корня и вложенных репо от новых релизов шаблонов показывает `/root-status`. Для обновления корня по §6 `/root-status`:

```bash
git fetch template '+refs/tags/v*:refs/template/v*'
git diff refs/template/$(cat .template/version) refs/template/vX.Y.Z -- \
  .gitignore CLAUDE.md AGENTS.md .claude/settings.json .claude/skills .agents
```

Скиллы корня и `.agents/` синхронизируются до новой версии шаблона, изменения `CLAUDE.md`, `.gitignore` и `.claude/settings.json` совмещаются с картой и настройками проекта без затирания его данных, после чего обновляется `.template/version`.

## Команды и гейты

| Команда / скилл | Назначение |
|---|---|
| `make check` | полный гейт шаблона: `pf.py --selftest`, валидация JSON `.claude/settings.json`, проверка `AGENTS.md -> CLAUDE.md`, отсутствия битых симлинков и паритета скиллов в `.agents/`, проверка формата `.template/version` |
| `python3 -I .claude/skills/plan-fact/pf.py --selftest` | изолированная самопроверка движка «план — факт» во временной папке (включая конкурентную запись под файловым замком) |
| `/init-root [<org> \| <шаблон>]` | идемпотентная проверка окружения, заведение корня и подключение очередного форка во вложенную папку |
| `/root-status [fetch]` | сводный срез по всем репо: ветки, незакоммиченное, зеркала, теги, версии шаблонов, открытые сроки и гигиена корня (`no_push`, `git worktree`, симлинки `.agents/`, `.template/version`) |
| `gitleaks git . && gitleaks dir .` | обязательный гейт отсутствия секретов перед коммитом релиза, тегом (`vX.Y.Z` в шаблоне, `app-vX.Y.Z` в корне проекта) и push |

## Документация и статус

- **Документация:** внутри самого корня единственным документом служит карта [`CLAUDE.md`](CLAUDE.md) (`AGENTS.md`), а справочный канон стандарта ведётся в хабе [`project-infra-template-compose/docs/reference/`](https://github.com/stit-core/project-infra-template-compose/blob/main/docs/reference):
  - [`project-root.md`](https://github.com/stit-core/project-infra-template-compose/blob/main/docs/reference/project-root.md) — устройство корня проекта, видимость правил из корня, образцы `.claude/settings.json` и `.gitignore`;
  - [`ecosystem.md`](https://github.com/stit-core/project-infra-template-compose/blob/main/docs/reference/ecosystem.md) — роли всех репозиториев проекта и операционный флоу от стратегии до выкатки.
- **Статус (`v0.3.0`):** обвязка корня, мультиагентные симлинки `.agents/`, матрица запретов `.claude/settings.json`, корневые скиллы (`/init-root`, `/root-status`, `/plan-fact`) и гейт `make check` стабильны и используются в живых проектах (включая [`stit-core-app`](https://github.com/stit-core-app)). Кандидаты на дальнейшее улучшение фиксируются в [`.claude/plans/backlog.md`](.claude/plans/backlog.md).
- **Контакты и лицензия:** витрина стандарта — [github.com/stit-core](https://github.com/stit-core), связь — [Telegram @gommgo](https://t.me/gommgo). Лицензия — **Apache-2.0** (см. [`LICENSE`](LICENSE)).
