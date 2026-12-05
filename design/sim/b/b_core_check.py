"""B schematic, step 2: DC operating point and loop stability of the core (ota_b in afe_b, biased by bias_b).

For each condition: one operating point (saturation margin of every OTA device, VDS - VDSAT, from the device's own
operating-point values), then Middlebrook's double injection at the OTA's inverting input (as part A,
char/char_stab.py) in normal operation (rst low) and in reset (rst high). The load on the OTA output is CL, the
input capacitance of the stage that follows (0.6 pF assumed by the hand analysis, section 6, until the 40 Hz
stage is drawn). ua0 is driven by an ideal source at 0 V.

The f_L elements are real MOS devices; their small-signal conductance at the operating point is what the AC
analysis uses (no linearised stand-in is needed, as it was for v1's pseudo-resistor).

  python3 b/b_core_check.py [--quick] [--cl F] [--tag T] [KEY=VALUE ...]   KEY: b_design.D or b_bias.P
  --quick: tt/ff/ss at 1.62 and 1.98 V, 0 and 70 C, classic and continuous (24 conditions); default: all 150
Writes ../results/b/core_check[_T].json and .md"""
import json, os, re, sys
from concurrent.futures import ProcessPoolExecutor
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE)); sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(os.path.dirname(HERE), 'char'))
import spice, b_bias, b_design
from char_stab import margins

OUT = os.path.join(spice.SIM_DIR, '..', 'results', 'b')
CORNERS = ('tt', 'ff', 'ss', 'fs', 'sf'); VDDS = (1.62, 1.8, 1.98); TEMPS = (0, 27, 37, 50, 70)
LIBS = ('ngspice', 'combined')
OTA_DEVS = ('m5', 'm1', 'm2', 'm31', 'm41', 'm6', 'm7')

def devpath(dev, d=None):
    d = dict(b_design.D, **(d or {}))
    model = {'m1': b_bias.PFL, 'm2': b_bias.PFL, 'm5': b_bias.PF, 'm7': b_bias.PF, 'm6': b_bias.NF}.get(dev, d['MIRR'])
    return f'@m.xdut.xafe.xa1.x{dev}.m{model}'

def netlist(p, d, cl, mode, run=None):
    t = b_design.top(p, d)
    if run:
        va, ia = ('1', '0') if run == 'v' else ('0', '1')
        t = t.replace('XA1 inn inp vo1 vdd vss vbo rstg rstb ota_b', f'XA1 innx inp vo1 vdd vss vbo rstg rstb ota_b\nVlg innx inn dc 0 ac {va}\nIlg 0 innx dc 0 ac {ia}')
    return t + f'''
XDUT ua0 ua1 rst vdd 0 eeg_afe_b_top
Vin ua0 0 0
CL ua1 0 {cl}
Vrst rst 0 {'{vdd}' if mode == 'reset' else 0}
.nodeset v(xdut.xafe.inn)=0.56 v(xdut.xafe.inp)=0.56 v(ua1)=0.56 v(xdut.vref)=0.56'''

def job(a):
    lib, corner, vdd, temp, p, d, cl = a
    spice.WORK = os.path.join(spice.SIM_DIR, 'work', f'bcore_{os.getpid()}'); os.makedirs(spice.WORK, exist_ok=True)
    base = dict(models=lib, corner=corner, vdd=vdd, temp=temp)
    tag = f'{lib}_{corner}_{vdd}_{temp}'
    try:
        dp = lambda x: devpath(x, d)
        probes = ' '.join(f'{dp(x)}[vds] {dp(x)}[vdsat] {dp(x)}[id] {dp(x)}[gm]' for x in OTA_DEVS)
        body = f'''
.option gmin=1e-15 abstol=1e-16
Vdd vdd 0 {vdd}
{netlist(p, d, cl, 'normal').replace('{vdd}', str(vdd))}
.control
op
print v(ua1) v(xdut.vref) v(xdut.xafe.inn) v(xdut.xafe.inp) v(xdut.xafe.xa1.d1) v(xdut.xafe.xa1.y) v(xdut.xafe.xa1.t) i(vdd)
print {probes}
.endc'''
        r = spice.run(body, corner=corner, temp=temp, name=f'bcop_{tag}', quiet=True, lib=spice.lib_path(lib))
        v = b_bias.parse(r.stdout)
        sat = {x: abs(v[f'{dp(x)}[vds]']) - abs(v[f'{dp(x)}[vdsat]']) for x in OTA_DEVS}
        base.update(vo1=v['v(ua1)'], vref=v['v(xdut.vref)'], inn=v['v(xdut.xafe.inn)'], inp=v['v(xdut.xafe.inp)'],
                    d1=v['v(xdut.xafe.xa1.d1)'], y=v['v(xdut.xafe.xa1.y)'], t=v['v(xdut.xafe.xa1.t)'],
                    idd_ua=-v['i(vdd)'] * 1e6, sat_mv={x: 1e3 * s for x, s in sat.items()},
                    id_ua={x: 1e6 * abs(v[f'{dp(x)}[id]']) for x in OTA_DEVS}, gm_us={x: 1e6 * v[f'{dp(x)}[gm]'] for x in OTA_DEVS})
        for mode in ('normal', 'reset'):
            res = []
            for run in ('v', 'i'):
                body = f'''
.option gmin=1e-15 abstol=1e-16
Vdd vdd 0 {vdd}
{netlist(p, d, cl, mode, run).replace('{vdd}', str(vdd))}
.control
op
ac dec 20 0.01 100meg
wrdata bc{run}.txt v(xdut.xafe.innx) v(xdut.xafe.inn) v.xdut.xafe.vlg#branch
.endc'''
                spice.run(body, corner=corner, temp=temp, name=f'bcac_{tag}_{mode}_{run}', quiet=True, lib=spice.lib_path(lib))
                res.append(spice.load(f'bc{run}.txt'))
            f = res[0][:, 0]
            c = lambda dd, k: dd[:, 1 + 3 * k] + 1j * dd[:, 2 + 3 * k]
            tv = -c(res[0], 1) / c(res[0], 0)
            iv = c(res[1], 2)            # current through Vlg from innx to inn: the injected part that enters the return side
            ti = iv / (1 - iv)           # as part A (char/char_stab.py)
            T = (tv * ti - 1) / (tv + ti + 2)
            m = margins(f, T)
            base[mode] = m
    except Exception as e:
        base['error'] = repr(e)[:300]
    return base

