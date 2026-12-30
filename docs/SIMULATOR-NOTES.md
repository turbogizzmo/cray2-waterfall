# Notes on the simulator and WATERFALL: what is Cray's, what is ours, what is assumed

Working notes from 24 to 26 December 2026. File names are relative to the top of the repository.

**What this is.** A small original monitor, kernel, command interpreter and nineteen other programs (two of them in C), written
in 2026 in the CRAY-2's two machine languages, running on a functional simulator of a CRAY-2
that we wrote from Cray documents.

**What this is not.**
- It is **not Cray Research software.** It is not UNICOS, not a reconstruction of UNICOS, and not
  a reconstruction of Cray's foreground program `fpsys`. No Cray code was copied; we hold none.
- It is **not proof of how a real CRAY-2 behaves.** No genuine CRAY-2 program is held, so the
  simulator has never run one. It follows our reading of the documents listed below.
- The name WATERFALL is ours, chosen so that nobody takes it for a Cray product.

Anything shown from this repository should carry that label.

## Verified today, and not

**Runs and is checked by a repeatable test (`./run_tests.sh`, about two minutes):**
- The foreground monitor, kernel and programs assemble, are loaded and run end to end on
  `cray2.py`, and the console output is byte for byte the saved `transcripts/demo-transcript.txt`, under both
  parcel orders. **What this proves:** our assembler, our simulator and our software agree with
  each other, and keep doing so. **What it does not prove:** that any of the three matches a real
  CRAY-2. The transcript was produced by the same code it is compared with.
- The foreground instruction table covers all 256 codes (74 rows) and was checked against the page
  images in a second review. This checks the transcription of the three pages, nothing else.
- (Checked before publication; needs a separate gate-level model of ours, not in this repository.) The background simulator gives that model's recorded register values on its 28 test
  programs. Both models come from HR-2000, and partly from the same reader, so this is agreement
  between two readings, not an independent confirmation.
- (Checked before publication; the listing is not in this repository.) 107 instruction rows (scalar, vector and floating point) assemble to the octal printed in the
  BGINST listing. The listing's authorship is not established.
- The vector and floating-point instructions (added 25 Dec 2026) give the values worked by hand
  from HR-2000's rules in 143 cases (`test_vecfp.py`). **What this proves:** the simulator does
  what our reading of the manual says. **What it does not prove:** that the reading is right. Only
  a few of the cases are values a Cray page prints (+1, -1 and zero in floating point, HR-2000
  p. 2-12; one CAL constant, SR-2003 p. 181; the special-case exponents 60000 to 60004). No
  in-range sum, product, quotient or root of a real CRAY-2 is held to compare with.
- DOT, a demonstration program using vectors and floating point, runs on the kernel and gives
  the saved `transcripts/dot-transcript.txt` under both parcel orders.
- **Processes (stage 2 of `KERNEL-DESIGN.md`, 25 Dec; `test_stage2.py`, 13 checks under both
  parcel orders).** Each program is a separate image, copied into a field and run under its own
  base and limit. Three programs stray in three ways (read outside, jump outside, read outside
  after switching off their own range test); each is stopped having executed nothing more, the
  kernel names the reason, and the program run next runs to its end. While a program runs no
  word outside its field changes, apart from the block where the monitor stores its P and
  status. A program reads from the console, and a write from an address outside the caller's
  field is refused. **What this proves:** kernel, monitor and simulator do this together. **What
  it does not prove:** that a real CRAY-2 stops a straying program at once. That rests on the
  drawing read with doubt in `READING-NOTES.md` part B item 2. If the other reading is right,
  the read still gives zero and the write is still dropped (HR-2000 p. 2-5), the error flag is
  still set, and the kernel finds it at the program's next exit.
- **Several processes (stage 3 of `KERNEL-DESIGN.md`, 25 Dec; `test_stage3.py`, 15 checks under
  both parcel orders).** Up to sixteen processes take turns on the one processor: at the calls
  yield, wait and end, and when the foreground monitor's clock check stops the running one with
  function 13. A program starts another with spawn and collects its status with wait. The test
  compares, from outside the programs, each process's A and S registers, all eight V registers,
  VL, VM and local memory words 0-377 at every return to it with what they were when it was
  taken off: 50 returns, 10 of them after function 13. One process makes no system call until
  it has finished, so only the clock takes it off. A process that writes local memory above
  word 377 is removed, and the next program finds local memory zero. The monitor never
  interrupts the kernel. Removing any one part of the save or restore (tried: a vector store, a
  vector load, VL, VM, the local-memory restore, the allowance check, the clearing) makes the
  test fail. **What this proves:** kernel, monitor and simulator do this together. **What it
  does not prove:** that a real CRAY-2 stopped by function 13 is left between two instructions
  with P at the next one. The simulator carries out each instruction, a vector instruction
  included, as one step; what the hardware does to an instruction in flight is not printed
  (`KERNEL-DESIGN.md` Q4, `READING-NOTES.md` part B item 1). The length of a time slice,
  4096 clock periods, is ours, as is all timing.
