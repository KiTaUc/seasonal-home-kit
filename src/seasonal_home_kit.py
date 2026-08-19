"""Локальный генератор сезонного домашнего чек-листа."""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from datetime import date
from pathlib import Path
from typing import Any, Iterable, Mapping


SEASONS = ("winter", "spring", "summer", "autumn")
RUSSIAN_SEASONS = {"winter": "зима", "spring": "весна", "summer": "лето", "autumn": "осень"}


def season_for_day(today: date) -> str:
    if today.month in (12, 1, 2):
        return "winter"
    if today.month in (3, 4, 5):
        return "spring"
    if today.month in (6, 7, 8):
        return "summer"
    return "autumn"


def season_start(season: str, year: int) -> date:
    if season not in SEASONS:
        raise ValueError("Сезон должен быть одним из: winter, spring, summer, autumn")
    starts = {"winter": (12, 1), "spring": (3, 1), "summer": (6, 1), "autumn": (9, 1)}
    month, day = starts[season]
    return date(year, month, day)


def _parse_day(value: Any, field: str) -> date | None:
    if value in (None, ""):
        return None
    try:
        return date.fromisoformat(str(value))
    except ValueError as error:
        raise ValueError(f"Поле {field} должно быть датой ГГГГ-ММ-ДД") from error


def normalise_task(task: Mapping[str, Any]) -> dict[str, Any]:
    if not isinstance(task, Mapping):
        raise ValueError("Каждая задача должна быть JSON-объектом")
    task_id = str(task.get("id") or "").strip()
    title = str(task.get("title") or "").strip()
    season = str(task.get("season") or "").strip().lower()
    if not task_id or not title:
        raise ValueError("Для задачи требуются непустые id и title")
    if season not in SEASONS:
        raise ValueError("У каждой задачи должен быть допустимый season")
    priority = str(task.get("priority") or "normal").lower()
    if priority not in ("high", "normal", "low"):
        raise ValueError("Приоритет задачи: high, normal или low")
    return {
        "id": task_id,
        "title": title,
        "season": season,
        "area": str(task.get("area") or "дом"),
        "priority": priority,
        "last_completed": _parse_day(task.get("last_completed"), "last_completed"),
        "notes": str(task.get("notes") or ""),
    }


def build_checklist(tasks: Iterable[Mapping[str, Any]], *, season: str, today: date) -> dict[str, Any]:
    start = season_start(season, today.year)
    selected = []
    seen = set()
    for raw in tasks:
        task = normalise_task(raw)
        if task["id"] in seen:
            raise ValueError(f"Повторяющийся id задачи: {task['id']}")
        seen.add(task["id"])
        if task["season"] != season:
            continue
        completed = task["last_completed"] is not None and task["last_completed"] >= start
        selected.append({
            **task,
            "last_completed": task["last_completed"].isoformat() if task["last_completed"] else None,
            "status": "done" if completed else "pending",
        })
    order = {"high": 0, "normal": 1, "low": 2}
    selected.sort(key=lambda task: (task["status"] == "done", order[task["priority"]], task["area"].lower(), task["title"].lower()))
    pending = sum(task["status"] == "pending" for task in selected)
    return {
        "season": season,
        "season_name": RUSSIAN_SEASONS[season],
        "as_of": today.isoformat(),
        "season_start": start.isoformat(),
        "total": len(selected),
        "pending": pending,
        "done": len(selected) - pending,
        "by_area": dict(sorted(Counter(task["area"] for task in selected).items())),
        "tasks": selected,
    }


def load_tasks(path: str | Path) -> list[Mapping[str, Any]]:
    source = Path(path)
    try:
        payload = json.loads(source.read_text(encoding="utf-8"))
    except OSError as error:
        raise ValueError(f"Не удалось прочитать файл: {source}") from error
    except json.JSONDecodeError as error:
        raise ValueError(f"Некорректный JSON: строка {error.lineno}, столбец {error.colno}") from error
    if isinstance(payload, Mapping):
        payload = payload.get("tasks", [])
    if not isinstance(payload, list):
        raise ValueError("JSON должен быть массивом задач или объектом с полем tasks")
    return payload


def render_markdown(checklist: Mapping[str, Any]) -> str:
    lines = [
        f"# Сезонный домашний чек-лист: {checklist['season_name'].capitalize()}",
        "",
        f"Дата оценки: **{checklist['as_of']}**. Открыто: **{checklist['pending']} из {checklist['total']}**.",
        "",
        "| Статус | Приоритет | Зона | Задача | Последнее выполнение |",
        "| --- | --- | --- | --- | --- |",
    ]
    for task in checklist["tasks"]:
        status = "готово" if task["status"] == "done" else "сделать"
        priority = {"high": "высокий", "normal": "обычный", "low": "низкий"}[task["priority"]]
        lines.append(f"| {status} | {priority} | {task['area']} | {task['title']} | {task['last_completed'] or '—'} |")
    if not checklist["tasks"]:
        lines.append("| — | — | — | Для выбранного сезона задач пока нет. | — |")
    lines.extend(["", "## Зоны", ""])
    lines.extend(f"- **{area}:** {count}" for area, count in checklist["by_area"].items())
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Собирает локальный чек-лист домашних задач на сезон.")
    parser.add_argument("input", help="Путь к JSON-массиву задач или объекту с полем tasks")
    parser.add_argument("--season", choices=SEASONS, help="Сезон; по умолчанию определяется по дате")
    parser.add_argument("--date", dest="as_of", help="Дата оценки ГГГГ-ММ-ДД; по умолчанию сегодня")
    parser.add_argument("--format", choices=("markdown", "json"), default="markdown", help="Формат отчёта")
    parser.add_argument("--output", help="Файл отчёта; по умолчанию stdout")
    args = parser.parse_args(argv)
    try:
        today = _parse_day(args.as_of, "date") or date.today()
        season = args.season or season_for_day(today)
        checklist = build_checklist(load_tasks(args.input), season=season, today=today)
        text = render_markdown(checklist) if args.format == "markdown" else json.dumps(checklist, ensure_ascii=False, indent=2) + "\n"
        if args.output:
            Path(args.output).write_text(text, encoding="utf-8")
        else:
            sys.stdout.write(text)
        return 0
    except ValueError as error:
        print(f"Ошибка: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
