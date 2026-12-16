"""Card formats, using the examples from the anki-lei-seca and questoes-concurso skills."""

import importlib.util
import sys
from pathlib import Path

# Loaded by path: importing the package would start the add-on, which needs a running Anki.
_spec = importlib.util.spec_from_file_location("cards", Path(__file__).parents[1] / "painel_estudos" / "cards.py")
cards = importlib.util.module_from_spec(_spec)
sys.modules["cards"] = cards
_spec.loader.exec_module(cards)

STYLE = "<style>.card { font-family: arial; font-size: 20px; text-align: center; }</style>"


def render(front: str, back: str) -> tuple[str, str]:
    """What Anki's Basic note type renders: the question, and FrontSide + <hr id=answer> + back."""
    return STYLE + front, STYLE + front + "\n\n<hr id=answer>\n\n" + back


CE_CERTO_FRONT = (
    "[Art. 155, caput] Quem subtrai coisa alheia móvel para si ou para outrem comete furto simples, "
    "punido com reclusão de 01 (um) a 04 (quatro) anos e multa.<br><br>( ) Certo &nbsp;&nbsp;&nbsp; ( ) Errado"
)
CE_CERTO_BACK = (
    "<b>✅ CERTO</b><br><br>É a regra do <b>furto simples</b>: pegar algo de outra pessoa sem violência nem ameaça."
    "<br><br>📎 Art. 155, caput, CP — <i>\"Subtrair, para si ou para outrem, coisa alheia móvel\"</i>"
)
CE_ERRADO_FRONT = (
    "[Art. 155, §1º] Se o furto é praticado durante o repouso noturno, a pena aumenta-se de metade."
    "<br><br>( ) Certo &nbsp;&nbsp;&nbsp; ( ) Errado"
)
CE_ERRADO_BACK = "<b>❌ ERRADO</b><br><br>🔁 metade → <b>1/3 (um terço)</b><br><br>O aumento é de 1/3 (um terço)."

MC_FRONT = (
    "<b>Direito Administrativo — Improbidade Administrativa</b><br>FUNDATEC — 2026 — Prefeitura de Pontão/RS — "
    "Técnico de Enfermagem<br><br>Giba, servidor público do Município de Pontão/RS, revelou propositalmente um fato "
    "de que teve ciência em razão das suas atribuições e que deveria permanecer em segredo. É correto afirmar que ele "
    "cometeu um ato de improbidade administrativa<br><br>"
    "A) decorrente de concessão ou aplicação indevida de benefício financeiro ou tributário.<br>"
    "B) que atenta contra os princípios da administração pública.<br>"
    "C) que causa prejuízo ao erário.<br>"
    "D) que importa enriquecimento ilícito."
)
MC_BACK = (
    "<b>Gabarito: B</b><br><br>A conduta de Giba configura ato que <b>atenta contra os princípios</b> (art. 11)."
    "<br><br><b>Por que as outras estão erradas:</b><br><br><b>A)</b> Nada a ver com revelação de segredo."
)


def test_certo_errado_certo():
    p = cards.parse(*render(CE_CERTO_FRONT, CE_CERTO_BACK))
    assert p.mode == "ce"
    assert p.correct == "CERTO"
    assert "( ) Certo" not in p.front
    assert p.front.startswith("[Art. 155, caput]")
    assert p.back.startswith("<b>✅ CERTO</b>")
    assert ".card" in p.css
    assert p.check("certo") and not p.check("ERRADO")


def test_certo_errado_errado():
    p = cards.parse(*render(CE_ERRADO_FRONT, CE_ERRADO_BACK))
    assert p.mode == "ce"
    assert p.correct == "ERRADO"
    assert p.front.endswith("aumenta-se de metade.")


def test_multiple_choice():
    p = cards.parse(*render(MC_FRONT, MC_BACK))
    assert p.mode == "mc"
    assert p.correct == "B"
    assert [letter for letter, _ in p.options] == ["A", "B", "C", "D"]
    assert p.options[1][1] == "que atenta contra os princípios da administração pública."
    assert p.front.startswith("<b>Direito Administrativo")
    assert p.front.endswith("improbidade administrativa")
    assert "A) decorrente" not in p.front
    assert p.back.startswith("<b>Gabarito: B</b>")
    assert p.check("b") and not p.check("A")


def test_multiple_choice_with_divs_and_five_options():
    front = (
        "<div>Assinale a alternativa correta.</div><div>A) um</div><div>B) dois</div>"
        "<div>C) três</div><div>D) quatro</div><div>E) cinco</div>"
    )
    p = cards.parse(*render(front, "<b>Gabarito: E</b><br>porque sim"))
    assert p.mode == "mc"
    assert p.correct == "E"
    assert [letter for letter, _ in p.options] == list("ABCDE")
    assert "Assinale" in p.front


def test_alternative_lines_inside_the_question_stay_in_the_stem():
    front = (
        "Considere:<br>A) primeira assertiva do enunciado<br>Agora responda.<br><br>"
        "A) só a primeira<br>B) só a segunda<br>C) ambas"
    )
    p = cards.parse(*render(front, "Gabarito: C"))
    assert p.mode == "mc"
    assert [letter for letter, _ in p.options] == ["A", "B", "C"]
    assert "primeira assertiva" in p.front and "Agora responda." in p.front


def test_cespe_question_with_gabarito_certo():
    front = "<b>Direito Penal</b><br>CESPE — 2024<br><br>Julgue o item: o furto de uso não é crime."
    p = cards.parse(*render(front, "<b>Gabarito: Certo</b><br><br>Explicação."))
    assert p.mode == "ce"
    assert p.correct == "CERTO"


