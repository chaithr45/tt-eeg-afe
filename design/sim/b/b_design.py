"""B schematic: the revised amplifier as one SPICE netlist, top level with v1's ports (ua0 ua1 rst vdd vss).

Blocks (each a .subckt; device sizes and the reasons for them are in the comments next to each device):
  bias_b   bias generator, VREF and the f_L element gates gn, gp            (b_bias.py)
  ota_b    v1's two-stage Miller OTA with a low-threshold input pair, a degenerated load mirror and a
           2 uA second stage that drives only internal nodes
  afe_b    the capacitive-feedback core: C1, C2, C1', C2' as v1; the complementary f_L elements and the reset
           switches, all with their bodies at VREF (p-well in deep n-well, n-well)
  top      eeg_afe_b_top ua0 ua1 rst vdd vss; until the 40 Hz stage and the pad buffer are designed, ua1 is the
           OTA output (as in v1) so the core can be checked on its own

  python3 b/b_design.py                 prints the netlist
Imported by the B characterisation scripts."""
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE)); sys.path.insert(0, HERE)
import b_bias
from b_bias import mos, NF, PF, NFL, PFL, RX

D = dict(LRD=19.5,      # load-mirror degeneration, xhigh_po, about 112 kOhm (hand.md section 10: gm3*Rd = 2)
         LRZ=6.0,       # Miller-zero resistor, xhigh_po (v1: 3.3)
         M7M=4,         # second-stage current source, multiples of I_unit (v1: 20)
         M6M=1,         # second-stage driver fingers (v1: 4)
         MIRR=NFL,      # load-mirror device: low threshold, so d1 stays low enough for the input pair at 70 C, ff
         MW=42.0, ML=10.0, MS=1,  # load-mirror device W, L, number in series (v1: 7/20 x 3; same gate area, W/L 4.2 for headroom)
         CCM=1,         # Miller capacitor, multiples of 22.25 x 22.25 um (1.0 pF each; v1: 2). With the soft reset the
                        # OTA never runs at unity feedback, so the loop crosses over near GBW/79 and 1 pF is enough
         M6XM=0,        # reset-only parallel second stage, multiples of (M6, M7)
         FULL=0,        # 1: ua1 is the pad buffer output (40 Hz stage and buffer in); 0: ua1 is the OTA output
         RESET='soft',  # 'soft': replica-biased NMOS reset elements (about 50 MOhm); 'hard': minimum NMOS switches (v1);
                        # 'ideal': ideal resistor RSOFT switched by rst (study only)
         RSOFT=70e6)

MIM = 'sky130_fd_pr__cap_mim_m3_1'

def ota_b(d=None):
    d = dict(D, **(d or {}))
    return '\n'.join([
        '.subckt ota_b inn inp out vdd vss vbo rst rstb',
        mos('M5', 't', 'vbo', 'vdd', 'vdd', PF, 4, 2, 8),
        mos('M1', 'd1', 'inn', 't', 't', PFL, 5, 8, 30),
        mos('M2', 'y', 'inp', 't', 't', PFL, 5, 8, 30),
        *[mos(f'M3{k}', 'd1' if k == 1 else f's3{k - 1}', 'd1', 'r3' if k == d['MS'] else f's3{k}', 'vss', d['MIRR'], d['MW'], d['ML'])
          for k in range(1, d['MS'] + 1)],
        f'XRd3 r3 vss vss {RX} L={d["LRD"]:g} mult=1 m=1',
        *[mos(f'M4{k}', 'y' if k == 1 else f's4{k - 1}', 'd1', 'r4' if k == d['MS'] else f's4{k}', 'vss', d['MIRR'], d['MW'], d['ML'])
          for k in range(1, d['MS'] + 1)],
        f'XRd4 r4 vss vss {RX} L={d["LRD"]:g} mult=1 m=1',
        mos('M7', 'out', 'vbo', 'vdd', 'vdd', PF, 4, 2, d['M7M']),
        mos('M6', 'out', 'y', 'vss', 'vss', NF, 5, 2, d['M6M']),
        f'XRz z y vss {RX} L={d["LRZ"]:g} mult=1 m=1',
        f'XCc z out {MIM} W=22.25 L=22.25 MF={d["CCM"]} m={d["CCM"]}',
        *([mos('M7x', 'o7x', 'vbo', 'vdd', 'vdd', PF, 4, 2, d['M7M'] * d['M6XM']), mos('S7x', 'out', 'rstb', 'o7x', 'vdd', PF, 8, 0.15, d['M6XM']),
           mos('M6x', 'o6x', 'y', 'vss', 'vss', NF, 5, 2, d['M6M'] * d['M6XM']), mos('S6x', 'out', 'rst', 'o6x', 'vss', NF, 4, 0.15, d['M6XM'])]
          if d['M6XM'] else []),
        '.ends ota_b'])

