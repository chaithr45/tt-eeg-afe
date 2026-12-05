"""B quick floorplan: does the revised amplifier fit in v1's tile, before any schematic is drawn?

What it does, in order:
  1. Reads the committed v1 layout (gds/tt_um_saichaithr_eeg_afe.gds) and measures each v1 cell: its bounding
     box, its gate area (poly AND diffusion) and the ratio of the two. The OTA's ratio (large devices, laid out
     by this project's own generator) is used as the layout density for every new block, so the estimates rest
     on what this flow actually achieved, not on an assumed factor.
  2. Lists every block B adds, with the gate area of its devices (the sizes from B_hand_analysis.md and the
     owner's decisions of 5 Dec; items not yet designed are marked "assumed").
  3. Rasterises v1's front-end layers (n-well, diffusion, tap, poly) and checks that every rectangle proposed
     for a B block is free of the v1 devices that B keeps, inside the tile, apart from the other B blocks, and
     at least 4.5 um from any n-well if it holds deep n-well (rule nwell.7 of the PDK's magic tech file).
  4. Reports, for each block, its estimate, its rectangle and how full the rectangle is, plus what metal sits
     above it: under a MIM array the routing is limited to li1, met1 and met2 (rule capm.8: no via2 within
     0.1 um of the MIM layer), and the array's bottom plate (met3) shields the devices.

Why this is worth doing first: the hand analysis estimated +4,681 um2 for B against a full-looking tile. v1's
layout leaves the silicon under all four MIM capacitors (C1, C1', Cc, CREF) empty, and the bottom plates of
C1' and CREF are ground, so that silicon is shielded and free. Whether B fits is then a question of measured
areas, not of cuts.

  python3 b/b_floorplan.py
Writes ../results/b/floorplan.json, floorplan.md and floorplan.png"""
import json, math, os, sys
import numpy as np
import gdstk
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import spice

ROOT = os.path.abspath(os.path.join(spice.SIM_DIR, '..', '..'))
GDS = os.path.join(ROOT, 'gds', 'tt_um_saichaithr_eeg_afe.gds')
TECH = os.path.join(os.environ.get('PDK_ROOT', os.path.expanduser('~/pdks')), 'sky130A', 'libs.tech', 'magic', 'sky130A.tech')
OUT = os.path.join(spice.SIM_DIR, '..', 'results', 'b')
TILE = (0.0, 0.0, 161.0, 225.76)
R = 0.25                                   # raster step, um
FEOL = [(64, 20), (65, 20), (65, 44), (66, 20)]   # n-well, diffusion, tap, poly
NWELL = (64, 20)
DNW_TO_NWELL = 4.5                         # nwell.7, read back from the tech file below
GAP = 1.0                                  # minimum space kept between B blocks and to kept v1 devices

# ---------------------------------------------------------------- v1, measured
def v1_cells(lib):
    """Bounding box, gate area and their ratio for every v1 cell, from the GDS."""
    out = {}
    for c in lib.cells:
        ps = c.get_polygons(depth=None)
        get = lambda ld: gdstk.boolean([p for p in ps if (p.layer, p.datatype) == ld], [], 'or')
        gate = sum(p.area() for p in gdstk.boolean(get((66, 20)), get((65, 20)), 'and'))
        (x0, y0), (x1, y1) = c.bounding_box()
        out[c.name] = dict(w=x1 - x0, h=y1 - y0, bbox_um2=(x1 - x0) * (y1 - y0), gate_um2=gate)
    return out

def placements(lib):
    """Where each v1 cell sits in the tile (the core is at the origin of the top cell)."""
    core = [c for c in lib.cells if c.name == 'eeg_afe_core'][0]
    names = {(63.0, 53.0): 'SW2', (63.0, 64.0): 'SW1', (34.0, 21.0): 'CREF', (55.0, 53.0): "C2'", (55.0, 64.0): 'C2',
             (19.0, 67.0): 'bias', (50.5, 77.0): 'PR2', (50.5, 86.0): 'PR1', (115.87, 46.4): 'C1', (115.87, 132.15): "C1'",
             (96.98, 187.88): 'Cc', (37.0, 98.0): 'OTA'}
    out = {}
    for r in core.references:
        key = (round(r.origin[0], 2), round(r.origin[1], 2))
        (x0, y0), (x1, y1) = r.bounding_box()
        out[names.get(key, f'{r.cell.name}@{key}')] = dict(cell=r.cell.name, rect=[round(x0, 3), round(y0, 3), round(x1, 3), round(y1, 3)])
    return out