- **Two processors and one lock (stage 4, 25 Dec; `test_stage4.py`, 22 checks under both parcel
  orders).** After the operator command DUAL, background processor B (on channel 1) shares the
  work. Both processors run the same kernel on the same tables; semaphore flag 0 is its lock,
  taken with instruction 004 before anything is stored and released with 007 as the last
  instruction before the kernel is left (HR-2000 pp. 3-7 to 3-9). Three parts:
  (A) the four semaphore instructions alone, and a counter two processors each increment 500
  times: 1000 when guarded, 500 when not, and 500 when guarded with different semaphore
  pointers; (B) WATERFALL on two processors: 975 system calls made and 975 counted by the
  kernel in one shared word, the two processors never both inside the kernel, programs running
  on both at once, a program's own 007 never touching the kernel's flag, and 975 returns to a
  process compared (registers, vectors, local memory), 18 of them on the other processor;
  (C) the same session with the two 004 instructions replaced by jumps: both processors are
  inside the kernel together and the session never reaches HALT. **What this proves:** the
  kernel's use of the flag works in a simulator where test-and-set is one step. **What it does
  not prove:** anything about timing on a real machine. HR-2000 p. 3-9 says the instruction
  after 007 waits until the common-memory buffers are clear; the simulator has no buffers, so
  that is not exercised. In part C the failure is a hang, not a tidy wrong count: with no lock
  the two processors overwrite each other's saved registers.
- **A file store (stage 5, 25 Dec; `test_stage5.py`, 13 checks under both parcel orders).** It is
  memory-resident: sixteen files of at most 256 words each, in words of common memory that only
  the kernel can reach. **It is not a disk, it uses and imitates no disk protocol, and nothing
  in it survives a deadstart**; the FILE command prints that above its list. Calls: open (10
  octal, by a one-word name; makes the file if there is none), close (11), fread (12), fwrite
  (13). SCRIBE writes six words to the file NOTES and ends; READER, a different program in a
  different process, opens it by name and prints the same text; a handle that is not the
  caller's and an address outside its field are refused. The test also looks in the store
  itself, and checks that no program changed the store or its tables except through the kernel.
- **The command interpreter is a user program (stage 6, 25 Dec; `test_stage6.py`, 16 checks
  under both parcel orders).** The kernel has no command loop any more. At the start it runs
  the image named SHELL as process 1; SHELL reads the console, starts programs, and lists
  images and files through system calls, in user mode inside its own field. When no process is
  left the kernel stops the machine. The test checks that the kernel holds no command words,
  that every console read is SHELL's own call, that each command works, and that SHELL is an
  ordinary image: RUNH starts a second SHELL inside the first. Three calls were added so that
  a program can do what the kernel's loop did: 14 (octal) image, 15 file, 16 processors.
  PROBE checks what they refuse. The lines `KERNEL: program ended.` of earlier stages are now
  `SHELL: program ended.`, because the kernel no longer reports on a child: its parent does.
- **Two C programs (stage 6; the same test).** PRIMES prints the 25 primes below 100; CFILE
  writes twelve squares to a file, reads them back and prints their sum, 506. Both give the
  right output under both parcel orders. **No Cray compiler is involved**: the C is compiled by
  ACK (a present-day compiler) for the X-MP, translated to CRAY-2 instructions by
  `xmp2c2.py` (github.com/turbogizzmo/cray-doom-port, `cray2/tools`), and assembled by cray2sim's assembler. The built
  images are here; the build script is not. **Integer C only:** floating-point division
  in C gives wrong answers on this simulator (6.0/3.0 one unit below 2.0), so it is not used.
  See [`waterfall/c/README.md`](../waterfall/c/README.md).
- **A cross-check that came with it (not in `run_tests.sh`: it takes nine minutes).** The two C
  tests from our earlier work with cray2sim, built for that simulator, were run unchanged on `cray2.py`.
  `c1test`: 12 of 12 correct after 46,015,653 instructions. `c2test`: the 13 integer results
  correct, the 6 that depend on floating-point division wrong. Two simulators written
  separately from the same manual agree on the integer instructions; neither is a CRAY-2.
- **The saved transcripts were regenerated on 25 Dec for stage 2 and again for stages 3 to 6**, because
  the kernel and monitor changed: the lines the programs print are the same as before; LIST and
  HELP are longer, and the image size, word count and instruction counts at the foot differ.
  DOT's source changed only in how it makes its calls. `transcripts/stage3-transcript.txt` to `transcripts/stage6-transcript.txt` are new.
- Field protection (`test_protect.py`, 9 cases under both parcel orders): a read or write outside
  base and limit gives zero or is dropped and stops the program; so does a jump outside, and the
  code lying there is not executed; a program that clears its own range-test bit is still stopped.
  **What this proves:** the simulator does what our reading of the pages says. Two of the cases
  rest on readings marked as in doubt or unsettled, and say so in the test.

