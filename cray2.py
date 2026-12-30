#!/usr/bin/env python3
"""Functional simulator of a CRAY-2: foreground processor, channel loops, background
port (EA) and common-memory port (EB) nodes, background processors (scalar, vector and
floating-point instructions; the arithmetic of the last is in cray2fp.py) and common memory.

It is instruction-level, not gate-level, and it is OUR reading of the documents below.
Nothing genuine has been run on it (no CRAY-2 software is held), so agreement with a real
CRAY-2 is not established. See docs/SIMULATOR-NOTES.md for what is printed by Cray and what is assumed.

Sources (short names used in the event log):
  FG   jtlien/cray2 doc/fg_inst_set, 17 scanned pages: instruction table pp. 4-6
       (C0001C0125-0127), KA/KB/KC descriptions pp. 7-15, console sequences pp. 8-9,
       channel loop pp. 16-18, I/O overview p. 19
  EA   doc/ea_backroundport: functions p. 2 (C0001C0403), responses p. 3 (C0001C0406),
       functions 10 and 11 p. 4 (C0006S0504), status register p. 7 (C0006S0503)
  EB   doc/eb_cmport: functions p. 4 (C0001C0408), responses p. 5 (C0001C0407)
  HR   HR-2000 CRAY-2 Computer System Functional Description, May 1985

Everything tagged OURS in a comment is an assumption or a stand-in, not a Cray fact.
"""
import os
from fpasm import load_table
import cray2fp

M16, M32, M64 = 0xFFFF, 0xFFFFFFFF, (1 << 64) - 1

# OURS: timing constants. The pages give the foreground's reserved clocks per instruction
# (used below) but no channel, console or background instruction times.
CHANNEL_DELAY = 8          # clock periods from a function or call to its response
CONSOLE_BYTE_CLOCKS = 4    # clock periods per console byte handshake
BP_CLOCKS_PER_INSTRUCTION = 2

# Background Port Status register bits (EA p. 7, C0006S0503)
ST_SYSTEM = 1 << 23
ST_EN_CM_RANGE = 1 << 22
ST_EN_FP_RANGE = 1 << 21
ST_IDLE = 1 << 20
ST_INT_EXIT = 1 << 19
ST_INT_LMPAR = 1 << 18
ST_INT_FPTAB = 1 << 17
ST_INT_CM_RANGE = 1 << 16
ST_INT_FP_RANGE = 1 << 15
ST_SEMAPHORE = 1 << 14
ST_EXIT = 1 << 13
ST_LMPAR = 1 << 12
ST_FPTAB = 1 << 11
ST_CM_RANGE = 1 << 10
ST_FP_RANGE = 1 << 9


class Halt(Exception):
    pass


