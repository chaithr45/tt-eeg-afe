"""Characterisation A3: large-signal (transient) behaviour of the existing amplifier with the real MOS
pseudo-resistors and the on-chip bias, schematic and extracted layout, both SKY130 model sets.

Tests (each its own ngspice run; supply ramps from 0 V, reset held high until t_rst):
  thd      10 Hz tone of 0.1, 0.5 and 1.0 mVpp at the electrode; gain and THD (harmonics 2-5) from a
           least-squares fit over 10 periods (offset and drift terms included), as tb_tran.fit_tone.
  offset   the 1.0 mVpp tone on top of a DC electrode offset of +300 mV and -300 mV that is present
           from power-up (the input capacitor charges to it while reset is high).
  artifact a 20 mV or 50 mV step at the electrode once the output has settled; without reset the
           output saturates and recovers through the pseudo-resistors; with reset a 10 ms pulse on
           rst starts 5 ms after the step. Recovery time = time after the step (no reset) or after the
           reset is released (with reset) until |v_out - v_before| < 100 mV and < 10 mV (output-referred;
           0.13 mV at the input for 10 mV) and stays there. 1 mV is below the numerical floor (see OPTS).
  reset    power-up reset release: output step at release (resolved with 2 us steps) and the output
           drift over the next 2 s.
  dc70     DC level of the output over 5 s after reset release at the hot corners: checks whether the
           output stays in range at 70 C with the real pseudo-resistors (the AC sweeps use a linear model).

  python3 char/char_tran.py [--quick]
Writes ../results/char/tran.json"""
import json, os, re, sys, time
from concurrent.futures import ProcessPoolExecutor
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import spice, tb_postlayout as tp
from tb_tran import fit_tone

OUT = os.path.join(spice.SIM_DIR, '..', 'results', 'char')
TRST = 0.3
# chgtol: ngspice's default charge tolerance (1e-14 C) lets each step leave up to ~10 fC on the floating
# amplifier input; on C2 (154 fF) that is tens of mV at the output, and with R0 ~ 7e13 ohm it stays for
# tau ~ 10 s. Measured after a 1 s power-up (schematic, classic tt): default options gave +152 mV or
# -86 mV depending only on the step limit; chgtol=1e-18 reltol=1e-4 gives +0.6 / -0.6 mV against a
# 5 us reference (LOG.md, 5 Dec). So recovery is judged at 10 mV and 100 mV, not 1 mV.
OPTS = 'gmin=1e-15 abstol=1e-15 chgtol=1e-18 reltol=1e-4 klu'

def _netlist(view):
    fn = tp.netlist(view, small_signal=False)
    out = f'tr_{view}.spice'
    open(spice.path(out), 'w').write(open(spice.path(fn)).read())
    return out

def _run(view, lib, corner, vdd, temp, src, rst_pwl, tstop, tmax, name, extra_nodes=''):
    spice.WORK = os.path.join(spice.SIM_DIR, 'work', f'tr_{os.getpid()}')
    os.makedirs(spice.WORK, exist_ok=True)
    fn = _netlist(view)
    n = tp.NODES[view]
    body = f'''
.option {OPTS}
.include {fn}
Vdd vdd 0 PWL(0 0 100u {vdd})
Vin src 0 {src}
Vrst rst 0 PWL({rst_pwl})
{tp.ENV.format(cell=n['cell'])}
.ic v({n['inn']})=0.45 v({n['inp']})=0.45 v(ua1)=0.45
.control
tran 1u {tstop} 0 {tmax} uic
wrdata {name}.txt v(ua1) v(src) v({n['vref']}) {extra_nodes}
.endc'''
    r = spice.run(body, corner=corner, temp=temp, name=name, quiet=True, lib=spice.lib_path(lib))
    d = spice.load(f'{name}.txt')
    for f2 in os.listdir(spice.WORK):
        if f2.startswith(name):
            try: os.remove(os.path.join(spice.WORK, f2))
            except OSError: pass
    return d[:, 0], d[:, 1], d[:, 3], d[:, 5]

