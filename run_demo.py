#!/usr/bin/env python3
"""Boot WATERFALL on the simulated CRAY-2 and run a console session.

    run_demo.py [--events] [--low-parcel-first] [--slot N=file.bps] [command ...]

Commands are 4-character console words (default: HELP LIST RUN1 RUN2 RUN3 TIME HALT);
RUN1 to RUN9 and RUNA to RUNW run images 1 to 32 of PROGRAMS below. FILE lists the file store. DUAL lets processor B work.
--events prints the hardware event log (each line cites the Cray page it follows).
--slot 2=dot.bps puts waterfall/dot.bps in the image directory as image 2 in place of the usual one.

The console here is a STAND-IN of ours. The real system control console's software is not
held. It does three things the pages describe (deadstart, sending 32-bit words a byte at a
time, receiving them) and follows two conventions that are ours: a word of value 5 (ENQ)
from the foreground asks for the next command, a word of value 4 (EOT) ends the session.
"""
import os, sys
import fpasm, bpasm, cray2

HERE = os.path.dirname(os.path.abspath(__file__))
W = os.path.join(HERE, "waterfall")
# OURS (KERNEL-DESIGN.md 4.2): the program images, in the order of the kernel's image directory.
PROGRAMS = [("hello.bps", "prints a greeting"),
            ("squares.bps", "1 to 9 squared, address multiply"),
            ("fence.bps", "reads outside its own field"),
            ("jumper.bps", "jumps outside its own field"),
            ("unfence.bps", "switches off its range test"),
            ("echo.bps", "reads from the console"),
            ("dot.bps", "vector floating-point squares"),
            ("pair.bps", "starts SPIN and PING, waits"),
            ("hog.bps", "uses too much local memory"),
            ("spin.bps", "checks registers, never calls"),
            ("ping.bps", "checks registers and yields"),
            ("duo.bps", "starts two TALLYs, waits"),
            ("tally.bps", "makes 300 system calls"),
            ("trio.bps", "starts PING, PING and SPIN"),
            ("scribe.bps", "writes the file NOTES"),
            ("reader.bps", "reads the file NOTES"),
            ("shell.bps", "the command interpreter"),
            ("probe.bps", "checks calls 14, 15 and 16"),
            ("c/primes.wfi", "C: the primes below 100"),
            ("c/cfile.wfi", "C: writes and reads a file")]
DIR, LIBRARY = 0o400, 0o60000      # image directory (32 entries of 8 words) and image library
FIELD_UNIT = 0o100                 # a field is the image's length rounded up to this many words


def word8(s):
    return int.from_bytes((s + " " * 8)[:8].encode("ascii"), "big")


def text32(s):
    s = (s + "\0" * 32)[:32]
    return [int.from_bytes(s[i:i + 8].encode("ascii"), "big") for i in range(0, 32, 8)]


def load_wfi(path):
    """A C program image (see waterfall/c/README.md): {address: word} and the field it needs.
    A `c` word holds four instruction parcels, written with parcel 0 high; they are put in
    the other order when the machine is built with parcel 0 low.  A `d` word is data."""
    words, field = {}, None
    for line in open(path):
        kind, _, rest = line.strip().partition(" ")
        if kind == "field":
            field = int(rest, 8)
        elif kind in ("c", "d"):
            w = int(rest, 16)
            if kind == "c" and not bpasm.PARCEL0_HIGH:
                w = sum(((w >> (16 * q)) & 0xFFFF) << (16 * (3 - q)) for q in range(4))
            words[len(words)] = w
    return words, field


