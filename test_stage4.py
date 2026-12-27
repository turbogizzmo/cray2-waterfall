#!/usr/bin/env python3
"""Stage 4 of KERNEL-DESIGN.md: a second background processor, and one semaphore flag as the
kernel's lock.  Three parts, each under both parcel orders.

A. The semaphore instructions by themselves, on two simulated processors sharing one field
   (no WATERFALL): what HR-2000 pp. 3-7 to 3-9 print for 004, 005, 006 and 007, and a shared
   counter that each processor reads, increments and stores 500 times.  Guarded by 004 and
   007 the counter ends at 1000.  The same program without the guard loses updates.  So does
   the guarded program when the two processors' semaphore pointers differ.

B. WATERFALL with two processors (operator command DUAL): two TALLY processes make 300
   system calls each while the kernel counts every call in one word.  Checked from outside:
   the kernel's count equals the number of calls the processors made; the two processors
   were never both inside the kernel; they did run programs at the same time; a program's
   own 007 never changed the kernel's flag; and when a process was given a processor again,
   the same one or the other, its registers, vectors, VL, VM and local memory were as it left
   them (TRIO: two PINGs and a SPIN changing places on two processors).

C. The same session with the kernel's two 004 instructions replaced by plain jumps, so that
   nothing keeps the processors apart.  This must go wrong, and the test reports how.

What this proves: the kernel's use of the flag does what it is meant to, in a simulator where
test-and-set is one step (ea/ib drawing, `branches` p. 21: a four-clock-period window).  What
it does not prove: anything about timing on a real machine.  HR-2000 p. 3-9 says the
instruction after 007 waits until the common-memory buffers are clear; the simulator has no
such buffers, so that guarantee is not exercised.
"""
import io, sys
import bpasm, cray2, run_demo

SYS, STOPPED, SEMBIT = 1 << 23, 0o37000, 1 << 14
fails = 0


def check(name, high, cond, detail=""):
    global fails
    if not cond:
        fails += 1
        print(f"FAIL {name} ({'parcel 0 high' if high else 'parcel 0 low'}) {detail}")


# ---------------------------------------------------------------- part A
GUARDED = """
        a1      500
        a2      1
LOOP    jcs     GOT             ; 004: jump if the flag was clear; it is set either way
        j       LOOP
GOT     s1      (COUNT)
        s2      1
        s1      s1+s2
        (COUNT) s1
        csm                     ; 007
        a1      a1-a2
        jn      a1,LOOP
        exit    1
COUNT   con     0
"""
BARE = GUARDED.replace("LOOP    jcs     GOT             ; 004: jump if the flag was clear; it is set either way\n        j       LOOP\nGOT ", "LOOP ").replace("        csm                     ; 007\n", "")
assert "jcs" not in BARE and "csm" not in BARE


def two(src, high, pointers=(0, 0)):
    bpasm.PARCEL0_HIGH = high
    words, sym, _ = bpasm.assemble(src)
    m = cray2.Machine(parcel0_high=high)
    for a, w in words.items():
        m.cm[0o4000 + a] = w
    for n in (0, 1):
        bp = m.bps[n]
        bp.P, bp.BA, bp.LA, bp.status = 0, 0o4000, 0o4100, (1 << 19) | (pointers[n] << 6)
    for _ in range(200000):
        if m.bps[0].idle and m.bps[1].idle:
            break
        for n in (0, 1):
            m.bps[n].step()
    return m.cm[0o4000 + sym["COUNT"]], m


def one(src, high, flag):
    bpasm.PARCEL0_HIGH = high
    words, _, _ = bpasm.assemble(src)
    m = cray2.Machine(parcel0_high=high)
    for a, w in words.items():
        m.cm[0o4000 + a] = w
    m.semaphore[3] = flag
    bp = m.bps[0]
    bp.P, bp.BA, bp.LA, bp.status = 0, 0o4000, 0o4100, (1 << 19) | (3 << 6)
    while not bp.idle:
        bp.step()
    return bp, m


