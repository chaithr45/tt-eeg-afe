"""Characterisation A1: small-signal metrics of the existing amplifier over process, supply and
temperature, for the schematic and the extracted layout, with both SKY130 model sets.

What is new against tb_postlayout.py / corners.py:
  * the pseudo-resistors are linearised at the R0 measured for THIS model set, corner and temperature
    (char/pr_r0.py), instead of one fixed 1.3e13 ohm; R0 falls from ~1e14 ohm at 0 C to ~1e12 ohm at
    70 C, so the high-pass corner and the low-frequency noise move a lot with temperature;
  * supply 1.62 / 1.8 / 1.98 V (+-10 %), temperature 0 / 27 / 37 / 50 / 70 C;
  * extra metrics: noise over 0.5-35 Hz and over the full band, NEF and PEF, input impedance at
    1 Hz and 50 Hz (at the chip pin, with the 500 ohm + 5 pF pad model, and at the tile input ua0).

Test environment (same as tb_postlayout.py): src -> 500 ohm -> ua0 (5 pF) -> core -> ua1 -> 500 ohm -> pad
(15 pF || 1 MOhm). Both views use the on-chip bias and VREF. MIM capacitors as ideal capacitors.

  python3 char/char_ac.py            full grid (2 model sets x 2 views x 5 corners x 3 supplies x 5 temps)
  python3 char/char_ac.py --quick    tt only, 1.8 V, 27 C
Writes ../results/char/ac_grid.json (one row per condition) and ac_curves_tt.json (tt/1.8 V/27 C curves)."""
import json, os, re, sys, time, itertools
from concurrent.futures import ProcessPoolExecutor
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import spice, tb_postlayout as tp

_trapz = getattr(np, 'trapezoid', None) or np.trapz
OUT = os.path.join(spice.SIM_DIR, '..', 'results', 'char')
LIBS = ('ngspice', 'combined')
VIEWS = ('schematic', 'layout')
CORNERS = ('tt', 'ff', 'ss', 'fs', 'sf')
VDDS = (1.62, 1.8, 1.98)
TEMPS = (0, 27, 37, 50, 70)
K, Q = 1.380649e-23, 1.602176634e-19
CP_PAD = 5e-12

R0 = {(r['models'], r['corner'], r['temp']): r['r0_ohm']
      for r in json.load(open(os.path.join(OUT, 'pr_r0.json')))}

def _netlist(which, r0, tag):
    fn = tp.netlist(which, small_signal=True)
    # Rpr = R0 for AC and noise. A 1e12-ohm branch in series with a 1e19 H inductor gives the
    # operating point a well-conditioned DC path (the inductor is a short at DC) and is open at every
    # analysis frequency (|j w L| > 6e16 ohm at 0.01 Hz), so it adds no AC load and no noise there.
    t = open(spice.path(fn)).read().replace('Rpr a b 1.3e13', f'Rpr a b {r0:.6g}\nRdc a xdc 1e12\nLdc xdc b 1e19')
    assert f'Rpr a b {r0:.6g}' in t
    out = f'{which}_{tag}.spice'
    open(spice.path(out), 'w').write(t)
    return out

def _op(stdout):
    op = {}
    for l in stdout.splitlines():
        m = re.match(r'\s*(\S+)\s*=\s*([-+0-9.eE]+)\s*$', l)
        if m:
            op[m.group(1).lower()] = float(m.group(2))
    return op

