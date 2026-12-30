#!/usr/bin/env python3
"""Assembler for the CRAY-2 foreground processor.

The opcodes, mnemonics and operand widths are read from fp-instruction-set.tsv, the
transcription of the CRAY-2 foreground instruction table (jtlien doc/fg_inst_set pages 4-6, drawings C0001C0125-0127).

OURS, not Cray's: the source syntax. Cray's foreground assembler conventions were in SP-2020,
which we do not hold. Syntax here:
    name = expression
    label:  MNEMONIC operand      ; comment
            ORG expression
            BYTE expression
Numbers are decimal, 0o octal or 0x hex; `$` is the address of the current instruction.
SL takes the real left-shift count and assembles its two's complement, as the table's note asks.
`PASS` assembles 042 (the table prints no mnemonic for the pass codes).
`PRINT 'text'` is a macro of ours: for each 4 characters it assembles LA32 / SACN / JCNR $ (wait while the register is full).

Assumptions about encoding that the three pages do not print (see docs/SIMULATOR-NOTES.md "Open points"):
  - multi-byte operands follow the instruction byte high-order byte first;
  - data_4 and data_5 are the low bits of the instruction byte itself;
  - data_12 is the low 4 bits of the instruction byte (high part) plus one following byte.
"""
import csv, os, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))


def load_table():
    """mnemonic -> (base opcode, operand kind); also opcode -> (mnemonic, kind, clocks, page)."""
    by_mn, by_op = {}, {}
    for row in csv.DictReader(open(os.path.join(HERE, "fp-instruction-set.tsv")), delimiter="\t"):
        lo = int(row["opcode"].split("-")[0], 8)
        hi = int(row["opcode"].split("-")[-1], 8)
        mn = row["mnemonic"] or "PASS"
        kind = row["operand"]
        by_mn.setdefault(mn, (lo, kind))
        for op in range(lo, hi + 1):
            by_op[op] = (mn, kind, row["clocks"], lo, "fg_inst_set p.%s %s" % (row["page"], row["drawing"]))
    return by_mn, by_op


EXTRA = {"data_15": 2, "data_16": 2, "data_32": 4, "data_12": 1, "data_4": 0, "data_5": 0, "": 0}


def assemble(text):
    by_mn, _ = load_table()
    sym, out, listing = {}, {}, []
    lines = []
    for n, raw in enumerate(text.splitlines(), 1):
        m = re.match(r"^\s*(?:(\w+):)?\s*PRINT\s+'(.*)'", raw)
        if m:
            if m.group(1):
                lines.append((n, m.group(1) + ":", ""))
            t = m.group(2).encode().decode("unicode_escape")
            t += "\0" * (-len(t) % 4)
            for q in range(0, len(t), 4):
                w = int.from_bytes(t[q:q + 4].encode("ascii"), "big")
                lines.append((n, " LA32 0x%08x" % w, raw if q == 0 else ""))
                lines.append((n, " SACN", ""))
                lines.append((n, " JCNR $", ""))
            continue
        line = raw.split(";")[0].rstrip()
        if line.strip():
            lines.append((n, line, raw))

    def ev(expr, pc):
        e = expr.replace("$", str(pc))
        return int(eval(e, {"__builtins__": {}}, sym))

    for final in (False, True):
        pc = 0
        for n, line, raw in lines:
            m = re.match(r"^\s*(\w+)\s*=\s*(.+)$", line)
            if m:
                try:
                    sym[m.group(1)] = ev(m.group(2), pc)
                except NameError:
                    if final:
                        raise SystemExit(f"line {n}: undefined symbol in {raw}")
                continue
            m = re.match(r"^\s*(?:(\w+):)?\s*(\w+)?\s*(.*)$", line)
            label, mn, opd = m.group(1), m.group(2), m.group(3).strip()
            if label:
                sym[label] = pc
            if not mn:
                continue
            mn = mn.upper()
            start = pc
            if mn == "ORG":
                pc = ev(opd, pc)
                continue
            if mn == "BYTE":
                code = [ev(opd, pc) & 0xFF if final else 0]
            else:
                if mn not in by_mn:
                    raise SystemExit(f"line {n}: unknown mnemonic {mn}")
                base, kind = by_mn[mn]
                v = 0
                if kind:
                    try:
                        v = ev(opd, pc)
                    except NameError:
                        if final:
                            raise SystemExit(f"line {n}: undefined symbol in {raw}")
                elif opd:
                    raise SystemExit(f"line {n}: {mn} takes no operand")
                if kind == "data_4":
                    if final and not 0 <= v < 16: raise SystemExit(f"line {n}: 4-bit value out of range")
                    code = [base | (v & 15)]
                elif kind == "data_5":
                    if final and not 0 <= v < 32: raise SystemExit(f"line {n}: shift count out of range")
                    if mn == "SL":
                        v = (32 - v) & 31
                    code = [base | (v & 31)]
                elif kind == "data_12":
                    if final and not 0 <= v < 4096: raise SystemExit(f"line {n}: 12-bit value out of range")
                    code = [base | ((v >> 8) & 15), v & 0xFF]
                elif kind == "data_15":
                    if final and not 0 <= v < 32768: raise SystemExit(f"line {n}: address out of range")
                    code = [base, (v >> 8) & 0x7F, v & 0xFF]
                elif kind == "data_16":
                    code = [base, (v >> 8) & 0xFF, v & 0xFF]
                elif kind == "data_32":
                    code = [base] + [(v >> s) & 0xFF for s in (24, 16, 8, 0)]
                else:
                    code = [base]
            if final:
                for i, b in enumerate(code):
                    out[start + i] = b
                listing.append("%05o  %-16s %s" % (start, " ".join("%03o" % b for b in code), raw.rstrip()))
            pc = start + len(code)
    size = max(out) + 1 if out else 0
    image = bytes(out.get(i, 0) for i in range(size))
    return image, sym, listing


if __name__ == "__main__":
    image, sym, listing = assemble(open(sys.argv[1]).read())
    print("\n".join(listing))
    print(f"; {len(image)} bytes")
