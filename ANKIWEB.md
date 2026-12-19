# The AnkiWeb listing

What to put in the form at <https://ankiweb.net/shared/addons> → **Upload**.
Kept here so an update does not mean rewriting it from memory.

Build the file to upload first:

```
python tools/build.py
```

That writes `dist/AnkiPop.ankiaddon`. Its contents sit at the zip root with
no wrapping folder and no `__pycache__`, which is what AnkiWeb requires.

---

## Title

```
AnkiPop - double-click any word to make a Merriam-Webster card (Windows)
```

## Tags

```
vocabulary english dictionary merriam-webster lookup windows
```

## Support Page

```
https://github.com/shhschen/AnkiPop-Addon/issues
```

## Branches

One branch, minimum **23.10**. That is the first release where the standard
builds are Qt6-only, and the window uses Qt6 enum syntax (`Qt.WindowType.X`),
which a Qt5 build would reject. Developed and tested on **26.9.5**.

Leave the maximum empty: there is no known upper bound, and a `-` prefix
would stop the add-on downloading on newer Anki for no reason.

---

## Description

Paste everything between the lines. Markdown and basic HTML are supported.

---

**Windows only.** The part that catches words uses a Windows mouse hook;
on macOS and Linux the add-on loads and the manual lookup works, but
double-clicking will not do anything.

Double-click a word anywhere on screen — a browser, a PDF, an editor — and
a window appears with what Merriam-Webster says about it. Pick a sense,
optionally pick one of M-W's example sentences, press Enter, and it is a
card. A word that is several parts of speech, like *sail*, offers a row of
choices rather than guessing which one you meant.

No AnkiConnect needed: cards are added through Anki's own collection API,
so **Ctrl+Z undoes one** the way it undoes anything else.

### How it catches words, and what that means

Windows has no API for "what is selected right now". So, like every
scan-popup dictionary on Windows, this installs a **low-level mouse hook**,
notices a double-click, synthesises **Ctrl+C** to the focused window, reads
the clipboard, and puts back whatever the clipboard held before.

You should know that before installing it, and the hook runs inside Anki's
own process, because Anki ships an embedded interpreter with no
`python.exe` to launch a helper with. The hook callback does nothing but
compare two timestamps and two coordinates; Ctrl+C, the clipboard and the
network all run on other threads, and the collection is only touched from
Anki's main thread. **Set `listen_on_start` to `false` in the config if you
would rather not have a global mouse hook in the process that holds your
collection** — Tools › AnkiPop › Look up a word still works.

Two things stop it being obnoxious: Windows' clipboard sequence number says
whether Ctrl+C actually produced anything, so double-clicking a desktop
icon or a toolbar button stays silent; and the selection has to look like a
word, so `foo()` in an editor is rejected rather than quietly trimmed.

### Before it will make a card

1. **A free Merriam-Webster API key.** Register at
   [dictionaryapi.com](https://dictionaryapi.com/register/index) and ask for
   the **Collegiate Dictionary with Audio**, then paste it into Tools ›
   AnkiPop › Settings. Without a key it parses the website instead, which
   Cloudflare stops after a handful of lookups.
2. **A note type with the right fields.** Tools › AnkiPop › Check setup
   says whether yours has them. One that does, with the card template and
   stylesheet, is at
   [github.com/shhschen/AnkiPop](https://github.com/shhschen/AnkiPop/tree/main/notetype).

### Using it

| | |
| --- | --- |
| Double-click a word, anywhere | the lookup window appears |
| **Ctrl+Shift+P** | pause or resume catching |
| **Ctrl+Shift+L** | type a word instead |
| **Ctrl+** `+` / `-` / `0` | size the lookup window, 80%–220% |

### Source, bugs, licence

Source and issues: **<https://github.com/shhschen/AnkiPop-Addon>**

There is also a **standalone version** that does the same thing as a
separate program driving Anki through AnkiConnect, which keeps the mouse
hook out of Anki's process:
<https://github.com/shhschen/AnkiPop>

MIT licensed. Definitions, example sentences and pronunciation audio are
Merriam-Webster's and are fetched when you look a word up; none of it is
bundled. Using the Developer API means agreeing to
[their terms](https://dictionaryapi.com/info/terms-of-service).

---
