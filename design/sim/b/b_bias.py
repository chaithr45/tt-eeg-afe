"""B schematic, step 1: the bias generator and the f_L element bias as real circuits (no ideal sources).

What changes from the hand-analysis prototypes, and why:
  * Prototype 3b held the low-threshold PMOS replica's drain 0.4 V below its gate with an ideal source. With
    VREF = 0.45 V that drain sits below ground at most corners (results/b/replica_headroom.md), so it cannot be
    built. The PMOS side is now SOURCE-shifted: the replica's source sits I_s*R_P above VREF (R_P from the
    replica's source down to VREF, fed by a 16x PMOS copy of the unit current) and the replica shares its gate
    with the PMOS elements, whose sources are at VREF. Then VSG(element) = VSG(replica) - I_s*R_P, exactly the
    prototype's relation. The replica stays low-threshold (as 3b) at 1 nA, where |VGS| falls to 0.005 V at
    70 C, ff, so it cannot be diode-connected (replica_headroom.md); a 5-transistor OTA holds its drain at VREF
    (|VDS| = I_s*R_P, about 0.3 V) and drives the shared gate. A standard-threshold PMOS replica could be
    diode-connected, but its subthreshold slope bends between the element's and the replica's current densities
    in the classic models at the fast PMOS corners when cold, and f_L reached 0.65 Hz there (fl_real_try2.md).
  * The NMOS side keeps the prototype's gate shift (element gate I_s*R_N below the replica's gate). The current
    through R_N is supplied by a low-threshold NMOS source follower whose gate is the replica's drain (a
    "level-shifted diode"): the replica carries exactly its 1 nA reference while the follower supplies I_s, so
    a mismatch between the current that enters R_N and the one that leaves it cannot disturb the replica.
  * VREF is raised from 0.45 V (v1) by a resistor in series with v1's diode MR2: the 16x I_s sink at the NMOS
    element's gate sits at VREF + VGS(element), which is VREF - 0.24 V at 70 C, ff (element gate below its source).
  * The bias devices whose mismatch moves f_L are 16x v1's area (owner, 5 Dec): M9, M10, M11, M12 and the I_s
    copies (W and L x4, so W/L and the operating point stay as in v1). The beta multiplier and the I_s copies are
    cascoded (wide-swing cascodes, gate biases from small diode-connected devices), so the supply does not move
    I_s.
  * The 1 nA replica currents come from series-parallel dividers (64:1 and 120:1) fed by copies of the unit current
    made with devices at least 4 um wide (a 0.6 um copy did not track M11 and gave 4 nA at ff, 0 C, classic).

  python3 b/b_bias.py [corner] [vdd] [temp] [classic|continuous]     one operating point, printed
The netlist functions are imported by the other B scripts."""
import os, re, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import spice

NF, PF = 'sky130_fd_pr__nfet_01v8', 'sky130_fd_pr__pfet_01v8'
NFL, PFL = NF + '_lvt', PF + '_lvt'
RX = 'sky130_fd_pr__res_xhigh_po_0p35'

# design values (um); see the docstring
P = dict(LRS=16.0,          # R_S of the beta multiplier, as v1
         LRN=127.0,         # R_N, NMOS element offset (prototype 3b)
         LRP=125.0,         # R_P, PMOS element offset (source shift), tuned in b_fl_real.py
         LREF=60.0,         # VREF series resistor (PTAT drop, flattens VREF against MR2's falling VGS)
         PDEV=PFL,          # PMOS replica / element device
         PMODE='ota',
         RSW='0p35',        # width of R_S's xhigh_po model (0p35, 0p69, 1p41, 2p85); L is scaled to keep the value
         BX=1.0,            # extra linear scale (W and L) of M9-M12 and the I_s copies (mismatch experiments)
         ELS=1, ELP=1)      # test element: units in series and in parallel (same W/L when equal)       # 'ota': replica drain held at VREF by a small OTA that drives the gate; 'diode': drain = gate

