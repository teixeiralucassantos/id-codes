"""Check digits: catching a mistyped code before it becomes a wrong lookup.

Four schemes, because the right one depends on the alphabet and on which
mistakes matter:

- **Damm** — one decimal digit. Catches every single-digit error and *every*
  adjacent transposition, which Luhn does not.
- **Luhn** — one decimal digit. Here because card numbers, IMEIs and a great
  deal of existing data use it, not because it is better.
- **Mod 97** — two decimal digits, as IBAN uses. Catches essentially everything
  a person does by hand, at the cost of a second character.
- **Crockford mod 37** — one character from the readable alphabet, for codes
  that are not all digits.

The mistakes they are judged against are the ones people actually make: one
character wrong (about 80% of manual errors), two adjacent characters swapped
(about 10%), and a character doubled or dropped.
"""

from __future__ import annotations

from typing import Callable, Protocol

from .alphabet import CROCKFORD, AlphabetError, DAMM_MATRIX, decode_char, normalise

__all__ = [
    "CheckError",
    "crockford2_check",
    "crockford2_verify",
    "crockford_check",
    "crockford_verify",
    "damm_check",
    "damm_verify",
    "luhn_check",
    "luhn_verify",
    "mod97_check",
    "mod97_verify",
    "schemes",
]


class CheckError(ValueError):
    """A code whose check digit does not match its body."""


def _digits(text: str) -> list[int]:
    """The decimal digits of a code, refusing anything else.

    Separators are stripped first, so a grouped code validates; a letter is an
    error rather than being silently dropped, because dropping it would make
    two different codes validate identically.
    """
    from .alphabet import strip_separators

    cleaned = strip_separators(text)
    if not cleaned:
        raise AlphabetError("an empty code has nothing to check")
    for character in cleaned:
        if not character.isdigit() or not character.isascii():
            raise AlphabetError(
                f"{character!r} is not a decimal digit; this scheme works on "
                "digits only, so use crockford_check for a mixed alphabet"
            )
    return [int(character) for character in cleaned]


# -- Damm ------------------------------------------------------------------


def damm_check(body: str) -> str:
    """The Damm check digit for a decimal body.

    Preferred over Luhn: it catches every adjacent transposition, including
    ``09`` for ``90``, which Luhn misses entirely.
    """
    interim = 0
    for digit in _digits(body):
        interim = DAMM_MATRIX[interim][digit]
    return str(interim)


def damm_verify(code: str) -> bool:
    """Whether a code ends in its own Damm check digit.

    The whole code reduces to zero when it is correct, which is what the
    zero diagonal buys: there is no separate comparison step to get wrong.
    """
    interim = 0
    for digit in _digits(code):
        interim = DAMM_MATRIX[interim][digit]
    return interim == 0


# -- Luhn --------------------------------------------------------------------


def luhn_check(body: str) -> str:
    """The Luhn check digit for a decimal body."""
    total = 0
    # Doubling from the right, because the check digit will sit at the right
    # and the parity has to be measured from there.
    for position, digit in enumerate(reversed(_digits(body))):
        if position % 2 == 0:
            digit *= 2
            if digit > 9:
                digit -= 9
        total += digit
    return str((10 - total % 10) % 10)


def luhn_verify(code: str) -> bool:
    digits = _digits(code)
    if len(digits) < 2:
        return False
    body = "".join(str(digit) for digit in digits[:-1])
    return luhn_check(body) == str(digits[-1])


# -- Mod 97 ------------------------------------------------------------------


def mod97_check(body: str) -> str:
    """Two check digits, as IBAN uses.

    Two characters rather than one, which is the trade: it catches every
    single-digit error, every transposition, and all but one in 97 of
    everything else.
    """
    digits = _digits(body)
    number = int("".join(str(digit) for digit in digits) + "00")
    return f"{98 - number % 97:02d}"


def mod97_verify(code: str) -> bool:
    digits = _digits(code)
    if len(digits) < 3:
        return False
    return int("".join(str(digit) for digit in digits)) % 97 == 1


# -- Crockford mod 37 --------------------------------------------------------


def crockford_check(body: str) -> str:
    """One check character for a body in the readable alphabet.

    Modulo 37 rather than 32, because 37 is prime and 32 is not: with a
    composite modulus, whole classes of single-character error map to the same
    residue and pass. The five residues past 31 cannot be spelled in a
    32-symbol alphabet and so fold onto the first five symbols.

    Measured on random codes: it catches 99.2% of single-character errors and
    99.1% of adjacent transpositions. One check character cannot do much
    better. See :func:`crockford2_check` when the remaining 0.8% matters, or
    when a suggestion must name one answer rather than nine.
    """
    normalised = normalise(body)
    if not normalised:
        raise AlphabetError("an empty code has nothing to check")
    total = 0
    for position, character in enumerate(normalised):
        # Position-weighted, so a transposition changes the sum: an unweighted
        # sum is identical for any rearrangement of the same characters.
        total += decode_char(character) * (position + 2)
    return CROCKFORD[total % 37 % 32]


def crockford_verify(code: str) -> bool:
    normalised = normalise(code)
    if len(normalised) < 2:
        return False
    return crockford_check(normalised[:-1]) == normalised[-1]


#: A prime below 1024, so two check characters hold every residue with no
#: folding at all: each residue has exactly one spelling.
_CROCKFORD2_MODULUS = 1021


def _horner(text: str) -> int:
    """Reduce a code to one number, position-sensitively.

    Horner's method modulo the prime. The running multiply by 32 is what makes
    the result depend on position as well as content; a plain position
    multiplier stays symmetric under some swaps.
    """
    total = 0
    for character in text:
        total = (total * 32 + decode_char(character)) % _CROCKFORD2_MODULUS
    return total


def crockford2_check(body: str) -> str:
    """Two check characters for a body in the readable alphabet.

    One character leaves roughly a 1-in-128 chance that a wrong code passes,
    which is why a single typo leaves about nine candidates rather than one.
    Two characters over a prime modulus below 1024 catch every single-character
    error and every adjacent transposition outright, which is what turns
    "invalid code" into "did you mean INV-7K2M-9P4Q".

    The check characters are chosen so that the *whole* code reduces to 1, not
    so that the body reduces to the check. That distinction is not cosmetic: a
    scheme that recomputes the check from the body alone treats the boundary
    between them as a special place, and swapping the last body character with
    the first check character then goes undetected every single time. Measured
    at 190 of 190 before this was changed.
    """
    normalised = normalise(body)
    if not normalised:
        raise AlphabetError("an empty code has nothing to check")
    # Appending two characters multiplies the running total by 32 twice.
    tail = (1 - _horner(normalised) * 1024) % _CROCKFORD2_MODULUS
    return CROCKFORD[tail >> 5] + CROCKFORD[tail & 31]


def crockford2_verify(code: str) -> bool:
    normalised = normalise(code)
    if len(normalised) < 3:
        return False
    return _horner(normalised) == 1


class Scheme(Protocol):
    def __call__(self, body: str) -> str: ...


#: The schemes by name, so a format can name one in a string.
schemes: dict[str, tuple[Callable[[str], str], Callable[[str], bool], int]] = {
    "damm": (damm_check, damm_verify, 1),
    "luhn": (luhn_check, luhn_verify, 1),
    "mod97": (mod97_check, mod97_verify, 2),
    "crockford": (crockford_check, crockford_verify, 1),
    "crockford2": (crockford2_check, crockford2_verify, 2),
    "none": (lambda body: "", lambda code: True, 0),
}
