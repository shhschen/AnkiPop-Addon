"""Tests for the parts that have no network and no Anki.

    python -m unittest discover -s tests

Everything here is pure data in, data out: selection filtering, M-W's curly
markup, the audio URL rule, the sense-sequence walk, and the card fields.
"""

import os
import sys
import types
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "src", "ankipop_addon")

# Load the add-on's modules without running its __init__.py, which imports
# aqt and therefore only works inside Anki. Registering a stand-in package
# with a __path__ is enough for the relative imports inside them to resolve.
_pkg = types.ModuleType("ankipop_addon")
_pkg.__path__ = [SRC]
sys.modules.setdefault("ankipop_addon", _pkg)

from ankipop_addon import dictionary as mw            # noqa: E402
from ankipop_addon import notes as anki               # noqa: E402
from ankipop_addon.catcher import clean_selection     # noqa: E402


class TestCleanSelection(unittest.TestCase):
    def test_plain_word(self):
        self.assertEqual(clean_selection("perspicacious"), "perspicacious")

    def test_strips_punctuation_and_space(self):
        self.assertEqual(clean_selection("  quorum,  "), "quorum")
        self.assertEqual(clean_selection('"gland."'), "gland")

    def test_keeps_accents(self):
        # JS \b and ASCII \w both fail on these; our own letter class must not.
        self.assertEqual(clean_selection("\u00e9lan"), "\u00e9lan")
        self.assertEqual(clean_selection("m\u00e9tier"), "m\u00e9tier")

    def test_keeps_hyphen_and_apostrophe(self):
        self.assertEqual(clean_selection("wabi-sabi"), "wabi-sabi")
        self.assertEqual(clean_selection("ne'er"), "ne'er")

    def test_short_phrase(self):
        self.assertEqual(clean_selection("bon vivant"), "bon vivant")

    def test_rejects_long_phrase(self):
        self.assertIsNone(clean_selection("the quick brown fox jumps"))

    def test_rejects_non_words(self):
        for junk in ("", "   ", "3", "42", "a", "C:\\Users\\x", "foo()",
                     "a\tb", "line one\nline two", "x" * 60, "<div>"):
            self.assertIsNone(clean_selection(junk), junk)

    def test_respects_max_words(self):
        self.assertIsNone(clean_selection("bon vivant", max_words=1))


class TestMarkup(unittest.TestCase):
    def test_bold_colon(self):
        self.assertEqual(mw.mw_text("{bc}keen of mind"), "keen of mind")

    def test_italics_kept_or_dropped(self):
        raw = "to {it}bite{/it} the bullet"
        self.assertEqual(mw.mw_text(raw), "to <em>bite</em> the bullet")
        self.assertEqual(mw.mw_text(raw, keep_italics=False),
                         "to bite the bullet")

    def test_link_tokens_keep_their_text(self):
        self.assertEqual(mw.mw_text("{sx|keen||}"), "keen")
        self.assertEqual(mw.mw_text("see {d_link|bear|bear:1}"), "see bear")
        self.assertEqual(mw.mw_text("{dxt|rock and roll|rock and roll|}"),
                         "rock and roll")

    def test_quotes(self):
        self.assertEqual(mw.mw_text("{ldquo}hi{rdquo}"), "\u201chi\u201d")

    def test_unknown_tokens_are_dropped(self):
        self.assertEqual(mw.mw_text("{sup}2{/sup}word {wi}x{/wi}",
                                    keep_italics=False), "2word x")

    def test_collapses_whitespace(self):
        self.assertEqual(mw.mw_text("a   b\n c"), "a b c")

    def test_drops_a_cross_reference_block(self):
        # Keeping the words inside leaves "...affectedly see affected mournful".
        self.assertEqual(
            mw.mw_text("exaggeratedly or affectedly "
                       "{dx_def}see {dxt|affected:2||}{/dx_def} mournful"),
            "exaggeratedly or affectedly mournful")

    def test_link_text_loses_the_entry_id(self):
        self.assertEqual(mw.mw_text("compare {d_link|bear:2|bear:2}"),
                         "compare bear")


