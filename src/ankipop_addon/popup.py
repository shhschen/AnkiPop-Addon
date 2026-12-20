"""The lookup window.

Qt rather than the standalone tool's tkinter, but styled to look like it
(see theme.py) instead of like a plain stack of widgets.

Threading rule: everything in here runs on Anki's main thread. The network
goes through mw.taskman.run_in_background, and the collection is written
through a CollectionOp so the add is undoable.
"""

import os
import tempfile

from aqt import mw
from aqt.operations import CollectionOp
from aqt.qt import (QButtonGroup, QCheckBox, QDialog, QFrame, QHBoxLayout,
                    QKeySequence, QLabel, QLineEdit, QPushButton, QScrollArea,
                    QShortcut, QSizePolicy, QStyle, Qt, QVBoxLayout, QWidget)
from aqt.utils import tooltip

from . import dictionary, notes, theme

# The note type has two sentence fields, Context and Context2, each with
# its own play button on the card, so ticking stops at two. The rule itself
# lives in notes.py, which both front ends share.
MAX_CONTEXTS = notes.MAX_CONTEXTS


def _pos_label(entries, index):
    """Text for one of the part-of-speech buttons.

    Numbered when the same part of speech turns up more than once, which
    Merriam-Webster does for some words, so two buttons do not read alike.
    """
    pos = entries[index].pos or "\u2014"
    same = [i for i, e in enumerate(entries) if (e.pos or "\u2014") == pos]
    if len(same) > 1:
        return "%s %d" % (pos, same.index(index) + 1)
    return pos


