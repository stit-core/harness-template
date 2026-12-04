<div align="center">

# harness-template

### Корень проекта stit: одна папка, одна карта, одна сессия

Шаблон корня проекта экосистемы stit. Корень — небольшой репо `<org>/harness`, его рабочая копия —
сама папка организации `~/git/<org>/`; в нём карта проекта `CLAUDE.md` (и симлинк `AGENTS.md`),
общие запреты сессии, три скилла корня и подключение `.agents/` для работы из разных агентов
(Claude Code, Codex, Antigravity). Из корня одна сессия ведёт всю работу — стратегию, инфру и код,
в каждом репо его скиллами.

[![License](https://img.shields.io/badge/license-Apache--2.0-2563eb)](LICENSE)
[![Часть stit](https://img.shields.io/badge/stit-открытые_шаблоны-6366f1)](https://github.com/stit-core)
[![Version](https://img.shields.io/badge/version-0.2.0-0ea5e9)](.template/version)
[![Agents](https://img.shields.io/badge/Claude_%7C_Codex_%7C_Antigravity-сессия_корня-22c55e)](#что-внутри)

</div>

> Разработка идёт в приватном Gitea (`git.stit.tech/stit-core/harness-template`), публичное зеркало — [github.com/stit-core/harness-template](https://github.com/stit-core/harness-template). Как с ним работать вне инфраструктуры stit — в [профиле stit-core](https://github.com/stit-core).

---

## Место в экосистеме

```
~/git/<org>/            ← вы здесь: корень проекта <org>/harness — CLAUDE.md, AGENTS.md, .claude/, .agents/, local/
├─ strategy/            ← business-strategy-template: проектирование — первым после корня
├─ infra/               ← project-infra-template-compose: хаб — программы сквозных задач, выкатка
├─ backend/ frontend/ site/ <bot>/ mobile/   ← код по stable-артефактам strategy
└─ .profile/ .github/   ← профили организации в Gitea и на GitHub
```

Корень заводится первым: с него проект начинается, в его папки клонируются все репо, и из него
ведётся вся работа. Устройство корня —
[`project-root.md`](https://github.com/stit-core/project-infra-template-compose/blob/main/docs/reference/project-root.md),
карта экосистемы и порядок работы —
[`ecosystem.md`](https://github.com/stit-core/project-infra-template-compose/blob/main/docs/reference/ecosystem.md)
в шаблоне хаба.

## Что внутри

| Файл | Что |
|---|---|
| [`CLAUDE.md`](CLAUDE.md) и `AGENTS.md` | заготовка карты проекта (симлинк `AGENTS.md → CLAUDE.md`): что где, как развивается проект, как работаем (включая формат отчёта «саммари + 5 пунктов»); плейсхолдеры — `<Имя проекта>`, `<org>` и подсказки в угловых скобках |
| [`.agents/`](.agents/rules/subrepos.md) | универсальное подключение скиллов корня (`.agents/skills/`) и памятка работы с подрепо (`.agents/rules/subrepos.md`) для Codex, Antigravity и других клиентов |
| [`.claude/settings.json`](.claude/settings.json) | общие запреты сессии корня: обход хуков, переписывание истории, удаление данных, секреты, публикация пакетов; автопамять выключена |
| [`.gitignore`](.gitignore) | в git корня — только его файлы: репо проекта — свои git-репо, `local/` — локальное |
| [`/init-root`](.claude/skills/init-root/SKILL.md) | завести корень и поднять репо проекта по порядку: что есть в системе, карта, `local/`, организация, профили, форки шаблонов, публикация |
| [`/root-status`](.claude/skills/root-status/SKILL.md) | срез «где мы» по всем репо: ветки, незакоммиченное, теги, отставание от шаблонов, сверка с картой, открытые сроки |
| [`/plan-fact`](.claude/skills/plan-fact/SKILL.md) | таблица «план — факт»: когда назвали срок, как его сдвигали, когда сделали и почему; время — по часам, следующий срок — по похожим задачам; данные — в `local/plan-fact/`, не в git |
| [`.template/version`](.template/version) | версия шаблона, из которой взят корень |

## Как завести корень

Шаги ведёт `/init-root`: смотрит, что уже есть в системе и в папке, и делает недостающее по порядку;
организацию заводит человек, репо, коммит и push — с его «да».

1. **Организация** — её заводит человек в вебе. В Gitea (`git.stit.tech`) — организация `<org>` с
   видимостью «ограниченная», репо в ней публичные: их видят все сотрудники; есть там учётные записи
   заказчиков — видимость решает владелец. На GitHub — организация `<org>`, когда проект там
   публикуется. Пустой репо `harness`: на GitHub — всегда, в Gitea — только для копии корня (клон
   шаблона), а форк Use this template создаёт его сам.
2. **Шаблон — в `~/git/<org>/`.** Рабочая копия корня — сама папка организации, своей папки у неё
   нет. Форк: в Gitea `stit-core/harness-template` → **Use this template** → `<org>/harness`, затем
   ```bash
   git clone git@git.stit.tech:<org>/harness.git ~/git/<org> && cd ~/git/<org>
   git remote add --no-tags template git@git.stit.tech:stit-core/harness-template.git
   ```
   Или копия — клон шаблона с его историей:
   ```bash
   git clone --no-tags -o template git@git.stit.tech:stit-core/harness-template.git ~/git/<org>
   cd ~/git/<org> && git remote add origin git@git.stit.tech:<org>/harness.git
   git config branch.main.remote origin          # upstream ветки — проект, не шаблон
   ```
   Дальше — в обоих случаях:
   ```bash
   git remote add github git@github.com:<org>/harness.git
   git remote set-url --push template no_push    # в шаблон из проекта не пушат
   ```
3. **Карта проекта.** Откройте сессию агента (Claude Code, Codex или Antigravity) в `~/git/<org>/` → `/init-root`: имя проекта и `<org>` в `CLAUDE.md`,
   этап и следующий шаг, папка `local/`. `README.md` шаблона уходит вместе с его двумя строками в
   `.gitignore`: о проекте говорят карта и профиль организации. `LICENSE` остаётся — в корне тексты
   шаблона под Apache-2.0.
4. **Профили организации** — свои git-репо в папках корня: `.profile/` — `<org>/.profile` в Gitea
   (`README.md`), `.github/` — `<org>/.github` на GitHub (`profile/README.md`). Текст один: что за
   проект, статус, репозитории; ссылки — каждый на свой хостинг.
5. **Форки шаблонов** — вложенными папками, по порядку работы: первым `strategy/`
   (`business-strategy-template`), код-репо — на шаге кода, по stable-артефактам стратегии. Стратегия —
   клон шаблона с историей, код-репо — форк, как в README своего шаблона; remote у каждого — `origin`
   (Gitea `<org>/<репо>`), `github` (GitHub) и `template` (`stit-core/<шаблон>`) с закрытым push. Новая
   папка — новая строка «Что где» в `CLAUDE.md`.
6. **Публикация.** Цельный шаг — коммит и тег: у корня и стратегии — `app-vX.Y.Z` (теги шаблона
   `vX.Y.Z` приходят в форк стратегии и с ними не смешиваются), у кода — `vX.Y.Z`. Перед push — в
   папке репо `gitleaks git .` и `gitleaks dir .`; push — в `origin` и `github`.

Где проект сейчас и что отстало, показывает `/root-status`.

## Версия и обновления

Версия шаблона — [`.template/version`](.template/version), выпуск — аннотированный тег `vX.Y.Z` на
коммите, где файл называет этот тег; в аннотации — что нового и что форку сделать руками. Minor —
новое и ломающее для форка, patch — исправления. Корень проекта хранит в `.template/version`
версию, из которой взят, и забирает новую по `/root-status`: теги шаблона — в ссылки
`refs/template/*`, с тегами корня `app-vX.Y.Z` они не смешиваются; разница `CLAUDE.md`,
`.gitignore` и `.claude/` переносится по смыслу, затем `.template/version` — новый тег.

## Часть экосистемы stit

Это один из открытых шаблонов stit (Apache-2.0) — фундамент «-1 уровня»,
берите бесплатно и владейте. Карта всех шаблонов и точка входа —
**[витрина stit](https://github.com/stit-core)**. Нужна
команда, стандарт или поддержка — **[пишите в Telegram @gommgo](https://t.me/gommgo)**.

## Лицензия

**Apache-2.0** — см. [`LICENSE`](LICENSE).
