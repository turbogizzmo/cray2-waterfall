# C programs for WATERFALL

Two small C programs run as WATERFALL processes: `primes.c` (image PRIMES) and `cfile.c` (image
CFILE). Both are original, written in 2026.

**No Cray compiler is involved.** The C becomes
CRAY-2 instructions by a present-day route:

1. **ACK** (the Amsterdam Compiler Kit, a present-day open-source C compiler) compiles the C for
   its Cray X-MP target.
2. **`xmp2c2.py`** (ours, published in github.com/turbogizzmo/cray-doom-port under `cray2/tools`) rewrites that X-MP assembly, and ACK's
   run-time routines, as CRAY-2 instructions.
3. **cal2**, the assembler of the cray2sim project (github.com/inversemarcus/cray2sim, MIT licence), assembles the result, with `wfstart.cal` (ours) in front.

So a screen that shows these programs may say "a C program running on a simulated CRAY-2 under
WATERFALL". It may not say the program was compiled by a Cray compiler or for UNICOS.

## Files

| File | What it is |
|---|---|
| `primes.c`, `cfile.c` | The two programs |
| `wf.h` | The system calls as C functions, and a small line printer |
| `wfstart.cal` | Start-up (stack, frame, call `main`, end with its result) and the system-call entries, in cal2 syntax |
| `primes.wfi`, `cfile.wfi` | The built images, so that the tests need no compiler. The script that built them is not in this repository. They contain ACK run-time routines: see `LICENSE-ACK.txt` |

A `.wfi` file is text: the field size, then one word per line, marked `c` (instruction parcels)
or `d` (data). `run_demo.py` puts the parcels of the `c` words in the other order when the
machine is built with parcel 0 low, so the same image runs under both parcel orders.

## What a C program gets

- A field of 7000 (octal) words: the image below word 5000, the stack from 7000 down to 5000.
- `wfwrite` (console), `wfopen`, `wfclose`, `wfread`, `wfput` (the file store). Not yet: read
  from the console, spawn, wait, time. They would be one entry each in `wfstart.cal`.
- No C library: no `printf`, no `malloc`. `wf.h` has `put`, `putnum`, `putch`, `flush`.
- All of ACK's run-time routines are in every image (about 590 words), used or not.

## Verified, and not

- **Verified (25 Dec 2026):** both programs give the right output under WATERFALL, under both
  parcel orders (`test_stage6.py`), and CFILE's twelve words are found in the file store.
- **Verified:** two C tests from our earlier work with cray2sim, built for cray2sim and run
  unchanged on this folder's simulator `cray2.py`:
  - `c1test`: 12 of 12 results correct, after 46,015,653 instructions (it takes nine minutes).
  - `c2test`: all 13 integer results correct; the 6 that depend on floating-point division
    are wrong.
  - This is two simulators, written separately from the same manual, agreeing on the integer
    instructions a compiler emits. It is not a check against a CRAY-2.
- **Not fit: floating-point division in C.** 6.0/3.0 comes out one unit below 2.0, and
  `(long)(6.0/3.0)` is 1. The cause is this simulator's reciprocal approximation (see the
  vector and floating-point section of docs/SIMULATOR-NOTES.md), with the compiler's divide routine on top. Do
  not write C for WATERFALL that divides floating-point numbers. Integer divide and remainder
  are exact (they are done by shift and subtract), and so is integer multiply below 2^48.
- **Not verified:** the paths of the translator and of ACK's run-time routines that these two
  programs and the two tests do not take.
- **Speed:** slow. Every C variable lives on the stack in common memory.
