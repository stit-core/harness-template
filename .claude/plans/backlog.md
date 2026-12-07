# Backlog

Кандидаты в работу, ещё не взятые в план: `- **<id>** — что и зачем. Триггер: когда браться.`

- **pf-macos-windows** — `pf.py` (файловый замок `fcntl`/`msvcrt` и атомарная подмена `tasks.json` + `TABLE.md`)
  проверен на Linux (`--selftest`), но живого прогона на macOS и Windows не было. Триггер: первый участник проекта с
  рабочей копией корня на macOS или Windows.
- **root-status-kin-versions** — `<bot>` (`telegram-bot-template`) и `mobile` (`mobile-template`) пока не ведут
  `.template/version`, поэтому `/root-status` сверяет отставание от шаблона для корня, `strategy` (по тегам `v*`),
  `infra`, `backend`, `frontend` и `site`. Триггер: введение `.template/version` и штатного переноса обновлений в
  оставшихся шаблонах `stit-core`.
- **template-sync-helper** — перенос новой версии `harness-template` в корень живого проекта (`/root-status`, §6)
  выполняется осмысленным разбором `git diff` по управляющим файлам; при росте числа проектов пригодится скрипт сверки
  скиллов и запретов `.claude/settings.json` без затрагивания карты проекта. Триггер: ручное обновление корня на трёх и
  более активных проектах подряд.
