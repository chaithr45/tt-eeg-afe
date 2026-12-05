"""Characterisation A7: where does the amplifier's DC bias end up, and does it still amplify there?

Why: a 60 s control run (no input) at fs, 1.98 V, 70 C with the continuous models drove the output onto
the bottom rail after about 20 s, although the 5 s DC check at the same corner was within 3 mV of VREF
(LOG.md, 5 Dec). A first scan of 60 s runs at 50 and 70 C was stopped after 8 of 60 runs: 60 s cannot
show a drift that takes 20 minutes at 27 C, and quiet runs at 1.62 V took over an hour each.

What the pieces show (LOG.md, 5 Dec): both amplifier inputs leak to the substrate through the n+ junctions
of the NMOS reset switches (XSW1/XSW2 and XS1-XS3 inside each pseudo-resistor: four junctions on each input
node, one on each internal node). The PMOS pseudo-resistor can only supply that current with a large
voltage across it, because in each series pair the device conducting in the reverse direction sits at
VGS = 0 and the rest has to come from a forward-biased drain junction. So both inputs settle far below
VREF (continuous, tt, 27 C: 0.058 V against VREF 0.443 V). How fast depends on the leakage: about 20
minutes at 27 C, seconds at 70 C. Whether the amplifier still works then depends on the corner.

Two parts:
  op    DC equilibrium of the full circuit with the real (nonlinear) pseudo-resistors, reset low, no
        input; then AC from 1 mHz to 100 kHz around THAT operating point: gain at 10 Hz, f_L, f_H.
        This is the amplifier after its inputs have drifted. Grid: 5 corners x 1.62/1.8/1.98 V x
        0/27/37/50/70 C, both model sets, schematic and post-layout (300 conditions, ~5 s each).
  tran  long transients (no input, power-up reset released at 0.3 s, 30 min unless given, step limit 0.5 s) at
        tt/1.8 V and the worst op conditions: they check that the op is where the circuit really goes,
        and give the time scale (when the input common mode is 100 mV and 300 mV below VREF).

verify  a 60 s transient that starts from each operating point: a DC solution the circuit moves away from is
        not where it settles. This matters for the classic models on the schematic: at 0-37 C the DC solver
        returns inputs at about 0.24 V with the output on the rail, but a 600 s transient at tt/1.8 V/37 C
        settles with the output 6 mV from VREF, and a transient started near that DC solution leaves it
        within 30 s (LOG.md). Rows that fail this check are reported as such and left out of the worst cases.

"Works after drift" = output within 100 mV of VREF and gain at 10 Hz within 1 dB of the typical value
(37.8 dB). The numbers are reported, not just the verdict.

  python3 char/char_dchold.py op
  python3 char/char_dchold.py verify [view,lib ...]   (after op: 60 s transient from each operating point)
  python3 char/char_dchold.py tran [lib,corner,vdd,temp[,tstop_s] ...]
  python3 char/char_dchold.py report
Writes ../results/char/dchold_op.json, dchold_tran.json and dchold.md"""
import json, os, re, sys, time
from concurrent.futures import ProcessPoolExecutor
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE)); sys.path.insert(0, HERE)
import spice, tb_postlayout as tp
import char_tran as ct

OUT = os.path.join(spice.SIM_DIR, '..', 'results', 'char')
PDK = 'open_pdks sky130 0fe599b2afb6708d281543108caf8310912f54af'
CORNERS = ('tt', 'ff', 'ss', 'fs', 'sf'); VDDS = (1.62, 1.8, 1.98); TEMPS = (0, 27, 37, 50, 70)
LIBS = ('ngspice', 'combined'); VIEWS = ('schematic', 'layout')
G_TYP_DB = 37.8
TR_TIMES = (1, 10, 30, 60, 120, 300, 600, 900, 1200, 1800, 3600)
LIBNAME = {'ngspice': 'classic', 'combined': 'continuous'}

def _work(tag):
    spice.WORK = os.path.join(spice.SIM_DIR, 'work', f'{tag}_{os.getpid()}')
    os.makedirs(spice.WORK, exist_ok=True)

def _clean(name):
    for f2 in os.listdir(spice.WORK):
        if name in f2:
            try: os.remove(os.path.join(spice.WORK, f2))
            except OSError: pass

