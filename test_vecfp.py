#!/usr/bin/env python3
"""Tests of the vector and floating-point instructions of cray2.Background.

Every expected value below was worked by hand from the rule cited beside it, not taken from
the simulator.  Three kinds of case:
  PRINTED   a value HR-2000 (or another Cray page) prints
  RULE      a value that follows from a rule a page states
  OURS      a value that depends on an inference of ours (docs/SIMULATOR-NOTES.md "Open points"); it shows the
            simulator does what we say it does, not that a CRAY-2 did
Nothing here can show agreement with a real CRAY-2: no genuine result is held.

The last section compares with the values the gate-level model is recorded as giving
(a separate project of ours, not in this repository).  A difference there
is reported, not failed and not patched.
"""
import sys
from fractions import Fraction
import cray2, cray2fp as fp, bpasm

M64 = (1 << 64) - 1
fails = 0
count = 0


def F(sign, exp, coef):
    """A floating word from the three octal fields as HR p. 2-12 prints them."""
    return (sign << 63) | (exp << 48) | coef


def check(name, got, want):
    global fails, count
    count += 1
    if got != want:
        fails += 1
        show = lambda v: "%022o" % v if isinstance(v, int) and v >= 0 else repr(v)
        print(f"FAIL {name}: got {show(got)}, expected {show(want)}")


ZERO = 0
ONE = F(0, 0o40001, 0o4000000000000000)        # PRINTED, HR p. 2-12
MINUS_ONE = F(1, 0o40001, 0o4000000000000000)  # PRINTED, HR p. 2-12
TWO = F(0, 0o40002, 0o4000000000000000)
THREE = F(0, 0o40002, 0o6000000000000000)
SIX = F(0, 0o40003, 0o6000000000000000)
BIGGEST = F(0, 0o57777, 0o7777777777777777)
GATE_S7 = 0x60047ffbffffffff                   # BGINST's operand: exponent 60004, already overflowed

# ---------------------------------------------------------------- number format
check("format: fl(1) is HR p. 2-12's +1", bpasm.fl("1"), ONE)
check("format: fl(-1) is HR p. 2-12's -1", bpasm.fl("-1"), MINUS_ONE)
check("format: fl(0)", bpasm.fl("0"), 0)
# PRINTED: SR-2003 (CAL Version 2) p. 181, `DATA 1.25E-9`, as transcribed in
# SR-2003 p. 181 (the page image was not re-read for this test)
check("format: 1.25E-9 as CAL prints it", bpasm.fl("1.25e-9"), 0o0377435274616704302142)

# ---------------------------------------------------------------- 123 integer to floating
check("flt 0", fp.flt(0), (0, False))
check("flt +1 (PRINTED HR p. 2-12)", fp.flt(1), (ONE, False))
check("flt -1 (PRINTED HR p. 2-12; negation OURS)", fp.flt(M64), (MINUS_ONE, False))
# RULE HR p. 2-14: "The bits above 48 bits are discarded", "no error is flagged": 2^48 + 5 -> 5
check("flt discards bits above 48", fp.flt((1 << 48) + 5), (F(0, 0o40003, 0o5000000000000000), False))
check("flt largest 48-bit integer", fp.flt((1 << 48) - 1), (F(0, 0o40060, 0o7777777777777777), False))

# ---------------------------------------------------------------- 120, 121 add and subtract
# RULE HR p. 2-12: "Normalization can be accomplished by adding the unnormalized floating-point
# operand to 0": the integer 1 with exponent 40060 inserted becomes +1
check("add: normalise by adding zero", fp.fadd(F(0, 0o40060, 1), 0), (ONE, False))
check("add: zero + zero", fp.fadd(0, 0), (0, False))
check("add: 1 + 1 = 2", fp.fadd(ONE, ONE), (TWO, False))
check("add: 2 + 1 = 3", fp.fadd(TWO, ONE), (THREE, False))
check("add: 1 + 2 = 3 (operand order)", fp.fadd(ONE, TWO), (THREE, False))
# RULE HR p. 2-13: all-zero coefficient -> "A word of all zeros is delivered"
check("add: 1 + (-1) = all zeros", fp.fadd(ONE, MINUS_ONE), (0, False))
check("sub: 1 - 1 = all zeros", fp.fadd(ONE, ONE, True), (0, False))
check("sub: 1 - 2 = -1", fp.fadd(ONE, TWO, True), (MINUS_ONE, False))
check("sub: 0 - 1 = -1", fp.fadd(0, ONE, True), (MINUS_ONE, False))
check("add: -1 + -1 = -2", fp.fadd(MINUS_ONE, MINUS_ONE), (F(1, 0o40002, 0o4000000000000000), False))
# RULE SR pp. 33-34 (round bit in the 49th position) = HR p. 2-13 ("rounded up"):
# 1 + 2^-48.  2^-48 is 0 37721 4000..., 48 places down: half a unit of 1's last place.
# 2*2^47 + 1 + (2*2^47 >> 48 = 1) = 2^48 + 2, coefficient 2^47 + 1.
check("add: half a unit rounds up", fp.fadd(ONE, F(0, 0o37721, 0o4000000000000000)),
      (F(0, 0o40001, 0o4000000000000001), False))