class Background:
    """One background processor (HR section 3, Appendix A).  Vector instructions are carried out
    whole, element 0 first, in the one step that issues them: the streaming, the reservation of
    registers and functional units, and all timing (HR 2.2.3, 2.4) are NOT modelled."""

    def __init__(self, machine, n):
        self.m, self.n = machine, n
        self.A, self.S = [0] * 8, [0] * 8
        self.P = self.BA = self.LA = 0
        self.status = ST_IDLE
        self.hwmark = 0
        self.lm = [0] * 16384               # 16K words of local memory (CUG 1986, Barton)
        self.VL = self.VM = 0
        self.V = [[0] * 64 for _ in range(8)]   # eight V registers of 64 elements of 64 bits (HR p. 2-6)
        self.irq = False
        self.count = 0

    @property
    def idle(self):
        return bool(self.status & ST_IDLE)

    # -- memory -------------------------------------------------------------------
    def _range_error(self, what):
        """A reference outside BA..LA: "An error signal is sent to the status register" (HR p. 2-5)."""
        self.status |= ST_CM_RANGE
        self.m.log(f"CPU {self.n}", f"memory range error, {what}", "HR p. 2-5")
        if self.status & ST_INT_CM_RANGE:
            # EA p. 12 (A-2909): range error 2^10 AND interrupt bit 2^16 is an INTERRUPT REQUEST to the
            # processor's IB module, the same request the foreground's function 13 makes; EA p. 13
            # (A-2911): the IB then holds issue and goes idle.  The port also answers the foreground's
            # next call sequence (EA p. 5).  OURS: the polarity of the "NO IDLE" term on p. 12 is read
            # as "not idle" (READING-NOTES.md); and the processor goes idle at once, where the
            # drawing shows ten clock-period stages.
            self.irq = True
            self.status |= ST_IDLE
        if self.status & ST_EN_CM_RANGE:
            # 035 "enable halt on memory field range error" (HR p. 3-19). OURS: halt = go idle.
            # What bit 2^22 gates is not settled by the pages (KERNEL-DESIGN.md 1.4.1).
            self.status |= ST_IDLE

    def _abs(self, rel):
        """HR 2.1.4: every reference adds BA; the absolute address is tested against BA and LA."""
        a = (self.BA + rel) & M32
        if a < self.BA or a >= self.LA:
            self._range_error(f"relative address {rel:o}")
            return None
        return a

    def cm_read(self, rel):
        a = self._abs(rel & M32)
        return 0 if a is None else self.m.cm.get(a, 0)        # "A read reference results in zero data"

    def cm_write(self, rel, v):
        a = self._abs(rel & M32)
        if a is not None:                                     # "A write reference is aborted"
            self.m.cm[a] = v & M64

    def lm_write(self, addr, v):
        addr &= 0x3FFF
        self.lm[addr] = v & M64
        self.hwmark |= addr >> 2                              # EA p. 5: HWM bits 11-0 = LM address bits 13-2

    # -- vectors and floating point -------------------------------------------------
    def vlen(self):
        """HR p. 2-7: "Values allowed in the VL register are 0 through 63. A zero value is
        interpreted as 64."  Elements are read and written from element 0."""
        return self.VL or 64

    def vsrc(self, r, dest):
        """A source V register.  HR p. 2-6: when the destination register is also a source,
        "the V register writing function takes priority over reading ... the reading vector
        delivers all zero words to the functional unit"."""
        return [0] * 64 if r == dest else self.V[r]

    def fp(self, result):
        """Take (word, error) from cray2fp.  HR pp. 2-13 to 2-19: the error signal goes to the
        Background Port Status register "if floating-point range errors are enabled"; SR-2000-0
        p. 41 says the same of the flag ("set when enabled by bit 12").  Flag 2^9, enable 2^21,
        interrupt enable 2^15 (EA p. 7).
        OURS: as for a memory range error, "halt" (035, HR p. 3-19) means the processor goes
        idle.  INFERENCE: the square-root cases of HR p. 2-19, printed without the words "if
        enabled", are treated the same way."""
        word, err = result
        if err and self.status & ST_EN_FP_RANGE:
            self.status |= ST_FP_RANGE | ST_IDLE
            self.m.log(f"CPU {self.n}", "floating-point range error", "HR p. 2-13")
            if self.status & ST_INT_FP_RANGE:
                self.irq = True
        return word

    def vector(self, f, i, j, k):
        """Vector instructions 030-033, 070-075, 140-177 (HR pp. 3-17, 3-42 to 3-47, 3-64 to 3-83).
        Returns False if f is not one of them."""
        A, S, V = self.A, self.S, self.V
        n = self.vlen()
        fpu = cray2fp
        if 0o030 <= f <= 0o033:                      # HR p. 3-17: VM cleared, then a bit per element that
            vk, vm = V[k], 0                         # meets the test; 2^63 is element 0 (HR p. 2-7)
            for e in range(n):
                x = vk[e]
                if [x == 0, x != 0, not x >> 63, bool(x >> 63)][f & 3]:
                    vm |= 1 << (63 - e)
            self.VM = vm
            return True
        if f == 0o070:                               # HR p. 3-42: (Aj) + base, then stride (Ak), any sign
            V[i][:n] = [self.cm_read(A[j] + e * A[k]) for e in range(n)]
        elif f == 0o071:                             # HR p. 3-43
            for e in range(n):
                self.cm_write(A[j] + e * A[k], V[i][e])
        elif f == 0o072:                             # HR p. 3-44: gather; low 32 bits of (Vj) + (Ak) + base
            vj = self.vsrc(j, i)
            V[i][:n] = [self.cm_read(A[k] + (vj[e] & M32)) for e in range(n)]
        elif f == 0o073:                             # HR p. 3-45: scatter
            for e in range(n):
                self.cm_write(A[k] + (V[j][e] & M32), V[i][e])
        elif f == 0o074:                             # HR p. 3-46: consecutive Local Memory locations from (Ak)
            V[i][:n] = [self.lm[(A[k] + e) & 0x3FFF] for e in range(n)]   # OURS: the address wraps at 16K
        elif f == 0o075:                             # HR p. 3-47
            for e in range(n):
                self.lm_write(A[k] + e, V[i][e])
        elif 0o140 <= f <= 0o147:                    # Vector Logical unit, HR pp. 3-64 to 3-68
            vk = self.vsrc(k, i)
            vj = self.vsrc(j, i) if f & 1 else [S[j]] * 64       # even codes take Sj, held for the stream
            if f < 0o146:
                op = [lambda a, b: a & b, lambda a, b: a ^ b, lambda a, b: a | b][(f - 0o140) >> 1]
                V[i][:n] = [op(vj[e], vk[e]) for e in range(n)]
            else:                                    # 146, 147: j operand where the VM bit is 1, Vk where 0
                V[i][:n] = [vj[e] if (self.VM >> (63 - e)) & 1 else vk[e] for e in range(n)]
        elif f in (0o150, 0o151):                    # HR p. 3-69: (Ak) a 32-bit positive count; 64 or more -> zero
            vj, sh = self.vsrc(j, i), A[k]
            V[i][:n] = [0 if sh >= 64 else ((x << sh) & M64 if f == 0o150 else x >> sh) for x in vj[:n]]
        elif f == 0o152:                             # HR p. 3-70: each element with the following one below it;
            vj, sh = self.vsrc(j, i), A[k]           # the last element is paired with a zero field
            V[i][:n] = [(((vj[e] << 64) | (vj[e + 1] if e + 1 < n else 0)) << sh >> 64) & M64 if sh < 128 else 0
                        for e in range(n)]
        elif f == 0o153:                             # HR p. 3-71: each element with the preceding one above it;
            vj, sh = self.vsrc(j, i), A[k]           # the first is paired with a cleared field
            V[i][:n] = [((((vj[e - 1] if e else 0) << 64) | vj[e]) >> sh) & M64 if sh < 128 else 0
                        for e in range(n)]
        elif f in (0o154, 0o155):                    # HR pp. 3-72, 3-73: floating products
            vk = self.vsrc(k, i)
            vj = self.vsrc(j, i) if f & 1 else [S[j]] * 64
            V[i][:n] = [self.fp(fpu.fmul(vj[e], vk[e])) for e in range(n)]
        elif f in (0o156, 0o157):                    # HR p. 3-74: iterations
            vj, vk = self.vsrc(j, i), self.vsrc(k, i)
            it = fpu.recip_iteration if f == 0o156 else fpu.sqrt_iteration
            V[i][:n] = [self.fp(it(vj[e], vk[e])) for e in range(n)]
        elif 0o160 <= f <= 0o163:                    # HR pp. 3-75, 3-76: integer sums and differences
            vk = self.vsrc(k, i)
            vj = self.vsrc(j, i) if f & 1 else [S[j]] * 64
            sg = 1 if f < 0o162 else -1
            V[i][:n] = [(vj[e] + sg * vk[e]) & M64 for e in range(n)]
        elif f == 0o164:                             # HR p. 3-77: population count; k=1: its low bit only
            vj = self.vsrc(j, i)
            V[i][:n] = [bin(x).count("1") & (1 if k == 1 else 0o177) for x in vj[:n]]
        elif f == 0o165:                             # HR p. 3-77: leading zero count
            V[i][:n] = [64 - x.bit_length() for x in self.vsrc(j, i)[:n]]
        elif f in (0o166, 0o167):                    # HR p. 3-79: approximations of (Vk)
            vk = self.vsrc(k, i)
            ap = fpu.frecip if f == 0o166 else fpu.frsqrt
            V[i][:n] = [self.fp(ap(vk[e])) for e in range(n)]
        elif 0o170 <= f <= 0o173:                    # HR pp. 3-80, 3-81: floating sums and differences
            vk = self.vsrc(k, i)
            vj = self.vsrc(j, i) if f & 1 else [S[j]] * 64
            V[i][:n] = [self.fp(fpu.fadd(vj[e], vk[e], f >= 0o172)) for e in range(n)]
        elif f in (0o174, 0o175):                    # HR p. 3-82: conversions of (Vk)
            vk = self.vsrc(k, i)
            cv = fpu.fix if f == 0o174 else fpu.flt
            V[i][:n] = [self.fp(cv(vk[e])) for e in range(n)]
        elif f in (0o176, 0o177):
            # HR p. 3-83: compressed iota.  Mask (Sj), tested from 2^63 down; stride the low 32 bits
            # of (Sk); the iota vector is 0*Sk, 1*Sk, 2*Sk ...; an element is delivered where the mask
            # bit is 1, so the result has as many elements as the mask has ones.  VL is not named on
            # the page and is not used.  INFERENCE: the running sum is kept to 32 bits.
            mask, stride, out = S[j], S[k] & M32, []
            for e in range(64):
                if (mask >> (63 - e)) & 1:
                    out.append((e * stride) & M32)
            V[i][:len(out)] = out
        else:
            return False
        return True

    def parcel(self, pa):
        a = (self.BA + (pa >> 2)) & M32                       # OURS: P is relative to BA like data (HR 2.1.4)
        if a < self.BA or a >= self.LA:
            # An instruction fetch is a common-memory reference and is tested like any other:
            # "Each object program reference to Common Memory is checked" (HR p. 2-4); "Such a
            # reference may be for either an operand or an instruction fetch" (SR-2000-0 PDF p. 40,
            # 1982).  The read gives zero (HR p. 2-5), and parcel 000000 is the error exit.
            # OURS: the error is flagged when the parcel fetched is the instruction itself (pa == P).
            # Constant parcels read ahead of need past the limit give zero without a flag; what the
            # real instruction buffer does when it reads ahead past the limit is not printed.
            if pa == self.P:
                self._range_error(f"instruction fetch at parcel {pa:o}")
            return 0
        w = self.m.cm.get(a, 0)
        sh = (48 - 16 * (pa & 3)) if self.m.parcel0_high else 16 * (pa & 3)
        return (w >> sh) & M16

    # -- one instruction ----------------------------------------------------------
    def step(self):
        if self.idle:
            return
        A, S = self.A, self.S
        p = self.P
        ins = self.parcel(p)
        f, i, j, k = ins >> 9, (ins >> 6) & 7, (ins >> 3) & 7, ins & 7
        jk = ins & 0o77
        m1, m2 = self.parcel(p + 1), self.parcel(p + 2)
        c32 = (m1 << 16) | m2
        nxt = p + 1
        if f in (0o003, 0o004, 0o005) or 0o010 <= f <= 0o017 or f in (0o042, 0o043, 0o050, 0o051, 0o052,
                                                                   0o064, 0o065, 0o066, 0o067):
            nxt = p + 3
        elif f in (0o040, 0o041, 0o044, 0o045, 0o054, 0o055):
            nxt = p + 2
        elif f == 0o053:
            nxt = p + 5
        sx = lambda v: v | (0xFFFFFFFF00000000 if v >> 31 else 0)
        self.count += 1

        if f in (0o000, 0o001):                      # exit: idle, Exit and Idle flags, jk to status
            self.status = (self.status & ~0o77) | jk | ST_EXIT | ST_IDLE
            if self.status & ST_INT_EXIT:
                self.irq = True
            self.m.log(f"CPU {self.n}", f"exit {jk:o} at parcel {p:o}: processor idle, exit flag set", "HR p. 3-4")
        elif f == 0o002:
            target = A[k]; A[i] = nxt & M32; nxt = target
        elif f == 0o003:
            nxt = c32
        elif f in (0o004, 0o005):
            was = self.m.semaphore[self.status >> 6 & 7]
            if (f == 0o004 and not was) or (f == 0o005 and was):
                nxt = c32
            if not was:
                self.m.semaphore[self.status >> 6 & 7] = True
                self.status |= ST_SEMAPHORE
        elif f == 0o006:
            if not self.m.semaphore[self.status >> 6 & 7]:
                self.status |= ST_SEMAPHORE
            self.m.semaphore[self.status >> 6 & 7] = True
        elif f == 0o007:
            self.m.semaphore[self.status >> 6 & 7] = False
            self.status &= ~ST_SEMAPHORE
        elif 0o010 <= f <= 0o017:
            v, bits = (A[k], 32) if f < 0o014 else (S[j], 64)
            neg = (v >> (bits - 1)) & 1
            if [v == 0, v != 0, not neg, bool(neg)][f & 3]:
                nxt = c32
        elif f == 0o020: A[i] = (A[j] + A[k]) & M32
        elif f == 0o021: A[i] = (A[j] - A[k]) & M32
        elif f in (0o022, 0o023): A[i] = (A[j] * A[k]) & M32
        elif f == 0o024: A[i] = S[j] & M32
        elif f == 0o025: A[i] = self.VL
        elif f == 0o026: A[i] = jk
        elif f == 0o027: A[i] = (M32 & ~0o77) | jk
        elif f == 0o034: self.VM = S[j]
        elif f == 0o035:
            bit = ST_EN_CM_RANGE if k < 2 else ST_EN_FP_RANGE
            self.status = (self.status | bit) if k & 1 else (self.status & ~bit)
        elif f in (0o036, 0o037): self.VL = A[k] & 0o77     # 037 "Executes the same as 036xxk" (HR p. 3-20)
        elif f == 0o040: A[i] = m1
        elif f == 0o041: A[i] = 0xFFFF0000 | m1
        elif f in (0o042, 0o043): A[i] = c32
        elif f == 0o044: A[i] = self.lm[m1 & 0x3FFF] & M32
        elif f == 0o045: self.lm_write(m1, sx(A[k]))
        elif f == 0o046: A[i] = self.lm[A[k] & 0x3FFF] & M32
        elif f == 0o047: self.lm_write(A[k], sx(A[j]))
        elif f == 0o050: S[i] = c32
        elif f == 0o051: S[i] = 0xFFFFFFFF00000000 | c32
        elif f == 0o052: S[i] = c32 << 32
        elif f == 0o053:
            S[i] = (m1 << 48) | (m2 << 32) | (self.parcel(p + 3) << 16) | self.parcel(p + 4)
        elif f == 0o054: S[i] = self.lm[m1 & 0x3FFF]
        elif f == 0o055: self.lm_write(m1, S[j])
        elif f == 0o056: S[i] = self.lm[A[k] & 0x3FFF]
        elif f == 0o057: self.lm_write(A[k], S[i])
        elif 0o060 <= f <= 0o067:
            addr = {0o060: A[j] + A[k], 0o062: A[k], 0o064: A[k] + c32, 0o066: c32}[f & ~1]
            if f & 1: self.cm_write(addr, S[i])
            else: S[i] = self.cm_read(addr)
        elif f in (0o076, 0o077) or 0o134 <= f <= 0o137: pass   # 134-137 "issue without functional
                                                                # activity" (HR p. 3-63)
        elif f == 0o100: S[i] = S[j] & S[k]
        elif f == 0o101: S[i] = S[j] & ~S[k] & M64
        elif f == 0o102: S[i] = S[j] ^ S[k]
        elif f == 0o103: S[i] = S[j] | S[k]
        elif f == 0o104: S[i] = (S[j] + S[k]) & M64
        elif f == 0o105: S[i] = (S[j] - S[k]) & M64
        elif f == 0o106:
            c = bin(S[j]).count("1"); S[i] = (c & 1) if k == 1 else c
        elif f == 0o107: S[i] = 64 - S[j].bit_length()
        elif f == 0o110: S[i] = (S[i] << (64 - jk)) & M64            # jk=0 -> count 64 -> all zeros (HR p. 3-52)
        elif f == 0o111: S[i] = S[i] >> jk
        elif f == 0o112:
            sh = A[k]; S[i] = (((S[i] << 64) | S[j]) << sh >> 64) & M64 if sh < 128 else 0
        elif f == 0o113:
            sh = A[k]; S[i] = (((S[j] << 64) | S[i]) >> sh) & M64 if sh < 128 else 0
        elif f == 0o114: S[i] = self.VM
        elif f == 0o115: S[i] = self.m.clock & M64     # real-time clock counts clock periods (HR 2.1.2)
        elif f == 0o116: S[i] = jk
        elif f == 0o117: S[i] = (M64 & ~0o77) | jk
        elif f == 0o130: S[i] = A[k]
        elif f == 0o131: S[i] = sx(A[k])
        else:
            try:
                # scalar floating point: the arithmetic and its page citations are in cray2fp.py
                if f == 0o120: S[i] = self.fp(cray2fp.fadd(S[j], S[k]))               # HR p. 3-57
                elif f == 0o121: S[i] = self.fp(cray2fp.fadd(S[j], S[k], True))       # HR p. 3-57
                elif f == 0o122: S[i] = self.fp(cray2fp.fix(S[k]))                    # HR p. 3-58
                elif f == 0o123: S[i] = self.fp(cray2fp.flt(S[k]))                    # HR p. 3-58
                elif f in (0o124, 0o125): S[i] = self.fp(cray2fp.fmul(S[j], S[k]))    # HR p. 3-59; 125 "same as 124"
                elif f == 0o126: S[i] = self.fp(cray2fp.recip_iteration(S[j], S[k]))  # HR p. 3-60
                elif f == 0o127: S[i] = self.fp(cray2fp.sqrt_iteration(S[j], S[k]))   # HR p. 3-60
                elif f == 0o132: S[i] = self.fp(cray2fp.frecip(S[j]))                 # HR p. 3-62
                elif f == 0o133: S[i] = self.fp(cray2fp.frsqrt(S[j]))                 # HR p. 3-62
                elif not self.vector(f, i, j, k):
                    raise Halt(f"CPU {self.n}: instruction {ins:06o} at parcel {p:o} is not in HR-2000's table")
            except cray2fp.NotModelled as e:
                raise Halt(f"CPU {self.n}: instruction {ins:06o} at parcel {p:o}: {e}; no page says what "
                           f"the hardware does and this simulator does not guess")
        self.P = nxt & M32