def op_job(a):
    view, lib, corner, vdd, temp = a
    base = dict(view=view, models=lib, corner=corner, vdd=vdd, temp=temp)
    _work('dchop')
    name = f'dchop_{view}_{lib}_{corner}_{vdd}_{temp}'
    try:
        fn = ct._netlist(view); n = tp.NODES[view]
        body = f'''
.option gmin=1e-15 abstol=1e-15 klu
.include {fn}
Vdd vdd 0 {vdd}
Vin src 0 dc 0 ac 1
Vrst rst 0 0
{tp.ENV.format(cell=n['cell'])}
.nodeset v({n['inn']})=0.43 v({n['inp']})=0.43 v(ua1)=0.43
.control
op
print v(ua1) v({n['inn']}) v({n['inp']}) v({n['vref']})
ac dec 20 1m 100k
wrdata {name}.txt v(ua1)
.endc'''
        r = spice.run(body, corner=corner, temp=temp, name=name, quiet=True, lib=spice.lib_path(lib))
        vals = {l.split('=')[0].strip(): float(l.split('=')[1]) for l in r.stdout.splitlines() if re.match(r'\s*v\(.*=', l)}
        base.update(out=vals[f'v(ua1)'], inn=vals[f'v({n["inn"]})'], inp=vals[f'v({n["inp"]})'], vref=vals[f'v({n["vref"]})'])
        d = spice.load(f'{name}.txt'); f = d[:, 0]; g = np.abs(d[:, 1] + 1j * d[:, 2])
        g10 = float(np.interp(1.0, np.log10(f), g))
        k = np.where(g >= g10 / np.sqrt(2))[0]
        base.update(gain_10hz_db=float(20 * np.log10(g10)),
                    f_l_hz=float(f[k[0]]) if len(k) and k[0] > 0 else None,
                    f_h_hz=float(f[k[-1]]) if len(k) and k[-1] < len(f) - 1 else None)
        base['out_minus_vref_mv'] = (base['out'] - base['vref']) * 1e3
        base['input_cm_below_vref_mv'] = (base['vref'] - (base['inn'] + base['inp']) / 2) * 1e3
        base['works'] = bool(abs(base['out_minus_vref_mv']) < 100 and abs(base['gain_10hz_db'] - G_TYP_DB) < 1)
    except Exception as e:
        base['error'] = repr(e)[:300]
    _clean(name)
    return base

def verify_job(a):
    """Is the operating point a state the circuit stays in? 60 s transient that starts FROM the DC solution
    (no uic: ngspice's initial point is the same operating point), no input, reset low. Stable = output and
    both inputs move less than 20 mV in 60 s."""
    view, lib, corner, vdd, temp = a
    base = dict(view=view, models=lib, corner=corner, vdd=vdd, temp=temp)
    _work('dchvf')
    name = f'dchvf_{view}_{lib}_{corner}_{vdd}_{temp}'
    try:
        fn = ct._netlist(view); n = tp.NODES[view]
        body = f'''
.option {ct.OPTS_LONG}
.include {fn}
Vdd vdd 0 {vdd}
Vin src 0 0
Vrst rst 0 0
{tp.ENV.format(cell=n['cell'])}
.nodeset v({n['inn']})=0.43 v({n['inp']})=0.43 v(ua1)=0.43
.control
tran 1m 60 0 0.5
wrdata {name}.txt v(ua1) v({n['inn']}) v({n['inp']}) v({n['vref']})
.endc'''
        spice.run(body, corner=corner, temp=temp, name=name, quiet=True, lib=spice.lib_path(lib))
        d = spice.load(f'{name}.txt')
        mv = lambda k: float(abs(d[-1, 1 + 2 * k] - d[0, 1 + 2 * k]) * 1e3)
        base.update(v_out_move_60s_mv=mv(0), v_inn_move_60s_mv=mv(1), v_inp_move_60s_mv=mv(2),
                    out_start=float(d[0, 1]), out_60s=float(d[-1, 1]))
        base['op_stable'] = bool(max(mv(0), mv(1), mv(2)) < 20)
    except Exception as e:
        base['error'] = repr(e)[:300]
    _clean(name)
    return base

