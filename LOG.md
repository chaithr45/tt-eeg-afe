# LOG

Problems met and what was done about them. Newest at the bottom.

## 4 Dec 2026 — characterisation A setup

- **Old Magic cannot read the PDK.** Magic 8.3.105 (Ubuntu) reported "Malformed line for keyword device" across the sky130A tech file and wrote no extraction.
  - Fix: built Magic 8.3.710 from source.
- **The extracted netlist is git-ignored.** `mag/eeg_afe_core_pex.spice` must be regenerated, and a full layout rebuild would rewrite the committed `.mag` files.
  - Fix: ran only the extraction step (`lay.extract_tcl('eeg_afe_core', pex=True)`) on the committed layout. The working tree is unchanged.
- **Re-extracted post-layout numbers differ from the committed ones** (the PSRR at 50 Hz most: 83.4 dB against 85.6 dB, classic tt). The committed run's Magic version is unknown.
  - Decision: use the re-extraction (see DECISIONS) and pin the tool versions from now on.
- **Larger R0 stalls the operating point.** With the real R0 (6.6e13 Ω at 27 °C), the extracted netlist's operating point failed gmin and source stepping and fell back to a slow transient operating point (more than 10 minutes).
  - Fix: a DC-only parallel path in the linear pseudo-resistor model (1e12 Ω in series with 1e19 H), checked against the analytic f_L.
  - Tried and rejected: ngspice's resistor `ac=` value. AC uses it, but noise analysis takes the noise current from the DC resistance and the impedance from the AC value, which makes the noise 100 times too large in a test circuit.
- **Classic process Monte Carlo fails.** The PDK's "mc" section could not bin the bias transistor (pfet L = 2, W = 4: "could not find a valid modelname").
  - Fix: classic Monte Carlo runs mismatch only ("within"). The continuous models run both kinds.
- **The MOS pseudo-resistor operating point is ill-defined with rst low.** Monte Carlo found railed solutions (output offset of −441 mV in one sample).
  - Fix: the offset is read with rst high (unique operating point).
- **The two model sets disagree on MIM capacitor mismatch.** A charge-amplifier test of C1/C2 over 30 seeds gives a gain spread (σ) of 0.32 % with the classic models and 0.055 % with the continuous models.
  - The README's 0.06 % comes from the continuous models, using a trimmed library on the development machine.
  - Under the worse-of rule, CMRR estimates must use 0.32 %. That makes the earlier "about 62 dB after re-referencing" too optimistic; the full Monte Carlo gives the number.
- **The pseudo-resistor is strongly temperature dependent:**
  - f_L at 27 °C is about 0.016 Hz, not the 0.04–0.14 Hz quoted from the fixed 1.3e13 Ω model.
  - f_L at 0 °C is 0.001–0.006 Hz (time constant up to about 2 minutes).
  - f_L at 70 °C is 1.1–2.8 Hz, above the detector's 0.5 Hz band edge.
- **The old 70 °C failure may be a modelling artefact.** The committed `corners.json` shows the amplifier failing at 70 °C, but it used the fixed 1.3e13 Ω linear model. With R0 at 70 °C (about 8e11 Ω) the AC operating point stays in range.
  - The transient test `dc70` with the real MOS pseudo-resistors decides which is true.

## 5 Dec 2026 — characterisation A, PVT sweep results (`results/char/ac_grid.json`)

- **The worst PSRR is a saturation problem.** PSRR at 50 Hz falls to 48.4 dB (classic, layout, ss, 1.62 V, 0 °C). In the same condition the schematic shows M5 out of saturation (margin −35 mV).
  - All 15 schematic conditions with an M5 margin below 50 mV are at 1.62 V, and the PSRR falls with the margin.
  - So the known M5 margin problem appears at −10 % supply too, not only at 70 °C. Fixing it is first in B.
- **The two model sets disagree on supply current.** Typical: 15.70 µA classic, 12.22 µA continuous. The NEF hardly moves (8.78 against 8.76), because the noise moves the other way.
- **Typical noise is lower than the committed 2.95 µVrms.** Now 2.81 µVrms (classic) and 2.92 µVrms (continuous) over 0.5–100 Hz.
  - Reason: the committed run used the fixed 1.3e13 Ω pseudo-resistor model, about 5 times smaller than R0 at 27 °C. A smaller resistor adds more noise in band.
- **In-band noise looks flicker dominated at 27 °C.** Between 1 and 100 Hz the density falls about 0.47 decade per decade (1/f in power).
  - The pseudo-resistor's own thermal noise rises as R0 falls with temperature. That would explain the 70 °C noise (up to 6.5 µVrms, density 4.3 µV/√Hz at 1 Hz).
  - This is a hand estimate. A per-device noise breakdown in B will confirm or correct it.
