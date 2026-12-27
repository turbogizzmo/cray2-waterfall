#!/usr/bin/env python3
"""CRAY-2 background processor floating point, in integer arithmetic only.

Nothing here uses the host's floating point: every value is a 64-bit word or a Python
integer / Fraction.  It is OUR reading of the documents below; no genuine CRAY-2 result
is held to compare with.  Each rule cites its page.  INFERENCE marks what no page states.

  HR   HR-2000, CRAY-2 Computer System Functional Description, May 1985
       (2.5.2 Floating-point arithmetic, pp. 2-11 to 2-20; figures 2-2 to 2-5)
  HR89 HR-0200-0D, the June 1989 edition (same section, pp. 2-12 to 2-21); used where it
       prints more than the 1985 edition
  SR   SR-2000-0, "CRAY-2 Computing System" hardware description, December 1982, PDF
       pp. 30-35.  It describes the adder step by step, which HR does not.  It is a
       description of the design of 1982: its instruction numbers differ from HR's, so
       its detail may not be that of the machine as built.

Format (HR p. 2-12, fig. 2-2): bit 2^63 sign, bits 2^62-2^48 exponent biased by 40000
octal, bits 2^47-2^0 coefficient, a signed-magnitude fraction with the binary point to
the left of bit 2^47.

Every function returns (word, error).  `error` is the "error signal sent to the
Background Port Status register"; what the register does with it is cray2.Background's.
"""
from fractions import Fraction
import math

M48 = (1 << 48) - 1
M64 = (1 << 64) - 1
BIAS = 0o40000
OVER = 0o60000            # HR p. 2-13: exponents 60000 and greater have overflowed
UNDER = 0o20000           # HR p. 2-13: exponents less than 20000 have underflowed
# HR p. 2-13: "Each floating-point operation forces a signature exponent"
SIG_ADD, SIG_MUL, SIG_RECIP, SIG_SQRT = 0o60000, 0o60001, 0o60002, 0o60004
INT_EXP = 0o40060         # HR p. 2-12; SR p. 35: the constant 0 40060 0000000000000000


class NotModelled(Exception):
    """An operand for which no page says what the hardware does, and we will not guess."""


def unpack(w):
    return (w >> 63) & 1, (w >> 48) & 0o77777, w & M48


def pack(sign, exp, coef):
    return ((sign & 1) << 63) | ((exp & 0o77777) << 48) | (coef & M48)


# ---------------------------------------------------------------------------------------
# Floating-point Add unit: 120, 121, 170-173 (HR p. 2-13; SR pp. 33-34)
# ---------------------------------------------------------------------------------------
def fadd(a, b, subtract=False):
    """Sum or difference.

    SR pp. 33-34, step by step:
      - the exponents are subtracted; the sign of the difference picks the larger operand;
      - the larger coefficient enters a 49-bit adder with a one "round bit" in the 49th
        position, the smaller with a zero there;
      - the smaller field is complemented if the signs disagree, then shifted down by the
        exponent difference (ones come in at the top when complemented, as SR draws it);
      - the two are added in the 49-bit window; a carry out of the top is kept;
      - a negative result is replaced by its complement plus a one in the 48th position;
      - leading zeros are counted and the coefficient normalised; an adder overflow is a
        one-place shift the other way; the exponent of the larger operand is corrected;
      - an all-zero result coefficient clears the exponent too: a word of all zeros.
    HR p. 2-13 says the same in one sentence ("one operand coefficient is shifted right for
    exponent matching. The coefficient from this shifting operation is rounded up") and adds
    that the result is always normalised.
    Subtraction "is essentially identical ... the toggle of the sign bit for the subtrahend"
    (SR p. 34; HR p. 2-13).

    INFERENCE:
      - the round position is dropped before the left shift that normalises, and zeros come
        in.  SR does not say; but HR p. 2-12 says an unnormalised number is normalised by
        adding zero and prints +1 as 0 40001 4000000000000000, which a round bit shifted
        into the coefficient would spoil.  The gate-level model's one recorded sum
        (0 + 60047ffbffffffff -> coefficient fff7fffffffe) agrees.
      - when the exponents are equal the first operand is taken as the larger; the result
        does not depend on the choice.
      - a result exponent of 60000 or more is an overflow like an operand's (HR p. 2-13:
        "when an overflow condition is detected by the hardware the result exponent is
        forced"); a result exponent below 20000 is delivered as all zeros (HR p. 2-13:
        such values "are treated as if they had a zero value").
      - when an overflow exponent is forced, sign and coefficient are those the sequence
        computes.  HR gives only the exponent.
    """
    sa, ea, ca = unpack(a)
    sb, eb, cb = unpack(b)
    if subtract:
        sb ^= 1
    err = ea >= OVER or eb >= OVER           # HR p. 2-13: "one or both operands with an overflow exponent"
    if ea >= eb:
        sl, e, cl, ss, cs, d = sa, ea, ca, sb, cb, ea - eb
    else:
        sl, e, cl, ss, cs, d = sb, eb, cb, sa, ca, eb - ea
    x = 2 * cl + 1                            # larger: coefficient and a one round bit
    if sl == ss:
        x += (2 * cs) >> d                    # smaller: zero round bit, shifted down
    else:
        x += (-2 * cs - 1) >> d               # complemented (-2c-1), ones shifted in: Python's >> floors
    sign = sl
    if x < 0:
        x, sign = -x + 1, ss                  # "a complement of the data and the addition of a one bit
                                              #  in the 48th bit position" (value 2; the complement is -x-1)
    if x >> 49:                               # carry out of the 49-bit window: one-place correction
        coef, e = x >> 2, e + 1
    else:
        coef = x >> 1                         # INFERENCE: round position dropped here
    if coef == 0:
        return 0, err                         # "A word of all zeros is delivered"
    n = 48 - coef.bit_length()
    coef, e = coef << n, e - n
    if err or e >= OVER:
        return pack(sign, SIG_ADD, coef), True
    if e < UNDER:
        return 0, False                       # INFERENCE (see above); "The hardware does not indicate"
    return pack(sign, e, coef), False