class TestFolding(unittest.TestCase):
    """Merriam-Webster indexes accented headwords under plain ASCII."""

    def test_deaccent(self):
        self.assertEqual(mw.deaccent("vis-\u00e0-vis"), "vis-a-vis")
        self.assertEqual(mw.deaccent("\u00e9lan"), "elan")
        self.assertEqual(mw.deaccent("m\u00e9tier"), "metier")

    def test_deaccent_leaves_plain_words_alone(self):
        self.assertEqual(mw.deaccent("perspicacious"), "perspicacious")

    def test_fold_ignores_case_accent_and_hyphen(self):
        self.assertEqual(mw.fold("Vis-\u00c0-Vis"), mw.fold("vis a vis"))
        self.assertEqual(mw.fold("kith-and-kin"), "kith and kin")


class TestMergeDefs(unittest.TestCase):
    """The scraper's definition assembly, which the website's nesting makes
    more awkward than it looks."""

    def test_rejoins_a_split_sense(self):
        # What the "lugubrious" page actually produces, in two blocks.
        self.assertEqual(
            mw.merge_defs(["mournful especially",
                           "exaggeratedly or affectedly mournful"]),
            ["mournful especially : exaggeratedly or affectedly mournful"])

    def test_divider_must_be_a_whole_word(self):
        # "color" ends with the letters "or" but is not a divider.
        self.assertEqual(mw.merge_defs(["a shade of color", "a hue"]),
                         ["a shade of color", "a hue"])

    def test_strips_cross_references(self):
        self.assertEqual(
            mw.merge_defs(["exaggeratedly or affectedly "
                           "(see affected entry 2 sense 1a) mournful"]),
            ["exaggeratedly or affectedly mournful"])

    def test_strips_a_bare_sense_reference(self):
        self.assertEqual(
            mw.merge_defs(["mournful sense 1 especially", "dismal"]),
            ["mournful especially : dismal"])

    def test_keeps_the_word_sense_when_it_is_prose(self):
        self.assertEqual(mw.merge_defs(["a sense of unease"]),
                         ["a sense of unease"])

    def test_strips_leading_colon_and_blanks(self):
        self.assertEqual(mw.merge_defs([": keen", "   ", ""]), ["keen"])

    def test_deduplicates(self):
        self.assertEqual(mw.merge_defs(["keen", "keen"]), ["keen"])


class TestAudioUrl(unittest.TestCase):
    """The four cases in M-W's own documentation for the prs subdirectory."""

    def test_first_letter(self):
        self.assertEqual(
            mw.audio_url_from_token("pajama02"),
            "https://media.merriam-webster.com/audio/prons/en/us/mp3/p/"
            "pajama02.mp3")

    def test_number_prefix(self):
        self.assertEqual(
            mw.audio_url_from_token("3d000001"),
            "https://media.merriam-webster.com/audio/prons/en/us/mp3/number/"
            "3d000001.mp3")

    def test_bix_prefix(self):
        self.assertTrue(
            mw.audio_url_from_token("bixschw").endswith("/bix/bixschw.mp3"))

    def test_gg_prefix(self):
        self.assertTrue(
            mw.audio_url_from_token("ggtest1").endswith("/gg/ggtest1.mp3"))

    def test_punctuation_prefix(self):
        self.assertTrue(
            mw.audio_url_from_token("_word").endswith("/number/_word.mp3"))

    def test_empty(self):
        self.assertIsNone(mw.audio_url_from_token(""))
        self.assertIsNone(mw.audio_url_from_token(None))


SAMPLE = {
    "meta": {"id": "perspicacious", "stems": ["perspicacious"]},
    "hwi": {
        "hw": "per*spi*ca*cious",
        "prs": [{"mw": "\u02ccp\u0259r-sp\u0259-\u02c8k\u0101-sh\u0259s",
                 "sound": {"audio": "perspi01", "ref": "c", "stat": "1"}}],
    },
    "fl": "adjective",
    "def": [{"sseq": [[["sense", {
        "dt": [["text", "{bc}of acute mental vision or discernment {bc}"
                        "{sx|keen||}"],
               ["vis", [{"t": "a {wi}perspicacious{/wi} observer of politics"},
                        {"t": "her {wi}perspicacious{/wi} grandmother"}]]]
    }]]]}],
    "shortdef": ["of acute mental vision or discernment : keen"],
}