RST_POWERUP = f'0 0 50u 0 60u 1.8 {TRST} 1.8 {TRST + 10e-6} 0'

def t_thd(view, lib, corner, vdd, temp, app, dc=0.0):
    amp = app / 2
    tsig, tstop = 1.5, 3.0          # tone starts 1.2 s after reset release; fit over the last 1 s
    src = f'SIN({dc} {amp} 10 {tsig})' if dc == 0 else f'PWL(0 {dc} {tsig} {dc}) '
    if dc != 0:
        # DC offset from t = 0, tone added from tsig (PWL sampled finely enough for 10 Hz)
        ts = np.arange(tsig, tstop + 1e-9, 1e-3)
        pts = ' '.join(f'{t:.4f} {dc + amp * np.sin(2 * np.pi * 10 * (t - tsig)):.9f}' for t in ts)
        src = f'PWL(0 {dc} {pts})'
    t, vo, vi, vr = _run(view, lib, corner, vdd, temp, src, RST_POWERUP, tstop, '50u',
                         f'thd_{view}_{lib}_{corner}_{vdd}_{temp}_{app}_{dc}')
    a, thd = fit_tone(t, vo, 10, tstop - 1.0, drift_order=2)
    ai, _ = fit_tone(t, vi, 10, tstop - 1.0, drift_order=2)
    return dict(test='offset' if dc else 'thd', app_mv=app * 1e3, dc_mv=dc * 1e3, gain_vv=float(a / ai),
                thd_pct=float(thd), vout_mean_v=float(np.mean(vo[t > tstop - 1.0])))

def _recovery(t, vo, t0, ref, tol):
    m = t > t0
    bad = np.where(abs(vo[m] - ref) >= tol)[0]
    if len(bad) == 0:
        return 0.0
    last = bad[-1]
    if last == m.sum() - 1:
        return None                      # not recovered by the end of the run
    return float(t[m][last + 1] - t0)

def t_artifact(view, lib, corner, vdd, temp, step, with_reset, tstop):
    ta = 1.0
    src = f'PWL(0 0 {ta} 0 {ta + 1e-4} {step})'
    rst = RST_POWERUP
    if with_reset:
        r0 = ta + 5e-3
        rst = f'0 0 50u 0 60u 1.8 {TRST} 1.8 {TRST + 10e-6} 0 {r0} 0 {r0 + 10e-6} 1.8 {r0 + 10e-3} 1.8 {r0 + 10e-3 + 10e-6} 0'
    t, vo, vi, vr = _run(view, lib, corner, vdd, temp, src, rst, tstop, '1m' if not with_reset else '200u',
                         f'art_{view}_{lib}_{corner}_{vdd}_{temp}_{step}_{int(with_reset)}')
    before = float(np.interp(ta - 1e-3, t, vo))
    t0 = ta + 1e-4 if not with_reset else ta + 5e-3 + 10e-3 + 10e-6
    rec = {f'recovery_{int(tol * 1e3)}mv_s': _recovery(t, vo, t0, before, tol) for tol in (0.1, 0.01)}
    sat = float(np.max(abs(vo[(t > ta) & (t < ta + 0.05)] - before)))
    return dict(test='artifact', step_mv=step * 1e3, reset=with_reset, v_before=before, peak_dev_v=sat,
                t_end_s=float(t[-1]), dev_end_mv=float((vo[-1] - before) * 1e3), **rec)

