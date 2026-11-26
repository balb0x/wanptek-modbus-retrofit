#!/usr/bin/env python3
"""Desensamblador 8051 mínimo con recorrido recursivo (para MS51FB9AE)."""
import sys

SFR = {
    0x80: 'P0', 0x81: 'SP', 0x82: 'DPL', 0x83: 'DPH', 0x84: 'RCTRIM0', 0x85: 'RCTRIM1',
    0x86: 'RWK', 0x87: 'PCON', 0x88: 'TCON', 0x89: 'TMOD', 0x8A: 'TL0', 0x8B: 'TL1',
    0x8C: 'TH0', 0x8D: 'TH1', 0x8E: 'CKCON', 0x8F: 'WKCON', 0x90: 'P1', 0x91: 'SFRS',
    0x92: 'CAPCON0', 0x93: 'CAPCON1', 0x94: 'CAPCON2', 0x95: 'CKDIV', 0x96: 'CKSWT',
    0x97: 'CKEN', 0x98: 'SCON', 0x99: 'SBUF', 0x9A: 'SBUF_1', 0x9B: 'EIE', 0x9C: 'EIE1',
    0x9F: 'CHPCON', 0xA0: 'P2', 0xA1: 'AUXR1', 0xA2: 'BODCON0', 0xA3: 'SFR_A3',
    0xA4: 'IAPTRG', 0xA5: 'IAPUEN', 0xA6: 'IAPAL', 0xA7: 'IAPAH', 0xA8: 'IE', 0xA9: 'SADDR',
    0xAA: 'WDCON', 0xAB: 'BODCON1', 0xAC: 'P3M1', 0xAD: 'P3M2', 0xAE: 'IAPFD', 0xAF: 'IAPCN',
    0xB0: 'P3', 0xB1: 'P0M1', 0xB2: 'P0M2', 0xB3: 'P1M1', 0xB4: 'P1M2', 0xB5: 'P2S',
    0xB7: 'IPH', 0xB8: 'IP', 0xB9: 'SADEN', 0xBA: 'SADEN_1', 0xBB: 'SADDR_1', 0xBC: 'I2DAT',
    0xBD: 'I2STAT', 0xBE: 'I2CLK', 0xBF: 'I2TOC', 0xC0: 'I2CON', 0xC1: 'I2ADDR',
    0xC2: 'ADCRL', 0xC3: 'ADCRH', 0xC4: 'T3CON', 0xC5: 'RL3', 0xC6: 'RH3', 0xC7: 'TA',
    0xC8: 'T2CON', 0xC9: 'T2MOD', 0xCA: 'RCMP2L', 0xCB: 'RCMP2H', 0xCC: 'TL2', 0xCD: 'TH2',
    0xCE: 'ADCMPL', 0xCF: 'ADCMPH', 0xD0: 'PSW', 0xD1: 'PWMPH', 0xD2: 'PWM0H', 0xD3: 'PWM1H',
    0xD4: 'PWM2H', 0xD5: 'PWM3H', 0xD6: 'PNP', 0xD7: 'FBD', 0xD8: 'PWMCON0', 0xD9: 'PWMPL',
    0xDA: 'PWM0L', 0xDB: 'PWM1L', 0xDC: 'PWM2L', 0xDD: 'PWM3L', 0xDE: 'PIOCON0',
    0xDF: 'PWMCON1', 0xE0: 'ACC', 0xE1: 'ADCCON1', 0xE2: 'ADCCON2', 0xE3: 'ADCDLY',
    0xE4: 'C0L', 0xE5: 'C0H', 0xE6: 'C1L', 0xE7: 'C1H', 0xE8: 'ADCCON0', 0xE9: 'PICON',
    0xEA: 'PINEN', 0xEB: 'PIPEN', 0xEC: 'PIF', 0xED: 'C2L', 0xEE: 'C2H', 0xEF: 'EIP',
    0xF0: 'B', 0xF1: 'CAPCON3', 0xF2: 'CAPCON4', 0xF3: 'SPCR', 0xF4: 'SPSR', 0xF5: 'SPDR',
    0xF6: 'AINDIDS', 0xF7: 'EIPH', 0xF8: 'SCON_1', 0xF9: 'PDTEN', 0xFA: 'PDTCNT',
    0xFB: 'PMEN', 0xFC: 'PMD', 0xFE: 'EIP1', 0xFF: 'EIPH1',
}
BITS = {0xF8: ['RI_1', 'TI_1', 'RB8_1', 'TB8_1', 'REN_1', 'SM2_1', 'SM1_1', 'SM0_1'],
        0x98: ['RI', 'TI', 'RB8', 'TB8', 'REN', 'SM2', 'SM1', 'SM0'],
        0xA8: ['EX0', 'ET0', 'EX1', 'ET1', 'ES', 'EBOD', 'EADC', 'EA'],
        0x88: ['IT0', 'IE0', 'IT1', 'IE1', 'TR0', 'TF0', 'TR1', 'TF1'],
        0xD0: ['P', 'F1', 'OV', 'RS0', 'RS1', 'F0', 'AC', 'CY']}