def geom(w, nf=1):
    """Junction geometry as Xschem writes it for a one-finger device (0.29 um diffusion length)."""
    return f'ad={w * 0.29:.4g} as={w * 0.29:.4g} pd={2 * (w + 0.29):.4g} ps={2 * (w + 0.29):.4g}'

def mos(name, d, g, s, b, dev, w, l, m=1):
    return f'X{name} {d} {g} {s} {b} {dev} W={w:g} L={l:g} {geom(w)} mult={m} m={m}'

def bias_b(p=None):
    """.subckt bias_b vdd vss vref vbp vbpc vbn vbnc gn gp vbo
    vbp/vbpc, vbn/vbnc: PMOS and NMOS mirror gates and their cascode gates (unit current I_unit per W/L of M11
    (2) or M10 (14)); gn, gp: the NMOS and PMOS element gates; vbo: gate of v1-style PMOS copies (4/2 = I_unit)
    for the OTA, the 40 Hz stage and the pad buffer."""
    p = dict(P, **(p or {}))
    L = ['.subckt bias_b vdd vss vref vbp vbpc vbn vbnc gn gp vbo',
         '* --- beta multiplier, 16x v1 area (W, L x4), cascoded',
         mos('M11', 'p11', 'vbp', 'vdd', 'vdd', PF, 16 * p['BX'], 8 * p['BX']),
         mos('M11c', 'vbp', 'vbpc', 'p11', 'vdd', PF, 16, 2),
         mos('M12', 'p12', 'vbp', 'vdd', 'vdd', PF, 16 * p['BX'], 8 * p['BX']),
         mos('M12c', 'vbn', 'vbpc', 'p12', 'vdd', PF, 16, 2),
         mos('M9c', 'vbp', 'vbnc', 'n9', 'vss', NF, 14, 1, 4),
         mos('M9', 'n9', 'vbn', 'rs', 'vss', NF, 28 * p['BX'], 4 * p['BX'], 8),
         f'XRS rs vss vss sky130_fd_pr__res_xhigh_po_{p["RSW"]} L={p["LRS"] * float(p["RSW"].replace("p", ".")) / 0.35:g} mult=1 m=1',
         mos('M10c', 'vbn', 'vbnc', 'n10', 'vss', NF, 14, 1),
         mos('M10', 'n10', 'vbn', 'vss', 'vss', NF, 28 * p['BX'], 4 * p['BX'], 2),
         '* --- cascode gate biases, I_unit/4 each, diodes at ~20x the current density of the cascodes',
         mos('Mpb', 'vbnc', 'vbp', 'vdd', 'vdd', PF, 4, 8),
         mos('Mnbc', 'vbnc', 'vbnc', 'vss', 'vss', NF, 0.42, 8),
         mos('Mnb', 'vbpc', 'vbn', 'vss', 'vss', NF, 14, 4),
         mos('Mpbc', 'vbpc', 'vbpc', 'mpb', 'vdd', PF, 0.42, 10),      # two in series: W/L 0.021 (one L = 20 device
         mos('Mpbc2', 'mpb', 'vbpc', 'vdd', 'vdd', PF, 0.42, 10),      # has an invalid continuous-library ss bin)
         '* --- start-up (v1\'s, fourteen 0.6/20 devices instead of six: v1\'s chain kept the start-up node at 0.55-0.69 V at ff/fs, 1.98 V, 0 C),',
         '*     also pulls the PMOS cascode gate down',
         *[mos(f'MS1{k}', 'xs' if k == 1 else f's1{k - 1}', 'vss', 'vdd' if k == 14 else f's1{k}', 'vdd', PF, 0.6, 20) for k in range(1, 15)],
         mos('MS2', 'xs', 'vbn', 'vss', 'vss', NF, 7, 1, 4),
         mos('MS3', 'vbp', 'xs', 'vss', 'vss', NF, 0.42, 4),
         mos('MS4', 'vbpc', 'xs', 'vss', 'vss', NF, 0.42, 4),
         '* --- VREF: v1\'s diode MR2 with a series resistor, fed by the current that R_P returns to VREF (I_s - 1 nA);',
         '*     v1\'s MR1 is not needed (it would add I_unit to the supply current)',
         '* --- OTA bias: a v1-style diode (2/2 at I_unit/2, the current density of v1\'s 4/2 at I_unit), so the OTA, 40 Hz',
         '*     stage and buffer copies keep v1\'s 4/2 unit; a 4/2 copy of the 16/8 M11 would carry 1.5 I_unit (different L)',
         mos('Nco', 'vbo', 'vbn', 'vss', 'vss', NF, 28, 4),
         mos('Pdo', 'vbo', 'vbo', 'vdd', 'vdd', PF, 2, 2),
         f'XRref vref vr2 vss {RX} L={p["LREF"]:g} mult=1 m=1',
         mos('MR2', 'vr2', 'vr2', 'vss', 'vss', NF, 7, 1, 12),
         '* --- NMOS element bias: replica (100 x 0.42/16, p-well at VREF) in a level-shifted diode loop',
         mos('Nr', 'xn', 'g1', 'vref', 'vref', NF, 0.42, 16, 100),
         mos('Nf', 'vdd', 'xn', 'g1', 'vss', NFL, 40, 1),
         f'XRN g1 gn vss {RX} L={p["LRN"]:g} mult=1 m=1',
         mos('MsNc', 'gn', 'vbnc', 'nsn', 'vss', NF, 14, 1),
         mos('MsN', 'nsn', 'vbn', 'vss', 'vss', NF, 28 * p['BX'], 4 * p['BX'], 2),
         '*     1 nA into the replica drain: a 62 nA copy (W/L 1.75 against M10\'s 14; W >= 4 um so its threshold tracks M10\'s),',
         '*     then a PMOS divider of 8 parallel : 8 series units (2/2)',
         mos('MdN', 'dn', 'vbn', 'vss', 'vss', NF, 7, 4),
         mos('PdN', 'dn', 'dn', 'vdd', 'vdd', PF, 2, 2, 8),
         *[mos(f'PoN{k}', 'xn' if k == 8 else f'an{k}', 'dn', 'vdd' if k == 1 else f'an{k - 1}', 'vdd', PF, 2, 2) for k in range(1, 9)],
         '* --- PMOS element bias: replica (100 x 0.42/16, own n-well at its source sp), diode-connected, source shifted up',
         mos('MsPc', 'sp', 'vbpc', 'psp', 'vdd', PF, 16, 2),
         mos('MsP', 'psp', 'vbp', 'vdd', 'vdd', PF, 16 * p['BX'], 8 * p['BX']),
         f'XRP sp vref vss {RX} L={p["LRP"]:g} mult=1 m=1',
         *([mos('Pr', 'gp', 'gp', 'sp', 'sp', p['PDEV'], 0.42, 16, 100)] if p['PMODE'] == 'diode' else
           [mos('Pr', 'dpr', 'gp', 'sp', 'sp', p['PDEV'], 0.42, 16, 100),
            '*     the replica\'s drain is held at VREF (so |VDS| = I_s*R_P, saturated at every corner) by a 5-transistor OTA',
            '*     (low-threshold NMOS pair, 50 nA tail) whose output drives the shared gate gp: drain above VREF -> gp up',
            mos('Na', 'oa', 'dpr', 'ta', 'vss', NFL, 4, 2),
            mos('Nb', 'gp', 'vref', 'ta', 'vss', NFL, 4, 2),
            mos('Pa', 'oa', 'oa', 'vdd', 'vdd', PF, 2, 4),
            mos('Pb', 'gp', 'oa', 'vdd', 'vdd', PF, 2, 4),
            mos('Nt', 'ta', 'vbn', 'vss', 'vss', NF, 5.6, 4)]),
         '*     1 nA out of the replica: a 125 nA copy (W/L 0.5 against M11\'s 2; W = 4 um so its threshold tracks M11\'s),',
         '*     then an NMOS divider of 12 parallel : 10 series units (2/2)',
         mos('MdP', 'dp', 'vbp', 'vdd', 'vdd', PF, 4, 8),
         mos('NdP', 'dp', 'dp', 'vss', 'vss', NF, 2, 2, 12),
         *[mos(f'NoP{k}', ('gp' if p['PMODE'] == 'diode' else 'dpr') if k == 1 else f'bp{k - 1}', 'dp', 'vss' if k == 10 else f'bp{k}', 'vss', NF, 2, 2) for k in range(1, 11)],
         'XCREF vref vss sky130_fd_pr__cap_mim_m3_1 W=22.25 L=22.25 MF=2 m=2',
         '.ends bias_b']
    return '\n'.join(L)

