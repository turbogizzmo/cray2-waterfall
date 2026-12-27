#!/usr/bin/env python3
"""Stage 6 of KERNEL-DESIGN.md: the command interpreter is a user program, and two C programs.

The kernel no longer has a command loop.  At the start it runs the image named SHELL as the
first process; SHELL reads the console, starts programs and lists images and files through
system calls, under its own base and limit; when no process is left the kernel stops the
machine.  Under both parcel orders this test checks:

  1. the kernel holds no command words, and every console read it asks the foreground for
     is a program's call 4 (here always SHELL's);
  2. SHELL is process 1, runs in user mode inside the first field, and its commands work:
     HELP, LIST, an unknown word, a missing image, TIME twice, RUN of a program that ends
     and of one that is removed;
  3. SHELL is an ordinary image: RUNH starts a second SHELL as a child, which takes commands
     until its own HALT, and then the first one carries on;
  4. PROBE: calls 14, 15 and 16 refuse what they should;
  5. the two C programs, PRIMES and CFILE, give the right answers, and CFILE's twelve words
     are in the file store;
  6. DUAL and SOLO reach the kernel through call 16;
  7. after the last HALT no process is left and the machine stops.

The C programs are built outside this test (ACK for the X-MP, then
xmp2c2.py, then cray2sim's cal2); the built images are in git.  What that proves: integer C
runs on this kernel in this simulator.  Floating-point division in C does not give the right
answers on this simulator and is not used (waterfall/c/README.md).
"""
import io, sys
import bpasm, cray2, run_demo

SYS, STOPPED = 1 << 23, 1 << 13
PT, FIELD, STORE = 0o200, 0o100000, 0o50000
COMMANDS = "HELP LIST XXXX RUNW TIME TIME RUN1 RUN3 RUNI RUNH LIST HALT RUNJ RUNK FILE DUAL RUNC SOLO HALT".split()
PRIMES = "2 3 5 7 11 13 17 19 23 29 31 37 41 43 47 53 59 61 67 71 73 \n79 83 89 97 \nPRIMES: 25 primes found."
fails = 0


def check(name, high, cond, detail=""):
    global fails
    if not cond:
        fails += 1
        print(f"FAIL {name} ({'parcel 0 high' if high else 'parcel 0 low'}) {detail}")


def c4(s):
    return int.from_bytes(s.encode("ascii"), "big")


