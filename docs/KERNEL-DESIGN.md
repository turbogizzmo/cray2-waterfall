# WATERFALL kernel design: from a monitor to a small multi-program system

Written 25 Dec 2026. Stage 1 of the plan in section 6: design only. Nothing in `cray2.py`, the
assemblers or `waterfall/` was changed for this document.

WATERFALL is **original 2026 software, not Cray Research software, and not UNICOS.** This document
keeps two things apart throughout:

- **The hardware contract** (sections 1 to 3): what Cray's pages print about the CRAY-2, each fact
  with document and page. Nothing here is from memory.
- **Our design** (sections 4 to 6): every address, table, number and convention is ours and is
  marked OURS.

All addresses and bit masks are octal unless a number is called decimal. Bits are written 2^n.

## 0. Sources, and how each was read

| Short name | Document | How read for this design |
|---|---|---|
| HR | HR-2000 *CRAY-2 Computer System Functional Description*, May 1985 (160 PDF pages) | Text layer extracted with Ghostscript; printed pages 2-1 to 2-11, 3-1 to 3-9, 3-19 to 3-23, 3-46, 3-47, 5-1 to 5-6 read in full. Citations are printed page numbers |
| HR-chg | HR-2000-01 change package, revision C, 11-7-88 | Text layer; reissues pages 2-3/2-4 and 3-5/3-6 with the same wording on every point used here |
| HR89 | HR-0200-0D, June 1989 edition | Text layer; pages 2-1 to 2-4 and 2-11 compared with HR. Same wording on every point used here, except "two or four" processors and a larger instruction buffer |
| SR | SR-2000-0 *CRAY-2 Description*, December 1982 (47 PDF pages, unnumbered) | Text layer, read in full for pp. 3-17, 20-25, 37-47. **A pre-production description.** It differs from the machine of 1985 in several places (end of section 3). Citations are PDF page numbers |
| EA | `doc/ea_backroundport`, 15 scanned pages, jtlien/cray2 | **All 15 page images viewed** at 100 dpi; page 13 again at 300 dpi. Citations are the page number printed on the sheet, with the drawing number |
| BR | `doc/branches` page 21 (C0001C0467) "SEMAPHORE FLAGS" | Page image viewed |
| LM | `doc/wa_localmem` page 1 (C0001C0204) "LOCAL MEMORY" | Page image viewed |
| FG, EB | `doc/fg_inst_set`, `doc/eb_cmport` | **Not re-read today.** Facts are taken from `SIMULATOR-NOTES.md` and `port-functions.tsv`, which were read from the page images on 24 Dec |
| SP | SP-2023 *UNICOS Internal Reference Manual for CRAY-2*, 5.0, marked CRAY PROPRIETARY | Printed pages 70-74 and 81-82 read from the text layer. Used **only** for facts about what the hardware does. No structure, name, number or text is taken from it |

The scanned pages (EA, BR, LM, FG, EB) carry CRAY-2 drawing numbers but print no issuer; the
notes call them "CRAY-2 engineering pages" and so does this document.

SHA-256 (first 16 digits) of scans first relied on here: EA PAGE5 7f7e498aea78c38b, PAGE12
51bd1171ceebe60f, PAGE13 21473263f2ed12b0; `branches` PAGE21 6b64436454845314; `wa_localmem`
PAGE1 8bd768faae84575f; `da_dd29` PAGE22 5b66ddcce7c167c1.

## 1. The hardware contract

Column "cray2.py today": **yes** = modelled as the page says; **no** = not modelled;
**differs** = modelled, but not as the page says; **untested** = coded, never run by any test.

### 1.1 Registers of a background processor

| # | Fact | Page | cray2.py today |
|---|---|---|---|
| 1 | Four identical background processors (two or four from 1988) | HR 2-1; HR89 2-1 | yes (four built, only A run) |
| 2 | Program Address register P, 32 bits, a **parcel** address; loaded by the foreground "at the beginning of a computation period"; advances by 1 per parcel | HR 2-1 | yes |
| 3 | Eight 32-bit A registers | HR 2-5 | yes |
| 4 | Eight 64-bit S registers | HR 2-5 | yes |
| 5 | Eight V registers of 64 elements of 64 bits | HR 2-6 | no (vectors branch) |
| 6 | Vector Length register VL, 6 bits, values 0-63, zero means 64; read by 025, written by 036 | HR 2-7, 3-20 | yes (register only) |
| 7 | Vector Mask register VM, 64 bits, bit 2^63 is element 0; moved by 034 and 114 | HR 2-7 | yes (register only) |
| 8 | Base Address register BA and Limit Address register LA, 32 bits each, entered by the foreground "while the Background Processor is in idle mode" | HR 2-4 | yes |
| 9 | Real-time clock, 64 bits, counts clock periods, read by 115; the processors' clocks "are synchronized at deadstart" | HR 2-3 | yes (one counter for all) |
| 10 | Instruction buffer, eight fields of 16 words (16 or 32 from 1989) | HR 2-3; HR89 2-3 | no (no buffer; affects timing only) |
| 11 | Background Port Status register, 24 bits, in the port (EA module), "loaded by the foreground via the channel loop, modified by the background processor, and read back to the foreground" | EA p. 5 (C0001C0402) | yes |
| 12 | High Water Mark register, 12 bits, in the port (section 1.6) | EA p. 5 | yes for scalar writes |

There are **no** B, T, exchange-address or mode registers on a background processor. HR section 2
lists none, and the instruction set (HR Appendix A) has none to read or set them.

### 1.2 What an EXIT, an interrupt and a foreground load save and restore

| # | Fact | Page | cray2.py today |
|---|---|---|---|
| 13 | Instructions 000 and 001 "stop the current program sequence, place the Background Processor in idle mode, and set the Exit Mode and Idle Mode flags" in the status register; the 6-bit jk goes into the status register | HR 3-4; EA p. 8 note 3 | yes |
| 14 | `err` is 000x00, `exit` is 000x01, `exit exp` is 000xjk: the only difference between an error exit and a normal exit is the jk value | HR 3-4 | yes |
| 15 | Nothing is saved by the processor itself. There is no exchange sequence. The foreground saves with function 11 "Store P,S": two 64-bit words, P in bits 2^31-2^0 of the first; status in bits 2^23-2^0 and the High Water Mark in bits 2^43-2^32 of the second | EA p. 2 (C0001C0403), p. 4 (C0006S0504) | yes |
| 16 | The foreground loads with function 10 "Load P,S,B,L": four 64-bit words P, S (with High Water Mark), B, L, sent to the port by another node; execution starts when the last has arrived | EA p. 2, p. 4, p. 9 (A-2908), p. 10 (C0006S0501) | yes |
| 17 | Function 10 also sends a "deadstart" to the IA and IB modules (instruction fetch and issue), and to no other module. The console deadstart is drawn going to ten outputs, VL among them. "Deadstart from the foreground processor is a clearing signal for the background processor" | EA p. 14 (C0003C0601) notes 1-2, p. 15 (A-2907) | no (nothing to clear: no buffer) |
| 18 | Function 12 "Restart" enters P again from the processor's own P data and starts execution; its response comes "after the background clears the idle flag" | EA p. 3 (C0001C0406), p. 9, p. 11 (C0006S0502) | yes (OURS #10: resumes at current P) |
| 19 | Functions 14/15 read P and the status at once; 16/17 enter P and the status | EA p. 2, p. 3 | yes; 16 and 17 untested |
| 20 | In UNICOS's use of the same hardware, only P, S, BA and LA are moved by the foreground and "the kernel saves the user's registers"; a caller's arguments left in local memory are read by the kernel after the foreground has switched packages | SP pp. 72-73, steps 2, 4, 5, 6 | consistent: A, S, LM are left in place |

