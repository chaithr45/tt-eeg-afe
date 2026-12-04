"""Pseudo-resistor small-signal resistance at zero bias, R0, for each model set, process corner and
temperature (supply does not enter: the pseudo-resistor's devices have no supply connection).
Method as tb_pr.py: one pseudo_r with rst low, node a at 0 V, sweep dV across it, R0 = 1/(dI/dV) at I = 0.
f_L = 1/(2 pi R0 C2), C2 = 154 fF. Used by char_ac.py to set the linear pseudo-resistor per condition.

  python3 char/pr_r0.py        -> ../results/char/pr_r0.json"""
import json, os, sys
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import spice

C2 = 154e-15
LIBS = ('ngspice', 'combined')
CORNERS = ('tt', 'ff', 'ss', 'fs', 'sf')
TEMPS = (0, 27, 37, 50, 70)
OUT = os.path.join(spice.SIM_DIR, '..', 'results', 'char')

def r0(lib, corner, temp):
    design = spice.prepare_design(small_signal=False)
    name = f'pr_{lib}_{corner}_{temp}'
    spice.run(f'''
.option gmin=1e-15 abstol=1e-18
.include {design}
Va a 0 0
Vb b a 0
Vrst rst 0 0
XPR a b rst 0 pseudo_r
.control
dc Vb -0.05 0.05 0.001
wrdata {name}.txt i(Vb)
.endc''', corner=corner, temp=temp, name=name, quiet=True, lib=spice.lib_path(lib))
    d = spice.load(f'{name}.txt')
    dv, i = d[:, 0], -d[:, 1]
    g = np.gradient(i, dv)
    k = np.argmin(abs(dv))
    return float(1 / g[k])

if __name__ == '__main__':
    os.makedirs(OUT, exist_ok=True)
    rows = []
    for lib in LIBS:
        for c in CORNERS:
            for t in TEMPS:
                r = r0(lib, c, t)
                rows.append(dict(models=lib, corner=c, temp=t, r0_ohm=r, f_lo_hz=1 / (2 * np.pi * r * C2)))
                print(f'{lib:9s} {c} {t:3d} C  R0 {r:9.3e} ohm  f_L {1/(2*np.pi*r*C2):8.4f} Hz', flush=True)
    json.dump(rows, open(os.path.join(OUT, 'pr_r0.json'), 'w'), indent=1)
