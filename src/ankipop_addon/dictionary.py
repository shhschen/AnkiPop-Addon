"""
Vendored from AnkiPop (https://github.com/shhschen/AnkiPop), MIT.

An Anki add-on has to ship as one self-contained folder, so the modules
that have nothing to do with the user interface are copied in rather
than imported. Keep edits here in step with the original; see SYNC.md.
"""

"""Merriam-Webster lookups, normalised into one small shape.

Two backends:

  api      Merriam-Webster's Developer API (dictionaryapi.com). Needs a free
           key. This is the supported path: it is JSON, it is stable, and it
           is what M-W actually offers for programmatic use.

  scrape   Parse www.merriam-webster.com. No key, but the site sits behind
           Cloudflare, which answers a burst of requests with a 403 bot
           challenge -- we have already been bitten by that when backfilling
           audio. Fine for the occasional lookup, not for a tool you click
           all day. Kept so the program does something useful before a key
           is set up.

Both produce an `Entry`:

    word       headword as M-W spells it
    pron       pronunciation (M-W respelling, e.g. per-spuh-KAY-shuhs)
    pos        part of speech
    defs       [str, ...]  light HTML, <em> preserved
    examples   [str, ...]  plain text, no markup (see note below)
    audio_url  str or None
    link       the merriam-webster.com page for a footer credit

Why examples are plain text: Anki's phrase search is defeated by any inline
tag between the words, so a sentence wrapped in <em> stops being findable by
searching the phrase. The card template colours the target word itself, from
the Word field, so the sentence does not need markup of its own.
"""

import html
import json
import os
import re
import shutil
import subprocess
import tempfile
import unicodedata
import urllib.error
import urllib.parse
import urllib.request

API_ROOT = "https://dictionaryapi.com/api/v3/references"
AUDIO_ROOT = "https://media.merriam-webster.com/audio/prons/en/us/mp3"
PAGE_ROOT = "https://www.merriam-webster.com/dictionary/"

HEADERS = {
    "User-Agent": ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                   "AppleWebKit/537.36 (KHTML, like Gecko) "
                   "Chrome/140.0.0.0 Safari/537.36"),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9",
}

CURL = shutil.which("curl") or shutil.which("curl.exe")

# Markers of a Cloudflare interstitial, which arrives with HTTP 200.
_CHALLENGE = re.compile(
    rb"Just a moment\.\.\.|cf-browser-verification|/cdn-cgi/challenge-platform")


class LookupError_(Exception):
    """Lookup failed for a reason worth showing the user."""


class Throttled(LookupError_):
    """Merriam-Webster refused the request (rate limit or bot challenge)."""


class NotFound(LookupError_):
    """No entry. `suggestions` holds M-W's spelling suggestions, if any."""

    def __init__(self, word, suggestions=None):
        super().__init__("no Merriam-Webster entry for %r" % word)
        self.word = word
        self.suggestions = suggestions or []


class Entry(object):
    __slots__ = ("word", "pron", "pos", "defs", "examples", "audio_url",
                 "link", "source")

    def __init__(self, word, pron="", pos="", defs=None, examples=None,
                 audio_url=None, link="", source=""):
        self.word = word
        self.pron = pron
        self.pos = pos
        self.defs = defs or []
        self.examples = examples or []
        self.audio_url = audio_url
        self.link = link or (PAGE_ROOT + urllib.parse.quote(word))
        self.source = source

    def __repr__(self):
        return "<Entry %s (%s) %d defs %d ex>" % (
            self.word, self.pos, len(self.defs), len(self.examples))


# ------------------------------------------------------------------ fetch ---
def _fetch_via_curl(url, timeout):
    handle, path = tempfile.mkstemp(prefix="ankipop_", suffix=".tmp")
    os.close(handle)
    try:
        cmd = [CURL, "-sS", "-L", "--compressed", "--max-time", str(int(timeout)),
               "-o", path, "-w", "%{http_code}"]
        for key, value in HEADERS.items():
            cmd += ["-H", "%s: %s" % (key, value)]
        cmd.append(url)
        done = subprocess.run(cmd, capture_output=True, text=True,
                              timeout=timeout + 10)
        status = int(done.stdout.strip() or 0)
        with open(path, "rb") as fh:
            return status, fh.read()
    finally:
        try:
            os.unlink(path)
        except OSError:
            pass