def d(a): return SFR.get(a, '0x%02X' % a) if a >= 0x80 else '0x%02X' % a
def bit(b):
    if b < 0x80: return '0x%02X.%d' % (0x20 + (b >> 3), b & 7)
    base = b & 0xF8
    if base in BITS: return BITS[base][b & 7]
    return '%s.%d' % (d(base), b & 7)

def decode(m, pc):
    op = m[pc]; b1 = m[pc + 1] if pc + 1 < len(m) else 0; b2 = m[pc + 2] if pc + 2 < len(m) else 0
    rel = lambda off, n: (pc + n + (off - 256 if off > 127 else off)) & 0xFFFF
    lo, hi = op & 0x0F, op >> 4
    ri = '@R%d' % (op & 1); rn = 'R%d' % (op & 7)
    # (texto, longitud, destinos, tipo) tipo: None, 'jmp', 'call', 'cond', 'ret'
    if lo == 1:
        t = ((pc + 2) & 0xF800) | ((op >> 5) << 8) | b1
        return ('%s 0x%04X' % ('ACALL' if hi & 1 else 'AJMP', t), 2, [t], 'call' if hi & 1 else 'jmp')
    ar = {0x0: 'INC', 0x1: 'DEC', 0x2: 'ADD A,', 0x3: 'ADDC A,', 0x4: 'ORL A,', 0x5: 'ANL A,',
          0x6: 'XRL A,', 0x9: 'SUBB A,', 0xC: 'XCH A,', 0xE: 'MOV A,'}
    if lo >= 4 and hi in ar and not (hi in (0, 1, 0xC, 0xE) and lo == 4) and not (hi == 0xC and lo == 4):
        p = ar[hi]; sp = '' if p.endswith(',') else ' '
        if lo == 4: return (p.replace(',', '') + ' ' + p.split(' ')[1] + '#0x%02X' % b1 if False else '%s%s#0x%02X' % (p, sp, b1), 2, [], None)
        if lo == 5: return ('%s%s%s' % (p, sp, d(b1)), 2, [], None)
        return ('%s%s%s' % (p, sp, ri if lo < 8 else rn), 1, [], None)
    T = {
        0x00: ('NOP', 1), 0x03: ('RR A', 1), 0x04: ('INC A', 1), 0x13: ('RRC A', 1), 0x14: ('DEC A', 1),
        0x22: ('RET', 1), 0x23: ('RL A', 1), 0x32: ('RETI', 1), 0x33: ('RLC A', 1),
        0x73: ('JMP @A+DPTR', 1), 0x83: ('MOVC A,@A+PC', 1), 0x84: ('DIV AB', 1),
        0x93: ('MOVC A,@A+DPTR', 1), 0xA3: ('INC DPTR', 1), 0xA4: ('MUL AB', 1), 0xA5: ('DB 0xA5', 1),
        0xB3: ('CPL C', 1), 0xC3: ('CLR C', 1), 0xC4: ('SWAP A', 1), 0xD3: ('SETB C', 1),
        0xD4: ('DA A', 1), 0xE0: ('MOVX A,@DPTR', 1), 0xE4: ('CLR A', 1), 0xF0: ('MOVX @DPTR,A', 1),
        0xF4: ('CPL A', 1),
    }
    if op in T:
        kind = 'ret' if op in (0x22, 0x32) else ('jmp' if op == 0x73 else None)
        return (T[op][0], 1, [], kind)
    if op == 0x02: t = (b1 << 8) | b2; return ('LJMP 0x%04X' % t, 3, [t], 'jmp')
    if op == 0x12: t = (b1 << 8) | b2; return ('LCALL 0x%04X' % t, 3, [t], 'call')
    if op in (0x10, 0x20, 0x30):
        t = rel(b2, 3); n = {0x10: 'JBC', 0x20: 'JB', 0x30: 'JNB'}[op]
        return ('%s %s,0x%04X' % (n, bit(b1), t), 3, [t], 'cond')
    if op in (0x40, 0x50, 0x60, 0x70, 0x80):
        t = rel(b1, 2); n = {0x40: 'JC', 0x50: 'JNC', 0x60: 'JZ', 0x70: 'JNZ', 0x80: 'SJMP'}[op]
        return ('%s 0x%04X' % (n, t), 2, [t], 'jmp' if op == 0x80 else 'cond')
    if op in (0x42, 0x52, 0x62): n = {0x42: 'ORL', 0x52: 'ANL', 0x62: 'XRL'}[op]; return ('%s %s,A' % (n, d(b1)), 2, [], None)
    if op in (0x43, 0x53, 0x63): n = {0x43: 'ORL', 0x53: 'ANL', 0x63: 'XRL'}[op]; return ('%s %s,#0x%02X' % (n, d(b1), b2), 3, [], None)
    if op in (0x72, 0x82, 0xA0, 0xB0, 0xA2, 0x92, 0xB2, 0xC2, 0xD2):
        n = {0x72: 'ORL C,%s', 0x82: 'ANL C,%s', 0xA0: 'ORL C,/%s', 0xB0: 'ANL C,/%s', 0xA2: 'MOV C,%s',
             0x92: 'MOV %s,C', 0xB2: 'CPL %s', 0xC2: 'CLR %s', 0xD2: 'SETB %s'}[op]
        return (n % bit(b1), 2, [], None)
    if op == 0x74: return ('MOV A,#0x%02X' % b1, 2, [], None)
    if op == 0x75: return ('MOV %s,#0x%02X' % (d(b1), b2), 3, [], None)
    if op in (0x76, 0x77): return ('MOV %s,#0x%02X' % (ri, b1), 2, [], None)
    if 0x78 <= op <= 0x7F: return ('MOV %s,#0x%02X' % (rn, b1), 2, [], None)
    if op == 0x85: return ('MOV %s,%s' % (d(b2), d(b1)), 3, [], None)
    if op in (0x86, 0x87): return ('MOV %s,%s' % (d(b1), ri), 2, [], None)
    if 0x88 <= op <= 0x8F: return ('MOV %s,%s' % (d(b1), rn), 2, [], None)
    if op == 0x90: return ('MOV DPTR,#0x%04X' % ((b1 << 8) | b2), 3, [], None)
    if op in (0xA6, 0xA7): return ('MOV %s,%s' % (ri, d(b1)), 2, [], None)
    if 0xA8 <= op <= 0xAF: return ('MOV %s,%s' % (rn, d(b1)), 2, [], None)
    if op == 0xB4: t = rel(b2, 3); return ('CJNE A,#0x%02X,0x%04X' % (b1, t), 3, [t], 'cond')
    if op == 0xB5: t = rel(b2, 3); return ('CJNE A,%s,0x%04X' % (d(b1), t), 3, [t], 'cond')
    if op in (0xB6, 0xB7): t = rel(b2, 3); return ('CJNE %s,#0x%02X,0x%04X' % (ri, b1, t), 3, [t], 'cond')
    if 0xB8 <= op <= 0xBF: t = rel(b2, 3); return ('CJNE %s,#0x%02X,0x%04X' % (rn, b1, t), 3, [t], 'cond')
    if op == 0xC0: return ('PUSH %s' % d(b1), 2, [], None)
    if op == 0xD0: return ('POP %s' % d(b1), 2, [], None)
    if op == 0xC5: return ('XCH A,%s' % d(b1), 2, [], None)
    if op == 0xD5: t = rel(b2, 3); return ('DJNZ %s,0x%04X' % (d(b1), t), 3, [t], 'cond')
    if op in (0xD6, 0xD7): return ('XCHD A,%s' % ri, 1, [], None)
    if 0xD8 <= op <= 0xDF: t = rel(b1, 2); return ('DJNZ %s,0x%04X' % (rn, t), 2, [t], 'cond')
    if op in (0xE2, 0xE3): return ('MOVX A,%s' % ri, 1, [], None)
    if op == 0xE5: return ('MOV A,%s' % d(b1), 2, [], None)
    if op in (0xE6, 0xE7): return ('MOV A,%s' % ri, 1, [], None)
    if 0xE8 <= op <= 0xEF: return ('MOV A,%s' % rn, 1, [], None)
    if op in (0xF2, 0xF3): return ('MOVX %s,A' % ri, 1, [], None)
    if op == 0xF5: return ('MOV %s,A' % d(b1), 2, [], None)
    if op in (0xF6, 0xF7): return ('MOV %s,A' % ri, 1, [], None)
    if 0xF8 <= op <= 0xFF: return ('MOV %s,A' % rn, 1, [], None)
    if op in (0x05, 0x15): return ('%s %s' % ('INC' if op == 5 else 'DEC', d(b1)), 2, [], None)
    if op in (0x06, 0x07, 0x16, 0x17): return ('%s %s' % ('INC' if op < 0x10 else 'DEC', ri), 1, [], None)
    if 0x08 <= op <= 0x0F or 0x18 <= op <= 0x1F: return ('%s %s' % ('INC' if op < 0x10 else 'DEC', rn), 1, [], None)
    if op == 0xC5: pass
    return ('DB 0x%02X' % op, 1, [], None)

