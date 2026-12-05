# Part B: hand analysis of the revised amplifier (before any schematic or layout)

**Status (5 Dec 2026):** hand calculations, checked against device-level and element-level schematic simulations. There is no B schematic and no B layout yet. This is the stop point for review.

**Where the numbers come from.** Every number below is in a result file made by a script:

| Script (in `design/sim/b/`) | Output (in `design/results/b/`) | What it does |
|---|---|---|
| `b_devices.py` | `devices.md` | Junction leakage, the n-well diode, the reset switch, and the input pair's gate current, all from the SKY130 models. |
| `b_fl_element.py` | `fl_element*.md` | The f_L element prototypes over PVT, plus Monte Carlo. |
| `b_hand.py` | `hand.md` | All the arithmetic, from the files above and from part A. |

Part A's numbers are in `design/results/char/`. All of these are simulations, ngspice 42 with SKY130 open_pdks `0fe599b2`. Classic and continuous name the two model sets.

## 1. Targets (the owner's budgets, 5 Dec)

| | Target |
|---|---|
| Power | at most 28 µW per channel (v1), aim 20 µW |
| Area | v1's tile, 161 × 226 µm; where a block does not fit, its area goes to the owner |
| f_L | 0.05–0.3 Hz over 0–70 °C, all corners and Monte Carlo 3σ; otherwise the best achievable window, before layout |
| Phase margin | at least 45° in every mode, reset included, every PVT condition, post-layout |
| Input bias | both inputs within 20 mV of VREF at every corner from 0 to 70 °C, with leakage; one long transient at the worst corner; an n-well estimate in the hand analysis |
| Artifacts | with reset, ±50 mV cleared within 15 ms and a release step under 5 mV post-layout at every corner; without reset, the expected time from the new f_L |
| CMRR | at most one 4× step in C2 area, if it fits |
| Chopper | cut |

## 2. What part A says must change

1. **Reset oscillates.**
   - During reset the OTA is a unity-gain buffer. Its GBW is 2.63 MHz, but its output pole, set by the 15 pF pad, is only 1.83 MHz (`hand.md` §6).
   - It was compensated for the normal feedback factor (1/78.8), not for unity gain.
2. **The input bias drifts.**
   - The NMOS reset switches put n+ junctions to the grounded substrate on both inputs.
   - The pseudo-resistor can only replace that current with a few hundred mV across it.
3. **f_L follows temperature.**
   - The zero-bias pseudo-resistor falls about 100× from 0 to 70 °C, so f_L goes from 0.0013 to 2.6 Hz (table A).
4. **No recovery without reset.**
   - In each pseudo-resistor pair, the device that conducts in the reverse direction sits at VGS = 0. That caps the current.
5. **In-band noise is flicker.**
   - At 0.5–100 Hz, 97 % of the input pair's noise and of the load mirror's noise is 1/f (part A, `noise_breakdown.md`).
   - Moving current into the input pair only lowers the thermal part, about 3 % of the noise power. So the original idea of rebalancing current for noise buys almost nothing here.
   - What helps in-band noise is device area and degenerating the mirror. What helps NEF is less current, and that is possible once the OTA no longer drives the pad.

## 3. Proposed architecture

```
ua0 ─ C1 ─┬─ inn ─[ OTA (two-stage Miller) ]─ vo1 ─[ Gm-C 40 Hz ]─[ unity-gain buffer ]─ ua1 (pad)
          ├─ C2 ─ vo1                    │
          ├─ feedback element ─ vo1      │   wells and p-wells of everything on inn, inp: tied to VREF
          └─ reset switch ─ vo1          │
     inp ─┬─ C1′ to ground, C2′ to VREF, element to VREF, reset switch to VREF
```

- The core stays the same. It is the capacitive-feedback amplifier (C1 = 11.95 pF, C2 = 153.7 fF, gain 78.8) with a PMOS-input two-stage Miller OTA.
  - The OTA now drives only internal nodes. The pad gets its own buffer.
- No diffusion on an input node touches the substrate.
  - NMOS devices on inn and inp sit in an isolated p-well (deep n-well) tied to VREF.
  - PMOS devices sit in an n-well tied to VREF.
