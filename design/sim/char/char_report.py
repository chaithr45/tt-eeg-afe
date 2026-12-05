"""Characterisation A, report: the summary table and the figures, built ONLY from the result files.

  python3 char/char_report.py

Reads (whichever exist) ../results/char/ac_grid.json (char_ac.py), mc.json (char_mc.py),
tran.json (char_tran.py), stab_*.json (char_stab.py), dchold_op.json and dchold_tran.json (char_dchold.py),
ac_curves_tt.json and pr_r0.json, and writes to ../results/char/:
  table_A.md        the headline table: typical, worst corner over 0-50 C and over 0-70 C,
                    Monte Carlo mean +- 3 sigma, schematic against extracted layout
  table_A_sets.md   the same numbers for each model set separately (the headline is the worse of the two)
  table_A.json      every cell, machine readable
  fig_A1_noise_density.png/.pdf, fig_A2_gain.png/.pdf, fig_A3_fl_temperature.png/.pdf,
  fig_A4_montecarlo.png/.pdf (when mc.json exists)

Reporting rules (DECISIONS.md, "Reporting"):
  * every headline cell is the WORSE of the classic ('ngspice', tag cl) and continuous ('combined',
    tag co) SKY130 model sets, and the cell names the set;
  * a worst-corner cell also names its corner, supply and temperature;
  * all numbers are simulation: 'schematic' = schematic simulation, 'layout' = post-layout
    simulation of the netlist extracted with Magic 8.3.710 (DECISIONS.md, Toolchain).
Nothing here is computed from anything but these files, so rerunning this script after a rerun of a
characterisation script updates every number."""
import json, os, sys
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
RES = os.path.normpath(os.path.join(HERE, '..', '..', 'results', 'char'))
TAG = {'ngspice': 'cl', 'combined': 'co'}
SETNAME = {'ngspice': 'classic', 'combined': 'continuous'}
VIEWS = ('schematic', 'layout')
TYP = ('tt', 1.8, 27)

def load(name):
    p = os.path.join(RES, name)
    return json.load(open(p)) if os.path.exists(p) else None

def fmt(x, nd):
    if x is None or (isinstance(x, float) and not np.isfinite(x)):
        return 'n/a'
    return f'{x:.{nd}f}' if nd >= 0 else f'{x:.3g}'

def cond(r):
    return f'{r["corner"]} {r["vdd"]:g} V {r["temp"]} °C'

# ----------------------------------------------------------------------------- small-signal rows
# key, label, unit, which direction is worse ('min' / 'max' / 'range'), decimals
AC_METRICS = [
    ('gain_db', 'Mid-band gain', 'dB', 'min', 2),
    ('f_lo_analytic_hz', 'High-pass corner f_L = 1/(2π R0 C2)', 'Hz', 'range', -1),
    ('f_hi_khz', 'Low-pass corner f_H', 'kHz', 'min', 1),
    ('noise_0p5_100_uv', 'Input-referred noise, 0.5–100 Hz', 'µVrms', 'max', 2),
    ('noise_0p5_35_uv', 'Input-referred noise, 0.5–35 Hz', 'µVrms', 'max', 2),
    ('noise_full_uv', 'Input-referred noise, full −3 dB band', 'µVrms', 'max', 2),
    ('density_1hz_nv', 'Noise density at 1 Hz', 'nV/√Hz', 'max', 0),
    ('density_10hz_nv', 'Noise density at 10 Hz', 'nV/√Hz', 'max', 0),
    ('idd_ua', 'Supply current (bias and VREF included)', 'µA', 'max', 2),
    ('nef_full', 'NEF, full −3 dB band', '', 'max', 2),
    ('nef_0p5_100', 'NEF, 0.5–100 Hz', '', 'max', 1),
    ('pef_full', 'PEF, full −3 dB band', '', 'max', 0),
    ('pef_0p5_100', 'PEF, 0.5–100 Hz', '', 'max', 0),
    ('psrr_50hz_db', 'PSRR at 50 Hz', 'dB', 'min', 1),
    ('zin_pin_1hz_gohm', 'Input impedance at the pin, 1 Hz', 'GΩ', 'min', 2),
    ('zin_pin_50hz_mohm', 'Input impedance at the pin, 50 Hz', 'MΩ', 'min', 0),
    ('zin_tile_1hz_gohm', 'Input impedance at the tile input, 1 Hz', 'GΩ', 'min', 2),
    ('zin_tile_50hz_mohm', 'Input impedance at the tile input, 50 Hz', 'MΩ', 'min', 0),
    ('m5_margin_v', 'M5 saturation margin, VDS minus VDSAT as magnitudes (schematic only)', 'V', 'min', 3),
]

