"""B hand analysis, check 1: can a bias-tracked feedback element hold f_L in a window over PVT?

Why: in v1 f_L = 1/(2 pi R0 C2) follows the pseudo-resistor's zero-bias resistance R0, which falls about
100x from 0 to 70 C (f_L 0.0013 to 2.6 Hz, table A). B needs 0.05-0.3 Hz over 0-70 C, all corners and
Monte Carlo 3 sigma. With C2 = 154 fF the element's conductance must be G = 2 pi f_L C2 = 1.2e-13 S at
0.12 Hz (the geometric centre of the window): in weak inversion at VDS = 0, G = I_F / UT, so the element's
forward current must be I_F = G UT = 3 fA. No reference current that small can be generated directly (one
minimum junction leaks 70 fA at 70 C), so the element is a scaled copy of a replica run at 0.1 uA, with its
gate moved by a PTAT voltage drop:

  I_F = I_rep * (W/L)_pr / (W/L)_rep * exp(-dV / (n UT)),     dV = I_s * R

I_rep and I_s are mirrored from the v1 bias (an NMOS beta multiplier, I_unit = n UT ln(4) / R_S), and R is
the same resistor type as R_S, so dV / (n UT) = (R / R_S) ln 4 * (mirror ratio): the exponent does not depend
on temperature, and the resistor's process spread cancels in it. What is left: f_L ~ n / R_S (process and the
resistor's temperature coefficient), the n of the replica against the element, and mismatch.

Both devices are NMOS in an isolated p-well tied to VREF (deep n-well), sources at VREF, so the element's
junctions all go to VREF and cannot pull the input off its bias (LOG.md, 5 Dec: v1's drift).

Prototype (schematic, v1 bias generator): replica W/L = 2/4 at I_rep = 0.1 uA; element W/L = 0.42/4;
I_s = 0.5 uA through R = xhigh_po, W = 0.35, L = LR. Measured: the element's forward current with its source
at VREF and drain 0.2 V above (saturated: the source current is I_F, the drain junction current goes to the
p-well). f_L = I_F / UT / (2 pi C2).

  python3 b/b_fl_element.py [LR_um] [--v1 | --fixed-bias] [--mc N]   (default: prototype 2, LR 108 um, no Monte Carlo)
  --fixed-bias: prototype 2 with ideal, fixed bias currents and VREF, to split the Monte Carlo spread
  --complementary: prototype 3, NMOS plus low-threshold PMOS element (each half the conductance), R_P = LRP
  --complementary-shift: prototype 3b, as 3 but the PMOS replica's drain held 0.4 V below its gate
  --prep F, --lrp L, --tag T: PMOS replica current fraction, R_P length, and a suffix for the result files
Writes ../results/b/fl_element.json and fl_element.md (fl_element_v1.* for prototype 1)"""
import json, os, re, sys
from concurrent.futures import ProcessPoolExecutor
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import spice

OUT = os.path.join(spice.SIM_DIR, '..', 'results', 'b')
os.makedirs(OUT, exist_ok=True)
CORNERS = ('tt', 'ff', 'ss', 'fs', 'sf'); VDDS = (1.62, 1.8, 1.98); TEMPS = (0, 27, 37, 50, 70)
LIBS = ('ngspice', 'combined')
C2 = 153.699e-15
KB_Q = 1.380649e-23 / 1.602176634e-19
NF = 'sky130_fd_pr__nfet_01v8'; PF = 'sky130_fd_pr__pfet_01v8'

def geom(w):
    """Junction geometry as Xschem writes it for a one-finger device (0.29 um diffusion length)."""
    return f'ad={w * 0.29:.4g} as={w * 0.29:.4g} pd={2 * (w + 0.29):.4g} ps={2 * (w + 0.29):.4g}'

def bias_subckt():
    t = open(spice.XSCHEM_NETLIST).read()
    b = re.search(r'\.subckt bias .*?\.ends', t, re.S).group(0)
    return re.sub(r'^XCREF (\S+) (\S+) .*$', r'CREF \1 \2 2.0e-12', b, flags=re.M)

LRP = 112.0   # um, the PMOS element's offset resistor (prototype 3)
PREP = 0.002  # PMOS replica current as a fraction of I_unit (prototype 3; 3b: 1e-4)
FIXED = {'ngspice': (5.037443e-07, 0.4529028), 'combined': (3.909055e-07, 0.4428208)}   # tt 1.8 V 27 C, prototype 2