class LookupDialog(QDialog):
    """One word: what Merriam-Webster says, and a button to keep it."""

    def __init__(self, parent, word, settings, save_settings=None):
        super().__init__(parent)
        self.settings = settings
        self.save_settings = save_settings
        self.word = word
        self.entry = None
        self.entries = []
        self.pos_buttons = []
        self.def_picks = []        # [(QCheckBox, text), ...]
        self.ex_picks = []
        self.scale = theme.clamp(settings.get("ui_scale", 1.0))
        self.colours = theme.palette()
        self._audio = None
        self._busy = False

        self.setWindowTitle(word)
        self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, True)
        self._areas = []

        self.outer = QVBoxLayout(self)
        self.outer.setSpacing(self._px(6))
        self._build_header()
        self.body = QVBoxLayout()
        self.body.setSpacing(self._px(4))
        self.outer.addLayout(self.body)
        self.outer.addStretch(1)
        self._build_footer()
        self._apply_look()

        for keys, delta in ((("Ctrl+=", "Ctrl++"), theme.SCALE_STEP),
                            (("Ctrl+-",), -theme.SCALE_STEP)):
            for key in keys:
                QShortcut(QKeySequence(key), self,
                          activated=lambda d=delta: self.zoom(d))
        QShortcut(QKeySequence("Ctrl+0"), self,
                  activated=lambda: self.zoom(reset=True))

    def _px(self, n):
        return max(1, int(round(n * self.scale)))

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

        # A word with more than one part of speech -- "sail" is a noun and a
        # verb -- gets a row of choices here. With only one, the row stays
        # empty and the layout is what it always was.
        self.pos_row = QHBoxLayout()
        self.pos_row.setSpacing(4)
        self.pos_row.addStretch(1)
        self.outer.addLayout(self.pos_row)

    def _build_footer(self):
        self.status = QLabel("Looking it up\u2026")
        self.status.setObjectName("status")
        self.status.setWordWrap(True)
        self.outer.addWidget(self.status)

        row = QHBoxLayout()
        minus = QPushButton("A\u2212")
        minus.setObjectName("zoomstep")
        minus.setToolTip("Smaller (Ctrl+-)")
        minus.clicked.connect(lambda: self.zoom(-theme.SCALE_STEP))
        row.addWidget(minus)

        self.zoom_label = QLabel("")
        self.zoom_label.setObjectName("zoom")
        self.zoom_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        row.addWidget(self.zoom_label)

        plus = QPushButton("A+")
        plus.setObjectName("zoomstep")
        plus.setToolTip("Bigger (Ctrl+=)")
        plus.clicked.connect(lambda: self.zoom(theme.SCALE_STEP))
        row.addWidget(plus)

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

    def _options(self, height_at_100):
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
        area.setMaximumHeight(self._px(height_at_100))
        inner = QWidget()
        layout = QVBoxLayout(inner)
        layout.setContentsMargins(self._px(8), self._px(6),
                                  self._px(8), self._px(6))
        layout.setSpacing(self._px(6))
        area.setWidget(inner)
        self.body.addWidget(area)
        self._areas.append((area, height_at_100))
        return layout

    def _option(self, layout, text, checked=False):
        """One choice: a tick box beside a label that wraps.

        QCheckBox does not wrap its own text, so the label is separate, and
        clicking it toggles the box so the hit area does not shrink.
        """
        row = QWidget()
        box = QHBoxLayout(row)
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(self._px(6))

        button = QCheckBox()
        button.setFixedWidth(self._px(20))
        box.addWidget(button, 0, Qt.AlignmentFlag.AlignTop)

        label = QLabel(text)
        label.setWordWrap(True)
        label.setSizePolicy(QSizePolicy.Policy.Preferred,
                            QSizePolicy.Policy.Minimum)
        label.mousePressEvent = lambda _event, b=button: b.toggle()
        label.setCursor(Qt.CursorShape.PointingHandCursor)
        box.addWidget(label, 1)

        layout.addWidget(row)
        button.setChecked(checked)
        return button

    # ------------------------------------------------------------ 縮放 --
    def _apply_look(self):
        self.setStyleSheet(theme.stylesheet(self.scale))
        self.setMinimumWidth(self._px(470))
        self.play_btn.setFixedWidth(self._px(36))
        for area, height in self._areas:
            area.setMaximumHeight(self._px(height))
        self.zoom_label.setText("%d%%" % round(self.scale * 100))

    def zoom(self, delta=0.0, reset=False):
        before = self.scale
        self.scale = theme.clamp(1.0 if reset else self.scale + delta)
        if self.scale == before:
            return
        self.settings["ui_scale"] = self.scale
        self._apply_look()
        self.adjustSize()
        if self.save_settings:
            try:
                self.save_settings(self.settings)
            except Exception:
                pass            # a failed write should not break the window

    # ------------------------------------------------------------ 結果 --
    def set_status(self, text, bad=False):
        self.status.setText(text)
        self.status.setStyleSheet(
            "color: %s;" % (self.colours["bad"] if bad
                            else self.colours["muted"]))

    def show_error(self, exc):
        if isinstance(exc, dictionary.NotFound) and exc.suggestions:
            self.set_status("No entry. Did you mean: "
                            + ", ".join(exc.suggestions[:5]), True)
        elif isinstance(exc, dictionary.Throttled):
            if (self.settings.get("mw_api_key") or "").strip():
                self.set_status(
                    "Merriam-Webster turned the request away. Try again in a "
                    "moment.", True)
            else:
                self.set_status(
                    "Merriam-Webster turned the request away. There is no API "
                    "key set, so lookups parse the website, and Cloudflare "
                    "stops that after a few. Put a free key in Tools \u203a "
                    "AnkiPop \u203a Settings.", True)
        else:
            self.set_status(str(exc), True)

    def show_entries(self, entries):
        """Merriam-Webster gives one entry per part of speech; show them all.

        Returning only the first would decide for the reader which half of
        a word like "sail" they meant.
        """
        self.entries = entries
        self.word_label.setText(entries[0].word)

        for button in self.pos_buttons:
            self.pos_row.removeWidget(button)
            button.deleteLater()
        self.pos_buttons = []
        if len(entries) > 1:
            group = QButtonGroup(self)
            group.setExclusive(True)
            for i, _entry in enumerate(entries):
                button = QPushButton(_pos_label(entries, i))
                button.setObjectName("pos")
                button.setCheckable(True)
                group.addButton(button, i)
                button.clicked.connect(lambda _c=False, i=i: self._render(i))
                self.pos_row.insertWidget(i, button)
                self.pos_buttons.append(button)
            self.pos_group = group
        self._render(0)

    def _clear(self, layout):
        while layout.count():
            item = layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.setParent(None)
                widget.deleteLater()
            elif item.layout() is not None:
                self._clear(item.layout())

    def _render(self, index):
        entry = self.entries[index]
        self.entry = entry
        self.pron_label.setText("\\ %s \\" % entry.pron if entry.pron else "")
        # With the row of buttons up, the part of speech is already on one
        # of them; printing it again just repeats itself.
        self.pos_label.setText("" if self.pos_buttons else (entry.pos or ""))
        for i, button in enumerate(self.pos_buttons):
            button.setChecked(i == index)

        # Switching part of speech rebuilds the lists. Anything picked
        # before belonged to the other entry, and keeping it would be a way
        # to add the wrong card.
        self._clear(self.body)
        self._areas = []
        self._audio = None
        self.play_btn.setEnabled(False)

        self._heading("Definitions \u2014 tick any that belong on the card")
        layout = self._options(170)
        self.def_picks = []
        for i, text in enumerate(entry.defs):
            plain = text.replace("<em>", "").replace("</em>", "")
            self.def_picks.append((self._option(layout, plain,
                                                checked=(i == 0)), plain))
        layout.addStretch(1)

        self._heading("Example sentences \u2014 up to two")
        layout = self._options(150)
        self.ex_picks = []
        for i, text in enumerate(entry.examples):
            box = self._option(layout, text, checked=(i < MAX_CONTEXTS))
            box.toggled.connect(lambda on, b=box: self._cap_examples(on, b))
            self.ex_picks.append((box, text))
        layout.addStretch(1)

        row = QHBoxLayout()
        row.addWidget(QLabel("or type one (it goes first):"))
        self.custom = QLineEdit()
        row.addWidget(self.custom, 1)
        self.body.addLayout(row)

        self.add_btn.setEnabled(True)
        self.set_status("Merriam-Webster %s" % (
            "API" if entry.source == "api" else "website (no API key set)"))
        self._apply_look()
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
    def _cap_examples(self, on, just_ticked):
        """Keep at most MAX_CONTEXTS sentences ticked.

        Refusing the third tick rather than dropping it silently at add
        time means the window shows exactly what the card will carry.
        """
        if not on:
            return
        ticked = [box for box, _text in self.ex_picks if box.isChecked()]
        if len(ticked) <= MAX_CONTEXTS:
            return
        just_ticked.setChecked(False)
        self.set_status("Two sentences is the limit \u2014 untick one first.")

    def _chosen(self):
        """(definitions, sentences) as the card will carry them."""
        return notes.choose(
            [text for box, text in self.def_picks if box.isChecked()],
            [text for box, text in self.ex_picks if box.isChecked()],
            self.custom.text(),
            self.def_picks[0][1] if self.def_picks else "")

    def add(self):
        if self._busy or not self.entry:
            return
        self._busy = True
        self.add_btn.setEnabled(False)
        self.set_status("Adding\u2026")

        deck_name = self.settings.get("deck", "Advanced Vocabulary")
        notetype_name = self.settings.get("model", "MW_Word_of_the_day")
        definitions, sentences = self._chosen()

        if notes.find_existing(mw.col, deck_name, self.entry.word):
            self.set_status("%r is already in %s." % (self.entry.word,
                                                      deck_name))
            self._busy = False
            return

        # The audio download is network, so it cannot run on this thread.
        mw.taskman.run_in_background(
            lambda: self._prepare(deck_name, notetype_name, definitions,
                                  sentences),
            lambda fut: self._store(fut, deck_name))

    def _prepare(self, deck_name, notetype_name, definitions, sentences):
        sound_tag = ""
        if self.entry.audio_url and self.settings.get("download_audio", True):
            try:
                sound_tag = notes.store_audio(mw.col, self.entry.word,
                                              self.entry.audio_url)
            except Exception:
                sound_tag = ""        # a card without audio still helps
        return notes.build_fields(
            word=self.entry.word, definition=definitions, context=sentences,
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
