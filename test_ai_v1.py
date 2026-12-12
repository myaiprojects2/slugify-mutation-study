"""Comprehensive pytest suite for python-slugify 8.0.4 (public API and CLI)."""
import io
import re
import subprocess
import sys

import pytest

import slugify as slugify_pkg
from slugify import slugify, smart_truncate
from slugify import __main__ as cli
from slugify.special import PRE_TRANSLATIONS


# --------------------------------------------------------------------------- #
# Helpers
# --------------------------------------------------------------------------- #
def run_cli(argv, monkeypatch=None, stdin=None, capsys=None):
    """Invoke cli.main with a fake argv (program name is argv[0])."""
    if monkeypatch is not None and stdin is not None:
        monkeypatch.setattr(sys, "stdin", io.StringIO(stdin))
    cli.main(["slugify"] + list(argv))
    return capsys.readouterr().out.rstrip("\n") if capsys else None


# --------------------------------------------------------------------------- #
# Package surface
# --------------------------------------------------------------------------- #
class TestPackage:
    def test_public_names(self):
        assert callable(slugify_pkg.slugify)
        assert callable(slugify_pkg.smart_truncate)
        assert isinstance(slugify_pkg.__version__, str)
        assert slugify_pkg.__version__

    def test_all_exports(self):
        exported = getattr(slugify_pkg, "__all__", ["slugify", "smart_truncate"])
        for name in ("slugify", "smart_truncate"):
            assert name in exported
            assert hasattr(slugify_pkg, name)

    def test_pre_translations_structure(self):
        assert isinstance(PRE_TRANSLATIONS, (list, tuple))
        assert PRE_TRANSLATIONS
        for item in PRE_TRANSLATIONS:
            assert len(item) == 2


# --------------------------------------------------------------------------- #
# Basic behaviour
# --------------------------------------------------------------------------- #
class TestBasics:
    @pytest.mark.parametrize(
        "text, expected",
        [
            ("Hello World", "hello-world"),
            ("hello world", "hello-world"),
            ("HELLO WORLD", "hello-world"),
            ("  leading and trailing  ", "leading-and-trailing"),
            ("multiple     spaces", "multiple-spaces"),
            ("tabs\tand\nnewlines", "tabs-and-newlines"),
            ("already-slugified", "already-slugified"),
            ("under_score", "under-score"),
            ("dots.and.more", "dots-and-more"),
            ("a--b---c", "a-b-c"),
            ("--leading-and-trailing--", "leading-and-trailing"),
            ("123 numbers 456", "123-numbers-456"),
            ("single", "single"),
            ("x", "x"),
        ],
    )
    def test_simple(self, text, expected):
        assert slugify(text) == expected

    @pytest.mark.parametrize("text", ["", " ", "   ", "---", "!!!", "@#$%^&*()", "___", "...", "\n\t"])
    def test_empty_results(self, text):
        assert slugify(text) == ""

    def test_returns_str(self):
        assert isinstance(slugify("abc"), str)
        assert isinstance(slugify(""), str)

    def test_idempotent(self):
        once = slugify("Some Title, With Stuff!! 123")
        assert slugify(once) == once

    def test_result_only_safe_chars(self):
        out = slugify("Wēird $tring & ünïcode ✓ ~ ` ' \" <b>bold</b>")
        assert re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", out)

    def test_non_string_input_raises_or_coerces(self):
        try:
            result = slugify(12345)
        except (TypeError, AttributeError):
            return
        assert result == "12345"

    def test_none_raises(self):
        with pytest.raises((TypeError, AttributeError)):
            slugify(None)