**Rests only on our reading of the pages; no test can check it here:**
- The whole foreground side: instruction encodings beyond the code numbers (operand byte order,
  field packing), the console protocol as modelled, the channel timing, how the port boards
  answer. One reader, one implementation, no genuine foreground program to run.
- The 17 assumptions under "Open points", and the floating-point inferences listed after them.
- **Divide and square root.** Cray's reciprocal and square-root approximation tables were data
  loaded at boot (the console file `ratable`), which we do not hold. The tables here are computed
  by us from the manual's formulas. So every in-range result of 132, 133, 166 and 167, and the
  last places of every quotient and root, are **our reconstruction, not Cray's values**.
- That the scans are Cray's: they carry CRAY-2 drawing numbers but do not print an issuer.

**Not built at all:** processors B to D in use, disk, any filesystem, timesharing, memory errors,
the gate-level cross-check, anything on a real machine. Of the vector instructions, only their
results are built: the streaming of elements one per clock period, the reservation of registers
and functional units, vector timing and the gather instruction's memory pacing (HR-2000 2.2.3,
2.4, 4.4) are not. The reciprocal and square-root approximations of an unnormalised operand stop
the simulator: no page says what the table returns.

**Ours, not reconstruction:** every line of WATERFALL and the console stand-in. They are new
programs, not guesses at what Cray wrote.

## What runs

```
./run_demo.py                  # the session below
./run_demo.py --events RUN1 HALT   # the hardware event log, each line citing its Cray page
./run_demo.py RUN4 RUN5 RUN6 Cray RUN7 HALT   # four more images; ECHO reads "Cray"
./run_demo.py RUN8 RUN9 HALT   # PAIR (two processes taking turns) and HOG (the saved stage 3 session)
./run_demo.py DUAL RUNC RUNE SOLO HALT   # DUO and TRIO on two processors (the saved stage 4 session)
./run_demo.py FILE RUNG RUNF FILE RUNG HALT   # the file store: READER, SCRIBE, READER (the saved stage 5 session)
./run_demo.py LIST RUNH HALT RUNJ RUNK FILE HALT   # a SHELL inside the SHELL, then the two C programs (the saved stage 6 session)
./run_demo.py --slot 2=dot.bps RUN2 HALT   # DOT in place of image 2 (the saved DOT session)
./run_tests.sh                 # all checks
```

The console deadstarts the foreground processor with a 1233-byte program. That program loads 4363
words into common memory through the common-memory port, starts background processor A on the
kernel, and then serves it. The kernel runs SHELL, the command interpreter, as its first process. The saved session ([`transcripts/demo-transcript.txt`](../transcripts/demo-transcript.txt)):

```
WATERFALL foreground monitor: memory loaded, starting CPU A

WATERFALL kernel on CRAY-2 background processor A
Original software for this exhibit. Not Cray Research software.
SHELL: the command interpreter, an ordinary program. Type HELP.

> RUN2
1 01
2 04
...
9 81

SHELL: program ended.

> RUN3

FENCE: now reading common memory word 7777777 (octal),
which is not mine...

KERNEL: memory range error. The program reached outside its field
and the processor stopped it. Program removed.

SHELL: that program did not end by itself.
```

The whole session (HELP, LIST, three programs, TIME, HALT) takes 886,319 simulated clock periods:
164,931 foreground instructions and 74,075 background instructions (more than half of it is loading
the two C images at deadstart). (Before stage 2: 89,017,
16,580 and 2,864. The kernel now copies each image into its field, keeps a frame for it and
prints a longer list, and the monitor checks its clock on every poll.)

## How a CRAY-2 starts and runs a program, as the pages print it

Most steps below are carried out by the simulator and by WATERFALL, and are printed on the CRAY-2
engineering page cited. This is the part of the demo that is history. Two steps are the exception
and are marked OURS in the code: the per-byte deadstart handshake and the console byte transfer
are described on the pages but are NOT modelled here (the image is copied straight in), and the
channel loop is a direct call rather than parcels circulating.