# 1 + 2^-49: 49 places down, the shifted field is 0; coefficient unchanged
check("add: a quarter unit is lost", fp.fadd(ONE, F(0, 0o37720, 0o4000000000000000)), (ONE, False))
# OURS (round position dropped before the normalising shift): 1 - 2^-48.
# (-2*2^47 - 1) >> 48 = -2;  2^48 + 1 - 2 = 2^48 - 1; coefficient 2^47 - 1; one place left: 2^48 - 2,
# exponent 40000.  The exact answer 1 - 2^-48 is representable; this reading gives 1 - 2^-47.
check("sub: 1 - 2^-48 by our reading", fp.fadd(ONE, F(0, 0o37721, 0o4000000000000000), True),
      (F(0, 0o40000, 0o7777777777777776), False))
check("sub: 1 - 2^-49", fp.fadd(ONE, F(0, 0o37720, 0o4000000000000000), True), (ONE, False))
# RULE HR p. 2-13: an operand with an overflow exponent -> error, exponent 60000
got = fp.fadd(ONE, F(0, 0o60000, 0o4000000000000000))
check("add: overflow operand, error", got[1], True)
check("add: overflow operand, exponent 60000", (got[0] >> 48) & 0o77777, 0o60000)
# largest + largest: 4L + 1 carries out, exponent 57777 + 1 = 60000 (RULE p. 2-13 for the range; forcing on
# a result overflow is OURS)
check("add: result overflows", fp.fadd(BIGGEST, BIGGEST), (F(0, 0o60000, 0o7777777777777777), True))
# OURS: a result below exponent 20000 is delivered as zero.  0.5*2^-8192 - 0.75*2^-8192 = -0.25*2^-8192
check("sub: result underflows to zero",
      fp.fadd(F(0, 0o20000, 0o4000000000000000), F(0, 0o20000, 0o6000000000000000), True), (0, False))
check("add: smallest exponent kept", fp.fadd(F(0, 0o20000, 0o4000000000000000), 0),
      (F(0, 0o20000, 0o4000000000000000), False))

# ---------------------------------------------------------------- 122 floating to integer
check("fix +1", fp.fix(ONE), (1, False))
check("fix -1 (sign extended to 64 bits, HR p. 2-14)", fp.fix(MINUS_ONE), (M64, False))
check("fix 0", fp.fix(0), (0, False))
# RULE SR p. 35: "The round bit is omitted": 2.5 = 0 40002 5000... -> 2
check("fix 2.5 = 2", fp.fix(F(0, 0o40002, 0o5000000000000000)), (2, False))
check("fix 0.5 = 0", fp.fix(F(0, 0o40000, 0o4000000000000000)), (0, False))
check("fix -2.5 = -2 (toward zero: OURS)", fp.fix(F(1, 0o40002, 0o5000000000000000)), ((-2) & M64, False))
check("fix 2^47", fp.fix(F(0, 0o40060, 0o4000000000000000)), (1 << 47, False))
# RULE HR p. 2-14: greater than a 48-bit integer -> error, zero result
check("fix 2^48 is an error, zero", fp.fix(F(0, 0o40061, 0o4000000000000000)), (0, True))
check("fix of flt round trip", fp.fix(fp.flt(123456789)[0]), (123456789, False))

