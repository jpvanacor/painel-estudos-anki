"""Test-only add-on: clicks through the Painel de Estudos like a person and saves screenshots.

Installed only in the throwaway test profile made by dev/make_test_profile.py.
Screenshots go to the folder in PAINEL_SHOTS; PAINEL_FIXTURE points to a Roleta backup to import.
"""

import json
import os

import aqt.update
from aqt import gui_hooks, mw
from aqt.qt import QGuiApplication, QTimer
from aqt.theme import Theme

# Anki's "new version available" window would cover the screenshots
aqt.update.check_for_update = lambda: None

SHOTS = os.environ.get("PAINEL_SHOTS", "")
FIXTURE = os.environ.get("PAINEL_FIXTURE", "")


def log(msg):
    print(f"[demo] {msg}", flush=True)


def shot(name):
    QGuiApplication.primaryScreen().grabWindow(0).save(os.path.join(SHOTS, name + ".png"))
    log(f"shot {name}")


def js(code):
    mw.painel_estudos.web.eval(code)


def click(selector):
    js(f"(function(){{var el=document.querySelector({json.dumps(selector)}); if(el) el.click(); else console.log('demo: missing ' + {json.dumps(selector)});}})()")


def key(k, **mods):
    opts = {"key": k, "bubbles": True, **mods}
    js(f"document.dispatchEvent(new KeyboardEvent('keydown', {json.dumps(opts)}))")


def report(label, expr="JSON.stringify(window.PE && PE.state())"):
    mw.painel_estudos.web.evalWithCallback(expr, lambda r: log(f"{label}: {r}"))


def reading_state(label):
    report(
        label,
        """JSON.stringify((function(){var r=document.querySelector('.reading'), b=document.getElementById('read-pause'),
        f=document.getElementById('read-fill'); return r && {clock: document.getElementById('read-time').textContent,
        paused: r.classList.contains('is-paused'), done: r.classList.contains('is-done'),
        basis: document.getElementById('read-basis').textContent, pause: b.textContent + (b.disabled ? ' (off)' : ''),
        minus_off: document.getElementById('read-minus').disabled,
        fill: f.style.width};})())""",
    )


def theme(dark):
    mw.set_theme(Theme.DARK if dark else Theme.LIGHT)


def answer(right):
    """Picks the right or a wrong choice on purpose, by asking the add-on for the gabarito."""
    parsed = mw.painel_estudos.api.parsed
    if not parsed or parsed.mode not in ("ce", "mc"):
        log(f"answer({right}): current card is {parsed and parsed.mode}")
        return
    if parsed.mode == "ce":
        choice = parsed.correct if right else ("ERRADO" if parsed.correct == "CERTO" else "CERTO")
        key("c" if choice == "CERTO" else "e")
    else:
        letters = [letter for letter, _ in parsed.options]
        choice = parsed.correct if right else next(l for l in letters if l != parsed.correct)
        key(choice.lower())
    log(f"answered {choice} (gabarito {parsed.correct})")


def advance():
    api = mw.painel_estudos.api
    if not api.card:
        return
    if api.parsed.mode == "basic":
        key(" " if api.phase == "question" else "4")
    elif api.phase == "question":
        answer(True)
    else:
        key("3")  # after a right answer, 3 is Fácil


def study_deck(name):
    js(
        "document.querySelectorAll('tr [data-act=\"study\"][data-did]').forEach(function(b){"
        f" if (b.closest('tr').textContent.indexOf({json.dumps(name)}) >= 0) b.click(); }})"
    )


def open_row(name):
    js(
        "(function(){var rows=[].slice.call(document.querySelectorAll('tr[data-go]'));"
        f" var row=rows.filter(function(r){{return r.textContent.indexOf({json.dumps(name)})>=0;}})[0]; if(row) row.click();}})()"
    )


def paste_fixture():
    with open(FIXTURE, encoding="utf-8") as handle:
        text = handle.read()
    js(f"document.getElementById('ro-paste').value = {json.dumps(text)}")


def type_note(text):
    js(
        "(function(){var t=document.querySelector('textarea[data-note]'); if(!t) return;"
        f" t.value={json.dumps(text)}; t.dispatchEvent(new Event('input', {{bubbles:true}}));}})()"
    )


def roleta_state(label):
    state = mw.painel_estudos.api._data()["roleta"]
    cats = [(c["name"], c.get("deck"), sum(len(s["topics"]) for s in c["subs"]), sum(1 for s in c["subs"] for t in s["topics"] if t["seen"])) for c in state["cats"]]
    notes = [t["t"] for c in state["cats"] for s in c["subs"] for t in s["topics"] if t.get("note")]
    log(f"{label}: cats={cats} last={state.get('last')} notes={notes}")


STATE = {}


def topic_step():
    """In a topic session: answers right until an ERRADO card shows up, then misses it once."""
    api = mw.painel_estudos.api
    if not api.card or not api.parsed:
        return
    if api.phase == "question":
        if api.parsed.mode == "ce" and api.parsed.correct == "ERRADO" and not STATE.get("trap"):
            STATE["trap"] = True
            answer(False)
        else:
            answer(True)
    elif api.phase == "result" and api.result and api.result["right"]:
        key("2")  # Bom


def temp_deck_state(label):
    col = mw.col
    did = col.decks.id_for_name("Painel de Estudos (sessão)")
    cards = len(col.find_cards(f"did:{did}")) if did else 0
    log(f"{label}: temp deck {'present' if did else 'gone'}, {cards} cards in it, current deck {col.decks.name(col.decks.get_current_id())}")


def reasons_state(label):
    reasons = mw.painel_estudos.api._data()["reasons"]
    log(f"{label}: {sorted(reasons.values())}")


def phone_state(label):
    status = mw.painel_estudos.api.mobile_status()
    nt = mw.col.models.by_name("Básico")
    sizes = [(len(t["qfmt"]), len(t["afmt"])) for t in nt["tmpls"]] if nt else []
    log(f"{label}: {[(t['name'], t['notes'], t['state']) for t in status['types']]} template sizes {sizes}")