def _fetch_via_urllib(url, timeout):
    req = urllib.request.Request(url, headers=HEADERS)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.getcode(), resp.read()
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read()


def fetch(url, timeout=25):
    """GET a URL, preferring the system curl.

    Python's TLS fingerprint is one of the things Cloudflare scores, and
    merriam-webster.com rejects it often enough that curl is the better
    first choice. urllib is the fallback when curl is missing.
    """
    if CURL:
        status, body = _fetch_via_curl(url, timeout)
    else:
        status, body = _fetch_via_urllib(url, timeout)
    if status in (403, 429, 503):
        raise Throttled("Merriam-Webster answered HTTP %d" % status)
    if status != 200:
        raise LookupError_("HTTP %d from %s" % (status, url))
    # Cloudflare serves its interstitial with HTTP 200. Without this check
    # the challenge page parses as an entry with no definitions, and the
    # user is told the word does not exist when it does.
    if _CHALLENGE.search(body[:4096]):
        raise Throttled("Merriam-Webster served a bot-check page instead of "
                        "the entry")
    return body


# --------------------------------------------------------- M-W text markup --
# M-W wraps formatting in curly tokens. The link-ish ones carry their display
# text first, so keeping the first pipe-separated field is almost always the
# right answer: {sx|keen||} -> keen, {d_link|bear|bear:1} -> bear.
_LINKY = re.compile(
    r"\{(?:sx|dxt|d_link|a_link|i_link|et_link|mat|dx_def|ma)\|([^|}]*)"
    r"(?:\|[^}]*)?\}")
# A whole cross-reference block, pointer and all.
_DX_BLOCK = re.compile(r"\{dx(?:_def|_ety)?\}.*?\{/dx(?:_def|_ety)?\}",
                       re.S)
_ITALIC_OPEN = re.compile(r"\{(?:it|wi|phrase|qword|parahw)\}")
_ITALIC_CLOSE = re.compile(r"\{/(?:it|wi|phrase|qword|parahw)\}")
_LEFTOVER = re.compile(r"\{/?[a-z_]+(?:\|[^}]*)?\}")

_ENTITIES = {
    "{ldquo}": "\u201c", "{rdquo}": "\u201d",
    "{lsquo}": "\u2018", "{rsquo}": "\u2019",
    "{bc}": ": ", "{dash}": "\u2014",
}


def mw_text(raw, keep_italics=True):
    """Merriam-Webster markup -> text (optionally with <em> kept)."""
    if not raw:
        return ""
    # {dx}...{/dx} and friends wrap a "see also" pointer. Keeping the words
    # inside leaves a card reading "...affectedly see affected mournful".
    out = _DX_BLOCK.sub("", raw)
    for token, repl in _ENTITIES.items():
        out = out.replace(token, repl)
    # Link text often carries M-W's own entry id ("affected:2"); the number
    # is navigation, not something to read off a card.
    out = _LINKY.sub(lambda m: re.sub(r":\d+[a-z]?$", "", m.group(1)), out)
    if keep_italics:
        out = _ITALIC_OPEN.sub("<em>", out)
        out = _ITALIC_CLOSE.sub("</em>", out)
    else:
        out = _ITALIC_OPEN.sub("", out)
        out = _ITALIC_CLOSE.sub("", out)
    out = _LEFTOVER.sub("", out)
    out = re.sub(r"\s+", " ", out).strip()
    out = re.sub(r"^[:\s]+", "", out)
    return out


def deaccent(text):
    """"vis-à-vis" -> "vis-a-vis", leaving everything else alone."""
    decomposed = unicodedata.normalize("NFD", text)
    return "".join(c for c in decomposed if not unicodedata.combining(c))


def fold(text):
    """Headword comparison key: no accents, no case, hyphen == space."""
    return re.sub(r"\s+", " ", deaccent(text).lower().replace("-", " ")).strip()


def audio_url_from_token(token):
    """Build the mp3 URL for a `sound.audio` value.

    The subdirectory rule is M-W's, documented under prs in their JSON
    reference: "bix" and "gg" prefixes get their own folders, anything
    starting with a digit or punctuation goes under "number", everything
    else under its first letter.
    """
    if not token:
        return None
    if token.startswith("bix"):
        sub = "bix"
    elif token.startswith("gg"):
        sub = "gg"
    elif not token[0].isalpha():
        sub = "number"
    else:
        sub = token[0]
    return "%s/%s/%s.mp3" % (AUDIO_ROOT, sub, token)


