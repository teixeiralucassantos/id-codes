"""Generating, formatting and parsing identifiers people have to handle.

A code format is a small set of decisions that are painful to change later —
how long, which alphabet, grouped how, with what check digit, with which prefix
— so it is an object rather than a pile of keyword arguments threaded through
every call site.
"""

from __future__ import annotations

import math
import secrets
import time
from dataclasses import dataclass, field
from typing import Callable, Iterable, Iterator, Sequence

from .alphabet import (
    CROCKFORD,
    AlphabetError,
    normalise,
    strip_separators,
)
from .checks import CheckError, schemes

__all__ = ["CodeFormat", "CodeError", "Parsed", "decode_int", "encode_int"]


class CodeError(ValueError):
    """A code that does not fit its format."""


def _same_prefix(typed: str, expected: str) -> str | bool:
    """Whether a typed prefix is the expected one.

    Case-insensitive, and tolerant of the same confusions the alphabet exists
    to absorb: someone retyping ``INV`` writes ``INU`` for the same reason they
    write ``O`` for zero. The prefix itself is not restricted to the alphabet,
    because ruling out U, I, L and O would rule out most natural tags - USR,
    CUS, INV - so the mapping is applied to the comparison rather than to the
    prefix.
    """
    if typed.upper() == expected.upper():
        return True
    folded = str.maketrans({"U": "V", "I": "1", "L": "1", "O": "0"})
    return typed.upper().translate(folded) == expected.upper().translate(folded)


def encode_int(value: int, *, length: int = 0) -> str:
    """A non-negative integer in the readable alphabet, big-endian.

    Big-endian so that codes sort in the same order as the numbers behind them,
    which is what makes a sorted listing of codes mean anything.
    """
    if not isinstance(value, int) or isinstance(value, bool):
        raise CodeError(f"expected an integer, not {type(value).__name__}")
    if value < 0:
        raise CodeError(f"cannot encode a negative number ({value})")
    if value == 0:
        digits = "0"
    else:
        parts: list[str] = []
        while value:
            # 32 symbols is exactly 5 bits, so this is a shift and a mask
            # rather than a divmod.
            parts.append(CROCKFORD[value & 31])
            value >>= 5
        digits = "".join(reversed(parts))
    if length and len(digits) > length:
        raise CodeError(
            f"{digits!r} needs {len(digits)} characters, more than the "
            f"{length} allowed; a format with {length} characters holds values "
            f"below {32 ** length}"
        )
    return digits.rjust(length, "0") if length else digits


def decode_int(code: str) -> int:
    """The integer behind a code, inverting :func:`encode_int`."""
    normalised = normalise(code)
    if not normalised:
        raise CodeError("an empty string is not a code")
    value = 0
    for character in normalised:
        value = (value << 5) | CROCKFORD.index(character)
    return value


@dataclass(frozen=True)
class Parsed:
    """What a code turned out to be."""

    code: str
    body: str
    check: str
    prefix: str = ""
    #: The integer behind the body, when the format is sequential. None for a
    #: random code, where the body is not a number and pretending otherwise
    #: would invite arithmetic on it.
    value: int | None = None

    def __str__(self) -> str:
        return self.code


