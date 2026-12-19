### Merriam-Webster

- **`mw_api_key`** — a free key from
  [dictionaryapi.com](https://dictionaryapi.com/register/index). Ask for the
  **Collegiate Dictionary with Audio**. Leave it blank and the add-on parses
  the website instead: that works, but merriam-webster.com is behind
  Cloudflare and starts refusing after a handful of lookups.
- **`mw_references`** — which M-W references to try, in order. Each needs its
  own key, so only list ones your key covers.
- **`allow_scrape`** — fall back to the website when the API fails.

### Where the card goes

- **`deck`**, **`model`**, **`tags`** — the deck, the note type and the tags
  for new cards. The note type needs the fields `Key`, `Word`, `Context`,
  `FrontContext`, `Back`, `BackDefOnly`, `Reverse`, `VocabAudio` and
  `Context Audio`; **Tools › AnkiPop › Check setup** tells you whether yours
  does, and **Create the deck and note type** makes a matching pair from the
  copy that ships with this add-on.
- **`download_audio`** — fetch the pronunciation mp3 into your media folder.

### Catching words

- **`listen_on_start`** — install and arm the mouse hook when Anki opens.
  Setting it to `false` leaves you Tools › AnkiPop › Look up a word, and not
  much else: catching double-clicks is what this add-on is for. If a global
  mouse hook inside Anki is not something you want, the
  [standalone version](https://github.com/shhschen/AnkiPop) runs the same
  hook from its own process, so a fault there costs you that tool instead of
  your Anki session — at the price of needing AnkiConnect, which listens on
  localhost.
- **`settle`** — seconds to wait after the double-click before sending
  Ctrl+C. Raise it if a slow application keeps missing the selection.
- **`copy_timeout`** — how long to wait for the clipboard to change before
  giving up on a double-click.
- **`max_words`** — the longest selection still treated as a lookup.
- **`restore_clipboard`** — put back whatever the clipboard held before.

### Looks

- **`ui_scale`** — size of the lookup window, 0.8 to 2.2. The `A−`/`A+`
  buttons in that window and Ctrl+`+` / Ctrl+`-` / Ctrl+`0` write it, so you
  normally never edit it here.

Changes take effect on the next lookup; `listen_on_start` and `settle` need
Anki restarted, or the hook toggled off and on.