# -------------------------------------------------------------- API backend --
def _walk_sseq(sseq, defs, examples, limit_ex=6):
    """Pull definition text and verbal illustrations out of a sense sequence.

    sseq is nested lists of ["sense", {...}] / ["pseq", [...]] / ["bs", {...}]
    pairs, several levels deep and not uniformly shaped, so recurse over
    anything list-like rather than assuming a depth.
    """
    if isinstance(sseq, dict):
        # Senses use "dt", the synonym discussion uses "pt" and run-ons use
        # "utxt", but the payload inside is the same list of typed pairs.
        dt = sseq.get("dt") or sseq.get("pt") or sseq.get("utxt")
        if isinstance(dt, list):
            for item in dt:
                if not isinstance(item, list) or not item:
                    continue
                kind = item[0]
                if kind == "text":
                    text = mw_text(item[1] if len(item) > 1 else "")
                    if text:
                        defs.append(text)
                elif kind == "vis" and len(item) > 1:
                    for vis in item[1]:
                        if len(examples) >= limit_ex:
                            break
                        sentence = mw_text(vis.get("t", ""),
                                           keep_italics=False)
                        if sentence:
                            examples.append(sentence)
        # Keep descending. "sseq" is the one that matters most: a `def`
        # element is {"sseq": [...]}, so stopping at the dict would throw
        # away every sense and every example in the entry.
        for key in ("sseq", "sdsense", "sense", "bs", "pseq", "sen", "utxt"):
            child = sseq.get(key)
            if isinstance(child, (dict, list)):
                _walk_sseq(child, defs, examples, limit_ex)
        return
    if isinstance(sseq, list):
        for item in sseq:
            _walk_sseq(item, defs, examples, limit_ex)


def _entry_from_api(raw, wanted):
    hwi = raw.get("hwi") or {}
    headword = (hwi.get("hw") or wanted).replace("*", "")

    pron, audio = "", None
    for pr in (hwi.get("prs") or []):
        if not pron:
            pron = pr.get("mw", "")
        sound = pr.get("sound") or {}
        if sound.get("audio") and not audio:
            audio = audio_url_from_token(sound["audio"])
        if pron and audio:
            break

    defs, examples = [], []
    _walk_sseq(raw.get("def") or [], defs, examples)

    # Plenty of entries carry no `vis` of their own -- "perspicacious" is
    # one -- but the synonym discussion and the run-ons do. Those blocks
    # also illustrate the *other* synonyms, so filter by the headword:
    # "an astute player of party politics" sits in the same array and has
    # nothing to do with the word being looked up.
    if len(examples) < 4:
        extra = []
        _walk_sseq(raw.get("syns") or [], [], extra, limit_ex=12)
        _walk_sseq(raw.get("uros") or [], [], extra, limit_ex=12)
        stem = _stem_of(headword)
        for sentence in extra:
            if stem and stem in sentence.lower() and sentence not in examples:
                examples.append(sentence)

    # shortdef is M-W's own one-line summary; put it first, it is almost
    # always the one worth putting on a card.
    short = [mw_text(s) for s in (raw.get("shortdef") or []) if s]
    ordered, plain_seen = [], []
    for text in short + defs:
        key = re.sub(r"[^a-z0-9 ]+", " ", re.sub(r"<[^>]+>", "", text).lower())
        key = re.sub(r"\s+", " ", key).strip()
        if not key:
            continue
        # shortdef and the sense text usually say the same thing in slightly
        # different punctuation, and M-W splits a compound sense into its
        # halves as well -- so drop anything already contained in a
        # definition we kept, rather than only exact repeats.
        if any(key in kept or kept in key for kept in plain_seen):
            continue
        plain_seen.append(key)
        ordered.append(text)

    return Entry(
        word=headword,
        pron=pron,
        pos=raw.get("fl", ""),
        defs=ordered[:8],
        examples=examples[:6],
        audio_url=audio,
        link=PAGE_ROOT + urllib.parse.quote(headword),
        source="api",
    )