def tran_job(a):
    lib, corner, vdd, temp, tstop = a
    base = dict(view='schematic', models=lib, corner=corner, vdd=vdd, temp=temp, tstop_s=tstop)
    _work('dchtr')
    name = f'dchtr_{lib}_{corner}_{vdd}_{temp}'
    t0 = time.time()
    try:
        fn = ct._netlist('schematic'); n = tp.NODES['schematic']
        body = f'''
.option {ct.OPTS_LONG}
.include {fn}
Vdd vdd 0 PWL(0 0 100u {vdd})
Vin src 0 0
Vrst rst 0 PWL({ct.rst_powerup(vdd)})
{tp.ENV.format(cell=n['cell'])}
.ic v({n['inn']})=0.45 v({n['inp']})=0.45 v(ua1)=0.45
.control
tran 1m {tstop} 0 0.5 uic
wrdata {name}.txt v(ua1) v({n['inn']}) v({n['inp']}) v({n['vref']})
.endc'''
        spice.run(body, corner=corner, temp=temp, name=name, quiet=True, lib=spice.lib_path(lib))
        d = spice.load(f'{name}.txt'); t = d[:, 0]
        cols = dict(out=d[:, 1], inn=d[:, 3], inp=d[:, 5], vref=d[:, 7])
        for k, y in cols.items():
            base[k] = {str(x): float(np.interp(x, t, y)) for x in TR_TIMES if x <= t[-1]}
        cm_below = cols['vref'] - (cols['inn'] + cols['inp']) / 2
        for mv in (100, 300):
            k = np.where((t > ct.TRST) & (cm_below > mv * 1e-3))[0]
            base[f't_cm_{mv}mv_s'] = float(t[k[0]]) if len(k) else None
        dev = np.abs(cols['out'] - cols['vref'])
        k = np.where((t > ct.TRST + 1) & (dev > 0.1))[0]
        base['t_out_100mv_s'] = float(t[k[0]]) if len(k) else None
        base['t_end_s'] = float(t[-1])
    except Exception as e:
        base['error'] = repr(e)[:300]
    base['sec'] = round(time.time() - t0)
    _clean(name)
    return base

def suspect(r):
    """A DC solution that is not where the circuit settles: either checked and left by a 60 s transient
    (op_stable False), or not yet checked but with the signature of the checked ones (classic schematic only:
    inputs less than 300 mV below VREF with the output more than 300 mV below it; every checked solution with
    this signature was left within 60 s, LOG.md)."""
    if r.get('op_stable') is False:
        return True
    if r.get('op_stable') is None and r['input_cm_below_vref_mv'] < 300 and r['out_minus_vref_mv'] < -300:
        return True
    return False

