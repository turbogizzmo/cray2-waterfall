# Pages that could not be read with certainty

Two lists, made separately on 25 Dec 2026 and kept apart:
**Part A**, the vector and floating-point instructions (sections 1 to 4);
**Part B**, the kernel design: the background port, semaphores, interrupts and the disk function sheet.

# Part A: vector and floating-point instructions

Written 25 Dec 2026, for the vector and floating-point work in this folder. The purpose of this
file is to list every place where the text layer and a 300 dpi image of a Cray page still left a
digit, a bit position or a rule in doubt, so that a second reader (a person or another AI) can be
pointed at exactly those places.

## 1. Unreadable after the 300 dpi image: none

Every passage the implementation rests on was legible in the page image. Nothing was guessed from
a blurred digit. The pages read as images, and what was taken from each:

| Document | PDF page (printed) | Read from the image |
|---|---|---|
| HR-2000 (May 1985) | 31 (2-15) | Fig. 2-3: bits 2^-49 to 2^-56 are 0 1 1 0 1 0 0 1 |
| HR-2000 | 34 (2-18) | Fig. 2-4: ones down to 2^-48, then 1 0 1 1 0 0 1 0 |
| HR-2000 | 36 (2-20) | Fig. 2-5: ones down to 2^-48, then 0 1 0 0 0 1 1 0 |
| HR-0200-0D (June 1989) | 35, 38, 39 (2-17, 2-20, 2-21) | The same three figures: the same digits |
| HR-2000 | 30 (2-14) | "sign extended to form a 64-bit integer result" |
| HR-2000 | 35 (2-19) | "Operand exponent has value of 0 through 3"; forced exponent 60004 |
| HR-2000 | 97 (3-59) | 124ijk, 125ijk; the sentence "read from registers Si and Sk" |
| HR-2000 | 108 (3-70) | 152ijk, notation `vj,vj<ak` |
| HR-2000 | 121 (3-83) | 176ijk, 177xxx; the sequence "0*Sk, 1*Sk, 2*Sk, 3*Sk, 4*Sk, 5*Sk, etc." |

The other pages (the rest of section 2.5.2, section 3 pp. 3-17 to 3-83, Appendix A.6 to A.10, and
SR-2000-0 PDF pp. 30-35 and 39-41) were read from the text layer only. Their text layers are clean
enough that two editions (1985 and 1989, separately scanned and separately recognised) agree
wherever I compared them. They were not all checked against images.

## 2. Where the text layer is wrong and the image is clear

These are recognition errors in the PDF's text layer, not doubts. They matter to anyone searching
the indexed text.

| Document | PDF page (printed) | Text layer says | The page prints |
|---|---|---|---|
| HR-2000 | 30 (2-14), 96 (3-58), 99 (3-61), 111 (3-73), 118 (3-80), 80 (3-42) | "54-bit" | "64-bit" (seen in the image on 2-14; the others are the same slip, not each viewed) |
| HR-2000 | 121 (3-83) | "INSTRUCTIONS 175 - 177", "175ijk", "54-element iota vector" | "176 - 177", "176ijk", "64-element" |
| HR-2000 | 121 (3-83) | the line of element values is missing | "0*Sk, 1*Sk, 2*Sk, 3*Sk, 4*Sk, 5*Sk, etc." |
| HR-2000 | 28 (2-12) | "263 262 24S!247" | the bit labels 2^63, 2^62, 2^48, 2^47 of fig. 2-2 |
| HR-2000 | 99 (3-61) | page number "3-51" | 3-61 (from the sequence; not viewed) |

## 3. Legible, but the page contradicts itself or another page

| Document | Page | What is printed | What I did |
|---|---|---|---|
| HR-2000 | 3-59 | The table says the product of (sj) and (sk); the sentence below says "read from registers Si and Sk" | Followed the table and Appendix A.9.7 (124ijk, sj*fsk). The sentence is taken as a slip in the manual |
| HR-2000 | 3-20 against A-8 | 036 "enters the low-order 6 bits" (3-20, and "6-bit register" on 2-7); Appendix A.6.5 says "the low-order 7 bits" and "(VL) modulo 64" | Six bits. The number of operations is the same either way |
| BGINST listing against HR-2000 p. 3-79 | listing rows 452c, 452d | The listing assembles `V5 /HV6` as 166560 (register in j); HR-2000 prints 166ixk, in both editions | `bpasm` and the simulator follow HR-2000. Already noted by the gate-level work |

