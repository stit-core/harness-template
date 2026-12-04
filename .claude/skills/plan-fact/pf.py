"""План и факт: когда назвали срок, какой, когда сделали — раньше или позже и почему.

Запуск из любой папки: python3 -I <корень>/.claude/skills/plan-fact/pf.py <команда>
  init                      первый запуск: папка и пустые данные; если данные уже есть, ничего не меняет
  plan --who "Экраны" --task "Экран настроек" --due +30 [--stage макет] [--about "…"] [--early]
       [--from 20:03 --source "почему не с часов"]
                            новая задача, печатает её номер. --due: ЧЧ:ММ, +30 (минут от начала)
                            или ГГГГ-ММ-ДД ЧЧ:ММ; ЧЧ:ММ раньше начала — это уже завтра
  early N                   работа началась раньше, чем назвали срок: факт — «не меньше» («≥»)
  move N --due 21:20 --why "…"     срок сдвинули; первый срок остаётся, с ним и сравниваем
  done N [--note "…"] [--at 20:58 --source "почему не с часов"]
                            сделано; печатает строку для отчёта
  drop N --why "…"          задачу сняли
  about N [--text "…"] [--stage макет]     дополнить описание, указать стадию
  show [--who …] [--like слово] [--stage макет] [--day ГГГГ-ММ-ДД] [--open]
                            задачи, число сделанных и медиана их факта. --like ищет в задаче, описании, итоге
                            и стадии; --like и --stage печатают описания; --open — открытые задачи,
                            просроченные первыми
  backup ПАПКА              копия данных и таблицы с датой и временем в имени; прежние копии остаются
  --selftest                проверка себя: временная папка, подменённые часы, без сети

Время ставят часы машины. --from и --at — ручное время: нужна причина (--source), запись помечена. Отсчёт — с
момента, когда назвали срок. В медиану и долю не идут «≥», ручное время и снятые задачи.
Данные — <корень>/local/plan-fact/: tasks.json и таблица для чтения TABLE.md, их пишет только эта команда, под
замком .lock. Корень — на три папки выше папки с pf.py, другой — ключом --root.
Отказ — текстом в stderr: код 2 — ошибка вызова, код 1 — остальное.
Нужен Python 3.9 или новее и только стандартная библиотека. На Windows и macOS не проверяли."""
import argparse
import contextlib
import errno
import io
import itertools
import json
import os
import re
import statistics
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timedelta
from pathlib import Path

try:
    import fcntl
except ImportError:
    fcntl = None
try:
    import msvcrt
except ImportError:
    msvcrt = None

DATA, TABLE, LOCK = "tasks.json", "TABLE.md", ".lock"
FMT = "%Y-%m-%dT%H:%M"
ENOUGH = 3  # меньше похожих задач — медиане не верим
WAIT = 10  # секунд ждём занятый замок
NO_FOLDER = "не указана папка для копии: её называет человек, по умолчанию папки нет"
clock = datetime.now  # --selftest подменяет

BUSY = {errno.EACCES, errno.EAGAIN, errno.EWOULDBLOCK, errno.EDEADLK}
REASONS = {
    errno.EACCES: "нет доступа",
    errno.EPERM: "нет доступа",
    errno.ENOENT: "нет такого файла или папки",
    errno.ENOTDIR: "на месте папки лежит файл",
    errno.EEXIST: "на месте папки лежит файл",
    errno.EISDIR: "на месте файла лежит папка",
    errno.ENOSPC: "на диске нет места",
    errno.EROFS: "диск только для чтения",
}


class Refusal(Exception):
    """Отказ с понятным текстом вместо трассировки. Код 2 — ошибка вызова, 1 — остальное."""

    def __init__(self, text, code=1):
        super().__init__(text)
        self.code = code


def reason(error):
    return REASONS.get(error.errno) or error.strerror or str(error)


# --- время ---


def now():
    return clock().replace(second=0, microsecond=0)


def stamp(moment):
    return moment.isoformat(timespec="minutes")


def parse_time(text, base, ahead=False):
    """ЧЧ:ММ, +минуты или полная дата. Считаем от base; с ahead время ЧЧ:ММ раньше base уходит на завтра."""
    text = text.strip()
    try:
        if re.fullmatch(r"\+[0-9]+", text):
            return base + timedelta(minutes=int(text[1:]))
        if re.fullmatch(r"[0-9]{1,2}:[0-9]{2}", text):
            hours, mins = map(int, text.split(":"))
            t = base.replace(hour=hours, minute=mins)
            return t + timedelta(days=1) if ahead and t < base else t
        return datetime.strptime(text.replace("T", " "), "%Y-%m-%d %H:%M")
    except (ValueError, OverflowError):
        raise Refusal(f"не понял время «{text}»: нужно ЧЧ:ММ, +минуты или «ГГГГ-ММ-ДД ЧЧ:ММ»", 2) from None


def by_hand(key, text, source, moment):
    """Ручное время: с причиной и не из будущего."""
    if not source:
        raise Refusal(f"{key} — ручное время: добавьте --source и напишите, почему оно не с часов", 2)
    t = parse_time(text, moment)
    if t > moment:
        raise Refusal(f"{key}: {hm(stamp(t))} ещё не наступило; если это было вчера, нужна полная дата", 2)
    return t


def hm(text, day=None):
    t = datetime.strptime(text, FMT)
    return t.strftime("%H:%M") if day and t.date() == day else t.strftime("%d.%m %H:%M")


