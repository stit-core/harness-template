---
name: init-root
description: Завести корень проекта `~/git/<org>/` из шаблона `harness-template` и поднять в нём репо проекта по порядку — карта `CLAUDE.md` без плейсхолдеров, `local/`, организация в Gitea и на GitHub, профили `.profile` и `.github`, форки шаблонов с remote `origin`, `github`, `template` (`no_push`), публикация после `gitleaks`. Сначала смотрит, что уже есть в системе и в папке, и делает только недостающее; всё внешнее — с «да» человека. Звать на свежем клоне шаблона, при заведении проекта или очередного форка и при переносе корня на другую машину.
argument-hint: "[<org> | <шаблон форка>]"
---

# /init-root — завести корень и поднять репо проекта

Корень заводится первым: репо `<org>/harness`, его рабочая копия — сама папка организации `~/git/<org>/`;
из корня одна сессия агента (`Claude Code, Codex, Antigravity`) ведёт всю работу. Скилл идёт по шагам
сверху вниз, на каждом проверяет текущее состояние и делает только недостающее — повторный вызов на
готовом корне служит проверкой гигиены и подключением очередного форка. Канон устройства корня —
`project-root.md` в `infra/docs/reference/` (пока нет `infra/` — в `stit-core/project-infra-template-compose`).

Любое действие за пределами локальной папки (организации и репо, коммит, тег, push) — только с «да»
человека. Пароли, токены и коды подтверждения человек вводит сам.

## 0. Что есть

Сначала — только чтение. Окружение:

```bash
git --version                                    # 2.28 и новее: init -b
ssh -T git@git.stit.tech; ssh -T git@github.com  # приветствие с именем; код 1 у GitHub — норма
gh auth status; tea logins list                  # опционально: создание репо из CLI
gitleaks version                                 # обязателен перед любой публикацией
```

Папка корня (`~/git/<org>/` или путь, указанный человеком):

```bash
git remote -v; cat .template/version
grep -nE '<org>|<[А-Яа-яЁё][^>]*>' CLAUDE.md     # плейсхолдеры заготовки; пусто — карта заполнена
for d in */ .github/ .profile/; do [ -e "$d.git" ] || continue; echo "$d $(git -C "$d" remote get-url origin)"; done
```

Итог шага — таблица «есть · нет · что сделаю» и вопрос, с какого шага начать. Если нет `gitleaks`,
предложи поставить релиз с `github.com/gitleaks/gitleaks`; SSH-ключ добавляет человек.

## 1. Корень

1. **Папка.** Если её нет — разворачиваем шаблон: через **Use this template** в Gitea
   (`stit-core/harness-template` → `<org>/harness`, шаг 2) с клоном в `~/git/<org>/`, либо прямым клоном
   `git clone --no-tags -o template git@git.stit.tech:stit-core/harness-template.git ~/git/<org>`.
   Если `<org>/harness` уже есть в Gitea — клонируем его и поднимаем вложенные папки репо по таблице
   «Что где» (шаг 4). Если папка существует, но это не корень — покажи содержимое и уточни у человека.
2. **Remote** — добавляем недостающие и сразу закрываем push в шаблон:
   ```bash
   git remote add origin git@git.stit.tech:<org>/harness.git                           # у форка уже есть
   git remote add github git@github.com:<org>/harness.git                              # если проект на GitHub
   git remote add --no-tags template git@git.stit.tech:stit-core/harness-template.git  # у клона уже есть
   git remote set-url --push template no_push                                          # в шаблон не пушат
   git config branch.main.remote origin                                                # upstream — проект
   ```
   `template` подключается с `--no-tags`, чтобы теги шаблона не смешивались с тегами корня `app-vX.Y.Z`.
3. **Карта.** В `CLAUDE.md` подставляем имя проекта вместо `<Имя проекта>` и организацию вместо `<org>`;
   «Этап», «В работе» и «Дальше» заполняем со слов человека (для нового проекта — шаг 2, материалы
   заказчика в `strategy/`). В таблице «Что где» оставляем только реально существующие или заводимые сейчас репо.