def fix(a):
    """122, 174: floating point to integer.

    HR p. 2-14: done "by adding the operand to a constant integer"; at most 48 bits, sign
    extended to 64; a value "greater than a 48-bit integer" is an error and the result is zero.
    SR p. 35: the constant is 0 40060 0000000000000000; "The round bit is omitted in this
    process"; the coefficient field is masked into the result; a negative result is
    complemented and one is added.
    INFERENCE: the fraction is dropped toward zero for negative operands as for positive
    (SR's complement-then-shift would not obviously do that; it does not say); the test for
    "greater than a 48-bit integer" is exponent above 40060.
    """
    s, e, c = unpack(a)
    if e > INT_EXP:
        return 0, True
    d = INT_EXP - e
    mag = c >> d if d < 48 else 0
    return (-mag if s else mag) & M64, False


def flt(a):
    """123, 175: integer to floating point.

    HR p. 2-14: done "by adding the operand to a constant and using the floating-point
    normalize hardware"; "The maximum allowable size of the integer operand is 48 bits; if
    greater, no error is flagged. The bits above 48 bits are discarded".  HR p. 2-12 prints
    +1 as 0 40001 4000000000000000 and -1 as 1 40001 4000000000000000.
    INFERENCE: a negative integer (bit 2^63 set) is negated first and the low 48 bits of its
    magnitude are used.  HR says nothing of negative operands beyond printing -1.
    """
    s = a >> 63
    mag = ((-a) & M64 if s else a) & M48
    if mag == 0:
        return 0, False
    n = 48 - mag.bit_length()
    return pack(s, INT_EXP - n, mag << n), False


# ---------------------------------------------------------------------------------------
# Floating-point Multiply unit
# ---------------------------------------------------------------------------------------
def matrix56(ca, cb):
    """The 48-by-48 matrix of logical product bits, "truncated 8 bit positions below the
    low-order result coefficient bit" (HR p. 2-14, fig. 2-3): every product bit a_i*b_j of
    weight 2^-(i+j) with i+j <= 56 is summed; the columns below 2^-56 are not there at all,
    so their carries are lost.  Returned in units of 2^-56."""
    total = 0
    for i in range(1, 49):                    # a_i has weight 2^-i
        if (ca >> (48 - i)) & 1:
            sh = i - 8                        # b * 2^-i in units of 2^-56, bits below dropped
            total += cb >> sh if sh >= 0 else cb << -sh
    return total


ROUND_PRODUCT = 0b01101001   # fig. 2-3, bits 2^-49 to 2^-56: "Bits 2^-50 and 2^-51 are the round bits
                             # and bits 2^-53 through 2^-56 compensate for truncation" (HR p. 2-15; the
                             # same digits in HR89 p. 2-17)


