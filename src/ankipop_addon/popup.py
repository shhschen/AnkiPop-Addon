"""The lookup window.

Qt rather than the standalone tool's tkinter, which buys two things for
free: it inherits whatever interface scaling Anki is set to, so there is no
zoom control to build, and it looks like the rest of Anki.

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
                    QSizePolicy, Qt, QVBoxLayout, QWidget)
from aqt.utils import tooltip

from . import dictionary
from . import notes


def _heading(text):
    label = QLabel(text)
    label.setStyleSheet("color: palette(mid); font-size: 11px;")
    return label


class LookupDialog(QDialog):
    """One word: what Merriam-Webster says, and a button to keep it."""

    def __init__(self, parent, word, settings):
        super().__init__(parent)
        self.settings = settings
        self.word = word
        self.entry = None
        self._audio = None
        self._busy = False

        self.setWindowTitle(word)
        self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, True)
        self.setMinimumWidth(460)

        self.outer = QVBoxLayout(self)
        self._build_header()
        self.body = QVBoxLayout()
        self.outer.addLayout(self.body, 1)
        self._build_footer()

    # -------------------------------------------------------------- 版面 --
    def _build_header(self):
        row = QHBoxLayout()
        self.word_label = QLabel(self.word)
        self.word_label.setStyleSheet(
            "font-size: 21px; font-weight: 600;")
        self.word_label.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse)
        row.addWidget(self.word_label, 1)

        self.play_btn = QPushButton("\u25b6")
        self.play_btn.setFixedWidth(34)
        self.play_btn.setEnabled(False)
        self.play_btn.setToolTip("Play the pronunciation")
        self.play_btn.clicked.connect(self.play)
        row.addWidget(self.play_btn, 0)
        self.outer.addLayout(row)

        self.pron_label = QLabel("")
        self.pron_label.setStyleSheet("color: palette(mid);")
        self.outer.addWidget(self.pron_label)

        self.pos_label = QLabel("")
        self.pos_label.setStyleSheet("font-style: italic;")
        self.outer.addWidget(self.pos_label)

    def _build_footer(self):
        self.status = QLabel("Looking it up\u2026")
        self.status.setWordWrap(True)
        self.status.setStyleSheet("color: palette(mid);")
        self.outer.addWidget(self.status)

        row = QHBoxLayout()
        row.addStretch(1)
        cancel = QPushButton("Cancel")
        cancel.clicked.connect(self.reject)
        row.addWidget(cancel)
        self.add_btn = QPushButton("Add to Anki")
        self.add_btn.setDefault(True)
        self.add_btn.setEnabled(False)
        self.add_btn.clicked.connect(self.add)
        row.addWidget(self.add_btn)
        self.outer.addLayout(row)

    def _options(self, height):
        """A scrollable column of radio buttons."""
        area = QScrollArea()
        area.setWidgetResizable(True)
        area.setFrameShape(QFrame.Shape.StyledPanel)
        area.setFixedHeight(height)
        inner = QWidget()
        layout = QVBoxLayout(inner)
        layout.setContentsMargins(6, 4, 6, 4)
        layout.setSpacing(2)
        area.setWidget(inner)
        self.body.addWidget(area)
        return layout

    # ------------------------------------------------------------ 結果 --
    def set_status(self, text, bad=False):
        self.status.setText(text)
        self.status.setStyleSheet(
            "color: %s;" % ("#c0392b" if bad else "palette(mid)"))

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

        self.body.addWidget(_heading("Definition \u2014 pick one for the card"))
        layout = self._options(130)
        self.def_group = QButtonGroup(self)
        for i, text in enumerate(entry.defs):
            plain = text.replace("<em>", "").replace("</em>", "")
            button = QRadioButton(plain)
            button.setToolTip(plain)
            button.setSizePolicy(QSizePolicy.Policy.Preferred,
                                 QSizePolicy.Policy.Minimum)
            if i == 0:
                button.setChecked(True)
            self.def_group.addButton(button, i)
            layout.addWidget(button)
        layout.addStretch(1)

        self.body.addWidget(_heading("Example sentence \u2014 optional"))
        layout = self._options(100)
        self.ex_group = QButtonGroup(self)
        none_button = QRadioButton("(no sentence)")
        self.ex_group.addButton(none_button, -1)
        layout.addWidget(none_button)
        for i, text in enumerate(entry.examples):
            button = QRadioButton(text)
            button.setToolTip(text)
            if i == 0:
                button.setChecked(True)
            self.ex_group.addButton(button, i)
            layout.addWidget(button)
        if not entry.examples:
            none_button.setChecked(True)
        layout.addStretch(1)

        row = QHBoxLayout()
        row.addWidget(QLabel("or type one:"))
        self.custom = QLineEdit()
        row.addWidget(self.custom, 1)
        self.body.addLayout(row)

        self.add_btn.setEnabled(True)
        self.set_status("Merriam-Webster %s" % (
            "API" if entry.source == "api" else "website (no API key set)"))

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

    def _store(self, future, deck_name):
        try:
            fields = future.result()
        except Exception as exc:
            self.set_status(str(exc), True)
            self._busy = False
            self.add_btn.setEnabled(True)
            return

        deck = mw.col.decks.by_name(deck_name)
        if deck is None:
            self.set_status("deck %r does not exist" % deck_name, True)
            self._busy = False
            self.add_btn.setEnabled(True)
            return
        try:
            note = notes.make_note(mw.col, deck_name,
                                   self.settings.get("model",
                                                     "MW_Word_of_the_day"),
                                   fields, self.settings.get(
                                       "tags", ["en", "mw-lookup"]))
        except Exception as exc:
            self.set_status(str(exc), True)
            self._busy = False
            self.add_btn.setEnabled(True)
            return

        word = self.entry.word

        def on_success(_changes):
            tooltip("Added %s" % word, parent=mw)
            self.accept()

        CollectionOp(
            parent=mw, op=lambda col: col.add_note(note, deck["id"])
        ).success(on_success).run_in_background()
