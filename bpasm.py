#!/usr/bin/env python3
"""Cross-assembler for the CRAY-2 background processor (scalar, vector and floating point).

Machine forms and the symbolic notation are HR-2000 (May 1985) section 3 and Appendix A:
a 16-bit parcel f(7) i(3) j(3) k(3), followed by 1, 2 or 4 constant parcels, high-order
parcel first (HR-2000 p. 3-2). Lower-case CAL notation as in Appendix A, e.g.

    s1 s2+s3        a1 [o'100]        (a2,TABLE) s3        jz a1,LOOP        exit 1

OURS, not Cray's (this is not CAL, and makes no claim to assemble CAL source):
  - one statement per line: an optional label starting in column 1, then result, then operand;
    `;` starts a comment, `*` in column 1 is a comment line;
  - a label on an instruction is a parcel address; a label on con / text / res is a word address;
  - pseudo-instructions: `name = exp` (`*W` is the current word address), `org exp` (words), `con exp`, `text 'chars'`
    (8 ASCII characters per word, space filled, as the printed listing BGINST shows for CON 'ASCII'),
    `res n`, `align`; `textz` is `text` with zero fill and \\r \\n escapes; c4('ABCD') in an
    expression is a 4-character constant;
  - numbers are decimal, or octal written o'777 as in CAL;
  - `ai exp` and `si exp` take the shortest form when the expression's symbols are already
    defined, otherwise the long form (the rule HR-2000 pp. 3-16, 3-27 states for CAL).
  - fl('1.5') in an expression is a CRAY-2 floating-point constant (HR-2000 fig. 2-2), rounded to
    the nearest 48-bit coefficient.
Vector and floating-point forms are those of HR-2000 Appendix A.7, A.9 and A.10 and section 3
(pp. 3-17, 3-42 to 3-47, 3-57 to 3-83), e.g.

    v1 (a2,a3)      (a2,a3) v1      v1 (a3,v2)      v1 [a3]      vm v1,z      v1 s2!v3&vm
    s1 s2+fs3       s1 s2*fs3       s1 /hs2         s1 *qs2      s1 fix,s2    v1 ci,s2&s3

Parcel order within a word is not stated in the text of HR-2000 that we could read. This
assembler puts parcel 0 in the high-order 16 bits (PARCEL0_HIGH); see docs/SIMULATOR-NOTES.md "Open points".
"""
import re, sys
from fractions import Fraction
import cray2fp


def fl(text):
    """OURS: a decimal constant as a CRAY-2 floating word, rounded half up to 48 bits."""
    v = Fraction(str(text))
    w = cray2fp.from_fraction(abs(v) * (1 + Fraction(1, 1 << 200)))      # guard against a chop just below
    lo = cray2fp.to_fraction(w)
    s, e, c = cray2fp.unpack(w)
    ulp = Fraction(2) ** (e - cray2fp.BIAS - 48)
    if w and abs(v) - lo >= ulp / 2:
        w = cray2fp.from_fraction(lo + ulp)
    return w | ((1 << 63) if v < 0 and w else 0)

PARCEL0_HIGH = True


class AsmError(Exception):
    pass


def reg(tok, letter):
    m = re.fullmatch(letter + r"([0-7])", tok)
    return int(m.group(1)) if m else None


