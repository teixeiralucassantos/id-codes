# id-codes

Identifiers a person can read off a screen, say down a phone line and type into
a form — with a check digit strong enough that a typo becomes **"did you mean
INV-7K2M-9P4Q"** instead of "invalid code".

## Problem

A UUID is correct and unusable by a human. The usual replacement — a short
random string — brings four problems that each surface as a support ticket:

- **`0`/`O` and `1`/`I`/`l`** are the same shape in most fonts and the same
  sound in several languages.
- **Case** is not preserved by anyone retyping anything.
- **A single wrong character** turns a valid code into a different valid code,
  so the lookup fails and nobody knows why.
- **Even with a check digit**, Luhn — the one everybody reaches for — misses
  3.8% of adjacent transpositions, including `09` for `90`.

## Install

```bash
pip install -e ".[dev]"
```

Requires Python 3.10+. No runtime dependencies.

## Usage

```python
from id_codes import CodeFormat

invoices = CodeFormat(length=8, prefix="INV", group=4, check="crockford2")

invoices.random()              # 'INV-TYJ9-BTQ1-MN'
invoices.sequential(1000)      # 'INV-0000-0Z8-...'  sorts like the number
invoices.timestamped()         # sorts by creation time
invoices.many(50_000)          # unique, or it refuses

invoices.valid("inv tyj9 btq1 mn")   # True
invoices.parse(code).body            # the code without prefix or check
invoices.suggest("INV-TYJ9-XTQ1-MN") # ['INV-TYJ9-BTQ1-MN']
```

All of these are the same code:

```
INV-TYJ9-BTQ1-MN    inv-tyj9-btq1-mn    INV TYJ9 BTQ1 MN
INVTYJ9BTQ1MN       INV–TYJ9–BTQ1–MN    INU-TYJ9-BTQ1-MN
```

The last two are the ones that matter: an en dash is what a word processor or a
PDF gives back when a hyphen was typed, and `INU` for `INV` is the same mistake
as `O` for zero.

### Choosing a check scheme

Measured on random codes, not quoted from a specification:

| Scheme       | Characters | Single error | Transposition | Suggestions per typo |
| ------------ | ---------: | -----------: | ------------: | -------------------: |
| `crockford2` |          2 |     **100%** |      **100%** |                **1** |
| `crockford`  |          1 |        99.3% |         99.1% |                    9 |
| `mod97`      |  2 (digits) |         100% |          100% |                    – |
| `damm`       |  1 (digit) |         100% |          100% |                    – |
| `luhn`       |  1 (digit) |         100% |     **96.2%** |                    – |

The last column is the one that decides the default. One character over a
32-symbol alphabet cannot distinguish between the nine codes a single typo
could have been, so `suggest` returns a list. Two characters make it an answer.

Use `damm`, `luhn` or `mod97` for codes that are all digits — card numbers,
account numbers, meter readings. `luhn` is here because a great deal of
existing data uses it, not because it is good.

## Decisions worth knowing

**The alphabet excludes `I`, `L`, `O` and `U`.** The first three are
unreadable; `U` is excluded so that no code can spell a short English
obscenity, which matters the first time a support agent reads one aloud.

**Confusable characters are *mapped*, not rejected.** Someone who types `O`
meant `0`. Refusing is technically right and useless. Mapping is only safe
because the alphabet excludes the target's twin — there is no real `O` for an
`O` to be confused with.

**Unicode dashes count as separators.** A code pasted out of a PDF arrives with
an en dash, and a validator that calls that corrupt is wrong about which thing
is broken.

**The check covers the whole code, not the body.** A scheme that recomputes the
check from the body and compares treats the boundary between them as a special
place: swapping the last body character with the first check character then
goes undetected **every single time** — measured at 190 of 190 before this was
changed. Making the whole code reduce to a constant removes the boundary.

**Modulo 1021, a prime below 1024.** With a composite modulus, whole classes of
single-character error map to the same residue and pass. 1021 also means every
residue has exactly one two-character spelling, with no folding.

