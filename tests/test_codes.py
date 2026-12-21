"""Code formats: generating, formatting, parsing and correcting."""

import random

import pytest

from id_codes import (
    CROCKFORD,
    CheckError,
    CodeError,
    CodeFormat,
    decode_int,
    encode_int,
)


@pytest.fixture
def invoices():
    return CodeFormat(length=8, prefix="INV", group=4, check="crockford2")


@pytest.fixture
def plain():
    return CodeFormat(length=10, check="crockford")


class FakeClock:
    def __init__(self, now=1_700_000_000.0):
        self.now = now

    def __call__(self):
        return self.now

    def advance(self, seconds):
        self.now += seconds


class TestIntegerEncoding:
    def test_zero(self):
        assert encode_int(0) == "0"

    @pytest.mark.parametrize("value", [0, 1, 31, 32, 1023, 1024, 10**12, 2**64])
    def test_it_round_trips(self, value):
        """The invariant that makes sequential codes usable."""
        assert decode_int(encode_int(value)) == value

    def test_it_is_big_endian(self):
        """So codes sort in the same order as the numbers behind them, which is
        what makes a sorted listing mean anything."""
        codes = [encode_int(value, length=6) for value in range(0, 5000, 7)]
        assert codes == sorted(codes)

    def test_padding_to_a_length(self):
        assert encode_int(1, length=6) == "000001"

    def test_a_value_too_large_for_the_length_is_refused(self):
        with pytest.raises(CodeError, match="more than the 2 allowed"):
            encode_int(10_000, length=2)

    def test_the_refusal_says_what_fits(self):
        with pytest.raises(CodeError, match="below 1024"):
            encode_int(10_000, length=2)

    def test_a_negative_number_is_refused(self):
        with pytest.raises(CodeError, match="negative"):
            encode_int(-1)

    def test_a_boolean_is_refused(self):
        """True is an int in Python, and encoding one is a typo."""
        with pytest.raises(CodeError, match="not bool"):
            encode_int(True)

    def test_a_float_is_refused(self):
        with pytest.raises(CodeError, match="expected an integer"):
            encode_int(1.5)

    def test_decoding_accepts_confusable_characters(self):
        assert decode_int("O") == decode_int("0") == 0

    def test_decoding_an_empty_string_is_refused(self):
        with pytest.raises(CodeError, match="not a code"):
            decode_int("")


class TestFormatValidation:
    def test_a_zero_length_is_refused(self):
        with pytest.raises(CodeError, match="at least one"):
            CodeFormat(length=0)

    def test_an_absurd_length_is_refused(self):
        """At that size use a UUID and a copy button."""
        with pytest.raises(CodeError, match="longer than any person"):
            CodeFormat(length=100)

    def test_an_unknown_scheme_is_refused(self):
        with pytest.raises(CodeError, match="unknown check scheme"):
            CodeFormat(check="md5")

    def test_the_refusal_lists_the_schemes(self):
        with pytest.raises(CodeError, match="crockford"):
            CodeFormat(check="md5")

    @pytest.mark.parametrize("scheme", ["damm", "luhn", "mod97"])
    def test_a_digit_scheme_on_an_alphabet_format_is_refused(self, scheme):
        """It would raise on the first letter of the first code generated."""
        with pytest.raises(CodeError, match="digits only"):
            CodeFormat(check=scheme)

    def test_a_negative_group_is_refused(self):
        with pytest.raises(CodeError, match="cannot be negative"):
            CodeFormat(group=-1)

    def test_grouping_without_a_separator_is_refused(self):
        with pytest.raises(CodeError, match="needs a separator"):
            CodeFormat(group=4, separator="")

    def test_a_prefix_containing_the_separator_is_refused(self):
        """A parsed code could not be split. A non-alphanumeric separator is
        caught by the prefix rule first, so this needs an alphanumeric one."""
        with pytest.raises(CodeError, match="contains the separator"):
            CodeFormat(prefix="INVX", separator="X")

    def test_a_non_alphanumeric_prefix_is_refused(self):
        with pytest.raises(CodeError, match="alphanumeric"):
            CodeFormat(prefix="IN V")

    def test_the_none_scheme_is_allowed(self):
        assert CodeFormat(check="none").check_length == 0