class TestApiEntry(unittest.TestCase):
    def setUp(self):
        self.entry = mw._entry_from_api(SAMPLE, "perspicacious")

    def test_headword_loses_syllable_dots(self):
        self.assertEqual(self.entry.word, "perspicacious")

    def test_part_of_speech_and_pron(self):
        self.assertEqual(self.entry.pos, "adjective")
        self.assertTrue(self.entry.pron.startswith("\u02cc"))

    def test_audio(self):
        self.assertTrue(self.entry.audio_url.endswith("/p/perspi01.mp3"))

    def test_shortdef_first_and_deduplicated(self):
        self.assertEqual(self.entry.defs[0],
                         "of acute mental vision or discernment : keen")
        self.assertEqual(len(self.entry.defs), 1,
                         "shortdef and the sense text say the same thing")

    def test_examples_are_plain_text(self):
        self.assertEqual(self.entry.examples,
                         ["a perspicacious observer of politics",
                          "her perspicacious grandmother"])
        for sentence in self.entry.examples:
            self.assertNotIn("<", sentence)

    def test_dro_phrase(self):
        raw = {"hwi": {"hw": "bite"}, "dros": [{
            "drp": "bite the bullet",
            "def": [{"sseq": [[["sense", {"dt": [
                ["text", "{bc}to accept something difficult"]]}]]]}],
        }]}
        entry = mw._dro_entry(raw, "bite the bullet")
        self.assertIsNotNone(entry)
        self.assertEqual(entry.word, "bite the bullet")
        self.assertEqual(entry.defs, ["to accept something difficult"])
        self.assertIsNone(mw._dro_entry(raw, "chew the fat"))


TWO_POS = [
    {"meta": {"id": "sail:1", "stems": ["sail"]},
     "hwi": {"hw": "sail",
             "prs": [{"mw": "\u02c8s\u0101l",
                      "sound": {"audio": "sail0001"}}]},
     "fl": "noun", "hom": 1,
     "shortdef": ["an extent of fabric by means of which wind propels a ship"]},
    # The verb carries no prs at all: homographs share a pronunciation and
    # Merriam-Webster prints it once, on the first.
    {"meta": {"id": "sail:2", "stems": ["sail", "sailed"]},
     "hwi": {"hw": "sail"}, "fl": "verb", "hom": 2,
     "shortdef": ["to travel on water in a ship"]},
    # A phrase with a headword of its own -- not a sense of "sail".
    {"meta": {"id": "set sail", "stems": ["set sail"]},
     "hwi": {"hw": "set sail"}, "fl": "phrase",
     "shortdef": ["to begin a voyage"]},
]


class TestHomographs(unittest.TestCase):
    """A word can be more than one part of speech, and the caller has to be
    able to choose: returning only the first decides for them."""

    def setUp(self):
        self._raw = mw._raw_api
        mw._raw_api = lambda *a, **k: TWO_POS

    def tearDown(self):
        mw._raw_api = self._raw

    def test_every_part_of_speech_comes_back(self):
        entries = mw.lookup_api("sail", "key")
        self.assertEqual([e.pos for e in entries], ["noun", "verb"])

    def test_phrases_with_their_own_headword_are_left_out(self):
        for entry in mw.lookup_api("sail", "key"):
            self.assertEqual(entry.word, "sail")

    def test_pronunciation_carries_to_the_later_homographs(self):
        noun, verb = mw.lookup_api("sail", "key")
        self.assertTrue(noun.pron)
        self.assertEqual(verb.pron, noun.pron)
        self.assertEqual(verb.audio_url, noun.audio_url)
        self.assertTrue(verb.audio_url.endswith("/s/sail0001.mp3"))

    def test_single_entry_still_returns_a_list_of_one(self):
        mw._raw_api = lambda *a, **k: [TWO_POS[0]]
        entries = mw.lookup_api("sail", "key")
        self.assertEqual(len(entries), 1)
        self.assertEqual(entries[0].pos, "noun")