def pick(rows, key, how):
    """Worst row for 'min' / 'max'; for 'range' the (min row, max row)."""
    rows = [r for r in rows if r.get(key) is not None]
    if not rows:
        return None
    lo = min(rows, key=lambda r: r[key]); hi = max(rows, key=lambda r: r[key])
    return {'min': lo, 'max': hi, 'range': (lo, hi)}[how]

def ac_cells(rows, key, how, nd, view, sets=('ngspice', 'combined')):
    out = {}
    R = [r for r in rows if r['view'] == view and r['models'] in sets and 'error' not in r]
    typ = [r for r in R if (r['corner'], r['vdd'], r['temp']) == TYP]
    if how == 'range':
        w = pick(typ, key, 'min')       # typical: the two sets bracket it; report the lower and name it
        t = pick(typ, key, 'range')
        out['typ'] = None if t is None else (
            f'{fmt(t[0][key], nd)} [{TAG[t[0]["models"]]}] – {fmt(t[1][key], nd)} [{TAG[t[1]["models"]]}]'
            if len(sets) > 1 else f'{fmt(t[0][key], nd)}')
    else:
        w = pick(typ, key, how)
        out['typ'] = None if w is None else (f'{fmt(w[key], nd)} [{TAG[w["models"]]}]' if len(sets) > 1 else fmt(w[key], nd))
    for lim in (50, 70):
        p = pick([r for r in R if r['temp'] <= lim], key, how)
        if p is None:
            out[f'w{lim}'] = None
        elif how == 'range':
            out[f'w{lim}'] = (f'{fmt(p[0][key], nd)} [{TAG[p[0]["models"]]}, {cond(p[0])}] – '
                              f'{fmt(p[1][key], nd)} [{TAG[p[1]["models"]]}, {cond(p[1])}]')
        else:
            out[f'w{lim}'] = f'{fmt(p[key], nd)} [{TAG[p["models"]]}, {cond(p)}]'
    return out

# ----------------------------------------------------------------------------- Monte Carlo rows
def _gain_db(r, ch):
    return 20 * np.log10(r[f'{ch}_gain10'])

def _cmrr(a, b, f0):
    za = complex(a[0], a[1]); zb = complex(b[0], b[1])
    return 20 * np.log10(abs((za + zb) / 2) / abs(za - zb))

def mc_stats(mc, view):
    """Per model set: dict of metric -> (values array, description). Uses 'die' samples where they
    exist (continuous set) and 'within' samples otherwise; CMRR and the channel-to-channel gain
    mismatch use 'within' pairs (two channels on one die) and, for the continuous set, also
    disjoint 'die' pairs (two chips)."""
    rows = [r for r in mc['rows'] if r['view'] == view and 'error' not in r]
    S = {}
    for lib in ('ngspice', 'combined'):
        die = [r for r in rows if r['models'] == lib and r['kind'] == 'die']
        win = [r for r in rows if r['models'] == lib and r['kind'] == 'within']
        base = die if die else win
        kind = 'die' if die else 'within'
        d = {}
        chans = lambda rs: [(r, c) for r in rs for c in (('A', 'B') if r['kind'] == 'within' else ('A',))]
        d['gain_db'] = (np.array([_gain_db(r, c) for r, c in chans(base)]), kind)
        d['f_lo_hz'] = (np.array([r[f'{c}_f_lo_hz'] for r, c in chans(base)]), kind)
        d['out_offset_mv'] = (np.array([r['out_offset_mv'] for r in base if 'out_offset_mv' in r]), kind)
        d['vref_v'] = (np.array([r['vref_v'] for r in base if r.get('vref_v') is not None]), kind)
        tot = np.array([r['idd_ua'] for r in base if r.get('idd_ua') is not None])
        if kind == 'within' and len(tot):
            # Two independent cores share one supply, so only their SUM is measured. Per channel:
            # mean = mean(sum)/2 and sigma = sigma(sum)/sqrt(2) (halving the sum would give sigma/sqrt(2)).
            m = tot.mean()
            tot = m / 2 + (tot - m) / np.sqrt(2)
        d['idd_ua'] = (tot, kind + (' (per channel)' if kind == 'within' else ''))
        if view == 'schematic':
            d['m5_margin_v'] = (np.array([r['m5_margin_v'] for r in base if 'm5_margin_v' in r]), kind)
        if win:
            ga = np.array([r['A_gain10'] for r in win]); gb = np.array([r['B_gain10'] for r in win])
            d['gain_mismatch_pct'] = (100 * (ga - gb) / ((ga + gb) / 2), 'within')
            for f0 in (0.5, 50):
                d[f'cmrr_{f0:g}_db'] = (np.array([_cmrr((r[f'A_a{f0:g}_re'], r[f'A_a{f0:g}_im']),
                                                        (r[f'B_a{f0:g}_re'], r[f'B_a{f0:g}_im']), f0) for r in win]), 'within')
        if die and len(die) >= 2:
            pairs = list(zip(die[0::2], die[1::2]))
            for f0 in (0.5, 50):
                d[f'cmrr_die_{f0:g}_db'] = (np.array([_cmrr((a[f'A_a{f0:g}_re'], a[f'A_a{f0:g}_im']),
                                                            (b[f'A_a{f0:g}_re'], b[f'A_a{f0:g}_im']), f0) for a, b in pairs]), 'die pairs')
        S[lib] = d
    return S

