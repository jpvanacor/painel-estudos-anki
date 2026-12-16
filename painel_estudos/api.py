"""What the page can ask for. Each public method answers one call from the page."""

from __future__ import annotations

import copy
import datetime as dt
import json
import math
import os
import re
import time
from collections import Counter
from typing import Any, Callable

from anki.cards import Card
from anki.collection import (
    DeckIdLimit,
    ExportAnkiPackageOptions,
    ImportAnkiPackageOptions,
    ImportAnkiPackageRequest,
    OpChanges,
    SearchNode,
)
from anki.decks import DeckId, FilteredDeckConfig
from anki.errors import FilteredDeckError
from anki.import_export_pb2 import ImportAnkiPackageUpdateCondition
from anki.scheduler.v3 import CardAnswer
from anki.utils import ids2str
from aqt import dialogs, gui_hooks, mw
from aqt.qt import QApplication, QFileDialog
from aqt.sound import av_player
from aqt.theme import theme_manager

from . import agenda
from . import cards as cardfmt
from . import mobile
from . import roleta as ro
from . import stats, store, topics

VERSION = "0.11.0"
READ_NO_ARTICLES = 10  # minutes to read a topic whose name cites no articles
READ_MAX = 120  # the longest reading time
RATINGS = {1: CardAnswer.AGAIN, 2: CardAnswer.HARD, 3: CardAnswer.GOOD, 4: CardAnswer.EASY}
# Topic and error sessions run in a filtered deck of their own, emptied and removed at the end.
TEMP_DECK = "Painel de Estudos (sessão)"
ORDER = FilteredDeckConfig.SearchTerm.Order
ERROR_DAYS = (1, 7, 30)
RO_UNDO = 20  # Roleta changes that Desfazer (or Ctrl+Z) can take back, one at a time
_BIDI = dict.fromkeys(map(ord, "⁨⁩"), None)
WEEKDAYS = ["segunda-feira", "terça-feira", "quarta-feira", "quinta-feira", "sexta-feira", "sábado", "domingo"]
MONTHS = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto", "setembro", "outubro", "novembro", "dezembro"]


class UserError(Exception):
    """A problem the page shows to the person as is."""


