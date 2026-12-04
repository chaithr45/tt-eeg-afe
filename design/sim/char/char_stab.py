"""Characterisation A6: loop stability (phase margin) of the amplifier, in normal operation and during reset.

Why: a transient run at ss, 1.62 V, 0 C oscillated at about 264 kHz while reset was high (LOG.md, 5 Dec).
During reset the switches short the pseudo-resistors, so the OTA is a unity-gain buffer (feedback factor
about 1); in normal operation the feedback factor is about C2 / (C1 + C2 + C_in) = 1/78 in band. The
transient check costs minutes per condition; this AC check costs seconds and gives a margin, not just a
yes or no.

Method: Middlebrook's double injection, done as two AC analyses. The loop is broken at the OTA's
inverting input (inside the afe cell, between node inn and the OTA's input pin, which becomes innx):
  run 1: voltage source Vlg (innx minus inn) = AC 1, current source off  ->  Tv = -v(inn) / v(innx)
  run 2: current source Ilg into innx = AC 1, Vlg = 0                     ->  Ti = i_return / i_forward
  T = (Tv Ti - 1) / (Tv + Ti + 2)
On a test loop with loading on both sides of the break this reproduces the exact return ratio of the
loop's controlled source at every frequency (LOG.md); a single voltage injection was off by up to 20x.
T is positive at low frequency for negative feedback; phase margin = 180 deg + phase(T) at the highest
frequency where |T| falls through 1; gain margin = -20 log10 |T| where the phase reaches -180 deg.

Pseudo-resistors are linearised at R0 for the condition (as char_ac.py). Reset mode: rst at the supply.
Layout view: the extraction is hierarchical, so the same break is made at the OTA instance in the core
cell (its inverting-input pin, net XSW1/D, becomes innx). Coupling capacitors of a few fF between that
net and nodes inside the OTA stay on the return side; they are far too small to matter below 10 MHz.

  python3 char/char_stab.py [schematic|layout]       (default: schematic)
Writes ../results/char/stab_<view>.json and stab.md (both views if both files exist)"""
import json, os, re, sys, time
from concurrent.futures import ProcessPoolExecutor
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE)); sys.path.insert(0, HERE)
import spice, tb_postlayout as tp
import char_ac as ca

CORNERS = ('tt', 'ff', 'ss', 'fs', 'sf'); VDDS = (1.62, 1.8, 1.98); TEMPS = (0, 27, 37, 50, 70)
LIBS = ('ngspice', 'combined'); MODES = ('reset', 'normal')
VIEWS = ('schematic', 'layout')
BREAK = {   # view: (text to find, replacement with the break, probe node names at the top level)
    'schematic': ('XA1 inn inp vout vdd vss vbp ota', 'XA1 innx inp vout vdd vss vbp ota\nVlg innx inn dc 0 ac {va}\nIlg 0 innx dc 0 ac {ia}',
                  ('xcore.xafe.innx', 'xcore.xafe.inn', 'v.xcore.xafe.vlg#branch')),
    'layout': ('+ XSW1/D vdd XA1/M5/D6 XA1/M4c/G ota\n', '+ innx vdd XA1/M5/D6 XA1/M4c/G ota\nVlg innx XSW1/D dc 0 ac {va}\nIlg 0 innx dc 0 ac {ia}\n',
               ('xcore.innx', 'xcore.xsw1/d', 'v.xcore.vlg#branch')),
}

def _break_netlist(fn, run, view):
    t = open(spice.path(fn)).read()
    old, new, _ = BREAK[view]
    assert t.count(old) == 1, 'OTA instance line not found'
    va, ia = ('1', '0') if run == 'v' else ('0', '1')
    t = t.replace(old, new.format(va=va, ia=ia))
    out = fn.replace('.spice', f'_lg{run}.spice')
    open(spice.path(out), 'w').write(t)
    return out

