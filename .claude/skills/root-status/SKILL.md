---
name: root-status
description: Срез «где мы» по всем репо проекта из корня `~/git/<org>/` — ветка, незакоммиченное, расхождение с `origin` и зеркалом `github`, последний тег и коммиты после него, версия шаблона и его новые теги, remote, сверка папок с таблицей «Что где» корневого `CLAUDE.md` и открытые сроки из таблицы «план — факт». Срез только читает; перенос новой версии шаблона корня — по просьбе, с «да». Слои стратегии — `/entrypoint` в `strategy/`, серверы — `make status` в `infra/`. Звать в начале сессии, после паузы, перед коммитом, тегом или релизом и на вопрос «что с репо».
argument-hint: "[fetch]"
---

# /root-status — срез «где мы» по всем репо

Один проход, только чтение, команды — из корня проекта. Итог — таблица по репо и список того, что ждёт
действия; сами действия — в репо, по его правилам и с «да» человека. Репо проекта — корень (репо
`<org>/harness`, его рабочая копия — сама папка корня) и каждая папка корня со своим `.git`, таблица
«Что где» корневого `CLAUDE.md` — то, что должно быть.

## 1. Карта и диск

```bash
map=$(sed -n '/^## Что где/,/^## /p' CLAUDE.md | grep '^| `' | cut -d'|' -f2 | grep -o '`[^`]*/`' | tr -d '`')
for p in $map; do [ -d "$p" ] || echo "строка карты без папки: $p"; done
for d in */ .github/ .profile/; do [ -e "$d.git" ] || continue; grep -qxF "$d" <<<"$map" || echo "репо без строки: $d"; done
```

Пусто — карта и диск совпадают. Папки карты — все, что в первой ячейке строки, их может быть
несколько; строка с папкой без своего `.git` (`local/`) — не находка.

## 2. Каждый репо

С аргументом `fetch` — сначала свежие ссылки `origin` и `github`; без него ↓↑ и origin↔github — по
последнему fetch, так их и подписывают:

```bash
for d in . */ .github/ .profile/; do d=${d%/}; [ -e "$d/.git" ] || continue
  for r in $(git -C "$d" remote); do case $r in origin|github)
    timeout 30 git -C "$d" fetch -q "$r" || echo "$d: $r не ответил" ;; esac; done; done
```

Локальный срез:

```bash
g() { git --no-optional-locks -C "$d" "$@" 2>/dev/null; }
for d in . */ .github/ .profile/; do
  d=${d%/}; [ -e "$d/.git" ] || continue
  b=$(g branch --show-current); : "${b:=$(g rev-parse --short HEAD)}"
  tag=$(g describe --tags --abbrev=0 --match 'app-v*')
  case $d in .|strategy) ;; *) : "${tag:=$(g describe --tags --abbrev=0 --match 'v*')}" ;; esac
  up=$(g rev-list --left-right --count '@{u}...HEAD' | tr '\t' ' ')
  mir=$(g rev-list --left-right --count "origin/$b...github/$b" | tr '\t' ' ')
  rem=$(g remote | paste -sd, -)
  g remote get-url template >/dev/null && [ "$(g remote get-url --push template)" != no_push ] && rem="$rem; push в template открыт"
  echo "$d | $b | изменений $(g status --porcelain | wc -l) | ↓↑ ${up:-нет upstream}" \
    "| origin↔github ${mir:-—} | тег ${tag:-—}${tag:+ +$(g rev-list --count "$tag..HEAD")} | remote $rem"
