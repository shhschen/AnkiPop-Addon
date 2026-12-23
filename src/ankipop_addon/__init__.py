"""AnkiPop for Anki — double-click a word anywhere, get a card.

Entry point. Everything that talks to Anki lives here or in popup.py; the
dictionary and the capture machinery are vendored from the standalone tool
and know nothing about Anki.

On the mouse hook running inside Anki's process
-----------------------------------------------
The standalone tool is a separate program, so a fault in its hook can only
take down the tool. Here there is no such separation: Anki ships an
embedded interpreter and no python.exe, so there is nothing to launch a
helper process with, and the hook has to live in a thread of Anki's own
process.

What that thread is allowed to do is therefore kept deliberately small. The
hook callback compares two timestamps and two coordinates and puts a tuple
on a queue -- no allocation to speak of, no I/O, no Qt. Windows silently
removes a low-level hook whose callback overruns LowLevelHooksTimeout, so a
slow callback would not crash anything, it would quietly stop working; the
callback is short so that does not happen. Ctrl+C, the clipboard and the
network all run on other threads, and every one of them is wrapped. Nothing
touches the collection except through Anki's own main thread.

`listen_on_start` stops the hook being armed, but be clear about what that
leaves: catching double-clicks is the point of this add-on, and without it
you have a manual lookup box. Someone who does not want a global mouse hook
inside Anki wants the standalone AnkiPop, which does the same job from its
own process.
"""

__version__ = "0.2.1"

from aqt import gui_hooks, mw
from aqt.qt import QAction, QKeySequence
from aqt.utils import askUser, getText, showInfo, tooltip

from . import dictionary
from . import notes
from .catcher import WordCatcher, clean_selection
from .popup import LookupDialog

ADDON = __name__.split(".")[0]

DEFAULTS = {
    "mw_api_key": "",
    "mw_references": ["collegiate"],
    "allow_scrape": True,
    "deck": "Advanced Vocabulary",
    "model": "MW_Word_of_the_day",
    "tags": ["en", "mw-lookup"],
    "download_audio": True,
    "settle": 0.12,
    "copy_timeout": 0.45,
    "max_words": 3,
    "restore_clipboard": True,
    "listen_on_start": True,
    "ui_scale": 1.0,
}