def test_gabarito_letter_is_not_read_from_words():
    # "Errado" must not be read as the letter E. Alternatives plus a Certo/Errado gabarito is
    # inconsistent, so the card falls back to the normal flow.
    p = cards.parse(*render("Pergunta?<br>A) x<br>B) y", "Gabarito: Errado é a palavra"))
    assert p.mode == "basic"
    assert p.correct is None


# Língua Portuguesa, as the questoes-concurso skill writes it: the gabarito first, the label of a
# commentary without the book on the next line, then the rule and each alternative.
PT_FRONT = (
    "<b>Língua Portuguesa – Acentuação</b><br>"
    "Questão inventada para o exemplo<br>"
    "<br>"
    "Assinale a alternativa em que todas as palavras são acentuadas pela mesma regra.<br>"
    "<br>"
    "A) café, você, sofá<br>"
    "B) lápis, táxi, saúde<br>"
    "C) médico, pássaro, herói<br>"
    "D) país, baú, armazém<br>"
    "E) fácil, útil, também"
)
PT_BACK = (
    "<b>Gabarito: A</b><br>"
    "[Complemento doutrinário]<br>"
    "<br>"
    "<b>A regra:</b> o acento depende de qual é a <b>sílaba tônica</b> (a mais forte) e de como a palavra termina. "
    "<b>Oxítona</b> (tônica na última sílaba) leva acento quando termina em a, e, o, em ou ens, com ou sem s no "
    "fim: sofá, café, cipó, também. <b>Paroxítona</b> (tônica na penúltima) leva acento conforme a terminação, por "
    "exemplo em l, i ou is: fácil, táxi, lápis. <b>Proparoxítona</b> (tônica na antepenúltima) leva acento sempre: "
    "médico. Há ainda duas regras à parte: a do <b>hiato</b> (i ou u tônico, sozinho na sílaba ou com s, depois de "
    "vogal: saúde, país, baú) e a dos ditongos abertos éi, éu e ói em oxítonas e monossílabos (herói, céu).<br>"
    "<br>"
    "<b>Cada alternativa:</b><br>"
    "<br>"
    "<b>A)</b> café, você e sofá são oxítonas terminadas em e ou a. As três seguem a mesma regra.<br>"
    "<br>"
    "<b>B)</b> lápis e táxi são paroxítonas terminadas em is e i. Saúde segue a regra do hiato.<br>"
    "<br>"
    "<b>C)</b> médico e pássaro são proparoxítonas. Herói segue a regra do ditongo aberto.<br>"
    "<br>"
    "<b>D)</b> país e baú seguem a regra do hiato. Armazém é oxítona terminada em em.<br>"
    "<br>"
    "<b>E)</b> fácil e útil são paroxítonas terminadas em l. Também é oxítona terminada em em."
)


def test_portuguese_question_with_the_rule_after_the_gabarito():
    p = cards.parse(*render(PT_FRONT, PT_BACK))
    assert p.mode == "mc"
    assert p.correct == "A"
    assert [letter for letter, _ in p.options] == ["A", "B", "C", "D", "E"]
    assert p.options[0][1] == "café, você, sofá"
    assert p.front.endswith("são acentuadas pela mesma regra.")
    assert "[Complemento doutrinário]" in p.back and "<b>A regra:</b>" in p.back


def test_the_label_of_a_commentary_without_the_book_comes_after_the_gabarito():
    front = "<b>Língua Portuguesa – Acentuação</b><br>Questão de treino<br><br>A palavra saúde é acentuada pela regra do hiato.<br><br>( ) Certo     ( ) Errado"
    p = cards.parse(*render(front, "<b>Gabarito: CERTO</b><br>[Complemento doutrinário]<br><br><b>A regra:</b> i ou u tônico."))
    assert p.mode == "ce" and p.correct == "CERTO"
    # before the gabarito, the label would hide it: the card would be studied as a normal one
    hidden = cards.parse(*render(front, "[Complemento doutrinário]<br><b>Gabarito: CERTO</b><br><br><b>A regra:</b> i ou u tônico."))
    assert hidden.mode == "basic"


def test_normal_card():
    p = cards.parse(*render("Qual é o prazo prescricional geral?", "10 anos (art. 205 do CC)"))
    assert p.mode == "basic"
    assert p.correct is None
    assert "<hr id=answer>" in p.answer_full
    assert p.back == "10 anos (art. 205 do CC)"


def test_audio_markers_and_type_fields_are_removed():
    q = STYLE + "Ouça [anki:play:q:0] e digite [[type:Back]]"
    p = cards.parse(q, q + "<hr id=answer>resposta")
    assert "[anki:play" not in p.front and "[[type:" not in p.front


def test_trap_of_errado_items():
    q, a = render(CE_ERRADO_FRONT, CE_ERRADO_BACK)
    parsed = cards.parse(q, a)
    assert parsed.trap == ("metade", "1/3 (um terço)")
    q, a = render(CE_CERTO_FRONT, CE_CERTO_BACK)
    assert cards.parse(q, a).trap is None
    assert cards.trap_of("🔁 15 (quinze) dias → <b>05 (cinco) dias</b><br><br>Com o réu preso") == ("15 (quinze) dias", "05 (cinco) dias")
    assert cards.trap_of("sem linha de correção") is None


def test_gabarito_of_back():
    assert cards.gabarito_of(CE_ERRADO_BACK) == "ERRADO"
    assert cards.gabarito_of(CE_CERTO_BACK) == "CERTO"
    assert cards.gabarito_of("<b>Gabarito: B</b><br><br>A conduta...") == "B"
    assert cards.gabarito_of("10 anos (art. 205 do CC)") is None