- **Noise breakdown done** (`char/char_noise_breakdown.py`, schematic; `results/char/noise_breakdown.md`). It confirms the estimate above and adds one thing.
  - At 27 °C (both model sets), the 0.5–100 Hz noise is 61–63 % input pair and 34–37 % NMOS load mirror. About 97 % of each is flicker noise. The pseudo-resistors give 2 %.
  - At 70 °C (classic, fs, 1.62 V) the pseudo-resistors give 80 % (5.8 of 6.5 µVrms), because R0 has fallen to 4e11 Ω.
  - The added thing, for B: since the in-band noise is flicker, moving current into the input pair will barely lower it. Lowering it needs larger gate area in the input pair and the mirror, or chopping. The full-band NEF (to about 18 kHz) is set by thermal noise, so current does help that number. The B hand analysis has to treat the two separately.
  - The DC-only helper branch (1e12 Ω + 1e19 H) contributes 0.000 µVrms, as intended.

## 5 Dec 2026 — characterisation A, Monte Carlo results (`results/char/mc.json`)

- **Full run:** 1,200 samples (die: continuous × 2 views × 200; within: 2 model sets × 2 views × 200, two cores per sample), 0 errors, 75 minutes on 2 cores.
- **Gain mismatch is set by C2, and the two model sets give different answers, as feared.** Two channels on one die, schematic: 3σ = 1.39 % (classic) against 0.25 % (continuous).
  - Hand check from the PDK model text: classic σ(C)/C = 2.8 %·µm / √(area); continuous 0.47 %·µm / √(area). C2 is one 8.6 × 8.6 µm MIM, so σ = 0.33 % (classic) and 0.055 % (continuous) per channel; C1 (9 × 25.6²) adds only 0.04 %. The difference of two channels has √2 times that: 0.46 % and 0.078 %, against 0.46 % and 0.082 % simulated.
  - The PDK does not say which coefficient is right; neither is measured data I have opened. Under the worse-of rule the classic number is the headline.
- **CMRR after re-referencing is a capacitor-matching number.** At 50 Hz, two channels on one die: median 49.5 dB, minimum 36.2 dB over 200 (classic, schematic); continuous median 63.7, minimum 52.3 dB.
  - Hand check: median |ΔA/A| = 0.674 σ = 0.31 % gives 50.2 dB (classic) and 0.055 % gives 65.2 dB (continuous). The transistors barely matter here.
  - At 0.5 Hz the f_L mismatch adds phase error: classic median 46.5 dB.
  - So the 62 dB in `paper/README.md` and the gain σ = 0.06 % in `README.md`, `design/README.md` and `docs/info.md` are continuous-model numbers. Under the worse-of rule the headline becomes about 50 dB median and σ = 0.33 % per channel. These files get corrected in part D. The same `paper/README.md` line estimates 14 dB at 0.5 Hz between two chips from the old fixed-resistor f_L values (0.04 and 0.14 Hz); the Monte Carlo two-chip pairs give a 44.3 dB median and a 34.6 dB minimum at 0.5 Hz (continuous, 27 °C).
  - For B: under the classic coefficient, CMRR rises 6 dB for every 4× in C2 area, and C1 has to grow with it to keep the gain. That is an area cost to weigh, not a free fix.
- **Offset:** output offset (= OTA input offset) −0.20 ± 0.86 mV (mean ± 3σ, continuous die, schematic); classic within −0.24 ± 0.83 mV. Harmless at the input: the input capacitor blocks it.
- **f_L at 27 °C:** 0.0156 ± 0.0049 Hz (continuous die, schematic). Process and mismatch move f_L far less than temperature does (fig_A3).
- **Supply current:** 12.34 ± 2.57 µA (continuous die) and 15.77 ± 3.39 µA per channel (classic within).
  - Correction made in `char_report.py`: within samples measure the SUM of two cores on one supply. Halving the sum gave σ/√2 per channel; the per-channel σ is σ(sum)/√2. The first interim table understated the classic spread (2.52 instead of 3.56 µA, layout).
- **M5 margin at typical:** 0.223 ± 0.030 V (classic within). Mismatch is not the M5 problem; supply and corner are.

## 5 Dec 2026 — characterisation A, transient tests: numerical floor (`char/char_tran.py`)

- **The first transient run was numerically wrong and was stopped after 14 of 92 jobs** (its log is kept outside the repo; no result from it is used).
  - Symptom: the settled output just before the artifact step was 0.605 V, 0.367 V or 0.453 V for the same circuit, depending only on the maximum time step.
  - Cause: ngspice's default charge tolerance (chgtol = 1e-14 C) allows about 10 fC of error per step on the floating amplifier input. On C2 (154 fF) that is tens of mV at the output, and with R0 ≈ 7e13 Ω it stays for τ ≈ 10 s.
  - Test (1 s power-up, no input, schematic, classic tt; error against a 5 µs reference of 0.4528 V): default options +152 mV (1 ms step limit) and −86 mV (200 µs); chgtol = 1e-18 +2.2 / −1.3 mV; chgtol = 1e-18 with reltol = 1e-4 +0.6 / −0.6 mV.
  - Consequence: recovery is judged at 10 mV and 100 mV at the output (0.13 and 1.3 mV at the electrode), not at 1 mV, which is at the numerical floor.