def minutes(a, b):
    return int((datetime.strptime(b, FMT) - datetime.strptime(a, FMT)).total_seconds() // 60)


def span(m):
    m = abs(m)
    return f"{m} мин" if m < 60 else f"{m // 60} ч {m % 60:02d} мин"


# --- данные: чтение, запись, замок ---


def problem(tasks):
    """Почему записи нельзя прочитать; None — всё в порядке. Незнакомые поля не мешают и остаются."""
    if not isinstance(tasks, list):
        return "внутри не список задач"
    seen = set()
    for place, t in enumerate(tasks, 1):
        if not isinstance(t, dict) or type(t.get("n")) is not int:
            return f"запись {place} по порядку — не задача с номером"
        n = t["n"]
        if n in seen:
            return f"номер {n} повторяется"
        seen.add(n)
        if not all(isinstance(t.get(key), str) for key in ("who", "task", "from", "due")):
            return f"в задаче № {n} нет who, task, from или due"
        moves, manual = t.get("moves") or [], t.get("manual") or []
        if not isinstance(manual, list) or not isinstance(moves, list):
            return f"в задаче № {n} moves или manual — не список"
        if not all(isinstance(m, dict) and {"at", "due", "why"} <= set(m) for m in moves):
            return f"в задаче № {n} у сдвига нет at, due или why"
        times = [t["from"], t["due"], *(m[key] for m in moves for key in ("at", "due"))]
        for text in [*times, *filter(None, (t.get("moved"), t.get("done")))]:
            try:
                datetime.strptime(text, FMT)
            except (TypeError, ValueError):
                return f"в задаче № {n} не читается время «{text}»"
    return None


def load(home):
    """Задачи или None, если данных ещё не было. Битые и пропавшие данные — отказ: пустыми их не заменяем."""
    data, table = home / DATA, home / TABLE
    if not os.path.lexists(data):
        if os.path.lexists(table):
            raise Refusal(f"данные пропали: {table} есть, а {DATA} рядом нет. Ничего не меняю: верните {DATA} из копии")
        return None
    tasks = []
    try:
        tasks = json.loads(data.read_text(encoding="utf-8"))
        json.dumps(tasks, ensure_ascii=False).encode("utf-8")  # что прочитали, то сможем и записать
        why = problem(tasks)
    except OSError as e:
        why = reason(e)
    except (ValueError, RecursionError):
        why = "это не JSON в UTF-8"
    if why:
        raise Refusal(f"{data} не читается: {why}. Ничего не меняю: исправьте файл или верните его из копии")
    return tasks


def save(home, tasks):
    """Сначала пишем оба файла рядом, потом подменяем: сбой на полпути не портит прежние."""
    texts = {DATA: json.dumps(tasks, ensure_ascii=False, indent=1) + "\n", TABLE: build(tasks)}
    try:
        for name, text in texts.items():
            with open(home / (name + ".tmp"), "w", encoding="utf-8", newline="\n") as f:
                f.write(text)
                f.flush()
                os.fsync(f.fileno())
        os.replace(home / (DATA + ".tmp"), home / DATA)
    except OSError:
        for name in texts:
            with contextlib.suppress(OSError):
                (home / (name + ".tmp")).unlink()
        raise
    try:
        os.replace(home / (TABLE + ".tmp"), home / TABLE)
    except OSError as e:
        raise Refusal(
            f"запись сделана, но {TABLE} не обновилась ({reason(e)}): её обновит следующая команда, эту не повторяйте"
        ) from None


def grab(fd):
    """Взять замок, не дожидаясь: True — взяли, False — занят."""
    try:
        if fcntl:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        else:
            os.lseek(fd, 0, os.SEEK_SET)
            msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
    except OSError as e:
        if e.errno in BUSY:
            return False
        raise Refusal(f"замок здесь не работает ({reason(e)}), а без замка не пишем") from None
    return True


def release(fd):
    with contextlib.suppress(OSError):  # замок в любом случае снимет закрытие файла
        if fcntl:
            fcntl.flock(fd, fcntl.LOCK_UN)
        else:
            os.lseek(fd, 0, os.SEEK_SET)
            msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)


@contextlib.contextmanager
def locked(home):
    """Пока одна команда читает и пишет данные, другая ждёт."""
    fd = os.open(home / LOCK, os.O_RDWR | os.O_CREAT, 0o666)
    try:
        deadline = time.monotonic() + WAIT
        while not grab(fd):
            if time.monotonic() > deadline:
                raise Refusal(f"данные дольше {WAIT} с заняты другой командой. Ничего не меняю: повторите позже")
            time.sleep(0.02)
        try:
            yield
        finally:
            release(fd)
    finally:
        os.close(fd)


# --- таблица ---


def verdict(t):
    diff = minutes(t["due"], t["done"])
    if diff == 0:
        return "в срок"
    return ("раньше на " if diff < 0 else "позже на ") + span(diff)


def fact(t):
    return ("≥ " if t.get("early") else "") + span(minutes(t["from"], t["done"]))


def report(t):
    """Строка для отчёта: сравниваем с первым сроком."""
    line = f"план {span(minutes(t['from'], t['due']))} · факт {fact(t)} · {verdict(t)}"
    return line + (" · время вручную" if t.get("manual") else "")


def current(t):
    """Срок, который действует сейчас: последний сдвиг или первый срок."""
    return t.get("moved") or t["due"]


def rows_open(tasks):
    return sorted((t for t in tasks if not t.get("done") and not t.get("dropped")), key=current)


def rows_done(tasks):
    return sorted((t for t in tasks if t.get("done") and not t.get("dropped")), key=lambda t: (t["done"], t["n"]))


def fair(tasks):
    """Задачи для расчётов: сделаны, время — с часов, начали не раньше, чем назвали срок."""
    return [t for t in rows_done(tasks) if not t.get("early") and not t.get("manual")]


def left(t, moment):
    rest = minutes(stamp(moment), current(t))
    return f"осталось {span(rest)}" if rest >= 0 else f"просрочено на {span(rest)}"


def title(t):
    return t["task"] + (f" ({t['stage']})" if t.get("stage") else "")


def cell(text):
    return str(text or "").replace("|", "\\|").replace("\n", " ")


