"""B characterisation, small-signal part of the part A table: operating point, gain, f_L, f_H, noise, PSRR,
supply current and NEF, over every PVT condition (5 corners x 3 supplies x 5 temperatures x 2 model sets).

Test environment as part A (tb_postlayout.ENV): 500 Ohm + 5 pF on the input pin, 500 Ohm + 15 pF || 1 MOhm on
the output pad, rst low. The f_L elements, reset elements and every other device are the real MOS devices,
linearised at the operating point by the AC and noise analyses (no stand-in resistor, unlike v1's pseudo-resistor).

Definitions (as part A, char_ac.py): gain = |v(pad)/v(src)| at 10 Hz; f_L, f_H = the frequencies where the gain is
3 dB below its maximum; input-referred noise = output noise / |gain| integrated over 0.5-100 Hz, 0.5-35 Hz and the
-3 dB band; PSRR at 50 Hz = (gain from the input) / (gain from the supply), both to the pad;
NEF = v_n,in * sqrt(2 I_tot / (pi UT 4kT BW)) with BW = (pi/2)(f_H - f_L) for the full band.

  python3 b/b_char.py [--quick] [--tag T] [KEY=VALUE ...]      KEY: b_design.D or b_bias.P
Writes ../results/b/char[_T].json and .md"""
import json, math, os, sys
from concurrent.futures import ProcessPoolExecutor
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE)); sys.path.insert(0, HERE)
import spice, b_bias, b_design
import tb_postlayout as tp

OUT = os.path.join(spice.SIM_DIR, '..', 'results', 'b')
CORNERS = ('tt', 'ff', 'ss', 'fs', 'sf'); VDDS = (1.62, 1.8, 1.98); TEMPS = (0, 27, 37, 50, 70)
LIBS = ('ngspice', 'combined')
K = 1.380649e-23; Q = 1.602176634e-19
_trapz = getattr(np, 'trapezoid', None) or np.trapz

def body(vdd, p, d):
    return f'''
.option gmin=1e-15 abstol=1e-16
{b_design.top(p, d)}
Vdd vdd 0 {vdd} ac 0
Vin src 0 dc 0 ac 1
Vrst rst 0 0
{tp.ENV.format(cell='eeg_afe_b_top')}
.nodeset v(xcore.xafe.inn)=0.56 v(xcore.xafe.inp)=0.56 v(xcore.vref)=0.56
.control
op
print v(pad) v(ua1) v(xcore.vref) v(xcore.xafe.inn) v(xcore.xafe.inp) i(vdd)
ac dec 20 0.001 1meg
wrdata bch_g.txt v(pad)
alter Vin ac = 0
alter Vdd ac = 1
ac lin 1 50 50
print v(pad)
alter Vin ac = 1
alter Vdd ac = 0
noise v(pad) Vin dec 20 0.05 10k
setplot noise1
wrdata bch_n.txt onoise_spectrum
.endc'''

def band(f, s, f1, f2):
    m = (f >= f1) & (f <= f2)
    return float(math.sqrt(_trapz(s[m] ** 2, f[m])))