def old_phone_block():
    """As after 0.6 (block v1 in Básico), with a cloze note type used since: Atualizar covers both."""
    from painel_estudos import mobile

    col = mw.col
    cloze = next(m for m in col.models.all() if m["type"] == 1 and mobile.eligible(m["tmpls"]))
    note = col.new_note(cloze)
    note.fields[0] = "Comete furto quem {{c1::subtrai}} coisa alheia móvel, para si ou para outrem."
    col.add_note(note, col.decks.id_for_name("Direito Penal (CP)") or col.decks.id("Direito Penal"))
    nt = col.models.by_name("Básico")
    for t in nt["tmpls"]:
        for side in ("qfmt", "afmt"):
            t[side] = t[side].replace(f"painel-estudos:celular v{mobile.VERSION}", "painel-estudos:celular v1")
    col.models.update_dict(nt)


def agenda_state(label):
    view = mw.painel_estudos.api.home()["agenda"]
    log(f"{label}: today={view['today']} next={view['next']} week={view['week']}")


def set_today_to_penal():
    """Writes Direito Penal into today's box of the schedule, as a person would type it."""

    from painel_estudos import agenda

    api = mw.painel_estudos.api
    i = agenda.slot(api._data()["agenda"], api._study_day())
    if i is None:
        return
    js(f"(function(){{var i=document.querySelector('.agenda-in[data-day=\"{i}\"]'); i.value='Direito Penal'; i.dispatchEvent(new Event('input',{{bubbles:true}}));}})()")


def pick_cat(cat_id):
    js(f"(function(){{var s=document.querySelector('[data-ro-cat]'); s.value={json.dumps(cat_id)}; s.dispatchEvent(new Event('change',{{bubbles:true}}));}})()")


def deck_state(label):
    col = mw.col
    penal = sorted(d.name for d in col.decks.all_names_and_ids(include_filtered=False) if d.name.startswith("Direito Penal"))
    data = mw.painel_estudos.api._data()
    found = [t for c in data["roleta"]["cats"] for s in c["subs"] for t in s["topics"] if t["id"] == data["roleta"].get("last")]
    topic = found[0] if found else {}
    log(
        f"{label}: penal decks={penal} current={col.decks.name(col.decks.get_current_id())} cards={col.card_count()}"
        f" last topic={topic.get('t')} deck={topic.get('deck')} made={len(data['made'])}"
    )


def open_last_topic():
    last = mw.painel_estudos.api._data()["roleta"].get("last")
    js(f"PE.topic({json.dumps(last)})")


def click_last(selector):
    js(f"(function(){{var els=document.querySelectorAll({json.dumps(selector)}); if(els.length) els[els.length-1].click(); else console.log('demo: missing ' + {json.dumps(selector)});}})()")


def set_name(text):
    js(f"(function(){{var i=document.getElementById('ask-name'); if(i) i.value={json.dumps(text)};}})()")


def enter_name():
    js("(function(){var i=document.getElementById('ask-name'); if(i) i.dispatchEvent(new KeyboardEvent('keydown',{key:'Enter',bubbles:true}));})()")


def show_decks():
    js("(function(){var g=document.querySelector('.decks-grid'); if(g) g.scrollIntoView({block:'center'});})()")


def drag(src, dst):
    """Drags one element onto another with the page's own drag events."""
    js(
        f"""(function(){{var s=document.querySelector({json.dumps(src)}), d=document.querySelector({json.dumps(dst)});
        if(!s||!d){{console.log('demo: drag missing'); return;}}
        var dt=new DataTransfer();
        s.dispatchEvent(new DragEvent('dragstart',{{bubbles:true,cancelable:true,dataTransfer:dt}}));
        d.dispatchEvent(new DragEvent('dragover',{{bubbles:true,cancelable:true,dataTransfer:dt}}));
        d.dispatchEvent(new DragEvent('drop',{{bubbles:true,cancelable:true,dataTransfer:dt}}));
        s.dispatchEvent(new DragEvent('dragend',{{bubbles:true,dataTransfer:dt}}));}})()"""
    )


def ui_file():
    path = os.path.join(mw.addonManager.addonsFolder("painel_estudos"), "user_files", "ui.json")
    try:
        with open(path, encoding="utf-8") as handle:
            log(f"ui.json: {handle.read()}")
    except OSError as err:
        log(f"ui.json missing: {err}")


def render_sounds():
    js("Promise.all(PE.sounds().map(function(n){return PE.renderSound(n, 3);})).then(function(r){window.__sfx=r;})")


