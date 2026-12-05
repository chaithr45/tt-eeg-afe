"""Export the SPICE netlists from the Xschem schematics, with machine-independent paths.

  cd design/xschem && PDK_ROOT=/path/to/pdks python3 export_netlists.py

Writes (the files the simulation and layout scripts read):
  netlist/eeg_afe_top.spice       top level as a .subckt (lvs_netlist mode), used by design/sim
  netlist/lvs/eeg_afe_top.spice   the same in the symbols' lvs_format (m= multipliers), used by layout LVS
  netlist/tb_eeg_afe.spice        the testbench, for reference (Xschem rewrites it when you simulate from the GUI)

Xschem writes absolute paths into the netlists (the "** sch_path:" comments, and the model library on the
testbench's .lib line). They are rewritten here: paths inside the repository become repository-relative,
and paths inside the PDK start with $PDK_ROOT. Nothing else in the netlist changes.
Xschem 3.4.4 (the version that wrote the schematics)."""
import os, re, subprocess, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.normpath(os.path.join(HERE, '..', '..'))
JOBS = [  # (output relative to netlist/, schematic, extra tcl, xschem command)
    ('eeg_afe_top.spice', 'eeg_afe_top.sch', 'set lvs_netlist 1', None),
    ('lvs/eeg_afe_top.spice', 'eeg_afe_top.sch', 'set lvs_netlist 1', 'xschem set format lvs_format; xschem netlist'),
    ('tb_eeg_afe.spice', 'tb_eeg_afe.sch', '', None),
]

def portable(text, pdk_root):
    text = text.replace(REPO + '/', '')
    if pdk_root:
        text = text.replace(os.path.normpath(pdk_root), '$PDK_ROOT')
    return text

def main():
    pdk_root = os.environ.get('PDK_ROOT')
    if not pdk_root:
        sys.exit('set PDK_ROOT (the folder that contains sky130A)')
    for out, sch, tcl, cmd in JOBS:
        with tempfile.TemporaryDirectory() as tmp:
            name = os.path.basename(out)
            args = ['xschem', '-q', '-s', '-x', '--rcfile', os.path.join(HERE, 'xschemrc'), '-o', tmp, '-N', name]
            if tcl:
                args += ['--tcl', tcl]
            args += ['--command', cmd] if cmd else ['-n']
            subprocess.run(args + [os.path.join(HERE, sch)], cwd=HERE, check=True, capture_output=True, timeout=300)
            text = open(os.path.join(tmp, name)).read()
        dst = os.path.join(HERE, 'netlist', out)
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        open(dst, 'w').write(portable(text, pdk_root))
        print('wrote', os.path.relpath(dst, REPO))

if __name__ == '__main__':
    main()