# --------------------------------------------------------------------------- #
# Special characters, punctuation and symbols
# --------------------------------------------------------------------------- #
class TestSpecialCharacters:
    @pytest.mark.parametrize(
        "text, expected",
        [
            ("C'est la vie", "c-est-la-vie"),
            ("it's", "it-s"),
            ("This is a test ---", "this-is-a-test"),
            ("one/two\\three", "one-two-three"),
            ("a+b=c", "a-b-c"),
            ("price: $10 (approx.)", "price-10-approx"),
            ("email@example.com", "email-example-com"),
            ("100%", "100"),
            ("tag #hashtag", "tag-hashtag"),
            ("question? answer!", "question-answer"),
            ("semi;colon:colon", "semi-colon-colon"),
            ("[brackets] {braces} (parens)", "brackets-braces-parens"),
            ("quote \"double\" 'single'", "quote-double-single"),
            ("tilde~caret^pipe|", "tilde-caret-pipe"),
        ],
    )
    def test_punctuation_removed(self, text, expected):
        assert slugify(text) == expected

    def test_pre_translations_ampersand(self):
        assert slugify("Tom & Jerry") == "tom-jerry"
        assert slugify("R&D") == "r-d"

    def test_pre_translations_at_and_percent_symbols_do_not_crash(self):
        for text in ("a @ b", "a % b", "a | b", "a < b > c"):
            out = slugify(text)
            assert re.fullmatch(r"[a-z0-9-]*", out)

    def test_apostrophes_inside_words(self):
        assert slugify("don't stop") == "don-t-stop" or slugify("don't stop") == "dont-stop"

    def test_emoji_removed(self):
        assert slugify("hello 😀 world") == "hello-world"
        assert slugify("😀😀😀") == ""

    def test_control_characters(self):
        assert slugify("a\x00b\x07c") in {"abc", "a-b-c"}

    def test_very_long_input(self):
        text = "word " * 5000
        out = slugify(text)
        assert out.startswith("word-word")
        assert out.count("-") == 4999

    def test_only_separators_collapsed(self):
        assert slugify("a - - - b") == "a-b"


# --------------------------------------------------------------------------- #
# Unicode / transliteration
# --------------------------------------------------------------------------- #
class TestUnicode:
    @pytest.mark.parametrize(
        "text, expected",
        [
            ("Héllo Wörld", "hello-world"),
            ("Crème Brûlée", "creme-brulee"),
            ("Åre Øresund", "are-oresund"),
            ("Ça va très bien", "ca-va-tres-bien"),
            ("Façade naïve", "facade-naive"),
            ("Ñandú", "nandu"),
            ("Łódź", "lodz"),
            ("Škoda", "skoda"),
            ("İstanbul", "istanbul"),
            ("Ελληνικά", "ellenika"),
            ("Привет мир", "privet-mir"),
            ("北京", "bei-jing"),
            ("你好，世界", "ni-hao-shi-jie"),
            ("こんにちは", "konnitiha"),
            ("kožušček", "kozuscek"),
            ("Ǆ", "dz"),
        ],
    )
    def test_transliteration(self, text, expected):
        assert slugify(text) == expected

    def test_german_umlauts_default(self):
        assert slugify("Müller Größe") == "muller-grosse"

    def test_german_replacements(self):
        assert (
            slugify("Müller Größe", replacements=[["ü", "ue"], ["ö", "oe"], ["ß", "ss"]])
            == "mueller-groesse"
        )

    def test_special_symbols_translated(self):
        assert slugify("影師嗎") == "ying-shi-ma"
        assert slugify("C\u2019est") == "cest"

    def test_nfkd_normalization(self):
        composed = "caf\u00e9"
        decomposed = "cafe\u0301"
        assert slugify(composed) == slugify(decomposed) == "cafe"

    def test_allow_unicode_keeps_letters(self):
        assert slugify("Héllo Wörld", allow_unicode=True) == "héllo-wörld"
        assert slugify("影師嗎", allow_unicode=True) == "影師嗎"
        assert slugify("Привет мир", allow_unicode=True) == "привет-мир"

    def test_allow_unicode_still_strips_punctuation(self):
        assert slugify("Héllo, Wörld!", allow_unicode=True) == "héllo-wörld"

    def test_allow_unicode_lowercases(self):
        assert slugify("ÉCOLE", allow_unicode=True) == "école"

    def test_allow_unicode_false_is_ascii(self):
        out = slugify("Héllo Wörld 影師嗎")
        assert out.isascii()

    def test_allow_unicode_with_separator(self):
        assert slugify("Héllo Wörld", allow_unicode=True, separator="_") == "héllo_wörld"


