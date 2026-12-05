"""B hand analysis, device data: the numbers the hand calculations use, taken from the SKY130 models.

  1. junction leakage of one minimum n+ diffusion (W = 0.42 um: AD 0.1218 um2, PD 1.42 um; drain tied to
     source so no channel current flows), reverse biased
     0.45 V (the v1 situation: switch junctions on the input nodes, p-substrate at 0 V), and its zero-bias
     conductance G_j (B: the diffusion sits in a p-well tied to VREF, so it is biased near 0 V)
  2. n-well to p-substrate diode (not in either netlist), per 100 um2 of well area, reverse 0.45 V; the
     continuous library has no model for it, so it comes from the classic library only
  3. p+ to n-well diode, per 100 um2, reverse 0.45 V
  4. gate current of one side of the OTA input pair (PMOS W = 5, L = 8, m = 30) with the gate at VREF,
     the source 0.65 V above it and the drain 0.5 V below the source: an input-node current that is not a
     junction and is not referenced to VREF
  5. on-resistance of a minimum NMOS reset switch (W/L = 0.42/0.15) whose p-well is at VREF, gate at the
     lowest supply (1.62 V), source and drain at VREF
  6. the VSG that a 100-unit PMOS replica (standard and low-threshold) needs for 1 nA with its source at VREF

  python3 b/b_devices.py
Writes ../results/b/devices.json and devices.md"""
import json, os, re, sys
from concurrent.futures import ProcessPoolExecutor
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import spice

OUT = os.path.join(spice.SIM_DIR, '..', 'results', 'b')
TEMPS = (0, 27, 37, 50, 70); LIBS = ('ngspice', 'combined')
NF = 'sky130_fd_pr__nfet_01v8'; PF = 'sky130_fd_pr__pfet_01v8'
VREF = 0.45

DIODES = '''Vnw knw 0 0.45
Dnw 0 knw sky130_fd_pr__model__parasitic__diode_ps2nw area=1e14
Vpd apd 0 -0.45
Dpd apd 0 sky130_fd_pr__diode_pd2nw_05v5 area=1e14'''

def job(a):
    lib, temp = a
    spice.WORK = os.path.join(spice.SIM_DIR, 'work', f'bdev_{os.getpid()}'); os.makedirs(spice.WORK, exist_ok=True)
    body = f'''
.option gmin=1e-21 abstol=1e-22
* 1. two n+ diffusions: drain and source tied (no channel current), both with the minimum geometry; the
*    result is halved (a zero source perimeter makes BSIM4's sidewall perimeter negative, so it is not used)
Vj1 dj1 0 0.45
XJ1 dj1 0 dj1 0 {NF} W=0.42 L=0.15 ad=0.1218 as=0.1218 pd=1.42 ps=1.42
Vjp dj2 0 0.001
Vjm dj3 0 -0.001
XJ2 dj2 0 dj2 0 {NF} W=0.42 L=0.15 ad=0.1218 as=0.1218 pd=1.42 ps=1.42
XJ3 dj3 0 dj3 0 {NF} W=0.42 L=0.15 ad=0.1218 as=0.1218 pd=1.42 ps=1.42
* 2./3. diodes, 100 um2 (area in pm2); the continuous library has no n-well diode model
{DIODES if lib == 'ngspice' else ''}
* 4. input pair device: gate at VREF, source 0.65 V above, drain 0.5 V below the source
Vg1 g1 0 {VREF}
Vs1 s1 0 {VREF + 0.65}
Vd1 d1 0 {VREF + 0.15}
XP1 d1 g1 s1 s1 {PF} W=5 L=8 ad=1.45 as=1.45 pd=10.58 ps=10.58 mult=30 m=30
* 5. reset switch, p-well at VREF, gate at 1.62 V, 1 mV across
Vb5 b5 0 {VREF}
Vgs5 g5 0 1.62
Vd5 d5 0 {VREF + 0.001}
Vs5 s5 0 {VREF}
XS5 d5 g5 s5 b5 {NF} W=0.42 L=0.15 ad=0.1218 as=0.1218 pd=1.42 ps=1.42
.control
op
print i(vj1) i(vjp) i(vjm) {'i(vnw) i(vpd)' if lib == 'ngspice' else ''} i(vg1) i(vs5)
.endc'''
    base = dict(models=lib, temp=temp)
    try:
        r = spice.run(body, corner='tt', temp=temp, name=f'bdev_{lib}_{temp}', quiet=True, lib=spice.lib_path(lib))
        v = {l.split('=')[0].strip(): float(l.split('=')[1]) for l in r.stdout.splitlines() if re.match(r'\s*i\(.*=', l)}
        base.update(n_diff_leak_a=abs(v['i(vj1)']) / 2, n_diff_gj_s=abs(v['i(vjp)'] - v['i(vjm)']) / 0.002 / 2,
                    nwell_psub_100um2_a=abs(v['i(vnw)']) if 'i(vnw)' in v else None,
                    pdiff_nwell_100um2_a=abs(v['i(vpd)']) if 'i(vpd)' in v else None,
                    input_gate_current_a=v['i(vg1)'], reset_ron_ohm=0.001 / abs(v['i(vs5)']))
    except Exception as e:
        base['error'] = repr(e)[:200]
    return base