class EA:
    """Background port node (EA pp. 1-7). One per channel loop, serving one background processor."""
    name = "EA"

    def __init__(self, machine, bp):
        self.m, self.bp = machine, bp
        self.int_addr = 0
        self.await_load = False

    def wants(self, code):
        return 0o10 <= code <= 0o17

    def function(self, ch, code, p0, p1, b):
        bp, n = self.bp, self.bp.n
        src = "EA p. 2-3"
        if code == 0o10:                              # Load P,S,B,L: completed by a 16-parcel data sequence
            self.int_addr = p1
            self.await_load = True
            self.m.log("EA", f"function 10 Load P,S,B,L for CPU {n}; waiting for 4 words", src)
            return 0, None
        if code == 0o11:                              # Store P,S: 8 parcels to a receiving node
            w0 = bp.P & M32
            w1 = ((bp.hwmark & 0xFFF) << 32) | (bp.status & 0xFFFFFF)
            self.m.log("EA", f"function 11 Store P,S for CPU {n}: P={bp.P:o} status={bp.status:08o}", "EA p. 4")
            ch.send_data(self, [w0, w1])
            return 0, None
        if code == 0o12:                              # Restart: response after the idle flag clears
            self.int_addr = p1
            bp.status &= ~ST_IDLE
            self.m.log("EA", f"function 12 Restart CPU {n} at parcel {bp.P:o}", src)
            return 0, None                            # the flag has cleared by the time we answer
        if code == 0o13:                              # Interrupt: response after the idle flag sets
            bp.status |= ST_IDLE
            self.m.log("EA", f"function 13 Interrupt CPU {n}", src)
            return 0, None
        if code == 0o14:
            return bp.P & M32, None
        if code == 0o15:
            return bp.status & 0xFFFFFF, None
        if code == 0o16:
            bp.P = b; return 0, None
        if code == 0o17:
            bp.status = b & 0xFFFFFF; return 0, None

    def receive(self, words):
        """Function 10 data: P, S (with high-water mark), B, L (EA p. 4, C0006S0504)."""
        if not self.await_load or len(words) < 4:
            return False
        bp = self.bp
        bp.P = words[0] & M32
        bp.status = words[1] & 0xFFFFFF
        bp.hwmark = (words[1] >> 32) & 0xFFF
        bp.BA, bp.LA = words[2] & M32, words[3] & M32
        self.await_load = False
        bp.irq = False
        bp.status &= ~ST_IDLE                         # EA p. 9 (A-2908): function 10 ends in "start execution"
        self.m.log("EA", f"CPU {bp.n} loaded: P={bp.P:o} S={bp.status:08o} BA={bp.BA:o} LA={bp.LA:o}; started",
                   "EA p. 4, p. 9")
        return True

    def call(self):
        """Call sequence: the node puts its interrupt address on the loop if it wants service.
        OURS: the request is dropped once it has been answered."""
        if self.bp.irq:
            self.bp.irq = False
            return self.int_addr
        return 0