# key, label, unit, kind of summary, which direction is worse, decimals
MC_METRICS = [
    ('gain_db', 'Mid-band gain (10 Hz)', 'dB', 'ms', 'spread', 2),
    ('f_lo_hz', 'High-pass corner f_L', 'Hz', 'ms', 'spread', 4),
    ('out_offset_mv', 'Output DC offset (= OTA input offset, reset closed)', 'mV', 'ms', 'spread', 2),
    ('vref_v', 'VREF', 'V', 'ms', 'spread', 3),
    ('idd_ua', 'Supply current', 'µA', 'ms', 'spread', 2),
    ('m5_margin_v', 'M5 saturation margin', 'V', 'ms', 'spread', 3),
    ('gain_mismatch_pct', 'Gain mismatch between two channels on one die', '%', 'ms', 'spread', 3),
    ('cmrr_50_db', 'CMRR at 50 Hz after re-referencing, two channels on one die', 'dB', 'mm', 'min', 1),
    ('cmrr_0.5_db', 'CMRR at 0.5 Hz after re-referencing, two channels on one die', 'dB', 'mm', 'min', 1),
    ('cmrr_die_50_db', 'CMRR at 50 Hz after re-referencing, channels on two chips', 'dB', 'mm', 'min', 1),
    ('cmrr_die_0.5_db', 'CMRR at 0.5 Hz after re-referencing, channels on two chips', 'dB', 'mm', 'min', 1),
]

def mc_cell(S, key, summ, nd, sets=('ngspice', 'combined')):
    """'ms': mean +- 3 sigma (worse = larger sigma). 'mm': median and minimum over the samples
    (worse = lower minimum); a CMRR in dB is far from Gaussian, so mean +- 3 sigma would mislead."""
    cand = [(lib, S[lib][key]) for lib in sets if lib in S and key in S[lib] and len(S[lib][key][0])]
    if not cand:
        return None, None
    if summ == 'ms':
        lib, (v, kind) = max(cand, key=lambda c: np.std(c[1][0]))
        txt = f'{fmt(np.mean(v), nd)} ± {fmt(3 * np.std(v, ddof=1), nd)}'
    else:
        lib, (v, kind) = min(cand, key=lambda c: np.min(c[1][0]))
        txt = f'median {fmt(np.median(v), nd)}, min {fmt(np.min(v), nd)}'
    tag = f' [{TAG[lib]}, {kind}, n = {len(v)}]' if len(sets) > 1 else f' [{kind}, n = {len(v)}]'
    return txt + tag, dict(models=lib, kind=kind, n=int(len(v)), mean=float(np.mean(v)), std=float(np.std(v, ddof=1)) if len(v) > 1 else None,
                           median=float(np.median(v)), min=float(np.min(v)), max=float(np.max(v)))

# ----------------------------------------------------------------------------- transient rows
def tran_rows(tran):
    return [r for r in tran['rows'] if 'error' not in r]