def _ac(fn, lib, corner, vdd, temp, rst, name, view):
    n = tp.NODES[view]
    body = f'''
.option abstol=1e-15 gmin=1e-15 sparse
.include {fn}
Vdd vdd 0 {vdd}
Vin src 0 dc 0
Vrst rst 0 {rst}
{tp.ENV.format(cell=n['cell'])}
.nodeset v({n['inn']})=0.45 v({n['inp']})=0.45 v(ua1)=0.45 v({n['vref']})=0.45
.control
op
ac dec 20 1 100meg
wrdata {name}.txt v({BREAK[view][2][0]}) v({BREAK[view][2][1]}) {BREAK[view][2][2]}
.endc'''
    spice.run(body, corner=corner, temp=temp, name=name, quiet=True, lib=spice.lib_path(lib))
    d = spice.load(f'{name}.txt')
    f = d[:, 0]
    c = lambda k: d[:, 1 + 3 * k] + 1j * d[:, 2 + 3 * k]
    return f, c(0), c(1), c(2)

def margins(f, T):
    mag = np.abs(T); ph = np.degrees(np.unwrap(np.angle(T)))
    ph -= 360 * np.round(ph[0] / 360)                     # start near 0 deg (negative feedback)
    down = np.where((mag[:-1] >= 1) & (mag[1:] < 1))[0]
    pm, fc, pms = None, None, []
    for k in down:
        a = (np.log10(mag[k]) - 0) / (np.log10(mag[k]) - np.log10(mag[k + 1]))
        p = ph[k] + a * (ph[k + 1] - ph[k]); fk = 10 ** (np.log10(f[k]) + a * (np.log10(f[k + 1]) - np.log10(f[k])))
        pms.append((float(fk), float(180 + p)))
    if pms:
        fc, pm = pms[-1]
    cross = np.where((ph[:-1] > -180) & (ph[1:] <= -180))[0]
    gm, f180 = None, None
    if len(cross):
        k = cross[0]
        a = (ph[k] + 180) / (ph[k] - ph[k + 1])
        f180 = float(10 ** (np.log10(f[k]) + a * (np.log10(f[k + 1]) - np.log10(f[k]))))
        gm = float(-20 * np.log10(np.interp(np.log10(f180), np.log10(f), mag)))
    return dict(f_cross_hz=fc, pm_deg=pm, pm_min_deg=min(p for _, p in pms) if pms else None, n_cross=len(pms),
                f_180_hz=f180, gm_db=gm, t_dc=float(mag[0]))

def job(a):
    mode, lib, corner, vdd, temp, view = a
    base = dict(mode=mode, view=view, models=lib, corner=corner, vdd=vdd, temp=temp)
    spice.WORK = os.path.join(spice.SIM_DIR, 'work', f'stab_{os.getpid()}')
    os.makedirs(spice.WORK, exist_ok=True)
    tag = f'stab_{view}_{mode}_{lib}_{corner}_{vdd}_{temp}'
    try:
        fn = ca._netlist(view, ca.R0[(lib, corner, temp)], tag)
        rst = vdd if mode == 'reset' else 0
        f, vx1, vr1, _ = _ac(_break_netlist(fn, 'v', view), lib, corner, vdd, temp, rst, tag + '_v', view)
        f2, vx2, vr2, iv2 = _ac(_break_netlist(fn, 'i', view), lib, corner, vdd, temp, rst, tag + '_i', view)
        Tv = -vr1 / vx1
        # run 2: v.vlg#branch is the current through Vlg from its + node (innx) to its - node (inn),
        # i.e. the injected current that goes into the return side; the rest goes into the OTA input.
        Ti = iv2 / (1 - iv2)
        T = (Tv * Ti - 1) / (Tv + Ti + 2)
        base.update(margins(f, T))
        base['curve'] = dict(f=f[::4].tolist(), mag_db=(20 * np.log10(np.abs(T[::4]))).tolist(),
                             ph_deg=np.degrees(np.unwrap(np.angle(T)))[::4].tolist())
    except Exception as e:
        base['error'] = repr(e)[:300]
    for x in os.listdir(spice.WORK):
        if tag in x:
            try: os.remove(os.path.join(spice.WORK, x))
            except OSError: pass
    return base

def jobs(view):
    return [(m, l, c, d, t, view) for m in MODES for l in LIBS for c in CORNERS for d in VDDS for t in TEMPS]