# ---------------------------------------------------------------- 124 product
check("mul: 1 * 1 = 1", fp.fmul(ONE, ONE), (ONE, False))
# 0.5 * 0.75 = 0.375: below 1/2, one-place correction, exponent 40002 + 40002 - 40000 - 1
check("mul: 2 * 3 = 6", fp.fmul(TWO, THREE), (SIX, False))
check("mul: -1 * 1 = -1", fp.fmul(MINUS_ONE, ONE), (MINUS_ONE, False))
check("mul: -1 * -1 = 1", fp.fmul(MINUS_ONE, MINUS_ONE), (ONE, False))
# RULE fig. 2-3.  (1 - 2^-48)^2 = 1 - 2^-47 + 2^-96.  The columns below 2^-56 are dropped: they hold
# sum over c = 57..96 of (97 - c) * 2^-c, about 39 units of 2^-56; the constant adds 105 (01101001).
# So the sum is (1 - 2^-47) + about 66 units of 2^-56: the 48 bits kept are 1 - 2^-47.
ALMOST_ONE = F(0, 0o40000, 0o7777777777777777)
check("mul: (1 - 2^-48) squared", fp.fmul(ALMOST_ONE, ALMOST_ONE), (F(0, 0o40000, 0o7777777777777776), False))
# RULE HR p. 2-16 case 4: both exponents zero, no normalise correction, exponent 0 (sign 0: HR89).
# (5 * 2^24) * (7 * 2^24) as 48-bit fractions: the upper 48 bits of the product are 35.
check("mul: integer product, both exponents zero", fp.fmul(5 << 24, 7 << 24), (35, False))
check("mul: case 4 sign is zero", fp.fmul((1 << 63) | (5 << 24), 7 << 24), (35, False))
# case 3: sum of exponents an underflow -> all-zero word.  0 * 1: 0 + 40001 - 40000 = 1
check("mul: 0 * 1 = all zeros", fp.fmul(0, ONE), (0, False))
check("mul: exponent sum underflows", fp.fmul(F(0, 0o20000, 0o4000000000000000), F(0, 0o37777, 0o4000000000000000)),
      (0, False))
# case 2: 57777 + 40002 - 40000 = 60001 -> error, exponent 60001
got = fp.fmul(F(0, 0o57777, 0o4000000000000000), TWO)
check("mul: exponent sum overflows", (got[1], (got[0] >> 48) & 0o77777), (True, 0o60001))
# case 1
got = fp.fmul(ONE, F(0, 0o60000, 0o4000000000000000))
check("mul: overflow operand", (got[1], (got[0] >> 48) & 0o77777), (True, 0o60001))
# largest and smallest exponents in range
# 0.5 * 0.5 always takes the one-place correction: 57775 + 40002 - 40000 = 57777, less 1
check("mul: large exponent in range", fp.fmul(F(0, 0o57775, 0o4000000000000000), TWO)[0] >> 48, 0o57776)
# OURS (exponent sum tested before the correction): 57776 + 40002 - 40000 = 60000 is taken as an
# overflow, although the corrected exponent would have been 57777.  HR does not say which is tested.
got = fp.fmul(F(0, 0o57776, 0o4000000000000000), TWO)
check("mul: exponent sum of exactly 60000, by our reading", (got[1], (got[0] >> 48) & 0o77777), (True, 0o60001))
check("mul: smallest exponent in range",
      fp.fmul(F(0, 0o20001, 0o4000000000000000), ONE), (F(0, 0o20001, 0o4000000000000000), False))

# ---------------------------------------------------------------- 126, 127 iterations
check("126: 2 - 1*1 = 1", fp.recip_iteration(ONE, ONE), (ONE, False))
check("127: (3 - 1*1)/2 = 1", fp.sqrt_iteration(ONE, ONE), (ONE, False))
# 2 - 2*0.5 = 1 (the documented use: operand and its reciprocal)
check("126: 2 - 2*(1/2) = 1", fp.recip_iteration(TWO, F(0, 0o40000, 0o4000000000000000)), (ONE, False))
got = fp.recip_iteration(ONE, F(0, 0o60000, 0o4000000000000000))
check("126: overflow operand (SR p. 32)", (got[1], (got[0] >> 48) & 0o77777), (True, 0o60001))

# ---------------------------------------------------------------- 132, 133 approximations
# Special cases only are Cray's (HR pp. 2-16, 2-19); in-range values come from OUR table.
for name, w in (("overflow", F(0, 0o60000, 0o4000000000000000)), ("zero", 0),
                ("underflow", F(0, 0o17777, 0o4000000000000000))):
    got = fp.frecip(w)
    check(f"132: {name} operand -> error, 60002", (got[1], (got[0] >> 48) & 0o77777), (True, 0o60002))