STEPS = [
    (lambda: js("window.addEventListener('error', function(e){ console.error('STACK ' + (e.error && e.error.stack)); });"), 100),
    (lambda: report("motion", "JSON.stringify({reduced: matchMedia('(prefers-reduced-motion: reduce)').matches, noMotion: document.documentElement.classList.contains('no-motion')})"), 200),
    (lambda: roleta_state("converted from 0.1"), 300),
    # the phone block goes in the note type first, so the whole run studies cards that carry it
    (lambda: mw.painel_estudos.api.mobile_enable(), 300),
    (lambda: phone_state("phone block on"), 300),
    (lambda: shot("01_hoje"), 300),
    (lambda: js("var m=document.getElementById('main'); m.scrollTop = m.scrollHeight;"), 500),
    (lambda: shot("01b_hoje_roleta"), 300),
    (lambda: js("document.getElementById('main').scrollTop = 0;"), 900),
    # study: Certo/Errado with animation, crossing the goal (39) on the second answer
    (lambda: click('[data-act="study"]'), 2200),
    (lambda: answer(False), 140),
    (lambda: shot("02_ce_errou_animando"), 1600),
    (lambda: shot("03_ce_errou"), 300),
    (lambda: key(" "), 1800),
    (lambda: answer(True), 1600),
    (lambda: shot("04_ce_acertou"), 300),
    (lambda: report("grade keys", "JSON.stringify([...document.querySelectorAll('.grade')].map(function(b){return b.innerText.replace(/\\s+/g,' ');}))"), 200),
    (lambda: key("2"), 450),  # Bom
    (lambda: shot("05_meta_cumprida"), 2600),
    (lambda: key("z", ctrlKey=True), 1800),
    (lambda: report("after undo"), 300),
    (lambda: click('[data-act="end"]'), 1800),
    # multiple choice
    (lambda: study_deck("Administrativo"), 2200),
    (lambda: answer(False), 1600),
    (lambda: shot("06_mc_errou"), 300),
    (lambda: key("enter"), 1800),
    (lambda: answer(True), 1600),
    (lambda: key("1"), 1800),  # Difícil
    (lambda: click('[data-act="end"]'), 1600),
    # normal cards until the deck is done
    (lambda: study_deck("Civil"), 2200),
    (lambda: key(" "), 1600),
    (lambda: key("4"), 1600),
    *[(advance, 1300) for _ in range(6)],
    (lambda: shot("07_fim_sessao_animando"), 900),
    (lambda: shot("08_fim_sessao"), 300),
    # the Roleta: the 0.1 edital became a matéria, then a Roleta backup replaces it
    (lambda: click('[data-go="roleta"]'), 1800),
    (lambda: shot("09_roleta_convertida"), 300),
    (lambda: click('[data-act="ro-import"]'), 900),
    (paste_fixture, 300),
    (lambda: shot("10_importar"), 300),
    (lambda: click('[data-act="ro-do-import"]'), 1200),
    (lambda: shot("11_confirmar_backup"), 300),
    (lambda: click('[data-act="ask-ok"]'), 1800),
    (lambda: roleta_state("after backup import"), 300),
    (lambda: shot("12_roleta_importada"), 300),
    # spin with Space; picture mid-spin and the result
    (lambda: key(" "), 1300),
    (lambda: report("spinning"), 200),
    (lambda: shot("13_girando"), 5200),
    (lambda: report("after spin"), 300),
    (lambda: shot("14_resultado"), 300),
    (lambda: type_note("Ler os arts. 13 a 25 antes dos cartões"), 900),
    (lambda: click('[data-act="ro-again"]'), 6600),
    (lambda: roleta_state("after sortear outro"), 300),
    (lambda: shot("15_sortear_outro"), 300),
    (lambda: key("Escape"), 900),
    (lambda: click('[data-act="ro-sel"][data-sel="s-pe"]'), 1200),
    (lambda: shot("16_subcategoria"), 300),
    (lambda: click('[data-act="ro-tab"][data-tab="list"]'), 900),
    (lambda: js("var s=document.getElementById('ro-search'); s.value='crimes'; s.dispatchEvent(new Event('input',{bubbles:true}));"), 900),
    (lambda: shot("17_topicos_busca"), 300),
    (lambda: click('[data-act="ro-remove"]'), 1000),
    (lambda: shot("18_remover_desfazer"), 300),
    (lambda: click(".toast-act"), 1200),
    (lambda: roleta_state("after remove and undo"), 300),
    (lambda: click('[data-act="ro-org"]'), 1000),
    (lambda: shot("19_organizar"), 300),
    (lambda: key("Escape"), 800),
    # a topic's cards: counts in the Tópicos list, then a topic found by the articles in its name
    (lambda: js("var s=document.getElementById('ro-search'); s.value=''; s.dispatchEvent(new Event('input',{bubbles:true}));"), 600),
    (lambda: click('[data-act="ro-sel"][data-sel="_all"]'), 1600),
    (lambda: shot("23_topicos_contagem"), 300),
    (lambda: js("PE.topic('t7')"), 1500),
    (lambda: shot("24_topico_cartoes"), 300),
    (lambda: click('[data-act="ro-study-topic"]'), 2200),
    # 0.10: first the time to read the topic's articles
    (lambda: report("reading view"), 200),
    (lambda: reading_state("reading start"), 200),
    (lambda: shot("24b_leitura"), 300),
    (lambda: key(" "), 1300),
    (lambda: reading_state("paused"), 200),
    (lambda: shot("24c_leitura_pausada"), 300),
    (lambda: click('[data-act="read-plus"]'), 500),
    (lambda: reading_state("paused, +5 min"), 200),
    (lambda: click('[data-act="read-minus"]'), 500),
    (lambda: click('[data-act="read-minus"]'), 500),
    (lambda: reading_state("paused, -10 min"), 200),
    (lambda: key(" "), 500),
    (lambda: js("PE.readingIn(400)"), 1500),
    (lambda: reading_state("time over"), 200),
    (lambda: shot("24d_leitura_fim"), 300),
    (lambda: click('[data-act="read-minus"]'), 500),
    (lambda: reading_state("time over, -5 min does nothing"), 200),
    (lambda: click('[data-act="read-plus"]'), 700),
    (lambda: reading_state("time over, +5 min runs again"), 200),
    (lambda: js("PE.readingIn(40000)"), 300),
    (lambda: click('[data-act="read-minus"]'), 500),
    (lambda: reading_state("40 s left, -5 min keeps the 40 s"), 200),
    (lambda: js("PE.readingIn(300)"), 1200),
    (lambda: key("enter"), 2200),
    (lambda: report("topic session"), 200),
    (lambda: temp_deck_state("during topic session"), 200),
    (topic_step, 1600),
    (topic_step, 1600),
    (topic_step, 1600),
    (lambda: shot("25_pegadinha"), 300),
    (lambda: key("p"), 700),
    (lambda: shot("26_motivo"), 300),
    (lambda: key(" "), 1600),
    *[(topic_step, 1000) for _ in range(18)],
    (lambda: report("after the topic's last card"), 200),
    (lambda: shot("26b_topico_fim"), 300),
    (lambda: temp_deck_state("after topic session"), 200),
    (lambda: click('.done [data-go="roleta"]'), 1800),
    (lambda: reasons_state("reasons saved"), 200),
    # two laws with an art. 33 in the deck: the topic asks which one
    (lambda: js("PE.topic('t5')"), 1500),
    (lambda: shot("27_lei_ambigua"), 300),
    (lambda: click('[data-act="tc-law"]'), 1500),
    (lambda: shot("28_lei_escolhida"), 300),
    (lambda: key("Escape"), 800),
    # a topic without articles: the tag with the same words is suggested
    (lambda: pick_cat("c-adm"), 1500),
    (lambda: js("PE.topic('a5')"), 1500),
    (lambda: shot("29_sugestao_etiqueta"), 300),
    (lambda: click('[data-act="tc-use"]'), 1500),
    (lambda: shot("30_etiqueta_ligada"), 300),
    (lambda: key("Escape"), 800),
    # caderno de erros
    (lambda: js("PE.go('erros')"), 2200),
    (lambda: shot("31_caderno"), 300),
    (lambda: click('[data-act="err-open"]'), 1600),
    (lambda: shot("32_caderno_aberto"), 300),
    (lambda: click('[data-act="err-days"][data-days="30"]'), 1800),
    (lambda: click('[data-act="err-redo"]'), 2200),
    (lambda: report("errors session"), 200),
    (lambda: shot("33_refazer_erros"), 300),
    (lambda: click('[data-act="end"]'), 2000),
    (lambda: report("after ending the errors session"), 200),
    (lambda: temp_deck_state("after errors session"), 200),
    (lambda: js("PE.go('roleta')"), 1800),
    # sounds rendered offline and measured
    (render_sounds, 2500),
    (lambda: report("sounds", "JSON.stringify(window.__sfx)"), 600),
    # dark theme
    (lambda: theme(True), 2200),
    (lambda: key(" "), 6200),
    (lambda: shot("20_roleta_escura"), 300),
    (lambda: key("Escape"), 800),
    (lambda: shot("20b_roleta_escura_parada"), 300),
    (lambda: js("PE.go('home')"), 1800),
    (lambda: shot("21_hoje_escuro"), 300),
    (lambda: js("var m=document.getElementById('main'); m.scrollTop = m.scrollHeight;"), 500),
    (lambda: shot("21b_hoje_roleta_escuro"), 300),
    (lambda: js("PE.go('erros')"), 1800),
    (lambda: shot("21c_caderno_escuro"), 300),
    (lambda: theme(False), 2000),
    (lambda: click('[data-go="ajustes"]'), 1600),
    (lambda: shot("22a_ajustes_meta_leitura"), 300),
    (lambda: js("window.scrollTo(0,0); var m=document.getElementById('main'); m.scrollTop = m.scrollHeight;"), 600),
    (lambda: shot("22_ajustes_sons"), 300),
    (lambda: js("document.querySelector('.mobile-status').scrollIntoView({block: 'center'})"), 500),
    (lambda: shot("22b_ajustes_celular"), 300),
    (lambda: click('[data-act="mobile-off"]'), 1500),
    (lambda: phone_state("phone block off"), 300),
    (lambda: js("document.querySelector('.mobile-status').scrollIntoView({block: 'center'})"), 500),
    (lambda: shot("22c_celular_desligado"), 300),
    # 0.5: Estudar on a drawn topic makes its deck; then rename and delete on the matéria page
    (lambda: js("PE.go('roleta')"), 1800),
    (lambda: pick_cat("c-penal"), 1200),
    (lambda: click('[data-act="ro-sel"][data-sel="_all"]'), 1200),
    (lambda: key(" "), 6400),
    (lambda: shot("34_sorteado"), 300),
    (lambda: click('[data-act="ro-accept"]'), 1600),
    (lambda: shot("35_baralho_criado"), 300),
    (lambda: deck_state("after Estudar"), 300),
    (open_last_topic, 1600),
    (lambda: shot("36_topico_com_baralho"), 300),
    (lambda: key("Escape"), 800),
    (lambda: js("PE.go('materias')"), 1600),
    (lambda: open_row("Direito Penal"), 1800),
    (show_decks, 600),
    (lambda: shot("37_materia_baralhos"), 300),
    (lambda: click_last('.decks-grid [data-act="deck-rename"]'), 900),
    (lambda: set_name("Furto, roubo e extorsão"), 300),
    (lambda: shot("38_renomear"), 300),
    (enter_name, 1600),
    (show_decks, 600),
    (lambda: shot("39_renomeado"), 300),
    (lambda: deck_state("after renaming the topic deck"), 300),
    # a name already in use: the dialog stays open with the message
    (lambda: click('.actions [data-act="deck-rename"]'), 900),
    (lambda: set_name("Direito Civil"), 300),
    (enter_name, 1200),
    (lambda: shot("40_nome_repetido"), 300),
    (lambda: report("dialog still open", "JSON.stringify({open: !!document.getElementById('ask-name')})"), 300),
    (lambda: key("Escape"), 800),
    # delete the topic's deck, then Desfazer
    (lambda: click_last('.decks-grid [data-act="deck-delete"]'), 900),
    (lambda: shot("41_excluir_confirma"), 300),
    (lambda: click('[data-act="ask-ok"]'), 1800),
    (lambda: shot("42_excluido_desfazer"), 300),
    (lambda: deck_state("after deleting the topic deck"), 300),
    (lambda: click(".toast-act"), 1800),
    (lambda: deck_state("after Desfazer"), 300),
    (show_decks, 600),
    (lambda: shot("43_desfeito"), 300),
    # rename the matéria itself: the Roleta keeps its link to the deck
    (lambda: click('.actions [data-act="deck-rename"]'), 900),
    (lambda: set_name("Direito Penal (CP)"), 300),
    (enter_name, 1800),
    (lambda: roleta_state("after renaming the matéria"), 300),
    # delete the matéria, then Desfazer
    (lambda: js("var m=document.getElementById('main'); m.scrollTop = m.scrollHeight;"), 500),
    (lambda: shot("44_rodape_excluir"), 300),
    (lambda: click('.page-foot [data-act="deck-delete"]'), 900),
    (lambda: shot("45_excluir_materia"), 300),
    (lambda: click('[data-act="ask-ok"]'), 2000),
    (lambda: shot("46_materias_sem_penal"), 300),
    (lambda: deck_state("after deleting the matéria"), 300),
    (lambda: click(".toast-act"), 2000),
    (lambda: shot("47_materia_de_volta"), 300),
    (lambda: deck_state("after Desfazer"), 300),
    (lambda: roleta_state("Roleta link after Desfazer"), 300),
    (lambda: open_row("Direito Penal (CP)"), 1800),
    (lambda: theme(True), 2200),
    (show_decks, 600),
    (lambda: shot("48_materia_escura"), 300),
    (lambda: theme(False), 1500),
    # 0.6: shortcuts, folding, moving decks, the Lixeira, Ctrl+Z in the Roleta, the way back from Anki
    (lambda: js("PE.go('home')"), 1600),
    (lambda: key("?"), 900),
    (lambda: shot("49_atalhos"), 300),
    (lambda: key("Escape"), 600),
    (lambda: click('[data-act="fold"][data-key="h.roleta"]'), 700),
    (lambda: js("var m=document.getElementById('main'); m.scrollTop = m.scrollHeight;"), 400),
    (lambda: shot("50_hoje_roleta_dobrada"), 300),
    (lambda: js("PE.go('materias')"), 1500),
    (lambda: open_row("Direito Penal (CP)"), 1800),
    (lambda: click('[data-act="fold"][data-key="m.cartoes"]'), 500),
    (lambda: click('[data-act="fold"][data-key="m.temas"]'), 500),
    (lambda: click(".decks-grid .tree-btn"), 600),
    (show_decks, 500),
    (lambda: shot("51_materia_dobrada"), 300),
    (lambda: click(".decks-grid .tree-btn"), 600),
    # drag the topic deck onto the section title: it goes right under the matéria
    (lambda: drag(".decks-grid tr.deck-row:last-child", ".drop-head"), 1800),
    (show_decks, 500),
    (lambda: shot("52_arrastado"), 300),
    (lambda: deck_state("after dragging the topic deck"), 300),
    (lambda: click(".toast-act"), 1600),
    (lambda: deck_state("after Desfazer of the drag"), 300),
    # Mover para... into another matéria, then Ctrl+Z
    (show_decks, 400),
    (lambda: click_last('.decks-grid [data-act="deck-move"]'), 900),
    (lambda: js("(function(){var s=document.getElementById('mv-target'); for (var i=0;i<s.options.length;i++) if (s.options[i].text==='Processo Penal') s.value=s.options[i].value;})()"), 300),
    (lambda: shot("53_mover"), 300),
    (lambda: click('[data-act="mv-ok"]'), 1800),
    (lambda: deck_state("after Mover to Processo Penal"), 300),
    (lambda: key("z", ctrlKey=True), 1800),
    (lambda: deck_state("after Ctrl+Z"), 300),
    # delete the topic deck, find it in the Lixeira, restore it
    (show_decks, 400),
    (lambda: click_last('.decks-grid [data-act="deck-delete"]'), 900),
    (lambda: click('[data-act="ask-ok"]'), 1800),
    (lambda: deck_state("after deleting the topic deck"), 300),
    (lambda: click('[data-go="lixeira"]'), 1600),
    (lambda: shot("54_lixeira"), 300),
    (lambda: click('.trash-item [data-act="trash-restore"]'), 2200),
    (lambda: shot("55_restaurado"), 300),
    (lambda: deck_state("after restoring from the Lixeira"), 300),
    # Roleta: topics grouped by subcategoria, a group folded, two removals taken back with Ctrl+Z
    (lambda: js("PE.go('roleta')"), 1800),
    (lambda: pick_cat("c-penal"), 1200),
    (lambda: click('[data-act="ro-sel"][data-sel="_all"]'), 1000),
    (lambda: click('[data-act="ro-tab"][data-tab="list"]'), 900),
    (lambda: click(".ro-list .ro-group"), 700),
    (lambda: shot("56_topicos_grupos"), 300),
    (lambda: click(".ro-list .ro-group"), 700),
    (lambda: click('.ro-list [data-act="ro-remove"]'), 900),
    (lambda: click('.ro-list [data-act="ro-remove"]'), 900),
    (lambda: roleta_state("after two removals"), 300),
    (lambda: key("z", ctrlKey=True), 1000),
    (lambda: key("z", ctrlKey=True), 1000),
    (lambda: roleta_state("after Ctrl+Z twice"), 300),
    (lambda: js("PE.topic('t8')"), 1500),
    (lambda: shot("57_topico_criar_baralho"), 300),
    (lambda: click('[data-act="tc-make-deck"]'), 1800),
    (lambda: shot("58_topico_baralho_criado"), 300),
    (lambda: key("Escape"), 700),
    # Anki's own screen has a Painel de Estudos button; it brings the panel back
    (lambda: click('[data-open="anki"]'), 1500),
    (lambda: shot("59_anki_com_botao"), 300),
    (lambda: mw.toolbar.web.eval("var a=document.getElementById('painel-estudos'); if (a) a.click();"), 1800),
    (lambda: widgets_state("after the top bar button"), 300),
    (lambda: shot("60_painel_de_volta"), 300),
    # 0.7: the phone block from 0.6 is offered as Atualizar, which also covers the cloze note type
    (lambda: mw.painel_estudos.api.mobile_enable(), 300),
    (old_phone_block, 300),
    (lambda: phone_state("phone block as in 0.6"), 300),
    (lambda: click('[data-go="ajustes"]'), 1600),
    (lambda: js("document.querySelector('.mobile-status').scrollIntoView({block: 'center'})"), 500),
    (lambda: shot("61_celular_atualizar"), 300),
    (lambda: click('[data-act="mobile-on"]'), 900),
    (lambda: shot("61b_celular_atualizar_pergunta"), 300),
    (lambda: click('[data-act="ask-ok"]'), 1600),
    (lambda: phone_state("phone block updated"), 300),
    (lambda: js("document.querySelector('.mobile-status').scrollIntoView({block: 'center'})"), 500),
    (lambda: shot("61c_celular_atualizado"), 300),
    # 0.8: the matéria of the day; the default schedule starts with Constitucional, a deck the test
    # profile doesn't have, so Ajustes changes that day to Direito Penal
    (lambda: js("PE.go('home')"), 1800),
    (lambda: agenda_state("default schedule"), 300),
    (lambda: shot("62_hoje_materia_do_dia"), 300),
    (lambda: js("var t=document.querySelector('.agenda'); if (t) t.scrollIntoView({block: 'center'});"), 600),
    (lambda: shot("62b_hoje_cronograma"), 300),
    (lambda: click('[data-go="ajustes"]'), 1600),
    (lambda: js("document.getElementById('cronograma').scrollIntoView({block: 'start'});"), 500),
    (set_today_to_penal, 300),
    (lambda: shot("62c_ajustes_cronograma"), 300),
    (lambda: click('[data-act="agenda-save"]'), 1600),
    (lambda: js("PE.go('home')"), 1800),
    (lambda: agenda_state("after saving with Direito Penal today"), 300),
    (lambda: shot("62d_hoje_penal"), 300),
    (ui_file, 300),
    (lambda: mw.close(), 0),
]


