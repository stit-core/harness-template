---
name: init-root
description: Завести корень проекта `~/git/<org>/` из шаблона `harness-template` и поднять в нём репо проекта по порядку — карта `CLAUDE.md` без плейсхолдеров, `local/`, организация в Gitea и на GitHub, профили `.profile` и `.github`, форки шаблонов с remote `origin`, `github`, `template`, публикация после `gitleaks`. Сначала смотрит, что уже есть в системе и в папке, и делает только недостающее; всё внешнее — с «да» человека. Звать на свежем клоне шаблона, при заведении проекта или очередного форка и при переносе корня на другую машину.
argument-hint: "[<org> | <шаблон форка>]"
---

# /init-root — завести корень и поднять репо проекта

Корень — первым: репо `<org>/harness`, его рабочая копия — сама папка организации `~/git/<org>/`,
своей папки у неё нет; из корня одна сессия агента (Claude Code, Codex, Antigravity) ведёт всю
работу. Скилл идёт по шагам сверху
вниз; на каждом сначала смотрит, что уже есть, и делает только недостающее, поэтому повторный вызов
на готовом корне — проверка и следующий форк. Устройство корня — `project-root.md` шаблона хаба:
`infra/docs/reference/`, без `infra/` — в `stit-core/project-infra-template-compose`.

Всё, что выходит за папку корня, — с «да» человека: организации и репо, коммит, тег, push. Пароли,
токены и коды подтверждения вводит человек сам.

## 0. Что есть

Сначала — только чтение. Система:

```bash
git --version                                    # 2.28 и новее: init -b
ssh -T git@git.stit.tech; ssh -T git@github.com  # приветствие с именем; код 1 у GitHub — норма
gh auth status; tea logins list                  # по желанию: репо из командной строки
gitleaks version                                 # без него публикации нет
```

Папка корня — `~/git/<org>/` или та, что назвал человек:

```bash
git remote -v; cat .template/version
grep -nE '<org>|<[А-Яа-яЁё][^>]*>' CLAUDE.md     # плейсхолдеры заготовки; пусто — карта заполнена
for d in */ .github/ .profile/; do [ -e "$d.git" ] || continue; echo "$d $(git -C "$d" remote get-url origin)"; done
```

Итог шага — таблица «есть · нет · что сделаю» и вопрос, с какого шага начать. Нет `gitleaks` —
поставить с согласия человека (релиз под систему — github.com/gitleaks/gitleaks); нет доступа по
SSH — ключ добавляет человек.

## 1. Корень

1. **Папка.** Нет её — шаблон туда: форк — в Gitea `stit-core/harness-template` → **Use this
   template** → `<org>/harness` (шаг 2), клон в `~/git/<org>/`; копия —
   `git clone --no-tags -o template git@git.stit.tech:stit-core/harness-template.git ~/git/<org>`.
   Корень уже есть в Gitea, а на машине нет — клон `<org>/harness`, дальше репо по его таблице
   «Что где» с теми же remote (шаг 4). Папка есть, но это не корень — показать, что в ней, и спросить.
2. **Remote** — недостающие из этих:
   ```bash
   git remote add origin git@git.stit.tech:<org>/harness.git       # у форка уже есть
   git remote add github git@github.com:<org>/harness.git          # когда проект публикуется на GitHub
   git remote add --no-tags template git@git.stit.tech:stit-core/harness-template.git  # у копии уже есть
   git remote set-url --push template no_push                      # в шаблон из проекта не пушат
   git config branch.main.remote origin                            # upstream ветки — проект
   ```
   `template` — без тегов: теги шаблона не смешиваются с тегами корня `app-vX.Y.Z`.
3. **Карта.** В `CLAUDE.md` — имя проекта вместо `<Имя проекта>`, организация вместо `<org>`;
   этап, «В работе» и «Дальше» — со слов человека (новый проект — шаг 2: материалы заказчика в
   `strategy/`). В «Что где» — строки только тех репо, что есть или заводятся сейчас.
4. **Файлы.** `mkdir -p local` и пустая таблица «план — факт»:
   `python3 -I .claude/skills/plan-fact/pf.py init` (готовые данные не трогает; нет Python 3.9 —
   пропусти и скажи об этом). Проверь, что симлинк `AGENTS.md -> CLAUDE.md` и `.agents/` на месте
   (для Codex, Antigravity и других клиентов). `README.md` шаблона уходит вместе с его двумя строками в
   `.gitignore` (`git rm README.md`): о проекте говорят карта и профиль организации. `LICENSE`
   остаётся — в корне тексты шаблона под Apache-2.0; `.template/version` — версия шаблона, по ней
   корень забирает обновления (`/root-status`).
5. **Проверка.** Плейсхолдеров нет — `grep` шага 0 пуст; `python3 -m json.tool .claude/settings.json`
   без ошибки; `git status --short --ignored` — в git только файлы корня, папки репо и `local/` —
   с `!!`.

## 2. Организация и репо

- **Gitea** — организация `<org>` с видимостью «ограниченная»: репо в ней публичные, их видят все,
  кто вошёл в `git.stit.tech`. Есть там учётные записи заказчиков — видимость решает владелец.
- **GitHub** — организация `<org>` с публичными репо, когда проект там публикуется; что выносить на
  GitHub, решает владелец проекта.
- Организацию заводит человек в вебе (на GitHub — только так). Репо — человек или агент с его «да»,
  пустыми, содержимое приходит push'ем: на GitHub — всегда (`gh repo create <org>/<репо> --public`), в
  Gitea — для клона шаблона, то есть стратегии и копии корня (`tea repos create --owner <org> --name
  <репо>`); форк Use this template создаёт репо в Gitea сам.