# --------------------------------------------------------------------------- #
# HTML entities, decimal and hex references
# --------------------------------------------------------------------------- #
class TestEntities:
    def test_named_entities_default(self):
        assert slugify("foo &amp; bar") == "foo-bar"
        assert slugify("&lt;b&gt;") == "b"
        assert slugify("&Ntilde;") == "n"

    def test_named_entities_disabled(self):
        out = slugify("foo &amp; bar", entities=False)
        assert out == "foo-amp-bar"

    def test_decimal_default(self):
        assert slugify("&#381;luťoučký") == "z-lutoucky"
        assert slugify("&#65;&#66;") == "ab"

    def test_decimal_disabled(self):
        assert slugify("&#381;luťoučký", decimal=False) == "381-lutoucky"

    def test_hex_default(self):
        assert slugify("&#x17D;luťoučký") == "z-lutoucky"
        assert slugify("&#x41;&#x42;") == "ab"

    def test_hex_disabled(self):
        out = slugify("&#x17D;luťoučký", hexadecimal=False)
        assert out == "x17d-lutoucky"

    def test_all_entity_types_disabled(self):
        out = slugify("&amp; &#65; &#x41;", entities=False, decimal=False, hexadecimal=False)
        assert out == "amp-65-x41"

    def test_entities_only_off_leaves_numeric_working(self):
        assert slugify("&#65;&amp;", entities=False) == "a-amp"

    def test_invalid_numeric_reference_does_not_crash(self):
        out = slugify("&#99999999999;")
        assert isinstance(out, str)

    def test_unknown_named_entity(self):
        assert slugify("&notarealentity;") == "notarealentity"


# --------------------------------------------------------------------------- #
# separator
# --------------------------------------------------------------------------- #
class TestSeparator:
    @pytest.mark.parametrize(
        "sep, expected",
        [
            ("-", "hello-big-world"),
            ("_", "hello_big_world"),
            (".", "hello.big.world"),
            ("+", "hello+big+world"),
            ("", "hellobigworld"),
            ("--", "hello--big--world"),
            ("~", "hello~big~world"),
            (" ", "hello big world"),
        ],
    )
    def test_custom_separator(self, sep, expected):
        assert slugify("Hello big world", separator=sep) == expected

    def test_separator_collapsed(self):
        assert slugify("a   b   c", separator="_") == "a_b_c"

    def test_separator_trimmed(self):
        assert slugify("  a b  ", separator="_") == "a_b"

    def test_separator_with_existing_dashes(self):
        assert slugify("a-b c", separator="_") == "a_b_c"

    def test_separator_with_underscore_in_text(self):
        assert slugify("a_b c", separator="-") == "a-b-c"

    def test_none_separator_falls_back_or_raises(self):
        try:
            out = slugify("a b", separator=None)
        except (TypeError, AttributeError):
            return
        assert isinstance(out, str)


# --------------------------------------------------------------------------- #
# lowercase
# --------------------------------------------------------------------------- #
class TestLowercase:
    def test_lowercase_default(self):
        assert slugify("Hello WORLD") == "hello-world"

    def test_lowercase_false(self):
        assert slugify("Hello WORLD", lowercase=False) == "Hello-WORLD"

    def test_lowercase_false_preserves_case_with_transliteration(self):
        assert slugify("Héllo Wörld", lowercase=False) == "Hello-World"

    def test_lowercase_false_with_unicode(self):
        assert slugify("ÉCOLE", lowercase=False, allow_unicode=True) == "ÉCOLE"

    def test_lowercase_false_with_separator(self):
        assert slugify("Foo Bar", lowercase=False, separator="_") == "Foo_Bar"

    def test_lowercase_false_stopwords_case_sensitive(self):
        out = slugify("The Quick Fox", lowercase=False, stopwords=["The"])
        assert out == "Quick-Fox"