| Step | Source |
|---|---|
| The console sends a deadstart signal, then the foreground's program a byte at a time; the foreground echoes each byte and the console compares it | `fg_inst_set` p. 8 (C0001S0152) |
| Deadstart loads the foreground's 32K × 8 instruction memory, clears the channels and clocks and stops the background processor | `fg_inst_set` p. 7 |
| The foreground has two 32-bit registers, A and B, 4K words of local memory, a real-time clock, and one-byte instruction codes 000-377 | `fg_inst_set` pp. 4-6, 12, 14 |
| The foreground reaches everything else by sending a function (four parcels: A is the function word, B the data word) round a channel loop; the node answers with two parcels | `fg_inst_set` pp. 16-17; `ea_backroundport` p. 2 |
| It writes a word into common memory with functions 32, 33 (load the access register) and 27 (write) | `eb_cmport` p. 4 (C0001C0408) |
| It starts a background processor with function 10, "Load P,S,B,L": the common-memory port sends four words, which are the program address, status, base address and limit address | `ea_backroundport` pp. 2-4 (C0001C0403, C0006S0504) |
| A background program cannot do input or output. It stops itself with an exit instruction, which sets the exit and idle flags and a 6-bit parameter in the status register | HR-2000 p. 3-4 |
| The foreground polls the loop with a general call; a node wanting service answers with the interrupt address it was given, and the foreground branches to it | `fg_inst_set` p. 18 |
| The foreground reads the status (function 15), saves P and S (function 11), restarts (function 12) or loads another program (function 10) | `ea_backroundport` pp. 2-3 |
| Every memory reference of a background program is relative to its base address and tested against base and limit; outside them a read gives zero, a write is dropped, and a range error is flagged | HR-2000 pp. 2-4, 2-5 |
| Status register bits: system mode 2^23, enable range test 2^22, idle 2^20, interrupt on exit 2^19, exit flag 2^13, range error 2^10, exit parameter 2^5-2^0 | `ea_backroundport` p. 7 (C0006S0503) |

**The exchange packet.** Function 10's page settles something our earlier work had to infer. We had
assumed "4 words each, in the order P, S, BA, LA" for a CRAY-2 exchange
packet because SP-2023 leaves the layout to the missing SP-2020. `ea_backroundport` p. 4 prints
it: 16 parcels, four 64-bit words, P in the low 32 bits of the first, the status in the low 24
bits of the second with the high-water mark in bits 2^43-2^32, then B, then L. Function 11 stores
only the first two.

## What is Cray's and what is ours

| Part | Status |
|---|---|
| Foreground instruction codes, mnemonics, operand widths, reserved clocks | **CRAY-2 engineering pages** (no issuer printed), transcribed once; checked against the page images in the review (see below) |
| Background instruction forms and meanings (scalar and vector) | **HR-2000**, section 3 and Appendix A; the vector and floating-point codes with their pages are in [`bp-vector-fp-instructions.tsv`](../bp-vector-fp-instructions.tsv) |
| Floating-point format, range errors, the product's truncation and rounding constant, the special cases | **HR-2000** 2.5.2 (pp. 2-11 to 2-20), checked against the 1989 edition HR-0200-0D |
| The adder's steps (49-bit window, round bit), the constant used by fix | **SR-2000-0** (December 1982), PDF pp. 33-35. A description of the 1982 design, whose instruction numbers differ from HR-2000's: it may not be the machine as built |
| Reciprocal and square-root approximation table values | **Ours.** Reconstructed from the formulas on HR-2000 pp. 2-16 and 2-19; Cray's `ratable` is not held |
| Channel functions 10-17 and 20-33, responses, function 10/11 data, status bits | **CRAY-2 engineering pages** (no issuer printed), in [`port-functions.tsv`](../port-functions.tsv) |
| The simulator (`cray2.py`) | **Ours**, following the above; assumptions listed under "Open points" |
| The assemblers (`fpasm.py`, `bpasm.py`) | **Ours.** `bpasm` uses HR-2000's symbolic notation but is not CAL. The foreground source syntax is ours (Cray's was in SP-2020) |
| WATERFALL monitor, kernel, programs (`waterfall/`) | **Ours, entirely**: every address, table, call number, exit parameter and message |
| The console (`run_demo.py`) | **A stand-in of ours.** It performs the documented deadstart and word transfers; the ENQ/EOT convention is ours |

WATERFALL does not use UNICOS's `devblock` or `fcpublk` tables or its call numbers. The only idea
it shares with UNICOS is the one the hardware forces: a program enters the system by exiting.

## The transcription (milestone 0)

- [`fp-instruction-set.tsv`](../fp-instruction-set.tsv): my reading of `fg_inst_set` pages 4-6
  from the page images. 74 rows covering all 256 codes.
- The table was checked against the page images in a second review.
- Typist's spelling is kept ("Banch if console not ready"). 022/023 both print LA32 and 032/033
  both print LB32. 042, 043, 063 and 073 print no mnemonic, only "Pass".
- Typed side notes: "4-branch fall through", "9-branch performed"; "Note: For a left shift use a 2
  complement value for the shift count."
- Handwritten on the pages (not used): "Set Channel Busy" beside 050-057; "Last in loop has
  highest priority" beside 054-056; hex workings on page 6.

**Provenance of the pages.** They are in the repository github.com/jtlien/cray2 (commit a371b39). They are typed
write-ups with drawing numbers (C0001C0125-0127, C0001S0150-0154, C0001C0401-0408,
C0006S0503-0504) and diagrams titled "CRAY-2 KB MODULE DIAGRAM", "CRAY-2 INPUT/OUTPUT OVERVIEW"
and "CRAY-2 DEADSTART DISTRIBUTION"; the last says "This deadstart fanout configuration is for
CRAY-2 S/N 2001". None of the pages I read prints the words "Cray Research". They are consistent
with internal CRAY-2 engineering or training material, and where they overlap HR-2000 (the exit
instruction entering jk into the Background Port Status register) they agree. Who issued them
is not printed, so a caption should say "CRAY-2 engineering pages", not "manual".