def main():
    m = open(sys.argv[1], 'rb').read()
    end = int(sys.argv[2], 0) if len(sys.argv) > 2 else 0x2100
    entries = [0] + [v for v in range(0x03, 0xA0, 8) if m[v] == 0x02]
    code, todo, calls = {}, list(entries), set()
    while todo:
        pc = todo.pop()
        while pc < end and pc not in code:
            txt, n, tg, kind = decode(m, pc)
            code[pc] = (txt, n, tg, kind)
            for t in tg:
                if t < end: todo.append(t)
                if kind == 'call': calls.add(t)
            if kind in ('jmp', 'ret'): break
            pc += n
    out = []
    pc = 0
    while pc < end:
        if pc in code:
            txt, n, _, _ = code[pc]
            lbl = ('\n; ---- sub_%04X ----\n' % pc) if pc in calls else ''
            out.append('%s%04X: %-9s %s' % (lbl, pc, m[pc:pc + n].hex(' '), txt)); pc += n
        else:
            s = pc
            while pc < end and pc not in code: pc += 1
            blk = m[s:pc]
            if any(b != 0xFF for b in blk):
                for i in range(0, len(blk), 16):
                    out.append('%04X: DB %s' % (s + i, blk[i:i + 16].hex(' ')))
    print('\n'.join(out))
    print('\n; entradas: %s; instrucciones: %d; subrutinas: %d' % (
        ', '.join('0x%04X' % e for e in entries), len(code), len(calls)), file=sys.stderr)

if __name__ == '__main__':
    main()
