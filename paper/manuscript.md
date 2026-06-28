# Choosing meter readings to finish what a breadboard photograph starts

*Draft, not peer reviewed. All results are from simulation. No photograph of a physical board and
no physical measurement was used.*

## Abstract
Reconstructing a netlist from a breadboard photograph leaves ambiguities: which of two adjacent
holes a lead enters, which two ends belong to one wire, what a resistor's bands say. CircuitSight
represents these as a probability distribution over candidate circuits and asks the user for the
continuity or resistance reading with the highest expected information about the *netlist*. On
rendered boards with detector output, this reached its stopping point in 1.5 to 3.2 readings,
against 3.6 to 6.7 for randomly chosen informative probes. It could not repair boards where vision
had missed a part: on circuit topologies absent from training, exact-netlist accuracy rose only
from 48% to 61%, while the system reported 95% confidence on 95% of boards. The selection method
is an application of known techniques.

## 1. Question
At equal numbers of physical measurements, does netlist-level information-gain selection recover
the correct netlist more often than simpler rules, and does it need fewer readings?

## 2. Related work
Choosing the next probe by expected entropy reduction was described for circuit diagnosis by de
Kleer and Williams (1987). Test sequencing and test-point selection for circuits have been studied
since (Pattipati and Alexandridis 1990; Starzyk et al. 2004). Optimal decision trees are
NP-complete (Hyafil and Rivest 1976), and also hard to approximate (Chakaravarthy et al. 2011). With noisy tests, greedy information gain can perform badly,
and EC² targets equivalence classes instead (Golovin, Krause and Ray 2010). Connectivity recovery
from continuity-style queries appears in wiring diagnosis (Shi and West 1999). Instrumented
breadboards sense circuits electrically (Wu et al. 2017; Drew et al. 2016). The search behind this
section was not systematic; see [the literature review](../docs/literature_review.md). We make no
claim of novelty.

## 3. Method
A keypoint detector and crop classifier, trained only on renders, produce per-lead hole
probabilities, value probabilities and possible wire swaps. The 2000 most probable joint
assignments are grouped into netlist equivalence classes. For each, effective resistance between
probe points is computed from the resistor network; capacitors and LEDs read open. Each reading
updates the posterior by Bayes' rule, allowing a 1% chance of a wrong reading. The next probe
maximises mutual information between reading and netlist class, one step ahead. Connections are
reported as verified only if meter readings establish them. Details are in
[methodology.md](../docs/methodology.md).

## 4. Experiments
Six test conditions of 100 rendered boards, plus controlled ambiguity on 200 boards per condition
with no detector. Policies share candidates, probes, meter and stopping rule (95% on one netlist,
no probe worth 0.02 bits, or 30 readings). Baselines are hypothesis-level information gain, EC², an
even-split rule, lowest confidence first, and a uniformly random *informative* probe. Intervals are
95% bootstrap over boards. Full tables are in [results.md](../docs/results.md).

## 5. Results
### 5.1 Vision alone
Exact-netlist accuracy from one photo ranged from 99% (lighting) and 93% (standard) to 72 to 75%
(angle, occlusion, ambiguous) and 48% (unfamiliar). Three views raised all but unfamiliar to at
least 92%.

### 5.2 Verification on detector output
| Split | Truth among candidates | Exact, 0 readings | Exact, at stop | Info gain | EC² | Random | Lowest conf. |
|---|---|---|---|---|---|---|---|
| standard | 98% | 93% | 97% | 1.5 | 1.5 | 3.6 | 3.8 |
| ambiguous | 100% | 72% | 98% | 2.4 | 2.4 | 5.7 | 5.9 |
| occlusion | 82% | 75% | 81% | 2.3 | 2.3 | 4.8 | 4.7 |
| unfamiliar | 61% | 48% | 61% | 3.2 | 3.2 | 6.7 | 6.6 |

The last four columns are mean readings. Netlist information gain, EC², hypothesis information gain
and even split are close to indistinguishable here.

### 5.3 Controlled ambiguity
| Uncertainty | Info gain | EC² | Info gain (hypothesis) | Even split | Lowest conf. | Random |
|---|---|---|---|---|---|---|
| 2 leads | 2.4 | 2.6 | 3.0 | 3.2 | 3.9 | 3.8 |
| 4 leads | 3.6 | 4.1 | 4.9 | 5.2 | 7.3 | 6.7 |
| 6 leads and a wire swap | 5.3 | 6.3 | 7.3 | 7.9 | 14.6 | 10.7 |

Targeting netlist classes matters more as ambiguity grows. Lowest confidence first was worse than
random in the hardest condition. On 600 small noise-free instances, the exact optimum needed 2.30
expected readings and greedy 2.34 (worst ratio 1.31).

## 6. Where it fails
**Missing hypotheses.** Verification only chooses among candidates. In 39 unfamiliar and 18
occlusion boards the truth was absent, usually with a part missed or spurious (36 and 17). Readings
rarely contradicted every candidate (inconsistency flag: 4% and 3%), and the low-coverage warning
rarely appeared (1 and 3 boards). The posterior therefore concentrated confidently on a wrong
circuit. An explicit "none of these" hypothesis is the clearest missing piece.

**A detector gap.** Capacitors spanning 13 or more columns were matched in 1 of 37 cases in the
unfamiliar split. No training topology places a capacitor across that distance.

**Miscalibration.** When stated probabilities did not match reality, information gain still stopped
soonest (2.6, 4.0 and 5.6 readings) but ended with lower accuracy than random probing: 91.5%, 89%
and 82.5% against 98%, 96% and 83.5% after 30 readings. Fast convergence on wrong priors is a risk
of the method.

**Candidate truncation.** With 400 candidates instead of 2000 in the hardest condition, the truth
was among them in 87% of boards, and information gain was right on 83.5% while declaring 95%
confidence on 98.5%.

## 7. Limitations
Training and test images come from one renderer, so real-photo accuracy is unknown. The meter
simulator shares the inference model's assumptions. Lead errors are treated as independent. One
`ambiguous` test board was inspected and led to design changes. Only resistors, LEDs, ceramic
capacitors and wires are recognised.

## 8. Conclusion
In simulation, and when the true circuit is among the candidates, choosing readings by netlist
information needs substantially fewer of them than random or least-confident-first probing. Its
confidence is only as good as the candidate set and the vision probabilities. The next steps are
annotated photographs of real boards, physical readings, a "none of these" hypothesis, and training
data with a wider range of part geometry.

## References
- V. T. Chakaravarthy et al. Decision trees for entity identification. ACM Trans. Algorithms 7(2), 2011.
- J. de Kleer, B. C. Williams. Diagnosing multiple faults. Artificial Intelligence 32(1), 1987.
- D. Drew et al. The Toastboard. UIST 2016.
- D. Golovin, A. Krause, D. Ray. Near-optimal Bayesian active learning with noisy observations. arXiv:1010.3091, 2010.
- L. Hyafil, R. L. Rivest. Constructing optimal binary decision trees is NP-complete. Inf. Process. Lett. 5(1), 1976.
- K. R. Pattipati, M. G. Alexandridis. Application of heuristic search and information theory to sequential fault diagnosis. IEEE Trans. SMC 20(4), 1990.
- W. Shi, D. B. West. Diagnosis of wiring networks. SIAM J. Comput. 28(5), 1999.
- J. A. Starzyk et al. Entropy-based optimum test points selection for analog fault dictionary techniques. IEEE Trans. Instrum. Meas. 53(3), 2004.
- T.-Y. Wu et al. CircuitSense. UIST 2017.