TR_METRICS = [
    # label, unit, selector(row) -> bool, value key, worse direction, decimals
    ('THD, 0.1 mVpp at 10 Hz', '%', lambda r: r['test'] == 'thd' and abs(r['app_mv'] - 0.1) < 1e-6, 'thd_pct', 'max', 4),
    ('THD, 0.5 mVpp at 10 Hz', '%', lambda r: r['test'] == 'thd' and abs(r['app_mv'] - 0.5) < 1e-6, 'thd_pct', 'max', 4),
    ('THD, 1 mVpp at 10 Hz', '%', lambda r: r['test'] == 'thd' and abs(r['app_mv'] - 1.0) < 1e-6, 'thd_pct', 'max', 4),
    ('Gain from the 1 mVpp tone fit', 'dB', lambda r: r['test'] == 'thd' and abs(r['app_mv'] - 1.0) < 1e-6, 'gain_db', 'min', 2),
    ('THD, 1 mVpp on a +300 mV electrode offset', '%', lambda r: r['test'] == 'offset' and r['dc_mv'] > 0, 'thd_pct', 'max', 4),
    ('THD, 1 mVpp on a −300 mV electrode offset', '%', lambda r: r['test'] == 'offset' and r['dc_mv'] < 0, 'thd_pct', 'max', 4),
    ('Gain on a +300 mV electrode offset', 'dB', lambda r: r['test'] == 'offset' and r['dc_mv'] > 0, 'gain_db', 'min', 2),
    ('Gain on a −300 mV electrode offset', 'dB', lambda r: r['test'] == 'offset' and r['dc_mv'] < 0, 'gain_db', 'min', 2),
]
for mv in (20, 50):
    for rst in (False, True):
        for tol in (100, 10):
            TR_METRICS.append((f'Back within {tol} mV of the output baseline after a ±{mv} mV artifact, '
                               + ('10 ms reset (time after release)' if rst else 'no reset (time after the step)'),
                               'ms' if rst else 's',
                               (lambda mv, rst: lambda r: r['test'] == 'artifact' and abs(abs(r['step_mv']) - mv) < 1e-6
                                and bool(r['reset']) == rst)(mv, rst),
                               f'recovery_{tol}mv_' + ('ms' if rst else 's'), 'max', 1 if rst else 2))
TR_METRICS += [
    ('Control run (no artifact): output drift in the 59 s after the step time, no reset', 'mV',
     lambda r: r['test'] == 'artifact' and not r['reset'] and r.get('ctrl_drift_mv') is not None, 'ctrl_drift_mv', 'absmax', 1),
    ('Artifact run minus control before the step (numerical mismatch)', 'mV',
     lambda r: r['test'] == 'artifact' and r.get('pre_step_mismatch_mv') is not None, 'pre_step_mismatch_mv', 'max', 2),
    ('Output step at reset release', 'mV', lambda r: r['test'] == 'reset', 'release_step_mv', 'absmax', 2),
    ('Output drift over 2 s after power-up reset', 'mV', lambda r: r['test'] == 'reset', 'drift_2s_mv', 'absmax', 2),
    ('Output − VREF 5 s after reset release (70 °C corners)', 'mV', lambda r: r['test'] == 'dc', 'dev_5s_mv', 'absmax', 1),
]

def tr_value(r, key):
    if key == 'gain_db':
        return 20 * np.log10(abs(r['gain_vv'])) if r.get('gain_vv') else None
    if key.startswith('recovery_') and key.endswith('_ms'):
        v = r.get(key[:-3] + '_s')
        return None if v is None else v * 1e3
    if key == 'thd_pct' and r.get('floor_pct') is not None:
        # a THD within 3 times the run's numerical floor is only an upper bound
        return max(r['thd_pct'], 3 * r['floor_pct'])
    return r.get(key)

def tr_cell(rows, sel, key, how, nd, view, cond_filter, sets=('ngspice', 'combined')):
    R = [r for r in rows if r['view'] == view and r['models'] in sets and sel(r) and cond_filter(r)]
    if not R:
        return None
    vals = [(tr_value(r, key), r) for r in R]
    sign = lambda r: (('+' if r['step_mv'] > 0 else '−') + ' step') if 'step_mv' in r else ''
    nonrec = [r for v, r in vals if v is None]
    if nonrec and key.startswith('recovery_'):
        r = nonrec[0]
        lab = ', '.join(x for x in (TAG[r['models']] if len(sets) > 1 else '', sign(r),
                                    '' if (r['corner'], r['vdd'], r['temp']) == TYP else cond(r)) if x)
        return f'not within {r["t_end_s"] - 1.0:.0f} s [{lab}]'
    vals = [(v, r) for v, r in vals if v is not None]
    if not vals:
        return None
    if how == 'max':
        v, r = max(vals, key=lambda x: x[0])
    elif how == 'min':
        v, r = min(vals, key=lambda x: x[0])
    else:
        v, r = max(vals, key=lambda x: abs(x[0]))
    is_typ = (r['corner'], r['vdd'], r['temp']) == TYP
    parts = [TAG[r['models']] if len(sets) > 1 else '']
    if key.startswith('recovery_'):
        parts.append(sign(r))
    if not is_typ:
        parts.append(cond(r))
    lab = ', '.join(x for x in parts if x)
    txt = fmt(v, nd)
    if key == 'thd_pct' and r.get('floor_pct') is not None and r['thd_pct'] < 3 * r['floor_pct']:
        txt = f'< {fmt(v, nd)} (numerical floor)'
    return txt + (f' [{lab}]' if lab else '')

