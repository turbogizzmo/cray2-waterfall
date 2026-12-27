#!/usr/bin/env python3
"""Stage 3 of KERNEL-DESIGN.md: several processes taking turns on one processor.

Boots WATERFALL and runs PAIR (which spawns SPIN and PING and waits for both), then HOG, then
DOT and HELLO.  Under both parcel orders it checks, from outside the programs:

  1. every time a process is given the processor again, its A and S registers, all eight V
     registers, VL, VM and local memory words 0-377 are what they were when it was taken off
     (S0-S2 excepted when it had made a call, since a call returns values there);
  2. the processes really took turns: SPIN, which makes no system call until it has finished,
     was taken off by the monitor's function 13 several times and another process ran between;
     and the processor's V7 was in fact different while the other process ran;
  3. spawn and wait: PAIR is told the number and status of each child, and a wait with no
     child left is refused;
  4. a process that writes local memory above word 377 is removed with the allowance message,
     and the next program finds local memory all zero;
  5. the monitor never sends function 13 while the kernel has the processor;
  6. at the end the process table is empty.

The programs also check themselves (they print FAIL if a value changed); 1 and 2 do not rely
on that.

What this proves: kernel, monitor and simulator do this together.  What it does not prove:
that a real CRAY-2 leaves a processor stopped by function 13 between two instructions with P at
the next one.  The simulator executes an instruction, vector instructions included, as one
step; what the hardware does to an instruction in flight is not printed (KERNEL-DESIGN.md Q4).
"""
import io, sys
import run_demo

SYS, STOPPED = 1 << 23, 0o37000        # system mode; exit flag and the four error flags
PT = 0o200
COMMANDS = "RUN8 RUN9 RUN7 RUN1 HALT".split()
fails = 0


def check(name, high, cond, detail=""):
    global fails
    if not cond:
        fails += 1
        print(f"FAIL {name} ({'parcel 0 high' if high else 'parcel 0 low'}) {detail}")


def state(bp):
    return (list(bp.A), list(bp.S), [list(v) for v in bp.V], bp.VL, bp.VM, list(bp.lm[:256]))


for high in (True, False):
    out = io.StringIO()
    run_demo.bpasm.PARCEL0_HIGH = high
    image, cm, _ = run_demo.build()
    records = []
    for a in sorted(cm):
        records += [a, cm[a] >> 32, cm[a] & 0xFFFFFFFF]
    records.append(0xFFFFFFFF)
    m = run_demo.cray2.Machine(parcel0_high=high)
    m.console = run_demo.Console(records, COMMANDS, out)
    bp = m.bps[0]
    seen = {"user": False, "field": None, "saved": {}, "order": [], "resumed": 0, "after_clock": 0,
            "wrong": [], "v7": {}, "by_clock": {}, "starts": [], "on": False}
    real_step = bp.step

    def step():
        if bp.idle:
            if seen["on"]:                                  # it has stopped: by itself, or by function 13
                seen["on"] = False
                by_call = bool(bp.status & STOPPED)
                seen["saved"][seen["field"]] = (state(bp), by_call)
                if not by_call:
                    seen["by_clock"][seen["field"]] = seen["by_clock"].get(seen["field"], 0) + 1
            return real_step()
        user = not bp.status & SYS
        if user and not seen["user"]:                       # a process is given the processor
            f = bp.BA
            seen["field"] = f
            if not seen["order"] or seen["order"][-1] != f:
                seen["order"].append(f)
            if bp.P == 0:                                   # a new process in this field
                seen["saved"].pop(f, None)
                seen["starts"].append(any(bp.lm))
            if f in seen["saved"]:
                was, by_call = seen["saved"].pop(f)
                now = state(bp)
                seen["resumed"] += 1
                seen["after_clock"] += not by_call
                if by_call:
                    was[1][0:3] = now[1][0:3]
                if was != now:
                    seen["wrong"].append((f, [i for i in range(6) if was[i] != now[i]]))
            seen["v7"].setdefault(f, set()).add(tuple(bp.V[7]))
        seen["user"] = seen["on"] = user
        real_step()

    bp.step = step
    ea = m.eas[0]
    real_fn = ea.function
    kernel_interrupted = []

    def function(ch, code, p0, p1, b):
        if code == 0o13 and bp.status & SYS:
            kernel_interrupted.append(m.clock)
        return real_fn(ch, code, p0, p1, b)

    ea.function = function
    m.deadstart(image)
    finished = m.run()
    text = out.getvalue().replace("\r", "")
    check("session ends at HALT", high, finished and "monitor: stopped" in text)
    check("no program reports FAIL", high, "FAIL" not in text)

    # 1. registers, vectors and local memory come back
    check("contexts were compared", high, seen["resumed"] >= 20, str(seen["resumed"]))
    check("every context came back whole", high, not seen["wrong"], str(seen["wrong"][:4]))
    check("also after a stop by the clock, where nothing may differ", high, seen["after_clock"] >= 4, str(seen["after_clock"]))

    # 2. they took turns
    order = seen["order"]
    spin = max(seen["by_clock"], key=seen["by_clock"].get) if seen["by_clock"] else None
    check("SPIN was taken off by function 13", high, spin is not None and seen["by_clock"][spin] >= 4, str(seen["by_clock"]))
    check("another process ran between SPIN's turns", high, spin is not None and order.count(spin) >= 4, " ".join("%o" % f for f in order))
    v7 = [s for f, s in seen["v7"].items() if len(s) == 2 and f != 0]      # zero at first, then its pattern
    check("two processes held different V7", high, len({max(s) for s in v7}) >= 2, str(len(v7)))
    n13 = sum(1 for ev in m.events if "function 13" in ev[2])
    check("function 13 was used, and never on the kernel", high, n13 >= 4 and not kernel_interrupted, f"{n13} {kernel_interrupted[:3]}")

    # 3. spawn and wait
    check("PING yields five times and PAIR is told its status", high,
          text.count("PING: registers, vector, mask and local memory intact. I yield.") == 5
          and "PAIR: process  4 ended with status 3" in text)
    check("SPIN finishes and PAIR is told its status", high,
          "SPIN: 40 rounds of checks without one system call." in text and "PAIR: process  3 ended with status 7" in text)
    check("a wait with no child left is refused", high, "PAIR: both have ended.\n\nSHELL: program ended." in text)

    # 4. the local-memory allowance
    check("HOG is removed", high, "local memory allowance exceeded" in text and "HOG: still here" not in text)
    check("programs after HOG start with local memory all zero", high,
          len(seen["starts"]) == 7 and not any(seen["starts"][5:]), str(seen["starts"]))
    check("DOT and HELLO still run", high, "064\n204\n\nSHELL: program ended." in text and "Hello from a CRAY-2" in text)

    if "-v" in sys.argv:
        print(f"  {seen['resumed']} resumptions compared, {seen['after_clock']} of them after function 13; "
              f"function 13 sent {n13} times; SPIN taken off {seen['by_clock'].get(spin)} times; "
              f"turns: {' '.join('%o' % f for f in order)}")

    # 6. nothing is left
    check("the process table is empty at the end", high, not any(m.cm.get(PT + 8 * i, 0) for i in range(16)))

print("stage 3 (several processes): 15 checks under both parcel orders, %s" % ("ALL PASS" if not fails else f"{fails} FAILED"))
sys.exit(1 if fails else 0)
