"""Characterisation A4: where the input-referred noise comes from, device by device.

ngspice's noise analysis keeps every noise generator's contribution to the output (`onoise.<device>.*`).
This script groups them by circuit block, refers them to the input with the analysis' own gain
(onoise_spectrum / inoise_spectrum), integrates over 0.5-100 Hz and 0.5-35 Hz, and splits flicker
(1/f) from thermal/shot noise. Schematic view only: the post-layout noise is within 1 % of the
schematic (results/char/ac_grid.json), and the extracted device names differ.

Conditions: typical (tt, 1.8 V, 27 C) for both model sets, and the worst noise conditions of the PVT
sweep: classic fs 1.62 V at 50 C (worst over 0-50 C) and at 70 C (worst over 0-70 C).
The per-device spectra need the pts_per_summary argument of the noise command.
Pseudo-resistors are linearised at their R0 (as char_ac.py), so their noise is the thermal noise
of R0; the DC-only 1e12 ohm + 1e19 H branch is reported separately to show it adds nothing.

  python3 char/char_noise_breakdown.py
Writes ../results/char/noise_breakdown.json and noise_breakdown.md"""
import json, os, re, sys
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE)); sys.path.insert(0, HERE)
import spice, tb_postlayout as tp
import char_ac as ca

_trapz = getattr(np, 'trapezoid', None) or np.trapz
CONDS = [('ngspice', 'tt', 1.8, 27), ('combined', 'tt', 1.8, 27), ('ngspice', 'fs', 1.62, 50), ('ngspice', 'fs', 1.62, 70)]
GROUPS = [   # (label, regex on the generator name)
    ('Input pair M1, M2', r'\.xa1\.xm[12]\.'),
    ('Load mirror M3, M4', r'\.xa1\.xm[34][abc]\.'),
    ('Tail source M5', r'\.xa1\.xm5\.'),
    ('Second stage M6, M7, Rz', r'\.xa1\.(xm[67]\.|xrz)'),
    ('Pseudo-resistors (R0)', r'\.xpr[12]\.rpr'),
    ('DC-only helper branch (1e12 ohm)', r'\.xpr[12]\.rdc'),
    ('Bias and VREF', r'\.xbias\.'),
    ('Test fixture (500 ohm pads, 1 Mohm load)', r'^onoise_r(sw[12]|l)'),
]

def _read_ascii_raw(fn):
    """Minimal reader for an ngspice ASCII rawfile with one real plot."""
    lines = open(fn).read().splitlines()
    i = next(k for k, l in enumerate(lines) if l.startswith('No. Variables'))
    nv = int(lines[i].split(':')[1]); npnt = int(lines[i + 1].split(':')[1])
    j = next(k for k, l in enumerate(lines) if l.startswith('Variables:'))
    names = [lines[j + 1 + v].split()[1] for v in range(nv)]
    k = next(kk for kk, l in enumerate(lines) if l.startswith('Values:')) + 1
    vals = []
    toks = ' '.join(lines[k:]).split()
    # each point: index, then nv values
    p = 0
    data = np.zeros((npnt, nv))
    for pt in range(npnt):
        p += 1                     # point index
        for v in range(nv):
            data[pt, v] = float(toks[p].split(',')[0]); p += 1
    return {n: data[:, v] for v, n in enumerate(names)}