def afe_b(d=None):
    d = dict(D, **(d or {}))
    return '\n'.join([
        '.subckt afe_b vin vo1 vdd vss vbo vref rstg rstb gn gp gre',
        f'XC1 inn vin {MIM} W=25.6 L=25.6 MF=9 m=9',
        f'XC2 inn vo1 {MIM} W=8.6 L=8.6 MF=1 m=1',
        '* f_L elements on inn: NMOS in the p-well at VREF (deep n-well), low-threshold PMOS in the n-well at VREF',
        mos('Ne1', 'vo1', 'gn', 'inn', 'vref', NF, 0.42, 16),
        mos('Pe1', 'vo1', 'gp', 'inn', 'vref', PFL, 0.42, 16),
        *({'hard': [mos('SW1', 'inn', 'rstg', 'vo1', 'vref', NF, 0.42, 0.15)],
           'ideal': [f'RS1 inn s1m {d["RSOFT"]:g}', mos('SW1', 's1m', 'rstg', 'vo1', 'vref', NF, 0.42, 0.15)],
           'soft': [mos('Nr1', 'vo1', 'gre', 'inn', 'vref', NF, 0.42, 16)]}[d['RESET']]),
        'XA1 inn inp vo1 vdd vss vbo rstg rstb ota_b',
        f'XC1p inp vss {MIM} W=25.6 L=25.6 MF=9 m=9',
        f'XC2p inp vref {MIM} W=8.6 L=8.6 MF=1 m=1',
        mos('Ne2', 'vref', 'gn', 'inp', 'vref', NF, 0.42, 16),
        mos('Pe2', 'vref', 'gp', 'inp', 'vref', PFL, 0.42, 16),
        *({'hard': [mos('SW2', 'inp', 'rstg', 'vref', 'vref', NF, 0.42, 0.15)],
           'ideal': [f'RS2 inp s2m {d["RSOFT"]:g}', mos('SW2', 's2m', 'rstg', 'vref', 'vref', NF, 0.42, 0.15)],
           'soft': [mos('Nr2', 'vref', 'gre', 'inp', 'vref', NF, 0.42, 16)]}[d['RESET']]),
        '.ends afe_b'])

def gmc_b(d=None):
    """40 Hz first-order low-pass: a 5-transistor OTA follower (low-threshold PMOS pair, about 35 pA tail) loading a
    2.03 pF MIM capacitor (two 30 x 16.6 um, bottom plate to ground). gm = kappa*I_tail/(2 UT) = 0.5 nS for 40 Hz.
    The pair is not linearised: at the part A THD test (1 mVpp at 10 Hz, 79 mVpp at vo1) the follower's input
    difference is under 10 mV peak, inside the pair's linear range; series-diode degeneration needs more headroom
    than VREF + 0.4 V at 1.62 V leaves. The tail current comes from vbn through three ratio steps (32:1, 8:1, 1:1)
    of 2/2 and 2/8 units."""
    d = dict(D, **(d or {}))
    return '\n'.join([
        '.subckt gmc_b in out vdd vss vbn',
        mos('Ng1', 'n1', 'vbn', 'vss', 'vss', NF, 4, 16),                       # I_unit x 0.25/14, about 9 nA
        mos('Pg1', 'n1', 'n1', 'vdd', 'vdd', PF, 2, 2),
        *[mos(f'Pg2{k}', 'n2' if k == 8 else f'p2{k}', 'n1', 'vdd' if k == 1 else f'p2{k - 1}', 'vdd', PF, 2, 8) for k in range(1, 9)],   # /32
        mos('Ng2', 'n2', 'n2', 'vss', 'vss', NF, 2, 2),
        mos('Ng3', 'n3', 'n2', 'q3', 'vss', NF, 2, 8), mos('Ng4', 'q3', 'n2', 'vss', 'vss', NF, 2, 8),   # /8
        mos('Pg3', 'n3', 'n3', 'vdd', 'vdd', PF, 2, 2),
        mos('Pgt', 'tg', 'n3', 'vdd', 'vdd', PF, 2, 2),                          # tail, about 35 pA
        mos('Pga', 'da', 'in', 'tg', 'tg', PFL, 2, 8), mos('Pgb', 'out', 'out', 'tg', 'tg', PFL, 2, 8),
        mos('Nga', 'da', 'da', 'vss', 'vss', NF, 2, 8), mos('Ngb', 'out', 'da', 'vss', 'vss', NF, 2, 8),
        f'XCf out vss {MIM} W=30 L=16.6 MF=2 m=2',
        '.ends gmc_b'])