class EB:
    """Common-memory port node (EB pp. 1-5)."""
    name = "EB"

    def __init__(self, machine):
        self.m = machine
        self.access = 0
        self.int_addr = 0
        self.write_to = None

    def wants(self, code):
        return 0o20 <= code <= 0o33

    def function(self, ch, code, p0, p1, b):
        cm = self.m.cm
        if code == 0o20: return 0, None                                   # refresh: nothing to model
        if code == 0o21: self.int_addr = p1; return 0, None
        if code == 0o22:                                                  # read n words, send to a node
            n = (p1 & 0x3FF) or 0o100                                     # note 3: length 0 transfers 100 octal
            self.m.log("EB", f"function 22 read {n} words from common memory {b:o}, data sequence", "EB p. 4")
            ch.send_data(self, [cm.get(b + q, 0) for q in range(n)])
            return 0, None
        if code == 0o23:                                                  # write n words from a node
            self.write_to = (b, (p1 & 0x3FF) or 0o100)
            return 0, None
        if code == 0o24: return 0, None                                   # status: no memory errors modelled
        if code == 0o25: return 0, None
        if code == 0o26: self.access = cm.get(b, 0); return 0, None
        if code == 0o27: cm[b] = self.access; return 0, None
        if code == 0o30: return self.access >> 32, None
        if code == 0o31: return self.access & M32, None
        if code == 0o32: self.access = (self.access & M32) | (b << 32); return 0, None
        if code == 0o33: self.access = (self.access & ~M32 & M64) | b; return 0, None

    def receive(self, words):
        if self.write_to is None:
            return False
        addr, n = self.write_to
        for q, w in enumerate(words[:n]):
            self.m.cm[addr + q] = w & M64
        self.m.log("EB", f"{min(n, len(words))} words written to common memory {addr:o}", "EB p. 4")
        self.write_to = None
        return True

    def call(self):
        return 0