got = fp.frsqrt(F(0, 0o60000, 0o4000000000000000))
check("133: overflow operand -> error, 60004", (got[1], (got[0] >> 48) & 0o77777), (True, 0o60004))
got = fp.frsqrt(MINUS_ONE)
check("133: negative operand -> error, 60004", (got[1], (got[0] >> 48) & 0o77777), (True, 0o60004))
for e in (0, 3):
    got = fp.frsqrt(F(0, e, 0o4000000000000000))
    check(f"133: exponent {e} -> 60004, no error", (got[1], (got[0] >> 48) & 0o77777), (False, 0o60004))
try:
    fp.frecip(F(0, 0o40001, 0o2000000000000000))
    check("132: unnormalised operand is refused", "accepted", "NotModelled")
except fp.NotModelled:
    check("132: unnormalised operand is refused", "NotModelled", "NotModelled")

# Accuracy of OUR reconstruction, over a fixed sweep of normalised operands.  The bounds are what the
# manual claims for Cray's tables ("half-precision"; one iteration gives "46 bits of coefficient
# accuracy", HR p. 2-17), loosened by one bit; they are not tuned.
seed = 12345
worst = {"recip": Fraction(0), "divide": Fraction(0), "rsqrt": Fraction(0), "sqrt": Fraction(0)}
edge = [0o4000000000000000, 0o7777777777777777, 0o4000000000000001, 0o5252525252525252, 0o6000000000000000]
for t in range(3000):
    seed = (seed * 6364136223846793005 + 1442695040888963407) & M64
    c = edge[t] if t < len(edge) else (seed >> 16) | (1 << 47)
    e = 0o40001 + (t % 5) - 2
    b = F(0, e, c & ((1 << 48) - 1))
    B = fp.to_fraction(b)
    r, err = fp.frecip(b)                               # 1. S3 = /hS2    half-precision reciprocal
    worst["recip"] = max(worst["recip"], abs(1 - fp.to_fraction(r) * B))
    s4 = fp.recip_iteration(b, r)[0]                    # 2. S4 = S2*iS3  correction factor 2 - S2*S3
    s5 = fp.fmul(r, s4)[0]                              # 3. S5 = S3*fS4  reciprocal
    q = fp.fmul(THREE, s5)[0]                           # 4. S6 = S1*fS5  quotient      (HR p. 2-17)
    worst["divide"] = max(worst["divide"], abs(1 - fp.to_fraction(q) * B / 3))
    y, err = fp.frsqrt(b)                               # S2 = *qS1  half-precision reciprocal square root
    worst["rsqrt"] = max(worst["rsqrt"], abs(1 - fp.to_fraction(y) ** 2 * B))
    xy = fp.fmul(b, y)[0]                               # S5 = S4*fS2          x * y
    z = fp.sqrt_iteration(y, xy)[0]                     # S6 = S2*qS5          (3 - x*y*y)/2
    root = fp.fmul(xy, z)[0]                            # S7 = S5*fS6          (HR89 p. 2-19; its step that
    worst["sqrt"] = max(worst["sqrt"], abs(1 - fp.to_fraction(root) ** 2 / B))   # "forces X odd" is left out)
bits = {k: (float("inf") if v == 0 else -(v.numerator.bit_length() - v.denominator.bit_length())) for k, v in worst.items()}
check("132 accuracy: at least 22 bits", bits["recip"] >= 22, True)
check("divide sequence accuracy: at least 45 bits", bits["divide"] >= 45, True)
check("133 accuracy: at least 22 bits (of the square)", bits["rsqrt"] >= 22, True)
check("square root sequence accuracy: at least 44 bits (of the square)", bits["sqrt"] >= 44, True)
ACCURACY = bits


# ---------------------------------------------------------------- the instructions on the processor
def machine():
    m = cray2.Machine()
    bp = m.bps[0]
    bp.BA, bp.LA, bp.status, bp.P = 0, 1 << 20, 0, 0
    return m, bp


def ex(bp, line):
    """Assemble one statement at word 0 and execute it."""
    words, _, _ = bpasm.assemble("        " + line + "\n")
    saved = {a: bp.m.cm.get(a) for a in words}
    bp.m.cm.update(words)
    bp.P = 0
    bp.step()
    for a, w in saved.items():
        if w is None: bp.m.cm.pop(a, None)
        else: bp.m.cm[a] = w


