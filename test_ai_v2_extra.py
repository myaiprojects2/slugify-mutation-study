"""Mutation-killing tests for python-slugify 8.0.4 (companion to test_ai_v1.py).

Design notes
------------
* The library is imported lazily (inside fixtures), never at module level. Mutants
  that crash at import time (e.g. ``'%' -> '/'`` in a module-level regex, or
  ``CYRILLIC = None``) then show up as ordinary test FAILURES/ERRORS (exit code 1)
  instead of a collection error. Run this file on its own for that to hold.
* ``TestNonStrDecodePath`` exercises the ``if not isinstance(text, str)`` branches
  of ``slugify()``. These are the ONLY way to kill the six ``'utf-8'`` /
  ``'ignore'`` / ``None`` mutants there. If bytes input is off-limits for your
  suite, delete that class and accept those 6 survivors.
* Two smart_truncate mutants cannot be killed because they are behaviourally
  equivalent (checked by exhaustive/random search): ``next_len < max_length`` ->
  ``<=`` and the ``break`` -> ``continue`` after the ``next_len == max_length``
  branch (once the budget is exactly spent no later word can fit).
"""
import importlib
import os
import re
import subprocess
import sys
import types

import pytest


# --------------------------------------------------------------------------- #
# Lazy-import fixtures
# --------------------------------------------------------------------------- #
@pytest.fixture
def pkg():
    return importlib.import_module("slugify")


@pytest.fixture
def core():
    # NB: `slugify.slugify` as an attribute is the function; sys.modules has the module.
    importlib.import_module("slugify")
    return importlib.import_module("slugify.slugify")


@pytest.fixture
def special():
    return importlib.import_module("slugify.special")


@pytest.fixture
def version():
    return importlib.import_module("slugify.__version__")


@pytest.fixture
def cli():
    return importlib.import_module("slugify.__main__")


# --------------------------------------------------------------------------- #
# special.py: exact data tables
# --------------------------------------------------------------------------- #
EXPECTED_CYRILLIC = [
    ("\u042e", "U"), ("\u0429", "Sch"), ("\u0423", "Y"), ("\u0425", "H"),
    ("\u042f", "Ya"), ("\u0401", "E"), ("\u0451", "e"), ("\u044f", "ya"),
    ("\u0445", "h"), ("\u0443", "y"), ("\u0449", "sch"), ("\u044e", "u"),
]
EXPECTED_GERMAN = [
    ("\xdc", "Ue"), ("\xd6", "Oe"), ("\xc4", "Ae"),
    ("\xe4", "ae"), ("\xf6", "oe"), ("\xfc", "ue"),
]
EXPECTED_GREEK = [
    ("\u03a5\u0308\u0301", "Y"), ("\u03ab", "Y"), ("\u038e", "Y"), ("\u03a5", "Y"),
    ("\u03a7", "Ch"), ("\u03c7", "ch"), ("\u039e", "X"), ("\u03d2", "Y"),
    ("\u03c5", "y"), ("\u03cd", "y"), ("\u03cb", "y"), ("\u03b0", "y"),
]


class TestSpecialTables:
    def test_cyrillic_exact(self, special):
        assert special.CYRILLIC == EXPECTED_CYRILLIC

    def test_german_exact(self, special):
        assert special.GERMAN == EXPECTED_GERMAN

    def test_greek_exact(self, special):
        assert special.GREEK == EXPECTED_GREEK

    def test_private_tables_are_the_public_tables(self, special):
        assert special._CYRILLIC is special.CYRILLIC
        assert special._GERMAN is special.GERMAN
        assert special._GREEK is special.GREEK

    def test_pre_translations_is_concatenation_in_order(self, special):
        assert special.PRE_TRANSLATIONS == EXPECTED_CYRILLIC + EXPECTED_GERMAN + EXPECTED_GREEK
        assert len(special.PRE_TRANSLATIONS) == 30

    def test_pre_translations_is_a_list_of_pairs(self, special):
        assert isinstance(special.PRE_TRANSLATIONS, list)
        assert all(isinstance(p, tuple) and len(p) == 2 for p in special.PRE_TRANSLATIONS)

    @pytest.mark.parametrize(
        "char, xlate",
        EXPECTED_CYRILLIC + EXPECTED_GERMAN + EXPECTED_GREEK,
    )
    def test_each_mapping_present(self, special, char, xlate):
        assert (char, xlate) in special.PRE_TRANSLATIONS

    @pytest.mark.parametrize(
        "char, xlate",
        [
            ("\u0451", "e"), ("\u044f", "ya"), ("\u0445", "h"), ("\u0443", "y"),
            ("\u0449", "sch"), ("\u044e", "u"), ("\xe4", "ae"), ("\xf6", "oe"),
            ("\xfc", "ue"), ("\u03c7", "ch"), ("\u03a7", "Ch"), ("\u039e", "X"),
            ("\u03d2", "Y"), ("\u03c5", "y"), ("\u03cd", "y"), ("\u03cb", "y"),
            ("\u03b0", "y"),
        ],
    )
    def test_lowercase_sources_and_uppercase_derivatives(self, special, char, xlate):
        table = dict(special.PRE_TRANSLATIONS)
        assert table[char] == xlate
        if char.upper() != char:
            assert table[char.upper()] == xlate.capitalize()