class AnkiPop:
    def __init__(self):
        self.catcher = None
        self.dialog = None
        self.toggle_action = None

    # ------------------------------------------------------------ 設定 --
    def settings(self):
        stored = mw.addonManager.getConfig(ADDON) or {}
        merged = dict(DEFAULTS)
        merged.update({k: v for k, v in stored.items() if k in DEFAULTS})
        return merged

    def save(self, settings):
        """Write changed settings back. The lookup window uses this for the
        zoom level, so the size you pick is the size you get next time."""
        stored = mw.addonManager.getConfig(ADDON) or {}
        stored.update({k: v for k, v in settings.items() if k in DEFAULTS})
        mw.addonManager.writeConfig(ADDON, stored)

    # -------------------------------------------------------- 生命週期 --
    def start(self):
        settings = self.settings()
        self.catcher = WordCatcher(
            on_word=self._word_from_hook,
            settle=settings.get("settle", 0.12),
            copy_timeout=settings.get("copy_timeout", 0.45),
            max_words=settings.get("max_words", 3),
            restore_clipboard=settings.get("restore_clipboard", True),
        )
        try:
            installed = self.catcher.start()
        except Exception as exc:
            installed = False
            print("AnkiPop: could not install the mouse hook: %r" % exc)
        if not installed:
            tooltip("AnkiPop: Windows refused the mouse hook. "
                    "Tools \u203a AnkiPop \u203a Look up a word still works.",
                    period=6000)
            return
        self.catcher.enabled = bool(settings.get("listen_on_start", True))
        self._sync_toggle()

    def stop(self):
        if self.catcher is not None:
            try:
                self.catcher.stop()
            except Exception:
                pass
            self.catcher = None

    # ------------------------------------------------------------ 動作 --
    def toggle(self):
        if self.catcher is None:
            tooltip("AnkiPop is not listening: the mouse hook is not installed.")
            return
        self.catcher.enabled = not self.catcher.enabled
        self._sync_toggle()
        tooltip("AnkiPop: %s" % ("listening" if self.catcher.enabled
                                 else "paused"))

    def _sync_toggle(self):
        if self.toggle_action is None:
            return
        listening = bool(self.catcher and self.catcher.enabled)
        self.toggle_action.setChecked(listening)
        self.toggle_action.setText(
            "Pause catching words" if listening else "Catch words")

    def manual(self):
        text, ok = getText("Look up which word?", parent=mw)
        if not ok:
            return
        word = clean_selection(text,
                               max_words=self.settings().get("max_words", 3))
        if not word:
            showInfo("That does not look like a word.", parent=mw)
            return
        self.lookup(word)

    def setup(self):
        """Create the deck and note type this add-on writes to."""
        settings = self.settings()
        deck, notetype = settings.get("deck"), settings.get("model")
        problems = notes.check(mw.col, deck, notetype)
        if not problems:
            showInfo("Deck %r and note type %r are already set up."
                     % (deck, notetype), parent=mw, title="AnkiPop")
            return
        if not askUser(
                "Create what is missing?\n\n"
                "  deck: %s\n  note type: %s\n\n"
                "Existing notes are not touched. If you already have a note "
                "type by that name it is left exactly as it is."
                % (deck, notetype), parent=mw, title="AnkiPop"):
            return
        try:
            lines = [notes.install_deck(mw.col, deck),
                     notes.install_notetype(mw.col, notetype)]
        except Exception as exc:
            showInfo("Could not finish: %s" % exc, parent=mw, title="AnkiPop")
            return
        mw.reset()
        left = notes.check(mw.col, deck, notetype)
        lines.append("Setup: " + ("ok" if not left else "; ".join(left)))
        showInfo("\n".join(lines), parent=mw, title="AnkiPop")

    def check(self):
        settings = self.settings()
        problems = notes.check(mw.col, settings.get("deck"),
                               settings.get("model"))
        lines = [
            "Backend: %s" % ("Merriam-Webster API"
                             if (settings.get("mw_api_key") or "").strip()
                             else "website scrape (no API key set)"),
            "Deck: %s" % settings.get("deck"),
            "Note type: %s" % settings.get("model"),
            "Catching words: %s" % (
                "yes" if (self.catcher and self.catcher.enabled) else "no"),
        ]
        lines.append("Setup: " + ("ok" if not problems else "; ".join(problems)))
        showInfo("\n".join(lines), parent=mw, title="AnkiPop")

    # ------------------------------------------------------------ 查詢 --
    def _word_from_hook(self, word, x, y):
        """Called on the catcher's worker thread -- hop to Anki's."""
        mw.taskman.run_on_main(lambda: self.lookup(word))

    def lookup(self, word):
        settings = self.settings()
        if self.dialog is not None:
            try:
                self.dialog.close()
            except Exception:
                pass
        dialog = LookupDialog(mw, word, settings, save_settings=self.save)
        self.dialog = dialog
        dialog.finished.connect(lambda _code: self._forget(dialog))
        dialog.show()

        def work():
            return dictionary.lookup(word, settings)

        def done(future):
            try:
                entries = future.result()
            except Exception as exc:
                dialog.show_error(exc)
                return
            dialog.show_entries(entries)

        mw.taskman.run_in_background(work, done)

    def _forget(self, dialog):
        if self.dialog is dialog:
            self.dialog = None


addon = AnkiPop()


def _build_menu():
    menu = mw.form.menuTools.addMenu("AnkiPop")

    toggle = QAction("Catch words", mw)
    toggle.setCheckable(True)
    toggle.setShortcut(QKeySequence("Ctrl+Shift+P"))
    toggle.triggered.connect(addon.toggle)
    menu.addAction(toggle)
    addon.toggle_action = toggle

    manual = QAction("Look up a word\u2026", mw)
    manual.setShortcut(QKeySequence("Ctrl+Shift+L"))
    manual.triggered.connect(addon.manual)
    menu.addAction(manual)

    menu.addSeparator()
    setup = QAction("Create the deck and note type\u2026", mw)
    setup.triggered.connect(addon.setup)
    menu.addAction(setup)

    check = QAction("Check setup\u2026", mw)
    check.triggered.connect(addon.check)
    menu.addAction(check)

    config = QAction("Settings\u2026", mw)
    config.triggered.connect(
        lambda: mw.addonManager.getConfigEditor(ADDON)())
    menu.addAction(config)


def _on_profile_open():
    _build_menu()
    addon.start()


gui_hooks.profile_did_open.append(_on_profile_open)
gui_hooks.profile_will_close.append(addon.stop)
