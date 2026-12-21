"""The alphabet and the check-digit schemes."""

import random

import pytest

from id_codes import (
    CROCKFORD,
    AlphabetError,
    crockford2_check,
    crockford2_verify,
    crockford_check,
    crockford_verify,
    damm_check,
    damm_verify,
    luhn_check,
    luhn_verify,
    mod97_check,
    mod97_verify,
    normalise,
    schemes,
    strip_separators,
)

DIGIT_SCHEMES = ["damm", "luhn", "mod97"]
ALPHABET_SCHEMES = ["crockford", "crockford2"]


def bodies(count=120, length=8, seed=0):
    generator = random.Random(seed)
    return ["".join(generator.choice("0123456789") for _ in range(length))
            for _ in range(count)]


def alphabet_bodies(count=120, length=8, seed=0):
    generator = random.Random(seed)
    return ["".join(generator.choice(CROCKFORD) for _ in range(length))
            for _ in range(count)]


class TestAlphabet:
    def test_it_has_thirty_two_symbols(self):
        """Exactly 5 bits each, which is why the arithmetic is shifts."""
        assert len(CROCKFORD) == 32 == len(set(CROCKFORD))

    @pytest.mark.parametrize("character", "ILOU")
    def test_the_confusable_letters_are_absent(self, character):
        assert character not in CROCKFORD

    def test_u_is_absent_so_no_code_spells_an_obscenity(self):
        assert "U" not in CROCKFORD

    @pytest.mark.parametrize(
        "typed,meant",
        [("O", "0"), ("o", "0"), ("I", "1"), ("i", "1"), ("L", "1"),
         ("l", "1"), ("|", "1"), ("U", "V"), ("u", "V")],
    )
    def test_confusable_characters_are_mapped(self, typed, meant):
        """Someone who types O meant 0; refusing is right and useless."""
        assert normalise(typed) == meant

    def test_lowercase_becomes_uppercase(self):
        """A person retyping a code will not preserve case."""
        assert normalise("abcdef") == "ABCDEF"

    @pytest.mark.parametrize("separator", [" ", "-", "_", ".", "\u2013", "\u00a0"])
    def test_separators_are_stripped(self, separator):
        assert normalise(f"AB{separator}CD") == "ABCD"

    def test_a_unicode_dash_is_a_separator(self):
        """A code pasted out of a PDF arrives with an en dash where a hyphen
        was typed, and calling that corrupt is wrong about which thing is
        broken."""
        assert normalise("7K2M\u20139P4Q") == "7K2M9P4Q"

    def test_an_unknown_character_is_refused(self):
        with pytest.raises(AlphabetError, match="not part of the alphabet"):
            normalise("AB$CD")

    def test_the_refusal_says_what_the_alphabet_is(self):
        with pytest.raises(AlphabetError, match="except I, L, O and U"):
            normalise("@")

    def test_a_non_string_is_refused(self):
        with pytest.raises(AlphabetError, match="must be a string"):
            normalise(12345)

    def test_normalising_twice_changes_nothing(self):
        """The invariant: a normal form is a fixed point."""
        for text in ("o1l-23", "abc def", "7K2M-9P4Q", "iIlL"):
            once = normalise(text)
            assert normalise(once) == once

    def test_an_empty_string_normalises_to_empty(self):
        assert normalise("") == ""

    def test_strip_separators_leaves_other_characters(self):
        assert strip_separators("a-b$c") == "ab$c"