## 4. Legible, but the manual does not say enough: a second opinion would help most here

None of these is a reading problem. Each is a rule the pages leave open. The simulator's choice is
marked INFERENCE in `cray2fp.py` and listed in SIMULATOR-NOTES.md under "Open points". A second reader
with other CRAY-2 material (the missing HM-2029 Theory of Operations, the FA/FB/FC and MA-ME module
text, or CFT2 library source) could settle them.

| Point | Candidate readings | What depends on it |
|---|---|---|
| How figs. 2-4 and 2-5 combine their constant with the product matrix for 126 and 127 | (a) not applied: exact 2 - p or (3 - p)/2 from the truncated matrix, chopped (**implemented**); (b) the constant minus the matrix, modulo 1, with the product's exponent logic | The last one or two places of every divide and square root |
| Whether the adder's round bit survives the normalising left shift (SR-2000-0 pp. 33-34) | (a) dropped, zeros shifted in (**implemented**; needed for HR p. 2-12's "+1"); (b) kept as a guard bit except when an operand is zero | Sums that cancel by one place, e.g. 1 - 2^-48 |
| Fraction of a negative operand in 122 (fix) | (a) dropped toward zero (**implemented**); (b) toward minus infinity, which SR-2000-0's complement-then-shift suggests | fix of negative non-integers |
| Negative integers in 123 (flt) | (a) negated, low 48 bits of the magnitude (**implemented**); (b) low 48 bits taken first | flt of negative numbers beyond 48 bits |
| Whether the product's exponent is tested before or after the one-place correction | (a) before (**implemented**, "sum of operand exponents"); (b) after | Products with exponent sum exactly 60000 or 20000 |
| Sign and coefficient delivered with a forced overflow exponent | (a) as computed (**implemented** for add and multiply; zero coefficient for the approximations and iterations); (b) something fixed | The word left in the register after a range error. The gate-level model differs here on 121 (sign) |
| HR p. 2-19 case 2: "Operand exponent has value of 0 through 3" | (a) the exponent field is 0, 1, 2 or 3 (**implemented**, as printed); (b) a slip for the whole underflow range | Square root of numbers with exponents 4 to 17777 |
| Indexing and width of the approximation tables | 12 high-order coefficient bits for the reciprocal (HR p. 2-16); for the square root no page says. A held to 13 bits is ours | Every in-range result of 132, 133, 166, 167. The table values are our reconstruction in any case |

# Part B: kernel design (`KERNEL-DESIGN.md`)

Written 25 Dec 2026 with `KERNEL-DESIGN.md`, separately from part A. One row per doubt: the document, the PDF page, what
is in doubt, the candidate readings, and what depends on it. Nothing here was guessed silently;
where a reading is used in the design it is marked there.

A second reader for items 1 and 2 would be very welcome.

"Scans" are under `doc/` in github.com/jtlien/cray2. They carry
CRAY-2 drawing numbers and no issuer. Rendered with Ghostscript (`gs -dSAFER`, 100 dpi; 300 dpi
where said) and viewed as images.

### In doubt