def netlist(lr, v=2, lib='ngspice'):
    """v=1: first prototype (simple PMOS/NMOS mirrors, replica 2/4 at 0.1 uA, element 0.42/4).
    v=2: ideal current mirrors (CCCS from the beta multiplier's own branch current), replica 42/16 (100 units)
    at I_unit/500, element 0.42/16, I_s = I_unit through R: the element and the PTAT generator alone,
    without the supply sensitivity of simple mirrors (cascoded mirrors are the schematic-phase job)."""
    if v == 1:
        return f'''
{bias_subckt()}
XB vdd 0 vbp vref bias
XPd nd vbp vdd vdd {PF} W=4 L=2 {geom(4)}
XNd nd nd 0 0 {NF} W=2 L=4 {geom(2)}
XPa g1 vbp vdd vdd {PF} W=4 L=2 {geom(4)}
XPb g1 vbp vdd vdd {PF} W=4 L=10 {geom(4)}
XNr g1 g1 vref vref {NF} W=2 L=4 {geom(2)}
XR g1 g2 0 sky130_fd_pr__res_xhigh_po_0p35 L={lr} mult=1 m=1
XNs g2 nd 0 0 {NF} W=2 L=4 {geom(2)}
Es s 0 vref 0 1
Ed d 0 vref 0 1
Vdd2 dd d 0.2
Vs s ss 0
XNe dd g2 ss vref {NF} W=0.42 L=4 {geom(0.42)}
'''
    if v == 4:
        # Monte Carlo split: prototype 2 with fixed, mismatch-free bias currents and VREF (their tt, 1.8 V, 27 C
        # values in prototype 2): what is left is the replica, the element and R
        iu, vr = FIXED[lib]
        return f'''
Vref vref 0 {vr}
Irep vdd g1 dc {iu * 0.002:.6g}
Isup vdd g1 dc {iu:.6g}
Is g2 0 dc {iu:.6g}
XNr g1 g1 vref vref {NF} W=0.42 L=16 {geom(0.42)} mult=100 m=100
XR g1 g2 0 sky130_fd_pr__res_xhigh_po_0p35 L={lr} mult=1 m=1
Es s 0 vref 0 1
Ed d 0 vref 0 1
Vdd2 dd d 0.2
Vs s ss 0
XNe dd g2 ss vref {NF} W=0.42 L=16 {geom(0.42)}
'''
    if v in (3, 5):
        # complementary element: the NMOS of prototype 2 plus a low-threshold PMOS in an n-well at VREF, each set for
        # half the conductance; the PMOS replica (100 units, source at VREF) carries I_unit/500 and the PMOS
        # element's gate sits I_unit*R_P ABOVE the replica's gate. R (NMOS) = LR, R_P = LRP (module constant).
        b = '\n'.join(l for l in bias_subckt().splitlines() if not l.lower().startswith(('.subckt', '.ends', '*.pininfo')))
        b = re.sub(r'\bvss\b', '0', b).replace('XRS 0 rs 0', 'XRS vsm rs 0') + '\nVum vsm 0 0'
        PL = 'sky130_fd_pr__pfet_01v8_lvt'
        if v == 3:     # diode-connected PMOS replica
            PREPLICA = f'''Fsnkp gp1 0 Vum {1 + PREP}
Fsrcp vdd gp2 Vum 1
XPr gp1 gp1 vref vref {PL} W=0.42 L=16 {geom(0.42)} mult=100 m=100'''
        else:          # prototype 3b: the replica's drain is held 0.4 V below its gate (an ideal level shift here,
                       # a PMOS source follower in silicon), so the drain junction cannot forward-bias when the
                       # low-threshold PMOS needs its gate above its source (fast, hot corners)
            PREPLICA = f'''Fsnkp drp 0 Vum {PREP}
Vshp drs drp 0.4
Eshp gp1 0 drs 0 1
Fsrcp vdd gp2 Vum 1
XPr drp gp1 vref vref {PL} W=0.42 L=16 {geom(0.42)} mult=100 m=100'''
        return f'''
{b}
Frep vdd g1 Vum 0.002
Fsup vdd g1 Vum 1
Fs g2 0 Vum 1
XNr g1 g1 vref vref {NF} W=0.42 L=16 {geom(0.42)} mult=100 m=100
XR g1 g2 0 sky130_fd_pr__res_xhigh_po_0p35 L={lr} mult=1 m=1
{PREPLICA}
XRP gp2 gp1 0 sky130_fd_pr__res_xhigh_po_0p35 L={LRP} mult=1 m=1
Es s 0 vref 0 1
Ed d 0 vref 0 1
Vdd2 dd d 0.2
Vs s ss 0
XNe dd g2 ss vref {NF} W=0.42 L=16 {geom(0.42)}
Edp dpp 0 vref 0 1
Vdp dpp dp 0.2
Vsp s sps 0
XPe dp gp2 sps vref {PL} W=0.42 L=16 {geom(0.42)}
'''
    # the bias generator flattened to the top level, with an ammeter in series with R_S
    b = '\n'.join(l for l in bias_subckt().splitlines() if not l.lower().startswith(('.subckt', '.ends', '*.pininfo')))
    b = re.sub(r'\bvss\b', '0', b).replace('XRS 0 rs 0', 'XRS vsm rs 0') + '\nVum vsm 0 0'
    return f'''
{b}
* ideal mirrors of the unit current (the current through R_S): I_rep = I_unit/500 into the replica,
* I_s = I_unit through R from g1 to g2
Frep vdd g1 Vum 0.002
Fsup vdd g1 Vum 1
Fs g2 0 Vum 1
XNr g1 g1 vref vref {NF} W=0.42 L=16 {geom(0.42)} mult=100 m=100
XR g1 g2 0 sky130_fd_pr__res_xhigh_po_0p35 L={lr} mult=1 m=1
Es s 0 vref 0 1
Ed d 0 vref 0 1
Vdd2 dd d 0.2
Vs s ss 0
XNe dd g2 ss vref {NF} W=0.42 L=16 {geom(0.42)}
'''