class TestAddUppercaseChar:
    def test_single_item(self, special):
        assert special.add_uppercase_char([("a", "b")]) == [("A", "B"), ("a", "b")]

    def test_returns_same_list_object(self, special):
        data = [("a", "b")]
        assert special.add_uppercase_char(data) is data
        assert data == [("A", "B"), ("a", "b")]

    def test_uppercase_inserted_at_front_in_reverse_order(self, special):
        out = special.add_uppercase_char([("a", "b"), ("c", "dd")])
        assert out == [("C", "Dd"), ("A", "B"), ("a", "b"), ("c", "dd")]

    def test_translation_is_capitalized(self, special):
        out = special.add_uppercase_char([("x", "abc DEF")])
        assert out[0] == ("X", "Abc def")

    def test_existing_uppercase_pair_not_duplicated(self, special):
        out = special.add_uppercase_char([("a", "b"), ("A", "B")])
        assert out == [("a", "b"), ("A", "B")]
        assert out.count(("A", "B")) == 1

    def test_uppercase_char_with_other_translation_is_kept_and_added(self, special):
        out = special.add_uppercase_char([("a", "b"), ("A", "Z")])
        assert ("A", "B") in out
        assert ("A", "Z") in out

    def test_uncased_char_gets_no_uppercase_entry(self, special):
        assert special.add_uppercase_char([("1", "ab")]) == [("1", "ab")]
        assert special.add_uppercase_char([("-", "xy")]) == [("-", "xy")]

    def test_already_uppercase_char_gets_no_entry(self, special):
        assert special.add_uppercase_char([("Q", "w")]) == [("Q", "w")]

    def test_empty_list(self, special):
        assert special.add_uppercase_char([]) == []

    def test_non_ascii_char(self, special):
        out = special.add_uppercase_char([("\xe9", "e")])
        assert out == [("\xc9", "E"), ("\xe9", "e")]


# --------------------------------------------------------------------------- #
# __version__.py metadata
# --------------------------------------------------------------------------- #
class TestVersionMetadata:
    @pytest.mark.parametrize(
        "name, expected",
        [
            ("__title__", "python-slugify"),
            ("__author__", "Val Neekman"),
            ("__author_email__", "info@neekware.com"),
            ("__description__", "A Python slugify application that also handles Unicode"),
            ("__url__", "https://github.com/un33k/python-slugify"),
            ("__license__", "MIT"),
            ("__copyright__", "Copyright 2022 Val Neekman @ Neekware Inc."),
            ("__version__", "8.0.4"),
        ],
    )
    def test_version_module_attrs(self, version, name, expected):
        assert getattr(version, name) == expected

    @pytest.mark.parametrize(
        "name",
        ["__title__", "__author__", "__author_email__", "__description__",
         "__url__", "__license__", "__copyright__", "__version__"],
    )
    def test_reexported_from_package(self, pkg, version, name):
        assert getattr(pkg, name) == getattr(version, name)