# --------------------------------------------------------------------------- #
# max_length / word_boundary / save_order
# --------------------------------------------------------------------------- #
class TestTruncation:
    def test_max_length_zero_is_unlimited(self):
        text = "abc " * 50
        assert slugify(text, max_length=0) == slugify(text)

    def test_max_length_basic(self):
        assert slugify("hello world", max_length=5) == "hello"

    def test_max_length_cuts_mid_word(self):
        assert slugify("hello world", max_length=8) == "hello-wo"

    def test_max_length_trailing_separator_removed(self):
        assert slugify("hello world", max_length=6) == "hello"

    def test_max_length_larger_than_text(self):
        assert slugify("hello world", max_length=100) == "hello-world"

    def test_max_length_exact(self):
        assert slugify("hello world", max_length=11) == "hello-world"

    def test_max_length_one(self):
        assert slugify("hello world", max_length=1) == "h"

    @pytest.mark.parametrize("n", [1, 2, 5, 10, 20, 50])
    def test_max_length_never_exceeded(self, n):
        out = slugify("The quick brown fox jumps over the lazy dog again and again", max_length=n)
        assert len(out) <= n

    def test_word_boundary(self):
        assert slugify("one two three four", max_length=10, word_boundary=True) == "one-two"

    def test_word_boundary_exact_fit(self):
        assert slugify("one two three", max_length=7, word_boundary=True) == "one-two"

    def test_word_boundary_without_max_length(self):
        assert slugify("one two three", word_boundary=True) == "one-two-three"

    def test_word_boundary_single_long_word(self):
        out = slugify("supercalifragilistic", max_length=5, word_boundary=True)
        assert len(out) <= 20
        assert out.startswith("super")

    def test_word_boundary_custom_separator(self):
        assert (
            slugify("one two three four", max_length=10, word_boundary=True, separator="_")
            == "one_two"
        )

    def test_save_order_false(self):
        out = slugify("one two three four", max_length=12, word_boundary=True, save_order=False)
        assert out in {"one-two-four", "one-two-three"}
        assert len(out) <= 12

    def test_save_order_true(self):
        assert (
            slugify("one two three four", max_length=12, word_boundary=True, save_order=True)
            == "one-two"
        )

    def test_save_order_without_max_length(self):
        assert slugify("a b c", save_order=True) == "a-b-c"


# --------------------------------------------------------------------------- #
# smart_truncate
# --------------------------------------------------------------------------- #
class TestSmartTruncate:
    def test_no_max_length(self):
        assert smart_truncate("one-two-three", separator="-") == "one-two-three"

    def test_zero_max_length(self):
        assert smart_truncate("one-two-three", max_length=0, separator="-") == "one-two-three"

    def test_max_length_larger_than_string(self):
        assert smart_truncate("one-two", separator="-", max_length=100) == "one-two"

    def test_hard_truncate(self):
        assert smart_truncate("one-two-three", separator="-", max_length=6) == "one-tw"

    def test_hard_truncate_strips_trailing_separator(self):
        assert smart_truncate("one-two-three", separator="-", max_length=4) == "one"

    def test_word_boundary(self):
        assert smart_truncate("one-two-three", separator="-", max_length=9, word_boundary=True) == "one-two"

    def test_word_boundary_no_room_for_second_word(self):
        assert smart_truncate("one-two-three", separator="-", max_length=5, word_boundary=True) == "one"

    def test_custom_separator(self):
        assert (
            smart_truncate("one_two_three", max_length=9, word_boundary=True, separator="_")
            == "one_two"
        )

    def test_save_order_true_stops_at_first_overflow(self):
        out = smart_truncate("aaaa-b-cc", max_length=6, word_boundary=True, save_order=True, separator="-")
        assert out == "aaaa-b"

    def test_save_order_true_does_not_skip(self):
        out = smart_truncate("ab-cdefgh-i", separator="-", max_length=5, word_boundary=True, save_order=True)
        assert out == "ab"

    def test_save_order_false_may_skip(self):
        out = smart_truncate("ab-cdefgh-i", separator="-", max_length=5, word_boundary=True, save_order=False)
        assert out == "ab-i"

    def test_empty_string(self):
        assert smart_truncate("", separator="-", max_length=5) == ""

    def test_result_never_longer_than_max(self):
        for n in range(1, 15):
            assert len(smart_truncate("alpha-beta-gamma-delta", separator="-", max_length=n)) <= n

    def test_no_separator_in_string_with_word_boundary(self):
        out = smart_truncate("abcdefghij", separator="-", max_length=4, word_boundary=True)
        assert out == "abcd"