for high in (True, False):
    out = io.StringIO()
    bpasm.PARCEL0_HIGH = high
    image, cm, _ = run_demo.build()
    sym = run_demo.build.kernel_symbols
    kernel_words = bpasm.assemble(open("waterfall/kernel.bps").read())[0]
    check("the kernel has no command loop", high,
          not {"CMD", "DOLIST", "DORUN", "C_HELP", "PROMPT"} & set(sym)
          and not {c4(w) for w in ("HELP", "LIST", "RUN0", "TIME", "HALT", "DUAL", "SOLO", "FILE")} & set(kernel_words.values()))
    names = [cm[run_demo.DIR + 8 * n].to_bytes(8, "big").decode().strip() for n in range(32) if cm.get(run_demo.DIR + 8 * n)]
    shell_field = cm[run_demo.DIR + 8 * names.index("SHELL") + 3]
    records = []
    for a in sorted(cm):
        records += [a, cm[a] >> 32, cm[a] & 0xFFFFFFFF]
    records.append(0xFFFFFFFF)
    m = cray2.Machine(parcel0_high=high)
    m.console = run_demo.Console(records, COMMANDS, out)
    seen = {"reads": [], "first": None, "last_call": {}, "ncpu": set()}

    def name_of(block):
        cur = m.cm.get(block + 0o13, 0)
        return m.cm.get(PT + cur + 3, 0).to_bytes(8, "big").decode().strip()

    for n, bp in enumerate(m.bps[:2]):
        def wrap(bp, block, real):
            def step():
                if bp.idle:
                    return real()
                user = not bp.status & SYS
                if user and seen["first"] is None:
                    seen["first"] = (bp.BA, bp.LA - bp.BA, name_of(block), m.cm.get(PT + 3, 0))
                real()
                if bp.idle and bp.status & STOPPED:
                    if user:
                        seen["last_call"][block] = bp.status & 0o77
                    elif bp.status & 0o77 == 4:               # the kernel asks the foreground for a console word
                        seen["reads"].append((seen["last_call"].get(block), name_of(block)))
                seen["ncpu"].add(m.cm.get(sym["NCPU"], 0))
            return step
        bp.step = wrap(bp, 0o100 + 0o20 * n, bp.step)
    m.deadstart(image)
    finished = m.run()
    t = out.getvalue().replace("\r", "")

    # 1
    check("every console read is SHELL's call 4", high,
          len(seen["reads"]) == len(COMMANDS) and all(r == (4, "SHELL") for r in seen["reads"]), str(seen["reads"][:3]))
    # 2
    check("SHELL is process 1, in user mode, in the first field", high,
          seen["first"] == (FIELD, shell_field, "SHELL", int.from_bytes(b"SHELL   ", "big")), str(seen["first"]))
    check("HELP", high, "HELP  this list\nLIST  the program images in memory" in t and "HALT  end this program" in t)
    check("LIST shows every image, SHELL among them", high,
          all(("%2d %-8s " % (i + 1, n)) in t for i, n in enumerate(names)) and len(names) == 20 and "17 SHELL    the command interpreter" in t)
    check("an unknown word and a missing image", high, "> XXXX\n?\n" in t and "> RUNW\nSHELL: no such image.\n" in t)
    times = [int(l, 8) for l in t.split("\n") if len(l) == 16 and set(l) <= set("01234567")]
    check("TIME twice, the clock going forward", high, len(times) == 2 and times[0] < times[1], str(times))
    check("a program that ends", high, "to its base address.\n\nSHELL: program ended.\n" in t)
    check("a program that is removed", high, "Program removed.\n\nSHELL: that program did not end by itself.\n" in t)
    # 3
    inner = t.find("> RUNH")
    check("a second SHELL runs as a child, then the first carries on", high,
          t.count("SHELL: the command interpreter, an ordinary program.") == 2 and t.count(" 1 HELLO    prints a greeting") == 2
          and t.count("SHELL: ending.") == 2 and inner > 0
          and "> HALT\nSHELL: ending.\n\nSHELL: program ended.\n\n> RUNJ" in t)
    # 4
    check("PROBE: calls 14, 15 and 16 refuse what they should", high,
          "PROBE: image 1 is named HELLO" in t and "were all refused.\n\nSHELL: program ended." in t)
    # 5
    check("PRIMES, a C program", high, "PRIMES, a C program: the primes below 100\n" + PRIMES + "\n\nSHELL: program ended." in t)
    check("CFILE, a C program", high,
          "read 12 back, and their sum is 506.\n\nSHELL: program ended." in t and "TABLE    012 words" in t)
    entry = [e for e in range(16) if m.cm.get(sym["FDIR"] + 4 * e, 0) == int.from_bytes(b"TABLE   ", "big")]
    check("CFILE's twelve squares are in the file store", high,
          len(entry) == 1 and [m.cm.get(STORE + 0o400 * entry[0] + i, 0) for i in range(12)] == [i * i for i in range(12)])
    # 6
    check("DUAL and SOLO reach the kernel", high,
          seen["ncpu"] == {1, 2} and m.cm.get(sym["NCPU"], 0) == 1 and "KERNEL: background processor B started." in t
          and "DUO: both have ended." in t)
    # 7
    check("no program reports FAIL", high, "FAIL" not in t)
    check("when no process is left the machine stops", high,
          finished and t.rstrip().endswith("SHELL: ending.\n\nKERNEL: no process is left. Stopping the machine.\n\nWATERFALL foreground monitor: stopped")
          and not any(m.cm.get(PT + 8 * i, 0) for i in range(16)))

print("stage 6 (SHELL as a program, C programs): 16 checks under both parcel orders, %s" % ("ALL PASS" if not fails else f"{fails} FAILED"))
sys.exit(1 if fails else 0)