def build(tasks):
    moment = now()
    day = moment.date()

    def at(t, key):
        return hm(t[key], day) + (" (вручную)" if key in (t.get("manual") or []) else "")

    out = [
        "# План и факт",
        "",
        f"Обновлено {moment.strftime('%d.%m.%Y, %H:%M')}. Таблицу пишет `pf.py` скилла `/plan-fact`, руками её не",
        "правим. Отсчёт — с момента, когда назвали срок; сравниваем с первым сроком, сдвиги видны в описании.",
        "В скобках после задачи — стадия; «вручную» — время не с часов, почему — в описании.",
        "",
        "## В работе",
        "",
        "| № | Кто | Задача | Назвали срок | Срок | Сейчас |",
        "|---|---|---|---|---|---|",
    ]
    active = rows_open(tasks)
    for t in active:
        due = hm(current(t), day) + (f" (было {hm(t['due'], day)})" if t.get("moved") else "")
        state = left(t, moment)
        if state.startswith("просрочено"):
            state = f"**{state}**"
        out.append(f"| {t['n']} | {cell(t['who'])} | {cell(title(t))} | {at(t, 'from')} | {due} | {state} |")
    if not active:
        out.append("| — | — | нет задач | — | — | — |")
    out += [
        "",
        "## Сделано",
        "",
        "| № | Кто | Задача | Назвали срок | Срок | Сделали | План | Факт | Итог |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    done = rows_done(tasks)
    for t in reversed(done):
        out.append(
            f"| {t['n']} | {cell(t['who'])} | {cell(title(t))} | {at(t, 'from')} | {hm(t['due'], day)} | "
            f"{at(t, 'done')} | {span(minutes(t['from'], t['due']))} | {fact(t)} | "
            f"{verdict(t).replace('позже на', '**позже на**')} |"
        )
    if not done:
        out.append("| — | — | нет задач | — | — | — | — | — | — |")
    out += [
        "",
        "## Насколько точны сроки",
        "",
        "Доля — сколько времени в среднем заняла задача от обещанного (медиана «факт ÷ план»): 40 % — в 2,5 раза",
        "быстрее. Она — о сроках, а не о людях. Следующий срок называем по медиане факта похожих задач: её печатают",
        "`show --like` и `show --stage`. «≥» — задачу начали раньше, чем назвали срок, настоящее время больше; такие",
        "задачи, ручное время и снятые задачи в расчёт не идут.",
        "",
        "| Кто | Задач | Не позже срока | Доля от плана |",
        "|---|---|---|---|",
    ]
    counted = fair(tasks)
    groups = [(who, [t for t in counted if t["who"] == who]) for who in sorted({t["who"] for t in counted})]
    for who, mine in [*groups, ("все", counted)]:
        if not mine:
            out.append("| — | нет задач | — | — |")
            continue
        good = sum(minutes(t["due"], t["done"]) <= 0 for t in mine)
        shares = [minutes(t["from"], t["done"]) / max(1, minutes(t["from"], t["due"])) for t in mine]
        out.append(f"| {cell(who)} | {len(mine)} | {good} | {round(statistics.median(shares) * 100)} % |")
    out += ["", "## Описания", ""]
    for t in sorted(tasks, key=lambda t: -t["n"]):
        out += [f"### № {t['n']} · {t['who']} · {t['task']}", "", t.get("about") or "Описания нет."]
        for label, key in (("Стадия", "stage"), ("Итог", "note"), ("Откуда время", "source"), ("Снята", "dropped")):
            if t.get(key):
                out.append(f"- {label}: {t[key]}")
        for m in t.get("moves") or []:
            out.append(f"- Срок сдвинули {hm(m['at'], day)} на {hm(m['due'], day)}: {m['why']}")
        out.append("")
    return "\n".join(out).rstrip("\n") + "\n"


# --- команды ---


def plain(text):
    """Для поиска: регистр и «ё» не важны."""
    return str(text or "").lower().replace("ё", "е")


def summary(tasks, name):
    """Сколько сделано и какова медиана факта; задач меньше трёх — «похожих мало», без медианы."""
    done, counted = rows_done(tasks), fair(tasks)
    text = f"{name}: {len(done)}"
    if len(counted) < len(done):
        text += f", в расчёте {len(counted)} — без «≥» и ручного времени"
    if len(counted) < ENOUGH:
        return f"{text}. Похожих мало: срок — по своей оценке, с пометкой «похожих мало»."
    middle = statistics.median(minutes(t["from"], t["done"]) for t in counted)
    return f"{text}. Медиана факта — {span(int(middle + 0.5))}."


def show(tasks, args):
    if args.day is not None and not re.fullmatch(r"[0-9]{4}-[0-9]{2}(-[0-9]{2})?", args.day):
        raise Refusal(f"не понял день «{args.day}»: нужно ГГГГ-ММ-ДД или месяц ГГГГ-ММ", 2)
    moment = now()
    found = []
    for t in tasks:
        text = " ".join(plain(t.get(key)) for key in ("task", "about", "note", "stage"))
        if (
            plain(args.who) in plain(t["who"])
            and plain(args.like) in text
            and plain(args.stage) in plain(t.get("stage"))
            and t["from"].startswith(args.day or "")
        ):
            found.append(t)
    out = []
    for t in rows_open(found) if args.open else found:
        if t.get("dropped"):
            state = "снята"
        elif t.get("done"):
            state = f"{hm(t['done'])}, факт {fact(t)}, {verdict(t)}"
        else:
            state = "в работе, " + (f"срок сдвинут на {hm(t['moved'])}, " if t.get("moved") else "") + left(t, moment)
        if t.get("manual"):
            state += ", время вручную"
        plan = span(minutes(t["from"], t["due"]))
        out.append(f"№ {t['n']:>3} | {t['who']} | {title(t)} | срок {hm(t['due'])}, план {plan} | {state}")
        if (args.like or args.stage) and t.get("about") and not args.open:  # похожесть видно по описанию
            out.append("      " + " ".join(str(t["about"]).split()))
    if not args.open:
        name = "Похожих сделанных" if args.who or args.like or args.stage else "Сделанных"
        return "\n".join([*out, summary(found, name)])
    late = sum(left(t, moment).startswith("просрочено") for t in rows_open(found))
    return "\n".join([*out, f"Открытых: {len(out)}, просрочено: {late}."])


def change(tasks, args):
    """Команды, которые меняют записи: правим tasks и возвращаем ответ."""
    moment = now()
    if args.cmd == "plan":
        start = moment if args.start is None else by_hand("--from", args.start, args.source, moment)
        due = parse_time(args.due, start, ahead=True)
        if due <= start:
            raise Refusal("срок должен быть позже начала", 2)
        t = {"n": max((x["n"] for x in tasks), default=0) + 1, "who": args.who, "task": args.task,
             "from": stamp(start), "due": stamp(due)}
        extra = {"stage": args.stage, "about": args.about, "source": args.source, "early": args.early,
                 "manual": None if args.start is None else ["from"]}
        t.update({key: value for key, value in extra.items() if value})
        tasks.append(t)
        return f"№ {t['n']}: {t['who']} — {title(t)}, срок {hm(t['due'])}"

    t = next((x for x in tasks if x["n"] == args.n), None)
    if not t:
        raise Refusal(f"задачи № {args.n} нет")
    if args.cmd in ("move", "done", "drop") and (t.get("done") or t.get("dropped")):
        raise Refusal(f"задача № {args.n} уже закрыта")
    if args.cmd == "move":
        due = parse_time(args.due, moment, ahead=True)
        if due <= moment:
            raise Refusal("новый срок должен быть позже, чем сейчас", 2)
        t["moved"] = stamp(due)
        t["moves"] = [*(t.get("moves") or []), {"at": stamp(moment), "due": t["moved"], "why": args.why}]
        return f"№ {args.n}: срок сдвинут на {hm(t['moved'])}"
    if args.cmd == "done":
        done = moment if args.at is None else by_hand("--at", args.at, args.source, moment)
        if minutes(t["from"], stamp(done)) < 0:
            raise Refusal(f"время готовности {hm(stamp(done))} раньше, чем назвали срок, — {hm(t['from'])}", 2)
        t["done"] = stamp(done)
        if args.at is not None:
            t["manual"] = [*(t.get("manual") or []), "done"]
        if args.source:
            t["source"] = "; ".join(filter(None, (t.get("source"), args.source)))
        if args.note:
            t["note"] = args.note
        return f"№ {args.n}: сделано в {hm(t['done'])}\n{report(t)}"
    if args.cmd == "early":
        t["early"] = True
        return f"№ {args.n}: начата раньше, чем назвали срок"
    if args.cmd == "drop":
        t["dropped"] = args.why
        return f"№ {args.n}: снята"
    if not args.text and not args.stage:
        raise Refusal("нечего записать: добавьте --text или --stage", 2)
    if args.text:
        t["about"] = f"{t.get('about') or ''} {args.text}".strip()
    if args.stage:
        t["stage"] = args.stage
    return f"№ {args.n}: описание дополнено"


def untouched(home):
    """Замка ещё нет — команды здесь не работали. Читаем данные до него, чтобы при отказе ничего не создать."""
    return not (home / LOCK).exists() and load(home) is None


def init(home):
    untouched(home)  # битые и пропавшие данные — отказ
    home.mkdir(parents=True, exist_ok=True)
    with locked(home):
        tasks = load(home)
        if tasks is not None:
            return f"данные уже есть, задач: {len(tasks)}. Ничего не меняю: {home}"
        save(home, [])
    return f"готово, таблица пустая: {home / TABLE}"


def backup(home, tasks, target):
    if not target.strip():
        raise Refusal(NO_FOLDER, 2)
    folder = full(target)
    if not os.path.isdir(folder):
        raise Refusal(f"папка для копии недоступна: {folder}. Создайте её или подключите диск")
    real = folder.resolve()
    if any(os.path.samefile(path, home) for path in (real, *real.parents)):
        raise Refusal(f"копия внутри папки данных пропадёт вместе с ними: {folder}. Нужна другая папка")
    if not os.path.lexists(home / TABLE):
        save(home, tasks)
    copies = [(Path(name), (home / name).read_bytes()) for name in (DATA, TABLE)]
    when = clock().strftime("%Y-%m-%d-%H%M%S")
    for number in itertools.count(1):
        tail = when if number == 1 else f"{when}-{number}"
        made = []
        try:
            for name, content in copies:
                path = folder / f"{name.stem}-{tail}{name.suffix}"
                with open(path, "xb") as f:  # x: есть такой файл — не перезаписываем
                    made.append(path)
                    f.write(content)
                    f.flush()
                    os.fsync(f.fileno())
            return "копия записана:\n" + "\n".join(map(str, made))
        except OSError as e:
            for path in made:  # неполную копию убираем, чужих файлов здесь нет
                with contextlib.suppress(OSError):
                    path.unlink()
            if not isinstance(e, FileExistsError):
                raise Refusal(f"копия в {folder} не записалась: {reason(e)}") from None


def full(text):
    return Path(os.path.abspath(os.path.expanduser(text)))


def find_root(text):
    if text is not None and not text.strip():
        raise Refusal("--root пустой: укажите папку", 2)
    here = Path(__file__).resolve()
    if text is None and len(here.parents) < 4:
        raise Refusal(f"не нашёл корень проекта на три папки выше {here.parent}: укажите --root", 2)
    root = here.parents[3] if text is None else full(text)
    if not os.path.isdir(root):
        raise Refusal(f"корня проекта нет: {root}", 2)
    return root


def execute(args):
    for key in ("who", "task", "stage", "about", "text", "note", "why", "source", "like"):
        text = getattr(args, key, None)
        if text is None:
            continue
        try:
            text.encode("utf-8")
        except UnicodeEncodeError:
            raise Refusal(f"--{key}: текст не в UTF-8", 2) from None
        text = text.strip() if key in ("about", "text", "note") else " ".join(text.split())
        if not text:
            raise Refusal(f"--{key}: текст пустой", 2)
        setattr(args, key, text)
    if not fcntl and not msvcrt:
        raise Refusal("в этом Python нет ни fcntl, ни msvcrt: замок не поставить, а без замка не пишем")
    home = find_root(args.root) / "local" / "plan-fact"
    if args.cmd == "init":
        return init(home)
    empty = Refusal(f"данных ещё нет: {home}. Первый запуск — команда init")
    if untouched(home):
        raise empty
    with locked(home):
        tasks = load(home)
        if tasks is None:
            raise empty
        if args.cmd == "show":
            return show(tasks, args)
        if args.cmd == "backup":
            return backup(home, tasks, args.folder)
        answer = change(tasks, args)
        save(home, tasks)
        return answer


# --- вызов ---


class Parser(argparse.ArgumentParser):
    """argparse с русской справкой и ошибками; ключи пишем полностью."""

    ERRORS = (
        (r"the following arguments are required: ПАПКА", NO_FOLDER),
        (r"the following arguments are required: (.+)", r"не хватает: \1"),
        (r"argument (\S+): expected one argument", r"у \1 нет значения; если оно начинается с дефиса — \1=значение"),
        (r"argument (\S+): ignored explicit argument .+", r"у \1 не бывает значения"),
        (r"argument .+?: invalid choice: '?(.+?)'? \(.+", r"команды «\1» нет"),
        (r"unrecognized arguments: (.+)", r"лишнее в вызове: \1"),
    )

    def __init__(self, **options):
        shape = argparse.RawDescriptionHelpFormatter
        super().__init__(add_help=False, allow_abbrev=False, formatter_class=shape, **options)
        self._positionals.title, self._optionals.title = "что указать", "ключи"
        self.add_argument("-h", "--help", action="help", help="эта справка")

    def format_help(self):
        return super().format_help().replace("usage: ", "вызов: ", 1)

    def error(self, message):
        for pattern, text in self.ERRORS:
            match = re.fullmatch(pattern, message, re.S)
            if match:
                message = match.expand(text)
                break
        else:
            message = f"не понял вызов: {message}"
        raise Refusal(f"{message}. Справка: {self.prog} --help", 2)


def number(text):
    if not re.fullmatch(r"[0-9]{1,9}", text):
        raise Refusal(f"номер задачи — целое число, а не «{text}»", 2)
    return int(text)


def parser():
    p = Parser(prog="pf.py", description=__doc__)
    commands = p.add_subparsers(dest="cmd", title="команды", metavar="команда")
    root = {"metavar": "ПАПКА", "help": "другой корень проекта"}
    p.add_argument("--root", **root)
    p.add_argument("--selftest", action="store_true", help="проверить себя")

    def command(name, text, numbered=True):
        c = commands.add_parser(name, help=text, description=text)
        c.add_argument("--root", default=argparse.SUPPRESS, **root)
        if numbered:
            c.add_argument("n", type=number, metavar="номер", help="номер задачи")
        return c

    due = "срок: ЧЧ:ММ, +минуты или «ГГГГ-ММ-ДД ЧЧ:ММ»"
    stage = "стадия: например, макет, бэкенд, фронтенд, инфра"
    source = "откуда время; обязателен при "

    command("init", "первый запуск: папка и пустые данные", numbered=False)

    c = command("plan", "новая задача: назвали срок", numbered=False)
    c.add_argument("--who", required=True, metavar="КТО", help="кто ведёт: сессия или агент")
    c.add_argument("--task", required=True, metavar="ЗАДАЧА", help="что за результат")
    c.add_argument("--due", required=True, metavar="СРОК", help=due)
    c.add_argument("--stage", metavar="СТАДИЯ", help=stage)
    c.add_argument("--about", metavar="ТЕКСТ", help="описание: по нему ищут похожие задачи")
    c.add_argument("--early", action="store_true", help="работа началась раньше, чем назвали срок")
    c.add_argument("--from", dest="start", metavar="ВРЕМЯ", help="ручное время, когда назвали срок; нужен --source")
    c.add_argument("--source", metavar="ТЕКСТ", help=source + "--from")

    command("early", "работа началась раньше, чем назвали срок")

    c = command("move", "срок сдвинули; первый срок остаётся")
    c.add_argument("--due", required=True, metavar="СРОК", help=f"новый {due}")
    c.add_argument("--why", required=True, metavar="ТЕКСТ", help="причина")

    c = command("done", "сделано; печатает строку для отчёта")
    c.add_argument("--note", metavar="ТЕКСТ", help="итог: что ускорило или задержало")
    c.add_argument("--at", metavar="ВРЕМЯ", help="ручное время готовности; нужен --source")
    c.add_argument("--source", metavar="ТЕКСТ", help=source + "--at")

    c = command("drop", "задачу сняли, в расчёт она не идёт")
    c.add_argument("--why", required=True, metavar="ТЕКСТ", help="причина")

    c = command("about", "дополнить описание, указать стадию")
    c.add_argument("--text", metavar="ТЕКСТ", help="что дописать в описание")
    c.add_argument("--stage", metavar="СТАДИЯ", help=stage)

    c = command("show", "задачи, число сделанных и медиана их факта", numbered=False)
    c.add_argument("--who", metavar="КТО", help="кто вёл")
    c.add_argument("--like", metavar="СЛОВО", help="слово из задачи, описания, итога или стадии")
    c.add_argument("--stage", metavar="СТАДИЯ", help="стадия")
    c.add_argument("--day", metavar="ДЕНЬ", help="когда назвали срок: ГГГГ-ММ-ДД или месяц ГГГГ-ММ")
    c.add_argument("--open", action="store_true", help="только открытые, просроченные первыми")

    c = command("backup", "копия данных и таблицы; прежние копии остаются", numbered=False)
    c.add_argument("folder", metavar="ПАПКА", help="куда скопировать: папку называет человек")
    return p


def main(argv=None):
    try:
        args = parser().parse_args(argv)
        if args.selftest:
            return selftest()
        if not args.cmd:
            raise Refusal("нужна команда. Справка: pf.py --help", 2)
        answer = execute(args)
    except Refusal as e:
        print(f"pf.py: {e}", file=sys.stderr)
        return e.code
    except OSError as e:
        print(f"pf.py: {reason(e)}" + (f": {e.filename}" if e.filename else ""), file=sys.stderr)
        return 1
    print(answer)
    return 0


def cli():
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="replace")  # знака нет в кодировке терминала — печатаем «?»
    try:
        code = main()
        if sys.stdout:
            sys.stdout.flush()
        return code
    except BrokenPipeError:  # читатель закрылся раньше, как head: данные уже записаны
        os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())
        return 1
    except KeyboardInterrupt:
        print("pf.py: прервано", file=sys.stderr)
        return 130