def condition(lib, which, corner, vdd, temp):
    tag = f'{lib}_{corner}_{vdd}_{temp}'
    spice.WORK = os.path.join(spice.SIM_DIR, 'work', f'char_{os.getpid()}')
    os.makedirs(spice.WORK, exist_ok=True)
    r0 = R0[(lib, corner, temp)]
    n = tp.NODES[which]
    fn = _netlist(which, r0, tag)
    libp = spice.lib_path(lib)
    m5 = '@m.xcore.xafe.xa1.xm5.msky130_fd_pr__pfet_01v8'
    extra = f'print {m5}[vds] {m5}[vdsat]' if which == 'schematic' else ''
    name = f'ac_{which}_{tag}'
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
print v(ua1) i(Vdd) v({n['vref']})
{extra}
ac dec 20 0.01 1meg
wrdata {name}_ac.txt db(v(pad)) real(i(Vin)) imag(i(Vin)) real(v(ua0)) imag(v(ua0))
noise v(pad) Vin dec 20 0.01 100k
setplot noise1
wrdata {name}_n.txt inoise_spectrum
.endc'''
    r = spice.run(body, corner=corner, temp=temp, name=name, quiet=True, lib=libp)
    op = _op(r.stdout)
    row = dict(models=lib, view=which, corner=corner, vdd=vdd, temp=temp, r0_ohm=r0)
    try:
        d = spice.load(f'{name}_ac_ac.txt' if False else f'{name}_ac.txt')
    except Exception as e:
        row['error'] = 'ac failed'
        return row
    f, g = d[:, 0], d[:, 1]
    iin = -(d[:, 3] + 1j * d[:, 5])          # current delivered by the 1 V source
    vua0 = d[:, 7] + 1j * d[:, 9]
    gm = g.max(); band = np.where(g > gm - 3)[0]
    f_lo, f_hi = float(f[band[0]]), float(f[band[-1]])
    nz = spice.load(f'{name}_n.txt'); fn_, vin = nz[:, 0], nz[:, 1]
    def integ(a, b):
        m = (fn_ >= a) & (fn_ <= b)
        return float(np.sqrt(_trapz(vin[m] ** 2, fn_[m])))
    def at(x, y, f0):
        return np.interp(np.log10(f0), np.log10(x), y)
    zpin = {f0: 1 / complex(at(f, iin.real, f0), at(f, iin.imag, f0)) for f0 in (1, 50)}
    # tile input ua0: subtract the pad capacitance current from the source current
    zt = {}
    for f0 in (1, 50):
        v0 = complex(at(f, vua0.real, f0), at(f, vua0.imag, f0))
        i0 = complex(at(f, iin.real, f0), at(f, iin.imag, f0)) - v0 * 2j * np.pi * f0 * CP_PAD
        zt[f0] = v0 / i0
    idd = -op.get('i(vdd)', np.nan)
    tk = temp + 273.15
    ut, kt4 = K * tk / Q, 4 * K * tk
    def nef(vrms, bw):
        return vrms * np.sqrt(2 * idd / (np.pi * ut * kt4 * bw))
    n_full = integ(max(f_lo, 0.01), f_hi)
    n_eeg = integ(0.5, 100)
    row.update(gain_db=round(float(gm), 3), f_lo_hz=round(f_lo, 4), f_hi_khz=round(f_hi / 1e3, 3),
               f_lo_analytic_hz=round(1 / (2 * np.pi * r0 * 154e-15), 4),
               noise_0p5_100_uv=round(n_eeg * 1e6, 3), noise_0p5_35_uv=round(integ(0.5, 35) * 1e6, 3),
               noise_full_uv=round(n_full * 1e6, 3),
               density_1hz_nv=round(float(at(fn_, vin, 1)) * 1e9, 1), density_10hz_nv=round(float(at(fn_, vin, 10)) * 1e9, 1),
               idd_ua=round(idd * 1e6, 3), vout_v=round(op.get('v(ua1)', np.nan), 4),
               vref_v=round(op.get(f'v({n["vref"]})'.lower(), np.nan), 4),
               nef_full=round(float(nef(n_full, f_hi - f_lo)), 2), nef_0p5_100=round(float(nef(n_eeg, 99.5)), 2),
               zin_pin_1hz_gohm=round(abs(zpin[1]) / 1e9, 3), zin_pin_50hz_mohm=round(abs(zpin[50]) / 1e6, 2),
               zin_tile_1hz_gohm=round(abs(zt[1]) / 1e9, 3), zin_tile_50hz_mohm=round(abs(zt[50]) / 1e6, 2))
    row['pef_full'] = round(row['nef_full'] ** 2 * vdd, 1)
    row['pef_0p5_100'] = round(row['nef_0p5_100'] ** 2 * vdd, 1)
    if which == 'schematic':
        row['m5_margin_v'] = round(abs(op.get(f'{m5}[vds]', np.nan)) - abs(op.get(f'{m5}[vdsat]', np.nan)), 3)
    # PSRR: supply-to-output gain at 50 Hz
    pname = f'psr_{which}_{tag}'
    pbody = body.split('.control')[0].replace(f'Vdd vdd 0 {vdd}', f'Vdd vdd 0 dc {vdd} ac 1').replace(
        'Vin src 0 dc 0 ac 1', 'Vin src 0 0') + f'''