- **A second floor limits small-signal THD.** With the tighter options the 0.1 mVpp schematic run still gave 0.26 % THD while the layout run gave 0.0009 %, and the absolute harmonic amplitude fell as the input grew, which distortion cannot do.
  - The residual after fitting the tone and a quadratic drift is a slow wander of about ±250 µV at the output, not locked to the tone (the tone-locked part is ±18 µV). A deterministic simulation has no noise, so this is accumulated numerical charge error (about 40 aC on C2).
  - Tighter tolerances barely help (reltol 1e-5, chgtol 1e-20: 110 µV rms residual). Gear integration gives 80 µV and an output drift of 0.41 mV/s, which matches the 5 µs reference (about 0.4 mV/s); the default trapezoidal method gives 1.4–1.7 mV/s. Fine-step references for both methods are running to choose the method.
- **A real result from the probe runs:** a +50 mV electrode step without reset drives the output to the rail, and it is still 403 mV from its baseline 59 s later (schematic, classic tt, 27 °C). The pseudo-resistor conducts very little in this direction. Recovery may depend on the step's polarity, so both polarities need testing.
- Script changes: `char_tran.py` solver options in one place (`OPTS`), recovery at 100 mV and 10 mV; `tb_tran.fit_tone` takes an optional `drift_order` (default 1, unchanged for the earlier scripts; 2 here).
- **Run cost:** with gear and the tight tolerances, a 240 s artifact run at 0 °C (classic ss, 1.62 V) had not finished after 62 minutes, and ngspice cannot checkpoint. Every no-reset artifact run is now 60 s long, as at 27 °C; a run that has not recovered by then is reported as "not within 59 s".

## 5 Dec 2026 — the amplifier oscillates during reset at a cold, low-supply corner

- **Finding (schematic, classic models, ss, 1.62 V, 0 °C):** with reset high, the output oscillates at about 264 kHz with about 640 mVpp (reset at the supply level; 307 kHz and 470 mVpp when reset was driven at 1.8 V). After reset release the output sits at the positive rail. Typical (tt, 1.8 V, 27 °C) is quiet: 34 nV peak-to-peak over the same window.
  - Found because the transient run at that corner needed 2.47 million time steps in its first 0.3 s, against 1,080 at typical.
- **Why it can happen:** reset shorts the pseudo-resistors, so the OTA becomes a unity-gain buffer (feedback factor 1). In normal operation the feedback factor is about 1/78, and the loop crossover sits near 33 kHz.
  - Hand estimate at typical: open-loop unity-gain frequency gm1 / (2π Cc) ≈ 33 µS / (2π × 2 pF) ≈ 2.6 MHz, and the output pole gm6 / (2π C_load) ≈ 172 µS / (2π × 20 pF) ≈ 1.4 MHz (gm values from `results/char/op_typ.md`, classic; 15 pF load plus 5 pF pad). The output pole is below the unity-gain frequency, so stability at feedback factor 1 relies on the Rz zero. At ss, 1.62 V and 0 °C, gm6 is lower and M5 is out of saturation, which plausibly tips it over. These are rough numbers (the capacitances are from the layout sizes, not extracted) and B's hand analysis will redo them properly.
- **What changes:** a new check, `char/char_osc.py`, maps oscillation over the PVT grid in reset mode and in normal mode, for both model sets and both views. The transient tests wait for it, because a corner that oscillates during reset cannot be initialised by reset and its other transient results would mean nothing.
- **Also fixed:** the transient tests drove reset at 1.8 V at every supply. Reset is now driven at the supply level (a digital pin at VDD).
- **The transient map was replaced by an AC loop analysis.** Quiet transient runs cost up to 450 s each, so the full grid would have taken over 10 hours. `char/char_stab.py` breaks the loop at the OTA's inverting input and uses Middlebrook's double injection (two AC runs per condition, about 10 s).
  - Validated first on a test loop with loading on both sides of the break: it matched the exact return ratio at every frequency, while a single voltage injection was off by up to 20× at high frequency.
  - It agrees with the transient runs: tt 1.62 V 0 °C −1.8° (oscillated, 292 mVpp), tt 1.62 V 27 °C +2.3° (quiet), ss 1.62 V 0 °C −18° (oscillated, 636 mVpp). A fixed set of transient confirmations (`char/char_osc.py`, `osc.md`) is running.
- **Results (`results/char/stab.md`, both views, both model sets, all 75 PVT conditions):**
  - Normal operation: phase margin 87° everywhere, crossover 15–23 kHz. No concern.
  - During reset (OTA as a unity-gain buffer): typical 6.5° (classic) and 5.8° (continuous) on the schematic, 4.8° and 5.0° post-layout. No condition has more than 12°. At or below 0°: schematic 16 (classic) and 8 (continuous) of 75; post-layout 21 and 11 of 75. Worst −18° at ss 1.62 V 0 °C.
  - Post-layout with classic models, ss and fs oscillate during reset even at 1.8 V, at every temperature (fs −4° to −2°).