# --------------------------------------------------------------------------- #
# stopwords
# --------------------------------------------------------------------------- #
class TestStopwords:
    def test_stopwords_removed(self):
        assert slugify("the quick brown fox", stopwords=["the"]) == "quick-brown-fox"

    def test_multiple_stopwords(self):
        assert (
            slugify("the quick brown fox of the forest", stopwords=["the", "of"])
            == "quick-brown-fox-forest"
        )

    def test_stopwords_case_insensitive_with_lowercase(self):
        assert slugify("The Quick Fox", stopwords=["the"]) == "quick-fox"

    def test_stopwords_whole_word_only(self):
        assert slugify("theory of the thing", stopwords=["the"]) == "theory-of-thing"

    def test_stopwords_empty(self):
        assert slugify("the quick", stopwords=[]) == "the-quick"

    def test_stopwords_tuple(self):
        assert slugify("a quick fox", stopwords=("a",)) == "quick-fox"

    def test_stopwords_all_removed(self):
        assert slugify("the the the", stopwords=["the"]) == ""

    def test_stopwords_with_custom_separator(self):
        assert slugify("the quick fox", stopwords=["the"], separator="_") == "quick_fox"

    def test_stopwords_none_value(self):
        assert slugify("the quick", stopwords=None) == "the-quick"

    def test_stopwords_with_punctuation_text(self):
        assert slugify("The, quick. Fox!", stopwords=["the"]) == "quick-fox"


# --------------------------------------------------------------------------- #
# replacements
# --------------------------------------------------------------------------- #
class TestReplacements:
    def test_single_replacement(self):
        assert slugify("I love cats", replacements=[["love", "adore"]]) == "i-adore-cats"

    def test_multiple_replacements(self):
        assert slugify("a|b", replacements=[["|", " or "]]) == "a-or-b"

    def test_symbol_replacement(self):
        assert slugify("10|20", replacements=[["|", "or"]]) == "10or20"

    def test_replacement_with_tuple_pairs(self):
        assert slugify("foo bar", replacements=(("foo", "baz"),)) == "baz-bar"

    def test_replacements_applied_in_order(self):
        assert slugify("a", replacements=[["a", "b"], ["b", "c"]]) == "c"

    def test_replacement_to_empty(self):
        assert slugify("foo-bar", replacements=[["bar", ""]]) == "foo"

    def test_replacement_applies_after_lowercasing(self):
        assert slugify("Foo foo", replacements=[["foo", "x"]]) == "x-x"

    def test_replacement_empty_list(self):
        assert slugify("Foo", replacements=[]) == "foo"

    def test_replacement_before_transliteration(self):
        assert slugify("ä", replacements=[["ä", "ae"]]) == "ae"

    def test_replacement_symbols(self):
        assert slugify("C# and C++", replacements=[["#", "sharp"], ["+", "plus"]]) == "csharp-and-cplusplus"


# --------------------------------------------------------------------------- #
# regex_pattern
# --------------------------------------------------------------------------- #
class TestRegexPattern:
    def test_custom_pattern_keeps_underscores(self):
        out = slugify("foo_bar baz", regex_pattern=r"[^-a-z0-9_]+")
        assert out == "foo_bar-baz"

    def test_custom_pattern_keeps_dots(self):
        out = slugify("file.name.txt", regex_pattern=r"[^-a-z0-9.]+")
        assert out == "file.name.txt"

    def test_custom_pattern_keeps_uppercase_when_not_lowercased(self):
        out = slugify("Hello World", lowercase=False, regex_pattern=r"[^-a-zA-Z0-9]+")
        assert out == "Hello-World"

    def test_custom_pattern_stricter(self):
        out = slugify("abc123", regex_pattern=r"[^a-z]+")
        assert out == "abc"

    def test_custom_pattern_compiled(self):
        try:
            out = slugify("foo_bar baz", regex_pattern=re.compile(r"[^-a-z0-9_]+"))
        except (TypeError, AttributeError):
            pytest.skip("compiled patterns not supported in this version")
        assert out == "foo_bar-baz"

    def test_custom_pattern_with_separator(self):
        out = slugify("foo_bar baz", separator="_", regex_pattern=r"[^-a-z0-9_]+")
        assert out == "foo_bar_baz"

    def test_default_pattern_strips_underscore(self):
        assert slugify("foo_bar") == "foo-bar"

    def test_invalid_regex_raises(self):
        with pytest.raises(re.error):
            slugify("abc", regex_pattern="[unclosed")


