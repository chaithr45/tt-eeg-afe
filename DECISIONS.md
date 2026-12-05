# DECISIONS

One line of context, the choice, the reason. Newest at the bottom of each section.

## Toolchain (4 Dec 2026)

- **PDK:** open_pdks SKY130 `0fe599b2afb6708d281543108caf8310912f54af`, installed from the volare release files. The repository did not record which PDK produced the committed results.
  - The typical schematic results reproduce exactly with this version: `summary.json`, all fields identical to 11 digits.
- **Magic:** 8.3.710, built from source. Ubuntu's Magic 8.3.105 cannot read this PDK's tech file.
- **ngspice:** 42.
- **netgen:** netgen-lvs from Ubuntu.
- **Re-extraction result:** extracting the committed layout with these tools gives slightly different post-layout numbers from the committed `postlayout.json`, which came from an unrecorded Magic version. Classic models, tt, 27 °C:

  | | Committed | Re-extracted |
  |---|---|---|
  | Gain | 37.756 dB | 37.751 dB |
  | Noise | 2.952 µVrms | 2.925 µVrms |
  | PSRR at 50 Hz | 85.6 dB | 83.4 dB |

  All new post-layout numbers use the re-extraction with the tools above.

## Characterisation A of the existing amplifier (branch analog-upgrade)

- **Pseudo-resistors:**
  - **AC and noise:** each pseudo-resistor is linearised at R0 measured for that model set, corner and temperature (`char/pr_r0.py`). The old fixed 1.3e13 Ω is not used: R0 runs from about 1e14 Ω at 0 °C to about 8e11 Ω at 70 °C, so the fixed value hid most of the high-pass corner and low-frequency noise variation.
  - **Operating point:** each linear pseudo-resistor gets a parallel 1e12 Ω branch in series with a 1e19 H inductor, which is a short at DC and open at every analysis frequency. This lets the operating point converge with R0 up to 1e15 Ω, adds no AC load and no noise, and is checked by f_L matching 1/(2π R0 C2).
- **Corners:**
  - **AC sweep:** 5 process corners, 1.62 / 1.8 / 1.98 V (±10 %), and 0 / 27 / 37 / 50 / 70 °C, for the schematic and the extracted layout, with both model sets.
  - **Transient tests:** the typical point for both views, plus three corners for the schematic only: sf/1.62 V/0 °C, ff/1.98 V/70 °C and fs/1.98 V/70 °C. Transient runs cost minutes each, and these corners bound the pseudo-resistor and supply extremes.
    - ss/1.62 V/0 °C was in the first plan and is left out: the amplifier oscillates there while reset is high (phase margin −18° classic, −8° continuous), so reset cannot initialise it and every transient result would describe the oscillation (LOG, 5 Dec). The oscillation itself is reported.
- **Noise and NEF bands:**
  - Noise is integrated over 0.5–100 Hz and over 0.5–35 Hz.
  - NEF and PEF are given over the amplifier's full −3 dB band, the convention of Harrison and Charles, and over 0.5–100 Hz. Both use the total supply current, bias included.
- **Monte Carlo:**
  - **Samples:** 200 per kind, model set and view, at tt/1.8 V/27 °C.
  - **MIM capacitors:** PDK models, so the C1/C2 ratio mismatch is included.
  - **Pseudo-resistors:** each one's R0 is measured in the same run on a MOS copy carrying that die's variation, then set with `alter`.
  - **Two kinds:**
    - "die" (process and mismatch; one channel per chip, as on Tiny Tapeout);
    - "within" (mismatch only; two channels on one chip).
  - **Classic models:** "die" cannot run (see LOG), so only "within" runs for them.
- **CMRR:** after digital re-referencing of two single-ended channels, CMRR = |(A1 + A2)/2| / |A1 − A2|, at 50 Hz and at 0.5 Hz.
- **Output DC offset:** taken with the reset switches closed, where the operating point is unique. It equals the OTA input offset, since the closed-loop DC gain is 1.
- **Monte Carlo summaries:** mean ± 3σ where the spread is close to Gaussian; median and minimum for CMRR in dB, which is far from Gaussian. For "within" samples the supply current is the sum of two cores, so the per-channel spread is σ(sum)/√2.
- **f_L in the PVT table:** 1/(2π R0 C2) from the measured R0, because at 0 °C the corner falls below the AC sweep's lowest frequency. The Monte Carlo f_L is read from the AC response (interpolated), since there R0 changes with every sample.
- **Noise breakdown:** ngspice's per-generator output noise (needs the pts_per_summary argument), grouped by block, referred to the input with the analysis' own gain, integrated over the band. The sum of generators matches the total to better than 1e-12. Schematic only (post-layout noise is within 1 %).
- **Operating point table:** ngspice device operating-point values at tt/1.8 V/27 °C, both model sets, schematic.
- **Electrode DC offset test:** ±300 mV, present from power-up (approved and labelled in the review of part A, below).
- **Transient solver settings (5 Dec):** ngspice's default charge tolerance leaves tens of mV of error on the floating amplifier input (LOG). Two settings, both with gmin = 1e-15 and abstol = 1e-15:
  - THD, electrode offset, reset and the short with-reset artifact runs: chgtol = 1e-18, reltol = 1e-4, gear integration (±0.6 mV after a 1 s power-up against a 5 µs reference).
  - The 60 s no-reset artifact runs: chgtol = 1e-18 with the default trapezoidal method and reltol (+2.2 / −1.3 mV). With gear and reltol = 1e-4 a quiet 60 s run did not finish in 25 minutes.