def job(a):
    lib, corner, vdd, temp, lr = a[:5]
    ver = a[5] if len(a) > 5 else 2
    seed = a[6] if len(a) > 6 else None
    spice.WORK = os.path.join(spice.SIM_DIR, 'work', f'bfl_{os.getpid()}'); os.makedirs(spice.WORK, exist_ok=True)
    base = dict(models=lib, corner=corner, vdd=vdd, temp=temp, lr_um=lr, version=ver, seed=seed)
    body = f'''
.option gmin=1e-18 abstol=1e-20 klu{" seed=" + str(seed) if seed is not None else ""}
Vdd vdd 0 {vdd}
{netlist(lr, ver, lib)}
.control
op
print i(vs) {'i(vsp) v(gp1) v(gp2)' if ver in (3, 5) else ''} v(vref) v(g1) v(g2) i(vdd)
.endc'''
    try:
        r = spice.run(body, corner=corner, temp=temp, name=f'bfl_{lib}_{corner}_{vdd}_{temp}_{seed}', quiet=True, lib=spice.lib_path(lib))
        v = {l.split('=')[0].strip(): float(l.split('=')[1]) for l in r.stdout.splitlines() if re.match(r'\s*[iv]\(.*=', l)}
        ut = KB_Q * (temp + 273.15)
        i_f = -v['i(vs)']                       # current out of the element's source into Vs (sign: into + node)
        g = abs(i_f) / ut
        if ver in (3, 5):
            base.update(i_f_n_a=abs(i_f), i_f_p_a=abs(v['i(vsp)']), gp1=v['v(gp1)'], gp2=v['v(gp2)'])
            g = (abs(i_f) + abs(v['i(vsp)'])) / ut
        base.update(i_f_a=i_f, g_s=g, f_l_hz=g / (2 * np.pi * C2), vref=v['v(vref)'], g1=v['v(g1)'], g2=v['v(g2)'],
                    dv=v['v(g1)'] - v['v(g2)'], vgs_rep=v['v(g1)'] - v['v(vref)'], idd_ua=-v['i(vdd)'] * 1e6,
                    pmos_headroom_v=vdd - v['v(g1)'])
    except Exception as e:
        base['error'] = repr(e)[:200]
    return base

