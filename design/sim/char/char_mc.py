"""Characterisation A2: Monte Carlo of the existing amplifier (schematic and extracted layout, both
SKY130 model sets), typical supply and temperature (1.8 V, 27 C).

Two kinds of sample:
  die     process (die-to-die) AND mismatch variation on: one channel per die. This is the Tiny Tapeout
          case: each chip carries one copy of the design, so the two channels of a bipolar derivation
          come from two different dies.
  within  mismatch only (tt): two channels on the same die (a future multi-channel chip).

Per sample, one ngspice run:
  * the MIM capacitors are the PDK models, so their mismatch is included (the AC/noise sweep uses
    ideal capacitors instead; that is fine for typical values but removes the C1/C2 ratio mismatch);
  * each pseudo-resistor's small-signal value R0 is MEASURED in the same run on a MOS pseudo_r copy
    (1 mV across it, rst low) that carries this die's variation, and the linear model of that
    pseudo-resistor is set to it with `alter` before the AC analysis;
  * AC from 0.5 mHz to 100 Hz on the output pad: gain at 10 Hz, complex gain at 0.5 Hz and 50 Hz,
    high-pass corner f_L.
Output DC offset (v(ua1) - VREF) comes from a second, DC-only run with the MOS pseudo-resistors and
the reset switches closed (rst high): the input and feedback nodes are then shorted to their DC
references, the operating point is unique, and v(ua1) - VREF is the OTA's input offset (the closed loop
has a DC gain of 1, so it appears unamplified at the output; releasing reset then adds the charge
injection step measured in the transient tests). With rst low the MOS pseudo-resistors leave the
operating point ill-defined and ngspice finds railed solutions, so that variant is not used.

Classic models: the PDK's process Monte Carlo section ('mc') cannot bin the bias transistor
(L = 2, W = 4: "could not find a valid modelname"), so for the classic set only 'within' samples run.
The C1/C2 ratio, which dominates the CMRR, does not move with global process variation (both are MIM
capacitors of the same die), so the within-die mismatch is the relevant term for it.

CMRR after digital re-referencing of two channels A and B (bipolar = A - B):
    CMRR(f) = 20 log10( |(A_A + A_B)/2| / |A_A - A_B| )      (die: disjoint pairs of samples; within: both copies)

  python3 char/char_mc.py [N]        N samples per kind, model set and view (default 200)
Writes ../results/char/mc.json"""
import json, os, re, sys, time
from concurrent.futures import ProcessPoolExecutor
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import spice, tb_postlayout as tp

OUT = os.path.join(spice.SIM_DIR, '..', 'results', 'char')
LIBS = ('ngspice', 'combined')
VIEWS = ('schematic', 'layout')
PR_LINES = 'Rpr a b 1.3e13'
PR_NEW = 'Rpr a b 1.3e13\nRdc a xdc 1e12\nLdc xdc b 1e19'
RNAMES = {'schematic': ('r.xcore{s}.xafe.xpr1.rpr', 'r.xcore{s}.xafe.xpr2.rpr'),
          'layout': ('r.xcore{s}.xxpr1.rpr', 'r.xcore{s}.xxpr2.rpr')}

def _wrapper_lib(lib):
    """A .lib section 'mcmm' = the PDK's 'mc' section (process variation) with mismatch switched on too."""
    src = spice.lib_path(lib)
    d = os.path.dirname(src)
    t = open(src).read()
    sec = re.search(r'^\.lib mc\s*$(.*?)^\.endl mc', t, re.M | re.S).group(1)
    sec = re.sub(r'(?im)^\.param\s+mc_mm_switch\s*=\s*0', '.param mc_mm_switch=1', sec)
    assert re.search(r'(?im)^\.param\s+mc_mm_switch=1', sec) and re.search(r'(?im)^\.param\s+mc_pr_switch\s*=\s*1', sec)
    sec = re.sub(r'(?m)^\.include\s+"?([^"\s]+)"?', lambda m: f'.include "{os.path.join(d, m.group(1))}"', sec)
    fn = os.path.join(OUT, f'mcmm_{lib}.lib')
    open(fn, 'w').write(f'* {src}: section mc with mc_mm_switch=1 (process + mismatch)\n.lib mcmm{sec}.endl mcmm\n')
    return fn

def _pr_test_subckt():
    t = open(spice.XSCHEM_NETLIST).read()
    sub = re.search(r'^\.subckt pseudo_r .*?^\.ends', t, re.M | re.S).group(0)
    return sub.replace('.subckt pseudo_r ', '.subckt pr_test ', 1)