# ----------------------------------------------------------------------------- table
def build(sets=('ngspice', 'combined')):
    ac = load('ac_grid.json'); mc = load('mc.json') or load('mc_partial.json'); tran = load('tran.json') or load('tran_partial.json')
    cols = ['Typical, schematic', 'Typical, layout', 'Worst 0–50 °C, schematic', 'Worst 0–50 °C, layout',
            'Worst 0–70 °C, schematic', 'Worst 0–70 °C, layout', 'Monte Carlo, schematic', 'Monte Carlo, layout']
    lines, js = [], {}
    def row(label, unit, cells):
        lines.append('| ' + label + (f' ({unit})' if unit else '') + ' | ' + ' | '.join(c if c else '–' for c in cells) + ' |')
        js[label] = dict(unit=unit, **{c: v for c, v in zip(cols, cells)})
    head = '| Metric | ' + ' | '.join(cols) + ' |\n|---|' + '---|' * len(cols)
    lines.append('**Small signal (AC and noise analyses; pseudo-resistors linearised at their R0)**\n')
    lines.append(head)
    for key, label, unit, how, nd in AC_METRICS:
        cs = {v: ac_cells(ac['rows'], key, how, nd, v, sets) for v in VIEWS} if ac else {v: {} for v in VIEWS}
        mcs = [None, None]
        if mc:
            mkey = {'gain_db': 'gain_db', 'idd_ua': 'idd_ua', 'm5_margin_v': 'm5_margin_v', 'f_lo_analytic_hz': 'f_lo_hz'}.get(key)
            if mkey:
                mcs = [mc_cell(mc_stats(mc, v), mkey, 'ms', nd if nd >= 0 else 4, sets)[0] for v in VIEWS]
        row(label, unit, [cs['schematic'].get('typ'), cs['layout'].get('typ'),
                          cs['schematic'].get('w50'), cs['layout'].get('w50'),
                          cs['schematic'].get('w70'), cs['layout'].get('w70')] + mcs)
    stab = [r for v in VIEWS for r in (load(f'stab_{v}.json') or {}).get('rows', [])]
    if stab:
        lines.append('\n**Loop stability (AC, Middlebrook double injection at the OTA input; `stab.md`)**\n')
        lines.append(head)
        P = [dict(r, **{f'pm_{r["mode"]}': r.get('pm_deg')}) for r in stab if 'error' not in r]
        for key, label in (('pm_normal', 'Phase margin, normal operation (closed-loop gain about 78)'),
                           ('pm_reset', 'Phase margin during reset (OTA as a unity-gain buffer)')):
            cs = {v: ac_cells(P, key, 'min', 1, v, sets) for v in VIEWS}
            row(label, '°', [cs['schematic'].get('typ'), cs['layout'].get('typ'), cs['schematic'].get('w50'),
                             cs['layout'].get('w50'), cs['schematic'].get('w70'), cs['layout'].get('w70'), None, None])
        cells = []
        for lim in (None, 50, 70):
            for v in VIEWS:
                R = [r for r in P if r['view'] == v and r['models'] in sets and 'pm_reset' in r and r['pm_reset'] is not None
                     and (lim is None or r['temp'] <= lim) and (lim is not None or (r['corner'], r['vdd'], r['temp']) == TYP)]
                if not R:
                    cells.append(None); continue
                bad = sum(1 for r in R if r['pm_reset'] <= 0)
                cells.append(f'{bad} of {len(R)}' if lim is not None else ('unstable' if bad else 'stable'))
        row('Conditions where reset oscillates (phase margin ≤ 0°), both model sets counted', '', cells + [None, None])
    dch = load('dchold_op.json')
    if dch:
        sys.path.insert(0, HERE)
        from char_dchold import suspect
        nu = sum(1 for r in dch['rows'] if 'error' not in r and suspect(r) and r['models'] in sets)
        lines.append('\n**DC bias after the inputs drift (operating point with the real pseudo-resistors, no input; AC around it; '
                     '`dchold.md`)**' + (f' ({nu} DC solutions that the circuit does not stay in are left out; LOG.md)' if nu else '') + '\n')
        lines.append(head)
        # DC solutions that a 60 s transient started from them leaves are not where the circuit settles (char_dchold.py verify)
        D = [dict(r, out_dev_abs_mv=abs(r['out_minus_vref_mv'])) for r in dch['rows'] if 'error' not in r and not suspect(r)]
        for key, label, unit, how, nd in (('input_cm_below_vref_mv', 'Input common mode below VREF after the drift', 'mV', 'max', 0),
                                          ('out_dev_abs_mv', 'Output distance from VREF after the drift', 'mV', 'max', 0),
                                          ('gain_10hz_db', 'Gain at 10 Hz after the drift', 'dB', 'min', 1),
                                          ('f_l_hz', 'High-pass corner after the drift (AC; blank below 1 mHz)', 'Hz', 'range', -1)):
            cs = {v: ac_cells(D, key, how, nd, v, sets) for v in VIEWS}
            row(label, unit, [cs['schematic'].get('typ'), cs['layout'].get('typ'), cs['schematic'].get('w50'),
                              cs['layout'].get('w50'), cs['schematic'].get('w70'), cs['layout'].get('w70'), None, None])
        cells = []
        for lim in (None, 50, 70):
            for v in VIEWS:
                R = [r for r in D if r['view'] == v and r['models'] in sets and (lim is None or r['temp'] <= lim)
                     and (lim is not None or (r['corner'], r['vdd'], r['temp']) == TYP)]
                if not R:
                    cells.append(None); continue
                bad = [r for r in R if not r['works']]
                if lim is None:
                    cells.append(', '.join(f'{"fails" if not r["works"] else "works"} [{TAG[r["models"]]}]' for r in R))
                else:
                    cells.append(f'{len(bad)} of {len(R)}')
        row('Conditions where the amplifier no longer works after the drift (output more than 100 mV from VREF or '
            'gain more than 1 dB from 37.8 dB), both model sets counted', '', cells + [None, None])
        dtr = load('dchold_tran.json')
        if dtr:
            T = [r for r in dtr['rows'] if 'error' not in r and r['models'] in sets and (r['corner'], r['vdd'], r['temp']) == TYP]
            if T:
                txt = ', '.join(('not within ' + f'{r["t_end_s"]:.0f} s' if r['t_cm_100mv_s'] is None else f'{r["t_cm_100mv_s"]:.0f} s')
                                + f' [{TAG[r["models"]]}]' for r in T)
                row('Time until the input common mode is 100 mV below VREF (transient, no input)', '', [txt] + [None] * 7)
    if mc:
        lines.append('\n**Monte Carlo at tt, 1.8 V, 27 °C** (mean ± 3σ, or median and minimum for CMRR)\n')
        lines.append(head)
        St = {v: mc_stats(mc, v) for v in VIEWS}
        for key, label, unit, summ, how, nd in MC_METRICS:
            cells = [mc_cell(St[v], key, summ, nd, sets)[0] for v in VIEWS]
            if any(cells):
                row(label, unit, [None] * 6 + cells)
    if tran:
        TR = tran_rows(tran)
        lines.append('\n**Large signal (transient analyses with the MOS pseudo-resistors)** (worst corners: '
                     'sf at 1.62 V and 0 °C; ff and fs at 1.98 V and 70 °C; schematic only. ss at 1.62 V and 0 °C is left out because '
                     'the amplifier oscillates there while reset is high, so reset cannot initialise it)\n')
        lines.append(head)
        typf = lambda r: (r['corner'], r['vdd'], r['temp']) == TYP
        for label, unit, sel, key, how, nd in TR_METRICS:
            cells = [tr_cell(TR, sel, key, how, nd, v, typf, sets) for v in VIEWS]
            w50 = tr_cell(TR, sel, key, how, nd, 'schematic', lambda r: r['temp'] <= 50, sets)
            w70 = tr_cell(TR, sel, key, how, nd, 'schematic', lambda r: True, sets)
            if any(cells + [w50, w70]):
                row(label, unit, cells + [w50, None, w70, None, None, None])
    return '\n'.join(lines), js, dict(ac=ac is not None, mc=mc is not None, mc_partial=load('mc.json') is None and mc is not None,
                                     tran=tran is not None, tran_partial=load('tran.json') is None and tran is not None)