**Length is part of the check, and is compared first.** No positional scheme
can see a dropped *leading zero* — the number is the same — and a drop or an
insertion only has a 1-in-1,021 chance of colliding. The fixed length catches
both with certainty, which is why `parse` compares it before the check digit.

**`parse` raises; `valid` does not.** A code failing its own check digit is the
error this library exists to surface, and the message says which part is wrong
and points at `suggest`. `valid` is there for the times a boolean is what the
caller wants.

**A wrong prefix says "probably a code of another kind."** Most "wrong code"
reports are a code pasted into the wrong field, and naming that saves a round
trip.

**`random()` uses `secrets`, not `random`.** A code is often a capability — an
invitation, a reset link, a share URL — and Mersenne Twister output is
reconstructible from a few hundred samples.

**`sequential()` is guessable by design.** It is for codes that must be
countable. Do not use it for anything that grants access.

**`timestamped()` puts the time at the front, big-endian**, so lexical order is
chronological — which is what lets a code be a primary key without a second
index. Without `random_bits`, two codes made in the same millisecond are
identical, and that is stated rather than hidden.

**`many()` refuses more than nine tenths of the space.** The coupon-collector
tail is where all the time goes: drawing the last tenth costs more than the
first nine tenths together. A caller asking for nearly all of it wants an
enumeration, and is told so.

**`collision_after()` exists because the intuition is wrong.** A 6-character
code has a billion possibilities and a 50% chance of a repeat after about
38,000 of them.

**Encoding is big-endian**, so codes sort in the same order as the numbers
behind them.

## Architecture

| Module        | Responsibility                                             |
| ------------- | ---------------------------------------------------------- |
| `alphabet.py` | Which characters are allowed, and what a reader meant.      |
| `checks.py`   | The five check schemes, and a registry naming them.         |
| `codes.py`    | `CodeFormat`: generating, formatting, parsing, suggesting.  |

```
src/id_codes/
    __init__.py  alphabet.py  checks.py  codes.py
tests/
    test_checks.py  test_codes.py
```

## Tests

```bash
pytest
```

182 tests. The check-digit tests are exhaustive rather than illustrative: every
single-character substitution at every position, and every adjacent
transposition, across many random codes. Bugs they caught:

- **The boundary transposition**, above: 190 undetected out of 190, from
  verifying the body against the check instead of reducing the whole code.
- **`many()` would spin** drawing the last few codes of a nearly-full space,
  because the guard only refused counts *larger* than the space.
- **A confused prefix was refused.** `INU` for `INV` is the same mistake the
  alphabet absorbs everywhere else, and the prefix is retyped along with the
  rest.

Three of my own test expectations were wrong rather than the code, and the
corrections are the interesting part:

- Damm and mod 97 **ignore a leading zero** — inherent to every positional
  scheme, not a flaw in either.
- A dropped character is **not** certain to be caught by a check digit; the
  length is what catches it.
- `suggest` with a one-character check returns about nine candidates, not one.
  The docstring claiming otherwise was wrong, and measuring it is what produced
  `crockford2`.

## Known limitations

- **No cryptographic authentication.** A check digit catches mistakes, not
  forgery: anyone can compute a valid code. For an unguessable capability, use
  `random()` with enough length and treat the code as a secret; for one that
  cannot be forged, sign it.
- **`suggest` is O(length × 32).** Fine for a code a person typed; not for a
  batch.
- **No base58, base62, or hexadecimal.** One alphabet, chosen for being read
  aloud.
- **Case is discarded**, so a format cannot hold more than 5 bits a character.
- **Grouping applies to the body and check together**, so an 8-character body
  with 2 check characters grouped by 4 reads `XXXX-XXXX-??`.
- **`timestamped()` keeps only the low-order end of the clock** when the format
  is short, so ordering is guaranteed within a span, not forever.
- **No registry of issued codes.** Uniqueness within one `many()` call is
  guaranteed; across calls, that is the database's job.

## License

MIT — see [LICENSE](LICENSE).