**Inference from 15, 16, 17 and 20:** the A, S and V registers, VL, VM and local memory hold
their values across an EXIT, a function 10 and a function 12. No page says "the registers are
preserved"; the pages say only what *is* moved (four words) and what *is* cleared (IA, IB), and SP
describes software that depends on the rest surviving. WATERFALL already relies on this for A and
S. It is marked inference wherever relied on.

### 1.3 Base and limit

| # | Fact | Page | cray2.py today |
|---|---|---|---|
| 21 | "All memory addresses contained in the object program code are relative to the base address"; every common-memory reference adds BA | HR 2-4 | yes |
| 22 | BA and LA are **word** addresses of common memory: the test is on "the resulting absolute Common Memory address" | HR 2-5 | yes |
| 23 | Error when the absolute address "is less than the base address or equal to, or greater than, the limit address". So the field is BA ≤ address < LA, and LA is an absolute address, not a length | HR 2-5 | yes |
| 24 | On error: "An error signal is sent to the status register"; "A read reference results in zero data"; "A write reference is aborted" | HR 2-5 | yes |
| 25 | The test covers instruction fetch as well as data: "Such a reference may be for either an operand or an instruction fetch" (1982). HR says "Each object program reference to Common Memory is checked" without naming fetch | SR p. 40 (bit 13); HR 2-4 | **differs**: `Background.parcel()` fetches with no test |
| 26 | Parcels are "packed four-per-word"; "addressed as if the Common Memory had four times as many locations"; on a fetch "the common memory address is formed ... by shifting the instruction parcel address down by two bit positions" | HR 3-2; SR p. 23 | yes |
| 27 | Local memory is **not** common memory; no page applies BA or LA to it | HR 2-10; LM p. 1 | yes (not bounded) |
| 28 | There is one BA and one LA: no separate code and data fields, no paging | HR 2-4 | yes |

### 1.4 Privilege, and the status register

**There is no privileged instruction.** HR section 3 and Appendix A describe every instruction as
available to any program, and no page says an instruction is refused in any mode. Protection
rests on three facts only: a program cannot reach common memory outside BA..LA (21-24); it has no
instruction that touches a channel, the port or another processor; and P, BA, LA and the status
register's pointer and enable fields are loaded by the foreground. Two status fields *can* be
changed by the program itself: bits 2^21 and 2^22 (instruction 035), and the semaphore flag.

Status register, bit by bit (EA p. 7, C0006S0503, read from the image):