def run(lib, corner, vdd, temp):
    spice.WORK = os.path.join(spice.SIM_DIR, 'work', f'nz_{os.getpid()}')
    os.makedirs(spice.WORK, exist_ok=True)
    r0 = ca.R0[(lib, corner, temp)]
    tag = f'nzb_{lib}_{corner}_{vdd}_{temp}'
    fn = ca._netlist('schematic', r0, tag)
    n = tp.NODES['schematic']
    raw = f'{tag}.raw'
    body = f'''
.option abstol=1e-15 gmin=1e-15 sparse
.include {fn}
Vdd vdd 0 {vdd}
Vin src 0 dc 0 ac 1
Vrst rst 0 0
{tp.ENV.format(cell=n['cell'])}
.nodeset v({n['inn']})=0.45 v({n['inp']})=0.45 v(ua1)=0.45 v({n['vref']})=0.45
.control
op
noise v(pad) Vin dec 40 0.5 100 1
setplot noise1
set filetype=ascii
write {raw} all
.endc'''
    spice.run(body, corner=corner, temp=temp, name=tag, quiet=True, lib=spice.lib_path(lib))
    d = _read_ascii_raw(spice.path(raw))
    f = d['frequency']
    gain = d['onoise_spectrum'] / d['inoise_spectrum']
    # one entry per generator: device totals have no component suffix; take the components instead
    comps = {k: v for k, v in d.items() if k.startswith('onoise') and k != 'onoise_spectrum'}
    leaf = {}
    for k, v in comps.items():
        # MOSFET: 'onoise.m.<path>.<model>.<component>'; resistor: 'onoise_r.<path>_<thermal|1overf>'
        if re.search(r'\.(1overf|id|igb|igd|igs|rbdb|rbpb|rbpd|rbps|rbsb|rd|rg|rs)$', k) or re.search(r'_(thermal|1overf)$', k):
            leaf[k] = v
    tot_out = d['onoise_spectrum'] ** 2
    leaf_sum = sum(v ** 2 for v in leaf.values())
    check = float(np.max(np.abs(leaf_sum / tot_out - 1)))
    def integ(psd_in, a, b):
        m = (f >= a) & (f <= b)
        return float(_trapz(psd_in[m], f[m]))
    out = dict(models=lib, corner=corner, vdd=vdd, temp=temp, r0_ohm=r0, leaf_sum_check=check, bands={})
    for (a, b) in ((0.5, 100), (0.5, 35)):
        total = integ(d['inoise_spectrum'] ** 2, a, b)
        rows, assigned = [], 0.0
        for label, rx in GROUPS:
            ks = [k for k in leaf if re.search(rx, k)]
            p_all = integ(sum(leaf[k] ** 2 for k in ks) / gain ** 2, a, b) if ks else 0.0
            p_fl = integ(sum(leaf[k] ** 2 for k in ks if re.search(r'1overf$', k)) / gain ** 2, a, b) if ks else 0.0
            assigned += p_all
            rows.append(dict(block=label, uv_rms=float(np.sqrt(p_all) * 1e6), share_pct=100 * p_all / total,
                             flicker_pct_of_block=(100 * p_fl / p_all) if p_all > 0 else 0.0))
        rows.append(dict(block='Other', uv_rms=float(np.sqrt(max(total - assigned, 0)) * 1e6),
                         share_pct=100 * (total - assigned) / total, flicker_pct_of_block=None))
        out['bands'][f'{a:g}-{b:g} Hz'] = dict(total_uv_rms=float(np.sqrt(total) * 1e6), blocks=rows)
    for fn2 in os.listdir(spice.WORK):
        if tag in fn2:
            try: os.remove(os.path.join(spice.WORK, fn2))
            except OSError: pass
    return out

if __name__ == '__main__':
    res = [run(*c) for c in CONDS]
    json.dump(dict(pdk='open_pdks sky130 0fe599b2afb6708d281543108caf8310912f54af', conditions=res),
              open(os.path.join(ca.OUT, 'noise_breakdown.json'), 'w'), indent=1)
    L = ['# Noise breakdown by block (schematic simulation)\n',
         'Generated by `design/sim/char/char_noise_breakdown.py`. Input-referred, integrated over the band; '
         'share = fraction of the total noise POWER. Flicker = the 1/f part of that block.\n']
    for r in res:
        for band, b in r['bands'].items():
            L.append(f'\n**{"classic" if r["models"] == "ngspice" else "continuous"} models, {r["corner"]} {r["vdd"]:g} V '
                     f'{r["temp"]} °C, {band}: total {b["total_uv_rms"]:.2f} µVrms** (R0 = {r["r0_ohm"]:.3g} Ω; '
                     f'sum of generators vs total: max deviation {100 * r["leaf_sum_check"]:.2f} %)\n')
            L.append('| Block | µVrms | Share of power (%) | Flicker part of block (%) |\n|---|---|---|---|')
            for x in b['blocks']:
                fl = '–' if x['flicker_pct_of_block'] is None else f'{x["flicker_pct_of_block"]:.0f}'
                L.append(f'| {x["block"]} | {x["uv_rms"]:.3f} | {x["share_pct"]:.1f} | {fl} |')
    open(os.path.join(ca.OUT, 'noise_breakdown.md'), 'w').write('\n'.join(L) + '\n')
    for r in res:
        b = r['bands']['0.5-100 Hz']
        print(r['models'], r['corner'], r['vdd'], r['temp'], f'total {b["total_uv_rms"]:.3f} uV, check {r["leaf_sum_check"]:.2e}',
              '; '.join(f'{x["block"]}: {x["share_pct"]:.1f}%' for x in b['blocks']))