- The feedback element is a complementary pair, an NMOS and a low-threshold PMOS.
  - Each device is a scaled copy of a replica run at 1 nA.
  - Its gate is offset from the replica's gate by a PTAT voltage (I_unit·R).
  - The PMOS replica's drain is held below its gate by a source follower.
- Reset uses minimum NMOS switches in the same p-well, with a slow gate edge and a shielded rst line.
- The output path adds a Gm-C pole at 40 Hz, biased from the PTAT unit current, followed by a unity-gain buffer for the pad.

## 4. Input bias with leakage

**Hand numbers** (`devices.md`, `hand.md` §3b). Leakage of one minimum n+ diffusion (AD 0.12 µm², PD 1.42 µm), reverse-biased by 0.45 V:

| | 0 °C | 27 °C | 50 °C | 70 °C |
|---|---|---|---|---|
| One minimum n+ diffusion | 0.016 fA | 0.65 fA | 9.3 fA | 71 fA |

**n-well estimate.** Neither netlist contains the n-well to substrate diode.
- Each PMOS cell of the v1 pseudo-resistor has its own n-well: 7.73 µm², with 11.14 µm of perimeter.
- With the PDK's `diode_ps2nw` model (classic library only), that is 20 fA at 70 °C, 1.6 fA at 50 °C and 0.06 fA at 27 °C.
- So in v1 each input node carried four n+ diffusions and one n-well: 285 + 20 fA at 70 °C. The missing n-well adds about 7 %.
- The perimeter term is assumed to scale with temperature like the area term.

**Mechanism in B.** A junction between an input node (at V) and a well at VREF carries Is·(e^((V − VREF)/UT) − 1). That pulls the node toward VREF, not toward ground.
- So with every diffusion on inn and inp in a VREF well, the net leakage at those nodes is zero to first order.
- The n-well and p-well leakage is drawn from VREF, which can supply pA.
- What is left is the OTA offset: −0.20 ± 0.86 mV (part A Monte Carlo, mean ± 3σ). That is well inside 20 mV.
- Gate current is not covered. The models have none (`devices.md` shows 0 at every temperature), so it is not estimated here.

**To prove in the schematic:**
- The DC operating point with the real devices at every corner from 0 to 70 °C. It must be checked by a transient started from that point, as in part A.
- One 30-minute transient at the worst corner.

**One side effect.** The element's and the switch's diffusions on vo1 sit in the same VREF well. Below about VREF − 0.35 V they forward-bias.
- That is nA at 70 °C, a light load on the OTA output, but it is a nonlinearity at large negative swings.
- THD at the hot corners must be checked.

## 5. f_L over PVT

**Hand** (`hand.md` §1). With C2 = 153.7 fF:
- At the window's geometric centre (0.122 Hz) the element must have G = 2πf_L·C2 = 1.18e-13 S.
- In weak inversion at VDS = 0, G = I_F/UT. So I_F = 3.1 fA at 27 °C (1.25 fA at 0.05 Hz, 7.5 fA at 0.3 Hz).
- No reference current that small survives leakage: one minimum diffusion leaks 71 fA at 70 °C.

**The element.** The element is a scaled copy of a replica that carries a robust current, with a gate offset that cancels the scaling:

  I_F = I_rep · (W/L)_el/(W/L)_rep · exp(−ΔV/(n·UT)),  with ΔV = I_unit·R

- I_unit comes from the bias generator, a beta multiplier: I_unit = n·UT·ln 4/R_S.
- So ΔV/(n·UT) = ln 4 · R/R_S. Temperature and the resistor's process spread cancel in the exponent, and f_L ∝ n/R_S.
- The catch is the exponent x = ΔV/(n·UT), about 8–16 here. It multiplies any relative error in ΔV: a 5 % error moves f_L by e^(0.05·x).

**Simulation** (`fl_element*.md`; schematic, DC, f_L = I_F/(UT·2π·C2)):