def raster(polys, lds):
    nx, ny = int(TILE[2] / R) + 1, int(TILE[3] / R) + 1
    g = np.zeros((ny, nx), bool)
    from matplotlib.path import Path
    for p in polys:
        if (p.layer, p.datatype) not in lds:
            continue
        (x0, y0), (x1, y1) = p.bounding_box()
        i0, i1, j0, j1 = int(math.floor(x0 / R)), int(math.ceil(x1 / R)), int(math.floor(y0 / R)), int(math.ceil(y1 / R))
        xs, ys = (np.arange(i0, i1) + 0.5) * R, (np.arange(j0, j1) + 0.5) * R
        X, Y = np.meshgrid(xs, ys)
        g[j0:j1, i0:i1] |= Path(p.points).contains_points(np.c_[X.ravel(), Y.ravel()]).reshape(X.shape)
    return g

def window(g, rect, grow=0.0):
    x0, y0, x1, y1 = rect
    i0, j0 = max(0, int((x0 - grow) / R)), max(0, int((y0 - grow) / R))
    i1, j1 = int(math.ceil((x1 + grow) / R)), int(math.ceil((y1 + grow) / R))
    return g[j0:j1, i0:i1]

def tech_rules():
    """The three numbers this floorplan relies on, read from the PDK's magic DRC deck so they are not quoted from memory."""
    t = open(TECH).read()
    import re
    f = lambda pat: float(re.search(pat, t).group(1)) / 1000
    return dict(dnw_to_nwell_um=f(r'spacing allnwell dnwell (\d+) surround_ok'),
                dnw_to_dnw_um=f(r'spacing dnwell dnwell (\d+) touching_ok'),
                via2_to_mim_um=f(r'spacing via2 \*mimcap (\d+) touching_illegal'),
                mim_to_mim_um=f(r'spacing \*mimcap \*mimcap (\d+) touching_ok'),
                nwell_ring_on_dnw='0.4 um outside, 1.03 um inside (nwell.5a)')

# ---------------------------------------------------------------- B blocks, estimated
def xpo_area(length_um, seg=20.0):
    """Footprint of an xhigh_po resistor (W = 0.35 um) folded into segments of `seg` um. Measured on v1's R_S
    (L = 16 um): its implant outline is 1.30 x 20.72 um, i.e. 4.72 um of heads per segment and 1.30 um wide;
    0.84 um assumed between segments."""
    n = math.ceil(length_um / seg)
    return n * (seg + 4.72) * (1.30 + 0.84)