# --------------------------------------------------------------------------- #
# Combined options
# --------------------------------------------------------------------------- #
class TestCombinations:
    def test_stopwords_and_max_length(self):
        out = slugify("the quick brown fox", stopwords=["the"], max_length=11, word_boundary=True)
        assert out == "quick-brown"

    def test_replacements_and_stopwords(self):
        out = slugify("the cat & dog", replacements=[["&", "and"]], stopwords=["the", "and"])
        assert out == "cat-dog"

    def test_unicode_and_lowercase_false_and_separator(self):
        out = slugify("Héllo Wörld", allow_unicode=True, lowercase=False, separator="_")
        assert out == "Héllo_Wörld"

    def test_all_params(self):
        out = slugify(
            "The Ünïcode &amp; Stuff here",
            entities=True,
            decimal=True,
            hexadecimal=True,
            max_length=20,
            word_boundary=True,
            separator="_",
            save_order=True,
            stopwords=["the"],
            regex_pattern=None,
            lowercase=True,
            replacements=[],
            allow_unicode=False,
        )
        assert out == "unicode_stuff_here"
        assert len(out) <= 20

    def test_keyword_defaults_match_positional_defaults(self):
        text = "Some Text & More"
        assert slugify(text) == slugify(
            text,
            entities=True,
            decimal=True,
            hexadecimal=True,
            max_length=0,
            word_boundary=False,
            separator="-",
            save_order=False,
            stopwords=(),
            regex_pattern=None,
            lowercase=True,
            replacements=(),
            allow_unicode=False,
        )

    def test_unexpected_keyword_raises(self):
        with pytest.raises(TypeError):
            slugify("abc", nonexistent_option=True)

    def test_no_args_raises(self):
        with pytest.raises(TypeError):
            slugify()

    def test_entities_with_unicode(self):
        assert slugify("&eacute;cole", allow_unicode=True) == "école"


# --------------------------------------------------------------------------- #
# Real-world samples
# --------------------------------------------------------------------------- #
class TestRealWorld:
    @pytest.mark.parametrize(
        "title, expected",
        [
            ("10 Things You Didn't Know About Python!", "10-things-you-didn-t-know-about-python"),
            ("What's New in Python 3.12?", "what-s-new-in-python-3-12"),
            ("Café Münchën — Menü (2024)", "cafe-munchen-menu-2024"),
            ("   Trim   me   ", "trim-me"),
            ("Rock & Roll", "rock-roll"),
            ("file_name-v1.2.3", "file-name-v1-2-3"),
            ("北京 Beijing 2024", "bei-jing-beijing-2024"),
        ],
    )
    def test_titles(self, title, expected):
        assert slugify(title) == expected


# --------------------------------------------------------------------------- #
# CLI: argument parsing
# --------------------------------------------------------------------------- #
class TestCLIParseArgs:
    def test_parse_positional(self):
        args = cli.parse_args(["slugify", "hello", "world"])
        assert args.input_string == "hello world"

    def test_parse_defaults(self):
        args = cli.parse_args(["slugify", "x"])
        assert args.entities is True
        assert args.decimal is True
        assert args.hexadecimal is True
        assert args.max_length == 0
        assert args.word_boundary is False
        assert args.save_order is False
        assert args.separator == "-"
        assert not args.stopwords
        assert args.regex_pattern is None
        assert args.lowercase is True
        assert not args.replacements
        assert args.allow_unicode is False

    def test_parse_flags(self):
        args = cli.parse_args(
            [
                "slugify",
                "--no-entities",
                "--no-decimal",
                "--no-hexadecimal",
                "--max-length", "10",
                "--word-boundary",
                "--save-order",
                "--separator", "_",
                "--no-lowercase",
                "--allow-unicode",
                "x",
            ]
        )
        assert args.entities is False
        assert args.decimal is False
        assert args.hexadecimal is False
        assert args.max_length == 10
        assert args.word_boundary is True
        assert args.save_order is True
        assert args.separator == "_"
        assert args.lowercase is False
        assert args.allow_unicode is True

    def test_parse_stopwords(self):
        args = cli.parse_args(["slugify", "--stopwords", "a", "the", "--", "a", "b"])
        assert args.stopwords == ["a", "the"]

    def test_parse_replacements(self):
        args = cli.parse_args(["slugify", "--replacements", "a->b", "c->d", "--", "text"])
        assert args.replacements == [["a", "b"], ["c", "d"]]

    def test_parse_replacement_splits_once(self):
        args = cli.parse_args(["slugify", "--replacements", "a->b->c", "--", "text"])
        assert args.replacements == [["a", "b->c"]]

    def test_invalid_replacement_exits(self, capsys):
        with pytest.raises(SystemExit) as exc:
            cli.parse_args(["slugify", "--replacements", "nope", "--", "text"])
        assert exc.value.code == 2
        assert "Replacements must be of the form" in capsys.readouterr().err

    def test_stdin_and_input_conflict(self, capsys):
        with pytest.raises(SystemExit) as exc:
            cli.parse_args(["slugify", "--stdin", "text"])
        assert exc.value.code == 2
        assert "cannot work together" in capsys.readouterr().err

    def test_invalid_max_length_type(self):
        with pytest.raises(SystemExit) as exc:
            cli.parse_args(["slugify", "--max-length", "abc", "x"])
        assert exc.value.code == 2

    def test_unknown_option(self):
        with pytest.raises(SystemExit) as exc:
            cli.parse_args(["slugify", "--bogus", "x"])
        assert exc.value.code == 2

    def test_help_exits_zero(self, capsys):
        with pytest.raises(SystemExit) as exc:
            cli.parse_args(["slugify", "--help"])
        assert exc.value.code == 0
        assert "usage" in capsys.readouterr().out.lower()

    def test_no_input_gives_empty_string(self):
        args = cli.parse_args(["slugify"])
        assert args.input_string == ""

    def test_stdin_read(self, monkeypatch):
        monkeypatch.setattr(sys, "stdin", io.StringIO("from stdin"))
        args = cli.parse_args(["slugify", "--stdin"])
        assert args.input_string == "from stdin"