PREAMBLE = """# Characterisation A: the existing amplifier (v1 tile, committed layout)

Generated by `design/sim/char/char_report.py` from `design/results/char/*.json`. Do not edit by hand.

All numbers are **simulation**, ngspice 42, SKY130 open_pdks `0fe599b2`. *Schematic* = schematic
simulation; *layout* = post-layout simulation of the netlist extracted from the committed layout with
Magic 8.3.710. Each headline cell is the **worse of the two SKY130 model sets** and names it:
[cl] = classic models, [co] = continuous models. Worst-corner cells also name the process corner,
supply and temperature. Corners: tt, ff, ss, fs, sf; supply 1.62, 1.8, 1.98 V (±10 %); temperature
0, 27, 37, 50, 70 °C. Typical = tt, 1.8 V, 27 °C. Test environment: 500 Ω + 5 pF pad path at the
input and the output, 15 pF ∥ 1 MΩ load. The v1 specification is 0–50 °C; the 0–70 °C column is
reported for completeness (DECISIONS.md). Transient runs: ngspice gear integration with chgtol = 1e-18 C
and reltol = 1e-4, except the 60 s no-reset artifact runs (trapezoidal, default reltol, chgtol = 1e-18 C);
at the default charge tolerance the floating amplifier input collects numerical charge errors of tens of mV
at the output (LOG.md, 5 Dec). Artifact recovery is the time until the output is back within 100 mV or
10 mV of a control run with no step (same settings) and stays there; each cell is the worse of the two
step polarities and names it. A THD within 3 times the run's numerical floor (the fit's content at 15, 25, 35
and 45 Hz) is given as an upper bound. The ±300 mV electrode offset is the ECG convention (Kruse and Lee,
2008, "a dc offset of up to 300 mV": https://www.analog.com/en/resources/technical-articles/biopotential-electrode-sensors-ecg-eeg-emg.html),
stricter than EEG needs; the EEG value in IEC 80601-2-26:2019 (clause 201.12.1.103) was not available.
"""

