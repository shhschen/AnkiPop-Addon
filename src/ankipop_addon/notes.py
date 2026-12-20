"""Turning a Merriam-Webster entry into a note in the collection.

The card HTML is the same as AnkiPop's, so a word caught by this add-on and
one caught by the standalone tool produce identical cards. What is different
is everything below that: this writes through Anki's own collection API
instead of AnkiConnect, which means no second add-on to install, undo that
works, and media handled by Anki rather than by a base64 round trip.
"""

import html
import json
import os
import re

from . import dictionary

# The note type ships with the add-on, so a new user does not have to go
# and fetch one from somewhere else before the first card will save.
NOTETYPE_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                            "notetype")
CARD_NAME = "MW_WOTD Basic"

PLAY_SVG = (
    '<svg width="14" height="14" viewBox="0 0 24 24" fill="none" '
    'stroke="currentColor" stroke-width="2" stroke-linecap="round" '
    'stroke-linejoin="round"><polygon points="5 3 19 12 5 21 5 3"/></svg>'
)
LANG_BADGE = (
    '<div class="wordwise-language-indicator-wrapper">'
    '<div class="wordwise-language-indicator" title="English → English">'
    'EN → EN<span class="wordwise-language-tooltip">English → English'
    '</span></div></div>'
)

REQUIRED_FIELDS = ("Word", "Context", "Context2", "FrontContext", "Back",
                   "BackDefOnly", "VocabAudio")


class NoteTypeProblem(Exception):
    """The configured note type is missing or cannot hold our fields."""


def respell(pron):
    """The pronunciation in the backslashes Merriam-Webster prints it with.

    The API hands `prs.mw` over bare -- `ˈsāl` for *sail* -- while the
    dictionary, the Word of the Day feed and therefore every Word of the Day
    card in the same deck show `\\ˈsāl\\`. Without this the cards this
    program writes were the only ones in the deck with nothing around the
    respelling, which read as a mistake rather than as another notation.

    Idempotent, so a value that already carries them is left as it is.
    """
    text = (pron or "").strip()
    if not text:
        return ""
    return "\\{}\\".format(text.strip("\\").strip())


def _as_list(value):
    """One string or several -- callers may pass either."""
    if value is None:
        return []
    if isinstance(value, str):
        return [value] if value.strip() else []
    return [str(v) for v in value if str(v).strip()]


# A card has two sentence fields, each with its own play button, so the
# popups stop taking ticks at two.
MAX_CONTEXTS = 2


def choose(definitions, sentences, typed="", fallback=""):
    """What the ticks in the popup mean, in the one place both fronts share.

    Returns the definitions and the sentences in the order they will reach
    the card. A sentence typed by hand goes first -- it is the one the
    reader wrote on purpose -- and whatever does not fit in two is dropped
    here rather than silently at the field assignment.
    """
    picked = _as_list(definitions)
    if not picked and fallback:
        picked = [fallback]           # never write a card with no definition
    kept = _as_list(sentences)
    typed = (typed or "").strip()
    if typed:
        kept = [typed] + [s for s in kept if s != typed]
    return picked, kept[:MAX_CONTEXTS]


def definition_html(definitions):
    """The definition block: one definition plain, several as a list.

    A single pick renders exactly as it always did, so the thousands of
    cards already in the deck and a card made today are still the same
    shape; only picking more than one adds the <ol>.
    """
    chosen = _as_list(definitions)
    if not chosen:
        return "(no definition)"
    if len(chosen) == 1:
        return chosen[0]
    return ('<ol class="lookup-definition-list">'
            + "".join("<li>%s</li>" % d for d in chosen)
            + "</ol>")


