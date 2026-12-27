# cray2-waterfall: a CRAY-2 simulator with its foreground processor

An instruction-level simulator of the CRAY-2, written in 2026 from Cray's documents, and a small
operating system of our own (WATERFALL) that starts and runs on it. Python 3, no packages.

It models the part most CRAY-2 work leaves out: the **foreground processor**, which loads the
machine, starts the main ("background") processors and answers their requests.

> **This is not Cray software and it cannot run UNICOS.** No Cray code is here, and we hold none for
> the CRAY-2. No genuine CRAY-2 program has ever been run on this simulator, so nothing here
> proves how a real CRAY-2 behaves. It shows our reading of the manuals, with the page for each rule.

## Try it

    ./run_demo.py                      # start the machine and run a short session
    ./run_demo.py --events RUN1 HALT   # every hardware event, with the page it comes from
    ./run_tests.sh                     # all the checks

## What is here

| File | What it is |
|---|---|
| `cray2.py`, `cray2fp.py` | The simulator, and its floating-point arithmetic |
| `fp-instruction-set.tsv` | All 256 foreground instruction codes, with page and drawing number |
| `port-functions.tsv` | The functions the foreground uses to control a processor and reach memory |
| `bp-vector-fp-instructions.tsv` | The background vector and floating-point instructions, with pages |
| `fpasm.py`, `bpasm.py` | Assemblers for the two kinds of processor. The source syntax is ours |
| `waterfall/` | Our foreground monitor, kernel and programs |
| `docs/SIMULATOR-NOTES.md` | **Start here for detail:** what is printed by Cray, what is ours, every assumption |
| `docs/READING-NOTES.md` | Pages and drawings we read with doubt |
| `docs/KERNEL-DESIGN.md` | The hardware facts the kernel relies on, page by page, and its design |

## Known gaps

- Timing is ours, apart from the foreground's own clock counts.
- Which end of a 64-bit word holds the first 16-bit parcel is not printed on any page we read.
  Both orders are supported (`--low-parcel-first`).
- No disk, network or console hardware beyond a stand-in, and no memory errors.
- Divide and square root use tables we computed. Cray's were in a file called `ratable`, which we do not hold,
  so the last digits may differ from a real machine's.

## How you can help

If you hold genuine CRAY-2 software, **facts are what we need, not files.** For example: which parcel
comes first in a word, whether kernel code decodes sensibly with these tables, or how large
`fpsys` (Cray's own foreground program) is. **Please do not send or post Cray code**, here or in an issue:
WATERFALL is kept free of it.

## Sources

- HR-2000, *CRAY-2 Computer System Functional Description*, May 1985, and the June 1989 edition HR-0200-0D
- SR-2000-0, *CRAY-2 Description*, December 1982 (an earlier design than the machine that was built)
- CRAY-2 engineering pages scanned in [jtlien/cray2](https://github.com/jtlien/cray2), `doc/`. They carry drawing
  numbers but do not say who issued them
- SP-2023, *UNICOS Internal Reference Manual for CRAY-2*, 5.0: for a few facts about the hardware only

The scans are not copied here.

## Licence

MIT (`LICENSE`) for our own work. The instruction and function tables give facts read from the pages
above, and we claim no rights over those. `waterfall/c/*.wfi` contain run-time routines from the
Amsterdam Compiler Kit: see `LICENSE-ACK.txt`.

A separate project, [inversemarcus/cray2sim](https://github.com/inversemarcus/cray2sim), emulates the background
processors with a timing model. None of its code is here; its assembler built the two C examples.
CRAY-2 and UNICOS are names of Cray Research products. This project has no connection with Cray or HPE.