for high in (True, False):
    T = "        {} YES\n        exit 1\nYES     exit 2\n"
    bp, m = one(T.format("jcs"), high, False)        # HR p. 3-7: clear -> jump, flag set, bit 2^14 set
    check("004, flag clear", high, bp.status & 0o77 == 2 and m.semaphore[3] and bp.status & SEMBIT)
    bp, m = one(T.format("jcs"), high, True)         # set -> no jump, stays set, bit not set
    check("004, flag set", high, bp.status & 0o77 == 1 and m.semaphore[3] and not bp.status & SEMBIT)
    bp, m = one(T.format("jss"), high, True)         # 005: set -> jump
    check("005, flag set", high, bp.status & 0o77 == 2 and m.semaphore[3] and not bp.status & SEMBIT)
    bp, m = one(T.format("jss"), high, False)        # clear -> no jump, flag set, bit set
    check("005, flag clear", high, bp.status & 0o77 == 1 and m.semaphore[3] and bp.status & SEMBIT)
    bp, m = one("        ssm\n        exit 1\n", high, False)      # HR p. 3-8
    check("006", high, m.semaphore[3] and bp.status & SEMBIT)
    bp, m = one("        ssm\n        csm\n        exit 1\n", high, False)      # HR p. 3-9
    check("007", high, not m.semaphore[3] and not bp.status & SEMBIT)
    check("the pointer picks the flag", high, not any(m.semaphore[:3]) and not any(m.semaphore[4:]))

    n, _ = two(GUARDED, high)
    check("guarded counter", high, n == 1000, str(n))
    bare, _ = two(BARE, high)
    check("unguarded counter loses updates", high, 0 < bare < 1000, str(bare))
    apart, _ = two(GUARDED, high, pointers=(0, 1))
    check("different pointers do not exclude", high, 0 < apart < 1000, str(apart))
    if "-v" in sys.argv:
        print(f"  A: guarded {n}, unguarded {bare}, guarded with different pointers {apart} (1000 expected when exclusive)")


# ---------------------------------------------------------------- parts B and C
COMMANDS = "DUAL RUNC RUNE RUN1 HALT".split()


def unlock(src):
    for cpu in "AB":
        a = f"KENT{cpu}   jcs     GOT{cpu}"
        assert src.count(a) == 1
        src = src.replace(a, f"KENT{cpu}   j       GOT{cpu}")
    return src


def session(high, kernel_edit=None, limit=6_000_000):
    out = io.StringIO()
    bpasm.PARCEL0_HIGH = high
    image, cm, _ = run_demo.build(kernel_edit=kernel_edit)
    sym = run_demo.build.kernel_symbols
    records = []
    for a in sorted(cm):
        records += [a, cm[a] >> 32, cm[a] & 0xFFFFFFFF]
    records.append(0xFFFFFFFF)
    m = cray2.Machine(parcel0_high=high)
    m.console = run_demo.Console(records, COMMANDS, out)
    r = {"calls": 0, "both_inside": 0, "both_user": 0, "flag_touched": 0, "user_steps": [0, 0],
         "on": [False, False], "saved": {}, "resumed": 0, "moved": 0, "wrong": []}
    state = lambda bp: (list(bp.A), list(bp.S), [list(v) for v in bp.V], bp.VL, bp.VM, list(bp.lm[:256]))
    inside = lambda bp: bool(bp.status & SYS) and not bp.idle and bp.P >= sym["KENTRY"]
    user = lambda bp: not bp.status & SYS and not bp.idle

    def wrap(bp, other, real):
        def step():
            if bp.idle:
                if r["on"][bp.n]:                           # it has just stopped
                    r["on"][bp.n] = False
                    by_call = bool(bp.status & STOPPED)
                    r["calls"] += by_call
                    r["saved"][bp.BA] = (state(bp), by_call, bp.n)
                return real()
            if user(bp):
                if not r["on"][bp.n]:                       # a process is given this processor
                    was = None if bp.P == 0 else r["saved"].pop(bp.BA, None)
                    if was:
                        now = state(bp)
                        if was[1]:
                            was[0][1][0:3] = now[1][0:3]    # a call returns values in S0-S2
                        r["resumed"] += 1
                        r["moved"] += was[2] != bp.n
                        if was[0] != now:
                            r["wrong"].append((bp.BA, bp.n, [i for i in range(6) if was[0][i] != now[i]]))
                r["on"][bp.n] = True
                r["user_steps"][bp.n] += 1
                r["both_user"] += user(other)
                before = m.semaphore[0]
                real()
                r["flag_touched"] += m.semaphore[0] != before
                return
            if inside(bp) and inside(other):
                r["both_inside"] += 1
            real()
        return step

    a, b = m.bps[0], m.bps[1]
    a.step, b.step = wrap(a, b, a.step), wrap(b, a, b.step)
    m.deadstart(image)
    r["finished"] = m.run(max_clocks=limit)
    r["text"] = out.getvalue().replace("\r", "")
    r["ncalls"] = m.cm.get(sym["NCALLS"], 0)
    r["table"] = [m.cm.get(0o200 + 8 * i, 0) for i in range(16)]
    return r