- **Artifact recovery:** measured against a control run with the same settings and source breakpoints but a zero-height step, so the drift that is there without an artifact is not counted as non-recovery. Recovered = the difference back within 100 mV and within 10 mV at the output (1.3 and 0.13 mV at the electrode) and staying there. The control's own drift is reported next to it.
- **THD bound:** THD is fitted with a quadratic drift term. The interharmonic floor (15, 25, 35, 45 Hz) measures what the numerics leave; a THD within 3× that floor is reported as an upper bound, "< 3 × floor".
- **Loop stability:** Middlebrook's double injection at the OTA's inverting input, two AC runs per condition, pseudo-resistors linearised at R0, in normal operation and with reset high. Checked first on a test loop against the exact return ratio, and in the time domain at seven conditions (`osc.md`). Phase margin is read at the last unity-gain crossing.
- **DC bias after the inputs drift (5 Dec):** the DC operating point with the real (nonlinear) pseudo-resistors is where the circuit goes when left alone with no input. AC around that operating point gives the gain and band the amplifier has then. Long transients (no input, up to 30 minutes, step limit 0.5 s) check that it really goes there and give the time scale. A first scan with 60 s runs was stopped (LOG): 60 s cannot show a drift that takes about 20 minutes at 27 °C.

## Review of part A (owner, 5 Dec 2026)

- **v1 sign-off:** small-signal specifications over 0–50 °C, with three v1 limitations that B fixes, stated next to every temperature claim (READMEs, docs and the paper draft):
  1. reset can oscillate (phase margin during reset about 5° at typical, at or below 0° at cold, low-supply corners);
  2. the input bias drifts about 0.38 V below VREF (minutes at 27 °C, seconds at 70 °C); after the drift the amplifier fails at ss from 37–50 °C (classic models);
  3. without reset, an artifact of ±20 or ±50 mV is not recovered within 59 s.
- **Electrode offset test:** ±300 mV, labelled "ECG convention (Kruse and Lee, 2008), stricter than EEG needs". The EEG value in IEC 80601-2-26 (clause 201.12.1.103) replaces it if the owner obtains the standard.
  - Source (opened): J. Kruse and S. Lee, "Biopotential Electrode Sensors in ECG/EEG/EMG Systems", Analog Devices technical article, April 2008, https://www.analog.com/en/resources/technical-articles/biopotential-electrode-sensors-ecg-eeg-emg.html: the ECG signal rides "on a dc offset of up to 300 mV"; it gives about 220 mV as the Ag/AgCl half-cell potential and cites no standard.