- **What this means:** the v1 OTA was compensated for the normal feedback factor (1/78), not for unity gain, and its reset puts it in unity gain. With 5° of margin at typical, reset release rings; at the weak corners reset cannot initialise the amplifier at all. It was not caught before because the earlier corner runs (`design/sim/corners.py`, `results/corners.json`) were AC and noise sweeps in normal operation at ±5 % supply, with no loop-stability check and no run in reset mode.
- **For B:** the OTA must be unity-gain stable with the pad load (it sees 15 pF behind 500 Ω), or reset must not close a unity-gain loop. Both options go into the B hand analysis, together with the plan to lower the second-stage current, which moves the output pole down and makes unity-gain stability harder.
- **Transient corners:** ss 1.62 V 0 °C is dropped from the transient tests (reset cannot initialise it there); sf 1.62 V 0 °C stays (+3° classic, +2° continuous, schematic).
- **Transient confirmation (`results/char/osc.md`):** all seven reset-mode conditions behave as the AC margin says. Margins of −18°, −16°, −7.5° and −1.8° oscillate (636, 596, 443 and 292 mVpp at 264–460 kHz); +2.3°, +3.4° and +6.5° are quiet (below 0.06 mVpp).
  - The first version of the check flagged normal mode at ss 1.62 V 0 °C as oscillating because it used the swing alone. A 3 ms rerun shows large-signal settling from the forced 0.45 V start instead: the output overshoots to about 1 V, settles by about 1.5 ms and then drifts at about 30 mV/ms, with one zero crossing in 2 ms. The rule now also needs a periodic signal (at least four upward zero crossings); that row is "no".
- **Transient run cost, again.** With gear and reltol = 1e-4, two typical 60 s artifact runs had not finished after 30 minutes (the same run took 7.9 minutes with the trapezoidal method), and a 60 s run with no artifact did not finish in 25 minutes even with the trapezoidal method. The cost comes from reltol = 1e-4 while the amplifier is linear: the slowly moving floating node forces tiny steps.
  - The recovery rows only need a few mV (thresholds 10 and 100 mV), so the 60 s no-reset artifact runs now use chgtol = 1e-18 with the default trapezoidal method and reltol (+2.2 / −1.3 mV after a 1 s power-up). Four 60 s control runs with no artifact (typical and sf 1.62 V 0 °C, both model sets) measure the drift that these options leave, and the table shows it.
  - THD, electrode offset, reset and the short with-reset artifact runs keep gear and reltol = 1e-4.
- **Recovery is now measured against a control run.** With the lighter options a 60 s run takes about 3 minutes, but the output drifts even with no artifact: +22.9 mV over 59 s at typical and +135.7 mV at sf 1.62 V 0 °C (classic, schematic). Part of this is physical (after power-up reset the output still settles toward VREF + leakage × R0 with τ = R0·C2, about 10 s at 27 °C and minutes at 0 °C) and part is numerical; the two cannot be separated cheaply.
  - So each artifact run is compared point by point with a control run that has the same settings and source breakpoints but a zero-height step. Recovery is the time until the difference is back within 100 mV and 10 mV and stays there. The control's own drift and the pre-step difference between the two runs are recorded and shown in the table.

## 5 Dec 2026 — the amplifier loses its DC bias when hot (continuous models, fs, 1.98 V, 70 °C)

- **Finding:** in a 60 s control run with no input, the output held within 2 mV for 5 s and then ran onto the bottom rail by about 25 s (0.430 V at 5 s, 0.363 V at 15 s, 0.149 V at 20 s, 0.016 V at 30 s). The same run with the tight solver options (gear, reltol 1e-4) gave the same values to the millivolt, so it is the circuit in these models, not the solver. The 5 s DC check (`dc` test) could not see it.
- **Node voltages during the runaway:** VREF stays at 0.433 V, but both amplifier inputs sink together (inn 0.426 → 0.294 → 0.089 → 0.001 V at 0.5, 5, 15 and 30 s; inp follows to 0.047 V). inp sinks even though its pseudo-resistor ties it to VREF with 0.38 V across it.
- **Mechanism (hand reasoning from the netlist, to be confirmed in B):** each pseudo-resistor is two series pairs of PMOS (W 0.42, L 1). In either direction one device of each pair is diode-connected and the other sits at VGS = 0, so the pseudo-resistor passes at most about that device's off-current. If the leakage from the input nodes to the substrate (the pseudo-resistor n-wells are tied to their sources; the reset switches' n+ drains sit on the input nodes) is larger, the input bias collapses. The continuous models at this corner give the larger leakage or the smaller off-current; the classic models at the same corner drifted only −0.5 mV.
- **Next:** `char/char_dchold.py` scans this over all corners and supplies at 50 °C and 70 °C, both model sets (60 s each). The 0–50 °C v1 specification depends on the 50 °C result.

## 5 Dec 2026 — the input bias drifts at every temperature; the hot-corner failure is the fast end of it (`char/char_dchold.py`)