4. **Файлы.** Создаём `mkdir -p local` и инициализируем таблицу сроков:
   `python3 -I .claude/skills/plan-fact/pf.py init` (существующие данные не затрагивает; без Python 3.9+
   пропусти с уведомлением). Проверяем, что целы симлинк `AGENTS.md -> CLAUDE.md` и симлинки в `.agents/`.
   Файлы самого шаблона (`README.md`, `Makefile`, `.claude/plans/`) снимаем вместе с их финальным блоком в
   `.gitignore` (`git rm -r README.md Makefile .claude/plans`): в git корня проекта остаются только его
   управляющие файлы, а о проекте говорят карта и профили организации. `LICENSE` (Apache-2.0) и
   `.template/version` остаются в корне.
5. **Проверка.** Плейсхолдеров нет (`grep` из шага 0 пуст); `python3 -m json.tool .claude/settings.json`
   проходит без ошибок; битых симлинков в `AGENTS.md` и `.agents/` нет; `git remote get-url --push template`
   равен `no_push`; в `git status --short --ignored` отслеживаются только управляющие файлы корня, а
   вложенные папки репо и `local/` помечены `!!`.

## 2. Организация и репо

- **Gitea** — организация `<org>` с ограниченной видимостью (репо внутри неё публичны для сотрудников
  `git.stit.tech`; при наличии аккаунтов заказчиков видимость определяет владелец).
- **GitHub** — организация `<org>` с публичными репо, если проект выносится на GitHub (состав решает владелец).
- Организацию создаёт человек в веб-интерфейсе. Пустые репо создаёт человек или агент с его «да»: на
  GitHub — всегда (`gh repo create <org>/<репо> --public`), в Gitea — для клона шаблона, то есть `strategy`
  и копии корня (`tea repos create --owner <org> --name <репо>`); кнопка **Use this template** создаёт репо сама.
- Проверка доступности — `git ls-remote <url>` завершается с кодом 0 (у пустого репо вывод пуст).

## 3. Профили организации

`.profile/` — репо `<org>/.profile` в Gitea (`README.md`); `.github/` — репо `<org>/.github` на GitHub
(`profile/README.md`). Каждый инициализируется через `git init -b main` со своим `origin`. Текст единый,
ссылки в таблице ведут на свой хостинг (`https://git.stit.tech/<org>/<репо>` или `https://github.com/<org>/<репо>`):

```markdown
# <Имя проекта>

<Что за проект — 2–4 предложения: для кого, что делает, чем полезен.>

> <То же по-английски одним абзацем; в конце — Built by stit on the stit-core templates. Docs are in Russian.>

## Статус

<Этап и шаг порядка: что готово, что в работе, что дальше.>

## Репозитории

| Репозиторий | Назначение |
|---|---|
| [harness](<адрес>/<org>/harness) | корень проекта: карта `CLAUDE.md` и общие настройки сессии |
| [strategy](<адрес>/<org>/strategy) | стратегия и проектирование |

Проект ведётся из одной папки: склонируйте `harness` в `~/git/<org>/`, остальные репозитории — внутрь неё,
и запускайте сессию агента (Claude Code, Codex, Antigravity) из корня.

## Рядом

- Шаблоны и стандарт, на которых построен проект: [stit-core](https://github.com/stit-core).
```

Описание берётся из vision в `strategy/` (до него — со слов человека); при необходимости добавляется
раздел «Как устроено» (2–4 пункта). Профиль обновляется на цельных шагах вместе с тегом.

## 4. Форки шаблонов

Порядок следует разделу «Как развивается проект» в `CLAUDE.md`: первой идёт `strategy/`, код-репо — на
этапе реализации по поверхностям продукта из стратегии (карту сервисов выводит `/init-project` в `infra/`).