# ----------------------------------------------------------------------------- figures
C_SET = {'ngspice': '#257de0', 'combined': '#f47230'}       # categorical slots 1 and 2 (validated palette)
LS_VIEW = {'schematic': '-', 'layout': '--'}

def figures():
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    plt.rcParams.update({'font.size': 9, 'axes.spines.top': False, 'axes.spines.right': False,
                         'axes.grid': True, 'grid.color': '#dddddd', 'grid.linewidth': 0.6})
    made = []
    cv = load('ac_curves_tt.json')
    if cv:
        for fig_name, ykey, xkey, ylab, yscale in (
                ('fig_A1_noise_density', 'vin', 'fn', 'Input-referred noise (nV/√Hz)', 'log'),
                ('fig_A2_gain', 'g', 'f', 'Gain to the output pad (dB)', 'linear')):
            fig, ax = plt.subplots(figsize=(6.0, 3.4))
            for lib in ('ngspice', 'combined'):
                for view in VIEWS:
                    c = cv.get(f'{lib}_{view}')
                    if not c:
                        continue
                    y = np.array(c[ykey]) * (1e9 if ykey == 'vin' else 1)
                    ax.plot(c[xkey], y, LS_VIEW[view], color=C_SET[lib], lw=2 if view == 'schematic' else 1.5,
                            label=f'{SETNAME[lib]} models, {"schematic" if view == "schematic" else "post-layout"}')
            ax.axvspan(0.5, 100, color='#888888', alpha=0.12, lw=0)
            ax.text(np.sqrt(0.5 * 100), ax.get_ylim()[1], 'EEG band 0.5–100 Hz', ha='center', va='top', fontsize=8, color='#555555')
            ax.set_xscale('log'); ax.set_yscale(yscale)
            ax.set_xlabel('Frequency (Hz)'); ax.set_ylabel(ylab)
            ax.set_title('tt, 1.8 V, 27 °C (simulation)', fontsize=9, loc='left')
            ax.legend(fontsize=7.5, frameon=False)
            fig.tight_layout()
            for ext in ('png', 'pdf'):
                fig.savefig(os.path.join(RES, f'{fig_name}.{ext}'), dpi=200)
            plt.close(fig); made.append(fig_name)
    ac = load('ac_grid.json')
    if ac:
        fig, ax = plt.subplots(figsize=(6.0, 3.4))
        R = [r for r in ac['rows'] if r['view'] == 'schematic' and r['vdd'] == 1.8 and 'error' not in r]
        temps = sorted({r['temp'] for r in R})
        for lib in ('ngspice', 'combined'):
            lo = [min(r['f_lo_analytic_hz'] for r in R if r['models'] == lib and r['temp'] == t) for t in temps]
            hi = [max(r['f_lo_analytic_hz'] for r in R if r['models'] == lib and r['temp'] == t) for t in temps]
            tt = [next(r['f_lo_analytic_hz'] for r in R if r['models'] == lib and r['temp'] == t and r['corner'] == 'tt') for t in temps]
            ax.fill_between(temps, lo, hi, color=C_SET[lib], alpha=0.18, lw=0)
            ax.plot(temps, tt, '-o', color=C_SET[lib], lw=2, ms=4, label=f'{SETNAME[lib]} models, tt (band: all five corners)')
        ax.axhline(0.5, color='#555555', lw=1, ls=':')
        ax.text(temps[0], 0.5, ' detector band edge 0.5 Hz', va='bottom', fontsize=8, color='#555555')
        ax.axvspan(50, 70, color='#888888', alpha=0.10, lw=0)
        ax.text(60, ax.get_ylim()[0] if False else 1.5e-3, 'outside v1\nspec (0–50 °C)', ha='center', fontsize=7.5, color='#555555')
        ax.set_yscale('log'); ax.set_xlabel('Temperature (°C)'); ax.set_ylabel('High-pass corner f_L (Hz)')
        ax.set_title('f_L = 1/(2π R0 C2), R0 of the pseudo-resistor from a DC sweep (simulation)', fontsize=9, loc='left')
        ax.legend(fontsize=7.5, frameon=False, loc='upper left')
        fig.tight_layout()
        for ext in ('png', 'pdf'):
            fig.savefig(os.path.join(RES, f'fig_A3_fl_temperature.{ext}'), dpi=200)
        plt.close(fig); made.append('fig_A3_fl_temperature')
    mc = load('mc.json')
    if mc:
        fig, axs = plt.subplots(1, 3, figsize=(8.0, 3.2))
        for view in VIEWS:
            S = mc_stats(mc, view)
            for lib in ('ngspice', 'combined'):
                d = S.get(lib, {})
                lab = f'{SETNAME[lib]}, {"schematic" if view == "schematic" else "post-layout"}'
                for ax, key, xl in ((axs[0], 'out_offset_mv', 'Output DC offset (mV)'),
                                    (axs[1], 'gain_mismatch_pct', 'Channel gain mismatch (%)'),
                                    (axs[2], 'cmrr_50_db', 'CMRR at 50 Hz, re-referenced (dB)')):
                    if key in d and len(d[key][0]):
                        ax.hist(d[key][0], bins=25, histtype='step', color=C_SET[lib], ls=LS_VIEW[view], lw=1.5, label=lab)
                        ax.set_xlabel(xl, fontsize=8)
        axs[0].set_ylabel('Samples')
        h, l = axs[0].get_legend_handles_labels()
        fig.legend(h, l, ncol=4, fontsize=7, frameon=False, loc='upper left', bbox_to_anchor=(0.01, 0.92))
        fig.suptitle('Monte Carlo at tt, 1.8 V, 27 °C (simulation). Offset: process + mismatch (continuous), mismatch only '
                     '(classic). Gain mismatch, CMRR: two channels on one die.', fontsize=7.5, x=0.01, y=0.99, ha='left')
        fig.tight_layout(rect=(0, 0, 1, 0.89))
        for ext in ('png', 'pdf'):
            fig.savefig(os.path.join(RES, f'fig_A4_montecarlo.{ext}'), dpi=200)
        plt.close(fig); made.append('fig_A4_montecarlo')
    return made