for high in (True, False):
    r = session(high)
    t = r["text"]
    check("B: session ends at HALT", high, r["finished"] and "monitor: stopped" in t)
    check("B: processor B was started", high, "KERNEL: background processor B started." in t and r["user_steps"][1] > 1000, str(r["user_steps"]))
    check("B: both TALLYs and DUO finish", high, t.count("TALLY: 300 calls made.") == 3 and "DUO: both have ended." in t)
    check("B: the kernel's count is the number of calls made", high, r["ncalls"] == r["calls"] and r["calls"] > 900, f"{r['ncalls']} {r['calls']}")
    check("B: never both inside the kernel", high, r["both_inside"] == 0, str(r["both_inside"]))
    check("B: programs ran on both processors at once", high, r["both_user"] > 1000, str(r["both_user"]))
    check("B: a program's 007 never touched the kernel's flag", high, r["flag_touched"] == 0, str(r["flag_touched"]))
    check("B: processes moved between processors", high, r["moved"] >= 10, f"{r['moved']} of {r['resumed']}")
    check("B: and every one found its registers, vectors and local memory", high,
          not r["wrong"] and "FAIL" not in t and "TRIO: all have ended, and what I kept is as I left it." in t, str(r["wrong"][:4]))
    check("B: HELLO still runs; the table is empty", high, "Hello from a CRAY-2" in t and not any(r["table"]))
    u = session(high, kernel_edit=unlock, limit=3_000_000)
    wrong = []
    if not u["finished"]: wrong.append("the session never reached HALT")
    if u["ncalls"] != u["calls"]: wrong.append(f"the kernel counted {u['ncalls']} calls where {u['calls']} were made")
    if u["text"] != t: wrong.append("the console output differs")
    check("C: without the lock both processors are inside the kernel together", high, u["both_inside"] > 0, str(u["both_inside"]))
    check("C: and the session goes wrong", high, bool(wrong))
    if "-v" in sys.argv:
        print(f"  B: {r['calls']} calls made, kernel counted {r['ncalls']}; {r['both_user']} steps with programs on both processors; "
              f"user instructions on A {r['user_steps'][0]}, on B {r['user_steps'][1]}; "
              f"{r['resumed']} returns to a process compared, {r['moved']} of them on the other processor")
        print(f"  C: without the lock: both inside the kernel during {u['both_inside']} steps; " + "; ".join(wrong))

print("stage 4 (two processors, one lock): 22 checks under both parcel orders, %s" % ("ALL PASS" if not fails else f"{fails} FAILED"))
sys.exit(1 if fails else 0)