def job(a):
    lib, corner, vdd, temp, p, d = a
    spice.WORK = os.path.join(spice.SIM_DIR, 'work', f'bch_{os.getpid()}'); os.makedirs(spice.WORK, exist_ok=True)
    base = dict(models=lib, corner=corner, vdd=vdd, temp=temp)
    try:
        r = spice.run(body(vdd, p, d), corner=corner, temp=temp, name=f'bch_{lib}_{corner}_{vdd}_{temp}', quiet=True, lib=spice.lib_path(lib))
        v = {}
        for l in r.stdout.splitlines():
            if '=' in l and l.strip().startswith(('v(', 'i(')):
                k, x = l.split('=', 1)
                v[k.strip()] = x.strip()
        num = lambda k: float(v[k].split(',')[0])
        g = spice.load('bch_g.txt'); f = g[:, 0]; gain = np.abs(g[:, 1] + 1j * g[:, 2])
        n = spice.load('bch_n.txt'); fn = n[:, 0]; on = n[:, 1]
        g10 = float(np.interp(np.log10(10), np.log10(f), gain))
        gmax = gain.max(); k = gain.argmax()
        lo = np.where(gain[:k] < gmax / math.sqrt(2))[0]; hi = np.where(gain[k:] < gmax / math.sqrt(2))[0]
        fl = float(np.interp(gmax / math.sqrt(2), [gain[lo[-1]], gain[lo[-1] + 1]], [f[lo[-1]], f[lo[-1] + 1]])) if len(lo) else None
        fh = float(np.interp(gmax / math.sqrt(2), [gain[k + hi[0]], gain[k + hi[0] - 1]], [f[k + hi[0]], f[k + hi[0] - 1]])) if len(hi) else None
        gin = np.interp(np.log10(fn), np.log10(f), gain); inn = on / gin
        idd = -num('i(vdd)')
        psv = v['v(pad)'] if False else None
        # the second print of v(pad) is the supply-to-pad gain at 50 Hz (complex: "re, im")
        prints = [l for l in r.stdout.splitlines() if l.strip().startswith('v(pad)')]
        re_, im_ = [float(x) for x in prints[-1].split('=')[1].split(',')]
        a_sup = abs(complex(re_, im_)); a50 = float(np.interp(np.log10(50), np.log10(f), gain))
        ut = K * (temp + 273.15) / Q
        nb = band(fn, inn, 0.5, 100)
        full = band(fn, inn, fl, fh) if fl and fh else None
        nef = full * math.sqrt(2 * idd / (math.pi * ut * 4 * K * (temp + 273.15) * (math.pi / 2) * (fh - fl))) if full else None
        base.update(pad_v=float(prints[0].split('=')[1]) if prints else None, vref=num('v(xcore.vref)'), inn=num('v(xcore.xafe.inn)'),
                    inp=num('v(xcore.xafe.inp)'), idd_ua=idd * 1e6, gain_db=20 * math.log10(g10), gain_max_db=20 * math.log10(gmax),
                    f_l_hz=fl, f_h_hz=fh, noise_05_100_uv=nb * 1e6, noise_05_35_uv=band(fn, inn, 0.5, 35) * 1e6,
                    noise_full_uv=full * 1e6 if full else None,
                    noise_1hz_nv=float(np.interp(0, np.log10(fn), inn)) * 1e9, noise_10hz_nv=float(np.interp(1, np.log10(fn), inn)) * 1e9,
                    psrr50_db=20 * math.log10(a50 / a_sup), nef=nef)
    except Exception as e:
        base['error'] = repr(e)[:300]
    return base

METRICS = [('gain_db', 'Mid-band gain (10 Hz, at the pad)', 'dB', '{:.2f}'), ('f_l_hz', 'f_L (−3 dB)', 'Hz', '{:.3f}'),
           ('f_h_hz', 'f_H (−3 dB)', 'Hz', '{:.1f}'), ('noise_05_100_uv', 'Input-referred noise, 0.5–100 Hz', 'µVrms', '{:.2f}'),
           ('noise_05_35_uv', 'Input-referred noise, 0.5–35 Hz', 'µVrms', '{:.2f}'), ('noise_full_uv', 'Input-referred noise, −3 dB band', 'µVrms', '{:.2f}'),
           ('noise_1hz_nv', 'Noise density at 1 Hz', 'nV/√Hz', '{:.0f}'), ('noise_10hz_nv', 'Noise density at 10 Hz', 'nV/√Hz', '{:.0f}'),
           ('psrr50_db', 'PSRR at 50 Hz', 'dB', '{:.1f}'), ('idd_ua', 'Supply current', 'µA', '{:.2f}'), ('nef', 'NEF, −3 dB band', '', '{:.2f}')]