def widgets_state(label):
    shell = mw.painel_estudos
    log(
        f"{label}: active={shell.active} panel={shell.web.isVisible()} {shell.web.width()}x{shell.web.height()}"
        f" anki_web={mw.web.isVisible()} toolbar={mw.toolbarWeb.isVisible()} menubar={mw.form.menubar.isVisible()}"
        f" state={mw.state} layout={[type(mw.mainLayout.itemAt(i).widget()).__name__ for i in range(mw.mainLayout.count())]}"
    )


def tools_action(text):
    for action in mw.form.menuTools.actions():
        if action.text().replace("&", "") == text:
            action.trigger()
            return
    log(f"no action {text!r} in Ferramentas: {[a.text() for a in mw.form.menuTools.actions()]}")


# PAINEL_SCENARIO=back: only going to Anki's own screen and back, several ways
BACK = [
    (lambda: widgets_state("panel at start"), 300),
    (lambda: shot("b1_painel"), 300),
    (lambda: click('[data-open="anki"]'), 1500),
    (lambda: widgets_state("after Usar a interface do Anki"), 300),
    (lambda: shot("b2_anki"), 300),
    (lambda: tools_action("Abrir o Painel de Estudos"), 1800),
    (lambda: widgets_state("after Ferramentas, Abrir o Painel"), 300),
    (lambda: shot("b3_painel_de_novo"), 300),
    # again, now opening a deck in Anki before coming back
    (lambda: click('[data-open="anki"]'), 1500),
    (lambda: mw.col.decks.select(mw.col.decks.id_for_name("Direito Civil")), 200),
    (lambda: mw.moveToState("overview"), 1500),
    (lambda: widgets_state("Anki on a deck's overview"), 300),
    (lambda: shot("b4_anki_baralho"), 300),
    (lambda: tools_action("Abrir o Painel de Estudos"), 1800),
    (lambda: widgets_state("back from the overview"), 300),
    (lambda: shot("b5_painel_de_novo"), 300),
    (lambda: mw.close(), 0),
]
if os.environ.get("PAINEL_SCENARIO") == "back":
    STEPS = BACK


