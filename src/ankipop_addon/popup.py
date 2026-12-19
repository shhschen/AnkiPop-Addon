"""The lookup window.

Qt rather than the standalone tool's tkinter, so it inherits whatever
interface scaling Anki is set to and there is no zoom control to build.

Threading rule: everything in here runs on Anki's main thread. The network
goes through mw.taskman.run_in_background, and the collection is written
through a CollectionOp so the add is undoable.
"""

import os
import tempfile

from aqt import mw
from aqt.operations import CollectionOp
from aqt.qt import (QButtonGroup, QDialog, QFrame, QHBoxLayout, QLabel,
                    QLineEdit, QPushButton, QRadioButton, QScrollArea,
                    QSizePolicy, QStyle, Qt, QVBoxLayout, QWidget)
from aqt.utils import tooltip

from . import dictionary
from . import notes


def _night():
    try:
        from aqt.theme import theme_manager
        return bool(theme_manager.night_mode)
    except Exception:
        return False


def _palette():
    """Colours that read on whichever theme Anki is in.

    Qt's own StyledPanel frame is nearly invisible against Anki's dark
    theme, which is why the borders are set explicitly rather than left to
    the style.
    """
    if _night():
        return {"border": "#4a5663", "panel": "#262c34", "muted": "#9aa3ad",
                "accent": "#ffe666", "on_accent": "#1a1a1a",
                "accent_hover": "#ffd633"}
    return {"border": "#c3ccd6", "panel": "#ffffff", "muted": "#6b7280",
            "accent": "#f0c419", "on_accent": "#1a1a1a",
            "accent_hover": "#e0b000"}