if __name__ == '__main__':
    lr = float(sys.argv[1]) if len(sys.argv) > 1 and not sys.argv[1].startswith('-') else 108.0
    ver = 1 if '--v1' in sys.argv else (4 if '--fixed-bias' in sys.argv else (3 if '--complementary' in sys.argv else (5 if '--complementary-shift' in sys.argv else 2)))
    if '--prep' in sys.argv:
        PREP = float(sys.argv[sys.argv.index('--prep') + 1])
    if '--lrp' in sys.argv:
        LRP = float(sys.argv[sys.argv.index('--lrp') + 1])
    if '--tag' in sys.argv:
        TAG_EXTRA = '_' + sys.argv[sys.argv.index('--tag') + 1]
    else:
        TAG_EXTRA = ''
    nmc = int(sys.argv[sys.argv.index('--mc') + 1]) if '--mc' in sys.argv else 0
    J = [] if ver == 4 else [(l, c, d, t, lr, ver) for l in LIBS for c in CORNERS for d in VDDS for t in TEMPS]
    J += [(l, 'tt_mm', 1.8, 27, lr, ver, s) for l in LIBS for s in range(1, nmc + 1)]
    with ProcessPoolExecutor(max_workers=os.cpu_count() or 2) as ex:
        rows = list(ex.map(job, J))
    tag = {1: '_v1', 2: '', 3: '_complementary', 4: '_fixedbias', 5: '_complementary_shift'}[ver] + TAG_EXTRA
    json.dump(dict(pdk='open_pdks sky130 0fe599b2', c2_f=C2, lr_um=lr, version=ver, lrp_um=LRP if ver in (3, 5) else None,
                   prep=PREP if ver in (3, 5) else None, rows=rows),
              open(os.path.join(OUT, f'fl_element{tag}.json'), 'w'), indent=1)
    mc = [r for r in rows if r.get('seed') is not None and 'error' not in r]
    rows = [r for r in rows if r.get('seed') is None]
    ok = [r for r in rows if 'error' not in r]
    pname = {1: '1', 2: '2', 3: '3', 4: '2 with fixed bias currents', 5: '3b'}[ver]
    L = [f'# f_L element prototype {pname} (schematic simulation, DC): R = xhigh_po L = {lr:g} um' + (f', R_P = {LRP:g} um, PMOS replica at {PREP:g} x I_unit' if ver in (3, 5) else '') + '\n',
         'Generated by `design/sim/b/b_fl_element.py`. f_L = I_F / UT / (2 pi C2), C2 = 153.7 fF. Cells: f_L in Hz at '
         '0 / 27 / 37 / 50 / 70 °C.\n']
    for lib in LIBS:
        R = [r for r in ok if r['models'] == lib]
        if not R:
            continue
        f = [r['f_l_hz'] for r in R]
        L.append(f'\n**{"classic" if lib == "ngspice" else "continuous"} models:** f_L {min(f):.3g} to {max(f):.3g} Hz '
                 f'(ratio {max(f) / min(f):.2f}); dV {min(r["dv"] for r in R):.3f} to {max(r["dv"] for r in R):.3f} V; '
                 f'PMOS headroom at g1 at least {min(r["pmos_headroom_v"] for r in R):.2f} V\n')
        L.append('| Corner | VDD (V) | f_L (Hz) |\n|---|---|---|')
        for c in CORNERS:
            for d in VDDS:
                x = sorted([r for r in R if r['corner'] == c and r['vdd'] == d], key=lambda r: r['temp'])
                L.append(f'| {c} | {d:g} | ' + ' / '.join(f'{r["f_l_hz"]:.3g}' for r in x) + ' |')
    for lib in LIBS:
        M = [np.log(r['f_l_hz']) for r in mc if r['models'] == lib]
        if M:
            mu, sd = np.mean(M), np.std(M)
            L.append(f'\n**Mismatch Monte Carlo, {"classic" if lib == "ngspice" else "continuous"} models (tt, 1.8 V, 27 °C, '
                     f'{len(M)} samples):** median f_L {np.exp(np.median(M)):.3g} Hz; sigma of ln f_L {sd:.3f}, so 3 sigma is a '
                     f'factor {np.exp(3 * sd):.2f} each way; sample range {np.exp(min(M)):.3g} to {np.exp(max(M)):.3g} Hz\n')
    errs = [r for r in rows if 'error' in r]
    if errs:
        L.append(f'\n{len(errs)} runs failed: ' + '; '.join(f'{r["models"]} {r["corner"]} {r["vdd"]} {r["temp"]}' for r in errs[:5]))
    open(os.path.join(OUT, f'fl_element{tag}.md'), 'w').write('\n'.join(L) + '\n')
    print('\n'.join(L))