def render(rows, cl, extra):
    ok = [r for r in rows if 'error' not in r]
    L = [f'# B core: operating point and loop stability (schematic simulation){" — " + extra if extra else ""}\n',
         f'Generated by `design/sim/b/b_core_check.py`. OTA output loaded by CL = {cl * 1e12:g} pF. Phase margin by double injection at '
         'the OTA\'s inverting input; "reset" = rst high (unity-gain buffer).\n']
    err = [r for r in rows if 'error' in r]
    if err:
        L.append(f'**{len(err)} conditions failed:** ' + '; '.join(f'{r["models"]} {r["corner"]} {r["vdd"]} {r["temp"]}: {r["error"][:80]}' for r in err[:6]) + '\n')
    for lib in LIBS:
        rs = [r for r in ok if r['models'] == lib]
        if not rs:
            continue
        L.append(f'## {"classic" if lib == "ngspice" else "continuous"} models ({len(rs)} conditions)\n')
        for mode in ('normal', 'reset'):
            pm = [r[mode]['pm_deg'] for r in rs if r[mode]['pm_deg'] is not None]
            pmin = [r[mode]['pm_min_deg'] for r in rs if r[mode]['pm_min_deg'] is not None]
            fc = [r[mode]['f_cross_hz'] for r in rs if r[mode]['f_cross_hz']]
            w = min(rs, key=lambda r: r[mode]['pm_min_deg'] if r[mode]['pm_min_deg'] is not None else 999)
            L.append(f'- **{mode}:** phase margin {min(pmin):.1f}–{max(pm):.1f}° (worst: {w["corner"]} {w["vdd"]} V {w["temp"]} °C), '
                     f'crossover {min(fc) / 1e3:.0f}–{max(fc) / 1e3:.0f} kHz, most crossings at one condition {max(r[mode]["n_cross"] for r in rs)}.')
        L.append('')
        L.append('| | ' + ' | '.join(OTA_DEVS) + ' |')
        L.append('|---|' + '---|' * len(OTA_DEVS))
        L.append('| smallest VDS − VDSAT (mV) | ' + ' | '.join(f'{min(r["sat_mv"][x] for r in rs):.0f}' for x in OTA_DEVS) + ' |')
        L.append('| drain current (µA) | ' + ' | '.join(f'{min(r["id_ua"][x] for r in rs):.2f}–{max(r["id_ua"][x] for r in rs):.2f}' for x in OTA_DEVS) + ' |')
        L.append('')
        L.append(f'vo1 − VREF {min(r["vo1"] - r["vref"] for r in rs) * 1e3:.1f} to {max(r["vo1"] - r["vref"] for r in rs) * 1e3:.1f} mV; '
                 f'inn − VREF {min(r["inn"] - r["vref"] for r in rs) * 1e3:.2f} to {max(r["inn"] - r["vref"] for r in rs) * 1e3:.2f} mV; '
                 f'inp − VREF {min(r["inp"] - r["vref"] for r in rs) * 1e3:.2f} to {max(r["inp"] - r["vref"] for r in rs) * 1e3:.2f} mV; '
                 f'supply current {min(r["idd_ua"] for r in rs):.2f}–{max(r["idd_ua"] for r in rs):.2f} µA.\n')
    return '\n'.join(L) + '\n'

if __name__ == '__main__':
    args = sys.argv[1:]
    cl = float(args[args.index('--cl') + 1]) if '--cl' in args else 0.6e-12
    tag = args[args.index('--tag') + 1] if '--tag' in args else ''
    p, d = {}, {}
    for a in args:
        if '=' in a:
            k, x = a.split('=')
            if k in b_design.D:
                d[k] = type(b_design.D[k])(x)
            else:
                p[k] = type(b_bias.P[k])(x) if not isinstance(b_bias.P[k], str) else x
    if '--quick' in args:
        J = [(l, c, v, t, p, d, cl) for l in LIBS for c in ('tt', 'ff', 'ss') for v in (1.62, 1.98) for t in (0, 70)]
    else:
        J = [(l, c, v, t, p, d, cl) for l in LIBS for c in CORNERS for v in VDDS for t in TEMPS]
    with ProcessPoolExecutor(max_workers=os.cpu_count() or 2) as ex:
        rows = list(ex.map(job, J))
    suffix = f'_{tag}' if tag else ''
    json.dump(dict(pdk='open_pdks sky130 0fe599b2', cl_f=cl, design=dict(b_design.D, **d), bias=dict(b_bias.P, **p), rows=rows),
              open(os.path.join(OUT, f'core_check{suffix}.json'), 'w'), indent=1)
    md = render(rows, cl, tag)
    open(os.path.join(OUT, f'core_check{suffix}.md'), 'w').write(md)
    print(md)