def blocks(dens, v1):
    """Every block B adds or changes. gate = sum of W*L*m over its devices (um2); area = gate * dens unless a
    measured footprint is used instead. 'assumed' marks devices the schematic phase has not yet sized."""
    unit = 0.42 * 16                                     # one f_L unit device, 0.42/16
    bias_v1 = v1['bias']
    m9_12_v1 = 7 * 1 * 8 + 7 * 1 * 2 + 4 * 2 + 4 * 2     # v1 M9 (m=8), M10 (m=2), M11, M12
    B = []
    def add(key, name, group, gate=None, area=None, note='', assumed=False, parts=None):
        a = area if area is not None else gate * dens
        B.append(dict(key=key, name=name, group=group, gate_um2=gate, est_um2=round(a, 1), note=note, assumed=assumed, parts=parts or []))
    # bias: the devices whose mismatch sets f_L get 16x the area of v1's (owner, 5 Dec, decision 1)
    p = [('M9, 16x v1 (7x1, m=8)', 56 * 16), ('M10, 16x v1 (7x1, m=2)', 14 * 16), ('M11 and M12, 16x v1 (4x2 each)', 16 * 16),
         ('I_s sink of the NMOS offset branch, a copy of M10 at 16x', 14 * 16), ('I_s source of the PMOS offset branch, a copy of M11 at 16x', 8 * 16),
         ('six cascodes, 4x1 each (assumed)', 6 * 4)]
    gate = sum(g for _, g in p)
    rs = xpo_area(16) + xpo_area(120) + xpo_area(112)
    add('bias', 'Bias, matched group: beta multiplier and offset currents at 16x area, cascoded, with R_S, R_N and R_P', 'bias',
        gate=gate, area=gate * dens + rs, parts=p,
        note=f'devices whose mismatch moves f_L, kept together; the three xhigh_po resistors (R_S 16 um, R_N 120 um, R_P 112 um, '
             f'{rs:.0f} um2 folded in 20 um segments, footprint per segment measured on v1 R_S) sit with them because f_L depends on R_N/R_S and R_P/R_S')
    add('startup', 'Bias, start-up and VREF (v1 circuit)', 'bias',
        area=bias_v1['bbox_um2'] - m9_12_v1 * dens - xpo_area(16), gate=bias_v1['gate_um2'] - m9_12_v1,
        note=f"v1 bias cell footprint ({bias_v1['bbox_um2']:.0f} um2) less its M9-M12 and R_S, which move to the matched group")
    p = [('two 1:500 current dividers for the replicas (2 x 45 units of 2/2, assumed)', 2 * 45 * 4),
         ('two replica loop amplifiers (5 devices of 4/4 each, assumed)', 2 * 5 * 16),
         ('PMOS replica level shift, a source follower (2 x 4/2, assumed)', 16)]
    add('support', 'Replica support: current dividers, loop amplifiers, level shift', 'bias', gate=sum(g for _, g in p), parts=p, assumed=True)
    # f_L element: replica + elements in their wells at VREF
    ring = lambda a, w: (math.sqrt(a) + 2 * w) ** 2       # a square block plus a ring of width w
    n_gate = 100 * unit + 2 * unit + 2 * 0.42 * 0.15
    n_core = (n_gate + 0.2 * 100 * unit) * dens
    p = [('NMOS replica, 100 x 0.42/16', 100 * unit), ('two NMOS elements (inn, inp), 0.42/16', 2 * unit),
         ('two reset switches, 0.42/0.15', 2 * 0.42 * 0.15), ('dummies, 20 % of the replica (assumed)', 0.2 * 100 * unit)]
    add('npocket', 'f_L NMOS: replica, elements and reset switches in a deep-n-well p-well at VREF', 'element',
        gate=n_gate + 0.2 * 100 * unit, area=ring(n_core, 1.43), parts=p,
        note='deep n-well ring 1.43 um (nwell.5a: 0.4 outside + 1.03 inside)')
    p_gate = 100 * unit + 2 * unit
    p_core = (p_gate + 0.2 * 100 * unit) * dens
    p = [('PMOS low-threshold replica, 100 x 0.42/16', 100 * unit), ('two PMOS low-threshold elements, 0.42/16', 2 * unit),
         ('dummies, 20 % of the replica (assumed)', 0.2 * 100 * unit)]
    add('pwell', 'f_L PMOS: low-threshold replica and elements in an n-well at VREF', 'element',
        gate=p_gate + 0.2 * 100 * unit, area=ring(p_core, 1.0), parts=p, note='n-well tap ring 1.0 um (assumed)')
    # output path
    cap_w, cap_l = 30.0, 16.6                           # two MIM caps, 2.00 fF/um2 + 0.19 fF/um (generator parameters)
    c_f = 2 * (2.00 * cap_w * cap_l + 0.19 * 2 * (cap_w + cap_l))
    add('gmc_cap', f'40 Hz Gm-C capacitor, two MIM of {cap_w:g} x {cap_l:g} um ({c_f / 1000:.2f} pF), bottom plate to ground', 'output',
        area=(cap_w + 0.28) * (2 * (cap_l + 0.28) + 1.5), note='met3 surround 0.14 um (capm.3), 1.5 um between the two')
    add('gmc', '40 Hz Gm-C transconductor (5x linearised pair, 0.18 nA tail), under its own capacitor', 'output',
        gate=200, assumed=True, note='10 devices of 2/8 plus a 5:1 tail divider (assumed)')
    add('buf', 'Pad buffer (single-stage follower, low-threshold PMOS pair, 1.5 uA)', 'output',
        area=600, assumed=True, note='2x the hand analysis allowance of 300 um2, in case the 1 MOhm load needs a larger output stage')
    add('rstdrv', 'Reset slow-edge driver (current-starved inverter)', 'output', area=100, assumed=True)
    # OTA: in place
    rd = 2 * xpo_area(19.5)
    saved = (16 * 8 + 3 * 10) * dens                     # M7 m=20 -> 4, M6 m=4 -> 1 (10 uA -> 2 uA second stage)
    add('ota', 'OTA: low-threshold input pair, degenerated mirror (two R_d of 112 kOhm), 2 uA second stage', 'v1',
        area=v1['ota']['bbox_um2'], note=f'stays in v1\'s footprint: the smaller second stage frees about {saved:.0f} um2, the two R_d need {rd:.0f} um2')
    return B, dict(rd_um2=rd, second_stage_saving_um2=saved, gmc_cap_f=c_f * 1e-15)

# where each block goes (um, tile coordinates): chosen by hand, checked below
PLACE = {
    'bias':    (71.5, 94.0, 157.0, 172.8),     # under C1' (ground plate); x 157-160.3 left free for the rst line
    'npocket': (73.0, 27.5, 114.5, 86.3),      # under C1, 4.55 um from the OTA's n-wells, 7.7 um below the bias
    'pwell':   (119.0, 27.5, 160.3, 86.3),     # 4.5 um from the deep n-well; the strip between carries the rst line
    'support': (71.5, 6.0, 160.3, 23.0),
    'startup': (8.0, 34.0, 48.5, 91.5),
    'gmc_cap': (125.5, 176.5, 158.0, 213.5),
    'gmc':     (125.5, 176.5, 158.0, 213.5),
    'rstdrv':  (125.5, 215.0, 158.0, 222.0),
    'buf':     (71.5, 201.0, 122.5, 222.0),
    'ota':     None,
}
STACKED = {('gmc', 'gmc_cap')}        # the transconductor sits under its own capacitor (front end under MIM)
HAS_NWELL = {'bias', 'startup', 'support', 'pwell', 'buf', 'gmc', 'rstdrv', 'ota'}