def element_test(p=None):
    """Two test elements, each saturated (drain 0.2 V from its source at VREF), as in the prototypes:
    I_F,N from Vsn, I_F,P from Vsp. Their sum over UT gives the element-pair conductance. ELS units in series
    and ELP in parallel make one element (same W/L as one unit when ELS = ELP)."""
    p = dict(P, **(p or {}))
    def el(name, d, g, s, b, dev):
        L = []
        for j in range(p['ELP']):
            for k in range(p['ELS']):
                a = s if k == 0 else f'{name}{j}_{k}'
                z = d if k == p['ELS'] - 1 else f'{name}{j}_{k + 1}'
                L.append(mos(f'{name}{j}{k}', z, g, a, b, dev, 0.42, 16))
        return '\n'.join(L)
    return f'''Edn dn0 0 vref 0 1
Vdn dn0 dne -0.2
Vsn vref sne 0
{el('Ne', 'dne', 'gn', 'sne', 'vref', NF)}
Edp dp0 0 vref 0 1
Vdp dp0 dpe 0.2
Vsp vref spe 0
{el('Pe', 'dpe', 'gp', 'spe', 'vref', p['PDEV'])}'''

PROBES = ('vref', 'vbp', 'vbpc', 'vbn', 'vbnc', 'xb.n9', 'xb.n10', 'xb.rs', 'xb.xn', 'xb.g1', 'gn', 'xb.sp', 'gp', 'xb.p11', 'xb.nsn', 'xb.psp')

