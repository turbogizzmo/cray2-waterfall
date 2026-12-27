#!/usr/bin/env python3
"""Stage 2 of KERNEL-DESIGN.md: programs as separate images, each under its own base and limit.

Boots WATERFALL on the simulated machine and runs its images in an order that puts a program
after each of the three that stray.  Under both parcel orders it checks:

  1. each straying program is stopped with the kernel's message, and the program run next
     still runs to its end;
  2. while a program runs, the processor's base is the field and its limit is base plus the
     size in the image's directory entry: never the kernel's own base and limit;
  3. a program that strays executes no further instruction;
  4. between a program's start and the kernel's return, no word of common memory outside the
     program's field has changed, except the processor block the monitor writes (P, S, WHY);
  5. the read call delivers a console entry, and a write from an address outside the caller's
     field is refused with S0 nonzero.

What this proves: the kernel, monitor and simulator do this together.  What it does not
prove: that a real CRAY-2 would; the simulator's stop on a range error rests on a drawing
read with doubt (READING-NOTES.md part B item 2).
"""
import io, sys
import run_demo

SYS, RANGE = 1 << 23, 1 << 10
FIELD = 0o100000
BLOCK = range(0o100, 0o200)              # processor blocks: the monitor stores P, S and WHY here
COMMANDS = "RUN3 RUN1 RUN4 RUN2 RUN5 RUN6 Cray RUN7 RUN1 HALT".split()
fails = 0


def check(name, high, cond, detail=""):
    global fails
    if not cond:
        fails += 1
        print(f"FAIL {name} ({'parcel 0 high' if high else 'parcel 0 low'}) {detail}")


for high in (True, False):
    out = io.StringIO()
    run_demo.bpasm.PARCEL0_HIGH = high
    image, cm, _ = run_demo.build()
    sizes = {cm[run_demo.DIR + 8 * n + 3] for n in range(32) if cm.get(run_demo.DIR + 8 * n, 0)}
    records = []
    for a in sorted(cm):
        records += [a, cm[a] >> 32, cm[a] & 0xFFFFFFFF]
    records.append(0xFFFFFFFF)
    m = run_demo.cray2.Machine(parcel0_high=high)
    m.console = run_demo.Console(records, COMMANDS, out)
    bp = m.bps[0]
    seen = {"user": False, "snap": None, "runs": 0, "bad_bounds": [], "leaks": [], "ran_on": 0}
    real_step = bp.step

    def step():
        if bp.idle:                                         # stopped: the monitor is at work
            return real_step()
        user = not bp.status & SYS
        if user and not seen["user"]:                       # a program is being started or resumed
            seen["runs"] += 1
            if bp.BA < FIELD or (bp.BA - FIELD) % 0o10000 or bp.BA >= FIELD + 16 * 0o10000 or (bp.LA - bp.BA) not in sizes:
                seen["bad_bounds"].append((bp.BA, bp.LA))
            seen["snap"] = (bp.BA, bp.LA, dict(m.cm))
        if not user and seen["user"]:                       # the kernel is back
            ba, la, before = seen["snap"]
            for a in set(before) | set(m.cm):
                if not ba <= a < la and a not in BLOCK and before.get(a, 0) != m.cm.get(a, 0):
                    seen["leaks"].append(a)
        seen["user"] = user
        real_step()
        if user and bp.status & RANGE and not bp.idle:      # it strayed and was allowed to go on
            seen["ran_on"] += 1

    bp.step = step
    m.deadstart(image)
    finished = m.run()
    text = out.getvalue().replace("\r", "")
    check("session ends at HALT", high, finished and "monitor: stopped" in text)

    def after(a, b):
        return a in text and b in text[text.index(a):]

    check("FENCE stopped", high, after("FENCE: now reading", "reached outside its field"))
    check("HELLO runs after FENCE", high, after("reached outside its field", "Hello from a CRAY-2") and after("Hello from a CRAY-2", "program ended"))
    check("JUMPER stopped", high, after("JUMPER: now jumping", "on an instruction fetch"))
    check("SQUARES runs after JUMPER", high, after("on an instruction fetch", "9 81\n\nSHELL: program ended"))
    check("UNFENCE stopped", high, after("UNFENCE: I have switched off", "stopped it all the same"))
    check("ECHO runs after UNFENCE, reads", high, after("stopped it all the same", "ECHO: you typed CRAY"))
    check("write from outside refused", high, after("you typed CRAY", "refused to write from outside my field.\n\nSHELL: program ended"))
    check("DOT runs", high, after("DOT: 1 to 8", "064\n204\n\nSHELL: program ended"))
    check("three removals, five normal ends", high, text.count("Program removed") == 3 and text.count("program ended") == 5,
          f"{text.count('Program removed')} {text.count('program ended')}")
    check("no error exit, no bad call", high, "error exit" not in text and "no call" not in text)
    check("a straying program executes nothing more", high, seen["ran_on"] == 0 and text.count("switched off its own range test") == 1, str(seen["ran_on"]))
    check("programs ran under the field's base and limit", high, seen["runs"] > 8 and not seen["bad_bounds"], str(seen["bad_bounds"][:3]))
    check("nothing outside the field changed while a program ran", high, not seen["leaks"], " ".join("%o" % a for a in sorted(set(seen["leaks"]))[:8]))

print("stage 2 (processes): 13 checks under both parcel orders, %s" % ("ALL PASS" if not fails else f"{fails} FAILED"))
sys.exit(1 if fails else 0)