def above(rect, v1p):
    """What lies over a rectangle: the MIM array whose footprint contains its centre, and that array's bottom plate."""
    plates = {"C1'": 'vss', 'C1': 'ua0 (electrode)', 'CREF': 'vss', 'Cc': 'vo1 (OTA output)'}
    cx, cy = (rect[0] + rect[2]) / 2, (rect[1] + rect[3]) / 2
    hits = []
    for k, plate in plates.items():
        x0, y0, x1, y1 = v1p[k]['rect']
        ox = max(0, min(rect[2], x1) - max(rect[0], x0)); oy = max(0, min(rect[3], y1) - max(rect[1], y0))
        if ox * oy > 0:
            share = 100 * ox * oy / ((rect[2] - rect[0]) * (rect[3] - rect[1]))
            hits.append(f"{k.replace(chr(39), '′')}, plate {plate}" + ('' if share > 99.5 else f' ({share:.0f} % of the block)'))
    return '; '.join(hits) if hits else 'open (no MIM above)'

def main():
    lib = gdstk.read_gds(GDS)
    top = lib.top_level()[0]
    v1 = v1_cells(lib)
    v1p = placements(lib)
    dens = v1['ota']['bbox_um2'] / v1['ota']['gate_um2']
    rules = tech_rules()
    assert rules['dnw_to_nwell_um'] == DNW_TO_NWELL
    B, extra = blocks(dens, v1)

    # v1 front end that B keeps: everything except the bias cell, the pseudo-resistors and the switches
    removed = ['bias', 'PR1', 'PR2', 'SW1', 'SW2']
    polys = top.get_polygons(depth=None)
    feol = raster(polys, FEOL)
    nwell = raster(polys, [NWELL])
    for k in removed:
        x0, y0, x1, y1 = v1p[k]['rect']
        sl = (slice(int(y0 / R), int(math.ceil(y1 / R))), slice(int(x0 / R), int(math.ceil(x1 / R))))
        feol[sl] = False; nwell[sl] = False
    removed_um2 = sum((v1p[k]['rect'][2] - v1p[k]['rect'][0]) * (v1p[k]['rect'][3] - v1p[k]['rect'][1]) for k in removed)

    # free silicon inventory: front-end-free (with GAP clearance) inside the core area, by what sits above
    from scipy import ndimage
    grow = int(math.ceil(GAP / R))
    busy = ndimage.binary_dilation(feol, iterations=grow)
    ny, nx = feol.shape
    X, Y = np.meshgrid((np.arange(nx) + 0.5) * R, (np.arange(ny) + 0.5) * R)
    inside = (X > 7.0) & (X < 160.34) & (Y > 5.0) & (Y < 222.5) & ~((X > 65.5) & (X < 70.9))   # power stripes, channel, pins
    ox0, oy0, ox1, oy1 = v1p['OTA']['rect']
    inside &= ~((X > ox0 - GAP) & (X < ox1 + GAP) & (Y > oy0 - GAP) & (Y < oy1 + GAP))      # the OTA's own spaces stay its own
    free = inside & ~busy
    zones = {}
    for k in ("C1'", 'C1', 'CREF', 'Cc', 'C2', "C2'"):
        x0, y0, x1, y1 = v1p[k]['rect']
        zones[k] = (X >= x0) & (X <= x1) & (Y >= y0) & (Y <= y1)
    under_any = np.zeros_like(free)
    inv = {}
    for k, z in zones.items():
        inv[f'under {k}'] = float((free & z).sum() * R * R); under_any |= z
    inv['open (no MIM above)'] = float((free & ~under_any).sum() * R * R)
    inv['total'] = float(free.sum() * R * R)
    used = sum((PLACE[k][2] - PLACE[k][0]) * (PLACE[k][3] - PLACE[k][1]) for k in PLACE if PLACE[k] and k != 'gmc')

    # checks on the proposed rectangles
    rows, problems = [], []
    for b in B:
        rect = PLACE[b['key']]
        if rect is None:
            rows.append(dict(b, rect=None, rect_um2=None, fill=None, above='as v1')); continue
        a = (rect[2] - rect[0]) * (rect[3] - rect[1])
        if not (TILE[0] <= rect[0] < rect[2] <= TILE[2] and TILE[1] <= rect[1] < rect[3] <= TILE[3]):
            problems.append(f'{b["key"]}: outside the tile')
        if window(feol, rect, GAP).any():
            problems.append(f'{b["key"]}: overlaps kept v1 devices (or is within {GAP} um of them)')
        if b['key'] == 'npocket' and window(nwell, rect, DNW_TO_NWELL).any():
            problems.append('npocket: kept v1 n-well within 4.5 um of the deep n-well')
        for o in B:
            r2 = PLACE.get(o['key'])
            if o['key'] == b['key'] or r2 is None or (b['key'], o['key']) in STACKED or (o['key'], b['key']) in STACKED:
                continue
            need = DNW_TO_NWELL if ('npocket' in (b['key'], o['key']) and (o['key'] in HAS_NWELL or b['key'] in HAS_NWELL)) else GAP
            dx = max(r2[0] - rect[2], rect[0] - r2[2]); dy = max(r2[1] - rect[3], rect[1] - r2[3])
            if max(dx, dy) < need - 1e-9:
                problems.append(f'{b["key"]} / {o["key"]}: {max(dx, dy):.2f} um apart, need {need} um')
        rows.append(dict(b, rect=list(rect), rect_um2=round(a, 1), fill=round(b['est_um2'] / a, 3), above=above(rect, v1p)))
        if b['est_um2'] > a:
            problems.append(f'{b["key"]}: estimate {b["est_um2"]:.0f} um2 > rectangle {a:.0f} um2')
    problems = sorted(set(problems))

    new_um2 = sum(b['est_um2'] for b in B if b['key'] != 'ota')
    footprint_new = used
    c2 = json.load(open(os.path.join(OUT, 'hand.json')))['c2_f']          # C2 of the v1 netlist (b_hand.py)
    res = dict(row={b['key']: i for i, b in enumerate(B, 1)}, release_step_per_ff_mv={str(v): v * 1e-15 / c2 * 1e3 for v in (1.62, 1.8, 1.98)}, c2_f=c2,gds='gds/tt_um_saichaithr_eeg_afe.gds', tile_um=[TILE[2], TILE[3]], raster_um=R, gap_um=GAP,
               density_gate_to_footprint=dens, rules=rules, v1_cells=v1, v1_placements=v1p, removed=removed,
               removed_um2=removed_um2, free_silicon_um2=inv, blocks=rows, extra=extra, new_blocks_um2=new_um2,
               net_um2=new_um2 - removed_um2, footprint_used_um2=footprint_new, problems=problems,
               hand_estimate=dict(net_um2=4681, removed_um2=1599, density=1.5))
    os.makedirs(OUT, exist_ok=True)
    json.dump(res, open(os.path.join(OUT, 'floorplan.json'), 'w'), indent=1)
    write_md(res)
    figure(res, feol, polys)
    print(open(os.path.join(OUT, 'floorplan.md')).read())