def buf_b(d=None):
    """Pad buffer: 5-transistor OTA in unity gain (low-threshold PMOS pair, 1.5 uA tail from vbo, 4 x the 4/2 unit),
    stable because the pad's 15 pF is its dominant pole."""
    return '\n'.join([
        '.subckt buf_b in out vdd vss vbo',
        mos('Pbt', 'tb', 'vbo', 'vdd', 'vdd', PF, 4, 2, 4),
        mos('Pba', 'db', 'in', 'tb', 'tb', PFL, 5, 2, 2), mos('Pbb', 'ob', 'out', 'tb', 'tb', PFL, 5, 2, 2),
        mos('Nba', 'db', 'db', 'vss', 'vss', NF, 2, 4), mos('Nbb', 'ob', 'db', 'vss', 'vss', NF, 2, 4),
        'Vbsh ob out 0',
        '.ends buf_b'])

def rstdrv_b():
    """Reset driver: rst from the pin -> a minimum inverter -> a current-starved inverter (about 0.25 uA down,
    0.4 uA up into 0.2 pF of gate capacitance: edges of about 1.5 us) -> rstg, the gate of the reset switches.
    A slow edge sends most of a switch's channel charge to its driven side (vo1 or VREF) rather than to the input
    node. rstb, the inverse that enables the reset-only second stage, comes from rstg through an inverter with a
    low threshold (weak NMOS), so the extra second stage stays on until the switches are fully open."""
    return '\n'.join([
        '.subckt rstdrv_b rst rstg rstb vdd vss vbo vbn vref gre',
        mos('Ni1', 'rn', 'rst', 'vss', 'vss', NF, 0.42, 0.15), mos('Pi1', 'rn', 'rst', 'vdd', 'vdd', PF, 0.84, 0.15),
        mos('Pc2', 'pc2', 'vbo', 'vdd', 'vdd', PF, 4, 2), mos('Pi2', 'rstg', 'rn', 'pc2', 'vdd', PF, 0.84, 0.15),
        mos('Ni2', 'rstg', 'rn', 'nc2', 'vss', NF, 0.42, 0.15), mos('Nc2', 'nc2', 'vbn', 'vss', 'vss', NF, 28, 4),
        mos('Ncg', 'vss', 'rstg', 'vss', 'vss', NF, 5, 5),
        mos('Ni3', 'rstb', 'rstg', 'vss', 'vss', NF, 0.42, 4), mos('Pi3', 'rstb', 'rstg', 'vdd', 'vdd', PF, 2, 0.15),
        '* soft reset: a replica of the reset element (4 units of 0.42/16, p-well and source at VREF) at about 1.9 nA,',
        '* so one unit with the same gate voltage conducts G = I/4/UT, about 1/(55 MOhm); PTAT current over UT: flat in T',
        mos('Nqr', 'qr', 'vbn', 'vss', 'vss', NF, 7, 4),                     # 62 nA
        mos('Pqr', 'qr', 'qr', 'vdd', 'vdd', PF, 2, 2, 8),
        *[mos(f'Pqs{k}', 'vr' if k == 4 else f'q{k}', 'qr', 'vdd' if k == 1 else f'q{k - 1}', 'vdd', PF, 2, 2) for k in range(1, 5)],   # /32: about 1.9 nA
        mos('Nrr', 'vr', 'vr', 'vref', 'vref', NF, 0.42, 16, 4),
        mos('Ncr', 'vref', 'vr', 'vref', 'vref', NF, 10, 12),                   # 1 pF hold capacitor, vr to VREF
        '* gate of the reset elements: vr while rstg is high (transmission gate), ground otherwise',
        mos('Tgn', 'gre', 'rstg', 'vr', 'vss', NF, 0.42, 0.15), mos('Tgp', 'gre', 'rstb', 'vr', 'vdd', PF, 0.42, 0.15),
        mos('Npd', 'gre', 'rstb', 'vss', 'vss', NF, 0.42, 0.15),
        '.ends rstdrv_b'])

def top(p=None, d=None):
    full = (d or {}).get('FULL', D.get('FULL', 0))
    return '\n'.join([b_bias.bias_b(p), ota_b(d), afe_b(d), rstdrv_b(), gmc_b(d), buf_b(d),
                      '.subckt eeg_afe_b_top ua0 ua1 rst vdd vss',
                      'XBIAS vdd vss vref vbp vbpc vbn vbnc gn gp vbo bias_b',
                      'XRST rst rstg rstb vdd vss vbo vbn vref gre rstdrv_b',
                      f'XAFE ua0 {"vo1" if full else "ua1"} vdd vss vbo vref rstg rstb gn gp gre afe_b',
                      *(['XGMC vo1 vf vdd vss vbn gmc_b', 'XBUF vf ua1 vdd vss vbo buf_b'] if full else []),
                      '.ends eeg_afe_b_top'])

if __name__ == '__main__':
    print(top())