def op_body(vdd, p=None):
    return f'''
.option gmin=1e-18 abstol=1e-20 klu
Vdd vdd 0 {vdd}
{bias_b(p)}
XB vdd 0 vref vbp vbpc vbn vbnc gn gp vbo bias_b
{element_test(p)}
.control
op
print {' '.join(f'v({n})' for n in PROBES)} i(vsn) i(vsp) i(vdd) @m.xb.xmsn.msky130_fd_pr__nfet_01v8[id]
.endc'''

def parse(stdout):
    v = {}
    for l in stdout.splitlines():
        m = re.match(r'\s*([@\w.\[\]()]+)\s*=\s*([-+\d.eE]+)', l)
        if m:
            v[m.group(1)] = float(m.group(2))
    return v

if __name__ == '__main__':
    a = sys.argv[1:]
    corner = a[0] if a else 'tt'; vdd = float(a[1]) if len(a) > 1 else 1.8; temp = float(a[2]) if len(a) > 2 else 27
    lib = {'classic': 'ngspice', 'continuous': 'combined'}[a[3] if len(a) > 3 else 'classic']
    r = spice.run(op_body(vdd), corner=corner, temp=temp, name='bias_b_op', lib=spice.lib_path(lib))
    v = parse(r.stdout)
    for k, x in v.items():
        print(f'{k:40s} {x: .6g}')
    if not v:
        print(r.stdout[-3000:], r.stderr[-2000:])