| Prototype | Models | All corners, ±10 % supply, 0–70 °C | Mismatch, 3σ each way |
|---|---|---|---|
| 1: simple mirrors, replica in moderate inversion (x ≈ 16) | classic | 0.039–0.569 Hz (14.4×) | – |
| | continuous | 0.039–0.316 Hz (8.1×) | – |
| 2: ideal mirrors, replica 100 × 0.42/16 at 1 nA (x ≈ 8) | classic | 0.072–0.312 Hz (4.3×) | ×3.28 |
| | continuous | 0.082–0.173 Hz (2.1×) | ×2.39 |
| 2 with fixed, mismatch-free bias currents | classic / continuous | – | ×1.29 / ×1.27 |
| 3: complementary (NMOS + low-threshold PMOS), diode-connected PMOS replica | classic | 0.087–0.391 Hz (4.5×) | ×3.70 |
| | continuous | 0.081–0.685 Hz (8.5×) | ×2.69 |
| 3b: as 3, PMOS replica's drain held 0.4 V below its gate | classic | 0.086–0.230 Hz (2.7×) | ×3.70 |
| | continuous | 0.079–0.147 Hz (1.9×) | ×2.69 |

**Gap between hand and simulation.** Three things.
- **Temperature now barely matters.** At one corner and supply, f_L moves by at most 1.18× (classic) and 1.06× (continuous) over 0–70 °C. In v1 it moved about 100×.
- **Prototype 1 was dominated by the supply.**
  - A ±10 % supply moved ΔV by 5 %, and with x ≈ 16 that is 2.2×.
  - Prototype 2 halves x and uses ideal mirrors. The beta multiplier's own supply sensitivity still leaves 1.4×.
- **Mismatch is almost all the bias generator.**
  - Fixing the bias currents leaves σ(ln f_L) = 0.086 (classic) for the replica, the element and R together.
  - The bias generator's share is 0.39. The beta multiplier's ΔVGS mismatch moves I_unit by a few percent, and the exponent multiplies it.
  - The classic corner spread (ss and fs high, ff and sf low) is the subthreshold slope of the bias NMOS (moderate inversion) not matching that of the element (deep weak inversion).

**Prototype 3 had a flaw at fast, hot corners, and 3b fixes it.**
- In prototype 3, the low-threshold PMOS at ff and fs and 70 °C would need its gate above its source to carry 1 nA. But the diode-connected replica's drain is its gate, so the drain rises above the n-well (VREF), forward-biases, and stops the gate there.
- The PMOS half then carried up to 15 fA instead of 1.5 fA (continuous fs, 70 °C: 0.57 Hz).
- Prototype 3b holds the replica's drain 0.4 V below its gate. Here that is an ideal level shift; in silicon it is a PMOS source follower.
- With that, the NMOS and PMOS corner shifts partly cancel, and the PVT spread is the smallest of all prototypes.

**Best achievable window** (`hand.md` §5b; an estimate, not yet a result). Two changes are assumed:
- the offset's bias devices get 16× the area (their mismatch share ÷4);
- the bias generator is cascoded (supply effect 1.1×).

| Prototype | Models | Total factor (PVT × 3σ both ways) | Window if centred on 0.122 Hz |
|---|---|---|---|
| 2 (NMOS only) | classic | 7.05× | 0.046–0.325 Hz |
| 2 (NMOS only) | continuous | 3.07× | 0.070–0.215 Hz |
| 3b (complementary) | classic | 4.48× | 0.058–0.259 Hz |
| 3b (complementary) | continuous | 2.68× | 0.075–0.201 Hz |

**With the complementary element, the estimate fits inside 0.05–0.3 Hz under the worse-of rule (classic: 0.058–0.259 Hz).** It depends on both assumed changes. Without the larger bias devices, the Monte Carlo spread alone is ×3.7 each way, and it does not fit.

**Decision 1 for the owner:** spend about 1 600 µm² on larger bias devices for the offset current (section 12). This is what buys the f_L window.

## 6. Symmetric element: why complementary

A single NMOS element conducts I_F·(1 − e^(−V/UT)), with V = vo1 − inn. That causes two problems (`hand.md` §4).

**Recovery without reset is lopsided.**
- One artifact polarity turns the element on exponentially and recovers in milliseconds, plus the linear tail.
- The other polarity is limited by I_F. After a −50 mV step, the input takes 68 s to come within 5 mV, then the output takes 20 s more at I_F/C2.

**It rectifies signals.** The output's DC level shifts by UT·ln I0(A/UT) for an output amplitude A:

| Output amplitude A | Baseline shift (27 °C) |
|---|---|
| 20 mV | 3.7 mV |
| 50 mV | 20 mV |
| 100 mV | 60 mV |
| 200 mV | 150 mV |