class Channel:
    """One channel loop: function, call and data sequences (FG pp. 16-18)."""

    def __init__(self, machine, n, nodes):
        self.m, self.n, self.nodes = machine, n, nodes       # nodes in loop order; the last has priority
        self.busy = False
        self.data = 0
        self.pending = None                                  # (ready time, condition, value)

    def function(self, a, b):
        """050-053: four parcels go round the loop: function word (A) and data word (B)."""
        self.busy = True
        p0, p1 = a >> 16, a & M16
        code = p0 >> 9                                       # OURS: the high 7 bits select node and function
        for node in self.nodes:
            if node.wants(code):
                value, cond = node.function(self, code, p0, p1, b)
                self.pending = (self.m.clock + CHANNEL_DELAY, cond, value or 0)
                return
        self.m.log(f"channel {self.n}", f"function {p0:06o}: no node answers; channel stays busy", "FG p. 17")

    def call(self):
        """054-057: nodes wanting service put their interrupt address on the data lines."""
        self.busy = True
        addr = 0
        for node in self.nodes:                              # "The last node in the loop has highest priority"
            addr = node.call() or addr
        self.pending = (self.m.clock + CHANNEL_DELAY, None, addr)

    def send_data(self, sender, words):
        for node in self.nodes:
            if node is not sender and node.receive(words):
                return
        self.m.log(f"channel {self.n}", "data sequence with no receiving node; data lost", "FG p. 18")

    def tick(self):
        if self.pending and self.m.clock >= self.pending[0] and (self.pending[1] is None or self.pending[1]()):
            self.data = self.pending[2] & M32               # two parcels latched into the channel data register
            self.busy = False
            self.pending = None