def write_md(r):
    v1 = r['v1_cells']; d = r['density_gate_to_footprint']
    L = ['# B quick floorplan (estimated block areas in v1\'s tile)\n',
         'Generated by `design/sim/b/b_floorplan.py` from the committed v1 layout (`gds/tt_um_saichaithr_eeg_afe.gds`). '
         'Block areas are estimates: gate area of the planned devices times the layout density measured on v1\'s OTA. '
         'Rows marked *assumed* are blocks the schematic phase has not yet sized. Nothing here is simulated.\n',
         '## v1 cells, measured\n', '| Cell | Size (µm) | Footprint (µm²) | Gate area (µm²) | Footprint / gate |', '|---|---|---|---|---|']
    for k in ('ota', 'bias', 'pseudo_r', 'n042_015', 'mim_256_3x3', 'mim_2225_2x1', 'mim_86'):
        c = v1[k]
        L.append(f"| {k} | {c['w']:.2f} × {c['h']:.2f} | {c['bbox_um2']:.0f} | {c['gate_um2']:.1f} | "
                 + (f"{c['bbox_um2'] / c['gate_um2']:.2f}" if c['gate_um2'] > 1 else '–') + ' |')
    L += ['', f"Layout density used for every new block: **{d:.2f} µm² of footprint per µm² of gate** (v1's OTA; the hand analysis assumed 1.5). "
          f"The pseudo-resistors and switches that B removes occupy {r['removed_um2'] - v1['bias']['bbox_um2']:.0f} µm² in the GDS; "
          f"the hand analysis took 1,599 µm² from the `.mag` files, whose bounding boxes include each cell's DRC halo.\n",
          '## Free silicon in v1\'s tile\n',
          f"Front-end-free area (no n-well, diffusion, tap or poly within {r['gap_um']} µm), inside the core, outside the power stripes "
          '(x < 7 µm), the routing channel between the columns (x 65.5–70.9 µm) and the pin row (y > 222.5 µm), '
          'with v1\'s bias, pseudo-resistors and switches removed:\n', '| Where | Free (µm²) | Plate above |', '|---|---|---|']
    plate = {"under C1'": 'C1′ bottom plate = vss', 'under C1': 'C1 bottom plate = ua0 (input electrode)', 'under CREF': 'CREF bottom plate = vss',
             'under Cc': 'Cc bottom plate = OTA output', 'under C2': 'C2 bottom plate = OTA output', "under C2'": 'C2′ bottom plate = VREF',
             'open (no MIM above)': '–', 'total': ''}
    for k, v in r['free_silicon_um2'].items():
        L.append(f"| {'**total**' if k == 'total' else k.replace(chr(39), '′')} | {'**%.0f**' % v if k == 'total' else '%.0f' % v} | {plate[k]} |")
    L += ['', f"The tile is {r['tile_um'][0] * r['tile_um'][1]:.0f} µm². v1 put no devices under its MIM capacitors; the DRC deck has no rule "
          'against it (`capm` rules involve only met3, via2, via3 and met4). Under a MIM, routing is limited to li1, met1 and met2: '
          f"via2 must stay {r['rules']['via2_to_mim_um']} µm from the MIM layer (capm.8).\n",
          '## B blocks and where they go\n',
          '| # | Block | Gate (µm²) | Estimate (µm²) | Rectangle x0, y0 – x1, y1 (µm) | Rectangle (µm²) | Fill | Above |', '|---|---|---|---|---|---|---|---|']
    for i, b in enumerate(r['blocks'], 1):
        g = f"{b['gate_um2']:.0f}" if b['gate_um2'] is not None else '–'
        rect = '–' if b['rect'] is None else f"{b['rect'][0]:g}, {b['rect'][1]:g} – {b['rect'][2]:g}, {b['rect'][3]:g}"
        L.append(f"| {i} | {b['name']}{' *(assumed)*' if b['assumed'] else ''} | {g} | {b['est_um2']:.0f} | {rect} | "
                 f"{'–' if b['rect_um2'] is None else '%.0f' % b['rect_um2']} | {'–' if b['fill'] is None else '%.0f %%' % (100 * b['fill'])} | {b['above']} |")
    L += ['', '**Device lists behind the gate areas:**\n']
    for b in r['blocks']:
        if b['parts']:
            L.append(f"- {b['name']}: " + '; '.join(f'{n} = {g:.3g} µm²' for n, g in b['parts']) + '.')
        if b['note']:
            L.append(f"  - {b['note']}." if b['parts'] else f"- {b['name']}: {b['note']}.")
    hn = r['hand_estimate']
    inv = r['free_silicon_um2']
    L += ['', '## Totals\n', '| | Hand analysis (§11) | This floorplan |', '|---|---|---|',
          f"| Density (footprint / gate) | {hn['density']} (assumed) | {d:.2f} (measured, v1 OTA) |",
          f"| Added or enlarged blocks | {hn['net_um2'] + hn['removed_um2']:,} µm² (bias counted as its increase) | {r['new_blocks_um2']:,.0f} µm² (bias counted whole) |",
          f"| Removed v1 cells | {hn['removed_um2']:,} µm² (pseudo-resistors and switches, `.mag` boxes) | {r['removed_um2']:,.0f} µm² (the same, GDS boxes, plus the whole v1 bias cell) |",
          f"| **Net added area** | **+{hn['net_um2']:,} µm²** | **+{r['net_um2']:,.0f} µm²** |",
          f"| Free silicon in v1's tile | not counted | {inv['total']:,.0f} µm² |",
          f"| Rectangles used by B (stacked transconductor counted once) | – | {r['footprint_used_um2']:,.0f} µm² ({100 * r['footprint_used_um2'] / inv['total']:.0f} % of the free silicon) |", '',
          f"The net estimate is {r['net_um2'] / hn['net_um2']:.1f}× the hand analysis. Three reasons: the measured density is {d:.2f}, not 1.5; "
          'the hand count left out M11 and M12 at 16×, the offset-current source and sink at 16×, the cascodes, the replica current dividers, '
          'the replica loop amplifiers, the level shift, the dummies and R_S moving into the matched group; and its removed area was taken from '
          '`.mag` boxes. B still fits, with no cut, because the silicon under the MIM arrays is free.\n',
          '## What sits above each block, and why it is acceptable\n',
          "- **Bias matched group under C1′.** C1′'s bottom plate (met3) is vss, so the bias sees a ground plane, not inp (the top plate).",
          '- **f_L pockets and replica support under C1.** C1\'s bottom plate is ua0, the input electrode, driven by the electrode\'s low impedance. '
          'Its top plate is inn, so the met3 plate also shields the input node from the devices below. Wiring of the inn element under it adds a '
          'few fF in parallel with C1 (11.95 pF); wiring of the inp element adds a few fF from ua0 to inp, a 4 × 10⁻⁴ change of gain per 5 fF.',
          '- **40 Hz transconductor under its own capacitor.** The capacitor\'s bottom plate goes to ground; its top plate is the filter node.',
          '- **Everything open (start-up and VREF, pad buffer, reset driver)** has no MIM above and routes freely.\n',
          '## Routing notes for the layout phase\n',
          f"- **Reset line.** The release step at the output is the charge coupled into inn divided by C2, so every femtofarad between the reset line "
          f"and inn gives {r['release_step_per_ff_mv']['1.8']:.1f} mV at 1.8 V ({r['release_step_per_ff_mv']['1.98']:.1f} mV at 1.98 V), "
          'whatever the edge speed (the slow edge only steers the switch\'s channel charge). The budget is 5 mV at every corner. The plan keeps the '
          'line away from inn: from the driver at the top right, down the free strip x 157–160.3 µm beside the bias block (under the C1′ ground plate), '
          'left along the free strip under C1′ just above the gap between the arrays (y 91–94 µm), down across that gap at right angles to the inn and '
          'inp straps (x ≈ 117 µm), and down the 4.5 µm strip between the two f_L pockets to the switches. A right-angle crossing keeps the overlap with '
          'each strap to the line width times the strap width; the extraction gives the number.',
          '- **Pad output.** The buffer output follows v1\'s ua1 path (the channel between the columns, then met2 along the bottom edge to ua1). In v1 that '
          'path carried the OTA output; in B it carries the same signal after the 40 Hz pole, so its coupling to inn acts like v1\'s below 40 Hz.',
          '- **Under every MIM, routes use li1, met1 and met2 only** (no via2 within 0.1 µm of the MIM layer, capm.8). Signals reach the left column through the '
          'channel x 65.5–70.9 µm, which in v1 holds four met3 verticals.',
          f"- **The filter node** (Gm-C output, 2 GΩ at DC) stays inside rows {r['row']['gmc_cap']} and {r['row']['gmc']} with the buffer input next to it; only low-impedance nodes (vo1, the buffer "
          'output, bias lines) travel far.\n',
          '## Checks\n']
    L.append('- ' + ('All rectangles are inside the tile, clear of the v1 devices B keeps (≥ 1 µm), at least 1 µm from each other, and the '
                     f"deep-n-well pocket is at least {r['rules']['dnw_to_nwell_um']} µm from every n-well (nwell.7)." if not r['problems']
                     else 'Problems: ' + '; '.join(r['problems'])))
    L.append(f"- Deep n-well rules used (PDK magic tech file): spacing to n-well {r['rules']['dnw_to_nwell_um']} µm, "
             f"to other deep n-well {r['rules']['dnw_to_dnw_um']} µm, n-well ring {r['rules']['nwell_ring_on_dnw']}.")
    L.append('- Neither the PDK\'s magic deck nor its KLayout deck (`sky130A_mr.drc`) has a MIM rule that involves a front-end layer; '
             'the MIM rules involve met3, via2, via3 and met4 only.')
    L.append('- Tiny Tapeout\'s analog specification (https://tinytapeout.com/specs/analog/, read 5 Dec 2026) forbids metal 5 and fixes the pins on '
             'metal 4; it says nothing about deep n-well. B uses metal 1 to 4 only (the MIM is cap_mim_m3_1, between met3 and met4).')
    L.append('- Not yet checked, for the layout phase: Tiny Tapeout\'s precheck on a tile with deep n-well; antenna rules on the long met2 reset line; '
             'metal density under the arrays.')
    import re
    t = '\n'.join(L) + '\n'
    for a, b in ((r'(\d) um2\b', r'\1 µm²'), (r'(\d) um\b', r'\1 µm'), (r'(\d)x\b', r'\1×'), (r'(\d) x (\d)', r'\1 × \2'),
                 (r'kOhm', 'kΩ'), (r'MOhm', 'MΩ'), (r'(\d) uA\b', r'\1 µA'), ("C1'", 'C1′')):
        t = re.sub(a, b, t)
    open(os.path.join(OUT, 'floorplan.md'), 'w').write(t)