SHA-256 (first 16 digits) of the pages relied on: `fg_inst_set` PAGE4 f3239a8022d14e6f, PAGE5
0a33455656e50933, PAGE6 b468c035555a3c06; `ea_backroundport` PAGE2 e0372ed522d9fc0f, PAGE3
7f6f0eaba7bb4a49, PAGE4 9a83d1e311417c53, PAGE7 6eadf0bf6d72e8b5; `eb_cmport` PAGE4
bedfc41f9c8f95cf, PAGE5 ba31cb729204e61c.

## Checks

| Check | Result | What it shows, and does not |
|---|---|---|
| The instruction table | 74 rows; 256 of 256 codes covered; checked against the page images | The transcription is sound |
| The 28 programs of the gate-level model (a separate gate-level model of ours, not in this repository) run on `cray2.Background` | 28 agree, 0 differ (`syscall` left out: it needs that bench's own stand-in) | The two models are consistent. Both rest on HR-2000, so this is not proof against a real machine. The check stops when the expected registers are reached or the program exits |
| `bpasm` (listing not in this repository) against the printed BGINST listing | 107 rows give the printed octal; 6 differ for stated reasons; 12 rows use forms `bpasm` does not accept | The encodings match an old printed listing whose authorship is not established |
| The demo under both parcel orders | Identical output | The demo does not depend on the unsettled parcel order |
| `test_vecfp.py`: vector and floating-point instructions | 143 of 143 hand-worked cases | The simulator follows our reading of HR-2000. Edge cases covered: zero, exponents 20000, 57777 and 60000, vector length 0 (64 elements) and short, mask all ones, all zeros and mixed |
| The same file: the gate-level model's nine recorded floating-point results (operands 0 and 60047ffbffffffff) | 2 agree, 7 differ | See "Agreement with the gate-level model" below. The differences are left as findings |
| The same file: accuracy of our reconstructed tables over 3,000 operands | 132 and 133 alone: 24 bits; the divide and square-root sequences: 46 bits | Our tables reach the accuracy the manual states for Cray's ("half-precision"; "46 bits of coefficient accuracy", HR-2000 p. 2-17). It says nothing about whether the digits equal Cray's |

The six stated differences from the listing: it uses long forms for `A5 -1` and `S5 -1` where
HR-2000's rule (pp. 3-16, 3-27) gives the shortest; it prints 045 with the register in the
i field where HR-2000's form is 045xxk; it puts the operand of 166 and 167 in the j field where
HR-2000 prints 166ixk and 167ixk (p. 3-79, both editions); and one row's source (`V5*IV7`) does
not match its own octal. `bpasm` follows HR-2000.

### Agreement with the gate-level model

The gate-level model's 29 recorded test programs (not in this repository) do not exercise a vector or floating-point instruction: every one reached its
recorded register values before these instructions existed here, when executing one stopped the
simulator. So the logs say nothing about the new work.

That model's own notes does record nine floating-point results, one instruction each, on BGINST's
operands S6 = 0 and S7 = 60047ffbffffffff (exponent already overflowed). `test_vecfp.py` prints
the comparison:

| Instruction | Here | Gate-level model | |
|---|---|---|---|
| 120 `S6+FS7` | 6000fff7fffffffe | 6000fff7fffffffe | agree |
| 121 `S6-FS7` | e000fff7fffffffe | 6000fff7fffffffe | **differ** in the sign. HR-2000 does not give the sign of a forced result; here the subtrahend's sign is toggled and kept |
| 122 `FIX,S7` | 0 | 0 | agree |
| 123 `FLT,S7` | 402ffff7fffffffe | 0 | **differ**. Here follows HR-2000 p. 2-14 ("bits above 48 bits are discarded"), as that model's notes also computes |
| 124, 126, 127 | exponent 60001 | 3fff000000000000 | **differ**. Here follows HR-2000 p. 2-16 (overflow operand forces 60001) |
| 132 of 0 | exponent 60002 | 3fff000000000000 | **differ**. HR-2000 p. 2-16 |
| 133 of 0 | exponent 60004 | 3fff000000000000 | **differ**. HR-2000 p. 2-19 |

That model's own notes already lists 123, 124 and 132 as its own disagreements with HR-2000, and
its approximation table is empty. The one new item is the sign of 121. Nothing here was changed
to match or to differ. One choice was made knowing the gate-level value: where HR-2000 does not
say what coefficient goes with a forced exponent, the simulator delivers the coefficient the add
sequence computes, which is what the gate-level model shows for 120.

## Open points: what the simulator assumes

Each of these is marked OURS in the code. None is printed on a page we hold.

**Foreground processor**
1. Multi-byte operands follow the instruction byte high-order byte first.
2. `data_4` and `data_5` are the low bits of the instruction byte; `data_12` is its low 4 bits
   followed by one byte. (The code ranges 100-137, 200-217 and so on leave no other room for the
   4- and 5-bit fields; the split of `data_12` is the assumption.)
3. LUA and LLA clear the other half of A (likewise LUB, LLB). Corrected 29 Dec 2026: earlier
   versions kept it, as a guess. The KA module's logic equations gate nothing into the other
   16 bits for instructions 020, 021, 030 and 031, and the KC module enters all 32 bits at once.
   No longer an assumption.
3a. Instruction 002 jumps when output to the console is done (full flag clear); 003 jumps when
   console input is ready (full flag set). Corrected 29 Dec 2026: earlier versions had the
   opposite, from reading the drawing's "console ready" as "flag set". Cray's own CRAY-2
   foreground software uses 002 and 003 in this sense (that software is not in this
   repository), and the CRAY-3 hardware manual (3202, Feb 1994) describes its 002 and 003 the
   same way. One reconstructed KA logic equation has the opposite sense; we take the software
   that ran on the machines as decisive.
4. Shift right fills with zeros. For SL the count field holds 32 minus the count; a field of 0
   shifts by 32 and clears B (corrected 29 Dec 2026; earlier versions left B unchanged).
5. Execution begins at instruction address 0 after deadstart.
6. JP takes zero as positive.
7. The high 7 bits of parcel 0 select the node and function. This fits every printed function
   word (010000-017000 for EA, 020000-033000 for EB, 1DDxxx for the disks) but is not stated.

**Channel and nodes**
8. All timing: 8 clock periods for a response, 4 per console byte, 2 per background instruction.
   Only the foreground's reserved clocks are Cray's.
9. A node's interrupt request is dropped once a call sequence has answered it.
10. Function 12 "Restart" resumes at the current P, which after an exit is the next parcel. The
    gate-level model shows P one past the exit, which supports this.
    Cray's foreground program restarts without entering a new P, which agrees. *Not settled:*
    Cray's own simulator (1988) lets a restart take effect only when the exit flag (2^13) is
    clear, and Cray's program clears the flags in the status before it restarts. This model
    restarts whatever the flag, and our monitor does not clear it first.
11. "Halt" on a range error, when enabled by status bit 2^22, means the processor goes idle.
    Since 25 Dec a range error with its interrupt bit 2^16 set also makes the processor idle,
    following the drawings on `ea_backroundport` pp. 12-13; one term of that drawing is read with
    doubt (`READING-NOTES.md` part B item 2). An instruction fetch outside the field is now tested
    like a data reference (SR-2000-0 p. 40; HR-2000 p. 2-4) and reads zero, which is the error
    exit. What the real instruction buffer does when it reads ahead past the limit is not printed;
    here only the instruction parcel itself raises the error.
12. The system mode flag is stored and reported only. Its effect on the hardware is not known.
    Cray's software uses it the same way: the foreground program reads it to tell a kernel
    exit from a user exit.
13. Memory errors, refresh, the EB status and error-address registers, and the disk, low-speed
    and high-speed nodes are not modelled.

**Background processor**
14. Parcel order within a word. HR-2000 p. 3-2 says parcels are packed four per word and that the
    high-order parcel of a constant comes first; the text we could read does not say which end
    holds parcel 0. Default here: parcel 0 in the high-order 16 bits. The gate-level bench uses
    the other order. Both are supported and the demo gives the same output with either.
    *Confirmed for the default (29 Dec 2026):* the low-memory dump printed in SP-2023 (UNICOS
    Internal Reference Manual for CRAY-2, 5.0, p. 41) shows word 0, which holds one exit 07
    instruction, as `0000070000000000000000`. Cray's simulator reads parcels the same way.
15. The program address is relative to the base address, as data addresses are (HR-2000 2.1.4
    says "all memory addresses contained in the object program code").
    *Confirmed:* Cray's simulator adds the base address to P for every fetch and tests the
    absolute address against the limit address, as this model does.
16. **Not modelled:** the instruction buffer and issue timing, local-memory parity, and for vector
    instructions everything but the result (see "Vector and floating point" below). Every vector
    instruction takes the same simulated time as any other. A parcel that is not in HR-2000's
    table stops the simulator with a message.
17. Only processor A is exercised. Four are built, and semaphores are coded from HR-2000 2.1.3,
    but nothing tests them.

## Vector and floating point (added 25 Dec 2026)

All 59 rows of [`bp-vector-fp-instructions.tsv`](../bp-vector-fp-instructions.tsv) are implemented:
masks 030-033, vector memory 070-075, scalar floating point 120-127 and 132-133, the passes
134-137, and every vector code 140-177. The arithmetic is in `cray2fp.py`, in integers only:
the host's floating point is never used. Reading notes are in
[`READING-NOTES.md`](READING-NOTES.md): nothing was left unreadable.

**Printed by Cray and followed as printed** (page beside each rule in the code):
- the format: sign, 15-bit exponent biased by 40000 octal, 48-bit signed-magnitude fraction;
  exponents 60000 and up are overflow, below 20000 underflow (HR-2000 pp. 2-12, 2-13);
- the forced "signature" exponents 60000 (add), 60001 (multiply), 60002 (reciprocal), 60004
  (square root), and that the error reaches the status register only when enabled (p. 2-13);
- the product: 48-by-48 bit matrix cut off below 2^-56, the constant 01101001 added at 2^-49 to
  2^-56, a one-place correction, and the four special cases (pp. 2-14 to 2-16, fig. 2-3);
- the adder: 49-bit window, a one in the 49th place of the larger operand, the smaller shifted
  down, complemented when the signs differ (SR-2000-0 pp. 33-34; HR-2000 p. 2-13 in one sentence);
- fix and flt through the adder with the constant exponent 40060; fix without the round bit
  (SR-2000-0 p. 35; HR-2000 p. 2-14);
- the formulas R = 2A - A*A*B and R = 3A/2 - A*A*A*B/2 and their special cases (pp. 2-16, 2-19);
- vector length 0 meaning 64, mask bit 2^63 for element 0, a destination that is also a source
  reading as zeros, the double shifts, compressed iota (pp. 2-6, 2-7, 3-70, 3-83).

**Inference (marked INFERENCE in the code; no page states it):**
1. The adder's round position is dropped before the normalising left shift. Consequence: a
   difference that cancels by one place loses its last bit (1 - 2^-48 gives 1 - 2^-47).
2. A sum whose exponent leaves the range is forced to 60000 with an error (above) or delivered
   as zero (below 20000).
3. fix drops the fraction of a negative number toward zero; flt negates a negative integer first.
4. The product's exponent is tested before the one-place correction, so a product whose exponent
   sum is exactly 60000 is an overflow even though the corrected exponent would be 57777.
5. With a forced exponent, add and multiply deliver the sign and coefficient they computed; the
   approximations and iterations deliver a zero coefficient.
6. 126 and 127 form 2 - p and (3 - p)/2 exactly from the truncated matrix and chop to 48 bits.
   Figures 2-4 and 2-5 print a constant for each but not how it is combined, so it is not used.
7. The approximation tables: A held to 13 bits, chosen to make the worst error over its interval
   least; the reciprocal indexed by the 12 high-order coefficient bits (printed), the square
   root by the exponent's low bit and the next 11 coefficient bits (ours); R formed exactly and
   chopped. **These tables are our reconstruction.** Measured over 3,000 operands they give 24
   correct bits from the approximation alone and 46 after the manual's divide sequence (HR-2000
   p. 2-17) or square-root sequence (HR-0200-0D p. 2-19), which is the accuracy the manual states.
