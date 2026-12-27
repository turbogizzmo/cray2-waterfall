#!/bin/sh
# Rebuild and check everything in this folder. Exit status 0 when all checks pass.
# Python 3 only, no packages. A couple of minutes.
cd "$(dirname "$0")" || exit 1
fail=0
tmp=$(mktemp -d) || exit 1
trap 'rm -rf "$tmp"' EXIT
echo "== foreground instruction table: 74 rows cover all 256 codes"
python3 -I - <<'PY' || fail=1
import csv, sys
a = [[c.strip() for c in r] for r in csv.reader(open("fp-instruction-set.tsv"), delimiter="\t")]
codes = set()
for r in a[1:]:
    lo, hi = int(r[0].split("-")[0], 8), int(r[0].split("-")[-1], 8)
    codes |= set(range(lo, hi + 1))
print(f"{len(a) - 1} rows, {len(codes)} of 256 opcodes covered")
sys.exit(0 if len(codes) == 256 else 1)
PY
echo "== boot WATERFALL, compare with the saved transcript (both parcel orders)"
python3 run_demo.py > "$tmp/a"; python3 run_demo.py --low-parcel-first > "$tmp/b"
if cmp -s "$tmp/a" transcripts/demo-transcript.txt && cmp -s "$tmp/b" transcripts/demo-transcript.txt; then echo "transcript identical"; else echo "TRANSCRIPT DIFFERS"; fail=1; fi
rm -f "$tmp/a" "$tmp/b"
echo "== vector and floating-point instructions: hand-worked cases (test_vecfp.py)"
out=$(python3 test_vecfp.py); rc=$?; echo "$out" | grep -v '^  ' | tail -4
[ $rc -ne 0 ] && { echo "$out" | grep '^FAIL'; fail=1; }
echo "== DOT, the vector and floating-point demonstration, on WATERFALL (both parcel orders)"
python3 run_demo.py --slot 2=dot.bps RUN2 HALT > "$tmp/a"; python3 run_demo.py --slot 2=dot.bps --low-parcel-first RUN2 HALT > "$tmp/b"
if cmp -s "$tmp/a" transcripts/dot-transcript.txt && cmp -s "$tmp/b" transcripts/dot-transcript.txt; then echo "transcript identical"; else echo "DOT TRANSCRIPT DIFFERS"; fail=1; fi
rm -f "$tmp/a" "$tmp/b"
echo "== field protection: base and limit on data and on instruction fetch (test_protect.py)"
out=$(python3 test_protect.py); rc=$?; echo "$out" | tail -1
[ $rc -ne 0 ] && { echo "$out" | grep '^FAIL'; fail=1; }
echo "== stage 2, processes: a straying program is stopped and the next one runs (test_stage2.py)"
out=$(python3 test_stage2.py); rc=$?; echo "$out" | tail -1
[ $rc -ne 0 ] && { echo "$out" | grep '^FAIL'; fail=1; }
echo "== stage 3, several processes: registers, vectors and local memory survive every switch (test_stage3.py)"
out=$(python3 test_stage3.py); rc=$?; echo "$out" | tail -1
[ $rc -ne 0 ] && { echo "$out" | grep '^FAIL'; fail=1; }
echo "== PAIR and HOG on WATERFALL, compare with the saved transcript (both parcel orders)"
python3 run_demo.py RUN8 RUN9 HALT > "$tmp/a"; python3 run_demo.py --low-parcel-first RUN8 RUN9 HALT > "$tmp/b"
if cmp -s "$tmp/a" transcripts/stage3-transcript.txt && cmp -s "$tmp/b" transcripts/stage3-transcript.txt; then echo "transcript identical"; else echo "STAGE 3 TRANSCRIPT DIFFERS"; fail=1; fi
rm -f "$tmp/a" "$tmp/b"
echo "== stage 4, two processors and one lock: with the lock, and without it (test_stage4.py, about 25 s)"
out=$(python3 test_stage4.py -v); rc=$?; echo "$out" | grep '^  [ABC]:' | sort -u; echo "$out" | tail -1
[ $rc -ne 0 ] && { echo "$out" | grep '^FAIL'; fail=1; }
echo "== DUO and TRIO on two processors, compare with the saved transcript (both parcel orders)"
python3 run_demo.py DUAL RUNC RUNE SOLO HALT > "$tmp/a"; python3 run_demo.py --low-parcel-first DUAL RUNC RUNE SOLO HALT > "$tmp/b"
if cmp -s "$tmp/a" transcripts/stage4-transcript.txt && cmp -s "$tmp/b" transcripts/stage4-transcript.txt; then echo "transcript identical"; else echo "STAGE 4 TRANSCRIPT DIFFERS"; fail=1; fi
rm -f "$tmp/a" "$tmp/b"
echo "== stage 5, the memory-resident file store: written by one program, read by another (test_stage5.py)"
out=$(python3 test_stage5.py); rc=$?; echo "$out" | tail -1
[ $rc -ne 0 ] && { echo "$out" | grep '^FAIL'; fail=1; }
echo "== SCRIBE and READER on WATERFALL, compare with the saved transcript (both parcel orders)"
python3 run_demo.py FILE RUNG RUNF FILE RUNG HALT > "$tmp/a"; python3 run_demo.py --low-parcel-first FILE RUNG RUNF FILE RUNG HALT > "$tmp/b"
if cmp -s "$tmp/a" transcripts/stage5-transcript.txt && cmp -s "$tmp/b" transcripts/stage5-transcript.txt; then echo "transcript identical"; else echo "STAGE 5 TRANSCRIPT DIFFERS"; fail=1; fi
rm -f "$tmp/a" "$tmp/b"
echo "== stage 6, the command interpreter as a user program, and two C programs (test_stage6.py)"
out=$(python3 test_stage6.py); rc=$?; echo "$out" | tail -1
[ $rc -ne 0 ] && { echo "$out" | grep '^FAIL'; fail=1; }
echo "== a SHELL inside the SHELL, PRIMES and CFILE on WATERFALL, compare with the saved transcript (both parcel orders)"
python3 run_demo.py LIST RUNH HALT RUNJ RUNK FILE HALT > "$tmp/a"; python3 run_demo.py --low-parcel-first LIST RUNH HALT RUNJ RUNK FILE HALT > "$tmp/b"
if cmp -s "$tmp/a" transcripts/stage6-transcript.txt && cmp -s "$tmp/b" transcripts/stage6-transcript.txt; then echo "transcript identical"; else echo "STAGE 6 TRANSCRIPT DIFFERS"; fail=1; fi
rm -f "$tmp/a" "$tmp/b"
if [ $fail -ne 0 ]; then echo "SOME CHECKS FAILED"
else echo "ALL CHECKS PASS"; fi
exit $fail