Because it settles over seconds, an EEG burst would look like a slow wave.

**The fix.** An NMOS and a PMOS in parallel sum to 2·I_F·sinh(V/UT). That is odd (no shift) and fast in both directions. The recovery then follows f_L:

| f_L | To 100 mV | To 10 mV |
|---|---|---|
| 0.05 Hz | 4.4 s | 11.7 s |
| 0.122 Hz | 1.8 s | 4.8 s |
| 0.3 Hz | 0.74 s | 2.0 s |

These are for a 0.4 V output excursion; the large-signal part is faster.

**Headroom** (`devices.md`). The PMOS element must be low-threshold.
- With the standard PMOS, a 100-unit replica at 1 nA needs VSG = 0.585 V at 27 °C (0.636 V at 0 °C). With its source at VREF = 0.45 V, its gate would sit below ground.
- The low-threshold PMOS needs 0.180 V (0.245 V at 0 °C).
- At fast, hot corners it needs a negative VSG, hence the level-shifted replica of prototype 3b (section 5).

**Prototype 3b at typical** (`fl_element_complementary_shift.md`): 0.139 Hz (classic) and 0.105 Hz (continuous). Over all corners, supplies and 0–70 °C it stays within 0.086–0.230 Hz and 0.079–0.147 Hz.

## 7. Noise

From `hand.md` §2 and §10, input-referred, 0.5–100 Hz.

**What the element costs.** f_L ≥ 0.05 Hz needs more element conductance than v1 has at 27 °C (v1: 0.016 Hz), and its 4kTG noise appears at the input through C1.

| Element f_L | Added noise (both inputs, 0 to 70 °C) |
|---|---|
| 0.05 Hz | 0.72–0.80 µVrms |
| 0.122 Hz | 1.12–1.26 µVrms |
| 0.3 Hz | 1.76–1.97 µVrms |

This is the noise price of the f_L window.

**What the junctions cost.** A junction held near 0 V is a conductance Is/UT, with noise 4q·Is. One shared minimum diffusion per input adds:

| | 27 °C | 50 °C | 70 °C |
|---|---|---|---|
| Added noise | 0.48 µVrms | 1.80 µVrms | 4.99 µVrms |

With two separate diffusions per input it is √2 more. So the element and the reset switch must share one diffusion on each input.

**OTA.**
- The input pair's flicker noise is kept as in v1 (2.23 µVrms).
- The load mirror is degenerated to gm3·Rd = 2, which takes it from 1.65 to 0.55 µVrms. That costs about 0.22 V of headroom (Rd ≈ 112 kΩ at 2 µA).
- That headroom is only there with a low-threshold input pair, which also fixes v1's M5 margin (−0.035 V at ss, 1.62 V, 0 °C).

**Estimated B total.**

| | 0 °C | 27 °C | 37 °C | 50 °C | 70 °C |
|---|---|---|---|---|---|
| B estimate (µVrms) | 2.55 | 2.62 | 2.73 | 3.16 | 5.63 |
| v1, typical / worst 0–50 °C / worst 0–70 °C | | 2.92 | | 3.70 | 6.50 |

## 8. Reset and phase margin

**Hand** (`hand.md` §6). If the OTA drives only internal nodes, a 2 µA second stage gives an output pole of 5.7 MHz against the GBW of 2.63 MHz. That is 65° before the mirror doublet, with Rz moved to cancel the Miller zero.
- This assumes 0.6 pF of internal load and 0.3 pF at the first-stage output; the schematic must confirm both.
- The mirror doublet costs a few degrees at 2.6 MHz.

**Pad buffer.** It is a single-stage OTA follower, stable because the pad capacitance is its dominant pole. Its unity-gain frequency is about 0.2 MHz with 1.5 µA.
- It needs a low-threshold PMOS input pair to follow up to VREF + 0.4 V at 1.62 V.

**Reset speed.** R_on is 3.6–4.5 kΩ, so the input settles in a few hundred ns. A ±50 mV artifact is cleared inside the 10 ms pulse, well within 15 ms.