# --------------------------------------------------------------------------- #
# slugify.py: module-level patterns / constants
# --------------------------------------------------------------------------- #
class TestModuleConstants:
    def test_char_entity_pattern_matches_known_entities(self, core):
        assert core.CHAR_ENTITY_PATTERN.sub("X", "&amp; &lt; &eacute; &nbsp;") == "X X X X"
        assert core.CHAR_ENTITY_PATTERN.search("&notanentity;") is None
        assert core.CHAR_ENTITY_PATTERN.search("amp") is None

    def test_numbers_pattern(self, core):
        assert core.NUMBERS_PATTERN.sub("", "1,000,000") == "1000000"
        assert core.NUMBERS_PATTERN.sub("", "a,b") == "a,b"
        assert core.NUMBERS_PATTERN.sub("", "1, 2") == "1, 2"
        assert core.NUMBERS_PATTERN.sub("", ",1") == ",1"
        assert core.NUMBERS_PATTERN.sub("", "1,") == "1,"

    def test_other_patterns(self, core):
        assert core.DECIMAL_PATTERN.sub("X", "&#65;") == "X"
        assert core.HEX_PATTERN.sub("X", "&#x41;") == "X"
        assert core.QUOTE_PATTERN.sub("", "a'''b") == "ab"
        assert core.DUPLICATE_DASH_PATTERN.sub("-", "a---b-c") == "a-b-c"
        assert core.DEFAULT_SEPARATOR == "-"


# --------------------------------------------------------------------------- #
# slugify(): number cleanup
# --------------------------------------------------------------------------- #
class TestNumberCleanup:
    @pytest.mark.parametrize(
        "text, expected",
        [
            ("1,000", "1000"),
            ("1,000,000", "1000000"),
            ("1,5", "15"),
            ("Price 2,50 EUR", "price-250-eur"),
            ("a,b", "a-b"),
            ("1, 2", "1-2"),
            ("a,1", "a-1"),
            ("1,a", "1-a"),
            ("1,2,3", "123"),
        ],
    )
    def test_comma_between_digits_only(self, pkg, text, expected):
        assert pkg.slugify(text) == expected


# --------------------------------------------------------------------------- #
# smart_truncate defaults and edge cases
# --------------------------------------------------------------------------- #
class TestSmartTruncateDefaults:
    def test_default_separator_is_space(self, pkg):
        assert pkg.smart_truncate("one two three", max_length=9, word_boundary=True) == "one two"
        assert pkg.smart_truncate("hello world", max_length=6) == "hello"
        assert pkg.smart_truncate("  padded  ") == "padded"

    def test_default_save_order_is_false(self, pkg):
        assert pkg.smart_truncate("ab cdefgh i", max_length=5, word_boundary=True) == "ab i"

    def test_explicit_save_order_true_differs(self, pkg):
        assert (
            pkg.smart_truncate("ab cdefgh i", max_length=5, word_boundary=True, save_order=True)
            == "ab"
        )

    def test_default_word_boundary_is_false(self, pkg):
        assert pkg.smart_truncate("one-two-three", max_length=9, separator="-") == "one-two-t"

    def test_length_equal_to_max_with_empty_segments_is_still_cleaned(self, pkg):
        # len == max_length must NOT short-circuit ("<" not "<="): the word-boundary
        # pass collapses the empty segment.
        assert pkg.smart_truncate("a--b", max_length=4, word_boundary=True, separator="-") == "a-b"

    def test_length_equal_to_max_with_empty_segments_save_order(self, pkg):
        assert (
            pkg.smart_truncate("a -a--a-", max_length=7, word_boundary=True,
                               separator="-", save_order=True)
            == "a -a-a"
        )

    def test_length_less_than_max_returned_unchanged(self, pkg):
        assert pkg.smart_truncate("a--b", max_length=5, word_boundary=True, separator="-") == "a--b"

    def test_length_equal_to_max_plain(self, pkg):
        assert pkg.smart_truncate("one-two", max_length=7, separator="-") == "one-two"
        assert pkg.smart_truncate("one-two", max_length=7, word_boundary=True, separator="-") == "one-two"

    def test_no_word_fits_falls_back_to_hard_cut(self, pkg):
        assert pkg.smart_truncate("abcdef-ghijkl", max_length=3, word_boundary=True, separator="-") == "abc"

    def test_no_word_fits_with_save_order_falls_back_to_hard_cut(self, pkg):
        assert (
            pkg.smart_truncate("abcdef-ghijkl", max_length=3, word_boundary=True,
                               separator="-", save_order=True)
            == "abc"
        )

    def test_no_word_fits_fallback_is_stripped(self, pkg):
        assert pkg.smart_truncate("ab-cdefgh-ijklmn", max_length=1, word_boundary=True, separator="-") == "a"

    def test_fallback_via_slugify(self, pkg):
        assert pkg.slugify("abcdef ghijkl", max_length=3, word_boundary=True) == "abc"
        assert pkg.slugify("abcdef ghijkl", max_length=3, word_boundary=True, save_order=True) == "abc"
        assert pkg.slugify("abcdef ghijkl", max_length=3, word_boundary=True, separator="_") == "abc"