m, bp = machine()
# scalar forms reach the same arithmetic
bp.S[2], bp.S[3] = TWO, THREE
ex(bp, "s1 s2+fs3"); check("120 on the processor: 2 + 3 = 5", bp.S[1], F(0, 0o40003, 0o5000000000000000))
ex(bp, "s1 s2-fs3"); check("121: 2 - 3 = -1", bp.S[1], MINUS_ONE)
ex(bp, "s1 s2*fs3"); check("124: 2 * 3 = 6", bp.S[1], SIX)
bp.S[3] = 7
ex(bp, "s1 flt,s3"); check("123: flt 7", bp.S[1], F(0, 0o40003, 0o7000000000000000))
bp.S[3] = bp.S[1]
ex(bp, "s1 fix,s3"); check("122: fix 7.0", bp.S[1], 7)
bp.S[2] = bp.S[3] = ONE
ex(bp, "s1 s2*is3"); check("126 on the processor", bp.S[1], ONE)
ex(bp, "s1 s2*qs3"); check("127 on the processor", bp.S[1], ONE)
bp.S[2] = 0
ex(bp, "s1 /hs2"); check("132 of zero: exponent 60002", (bp.S[1] >> 48) & 0o77777, 0o60002)
bp.S[2] = MINUS_ONE
ex(bp, "s1 *qs2"); check("133 of -1: exponent 60004", (bp.S[1] >> 48) & 0o77777, 0o60004)
# 125 "Executes same as 124ijk" (HR p. 3-59); 134-137 pass (HR p. 3-63); 037 as 036 (HR p. 3-20)
bp.S[2], bp.S[3], bp.S[1] = TWO, THREE, 0
bp.m.cm[0] = (0o125123 << 48); bp.P = 0; bp.step(); check("125 executes as 124", bp.S[1], SIX)
bp.m.cm[0] = (0o134777 << 48) | (0o137000 << 32); bp.P = 0; bp.step(); bp.step(); check("134, 137 pass", bp.P, 2)
bp.A[5] = 0o105; bp.m.cm[0] = (0o037005 << 48); bp.P = 0; bp.step(); check("037 loads VL (low 6 bits)", bp.VL, 5)
del bp.m.cm[0]

# floating-point range error and the Background Port Status register (HR p. 2-13, p. 3-19; EA p. 7)
bp.S[2], bp.S[3] = ONE, F(0, 0o60000, 0o4000000000000000)
ex(bp, "s1 s2+fs3")
check("range error not enabled: no flag, not idle", (bp.status & cray2.ST_FP_RANGE, bp.idle), (0, False))
check("range error not enabled: exponent still forced", (bp.S[1] >> 48) & 0o77777, 0o60000)
ex(bp, "efi")
ex(bp, "s1 s2+fs3")
check("range error enabled: flag 2^9 set, processor idle (idle is OURS)",
      (bool(bp.status & cray2.ST_FP_RANGE), bp.idle), (True, True))
m, bp = machine()

# ---- vector length and memory -------------------------------------------------------------
for a in range(0o1000, 0o1000 + 200):
    m.cm[a] = a * 3
