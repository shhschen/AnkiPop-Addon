"""
Vendored from AnkiPop (https://github.com/shhschen/AnkiPop), MIT.

An Anki add-on has to ship as one self-contained folder, so the modules
that have nothing to do with the user interface are copied in rather
than imported. Keep edits here in step with the original; see SYNC.md.
"""

"""Turn a double-click anywhere on the desktop into a candidate word.

Windows has no read-only "what is selected right now" API, and nothing like
X11's PRIMARY selection. The only portable way to learn what a double-click
selected is to ask the focused application to copy it, then read the
clipboard. That is what every scan-popup dictionary on Windows does, and it
is what happens here:

    double-click -> wait a moment -> Ctrl+C -> read clipboard -> put the
    old clipboard back

Two things keep that from being obnoxious:

  * The clipboard *sequence number* tells us whether Ctrl+C actually
    produced anything. Double-clicking a desktop icon or a toolbar button
    copies nothing, the number does not move, and we stay quiet.
  * Whatever was on the clipboard before is restored afterwards.

A deliberate design choice: the capture work runs on its own thread, never
inside the mouse hook. See DoubleClickHook for why that matters.
"""

import os
import queue
import re
import threading
import time

from . import winapi

# A word, or a short phrase of words: letters plus the apostrophes and
# hyphens that live inside English words. Latin-1/Latin Extended-A is in
# range so "elan", "naive" and "vis-a-vis" survive in their accented forms.
_LETTER = r"A-Za-z\u00c0-\u024f"
_TOKEN = re.compile(r"^[" + _LETTER + r"][" + _LETTER + r"'\u2019-]*$")

# Trailing junk a double-click often drags along. Deliberately narrow:
# brackets, slashes and other code punctuation are NOT stripped, so a
# selection like "foo()" fails the token check instead of being quietly
# trimmed down to a lookup for "foo".
_TRIM = " \t\r\n.,;:!?\"'\u2018\u2019\u201c\u201d\u2013\u2014"


def clean_selection(raw, max_words=3, max_len=40):
    """Normalise a clipboard string, or return None if it is not a word.

    Rejecting aggressively is the point. The hook fires on *every*
    double-click -- in a code editor, a spreadsheet, a file manager -- and
    a lookup should only happen for something that plausibly is an English
    word or short phrase.
    """
    if not raw:
        return None
    text = raw.replace("\u00a0", " ").strip(_TRIM)
    text = re.sub(r"\s+", " ", text)
    if not text or len(text) > max_len:
        return None
    if "\n" in raw.strip() or "\t" in raw:
        return None
    words = text.split(" ")
    if not (1 <= len(words) <= max_words):
        return None
    if not all(_TOKEN.match(w) for w in words):
        return None
    # A single letter is almost always a stray click, not a lookup.
    if len(text) < 2:
        return None
    return text


class WordCatcher:
    """Watches for double-clicks and hands clean words to a callback.

    `on_word(text, x, y)` is called on the catcher's worker thread, so a
    Tk-based consumer must marshal back to the UI thread itself.
    """

    def __init__(self, on_word, settle=0.12, copy_timeout=0.45,
                 max_words=3, restore_clipboard=True, repeat_guard=1.5):
        self.on_word = on_word
        self.settle = settle
        self.copy_timeout = copy_timeout
        self.max_words = max_words
        self.restore_clipboard = restore_clipboard
        self.repeat_guard = repeat_guard

        self.enabled = False
        self.last_error = None

        self._own_pid = os.getpid()
        self._events = queue.Queue()
        self._stop = threading.Event()
        self._worker = None
        self._hook = winapi.DoubleClickHook(self._queue_click)
        self._last_word = None
        self._last_word_at = 0.0
        self._busy = threading.Lock()

    # -- hook side (must return immediately) --------------------------------
    def _queue_click(self, x, y):
        if not self.enabled:
            return
        # Our own popup selecting text should never trigger a lookup.
        if winapi.foreground_process_id() == self._own_pid:
            return
        try:
            self._events.put_nowait((x, y))
        except queue.Full:
            pass

    # -- worker side ---------------------------------------------------------
    def _capture(self):
        """Ctrl+C the current selection and return what came back."""
        before_seq = winapi.clipboard_sequence()
        saved = winapi.get_clipboard_text()

        time.sleep(self.settle)
        if not winapi.send_ctrl_c():
            return None

        deadline = time.time() + self.copy_timeout
        grabbed = None
        while time.time() < deadline:
            if winapi.clipboard_sequence() != before_seq:
                grabbed = winapi.get_clipboard_text()
                break
            time.sleep(0.015)

        if grabbed is not None and self.restore_clipboard and saved is not None:
            # Only text can be put back faithfully. If the clipboard held an
            # image or a file list, saved is None and we leave the copied
            # word in place rather than destroying what was there.
            winapi.set_clipboard_text(saved)
        return grabbed

    def _run(self):
        while not self._stop.is_set():
            try:
                x, y = self._events.get(timeout=0.25)
            except queue.Empty:
                continue
            # Collapse a burst (triple-click, impatient double-double).
            while True:
                try:
                    x, y = self._events.get_nowait()
                except queue.Empty:
                    break
            if not self.enabled:
                continue
            if not self._busy.acquire(blocking=False):
                continue
            try:
                # The hook's own x/y are physical pixels; ask Windows again
                # here so the caller gets coordinates it can place a window
                # at. See winapi.get_cursor_pos.
                x, y = winapi.get_cursor_pos()
                raw = self._capture()
                word = clean_selection(raw, max_words=self.max_words)
                if not word:
                    continue
                now = time.time()
                if (word.lower() == self._last_word
                        and now - self._last_word_at < self.repeat_guard):
                    continue
                self._last_word = word.lower()
                self._last_word_at = now
                try:
                    self.on_word(word, x, y)
                except Exception as exc:          # never kill the worker
                    self.last_error = repr(exc)
            finally:
                self._busy.release()

    # -- lifecycle -----------------------------------------------------------
    def start(self):
        """Install the hook and start the worker. Returns False if Windows
        refused the hook (rare, but it happens when a security product or an
        elevated foreground app blocks it)."""
        if self._worker is None or not self._worker.is_alive():
            self._stop.clear()
            self._worker = threading.Thread(target=self._run,
                                            name="ankipop-catcher",
                                            daemon=True)
            self._worker.start()
        return self._hook.start()

    def stop(self):
        self.enabled = False
        self._stop.set()
        self._hook.stop()
        if self._worker:
            self._worker.join(timeout=2)
        self._worker = None