- **Budgets for B:**
  - power at most 28 µW per channel (v1), aim 20 µW;
  - area: v1's tile, 161 × 226 µm; where the bias element, the 40 Hz pole or a larger C2 do not fit, report the area each needs and the owner decides;
  - f_L between 0.05 and 0.3 Hz over 0–70 °C, all corners and Monte Carlo 3σ (the detector's 0.5 Hz band edge loses at most about 1.3 dB); if the hand analysis shows it cannot be met, report the best achievable window before any layout;
  - phase margin at least 45° in every mode, reset included, at every PVT condition, post-layout;
  - input bias: with leakage included, both inputs' DC point within 20 mV of VREF at every corner from 0 to 70 °C, confirmed by one long transient at the worst corner; the hand analysis includes an n-well leakage estimate, since the netlists lack it;
  - artifacts: with reset, a ±50 mV artifact cleared within 15 ms and the step at reset release under 5 mV post-layout at every corner; without reset, the expected recovery time follows from the new f_L and is given in the hand analysis;
  - CMRR: at most one 4× step in C2 area, and only if it fits; the rest is reported as a limitation.
- **Chopper stretch goal:** cut first; confirmed by 1 January.
- **Part D additions:** the CV bullets and the one-pager get noise about 2.9 µVrms, PSRR about 83 dB and the v1 limitations.
- **Public repository:** no trace of the assistant (no co-author trailers, no session links, no home-directory paths); `tools/check_public.py` runs before every push (install once per clone with `python3 tools/check_public.py --install`). Notes about the assistant live only in a private repository.
  - The paper source, which keeps its statement of the tools used in its preparation (the publisher's policy asks for it in the article), was first an allowed exception; on 5 Dec the owner moved it to a private repository, and no exception remains.
  - main and kappa-fix keep their history: GitHub Actions runs point at every commit there that would need rewriting, so they were left alone (owner's rule). Their old commit messages still carry trailers.

## Reporting

- **Worse of the two model sets:** every headline number is the worse of classic and continuous, and the set is named.
- **Two worst-corner columns:** 0–50 °C, the v1 specification, and 0–70 °C.

## Part B, hand analysis (5 Dec 2026; proposals awaiting the owner's review)

- **Method:** hand calculations in `design/sim/b/b_hand.py`, from simulated device data (`b_devices.py`) and element prototypes (`b_fl_element.py`).
  - Element f_L = I_F/(UT·2π·C2), from a DC run with the element saturated (its source current is I_F).
  - Monte Carlo: mismatch only ('tt_mm'), 200 samples per model set.
  - A run with fixed bias currents splits the spread between the bias generator and the element.
- **Architecture (approved by the owner, 5 Dec):**
  - Every diffusion on the input nodes in a well tied to VREF: NMOS in a deep-n-well p-well, PMOS in an n-well.
  - Complementary feedback element (NMOS + low-threshold PMOS), each a scaled copy of a replica at 1 nA, gate offset by I_unit·R. The PMOS replica's drain is held below its gate.
  - The OTA drives only internal nodes; a unity-gain buffer drives the pad.
  - A 40 Hz Gm-C pole biased from the PTAT unit current.
  - Reset through minimum NMOS switches in the VREF p-well, with a shielded rst line.
- **Why complementary rather than one NMOS:** a one-sided element rectifies signals. The output baseline moves by UT·ln I0(A/UT), 60 mV for a 100 mV output amplitude. It also recovers one artifact polarity in milliseconds and the other in about 90 s.

## Review of the B hand analysis (owner, 5 Dec 2026)

- **Bias devices for the f_L offset current:** 16× area (about 1 600 µm²) approved. The f_L target is 0.05–0.3 Hz including Monte Carlo 3σ; the larger devices are what make it reachable. The bias area is never cut.
- **CMRR:** keep C2. Report about 50 dB (classic models, after re-referencing) as a v2 limitation, with the 4× C2 trade-off in one sentence (4× C2 gains 6 dB but, with C1 kept to fit the tile, drops the gain from 78.8 to 20.4).
- **If the floorplan does not fit, cut in this order:** (1) move the 40 Hz filter capacitor over the OTA with a grounded metal shield between them; (2) a smaller C1′, only after its noise cost is shown in numbers to the owner; never the bias area.
- **Paper source:** moved to a new private repository with its disclosure intact; removed from the public repository going forward (no history rewrite); the pre-push check's exception is removed. When the paper is on arXiv, the public README links to it.
- **main and kappa-fix:** left as they are.
- **Order of work:** quick floorplan with estimated block areas first, then the B schematic and full simulation against the part A table, then layout. If anything cannot be finished by 15 January, the owner is told by 1 January what will be cut.

## Part B floorplan (5 Dec 2026; `design/results/b/floorplan.md`)

- **No cut is needed.** The approved cut order (Gm-C capacitor over the OTA, then a smaller C1′) is not used; C1′ and the bias area are unchanged.
- **Devices go under the MIM arrays**, which v1 left empty:
  - the bias matched group (16× beta multiplier, offset-current source and sink at 16×, R_S, R_N, R_P) under C1′, whose bottom plate is vss;
  - the f_L NMOS pocket (deep n-well, p-well at VREF) and the PMOS well at VREF, and the replica support, under C1, whose bottom plate is the input electrode ua0 and whose top plate (inn) the plate shields;
  - the 40 Hz transconductor under its own capacitor (bottom plate to ground), in the free top-right corner.
- **The bias matched group costs about 4,600 µm²** in layout (devices 3,915 µm² at the measured density, resistors 688 µm²), not the 1,600 µm² of the hand estimate. The owner's decision (16× area, never cut) is kept; it fits.
- **The resistors R_N, R_P sit with R_S** in the matched group, because f_L depends on R_N/R_S and R_P/R_S.
- **The reset line keeps away from inn** (route in floorplan.md): coupling, not edge speed, sets the release step.