def render():
    L = ['# DC bias after the inputs drift: where the amplifier settles with no input, and whether it still amplifies there\n',
         'Generated by `design/sim/char/char_dchold.py` (schematic and post-layout simulation; MIM capacitors ideal; no n-well '
         'to substrate diodes, which neither netlist contains). With no input, both amplifier inputs leak to the substrate '
         'through the n+ junctions of the NMOS reset switches, and the PMOS pseudo-resistors can only resupply that current '
         'with a large voltage across them, so the inputs settle far below VREF. The table gives that settled state (DC '
         'operating point with the real pseudo-resistors) and the AC response around it. Works = output within 100 mV of '
         f'VREF and 10 Hz gain within 1 dB of {G_TYP_DB} dB. With the classic models the DC solver returns, on the schematic at '
         '0–37 °C only, a state with the inputs about 0.24 V and the output on the rail; transients started from it leave it '
         '(the output returns to VREF within 60 s), and a 600 s transient from power-up at tt/1.8 V/37 °C settles with the '
         'output 6 mV from VREF, so those solutions are left out (LOG.md).\n']
    fo = os.path.join(OUT, 'dchold_op.json')
    if os.path.exists(fo):
        rows = json.load(open(fo))['rows']
        ok = [r for r in rows if 'error' not in r]
        for view in VIEWS:
            for lib in LIBS:
                R = [r for r in ok if r['view'] == view and r['models'] == lib]
                if not R:
                    continue
                unst = [r for r in R if suspect(r)]
                V = [r for r in R if not suspect(r)]
                bad = [r for r in V if not r['works']]
                L.append(f'\n**{"Schematic" if view == "schematic" else "Post-layout"}, {LIBNAME[lib]} models: the amplifier '
                         f'does not work after the drift in {len(bad)} of {len(V)} conditions**'
                         + (' (' + ', '.join(f'{r["corner"]} {r["vdd"]:g} V {r["temp"]} °C' for r in bad[:12])
                            + (' …' if len(bad) > 12 else '') + ')' if bad else '')
                         + (f'; in {len(unst)} more the DC solution is not a state the circuit stays in (marked *unstable op*, '
                            f'left out; {sum(1 for r in unst if r.get("op_stable") is False)} of them checked by a 60 s transient, '
                            'the rest share their signature)' if unst else '') + '\n')
                L.append('Cells: input common mode below VREF (mV) / output minus VREF (mV) / gain at 10 Hz (dB) / f_L (Hz, – below '
                         '1 mHz); **FAIL** where it does not work; ✓ where a 60 s transient started from the solution stays there.\n')
                L.append('| Corner | VDD (V) | ' + ' | '.join(f'{t} °C' for t in TEMPS) + ' |\n|---|---|' + '---|' * len(TEMPS))
                for c in CORNERS:
                    for d in VDDS:
                        cells = []
                        for t in TEMPS:
                            x = [r for r in R if r['corner'] == c and r['vdd'] == d and r['temp'] == t]
                            if not x:
                                cells.append('–'); continue
                            r = x[0]; fl = '–' if r['f_l_hz'] is None else f'{r["f_l_hz"]:.2g}'
                            if r.get('op_stable') is False:
                                mv = max(r['v_out_move_60s_mv'], r['v_inn_move_60s_mv'], r['v_inp_move_60s_mv'])
                                cells.append(f'*unstable op* (moves {mv:.0f} mV in 60 s)'); continue
                            if suspect(r):
                                cells.append('*unstable op* (signature, not checked)'); continue
                            chk = ' ✓' if r.get('op_stable') else ''
                            cells.append(f'{r["input_cm_below_vref_mv"]:.0f} / {r["out_minus_vref_mv"]:.0f} / '
                                         f'{r["gain_10hz_db"]:.1f} / {fl}' + ('' if r['works'] else ' **FAIL**') + chk)
                        L.append(f'| {c} | {d:g} | ' + ' | '.join(cells) + ' |')
        errs = [r for r in rows if 'error' in r]
        if errs:
            L.append(f'\n{len(errs)} op conditions failed: ' + '; '.join(f'{r["view"]} {r["models"]} {r["corner"]} {r["vdd"]} {r["temp"]}' for r in errs[:8]))
    ft = os.path.join(OUT, 'dchold_tran.json')
    if os.path.exists(ft):
        rows = json.load(open(ft))['rows']
        L.append('\n## Time scale: long transients, no input (schematic)\n')
        L.append('Power-up reset released at 0.3 s, step limit 0.5 s, chgtol 1e-18 (char_tran.OPTS_LONG). "Settled (op)" is the '
                 'DC operating point from the table above for the same condition.\n')
        L.append('| Models | Corner | VDD (V) | T (°C) | Inputs 100 mV below VREF at (s) | 300 mV below at (s) | '
                 'Output more than 100 mV from VREF at (s) | Length (s) | Input CM below VREF at the end (mV) | Settled (op) (mV) | Output − VREF at the end (mV) |')
        L.append('|---|---|---|---|---|---|---|---|---|---|---|')
        opr = {}
        if os.path.exists(fo):
            for r in json.load(open(fo))['rows']:
                if r['view'] == 'schematic' and 'error' not in r:
                    opr[(r['models'], r['corner'], r['vdd'], r['temp'])] = r
        for r in rows:
            if 'error' in r:
                L.append(f'| {LIBNAME[r["models"]]} | {r["corner"]} | {r["vdd"]:g} | {r["temp"]} | error: {r["error"][:60]} | | | | | | |'); continue
            last = str(max(int(k) for k in r['out']))
            cm = (r['vref'][last] - (r['inn'][last] + r['inp'][last]) / 2) * 1e3
            o = opr.get((r['models'], r['corner'], r['vdd'], r['temp']))
            f = lambda v: 'not within the run' if v is None else f'{v:.0f}'
            settled = '–' if o is None else '%.0f' % o['input_cm_below_vref_mv']
            L.append(f'| {LIBNAME[r["models"]]} | {r["corner"]} | {r["vdd"]:g} | {r["temp"]} | {f(r["t_cm_100mv_s"])} | {f(r["t_cm_300mv_s"])} | '
                     f'{f(r["t_out_100mv_s"])} | {r["t_end_s"]:.0f} | {cm:.0f} | {settled} | '
                     f'{(r["out"][last] - r["vref"][last]) * 1e3:.0f} |')
    open(os.path.join(OUT, 'dchold.md'), 'w').write('\n'.join(L) + '\n')
    print('\n'.join(L))

