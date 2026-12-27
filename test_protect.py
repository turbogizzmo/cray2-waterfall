#!/usr/bin/env python3
"""Field protection on the simulated CRAY-2 background processor, tested without WATERFALL.

Each case assembles a few instructions, places them in a field of common memory, sets P, the
status, BA and LA by hand (as the foreground's function 10 would) and steps the processor.

What this checks: that cray2.py does what KERNEL-DESIGN.md section 1.3 and 1.4 say the pages
print.  What it does not check: a real CRAY-2.  The cases marked OURS below rest on a reading
that READING-NOTES.md lists as in doubt, or on a point no page settles.
"""
import sys
import bpasm, cray2
from cray2 import (ST_CM_RANGE, ST_EN_CM_RANGE, ST_EXIT, ST_IDLE, ST_INT_CM_RANGE, ST_INT_EXIT)

BASE, SIZE = 0o4000, 0o100            # the program's field: words 4000-4077
OUTSIDE = 0o5000                      # a word that belongs to someone else
SECRET = 0o1234567
USER = ST_EN_CM_RANGE | ST_INT_EXIT | ST_INT_CM_RANGE      # what WATERFALL loads for a program

fails = 0


def run(src, status, high, steps=200):
    bpasm.PARCEL0_HIGH = high
    words, sym, _ = bpasm.assemble(src)
    m = cray2.Machine(parcel0_high=high)
    for a, w in words.items():
        m.cm[BASE + a] = w
    m.cm[OUTSIDE] = SECRET
    # code that would write 55 into the program's word 70 if it were ever executed with this base
    trap, _, _ = bpasm.assemble("        s7      55\n        (o'70) s7\n        exit    7\n")
    for a, w in trap.items():
        m.cm[BASE + SIZE + a] = w
    bp = m.bps[0]
    bp.P, bp.BA, bp.LA, bp.status = 0, BASE, BASE + SIZE, status
    n = 0
    while not bp.idle and n < steps:
        bp.step(); n += 1
    return m, bp, n


def check(name, high, cond, detail=""):
    global fails
    if not cond:
        fails += 1
        print(f"FAIL {name} ({'parcel 0 high' if high else 'parcel 0 low'}) {detail}")


for high in (True, False):
    # 1. A read outside the field gives zero, sets the flag, stops the processor (HR p. 2-5; EA p. 12)
    m, bp, n = run(f"""
        s1      77
        s1      ({OUTSIDE - BASE})
        s2      1
        exit    1
""", USER, high)
    check("read outside", high, bp.S[1] == 0, f"S1={bp.S[1]:o}")
    check("read outside: flag", high, bp.status & ST_CM_RANGE)
    check("read outside: stopped", high, bp.idle and bp.S[2] == 0 and not bp.status & ST_EXIT)
    check("read outside: foreground called", high, m.eas[0].call() == m.eas[0].int_addr and bp.irq is False)

    # 2. A write outside the field is dropped (HR p. 2-5)
    m, bp, n = run(f"""
        s1      77
        ({OUTSIDE - BASE}) s1
        exit    1
""", USER, high)
    check("write outside: dropped", high, m.cm[OUTSIDE] == SECRET)
    check("write outside: flag, stopped", high, bp.status & ST_CM_RANGE and bp.idle)

    # 3. An address below the base (HR p. 2-5: "less than the base address")
    m, bp, n = run("""
        a1      -1
        s1      77
        s1      (a1)
        exit    1
""", USER, high)
    check("read below base", high, bp.S[1] == 0 and bp.status & ST_CM_RANGE and bp.idle)

    # 4. The last word of the field is inside; the limit address itself is outside (HR p. 2-5)
    m, bp, n = run(f"""
        s1      ({SIZE - 1})
        s2      ({SIZE})
        exit    1
""", ST_INT_EXIT, high)
    check("limit is exclusive", high, bp.status & ST_CM_RANGE and bp.status & ST_EXIT)

    # 5. A jump outside the field: the fetch is tested, reads zero, and zero is the error exit
    #    (SR-2000-0 p. 40; HR pp. 2-4, 2-5, 3-4).  The code lying there is not executed.
    m, bp, n = run(f"""
        j       {SIZE * 4}
""", USER, high)
    check("jump outside: flag", high, bp.status & ST_CM_RANGE)
    check("jump outside: stopped", high, bp.idle)
    check("jump outside: nothing run", high, m.cm.get(BASE + 0o70, 0) == 0 and bp.S[7] == 0)
    check("jump outside: P", high, bp.P >= SIZE * 4, f"P={bp.P:o}")

    # 6. Running off the end of the field without a jump
    m, bp, n = run("        j       LAST\n        org     o'77\nLAST    s1      1\n        s2      2\n        s3      3\n        s4      4\n", USER, high)
    check("run off the end", high, bp.idle and bp.status & ST_CM_RANGE and bp.S[4] == 4 and m.cm.get(BASE + 0o70, 0) == 0)

    # 7. OURS (READING-NOTES.md part B item 2): a program clears bit 2^22 itself with 035xx0 and then
    #    strays.  The interrupt bit 2^16, which it cannot clear, still stops it.
    m, bp, n = run(f"""
        dri
        s1      ({OUTSIDE - BASE})
        s2      1
        exit    1
""", USER, high)
    check("dri then stray: 2^22 cleared", high, not bp.status & ST_EN_CM_RANGE)
    check("dri then stray: stopped", high, bp.idle and bp.S[2] == 0 and bp.S[1] == 0)

    # 8. Not settled by the pages (KERNEL-DESIGN.md 1.4.1): with 2^22 and 2^16 both clear the
    #    processor is not stopped.  Even so the read gives zero and the write is dropped.
    m, bp, n = run(f"""
        s1      ({OUTSIDE - BASE})
        s3      77
        ({OUTSIDE - BASE}) s3
        s2      1
        exit    1
""", ST_INT_EXIT, high)
    check("no enables: runs on", high, bp.S[2] == 1 and bp.status & ST_EXIT)
    check("no enables: still fenced", high, bp.S[1] == 0 and m.cm[OUTSIDE] == SECRET)

    # 9. Inside the field nothing is flagged
    m, bp, n = run("""
        s1      5
        (o'50)  s1
        s2      (o'50)
        exit    1
""", USER, high)
    check("inside the field", high, bp.S[2] == 5 and not bp.status & ST_CM_RANGE and bp.status & 0o77 == 1)

print("field protection: 9 cases under both parcel orders, %s" % ("ALL PASS" if not fails else f"{fails} FAILED"))
sys.exit(1 if fails else 0)