# PAINEL_SCENARIO=ordem: a matéria studied in order (0.11), from the import to the last topic
PT_BLOCK = json.dumps(
    {
        "Língua Portuguesa": {
            "Fonética": ["Fonética e fonologia", "Ortografia oficial", "Acentuação"],
            "Morfologia": ["Estrutura e formação de palavras", "Substantivo"],
            "Sintaxe": ["Termos essenciais da oração", "Sintaxe de concordância"],
        }
    },
    ensure_ascii=False,
)
PT_HEAD = "<b>Língua Portuguesa – {}</b><br>Questão de treino<br><br>"
# question cards as the questoes-concurso skill writes them for Português: the gabarito first,
# then the rule, then each alternative
PT_CARDS = {
    # the deck the panel made for the current topic (Ler e estudar)
    "Língua Portuguesa::Fonética::Fonética e fonologia": [
        (
            PT_HEAD.format("Fonética e fonologia") + "Assinale a alternativa em que a palavra tem mais letras do que fonemas.<br><br>A) pato<br>B) chuva<br>C) táxi<br>D) mesa<br>E) fixo",
            "<b>Gabarito: B</b><br><br><b>A regra:</b> letra é o sinal escrito e fonema é o som. No dígrafo, duas letras valem um som só (ch, lh, nh, rr, ss), e a palavra fica com mais letras do que fonemas. Já o x de táxi vale dois sons, e a palavra fica com mais fonemas do que letras.<br><br><b>Cada alternativa:</b><br><br><b>A)</b> pato: 04 (quatro) letras e 04 (quatro) fonemas.<br><br><b>B)</b> chuva: 05 (cinco) letras e 04 (quatro) fonemas, porque <b>ch</b> é dígrafo.<br><br><b>C)</b> táxi: 04 (quatro) letras e 05 (cinco) fonemas.<br><br><b>D)</b> mesa: 04 (quatro) letras e 04 (quatro) fonemas.<br><br><b>E)</b> fixo: 04 (quatro) letras e 05 (cinco) fonemas.",
        ),
        (
            PT_HEAD.format("Fonética e fonologia") + "Assinale a alternativa em que há hiato.<br><br>A) pai<br>B) saúde<br>C) água<br>D) quase<br>E) muito",
            "<b>Gabarito: B</b><br><br><b>A regra:</b> hiato é o encontro de duas vogais que ficam em sílabas diferentes. No ditongo, vogal e semivogal ficam na mesma sílaba.<br><br><b>Cada alternativa:</b><br><br><b>A)</b> pai: ditongo.<br><br><b>B)</b> sa-ú-de: <b>hiato</b>, com as vogais em sílabas separadas.<br><br><b>C)</b> á-gua: ditongo.<br><br><b>D)</b> qua-se: ditongo.<br><br><b>E)</b> mui-to: ditongo.",
        ),
    ],
    # a deck that only a card file imported with the deck column made: the panel finds it by its path
    "Língua Portuguesa::Fonética::Ortografia oficial": [
        (
            PT_HEAD.format("Ortografia oficial") + "Assinale a alternativa com a grafia correta.<br><br>A) excessão<br>B) exceção<br>C) esceção<br>D) excesão",
            "<b>Gabarito: B</b><br><br><b>A regra:</b> exceção se escreve com xc e ç. Excesso, da mesma família de exceder, é que leva ss.<br><br><b>Cada alternativa:</b><br><br><b>A)</b> excessão: mistura exceção com excesso.<br><br><b>B)</b> <b>exceção</b>: a forma correta.<br><br><b>C)</b> esceção: troca o x por s.<br><br><b>D)</b> excesão: troca o ç por s.",
        ),
    ],
}