def _dro_entry(raw, wanted):
    """An idiom or phrasal entry hiding in a headword's run-ons (`dros`).

    "bite the bullet" has no entry of its own; it lives under "bite". Worth
    checking, because it is exactly the kind of thing you double-click.
    """
    target = wanted.lower().replace("-", " ")
    for dro in (raw.get("dros") or []):
        phrase = (dro.get("drp") or "").lower().replace("-", " ")
        if phrase != target:
            continue
        defs, examples = [], []
        _walk_sseq(dro.get("def") or [], defs, examples)
        if not defs:
            continue
        return Entry(word=dro.get("drp", wanted), pron="",
                     pos=dro.get("gram", "idiom"),
                     defs=defs[:8], examples=examples[:6], audio_url=None,
                     link=PAGE_ROOT + urllib.parse.quote(wanted),
                     source="api")
    return None


def _raw_api(word, key, reference, timeout):
    url = "%s/%s/json/%s?key=%s" % (
        API_ROOT, reference, urllib.parse.quote(word), urllib.parse.quote(key))
    body = fetch(url, timeout=timeout)
    try:
        return json.loads(body.decode("utf-8", "replace"))
    except ValueError:
        raise LookupError_("Merriam-Webster returned something that is not "
                           "JSON -- is the API key right?")


def lookup_api(word, key, reference="collegiate", timeout=20):
    data = _raw_api(word, key, reference, timeout)

    # The API indexes accented headwords under their plain-ASCII spelling:
    # asking for "vis-à-vis" returns only spelling suggestions, while
    # "vis-a-vis" returns the entry -- whose own headword is "vis-à-vis".
    if (not data or isinstance(data[0], str)) and deaccent(word) != word:
        retry = _raw_api(deaccent(word), key, reference, timeout)
        if retry and not isinstance(retry[0], str):
            data = retry

    if not data:
        raise NotFound(word)
    if isinstance(data[0], str):
        raise NotFound(word, suggestions=data[:8])

    target = fold(word)
    exact, fallback = [], []
    for raw in data:
        if not isinstance(raw, dict):
            continue
        hw = ((raw.get("hwi") or {}).get("hw") or "")
        if fold(hw.replace("*", "")) == target:
            exact.append(raw)
        else:
            stems = ((raw.get("meta") or {}).get("stems") or [])
            if any(fold(s) == target for s in stems):
                fallback.append(raw)

    # Every entry whose headword really is this word, not just the first.
    # "sail" has two -- a noun and a verb -- and returning only the noun
    # quietly decided for the user which half of the word they meant. The
    # phrases the API also sends back ("set sail", "solar sail") have
    # headwords of their own and are not senses of this word, so they are
    # already excluded above.
    found = []
    for raw in exact + fallback:
        entry = _entry_from_api(raw, word)
        if entry.defs:
            found.append(entry)
    if found:
        # Homographs share a pronunciation, and M-W only prints it on the
        # first: sail:2 (the verb) carries no prs at all. Without this the
        # verb card would come out with no audio and no respelling even
        # though the word is pronounced exactly like the noun.
        for entry in found[1:]:
            if not entry.pron:
                entry.pron = found[0].pron
            if not entry.audio_url:
                entry.audio_url = found[0].audio_url
        return found

    # Nothing matched the headword: maybe it is a run-on phrase.
    for raw in data:
        if isinstance(raw, dict):
            dro = _dro_entry(raw, word)
            if dro:
                return [dro]
    # An inflected form that only showed up via stems, with no usable sense.
    for raw in data:
        if isinstance(raw, dict):
            entry = _entry_from_api(raw, word)
            if entry.defs:
                return [entry]
    raise NotFound(word)


# ----------------------------------------------------------- scrape backend --
_TAG = re.compile(r"<[^>]+>")

# "(see affected entry 2 sense 1a)" and a bare "sense 1" left behind by a
# cross-reference link: navigation, not meaning.
_SEE_REF = re.compile(
    r"\s*\((?:see|compare)\b[^)]*\)|\s+sense\s+\d+[a-z]?(?=[\s,:;.]|$)", re.I)

# Words M-W uses to introduce a sub-sense that lives in its own block.
_DIVIDERS = ("especially", "specifically", "also", "broadly", "or")


def _plain(fragment):
    """HTML fragment -> text. The zero-width spaces are M-W's syllable
    breaks, which must go or they end up inside the card."""
    text = html.unescape(_TAG.sub("", fragment))
    return text.replace("\xa0", " ").replace("\u200b", "").strip()