# --------------------------------------------------------------------------- #
# slugify(): defaults and final-stage behaviour
# --------------------------------------------------------------------------- #
class TestSlugifyDefaultsAndFinalStage:
    def test_default_save_order_is_false(self, pkg):
        assert pkg.slugify("ab cdefgh i", max_length=5, word_boundary=True) == "ab-i"

    def test_save_order_true_stops_early(self, pkg):
        assert pkg.slugify("ab cdefgh i", max_length=5, word_boundary=True, save_order=True) == "ab"

    def test_max_length_zero_does_not_truncate_or_strip(self, pkg):
        # With max_length == 0 smart_truncate must not run (the "> 0" guard): a
        # post-cleanup replacement that leaves a trailing dash is kept as-is.
        assert pkg.slugify("a b", replacements=[["-b", "-"]]) == "a-"
        assert pkg.slugify("a b", replacements=[["-b", "-"]], max_length=0) == "a-"

    def test_max_length_positive_does_strip_trailing_dash(self, pkg):
        assert pkg.slugify("a b", replacements=[["-b", "-"]], max_length=10) == "a"

    def test_max_length_negative_is_ignored(self, pkg):
        assert pkg.slugify("hello world", max_length=-3) == "hello-world"
        assert pkg.slugify("a b", replacements=[["-b", "-"]], max_length=-1) == "a-"


# --------------------------------------------------------------------------- #
# slugify(): non-str input decoding (only way to reach those branches)
# --------------------------------------------------------------------------- #
class TestNonStrDecodePath:
    def test_bytes_are_decoded_as_utf8(self, pkg):
        assert pkg.slugify(b"Hello World") == "hello-world"
        assert pkg.slugify("caf\u00e9".encode("utf-8")) == "cafe"

    def test_invalid_utf8_bytes_are_ignored_not_raised(self, pkg):
        assert pkg.slugify(b"ab\xffcd") == "abcd"
        assert pkg.slugify(b"\xff\xfeHello \xff World") == "hello-world"

    def test_bytearray_is_decoded(self, pkg):
        assert pkg.slugify(bytearray(b"h\xc3\xa9llo w\xc3\xb6rld")) == "hello-world"

    def test_second_decode_branch_valid_bytes(self, pkg, core, monkeypatch):
        fake = types.SimpleNamespace(unidecode=lambda t: t.encode("utf-8"))
        monkeypatch.setattr(core, "unidecode", fake)
        assert pkg.slugify("Hello World") == "hello-world"

    def test_second_decode_branch_invalid_bytes_ignored(self, pkg, core, monkeypatch):
        fake = types.SimpleNamespace(unidecode=lambda t: b"ab\xffcd ef")
        monkeypatch.setattr(core, "unidecode", fake)
        assert pkg.slugify("whatever") == "abcd-ef"

    def test_second_decode_branch_skipped_for_str(self, pkg, core, monkeypatch):
        fake = types.SimpleNamespace(unidecode=lambda t: t.upper())
        monkeypatch.setattr(core, "unidecode", fake)
        assert pkg.slugify("Hello World") == "hello-world"


# --------------------------------------------------------------------------- #
# __main__.py: help text, error messages, exit codes, import side effects
# --------------------------------------------------------------------------- #
def _help_text(cli, monkeypatch, capsys):
    monkeypatch.setenv("COLUMNS", "200")
    with pytest.raises(SystemExit) as exc:
        cli.parse_args(["slugify", "--help"])
    assert exc.value.code == 0
    return capsys.readouterr().out