| Шаблон `stit-core/…` | Папка · репо | Строка «Что там» в `CLAUDE.md` | Первый шаг в репо |
|---|---|---|---|
| `business-strategy-template` | `strategy/` · `<org>/strategy` | стратегия и проектирование: материалы заказчика и верхние слои, продукт, облик, интерфейс, экраны и макет, FSD-карта, домены и сервисы, ИТ-периметр | `/entrypoint`, клиент — `/entrypoint-for-business` |
| `project-infra-template-compose` | `infra/` · `<org>/infra` | серверы и выкатка; программы сквозных задач — `infra/.claude/plans/` | `/init-project` |
| `go-backend-template` | `backend/` · `<org>/backend` | Go-сервис | `/backend:init-service` |
| `spa-frontend-template` | `frontend/` · `<org>/frontend` | кабинет, React SPA | `/frontend:init-service` |
| `seo-frontend-template` | `site/` · `<org>/site` | индексируемый сайт, Astro | `/site:init-service` |
| `telegram-bot-template` | `<bot>/` · `<org>/<bot>` | Telegram-бот | `/<bot>:init-service` |
| `mobile-template` | `mobile/` · `<org>/mobile` | приложение Android и iOS | `/mobile:init-service` |

На каждый форк:

1. **Репо** `<org>/<репо>` — по шагу 2.
2. **Клон / форк** — по `README.md` соответствующего шаблона. `strategy/` всегда клонируется с историей,
   чтобы принимать обновления шаблона слиянием тегов:
   ```bash
   git clone -o template git@git.stit.tech:stit-core/business-strategy-template.git strategy
   git -C strategy remote add origin git@git.stit.tech:<org>/strategy.git
   git -C strategy remote add github git@github.com:<org>/strategy.git
   git -C strategy remote set-url --push template no_push
   git -C strategy config branch.main.remote origin
   ```
3. **Remote** — `origin` (Gitea), `github` (если проект на GitHub) и `template` (`stit-core/<шаблон>`).
   У всех репо, кроме `strategy/`, `template` добавляется с `--no-tags` (свои теги кода — `vX.Y.Z`, у
   стратегии свои — `app-vX.Y.Z`). Push в `template` сразу закрывается (`no_push`), upstream ветки — `origin`.
   Проверка: `git -C <папка> remote -v` и `git -C <папка> config branch.main.remote`.
4. **Карта** — добавляем строку в «Что где» корневого `CLAUDE.md` и обновляем «В работе» / «Дальше».
5. **Онбординг** — запускаем стартовый скилл из колонки «Первый шаг в репо», предварительно прочитав
   `CLAUDE.md` (или `AGENTS.md`), нужные узкие правила из `.claude/rules/*.md` и файл самого скилла во
   вложенном репо.

## 5. Публикация

Для каждого готового к публикации репо:

1. **Секреты.** `gitleaks git .` и `gitleaks dir .` в папке репо; при любой находке стоп и разбор с человеком.
2. **Коммит** — по правилам репо (в корне — Conventional Commits по-русски: `docs: корень проекта <Имя проекта>`).
3. **Тег** — на цельном шаге: у корня и `strategy/` — аннотированный `app-vX.Y.Z`
   (`git tag -a app-v0.1.0 -m "<Имя проекта> 0.1.0 — <суть шага>"`), у кода — `vX.Y.Z` через его `/release`.
4. **Push** — отправка ветки и тега в `origin` и `github` (`git push origin main app-v0.1.0`), затем
   контрольный `/root-status` (убедиться, что нет лишних временных файлов и открытых `template` push).

## Чего скилл не делает

- Не создаёт организации и аккаунты, не вводит пароли и токены.
- Не коммитит и не пушит без «да»; `--force` и `--no-verify` запрещены всегда.
- Не проектирует и не онбордит вложенные репо вместо их собственных скиллов.