def _layout_real_mim(small_signal):
    """tb_postlayout.prepare_layout without the MIM -> ideal capacitor substitution."""
    t = open(tp.PEX).read()
    t = re.sub(r'^\.end\s*$', '', t, flags=re.M)
    t = tp._drop_dangling_caps(t)
    if small_signal:
        hdr = re.search(r'^\.subckt pseudo_r (.*)$', t, re.M).group(1).split()
        inner = [n for n in hdr if n not in ('a', 'b', 'rst', 'vss')]
        ties = ''.join(f'Rt{i} {n} a 1e9\n' for i, n in enumerate(inner))
        lin = f'.subckt pseudo_r_lin {" ".join(hdr)}\n{PR_NEW}\n{ties}.ends pseudo_r_lin\n'
        t = re.sub(r'(^X\S+(?:\s+\S+)+?)\s+pseudo_r\s*$', r'\1 pseudo_r_lin', t, flags=re.M)
        t += '\n' + lin
    return t

def prepare(view, small_signal):
    if view == 'schematic':
        fn = spice.prepare_design(small_signal=small_signal, ideal_mim=False)
        t = open(spice.path(fn)).read()
        if small_signal:
            t = t.replace(PR_LINES, PR_NEW)
    else:
        t = _layout_real_mim(small_signal)
    t += '\n' + _pr_test_subckt() + '\n'
    out = f'mc_{view}_{"ss" if small_signal else "dc"}.spice'
    open(spice.path(out), 'w').write(t)
    return out

def _env(cell, s):
    return f'''
Rsw1{s} src ua0{s} 500
Cp1{s} ua0{s} 0 5p
XCORE{s} ua0{s} ua1{s} rst vdd 0 {cell}
Rsw2{s} ua1{s} pad{s} 500
Cp2{s} pad{s} 0 15p
RL{s} pad{s} 0 1meg
'''

def _nodeset(view, s):
    n = tp.NODES[view]
    f = lambda k: n[k].replace('xcore.', f'xcore{s}.')
    return f'.nodeset v({f("inn")})=0.45 v({f("inp")})=0.45 v(ua1{s})=0.45 v({f("vref")})=0.45'