.control
op
ac lin 1 50 50
wrdata {pname}.txt db(v(pad))
.endc'''
    spice.run(pbody, corner=corner, temp=temp, name=pname, quiet=True, lib=libp)
    try:
        row['psrr_50hz_db'] = round(row['gain_db'] - float(spice.load(f'{pname}.txt')[1]), 1)
    except Exception:
        row['psrr_50hz_db'] = None
    if (corner, vdd, temp) == ('tt', 1.8, 27):
        row['_curves'] = dict(f=f.tolist(), g=g.tolist(), fn=fn_.tolist(), vin=vin.tolist())
    for fn2 in os.listdir(spice.WORK):
        if tag in fn2:
            try: os.remove(os.path.join(spice.WORK, fn2))
            except OSError: pass
    return row

def _job(args):
    try:
        return condition(*args)
    except Exception as e:
        return dict(models=args[0], view=args[1], corner=args[2], vdd=args[3], temp=args[4], error=repr(e)[:200])

if __name__ == '__main__':
    quick = '--quick' in sys.argv
    grid = [(l, v, c, s, t) for l in LIBS for v in VIEWS
            for c in (('tt',) if quick else CORNERS) for s in ((1.8,) if quick else VDDS)
            for t in ((27,) if quick else TEMPS)]
    t0 = time.time()
    rows, curves = [], {}
    with ProcessPoolExecutor(max_workers=os.cpu_count() or 2) as ex:
        for row in ex.map(_job, grid):
            cv = row.pop('_curves', None)
            if cv:
                curves[f'{row["models"]}_{row["view"]}'] = cv
            rows.append(row)
            if 'error' in row:
                print('ERROR', row, flush=True)
            else:
                print(f'{row["models"]:8s} {row["view"]:9s} {row["corner"]} {row["vdd"]:.2f} V {row["temp"]:2d} C | '
                      f'{row["gain_db"]:.2f} dB {row["f_lo_hz"]:.4f} Hz-{row["f_hi_khz"]:.1f} kHz | '
                      f'n {row["noise_0p5_100_uv"]:.2f}/{row["noise_0p5_35_uv"]:.2f} uV | Idd {row["idd_ua"]:.2f} | '
                      f'vout {row["vout_v"]:.3f} | PSRR {row["psrr_50hz_db"]} | NEF {row["nef_full"]}/{row["nef_0p5_100"]}', flush=True)
    os.makedirs(OUT, exist_ok=True)
    name = 'ac_quick.json' if quick else 'ac_grid.json'
    json.dump(dict(pdk='open_pdks sky130 0fe599b2afb6708d281543108caf8310912f54af', rows=rows),
              open(os.path.join(OUT, name), 'w'), indent=1)
    if curves:
        json.dump(curves, open(os.path.join(OUT, 'ac_curves_tt.json'), 'w'))
    print(f'wrote results/char/{name}; {len(rows)} rows in {time.time() - t0:.0f} s')