def paste_block():
    js(f"document.getElementById('ro-paste').value = {json.dumps(PT_BLOCK)}")


def pick_cat_named(name):
    js(
        "(function(){var s=document.querySelector('[data-ro-cat]');"
        f" var o=[].slice.call(s.options).filter(function(x){{return x.text==={json.dumps(name)};}})[0];"
        f" if(!o) return console.log('demo: no matéria ' + {json.dumps(name)});"
        " s.value=o.value; s.dispatchEvent(new Event('change',{bubbles:true}));})()"
    )


WHEEL_OR_ORDER = "JSON.stringify({order: PE.order(), wheel: !!document.getElementById('ro-wheel'), tabs: !!document.querySelector('.ro-sheet .tabs')})"


def today_is_portuguese():
    """Writes Língua Portuguesa into today's box of the schedule (on a Sunday there is no box)."""
    from painel_estudos import agenda

    api = mw.painel_estudos.api
    plan = api._data()["agenda"]
    i = agenda.slot(plan, api._study_day())
    if i is None:
        log("schedule: Sunday, no matéria of the day")
        return
    days = list(plan["days"])
    days[i] = "Língua Portuguesa"
    api.agenda_save(plan["start"], days)
    log(f"schedule: day {i} is Língua Portuguesa")


def add_portuguese_cards():
    col = mw.col
    basic = col.models.by_name("Básico") or col.models.by_name("Basic")
    made = {}
    for deck, items in PT_CARDS.items():
        did = col.decks.id(deck)  # made when missing, as Anki's import does
        for front, back in items:
            note = col.new_note(basic)
            note.fields[0], note.fields[1] = front, back
            note.tags = ["lingua_portuguesa::fonetica", "banca::treino"]
            col.add_note(note, did)
        made[deck] = len(items)
    log(f"cards added as an import would: {made}")
    js("PE.event({type: 'changed'})")


