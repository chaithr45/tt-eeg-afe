"""Characterisation A3: large-signal (transient) behaviour of the existing amplifier with the real MOS
pseudo-resistors and the on-chip bias, schematic and extracted layout, both SKY130 model sets.

Tests (each its own ngspice run; supply ramps from 0 V, reset held high until t_rst):
  thd      10 Hz tone of 0.1, 0.5 and 1.0 mVpp at the electrode; gain and THD (harmonics 2-5) from a
           least-squares fit over 10 periods (offset and drift terms included), as tb_tran.fit_tone.
  offset   the 1.0 mVpp tone on top of a DC electrode offset of +300 mV and -300 mV that is present
           from power-up (the input capacitor charges to it while reset is high).
  artifact a 20 mV or 50 mV step of either polarity at the electrode, 0.7 s after reset release; without reset the
           output saturates and recovers through the pseudo-resistors; with reset a 10 ms pulse on
           rst starts 5 ms after the step. Recovery time = time after the step (no reset) or after the
           reset is released (with reset) until the output is back within 100 mV and within 10 mV
           (output-referred; 0.13 mV at the input for 10 mV) of a CONTROL run and stays there. The control
           is the same run with a zero-height step: after power-up reset the output itself still settles
           for tens of seconds (tau = R0 C2), so comparing against the value just before the step would
           mix that settling into the recovery time. The control's own drift over the run is recorded.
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
# method=gear: the default trapezoidal method gave a false output drift (1.4-1.7 mV/s against about
# 0.4 mV/s with 5 us steps) and a larger slow numerical wander, which sets the small-signal THD floor.
OPTS = 'gmin=1e-15 abstol=1e-15 chgtol=1e-18 reltol=1e-4 method=gear klu'
# The 60 s no-reset artifact runs only need a few mV (recovery is judged at 10 and 100 mV), and with the
# options above a 60 s run in linear operation did not finish in 25 minutes. They use the default
# trapezoidal method and reltol with the tight charge tolerance (+2.2 / -1.3 mV after a 1 s power-up);
# a 60 s control run with no artifact at each condition measures the drift that these options leave.
OPTS_LONG = 'gmin=1e-15 abstol=1e-15 chgtol=1e-18 klu'

def _netlist(view):
    fn = tp.netlist(view, small_signal=False)
    out = f'tr_{view}.spice'
    open(spice.path(out), 'w').write(open(spice.path(fn)).read())
    return out

def _run(view, lib, corner, vdd, temp, src, rst_pwl, tstop, tmax, name, extra_nodes='', opts=None):
    spice.WORK = os.path.join(spice.SIM_DIR, 'work', f'tr_{os.getpid()}')
    os.makedirs(spice.WORK, exist_ok=True)
    fn = _netlist(view)
    n = tp.NODES[view]
    body = f'''
.option {opts or OPTS}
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

def rst_powerup(vdd):
    """Reset high from 60 us to TRST at the supply level (a digital pin at VDD), then low."""
    return f'0 0 50u 0 60u {vdd} {TRST} {vdd} {TRST + 10e-6} 0'

def t_thd(view, lib, corner, vdd, temp, app, dc=0.0):
    amp = app / 2
    tsig, tstop = 1.5, 3.0          # tone starts 1.2 s after reset release; fit over the last 1 s
    src = f'SIN({dc} {amp} 10 {tsig})' if dc == 0 else f'PWL(0 {dc} {tsig} {dc}) '
    if dc != 0:
        # DC offset from t = 0, tone added from tsig (PWL sampled finely enough for 10 Hz)
        ts = np.arange(tsig, tstop + 1e-9, 1e-3)
        pts = ' '.join(f'{t:.4f} {dc + amp * np.sin(2 * np.pi * 10 * (t - tsig)):.9f}' for t in ts)
        src = f'PWL(0 {dc} {pts})'
    t, vo, vi, vr = _run(view, lib, corner, vdd, temp, src, rst_powerup(vdd), tstop, '50u',
                         f'thd_{view}_{lib}_{corner}_{vdd}_{temp}_{app}_{dc}')
    a, thd = fit_tone(t, vo, 10, tstop - 1.0, drift_order=2)
    ai, _ = fit_tone(t, vi, 10, tstop - 1.0, drift_order=2)
    return dict(test='offset' if dc else 'thd', app_mv=app * 1e3, dc_mv=dc * 1e3, gain_vv=float(a / ai),
                thd_pct=float(thd), floor_pct=_thd_floor(t, vo, tstop - 1.0, a),
                vout_mean_v=float(np.mean(vo[t > tstop - 1.0])))

def _thd_floor(t, vo, t0, a1, f0=10.0):
    """Numerical floor of the THD estimate: the same fit with four lines between the harmonics
    (15, 25, 35, 45 Hz, orthogonal to the harmonics over the 1 s window). A real circuit makes nothing
    there, so their RSS relative to the fundamental is the floor; a THD within 3 times it is reported
    as below the floor."""
    m = t > t0; tt = t[m]; yy = vo[m]
    cols = [np.ones_like(tt)] + [(tt - tt.mean()) ** k for k in (1, 2)]
    freqs = [f0 * h for h in range(1, 6)] + [15.0, 25.0, 35.0, 45.0]
    for f in freqs:
        cols += [np.sin(2 * np.pi * f * tt), np.cos(2 * np.pi * f * tt)]
    c, *_ = np.linalg.lstsq(np.column_stack(cols), yy, rcond=None)
    inter = [np.hypot(c[3 + 2 * k], c[4 + 2 * k]) for k in range(5, 9)]
    return float(np.sqrt(sum(x * x for x in inter)) / a1 * 100)

def _recovery(t, dev, t0, tol):
    """Time after t0 until |dev| < tol and stays there (None if not by the end of the run)."""
    m = t > t0
    bad = np.where(abs(dev[m]) >= tol)[0]
    if len(bad) == 0:
        return 0.0
    last = bad[-1]
    if last == m.sum() - 1:
        return None                      # not recovered by the end of the run
    return float(t[m][last + 1] - t0)

def _control(view, lib, corner, vdd, temp, rst, tstop, tmax, opts, ta, with_reset):
    """The same run with a zero-height step (same source breakpoints), cached per condition: the output's
    own slow settling after power-up reset (tau = R0 C2: about 10 s at 27 C, minutes at 0 C) and the
    numerical drift both appear in it, and the artifact run is compared against it point by point."""
    key = f'ctl_{view}_{lib}_{corner}_{vdd}_{temp}_{int(with_reset)}_{tstop}'
    cache = os.path.join(spice.SIM_DIR, 'work', 'controls', key + '.npz')
    if os.path.exists(cache):
        d = np.load(cache)
        return d['t'], d['vo']
    t, vo, _, _ = _run(view, lib, corner, vdd, temp, f'PWL(0 0 {ta} 0 {ta + 1e-4} 0)', rst, tstop, tmax, key, opts=opts)
    os.makedirs(os.path.dirname(cache), exist_ok=True)
    tmp = cache + f'.{os.getpid()}.npz'
    np.savez(tmp, t=t, vo=vo); os.replace(tmp, cache)
    return t, vo

def t_artifact(view, lib, corner, vdd, temp, step, with_reset, tstop):
    ta = 1.0
    src = f'PWL(0 0 {ta} 0 {ta + 1e-4} {step})'
    rst = rst_powerup(vdd)
    if with_reset:
        r0 = ta + 5e-3
        rst = rst_powerup(vdd) + f' {r0} 0 {r0 + 10e-6} {vdd} {r0 + 10e-3} {vdd} {r0 + 10e-3 + 10e-6} 0'
    tmax = '1m' if not with_reset else '200u'
    opts = None if with_reset else OPTS_LONG
    tc, vc = _control(view, lib, corner, vdd, temp, rst, tstop, tmax, opts, ta, with_reset)
    ctl = dict(ctrl_v_at_step=float(np.interp(ta, tc, vc)), ctrl_drift_mv=float((vc[-1] - np.interp(ta, tc, vc)) * 1e3))
    if step == 0:
        return dict(test='artifact', step_mv=0.0, reset=with_reset, t_end_s=float(tc[-1]), **ctl)
    t, vo, vi, vr = _run(view, lib, corner, vdd, temp, src, rst, tstop, tmax,
                         f'art_{view}_{lib}_{corner}_{vdd}_{temp}_{step}_{int(with_reset)}', opts=opts)
    dev = vo - np.interp(t, tc, vc)                  # artifact run minus control, point by point
    before = float(np.interp(ta - 1e-3, t, vo))
    t0 = ta + 1e-4 if not with_reset else ta + 5e-3 + 10e-3 + 10e-6
    rec = {f'recovery_{int(round(tol * 1e3))}mv_s': _recovery(t, dev, t0, tol) for tol in (0.1, 0.01)}
    sat = float(np.max(abs(dev[(t > ta) & (t < ta + 0.05)])))
    return dict(test='artifact', step_mv=step * 1e3, reset=with_reset, v_before=before, peak_dev_v=sat,
                pre_step_mismatch_mv=float(np.max(abs(dev[(t > ta - 0.1) & (t < ta)])) * 1e3),
                t_end_s=float(t[-1]), dev_end_mv=float(dev[-1] * 1e3), **rec, **ctl)

def t_reset(view, lib, corner, vdd, temp):
    t, vo, vi, vr = _run(view, lib, corner, vdd, temp, '0', f'0 0 50u 0 60u {vdd} 10m {vdd} 10.01m 0', 30e-3, '2u',
                         f'rst_{view}_{lib}_{corner}_{vdd}_{temp}')
    before = float(np.interp(9.5e-3, t, vo))
    after = float(np.interp(29e-3, t, vo))
    t2, vo2, _, vr2 = _run(view, lib, corner, vdd, temp, '0', rst_powerup(vdd), TRST + 2.0, '200u',
                           f'rst2_{view}_{lib}_{corner}_{vdd}_{temp}')
    v1 = float(np.interp(TRST + 0.02, t2, vo2)); v2 = float(np.interp(TRST + 2.0, t2, vo2))
    return dict(test='reset', vout_in_reset_v=before, release_step_mv=(after - before) * 1e3,
                drift_2s_mv=(v2 - v1) * 1e3, vref_v=float(vr2[-1]))

def t_dc70(view, lib, corner, vdd, temp):
    t, vo, vi, vr = _run(view, lib, corner, vdd, temp, '0', rst_powerup(vdd), TRST + 5.0, '1m',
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
# Worst corners for the transient tests. ss at 1.62 V and 0 C is left out: there the amplifier oscillates
# while reset is high (phase margin -18 deg classic, -8 deg continuous; stab.md, osc.md), so reset cannot
# initialise it and every transient result would describe the oscillation. sf at 1.62 V and 0 C is the
# coldest low-supply corner that is stable during reset in both model sets (+3 and +2 deg).
WORST = (('sf', 1.62, 0), ('ff', 1.98, 70), ('fs', 1.98, 70))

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
                # 60 s at every temperature: a 240 s run at 0 C took over an hour per job with the tight
                # solver options (LOG.md); since R0 is ~10x higher at 0 C than at 27 C, a run that has not
                # recovered within 60 s is reported as 'not within 59 s', which is a true bound.
                tstop = 60.0
                for step in ((0.02, 0.05, -0.02, -0.05) if typ else (0.05, -0.05)):
                    J.append(('artifact', view, lib, c, v, t, step, False, tstop))
                    J.append(('artifact', view, lib, c, v, t, step, True, 1.5))
                if t == 70:
                    J.append(('dc', view, lib, c, v, t))
    # longest runs first, so that the two workers finish together
    cost = lambda a: (a[8] if a[0] == 'artifact' else {'thd': 3, 'offset': 3, 'reset': 2.5, 'dc': 5.3}[a[0]])
    return sorted(J, key=cost, reverse=True)

if __name__ == '__main__':
    # Resumable: every finished job is saved to tran_partial.json (with its job tuple), finished jobs are
    # skipped on the next start, and no new job starts after --budget seconds, so that one invocation fits
    # a 2-hour background slot. tran.json is written once every job has a result.
    quick = '--quick' in sys.argv
    budget = float(sys.argv[sys.argv.index('--budget') + 1]) if '--budget' in sys.argv else 1e9
    final = os.path.join(OUT, 'tran_quick.json' if quick else 'tran.json')
    partial = final.replace('.json', '_partial.json')
    J = jobs(quick)
    rows = json.load(open(partial))['rows'] if os.path.exists(partial) else []
    done = {tuple(r['job']) for r in rows}
    todo = [a for a in J if tuple(a) not in done]
    print(f'{len(done)} done, {len(todo)} to run', flush=True)
    def dump(fn):
        json.dump(dict(pdk='open_pdks sky130 0fe599b2afb6708d281543108caf8310912f54af', options=OPTS, rows=rows),
                  open(fn, 'w'), indent=1)
    t0 = time.time()
    from concurrent.futures import wait, FIRST_COMPLETED
    with ProcessPoolExecutor(max_workers=os.cpu_count() or 2) as ex:
        running = {}
        while todo or running:
            while todo and len(running) < (os.cpu_count() or 2) and time.time() - t0 < budget:
                a = todo.pop(0); running[ex.submit(job, a)] = a
            if not running:
                break
            fin, _ = wait(running, return_when=FIRST_COMPLETED)
            for f in fin:
                a = running.pop(f); r = f.result(); r['job'] = list(a)
                rows.append(r); dump(partial)
                print(f'{len(rows)}/{len(J)} {time.time() - t0:.0f} s', {k: (round(v, 4) if isinstance(v, float) else v)
                      for k, v in r.items() if k != 'job'}, flush=True)
    if len(rows) == len(J):
        dump(final); os.remove(partial)
        print(f'complete: {len(rows)} jobs, written {os.path.basename(final)}')
    else:
        print(f'stopped at the budget: {len(rows)}/{len(J)} saved in {os.path.basename(partial)}; run again to continue')