class Foreground:
    """Foreground processor: KA, KB, KC (FG pp. 4-15)."""

    def __init__(self, machine):
        self.m = machine
        self.im = bytearray(32768)        # instruction memory, 32K x 8, loaded only at deadstart (FG p. 7)
        self.lm = [0] * 4096              # local memory, 4K x 32 (FG p. 12)
        self.A = self.B = self.P = 0
        self.creg = 0                     # console register, 32 bits (FG p. 7)
        self.cready = False               # console register full flag (FG p. 8)
        self.cout = None                  # time at which an output word will have left
        self.running = False
        self.table = load_table()[1]
        self.count = 0

    def step(self):
        """Execute one instruction; return the clock periods it reserves (FG pp. 4-6)."""
        m = self.m
        op = self.im[self.P]
        mn, kind, clocks, base, _ = self.table[op]
        p = self.P + 1
        nb = {"data_15": 2, "data_16": 2, "data_32": 4, "data_12": 1}.get(kind, 0)
        v = 0
        for q in range(nb):                                  # OURS: high-order byte first
            v = (v << 8) | self.im[(p + q) & 0x7FFF]
        p += nb
        if kind == "data_12": v |= (op - base) << 8
        elif kind in ("data_4", "data_5"): v = op - base
        elif kind == "data_15": v &= 0x7FFF
        A, B = self.A, self.B
        taken = None
        ch = m.channels[op & 3]
        self.count += 1

        if op == 0o000: taken = True
        elif op == 0o001: taken, v = True, B & 0x7FFF
        elif op == 0o002: taken = not self.cready            # output to console done: full flag clear
        elif op == 0o003: taken = self.cready                # console input ready: full flag set
        elif op == 0o004: taken = B == 0
        elif op == 0o005: taken = B != 0
        elif op == 0o006: taken = not B >> 31
        elif op == 0o007: taken = bool(B >> 31)
        elif 0o010 <= op <= 0o013: taken = ch.busy
        elif 0o014 <= op <= 0o017: taken = not ch.busy
        elif op == 0o020: self.A = v << 16                   # the other half is cleared (KA module logic equations)
        elif op == 0o021: self.A = v
        elif op in (0o022, 0o023): self.A = v
        elif 0o024 <= op <= 0o027: self.A = ch.data
        elif op == 0o030: self.B = v << 16
        elif op == 0o031: self.B = v
        elif op in (0o032, 0o033): self.B = v
        elif 0o034 <= op <= 0o037: self.B = ch.data
        elif op == 0o040: self.B = (B + A) & M32
        elif op == 0o041: self.B = (B - A) & M32
        elif op in (0o042, 0o043, 0o063, 0o073): pass
        elif op == 0o044: self.B = B & A
        elif op == 0o045: self.B = B ^ A
        elif op == 0o046: self.B = B | A
        elif op == 0o047: self.A, self.B = B, A
        elif 0o050 <= op <= 0o053:
            m.log("FP", f"TF{op & 3}: function word {A >> 16:06o} {A & M16:06o}, data word {B:011o}", "FG p. 5, p. 17")
            ch.function(A, B)
        elif 0o054 <= op <= 0o057: ch.call()
        elif op in (0o060, 0o070):                           # enter from console register; clears the flag
            if op == 0o060: self.A = self.creg
            else: self.B = self.creg
            self.cready = False
        elif op in (0o061, 0o071):                           # store into console register; flag sets
            self.creg = A if op == 0o061 else B
            self.cready = True
            self.cout = m.clock + 4 * CONSOLE_BYTE_CLOCKS
        elif op == 0o062: self.A = m.clock & M32
        elif op == 0o072: self.B = m.clock & M32
        elif op == 0o064: self.A = self.lm[A & 0xFFF]
        elif op == 0o065: self.lm[A & 0xFFF] = A
        elif op == 0o066: self.A = self.lm[B & 0xFFF]
        elif op == 0o067: self.lm[B & 0xFFF] = A
        elif op == 0o074: self.B = self.lm[A & 0xFFF]
        elif op == 0o075: self.lm[A & 0xFFF] = B
        elif op == 0o076: self.B = self.lm[B & 0xFFF]
        elif op == 0o077: self.lm[B & 0xFFF] = B
        elif 0o100 <= op <= 0o137: self.B = B >> v           # OURS: zero fill
        elif 0o140 <= op <= 0o177: self.B = (B << (32 - v)) & M32   # count is a 2's complement (FG p. 6)
        elif mn in ("LA4", "LA12"): self.A = v
        elif mn in ("LB4", "LB12"): self.B = v
        elif mn == "LAM": self.A = self.lm[v]
        elif mn == "SAM": self.lm[v] = A
        elif mn == "LBM": self.B = self.lm[v]
        elif mn == "SBM": self.lm[v] = B

        if taken is None:
            self.P = p & 0x7FFF
            return int(clocks.split("-")[-1]) if "-" not in clocks else 4
        self.P = v if taken else p & 0x7FFF
        if clocks == "9":
            return 9
        return 9 if taken else 4                             # "4-branch fall through, 9-branch performed"


