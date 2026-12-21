"""Readable identifiers with check digits: generation, validation and typo correction."""

from .alphabet import CROCKFORD, AlphabetError, normalise, strip_separators
from .checks import (
    CheckError,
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
    schemes,
)
from .codes import CodeError, CodeFormat, Parsed, decode_int, encode_int

__version__ = "0.1.0"

__all__ = [
    "CROCKFORD",
    "AlphabetError",
    "CheckError",
    "CodeError",
    "CodeFormat",
    "Parsed",
    "crockford2_check",
    "crockford2_verify",
    "crockford_check",
    "crockford_verify",
    "damm_check",
    "damm_verify",
    "decode_int",
    "encode_int",
    "luhn_check",
    "luhn_verify",
    "mod97_check",
    "mod97_verify",
    "normalise",
    "schemes",
    "strip_separators",
]