def render(rows, tag):
    ok = [r for r in rows if 'error' not in r]
    err = [r for r in rows if 'error' in r]
    L = [f'# B characterisation, small signal (schematic simulation){" — " + tag if tag else ""}\n',
         'Generated by `design/sim/b/b_char.py`; test environment as part A. [cl] classic, [co] continuous models.\n']
    if err:
        L.append(f'**{len(err)} conditions failed:** ' + '; '.join(f'{r["models"]} {r["corner"]} {r["vdd"]} {r["temp"]}' for r in err[:8]) + '\n')
    L.append('| Metric | Unit | Typical (tt 1.8 V 27 °C) | Range, 0–50 °C | Range, 0–70 °C |')
    L.append('|---|---|---|---|---|')
    lab = lambda r: f'{"cl" if r["models"] == "ngspice" else "co"}, {r["corner"]} {r["vdd"]} V {r["temp"]} °C'
    for key, name, unit, fmt in METRICS:
        typ = [r for r in ok if r['corner'] == 'tt' and r['vdd'] == 1.8 and r['temp'] == 27 and r.get(key) is not None]
        cells = []
        for tmax in (50, 70):
            rs = [r for r in ok if r['temp'] <= tmax and r.get(key) is not None]
            if not rs:
                cells.append('–'); continue
            a = min(rs, key=lambda r: r[key]); b = max(rs, key=lambda r: r[key])
            cells.append(f'{fmt.format(a[key])} [{lab(a)}] – {fmt.format(b[key])} [{lab(b)}]')
        t = ' / '.join(f'{fmt.format(r[key])} [{"cl" if r["models"] == "ngspice" else "co"}]' for r in typ) or '–'
        L.append(f'| {name} | {unit} | {t} | {cells[0]} | {cells[1]} |')
    L.append('')
    L.append('Operating point: VREF ' + f'{min(r["vref"] for r in ok):.3f}–{max(r["vref"] for r in ok):.3f} V; inn − VREF '
             f'{min(r["inn"] - r["vref"] for r in ok) * 1e3:.2f} to {max(r["inn"] - r["vref"] for r in ok) * 1e3:.2f} mV; inp − VREF '
             f'{min(r["inp"] - r["vref"] for r in ok) * 1e3:.2f} to {max(r["inp"] - r["vref"] for r in ok) * 1e3:.2f} mV (DC operating point, '
             'no leakage history: the long transients of the DC check give the settled values).')
    return '\n'.join(L) + '\n'

if __name__ == '__main__':
    args = sys.argv[1:]
    tag = args[args.index('--tag') + 1] if '--tag' in args else ''
    p, d = {}, dict(FULL=1)
    for a in args:
        if '=' in a:
            k, x = a.split('=')
            if k in b_design.D:
                d[k] = type(b_design.D[k])(x) if not isinstance(b_design.D[k], str) else x
            else:
                p[k] = type(b_bias.P[k])(x) if not isinstance(b_bias.P[k], str) else x
    if '--quick' in args:
        J = [(l, c, v, t, p, d) for l in LIBS for c in ('tt', 'ff', 'ss') for v in (1.62, 1.98) for t in (0, 70)]
        J += [(l, 'tt', 1.8, 27, p, d) for l in LIBS]
    else:
        J = [(l, c, v, t, p, d) for l in LIBS for c in CORNERS for v in VDDS for t in TEMPS]
    with ProcessPoolExecutor(max_workers=os.cpu_count() or 2) as ex:
        rows = list(ex.map(job, J))
    suffix = f'_{tag}' if tag else ''
    json.dump(dict(pdk='open_pdks sky130 0fe599b2', design=dict(b_design.D, **d), bias=dict(b_bias.P, **p), rows=rows),
              open(os.path.join(OUT, f'char{suffix}.json'), 'w'), indent=1)
    md = render(rows, tag)
    open(os.path.join(OUT, f'char{suffix}.md'), 'w').write(md)
    print(md)