def assemble(text):
    sym = {}
    lines = []
    for n, raw in enumerate(text.splitlines(), 1):
        if raw.startswith("*"):
            continue
        m = re.match(r"^(\S*)\s+(textz?)\s+'(.*)'\s*(;.*)?$", raw)
        if m:
            lines.append((n, raw, m.group(1), m.group(2), m.group(3).encode().decode("unicode_escape")))
            continue
        body = raw.split(";")[0].rstrip()
        if not body.strip():
            continue
        m = re.match(r"^(\S*)\s*(?:(\S+)(?:\s+(.*\S))?)?\s*$", body)
        label, res, opd = m.group(1), m.group(2) or "", (m.group(3) or "").replace(" ", "")
        if res == "=":
            lines.append((n, raw, label, "=", opd))
        else:
            lines.append((n, raw, label, res, opd))

    chosen = {}          # line -> opcode chosen in pass 1 for the variable-length loads

    def ev(expr, strict):
        e = re.sub(r"o'([0-7]+)", r"0o\1", expr)
        try:
            return int(eval(e, {"__builtins__": {}, "c4": lambda t: int.from_bytes(t.encode("ascii"), "big"), "fl": fl}, sym)), True
        except NameError:
            if strict:
                raise AsmError("undefined symbol in " + expr)
            return 0, False

    def encode(n, res, opd, strict):
        """-> (f, i, j, k, [constant parcels])"""
        r, o = res.lower(), opd
        ol = o.lower()
        P = lambda f, i=0, j=0, k=0, c=(): (f, i, j, k, list(c))
        c32 = lambda v: [(v >> 16) & 0xFFFF, v & 0xFFFF]

        if r == "err": return P(0)
        if r == "exit":
            v = ev(o, strict)[0] if o else 1
            return P(0, 0, (v >> 3) & 7, v & 7)
        if r == "pass":
            v = ev(o, strict)[0] if o else 0
            return P(0o076, (v >> 6) & 7, (v >> 3) & 7, v & 7)
        if r == "ssm": return P(0o006)
        if r == "csm": return P(0o007)
        if r in ("dri", "eri", "dfi", "efi"):
            return P(0o035, 0, 0, ("dri", "eri", "dfi", "efi").index(r))
        if r == "j":
            k = reg(ol, "a")
            if k is not None: return P(0o002, k, 0, k)
            return P(0o003, c=c32(ev(o, strict)[0]))
        m = re.fullmatch(r"r,a([0-7])", r)
        if m:
            return P(0o002, int(m.group(1)), 0, reg(ol, "a"))
        if r in ("jz", "jn", "jp", "jm"):
            rg, ex = o.split(",", 1)
            c = c32(ev(ex, strict)[0])
            idx = ("jz", "jn", "jp", "jm").index(r)
            if reg(rg.lower(), "a") is not None:
                return P(0o010 + idx, 0, 0, reg(rg.lower(), "a"), c)
            return P(0o014 + idx, 0, reg(rg.lower(), "s"), 0, c)
        if r in ("jcs", "jss"):
            return P(0o004 if r == "jcs" else 0o005, c=c32(ev(o, strict)[0]))
        if r == "vm":
            m = re.fullmatch(r"v([0-7]),([znpm])", ol)                      # HR p. 3-17
            if m: return P(0o030 + "znpm".index(m.group(2)), 0, 0, int(m.group(1)))
            return P(0o034, 0, reg(ol, "s"), 0)
        if r == "vl": return P(0o036, 0, 0, reg(ol, "a"))

        # stores
        m = re.fullmatch(r"\[(.+)\]", res)
        if m:
            inner = m.group(1)
            if reg(inner.lower(), "a") is not None:
                k = reg(inner.lower(), "a")
                if reg(ol, "v") is not None: return P(0o075, reg(ol, "v"), 0, k)          # HR p. 3-47
                if reg(ol, "a") is not None: return P(0o047, 0, reg(ol, "a"), k)
                return P(0o057, reg(ol, "s"), 0, k)
            a = [ev(inner, strict)[0] & 0xFFFF]
            if reg(ol, "a") is not None: return P(0o045, 0, 0, reg(ol, "a"), a)
            return P(0o055, 0, reg(ol, "s"), 0, a)
        m = re.fullmatch(r"\((.+)\)", res)
        if m:
            inner, i = m.group(1), reg(ol, "s")
            parts = inner.split(",", 1)
            a0 = reg(parts[0].lower(), "a")
            if reg(ol, "v") is not None and len(parts) == 2 and a0 is not None:
                if reg(parts[1].lower(), "a") is not None:                                # (aj,ak) vi  HR p. 3-43
                    return P(0o071, reg(ol, "v"), a0, reg(parts[1].lower(), "a"))
                if reg(parts[1].lower(), "v") is not None:                                # (ak,vj) vi  HR p. 3-45
                    return P(0o073, reg(ol, "v"), reg(parts[1].lower(), "v"), a0)
            if len(parts) == 2 and a0 is not None:
                a1 = reg(parts[1].lower(), "a")
                if a1 is not None: return P(0o061, i, a0, a1)
                return P(0o065, i, 0, a0, c32(ev(parts[1], strict)[0]))
            if a0 is not None: return P(0o063, i, 0, a0)
            return P(0o067, i, c=c32(ev(inner, strict)[0]))

        i = reg(r, "v")
        if i is not None:
            g = lambda m, n: int(m.group(n))
            m = re.fullmatch(r"\(a([0-7]),a([0-7])\)", ol)                 # HR p. 3-42
            if m: return P(0o070, i, g(m, 1), g(m, 2))
            m = re.fullmatch(r"\(a([0-7]),v([0-7])\)", ol)                 # (ak,vj)  HR p. 3-44
            if m: return P(0o072, i, g(m, 2), g(m, 1))
            m = re.fullmatch(r"\[a([0-7])\]", ol)                          # HR p. 3-46
            if m: return P(0o074, i, 0, g(m, 1))
            m = re.fullmatch(r"([sv])([0-7])!v([0-7])&vm", ol)              # HR pp. 3-67, 3-68
            if m: return P(0o147 if m.group(1) == "v" else 0o146, i, g(m, 2), g(m, 3))
            m = re.fullmatch(r"([sv])([0-7])([&\\!+\-]|\+f|-f|\*f)v([0-7])", ol)
            if m:                                                           # HR pp. 3-64 to 3-66, 3-72 to 3-76, 3-80, 3-81
                f = {"&": 0o140, "\\": 0o142, "!": 0o144, "*f": 0o154, "+": 0o160, "-": 0o162,
                     "+f": 0o170, "-f": 0o172}[m.group(3)] + (m.group(1) == "v")
                return P(f, i, g(m, 2), g(m, 4))
            m = re.fullmatch(r"v([0-7])\*([iq])v([0-7])", ol)               # HR p. 3-74
            if m: return P(0o156 if m.group(2) == "i" else 0o157, i, g(m, 1), g(m, 3))
            m = re.fullmatch(r"v([0-7])", ol)                               # copy: 145ijj  HR p. 3-66
            if m: return P(0o145, i, g(m, 1), g(m, 1))
            m = re.fullmatch(r"v([0-7])([<>])a([0-7])", ol)                 # HR p. 3-69
            if m: return P(0o150 if m.group(2) == "<" else 0o151, i, g(m, 1), g(m, 3))
            m = re.fullmatch(r"v([0-7]),v([0-7])([<>])a([0-7])", ol)        # HR p. 3-70
            if m and g(m, 1) == g(m, 2): return P(0o152 if m.group(3) == "<" else 0o153, i, g(m, 1), g(m, 4))
            m = re.fullmatch(r"([pqz])v([0-7])", ol)                        # HR p. 3-77
            if m:
                if m.group(1) == "z": return P(0o165, i, g(m, 2), 0)
                return P(0o164, i, g(m, 2), 1 if m.group(1) == "q" else 0)
            m = re.fullmatch(r"(/h|\*q)v([0-7])", ol)                       # 166ixk, 167ixk  HR p. 3-79
            if m: return P(0o166 if m.group(1) == "/h" else 0o167, i, 0, g(m, 2))
            m = re.fullmatch(r"(fix|flt),v([0-7])", ol)                     # HR p. 3-82
            if m: return P(0o174 if m.group(1) == "fix" else 0o175, i, 0, g(m, 2))
            m = re.fullmatch(r"ci,s([0-7])&s([0-7])", ol)                   # HR p. 3-83
            if m: return P(0o176, i, g(m, 1), g(m, 2))
            raise AsmError("cannot assemble")

        i = reg(r, "a")
        if i is not None:
            m = re.fullmatch(r"a([0-7])([+\-*])a([0-7])", ol)
            if m:
                return P({"+": 0o020, "-": 0o021, "*": 0o022}[m.group(2)], i, int(m.group(1)), int(m.group(3)))
            if reg(ol, "s") is not None: return P(0o024, i, reg(ol, "s"), 0)
            if ol == "vl": return P(0o025, i)
            m = re.fullmatch(r"\[(.+)\]", o)
            if m:
                k = reg(m.group(1).lower(), "a")
                if k is not None: return P(0o046, i, 0, k)
                return P(0o044, i, c=[ev(m.group(1), strict)[0] & 0xFFFF])
            v, known = ev(o, strict)
            f = chosen.get(n)
            if f is None:
                if not known: f = 0o042
                elif 0 <= v < 64: f = 0o026
                elif -64 <= v < 0: f = 0o027
                elif 0 <= v < 65536: f = 0o040
                elif -65536 <= v < 0: f = 0o041
                else: f = 0o042
                chosen[n] = f
            if f in (0o026, 0o027): return P(f, i, (v >> 3) & 7, v & 7)
            if f in (0o040, 0o041): return P(f, i, c=[v & 0xFFFF])
            return P(0o042, i, c=c32(v & 0xFFFFFFFF))

        i = reg(r, "s")
        if i is not None:
            m = re.fullmatch(r"s([0-7])([+\-&!\\])s([0-7])", ol)
            if m:
                f = {"+": 0o104, "-": 0o105, "&": 0o100, "\\": 0o102, "!": 0o103}[m.group(2)]
                return P(f, i, int(m.group(1)), int(m.group(3)))
            m = re.fullmatch(r"s([0-7])(\+f|-f|\*f|\*i|\*q)s([0-7])", ol)   # HR pp. 3-57, 3-59, 3-60
            if m:
                f = {"+f": 0o120, "-f": 0o121, "*f": 0o124, "*i": 0o126, "*q": 0o127}[m.group(2)]
                return P(f, i, int(m.group(1)), int(m.group(3)))
            m = re.fullmatch(r"(fix|flt),s([0-7])", ol)                       # HR p. 3-58
            if m: return P(0o122 if m.group(1) == "fix" else 0o123, i, 0, int(m.group(2)))
            m = re.fullmatch(r"(/h|\*q)s([0-7])", ol)                         # 132ijx, 133ijx  HR p. 3-62
            if m: return P(0o132 if m.group(1) == "/h" else 0o133, i, int(m.group(2)), 0)
            m = re.fullmatch(r"#s([0-7])&s([0-7])", ol)
            if m: return P(0o101, i, int(m.group(2)), int(m.group(1)))
            if reg(ol, "s") is not None: return P(0o103, i, reg(ol, "s"), reg(ol, "s"))
            if reg(ol, "a") is not None: return P(0o130, i, 0, reg(ol, "a"))
            m = re.fullmatch(r"\+a([0-7])", ol)
            if m: return P(0o131, i, 0, int(m.group(1)))
            if ol == "vm": return P(0o114, i)
            if ol == "rt": return P(0o115, i)
            m = re.fullmatch(r"([pqz])s([0-7])", ol)
            if m:
                if m.group(1) == "z": return P(0o107, i, int(m.group(2)), 0)
                return P(0o106, i, int(m.group(2)), 1 if m.group(1) == "q" else 0)
            m = re.fullmatch(r"s([0-7]),s([0-7])([<>])a([0-7])", ol)
            if m:
                if m.group(3) == "<": return P(0o112, i, int(m.group(2)), int(m.group(4)))
                return P(0o113, i, int(m.group(1)), int(m.group(4)))
            m = re.fullmatch(r"s([0-7])([<>])(.+)", o, re.I)
            if m and int(m.group(1)) == i:
                cnt = ev(m.group(3), strict)[0]
                if strict and not 1 <= cnt <= 63: raise AsmError("shift count must be 1 to 63")
                jk = (64 - cnt) & 63 if m.group(2) == "<" else cnt & 63
                return P(0o110 if m.group(2) == "<" else 0o111, i, jk >> 3, jk & 7)
            m = re.fullmatch(r"\[(.+)\]", o)
            if m:
                k = reg(m.group(1).lower(), "a")
                if k is not None: return P(0o056, i, 0, k)
                return P(0o054, i, c=[ev(m.group(1), strict)[0] & 0xFFFF])
            m = re.fullmatch(r"\((.+)\)", o)
            if m:
                parts = m.group(1).split(",", 1)
                a0 = reg(parts[0].lower(), "a")
                if len(parts) == 2 and a0 is not None:
                    a1 = reg(parts[1].lower(), "a")
                    if a1 is not None: return P(0o060, i, a0, a1)
                    return P(0o064, i, 0, a0, c32(ev(parts[1], strict)[0]))
                if a0 is not None: return P(0o062, i, 0, a0)
                return P(0o066, i, c=c32(ev(m.group(1), strict)[0]))
            v, known = ev(o, strict)
            f = chosen.get(n)
            if f is None:
                if not known: f = 0o053
                elif 0 <= v < 64: f = 0o116
                elif -64 <= v < 0: f = 0o117
                elif 0 <= v < 2**32: f = 0o050
                elif -2**32 <= v < 0: f = 0o051
                else: f = 0o053
                chosen[n] = f
            if f in (0o116, 0o117): return P(f, i, (v >> 3) & 7, v & 7)
            if f in (0o050, 0o051): return P(f, i, c=c32(v & 0xFFFFFFFF))
            v &= 2**64 - 1
            return P(0o053, i, c=[(v >> s) & 0xFFFF for s in (48, 32, 16, 0)])
        raise AsmError("cannot assemble")

    parcels, data, listing = {}, {}, []
    for strict in (False, True):
        pc = 0                                   # parcel address
        for n, raw, label, res, opd in lines:
            try:
                if res == "=":
                    sym[label] = ev(opd.replace("*W", str((pc + 3) // 4)), strict)[0]
                    continue
                rl = res.lower()
                if rl in ("con", "text", "textz", "res", "align", "org"):
                    if rl == "org":
                        pc = ev(opd, True)[0] * 4
                        continue
                    pc = (pc + 3) & ~3
                    if label: sym[label] = pc // 4
                    words = []
                    if rl == "con":
                        words = [ev(opd, strict)[0] & (2**64 - 1)]
                    elif rl in ("text", "textz"):
                        s = opd + (" " if rl == "text" else "\0") * (-len(opd) % 8)
                        words = [int.from_bytes(s[i:i + 8].encode("ascii"), "big") for i in range(0, len(s), 8)]
                    elif rl == "res":
                        words = [0] * ev(opd, True)[0]
                    if strict:
                        for w in words:
                            data[pc // 4] = w
                            listing.append("%08o   %022o %s" % (pc // 4, w, raw.rstrip()))
                            pc += 4
                            raw = ""
                    else:
                        pc += 4 * len(words)
                    continue
                if label: sym[label] = pc
                if not res: continue
                f, i, j, k, c = encode(n, res, opd, strict)
                code = [(f << 9) | (i << 6) | (j << 3) | k] + c
                if strict:
                    for q, p in enumerate(code): parcels[pc + q] = p
                    listing.append("%08o%s  %-27s %s" % (pc // 4, "abcd"[pc & 3], " ".join("%06o" % p for p in code), raw.rstrip()))
                pc += len(code)
            except AsmError as e:
                raise SystemExit(f"line {n}: {e}: {raw}")
            except Exception as e:
                raise SystemExit(f"line {n}: {type(e).__name__} {e}: {raw}")
    words = dict(data)
    for pa, p in parcels.items():
        sh = (48 - 16 * (pa & 3)) if PARCEL0_HIGH else 16 * (pa & 3)
        words[pa >> 2] = words.get(pa >> 2, 0) | (p << sh)
    return words, sym, listing


if __name__ == "__main__":
    words, sym, listing = assemble(open(sys.argv[1]).read())
    print("\n".join(listing))