class TestDamm:
    def test_the_check_digit_is_one_digit(self):
        assert len(damm_check("72014958")) == 1

    def test_a_correct_code_verifies(self):
        for body in bodies():
            assert damm_verify(body + damm_check(body))

    def test_the_whole_code_reduces_to_zero(self):
        """What the zero diagonal buys: no separate comparison to get wrong."""
        assert damm_verify("572" + damm_check("572"))

    def test_every_single_digit_error_is_caught(self):
        for body in bodies(40):
            code = body + damm_check(body)
            for position in range(len(code)):
                for digit in "0123456789":
                    if digit != code[position]:
                        altered = code[:position] + digit + code[position + 1 :]
                        assert not damm_verify(altered)

    def test_every_adjacent_transposition_is_caught(self):
        """The reason to prefer it over Luhn."""
        for body in bodies(60):
            code = body + damm_check(body)
            for position in range(len(code) - 1):
                if code[position] != code[position + 1]:
                    swapped = (
                        code[:position]
                        + code[position + 1]
                        + code[position]
                        + code[position + 2 :]
                    )
                    assert not damm_verify(swapped)

    def test_a_leading_zero_is_invisible_to_it(self):
        """Inherent to every positional scheme, not a flaw in this one:
        matrix[0][0] is 0, so a leading zero is a no-op. What catches a
        dropped leading zero is the fixed length, which is why
        CodeFormat.parse checks the length before the check digit."""
        assert damm_check("0072") == damm_check("72")
        assert mod97_check("0072") == mod97_check("72")

    def test_separators_are_ignored(self):
        assert damm_check("7201-4958") == damm_check("72014958")

    def test_a_letter_is_refused(self):
        """Dropping it would make two different codes validate identically."""
        with pytest.raises(AlphabetError, match="not a decimal digit"):
            damm_check("72A14958")

    def test_the_refusal_names_the_alternative(self):
        with pytest.raises(AlphabetError, match="crockford_check"):
            damm_check("ABC")

    def test_a_non_ascii_digit_is_refused(self):
        """str.isdigit() is true for Arabic-Indic digits, which int() then
        accepts, so a code could validate in two spellings."""
        with pytest.raises(AlphabetError, match="not a decimal digit"):
            damm_check("7201495\u0668")

    def test_an_empty_body_is_refused(self):
        with pytest.raises(AlphabetError, match="nothing to check"):
            damm_check("")


class TestLuhn:
    def test_a_correct_code_verifies(self):
        for body in bodies():
            assert luhn_verify(body + luhn_check(body))

    def test_a_known_card_test_number(self):
        """The one everyone uses, so a mistake in the doubling is visible."""
        assert luhn_verify("4111111111111111")

    def test_a_wrong_card_number_fails(self):
        assert not luhn_verify("4111111111111112")

    def test_every_single_digit_error_is_caught(self):
        for body in bodies(30):
            code = body + luhn_check(body)
            for position in range(len(code)):
                for digit in "0123456789":
                    if digit != code[position]:
                        assert not luhn_verify(
                            code[:position] + digit + code[position + 1 :]
                        )

    def test_it_misses_the_zero_nine_transposition(self):
        """Documented, not accidental: this is exactly why Damm is the
        default."""
        assert luhn_verify("091" + luhn_check("091"))
        code = "091" + luhn_check("091")
        swapped = "901" + code[3:]
        assert luhn_verify(swapped)

    def test_a_one_character_code_does_not_verify(self):
        assert not luhn_verify("5")


class TestMod97:
    def test_the_check_is_two_digits(self):
        assert len(mod97_check("72014958")) == 2

    def test_it_is_zero_padded(self):
        """A one-digit remainder must still occupy two characters, or the
        code's length changes with its content."""
        assert all(len(mod97_check(body)) == 2 for body in bodies(200))

    def test_a_correct_code_verifies(self):
        for body in bodies():
            assert mod97_verify(body + mod97_check(body))

    def test_the_whole_code_reduces_to_one(self):
        assert mod97_verify("72014958" + mod97_check("72014958"))

    def test_every_single_digit_error_is_caught(self):
        for body in bodies(30):
            code = body + mod97_check(body)
            for position in range(len(code)):
                for digit in "0123456789":
                    if digit != code[position]:
                        assert not mod97_verify(
                            code[:position] + digit + code[position + 1 :]
                        )

    def test_every_adjacent_transposition_is_caught(self):
        for body in bodies(40):
            code = body + mod97_check(body)
            for position in range(len(code) - 1):
                if code[position] != code[position + 1]:
                    assert not mod97_verify(
                        code[:position]
                        + code[position + 1]
                        + code[position]
                        + code[position + 2 :]
                    )

    def test_a_short_code_does_not_verify(self):
        assert not mod97_verify("12")


class TestCrockford:
    def test_the_check_is_one_character(self):
        assert len(crockford_check("HJKM72Q")) == 1

    def test_the_check_is_in_the_alphabet(self):
        assert all(
            crockford_check(body) in CROCKFORD for body in alphabet_bodies(200)
        )

    def test_a_correct_code_verifies(self):
        for body in alphabet_bodies():
            assert crockford_verify(body + crockford_check(body))

    def test_it_is_position_sensitive(self):
        """An unweighted sum is identical for any rearrangement."""
        assert crockford_check("ABC") != crockford_check("CBA")

    def test_confusable_input_verifies(self):
        """The point of the whole alphabet: o for zero must still work."""
        body = "0123456789AB"
        code = body + crockford_check(body)
        assert crockford_verify(code.replace("0", "O").replace("1", "l").lower())

    def test_it_catches_most_single_character_errors(self):
        """Measured rather than claimed: one check character over 32 symbols
        cannot catch everything."""
        caught = total = 0
        for body in alphabet_bodies(60):
            code = body + crockford_check(body)
            for position in range(len(code)):
                for character in CROCKFORD:
                    if character != code[position]:
                        total += 1
                        caught += not crockford_verify(
                            code[:position] + character + code[position + 1 :]
                        )
        assert caught / total > 0.99

    def test_a_short_code_does_not_verify(self):
        assert not crockford_verify("A")