8. Compressed iota keeps its running sum to 32 bits and ignores VL (the page does not name VL).
9. A floating-point error, when enabled, makes the processor idle, as a memory range error does.
10. A square-root error (p. 2-19, printed without "if enabled") is subject to the same enable.

## WATERFALL (all ours)

- **`waterfall/monitor.fps`**, the foreground monitor, 1233 bytes. Its service code is written out twice, once for each of
  two channels (processor A on channel 0, B on channel 1), and it polls the two in turn. Loads memory from the console,
  starts the kernel, polls with general calls, and serves exits. Exit parameters from the
  kernel: 2 print the word at REQ, 3 run the program at UPKG, 4 read a console word, 5 stop.
  A stop of a user program (exit or error) makes it save P and S, write 1 in the word WHY and
  load the kernel. It does not look at a program's exit parameter. **Time slices:** a background
  processor has no timer and no clock interrupt (none is described; the interrupt request drawn
  on `ea_backroundport` p. 12 has no clock input), so while a user program runs the monitor
  reads its own real-time clock on every poll and, after 4096 clock periods, sends function 13
  (Interrupt), stores P and S and enters the kernel with WHY = 2. It never does so while the
  kernel runs.
- **`waterfall/kernel.bps`**, the kernel, 739 words. Keeps an image directory of
  thirty-two entries, a process table of sixteen and a context frame for each. The spawn
  call copies image n from the library into a free process's field, clears the rest of the
  field, and runs it with its base at the field and its limit at the field plus the image's size,
  a status with both range bits set and the system-mode mark clear. On every entry it copies the
  program's A and S registers (the hardware leaves them in place) into its frame and reads the
  saved status to see why the program stopped. Vector registers, VL, VM and local memory words
  0-377 belong to the processor, not the program: the kernel uses none of them itself, and moves
  them to and from the frames only when a different process is about to run. Local memory has
  no limit register, so the kernel reads the port's high-water mark, stored with the status, and
  removes a process that wrote above word 377. **The call number is the exit parameter:** `exit 1` write, `exit 2` end,
  `exit 3` time, `exit 4` read, `exit 5` spawn, `exit 6` wait, `exit 7` yield, and `exit` 10 to 13 (octal) for the file
  calls; arguments in S1 to S3; S0 comes back 0 or -1; `err` (exit 0)
  and unassigned numbers remove the program. Addresses passed to write and read are checked
  against the caller's field. Calls 14 to 16 (octal) give a program an image's name and description, a
  file's name and length, and the choice of one or two processors. It has no command loop: it
  starts the image named SHELL, and stops the machine when no process is left.
  **Not done:** while a program waits for the console, nothing else runs.