- Проверка — `git ls-remote <url>` отвечает без ошибки; у пустого репо вывод пустой.

## 3. Профили организации

`.profile/` — репо `<org>/.profile` в Gitea, файл `README.md`; `.github/` — репо `<org>/.github` на
GitHub, файл `profile/README.md`. Каждый — `git init -b main` в папке корня и один remote `origin`.
Текст один, ссылки таблицы «Репозитории» — на свой хостинг (`https://git.stit.tech/<org>/<репо>` и
`https://github.com/<org>/<репо>`):

```markdown
# <Имя проекта>

<Что за проект — два-четыре предложения: для кого, что делает, чем полезен.>

> <То же по-английски, абзацем; в конце — Built by stit on the stit-core templates. Docs are in Russian.>

## Статус

<Этап и шаг порядка: что готово, что в работе, что дальше.>

## Репозитории

| репозиторий | что в нём |
|---|---|
| [harness](<адрес>/<org>/harness) | корень проекта: карта проекта `CLAUDE.md` и общие настройки сессии |
| [strategy](<адрес>/<org>/strategy) | стратегия и проектирование |

Проект — одна папка: склонируйте `harness` в `~/git/<org>/`, остальные репозитории — в неё и
запускайте сессию агента (Claude Code, Codex или Antigravity) из корня.

## Рядом

- Шаблоны и стандарт, на которых построен проект: [stit-core](https://github.com/stit-core).
```

Что за проект — из `strategy/` (vision), без него — со слов человека; по желанию — раздел
«Как устроено», два-четыре пункта о главном в устройстве. Профиль обновляют на цельном шаге проекта,
вместе с тегом; репо, которых ещё нет, — строкой «появятся с реализацией».

## 4. Форки шаблонов

Порядок — «Как развивается проект» в `CLAUDE.md`: сначала `strategy/`, код-репо — на шаге кода;
какие нужны, решает стратегия (поверхности продукта), карту сервисов выводит `/init-project` в
`infra/`.

| Шаблон `stit-core/…` | Папка · репо | «Что там» в «Что где» | Дальше в репо |
|---|---|---|---|
| `business-strategy-template` | `strategy/` · `<org>/strategy` | стратегия и проектирование: материалы заказчика и верхние слои, продукт, облик, интерфейс, экраны и макет, FSD-карта, домены и сервисы, ИТ-периметр | `/entrypoint`, клиент — `/entrypoint-for-business` |
| `project-infra-template-compose` | `infra/` · `<org>/infra` | серверы и выкатка; программы сквозных задач — `infra/.claude/plans/` | `/init-project` |
| `go-backend-template` | `backend/` · `<org>/backend` | Go-сервис | `/backend:init-service` |
| `spa-frontend-template` | `frontend/` · `<org>/frontend` | кабинет, React SPA | `/frontend:init-service` |
| `seo-frontend-template` | `site/` · `<org>/site` | индексируемый сайт, Astro | `/site:init-service` |
| `telegram-bot-template` | `<bot>/` · `<org>/<bot>` | Telegram-бот | `/<bot>:init-service` |
| `mobile-template` | `mobile/` · `<org>/mobile` | приложение Android и iOS | `/mobile:init-service` |

На каждый форк:

1. **Репо** `<org>/<репо>` — шаг 2: на GitHub пустой; в Gitea пустой — для клона, форк Use this
   template создаёт его сам.
2. **Форк** — как в README шаблона. Стратегия — клон шаблона с историей: новая версия шаблона
   приходит в неё слиянием его тега.
   ```bash
   git clone -o template git@git.stit.tech:stit-core/business-strategy-template.git strategy
   git -C strategy remote add origin git@git.stit.tech:<org>/strategy.git
   git -C strategy remote add github git@github.com:<org>/strategy.git
   git -C strategy remote set-url --push template no_push
   git -C strategy config branch.main.remote origin
   ```
3. **Remote** — `origin` (Gitea), `github` (GitHub) и `template`
   (`git@git.stit.tech:stit-core/<шаблон>.git` или путь к локальной копии шаблона). У всех, кроме
   стратегии, `template` — `--no-tags`: свои теги кода — `vX.Y.Z`; у стратегии теги шаблона живут в
   её истории, а свои — `app-vX.Y.Z`. Push в `template` закрыт, upstream ветки — `origin`, как у
   корня. Проверка — `git -C <папка> remote -v` и `git -C <папка> config branch.main.remote`.
4. **Карта** — строка в «Что где» корневого `CLAUDE.md` из таблицы выше; «В работе» и «Дальше» — по
   новому шагу.
5. **Онбординг** — скиллом репо из корня, после чтения его `CLAUDE.md` инструментом Read: колонка
   «Дальше в репо».

## 5. Публикация

На каждый репо, где есть что публиковать:

1. **Секреты.** `gitleaks git .` и `gitleaks dir .` в папке репо; находка останавливает публикацию,
   разбор — с человеком.
2. **Коммит** — по правилам репо; в корне — Conventional Commits по-русски:
   `docs: корень проекта <Имя проекта>`.
3. **Тег** — на цельном шаге: у корня и стратегии — аннотированный `app-vX.Y.Z`
   (`git tag -a app-v0.1.0 -m "<Имя проекта> 0.1.0 — <что в шаге>"`), у кода — `vX.Y.Z` его
   `/release`.
4. **Push** — ветка и тег в `origin` и `github`: `git push origin main app-v0.1.0`, то же в
   `github`. После — `/root-status`.

## Чего скилл не делает

- Не заводит организации и учётные записи, не вводит пароли и токены.
- Не коммитит и не пушит без «да»; `--force` и `--no-verify` — никогда.
- Не проектирует и не онбордит репо сам — это его скиллы.