**Release step.**
- Upper bound from the switch's own channel charge: 2.6 mV at 1.98 V (Vt taken as 0).
- Part A measured 0.46 mV in the schematic and 3.63 mV post-layout at typical, so the rst-line coupling in layout matters as much as the switch.
- The plan is a slow gate edge, a shielded rst line, and a dummy if needed. Target: under 5 mV at every corner, post-layout.

## 9. The 40 Hz pole and the pad

From `hand.md` §7.
- **Pole:** a 2 pF Gm-C follower needs gm = 0.50 nS. With a 5× linearised subthreshold pair, that is a 0.18 nA tail.
- **Slew rate:** 91 V/s, against 75 V/s for a 0.4 V, 30 Hz output.
- **Bias:** from the PTAT unit current, so the pole moves with R_S and C only.
- **Pad drive:** the 1 MΩ test load at up to 0.85 V needs about 0.85 µA from the buffer.

## 10. Power

From `hand.md` §8, at 1.8 V:

| Block | B (µA) |
|---|---|
| Bias, start-up and VREF (as v1) | 1.63 |
| f_L offset branches | 0.4 |
| OTA input pair (as v1) | 3.95 |
| OTA second stage (internal load) | 2.0 |
| 40 Hz Gm-C | 0.0002 |
| Pad buffer | 1.5 |
| **Total** | **9.49 µA = 17.1 µW** |

v1 draws 15.70 µA = 28.3 µW. The budget is met, inside the 20 µW aim.

The input pair could drop to 2 µA, since its thermal noise is a small part of the in-band noise. That would give about 14 µW (7.5 µA) and a better NEF, at the cost of a lower GBW, which also helps the phase margin.

## 11. CMRR and C2

From `hand.md` §9.
- **The gain:** 4× C2 area halves its mismatch: +6.0 dB of CMRR (classic MIM coefficient).
- **Keeping the gain:** that needs 4× C1 and C1′ (48 pF, about 24 000 µm² each), which is more than the tile. It does not fit.
- **Not keeping the gain:** with C1 unchanged, 4× C2 costs only 222 µm² per capacitor, but the gain drops from 78.8 to 20.4 (26.2 dB).

**Decision 2 for the owner:** keep C2 and report CMRR as a limitation (about 50 dB median, classic, after re-referencing), or take the 4× C2 and the 12 dB of lost gain.

## 12. Area

These are estimates; the fit is only known after a floorplan.

**v1 blocks**, bounding boxes from the layout files (they include some routing):

| Block | Area |
|---|---|
| OTA | about 10 400 µm² |
| Bias | about 2 800 µm² |
| Each pseudo-resistor | about 580 µm² |
| Each C1 array | about 9 800 µm² |
| Tile | 36 350 µm² |

**New in B** (`hand.md` §11; the assumptions are in the table there):

| Block | Area |
|---|---|
| Two replicas (2 × 100 × 0.42/16) | 2 016 µm² |
| Two offset resistors (120 and 112 µm of xhigh_po) | 289 µm² |
| Deep-n-well pocket for the NMOS replica, elements and switches | 900 µm² (assumed) |
| Bias devices of the offset current at 16× area | 1 575 µm² |
| 40 Hz Gm-C (2 pF MIM plus devices) | 1 200 µm² |
| Pad buffer | 300 µm² (assumed) |

Removed: v1's pseudo-resistors and switches, 1 599 µm². **Net: +4 681 µm², 13 % of the tile.** This does not count what the smaller second stage saves.

The MIM capacitors could sit over devices (metal 3/4); in v1 they do not.

**Decision 3 for the owner:** if the floorplan shows it does not fit, the candidates are:
- the 40 Hz Gm-C capacitor (put it over the OTA);
- the bias-area increase (it trades against the f_L window);
- shrinking C1′.

## 13. What the schematic phase must prove, in order

1. **Bias and the element.** Cascoded bias with larger offset devices; complementary element with a level-shifted PMOS replica (a real source follower); f_L over PVT and Monte Carlo against the window.
2. **DC point.** At every corner, checked by a transient from the DC solution, plus one 30-minute transient at the worst corner.
3. **OTA and pad buffer.** Phase margin in normal and reset mode at every PVT condition.
4. **Full characterisation.** Rerun every part A test on the B schematic: noise, PSRR, CMRR Monte Carlo, THD (including the hot negative swing), artifacts with and without reset, and release step.
5. **Layout.** Only after the owner's review of this document.