class LookupDialog(QDialog):
    """One word: what Merriam-Webster says, and a button to keep it."""

    def __init__(self, parent, word, settings):
        super().__init__(parent)
        self.settings = settings
        self.word = word
        self.entry = None
        self.colours = _palette()
        self._audio = None
        self._busy = False
        self._def_rows = []
        self._ex_rows = []

        self.setWindowTitle(word)
        self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, True)
        self.setMinimumWidth(480)
        self.setStyleSheet("""
            QScrollArea#options {
                border: 1px solid %(border)s;
                border-radius: 6px;
                background: %(panel)s;
            }
            QLabel#heading { color: %(muted)s; }
            QLabel#status  { color: %(muted)s; }
            QLabel#pron    { color: %(muted)s; }
            QLabel#word {
                font-family: Georgia, "Times New Roman", serif;
                font-size: 22px;
                font-weight: 600;
            }
            QLabel#pos { font-style: italic; color: %(muted)s; }
            QPushButton#add {
                background: %(accent)s;
                color: %(on_accent)s;
                border: none;
                border-radius: 4px;
                padding: 6px 14px;
                font-weight: 600;
            }
            QPushButton#add:hover    { background: %(accent_hover)s; }
            QPushButton#add:disabled { background: %(border)s; color: %(muted)s; }
        """ % self.colours)

        self.outer = QVBoxLayout(self)
        self.outer.setSpacing(6)
        self._build_header()
        self.body = QVBoxLayout()
        self.body.setSpacing(4)
        self.outer.addLayout(self.body)
        self.outer.addStretch(1)
        self._build_footer()

    # -------------------------------------------------------------- 版面 --
    def _build_header(self):
        row = QHBoxLayout()
        self.word_label = QLabel(self.word)
        self.word_label.setObjectName("word")
        self.word_label.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse)
        row.addWidget(self.word_label, 1)

        self.play_btn = QPushButton()
        # A "▶" character does not render in every font Qt might pick here,
        # and a button with an invisible label looks broken. The style's own
        # media-play icon always draws.
        self.play_btn.setIcon(
            self.style().standardIcon(QStyle.StandardPixmap.SP_MediaPlay))
        self.play_btn.setFixedWidth(36)
        self.play_btn.setEnabled(False)
        self.play_btn.setToolTip("Play the pronunciation")
        self.play_btn.clicked.connect(self.play)
        row.addWidget(self.play_btn, 0, Qt.AlignmentFlag.AlignTop)
        self.outer.addLayout(row)

        self.pron_label = QLabel("")
        self.pron_label.setObjectName("pron")
        self.outer.addWidget(self.pron_label)

        self.pos_label = QLabel("")
        self.pos_label.setObjectName("pos")
        self.outer.addWidget(self.pos_label)

    def _build_footer(self):
        self.status = QLabel("Looking it up\u2026")
        self.status.setObjectName("status")
        self.status.setWordWrap(True)
        self.outer.addWidget(self.status)

        row = QHBoxLayout()
        row.addStretch(1)
        cancel = QPushButton("Cancel")
        cancel.clicked.connect(self.reject)
        row.addWidget(cancel)
        self.add_btn = QPushButton("Add to Anki")
        self.add_btn.setObjectName("add")
        self.add_btn.setDefault(True)
        self.add_btn.setEnabled(False)
        self.add_btn.clicked.connect(self.add)
        row.addWidget(self.add_btn)
        self.outer.addLayout(row)

    def _heading(self, text):
        label = QLabel(text)
        label.setObjectName("heading")
        self.body.addWidget(label)

    def _options(self, max_height):
        """A scrollable column of choices.

        Horizontal scrolling is switched off on purpose: a definition that
        runs off the right edge behind a scrollbar is unreadable, and the
        rows below wrap instead.
        """
        area = QScrollArea()
        area.setObjectName("options")
        area.setWidgetResizable(True)
        area.setFrameShape(QFrame.Shape.NoFrame)
        area.setHorizontalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        area.setMaximumHeight(max_height)
        inner = QWidget()
        layout = QVBoxLayout(inner)
        layout.setContentsMargins(8, 6, 8, 6)
        layout.setSpacing(6)
        area.setWidget(inner)
        self.body.addWidget(area)
        return layout

    def _option(self, layout, group, index, text, checked=False):
        """One choice: a radio button plus a label that wraps.

        QRadioButton does not wrap its own text, so the label is separate
        and clicking it selects the button.
        """
        row = QWidget()
        box = QHBoxLayout(row)
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(6)

        button = QRadioButton()
        button.setFixedWidth(20)
        group.addButton(button, index)
        box.addWidget(button, 0, Qt.AlignmentFlag.AlignTop)

        label = QLabel(text)
        label.setWordWrap(True)
        label.setSizePolicy(QSizePolicy.Policy.Preferred,
                            QSizePolicy.Policy.Minimum)
        label.mousePressEvent = lambda _event, b=button: b.setChecked(True)
        label.setCursor(Qt.CursorShape.PointingHandCursor)
        box.addWidget(label, 1)

        layout.addWidget(row)
        if checked:
            button.setChecked(True)
        return button

    # ------------------------------------------------------------ 結果 --
    def set_status(self, text, bad=False):
        self.status.setText(text)
        self.status.setStyleSheet(
            "color: %s;" % ("#e06c6c" if bad else self.colours["muted"]))

    def show_error(self, exc):
        if isinstance(exc, dictionary.NotFound) and exc.suggestions:
            self.set_status("No entry. Did you mean: "
                            + ", ".join(exc.suggestions[:5]), True)
        elif isinstance(exc, dictionary.Throttled):
            self.set_status(
                "Merriam-Webster turned the request away. Without an API key "
                "that happens after a handful of lookups.", True)
        else:
            self.set_status(str(exc), True)

    def show_entry(self, entry):
        self.entry = entry
        self.word_label.setText(entry.word)
        self.pron_label.setText("\\ %s \\" % entry.pron if entry.pron else "")
        self.pos_label.setText(entry.pos or "")

        self._heading("Definition \u2014 pick one for the card")
        layout = self._options(170)
        self.def_group = QButtonGroup(self)
        for i, text in enumerate(entry.defs):
            plain = text.replace("<em>", "").replace("</em>", "")
            self._option(layout, self.def_group, i, plain, checked=(i == 0))
        layout.addStretch(1)

        self._heading("Example sentence \u2014 optional")
        layout = self._options(150)
        self.ex_group = QButtonGroup(self)
        self._option(layout, self.ex_group, -1, "(no sentence)",
                     checked=not entry.examples)
        for i, text in enumerate(entry.examples):
            self._option(layout, self.ex_group, i, text, checked=(i == 0))
        layout.addStretch(1)

        row = QHBoxLayout()
        row.addWidget(QLabel("or type one:"))
        self.custom = QLineEdit()
        row.addWidget(self.custom, 1)
        self.body.addLayout(row)

        self.add_btn.setEnabled(True)
        self.set_status("Merriam-Webster %s" % (
            "API" if entry.source == "api" else "website (no API key set)"))
        self.adjustSize()

        if entry.audio_url and self.settings.get("download_audio", True):
            self.play_btn.setEnabled(True)
            mw.taskman.run_in_background(self._fetch_audio, self._audio_ready)

    # ------------------------------------------------------------ 音檔 --
    def _fetch_audio(self):
        try:
            data = dictionary.fetch(self.entry.audio_url, timeout=20)
        except Exception:
            return None
        if data[:3] == b"ID3" or data[:2] == b"\xff\xfb":
            return data
        return None

    def _audio_ready(self, future):
        self._audio = future.result()

    def play(self):
        if not self._audio:
            self.set_status("The audio is still downloading\u2026")
            return
        from aqt.sound import av_player
        handle, path = tempfile.mkstemp(prefix="ankipop_", suffix=".mp3")
        with os.fdopen(handle, "wb") as fh:
            fh.write(self._audio)
        av_player.play_file(path)

    # ------------------------------------------------------------- 加入 --
    def _chosen(self):
        index = self.def_group.checkedId()
        definition = (self.entry.defs[index] if 0 <= index < len(self.entry.defs)
                      else (self.entry.defs[0] if self.entry.defs else ""))
        definition = definition.replace("<em>", "").replace("</em>", "")
        typed = self.custom.text().strip()
        if typed:
            return definition, typed
        index = self.ex_group.checkedId()
        sentence = (self.entry.examples[index]
                    if 0 <= index < len(self.entry.examples) else "")
        return definition, sentence

    def add(self):
        if self._busy or not self.entry:
            return
        self._busy = True
        self.add_btn.setEnabled(False)
        self.set_status("Adding\u2026")

        deck_name = self.settings.get("deck", "Advanced Vocabulary")
        notetype_name = self.settings.get("model", "MW_Word_of_the_day")
        definition, context = self._chosen()

        if notes.find_existing(mw.col, deck_name, self.entry.word):
            self.set_status("%r is already in %s." % (self.entry.word,
                                                      deck_name))
            self._busy = False
            return

        # The audio download is network, so it cannot run on this thread.
        mw.taskman.run_in_background(
            lambda: self._prepare(deck_name, notetype_name, definition,
                                  context),
            lambda fut: self._store(fut, deck_name))

    def _prepare(self, deck_name, notetype_name, definition, context):
        sound_tag = ""
        if self.entry.audio_url and self.settings.get("download_audio", True):
            try:
                sound_tag = notes.store_audio(mw.col, self.entry.word,
                                              self.entry.audio_url)
            except Exception:
                sound_tag = ""        # a card without audio still helps
        return notes.build_fields(
            word=self.entry.word, definition=definition, context=context,
            pron=self.entry.pron, pos=self.entry.pos, link=self.entry.link,
            sound_tag=sound_tag)

    def _failed(self, message):
        self.set_status(message, True)
        self._busy = False
        self.add_btn.setEnabled(True)

    def _store(self, future, deck_name):
        try:
            fields = future.result()
        except Exception as exc:
            self._failed(str(exc))
            return

        deck = mw.col.decks.by_name(deck_name)
        if deck is None:
            self._failed("deck %r does not exist" % deck_name)
            return
        try:
            note = notes.make_note(mw.col, deck_name,
                                   self.settings.get("model",
                                                     "MW_Word_of_the_day"),
                                   fields, self.settings.get(
                                       "tags", ["en", "mw-lookup"]))
        except Exception as exc:
            self._failed(str(exc))
            return

        word = self.entry.word

        def on_success(_changes):
            tooltip("Added %s" % word, parent=mw)
            self.accept()

        CollectionOp(
            parent=mw, op=lambda col: col.add_note(note, deck["id"])
        ).success(on_success).failure(
            lambda exc: self._failed(str(exc))
        ).run_in_background()