def fmul(a, b):
    """124, 125, 154, 155: product.

    HR pp. 2-14 to 2-16.  The truncated matrix and the round constant of fig. 2-3 are
    summed; "If both operands are normalized, the result is also normalized", by "the 1-bit
    correction shift after the round operation".  Special cases:
      1. one or both operands have an overflow exponent      -> error, exponent 60001
      2. the sum of the exponents is an overflow              -> error, exponent 60001
      3. the sum of the exponents is an underflow             -> all-zero word
      4. both exponents are all zeros -> coefficients multiplied "with no normalize
         correction"; exponent 0 (HR), "exponent and sign bit ... 0" (HR89 p. 2-15)
    INFERENCE: "sum of the exponents" is tested before the one-place correction, so a
    result may be delivered with exponent 17777; the correction is one place only, so an
    unnormalised operand can give an unnormalised result; sign and coefficient under a
    forced exponent are as computed.
    """
    sa, ea, ca = unpack(a)
    sb, eb, cb = unpack(b)
    sign = sa ^ sb
    total = matrix56(ca, cb) + ROUND_PRODUCT
    if ea == 0 and eb == 0:                   # case 4
        return pack(0, 0, total >> 8), False
    e = ea + eb - BIAS
    if total >> 55:
        coef = total >> 8
        shifted = 0
    else:
        coef = (total >> 7) & M48
        shifted = 1
    if ea >= OVER or eb >= OVER or e >= OVER:
        return pack(sign, SIG_MUL, coef), True
    if e < UNDER:
        return 0, False
    return pack(sign, e - shifted, coef), False


def _value(sign, e, units, scale):
    """Signed exact value of (units * 2^-scale) * 2^(e - BIAS)."""
    v = Fraction(units, 1 << scale) * Fraction(2) ** (e - BIAS)
    return -v if sign else v


def _deliver(v, signature):
    """Exact value -> floating word: normalised, coefficient chopped to 48 bits.
    INFERENCE throughout (used only where the pages give a formula and not a datapath)."""
    if v == 0:
        return 0, False
    sign, v = (1, -v) if v < 0 else (0, v)
    n, d = v.numerator, v.denominator
    k = n.bit_length() - d.bit_length()       # v is within a factor 2 of 2^k
    if Fraction(n, d) >= Fraction(2) ** k:
        k += 1                                # now 2^(k-1) <= v < 2^k
    coef = (n << (48 - k)) // d if k <= 48 else n // (d << (k - 48))
    e = BIAS + k
    if e >= OVER:
        return pack(sign, signature, coef), True
    if e < UNDER:
        return 0, False
    return pack(sign, e, coef), False


def _iteration(a, b, three):
    """126/156: 2 - (a)*(b).  127/157: [3 - (a)*(b)]/2.   (HR pp. 2-17, 2-19, 3-60.)

    HR prints the function, says the matrix is truncated as for the product (figs. 2-4 and
    2-5), and warns that these are for use only on the result of the approximation
    instruction.  It prints a constant for each (all ones down to 2^-48, then 10110010 for
    126 and 01000110 for 127) but not how the summing network combines it with the matrix.
    INFERENCE, all of it: we form the exact value of the formula from the truncated matrix
    (no round constant applied) and chop it to 48 bits.  This can differ from the hardware
    in the last places of the coefficient.  An overflow operand forces 60001 with an error
    (SR p. 32: "An error signal is sent ... if either of the operands ... has an overflow
    exponent. An overflow result exponent is forced"); HR names no signature for these two.
    """
    sa, ea, ca = unpack(a)
    sb, eb, cb = unpack(b)
    if ea >= OVER or eb >= OVER:
        return pack(sa ^ sb, SIG_MUL, 0), True
    p = _value(sa ^ sb, ea + eb - BIAS, matrix56(ca, cb), 56)
    return _deliver((3 - p) / 2 if three else 2 - p, SIG_MUL)


def recip_iteration(a, b):
    return _iteration(a, b, False)


def sqrt_iteration(a, b):
    return _iteration(a, b, True)


# -- the approximation tables: OUR RECONSTRUCTION, not Cray's ----------------------------
# Cray's tables were data, loaded at boot from the console file `ratable` (SP-2023 p. 25).
# We do not hold that file.  The values below are computed here from the formula alone.
_RECIP = {}
_RSQRT = {}
A_UNITS = 4096            # OUR CHOICE: A is held in units of 2^-12, so 1 <= A <= 2 has 13 bits
                          # (our assumption)


def recip_table_entry(idx):
    """A, in units of 2^-12, for the 12 high-order coefficient bits `idx` (2048..4095).
    OUR RECONSTRUCTION: the A that makes the worst error of R = 2A - A*A*B over the interval
    least.  1 - R*B = (1 - A*B)^2, so that is the A nearest 2/(lo + hi)."""
    if idx not in _RECIP:
        lo, hi = Fraction(idx, 4096), Fraction(idx + 1, 4096)
        best = None
        ideal = 2 / (lo + hi) * A_UNITS
        for cand in (math.floor(ideal), math.ceil(ideal)):
            a = Fraction(cand, A_UNITS)
            worst = max((1 - a * lo) ** 2, (1 - a * hi) ** 2)
            if best is None or worst < best[0]:
                best = (worst, cand)
        _RECIP[idx] = best[1]
    return _RECIP[idx]