def build_fields(word, definition, context="", pron="", pos="",
                 link="", sound_tag="", source_label="Merriam-Webster"):
    """Produce the eleven note fields.

    `definition` and `context` each take one string or a list of them:
    the popup lets you tick several definitions (they become a numbered
    list in the one definition block) and up to two sentences (which go
    into `Context` and `Context2`, each with its own play button on the
    card).

    A definition may contain <em>; a sentence should be plain text -- the
    card template finds the target word in it and colours it, and any inline
    tag between words would also break Anki's phrase search over the
    sentence.
    """
    esc_word = html.escape(word)
    esc_pron = html.escape(respell(pron))
    esc_pos = html.escape(pos or "")
    sentences = _as_list(context)
    definition = definition_html(definition)

    footer = (
        '<div class="lookup-footer">'
        '<a href="{link}" target="_blank" rel="noopener noreferrer" '
        'class="lookup-footer-brand">{label}</a>'
        '</div>'.format(link=html.escape(link or dictionary.PAGE_ROOT + word),
                        label=html.escape(source_label))
    )

    pron_block = ""
    if esc_pron:
        pron_block = (
            '<div class="lookup-pronunciation">'
            '<span class="lookup-pronunciation-text">{pron}</span>'
            '<span class="audio-button-container">'
            '<span class="audio-button-web" title="Play audio" '
            'aria-label="Play audio">{svg}</span>'
            '<span class="audio-button-anki"></span></span></div>'.format(
                pron=esc_pron, svg=PLAY_SVG)
        )

    meta = ('<div class="lookup-meta"><span class="lookup-part-of-speech">'
            '{}</span></div>'.format(esc_pos)) if esc_pos else ""

    front_context = (
        '<div class="card-front">{badge}'
        '<div class="word-only"><div class="target-word">{word}</div></div>'
        '</div>'.format(badge=LANG_BADGE, word=esc_word)
    )

    back = (
        '<div class="lookup-card">{badge}'
        '<div class="lookup-card-inner">'
        '<div class="lookup-header"><div class="lookup-word">{word}</div>'
        '{pron}{meta}</div>'
        '<div class="lookup-definition">{defn}</div>'
        '{footer}</div></div>'.format(badge=LANG_BADGE, word=esc_word,
                                      pron=pron_block, meta=meta,
                                      defn=definition, footer=footer)
    )

    back_def_only = (
        '<div class="lookup-card">'
        '<div class="reverse-label-wrapper">'
        '<div class="reverse-label wordwise-language-indicator">Reverse'
        '<span class="wordwise-language-tooltip">Reverse Card</span></div></div>'
        '<div class="reverse-spacer"></div>'
        '{badge}'
        '<div class="lookup-card-inner">'
        '<div class="lookup-definition">{defn}</div>'
        '{footer}</div></div>'.format(badge=LANG_BADGE, defn=definition,
                                      footer=footer)
    )

    return {
        "Key": word + "_en_english",
        "Word": word,
        "Context": sentences[0] if sentences else "",
        "Context2": sentences[1] if len(sentences) > 1 else "",
        "FrontContext": front_context,
        "Back": back,
        "BackDefOnly": back_def_only,
        "Reverse": "1",
        "VocabAudio": sound_tag or "",
        "Context Audio": "",
        "Context Audio 2": "",
    }


# ------------------------------------------------------------ collection ---
def check(col, deck_name, notetype_name):
    """Problems that would stop a card being made. Empty list means ready."""
    problems = []
    if col.decks.by_name(deck_name) is None:
        problems.append("deck %r does not exist" % deck_name)
    notetype = col.models.by_name(notetype_name)
    if notetype is None:
        problems.append("note type %r does not exist" % notetype_name)
    else:
        names = {f["name"] for f in notetype["flds"]}
        missing = [f for f in REQUIRED_FIELDS if f not in names]
        if missing:
            problems.append("note type %r is missing fields: %s"
                            % (notetype_name, ", ".join(missing)))
    return problems


def _bundled(name):
    with open(os.path.join(NOTETYPE_DIR, name), encoding="utf-8") as fh:
        return fh.read()


def install_notetype(col, name):
    """Create the bundled note type, if it is not already there.

    Returns a line describing what happened. Nothing here touches existing
    notes: an add-on that quietly rewrote a note type you already had would
    be changing how every card of that type looks.
    """
    if col.models.by_name(name) is not None:
        return "note type %r was already there, left alone" % name

    models = col.models
    notetype = models.new(name)
    for field in json.loads(_bundled("fields.json")):
        models.add_field(notetype, models.new_field(field))
    template = models.new_template(CARD_NAME)
    template["qfmt"] = _bundled("Front.html")
    template["afmt"] = _bundled("Back.html")
    models.add_template(notetype, template)
    notetype["css"] = _bundled("styling.css")
    models.add(notetype)
    return "created note type %r" % name


def install_deck(col, name):
    """Create the deck if it is missing. col.decks.id() does both."""
    if col.decks.by_name(name) is not None:
        return "deck %r was already there" % name
    col.decks.id(name)
    return "created deck %r" % name


def find_existing(col, deck_name, word):
    """Note ids already holding this word, so it is never added twice."""
    safe = re.sub(r'["\\:*_()-]', " ", word).strip()
    if not safe:
        return []
    query = 'deck:"%s" ("Key:%s_en_english" OR "Word:%s")' % (
        deck_name, safe, safe)
    try:
        return list(col.find_notes(query))
    except Exception:
        # A search Anki cannot parse should not stop the lookup; worst case
        # the duplicate check is skipped and Anki's own one catches it.
        return []


def store_audio(col, word, url):
    """Download the mp3 and hand the bytes to Anki's media folder.

    Checked before storing because a Cloudflare challenge page saved as an
    .mp3 looks fine until you press play.
    """
    data = dictionary.fetch(url, timeout=25)
    if len(data) < 1024 or not (data[:3] == b"ID3" or data[:2] == b"\xff\xfb"):
        raise ValueError("what came back from %s is not an mp3" % url)
    name = "mw_%s.mp3" % re.sub(r"[^A-Za-z0-9_-]", "_", word)
    stored = col.media.write_data(name, data)
    return "[sound:%s]" % stored


def make_note(col, deck_name, notetype_name, fields, tags):
    """Build an unsaved Note. Adding it is the caller's job, through a
    CollectionOp, so that it lands on the main thread and is undoable."""
    notetype = col.models.by_name(notetype_name)
    if notetype is None:
        raise NoteTypeProblem("note type %r does not exist" % notetype_name)
    note = col.new_note(notetype)
    names = {f["name"] for f in notetype["flds"]}
    for key, value in fields.items():
        if key in names:
            note[key] = value
    note.tags = list(tags)
    return note