- **The 60 s scan was the wrong test and was stopped** after 8 of 60 runs (log kept outside the repo). It answered "held or lost after 60 s", and two quiet runs at 1.62 V and 70 °C took over an hour each. The 8 finished rows agree with the operating points below (for example classic tt 1.8 V 70 °C: output −403 mV from VREF in both).
- **Pieces, measured one at a time (tt, continuous models; classic agrees for the junctions):**
  - One NMOS reset switch (W 0.42, L 0.15) with drain and source at V leaks to the substrate 2.2 fA at 0.45 V and 27 °C, 19 fA at 50 °C, 143 fA at 70 °C (two n+ junctions of 0.12 µm² each).
  - Each amplifier input carries four such junctions: the reset switch XSW1 or XSW2, and the three switches XS1–XS3 inside the pseudo-resistor, whose sources all sit on the input node. Each internal pseudo-resistor node carries one more.
  - The pseudo-resistor alone (one end at 0.45 V, the other lower by dV) delivers no current to the lower end at 27 °C until dV is about 0.3 V: −1.4 fA at 10 mV, −0.4 fA at 200 mV, +1.2 fA at 400 mV. Its own internal nodes leak through their switch junctions, and in each series pair the device that conducts in the reverse direction sits at VGS = 0; above that the current has to come through a forward-biased drain junction, which needs a few hundred mV.
  - With the classic models the isolated pseudo-resistor and the input sweep gave pA to µA "currents" at 0 and 27 °C, which is impossible here; the classic DC solutions of these floating nodes are not reliable (more below).
- **Hand calculation (teach first):** the input node sees about 12.1 pF (C1 11.95 pF to the source or ground, C2 0.15 pF). Net current out of the non-inverting input with it held near VREF (input swept, continuous, tt): 2.3 fA at 0 °C, 5.9 fA at 27 °C, 55 fA at 50 °C, 412 fA at 70 °C, and it crosses zero near 0.06 V at every temperature. So the input falls at 5.9 fA / 12.1 pF = 0.49 mV/s at 27 °C, about 4.5 mV/s at 50 °C and 34 mV/s at 70 °C, and stops about 0.38 V below VREF.
- **Simulation (30 min transients, no input, continuous, tt, schematic):** at 27 °C the inputs fall 0.44 mV/s between 60 and 120 s (the gap to 0.49 is the current falling as the node drops: 5.3 fA at 0.40 V gives 0.44 mV/s). They are 100 mV below VREF after 232 s, 300 mV after 859 s, and end at 0.058 V (385 mV below). 100 mV is reached after 585 s at 0 °C, 93 s at 37 °C, 25 s at 50 °C and 4 s at 70 °C. The DC operating point with the real pseudo-resistors gives the same end state to the millivolt (27 °C: inputs 0.0574 and 0.0579 V, output 0.4398 V, against 0.0578, 0.0583 and 0.4400 V after 30 min).
- **What it does to the amplifier:** both inputs fall together, so the OTA sees almost no differential signal. Where the OTA still works with its inputs at 0.02–0.06 V the output stays near VREF and the amplifier keeps working; the AC response around the drifted state at tt 27 °C is 37.77 dB with f_L 0.016 Hz, as designed. Where it does not, the output goes to the rail. The hot-corner failure found earlier (fs, 1.98 V, 70 °C, continuous) is this drift completing in seconds at a corner where the OTA cannot work at that input level.
- **Grid (DC operating point plus AC around it, 300 conditions, `dchold.md`):**
  - Continuous models, schematic and post-layout: works after the drift at every corner and supply from 0 to 50 °C (output within 16 mV of VREF, gain 37.8 dB); fails at 70 °C at ss and fs (6 of 15).
  - Classic models, post-layout: works at 0 and 27 °C everywhere; fails at ss 1.98 V 37 °C (output 106 mV from VREF), at ss at 50 °C (all three supplies) and at tt and ss at 70 °C.
  - f_L after the drift rises with temperature as before; at 50 °C it reaches 0.40 Hz (fs, classic, post-layout), at 70 °C 2.5 Hz.
- **The classic DC solver is wrong on the schematic at 0–37 °C.** There it returns inputs near 0.24 V with the output on the bottom rail at every corner, robustly (any nodeset, any gmin from 1e-15 to 1e-18). The circuit does not go there:
  - a 600 s transient (classic, tt, 1.8 V, 37 °C) ends with the inputs 391 mV below VREF and the output 6 mV from VREF, like the continuous run (383 mV, −4 mV);
  - a transient started from that DC solution leaves it: the output climbs from 0.016 V to 0.443 V in 60 s (tt, 27 °C), and the continuous solution moves 0.13 mV in the same test;
  - the same solver on the post-layout netlist, with the same devices, returns the drifted state at 27 °C.
  - So every operating point is now checked by a 60 s transient that starts from it (`char_dchold.py verify`), and solutions the circuit leaves are reported as such and left out of the worst cases.