if __name__ == '__main__':
    view = next((a for a in sys.argv[1:] if a in VIEWS), 'schematic')
    J = jobs(view) if '--only' not in sys.argv else [tuple(sys.argv[sys.argv.index('--only') + 1].split(',')) + (view,)]
    J = [(m, l, c, float(d), int(t), v) for m, l, c, d, t, v in J]
    t0 = time.time(); rows = []
    with ProcessPoolExecutor(max_workers=os.cpu_count() or 2) as ex:
        for i, r in enumerate(ex.map(job, J, chunksize=2)):
            rows.append(r)
            if 'error' in r or i % 25 == 0 or (r.get('pm_deg') is not None and r['pm_deg'] < 30):
                print(f'{i + 1}/{len(J)} {time.time() - t0:.0f} s', {k: (round(v, 2) if isinstance(v, float) else v)
                      for k, v in r.items() if k != 'curve'}, flush=True)
    if '--only' in sys.argv:
        sys.exit()
    json.dump(dict(pdk='open_pdks sky130 0fe599b2afb6708d281543108caf8310912f54af', rows=rows),
              open(os.path.join(ca.OUT, f'stab_{view}.json'), 'w'), indent=1)
    rows = []
    for v in VIEWS:
        fv = os.path.join(ca.OUT, f'stab_{v}.json')
        if os.path.exists(fv):
            rows += json.load(open(fv))['rows']
    L = ['# Loop stability: phase margin, normal operation and reset (AC simulation, schematic and post-layout)\n',
         'Generated by `design/sim/char/char_stab.py`. Middlebrook double injection at the OTA inverting input; '
         'pseudo-resistors linearised at R0. Phase margin at the highest unity-gain crossing. Reset mode = reset high '
         '(OTA as a unity-gain buffer).\n']
    for mode, v, lib in [(m, v, l) for m in MODES for v in VIEWS for l in LIBS]:
            R = [r for r in rows if r['mode'] == mode and r['view'] == v and r['models'] == lib and r.get('pm_deg') is not None]
            if not R:
                continue
            w = min(R, key=lambda r: r['pm_deg'])
            typ = [r for r in R if (r['corner'], r['vdd'], r['temp']) == ('tt', 1.8, 27)]
            neg = [r for r in R if r['pm_deg'] <= 0]
            L.append(f'\n**{mode} mode, {"schematic" if v == "schematic" else "post-layout"}, {"classic" if lib == "ngspice" else "continuous"} models**: typical PM '
                     f'{typ[0]["pm_deg"]:.1f}° at {typ[0]["f_cross_hz"] / 1e3:.0f} kHz; worst PM {w["pm_deg"]:.1f}° '
                     f'({w["corner"]} {w["vdd"]:g} V {w["temp"]} °C, {w["f_cross_hz"] / 1e3:.0f} kHz); '
                     f'{len(neg)} of {len(R)} conditions at or below 0° (unstable)\n')
            L.append('| Corner | ' + ' | '.join(f'{d:g} V' for d in VDDS) + ' |\n|---|' + '---|' * len(VDDS))
            for c in CORNERS:
                cells = []
                for d in VDDS:
                    xs = [r for r in R if r['corner'] == c and r['vdd'] == d]
                    cells.append(' / '.join(f'{r["pm_deg"]:.0f}' for r in sorted(xs, key=lambda r: r['temp'])))
                L.append(f'| {c} | ' + ' | '.join(cells) + ' |')
            L.append(f'\n(phase margin in degrees at {" / ".join(str(t) for t in TEMPS)} °C)\n')
    errs = [r for r in rows if 'error' in r]
    if errs:
        L.append(f'\n{len(errs)} conditions failed: ' + '; '.join(f'{r["mode"]} {r["models"]} {r["corner"]} {r["vdd"]} {r["temp"]}: {r["error"][:80]}' for r in errs[:5]))
    open(os.path.join(ca.OUT, 'stab.md'), 'w').write('\n'.join(L) + '\n')
    print('\n'.join(L))