def merge_defs(texts):
    """Clean up scraped definition fragments and rejoin split senses.

    M-W renders a sub-sense in a block of its own, so a sense that ends on
    a divider word -- "mournful especially" -- has had the rest of itself
    split into the next block. Left alone the card gets a definition that
    stops mid-thought. Rejoining with " : " reproduces what the page shows.
    """
    out = []
    for text in texts:
        text = _SEE_REF.sub("", text)
        text = re.sub(r"\s+", " ", text)
        text = re.sub(r"^[:\s]+", "", text).strip(" :")
        if not text:
            continue
        previous = out[-1].lower().split() if out else []
        # Compare the last *word*, not a suffix: "color" ends with "or".
        if previous and previous[-1] in _DIVIDERS:
            out[-1] = out[-1] + " : " + text
        elif text not in out:
            out.append(text)
    return out


def _stem_of(word):
    """A prefix long enough to recognise inflections of `word`."""
    first = word.strip().split()[0].lower() if word.strip() else ""
    return first[:max(4, int(len(first) * 0.6))]


_SPAN_TAG = re.compile(r"<(/?)span\b[^>]*>", re.I)
_SPAN_OPEN = re.compile(r'<span class="([^"]*)"[^>]*>', re.I)


def _span_extent(markup, start):
    """(what is inside a <span> whose opening tag ended at `start`, index past its close).

    Splitting on the first `</span>` is not good enough: M-W marks the
    headword inside its own example sentences, so in

        <span class="ex-sent has-aq sents">... emblems of
          <span class="mw_t_wi">fawning</span> yet fickle fandom ...</span>

    the first close belongs to the inner span and the sentence comes back
    cut in half -- or, after the length filter, not at all. Counting opens
    against closes gets the whole thing.
    """
    depth = 1
    for tag in _SPAN_TAG.finditer(markup, start):
        depth += -1 if tag.group(1) else 1
        if depth == 0:
            return markup[start:tag.start()], tag.end()
    return markup[start:], len(markup)


def _span_body(markup, start):
    return _span_extent(markup, start)[0]


def _drop_spans(markup, wanted):
    """`markup` without any <span> carrying the class `wanted`, contents and all."""
    kept, pos = [], 0
    for m in _SPAN_OPEN.finditer(markup):
        if m.start() < pos:
            continue                      # inside a span already dropped
        if wanted not in m.group(1).split():
            continue
        kept.append(markup[pos:m.start()])
        pos = _span_extent(markup, m.end())[1]
    kept.append(markup[pos:])
    return "".join(kept)


def _scrape_examples(tail, headword):
    """Example sentences, best first.

    Two kinds live on the page: the dictionary's own illustrations (class
    `no-aq`) and dated citations from the web (`has-aq`). The first kind
    reads far better on a card.

    A citation carries its source in a nested span marked `aq` -- where
    "—Chicago Tribune, 3 Jan. 2025" lives -- which is cut out, contents
    and all: it is not part of the sentence and has no place on a card.
    M-W serves two shapes for the sentence itself, one wrapping it in an
    inner `t` span and one leaving it bare, so this takes whatever the
    `ex-sent` span contains rather than looking for the inner one.

    Everything is filtered against the headword, because M-W also prints
    example sentences for each *synonym* in the thesaurus block -- "an
    astute player of party politics" sits a few hundred bytes from the
    entry for "perspicacious" and has nothing to do with it.
    """
    stem = _stem_of(headword)
    clean, cited = [], []
    for m in re.finditer(r'<span class="([^"]*\bex-sent\b[^"]*)"[^>]*>', tail):
        classes = m.group(1).split()
        if "aq" in classes:
            continue                      # the attribution, not the sentence
        body = _span_body(tail, m.end())
        body = _drop_spans(body, "aq")            # "-- Vulture, 10 Nov. 2026"
        body = _drop_spans(body, "thread-anchor")
        text = re.sub(r"\s+", " ", _plain(body)).strip()
        if not (12 < len(text) < 220):
            continue
        if stem and stem not in text.lower():
            continue
        (cited if "has-aq" in classes else clean).append(text)

    seen, out = set(), []
    for text in clean + cited:
        if text.lower() not in seen:
            seen.add(text.lower())
            out.append(text)
    return out