| # | Document, PDF page | What is in doubt | Candidate readings | What depends on it |
|---|---|---|---|---|
| 1 | `ea_backroundport/PAGE13.PDF`, sheet 13, drawing A-2911, "IB MODULE INTERRUPT SEQUENCE" | The label on the feedback into the latch QTX that drives IDLE. At 300 dpi the characters are clear: "HOLD UNTIL 002 INSTRUCTION OR START". The doubt is what it means, not what it says. In HR-2000 (p. 3-5) instruction 002 is the register jump, which has nothing to do with idling | (a) literally the background instruction 002; (b) a drafting slip for 000/001, the exit instructions; (c) "002" names something inside the IB module, not an instruction code. Also on this sheet, handwriting: "C.M." written over a struck-out "PORT" before "NOT BUSY" | `KERNEL-DESIGN.md` Q4: the exact state of a processor after the foreground's function 13. Stage 3 (time slices). Not needed in the simulator, where an instruction is one step; needed before saying anything about a real machine |
| 2 | `ea_backroundport/PAGE12.PDF`, sheet 12, drawing A-2909, "EA MODULE INTERRUPT REQUEST SEQUENCE" | The polarity of the term gating the error and exit conditions. The box is labelled "NO IDLE", fed by `iec` from IB and named `qib`; both AND gates use `qib`. Lower-case signal names in these drawings usually mean the complement, so whether the gates pass when the processor is idle or when it is not is carried by a naming convention that no page I read states. Gate shapes and the bit numbers (2^9/2^15, 2^10/2^16, 2^11/2^17, 2^12/2^18, 2^13/2^19) are clear at 300 dpi and agree with sheet 7. The two inputs SBB, SBC to the last gate are printed "(N/U)" | (a) request when the processor is **not** idle and a flag with its interrupt bit is set (the reading used: it is the only one under which an error stops a running processor); (b) request only when already idle | Design section 1.4.2 and simulator difference D2: whether an error flag with its interrupt bit stops the processor without bit 2^22. Stage 2. WATERFALL sets 2^22 as well, so its behaviour is the same under either reading; the test "a program clears 2^22 and then strays" is the one that depends on reading (a) |
| 3 | `ea_backroundport/PAGE2.PDF`, sheet 2, C0001C0403, "BACKGROUND PORT FUNCTIONS" | Handwriting under the function-17 row, below the P-2 and P-3 columns: two short notes | Read as "LM Byte Parities" and "Address LM Error". They may describe extra fields returned in the upper parcels of a function 15 or 17 word | Nothing in the design. Local-memory parity is not modelled. Not used |
| 4 | `da_dd29/PAGE22.PDF`, sheet 22, C0001C0415, "DA Disk Controller Node Functions (Sheet 2 of 2)" | **Not unreadable: listed to correct the record.** An earlier note of ours called this page not legible; that was judged from OCR text. As an image at 130 dpi the table is clear: subfunctions 120, 200, 210, 220, 230, 240, 250, 300, 310, 370 with function word `1DDnnn`, interrupt address and a sector field 2^4-2^0. In doubt: the title is broken by a punch hole ("Node [Fu]nctions"); two handwritten notes, "Internal" beside 120 and "(Data comes over channel)" beside 300 | One reading, by one reader, at one resolution. Not transcribed | A future disk node. **Not** stage 5, which is a memory-resident store. Before any disk work: transcribe sheets 21-27 with two readings, and compare with SR-2000-0 PDF pp. 14-16, which give the 1982 data sequence under different function numbers |
| 5 | HR-2000 PDF p. 43 (printed 3-5), instruction 002 box | The text layer drops the operand column of the box ("r,ai ak" and "j ak" are missing); the prose under the box is intact | Not needed: the prose gives the behaviour, and 002 is already implemented and cross-checked | Nothing new |
| 6 | HR-2000 PDF p. 18 (printed 2-2), figure 2-1 | The text layer of the figure is garbled. Only "SEMAPHORE FLAGS 0-7" was taken from it, and that agrees with the text of p. 2-3 ("eight semaphore flags") and with `branches` sheet 21 | Image not viewed | Nothing rests on the figure alone |

### Read from the text layer only, not from the image

These pages have a clean text layer and the passages used are ordinary prose, so the risk is low,
but they were not checked against the page images today:

- HR-2000 printed pp. 2-1, 2-3 to 2-11, 3-2 to 3-4, 3-6 to 3-9, 3-19, 3-20, 3-23, 3-46, 3-47, 5-1
  to 5-6. Octal digits in prose ("004, 005, 006, and 007"; "bits 21 and 22") were compared with
  the same passages in HR-0200-0D, which agree, except that the 1989 text layer has "001" for
  "007" in one place (p. 2-4), an OCR slip.
- SR-2000-0 PDF pp. 38-43. The text layer has a few broken lines ("Channei", "bi t") but the bit
  numbers and function codes are regular lists.
- SP-2023 printed pp. 72-74, 81.

### Relied on from earlier notes, not re-read today

- `fg_inst_set` (foreground instruction table, console, channel loop) and `eb_cmport`: from
  `SIMULATOR-NOTES.md` and `port-functions.tsv`, read from the images on 24 Dec.
- The foreground real-time clock (codes 062, 072) and the console-ready branches (002, 003):
  from `fp-instruction-set.tsv`.

### Not opened

- `doc/branches` other than sheet 21 (36 sheets), `doc/wa_localmem` other than sheet 1,
  `doc/vectorlength`, `doc/vr`, `doc/sregs`. Sheets there may settle Q4, Q7 and Q8 of the design.
  Worth a pass before stage 3.
- HM-2029, HM-2032, SP-2020, CSM-0200: not held.
