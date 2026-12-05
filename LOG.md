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