def frecip(b):
    """132, 166: reciprocal approximation.

    HR p. 2-16: "A is a reciprocal approximation for the high-order 12 bits of operand
    coefficient; B is the operand coefficient; and R is the better reciprocal approximation
    ... R = 2A - A*A*B.  The two approximations read from the table are 2A and -A*A."
    Special cases (HR p. 2-16): an operand exponent with an overflow or an underflow value
    gives an error and exponent 60002.
    OUR RECONSTRUCTION: the table values (see recip_table_entry).
    INFERENCE: R is formed exactly and chopped to 48 bits (the hardware sums a truncated
    matrix, HR fig. 2-3, of table fields whose layout we do not have); under a forced
    exponent the coefficient delivered is zero.
    An unnormalised operand is not modelled: SR p. 31 says "The operand is assumed
    normalized" and no page says what the table returns otherwise.
    """
    s, e, c = unpack(b)
    if e >= OVER or e < UNDER:
        return pack(s, SIG_RECIP, 0), True
    if not c >> 47:
        raise NotModelled("reciprocal approximation of an unnormalised operand")
    A = Fraction(recip_table_entry(c >> 36), A_UNITS)
    B = Fraction(c, 1 << 48)
    r = (2 * A - A * A * B) * Fraction(2) ** (BIAS - e)
    return _deliver(-r if s else r, SIG_RECIP)


def _isqrt_fraction(f, bits=80):
    """floor(sqrt(f) * 2^bits) for a Fraction, in integers."""
    return math.isqrt((f.numerator << (2 * bits)) // f.denominator)


def rsqrt_table_entry(odd, idx):
    """A, in units of 2^-12.  OUR RECONSTRUCTION.  `odd` is the low bit of the unbiased
    exponent and `idx` the 11 coefficient bits after the leading one (the indexing
    our assumption; no page prints it).
    The operand is taken as m * 2^(even power) with m in [1/2, 1) (even) or [1/4, 1/2)
    (odd); A is the 13-bit value nearest 2 / (sqrt(lo) + sqrt(hi)) for m's interval."""
    key = (odd, idx)
    if key not in _RSQRT:
        lo, hi = Fraction(2048 + idx, 4096), Fraction(2049 + idx, 4096)
        if odd:
            lo, hi = lo / 2, hi / 2
        s = _isqrt_fraction(lo) + _isqrt_fraction(hi)           # (sqrt lo + sqrt hi) * 2^80
        _RSQRT[key] = (2 * A_UNITS * (1 << 80) + s // 2) // s    # rounded to nearest
    return _RSQRT[key]


def frsqrt(b):
    """133, 167: reciprocal square root approximation.

    HR p. 2-19: "A is a reciprocal square root approximation for the operand coefficient, B
    is the operand coefficient, and R is the better reciprocal square root approximation ...
    R = (3A/2) - (A*A*A*B/2).  The two approximations read from the table are 3A/2 and
    -A*A*A/2."  Special cases (HR p. 2-19): 1. overflow exponent; 2. "Operand exponent has
    value of 0 through 3"; 3. negative operand.  "Cases 1 and 3 cause an error signal ...
    All three cases cause the computational result exponent to be forced to ... 60004."
    Case 2 is taken as printed: exponent field 0, 1, 2 or 3.
    OUR RECONSTRUCTION: the table values and their indexing (see rsqrt_table_entry).
    INFERENCE: R formed exactly and chopped to 48 bits; zero coefficient under a forced
    exponent; an unnormalised operand is not modelled.
    """
    s, e, c = unpack(b)
    if e >= OVER or s:
        return pack(s, SIG_SQRT, 0), True
    if e <= 3:
        return pack(s, SIG_SQRT, 0), False
    if not c >> 47:
        raise NotModelled("reciprocal square root approximation of an unnormalised operand")
    n = e - BIAS
    odd = n & 1
    m = Fraction(c, 1 << 48) / (2 if odd else 1)                # operand = m * 2^(n + odd)
    A = Fraction(rsqrt_table_entry(odd, (c >> 36) & 0x7FF), A_UNITS)
    r = (3 * A / 2 - A * A * A * m / 2) * Fraction(2) ** (-(n + odd) // 2)
    return _deliver(r, SIG_SQRT)


# -- helpers for the assembler and the tests (OURS; not machine behaviour) ----------------
def from_fraction(v):
    """The nearest-below CRAY-2 floating word for an exact value (coefficient chopped)."""
    return _deliver(Fraction(v), SIG_ADD)[0]


def to_fraction(w):
    s, e, c = unpack(w)
    return _value(s, e, c, 48)