if __name__ == '__main__':
    table, js, have = build()
    missing = [k for k in ('ac', 'mc', 'tran') if not have[k]]
    note = ''
    if have['mc_partial']:
        note += '\n**Monte Carlo is PARTIAL (mc_partial.json): the run has not finished.**\n'
    if have['tran_partial']:
        note += '\n**Transient results are PARTIAL (tran_partial.json): the run has not finished.**\n'
    if missing:
        note += f'\nNot yet available: {", ".join(missing)} (TODO(measure)).\n'
    open(os.path.join(RES, 'table_A.md'), 'w').write(PREAMBLE + note + '\n' + table + '\n')
    sets_txt = []
    for lib in ('ngspice', 'combined'):
        t, _, _ = build((lib,))
        sets_txt.append(f'\n## {SETNAME[lib].capitalize()} models only\n\n' + t)
    open(os.path.join(RES, 'table_A_sets.md'), 'w').write(PREAMBLE.replace('# Characterisation A', '# Characterisation A, per model set') + note + '\n'.join(sets_txt) + '\n')
    json.dump(js, open(os.path.join(RES, 'table_A.json'), 'w'), indent=1, ensure_ascii=False)
    made = figures()
    print('wrote table_A.md, table_A_sets.md, table_A.json;', ', '.join(made))