- **What this means for v1:** the long-term DC state is not the designed one at any temperature; the designed state lasts minutes at 27 °C (100 mV of common-mode drift in about 4 minutes) and seconds at 70 °C. Every characterisation number so far (AC, noise, Monte Carlo, the short transients) describes the first minutes after reset. Where the amplifier still works after the drift, its gain and band barely change (tt: 37.7–37.8 dB), but not at the corners above. The reset pin restores the bias, so a periodic reset is an operating workaround for v1; that is a decision for the owner, not something I assume.
- **For B:** the input nodes must not carry more junction leakage than the bias element can resupply at a small voltage. Options for the hand analysis: no NMOS switches on the input nodes (reset through PMOS switches in the pseudo-resistor's own wells, or a different reset); a bias element that can source and sink current at small voltages (a gate-biased PMOS pseudo-resistor, or a DC servo loop that sets the input bias actively). Not modelled in either netlist: the n-well to substrate diodes of the pseudo-resistor wells (one well sits on each input node). They add leakage in silicon, so the real chip would drift at least as fast as this.
- **Check of the DC solutions (`char_dchold.py verify`, 60 s transient started from each solution, stable = every node moves less than 20 mV):**
  - Classic schematic, the railed solutions: 8 checked (tt at 1.62 V and 0, 27, 37 °C; tt 1.8 V 0 °C; ff 1.98 V 27 °C; ss 1.62 V 0 °C; ss 1.98 V 37 °C; sf 1.62 V 0 °C), all 8 left: the output moved 398–458 mV back toward VREF, or the inputs moved 146–442 mV. The other 33 railed classic schematic solutions have the same signature (inputs less than 300 mV below VREF, output more than 300 mV below it); no solution of any other netlist and model set has it. All 41 are left out of the tables and marked.
  - The classic post-layout failures that decide the 0–50 °C verdict are real states: ss 1.98 V 37 °C (output 106 mV from VREF) and ss at 50 °C for all three supplies (output on the rail), plus tt 1.8 V 70 °C, all moved less than 0.02 mV in 60 s. A fully checked grid would take about 4 hours of classic transients; that cost was not spent.
- **Verdict for the v1 range after the drift (worse of the two model sets):** works at every corner and supply from 0 to 27 °C wherever a valid settled state exists: continuous models on both netlists and classic models post-layout (on the classic schematic the DC solver gives no valid state at 0–27 °C; transients started from its solutions head back toward VREF, and the 600 s transient from power-up at tt 1.8 V 37 °C ends 6 mV from VREF). At 37 °C it fails at ss 1.98 V (classic, post-layout). At 50 °C it fails at ss for all three supplies (classic, both netlists). At 70 °C it fails at tt and ss (classic) and at ss and fs (continuous).

## 5 Dec 2026 — transient tests complete (108 of 108, `tran.json`)

- **Artifact with reset:** reset 5 ms after the step, held 10 ms. At every tested condition (typical on both netlists and both model sets; sf 1.62 V 0 °C, ff and fs 1.98 V 70 °C on the schematic) the output is within 10 mV of the no-artifact control at the moment reset is released, for ±20 and ±50 mV. So the artifact is cleared 15 ms after it starts, and the "0.0 ms" in table A means "already back at release". Without reset none of these recover within 59 s.
- **Reset release step:** 0.46 mV typical (schematic), 3.63 mV post-layout (continuous), 0.64 mV worst (classic, sf 1.62 V 0 °C). Drift over the 2 s after power-up reset: at most 3.3 mV.
- **THD at 70 °C:** 0.10 % at 1 mVpp (classic, fs 1.98 V), with or without a ±300 mV electrode offset. At 70 °C the inputs have already drifted by the time the tone is measured (100 mV in 4 s), so this is the drifted amplifier.
- None of the with-reset conditions is one where reset oscillates (ss 1.62 V 0 °C was left out for that reason); at the oscillating corners reset would not clear an artifact.

## 5 Dec 2026 — after the review of part A: v1 claims, offset label, public-repository cleanup

- **v1 temperature claims:** every "0–50 °C" claim now has the three v1 limitations next to it: `README.md` (table row and a limitations list), `design/README.md` (§1 and §5 items 6–8), `docs/info.md` and the paper draft (`paper/eeg_seizure_system.tex`, Discussion; the PDF was rebuilt and is now 7 pages).
- **Electrode offset:** the source of the ±300 mV is opened and recorded in DECISIONS.md (Kruse and Lee, Analog Devices, 2008); the table A preamble labels it as the ECG convention.
- **Backup before any history change:** a git bundle of every ref (all branches, the full history) was made outside the repository and is not pushed.
- **main and kappa-fix were left alone:** GitHub Actions runs (gds and docs) point at every commit on main from the first one that carries a co-author trailer onward, and at the kappa-fix commit, so by the owner's rule they keep their history. Six commits on main and seven on kappa-fix carry trailers. No tags, releases or pull requests exist.
- **analog-upgrade was rewritten** to drop the trailers from its own commits (the commit contents are unchanged; `git diff` of the trees before and after is empty apart from the new commit) and pushed with `--force-with-lease`.
- **Machine paths removed from tracked files:**
  - The netlists are regenerated with `design/xschem/export_netlists.py` (Xschem 3.4.4): only the `sch_path` comments and the testbench's `.lib` line change, to repository-relative and `$PDK_ROOT` paths. The stale `netlist/ota.spice` (an older Cc, used by no script) only had its path comment changed; it does not match the current OTA.
  - `summary.json` and `summary_combined.json` were regenerated (`run_all.py`): every number agrees with the committed files to 2.7e-10 relative, so the committed numbers are kept and only the library path changed. (The full run also rewrote `corners.json`; that file was restored, since the committed summaries come from a `--quick` run.)
  - `montecarlo.json` came from a trimmed copy of the continuous library on the development machine. Regenerated with the PDK's own library it agrees to 1.0e-5 relative, not exactly, so the committed numbers are kept and its library path is written home-relative (`~/pdk/mini_combined/...`), which is still where those numbers came from.
  - Scripts: `spice.py` and `layout/lay.py` default to home-relative paths; `run_all.py` and `tb_mc.py` record library paths as `$PDK_ROOT/...`.
- **Pre-push check:** `tools/check_public.py` (installed as the pre-push hook here; once per clone with `--install`). One allowed match, listed in `.public-check-exempt`: the paper's statement of the tools used in its preparation, kept for the publisher's policy until the owner decides (DECISIONS.md).

## 5 Dec 2026 — B hand analysis (`design/B_hand_analysis.md`; scripts in `design/sim/b/`)

- **Device data** (`results/b/devices.md`):
  - One minimum n+ diffusion leaks 0.65 fA at 27 °C and 71 fA at 70 °C (reverse 0.45 V).
  - The PDK's n-well/substrate diode exists only in the classic library; the continuous library has no model for it.
  - The models carry no gate current at any temperature.
  - A minimum NMOS switch in a p-well at VREF has 3.6–4.5 kΩ on-resistance at 1.62 V.
  - Several small-device bins give identical numbers in the two libraries (for example, NMOS 0.42/4 subthreshold current), so for those devices the two model sets do not bracket anything.
- **A measurement trap, fixed before any result was used:**
  - A junction measured with as = 0, ps = 0 gave 10 fA, flat over temperature. A zero source perimeter makes BSIM4's sidewall perimeter negative.
  - Junctions are now measured on a symmetric device and halved.
- **Prototype 1 of the f_L element** (simple mirrors, replica in moderate inversion):
  - f_L moved only 1.2–1.8× over 0–70 °C at one corner. The PTAT offset tracks.
  - But a ±10 % supply moved it 2.2×: the offset current moved 5 %, and the exponent (about 16) amplifies it.
  - A wiring error (drain 0.2 V below VREF, not above) first gave 1000× the current. It was found by checking the element alone with ideal sources.
- **Prototype 2** (ideal mirrors, replica in weak inversion, exponent about 8): 0.072–0.312 Hz (classic) and 0.082–0.173 Hz (continuous) over all PVT.
  - The Monte Carlo spread (σ(ln f_L) 0.40 / 0.29) is almost all the bias generator.
  - With fixed bias currents it falls to 0.086 / 0.079. The beta multiplier's ΔVGS mismatch moves the offset current, and the exponent amplifies it.
- **Prototype 3** (complementary): at ff and fs and 70 °C the low-threshold PMOS replica would need its gate above its source. Its drain, tied to the gate, then forward-biases into the n-well and the bias stops tracking (up to 0.57 Hz).
  - **Prototype 3b** holds the replica's drain 0.4 V below its gate and fixes it: 0.086–0.230 Hz (classic) and 0.079–0.147 Hz (continuous) over all PVT. This is the smallest spread of all prototypes.
- **Not yet results:**
  - The best-window estimate (0.058–0.259 Hz, classic) assumes 16× bias-device area and a cascoded bias. The schematic has to prove both.
  - Every prototype uses ideal current mirrors and an ideal level shift.

## 5 Dec 2026 — paper source moved out of the public repository

- `paper/` is removed from this repository going forward (its history stays; no rewrite), and `.public-check-exempt` with it, so the pre-push check has no exception.
- The paper's own history was split out with `git subtree split` into a separate repository (`main`), and the unmerged kappa correction of the old `kappa-fix` branch came along as a branch of that repository. It is to be pushed to a new private repository.

## 5 Dec 2026 — B quick floorplan (`design/results/b/floorplan.md`, script `design/sim/b/b_floorplan.py`)

- **B fits in v1's tile with no cut.** v1 put no devices under its four MIM capacitors. With v1's bias, pseudo-resistors and switches removed, 24,545 µm² of the 36,347 µm² tile has no front-end layer within 1 µm (OTA interior, power stripes, routing channel and pin row excluded); 7,385 µm² of it is under C1′, whose bottom plate is vss.
- **The hand analysis underestimated B's area by 2.5×** (net +11,610 µm², not +4,681):
  - Layout density measured on v1's OTA is 2.23 µm² of footprint per µm² of gate; the hand analysis assumed 1.5.
  - The hand count left out M11 and M12 at 16×, the offset-current source and sink at 16×, cascodes, the replica current dividers and loop amplifiers, the PMOS level shift, dummies, and R_S joining R_N and R_P.
  - Its removed area (1,599 µm²) came from `.mag` bounding boxes, which include each cell's DRC halo; the GDS gives 252 µm² for the pseudo-resistors and switches.
- **Rules read from the PDK, not quoted from memory:** deep n-well to n-well 4.5 µm, deep n-well to deep n-well 6.3 µm (magic tech file); no via2 within 0.1 µm of the MIM layer (capm.8), so routes under a MIM use li1, met1 and met2. Neither DRC deck has a MIM rule involving a front-end layer.
- **Reset-line coupling, worked out for the layout phase:** each femtofarad from rst to inn gives 11.7 mV at the output at 1.8 V (1.8 V × 1 fF / C2), whatever the edge speed. This is the likely cause of part A's 0.46 mV (schematic) to 3.63 mV (post-layout) release step.
- **Still to confirm:** Tiny Tapeout's analog specification forbids only metal 5 and says nothing about deep n-well; the precheck on a deep-n-well tile is a layout-phase check.

## 5 Dec 2026 — B schematic, work in progress (bias, f_L element, OTA core; no result here is final)

Scripts: `design/sim/b/b_bias.py` (bias and f_L element bias), `b_design.py` (OTA, core, reset driver, 40 Hz stage, buffer), `b_fl_real.py`, `b_fl_mismatch.py`, `b_core_check.py`, `b_char.py`. Only `replica_headroom.md` is a committed result; the PVT and Monte Carlo tables are being regenerated for the current netlist and are not quoted here as results.

- **Prototype 3b cannot be built as drawn.** It held the low-threshold PMOS replica's drain 0.4 V below its gate with an ideal source. With the gate at VREF − VSG and VREF = 0.45 V, that drain is below ground at most corners. Found by arithmetic, then confirmed with `replica_headroom.md`.
- **A diode-connected low-threshold PMOS replica is not an alternative:** at 1 nA its |VGS| falls to 0.005 V (70 °C, fast corner), far below the 4 UT a saturated diode connection needs. A standard-threshold PMOS replica can be diode-connected, but in a first PVT run its element current rose about tenfold at the fast PMOS corners at 0 °C in the classic models (its subthreshold slope bends between the element's and the replica's current densities).
- **Topology now in `b_bias.py`:** PMOS replica source-shifted (its source sits I_s·R_P above VREF, shared gate with the elements), drain held at VREF by a 5-transistor OTA; NMOS replica in a level-shifted diode loop (a source follower supplies the current of R_N); 16× bias devices, wide-swing cascodes; VREF raised to about 0.59 V by a resistor in series with v1's diode.
- **Three faults found on the way, each by a number that did not fit:**
  - v1's start-up chain left the start-up node at 0.55–0.69 V at ff/fs, 1.98 V, 0 °C and changed the unit current by up to 45 %. The chain is now fourteen devices.
  - A 0.6 µm wide copy device did not track the 16 µm reference: 4 nA instead of 1 nA at ff, 0 °C. Copies are now at least 4 µm wide.
  - The continuous library's ss corner has an invalid model bin for a PMOS of W = 0.42, L = 20 µm (Pclm negative): the simulator aborts. Such devices are drawn as two in series.
- **The hand analysis was wrong about reset stability.** It assumed the OTA drives 0.6 pF during reset. With the reset switch closed, C1 (11.95 pF) hangs on the OTA output through the switch, as in v1. First simulations of a hard-switch reset gave phase margins near 0°. A resistive ("soft") reset of some tens of MΩ keeps the loop at its normal-mode crossover and gave 45–70° in a first study with an ideal resistor; a replica-biased NMOS reset element is drawn in `b_design.py` and is not yet verified.
- **The degenerated load mirror of the hand analysis did not leave the input pair enough headroom** with v1's 7/60 mirror (the first-stage output sat 0.05 V below the tail). The mirror is now a low-threshold NMOS of the same gate area and W/L 4.2.
- **Open:** a first Monte Carlo of the real bias gave σ(ln f_L) of about 0.25, more than the hand estimate, so the window including 3σ is not yet met; `b_fl_mismatch.py` is running to find which devices dominate (R_S alone has σ = 1.5 % in the PDK model).

## 5 Dec 2026 — B schematic: which devices set the f_L spread (`design/results/b/fl_mismatch.md`, classic, 60 samples)

- **The bias generator still dominates.** With the 16× devices the unit current spreads by 3.45 % (1σ) and σ(ln f_L) is 0.241. Four times more bias-device area gives 2.34 % and 0.181.
- **R_S is not the cause:** drawing it 16× or 64× larger moves σ(ln f_L) only from 0.241 to 0.224.
- **The 4 × 4-unit element variant is not a clean test** (σ rose to 0.352 and the median fell to 0.088 Hz): a series stack does not behave as one unit at these currents. It needs a different experiment before any conclusion about the elements.
- **Consequence:** the window including 3σ needs more than 16× bias area, or a bias whose unit current depends less on threshold mismatch. Not yet decided; the owner will be told with numbers.
