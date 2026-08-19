import json
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path

sys.path.insert(0, "src")

from seasonal_home_kit import build_checklist, load_tasks, main, render_markdown, season_for_day, season_start


TASKS = [
    {"id": "filters", "title": "Заменить фильтры вентиляции", "season": "spring", "area": "квартира", "priority": "high", "last_completed": "2025-04-10"},
    {"id": "balcony", "title": "Осмотреть балкон", "season": "spring", "area": "балкон", "priority": "normal", "last_completed": "2026-03-02"},
    {"id": "pipes", "title": "Изолировать наружные трубы", "season": "autumn", "area": "участок", "priority": "high"},
]


class SeasonalHomeKitTests(unittest.TestCase):
    def test_identifies_season_by_date(self):
        self.assertEqual(season_for_day(date(2026, 12, 1)), "winter")
        self.assertEqual(season_for_day(date(2026, 5, 31)), "spring")

    def test_returns_calendar_start_for_season(self):
        self.assertEqual(season_start("autumn", 2026), date(2026, 9, 1))

    def test_marks_task_done_only_after_current_season_start(self):
        checklist = build_checklist(TASKS, season="spring", today=date(2026, 4, 5))
        self.assertEqual(checklist["pending"], 1)
        self.assertEqual(checklist["done"], 1)
        self.assertEqual(checklist["tasks"][0]["id"], "filters")

    def test_orders_pending_high_priority_before_done_tasks(self):
        checklist = build_checklist(TASKS, season="spring", today=date(2026, 4, 5))
        self.assertEqual([task["status"] for task in checklist["tasks"]], ["pending", "done"])

    def test_rejects_duplicate_task_id(self):
        with self.assertRaisesRegex(ValueError, "Повторяющийся"):
            build_checklist([TASKS[0], TASKS[0]], season="spring", today=date(2026, 4, 5))

    def test_loads_wrapped_tasks_and_renders_report(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "tasks.json"
            source.write_text(json.dumps({"tasks": TASKS}, ensure_ascii=False), encoding="utf-8")
            checklist = build_checklist(load_tasks(source), season="spring", today=date(2026, 4, 5))
            self.assertIn("Сезонный домашний чек-лист", render_markdown(checklist))

    def test_cli_writes_json_report(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "tasks.json"
            output = Path(directory) / "report.json"
            source.write_text(json.dumps(TASKS, ensure_ascii=False), encoding="utf-8")
            self.assertEqual(main([str(source), "--season", "spring", "--date", "2026-04-05", "--format", "json", "--output", str(output)]), 0)
            self.assertEqual(json.loads(output.read_text(encoding="utf-8"))["pending"], 1)


if __name__ == "__main__":
    unittest.main()