bp.A[1], bp.A[2], bp.A[3] = 3, 0o1000, 2
ex(bp, "vl a1"); check("VL = 3", bp.VL, 3)
bp.V[1][:] = [0o7777] * 64
ex(bp, "v1 (a2,a3)")                           # HR p. 3-42: (a2), stride (a3)
check("070: three elements, stride 2", bp.V[1][:3], [0o1000 * 3, 0o1002 * 3, 0o1004 * 3])
# HR p. 2-7: "A short vector after a long vector leaves the old vector data in those positions"
check("070: elements beyond VL untouched", bp.V[1][3:], [0o7777] * 61)
bp.A[1] = 0
ex(bp, "vl a1")                                # HR p. 2-7: "A zero value is interpreted as 64"
ex(bp, "v2 (a2,a3)")
check("070 with VL = 0: 64 elements", bp.V[2], [(0o1000 + 2 * e) * 3 for e in range(64)])
bp.A[4], bp.A[5] = 0o3000 + 63, (-1) & 0xFFFFFFFF
ex(bp, "(a4,a5) v2")                           # HR p. 3-42: the stride may be negative
check("071 with a negative stride", [m.cm[0o3000 + q] for q in range(64)], bp.V[2][::-1])
# 176: compressed iota (HR p. 3-83).  Mask all ones, stride 1: 0, 1, 2 ... 63
bp.S[1], bp.S[2] = M64, 1
ex(bp, "v3 ci,s1&s2"); check("176: mask of all ones is the full iota", bp.V[3], list(range(64)))
bp.S[1], bp.S[2] = 0b1010 << 60, 3             # ones at elements 0 and 2: 0*3 and 2*3
bp.V[4][:] = [0o55] * 64
ex(bp, "v4 ci,s1&s2"); check("176: two mask bits, two elements", bp.V[4][:3], [0, 6, 0o55])
bp.S[1] = 0
ex(bp, "v4 ci,s1&s2"); check("176: mask of zero delivers nothing", bp.V[4][:3], [0, 6, 0o55])
bp.m.cm[0] = (0o177412 << 48); bp.S[1], bp.S[2] = 1 << 63, 9; bp.P = 0; bp.step(); del bp.m.cm[0]
check("177 executes as 176", bp.V[4][0], 0)
# 072 gather, 073 scatter (HR pp. 3-44, 3-45): address (ak) + low 32 bits of (vj)
bp.A[1] = 4; ex(bp, "vl a1")
bp.V[5][:4] = [5, 1, (7 << 32) | 3, 0]         # the high-order 32 bits are discarded
bp.A[6] = 0o1000
ex(bp, "v6 (a6,v5)")
check("072 gather", bp.V[6][:4], [0o1005 * 3, 0o1001 * 3, 0o1003 * 3, 0o1000 * 3])
bp.A[6] = 0o4000
ex(bp, "(a6,v5) v6")
check("073 scatter", [m.cm.get(0o4000 + q) for q in range(6)], [0o1000 * 3, 0o1001 * 3, None, 0o1003 * 3, None, 0o1005 * 3])
# 074, 075 Local Memory (HR pp. 3-46, 3-47)
bp.A[7] = 0o100
ex(bp, "[a7] v6"); check("075 to Local Memory", bp.lm[0o100:0o104], bp.V[6][:4])
ex(bp, "v7 [a7]"); check("074 from Local Memory", bp.V[7][:4], bp.V[6][:4])
# a vector read outside the field: zero data and a range error flag (HR p. 2-5)
bp.A[6] = (1 << 20) - 2; bp.A[3] = 1
ex(bp, "v7 (a6,a3)")
check("070 outside the field: zeros", bp.V[7][2:4], [0, 0])
check("070 outside the field: memory range error flag", bool(bp.status & cray2.ST_CM_RANGE), True)

# ---- masks 030-033 (HR p. 3-17; bit 2^63 is element 0, p. 2-7) ------------------------------
m, bp = machine()
bp.A[1] = 4; ex(bp, "vl a1")
bp.V[1][:5] = [0, 5, M64, 0, 0]
bp.VM = M64
ex(bp, "vm v1,z"); check("030 zero elements", bp.VM, 0b1001 << 60)
ex(bp, "vm v1,n"); check("031 nonzero elements", bp.VM, 0b0110 << 60)
ex(bp, "vm v1,p"); check("032 positive elements (zero counts as positive)", bp.VM, 0b1101 << 60)
ex(bp, "vm v1,m"); check("033 negative elements", bp.VM, 0b0010 << 60)
ex(bp, "s3 vm"); check("114 reads the mask", bp.S[3], 0b0010 << 60)
# merges 146, 147 (HR pp. 3-67, 3-68): j operand where the bit is 1
bp.V[2][:4] = [10, 20, 30, 40]; bp.V[3][:4] = [1, 2, 3, 4]; bp.S[2] = 99
bp.S[4] = 0b0101 << 60; ex(bp, "vm s4")
ex(bp, "v4 v2!v3&vm"); check("147 merge, alternate mask", bp.V[4][:4], [1, 20, 3, 40])
ex(bp, "v4 s2!v3&vm"); check("146 merge, alternate mask", bp.V[4][:4], [1, 99, 3, 99])
bp.S[4] = M64; ex(bp, "vm s4")
ex(bp, "v4 v2!v3&vm"); check("147 merge, mask all ones", bp.V[4][:4], [10, 20, 30, 40])
bp.S[4] = 0; ex(bp, "vm s4")
ex(bp, "v4 v2!v3&vm"); check("147 merge, mask all zeros", bp.V[4][:4], [1, 2, 3, 4])