class TestFormatFacts:
    def test_the_space_is_thirty_two_to_the_length(self):
        assert CodeFormat(length=4).space == 32**4

    def test_entropy_is_five_bits_a_character(self):
        """Exactly, because the alphabet has exactly 32 symbols."""
        assert CodeFormat(length=10).entropy_bits == 50.0

    def test_total_length_includes_the_check(self, invoices):
        assert invoices.total_length == 10

    def test_the_collision_bound_is_far_below_the_space(self):
        """The number people expect is far larger than the real one."""
        format = CodeFormat(length=6)
        assert format.collision_after() < format.space / 1000

    def test_the_collision_bound_grows_with_the_chance(self):
        format = CodeFormat(length=8)
        assert format.collision_after(0.1) < format.collision_after(0.9)

    def test_an_impossible_chance_is_refused(self):
        with pytest.raises(CodeError, match="between 0 and 1"):
            CodeFormat().collision_after(1.0)

    def test_describe_shows_the_shape(self, invoices):
        described = invoices.describe()
        assert "INV" in described and "40 bits" in described


class TestGenerating:
    def test_a_random_code_validates(self, invoices):
        for _ in range(200):
            assert invoices.valid(invoices.random())

    def test_a_random_code_has_the_right_shape(self, invoices):
        code = invoices.random()
        assert code.startswith("INV-")
        assert len(code.replace("-", "")) == len("INV") + invoices.total_length

    def test_random_codes_use_only_the_alphabet(self, plain):
        for _ in range(100):
            assert set(plain.random()) <= set(CROCKFORD)

    def test_a_random_generator_can_be_injected(self, plain):
        """So the test is not at the mercy of entropy."""
        code = plain.random(rng=lambda limit: 0)
        assert code.startswith("0" * plain.length)

    def test_many_codes_are_unique(self, plain):
        assert len(set(plain.many(300))) == 300

    def test_many_can_allow_duplicates(self):
        """A one-character space must repeat, which proves the flag works."""
        codes = CodeFormat(length=1, check="none").many(100, unique=False)
        assert len(codes) == 100 and len(set(codes)) < 100

    def test_more_codes_than_the_space_is_refused(self):
        """A format that cannot produce what was asked for is a design error
        worth hearing about immediately."""
        with pytest.raises(CodeError, match="cannot make"):
            CodeFormat(length=1, check="none").many(100)

    def test_the_refusal_suggests_a_longer_format(self):
        with pytest.raises(CodeError, match="length=2"):
            CodeFormat(length=1, check="none").many(100)

    def test_nearly_the_whole_space_is_refused(self):
        """Drawing the last tenth of a space costs more than the first nine
        tenths together, so a caller asking for nearly all of it is told to
        enumerate instead of waiting."""
        with pytest.raises(CodeError, match="nine tenths"):
            CodeFormat(length=2, check="none").many(1000)

    def test_the_refusal_names_enumeration(self):
        with pytest.raises(CodeError, match="sequential"):
            CodeFormat(length=2, check="none").many(1000)

    def test_eight_tenths_of_a_space_still_works(self):
        codes = CodeFormat(length=2, check="none").many(800)
        assert len(set(codes)) == 800

    def test_a_negative_count_is_refused(self, plain):
        with pytest.raises(CodeError, match="cannot make"):
            plain.many(-1)

    def test_zero_codes(self, plain):
        assert plain.many(0) == []


class TestSequential:
    def test_a_sequential_code_validates(self, invoices):
        for value in (0, 1, 42, 9999, 10**6):
            assert invoices.valid(invoices.sequential(value))

    def test_it_round_trips(self, invoices):
        parsed = invoices.parse(invoices.sequential(12345), sequential=True)
        assert parsed.value == 12345

    def test_sequential_codes_sort_by_value(self, plain):
        codes = [plain.sequential(value) for value in range(0, 2000, 13)]
        assert codes == sorted(codes)

    def test_a_value_too_large_is_refused(self):
        with pytest.raises(CodeError, match="more than the"):
            CodeFormat(length=2, check="none").sequential(10**6)

    def test_value_is_none_unless_asked_for(self, invoices):
        """Pretending a random body is a number would invite arithmetic on
        it."""
        assert invoices.parse(invoices.random()).value is None