@dataclass(frozen=True)
class CodeFormat:
    """How one family of identifiers is spelled.

    ``INV-7K2M-9P4Q`` is a prefix, two groups of four, and a check character:

    >>> invoices = CodeFormat(length=8, prefix="INV", group=4, check="crockford")
    """

    #: Characters in the body, excluding prefix, separators and check digits.
    length: int = 10
    #: An uppercase tag, so a person holding two codes can tell which is which.
    #: Worth more than it looks: most "wrong code" reports are a code pasted
    #: into the wrong field.
    prefix: str = ""
    #: Insert a separator every N characters. 4 is the usual choice, because a
    #: group of four is about what a person holds in mind at once.
    group: int = 0
    separator: str = "-"
    check: str = "crockford"

    def __post_init__(self) -> None:
        if self.length < 1:
            raise CodeError(f"a code needs at least one character, got {self.length}")
        if self.length > 64:
            raise CodeError(
                f"{self.length} characters is longer than any person will "
                "retype; at that size use a UUID and a copy button"
            )
        if self.check not in schemes:
            raise CodeError(
                f"unknown check scheme {self.check!r}; known: "
                f"{', '.join(sorted(schemes))}"
            )
        if self.check in {"damm", "luhn", "mod97"}:
            raise CodeError(
                f"the {self.check!r} scheme works on digits only and this "
                "format uses the full alphabet; use check='crockford', or "
                "call the scheme directly on a numeric code"
            )
        if self.group < 0:
            raise CodeError(f"a group size cannot be negative, got {self.group}")
        if self.prefix:
            if not self.prefix.isalnum() or not self.prefix.isascii():
                raise CodeError(
                    f"a prefix must be alphanumeric ASCII, got {self.prefix!r}"
                )
            if self.separator and self.separator in self.prefix:
                raise CodeError(
                    f"the prefix {self.prefix!r} contains the separator "
                    f"{self.separator!r}, so a parsed code could not be split"
                )
        if self.group and not self.separator:
            raise CodeError("grouping needs a separator")

    # -- facts about the format --------------------------------------------

    @property
    def check_length(self) -> int:
        return schemes[self.check][2]

    @property
    def total_length(self) -> int:
        """Characters in the body and check digits together."""
        return self.length + self.check_length

    @property
    def space(self) -> int:
        """How many distinct codes the format can hold."""
        return 32 ** self.length

    @property
    def entropy_bits(self) -> float:
        """Bits of randomness in a random code of this format.

        Exactly 5 per character, because the alphabet has exactly 32 symbols.
        """
        return self.length * 5.0

    def collision_after(self, chance: float = 0.5) -> int:
        """How many random codes before a collision is this likely.

        The birthday bound. The number people expect is far larger than the
        real one: a 6-character code has a billion possibilities and a 50%
        chance of a repeat after about 41,000 of them.
        """
        if not 0 < chance < 1:
            raise CodeError(f"a chance must be between 0 and 1, got {chance}")
        return int(math.sqrt(2 * self.space * math.log(1 / (1 - chance))))

    def describe(self) -> str:
        example = self.format("".join("X" * self.length), check="?" * self.check_length)
        parts = [
            f"{example} ({self.total_length} characters",
            f"{self.entropy_bits:.0f} bits",
            f"check: {self.check})",
        ]
        return ", ".join(parts)

    # -- making codes ------------------------------------------------------

    def format(self, body: str, *, check: str | None = None) -> str:
        """Assemble a body into a finished code."""
        digits = body if check is not None else schemes[self.check][0](body)
        whole = body + (check if check is not None else digits)
        if self.group:
            grouped = self.separator.join(
                whole[index : index + self.group]
                for index in range(0, len(whole), self.group)
            )
        else:
            grouped = whole
        return f"{self.prefix}{self.separator}{grouped}" if self.prefix else grouped

    def random(self, *, rng: Callable[[int], int] | None = None) -> str:
        """A random code.

        Uses :mod:`secrets` by default, not :mod:`random`. A code is often a
        capability - an invitation, a reset link, a short share URL - and
        Mersenne Twister output is reconstructible from a few hundred samples.
        """
        choose = rng or secrets.randbelow
        body = "".join(CROCKFORD[choose(32)] for _ in range(self.length))
        return self.format(body)

    def sequential(self, value: int) -> str:
        """The code for a number, zero-padded to the format's length.

        For when codes must be countable. Visible and guessable by design: do
        not use it for anything that grants access.
        """
        return self.format(encode_int(value, length=self.length))

    def timestamped(
        self, *, clock: Callable[[], float] | None = None, random_bits: int = 0
    ) -> str:
        """A code that sorts by creation time.

        The time goes at the front, big-endian, so lexical order is
        chronological - which is what makes codes usable as a primary key
        without a second index. ``random_bits`` characters of randomness are
        appended so that two codes made in the same millisecond still differ.
        """
        if random_bits < 0 or random_bits >= self.length:
            raise CodeError(
                f"random_bits must leave room for the timestamp: "
                f"0 to {self.length - 1}, got {random_bits}"
            )
        now = (clock or time.time)()
        milliseconds = int(now * 1000)
        stamp_length = self.length - random_bits
        stamp = encode_int(milliseconds)
        if len(stamp) > stamp_length:
            # Keeping the low-order end: the high end is the same for every
            # code made this century, so dropping it costs nothing and
            # truncating the other end would break the ordering.
            stamp = stamp[-stamp_length:]
        stamp = stamp.rjust(stamp_length, "0")
        tail = "".join(CROCKFORD[secrets.randbelow(32)] for _ in range(random_bits))
        return self.format(stamp + tail)

    def many(self, count: int, *, unique: bool = True) -> list[str]:
        """``count`` random codes.

        Unique by default, and it raises rather than looping forever when the
        space is too small - a format that cannot produce what was asked for is
        a design error worth hearing about immediately.
        """
        if count < 0:
            raise CodeError(f"cannot make {count} codes")
        if not unique:
            return [self.random() for _ in range(count)]
        if count > self.space:
            raise CodeError(
                f"cannot make {count:,} unique codes from a format holding "
                f"{self.space:,}; use length={self.length + 1} or more"
            )
        if count > self.space * 9 // 10:
            # The coupon-collector tail is where all the time goes: drawing the
            # last tenth of a space costs more than the first nine tenths
            # together. A caller asking for nearly all of it wants an
            # enumeration, not sampling, so say so rather than spinning.
            raise CodeError(
                f"{count:,} is more than nine tenths of the {self.space:,} "
                f"codes this format holds, and random sampling spends most of "
                f"its time on the last few; use length={self.length + 1}, or "
                f"enumerate with sequential()"
            )
        seen: set[str] = set()
        attempts = 0
        limit = max(count * 20, 1000)
        while len(seen) < count:
            seen.add(self.random())
            attempts += 1
            if attempts > limit:
                raise CodeError(
                    f"gave up after {attempts:,} attempts with {len(seen):,} of "
                    f"{count:,} codes; the format holds {self.space:,}, which "
                    "is too close to what was asked for"
                )
        return list(seen)

    # -- reading codes -----------------------------------------------------

    def parse(self, code: str, *, sequential: bool = False) -> Parsed:
        """Validate and take apart a code.

        Raises rather than returning None, because a code failing its own check
        digit is the error this library exists to surface - and the message
        says which part is wrong.
        """
        if not isinstance(code, str):
            raise CodeError(f"a code must be a string, not {type(code).__name__}")
        text = code.strip()
        if not text:
            raise CodeError("an empty string is not a code")

        if self.prefix:
            head = text[: len(self.prefix)]
            if not _same_prefix(head, self.prefix):
                raise CodeError(
                    f"{code!r} does not start with {self.prefix!r}; it starts "
                    f"with {head!r}, so this is probably a code of another kind"
                )
            text = text[len(self.prefix) :]

        try:
            normalised = normalise(text)
        except AlphabetError as error:
            raise CodeError(f"{code!r}: {error}") from None

        if len(normalised) != self.total_length:
            raise CodeError(
                f"{code!r} has {len(normalised)} characters after the prefix; "
                f"this format has {self.length} plus {self.check_length} "
                f"check, so {self.total_length}"
            )

        body = normalised[: self.length]
        check = normalised[self.length :]
        expected = schemes[self.check][0](body)
        if check != expected:
            raise CheckError(
                f"{code!r} fails its check character: the body {body!r} needs "
                f"{expected!r}, not {check!r}. One character is probably wrong "
                "- try suggest() to find which"
            )
        return Parsed(
            code=self.format(body),
            body=body,
            check=check,
            prefix=self.prefix,
            value=decode_int(body) if sequential else None,
        )

    def valid(self, code: str) -> bool:
        """Whether a code fits this format, without raising."""
        try:
            self.parse(code)
        except (CodeError, CheckError, AlphabetError):
            return False
        return True

    def suggest(self, code: str, *, limit: int = 5) -> list[str]:
        """Codes one plausible mistake away from this one that do validate.

        The point of a check digit is not only to reject. The mistakes
        tried are the ones people make: one character wrong (about 80% of
        manual errors), two adjacent swapped (about 10%), one dropped, one
        doubled.

        How decisive the answer is depends on the check length, and the
        difference is large. With ``check="crockford"`` a single typo leaves
        about nine candidates, because one character in a 32-symbol alphabet
        cannot distinguish more than that. With ``check="crockford2"`` it is
        usually exactly one, which is the difference between a list and an
        answer.
        """
        if limit < 1:
            raise CodeError(f"limit must be at least 1, got {limit}")
        text = code.strip()
        if self.prefix and text[: len(self.prefix)].upper() == self.prefix.upper():
            text = text[len(self.prefix) :]
        cleaned = strip_separators(text).upper()
        candidates: list[str] = []
        seen: set[str] = set()

        def consider(attempt: str) -> None:
            if attempt in seen or len(attempt) != self.total_length:
                return
            seen.add(attempt)
            if self.valid(self.format(attempt[: self.length], check=attempt[self.length :])):
                candidates.append(self.format(attempt[: self.length]))

        # One character wrong, which is about 80% of manual errors.
        for position in range(len(cleaned)):
            for character in CROCKFORD:
                if character != cleaned[position]:
                    consider(cleaned[:position] + character + cleaned[position + 1 :])
        # Two adjacent swapped, about 10%.
        for position in range(len(cleaned) - 1):
            if cleaned[position] != cleaned[position + 1]:
                consider(
                    cleaned[:position]
                    + cleaned[position + 1]
                    + cleaned[position]
                    + cleaned[position + 2 :]
                )
        # One too many, or one too few.
        for position in range(len(cleaned)):
            consider(cleaned[:position] + cleaned[position + 1 :])
        for position in range(len(cleaned) + 1):
            for character in CROCKFORD:
                consider(cleaned[:position] + character + cleaned[position:])

        return candidates[:limit]