class TestCLISlugifyParams:
    def test_slugify_params_keys(self):
        args = cli.parse_args(["slugify", "x"])
        params = cli.slugify_params(args)
        assert "input_string" not in params
        assert "stdin" not in params
        assert params["text"] == "x"
        for key in (
            "entities", "decimal", "hexadecimal", "max_length", "word_boundary",
            "save_order", "separator", "stopwords", "lowercase",
            "replacements", "allow_unicode",
        ):
            assert key in params

    def test_regex_pattern_option_is_parsed(self):
        args = cli.parse_args(["slugify", "--regex-pattern", "[^a-z]+", "x"])
        assert args.regex_pattern == "[^a-z]+"

    def test_slugify_params_values(self):
        args = cli.parse_args(["slugify", "--separator", "_", "--max-length", "7", "x"])
        params = cli.slugify_params(args)
        assert params["separator"] == "_"
        assert params["max_length"] == 7


# --------------------------------------------------------------------------- #
# CLI: main() behaviour
# --------------------------------------------------------------------------- #
class TestCLIMain:
    def test_basic(self, capsys):
        assert run_cli(["Hello World"], capsys=capsys) == "hello-world"

    def test_multiple_words_joined(self, capsys):
        assert run_cli(["Hello", "Big", "World"], capsys=capsys) == "hello-big-world"

    def test_empty_input(self, capsys):
        assert run_cli([], capsys=capsys) == ""

    def test_separator(self, capsys):
        assert run_cli(["--separator", "_", "Hello World"], capsys=capsys) == "hello_world"

    def test_max_length(self, capsys):
        assert run_cli(["--max-length", "5", "Hello World"], capsys=capsys) == "hello"

    def test_word_boundary(self, capsys):
        out = run_cli(["--max-length", "10", "--word-boundary", "one two three four"], capsys=capsys)
        assert out == "one-two"

    def test_save_order(self, capsys):
        out = run_cli(
            ["--max-length", "12", "--word-boundary", "--save-order", "one two three four"],
            capsys=capsys,
        )
        assert out == "one-two"

    def test_no_lowercase(self, capsys):
        assert run_cli(["--no-lowercase", "Hello World"], capsys=capsys) == "Hello-World"

    def test_allow_unicode(self, capsys):
        assert run_cli(["--allow-unicode", "Héllo Wörld"], capsys=capsys) == "héllo-wörld"

    def test_unicode_transliteration(self, capsys):
        assert run_cli(["Héllo Wörld"], capsys=capsys) == "hello-world"

    def test_stopwords(self, capsys):
        out = run_cli(["--stopwords", "the", "of", "--", "the king of spain"], capsys=capsys)
        assert out == "king-spain"

    def test_replacements(self, capsys):
        out = run_cli(["--replacements", "ä->ae", "ö->oe", "--", "Käse Löwe"], capsys=capsys)
        assert out == "kaese-loewe"

    def test_regex_pattern_option_accepted(self, capsys):
        out = run_cli(["--regex-pattern", "[^-a-z0-9_]+", "foo_bar baz"], capsys=capsys)
        assert out in {"foo-bar-baz", "foo_bar-baz"}

    def test_no_entities(self, capsys):
        assert run_cli(["--no-entities", "foo &amp; bar"], capsys=capsys) == "foo-amp-bar"

    def test_entities_default(self, capsys):
        assert run_cli(["foo &amp; bar"], capsys=capsys) == "foo-bar"

    def test_no_decimal(self, capsys):
        assert run_cli(["--no-decimal", "&#381;luťoučký"], capsys=capsys) == "381-lutoucky"

    def test_no_hexadecimal(self, capsys):
        assert run_cli(["--no-hexadecimal", "&#x17D;luťoučký"], capsys=capsys) == "x17d-lutoucky"

    def test_stdin(self, monkeypatch, capsys):
        out = run_cli(["--stdin"], monkeypatch=monkeypatch, stdin="Hello From Stdin\n", capsys=capsys)
        assert out == "hello-from-stdin"

    def test_stdin_with_options(self, monkeypatch, capsys):
        out = run_cli(
            ["--stdin", "--separator", "_"], monkeypatch=monkeypatch, stdin="A B C", capsys=capsys
        )
        assert out == "a_b_c"

    def test_stdin_empty(self, monkeypatch, capsys):
        out = run_cli(["--stdin"], monkeypatch=monkeypatch, stdin="", capsys=capsys)
        assert out == ""

    def test_stdin_conflict_exits(self, capsys):
        with pytest.raises(SystemExit) as exc:
            cli.main(["slugify", "--stdin", "text"])
        assert exc.value.code == 2

    def test_bad_replacement_exits(self, capsys):
        with pytest.raises(SystemExit) as exc:
            cli.main(["slugify", "--replacements", "bad", "--", "text"])
        assert exc.value.code == 2

    def test_output_has_single_trailing_newline(self, capsys):
        cli.main(["slugify", "abc"])
        assert capsys.readouterr().out == "abc\n"

    def test_cli_matches_library(self, capsys):
        text = "Ünïcode & Stuff: 100% Fun!"
        assert run_cli([text], capsys=capsys) == slugify(text)

    def test_main_uses_sys_argv_when_none(self, monkeypatch, capsys):
        monkeypatch.setattr(sys, "argv", ["slugify", "From", "Argv"])
        cli.main()
        assert capsys.readouterr().out.strip() == "from-argv"