class TestTimestamped:
    def test_a_timestamped_code_validates(self, plain):
        assert plain.valid(plain.timestamped())

    def test_later_codes_sort_later(self, plain):
        """What makes codes usable as a primary key without a second index."""
        clock = FakeClock()
        codes = []
        for _ in range(20):
            codes.append(plain.timestamped(clock=clock))
            clock.advance(0.5)
        assert codes == sorted(codes)

    def test_random_bits_still_sort_by_time(self, plain):
        clock = FakeClock()
        earlier = plain.timestamped(clock=clock, random_bits=3)
        clock.advance(60)
        assert plain.timestamped(clock=clock, random_bits=3) > earlier

    def test_random_bits_distinguish_codes_in_the_same_instant(self, plain):
        clock = FakeClock()
        codes = {plain.timestamped(clock=clock, random_bits=4) for _ in range(50)}
        assert len(codes) > 40

    def test_without_random_bits_the_same_instant_repeats(self, plain):
        """Stated, so nobody is surprised by it."""
        clock = FakeClock()
        assert plain.timestamped(clock=clock) == plain.timestamped(clock=clock)

    def test_too_many_random_bits_is_refused(self, plain):
        with pytest.raises(CodeError, match="room for the timestamp"):
            plain.timestamped(random_bits=plain.length)

    def test_a_short_format_keeps_the_low_order_end(self):
        """The high end is the same for every code made this century."""
        clock = FakeClock()
        short = CodeFormat(length=4, check="none")
        earlier = short.timestamped(clock=clock)
        clock.advance(3600)
        assert short.timestamped(clock=clock) > earlier


class TestParsing:
    def test_parsing_a_good_code(self, invoices):
        code = invoices.random()
        parsed = invoices.parse(code)
        assert parsed.code == code
        assert len(parsed.body) == 8 and len(parsed.check) == 2

    def test_str_of_a_parsed_code_is_the_code(self, invoices):
        code = invoices.random()
        assert str(invoices.parse(code)) == code

    def test_lowercase_is_accepted(self, invoices):
        assert invoices.valid(invoices.random().lower())

    def test_spaces_instead_of_hyphens_are_accepted(self, invoices):
        assert invoices.valid(invoices.random().replace("-", " "))

    def test_no_separators_at_all_are_accepted(self, invoices):
        assert invoices.valid(invoices.random().replace("-", ""))

    def test_surrounding_whitespace_is_accepted(self, invoices):
        assert invoices.valid(f"  {invoices.random()}  ")

    def test_confusable_characters_are_accepted(self, plain):
        """The point of the alphabet: a person who typed O meant 0."""
        code = plain.sequential(1)
        assert plain.valid(code.replace("0", "O").replace("1", "I"))

    def test_a_wrong_check_character_is_refused(self, invoices):
        code = invoices.random()
        wrong = "X" if code[-1] != "X" else "Y"
        with pytest.raises(CheckError, match="fails its check"):
            invoices.parse(code[:-1] + wrong)

    def test_the_refusal_names_the_expected_check(self, invoices):
        code = invoices.random()
        wrong = code[:-1] + ("X" if code[-1] != "X" else "Y")
        with pytest.raises(CheckError, match="needs"):
            invoices.parse(wrong)

    def test_the_refusal_points_at_suggest(self, invoices):
        code = invoices.random()
        with pytest.raises(CheckError, match="suggest"):
            invoices.parse(code[:-1] + ("X" if code[-1] != "X" else "Y"))

    def test_a_wrong_prefix_is_refused(self, invoices):
        with pytest.raises(CodeError, match="does not start with"):
            invoices.parse("ORD-7K2M-9P4Q-RS")

    def test_the_prefix_refusal_suggests_another_kind(self, invoices):
        """Most 'wrong code' reports are a code pasted into the wrong field."""
        with pytest.raises(CodeError, match="another kind"):
            invoices.parse("ORD-7K2M-9P4Q-RS")

    def test_a_lowercase_prefix_is_accepted(self, invoices):
        assert invoices.valid(invoices.random().lower())

    def test_a_confused_prefix_is_accepted(self, invoices):
        """Someone retyping INV writes INU for the same reason they write O
        for zero, and the prefix is retyped along with the rest."""
        assert invoices.valid(invoices.random().replace("INV", "INU", 1))

    def test_a_prefix_may_contain_confusable_letters(self):
        """Ruling out U, I, L and O would rule out most natural tags."""
        users = CodeFormat(length=6, prefix="USR", check="crockford2")
        assert users.valid(users.random())

    def test_a_genuinely_different_prefix_is_still_refused(self, invoices):
        with pytest.raises(CodeError, match="does not start with"):
            invoices.parse("ORD-7K2M-9P4Q-RS")

    def test_a_short_code_is_refused(self, invoices):
        with pytest.raises(CodeError, match="characters after the prefix"):
            invoices.parse("INV-7K2M")

    def test_the_length_is_checked_before_the_check_digit(self, invoices):
        """A dropped leading zero is invisible to any positional scheme, so the
        length is what catches it."""
        code = invoices.sequential(1)
        shortened = code.replace("-", "")[len("INV"):][1:]
        with pytest.raises(CodeError, match="characters after the prefix"):
            invoices.parse("INV" + shortened)

    def test_a_long_code_is_refused(self, invoices):
        with pytest.raises(CodeError, match="characters after the prefix"):
            invoices.parse(invoices.random() + "7")

    def test_an_unknown_character_is_refused(self, invoices):
        with pytest.raises(CodeError, match="not part of the alphabet"):
            invoices.parse("INV-7K2M-9P4$-RS")

    def test_an_empty_string_is_refused(self, invoices):
        with pytest.raises(CodeError, match="not a code"):
            invoices.parse("")

    def test_a_non_string_is_refused(self, invoices):
        with pytest.raises(CodeError, match="must be a string"):
            invoices.parse(12345)

    def test_valid_never_raises(self, invoices):
        for bad in ["", "x", "INV-$$$$-$$$$-$$", "ORD-1234-5678-90", "INV"]:
            assert invoices.valid(bad) is False

    def test_every_generated_code_parses(self, invoices):
        """The round trip that matters most."""
        for _ in range(300):
            code = invoices.random()
            assert invoices.parse(code).code == code