- **`hello.bps`, `squares.bps`, `fence.bps`** (images 1 to 3): each is loaded into a field of its
  own size, a multiple of 64 words. SQUARES uses
  the 32-bit address multiply (022), the only integer multiply the machine has (CUG 1986,
  Bailey), and shows the registers surviving a call. FENCE reads outside its field and is stopped.
- **`jumper.bps`, `unfence.bps`, `echo.bps`** (images 4 to 6, 25 Dec): JUMPER jumps outside its
  field; UNFENCE clears its own range-test bit with instruction 035 and then reads outside; ECHO
  reads four characters from the console, writes them back, and shows the kernel refusing a
  write from outside its field.
- **`pair.bps`, `hog.bps`, `spin.bps`, `ping.bps`** (images 8 to 11, 25 Dec): PAIR spawns SPIN and
  PING and waits for both. Each of those keeps a pattern made from its own start time in four S
  and four A registers, all eight V registers, VM, VL and four local-memory words, and compares
  them with copies in its field: SPIN forty times without a system call, PING five times with a
  yield after each. HOG writes local memory word 1000 (octal) and is removed.
- **`dot.bps`** (25 Dec 2026): makes 1 to 8 as a vector with compressed iota, converts to floating
  point, squares all eight with one vector floating multiply, converts back, keeps both in Local
  Memory, adds the floating squares (their dot product, 204) and prints the nine numbers. It is
  image 7; `run_demo.py --slot 2=dot.bps` puts it in the directory as image 2 instead, which is
  how the saved session was made. Saved session: [`transcripts/dot-transcript.txt`](../transcripts/dot-transcript.txt). The arithmetic
  it shows is exact in any reading of the manual (small integers); it does not use the
  reconstructed tables.