class TestCrockford2:
    def test_the_check_is_two_characters(self):
        assert len(crockford2_check("HJKM72Q")) == 2

    def test_a_correct_code_verifies(self):
        for body in alphabet_bodies():
            assert crockford2_verify(body + crockford2_check(body))

    def test_every_single_character_error_is_caught(self):
        """What the second character buys, and the reason it exists."""
        for body in alphabet_bodies(40):
            code = body + crockford2_check(body)
            for position in range(len(code)):
                for character in CROCKFORD:
                    if character != code[position]:
                        assert not crockford2_verify(
                            code[:position] + character + code[position + 1 :]
                        )

    def test_every_adjacent_transposition_is_caught(self):
        for body in alphabet_bodies(40):
            code = body + crockford2_check(body)
            for position in range(len(code) - 1):
                if code[position] != code[position + 1]:
                    assert not crockford2_verify(
                        code[:position]
                        + code[position + 1]
                        + code[position]
                        + code[position + 2 :]
                    )

    @pytest.mark.parametrize("length", [1, 2, 5, 8, 13, 20])
    def test_the_boundary_transposition_is_caught_at_every_length(self, length):
        """The bug this found: verifying by recomputing the check from the body
        made the boundary between them a special place, and swapping the last
        body character with the first check character went undetected every
        single time - 190 of 190 before the whole code was made to reduce to a
        constant instead."""
        for body in alphabet_bodies(30, length=length):
            code = body + crockford2_check(body)
            boundary = length - 1
            if code[boundary] != code[boundary + 1]:
                swapped = (
                    code[:boundary]
                    + code[boundary + 1]
                    + code[boundary]
                    + code[boundary + 2 :]
                )
                assert not crockford2_verify(swapped), (
                    f"swapping positions {boundary} and {boundary + 1} of "
                    f"{code} was not caught"
                )

    def test_the_whole_code_reduces_to_one(self):
        """Not 'the body reduces to the check', which is what made the
        boundary special."""
        from id_codes.checks import _horner

        for body in alphabet_bodies(40):
            assert _horner(body + crockford2_check(body)) == 1

    def test_it_catches_nearly_every_dropped_character(self):
        """But not every one, and the difference matters. A drop shortens the
        code, so the check has one chance in 1,021 of agreeing by coincidence,
        and a dropped leading zero it cannot see at all. What makes a dropped
        character certain to be caught is the fixed length, which is why
        CodeFormat.parse compares the length before the check digit."""
        caught = total = 0
        for body in alphabet_bodies(80):
            code = body + crockford2_check(body)
            for position in range(len(code)):
                total += 1
                caught += not crockford2_verify(
                    code[:position] + code[position + 1 :]
                )
        assert caught / total > 0.97

    def test_a_dropped_leading_zero_is_invisible(self):
        """Stated rather than left as a surprise."""
        body = "0" * 7 + "1"
        code = body + crockford2_check(body)
        assert crockford2_verify(code[1:])


class TestSchemeRegistry:
    def test_every_scheme_is_listed(self):
        assert set(schemes) == {
            "damm", "luhn", "mod97", "crockford", "crockford2", "none"
        }

    @pytest.mark.parametrize("name", DIGIT_SCHEMES)
    def test_the_registered_length_matches_the_output(self, name):
        check, _, length = schemes[name]
        assert len(check("72014958")) == length

    @pytest.mark.parametrize("name", ALPHABET_SCHEMES)
    def test_the_registered_length_matches_for_the_alphabet(self, name):
        check, _, length = schemes[name]
        assert len(check("HJKM72Q")) == length

    @pytest.mark.parametrize("name", DIGIT_SCHEMES + ALPHABET_SCHEMES)
    def test_check_and_verify_agree(self, name):
        check, verify, _ = schemes[name]
        body = "72014958" if name in DIGIT_SCHEMES else "HJKM72QR"
        assert verify(body + check(body))

    def test_the_none_scheme_adds_nothing(self):
        check, verify, length = schemes["none"]
        assert check("anything") == "" and verify("anything") and length == 0