SHORT = {'bias': 'Bias, matched group: 16x devices, R_S, R_N, R_P', 'startup': 'Bias start-up and VREF (v1 circuit)',
         'support': 'Replica support: dividers, loop amps (assumed)', 'npocket': 'f_L NMOS replica and elements, deep n-well at VREF',
         'pwell': 'f_L PMOS replica and elements, n-well at VREF', 'gmc_cap': '40 Hz Gm-C capacitor, 2.03 pF',
         'gmc': '40 Hz Gm-C transconductor, under 6 (assumed)', 'buf': 'Pad buffer (assumed)', 'rstdrv': 'Reset slow-edge driver (assumed)'}

def figure(r, feol, polys):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    from matplotlib.patches import Rectangle
    col = {'bias': '#257de0', 'element': '#f47230', 'output': '#00b894'}
    names = {'bias': 'bias', 'element': 'f_L element', 'output': '40 Hz filter, pad buffer, reset driver'}
    fig = plt.figure(figsize=(9.0, 8.6), dpi=150)
    ax = fig.add_axes([0.07, 0.07, 0.52, 0.88])
    ax.imshow(feol, origin='lower', extent=(0, feol.shape[1] * R, 0, feol.shape[0] * R), cmap='Greys', alpha=0.35, vmin=0, vmax=1.6)
    ax.add_patch(Rectangle((0, 0), r['tile_um'][0], r['tile_um'][1], fill=False, lw=1.2, ec='#191919'))
    for k, p in r['v1_placements'].items():
        x0, y0, x1, y1 = p['rect']
        ax.add_patch(Rectangle((x0, y0), x1 - x0, y1 - y0, fill=False, lw=0.8, ec='#666666', ls='--' if k in r['removed'] else '-'))
    lab = {'OTA': ('OTA (v1 footprint)', 'top'), 'C1': ('C1 array, plate ua0', 'bottom'), "C1'": ('C1\u2032 array, plate vss', 'top'),
           'Cc': ('Cc', 'top'), 'CREF': ('CREF, plate vss', 'top')}
    for k, (t, where) in lab.items():
        x0, y0, x1, y1 = r['v1_placements'][k]['rect']
        y = y1 - 1.0 if where == 'top' else y0 + 1.0
        ax.text(x0 + 1.0, y, t, fontsize=6.5, color='#444444', va='top' if where == 'top' else 'bottom',
                bbox=dict(fc='white', ec='none', pad=0.6, alpha=0.85))
    for i, b in enumerate(r['blocks'], 1):
        if b['rect'] is None:
            continue
        x0, y0, x1, y1 = b['rect']
        stacked = b['key'] == 'gmc'
        ax.add_patch(Rectangle((x0, y0), x1 - x0, y1 - y0, fc=col[b['group']], alpha=0.0 if stacked else 0.28, lw=1.3,
                               ec=col[b['group']], ls=':' if stacked else '-'))
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        cy += {'gmc': -7, 'gmc_cap': 7}.get(b['key'], 0)
        tall = (y1 - y0) > 9
        ax.text(cx, cy + (1.8 if tall else 0), f"{i}", ha='center', va='center', fontsize=9, fontweight='bold', color='#191919')
        if tall:
            ax.text(cx, cy - 2.6, f"{100 * b['fill']:.0f} % full", ha='center', va='center', fontsize=6, color='#191919')
    ax.set_xlim(-2, 163); ax.set_ylim(-2, 228); ax.set_aspect('equal')
    ax.set_xlabel('x (\u00b5m)', fontsize=8); ax.set_ylabel('y (\u00b5m)', fontsize=8); ax.tick_params(labelsize=7)
    fig.text(0.07, 0.965, f"B floorplan in v1's tile ({r['tile_um'][0]:g} \u00d7 {r['tile_um'][1]:g} \u00b5m): estimated block areas, not layout",
             fontsize=9.5, ha='left')
    # key and legend on the right
    kx, ky = 0.63, 0.90
    for g in ('bias', 'element', 'output'):
        fig.patches.append(Rectangle((kx, ky - 0.006), 0.014, 0.014, transform=fig.transFigure, fc=col[g], alpha=0.5, ec=col[g]))
        fig.text(kx + 0.022, ky, names[g], fontsize=7.5, va='center'); ky -= 0.03
    fig.lines.append(plt.Line2D([kx, kx + 0.014], [ky, ky], transform=fig.transFigure, ls='--', color='#666666', lw=0.9))
    fig.text(kx + 0.022, ky, 'v1 cells B removes', fontsize=7.5, va='center'); ky -= 0.03
    fig.text(kx, ky, 'grey fill: v1 devices B keeps', fontsize=7.5, va='center', color='#444444'); ky -= 0.05
    for i, b in enumerate(r['blocks'], 1):
        if b['rect'] is None:
            continue
        a = f"{b['est_um2']:,.0f} \u00b5m\u00b2 in {b['rect_um2']:,.0f}"
        fig.text(kx, ky, f"{i}", fontsize=7.5, fontweight='bold', va='top')
        fig.text(kx + 0.022, ky, SHORT[b['key']].replace('16x', '16\u00d7') + f"\n{a}", fontsize=7, va='top', linespacing=1.3)
        ky -= 0.048
    tot = r['free_silicon_um2']['total']
    fig.text(kx, ky - 0.01, f"Net added area +{r['net_um2']:,.0f} \u00b5m\u00b2\n(hand analysis: +{r['hand_estimate']['net_um2']:,})\n"
             f"Free silicon in v1's tile {tot:,.0f} \u00b5m\u00b2\nRectangles used {r['footprint_used_um2']:,.0f} \u00b5m\u00b2",
             fontsize=7.5, va='top', linespacing=1.4)
    fig.savefig(os.path.join(OUT, 'floorplan.png'))

if __name__ == '__main__':
    main()