def t_reset(view, lib, corner, vdd, temp):
    t, vo, vi, vr = _run(view, lib, corner, vdd, temp, '0', f'0 0 50u 0 60u 1.8 10m 1.8 10.01m 0', 30e-3, '2u',
                         f'rst_{view}_{lib}_{corner}_{vdd}_{temp}')
    before = float(np.interp(9.5e-3, t, vo))
    after = float(np.interp(29e-3, t, vo))
    t2, vo2, _, vr2 = _run(view, lib, corner, vdd, temp, '0', RST_POWERUP, TRST + 2.0, '200u',
                           f'rst2_{view}_{lib}_{corner}_{vdd}_{temp}')
    v1 = float(np.interp(TRST + 0.02, t2, vo2)); v2 = float(np.interp(TRST + 2.0, t2, vo2))
    return dict(test='reset', vout_in_reset_v=before, release_step_mv=(after - before) * 1e3,
                drift_2s_mv=(v2 - v1) * 1e3, vref_v=float(vr2[-1]))

def t_dc70(view, lib, corner, vdd, temp):
    t, vo, vi, vr = _run(view, lib, corner, vdd, temp, '0', RST_POWERUP, TRST + 5.0, '1m',
                         f'dc_{view}_{lib}_{corner}_{vdd}_{temp}')
    return dict(test='dc', vout_1s_v=float(np.interp(TRST + 1, t, vo)), vout_5s_v=float(vo[-1]),
                vref_v=float(vr[-1]), dev_5s_mv=float((vo[-1] - vr[-1]) * 1e3))

def job(a):
    kind, view, lib, corner, vdd, temp = a[:6]
    base = dict(view=view, models=lib, corner=corner, vdd=vdd, temp=temp)
    try:
        if kind == 'thd':
            r = t_thd(view, lib, corner, vdd, temp, a[6])
        elif kind == 'offset':
            r = t_thd(view, lib, corner, vdd, temp, 1e-3, dc=a[6])
        elif kind == 'artifact':
            r = t_artifact(view, lib, corner, vdd, temp, a[6], a[7], a[8])
        elif kind == 'reset':
            r = t_reset(view, lib, corner, vdd, temp)
        else:
            r = t_dc70(view, lib, corner, vdd, temp)
    except Exception as e:
        r = dict(test=kind, error=repr(e)[:300])
    base.update(r)
    return base

TYP = ('tt', 1.8, 27)
WORST = (('ss', 1.62, 0), ('sf', 1.62, 0), ('ff', 1.98, 70), ('fs', 1.98, 70))

def jobs(quick=False):
    J = []
    conds = [TYP] if quick else [TYP] + list(WORST)
    for (c, v, t) in conds:
        views = ('schematic', 'layout') if (c, v, t) == TYP else ('schematic',)
        typ = (c, v, t) == TYP
        for lib in ('ngspice', 'combined'):
            for view in views:
                for app in ((1e-4, 5e-4, 1e-3) if typ else (1e-3,)):
                    J.append(('thd', view, lib, c, v, t, app))
                for dc in (0.3, -0.3):
                    J.append(('offset', view, lib, c, v, t, dc))
                J.append(('reset', view, lib, c, v, t))
                tstop = 60.0 if t >= 27 else 240.0
                for step in ((0.02, 0.05) if typ else (0.05,)):
                    J.append(('artifact', view, lib, c, v, t, step, False, tstop))
                    J.append(('artifact', view, lib, c, v, t, step, True, 1.5))
                if t == 70:
                    J.append(('dc', view, lib, c, v, t))
    return J

if __name__ == '__main__':
    quick = '--quick' in sys.argv
    J = jobs(quick)
    t0 = time.time(); rows = []
    with ProcessPoolExecutor(max_workers=os.cpu_count() or 2) as ex:
        for i, r in enumerate(ex.map(job, J)):
            rows.append(r)
            print(f'{i + 1}/{len(J)} {time.time() - t0:.0f} s', {k: (round(v, 4) if isinstance(v, float) else v) for k, v in r.items()}, flush=True)
    os.makedirs(OUT, exist_ok=True)
    json.dump(dict(pdk='open_pdks sky130 0fe599b2afb6708d281543108caf8310912f54af', rows=rows),
              open(os.path.join(OUT, 'tran_quick.json' if quick else 'tran.json'), 'w'), indent=1)
    print(f'done in {time.time() - t0:.0f} s')