- **`duo.bps`, `tally.bps`, `trio.bps`** (images 12 to 14, 25 Dec): DUO spawns two TALLYs, which
  make 300 system calls each. TRIO spawns two PINGs and a SPIN, then one TALLY, and keeps a
  value of its own in a vector register and local memory across its waits.
- **`scribe.bps`, `reader.bps`** (images 15 and 16, 25 Dec): the file store's writer and reader.
- **`shell.bps`** (image 17, 25 Dec), the command interpreter, 255 words: HELP, LIST, RUN1-9 and
  RUNA-W (images 10-32), TIME, FILE, DUAL, SOLO, HALT. The commands are ours and imitate no Cray
  or UNICOS command interpreter. **`probe.bps`** (image 18) checks calls 14 to 16.
- **`c/`** (images 19 and 20, 25 Dec): PRIMES and CFILE, in C, with their start-up, the build
  script and the built images. Not compiled by a Cray compiler: see `waterfall/c/README.md`.
- Fixed common-memory addresses (octal): a block of 20 words for each processor (A at 100, B at 120):
  kernel package 0, user package 4, request word 10, WHY 11; process table 200, image directory 400, kernel 1000, context frames 10000 (2000
  apart), file store 50000, image library 60000, process fields 100000 (10000 apart). `KERNEL-DESIGN.md` 4.2.

A quirk met on the way: the CRAY-2 has no instruction to copy one A register to another
(HR-2000 Appendix A.6). SQUARES adds a register holding zero.

## Not done

- The foreground side has not been compared with a gate-level model: we have not built one (KB, KC).
- Disk, a filesystem, more than one processor, timesharing, a compiler.
- A design for several programs, two processors and a memory-resident file store is in
  [`KERNEL-DESIGN.md`](KERNEL-DESIGN.md) (25 Dec). All six of its stages are built. Still not done from it: console input that does not hold up the
  other processes; local memory saved only up to the high-water mark; console read, spawn, wait
  and time for C programs; any C library. Its section 2 lists places
  where `cray2.py` did not follow the pages. The two that matter for protection (instruction
  fetch not range-tested; an error with its interrupt bit set not stopping the processor) were
  fixed the same day.
- The manuals HR-0200-0D and SR-2000-0 were compared with HR-2000 only for floating point
  (section 2.5.2 and SR-2000-0 pp. 30-41), not for the foreground pages used here. SR-2000-0's
  1982 foreground summary numbers its codes differently.