def order_state(label):
    report(label + " (page)", "JSON.stringify(PE.order())")
    api = mw.painel_estudos.api
    data = api._data()
    cat = next((c for c in data["roleta"]["cats"] if c["name"] == "Língua Portuguesa"), None)
    if not cat:
        log(f"{label}: no Língua Portuguesa in the Roleta")
        return
    topics = [(t["t"], bool(t["seen"]), t.get("times"), bool(t.get("deck"))) for s in cat["subs"] for t in s["topics"]]
    decks = sorted(d.name for d in mw.col.decks.all_names_and_ids(include_filtered=False) if d.name.startswith("Língua Portuguesa"))
    counts = api.roleta_card_counts(cat["id"])["counts"] if cat.get("deck") else {}
    by_name = {t["t"]: counts[t["id"]]["n"] for s in cat["subs"] for t in s["topics"] if t["id"] in counts}
    today = api.home()["agenda"]["today"] or {}
    log(
        f"{label}: ordered={cat.get('ordered')} deck={bool(cat.get('deck'))} topics={topics} decks={decks} cards={by_name}"
        f" today={today.get('name')} did={bool(today.get('did'))} order={today.get('order')}"
    )


ORDEM = [
    (lambda: js("window.addEventListener('error', function(e){ console.error('STACK ' + (e.error && e.error.stack)); });"), 100),
    (today_is_portuguese, 300),
    # the block of the exportar-roleta skill comes in with a draw, as any matéria
    (lambda: js("PE.go('roleta')"), 1800),
    (lambda: click('[data-act="ro-import"]'), 900),
    (paste_block, 300),
    (lambda: click('[data-act="ro-do-import"]'), 1500),
    (lambda: click('[data-act="ro-tab"][data-tab="list"]'), 900),
    (lambda: shot("o01_importada_com_sorteio"), 300),
    (lambda: click('[data-act="ro-mode"][data-on="1"]'), 1200),
    (lambda: order_state("order turned on"), 300),
    (lambda: shot("o02_em_ordem"), 300),
    # another matéria keeps its wheel, and coming back shows the order again
    (lambda: pick_cat_named("Direito Civil"), 1300),
    (lambda: report("a matéria with a draw", WHEEL_OR_ORDER), 300),
    (lambda: pick_cat_named("Língua Portuguesa"), 1300),
    (lambda: report("back to the matéria in order", WHEEL_OR_ORDER), 300),
    (lambda: key(" "), 2200),  # nothing to spin: Space is Ler e estudar on the current topic
    (lambda: report("after Space on a matéria in order"), 200),
    (lambda: reading_state("reading, no cards yet"), 200),
    (lambda: shot("o03_leitura_sem_cartoes"), 300),
    (lambda: order_state("decks made by Ler e estudar"), 300),
    (lambda: js("PE.readingIn(300)"), 1200),
    (lambda: reading_state("time over, no cards"), 200),
    (lambda: shot("o04_leitura_fim"), 300),
    (lambda: key("enter"), 1800),
    (lambda: report("back from the reading"), 200),
    # Hoje: the matéria of the day brings its current topic
    (lambda: js("PE.go('home')"), 1800),
    (lambda: shot("o05_hoje"), 300),
    (lambda: js("var m=document.getElementById('main'); m.scrollTop = m.scrollHeight;"), 500),
    (lambda: shot("o05b_hoje_roleta"), 300),
    # the cards arrive with the Roleta open: two in the topic's deck, one in a deck that only the
    # import made. The page reads the counts again by itself.
    (lambda: js("PE.go('roleta')"), 1800),
    (add_portuguese_cards, 1500),
    (lambda: order_state("cards imported"), 300),
    (lambda: report("cards on the page", "JSON.stringify({now: document.querySelector('.order-cards').textContent, pills: [].map.call(document.querySelectorAll('.ro-list .ro-cards'), function(p){return p.textContent;})})"), 300),
    (lambda: shot("o06_cartoes_no_topico"), 300),
    (lambda: click('[data-act="order-study"]'), 2200),
    (lambda: reading_state("reading with cards"), 200),
    (lambda: shot("o07_leitura_com_cartoes"), 300),
    (lambda: key("enter"), 2200),
    (lambda: report("topic session"), 200),
    (lambda: shot("o08_questao"), 300),
    (lambda: answer(False), 1600),
    (lambda: shot("o09_questao_errada"), 300),
    (lambda: key(" "), 1600),
    *[(topic_step, 1200) for _ in range(8)],
    (lambda: report("after the topic's cards"), 200),
    (lambda: shot("o10_fim_dos_cartoes"), 300),
    (lambda: click('.done [data-go="roleta"]'), 1800),
    # Concluir tópico, Ctrl+Z, and again
    (lambda: click('[data-act="order-done"]'), 1300),
    (lambda: order_state("first topic finished"), 300),
    (lambda: shot("o11_concluido"), 300),
    (lambda: key("z", ctrlKey=True), 1300),
    (lambda: order_state("after Ctrl+Z"), 300),
    (lambda: click('[data-act="order-done"]'), 1300),
    (lambda: click('.order-now [data-act="ro-detail"]'), 1000),
    (lambda: type_note("Parei na seção 2.3, emprego do hífen"), 900),
    (lambda: shot("o12_anotacao"), 300),
    (lambda: key("Escape"), 1000),
    (lambda: shot("o13_onde_parei"), 300),
    (lambda: js("PE.go('home')"), 1800),
    (lambda: shot("o14_hoje_com_baralho"), 300),
    # Ler e estudar o tópico from the Hoje page: the reading, and Esc comes back to Hoje
    (lambda: click('.day-matter [data-act="order-study"]'), 2200),
    (lambda: reading_state("reading opened from Hoje"), 200),
    (lambda: key("Escape"), 1500),
    (lambda: report("back from the reading opened from Hoje"), 300),
    (lambda: click('.day-matter [data-act="ro-open"]'), 1800),
    (lambda: report("Abrir a ordem, from Hoje", "JSON.stringify({view: PE.state().view, order: PE.order()})"), 300),
    (lambda: js("PE.go('materias')"), 1500),
    (lambda: shot("o15_materias"), 300),
    (lambda: open_row("Língua Portuguesa"), 1800),
    (lambda: js("var m=document.getElementById('main'); m.scrollTop = m.scrollHeight;"), 500),
    (lambda: shot("o16_materia"), 300),
    (lambda: theme(True), 2000),
    (lambda: js("PE.go('roleta')"), 1800),
    (lambda: shot("o17_em_ordem_escuro"), 300),
    (lambda: theme(False), 1500),
    # a topic marked in the list, out of order: the place stays at the first one pending
    (lambda: click_last('.ro-list [data-act="ro-toggle"]'), 1000),
    (lambda: order_state("last topic marked in the list"), 300),
    *[(lambda: click('[data-act="order-done"]'), 800) for _ in range(5)],
    (lambda: order_state("every topic finished"), 300),
    (lambda: shot("o18_ordem_concluida"), 300),
    (lambda: click('.order-now [data-act="ro-reset"]'), 900),
    (lambda: shot("o19_recomecar"), 300),
    (lambda: click('[data-act="ask-ok"]'), 1300),
    (lambda: order_state("after Recomeçar"), 300),
    # back to the draw: the wheel returns
    (lambda: click('[data-act="ro-mode"]:not([data-on])'), 1500),
    (lambda: report("back to the draw", WHEEL_OR_ORDER), 300),
    (lambda: shot("o20_de_volta_ao_sorteio"), 300),
    (lambda: key(" "), 6200),
    (lambda: shot("o21_sorteio_gira"), 300),
    (lambda: mw.close(), 0),
]
if os.environ.get("PAINEL_SCENARIO") == "ordem":
    STEPS = ORDEM


def run(i=0):
    if i >= len(STEPS):
        return
    step, wait = STEPS[i]
    try:
        step()
    except Exception as err:  # keep going, but say what failed
        log(f"step {i} failed: {err!r}")
    QTimer.singleShot(wait, lambda: run(i + 1))


def start():
    if not SHOTS:
        return
    mw.move(0, 0)
    mw.resize(1280, 800)
    QTimer.singleShot(4000, run)


gui_hooks.profile_did_open.append(start)
