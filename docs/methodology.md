# Methodology

## Question
At an equal number of physical measurements, does choosing probes by information about the
*netlist* recover the correct netlist more often than simpler rules, and does it need fewer
measurements to become confident?

"Active verification beats no verification" is not treated as a finding: adding correct readings
should help under almost any rule. The comparison of interest is between rules.

## Pipeline
1. **Rectification.** Otsu threshold and convex hull give the board quadrilateral. Rail stripe
   colours fix the 180° orientation. A second homography is fitted to the detected hole lattice.
2. **Detection.** A small fully convolutional network on the 1024×320 top view predicts lead
   heatmaps (resistor, LED, capacitor, wire), part centres, sub-cell offsets and vectors from a
   centre to its two leads. A crop classifier reads resistor band digits and reading direction, and LED orientation. A
   2% probability of a misread is spread over the classifier's five likeliest E12 values.
3. **Wire pairing.** Ends are matched by geodesic path length through a colour mask. Colour mismatch
   between the two ends, and a jumper joining opposite rails, are penalised. Matches with close
   alternatives become explicit "wires swapped" variables, with at least 1% probability.
4. **Lead uncertainty.** P(hole) ∝ exp(−d²/2σ²) over nearby holes, mixed with a small outlier
   probability over the six nearest holes (re-applied after multi-view fusion). σ per part kind,
   the outlier rate and the classifier temperature are fitted on the `calibration` split only,
   which mixes standard, lighting, angle, occlusion and ambiguous conditions (200 boards).
5. **Candidates.** Best-first enumeration of the K=2000 most probable joint assignments of holes,
   values, polarity and wire swaps. Hard constraint: one lead per hole. A supply short or a part
   with both leads on one net is down-weighted (×0.1, ×0.2), never removed. The fraction of probability mass enumerated ("coverage") is reported, and the UI
   warns below 95%. Coverage says nothing about parts vision missed or placed far from their holes.
6. **Netlist classes.** Candidates are grouped by a Weisfeiler–Lehman hash of the part–net graph
   with wires absorbed. (The hash is used for speed; evaluation uses exact graph isomorphism.)
7. **Measurement model.** For each candidate, effective resistance between every pair of probe
   points from the resistor-network Laplacian. Capacitors and diodes read open; continuity beeps
   below 30 Ω.
8. **Update.** Bayes rule with a 1% chance that any reading is wrong. A reading no candidate
   predicts raises an "inconsistent" flag.

## Selection rules compared
All rules see the same candidates, the same probe set and the same simulated meter, and share the
same stopping rule (top netlist ≥ 95%, or no probe worth ≥ 0.02 bits, or 30 readings).

| Name | Rule |
|---|---|
| `eig` | maximise mutual information between the reading and the netlist class (greedy, one step) |
| `ec2` | equivalence-class edge cutting (Golovin, Krause & Ray 2010), applied with soft noisy likelihoods |
| `eig_hypothesis` | mutual information with the exact candidate |
| `split` | maximise posterior mass outside the likeliest reading |
| `lowest_confidence` | probe the least certain lead against its likeliest strip (or measure an uncertain resistor) |
| `random` | uniform among probes with non-trivial information gain: a deliberately strong "random" |

None of these finds a provably *minimum* measurement set; optimal decision trees are NP-hard.
On small instances the exact optimum is computed by dynamic programming to size the greedy gap.

## Provenance
- **verified**: joined by a chain of measured low-resistance readings. It proves a low-resistance
  path, not which physical conductor provides it, and a meter can be wrong.
- **verified apart**: a reading showed no low-resistance path between the two points.
- **observed**: probability ≥ 0.9 and both leads seen with high confidence in one strip.
- **inferred**: probability ≥ 0.9 through wires, topology or elimination.
- **unresolved**: otherwise plausible but uncertain.

Seeing a wire end to end never makes a connection verified; only a meter reading does.

A netlist reaching 99% probability is *resolved*, not *verified*.

## Experiments
- **Vision**: each split, one and three views.
- **Verification on detector output**: one view; the meter is simulated from the true circuit, with
  on-screen leads matched to real holes by their position in the photo.
- **Controlled ambiguity**: no detector. 2 or 4 uncertain leads, or 6 plus a possible wire swap,
  with the truth drawn from the stated probabilities. Ablations: priors that do not match the
  truth, and K=400.
- **Failure analysis** (`scripts/failure_analysis.py`): why the truth is absent from candidates.

## Metrics
- Parts matched by kind and mean lead distance ≤ 1.5 pitches → precision and recall.
- Lead localisation: fraction in the correct hole; mean distance in pitches.
- Connections: pairs of part leads (and supply terminals) on a common net → precision and recall.
- Exact netlist: graph isomorphism including values; "topology" ignores values. Capacitor values
  are removed from the ground truth, since neither the photo nor an ohmmeter can recover them.
- Calibration: 10-bin expected calibration error for lead holes and for the top netlist.
- Intervals: 95% percentile bootstrap over boards.

## Benchmark
Rendered on demand from `(split, index)`; `bench.dataset` writes images and JSON ground truth.
Splits: `standard`, `lighting`, `angle`, `occlusion`, `unfamiliar` (topologies absent from
training), `ambiguous` (stronger parallax and blur), `calibration` (fitting only). Each case has
three views of one scene.

## Threats to validity
- The renderer, the detector's training data and the test data share one generator. Accuracy on
  real photographs is unknown and probably much worse.
- The meter simulator and the inference model share the same physical assumptions. Real contact
  faults, probing the wrong hole, tolerance stacking and diode behaviour are only covered by the
  flat 1% error rate.
- Lead errors are modelled as independent although occlusion and parallax correlate them.
- Capacitor values cannot be read or measured here, so they are left unknown.
- **One test board informed the design.** After inspecting a wrong result on `ambiguous` board 5,
  wire pairing, colour sampling, fusion and probability floors were changed. The `ambiguous` and
  related numbers are therefore not a fully held-out test.
- A 95% stop is not a 95% chance of being right. Netlist calibration error reaches 0.31 on
  `unfamiliar`, and board 5 above was still wrong at 96.6% after the fix (correct at a 99.9% target).
- The long-span capacitors in `unfamiliar` (`pi_filter`) are physically implausible for ceramic
  parts, so that split partly measures a quirk of the layout generator.
- Selection is greedy. At one reading, information gain is not always best (4 ambiguous leads:
  random 12.0% exact, information gain 11.0%).