class TestFields(unittest.TestCase):
    def setUp(self):
        self.fields = anki.build_fields(
            word="perspicacious",
            definition="of acute mental vision or discernment : keen",
            context="a perspicacious observer of politics",
            pron="per-spuh-KAY-shuhs",
            pos="adjective",
            link="https://www.merriam-webster.com/dictionary/perspicacious",
            sound_tag="[sound:mw_perspicacious.mp3]",
        )

    def test_has_every_field_of_the_note_type(self):
        self.assertEqual(
            set(self.fields),
            {"Key", "Word", "Context", "Context2", "FrontContext", "Back",
             "BackDefOnly", "Reverse", "VocabAudio", "Context Audio",
             "Context Audio 2"})

    def test_key_matches_the_wotd_convention(self):
        self.assertEqual(self.fields["Key"], "perspicacious_en_english")

    def test_front_has_the_word_but_not_the_sentence(self):
        front = self.fields["FrontContext"]
        self.assertIn('class="target-word">perspicacious<', front)
        self.assertNotIn("observer", front,
                         "the example sentence must not leak to the front")

    def test_context_stays_plain(self):
        # Anki's phrase search breaks on any inline tag between the words.
        self.assertEqual(self.fields["Context"],
                         "a perspicacious observer of politics")
        self.assertNotIn("<", self.fields["Context"])

    def test_back_carries_pron_pos_and_footer(self):
        back = self.fields["Back"]
        self.assertIn("\\per-spuh-KAY-shuhs\\", back)
        self.assertIn("adjective", back)
        self.assertIn("lookup-footer-brand", back)
        self.assertIn("audio-button-anki", back)

    def test_reverse_card_hides_the_word(self):
        # The word does appear in BackDefOnly -- inside the footer's href,
        # exactly as it does on the Word-of-the-Day cards. What must not be
        # there is anything the reader can see: the headword element and
        # the pronunciation would both give the answer away.
        back = self.fields["BackDefOnly"]
        self.assertNotIn('class="lookup-word"', back)
        self.assertNotIn("per-spuh-KAY-shuhs", back)
        visible = back.replace(
            'href="https://www.merriam-webster.com/dictionary/perspicacious"',
            "")
        self.assertNotIn(">perspicacious<", visible)

    def test_html_is_escaped(self):
        nasty = anki.build_fields(word="a<b>c", definition="x",
                                  pron='q"r', pos="<i>")
        self.assertNotIn("<b>", nasty["FrontContext"])
        self.assertIn("&lt;b&gt;", nasty["FrontContext"])


class TestSeveralPicks(unittest.TestCase):
    """The popup lets you tick more than one definition and two sentences."""

    def test_one_definition_renders_without_a_list(self):
        # The deck is nearly all one-definition cards; they must not grow
        # an <ol> around a single item just because the code can.
        fields = anki.build_fields(word="sail", definition="to travel")
        self.assertIn('class="lookup-definition">to travel<', fields["Back"])
        self.assertNotIn("lookup-definition-list", fields["Back"])

    def test_several_definitions_become_a_numbered_list(self):
        fields = anki.build_fields(word="sail",
                                   definition=["to travel", "a piece of cloth"])
        back = fields["Back"]
        self.assertIn('<ol class="lookup-definition-list">', back)
        self.assertIn("<li>to travel</li>", back)
        self.assertIn("<li>a piece of cloth</li>", back)
        # Order is the order they were ticked in, not the page's.
        self.assertLess(back.index("to travel"), back.index("a piece of cloth"))

    def test_both_sentences_land_in_their_own_field(self):
        fields = anki.build_fields(word="sail", definition="to travel",
                                   context=["We set sail.", "The boat sailed."])
        self.assertEqual(fields["Context"], "We set sail.")
        self.assertEqual(fields["Context2"], "The boat sailed.")

    def test_a_third_sentence_is_dropped(self):
        fields = anki.build_fields(word="sail", definition="to travel",
                                   context=["one", "two", "three"])
        self.assertEqual(fields["Context2"], "two")
        self.assertNotIn("three", fields["Context"] + fields["Context2"])

    def test_one_sentence_leaves_the_second_field_empty(self):
        fields = anki.build_fields(word="sail", definition="to travel",
                                   context="We set sail.")
        self.assertEqual(fields["Context"], "We set sail.")
        self.assertEqual(fields["Context2"], "")
        self.assertEqual(fields["Context Audio 2"], "")

    def test_blanks_are_not_counted_as_picks(self):
        fields = anki.build_fields(word="sail", definition=["", "to travel"],
                                   context=["", "   ", "We set sail."])
        self.assertNotIn("lookup-definition-list", fields["Back"])
        self.assertEqual(fields["Context"], "We set sail.")
        self.assertEqual(fields["Context2"], "")

    def test_no_definition_still_makes_a_card(self):
        fields = anki.build_fields(word="sail", definition=[])
        self.assertIn("(no definition)", fields["Back"])


