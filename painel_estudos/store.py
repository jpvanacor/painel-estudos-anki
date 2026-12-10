"""Settings and the Roleta, saved inside the Anki collection so they sync with it."""

from __future__ import annotations

import copy
from typing import Any

from . import agenda
from . import roleta as ro

KEY = "painelEstudos"

DEFAULTS: dict[str, Any] = {
    "version": 2,
    # mode "average": the average of the days studied in the last two weeks (stats.average_goal);
    # value is the fixed goal, and also stands in while there are fewer than 3 such days
    "goal": {"unit": "cards", "value": 100, "mode": "average"},
    "root": None,  # deck whose children are the matérias; None = automatic
    "fx": {"sound": True, "volume": 0.7, "motion": True},
    "roleta": None,
    "reasons": {},  # why a card was missed: review log id (ms, as text) -> reason code
    "made": [],  # ids of the decks the panel created for Roleta topics (see stats.matter_decks)
    "trash": [],  # what the Roleta removed, for the Lixeira (see roleta.clean_trash)
    "agenda": None,  # the two-week schedule, one matéria a day (see agenda.py)
    "reading": {"on": True, "per_article": 2.0},  # time to read a topic's articles before its questions
}
READ_PER_ARTICLE = (0.5, 10.0)  # minutes per article, least and most


def clean_reading(raw: Any) -> dict[str, Any]:
    """The reading timer settings: on/off and minutes per article, within READ_PER_ARTICLE."""
    raw = raw if isinstance(raw, dict) else {}
    try:
        per = float(raw.get("per_article", DEFAULTS["reading"]["per_article"]))
    except (TypeError, ValueError):
        per = DEFAULTS["reading"]["per_article"]
    per = round(min(READ_PER_ARTICLE[1], max(READ_PER_ARTICLE[0], per)) * 2) / 2  # steps of half a minute
    return {"on": bool(raw.get("on", True)), "per_article": per}


MAX_MADE = 5000

REASONS = {"nao_sabia": "Não sabia", "confundi": "Confundi", "atencao": "Falta de atenção", "pegadinha": "Pegadinha"}
KEEP_REASONS_MS = 400 * 86400 * 1000


def clean_reasons(raw: Any, now_ms: int | None = None) -> dict[str, str]:
    """Known reasons only, for review log entries of the last 400 days."""
    if not isinstance(raw, dict):
        return {}
    oldest = (now_ms or ro.now_ms()) - KEEP_REASONS_MS
    return {k: v for k, v in raw.items() if isinstance(k, str) and k.isdigit() and int(k) >= oldest and v in REASONS}


def clean_made(raw: Any) -> list[int]:
    if not isinstance(raw, list):
        return []
    out = list(dict.fromkeys(d for d in raw if isinstance(d, int) and not isinstance(d, bool) and d > 0))
    return out[-MAX_MADE:]


def load(col) -> dict[str, Any]:
    raw = col.get_config(KEY, None)
    data = raw if isinstance(raw, dict) else {}
    merged = copy.deepcopy(DEFAULTS)
    merged.update({k: v for k, v in data.items() if k in DEFAULTS})
    merged["goal"] = {**DEFAULTS["goal"], **(data.get("goal") or {})}
    if merged["goal"].get("mode") not in ("average", "fixed"):
        merged["goal"]["mode"] = "average"
    merged["reading"] = clean_reading(data.get("reading"))
    merged["fx"] = {**DEFAULTS["fx"], **(data.get("fx") or {})}
    merged["reasons"] = clean_reasons(data.get("reasons"))
    merged["made"] = clean_made(data.get("made"))
    merged["trash"] = ro.clean_trash(data.get("trash"))
    merged["agenda"] = agenda.clean(data.get("agenda"))
    if isinstance(data.get("roleta"), dict):
        merged["roleta"] = ro.load(data["roleta"])
        merged["_converted"] = False
    else:
        old = data.get("edital")  # Painel 0.1 kept the edital in its own shape
        has_old = isinstance(old, dict) and bool(old.get("materias"))
        merged["roleta"] = ro.from_edital(old) if has_old else ro.empty()
        merged["_converted"] = has_old
    return merged


def save(col, data: dict[str, Any]) -> None:
    col.set_config(KEY, {k: v for k, v in data.items() if k in DEFAULTS})
