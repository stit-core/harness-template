---
name: root-status
description: Срез «где мы» по всем репо проекта из корня `~/git/<org>/` — ветка, незакоммиченное, расхождение с `origin` и зеркалом `github`, последний тег и коммиты после него, версия шаблона и его новые теги, сверка папок с таблицей «Что где» корневого `CLAUDE.md`, открытые сроки из таблицы «план — факт» и гигиена корня (`no_push` на `template`, забытые и грязные `git worktree`, битые симлинки `.agents/`, консистентность `.template/version`). Срез только читает; перенос новой версии шаблона корня — по просьбе, с «да». Звать в начале сессии, после паузы, перед коммитом, тегом или релизом и на вопрос «что с репо».
argument-hint: "[fetch]"
---

# /root-status — срез «где мы» по всем репо и гигиена корня

Один проход только на чтение из корня проекта. Итог — сводная таблица по всем репо, проверка гигиены
корня и список пунктов, ждущих действия; сами действия выполняются в конкретном репо по его правилам и
с «да» человека. Контур проверки — сам корень (`<org>/harness`) и все вложенные папки со своим `.git`,
сверяемые с таблицей «Что где» корневого `CLAUDE.md`.

## 1. Карта и диск

```bash
map=$(sed -n '/^## Что где/,/^## /p' CLAUDE.md | grep '^| `' | cut -d'|' -f2 | grep -o '`[^`]*/`' | tr -d '`')
for p in $map; do [ "$p" = "local/" ] || [ -d "$p" ] || echo "строка карты без папки: $p"; done
for d in */ .github/ .profile/; do [ -e "$d.git" ] || continue; grep -qxF "$d" <<<"$map" || echo "репо без строки: $d"; done
```

Пустой вывод означает полное совпадение карты и диска. Несколько папок в первой ячейке строки
поддерживаются; папки без `.git` (например, `local/`) ошибкой не считаются.

## 2. Гигиена корня и вложенных репо

Проверяем четыре инварианта чистоты контура: закрытый `no_push` на `template` во всех репо, отсутствие
забытых или грязных `git worktree`, отсутствие битых симлинков `AGENTS.md` и `.agents/`, а также
корректность и согласованность `.template/version`:

```bash
g() { git --no-optional-locks -C "$d" "$@" 2>/dev/null; }
for d in . */ .github/ .profile/; do
  d=${d%/}; [ -e "$d/.git" ] || continue
  # 1) Закрытый push в template
  if g remote get-url template >/dev/null; then
    [ "$(g remote get-url --push template)" = no_push ] || echo "гигиена [$d]: push в template открыт (нужен no_push)"
  fi
  # 2) Забытые или грязные git worktree
  main_wt=$(cd "$d" && pwd -P)
  while IFS= read -r line; do
    wt=${line#worktree }
    [ "$wt" = "$main_wt" ] && continue
    if [ ! -d "$wt" ]; then
      echo "гигиена [$d]: осиротевший worktree без папки ($wt) — нужен git worktree prune"
    else
      dirty=$(git --no-optional-locks -C "$wt" status --porcelain 2>/dev/null | wc -l)
      echo "гигиена [$d]: доп. worktree $wt (изменений: $dirty)"
    fi
  done < <(g worktree list --porcelain | grep '^worktree ')
  # 3) Мультиагентные симлинки AGENTS.md и .agents/
  if [ -f "$d/CLAUDE.md" ] && { [ ! -L "$d/AGENTS.md" ] || [ ! -e "$d/AGENTS.md" ]; }; then
    echo "гигиена [$d]: отсутствует или битый симлинк AGENTS.md -> CLAUDE.md"
  fi
  if [ -d "$d/.agents" ]; then
    while IFS= read -r bad; do
      echo "гигиена [$d]: битый симлинк $bad -> $(readlink "$bad")"
    done < <(find "$d/.agents" -type l ! -exec test -e {} \; -print 2>/dev/null)
  fi
  # 4) Формат и связность .template/version
  if [ -f "$d/.template/version" ]; then
    ver=$(tr -d '[:space:]' <"$d/.template/version")
    printf '%s\n' "$ver" | grep -Eq '^(template/)?v[0-9]+\.[0-9]+\.[0-9]+$' \
      || echo "гигиена [$d]: неверный формат .template/version (${ver:-пусто})"
    orig=$(g remote get-url origin)
    if ! printf '%s\n' "$orig" | grep -Eq '[:/]stit-core/[^/]*template[^/]*$' && ! g remote get-url template >/dev/null; then
      echo "гигиена [$d]: есть .template/version ($ver), но не настроен remote template"
    fi
  fi
done
if [ -f .template/version ] && [ -f harness-template/.template/version ]; then
  rv=$(tr -d '[:space:]' <.template/version)
  tv=$(tr -d '[:space:]' <harness-template/.template/version)
  [ "$rv" = "$tv" ] || echo "гигиена [.]: рассинхрон .template/version корня ($rv) и harness-template ($tv)"
fi
```

Пустой вывод — гигиена контура в порядке.

## 3. Каждый репо

С аргументом `fetch` сначала обновляем ссылки `origin` и `github`; без него расхождения `↓↑` и
`origin↔github` показываются по последнему локальному fetch (с явной пометкой в сводке):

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

Поля: `изменений` — число строк `git status --porcelain`; `↓↑` — отставание от upstream и неотправленные
коммиты; `origin↔github` — расхождение зеркал; `тег` — последний собственный тег и число коммитов после
него (`app-v*` у корня, `strategy` и вложенных корней; `v*` у код-репо).

## 4. Теги и шаблоны

Сетевая сверка через `ls-remote`: отправлен ли последний тег в `origin`/`github` и не вышел ли новый тег
в `template`. Версия шаблона читается из `.template/version` (поддерживаются оба формата — `vX.Y.Z` у
корня, `infra`, `frontend` и `site` и `template/vX.Y.Z` у Go-бэкенда); для `strategy` без
`.template/version` берётся последний слитый в историю тег `v*` шаблона. Если ни файла, ни тега нет —
шаблон ещё не ведёт версионированный перенос.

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
  ver=$(tr -d '[:space:]' <"$d/.template/version" 2>/dev/null)
  [ -n "$ver" ] || [ "$d" != strategy ] || ver=$(g tag --merged HEAD --list 'v*' --sort=-v:refname | head -1)
  g remote get-url template >/dev/null || { echo "$d: шаблон ${ver:-—}, remote template нет"; continue; }
  [ -n "$ver" ] || { echo "$d: версии шаблона нет"; continue; }
  case $ver in template/v*) p='refs/tags/template/v*' ;; *) p='refs/tags/v*' ;; esac
  if out=$(tags template "$p"); then
    latest=$(sed 's#.*refs/tags/##' <<<"$out" | grep -E '^(template/)?v[0-9]+\.[0-9]+\.[0-9]+$' | sort -V | tail -1)
    echo "$d: шаблон $ver, новейший ${latest:-—}"
  else echo "$d: шаблон $ver, template не ответил"; fi
done
```

Ответ «не ответил» при отсутствии сети или доступа отражается в сводке как «не проверено», а не как ошибка репо.

## 5. Сводка

Вверху — «Этап» и «В работе» из `CLAUDE.md`, а также открытые задачи из таблицы «план — факт» (просроченные первыми):

```bash
[ ! -d local/plan-fact ] || python3 -I .claude/skills/plan-fact/pf.py show --open
```

Команда данные не меняет (может лишь создать `.lock`). Если папки нет — блок сроков опускается; при
ненулевом коде пишем «таблица сроков недоступна» с причиной и продолжаем срез. Далее — сводная таблица:

| Репо | Ветка | Изменений | ↓↑ | origin↔github | Тег | Шаблон |
|---|---|---|---|---|---|---|
| корень | main | 0 | 0 0 | 0 0 | app-v0.1.0 +2 | v0.3.0 = |
| strategy | main | 3 | 0 2 | 0 0 | app-v0.1.0 +5 | v2.5.0 → v2.6.0 |
| infra | main | 0 | 0 0 | 0 0 | v0.1.0 | v0.1.0 = |
| backend | main | 0 | 0 0 | 0 0 | v0.2.0 | template/v1.6.0 = |

Под таблицей — блок «Ждёт действия» (по пункту на находку):

- незакоммиченные изменения — коммит по правилам репо; `↑` — push; `↓` — pull; нет upstream — первый push с `-u`;
- `origin↔github` не `0 0` или тег отсутствует в remote — дослать ветку/тег во второй remote;
- коммиты после тега — обычная работа после релиза (ставить ли новый тег, решает человек);
- шаблон новее — обновление штатным путём: корень — раздел 6 ниже, `infra` и `backend` — `/upgrade`
  (`make template-update`), `frontend` и `site` — `/upgrade` (`pnpm template:update`), `strategy` — слияние
  тега шаблона по её правилам;
- замечания гигиены: открыт push в `template` (`git -C <репо> remote set-url --push template no_push`),
  забытый или грязный `git worktree` (разобрать изменения и убрать `git worktree remove` / `prune`), битый
  симлинк в `AGENTS.md` или `.agents/`, рассинхрон `.template/version` или расхождение карты с папками на
  диске (`/init-root`);
- просрочена задача — показать текущий результат и сдвинуть срок с причиной либо закрыть задачу (`/plan-fact`).

Открытые задачи без просрочки в находки не выносятся. Если действий не требуется — одна строка «всё чисто»
и шаг «Дальше» из карты. Детализация по слоям стратегии — `/entrypoint` в `strategy/`, по серверам —
`(cd infra && make status)`.

## 6. Новая версия шаблона корня

По просьбе человека, когда в `template` вышел тег новее `.template/version`:

```bash
git fetch template '+refs/tags/v*:refs/template/v*'   # теги шаблона — отдельно от тегов корня app-v*
git for-each-ref --format='%(refname:short)%0a%(contents)' refs/template/<новый тег>
git diff refs/template/<версия корня> refs/template/<новый тег> -- \
  .gitignore CLAUDE.md AGENTS.md .claude/settings.json .claude/skills .agents
```

Переносим изменения по смыслу: скиллы корня и `.agents/` обновляем до шаблона; в `.claude/settings.json`,
`CLAUDE.md` и `.gitignore` совмещаем правки шаблона с данными проекта (сохраняя локальные настройки, таблицу
«Что где» и статус проекта; файлов самого шаблона `README.md`, `Makefile`, `.claude/plans/` и их блока в
`.gitignore` корня проекта нет). Обновляем `.template/version` и с «да» человека коммитим:
`chore(template): шаблон корня vX.Y.Z`.

## Чего скилл не делает

- Не коммитит, не пушит и не делает pull без просьбы (`fetch` обновляет только ссылки `origin` и `github`).
- Не правит карту, симлинки и remote молча — фиксирует расхождение и рекомендует шаг.
- Не заменяет `/entrypoint` в `strategy/` и `make status` в `infra/`.