class Machine:
    def __init__(self, parcel0_high=True, trace=None):
        self.clock = 0
        self.cm = {}
        self.parcel0_high = parcel0_high
        self.semaphore = [False] * 8
        self.events = []
        self.trace = trace
        self.fp = Foreground(self)
        self.bps = [Background(self, n) for n in range(4)]
        self.eas = [EA(self, bp) for bp in self.bps]
        self.ebs = [EB(self) for _ in range(4)]
        # FG p. 19: each loop runs foreground -> disk and channel nodes -> EA -> EB -> foreground
        self.channels = [Channel(self, n, [self.eas[n], self.ebs[n]]) for n in range(4)]
        self.console = None
        self.bp_credit = 0

    def log(self, who, text, source):
        ev = (self.clock, who, text, source)
        self.events.append(ev)
        if self.trace:
            self.trace(ev)

    def deadstart(self, image):
        """Console deadstart (FG pp. 7-8).  OURS: the instruction memory is loaded here by a direct
        copy; the real per-byte data-ready / echo-with-resume / compare handshake of FG pp. 7-8 is
        NOT modelled.  Channels and clocks are cleared; background processors stop."""
        self.log("console", "deadstart signal to the foreground processor", "FG p. 8 step 1")
        for i, b in enumerate(image):
            self.fp.im[i] = b                       # OURS: direct copy; FG pp. 7-8 steps 2-6 (echo/compare) not modelled
        self.clock = 0                              # "clear all Real time clocks"
        for ch in self.channels:
            ch.busy, ch.pending, ch.data = False, None, 0
        for bp in self.bps:
            bp.status = ST_IDLE                     # "stop the background processor"
        self.log("console", f"{len(image)} bytes copied into instruction memory "
                 "(per-byte echo/compare handshake not modelled)", "OURS: FG pp. 7-8 not modelled")
        self.log("console", "deadstart cleared; foreground processor runs", "FG p. 8 step 7")
        self.fp.P = 0                               # OURS: execution begins at address 0
        self.fp.running = True

    def run(self, max_clocks=50_000_000):
        fp = self.fp
        while self.clock < max_clocks:
            n = fp.step()
            self.clock += n
            self.bp_credit += n
            while self.bp_credit >= BP_CLOCKS_PER_INSTRUCTION:
                self.bp_credit -= BP_CLOCKS_PER_INSTRUCTION
                for bp in self.bps:
                    bp.step()
            for ch in self.channels:
                ch.tick()
            if self.console and not self.console.tick(self):
                return True
        return False
