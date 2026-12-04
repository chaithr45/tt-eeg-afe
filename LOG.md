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