def _pool(fn, J, label):
    rows = []; t0 = time.time()
    with ProcessPoolExecutor(max_workers=os.cpu_count() or 2) as ex:
        for i, r in enumerate(ex.map(fn, J)):
            rows.append(r)
            if 'error' in r or not r.get('works', True) or label == 'tran':
                print(f'{label} {i + 1}/{len(J)} {time.time() - t0:.0f} s',
                      {k: (round(v, 4) if isinstance(v, float) else v) for k, v in r.items() if not isinstance(v, dict)}, flush=True)
    return rows

TRAN_DEFAULT = [(l, 'tt', '1.8', str(t)) for l in LIBS for t in TEMPS]

if __name__ == '__main__':
    part = sys.argv[1] if len(sys.argv) > 1 else 'report'
    if part == 'op':
        J = [(v, l, c, d, t) for v in VIEWS for l in LIBS for c in CORNERS for d in VDDS for t in TEMPS]
        rows = _pool(op_job, J, 'op')
        json.dump(dict(pdk=PDK, rows=rows), open(os.path.join(OUT, 'dchold_op.json'), 'w'), indent=1)
    elif part == 'verify':
        # optional filter: verify [view,lib | view,lib,corner,vdd,temp ...]; saved after every run; finished rows skipped
        fo = os.path.join(OUT, 'dchold_op.json'); D = json.load(open(fo))
        want = [tuple(x.split(',')) for x in sys.argv[2:]]
        J = [(r['view'], r['models'], r['corner'], r['vdd'], r['temp']) for r in D['rows']
             if 'error' not in r and 'op_stable' not in r and (not want or (r['view'], r['models']) in want
                                                                or (r['view'], r['models'], r['corner'], str(r['vdd']), str(r['temp'])) in want)]
        idx = {(r['view'], r['models'], r['corner'], r['vdd'], r['temp']): r for r in D['rows']}
        with ProcessPoolExecutor(max_workers=os.cpu_count() or 2) as ex:
            for i, v in enumerate(ex.map(verify_job, J)):
                r = idx[(v['view'], v['models'], v['corner'], v['vdd'], v['temp'])]
                r.update({k: x for k, x in v.items() if k not in ('view', 'models', 'corner', 'vdd', 'temp')})
                json.dump(D, open(fo, 'w'), indent=1)
                print(f'verify {i + 1}/{len(J)}', {k: (round(x, 4) if isinstance(x, float) else x) for k, x in v.items()}, flush=True)
    elif part == 'tran':
        J = [tuple(x.split(',')) for x in sys.argv[2:]] or TRAN_DEFAULT
        J = [(x[0], x[1], float(x[2]), int(x[3]), float(x[4]) if len(x) > 4 else 1800.0) for x in J]
        rows = _pool(tran_job, J, 'tran')
        ft = os.path.join(OUT, 'dchold_tran.json')
        old = json.load(open(ft))['rows'] if os.path.exists(ft) else []
        key = lambda r: (r['models'], r['corner'], r['vdd'], r['temp'])
        new = {key(r) for r in rows}
        rows = [r for r in old if key(r) not in new] + rows
        json.dump(dict(pdk=PDK, options=ct.OPTS_LONG, rows=rows), open(ft, 'w'), indent=1)
    render()