# ---- logical 140-145 (HR pp. 3-64 to 3-66) -------------------------------------------------
bp.V[2][:4] = [0b1100, 0b1010, M64, 0]; bp.V[3][:4] = [0b1010, 0b1010, 1, 0]; bp.S[2] = 0b0110
ex(bp, "v4 v2&v3"); check("141", bp.V[4][:4], [0b1000, 0b1010, 1, 0])
ex(bp, "v4 s2&v3"); check("140", bp.V[4][:4], [0b0010, 0b0010, 0, 0])
ex(bp, "v4 v2\\v3"); check("143", bp.V[4][:4], [0b0110, 0, M64 - 1, 0])
ex(bp, "v4 s2\\v3"); check("142", bp.V[4][:4], [0b1100, 0b1100, 0b0111, 0b0110])
ex(bp, "v4 v2!v3"); check("145", bp.V[4][:4], [0b1110, 0b1010, M64, 0])
ex(bp, "v4 s2!v3"); check("144", bp.V[4][:4], [0b1110, 0b1110, 0b0111, 0b0110])
ex(bp, "v5 v2"); check("145ijj copy", bp.V[5][:4], bp.V[2][:4])
# HR p. 2-6: a destination that is also a source reads as all zeros: v2 = v2 ! v3 gives v3
ex(bp, "v2 v2!v3"); check("destination also a source reads zeros", bp.V[2][:4], bp.V[3][:4])

# ---- shifts 150-153 (HR pp. 3-69 to 3-71) --------------------------------------------------
bp.V[2][:4] = [1, 1 << 63, 0xF0, M64]
bp.A[2] = 4
ex(bp, "v4 v2<a2"); check("150 left 4", bp.V[4][:4], [16, 0, 0xF00, M64 & ~15])
ex(bp, "v4 v2>a2"); check("151 right 4", bp.V[4][:4], [0, 1 << 59, 0xF, M64 >> 4])
bp.A[2] = 64
ex(bp, "v4 v2<a2"); check("150 count 64: zero", bp.V[4][:4], [0, 0, 0, 0])
ex(bp, "v4 v2>a2"); check("151 count 64: zero", bp.V[4][:4], [0, 0, 0, 0])
bp.A[2] = 0
ex(bp, "v4 v2<a2"); check("150 count 0", bp.V[4][:4], bp.V[2][:4])
# 152: each element with the next below it; the last with zero.  Shift 1, VL = 2, (1, 2^63):
# element 0 = 1<<1 with the top bit of element 1 coming in = 3; element 1 = 2^63<<1 = 0
bp.A[1] = 2; ex(bp, "vl a1"); bp.A[2] = 1
bp.V[2][:2] = [1, 1 << 63]
ex(bp, "v4 v2,v2<a2"); check("152 double left 1", bp.V[4][:2], [3, 0])
# 153: each element with the previous above it; the first with zero.  (1, 2) right 1:
# element 0 = 0; element 1 = 1 with element 0's low bit coming in at the top
bp.V[2][:2] = [1, 2]
ex(bp, "v4 v2,v2>a2"); check("153 double right 1", bp.V[4][:2], [0, (1 << 63) | 1])
bp.A[2] = 64                                   # a count of 64 delivers the neighbouring element
bp.V[2][:2] = [7, 9]
ex(bp, "v4 v2,v2<a2"); check("152 count 64", bp.V[4][:2], [9, 0])
ex(bp, "v4 v2,v2>a2"); check("153 count 64", bp.V[4][:2], [0, 7])
bp.A[2] = 128
ex(bp, "v4 v2,v2<a2"); check("152 count 128: zero", bp.V[4][:2], [0, 0])