class TestScrapedExamples(unittest.TestCase):
    """Pulling example sentences out of a dictionary page.

    Merriam-Webster serves the citations in two shapes and marks the
    headword inside the sentence, so both the span nesting and the
    attribution have to be handled or sentences come back truncated --
    or, once the length filter has had them, not at all.
    """

    # The shape with an inner `t` span.
    INNER = ('<span class="ex-sent first-child has-aq sents">'
             '<span class="t has-aq">Wind filled the '
             '<span class="mw_t_wi">sails</span> and our journey had '
             'begun.</span></span>'
             '<span class="ex-sent aq has-aq sents"><span class="aq">'
             '<span class="auth">The Atlantic</span></span></span>')

    # The shape without one -- the sentence sits straight inside.
    BARE = ('<span class="ex-sent  has-aq sents">He is surrounded by a '
            'dozen <span class="mw_t_wi">sailing</span> enthusiasts '
            'every summer.</span>'
            '<span class="ex-sent aq has-aq sents"><span class="aq">'
            '<span class="auth">Chicago Tribune</span></span></span>')

    # A dictionary illustration, same headword marking.
    ILLUSTRATION = ('<span class="ex-sent first-child no-aq sents">'
                    '<span class="ex-sent first-child t no-aq sents">'
                    'the bill <span class="mw_t_wi">sailed</span> through '
                    'the legislature</span></span>')

    def test_sentence_survives_the_marked_headword(self):
        found = mw._scrape_examples(self.INNER, "sail")
        self.assertIn("Wind filled the sails and our journey had begun.",
                      found)

    def test_citation_without_an_inner_span_is_still_found(self):
        found = mw._scrape_examples(self.BARE, "sail")
        self.assertIn("He is surrounded by a dozen sailing enthusiasts "
                      "every summer.", found)

    def test_illustration_is_not_cut_at_the_marked_word(self):
        # "the bill sailed" on its own is under the length floor, so the
        # old truncation lost this one entirely.
        found = mw._scrape_examples(self.ILLUSTRATION, "sail")
        self.assertEqual(found, ["the bill sailed through the legislature"])

    def test_the_attribution_is_not_a_sentence(self):
        found = mw._scrape_examples(self.INNER + self.BARE, "sail")
        self.assertFalse([t for t in found
                          if "Atlantic" in t or "Chicago" in t])

    def test_nesting_does_not_produce_the_same_sentence_twice(self):
        found = mw._scrape_examples(self.ILLUSTRATION, "sail")
        self.assertEqual(len(found), len(set(found)))

    def test_illustrations_come_before_citations(self):
        found = mw._scrape_examples(self.INNER + self.ILLUSTRATION, "sail")
        self.assertLess(found.index("the bill sailed through the legislature"),
                        found.index("Wind filled the sails and our journey "
                                    "had begun."))

    # What the live page really serves: the source sits in a span nested
    # *inside* the sentence's own span, not beside it.
    NESTED_AQ = ('<span class="ex-sent has-aq sents" id="hm-7692689">'
                 '<span class="thread-anchor"></span>'
                 '<span class="t has-aq">Wind filled the '
                 '<em>sails</em> and our journey had begun.</span>'
                 '<span class="aq has-aq"><span class="auth">'
                 '<span class="mdash">&mdash;</span>Jackson McHenry,'
                 '<em>Vulture</em>, 10 Nov. 2026</span></span></span>')

    def test_a_nested_attribution_is_cut_out(self):
        found = mw._scrape_examples(self.NESTED_AQ, "sail")
        self.assertEqual(found,
                         ["Wind filled the sails and our journey had begun."])

    def test_a_dash_inside_the_sentence_is_kept(self):
        # Cutting at the em dash instead of at the `aq` span would take
        # half of this one with it.
        markup = ('<span class="ex-sent has-aq sents">She is played with an '
                  'unnerving quality by James \u2014 a knowing, even '
                  '<span class="mw_t_wi">domineering</span> smile curling '
                  'around her lips.</span>')
        found = mw._scrape_examples(markup, "domineering")
        self.assertEqual(len(found), 1)
        self.assertTrue(found[0].endswith("around her lips."))

    def test_another_word_s_sentence_is_left_out(self):
        other = ('<span class="ex-sent  has-aq sents">an astute player of '
                 'party politics who never misses a trick.</span>')
        self.assertEqual(mw._scrape_examples(other, "perspicacious"), [])


