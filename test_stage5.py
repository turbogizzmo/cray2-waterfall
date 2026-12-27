#!/usr/bin/env python3
"""Stage 5 of KERNEL-DESIGN.md: a memory-resident file store with open, close, read and write.

The store is words of common memory in the kernel's part of the map.  It is not a disk and
uses no disk protocol; the FILE command says so on the screen, and this test checks that it
does.  Under both parcel orders:

  1. READER on an empty store reports an empty file;
  2. SCRIBE writes six words to the file NOTES and ends;
  3. READER, a different program in a different process, opens NOTES by name and writes the
     same text on the console; a second read finds the end; a handle it never opened and an
     address outside its field are refused;
  4. looked at from outside: the six words are in the store's first extent, the directory
     holds the name and the length, and no file is left open at the end;
  5. while a program ran, the store, the directory and the open-file table did not change
     (a program can reach them only through the kernel);
  6. the same works with two processors (DUAL).

What this proves: the four calls work between processes in this simulator.  What it is not:
storage.  Nothing survives a deadstart.
"""
import io, sys
import bpasm, cray2, run_demo

SYS = 1 << 23
STORE = 0o50000
TEXT = "These words were kept in the file store.\r\n"
COMMANDS = "FILE RUNG RUNF FILE RUNG DUAL RUNF RUNG HALT".split()
fails = 0


def check(name, high, cond, detail=""):
    global fails
    if not cond:
        fails += 1
        print(f"FAIL {name} ({'parcel 0 high' if high else 'parcel 0 low'}) {detail}")


for high in (True, False):
    out = io.StringIO()
    bpasm.PARCEL0_HIGH = high
    image, cm, _ = run_demo.build()
    sym = run_demo.build.kernel_symbols
    kept = list(range(STORE, STORE + 0o10000)) + list(range(sym["FDIR"], sym["FDIR"] + 128))
    records = []
    for a in sorted(cm):
        records += [a, cm[a] >> 32, cm[a] & 0xFFFFFFFF]
    records.append(0xFFFFFFFF)
    m = cray2.Machine(parcel0_high=high)
    m.console = run_demo.Console(records, COMMANDS, out)
    changed = []
    for bp in m.bps[:2]:
        def wrap(bp, real):
            def step():
                if bp.idle or bp.status & SYS:
                    return real()
                before = [m.cm.get(a, 0) for a in kept]
                real()
                if before != [m.cm.get(a, 0) for a in kept]:
                    changed.append(bp.P)
            return step
        bp.step = wrap(bp, bp.step)
    m.deadstart(image)
    finished = m.run()
    t = out.getvalue().replace("\r", "")
    check("session ends at HALT", high, finished and "monitor: stopped" in t)
    check("no program reports FAIL", high, "FAIL" not in t)
    check("the screen says what the store is", high, t.count("Memory-resident file store. This is not a disk") == 2
          and "gone at the next deadstart" in t)
    check("an empty store", high, "(no files)" in t and t.index("READER: the file NOTES is empty.") < t.index("SCRIBE: wrote"))
    check("SCRIBE writes and ends", high, t.count("SCRIBE: wrote 6 words to the file NOTES and closed it.\n\nSHELL: program ended.") == 2)
    check("FILE lists it", high, "NOTES    006 words" in t)
    check("READER reads it back, by name, in another process", high, t.count("READER: the file NOTES holds:\n" + TEXT.replace("\r", "")) == 2)
    check("end of file, and the two refusals", high, t.count("both refused.\n\nSHELL: program ended.") == 2)
    words = [m.cm.get(STORE + i, 0) for i in range(6)]
    got = b"".join(w.to_bytes(8, "big") for w in words).rstrip(b"\0").decode("ascii")
    check("the words are in the store's first extent", high, got == TEXT, repr(got))
    check("the directory holds the name and the length", high,
          m.cm.get(sym["FDIR"], 0) == int.from_bytes(b"NOTES   ", "big") and m.cm.get(sym["FDIR"] + 1, 0) == 6)
    check("no file is left open", high, not any(m.cm.get(sym["OFT"] + 4 * i, 0) for i in range(16)))
    check("no program changed the store or its tables directly", high, not changed, str(changed[:4]))
    check("it also ran on two processors", high, "SHELL: the kernel will let background processor B share" in t)

print("stage 5 (file store): 13 checks under both parcel orders, %s" % ("ALL PASS" if not fails else f"{fails} FAILED"))
sys.exit(1 if fails else 0)