class Console:
    def __init__(self, boot_words, commands, out):
        self.boot, self.commands, self.out = list(boot_words), list(commands), out
        self.may_send, self.stopped = True, False
        self.text = []

    def tick(self, m):
        fp = m.fp
        if fp.cout is not None and m.clock >= fp.cout:        # 4 bytes have gone out (FG p. 8)
            word, fp.cout, fp.cready = fp.creg, None, False  # OURS: a whole word, not a per-byte transfer
            self.receive(word)
            self.send_after = m.clock + self.REPLY_DELAY
        if not fp.cready and fp.cout is None and self.may_send:
            if self.boot:
                fp.creg, fp.cready = self.boot.pop(0), True   # OURS: a whole word placed in the console register; the per-byte echo/compare of FG p. 9 is not modelled
                if not self.boot:
                    self.may_send = False
            elif self.pending is not None and m.clock >= self.send_after:
                fp.creg, fp.cready, self.pending = self.pending, True, None
                self.may_send = False
        return not self.stopped

    pending = None
    send_after = 0
    REPLY_DELAY = 400      # OURS: clock periods before the console answers an ENQ; the foreground
                           # has one ready flag for both directions (FG p. 8), so the console must
                           # not answer while the foreground is still waiting for its output to clear

    def receive(self, word):
        if word == 5:                                         # OURS: ENQ
            cmd = self.commands.pop(0) if self.commands else "HALT"
            cmd = (cmd.upper() + "    ")[:4]
            self.emit(cmd + "\r\n")                           # local echo of what the operator typed
            self.pending = int.from_bytes(cmd.encode("ascii"), "big")
            self.may_send = True
        elif word == 4:                                       # OURS: EOT
            self.stopped = True
        else:
            self.emit("".join(chr(b) for b in word.to_bytes(4, "big") if b))

    def emit(self, s):
        self.text.append(s)
        if self.out:
            self.out.write(s.replace("\r", ""))
            self.out.flush()


def build(slots=None, kernel_edit=None, only=None):
    """kernel_edit, used only by tests, is a function applied to the kernel's source text.
    only: a list of file names from PROGRAMS.  Just those images are loaded, in that order, so
    they are numbered from 1 in that order and LIST shows exactly them.  The kernel starts the
    image named SHELL, so shell.bps must be among them.  A short demonstration can use this to
    load what it shows and nothing else."""
    image, fsym, flist = fpasm.assemble(open(os.path.join(W, "monitor.fps")).read())
    ksrc = open(os.path.join(W, "kernel.bps")).read()
    kwords, ksym, klist = bpasm.assemble(kernel_edit(ksrc) if kernel_edit else ksrc)
    build.kernel_symbols = ksym
    cm = dict(kwords)
    lists = {"monitor": flist, "kernel": klist}
    programs = list(PROGRAMS)
    if only is not None:
        about = dict(PROGRAMS)
        programs = [(name, about[name]) for name in only]
    for n, name in (slots or {}).items():
        programs[n - 1] = (name, "loaded with --slot")
    at = LIBRARY
    for n, (name, about) in enumerate(programs):
        field = None
        if name.endswith(".wfi"):                    # a C program, already built (waterfall/c)
            (words, field), lst = load_wfi(os.path.join(W, name)), []
        else:
            words, _, lst = bpasm.assemble(open(os.path.join(W, name)).read())
        length = max(words) + 1
        for a in range(length):                      # the image as one block in the library
            cm[at + a] = words.get(a, 0)
        entry = [word8(os.path.basename(name).split(".")[0].upper()), at, length,
                 field or -(-length // FIELD_UNIT) * FIELD_UNIT] + text32(about)
        for q, w in enumerate(entry):                # its directory entry
            cm[DIR + 8 * n + q] = w
        at += length
        lists[name] = lst
    return image, cm, lists


def boot(commands, out=sys.stdout, events=None, parcel0_high=True, slots=None):
    bpasm.PARCEL0_HIGH = parcel0_high
    image, cm, _ = build(slots)
    records = []
    for a in sorted(cm):
        records += [a, cm[a] >> 32, cm[a] & 0xFFFFFFFF]
    records.append(0xFFFFFFFF)
    m = cray2.Machine(parcel0_high=parcel0_high, trace=events)
    m.console = Console(records, commands, out)
    m.deadstart(image)
    finished = m.run()
    return m, finished, len(image), len(cm)


if __name__ == "__main__":
    args = sys.argv[1:]
    ev = None
    if "--events" in args:
        args.remove("--events")
        ev = lambda e: print("[%9d] %-10s %s  {%s}" % e)
    high = True
    if "--low-parcel-first" in args:
        args.remove("--low-parcel-first"); high = False
    slots = {}
    while "--slot" in args:
        q = args.index("--slot")
        n, name = args[q + 1].split("=", 1)
        slots[int(n)] = name
        del args[q:q + 2]
    m, finished, nbytes, nwords = boot(args or "HELP LIST RUN1 RUN2 RUN3 TIME HALT".split(), events=ev, parcel0_high=high,
                                       slots=slots)
    print("\n---")
    print(f"deadstart image {nbytes} bytes; {nwords} words loaded into common memory")
    print(f"clock periods {m.clock}; foreground instructions {m.fp.count}; background instructions {m.bps[0].count}")
    print("session ended by the monitor" if finished else "STOPPED: clock limit reached")