class TestChoose(unittest.TestCase):
    """The rule behind the tick boxes, shared by both popups."""

    DEFS = ["to travel on water", "to move smoothly", "to begin a journey"]
    EXS = ["Wind filled the sails.", "We sailed along the coast.",
           "The bill sailed through."]

    def test_what_was_ticked_comes_back_in_order(self):
        self.assertEqual(
            anki.choose([self.DEFS[0], self.DEFS[2]], self.EXS[:2]),
            ([self.DEFS[0], self.DEFS[2]], self.EXS[:2]))

    def test_never_more_than_two_sentences(self):
        self.assertEqual(anki.choose(["x"], self.EXS)[1], self.EXS[:2])

    def test_a_typed_sentence_goes_first(self):
        _defs, sentences = anki.choose(["x"], self.EXS[:2], "  Mine.  ")
        self.assertEqual(sentences, ["Mine.", self.EXS[0]])

    def test_a_typed_sentence_is_not_repeated(self):
        _defs, sentences = anki.choose(["x"], self.EXS[:2], self.EXS[1])
        self.assertEqual(sentences, [self.EXS[1], self.EXS[0]])

    def test_nothing_ticked_falls_back_to_the_first_definition(self):
        self.assertEqual(anki.choose([], [], fallback=self.DEFS[0])[0],
                         [self.DEFS[0]])

    def test_no_fallback_means_no_definition(self):
        self.assertEqual(anki.choose([], [])[0], [])

    def test_sentences_are_optional(self):
        self.assertEqual(anki.choose(["x"], [])[1], [])


class TestRespell(unittest.TestCase):
    """M-W prints its respelling between backslashes; the API does not."""

    def test_wraps_the_bare_api_value(self):
        self.assertEqual(anki.respell("\u02c8sa\u0304l"), "\\\u02c8sa\u0304l\\")

    def test_leaves_an_already_wrapped_value_alone(self):
        # The Word of the Day feed already carries them; wrapping twice
        # would read as an escape rather than as the dictionary's notation.
        self.assertEqual(anki.respell("\\\u02c8sa\u0304l\\"), "\\\u02c8sa\u0304l\\")

    def test_nothing_in_nothing_out(self):
        self.assertEqual(anki.respell(""), "")
        self.assertEqual(anki.respell(None), "")

    def test_the_card_field_carries_them(self):
        fields = anki.build_fields(word="sail", definition="to travel",
                                   pron="\u02c8sa\u0304l")
        self.assertIn("\\\u02c8sa\u0304l\\", fields["Back"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