# --------------------------------------------------------------------------- #
# CLI: real subprocess (python -m slugify)
# --------------------------------------------------------------------------- #
class TestCLISubprocess:
    def _run(self, args, input_text=None):
        return subprocess.run(
            [sys.executable, "-m", "slugify", *args],
            input=input_text,
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=30,
        )

    def test_module_invocation(self):
        proc = self._run(["Hello World"])
        assert proc.returncode == 0
        assert proc.stdout.strip() == "hello-world"

    def test_module_invocation_stdin(self):
        proc = self._run(["--stdin"], input_text="Piped Text Here")
        assert proc.returncode == 0
        assert proc.stdout.strip() == "piped-text-here"

    def test_module_invocation_options(self):
        proc = self._run(["--separator", "_", "--max-length", "8", "Hello Big World"])
        assert proc.returncode == 0
        assert proc.stdout.strip() == "hello_bi"

    def test_module_help(self):
        proc = self._run(["--help"])
        assert proc.returncode == 0
        assert "usage" in proc.stdout.lower()
        assert "--separator" in proc.stdout

    def test_module_invalid_option(self):
        proc = self._run(["--nope"])
        assert proc.returncode == 2
        assert proc.stderr

    def test_module_conflict(self):
        proc = self._run(["--stdin", "text"], input_text="x")
        assert proc.returncode == 2
        assert "cannot work together" in proc.stderr