# ---- integer 160-165 (HR pp. 3-75 to 3-77) -------------------------------------------------
bp.A[1] = 3; ex(bp, "vl a1")
bp.V[2][:3] = [1, M64, 100]; bp.V[3][:3] = [2, 1, 1]; bp.S[2] = 10
ex(bp, "v4 v2+v3"); check("161", bp.V[4][:3], [3, 0, 101])
ex(bp, "v4 s2+v3"); check("160", bp.V[4][:3], [12, 11, 11])
ex(bp, "v4 v2-v3"); check("163", bp.V[4][:3], [M64, M64 - 1, 99])
ex(bp, "v4 s2-v3"); check("162", bp.V[4][:3], [8, 9, 9])
bp.V[2][:3] = [0, M64, 0b111]
ex(bp, "v4 pv2"); check("164ij0 population count", bp.V[4][:3], [0, 64, 3])
ex(bp, "v4 qv2"); check("164ij1 parity", bp.V[4][:3], [0, 0, 1])
ex(bp, "v4 zv2"); check("165 leading zeros", bp.V[4][:3], [64, 0, 61])

# ---- vector floating point 154-157, 166, 167, 170-175 ---------------------------------------
bp.V[2][:3] = [ONE, TWO, MINUS_ONE]; bp.V[3][:3] = [ONE, THREE, ONE]; bp.S[2] = TWO
ex(bp, "v4 v2+fv3"); check("171", bp.V[4][:3], [TWO, F(0, 0o40003, 0o5000000000000000), 0])
ex(bp, "v4 s2+fv3"); check("170", bp.V[4][:3], [THREE, F(0, 0o40003, 0o5000000000000000), THREE])
ex(bp, "v4 v2-fv3"); check("173", bp.V[4][:3], [0, MINUS_ONE, F(1, 0o40002, 0o4000000000000000)])
ex(bp, "v4 s2-fv3"); check("172", bp.V[4][:3], [ONE, MINUS_ONE, ONE])
ex(bp, "v4 v2*fv3"); check("155", bp.V[4][:3], [ONE, SIX, MINUS_ONE])
ex(bp, "v4 s2*fv3"); check("154", bp.V[4][:3], [TWO, SIX, TWO])
ex(bp, "v4 v2*iv3"); check("156: 2 - (vj)*(vk)", bp.V[4][0], ONE)
ex(bp, "v4 v2*qv3"); check("157: [3 - (vj)*(vk)]/2", bp.V[4][0], ONE)
bp.V[3][:3] = [1, M64, 0]
ex(bp, "v4 flt,v3"); check("175", bp.V[4][:3], [ONE, MINUS_ONE, 0])
ex(bp, "v5 fix,v4"); check("174", bp.V[5][:3], [1, M64, 0])
bp.V[3][:3] = [TWO, THREE, 0]
ex(bp, "v4 /hv3")
check("166 is 132 element by element", bp.V[4][:3], [fp.frecip(TWO)[0], fp.frecip(THREE)[0], fp.frecip(0)[0]])
ex(bp, "v4 *qv3")
check("167 is 133 element by element", bp.V[4][:3], [fp.frsqrt(TWO)[0], fp.frsqrt(THREE)[0], fp.frsqrt(0)[0]])

# ---------------------------------------------------------------- the gate-level model's values
# our gate-level model (not in this repository): S6 = 0, S7 = 60047ffbffffffff,
# one instruction per run (its logs/fp_<parcel>.log; the logs are not in git, the table is).
print("comparison with the gate-level model's recorded S5 (S6 = 0, S7 = 60047ffbffffffff):")
bp.S[6], bp.S[7] = 0, GATE_S7
differ = 0
for line, gate in (("s5 s6+fs7", 0x6000fff7fffffffe), ("s5 s6-fs7", 0x6000fff7fffffffe), ("s5 fix,s7", 0),
                   ("s5 flt,s7", 0), ("s5 s6*fs7", 0x3fff000000000000), ("s5 s6*is7", 0x3fff000000000000),
                   ("s5 s6*qs7", 0x3fff000000000000), ("s5 /hs6", 0x3fff000000000000), ("s5 *qs6", 0x3fff000000000000)):
    ex(bp, line)
    same = bp.S[5] == gate
    differ += not same
    print("  %-10s here %016x  gate %016x  %s" % (line, bp.S[5], gate, "agree" if same else "DIFFER"))
print(f"  {9 - differ} agree, {differ} differ (the differences are findings: see docs/SIMULATOR-NOTES.md)")

print("accuracy of our reconstructed tables over the sweep, in bits: 132 alone %d, divide sequence %d, "
      "133 alone %d, square root sequence %d" % (ACCURACY["recip"], ACCURACY["divide"], ACCURACY["rsqrt"], ACCURACY["sqrt"]))
print(f"{count - fails} of {count} vector and floating-point checks pass")
sys.exit(1 if fails else 0)