| Bits | Printed name | Who changes it | cray2.py today |
|---|---|---|---|
| 2^43-2^32 | High Water Mark 2^11-2^0 (same word in functions 10 and 11, not part of the 24-bit register) | port; foreground by function 10 | yes |
| 2^31-2^24 | N/U | | |
| 2^23 | System Mode Flag | foreground | stored and reported only (OURS #12) |
| 2^22 | Enable common memory range test | foreground; program by 035xx0 / 035xx1 | **differs** (see 1.4.1) |
| 2^21 | Enable floating-point range test | foreground; program by 035xx2 / 035xx3 | bit only |
| 2^20 | Idle flag | processor; functions 10, 12, 13 | yes |
| 2^19 | Interrupt on exit | foreground | yes |
| 2^18 | Interrupt on local memory parity error | foreground | bit only |
| 2^17 | Interrupt on floating-point table error | foreground | bit only |
| 2^16 | Interrupt on common memory range error | foreground | **differs** (see 1.4.2) |
| 2^15 | Interrupt on floating-point range error | foreground | bit only |
| 2^14 | Semaphore flag | instructions 004-007 | yes |
| 2^13 | Exit flag | instructions 000, 001 | yes |
| 2^12 | Local memory parity error | hardware | no |
| 2^11 | Floating-point table error | hardware | no |
| 2^10 | Common memory range error | hardware | yes |
| 2^9 | Floating-point range error | hardware | no |
| 2^8-2^6 | Semaphore pointer | foreground | yes |
| 2^5-2^0 | Exit parameters | instructions 000, 001 | yes |

Instruction 035 "alters 2 status bits (bits 21 and 22)" and is named "Disable / Enable halt on
memory field range error" and "... on floating-point error" (HR 3-19).

#### 1.4.1 What bit 2^22 does: three printed wordings that do not agree

- EA p. 7 (undated, CRAY-2 engineering): "Enable common memory range **test**".
- HR 3-19 (1985): "Enable **halt** on memory field range error".
- SR pp. 40-41 (1982, 16-bit register): the enable bit "enables the **setting of an error status
  flag**"; the flag "is set when enabled".

`cray2.py` sets the range-error flag whether or not 2^22 is set, and makes the processor idle only
if 2^22 is set. That follows HR's word "halt" and not SR's wording. Which is right for the 1985
machine is **not settled by any page read**. HR 2-5 does not make the zero read and the aborted
write depend on the bit. WATERFALL avoids the question: every package it loads has 2^22 and 2^16
both set, under which all three wordings give the same result (flag set, processor stops,
foreground called). A program can clear 2^22 itself with 035xx0; see section 3, question Q2.

#### 1.4.2 What makes a background processor stop: the interrupt request (EA pp. 12-13)

EA p. 12 (A-2909, "EA MODULE INTERRUPT REQUEST SEQUENCE") draws the request sent from the port to
the processor's IB module as:

    INTERRUPT REQUEST = foreground function 13
                      OR (NOT idle) AND ( (FP range error 2^9  AND 2^15)
                                       OR (CM range error 2^10 AND 2^16)
                                       OR (FP table error 2^11 AND 2^17) )
                      OR (NOT idle) AND ( (LM parity error 2^12 AND 2^18)
                                       OR (exit flag 2^13      AND 2^19) )

EA p. 13 (A-2911, "IB MODULE INTERRUPT SEQUENCE") draws what the processor then does: "HOLD ISSUE
(hold until processor is restarted)", and, after ten clock-period stages and when common memory is
not busy, no fetch is requested or in progress and the port is quiet, "IDLE" to the port.
(The "NOT idle" term above is read from the label "NO IDLE"; the signal names leave its polarity
open, `READING-NOTES.md` part B item 2.)

So, as drawn: **an error flag whose interrupt bit is set stops the processor**, by the same path
as the foreground's function 13. `cray2.py` **differs**: an interrupt bit only raises the request
toward the foreground (`bp.irq`), and the processor goes idle only through bit 2^22. It differs
in a second way: the request is drawn as a level (flag AND enable), and `cray2.py` latches it and
drops it once a call sequence has answered (SIMULATOR-NOTES open point 9).

EA p. 5 gives the other half: "The interrupt register is sent back to the foreground during a
foreground call sequence if the port wants to interrupt", for the same five conditions. The
semaphore flag is not one of them.

### 1.5 Semaphores

| # | Fact | Page | cray2.py today |
|---|---|---|---|
| 29 | "Eight semaphore flags in the background system", shared by the four processors and passed round through each processor's IB module | HR 2-3; BR p. 21 (C0001C0467) | yes; tested since stage 4 |
| 30 | The flag a processor uses is chosen by the semaphore pointer, status bits 2^8-2^6: "The Background Port Status register points to the Semaphore flag"; the port "supplies a copy of the semaphore pointer from its status register" | HR 3-7; BR p. 21; EA p. 7 | yes; tested since stage 4 |
| 31 | The pointer is loaded with the rest of the status word, so **the foreground assigns the flag**; a program has no instruction to change the pointer | EA p. 4, p. 7; HR Appendix A | yes |
| 32 | 004 `jcs exp`: jump if the flag is clear; in either case leave it set | HR 3-7; BR p. 21 steps 5-6 | yes; tested since stage 4 |
| 33 | 005 `jss exp`: jump if the flag is set; in either case leave it set | HR 3-7 | yes; tested since stage 4 |
| 34 | The status register's semaphore-flag bit 2^14 "is set if either instruction alters the state of the flag from 0 to 1" | HR 3-7 | yes; tested since stage 4 |
| 35 | 006 `ssm`: set the flag "without regard to its previous state"; bit 2^14 set if it was 0. "The operating system program uses this instruction to restore Semaphore flag values at the time of job restart" | HR 3-8 | yes; tested since stage 4 |
| 36 | 007 `csm`: clear the flag, clear bit 2^14. "The following instruction does not issue until the Common Memory quadrant buffers are clear", so that pending writes are complete before another processor gets in | HR 3-9 | yes; the delay is not modelled (no buffers) |
| 37 | Test and set are one indivisible step: the IB module "generates a 4CP window to view all the semaphore flags" | BR p. 21 step 2 | yes (one instruction is one step) |
| 38 | No instruction reads the flag without setting it, and none is conditional on *another* processor's pointer | HR Appendix A.2.1, A.4 | yes |
| 39 | Intended use: "One semaphore flag is assigned to each currently active job"; "The program must clear the semaphore flag to release the Common Memory area" | HR 2-3, 2-4 | n/a |

### 1.6 Local memory

| # | Fact | Page | cray2.py today |
|---|---|---|---|
| 40 | 16,384 words of 64 bits per processor, in four banks of 4096 | HR 2-10; LM p. 1 (C0001C0204) | yes |
| 41 | Addressed by a one-parcel constant (044, 045, 054, 055) or by Ak (046, 047, 056, 057, and vector 074, 075). Addresses are local-memory word numbers, not relative to anything | HR 3-2, 3-23, 3-46, 3-47; LM p. 1 | scalar yes; 074/075 no |
| 42 | 044/046 give the low-order 32 bits of the word to Ai | HR 3-23 | yes |
| 43 | A store from an A register is sign extended (handwritten on LM p. 1: "Sign extended on store") | LM p. 1, handwriting | yes (matches; rests on a handwritten note) |
| 44 | High Water Mark: 12 bits that record "the Local Memory Address bits set to a one value during Local Memory Write operations"; its bits 2^11-2^0 are address bits 2^13-2^2. "A function 10 loads it, a function 11 will read it and a master clear will reset it" | EA p. 5; EA p. 8 note 2 | yes for scalar writes |
| 45 | Local-memory parity is stored and checked on the EA module; an error sets status bit 2^12 | EA p. 5, p. 8 | no |
| 46 | Survives an EXIT and a foreground load: inference, section 1.2 | SP p. 72 step 2, p. 73 step 6 | consistent |
| 47 | One per **processor**, not per program: nothing ties local memory to BA and LA | HR 2-10 | yes |

### 1.7 Clocks, and what can interrupt a background processor

| # | Fact | Page | cray2.py today |
|---|---|---|---|
| 48 | A background processor has a real-time clock it can read (115) and **no timer, no interval register and no clock interrupt**: none is described, and the request on EA p. 12 has no clock input | HR 2-3; EA p. 12 | yes |
| 49 | The only things that stop a running background processor are its own exit instruction, an error flag with its interrupt bit, and the foreground's function 13 | EA p. 12 | function 13 used and tested since stage 3; error path fixed (D2) |
| 50 | Function 13 "Interrupt": its response is delayed "until after the background sets the idle flag in the status register" | EA p. 2, p. 3 | yes (immediate); tested since stage 3 |
| 51 | The foreground processor has its own real-time clock, readable into A or B (codes 062, 072) | FG pp. 4-6, 12 (as recorded in SIMULATOR-NOTES) | yes |
| 52 | The foreground has no interrupt system either: it polls its channels with call sequences, and a node wanting service answers with its interrupt address | FG p. 18; EA p. 5 | yes |
| 53 | In UNICOS's use of the same hardware, "user mode is always interruptible and kernel mode never is", and the clock tick is "software-generated" | SP p. 81; SP glossary, "minor clock tick" (PDF p. 173) | n/a |

**So a time slice is possible and documented, but it is the foreground's doing:** the foreground
program reads its own clock in its polling loop and sends function 13 to a processor that has run
long enough. What state the processor is left in is only partly printed; see Q4.

### 1.8 How the foreground starts, stops and resumes a background processor

Summary of functions already in `port-functions.tsv`, with the pages re-read today (EA pp. 2-4, 9-11):

- **Start or switch:** function 10, then four words from the common-memory port (EB function 22).
  Loads P, status and High Water Mark, B and L, clears instruction fetch and issue, starts.
- **Stop:** function 13. **Look:** functions 14 and 15. **Save:** function 11 with EB function 23
  receiving two words. **Resume unchanged:** function 12.
- **One port per processor, one processor per channel loop** (HR 5-1, 5-2: "Each channel accesses
  one Common Memory port and one Background Processor port"). Processor B is reached on channel 1.
- Console deadstart "will deadstart the Foreground Processor and clear the Background Processor"
  (EA p. 14 note 1).

### 1.9 Instruction lengths and parcel packing

| # | Fact | Page | cray2.py today |
|---|---|---|---|
| 54 | A parcel is 16 bits: f 7 bits, i, j, k 3 bits each | HR 3-2 | yes |
| 55 | An instruction is 1 parcel, or 1 + 1 (m1), 1 + 2 (m1 m2) or 1 + 4 (m1..m4) parcels; "The high-order data parcel is read first" | HR 3-2 | yes |
| 56 | One-parcel constants "generally" address local memory, two-parcel constants common memory, four-parcel constants load 64-bit values | HR 3-2 | yes |
| 57 | Four parcels per word; a parcel address is a word address times four plus 0-3 | HR 3-2; SR p. 23 | yes |
| 58 | Which end of the word holds parcel 0 | **not printed** in HR 3-2 or SR p. 23 | both orders supported (SIMULATOR-NOTES open point 14) |
| 59 | A jump target is a parcel address in a 32-bit field, so code may start at any parcel | HR 3-5, 3-6 | yes |

## 2. Where the simulator differs from the pages

The rows marked "differs" in section 1, gathered; section 1's column shows the simulator as it was
when stage 1 was written. **D1 and D2 were fixed on 25 Dec**, ahead of the rest of stage 2, in
`Background.parcel()` and `Background._range_error()`; `test_protect.py` checks them, and the demo
transcript did not change. The others stand.

| # | Simulator today | Page | Consequence for WATERFALL |
|---|---|---|---|
| D1 **fixed** | Instruction fetch was not tested against BA and LA | SR p. 40; HR 2-4 | A program that jumps outside its field would execute whatever lies there. With the test, a fetch outside the field reads zero (HR 2-5), and parcel 000000 is `err`: the stray program stops itself with an error exit and the range-error flag set. Fixed: the error is flagged when the instruction parcel itself lies outside; constant parcels read ahead past the limit give zero without a flag (ours: what the real instruction buffer does when reading ahead is not printed) |
| D2 **fixed** | A range error with its interrupt bit 2^16 set called the foreground but did not stop the processor; only bit 2^22 stopped it | EA pp. 12-13 | Today WATERFALL sets both bits, so the behaviour is the same. Fixed, on the reading of EA p. 12 that `READING-NOTES.md` part B item 2 marks as in doubt: a program that clears 2^22 with 035xx0 is still stopped by 2^16, which the program cannot clear. That is the property stage 2 needs |
| D3 | The range-error flag is set even with 2^22 clear | SR pp. 40-41 says the enable gates the flag; HR is silent | Unsettled (1.4.1). Not relied on either way |
| D4 | The foreground's request is latched and dropped when answered | EA p. 12 draws a level | Matters once two conditions can be pending; stage 3 |
| D5 | The 007 delay until common-memory buffers are clear is not modelled | HR 3-9 | None: the simulator has no buffered writes, so the guarantee the delay exists to give already holds |
| D6 | Function 10 does not clear instruction fetch and issue | EA pp. 14-15 | None: no instruction buffer is modelled |
| D7 | Semaphore flags are not cleared by console deadstart | Not printed either way | Kernel will clear its own flag at start and not assume |

## 3. What the pages leave unstated

Listed so that nothing below is taken for a Cray fact. "Stage" is the first stage that touches it.

| # | Unstated | What the nearest page says | Stage | What we do |
|---|---|---|---|---|
| Q1 | The effect of the System Mode flag 2^23 on the hardware | EA p. 7 names it; nothing says what it changes. HR never mentions it | 2 | Use it only as a mark that reads back: set in kernel packages, clear in user packages, so the monitor can tell which kind of program exited. (Already so; SIMULATOR-NOTES open point 12) |
| Q2 | Whether bit 2^22 gates the test, the flag or the halt (1.4.1), and whether a program that clears it can then run on after a range error | Three wordings | 2 | Always load 2^22 and 2^16 together; treat "stopped with flag 2^10 set" as the only event; add the clock (stage 3) so that a program that does run on is still taken off the processor |
| Q3 | Whether the program address is relative to BA | HR 2-4 "all memory addresses contained in the object program code" | 2 | Assume yes (SIMULATOR-NOTES open point 15); both tools share it |
| Q4 | The exact state after function 13: whether an instruction already issued completes, what P then holds, what a vector instruction in flight leaves in its registers. EA p. 13 prints a hold labelled "HOLD UNTIL 002 INSTRUCTION OR START" whose meaning is not clear (`READING-NOTES.md` part B item 1) | EA p. 13: issue is held, idle follows when memory and fetch are quiet | 3 | In the simulator an instruction is one indivisible step, so the question does not arise there. Marked inference. We claim only: "stopped between instructions, P at the next one" |
| Q5 | Whether an exit stops the processor when interrupt-on-exit 2^19 is clear | HR 3-4 says exit idles unconditionally; EA p. 12 draws the idle path through 2^19 | 2 | Always set 2^19 |
| Q6 | How the port's request to the foreground is withdrawn | EA p. 12 draws a level on flag AND enable | 3 | Clear it by loading a fresh status (function 10), which is what we do anyway |
| Q7 | That A, S, V, VL, VM and local memory survive function 10 and function 12 | Inference, section 1.2 | 2 | Relied on, marked inference |
| Q8 | What a local-memory address above 37777 does; what clears local memory | LM p. 1 and EA p. 5 use 14 address bits | 3 | Simulator keeps 14 bits. Kernel never assumes local memory is clear |
| Q9 | The clock's value after deadstart; the relation between the foreground's 32-bit clock and the background's 64-bit one | HR 2-3 "synchronized at deadstart"; SIMULATOR-NOTES: deadstart clears the clocks | 3 | Use differences of readings only |
| Q10 | What functions 16 and 17 do to a processor that is running | Not printed | none | Never used on a running processor |
| Q11 | Whether loading a status word with bit 2^14 set changes the shared flag | HR 3-8 says the operating system restores flags with 006, which suggests loading does not | 4 | Kernel sets and clears its flag only with 004 and 007 |
| Q12 | All timing: how long anything takes | Only the foreground's reserved clocks are printed | all | Timing constants stay OURS (SIMULATOR-NOTES open point 8). No stage's test may depend on a particular interleaving being *the* real one |
| Q13 | Which end of a word holds parcel 0 | Fact 58 | all | Both supported; every stage's transcript test runs under both |

**None of Q1 to Q13 blocks stage 2.** Q4 is the one to raise before stage 3 claims anything about
a real CRAY-2's behaviour under pre-emption; in the simulator it is moot.

### Where the 1982 description differs from the 1985 machine

SR is a description written before the machine existed in its final form. It gives 16 semaphore
flags selected by an A register, with different meanings for 004-007 (p. 38); 1024 words of local
memory (p. 6); a 16-bit status register with separate error-exit and normal-exit flags (p. 39);
port functions numbered 00-07 with separate "enter base" and "enter limit" calls (p. 42). On all
of these this design follows HR and the EA pages. SR is cited only for fact 25 (fetch is range
tested) and for the wording in 1.4.1, and both citations are marked as 1982.

### A finding outside this design's scope: the disk data path

An earlier note of ours called the page with the disk data functions not legible. That was
judged from OCR text. **As an image it is legible** (`da_dd29` page 22, C0001C0415, "DA Disk
Controller Node Functions (Sheet 2 of 2)"): subfunctions 200 "Read Disk Data at Sector", 250
"Transmit Read Data", 300 "Write Disk Data at Sector", 310 "Write I.D. Field at Sector" and six
more, each with its function word and sector field. SR pp. 14-16 gives, for the 1982 design and
under different function numbers, the step-by-step data sequence between disk node and
common-memory port for a read and for a write. This was read once, by one reader, and not
transcribed. It does not change stage 5 (a memory-resident store, as instructed), but it means a
later disk node need not be invented. See `READING-NOTES.md` part B item 4.

## 4. Our design on that contract (all OURS)

### 4.1 Principles

1. **The foreground monitor stays small and policy-free.** It moves the four words the hardware
   moves, prints, reads the console, and (from stage 3) watches its clock. Every decision about
   which program runs is the kernel's.
2. **Only documented channel functions.** EA 10, 11, 12, 13, 15 and EB 22, 23, 26, 27, 30-33, as
   the monitor uses today, plus 13 from stage 3. No mailbox device is invented: kernel and monitor
   share words of common memory, which both can already reach by documented means.
3. **A process's package is the hardware's package.** The first four words of every saved context
   are exactly the four words function 10 consumes, so the monitor can point EB function 22
   straight at them.
4. **The kernel uses no local memory and no vector register,** so neither needs saving on a system
   call, only on a switch to a different process.
5. **Never rely on an unsettled bit.** Every user package has 2^22, 2^19 and 2^16 set and 2^23
   clear; every kernel package has 2^23 and 2^19 set.

### 4.2 Common-memory map

Absolute word addresses. The kernel runs with BA = 0 and LA = the top of the map; a process runs
with BA and LA at the two ends of its own field.

| Address | Size (decimal) | Holds |
|---|---|---|
| 0 - 77 | 64 | Kept zero. A kernel reference through a zero pointer finds nothing |
| 100 - 177 | 64 | **Processor blocks**, 20 words for each of processors A-D (4.3) |
| 200 - 377 | 128 | **Process table**, 16 entries of 10 words (stage 3) |
| 400 - 777 | 256 | **Image directory**, 32 entries of 10 words (8 until stage 3, 16 until stage 5): for each program image, name (one word, 8 characters), library address, length in words, field size (stage 2) |
| 1000 - 7777 | 3584 | Kernel code and data (299 words are used today) |
| 10000 - 47777 | 16 384 | **Context frames**, 16 of 2000 words (4.4). Stage 2 uses one |
| 50000 - 57777 | 4096 | Memory-resident file store (stage 5) |
| 60000 - 77777 | 8192 | **Image library**: program images as the console loaded them, never executed in place |
| 100000 up | 10000 each | **Process fields**: one per process, 4096 words by default; a process's BA and LA |

Total below 100000: 32 768 words (decimal), of a memory SR p. 3 gives as 256 million words. The map is
small on purpose: every word is loaded through the console at deadstart.

A program is **loaded as a separate image**: the kernel copies it from the library into a free
field and builds a package with P = 0, BA = field start, LA = field end. Because every address in
the program is relative to BA (fact 21), the copy runs unchanged wherever the field is, and the
same image can run twice.

### 4.3 Processor block (20 words per processor, at 100 + 20n)

| Offset | Name | Written by | Use |
|---|---|---|---|
| 0-3 | KPKG | assembled | The kernel's package for this processor: P = that processor's own entry point, S = 2^23 + 2^19 + semaphore pointer 0, B = 0, L = top |
| 4-7 | UPKG | kernel, then monitor | The package the monitor is to load next (kernel request 3), and where the monitor stores P and S with function 11 when a user program stops |
| 10 | REQ | both | One word between kernel and monitor: a character word out, a console word in |
| 11 | WHY | monitor | Why the kernel was entered: 0 cold start, 1 the program stopped itself (exit or error; the saved status says which), 2 the monitor stopped it with function 13 |
| 12 | CURF | kernel | Address of the context frame of the process now on this processor, or 0 |
| 13 | CUR | kernel | Table offset of that process, or -8 (stage 4) |
| 14 | VLIVE | kernel | The frame whose vectors and local memory are in this processor (stage 4) |
| 15 | ACT | kernel | Nonzero while this processor is at work (stage 4) |
| 16-17 | | | Spare |

Each processor also has a 20-word area **SAV** in the kernel's own data, for the first-stage
save of S0-S7 and A0-A7 at entry, before the kernel knows which process it has.

Each processor has **its own entry point** because at entry every register holds the stopped
program's values: the first instructions can only be stores to fixed addresses (`(exp) si`, form
067, which needs no register), and a fixed address has to differ per processor. Four short entry
stubs save into their own SAV area, load the processor's number into a register, and join common
code.

### 4.4 Context frame (2000 words per process)

| Offset | Size (decimal) | Holds | Saved when |
|---|---|---|---|
| 0 | 1 | P | by the monitor's function 11 into UPKG, copied here by the kernel |
| 1 | 1 | Status (low 24 bits) and High Water Mark (bits 2^43-2^32), as function 11 stores them | same. Before reuse the kernel rewrites the status field to the clean user status and keeps the High Water Mark |
| 2 | 1 | BA | set at creation |
| 3 | 1 | LA | set at creation |
| 4 - 13 | 8 | A0 - A7 (each in the low 32 bits of a word) | every kernel entry |
| 14 - 23 | 8 | S0 - S7 | every kernel entry |
| 24 | 1 | VL | on a switch |
| 25 | 1 | VM | on a switch |
| 26 | 1 | Number of local-memory words saved | on a switch |
| 27 - 77 | 41 | Spare (accounting from stage 3: clock at dispatch, clock periods used) | |
| 100 - 1077 | 512 | V0 - V7, 64 elements each | on a switch |
| 1100 - 1477 | 256 | Local memory words 0 - 377 | on a switch |
| 1500 - 1777 | 192 | Spare | |

**Address, scalar, P, base, limit, status:** as the table says. A and S are saved at every entry
because the kernel needs registers to work with; restoring them is what the kernel does today.

**Vector registers, VL and VM:** saved only when the kernel is about to give the processor to a
different process. Order on save: VL (025) and VM (114) first, then VL set to 64, then eight
vector stores to common memory. Order on restore: the eight vectors, then VM (034), then VL (036),
then A, then S. This needs the vector instructions from the vectors branch, so it is stage 3.

**Local memory: the decision, with reasons.** Three facts decide it. Local memory belongs to the
processor, not the program (fact 47), so two processes taking turns on one processor share it
unless the kernel moves it. It is 16,384 words, so saving all of it at every switch costs 256
vector moves each way. And the hardware keeps a High Water Mark that the foreground already
stores with P and S (fact 44). So:

- The kernel itself uses **no** local memory, ever. A system call that returns to the same process
  therefore saves nothing.
- On a switch away from a process, the kernel reads the High Water Mark from the stored status
  word, works out the bound it implies (the mark is the OR of the address bits written, so the
  highest address written is below 4 times the next power of two above the mark), and saves local
  memory from 0 up to that bound.
- **A process is allowed local-memory words 0 - 377** (256 decimal). That is our allowance, sized
  to the frame. Local memory has no limit register, so the allowance cannot be enforced
  beforehand; a process whose High Water Mark shows a write above 377 is stopped at its next
  kernel entry with a message saying so. Nothing of another process is harmed in the meantime,
  because other processes' local memory is in their frames, not in the processor.
- On a switch to a process, the kernel restores that process's saved words and **clears** local
  memory from there up to the outgoing process's bound, so one process never reads another's
  leftovers. It then loads the process's own High Water Mark with its package (function 10).
- Reasons against the alternatives: saving all 16,384 words always is simple but makes every
  switch dominate the demo; forbidding local memory to processes cannot be enforced and would rule
  out the natural place for a compiler's scratch values (stage 6).
- Rests on: fact 44, which is on an engineering page and not in HR; and inference Q7.

### 4.5 System calls through EXIT

**Decided on 25 Dec: the call number is the exit parameter itself.** A process writes
`exit 4` to read, `exit 1` to write. This replaces the convention of 24 Dec (`exit 1` with the
number in S0). Stage 2 made the change in the kernel and in every program.

- The exit instruction puts its 6-bit jk into status bits 2^5-2^0 (HR 3-4; EA p. 7, p. 8 note 3),
  and the foreground stores the status with P (EA p. 4). So the kernel reads the call number from
  the status word the monitor has already saved, and every call shows in the hardware event log
  with its Cray page beside it.
- Arguments are in **S1, S2, S3**. Addresses are relative to the caller's base, lengths are in
  words, text is eight characters to a word.
- On return **S0** holds 0 or a negative error number and **S1** the result. All other registers,
  vector registers and local memory come back unchanged.
- `err` (exit 0) ends the process abnormally. An exit parameter with no call assigned ends the
  process with a message.
- The kernel checks every address a caller passes against the caller's BA and LA before using it
  (it does so today for `write`).
- Six bits give 63 calls. The plan uses 11.

| Exit parameter | Call | Stage | Arguments, result |
|---|---|---|---|
| 0 | (`err`) abnormal end | today | |
| 1 | write | 2, built | S1 address, S2 words (at most 64 decimal): to the console |
| 2 | end | 2, built | S1 status (from stage 3) |
| 3 | time | 2, built | S1 = real-time clock |
| 4 | read | 2, built | S1 address, S2 words of room. As built: one console entry of four characters, left justified in one word; S1 = 1. A whole line waits for stage 3's console input |
| 5 | spawn | 3, built | S1 image number (1 to 16); S1 = the new process's number (1 to 16). S0 = -1 if no such image or no free process |
| 6 | wait | 3, built | S1 = number of a child that has ended, S2 its status (-1 if the kernel removed it). Waits if a child is alive; S0 = -1 with no children |
| 7 | yield | 3, built | The caller stays ready; the next ready process runs |
| 10 | open | 5, built | S1 name (one word of eight characters); S1 = handle (1 to 16), at the first word. The file is made, empty, if there is none |
| 11 | close | 5, built | S1 handle |
| 12 | fread | 5, built | S1 handle, S2 address, S3 words (at most 256); S1 = words read, 0 at the end |
| 13 | fwrite | 5, built | S1 handle, S2 address, S3 words; S1 = words written (a file holds 256) |
| 14 | image | 6, built | S1 image number (1 to 32), S2 address of five words: the image's name and four words of description. S0 = -1 if there is none |
| 15 | file | 6, built | S1 entry of the file directory (1 to 16), S2 address of two words: name and length. S0 = -1 if the entry is empty |
| 16 | processors | 6, built | S1 = 1 or 2: how many background processors the kernel may use |

The same parameter values mean different things from the kernel (4.6). The monitor tells the two
apart by the System Mode mark 2^23 in the status it reads, as it does today, and passes every
user exit to the kernel without looking at the parameter.

**Why, and how this stands next to UNICOS.** The hardware forces one thing: a program enters the
system by exiting (fact 13). SP p. 72 shows UNICOS used `exit 1` with a call number in S0.
WATERFALL's first convention, written on 24 Dec without that page, happened to be the same pair.
Putting the number in the exit parameter removes the likeness, traces to a Cray page instead of to
nothing, frees S0, and costs three demonstration programs and one dispatch to change. WATERFALL
makes no claim to run UNICOS programs.

**`spawn`, not `fork`, and why.** A base-and-limit machine can do `fork` (copy the field; the copy
runs unchanged, fact 21), so this is a choice, not a limit. `spawn` creates a process from a
library image. It needs no copy of a running process's registers, no two-way return, and no
decision about what a child inherits; it is a third of the work and is all the demo needs. `fork`
can be added later on the same frames.

### 4.6 Kernel requests to the monitor

The kernel is a background program like any other: it asks by exiting. The monitor reads the
status with function 15, sees 2^23 set, and takes the exit parameter as a request. These numbers
are OURS; 2 to 5 exist today.

| Exit parameter | Request | Served with |
|---|---|---|
| 2 | Print the eight characters in REQ, then continue the kernel | EB 26, 30, 31; console; EA 12 |
| 3 | Load the package at UPKG and run it | EA 10, EB 22 |
| 4 | Read one console word into REQ, then continue the kernel | console; EB 32, 33, 27; EA 12 |
| 5 | Stop the machine | |
| 6 | (stage 3) Nothing to run: leave this processor idle until there is console input or a clock tick, then enter the kernel | polling loop |
| 7 | (stage 4, built) Start the other processor (of two) on its own KPKG | EA 10, EB 22 on that processor's channel |
| 20 - 27 | Reserved for block transfers between common memory and a storage node. **Not defined.** They will be defined only when a disk node exists, from `da_dd29` and SR pp. 14-16, never invented | |

**Console input was to stop blocking at stage 3. It has not: see "Stage 3 as built".** Request 4 today waits inside the monitor, and
while it waits no processor is served. From stage 3 the monitor tests the console-ready flag in
its polling loop (foreground codes 002 and 003 branch on it) and hands a word to the kernel when
one is there; a process that called `read` is simply not runnable until then.

**Time slices (stage 3).** In its polling loop the monitor reads its real-time clock (code 062).
For each processor it remembers, in its own local memory, the clock at the last function 10 and
whether the package loaded was a user's. When a user program has run past the slice, the monitor
sends function 13, waits for the response, reads the status with function 15, and:

- if the exit flag is set, the program exited at the same moment: handle it as an exit;
- otherwise store P and S with function 11, set WHY = 2, and load KPKG.

It never sends function 13 to a processor running the kernel. That is our rule; it happens to be
the same two-level arrangement SP p. 81 describes, and for the same reason: nothing else is
possible when the kernel's registers are not saved by anyone.

### 4.7 The kernel lock (stage 4)

- **Semaphore flag 0 is the kernel lock.** Every KPKG has semaphore pointer 0. Every user package
  has a pointer from 1 to 7. Since a program cannot change its pointer (fact 31), no user program
  can take or release the kernel lock, although any program may execute 004-007 on its own flag.
- Taking it, exactly as HR 3-7 describes 004: `LOCK jcs GOT` / `j LOCK` / `GOT ...`. The jump is
  taken only by the processor that found the flag clear, and the flag is set in the same step.
- Releasing it: `csm` (007), after the last write to shared kernel data.
- (Not as built: see "Stage 4 as built".) A processor saves the stopped program's A and S registers into its **own** SAV area before
  taking the lock, and restores them from there after releasing it, so the lock covers only the
  shared tables.
- The kernel clears flag 0 once at cold start (D7).

## 5. Rules that hold at every stage

- `run_tests.sh` keeps passing; each stage adds its test to it; the demo transcript test stays.
- Every test runs under both parcel orders (Q13).
- Every line WATERFALL prints stays plainly ours: its own name, no imitation of a UNICOS banner,
  prompt or file format.
- The notes' "Verified today, and not" is updated honestly at each stage.
- If a stage turns out to need a hardware behaviour not in section 1, work stops and the question
  is reported. Section 3 is the list of the ones already seen.
- `cray2.py`'s instruction execution and the assemblers' instruction tables are not edited until
  the vectors and floating-point branch is in `main`.

## 6. Staged plan

Estimates are in working sessions; the first simulator and monitor took one (24 Dec). They are honest guesses, and the earlier estimate for this folder was wrong by a wide margin
in the favourable direction, so read them as "small, medium, large" and not as promises.

| Stage | What | Simulator or tool changes | Test added to `run_tests.sh` | Estimate | Main risk |
|---|---|---|---|---|---|
| 1 | This document and `READING-NOTES.md` | none | none (documents) | done | |
| 2 | **Processes.** Image directory and library; kernel copies an image into a field and runs it under its own BA and LA; one context frame; `end`, `write`, `read` with the call number in the exit parameter; a fault returns to the kernel with a message | D1 and D2 in `cray2.py`'s memory access, with `test_protect.py`. Monitor: WHY word. All programs and DOT moved to the new call convention; both transcripts regenerated | `test_stage2`: three programs run in turn. One reads outside its limit, one **jumps** outside its limit, one clears bit 2^22 with 035 and then strays. Each is stopped with a message naming the cause, and the next still runs. Transcript compared under both parcel orders | **done 25 Dec**, in one session | D1 and D2 did not change the demo transcript. The new kernel did: both transcripts were regenerated, and the README says what differs (the programs' own lines are the same; LIST, HELP and the counts at the foot are not) |
| 3 | **Several processes.** Process table, 16 frames; `spawn`, `wait`, `yield`; switch on a system call; time slice by function 13 from the monitor's clock; non-blocking console input; vector registers, VL, VM and local memory saved on a switch | Needs the merged vector instructions (070, 071, 074, 075). Monitor grows a clock check and function 13. D4 | `test_stage3`: two programs interleave, one of them never making a system call (so only the clock can take it off). Each fills A, S, a V register, VM and some local memory with its own pattern and checks them every time round; any mismatch prints FAIL. A third test: a process that writes local memory above 377 is stopped with the allowance message | **done 25 Dec**, in one session, without non-blocking console input | Q4. The register-restore sequence has to end with no free register; the vector restore needs A registers and so must come first |
| 4 | **Second processor.** Processor B started on channel 1; per-processor entry stubs and SAV areas; semaphore flag 0 as the kernel lock | Monitor polls two channels. Semaphore instructions get their first test | `test_stage4`: both processors run processes; each process asks the kernel many times to add one to a shared counter through a deliberately slow read-add-write. With the lock the total is exact. The same kernel assembled without the lock must give a **lower** total in the simulator, and the test fails if it does not, so that the test cannot pass by accident | **done 25 Dec**, in one session | The simulator steps the four processors in a fixed order, one instruction each. The race it shows is real but is *one* interleaving of ours, not a CRAY-2's (Q12); the test and README must say so |
| 5 | **A file store**, memory-resident, served by the kernel, labelled as such on screen; `open`, `close`, `fread`, `fwrite`; a flat directory of one-word names | none | `test_stage5`: one program writes a file, ends; another opens it by name and prints it; a third opens a name that is not there and gets the error. Contents do not survive a deadstart, and a line on screen says so | **done 25 Dec**, in under a session | Temptation to call it a disk. It is not one |
| 6 | **A command interpreter as a user program**, using `read`, `spawn`, `wait` and the file calls; the built-in command loop leaves the kernel. One or two programs in C if the retargeted compiler is fit | Possibly a C runtime with eight-characters-to-a-word strings | `test_stage6`: a scripted console session through the interpreter: list, run two programs, show a file, run a program that faults, carry on. If C is used: the same program in C and in assembler print the same lines | **done 25 Dec**, in under a session | As found: two tests from our earlier work with cray2sim were then run on `cray2.py` (12 of 12; 13 of 19, the misses all floating-point division), so C is used for integer work only |

Total: 5 to 9 sessions for stages 2 to 6. That is a small multi-program system ,
not a usable operating system: there is still no disk, no real file system,
no swapping, no signals, no users, and one console.

### Stage 6 as built (25 Dec)

- **The kernel has no command loop.** After its banner it looks up the image named SHELL and
  creates it as process 1 (parent: none). When the scheduler finds no process left, the kernel
  prints one line and sends request 5 (stop). If there is no image named SHELL it says so and
  stops.
- **SHELL** (`waterfall/shell.bps`, 255 words) is an ordinary image: user mode, its own base and
  limit, system calls only. RUN is spawn then wait; if the status is -1 it says the program did
  not end by itself (the kernel has already said why). HALT is call 2. Because it is an
  ordinary image, RUNH runs a second SHELL as a child of the first.
- **Three calls were added** (4.5: 14 image, 15 file, 16 processors), because LIST, FILE and
  DUAL/SOLO read or change kernel tables. There are no users and no privileges in this system:
  any program may make them. That is a limit of the design, stated here, not an oversight.
- **The kernel no longer prints "program ended".** A parent learns of a child's end from wait.
  It still prints the reason when it removes a program.
- **C programs: fit for integer work, built.** `waterfall/c/`: PRIMES and CFILE.
  - Route: ACK for the X-MP, then our `xmp2c2.py`, then cray2sim's cal2, with our
    `wfstart.cal` in front. None of it is Cray's.
  - Two C tests from our earlier work with cray2sim, built for cray2sim, run unchanged on `cray2.py`: c1test 12 of
    12; c2test 13 of 19, the six misses all floating-point division.
  - So floating-point division in C is not fit on this simulator and is not used.
  - The image directory gives a C image a field of 7000 (octal) words, larger than its image:
    the stack is the rest. The kernel already cleared the rest of a field.
  - A built image is text with code words and data words marked, so that `run_demo.py` can put
    the parcels in either order.
- **Still not done:** console input that does not hold up other processes (the foreground has
  one console-ready flag for both directions; it needs a console convention, which is ours to
  choose, and a test). While SHELL waits at the prompt, an orphaned process does not run.

### Stage 5 as built (25 Dec)

- **The store** is 50000-57777: sixteen extents of 400 (octal) words, one per file. A file is at
  most 256 words. No allocation, no blocks, no free list: file n is extent n.
- **Directory and open-file table** are kernel data (labels FDIR and OFT in `kernel.bps`), not
  fixed map addresses: sixteen entries of four words each. A directory entry is a name and a
  length. An open-file entry is the owner's process number, the file, and a position; the
  handle is the entry's number.
- **Calls** as in 4.5. A handle is honoured only for the process that opened it. Buffer
  addresses are checked against the caller's field. When a process ends, its files are closed.
- **Not provided:** delete, truncate, seek, sharing rules, more than one word of name.
- **On screen:** the operator command FILE prints "Memory-resident file store. This is not a
  disk..." above the list.
- **No disk protocol** is used, imitated or implied. Kernel requests 20-27 remain undefined.
- **Image directory** grown to 32 entries (400-777) to make room; RUNA to RUNW reach 10 to 32.

### Stage 4 as built (25 Dec)

- **Two processors**, A on channel 0 and B on channel 1 (HR 5-1, 5-2: one background port and one
  common-memory port per channel). The monitor's service code exists once per channel and the
  two are polled in turn. B is used only after the operator command DUAL; SOLO stops that. The
  default is one processor, so stages 2 and 3 behave as before.
- **The lock is taken before anything is saved.** Each processor's kernel entry is
  `jcs GOT` / `j` (004), which needs no register; only the processor that found flag 0 clear
  goes on, and it then saves the stopped program's registers in the one shared save area. This
  differs from 4.7, which gave each processor its own save area and took the lock afterwards:
  taking it first needs no second save area and no second copy of the entry code beyond four
  instructions.
- **The lock is held for the whole kernel entry**, including while the foreground prints for the
  kernel, and released by `csm` (007) as the last instruction before `exit 3` (run a program) or
  `exit 6` (nothing to do). A processor that enters meanwhile repeats 004 until it gets in.
- **At deadstart** the first entry of processor A executes 007 once, because the state of the
  flags after deadstart is not stated (D7).
- **Per-processor words** (current frame, current process, whose vectors are in the processor)
  live in the processor's block and are copied to fixed kernel words on entry and back on exit.
- **Process state 4, running**, so that two processors never take the same process.
- **Starting B:** when the kernel is about to return to a program, DUAL is on, the other
  processor is not at work and a process is ready, it marks the other processor at work, writes
  WHY = 3 in its block and makes kernel request 7; the monitor loads that processor's KPKG with
  function 10. A processor that finds nothing ready while processes exist makes request 6 and
  stays stopped until started again.
- **Vectors follow the process:** before a processor stops for want of work, the vectors and
  local memory still in it are saved to their frame, because that process may next run on the
  other processor.
- **The command loop** (in the kernel until stage 6) runs on whichever processor finds that no process is left and the other
  processor is not at work.
- **Semaphore pointers:** kernel packages 0, every program 1. A program's 004-007 act on flag 1.
- **A shared counter:** the kernel counts system calls and faults in one word (NCALLS), read,
  incremented and stored under the lock. The test compares it with the calls actually made.
- **Console:** RUNA to RUNG start images 10 to 16.
- **Not modelled, so not tested:** HR 3-9's wait after 007 for the common-memory buffers.

### Stage 3 as built (25 Dec)

- **Process table** at 200: sixteen entries of 10 (octal) words: state (0 free, 1 ready, 2 waiting
  for a child, 3 ended and not yet collected), parent's number (0 = the operator), status, name.
  Process n has frame 10000 + 2000(n-1) and field 100000 + 10000(n-1); its limit is the field
  plus its image's size.
- **Image directory** grown to sixteen entries (400-577); eleven images. RUN1 to RUN9 reach the
  first nine from the console; the rest are started by `spawn`.
- **Scheduling:** round robin over ready processes, at `yield`, `wait`, `end`, a fault, and a
  stop by the monitor's clock check. `write`, `read`, `time` and `spawn` return to the caller.
  The command loop (in the kernel until stage 6) runs only when no process is left.
- **`end` and `wait`:** an ended process whose parent is alive is kept (state 3) until the parent
  waits; if the parent is already waiting it is made ready with the child's number and status.
  A child of the operator is freed at once. When a parent ends, its ended children are freed
  and its live ones pass to the operator.
- **A and S registers** are copied to the frame at every kernel entry and back at every return
  (frame words 4-23), so a waiting process's registers can be written where it will find them.
- **Vectors, VL, VM, local memory:** moved only when the process about to run is not the one
  whose values are in the processor (the kernel remembers that frame). Save: VL (025), VM
  (114), VL set to 64, eight stores (071), then local memory 0-377 read through V0 (074) and
  stored. Restore: local memory first (070, 075), the eight vectors, VM (034), VL (036) last. A
  process that has not run yet gets zero vectors, zero VM and zero local memory 0-377.
- **Differs from 4.4:** local memory words 0-377 are always saved and restored whole (four vector
  moves each way). The bound worked out from the High Water Mark is not used; the mark is used
  only to detect a write above 377. That removes a calculation and its error cases at a cost of
  at most eight vector instructions per switch.
- **Allowance:** at every entry the kernel tests the stored mark's bits above 2^5. If any is set
  the process is removed and all 16,384 words of local memory are cleared (256 vector writes).
- **Time slice:** the monitor notes its clock (062) when it loads a user package, and in its
  polling loop, when 4096 clock periods have passed, sends function 13, reads the status
  (function 15), and if no exit or error flag is set stores P and S and enters the kernel with
  WHY = 2. If a flag is set the program stopped itself at that moment and WHY = 1. Function 10
  for the kernel withdraws the port's request (Q6). 4096 is ours.
- **Q2 closed in practice:** a program that could run on after a range error (the other reading
  of the page-12 drawing) is now taken off the processor by the clock, and the kernel finds the
  flag in its stored status.
- **Not done, and why: non-blocking console input.** The foreground has one console-ready flag
  for both directions (FG p. 8). To print for one process while an entry for another is awaited,
  the monitor and the console stand-in need a convention for telling an answer from an echo
  that we have not designed. So `read` still waits inside the monitor, and while it waits no
  process runs. Kernel request 6 (idle) is not needed and not built. This belongs with stage 6,
  where the command interpreter becomes a process.
- **Rests on inference:** Q4 (a processor stopped by function 13 is between two instructions, P
  at the next) and Q7 (registers, vectors and local memory survive functions 10, 11 and 12).

### Stage 2 as built (25 Dec)

The vectors work was merged from `main` first. Then:

- **Image directory** at 400: eight entries of eight words (name, library address, length, field
  size, four words of description for LIST). Seven images. The console stand-in builds the
  directory and the library at 60000 and the monitor loads them with the rest of memory.
- **One field**, at 100000. Its size is the image's length rounded up to 100 (octal) words, so
  each program runs under a limit of its own. The kernel copies the image in and clears the rest.
- **One context frame**, at 10000, holding P, status, BA and LA (offsets 0 to 3). The A and S
  registers are still saved at fixed kernel words, not in the frame; stage 3 moves them, with
  VL, VM, the vector registers and local memory, when there is a second process to switch to.
  Until then the kernel uses no vector register and no local memory, so a program's survive
  its calls untouched (DOT relies on this).
- **WHY** (processor block word 11): the monitor writes 1 when a program stops. The kernel no
  longer tells a cold start from a trap by a word of its own.
- **The status a program runs under** is 22200100: range test 2^22, interrupt on exit 2^19,
  interrupt on range error 2^16, semaphore pointer 1.
- **Faults:** a range error with P inside the field is reported as a reference outside; with P
  past the end of the field, as an instruction fetch outside. If the saved status shows 2^22
  clear, the kernel says the program had switched its range test off.
- **Not done in stage 2, by design:** more than one process, the clock, `spawn`, `wait`.

For stage 3, checked in the merged simulator: a vector write to local memory (075) raises the
High Water Mark as a scalar write does, and vector references to common memory go through the
same range test.