def _scrape_entry(tail, headword, word):
    """One homograph's worth of the page -> an Entry."""
    pos = ""
    m = re.search(r'<h2 class="parts-of-speech[^"]*">(.*?)</h2>', tail, re.S)
    if m:
        pos = re.sub(r"\s*\(.*?\)\s*$", "", _plain(m.group(1))).strip()

    # Pronunciation and audio both hang off the play-pron anchor, which
    # carries the IPA as its text and the audio file in data-dir/data-file.
    pron, audio = "", None
    m = re.search(r'<a [^>]*class="[^"]*play-pron-v2[^"]*"[^>]*>', tail)
    if m:
        tag = m.group(0)
        f = re.search(r'data-file="([^"]+)"', tag)
        d = re.search(r'data-dir="([^"]+)"', tag)
        if f and d:
            audio = "%s/%s/%s.mp3" % (AUDIO_ROOT, d.group(1), f.group(1))
        after = tail[m.end():]
        cut = after.find("<svg")
        pron = _plain(after[:cut if cut >= 0 else 160])
    if not audio:
        m = re.search(r"dir=([A-Za-z0-9_.-]+)&(?:amp;)?file=([A-Za-z0-9_.-]+)",
                      tail)
        if m:
            audio = "%s/%s/%s.mp3" % (AUDIO_ROOT, m.group(1), m.group(2))

    raw_defs = []
    for chunk in tail.split('<span class="dtText">')[1:12]:
        # Stop before anything that is not part of the definition itself.
        for marker in ('<span class="sub-content-thread',
                       '<span class="ex-sent', "</div>"):
            p = chunk.find(marker)
            if p >= 0:
                chunk = chunk[:p]
        raw_defs.append(_plain(chunk))
    defs = merge_defs(raw_defs)

    if not defs:
        return None
    return Entry(word=headword, pron=pron, pos=pos, defs=defs[:8],
                 examples=_scrape_examples(tail, headword)[:6],
                 audio_url=audio,
                 link=PAGE_ROOT + urllib.parse.quote(word), source="scrape")


def lookup_scrape(word, timeout=25):
    """All of a word's entries from the website, one per part of speech.

    The page marks each homograph with id="dictionary-entry-N" -- "sail"
    has two, a noun and a verb -- so split on those rather than parsing the
    whole page as one entry and silently keeping only the first sense.
    """
    page = fetch(PAGE_ROOT + urllib.parse.quote(word),
                 timeout=timeout).decode("utf-8", "replace")

    head = re.search(r'<h1 class="hword">(.*?)</h1>', page, re.S)
    if not head:
        raise NotFound(word)
    headword = _plain(head.group(1))

    starts = [m.start() for m in
              re.finditer(r'id="dictionary-entry-\d+"', page)]
    if not starts:
        starts = [head.end()]
    blocks = [page[a:b] for a, b in zip(starts, starts[1:] + [len(page)])]

    found = []
    for block in blocks:
        entry = _scrape_entry(block, headword, word)
        if entry:
            found.append(entry)
    if not found:
        # Some pages put the senses outside those divs; try the whole page
        # rather than reporting a word that plainly exists as missing.
        entry = _scrape_entry(page[head.end():], headword, word)
        if entry:
            found.append(entry)
    if not found:
        raise NotFound(word)
    # Same as the API path: the page prints the pronunciation once, on the
    # first homograph, because they all share it.
    for entry in found[1:]:
        if not entry.pron:
            entry.pron = found[0].pron
        if not entry.audio_url:
            entry.audio_url = found[0].audio_url
    return found


# ------------------------------------------------------------------ facade --
def lookup(word, settings):
    """Look `word` up using whichever backend the settings allow.

    Returns a **list** of entries, one per part of speech, most likely
    first -- "sail" comes back as a noun and a verb. Returning only the
    first would decide for the reader which half of the word they meant.

    `settings` is the dict from config.py. With an API key present the API
    is tried first and scraping only covers a hard failure; with no key we
    go straight to scraping.
    """
    key = (settings.get("mw_api_key") or "").strip()
    references = settings.get("mw_references") or ["collegiate"]
    errors = []

    if key:
        for reference in references:
            try:
                return lookup_api(word, key, reference=reference)
            except NotFound as exc:
                errors.append(exc)
            except LookupError_ as exc:
                errors.append(exc)
        # A NotFound from every reference is a real answer, not a failure.
        if errors and all(isinstance(e, NotFound) for e in errors):
            raise errors[0]

    if settings.get("allow_scrape", True):
        try:
            return lookup_scrape(word)
        except LookupError_ as exc:
            errors.append(exc)

    if errors:
        raise errors[0]
    raise LookupError_("no lookup backend is configured")