done
```

Поля: изменений — строки `git status --porcelain`, изменённые и новые файлы; ↓↑ — на сколько upstream
впереди и сколько коммитов не в нём; origin↔github — на сколько разошлись зеркала; тег — последний
свой и коммитов после него: у корня и стратегии свои теги — `app-v*`, у кода — `v*`; у любого репо
с тегами `app-v*` — они (например, у вложенного корня).

## 3. Теги и шаблоны

Сеть, только `ls-remote`: есть ли свой тег в `origin` и `github` и новее ли шаблон. Версия форка —
`.template/version` (корень, бэкенд — `template/vX.Y.Z`, сайт); у стратегии — последний тег шаблона в
её истории: теги шаблона приходят в неё слиянием, свои — `app-v*`. Нет ни того, ни другого — у шаблона
нет переноса обновлений, версии нет.

```bash
g() { git --no-optional-locks -C "$d" "$@" 2>/dev/null; }
tags() { timeout 10 git -C "$d" ls-remote --tags --refs "$@" 2>/dev/null; }
for d in . */ .github/ .profile/; do
  d=${d%/}; [ -e "$d/.git" ] || continue
  tag=$(g describe --tags --abbrev=0 --match 'app-v*')
  case $d in .|strategy) ;; *) : "${tag:=$(g describe --tags --abbrev=0 --match 'v*')}" ;; esac
  for r in origin github; do
    [ -n "$tag" ] && g remote get-url "$r" >/dev/null || continue
    if out=$(tags "$r" "refs/tags/$tag"); then [ -n "$out" ] || echo "$d: тег $tag не в $r"; else echo "$d: $r не ответил"; fi
  done
  ver=$(cat "$d/.template/version" 2>/dev/null)
  [ -n "$ver" ] || [ "$d" != strategy ] || ver=$(g tag --merged HEAD --list 'v*' --sort=-v:refname | head -1)
  g remote get-url template >/dev/null || { echo "$d: шаблон ${ver:-—}, remote template нет"; continue; }
  [ -n "$ver" ] || { echo "$d: версии шаблона нет"; continue; }
  case $ver in template/v*) p='refs/tags/template/v*' ;; *) p='refs/tags/v*' ;; esac
  if out=$(tags template "$p"); then echo "$d: шаблон $ver, новейший $(sed 's#.*refs/tags/##' <<<"$out" | sort -V | tail -1)"
  else echo "$d: шаблон $ver, template не ответил"; fi
done
```

«Не ответил» — нет сети или доступа: в сводке это «не проверено», а не находка.

## 4. Сводка

Сверху — этап и «В работе» из «Как развивается проект» и открытые задачи таблицы «план — факт»,
просроченные первыми:

```bash
[ ! -d local/plan-fact ] || python3 -I .claude/skills/plan-fact/pf.py show --open
```

Записи команда не меняет, может лишь создать пустой `.lock`. Код не 0 — в сводке «таблица сроков
недоступна» и текст отказа, срез идёт дальше. Папки нет — строки о сроках тоже нет. Дальше
таблица, строка на репо:

| Репо | Ветка | Изменений | ↓↑ | origin↔github | Тег | Шаблон |
|---|---|---|---|---|---|---|
| корень | main | 0 | 0 0 | 0 0 | app-v0.1.0 +2 | v0.1.0 = |
| strategy | main | 3 | 0 2 | 0 0 | app-v0.1.0 +5 | vX.Y.Z → vX.Y+1.0 |

Под таблицей — «Ждёт действия», пункт на находку, с репо и тем, что делать:

- изменения — коммит в репо по его правилам; ↑ — push; ↓ — upstream впереди: pull в репо; нет
  upstream — первый push с `-u`;
- origin↔github не `0 0` — зеркала разошлись: push во второй remote; тег не в remote — push тега;
- коммиты после тега — работа после цельного шага: ставить ли тег, решает человек, это не ошибка;
- шаблон новее — обновление форка его путём: корень — раздел 5, бэкенд — `/backend:upgrade`, сайт —
  `(cd site && pnpm template:update)`, стратегия — слияние тега шаблона по её правилам;
- нет `origin`, `template` у форка или `github` у проекта на GitHub, push в `template` открыт, карта
  и диск разошлись — `/init-root`;
- срок задачи прошёл — показать, что уже есть, и новый срок с причиной, или закрыть задачу
  (`/plan-fact`).

Открытая задача без просрочки — не находка. Нечего делать — одна строка «всё чисто» и «Дальше» из
карты. Слои стратегии — `/entrypoint` в
`strategy/`, серверы — `(cd infra && make status)`.

## 5. Новая версия шаблона корня

По просьбе человека, когда шаблон корня новее `.template/version`:

```bash
git fetch template '+refs/tags/v*:refs/template/v*'   # теги шаблона — в свои ссылки, не в теги корня
git for-each-ref --format='%(refname:short)%0a%(contents)' refs/template/<новый тег>   # что сделать руками
git diff refs/template/<версия корня> refs/template/<новый тег> -- .gitignore CLAUDE.md AGENTS.md .claude .agents
```

Перенос — по смыслу: скиллы корня и `.agents/` — как в шаблоне; в `.claude/settings.json`, `CLAUDE.md` и
`.gitignore` правка шаблона встаёт рядом с данными проекта — свои ключи и запреты настроек, таблица
«Что где», этап и строки проекта остаются, строк README шаблона в `.gitignore` корня нет. Затем
`.template/version` — новый тег, коммит с «да» человека: `chore(template): шаблон корня vX.Y.Z`.

## Чего скилл не делает

- Не коммитит, не пушит и не тянет без просьбы; `fetch` трогает только ссылки `origin` и `github`.
- Не правит карту и remote сам — называет находку и путь к ней.
- Не смотрит слои стратегии и серверы: это `/entrypoint` и `make status` их репо.
