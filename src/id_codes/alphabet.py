"""The alphabet: which characters a code may contain, and what a reader meant.

The point of a readable identifier is that a person can copy it off a screen,
read it down a phone line, or write it on a form, and it still arrives intact.
Everything here follows from that:

- **No ``0``/``O``, ``1``/``I``/``l``.** They are the same shape in most fonts
  and the same sound in several languages. Excluding them costs about 4 bits per
  10 characters and removes the most common transcription error outright.
- **No ``U``.** Not for legibility: removing it means no code can spell a short
  English obscenity, which Crockford's base32 observed and which matters the
  first time a support agent has to read one aloud.
- **Case-insensitive on input, uppercase on output.** A person retyping a code
  will not preserve case, so treating case as meaningful guarantees failures
  that look like corruption.
- **Confusable characters are *mapped*, not rejected.** Someone who types
  ``O`` meant ``0``; refusing is technically right and useless. Mapping is only
  safe because the alphabet excludes the target's twin.
"""

from __future__ import annotations

from typing import Mapping

__all__ = [
    "AlphabetError",
    "CROCKFORD",
    "DAMM_MATRIX",
    "decode_char",
    "normalise",
    "strip_separators",
]


class AlphabetError(ValueError):
    """A code containing something the alphabet does not allow."""


#: Crockford's base32: the digits and the uppercase letters, minus I, L, O and
#: U. 32 symbols, so exactly 5 bits each, which is why the arithmetic in
#: ``codes`` is shifts rather than divisions.
CROCKFORD = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"

#: What a reader probably meant. Each key is a character outside the alphabet
#: whose shape or sound matches one inside it.
CONFUSIONS: Mapping[str, str] = {
    "O": "0",
    "o": "0",
    "I": "1",
    "i": "1",
    "L": "1",
    "l": "1",
    "|": "1",
    "U": "V",
    "u": "V",
}

#: Characters people insert for legibility and which carry no information.
SEPARATORS = " -_.\u2010\u2011\u2012\u2013\u2014\u00a0\t\n\r"

_INDEX = {character: value for value, character in enumerate(CROCKFORD)}


def strip_separators(text: str) -> str:
    """Remove the characters a reader adds for legibility.

    Including the Unicode dashes, because a code pasted out of a word processor
    or a PDF arrives with an en dash where a hyphen was typed, and a validator
    that calls that corrupt is wrong about which thing is broken.
    """
    return "".join(character for character in text if character not in SEPARATORS)


def decode_char(character: str) -> int:
    """The value of one character, mapping the confusable ones.

    Raises :class:`AlphabetError` naming the character and its position's
    options, because "invalid code" tells a person nothing they can act on.
    """
    if len(character) != 1:
        raise AlphabetError(
            f"expected one character, got {len(character)} ({character!r})"
        )
    mapped = CONFUSIONS.get(character, character).upper()
    if mapped not in _INDEX:
        hint = ""
        if character.upper() in {"I", "L", "O", "U"}:  # pragma: no cover - mapped above
            hint = ""
        raise AlphabetError(
            f"{character!r} is not part of the alphabet; codes use digits and "
            f"the uppercase letters except I, L, O and U{hint}"
        )
    return _INDEX[mapped]


def normalise(text: str, *, keep_separators: bool = False) -> str:
    """A code as the library understands it: uppercase, mapped, unseparated.

    What two codes must agree on to be the same code. Storing the normalised
    form and comparing against it is the only way a lookup survives a person
    typing ``o`` for zero.
    """
    if not isinstance(text, str):
        raise AlphabetError(f"a code must be a string, not {type(text).__name__}")
    cleaned = text if keep_separators else strip_separators(text)
    return "".join(CROCKFORD[decode_char(character)] for character in cleaned)


#: The quasigroup Damm's algorithm needs: a Latin square whose diagonal is all
#: zeroes. Any such square works; this is the standard order-10 one, and the
#: zero diagonal is what makes a single transposition always detectable.
DAMM_MATRIX: tuple[tuple[int, ...], ...] = (
    (0, 3, 1, 7, 5, 9, 8, 6, 4, 2),
    (7, 0, 9, 2, 1, 5, 4, 8, 6, 3),
    (4, 2, 0, 6, 8, 7, 1, 3, 5, 9),
    (1, 7, 5, 0, 9, 8, 3, 4, 2, 6),
    (6, 1, 2, 3, 0, 4, 5, 9, 7, 8),
    (3, 6, 7, 4, 2, 0, 9, 5, 8, 1),
    (5, 8, 6, 9, 7, 2, 0, 1, 3, 4),
    (8, 9, 4, 5, 3, 6, 2, 0, 1, 7),
    (9, 4, 3, 8, 6, 1, 7, 2, 0, 5),
    (2, 5, 8, 1, 4, 3, 6, 7, 9, 0),
)