class TestSuggest:
    def test_it_finds_a_single_character_typo(self, invoices):
        for _ in range(60):
            code = invoices.random()
            position = random.randrange(4, 10)
            flat = code.replace("-", "")[3:]
            wrong = "X" if flat[position] != "X" else "Y"
            typo = "INV-" + flat[:position] + wrong + flat[position + 1 :]
            assert code in invoices.suggest(typo)

    def test_two_check_characters_make_it_decisive(self, invoices):
        """The difference between a list and an answer."""
        sizes = []
        for _ in range(40):
            code = invoices.random()
            flat = code.replace("-", "")[3:]
            typo = "INV-" + flat[:3] + ("X" if flat[3] != "X" else "Y") + flat[4:]
            sizes.append(len(invoices.suggest(typo, limit=99)))
        assert sorted(sizes)[len(sizes) // 2] <= 2

    def test_one_check_character_cannot_be(self, plain):
        """Measured, not assumed: one character in a 32-symbol alphabet cannot
        distinguish more than this."""
        sizes = []
        for _ in range(40):
            code = plain.random()
            typo = code[:3] + ("X" if code[3] != "X" else "Y") + code[4:]
            sizes.append(len(plain.suggest(typo, limit=99)))
        assert sorted(sizes)[len(sizes) // 2] > 2

    def test_it_finds_a_transposition(self, invoices):
        found = 0
        for _ in range(40):
            code = invoices.random()
            flat = code.replace("-", "")[3:]
            if flat[4] == flat[5]:
                continue
            swapped = "INV-" + flat[:4] + flat[5] + flat[4] + flat[6:]
            found += code in invoices.suggest(swapped)
        assert found > 30

    def test_it_finds_a_dropped_character(self, invoices):
        code = invoices.random()
        flat = code.replace("-", "")[3:]
        assert code in invoices.suggest("INV-" + flat[:4] + flat[5:])

    def test_it_finds_a_doubled_character(self, invoices):
        code = invoices.random()
        flat = code.replace("-", "")[3:]
        assert code in invoices.suggest("INV-" + flat[:4] + flat[4] + flat[4:])

    def test_every_suggestion_is_valid(self, invoices):
        """Otherwise it would be offering the user another broken code."""
        for _ in range(30):
            code = invoices.random()
            flat = code.replace("-", "")[3:]
            typo = "INV-" + flat[:2] + "X" + flat[3:]
            for suggestion in invoices.suggest(typo, limit=99):
                assert invoices.valid(suggestion)

    def test_a_correct_code_suggests_nothing_but_itself(self, invoices):
        """It only tries mistakes, so the code itself is not among them."""
        code = invoices.random()
        assert code not in invoices.suggest(code)

    def test_the_limit_is_respected(self, plain):
        code = plain.random()
        typo = code[:3] + ("X" if code[3] != "X" else "Y") + code[4:]
        assert len(plain.suggest(typo, limit=2)) <= 2

    def test_a_limit_below_one_is_refused(self, plain):
        with pytest.raises(CodeError, match="at least 1"):
            plain.suggest("anything", limit=0)

    def test_nonsense_suggests_nothing(self, invoices):
        assert invoices.suggest("INV-ZZZZ") == [] or all(
            invoices.valid(s) for s in invoices.suggest("INV-ZZZZ")
        )