class TestCLIHelpText:
    def test_description(self, cli, monkeypatch, capsys):
        out = _help_text(cli, monkeypatch, capsys)
        assert re.search(r"^Slug string$", out, re.M)

    def test_input_group_description(self, cli, monkeypatch, capsys):
        out = _help_text(cli, monkeypatch, capsys)
        assert re.search(r"^\s*Input\s*$", out, re.M)

    @pytest.mark.parametrize(
        "flag, text",
        [
            ("input_string", "Text to slugify"),
            ("--stdin", "Take the text from STDIN"),
            ("--no-entities", "Do not convert HTML entities to unicode"),
            ("--no-decimal", "Do not convert HTML decimal to unicode"),
            ("--no-hexadecimal", "Do not convert HTML hexadecimal to unicode"),
            ("--max-length MAX_LENGTH", "Output string length, 0 for no limit"),
            ("--word-boundary",
             "Truncate to complete word even if length ends up shorter than --max_length"),
            ("--save-order",
             "When set and --max_length > 0 return whole words in the initial order"),
            ("--separator SEPARATOR", "Separator between words. By default -"),
            ("--stopwords STOPWORDS [STOPWORDS ...]", "Words to discount"),
            ("--regex-pattern REGEX_PATTERN", "Python regex pattern for disallowed characters"),
            ("--no-lowercase", "Activate case sensitivity"),
            ("--replacements REPLACEMENTS [REPLACEMENTS ...]",
             'Additional replacement rules e.g. "|->or", "%->percent".'),
            ("--allow-unicode", "Allow unicode characters"),
        ],
    )
    def test_option_help(self, cli, monkeypatch, capsys, flag, text):
        out = _help_text(cli, monkeypatch, capsys)
        pattern = re.escape(flag) + r"\s+" + re.escape(text) + r"$"
        assert re.search(pattern, out, re.M), out

    def test_no_placeholder_garbage(self, cli, monkeypatch, capsys):
        out = _help_text(cli, monkeypatch, capsys)
        assert "XX" not in out


class TestCLIErrors:
    def test_stdin_conflict_message_exact(self, cli, capsys):
        with pytest.raises(SystemExit) as exc:
            cli.parse_args(["slugify", "--stdin", "text"])
        assert exc.value.code == 2
        err = capsys.readouterr().err
        assert err.endswith("error: Input strings and --stdin cannot work together\n")
        assert "XX" not in err

    def test_replacement_message_exact(self, cli, capsys):
        with pytest.raises(SystemExit) as exc:
            cli.parse_args(["slugify", "--replacements", "nope", "--", "text"])
        assert exc.value.code == 2
        err = capsys.readouterr().err
        assert err.endswith("error: Replacements must be of the form: ORIGINAL->REPLACED\n")
        assert "XX" not in err

    def test_replacement_message_via_main(self, cli, capsys):
        with pytest.raises(SystemExit) as exc:
            cli.main(["slugify", "--replacements", "a->b", "bad", "--", "text"])
        assert exc.value.code == 2
        assert capsys.readouterr().err.endswith(
            "error: Replacements must be of the form: ORIGINAL->REPLACED\n"
        )


class TestCLIMainExitAndImport:
    def test_keyboard_interrupt_exits_with_minus_one(self, cli, monkeypatch):
        def boom(**kwargs):
            raise KeyboardInterrupt

        monkeypatch.setattr(cli, "slugify", boom)
        with pytest.raises(SystemExit) as exc:
            cli.main(["slugify", "text"])
        assert exc.value.code == -1

    def test_other_exceptions_are_not_swallowed(self, cli, monkeypatch):
        def boom(**kwargs):
            raise ValueError("boom")

        monkeypatch.setattr(cli, "slugify", boom)
        with pytest.raises(ValueError):
            cli.main(["slugify", "text"])

    def test_importing_module_does_not_run_main(self, monkeypatch, capsys):
        importlib.import_module("slugify")
        monkeypatch.setattr(sys, "argv", ["slugify", "should", "not", "print"])
        monkeypatch.delitem(sys.modules, "slugify.__main__", raising=False)
        importlib.import_module("slugify.__main__")
        assert capsys.readouterr().out == ""

    def test_running_as_script_executes_main(self, pkg):
        root = os.path.dirname(os.path.dirname(os.path.abspath(pkg.__file__)))
        env = dict(os.environ)
        env["PYTHONPATH"] = root + os.pathsep + env.get("PYTHONPATH", "")
        proc = subprocess.run(
            [sys.executable, "-m", "slugify", "Hello", "Big", "World"],
            capture_output=True, text=True, encoding="utf-8", timeout=30, env=env,
        )
        assert proc.returncode == 0
        assert proc.stdout == "hello-big-world\n"
        assert proc.stderr == ""

    def test_running_as_script_help_has_exact_description(self, pkg):
        root = os.path.dirname(os.path.dirname(os.path.abspath(pkg.__file__)))
        env = dict(os.environ)
        env["PYTHONPATH"] = root + os.pathsep + env.get("PYTHONPATH", "")
        env["COLUMNS"] = "200"
        proc = subprocess.run(
            [sys.executable, "-m", "slugify", "--help"],
            capture_output=True, text=True, encoding="utf-8", timeout=30, env=env,
        )
        assert proc.returncode == 0
        assert re.search(r"^Slug string$", proc.stdout, re.M)