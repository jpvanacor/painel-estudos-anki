"""The daily goal that follows the average of the last two weeks, and the reading time."""

import importlib.util
import sys
import types
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).parents[1] / "painel_estudos"


def load(name):
    spec = importlib.util.spec_from_file_location(f"pe_{name}", ROOT / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


def load_store():
    # store.py imports agenda and roleta from its package; a bare package keeps the add-on from starting
    pkg = types.ModuleType("pe_pkg")
    pkg.__path__ = [str(ROOT)]
    sys.modules["pe_pkg"] = pkg
    spec = importlib.util.spec_from_file_location("pe_pkg.store", ROOT / "store.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


topics = load("topics")
store = load_store()
stats = load("stats") if importlib.util.find_spec("anki") else None
needs_anki = pytest.mark.skipif(stats is None, reason="needs the anki package")

DAY = 86400
CUTOFF = 1_800_000_000  # the start of tomorrow, as Anki gives it


def fake_col(per_day):
    """per_day: {day offset (0 = today): cards answered that day}, 6 seconds each."""
    start = CUTOFF - DAY
    rows = []
    for day, n in per_day.items():
        for k in range(n):
            rows.append(((start + day * DAY + 60 + k) * 1000, 6000))
    return SimpleNamespace(sched=SimpleNamespace(day_cutoff=CUTOFF), db=SimpleNamespace(all=lambda sql, since: [r for r in rows if r[0] >= since]))


@needs_anki
def test_the_average_counts_only_days_studied_in_the_last_two_weeks():
    amounts = {-1: 120, -2: 0, -3: 80, -7: 100, -15: 500}  # -2 is a free day; -15 is too old
    assert stats.average_goal(amounts, 0, "cards", 50) == (100.0, 3)
    assert stats.average_goal({-1: 41, -2: 47, -3: 50}, 0, "cards", 50) == (45.0, 3)  # rounded to 5
    assert stats.average_goal({-1: 3, -2: 4, -3: 2}, 0, "cards", 50) == (10.0, 3)  # never below 10 cards
    assert stats.average_goal({-1: 120, -3: 80}, 0, "cards", 50) == (50.0, 2)  # too few days: the fixed goal


@needs_anki
def test_today_goal_and_streak_follow_the_average():
    col = fake_col({0: 60, -1: 100, -2: 100, -3: 100, -4: 0, -5: 100})
    g = stats.goal(col, "cards", 300.0, "average")
    assert g["value"] == 100 and g["avg_days"] == 4 and not g["fallback"]
    # today isn't done yet; yesterday met its goal (100, from 3 days before it); the day before
    # had only 2 studied days behind it, so its goal was the fixed 300, missed
    assert g["done"] == 60 and g["streak"] == 1
    col = fake_col({0: 100, -1: 100, -2: 100, -3: 100})
    g = stats.goal(col, "cards", 300.0, "average")
    # each day against the goal it had: day -1 had 2 days before it (fixed goal 300, missed)
    assert g["value"] == 100 and g["streak"] == 1
    fixed = stats.goal(col, "cards", 80.0, "fixed")
    assert fixed["value"] == 80 and fixed["streak"] == 4 and fixed["mode"] == "fixed"


@needs_anki
def test_minutes_work_the_same_way():
    col = fake_col({-1: 100, -2: 200, -3: 300})  # 10, 20 and 30 minutes
    g = stats.goal(col, "minutes", 60.0, "average")
    assert g["value"] == 20 and g["avg_days"] == 3


def test_reading_time_counts_each_article_once():
    assert topics.article_count(topics.parse_articles("Furto (Arts. 155 a 160)")) == 6
    assert topics.article_count([(155, 160), (158, 170)]) == 16
    assert topics.article_count(topics.parse_articles("Arts. 5º a 17 e 22")) == 14
    assert topics.article_count(topics.parse_articles("Teoria do crime")) == 0


def test_reading_settings_are_cleaned():
    assert store.clean_reading(None) == {"on": True, "per_article": 2.0}
    assert store.clean_reading({"on": False, "per_article": "3.3"}) == {"on": False, "per_article": 3.5}  # half minutes
    assert store.clean_reading({"per_article": 0})["per_article"] == 0.5
    assert store.clean_reading({"per_article": 99})["per_article"] == 10.0
    assert store.clean_reading({"per_article": "muito"})["per_article"] == 2.0


class FakeConfigCol:
    def __init__(self, saved):
        self.saved = saved

    def get_config(self, key, default):
        return self.saved if self.saved is not None else default


def test_old_settings_move_to_the_average_goal():
    # 0.9 saved the goal without a mode: it opens in the average mode, keeping the number as the fixed goal
    data = store.load(FakeConfigCol({"goal": {"unit": "minutes", "value": 90}}))
    assert data["goal"] == {"unit": "minutes", "value": 90, "mode": "average"}
    assert data["reading"] == {"on": True, "per_article": 2.0}
    kept = store.load(FakeConfigCol({"goal": {"unit": "cards", "value": 120, "mode": "fixed"}}))
    assert kept["goal"]["mode"] == "fixed"
    odd = store.load(FakeConfigCol({"goal": {"unit": "cards", "value": 120, "mode": "outro"}}))
    assert odd["goal"]["mode"] == "average"
    assert store.load(FakeConfigCol(None))["goal"] == {"unit": "cards", "value": 100, "mode": "average"}