# --- самопроверка ---

# Отдельный процесс для проверки замка: ждёт файл go и подряд добавляет задачи.
WORKER = """
import importlib.util, pathlib, sys, time
script, root, who, count = sys.argv[1:]
spec = importlib.util.spec_from_file_location("pf", script)
pf = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pf)
pathlib.Path(root, "ready-" + who).touch()
while not pathlib.Path(root, "go").exists():
    time.sleep(0.001)
for i in range(int(count)):
    if pf.main(["--root", root, "plan", "--who", who, "--task", who + str(i), "--due", "+30"]):
        sys.exit(1)
"""


class FakeMsvcrt:
    """Поддельный msvcrt: помнит вызовы и первые busy раз отвечает ошибкой."""

    LK_NBLCK, LK_UNLCK = 2, 0

    def __init__(self, busy=0, code=errno.EACCES):
        self.busy, self.code, self.calls = busy, code, []

    def locking(self, fd, mode, size):
        self.calls.append((mode, size, os.lseek(fd, 0, os.SEEK_CUR)))
        if mode == self.LK_NBLCK and self.busy:
            self.busy -= 1
            raise OSError(self.code, "fake")


def selftest():
    """Команды, отказы и замок — во временной папке. Печатает «OK: N проверок» или что не прошло."""
    global clock, fcntl, msvcrt, WAIT
    kept = clock, fcntl, msvcrt, WAIT
    count, failed, tmp, root, moment = 0, [], None, None, None

    def check(name, ok, got=""):
        nonlocal count
        count += 1
        if not ok:
            failed.append(f"{name}{f'. Вышло: {got}' if got else ''}")

    def at(text):  # перевести часы; секунды должны отбрасываться
        nonlocal moment
        moment = datetime(2001, 2, 3, *map(int, text.split(":")), 40)

    def fresh(name, *, ready=True):  # новый корень, на часах 10:00
        nonlocal root
        root = Path(tmp, name)
        root.mkdir()
        at("10:00")
        if ready:
            call("init")

    def files():
        return {str(p): p.read_bytes() if p.is_file() else None for p in root.rglob("*")}

    def read(name):
        return (root / "local" / "plan-fact" / name).read_text(encoding="utf-8")

    def put(name, content):
        path = root / "local" / "plan-fact" / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)

    def task(n):
        return next(t for t in json.loads(read(DATA)) if t["n"] == n)

    def call(*argv):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            try:
                code = main(["--root", str(root), *map(str, argv)])
            except SystemExit as e:  # так выходит --help
                code = e.code or 0
        return code, out.getvalue(), err.getvalue()

    def works(name, *argv, has=()):
        code, out, err = call(*argv)
        check(name, code == 0 and not err and all(text in out for text in has), out + err)
        return out

    def refuses(name, *argv, has):  # понятный отказ: код не 0, в файлах ничего не изменилось
        before = files()
        code, out, err = call(*argv)
        clear = err.startswith("pf.py: ") and has in err and "Traceback" not in err
        check(name, code in (1, 2) and not out and clear and files() == before, f"код {code}. {out}{err}")

    def new(*options, due="+30"):
        return ["plan", "--who", "А", "--task", "Задача", "--due", due, *options]

    def made(fact_minutes, *options, done=()):  # сделанная задача с нужным фактом
        nonlocal moment
        call(*new(*options))
        moment += timedelta(minutes=fact_minutes)
        call("done", len(json.loads(read(DATA))), *done)

    def scenario():
        global clock, fcntl, msvcrt, WAIT
        nonlocal moment

        def fake_clock():
            return moment

        clock = fake_clock
        every = [new(), ["early", 1], ["move", 1, "--due", "+5", "--why", "п"], ["done", 1], ["drop", 1, "--why", "п"],
                 ["about", 1, "--text", "т"], ["show"], ["show", "--open"], ["backup", tmp]]

        # первый запуск
        fresh("init", ready=False)
        for argv in every:
            refuses(f"{argv[0]} без данных подсказывает init", *argv, has="команда init")
        works("init создаёт данные", "init", has=["готово"])
        check("после init список пустой", read(DATA) == "[]\n" and "нет задач" in read(TABLE), read(TABLE))
        works("plan после init", *new(), has=["№ 1: А — Задача, срок 03.02 10:30"])
        before = files()
        works("повторный init видит данные", "init", has=["данные уже есть, задач: 1"])
        check("повторный init ничего не меняет", files() == before)

        # план, факт, строка для отчёта
        fresh("flow")
        works("plan со стадией", "plan", "--who", "Экраны", "--task", "Экран | настроек", "--due", "+30", "--stage",
              "макет", "--about", "Две формы", has=["№ 1: Экраны — Экран | настроек (макет), срок 03.02 10:30"])
        check("plan берёт время с часов", task(1) == {
            "n": 1, "who": "Экраны", "task": "Экран | настроек", "from": "2001-02-03T10:00",
            "due": "2001-02-03T10:30", "stage": "макет", "about": "Две формы"}, task(1))
        at("10:22")
        works("done печатает строку для отчёта", "done", 1, "--note", "готовая форма",
              has=["сделано в 03.02 10:22\nплан 30 мин · факт 22 мин · раньше на 8 мин\n"])
        row = "| 1 | Экраны | Экран \\| настроек (макет) | 10:00 | 10:30 | 10:22 | 30 мин | 22 мин | раньше на 8 мин |"
        check("строка в таблице", row in read(TABLE), read(TABLE))
        lines = "Две формы\n- Стадия: макет\n- Итог: готовая форма\n"
        check("стадия и итог в описании", lines in read(TABLE), read(TABLE))
        works("about дописывает текст", "about", 1, "--text", "и кнопка", has=["описание дополнено"])
        works("about меняет стадию", "about", 1, "--stage", "бэкенд")
        check("описание и стадия дополнены", (task(1)["about"], task(1)["stage"]) == ("Две формы и кнопка", "бэкенд"))
        names = sorted(Path(p).name for p, content in files().items() if content is not None)
        check("временных файлов не остаётся", names == [LOCK, TABLE, DATA], names)
        for argv in (["done", 1], ["move", 1, "--due", "+5", "--why", "п"], ["drop", 1, "--why", "п"]):
            refuses(f"{argv[0]} у закрытой задачи", *argv, has="уже закрыта")

        # первый срок и сдвиги
        fresh("move")
        call(*new(due="10:20"))
        at("10:15")
        works("move сдвигает срок", "move", 1, "--due", "10:40", "--why", "ждали доступ", has=["на 03.02 10:40"])
        check("в работе видны оба срока", "| 10:40 (было 10:20) | осталось 25 мин |" in read(TABLE), read(TABLE))
        at("10:35")
        works("второй сдвиг", "move", 1, "--due", "+15", "--why", "больше экранов", has=["сдвинут на 03.02 10:50"])
        at("10:45")
        works("done сравнивает с первым сроком", "done", 1, has=["план 20 мин · факт 45 мин · позже на 25 мин"])
        moves = [(m["at"][-5:], m["due"][-5:], m["why"]) for m in task(1)["moves"]]
        check("первый срок и сдвиги остались", task(1)["due"].endswith("10:20") and moves == [
            ("10:15", "10:40", "ждали доступ"), ("10:35", "10:50", "больше экранов")], task(1))
        check("опоздание и сдвиг в таблице", "| **позже на** 25 мин |" in read(TABLE)
              and "- Срок сдвинули 10:15 на 10:40: ждали доступ" in read(TABLE), read(TABLE))

        # сроки: правила времени
        fresh("due")
        works("ЧЧ:ММ раньше начала — завтра", *new(due="09:30"), has=["срок 04.02 09:30"])
        works("полная дата", *new(due="2001-02-05 08:00"), has=["срок 05.02 08:00"])
        for text in ("10:00", "+0", "2001-02-03 09:00"):
            refuses(f"срок «{text}» не позже начала", *new(due=text), has="позже начала")
        for text in ("25:00", "завтра", "-5", "+9" * 9, "+" + "9" * 15, ""):
            refuses(f"непонятный срок «{text}»", *new(due=text), has="не понял время")
        refuses("сдвиг в прошлое", "move", 1, "--due", "2001-02-03 09:00", "--why", "п", has="позже, чем сейчас")

        # «≥» и снятые
        fresh("early")
        call(*new("--early", due="+10"))
        call(*new(due="+10"))
        works("early помечает задачу", "early", 2, has=["начата раньше"])
        call(*new())
        at("10:10")
        for n in (1, 2):
            works("done с «≥», в срок", "done", n, has=["план 10 мин · факт ≥ 10 мин · в срок\n"])
        works("drop снимает задачу", "drop", 3, "--why", "не нужна", has=["снята"])
        check("снятая видна в описании", "- Снята: не нужна" in read(TABLE) and "| 3 |" not in read(TABLE), read(TABLE))
        check("«≥» и снятые не идут в точность", "| — | нет задач | — | — |" in read(TABLE), read(TABLE))

        # ручное время
        fresh("manual")
        refuses("--from без --source", *new("--from", "09:40"), has="добавьте --source")
        refuses("--from из будущего", *new("--from", "10:05", "--source", "журнал"), has="ещё не наступило")
        works("--from с --source", *new("--from", "09:40", "--source", "письмо"), has=["срок 03.02 10:10"])
        check("начало помечено", "| 09:40 (вручную) | 10:10 | осталось 10 мин |" in read(TABLE), read(TABLE))
        refuses("--at без --source", "done", 1, "--at", "09:55", has="добавьте --source")
        refuses("--at из будущего", "done", 1, "--at", "10:01", "--source", "журнал", has="ещё не наступило")
        refuses("--at раньше начала", "done", 1, "--at", "09:39", "--source", "журнал", has="раньше, чем назвали срок")
        works("--at с --source", "done", 1, "--at", "09:55", "--source", "журнал",
              has=["план 30 мин · факт 15 мин · раньше на 15 мин · время вручную\n"])
        check("запись помечена, причины сохранены", (task(1)["manual"], task(1)["source"]) == (
            ["from", "done"], "письмо; журнал"), task(1))
        row = "| 09:40 (вручную) | 10:10 | 09:55 (вручную) |"
        check("оба времени помечены в таблице", row in read(TABLE), read(TABLE))
        check("ручное время не идёт в точность", "| — | нет задач | — | — |" in read(TABLE), read(TABLE))
        call(*new("--source", "слово человека"))
        check("--source без --from — время с часов", "manual" not in task(2) and task(2)["source"], task(2))

        # стадия и похожие
        fresh("similar")
        made(10, "--stage", "Макет")
        made(40, "--stage", "макет", done=["--note", "Отчёт готов"])
        out = works("двух похожих мало", "show", "--stage", "макет", has=["Похожих сделанных: 2. Похожих мало"])
        check("без медианы, когда похожих мало", "Медиана" not in out, out)
        works("мало и без отбора", "show", has=["Сделанных: 2. Похожих мало"])
        made(20, "--about", "экран\nмакета")
        made(500, "--stage", "макет", "--early")
        made(600, "--stage", "макет", "--from", "2001-02-03 10:00", "--source", "журнал")
        call(*new("--stage", "макет"))
        call("drop", 6, "--why", "п")
        call(*new("--stage", "макет"))
        call(*new("--stage", "инфра"))
        out = works("медиана без «≥», ручных и снятых", "show", "--like", "МАКЕТ", has=[
            "Похожих сделанных: 5, в расчёте 3 — без «≥» и ручного времени. Медиана факта — 20 мин."])
        check("--like ищет и в описании, и в стадии", re.findall("^№ +([0-9]+)", out, re.M) == list("1234567"), out)
        check("у похожих видно описание", "\n      экран макета\n" in out and "снята" in out, out)
        out = works("show --stage ищет только стадию", "show", "--stage", "макет", has=["в расчёте 2", "Похожих мало"])
        check("--stage не смотрит в описание", re.findall("^№ +([0-9]+)", out, re.M) == list("124567"), out)
        works("--like ищет в итоге, «ё» не важна", "show", "--like", "отчет", has=["Похожих сделанных: 1."])
        works("ничего похожего", "show", "--like", "бот", has=["Похожих сделанных: 0. Похожих мало"])
        out = works("show без отбора", "show", has=["Сделанных: 5, в расчёте 3", "Медиана факта — 20 мин."])
        check("show без отбора — все задачи без описаний", out.count("№ ") == 8 and "экран макета" not in out, out)
        works("show --who", "show", "--who", "а", "--day", "2001-02-03", has=["Похожих сделанных: 5, в расчёте 3"])
        works("show --who никого", "show", "--who", "Бот", has=["Похожих сделанных: 0. Похожих мало"])
        works("show --day месяцем", "show", "--day", "2001-02", has=["Сделанных: 5"])
        rows = "|---|---|---|---|\n| А | 3 | 2 | 67 % |\n| все | 3 | 2 | 67 % |\n"
        check("точность — только по трём задачам", rows in read(TABLE), read(TABLE))

        # открытые: просроченные первыми
        fresh("open")
        works("открытых нет", "show", "--open", has=["Открытых: 0, просрочено: 0."])
        for text in ("12:00", "10:10", "10:05", "10:20"):
            call(*new(due=text))
        call("done", 3)
        call("move", 2, "--due", "10:25", "--why", "п")
        at("10:30")
        before = files()
        out = works("show --open", "show", "--open", has=[
            "Открытых: 3, просрочено: 2.", "просрочено на 10 мин", "сдвинут на 03.02 10:25, просрочено на 5 мин",
            "осталось 1 ч 30 мин"])
        check("show ничего не меняет", files() == before)
        check("просроченные первыми", re.findall("^№ +([0-9]+)", out, re.M) == list("421"), out)
        works("--open вместе с --who", "show", "--open", "--who", "Б", has=["Открытых: 0"])

        # ошибки вызова
        fresh("calls")
        call(*new())
        for argv, text in (
            ([], "нужна команда"), (["пуск"], "команды «пуск» нет"), (["plan"], "не хватает: --who, --task, --due"),
            (["done"], "не хватает: номер"), (["done", "первая"], "целое число"), (["done", 9], "задачи № 9 нет"),
            (["done", 1, "--at"], "у --at нет значения"), (new("--early=да"), "у --early не бывает значения"),
            (["show", "--sta", "макет"], "лишнее в вызове: --sta"), (["about", 1], "добавьте --text или --stage"),
            (["show", "--day", ""], "не понял день"), (["show", "--like", " "], "--like: текст пустой"),
            (["drop", 1, "--why", "\udcff"], "--why: текст не в UTF-8"), (["show", "--root", ""], "--root пустой"),
            (["show", "--root", str(root / "нет")], "корня проекта нет"),
        ):
            refuses(f"отказ: {text}", *argv, has=text)
        for name in ("", "init", "plan", "early", "move", "done", "drop", "about", "show", "backup"):
            argv = [*filter(None, [name]), "--help"]
            out = works(f"справка: {argv}", *argv, has=["вызов: pf.py", "эта справка"])
            check(f"справка по-русски: {argv}", not re.search("usage|options|optional|positional|exit", out), out)

        # битые и пропавшие данные
        good = {"n": 1, "who": "А", "task": "Б", "from": "2001-02-03T10:00", "due": "2001-02-03T10:30"}
        for place, (name, content) in enumerate((
            ("оборванный JSON", b"[{"), ("пустой файл", b""), ("не UTF-8", b"[\xff]"), ("не список", b"{}"),
            ("не задача", b"[1]"), ("задача без полей", b'[{"n": 1}]'),
            ("повтор номера", json.dumps([good, good]).encode()),
            ("битое время", json.dumps([{**good, "done": "10:20"}]).encode()),
            ("пустое время", json.dumps([{**good, "due": ""}]).encode()),
            ("битый сдвиг", json.dumps([{**good, "moves": [{"at": "x"}]}]).encode()),
            ("сдвиг без времени", json.dumps([{**good, "moves": [{"at": "", "due": "", "why": "п"}]}]).encode()),
            ("половина знака", json.dumps([{**good, "task": "\ud83d"}]).encode()),
        )):
            fresh(f"broken{place}", ready=False)
            put(DATA, content)
            put(TABLE, b"old")
            for argv in (["init"], *every):
                refuses(f"{name}: {argv[0]} ничего не меняет", *argv, has="не читается")
        fresh("lost", ready=False)
        put(TABLE, b"old")
        for argv in (["init"], *every):
            refuses(f"данные пропали: {argv[0]} ничего не меняет", *argv, has="данные пропали")

        # сбой записи: прежние файлы целы, временных нет
        fresh("full")
        call(*new())

        def no_space(fd):
            raise OSError(errno.ENOSPC, "fake")

        fsync, os.fsync = os.fsync, no_space
        try:
            refuses("нет места для записи", *new(), has="на диске нет места")
            refuses("нет места для копии", "backup", root, has="на диске нет места")
        finally:
            os.fsync = fsync

        # старая запись: только прежние поля
        fresh("old", ready=False)
        old = {**good, "about": "Описание", "source": "письмо", "note": "Итог", "moved": "2001-02-03T10:40",
               "moves": [{"at": "2001-02-03T10:10", "due": "2001-02-03T10:40", "why": "п"}],
               "done": "2001-02-03T10:15", "extra": [1]}
        put(DATA, json.dumps([old, {**good, "n": 7, "early": True, "done": good["due"]}]).encode())
        works("старые записи читаются", "show", has=["№   1", "факт 15 мин, раньше на 15 мин", "факт ≥ 30 мин, в срок"])
        works("новая запись — следом", *new(), has=["№ 8"])
        check("старая запись не изменилась", task(1) == old, task(1))
        check("старая запись без пометок и в расчёте", "| 1 | А | Б | 10:00 | 10:30 | 10:15 | 30 мин | 15 мин | "
              "раньше на 15 мин |" in read(TABLE) and "| все | 1 | 1 | 50 % |" in read(TABLE), read(TABLE))

        # копия
        fresh("backup")
        call(*new())
        home, shelf = root / "local" / "plan-fact", root / "shelf"
        inside = home / "inside"
        for folder in (shelf, inside):
            folder.mkdir()
        refuses("копия без папки", "backup", has="не указана папка")
        refuses("копия в пустой путь", "backup", "", has="не указана папка")
        refuses("папки для копии нет", "backup", root / "нет", has="недоступна")
        refuses("вместо папки файл", "backup", home / DATA, has="недоступна")
        for folder in (home, inside):
            refuses("копия внутрь папки данных", "backup", folder, has="внутри папки данных")
        with contextlib.suppress(OSError, NotImplementedError):
            os.symlink(home, root / "link", target_is_directory=True)
            refuses("копия в папку данных по ссылке", "backup", root / "link", has="внутри папки данных")
        if hasattr(os, "geteuid") and os.geteuid():
            shelf.chmod(0o500)
            refuses("в папку нельзя писать", "backup", shelf, has="нет доступа")
            shelf.chmod(0o700)
        before = read(DATA), read(TABLE)
        works("первая копия", "backup", shelf, has=["tasks-2001-02-03-100040.json", "TABLE-2001-02-03-100040.md"])
        first = {p.name: p.read_bytes() for p in shelf.iterdir()}
        same = dict(zip(("tasks-2001-02-03-100040.json", "TABLE-2001-02-03-100040.md"), (x.encode() for x in before)))
        check("копия — те же файлы", first == same, first)
        call("done", 1)
        works("вторая копия в ту же секунду", "backup", shelf, has=["tasks-2001-02-03-100040-2.json"])
        second = {p.name: p.read_bytes() for p in shelf.iterdir()}
        check("прежняя копия цела", len(second) == 4 and first.items() <= second.items(), list(second))
        (home / TABLE).unlink()
        moment += timedelta(seconds=1)
        works("таблицы нет — копия соберёт её из данных", "backup", shelf, has=["TABLE-2001-02-03-100041.md"])

        # замок
        fresh("lock")
        home, WAIT = root / "local" / "plan-fact", 0.1
        with locked(home):
            for argv in every:
                refuses(f"замок занят: {argv[0]}", *argv, has="заняты другой командой")
        works("замок свободен", *new())
        fcntl, msvcrt, WAIT = None, FakeMsvcrt(busy=2), 5
        works("msvcrt: ждёт и пишет", *new(), has=["№ 2"])
        check("msvcrt: запирает и отпускает первый байт", msvcrt.calls == [(2, 1, 0)] * 3 + [(0, 1, 0)], msvcrt.calls)
        msvcrt, WAIT = FakeMsvcrt(busy=10**9), 0.1
        refuses("msvcrt: замок занят", *new(), has="заняты другой командой")
        msvcrt = FakeMsvcrt(busy=1, code=errno.EINVAL)
        refuses("msvcrt: замок не работает", *new(), has="замок здесь не работает")
        msvcrt = None
        for argv in (["init"], *every):
            refuses(f"нет ни fcntl, ни msvcrt: {argv[0]}", *argv, has="без замка не пишем")
        fresh("nolock", ready=False)
        refuses("без замка init ничего не создаёт", "init", has="без замка не пишем")
        clock, fcntl, msvcrt, WAIT = kept

        # настоящий запуск: корень — на три папки выше папки скилла, из любой папки
        script = Path(tmp, "project", ".claude", "skills", "plan-fact", "pf.py")
        script.parent.mkdir(parents=True)
        script.write_bytes(Path(__file__).read_bytes())
        python = [sys.executable, "-I", "-B", "-X", "utf8"]

        def real(*argv):
            return subprocess.run(
                [*python, str(script), *argv], cwd=tmp, capture_output=True, encoding="utf-8", timeout=60)

        done = real("init")
        check("свой корень и запуск из другой папки", done.returncode == 0 and Path(
            tmp, "project", "local", "plan-fact", DATA).is_file(), done.stdout + done.stderr)
        done = real("plan", "--who", "А")
        check("ошибка вызова без трассировки", done.returncode == 2 and not done.stdout and done.stderr.startswith(
            "pf.py: не хватает: --task, --due") and "Traceback" not in done.stderr, done.stderr)

        # два процесса одновременно: оба упираются в наш замок, потом пишут наперегонки
        fresh("parallel")
        home = root / "local" / "plan-fact"
        workers = [subprocess.Popen(
            [*python, "-c", WORKER, str(script), str(root), who, "25"], cwd=tmp,
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) for who in ("a", "b")]
        try:
            deadline = time.monotonic() + 30
            while not all((root / f"ready-{who}").exists() for who in ("a", "b")) and time.monotonic() < deadline:
                time.sleep(0.01)
            with locked(home):
                (root / "go").touch()
                time.sleep(0.5)
                check("пока замок у другого, процессы ждут", read(DATA) == "[]\n", read(DATA))
            codes = [worker.wait(timeout=60) for worker in workers]
        finally:
            for worker in workers:
                if worker.poll() is None:
                    worker.kill()
                    worker.wait()
        check("оба процесса записали своё", codes == [0, 0], codes)
        tasks = json.loads(read(DATA))
        check("ни одна запись не потерялась", sorted(t["task"] for t in tasks) == sorted(
            f"{who}{i}" for who in ("a", "b") for i in range(25)), len(tasks))
        check("номера не повторяются", [t["n"] for t in tasks] == list(range(1, 51)), [t["n"] for t in tasks])
        check("таблица — по всем записям", all(f"### № {n} · " in read(TABLE) for n in range(1, 51)))

    with tempfile.TemporaryDirectory(prefix="pf-selftest-") as tmp:
        try:
            scenario()
        except Exception as e:
            failed.append(f"проверка оборвалась: {type(e).__name__}: {e}")
        finally:
            clock, fcntl, msvcrt, WAIT = kept
    if failed:
        print("\n".join(f"не прошло: {text}" for text in failed), file=sys.stderr)
        print(f"Ошибок: {len(failed)}, проверок: {count}", file=sys.stderr)
        return 1
    print(f"OK: {count} проверок")
    return 0


if __name__ == "__main__":
    sys.exit(cli())