class Api:
    def __init__(self, shell: Any) -> None:
        self.shell = shell
        self.session: dict[str, Any] | None = None
        self.card: Card | None = None
        self.states: Any = None
        self.parsed: cardfmt.ParsedCard | None = None
        self.phase = ""  # "question", "answer" (normal cards) or "result" (after choosing)
        self.result: dict[str, Any] | None = None
        self.queue_counts = (0, 0, 0)
        self.goal_flag = False
        self._goal_cache: tuple | None = None  # (day and goal settings, today's goal value)
        # the Roleta before each destructive change, newest last, with the Lixeira entries it made
        self.ro_undo: list[dict] = []
        self._home_deck: int | None = None  # Anki's current deck before a topic or error session
        self._deck_undo: dict | None = None  # the last deck deleted, renamed or moved, for Desfazer

    @property
    def col(self):
        return mw.col

    # ------------------------------------------------------------------ general
    def boot(self) -> dict:
        data = self._data()
        self.session = None
        self.card = None
        self._drop_temp()  # left over if Anki closed during a topic or error session
        return {
            "base": mw.serverURL(),
            "night": theme_manager.night_mode,
            "version": VERSION,
            "profile": mw.pm.name,
            "fx": data["fx"],
            "reduce_motion": bool(getattr(mw.pm, "reduce_motion", lambda: False)()),
            "ui": self._ui(),
            "trash_n": self._trash_n(data),
        }

    def _data(self) -> dict:
        data = store.load(self.col)
        if data.pop("_converted", False):
            self._save(data)  # the 0.1 edital becomes the Roleta once
        return data

    def _save(self, data: dict) -> None:
        store.save(self.col, data)

    def _matters(self, data: dict) -> list[tuple[str, int]]:
        return stats.matter_decks(self.col, data.get("root"), data.get("made"))

    def _mapped_roleta(self, data: dict) -> dict:
        state = data["roleta"]
        if ro.auto_map(state, [(self.col.decks.name(did), did) for _n, did in self._matters(data)]):
            self._save(data)
        return state

    @staticmethod
    def _date_label() -> str:
        now = time.localtime()
        return f"{WEEKDAYS[now.tm_wday]}, {now.tm_mday} de {MONTHS[now.tm_mon - 1]}"

    @staticmethod
    def _cat_counts(state: dict) -> dict[int, dict]:
        return {
            c["deck"]: {**ro.counts(c["subs"]), "cat": c["id"], "name": c["name"], "ordered": ro.is_ordered(c)}
            for c in state["cats"]
            if c.get("deck")
        }

    # ------------------------------------------------------------------ hoje
    def home(self) -> dict:
        data = self._data()
        goal = data["goal"]
        progress = stats.goal(self.col, goal["unit"], float(goal["value"]), goal["mode"])
        plan = stats.plan(self.col, data.get("root"), data.get("made"))
        due = sum(row["due"] for row in plan)
        state = self._mapped_roleta(data)
        by_deck = self._cat_counts(state)
        for row in plan:
            row["roleta"] = by_deck.get(row["did"])
        return {
            "date": self._date_label(),
            "goal": progress,
            "plan": plan,
            "due": due,
            "eta_min": round(due * progress["avg_secs"] / 60),
            "roleta": self._roleta_summary(data),
            "erros7": self._missed_cards(7),
            "agenda": self._agenda_view(data),
        }

    def _study_day(self) -> dt.date:
        """Today as Anki counts it: the day starts at the hour set in Anki's preferences (4h)."""
        return dt.date.fromtimestamp(int(self.col.sched.day_cutoff) - stats.DAY)

    def _agenda_view(self, data: dict) -> dict:
        view = agenda.view(data["agenda"], self._study_day(), [])
        # each name of the schedule goes first to the deck of the Roleta matéria with that name,
        # then to the matéria with that name, and only then to any deck with that name
        linked = [(c["name"], c["deck"]) for c in data["roleta"]["cats"] if c.get("deck") and self.col.decks.get(c["deck"], default=False)]
        everyone = [(d.name, int(d.id)) for d in self.col.decks.all_names_and_ids(skip_empty_default=True, include_filtered=False)]
        nodes = stats.due_nodes(self.col)
        for item in (view["today"], view["next"]):
            if item:
                did = agenda.match(item["name"], linked) or agenda.match(item["name"], self._matters(data)) or agenda.match(item["name"], everyone)
                node = nodes.get(did) if did else None
                item["did"] = did
                item["due"] = (node.new_count + node.learn_count + node.review_count) if node else 0
        today = view["today"]
        if today:
            today["order"] = self._order_info(data, self._agenda_cat(data, today))
        return view

    @staticmethod
    def _agenda_cat(data: dict, item: dict) -> dict | None:
        """The Roleta matéria of a day of the schedule: the one linked to the day's deck, or, before
        the matéria has a deck, the only one whose name means the same."""
        cats = data["roleta"]["cats"]
        if item.get("did"):
            linked = next((c for c in cats if c.get("deck") == item["did"]), None)
            if linked:
                return linked
        want = agenda.key(item["name"])
        same = [c for c in cats if want and agenda.key(c["name"]) == want]
        return same[0] if len(same) == 1 and not same[0].get("deck") else None

    def _order_info(self, data: dict, cat: dict | None) -> dict | None:
        """For a matéria studied in order: how far it went and the topic to study now."""
        if not cat or not ro.is_ordered(cat):
            return None
        info: dict[str, Any] = {"cat": cat["id"], "name": cat["name"], **ro.counts(cat["subs"]), "current": None}
        now = ro.current_topic(cat)
        if now:
            sub, topic, n = now
            info["current"] = {
                "id": topic["id"],
                "t": topic["t"],
                "n": n,
                "path": ro.path_of(cat, sub),
                "note": topic.get("note") or "",
                "cards": self._topic_info(data, topic["id"]).get("count", 0),
            }
        return info

    def agenda_save(self, start: str = "", days: list | None = None) -> dict:
        data = self._data()
        data["agenda"] = agenda.clean({"start": start, "days": days or []})
        self._save(data)
        return self.settings()

    def _missed_cards(self, days: int) -> int:
        since = (int(self.col.sched.day_cutoff) - days * stats.DAY) * 1000
        return int(self.col.db.scalar("select count(distinct cid) from revlog where ease = 1 and id >= ?", since) or 0)

    def _roleta_summary(self, data: dict) -> dict:
        state = data["roleta"]
        cat = ro.cur_cat(state)
        found = ro.find_topic(state, state.get("last"))
        last = None
        if found:
            c, sub, topic, _i = found
            last = {
                "id": topic["id"],
                "t": topic["t"],
                "path": ro.path_of(c, sub),
                "note": topic.get("note") or "",
                "seen": topic.get("seen"),
                "deck": c.get("deck"),
                "cat": c["id"],
                "cards": self._topic_info(data, topic["id"]),
            }
        return {
            "has": bool(state["cats"]),
            "cat": cat["name"] if cat else None,
            "scope": ro.scope_name(cat) if cat else None,
            "counts": ro.counts(ro.scope_of(cat)[0]) if cat else None,
            "last": last,
            "order": self._order_info(data, cat),
        }

    # ------------------------------------------------------------------ estudo
    def start(self, did: int | None = None) -> dict:
        data = self._data()
        self._drop_temp()
        if did:
            decks = [int(did)]
        else:
            decks = [row["did"] for row in stats.plan(self.col, data.get("root"), data.get("made")) if row["due"] > 0]
        self.session = self._new_session(decks, single=bool(did))
        return self._next()

    @staticmethod
    def _new_session(decks: list[int], single: bool, **extra: Any) -> dict:
        return {
            "decks": decks,
            "i": 0,
            "single": single,
            "answered": 0,
            "right": 0,
            "started": time.time(),
            "actions": [],
            "title": None,  # shown instead of the deck name (topic and error sessions)
            "kind": None,  # None, "topic" or "errors"
            **extra,
        }

    def stop(self) -> dict:
        av_player.stop_and_clear_queue()
        self.session = None
        self.card = None
        self._goal_cache = None  # the profile may be closing
        try:
            self._drop_temp()
        except Exception:  # the collection may be closing
            pass
        return {"ok": True}

    # ------------------------------------------------------------------ sessions on chosen cards
    def _drop_temp(self) -> None:
        """Empties and removes the panel's filtered deck; its cards go back to their decks."""
        did = self.col.decks.id_for_name(TEMP_DECK)
        if not did or not self.col.decks.is_filtered(did):
            return
        self.col.sched.empty_filtered_deck(did)
        self.col.decks.remove([did])
        home = self._home_deck
        self._home_deck = None
        if home and self.col.decks.get(home, default=False):
            self.col.decks.select(DeckId(home))

    def _build_temp(self, search: str, limit: int, order: int) -> int:
        self._drop_temp()
        current = int(self.col.decks.get_current_id())
        self._home_deck = None if self.col.decks.is_filtered(current) else current
        deck = self.col.sched.get_or_create_filtered_deck(deck_id=DeckId(0))
        deck.name = TEMP_DECK
        deck.config.reschedule = True  # answers count as normal reviews
        del deck.config.search_terms[:]
        deck.config.search_terms.append(FilteredDeckConfig.SearchTerm(search=search, limit=max(1, min(int(limit), 9999)), order=order))
        try:
            return int(self.col.sched.add_or_update_filtered_deck(deck).id)
        except FilteredDeckError as err:
            self._home_deck = None
            raise UserError("Nenhum desses cartões pode ser estudado agora: estão suspensos, enterrados ou em outro baralho filtrado.") from err

    def _start_temp(self, search: str, limit: int, order: int, title: str, kind: str, **extra: Any) -> dict:
        av_player.stop_and_clear_queue()
        self.session = None
        self.card = None
        did = self._build_temp(search, limit, order)
        self.session = self._new_session([did], single=True, title=title, kind=kind, **extra)
        return self._next()

    def _prep(self, rendered: str) -> str:
        return self.col.media.escape_media_filenames(rendered)

    def _load_card(self, queued_card: Any) -> None:
        self.card = Card(self.col, backend_card=queued_card.card)
        self.card.start_timer()
        self.states = queued_card.states
        self.parsed = cardfmt.parse(self._prep(self.card.question()), self._prep(self.card.answer()))
        self.phase = "question"
        self.result = None

    def _next(self, prefer_card: int | None = None) -> dict:
        av_player.stop_and_clear_queue()
        session = self.session
        if not session:
            return {"view": "home"}
        while session["i"] < len(session["decks"]):
            self.col.decks.select(session["decks"][session["i"]])
            queued = self.col.sched.get_queued_cards(fetch_limit=50 if prefer_card else 1)
            if queued.cards:
                chosen = queued.cards[0]
                if prefer_card:
                    chosen = next((qc for qc in queued.cards if qc.card.id == prefer_card), chosen)
                self.queue_counts = (queued.new_count, queued.learning_count, queued.review_count)
                self._load_card(chosen)
                self._autoplay("q")
                return self._card_payload()
            session["i"] += 1
        return self._finish()

    def _deck_label(self) -> str:
        assert self.card
        if self.session and self.session.get("title"):
            return self.session["title"]
        name = self.col.decks.name(self.card.current_deck_id())
        session_root = self.col.decks.name(self.session["decks"][self.session["i"]]) if self.session else name
        root_leaf = stats.leaf(session_root)
        return root_leaf if name == session_root else f"{root_leaf} › {stats.leaf(name)}"

    def _goal_done(self, goal: dict) -> float:
        cards, minutes = stats.today(self.col)
        return cards if goal["unit"] == "cards" else minutes

    def after_sync(self) -> None:
        # reviews made on another device can change the days the average looks at
        self._goal_cache = None

    def _goal_today(self, goal: dict) -> float:
        """Today's goal: the fixed value, or the average of the last two weeks (worked out once a
        day: it looks only at the days before today, so it doesn't move while you study)."""
        if goal.get("mode") != "average":
            return float(goal["value"])
        key = (self._study_day().toordinal(), goal["unit"], goal["value"])
        if not self._goal_cache or self._goal_cache[0] != key:
            value = stats.goal(self.col, goal["unit"], float(goal["value"]), "average")["value"]
            self._goal_cache = (key, value)
        return self._goal_cache[1]

    def _session_info(self) -> dict:
        s = self.session or {}
        goal = self._data()["goal"]
        done = self._goal_done(goal)
        info = {
            "answered": s.get("answered", 0),
            "right": s.get("right", 0),
            "goal_done": round(done),
            "goal_value": self._goal_today(goal),
            "goal_unit": goal["unit"],
            "goal_reached": self.goal_flag,
        }
        self.goal_flag = False
        return info

    def _labels(self) -> list[str]:
        return [label.translate(_BIDI) for label in self.col.sched.describe_next_states(self.states)]

    def _card_payload(self) -> dict:
        assert self.card and self.parsed
        new, learn, review = self.queue_counts
        return {
            "view": "card",
            "id": self.card.id,
            "deck": self._deck_label(),
            "mode": self.parsed.mode,
            "css": self.parsed.css,
            "front": self.parsed.front,
            "options": [{"letter": letter, "html": html} for letter, html in self.parsed.options],
            "audio": bool(self.card.question_av_tags() or self.card.answer_av_tags()),
            "counts": {"new": new, "learn": learn, "review": review},
            "session": self._session_info(),
            "can_undo": bool(self.session and self.session["actions"]),
        }

    def _autoplay(self, side: str) -> None:
        if not self.card or not self.card.autoplay():
            return
        tags = self.card.question_av_tags() if side == "q" else self.card.answer_av_tags()
        if tags:
            av_player.play_tags(tags)

    def current(self) -> dict:
        """Draws the current card again, e.g. after it was edited in the browser."""
        if not self.card or not self.session:
            return {"view": "home"}
        started = self.card.timer_started
        self.card.load()
        self.card.timer_started = started
        phase, result = self.phase, self.result
        self.parsed = cardfmt.parse(self._prep(self.card.question(reload=True)), self._prep(self.card.answer()))
        payload = self._card_payload()
        self.phase, self.result = phase, result
        if phase == "answer":
            payload["answer"] = self._answer_payload()
        elif phase == "result" and result:
            payload["result"] = self._result_payload()
        return payload

    def _answer_payload(self) -> dict:
        assert self.parsed
        return {"html": self.parsed.answer_full, "labels": self._labels()}

    def _result_payload(self) -> dict:
        assert self.parsed and self.result
        trap = self.parsed.trap
        return {
            "right": self.result["right"],
            "choice": self.result["choice"],
            "correct": self.parsed.correct,
            "back": self.parsed.back,
            "labels": self._labels(),
            "trap": {"from": trap[0], "to": trap[1]} if trap else None,
        }

    def reveal(self) -> dict:
        if not self.card or not self.parsed:
            return self._next()
        self.phase = "answer"
        self._autoplay("a")
        return self._answer_payload()

    def choose(self, choice: str) -> dict:
        if not self.card or not self.parsed or self.parsed.mode not in ("ce", "mc"):
            raise UserError("Este cartão não tem alternativas para escolher.")
        if self.phase != "result":
            self.result = {"right": self.parsed.check(choice), "choice": choice.strip().upper()}
            self.phase = "result"
            self._autoplay("a")
        return self._result_payload()

    def answer(self, rating: int, reason: str | None = None) -> dict:
        """reason: why a Certo/Errado or question card was missed (store.REASONS), optional."""
        if not self.card or not self.parsed or not self.session:
            return self._next()
        rating = int(rating)
        if self.parsed.mode in ("ce", "mc"):
            if self.phase != "result" or not self.result:
                raise UserError("Escolha uma resposta antes.")
            right = bool(self.result["right"])
            rating = 1 if not right else min(4, max(2, rating))
        else:
            if self.phase != "answer":
                raise UserError("Mostre a resposta antes.")
            right = rating > 1
        data = self._data()
        goal = data["goal"]
        before = self._goal_done(goal)
        cid = self.card.id
        answer = self.col.sched.build_answer(card=self.card, states=self.states, rating=RATINGS[rating])
        self.col.sched.answer_card(answer)
        after = self._goal_done(goal)
        target = self._goal_today(goal)
        self.goal_flag = before < target <= after
        action = {"kind": "answer", "right": right, "cid": cid, "i": self.session["i"]}
        if not right and reason in store.REASONS:
            rid = self.col.db.scalar("select max(id) from revlog where cid = ?", cid)
            if rid:
                data["reasons"][str(rid)] = reason
                self._save(data)
                action["rid"] = str(rid)
        self.session["answered"] += 1
        self.session["right"] += int(right)
        self.session["actions"].append(action)
        self.card = None
        return self._next()

    def bury(self) -> dict:
        return self._set_aside("bury")

    def suspend(self) -> dict:
        return self._set_aside("suspend")

    def _set_aside(self, kind: str) -> dict:
        if not self.card or not self.session:
            return self._next()
        if kind == "bury":
            self.col.sched.bury_cards([self.card.id])
        else:
            self.col.sched.suspend_cards([self.card.id])
        self.session["actions"].append({"kind": kind, "cid": self.card.id, "i": self.session["i"]})
        self.card = None
        return self._next()

    def undo(self) -> dict:
        session = self.session
        if not session or not session["actions"] or not self.col.undo_status().undo:
            raise UserError("Não há nada desta sessão para desfazer.")
        self.col.undo()
        action = session["actions"].pop()
        if action["kind"] == "answer":
            session["answered"] -= 1
            session["right"] -= int(action["right"])
            if action.get("rid"):
                data = self._data()
                if data["reasons"].pop(action["rid"], None):
                    self._save(data)
        session["i"] = action["i"]
        return self._next(prefer_card=action["cid"])

    def replay(self) -> dict:
        if self.card:
            tags = self.card.question_av_tags() if self.phase == "question" else self.card.answer_av_tags()
            av_player.play_tags(tags or self.card.question_av_tags())
        return {"ok": True}

    def edit(self, cid: int | None = None) -> dict:
        target = int(cid) if cid else (self.card.id if self.card else None)
        if target:
            dialogs.open("Browser", mw, search=(f"cid:{target}",))
        return {"ok": True}

    def _finish(self) -> dict:
        session = self.session or {}
        self.card = None
        minutes = (time.time() - session.get("started", time.time())) / 60
        name = session.get("title")
        if not name and session.get("single") and session.get("decks"):
            name = stats.leaf(self.col.decks.name(session["decks"][0]))
        if session.get("kind"):
            self._drop_temp()
        return {
            "view": "done",
            "answered": session.get("answered", 0),
            "right": session.get("right", 0),
            "minutes": round(minutes),
            "deck": name,
            "kind": session.get("kind"),
            "days": session.get("days"),
            "results": [a["right"] for a in session.get("actions", []) if a["kind"] == "answer"],
            "session": self._session_info(),
        }

    # ------------------------------------------------------------------ matérias
    def materias(self) -> dict:
        data = self._data()
        by_deck = self._cat_counts(self._mapped_roleta(data))
        nodes = stats.due_nodes(self.col)
        rows = []
        for name, did in self._matters(data):
            dids = stats.subtree(self.col, did)
            node = nodes.get(did)
            acc, answers = stats.accuracy(self.col, dids, 30)
            rows.append(
                {
                    "did": did,
                    "name": name,
                    "due": (node.new_count + node.learn_count + node.review_count) if node else 0,
                    "acc": acc,
                    "answers": answers,
                    "maturity": stats.maturity(self.col, dids),
                    "roleta": by_deck.get(did),
                }
            )
        return {"rows": rows}

    def materia(self, did: int) -> dict:
        did = int(did)
        if not self.col.decks.get(did, default=False):
            raise UserError("Esse baralho não existe mais.")
        data = self._data()
        state = self._mapped_roleta(data)
        dids = stats.subtree(self.col, did)
        node = stats.due_nodes(self.col).get(did)
        acc30, n30 = stats.accuracy(self.col, dids, 30)
        acc7, n7 = stats.accuracy(self.col, dids, 7)
        cat = next((c for c in state["cats"] if c.get("deck") == did), None)
        return {
            "did": did,
            "name": stats.leaf(self.col.decks.name(did)),
            "can_delete": did != 1,  # Anki keeps its default deck
            "decks": self._subdecks(did),
            "counts": {
                "new": node.new_count if node else 0,
                "learn": node.learn_count if node else 0,
                "review": node.review_count if node else 0,
            },
            "acc30": acc30,
            "n30": n30,
            "acc7": acc7,
            "n7": n7,
            "maturity": stats.maturity(self.col, dids),
            "weak": stats.weak_tags(self.col, dids),
            "roleta": {"cat": cat, "counts": ro.counts(cat["subs"]), "named": ro.has_named_subs(cat)} if cat else None,
        }

    def _subdecks(self, did: int) -> list[dict]:
        """The decks inside a matéria, in tree order, with their cards and today's cards."""
        top = self.col.decks.name(did)
        rows = [(name, int(cid)) for name, cid in self.col.decks.children(did) if not self.col.decks.is_filtered(cid)]
        if not rows:
            return []
        ids = ids2str([did] + [cid for _name, cid in rows])
        own = dict(
            self.col.db.all(
                "select case when odid then odid else did end as home, count() from cards "
                f"where did in {ids} or odid in {ids} group by home"
            )
        )
        nodes = stats.due_nodes(self.col)
        rows.sort(key=lambda r: [part.lower() for part in r[0].split("::")])
        out = []
        for name, cid in rows:
            inside = [c for n, c in rows if n.startswith(name + "::")]
            node = nodes.get(cid)
            out.append(
                {
                    "did": cid,
                    "name": stats.leaf(name),
                    "depth": name.count("::") - top.count("::"),
                    "cards": own.get(cid, 0) + sum(own.get(c, 0) for c in inside),
                    "due": (node.new_count + node.learn_count + node.review_count) if node else 0,
                    "kids": len(inside),
                }
            )
        return out

    # ------------------------------------------------------------------ baralhos: renomear e excluir
    def _changed(self, result: Any) -> None:
        """Tells Anki's own windows (Procurar, Adicionar) about a change made here, as Anki's operations do."""
        changes = result if isinstance(result, OpChanges) else getattr(result, "changes", None)
        if changes is None:
            return
        mw.update_undo_actions()
        gui_hooks.operation_did_execute(changes, self.shell)

    def _normal_deck(self, did: Any) -> int | None:
        """did as an int when it is an existing normal (not filtered) deck."""
        try:
            did = int(did)
        except (TypeError, ValueError):
            return None
        if did <= 0 or not self.col.decks.get(did, default=False) or self.col.decks.is_filtered(did):
            return None
        return did

    def _remember_undo(self, trash: str | None = None, links: list | None = None) -> None:
        """Desfazer for the deck change just made: Anki's undo step, known by its label (saving the
        panel's settings is not undoable but moves undo_status().last_step, so the step number can't
        be used)."""
        self._deck_undo = {"label": self.col.undo_status().undo, "trash": trash, "links": links or []}

    def deck_rename(self, did: int, name: str) -> dict:
        """New name for the deck's last level; the deck stays where it is."""
        did = self._normal_deck(did)
        if not did:
            raise UserError("Esse baralho não existe mais.")
        new = re.sub(r"\s+", " ", str(name or "")).strip()
        if not new:
            raise UserError("Escreva o novo nome.")
        if "::" in new:
            raise UserError("O nome não pode ter “::”: no Anki isso põe um baralho dentro de outro.")
        full = self.col.decks.name(did)
        target = f"{full.rsplit('::', 1)[0]}::{new}" if "::" in full else new
        changed = target != full
        if changed:
            other = self.col.decks.id_for_name(target)
            if other and int(other) != did:  # Anki would add a "+" to the name instead
                raise UserError("Já existe um baralho com esse nome aqui.")
            self._changed(self.col.decks.rename(did, target))
            self._remember_undo()
        return {"did": did, "name": stats.leaf(self.col.decks.name(did)), "changed": changed}

    def _matter_level(self, data: dict) -> int:
        """The deck the matérias sit in (0: the top level)."""
        matters = self._matters(data)
        first = self.col.decks.name(matters[0][1]) if matters else ""
        if "::" not in first:
            return 0
        return int(self.col.decks.id_for_name(first.rsplit("::", 1)[0]) or 0)

    def deck_targets(self, did: int) -> dict:
        """Where a deck can be moved: every normal deck outside it, and the matérias' level."""
        did = self._normal_deck(did)
        if not did:
            raise UserError("Esse baralho não existe mais.")
        inside = set(stats.subtree(self.col, did))
        full = self.col.decks.name(did)
        parent = int(self.col.decks.id_for_name(full.rsplit("::", 1)[0]) or 0) if "::" in full else 0
        decks = [
            {"did": int(d.id), "name": d.name.replace("::", " › "), "depth": d.name.count("::")}
            for d in self.col.decks.all_names_and_ids(skip_empty_default=True, include_filtered=False)
            if int(d.id) not in inside
        ]
        decks.sort(key=lambda d: [part.lower() for part in d["name"].split(" › ")])
        return {"did": did, "name": stats.leaf(full), "parent": parent, "level": self._matter_level(self._data()), "decks": decks}

    def deck_move(self, did: int, parent: Any = 0) -> dict:
        """Puts the deck inside parent (0: at the top level), as dragging a deck does in Anki."""
        did = self._normal_deck(did)
        if not did:
            raise UserError("Esse baralho não existe mais.")
        target = 0
        if parent:
            target = self._normal_deck(parent)
            if not target:
                raise UserError("O baralho de destino não existe mais.")
            if target in stats.subtree(self.col, did):
                raise UserError("Um baralho não pode ir para dentro dele mesmo.")
        full = self.col.decks.name(did)
        leaf = stats.leaf(full)
        moved = f"{self.col.decks.name(target)}::{leaf}" if target else leaf
        where = stats.leaf(self.col.decks.name(target)) if target else None
        if moved == full:
            return {"name": leaf, "to": where, "changed": False}
        other = self.col.decks.id_for_name(moved)
        if other and int(other) != did:  # Anki would add a "+" to the name
            raise UserError(f"Já existe um baralho chamado {leaf} lá.")
        if self.session:
            self.stop()
        self._changed(self.col.decks.reparent([DeckId(did)], DeckId(target)))
        self._remember_undo()
        return {"name": leaf, "to": where, "changed": True}

    def deck_delete(self, did: int) -> dict:
        """Deletes the deck, the decks inside it and their cards, as Anki does. A copy goes to the
        Lixeira first; deck_undo (right after) or trash_restore (for 30 days) bring them back."""
        did = self._normal_deck(did)
        if not did:
            raise UserError("Esse baralho não existe mais.")
        name = self.col.decks.name(did)
        if did == 1:
            raise UserError(f"O Anki não deixa excluir o baralho {name}.")
        if self.session:
            self.stop()  # the session may be holding cards of this deck
        data = self._data()
        gone = set(stats.subtree(self.col, did))
        # Roleta matérias linked to these decks lose the link when the panel next looks (auto_map);
        # kept here so Desfazer can put it back even if the deck's name no longer matches
        links = [(c["id"], c["deck"], bool(c.get("deck_manual"))) for c in data["roleta"]["cats"] if c.get("deck") in gone]
        entry = self._keep_deck_copy(did, gone, data)
        out = self.col.decks.remove([did])
        self._remember_undo(trash=entry["id"], links=links)
        self._changed(out)
        return {"name": stats.leaf(name), "cards": int(out.count), "trash_n": self._trash_n(data)}

    def deck_undo(self) -> dict:
        info, self._deck_undo = self._deck_undo, None
        status = self.col.undo_status()
        if not info or not info["label"] or status.undo != info["label"]:
            raise UserError("Não dá mais para desfazer: o Anki registrou outra mudança depois.")
        self._changed(self.col.undo())
        data = self._data()
        if info["links"]:
            for cat_id, deck, manual in info["links"]:
                cat = ro.find_cat(data["roleta"], cat_id)
                if cat and self._normal_deck(deck):
                    cat["deck"], cat["deck_manual"] = deck, manual
            self._save(data)
        if info["trash"]:  # the deck is back, so its copy leaves the Lixeira
            self._drop_deck_copy(info["trash"])
        return {"ok": True, "trash_n": self._trash_n(data)}

    # ------------------------------------------------------------------ lixeira
    # Roleta entries live with the panel's data in the collection (they sync with it). Deleted
    # decks are kept as .apkg copies, with scheduling and review history, in the add-on's
    # user_files folder, which Anki keeps when the add-on is updated; they stay on this computer.
    def _user_files(self, *parts: str) -> str:
        root = getattr(self.shell, "files_root", None)
        if not root:
            root = os.path.join(mw.addonManager.addonsFolder(self.shell.addon), "user_files")
        path = os.path.join(root, *parts)
        os.makedirs(path, exist_ok=True)
        return path

    def _deck_copies(self) -> list[dict]:
        """The Lixeira's decks, newest first; copies older than the Lixeira keeps them are deleted."""
        folder = self._user_files("lixeira")
        try:
            with open(os.path.join(folder, "baralhos.json"), encoding="utf-8") as handle:
                items = json.load(handle)
        except (OSError, ValueError):
            items = []
        oldest = ro.now_ms() - ro.TRASH_DAYS * ro.DAY_MS
        keep = []
        for item in items if isinstance(items, list) else []:
            if not isinstance(item, dict) or not isinstance(item.get("file"), str):
                continue
            path = os.path.join(folder, os.path.basename(item["file"]))
            if item.get("when", 0) < oldest or not os.path.exists(path):
                if os.path.exists(path):
                    os.remove(path)
                continue
            keep.append(item)
        if len(keep) != len(items if isinstance(items, list) else []):
            self._save_deck_copies(keep)
        return keep

    def _save_deck_copies(self, items: list[dict]) -> None:
        path = os.path.join(self._user_files("lixeira"), "baralhos.json")
        with open(path + ".tmp", "w", encoding="utf-8") as handle:
            json.dump(items, handle, ensure_ascii=False, indent=1)
        os.replace(path + ".tmp", path)

    def _keep_deck_copy(self, did: int, gone: set[int], data: dict) -> dict:
        folder = self._user_files("lixeira")
        name = f"{time.strftime('%Y%m%d-%H%M%S')}-{did}.apkg"
        ids = ids2str(gone)
        cards = int(self.col.db.scalar(f"select count() from cards where did in {ids} or odid in {ids}") or 0)
        try:
            self.col.export_anki_package(
                out_path=os.path.join(folder, name),
                options=ExportAnkiPackageOptions(with_scheduling=True, with_deck_configs=True, with_media=False, legacy=False),
                limit=DeckIdLimit(deck_id=DeckId(did)),
            )
        except Exception as err:
            raise UserError(f"O baralho não foi excluído: não deu para guardar a cópia dele na Lixeira ({err}).") from err
        names = {d: self.col.decks.name(d) for d in gone}
        cats = data["roleta"]["cats"]
        entry = {
            "id": ro.uid(),
            "kind": "deck",
            "when": ro.now_ms(),
            "label": stats.leaf(names[did]),
            "where": names[did].rsplit("::", 1)[0].replace("::", " › ") if "::" in names[did] else "",
            "full": names[did],
            "cards": cards,
            "file": name,
            # Anki's export only carries decks that have cards; the empty ones are made again by name
            "decks": sorted(names.values(), key=lambda n: n.count("::")),
            # to link the Roleta again after a restore, by name: the restored decks get new ids
            "links": [[c["id"], names[c["deck"]]] for c in cats if c.get("deck") in gone],
            "topics": [[t["id"], names[t["deck"]]] for c in cats for s in c["subs"] for t in s["topics"] if t.get("deck") in gone],
        }
        self._save_deck_copies([entry] + self._deck_copies())
        return entry

    def _drop_deck_copy(self, entry_id: str) -> dict | None:
        items = self._deck_copies()
        entry = next((i for i in items if i["id"] == entry_id), None)
        if entry:
            path = os.path.join(self._user_files("lixeira"), os.path.basename(entry["file"]))
            if os.path.exists(path):
                os.remove(path)
            self._save_deck_copies([i for i in items if i["id"] != entry_id])
        return entry

    def _trash_n(self, data: dict) -> int:
        return len(data["trash"]) + len(self._deck_copies())

    def trash(self) -> dict:
        data = self._data()
        items = [
            {k: t.get(k) for k in ("id", "kind", "when", "label", "where", "n", "cats_n")}
            for t in data["trash"]
        ]
        items += [{k: t.get(k) for k in ("id", "kind", "when", "label", "where", "cards")} for t in self._deck_copies()]
        items.sort(key=lambda t: -(t.get("when") or 0))
        return {"items": items, "days": ro.TRASH_DAYS, "trash_n": len(items)}

    def trash_restore(self, id: str) -> dict:
        deck = next((t for t in self._deck_copies() if t["id"] == id), None)
        if deck:
            msg = self._restore_deck(deck)
        else:
            data = self._data()
            self._mapped_roleta(data)
            item = next((t for t in data["trash"] if t["id"] == id), None)
            if not item:
                raise UserError("Esse item não está mais na Lixeira.")
            snapshot = copy.deepcopy(data["roleta"])
            try:
                result = ro.restore(data["roleta"], item)
            except ro.RoletaError as err:
                raise UserError(str(err)) from err
            replaced = result.get("replaced")
            data["trash"] = ro.clean_trash(([replaced] if replaced else []) + [t for t in data["trash"] if t["id"] != id])
            self._push_ro_undo(snapshot, added=[replaced["id"]] if replaced else [], removed=[item])
            self._save(data)
            msg = result["msg"]
        out = self.trash()
        out["toast"] = msg
        out["can_undo"] = bool(self.ro_undo) and not deck
        return out

    def _restore_deck(self, entry: dict) -> str:
        path = os.path.join(self._user_files("lixeira"), os.path.basename(entry["file"]))
        if not os.path.exists(path):
            self._drop_deck_copy(entry["id"])
            raise UserError("A cópia desse baralho não está mais na Lixeira.")
        if self.session:
            self.stop()
        same = ImportAnkiPackageUpdateCondition.IMPORT_ANKI_PACKAGE_UPDATE_CONDITION_IF_NEWER
        request = ImportAnkiPackageRequest(
            package_path=path,
            options=ImportAnkiPackageOptions(
                merge_notetypes=False, update_notes=same, update_notetypes=same, with_scheduling=True, with_deck_configs=True
            ),
        )
        try:
            result = self.col.import_anki_package(request)
        except Exception as err:
            raise UserError(f"Não deu para restaurar o baralho: {err}") from err
        self._changed(result)
        data = self._data()
        top = self.col.decks.id_for_name(entry.get("full") or "")
        for name in entry.get("decks") or []:
            if isinstance(name, str) and name and not self.col.decks.id_for_name(name):
                self._make_deck(name, data, like=int(top) if top else None)
        for cat_id, name in entry.get("links") or []:
            did, cat = self.col.decks.id_for_name(name), ro.find_cat(data["roleta"], cat_id)
            if did and cat:
                cat["deck"] = int(did)
        for tid, name in entry.get("topics") or []:
            did, found = self.col.decks.id_for_name(name), ro.find_topic(data["roleta"], tid)
            if did and found:
                found[2]["deck"] = int(did)
        self._save(data)
        self._drop_deck_copy(entry["id"])
        cards = int(entry.get("cards") or 0)
        return f"Baralho restaurado: {entry['label']}" + (f", com {ro.plural(cards, 'cartão', 'cartões')}." if cards else ".")

    def trash_delete(self, id: str) -> dict:
        """Apagar de vez: the item leaves the Lixeira and can't come back."""
        if not self._drop_deck_copy(id):
            data = self._data()
            data["trash"] = [t for t in data["trash"] if t["id"] != id]
            self._save(data)
        return self.trash()

    def trash_empty(self) -> dict:
        for item in self._deck_copies():
            self._drop_deck_copy(item["id"])
        data = self._data()
        data["trash"] = []
        self._save(data)
        return self.trash()

    # ------------------------------------------------------------------ page state on this computer
    def _ui(self) -> dict:
        try:
            with open(os.path.join(self._user_files(), "ui.json"), encoding="utf-8") as handle:
                ui = json.load(handle)
        except (OSError, ValueError):
            return {}
        return ui if isinstance(ui, dict) else {}

    def ui_set(self, folds: Any = None) -> dict:
        """What is folded on the page, kept on this computer (not in the collection, so no sync)."""
        ui = self._ui()
        if isinstance(folds, dict):
            ui["folds"] = {str(k)[:120]: True for k, v in list(folds.items())[:2000] if v}
        path = os.path.join(self._user_files(), "ui.json")
        with open(path + ".tmp", "w", encoding="utf-8") as handle:
            json.dump(ui, handle, ensure_ascii=False)
        os.replace(path + ".tmp", path)
        return {"ok": True}

    # ------------------------------------------------------------------ caderno de erros
    def erros(self, days: int = 7) -> dict:
        """Cards answered wrong (De novo) in the last days, by matéria and law."""
        days = int(days) if int(days) in ERROR_DAYS else 7
        since = (int(self.col.sched.day_cutoff) - days * stats.DAY) * 1000
        data = self._data()
        reasons = data["reasons"]
        misses: dict[int, dict] = {}
        tally: Counter = Counter()
        for rid, cid in self.col.db.all("select id, cid from revlog where ease = 1 and id >= ? order by id", since):
            entry = misses.setdefault(cid, {"n": 0, "last": 0, "reason": None})
            entry["n"] += 1
            entry["last"] = rid
            reason = reasons.get(str(rid))
            if reason:
                entry["reason"] = reason
            tally[reason or "none"] += 1
        temp = self.col.decks.id_for_name(TEMP_DECK)
        home_of: dict[int, tuple[int, str]] = {}
        for name, mdid in self._matters(data):
            for did in stats.subtree(self.col, mdid):
                home_of[did] = (mdid, name)
        groups: dict[int, dict] = {}
        available = 0
        if misses:
            rows = self.col.db.all(
                "select c.id, c.did, c.odid, c.queue, n.flds, n.tags from cards c join notes n on n.id = c.nid "
                f"where c.id in {ids2str(misses)}"
            )
            for cid, did, odid, queue, flds, tags in rows:
                fields = flds.split("\x1f")
                front, back = fields[0], (fields[1] if len(fields) > 1 else "")
                mdid, mname = home_of.get(odid or did, (0, "Outros baralhos"))
                law = topics.law_of_tags(tags)
                arts = topics.card_articles(front)
                trap = cardfmt.trap_of(back)
                ok = queue >= 0 and (not odid or did == temp)
                available += int(ok)
                miss = misses[cid]
                group = groups.setdefault(mdid, {"did": mdid, "name": mname, "items": [], "available": 0})
                group["available"] += int(ok)
                group["items"].append(
                    {
                        "cid": cid,
                        "text": topics.statement(front)[:400],
                        "n": miss["n"],
                        "last": miss["last"],
                        "reason": miss["reason"],
                        "law": law[1] if law else "",
                        "art": arts[0][0] if arts else None,
                        "correct": cardfmt.gabarito_of(back),
                        "trap": {"from": trap[0], "to": trap[1]} if trap else None,
                        "ok": ok,
                        "suspended": queue == -1,
                    }
                )
        for group in groups.values():
            group["items"].sort(key=lambda it: (it["law"].lower(), it["art"] if it["art"] is not None else 10**9, -it["n"]))
        ordered = sorted(groups.values(), key=lambda g: (g["did"] == 0, -len(g["items"]), g["name"].lower()))
        return {
            "days": days,
            "misses": sum(m["n"] for m in misses.values()),
            "cards": len(misses),
            "available": available,
            "reasons": [{"code": code, "label": label, "n": tally.get(code, 0)} for code, label in store.REASONS.items()],
            "no_reason": tally.get("none", 0),
            "groups": ordered,
        }

    def erro_card(self, cid: int) -> dict:
        """A missed card as Anki draws it, for reading the explanation again."""
        card = self.col.get_card(int(cid))
        parsed = cardfmt.parse(self._prep(card.question()), self._prep(card.answer()))
        return {"mode": parsed.mode, "css": parsed.css, "front": parsed.front, "back": parsed.back}

    def study_errors(self, days: int = 7, did: int | None = None) -> dict:
        days = int(days) if int(days) in ERROR_DAYS else 7
        nodes = [SearchNode(rated=SearchNode.Rated(days=days, rating=SearchNode.RATING_AGAIN))]
        period = "de hoje" if days == 1 else f"dos últimos {days} dias"
        title = f"Erros {period}"
        if did:
            name = self.col.decks.name(int(did))
            nodes.append(SearchNode(deck=name))
            title = f"Erros {period}, {stats.leaf(name)}"
        search = self.col.build_search_string(*nodes)
        return self._start_temp(search, 9999, ORDER.RANDOM, title=title, kind="errors", days=days)

    # ------------------------------------------------------------------ roleta: the cards of a topic
    def _card_entries(self, did: int) -> list[dict]:
        """Each card of a deck (and subdecks) with the article it starts with and its law."""
        ids = ids2str(stats.subtree(self.col, did))
        rows = self.col.db.all(
            "select c.id, c.queue, substr(n.flds, 1, 300), n.tags, case when c.odid then c.odid else c.did end "
            f"from cards c join notes n on n.id = c.nid where c.did in {ids} or c.odid in {ids}"
        )
        entries = []
        for cid, queue, start, tags, home in rows:
            law = topics.law_of_tags(tags)
            entries.append(
                {
                    "cid": cid,
                    "ok": queue >= 0,
                    "arts": topics.card_articles(start.split("\x1f", 1)[0]),
                    "law": law[0] if law else None,
                    "law_label": law[1] if law else None,
                    "tags": topics.content_tags(tags),
                    "home": home,  # the card's own deck, also while it sits in a filtered deck
                }
            )
        return entries

    def _topic_lookup(self, data: dict, tid: str) -> tuple[dict, dict, dict, int | None]:
        found = ro.find_topic(data["roleta"], tid)
        if not found:
            raise UserError("Esse tópico não existe mais.")
        cat, sub, topic, _i = found
        did = cat.get("deck")
        if did and not self.col.decks.get(did, default=False):
            did = None
        return cat, sub, topic, did

    def _topic_match(
        self, cat: dict, sub: dict, topic: dict, did: int, entries: list[dict] | None = None, decks: dict[str, int] | None = None
    ) -> dict:
        """The topic's cards: the ones its name, law or tag finds, plus the ones in its own deck.

        decks: every normal deck by name (see _deck_names), when many topics are matched in a row."""
        entries = entries if entries is not None else self._card_entries(did)
        names = [sub.get("name") or "", cat["name"], self.col.decks.name(did)]
        info = topics.topic_cards(topic["t"], topic.get("cards"), entries, names)
        own_deck = self._topic_deck(topic) or self._deck_by_path(cat, sub, topic, did, decks)
        if own_deck:
            inside = set(stats.subtree(self.col, own_deck))
            own = [e["cid"] for e in entries if e["home"] in inside and e["ok"]]
            info["own_deck"] = own_deck
            info["own"] = len(own)
            if own and not info.get("ambiguous"):
                have = set(info["cids"])
                info["cids"] = info["cids"] + [cid for cid in own if cid not in have]
                if info["mode"] == "none":
                    info["mode"] = "deck"
        return info

    def _topic_info(self, data: dict, tid: str, with_tags: bool = False) -> dict:
        cat, sub, topic, did = self._topic_lookup(data, tid)
        if not did:
            return {"tid": tid, "mode": "nodeck", "count": 0}
        entries = self._card_entries(did)
        info = self._topic_match(cat, sub, topic, did, entries)
        out = {k: v for k, v in info.items() if k not in ("cids", "ranges", "own_deck", "own")}
        out.update({"tid": tid, "deck": did, "deck_name": stats.leaf(self.col.decks.name(did)), "count": len(info["cids"])})
        if info.get("own_deck"):
            out["topic_deck"] = {"did": info["own_deck"], "path": self._deck_path(info["own_deck"], did), "n": info["own"]}
        if info["mode"] == "tag":
            out["tag_label"] = topics.tag_label(info["tag"])
        if with_tags or info["mode"] == "none" or (info["mode"] == "articles" and not info["cids"] and not info["ambiguous"]):
            counts = topics.tag_counts(entries)
            suggestion = topics.suggest_tag(topic["t"], counts)
            if suggestion:
                out["suggest"] = {"tag": suggestion, "label": topics.tag_label(suggestion), "n": counts[suggestion]}
            if with_tags:
                out["tags"] = [{"tag": t, "label": topics.tag_label(t), "n": n} for t, n in sorted(counts.items(), key=lambda kv: kv[0].lower())]
        return out

    def roleta_topic_cards(self, tid: str, tags: bool = False) -> dict:
        return self._topic_info(self._data(), tid, with_tags=bool(tags))

    # ------------------------------------------------------------------ roleta: the topic's deck
    def _topic_deck(self, topic: dict) -> int | None:
        return self._normal_deck(topic["deck"]) if topic.get("deck") else None

    def _deck_names(self) -> dict[str, int]:
        return {d.name.casefold(): int(d.id) for d in self.col.decks.all_names_and_ids(include_filtered=False)}

    def _deck_by_path(self, cat: dict, sub: dict, topic: dict, matter: int, decks: dict[str, int] | None = None) -> int | None:
        """The deck Matéria::Subcategoria::Tópico when it is there already and the topic has no deck
        linked: a card file imported with the deck column makes it before the panel does."""
        name = "::".join([self.col.decks.name(matter), *ro.deck_parts(cat, sub, topic)])
        if decks is not None:
            return decks.get(name.casefold())
        return self._normal_deck(self.col.decks.id_for_name(name))

    def _deck_path(self, did: int, matter: int) -> str:
        """The deck's name from the matéria down, as the Roleta writes paths."""
        name, top = self.col.decks.name(did), self.col.decks.name(matter)
        if name == top or name.startswith(top + "::"):
            name = name[len(top) - len(stats.leaf(top)):]
        return name.replace("::", " › ")

    def _make_deck(self, name: str, data: dict, like: int | None = None) -> tuple[int, bool]:
        """The normal deck with this name, made level by level when missing, with the options of like."""
        found = self.col.decks.id_for_name(name)
        if found:
            if self.col.decks.is_filtered(found):
                raise UserError(f"Já existe um baralho filtrado com o nome {name.replace('::', ' › ')}.")
            return int(found), False
        conf = self.col.decks.get(like)["conf"] if like and self.col.decks.get(like, default=False) else None
        parts = name.split("::")
        did = 0
        for i in range(1, len(parts) + 1):
            level = "::".join(parts[:i])
            found = self.col.decks.id_for_name(level)
            if found:
                did = int(found)
                continue
            try:
                did = int(self.col.decks.id(level))
            except Exception as err:  # e.g. a filtered deck can't hold other decks
                raise UserError(f"O Anki não criou o baralho {level.replace('::', ' › ')}: {err}") from err
            if conf is not None:
                deck = self.col.decks.get(did)
                deck["conf"] = conf
                self.col.decks.save(deck)
            data["made"].append(did)
        return did, True

    def _matter_deck(self, data: dict, cat: dict) -> int:
        """The matéria's deck; made next to the other matérias when the matéria has none yet."""
        did = self._normal_deck(cat["deck"]) if cat.get("deck") else None
        if did:
            return did
        parent = self._normal_deck(data["root"]) if data.get("root") else None
        if not parent:
            matters = self._matters(data)
            first = self.col.decks.name(matters[0][1]) if matters else ""
            parent = self._normal_deck(self.col.decks.id_for_name(first.rsplit("::", 1)[0])) if "::" in first else None
        name = ro.deck_part(cat["name"])
        if parent:
            name = f"{self.col.decks.name(parent)}::{name}"
        did, _created = self._make_deck(name, data)
        cat["deck"] = did
        return did

    def roleta_topic_deck(self, tid: str) -> dict:
        """Estudar on a drawn topic: the topic gets its deck, Matéria::Subcategoria::Tópico."""
        data = self._data()
        found = ro.find_topic(self._mapped_roleta(data), tid)
        if not found:
            raise UserError("Esse tópico não existe mais.")
        cat, sub, topic, _i = found
        made = len(data["made"])
        matter = self._matter_deck(data, cat)
        did, created = self._topic_deck(topic), False
        if not did:
            name = "::".join([self.col.decks.name(matter), *ro.deck_parts(cat, sub, topic)])
            did, created = self._make_deck(name, data, like=matter)
            topic["deck"] = did
        self._save(data)
        if len(data["made"]) != made:
            self._changed(OpChanges(deck=True))
        self.col.decks.select(DeckId(did))  # Anki's Adicionar cartões starts on the current deck
        return self._roleta_view(data, {"topic_deck": {"did": did, "created": created, "path": self._deck_path(did, matter)}})

    def roleta_link(self, tid: str, link: Any = None) -> dict:
        """link: None to go back to the articles of the name, {"law": key} or {"tag": tag}."""
        view = self._ro_change(lambda s: ro.set_cards_link(s, tid, link))
        view["cards"] = self._topic_info(self._data(), tid, with_tags=True)
        return view

    def roleta_card_counts(self, cat: str) -> dict:
        """How many cards each topic of a matéria has, for topics whose cards can be found."""
        data = self._data()
        c = ro.find_cat(data["roleta"], cat)
        did = c.get("deck") if c else None
        if not c or not did or not self.col.decks.get(did, default=False):
            return {"cat": cat, "counts": {}}
        entries = self._card_entries(did)
        decks = self._deck_names()
        counts = {}
        for sub in c["subs"]:
            for topic in sub["topics"]:
                info = self._topic_match(c, sub, topic, did, entries, decks)
                if info["mode"] != "none":
                    counts[topic["id"]] = {"n": len(info["cids"]), "ambiguous": bool(info.get("ambiguous"))}
        return {"cat": cat, "counts": counts}

    def topic_reading(self, tid: str) -> dict:
        """Before a topic's questions: how long to read its articles, from how many its name cites."""
        data = self._data()
        cat, sub, topic, did = self._topic_lookup(data, tid)
        reading = data["reading"]
        ranges = topics.parse_articles(topic["t"])
        n = topics.article_count(ranges)
        wanted = n * reading["per_article"] if n else READ_NO_ARTICLES
        minutes = max(1, min(READ_MAX, math.ceil(wanted)))
        info = self._topic_match(cat, sub, topic, did) if did else {}
        return {
            "on": reading["on"],
            "tid": tid,
            "title": topic["t"],
            "path": " › ".join(x for x in (cat["name"], sub.get("name") or "") if x),
            "articles": n,
            "arts_text": topics.ranges_text(ranges) if ranges else "",
            "law_label": info.get("law_label"),
            "per_article": reading["per_article"],
            "minutes": minutes,
            "capped": wanted > READ_MAX,
            "cards": len(info.get("cids") or []),
            "note": topic.get("note") or "",
        }

    def study_topic(self, tid: str) -> dict:
        data = self._data()
        cat, sub, topic, did = self._topic_lookup(data, tid)
        if not did:
            raise UserError("Ligue esta matéria a um baralho em Organizar para estudar os cartões dos tópicos.")
        info = self._topic_match(cat, sub, topic, did)
        if info.get("ambiguous"):
            raise UserError("Escolha antes a lei deste tópico.")
        cids = info["cids"]
        if not cids:
            raise UserError("Nenhum cartão deste tópico para estudar.")
        # in the order they were added, which follows the law for cards made by the skill
        return self._start_temp(f"cid:{','.join(map(str, cids))}", len(cids), ORDER.ADDED, title=topic["t"], kind="topic", tid=tid)

    # ------------------------------------------------------------------ roleta
    def _roleta_view(self, data: dict, extra: dict | None = None) -> dict:
        view = {
            "state": data["roleta"],
            "decks": [{"id": did, "name": name} for name, did in self._matters(data)],
            "can_undo": bool(self.ro_undo),
            "fx": data["fx"],
            "trash_n": self._trash_n(data),
        }
        if extra:
            view.update(extra)
        return view

    def _ro_change(self, fn: Callable[[dict], Any], undoable: bool = False) -> dict:
        """Runs fn on the Roleta and saves it. fn may return "_trash": Lixeira entries for what it removed."""
        data = self._data()
        self._mapped_roleta(data)
        snapshot = copy.deepcopy(data["roleta"]) if undoable else None
        try:
            extra = fn(data["roleta"])
        except ro.RoletaError as err:
            raise UserError(str(err)) from err
        extra = dict(extra) if isinstance(extra, dict) else {}
        trashed = [t for t in extra.pop("_trash", None) or [] if t]
        if trashed:
            data["trash"] = ro.clean_trash(trashed + data["trash"])
        if undoable:
            self._push_ro_undo(snapshot, added=[t["id"] for t in trashed])
        self._save(data)
        return self._roleta_view(data, extra or None)

    def _push_ro_undo(self, roleta: dict, added: list[str] | None = None, removed: list[dict] | None = None) -> None:
        self.ro_undo.append({"roleta": roleta, "added": added or [], "removed": removed or []})
        del self.ro_undo[:-RO_UNDO]

    def roleta(self) -> dict:
        data = self._data()
        self._mapped_roleta(data)
        return self._roleta_view(data)

    def roleta_select(self, cat: str, sel: str | None = None) -> dict:
        return self._ro_change(lambda s: ro.select(s, cat, sel))

    def roleta_spin(self, cat: str | None = None) -> dict:
        return self._ro_change(lambda s: {"pick": ro.spin(s, cat)})

    def roleta_again(self, tid: str) -> dict:
        return self._ro_change(lambda s: {"pick": ro.again(s, tid)})

    def roleta_toggle(self, tid: str) -> dict:
        return self._ro_change(lambda s: {"seen": ro.toggle_seen(s, tid)})

    def roleta_unsee(self, tid: str) -> dict:
        def run(s: dict) -> dict:
            found = ro.find_topic(s, tid)
            if found and found[2]["seen"]:
                ro.toggle_seen(s, tid)
            return {"toast": f"Voltou ao sorteio: {found[2]['t']}" if found else ""}

        return self._ro_change(run, undoable=True)

    def roleta_reset(self, cat: str | None = None) -> dict:
        return self._ro_change(lambda s: {"reset": ro.reset_scope(s, cat)}, undoable=True)

    def roleta_order(self, cat: str, on: bool = True) -> dict:
        """A matéria studied in order (no draw), or back to the draw."""
        return self._ro_change(lambda s: {"ordered": ro.set_ordered(s, cat, bool(on))}, undoable=True)

    def roleta_conclude(self, tid: str) -> dict:
        """Concluir tópico, in a matéria studied in order: the next one becomes the current topic."""
        return self._ro_change(lambda s: {"concluded": ro.conclude(s, tid)}, undoable=True)

    def roleta_note(self, tid: str, note: str) -> dict:
        return self._ro_change(lambda s: ro.set_note(s, tid, note))

    def roleta_rename(self, tid: str, name: str) -> dict:
        return self._ro_change(lambda s: {"name": ro.rename_topic(s, tid, name)})

    def roleta_remove(self, tid: str) -> dict:
        def run(s: dict) -> dict:
            item = ro.trash_topic(s, tid)
            return {"toast": f"Removido: {ro.remove_topic(s, tid)}", "_trash": [item]}

        return self._ro_change(run, undoable=True)

    def roleta_add(self, cat: str, name: str, sub: str | None = None) -> dict:
        return self._ro_change(lambda s: {"added": ro.add_topic(s, cat, sub, name)["id"]})

    def roleta_save_cat(self, name: str, subs: list, cat: str | None = None, deck: Any = "keep") -> dict:
        """deck: a deck id, None to unlink, or "keep" to leave the link (or the automatic match) as is."""

        def run(s: dict) -> dict:
            keep = {x.get("id") for x in subs or [] if isinstance(x, dict) and x.get("id")}
            trashed = ro.trash_subs(s, cat, keep) if cat else []
            result = ro.save_cat(s, cat, name, subs)
            if deck != "keep":
                ro.link_deck(s, result["cat"], deck)
            return {**result, "_trash": trashed}

        return self._ro_change(run, undoable=cat is not None)

    def roleta_delete_cat(self, cat: str) -> dict:
        def run(s: dict) -> dict:
            item = ro.trash_cat(s, cat)
            return {"deleted": ro.delete_cat(s, cat), "_trash": [item]}

        return self._ro_change(run, undoable=True)

    def roleta_inspect(self, text: str) -> dict:
        try:
            return ro.inspect_import(text)
        except ro.RoletaError as err:
            raise UserError(str(err)) from err

    def roleta_import(self, text: str) -> dict:
        def run(s: dict) -> dict:
            before = ro.trash_roleta(s, "Roleta antes de importar um backup")
            result = ro.import_text(s, text)
            return {"imported": result, "_trash": [before] if result.get("kind") == "backup" else []}

        return self._ro_change(run, undoable=True)

    def roleta_file(self) -> dict:
        path, _filter = QFileDialog.getOpenFileName(mw, "Importar na Roleta", "", "JSON ou texto (*.json *.txt);;Todos os arquivos (*)")
        if not path:
            return {"cancel": True}
        with open(path, encoding="utf-8-sig") as handle:
            text = handle.read()
        return {"text": text, "inspect": self.roleta_inspect(text)}

    def roleta_save_backup(self) -> dict:
        data = self._data()
        stamp = time.strftime("%Y-%m-%d_%Hh%M")
        path, _filter = QFileDialog.getSaveFileName(mw, "Salvar backup da Roleta", f"roleta-backup-{stamp}.json", "JSON (*.json)")
        if not path:
            return {"cancel": True}
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(ro.backup_json(data["roleta"]))
        return {"saved": path}

    def roleta_copy(self, what: str = "backup") -> dict:
        state = self._data()["roleta"]
        QApplication.clipboard().setText(ro.backup_json(state) if what == "backup" else ro.topics_json(state))
        return {"ok": True}

    def roleta_clear(self) -> dict:
        def run(s: dict) -> dict:
            item = ro.trash_roleta(s, "Roleta apagada")
            s.update(ro.empty())
            return {"_trash": [item]}

        return self._ro_change(run, undoable=True)

    def roleta_undo(self) -> dict:
        if not self.ro_undo:
            raise UserError("Não há nada para desfazer na Roleta.")
        step = self.ro_undo.pop()
        data = self._data()
        data["roleta"] = step["roleta"]
        # what that change sent to the Lixeira is back, and what it took out of it goes back in
        gone = set(step["added"])
        data["trash"] = ro.clean_trash(step["removed"] + [t for t in data["trash"] if t["id"] not in gone])
        self._save(data)
        return self._roleta_view(data, {"toast": "Desfeito."})

    # ------------------------------------------------------------------ ajustes
    def settings(self) -> dict:
        data = self._data()
        decks = self.col.decks.all_names_and_ids(skip_empty_default=True, include_filtered=False)
        goal = data["goal"]
        now = stats.goal(self.col, goal["unit"], float(goal["value"]), "average")
        return {
            "goal": goal,
            "goal_avg": {"value": now["value"], "days": now["avg_days"], "fallback": now["fallback"]},
            "reading": data["reading"],
            "root": data.get("root"),
            "fx": data["fx"],
            "parents": [{"id": int(d.id), "name": d.name} for d in decks if self.col.decks.children(d.id)],
            "matters": [name for name, _did in self._matters(data)],
            "version": VERSION,
            "profile": mw.pm.name,
            "mobile": self.mobile_status(),
            "agenda": data["agenda"],
            "decks": sorted({d.name.split("::")[-1] for d in self.col.decks.all_names_and_ids(skip_empty_default=True, include_filtered=False)}),
        }

    def save_settings(self, goal: dict | None = None, root: int | None = None, fx: dict | None = None, reading: dict | None = None) -> dict:
        data = self._data()
        if goal:
            unit = "minutes" if goal.get("unit") == "minutes" else "cards"
            value = max(1, min(2000, int(float(goal.get("value") or 0))))
            mode = "fixed" if goal.get("mode") == "fixed" else "average"
            data["goal"] = {"unit": unit, "value": value, "mode": mode}
            self._goal_cache = None
        if reading is not None:
            data["reading"] = store.clean_reading(reading)
        data["root"] = int(root) if root else None
        if fx:
            data["fx"] = self._clean_fx({**data["fx"], **fx})
        self._save(data)
        return self.settings()

    def set_fx(self, **changes: Any) -> dict:
        data = self._data()
        data["fx"] = self._clean_fx({**data["fx"], **changes})
        self._save(data)
        return {"fx": data["fx"]}

    @staticmethod
    def _clean_fx(fx: dict) -> dict:
        volume = fx.get("volume", 0.7)
        try:
            volume = max(0.0, min(1.0, float(volume)))
        except (TypeError, ValueError):
            volume = 0.7
        return {"sound": bool(fx.get("sound", True)), "volume": round(volume, 2), "motion": bool(fx.get("motion", True))}

    # ------------------------------------------------------------------ celular (AnkiDroid)
    def mobile_status(self) -> dict:
        """The note types in use, and whether the phone block is in them."""
        counts = dict(self.col.db.all(mobile.COUNT_SQL))
        types = []
        for nt in self.col.models.all():
            state = mobile.state_of(nt["tmpls"])
            notes = counts.get(nt["id"], 0) if mobile.eligible(nt["tmpls"]) else 0
            if notes or state != "off":
                types.append({"id": nt["id"], "name": nt["name"], "notes": notes, "state": state})
        types.sort(key=lambda t: -t["notes"])
        return {"types": types, "version": mobile.VERSION}

    def mobile_enable(self) -> dict:
        script, style = mobile.assets()
        changed = 0
        for t in self.mobile_status()["types"]:
            if not t["notes"]:
                continue
            nt = self.col.models.get(t["id"])
            for tmpl in nt["tmpls"]:
                tmpl["qfmt"] = mobile.apply(tmpl["qfmt"], "q", script, style)
                tmpl["afmt"] = mobile.apply(tmpl["afmt"], "a", script, style)
            self.col.models.update_dict(nt)
            changed += 1
        if not changed:
            raise UserError("Nenhum modelo de cartão com notas foi encontrado.")
        return self.mobile_status()

    def mobile_disable(self) -> dict:
        for nt in self.col.models.all():
            if mobile.state_of(nt["tmpls"]) == "off":
                continue
            for tmpl in nt["tmpls"]:
                tmpl["qfmt"] = mobile.strip(tmpl["qfmt"])
                tmpl["afmt"] = mobile.strip(tmpl["afmt"])
            self.col.models.update_dict(nt)
        return self.mobile_status()

    # ------------------------------------------------------------------ janelas do Anki
    def open(self, what: str, did: int | None = None) -> dict:
        if did:
            self.col.decks.select(int(did))
        if what == "add":
            mw.onAddCard()
        elif what == "browse":
            query = self.col.build_search_string(SearchNode(deck=self.col.decks.name(int(did)))) if did else ""
            dialogs.open("Browser", mw, search=(query,) if query else None)
        elif what == "stats":
            mw.onStats()
        elif what == "options":
            from aqt.deckoptions import display_options_for_deck_id

            display_options_for_deck_id(int(did) if did else self.col.decks.get_current_id())
        elif what == "import":
            mw.onImport()
        elif what == "sync":
            mw.on_sync_button_clicked()
        elif what == "prefs":
            mw.onPrefs()
        elif what == "profiles":
            mw.unloadProfileAndShowProfileManager()
        else:
            raise UserError(f"Ação desconhecida: {what}")
        return {"ok": True}