def sample(args):
    kind, lib, view, seed = args
    spice.WORK = os.path.join(spice.SIM_DIR, 'work', f'mc_{os.getpid()}')
    os.makedirs(spice.WORK, exist_ok=True)
    for ss in (True, False):
        fn = f'mc_{view}_{"ss" if ss else "dc"}.spice'
        if not os.path.exists(spice.path(fn)):
            prepare(view, ss)
    libp, corner = (os.path.join(OUT, f'mcmm_{lib}.lib'), 'mcmm') if kind == 'die' else (spice.lib_path(lib), 'tt_mm')
    chans = ('',) if kind == 'die' else ('', 'b')
    cell = tp.NODES[view]['cell']
    # ---- AC run (linear pseudo-resistors set to the measured R0)
    prt, alters, prints = '', '', []
    for j, s in enumerate(chans):
        for k in (1, 2):
            t = f't{s}{k}'
            prt += f'XPT{s}{k} 0 {t} 0 0 pr_test\nV{t} {t} 0 dc 1m\n'
            alters += f'let r{s}{k} = 1e-3/abs(i(v{t}))\nalter {RNAMES[view][k - 1].format(s=s)} = $&r{s}{k}\nprint r{s}{k}\n'
    name = f'mcac_{kind}_{lib}_{view}_{seed}'
    outs = ' '.join(f'real(v(pad{s})) imag(v(pad{s}))' for s in chans)
    body = f'''
.option seed={seed}
.option abstol=1e-15 gmin=1e-15 sparse
.include mc_{view}_ss.spice
Vdd vdd 0 1.8
Vin src 0 dc 0 ac 1
Vrst rst 0 0
{''.join(_env(cell, s) for s in chans)}
{prt}
{chr(10).join(_nodeset(view, s) for s in chans)}
.control
op
print i(vdd)
{alters}
ac dec 40 0.0005 100
wrdata {name}.txt {outs}
.endc'''
    r = spice.run(body, corner=corner, temp=27, name=name, quiet=True, lib=libp)
    row = dict(kind=kind, models=lib, view=view, seed=seed)
    vals = {m.group(1).lower(): float(m.group(2)) for m in re.finditer(r'^\s*(r\w+)\s*=\s*([-+0-9.eE]+)\s*$', r.stdout, re.M)}
    mi = re.search(r'^\s*i\(vdd\)\s*=\s*([-+0-9.eE]+)', r.stdout, re.M)
    row['idd_ua'] = -float(mi.group(1)) * 1e6 if mi else None
    try:
        d = spice.load(f'{name}.txt')
    except Exception:
        row['error'] = 'ac failed: ' + ' | '.join(l for l in (r.stdout + r.stderr).splitlines() if 'rror' in l)[:200]
        return row
    f = d[:, 0]
    for j, s in enumerate(chans):
        a = d[:, 1 + 4 * j] + 1j * d[:, 3 + 4 * j]
        g = 20 * np.log10(abs(a))
        gm = g.max(); lo = np.where(g > gm - 3)[0][0]
        # interpolate the -3 dB crossing in log frequency
        f_lo = float(10 ** np.interp(gm - 3, [g[lo - 1], g[lo]], [np.log10(f[lo - 1]), np.log10(f[lo])])) if lo > 0 else float(f[0])
        at = lambda f0: complex(np.interp(np.log10(f0), np.log10(f), a.real), np.interp(np.log10(f0), np.log10(f), a.imag))
        tag = 'A' if s == '' else 'B'
        row[f'{tag}_r0_1'] = vals.get(f'r{s}1'); row[f'{tag}_r0_2'] = vals.get(f'r{s}2')
        row[f'{tag}_gain10'] = abs(at(10))
        row[f'{tag}_f_lo_hz'] = f_lo
        for f0 in (0.5, 50):
            z = at(f0)
            row[f'{tag}_a{f0:g}_re'], row[f'{tag}_a{f0:g}_im'] = z.real, z.imag
    # ---- DC run with the MOS pseudo-resistors: output offset, current, VREF, M5 margin
    m5 = '@m.xcore.xafe.xa1.xm5.msky130_fd_pr__pfet_01v8'
    extra = f'print {m5}[vds] {m5}[vdsat]' if view == 'schematic' else ''
    n = tp.NODES[view]
    dname = f'mcdc_{kind}_{lib}_{view}_{seed}'
    dbody = f'''
.option seed={seed + 50000}
.option abstol=1e-15 gmin=1e-15 sparse
.include mc_{view}_dc.spice
Vdd vdd 0 1.8
Vin src 0 0
Vrst rst 0 1.8
{_env(cell, '')}
{_nodeset(view, '')}
.control
op
print v(ua1) v({n['vref']}) i(vdd)
{extra}
.endc'''
    r = spice.run(dbody, corner=corner, temp=27, name=dname, quiet=True, lib=libp)
    op = {m.group(1).lower(): float(m.group(2)) for m in re.finditer(r'^\s*(\S+)\s*=\s*([-+0-9.eE]+)\s*$', r.stdout, re.M)}
    if 'v(ua1)' in op:
        row['out_offset_mv'] = (op['v(ua1)'] - op.get(f'v({n["vref"]})'.lower(), np.nan)) * 1e3
        row['vref_v'] = op.get(f'v({n["vref"]})'.lower())
        row['idd_reset_ua'] = -op.get('i(vdd)', np.nan) * 1e6   # with rst high, for reference only
        if view == 'schematic':
            row['m5_margin_v'] = abs(op.get(f'{m5}[vds]', np.nan)) - abs(op.get(f'{m5}[vdsat]', np.nan))
    else:
        row['dc_error'] = True
    for fn2 in os.listdir(spice.WORK):
        if fn2.startswith(('mcac_', 'mcdc_')) and str(seed) in fn2:
            try: os.remove(os.path.join(spice.WORK, fn2))
            except OSError: pass
    return row

def _job(a):
    try:
        return sample(a)
    except Exception as e:
        return dict(kind=a[0], models=a[1], view=a[2], seed=a[3], error=repr(e)[:200])

if __name__ == '__main__':
    n = int(sys.argv[1]) if len(sys.argv) > 1 and sys.argv[1].isdigit() else 200
    os.makedirs(OUT, exist_ok=True)
    for lib in LIBS:
        _wrapper_lib(lib)
    jobs = [(k, l, v, s + (0 if k == 'die' else 1000)) for k in ('die', 'within') for l in LIBS for v in VIEWS
            for s in range(1, n + 1) if not (k == 'die' and l == 'ngspice')]
    t0 = time.time(); rows = []
    final = os.path.join(OUT, 'mc.json' if n >= 200 else f'mc_n{n}.json')
    partial = final.replace('.json', '_partial.json')
    def dump(fn):
        json.dump(dict(n=n, pdk='open_pdks sky130 0fe599b2afb6708d281543108caf8310912f54af', rows=rows),
                  open(fn, 'w'), indent=1)
    with ProcessPoolExecutor(max_workers=os.cpu_count() or 2) as ex:
        for i, row in enumerate(ex.map(_job, jobs, chunksize=4)):
            rows.append(row)
            if i % 50 == 0 or 'error' in row:
                print(i, row.get('error', ''), f'{time.time() - t0:.0f} s', flush=True)
            if i % 100 == 99:
                dump(partial)            # a long run that dies keeps what it has
    dump(final)
    if os.path.exists(partial):
        os.remove(partial)
    print(f'{len(rows)} samples in {time.time() - t0:.0f} s')