def pmos_job(a):
    """VSG that a 100-unit PMOS replica (0.42/16 each), source and n-well at VREF, needs for 1 nA (drain 0.2 V lower):
    the gate sits at VREF - VSG, so it must stay above ground."""
    dev, lib, temp = a
    spice.WORK = os.path.join(spice.SIM_DIR, 'work', f'bdevp_{os.getpid()}'); os.makedirs(spice.WORK, exist_ok=True)
    body = f'''
.option gmin=1e-21 abstol=1e-22
Vs s 0 {VREF}
Vg g 0 0
Vd d 0 {VREF - 0.2}
XP d g s s {dev} W=0.42 L=16 ad=0.1218 as=0.1218 pd=1.42 ps=1.42 mult=100 m=100
.control
dc vg -0.2 0.6 0.005
wrdata pv.txt i(vs)
.endc'''
    import numpy as np
    spice.run(body, corner='tt', temp=temp, name=f'bdevp_{lib}_{temp}', quiet=True, lib=spice.lib_path(lib))
    d = spice.load('pv.txt'); vsg = VREF - d[:, 0]; i = np.abs(d[:, 1])
    o = np.argsort(vsg)
    return dict(device=dev, models=lib, temp=temp, vsg_1na_v=float(np.interp(np.log(1e-9), np.log(i[o]), vsg[o])))

if __name__ == '__main__':
    J = [(l, t) for l in LIBS for t in TEMPS]
    with ProcessPoolExecutor(max_workers=os.cpu_count() or 2) as ex:
        rows = list(ex.map(job, J))
        prow = list(ex.map(pmos_job, [(d, l, t) for d in (PF, PF + '_lvt') for l in LIBS for t in (0, 27, 70)]))
    os.makedirs(OUT, exist_ok=True)
    json.dump(dict(pdk='open_pdks sky130 0fe599b2', corner='tt', rows=rows, pmos_replica=prow), open(os.path.join(OUT, 'devices.json'), 'w'), indent=1)
    fa = lambda x: 'no model' if x is None else f'{x * 1e15:.3g}'
    L = ['# Device data for the B hand analysis (SKY130 models, tt corner, schematic-level device simulation)\n',
         'Generated by `design/sim/b/b_devices.py`. Diode areas in the PDK diode models are given in square picometres '
         '(area = 1e14 is 100 µm²). Gate current sign: positive = into the gate node from the source Vg1.\n',
         '| Models | T (°C) | n+ diffusion leak at 0.45 V (fA) | n+ diffusion G_j at 0 V (pS) | n-well/p-sub, 100 µm² (fA) | '
         'p+/n-well, 100 µm² (fA) | Input pair gate current (fA) | Reset switch R_on (kΩ) |', '|---|---|---|---|---|---|---|---|']
    for r in rows:
        if 'error' in r:
            L.append(f'| {r["models"]} | {r["temp"]} | error {r["error"][:60]} |||||'); continue
        L.append(f'| {"classic" if r["models"] == "ngspice" else "continuous"} | {r["temp"]} | {r["n_diff_leak_a"] * 1e15:.3g} | '
                 f'{r["n_diff_gj_s"] * 1e12:.3g} | {fa(r["nwell_psub_100um2_a"])} | {fa(r["pdiff_nwell_100um2_a"])} | '
                 f'{r["input_gate_current_a"] * 1e15:.3g} | {r["reset_ron_ohm"] / 1e3:.3g} |')
    L.append('\n**PMOS replica headroom:** VSG for 1 nA in a 100-unit replica (0.42/16 each), source and n-well at VREF = 0.45 V; '
             'the replica\'s gate sits at VREF − VSG.\n')
    L.append('| Device | Models | 0 °C | 27 °C | 70 °C |\n|---|---|---|---|---|')
    for d in (PF, PF + '_lvt'):
        for l in LIBS:
            x = {r['temp']: r['vsg_1na_v'] for r in prow if r['device'] == d and r['models'] == l}
            L.append(f'| {d.split("__")[1]} | {"classic" if l == "ngspice" else "continuous"} | ' + ' | '.join(f'{x[t]:.3f} V' for t in (0, 27, 70)) + ' |')
    open(os.path.join(OUT, 'devices.md'), 'w').write('\n'.join(L) + '\n')
    print('\n'.join(L))
