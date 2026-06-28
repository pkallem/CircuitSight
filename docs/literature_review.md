# CircuitSight literature review

Compiled 2026-12-27. **Not a systematic review.** It is based on general web search, arXiv, GitHub's repository search and a few metadata services (OpenAlex, Semantic Scholar, Crossref, DOAJ). IEEE Xplore and the ACM Digital Library were not searched directly, patents were not reviewed, and only English sources were considered. "I did not find X" means exactly that, not that X does not exist.

Hypothesis under study: *"uncertainty-driven active verification improves circuit reconstruction accuracy while minimizing the number of physical measurements."*

## How to read the access labels

| Label | Meaning |
|---|---|
| **[Full]** | I read the whole text. |
| **[Partial]** | I opened the full document but read only some sections. |
| **[Abstract]** | I read only the abstract (sometimes plus the first page). |
| **[Tool summary]** | I saw the page only through an automated summarising fetcher. Treat as a secondary summary. |
| **[Source]** | I read a repository's README and/or some of its code. Nothing was run. |

All numbers below are the authors' own reports. I reproduced none of them.

---

## 1. "CircuitSense" refers to two different works

Neither is a photograph-to-netlist vision system.

### 1a. CircuitSense (ICLR 2026): a benchmark for multimodal LLMs
- A. Akbari, J. Gao, Y. Zou, M. Yang, J. Duan, D. Torbunov, Y. Wang, Y. Ren, X. Zhang. "CircuitSense: A Hierarchical MLLM Benchmark Bridging Visual Comprehension and Symbolic Reasoning in Engineering Design Process." ICLR 2026 (per the PDF header); arXiv:2509.22339. https://arxiv.org/abs/2509.22339 — **[Partial]**
- Project page: https://circuitsense-benchmark.github.io/ — **[Tool summary]**

It evaluates multimodal LLMs on **schematics and block diagrams** across perception, analysis and design, with 8,006+ problems and an emphasis on deriving symbolic equations. Its perception tasks include 200 "Connection Identification" (image to netlist) problems. The abstract reports that closed-source models exceed 85% on perception but fall below 19% on symbolic derivation and analytical reasoning. The sections I read do not mention breadboards or photographs of physical circuits. The v2 PDF says eight models were evaluated; the project page still says six.

**Relevance:** low for the core pipeline. Its perception numbers are for drawn schematics and should not be read as evidence about breadboard photos.

### 1b. CircuitSense (UIST 2017): instrumented breadboard
- T.-Y. Wu, B. Wang, J.-Y. Lee, H.-P. Shen, Y.-C. Wu, Y.-A. Chen, P.-S. Ku, M.-W. Hsu, Y.-C. Lin, M. Y. Chen. "CircuitSense: Automatic Sensing of Physical Circuits and Generation of Virtual Circuits to Support Software Tools." UIST 2017. https://doi.org/10.1145/3126594.3126634 (PDF read: https://www.dgp.toronto.edu/~bryanw/pdf/circuitsense.pdf) — **[Full]**

This is probably the more relevant of the two, since it has the same goal (physical breadboard to virtual circuit). It uses **custom hardware, not a camera**: strain gauges on the spring clips detect pin locations, and square-wave probing with random-forest classifiers identifies components. It generates a Fritzing circuit.

Reported: 100% classification accuracy over 22 component types; resistance error at most 5% (50–1000 Ω); capacitance error within 15% (1–100 µF). Stated limits: a small prototype breadboard, parallel circuits need the user to place components before wiring them, and an LED is identified as a diode until the user corrects it. The usability evaluation had six participants.

**Relevance:** it shows that electrical probing can recover components and connections. It also shows the in-circuit problem CircuitSight will face: parallel paths confound two-terminal identification.

---

## 2. Breadboard-Vision

I found **no paper** called "Breadboard-Vision". I found a GitHub repository with that exact name. I cannot tell whether it is what the project brief meant.

### 2a. Fontaine-bleau/Breadboard-Vision (GitHub, created June 2026, MIT licence)
- https://github.com/Fontaine-bleau/Breadboard-Vision — **[Source]** (README, and part of `src/connectivity.py`)

The README describes a toolkit for breadboard photos (orientation, rail location, hole-grid fitting by line and 2D-FFT methods, colour/edge/Hough wire tracing, optional user-supplied YOLO detector, Union-Find netlist) and, separately, oscilloscope-screenshot analysis. It says the public repository ships **no trained weights and no dataset**, and lists confidence calibration as future work. I saw no accuracy figures in the README.

**Caution before reusing its topology model.** In `src/connectivity.py`, rows labelled A–E and F–J are joined *along the row* in groups of five columns. On a standard solderless breadboard, the five holes A–E of one numbered column are connected (the UIST 2017 paper also describes each spring clip as serving five holes). Unless the code uses a transposed convention that I missed, the model is wrong for standard boards. This is from reading the code, not running it.

### 2b. Similarly named
- **kuyacarlo/breadboardvision**, https://github.com/kuyacarlo/breadboardvision — **[Source]** (README). A hackathon-scope tutor that sends a photo, screenshot or text netlist to Gemini for wiring diagnosis. Unrelated codebase.
- **yejaramilm/Computer_vision_breadboard**, https://github.com/yejaramilm/Computer_vision_breadboard — **[Source]** (file listing only; no README). Contains breadboard images, schematics and a notebook; I did not assess it.

---

## 3. Image-to-netlist and breadboard sensing work

### 3a. Breadboard photographs
- **BreadTopo** (GitHub user ikuika). https://github.com/ikuika/BreadTopo — **[Tool summary]**. Maps the hole grid, detects jumper endpoints, and pairs them by instance segmentation or a learned tracing policy; exports JSON. Lists 3,952 segmentation and 1,437 tracing images; code AGPL-3.0, data CC BY-SA 4.0. Stated failure modes: occlusion, similar-coloured neighbouring wires, dense crossings, wrong hole IDs. It reportedly says real-photo comparisons are mixed. I did not open the model cards that hold the numbers. **This is the closest existing jumper-wire system I found and should be evaluated as a baseline or component** (check licence compatibility first).
- **S. Shemet.** "6.UAP: Automated Identification of Errors in Breadboarded Circuits." MIT undergraduate project report, 2016. http://web.mit.edu/sqshemet/Public/uap/report.pdf — **[Partial]**. User-assisted wire segmentation by colour thresholding and k-means; it reports qualitative results only and leaves connectivity analysis as future work.
- **I. Song, E. Jeon, J. Lee.** "PCEval: A Benchmark for Evaluating Physical Computing Capabilities of Large Language Models." arXiv:2601.02404, 2025. https://arxiv.org/abs/2601.02404 — **[Abstract]**. LLMs *generating* breadboard circuits in simulation, not reading photos; reports difficulty with physical layout and pin connections.
- **J. Hu, A. J. Ash.** "Chat Debugging: An Exploratory Study of Human-AI Collaboration to Debug Analog Circuits." Accepted to IEEE FIE 2026; arXiv:2608.02955. https://arxiv.org/abs/2608.02955 — **[Partial]**. Qualitative study of students debugging with LLMs. Reports that almost all factual errors followed image analysis, which the authors assume reflects difficulty with 3D wiring in breadboard and PCB photos.

### 3b. Instrumented breadboards (connectivity sensed electrically)
- **D. Drew, J. L. Newcomb, W. McGrath, F. Maksimovic, D. A. Mellis, B. Hartmann.** "The Toastboard: Ubiquitous Instrumentation and Automated Checking of Breadboarded Circuits." UIST 2016. https://doi.org/10.1145/2984511.2984566 — **[Abstract]**. Senses the whole board's state and automatically diagnoses some classes of error.
- **Schematic-o-matic** (Nick Bild), as described on the Arduino blog, 2021. https://blog.arduino.cc/2021/12/03/schematic-o-matic-automatically-creates-kicad-schematics-from-your-breadboard/ — **[Tool summary]**. Automated continuity checks between breadboard rows plus user-entered components yield a KiCad schematic.
- **P. Lertjaturaphat, J. Rhee, J. You, A. Bianchi.** "Wire Your Way: Hardware-Contextualized Guidance and In-situ Tests for Personalized Circuit Prototyping." CHI 2026; arXiv:2603.05085. https://arxiv.org/abs/2603.05085 — **[Partial]**. Augmented breadboard with contextual guidance and interactive tests; the authors state it cannot physically sense component presence, identity or connection topology.

### 3c. Hand-drawn and computer-drawn schematics
These solve a different perception problem (2D symbols and lines, no 3D occlusion). Their accuracies do not transfer to breadboards.

| Work | Reported result | Access |
|---|---|---|
| R. R. Reddy, M. R. Panicker, "Hand-Drawn Electrical Circuit Recognition using Object Detection and Node Recognition," arXiv:2106.11559, 2021. https://arxiv.org/abs/2106.11559 | 98.2% mAP@0.5 detection; 80% schematic rebuild accuracy | [Abstract] |
| B. Bohara, H. S. Krishnamoorthy, hand-drawn power-converter schematics to netlist and simulation, IEEE Access 12, 2024. https://doi.org/10.1109/ACCESS.2024.3444702 (read via DOAJ) | 95.71% netlist accuracy, tested on 140 newly drawn diagrams | [Abstract] |
| M. Kawsar et al., "Sketch2Sim: an end-to-end modular framework for hand-drawn circuit analysis," arXiv:2610.28836, 2026. https://arxiv.org/abs/2610.28836 | Hand-drawn image to SPICE netlist and nodal solution | [Abstract] |
| D. Hemker et al., "From Schematics to Netlists," Adv. Radio Sci. 22, 61–75, 2024. https://doi.org/10.5194/ars-22-61-2024 | Component, line/junction and text detection stages | [Abstract] |
| S. Aldowaish et al., "SINA," arXiv:2607.01609, 2026. https://arxiv.org/abs/2607.01609 | 96.67% netlist generation accuracy | [Abstract] |
| H. Xu et al., "Image2Net," arXiv:2508.13157, 2025. https://arxiv.org/abs/2508.13157 | 80.77% success rate; introduces netlist edit distance | [Abstract] |

**Netlist edit distance** from Image2Net is worth considering as a secondary metric alongside exact-netlist match.

### 3d. PCB schematics and PCB reverse engineering
- **Z. Huang et al.** "PCBnet." ICLAD 2026; arXiv:2608.27923. https://arxiv.org/abs/2608.27923 — **[Abstract]**. PCB *schematic images* to SPICE; 84.47% end-to-end connectivity accuracy.
- **Q. Luo, R. Ma, X. Zhang, L. Qiu.** "SCHetch: Benchmarking VLMs for Verifiable PCB Schematic Reconstruction from Images." arXiv:2612.19037, 2026. https://arxiv.org/abs/2612.19037 — **[Abstract]**. Reference images are schematics; the best of 13 models reaches 51.9% mean netlist Jaccard in retrieval mode.
- **U. J. Botero et al.** "Hardware Trust and Assurance through Reverse Engineering: A Tutorial and Outlook from Image Analysis and Machine Learning Perspectives." ACM JETC 17(4), 2021. https://arxiv.org/abs/2002.04210 — **[Abstract]**. Survey of image-based PCB and IC reverse engineering.

**Gap observed:** I found no peer-reviewed paper that reconstructs a full component-level netlist from breadboard photographs and reports exact-netlist accuracy. Hobby and student projects do attempt it. My search was too shallow to claim no such paper exists.

---

## 4. Automated circuit fault diagnosis

Fault diagnosis asks *which component is broken, given a known design*. CircuitSight asks *what the circuit is*. The machinery (hypotheses, predicted measurements, probe choice) carries over; the hypothesis space differs.

- **J. de Kleer, B. C. Williams.** "Diagnosing Multiple Faults." Artificial Intelligence 32(1):97–130, 1987. https://doi.org/10.1016/0004-3702(87)90063-4 (read: https://dekleer.org/Publications/Diagnosing%20Multiple%20Faults%20AIJ%20reprint.pdf) — **[Partial]** (abstract and sequential-diagnosis section). The General Diagnostic Engine keeps probabilities over candidate diagnoses, updates them by Bayes' rule, and picks the next measurement that minimises expected entropy, using one-step lookahead because full decision-tree lookahead is too expensive. Demonstrated on digital circuits. **This is CircuitSight's core selection loop, published in 1987.**
- **S. Hałgas.** "Challenges in Fault Diagnosis of Nonlinear Circuits." Electronics 14(22):4427, 2025. https://www.mdpi.com/2079-9292/14/22/4427 — **[Tool summary]**, covering only part of the page. Review of testability, test selection, and simulation-before/after-test methods; frames analog diagnosis as still unresolved.
- **J. A. Starzyk, D. Liu, Z.-H. Liu, D. E. Nelson, J. Rutkowski.** "Entropy-Based Optimum Test Points Selection for Analog Fault Dictionary Techniques." IEEE Trans. Instrum. Meas. 53(3):754–761, 2004. https://doi.org/10.1109/TIM.2004.827085 — **[Abstract]**. Greedy entropy-index selection of analog test points; polynomial cost, locally minimal sets.
- **A. X. Zheng, I. Rish, A. Beygelzimer.** "Efficient Test Selection in Active Diagnosis via Entropy Approximation." UAI 2005; arXiv:1207.1418. https://arxiv.org/abs/1207.1418 — **[Partial]**. Even computing the *next* most informative test can be intractable in a Bayesian network; approximates the entropies with loopy belief propagation.
- **S. Roy, S. K. Millican, V. D. Agrawal.** "A Survey and Recent Advances: Machine Intelligence in Electronic Testing." J. Electronic Testing 40:139–158, 2024. https://doi.org/10.1007/s10836-024-06117-7 — **[Partial]**. Broad IC-testing ML survey; background only.

---

## 5. Test-point selection and sequential testing

### 5a. Sequential test sequencing
- **K. R. Pattipati, M. G. Alexandridis.** "Application of Heuristic Search and Information Theory to Sequential Fault Diagnosis." IEEE Trans. SMC 20(4):872–887, 1990. https://doi.org/10.1109/21.105086 — **[Abstract]** (via OpenAlex). Formulates test sequencing as optimal AND/OR decision-tree construction. Uses Huffman-coding and entropy lower bounds as heuristics for AND/OR graph search, giving optimal sequences where dynamic programming is intractable, plus ε-optimal and limited-search trade-offs.

### 5b. Hardness
- **L. Hyafil, R. L. Rivest.** "Constructing Optimal Binary Decision Trees is NP-Complete." Inf. Process. Lett. 5(1):15–17, 1976. https://people.csail.mit.edu/rivest/pubs/HR76.pdf — **[Full]**.
- **V. T. Chakaravarthy, V. Pandit, S. Roy, P. Awasthi, M. K. Mohania.** "Decision Trees for Entity Identification: Approximation Algorithms and Hardness Results." ACM Trans. Algorithms 7(2), 2011. https://doi.org/10.1145/1921659.1921661 — **[Abstract]**. NP-hard to approximate within Ω(log N) even for binary tests; a greedy algorithm achieves O(r_K log N).
- **Z. Zhuo, V. Nagarajan.** "A Simple Approximation Algorithm for Optimal Decision Tree." arXiv:2505.15641, 2025. https://arxiv.org/abs/2505.15641 — **[Abstract]**. General costs, priors and responses; 8 ln m approximation, with ln m inapproximability.

**Consequence:** CircuitSight should not promise the *minimum* number of measurements. Greedy selection is a heuristic with, at best, a logarithmic-type guarantee under stated assumptions.

### 5c. Greedy guarantees and Bayesian active learning
- **D. Golovin, A. Krause.** "Adaptive Submodularity: Theory and Applications in Active Learning and Stochastic Optimization." arXiv:1003.3967 (v5); JAIR 2011 (venue per search listing). https://arxiv.org/abs/1003.3967 — **[Partial]**. For noise-free Bayesian active learning, generalized binary search (most nearly even split of posterior mass) costs at most OPT·(ln(1/p_min)+1)² expected queries. **Use the squared form:** v5 states that an earlier, tighter logarithmic claim for min-cost coverage had a flawed proof.
- **D. Golovin, A. Krause, D. Ray.** "Near-Optimal Bayesian Active Learning with Noisy Observations." arXiv:1010.3091, 2010. https://arxiv.org/abs/1010.3091 — **[Partial]**. Shows that with noise, generalized binary search, greedy information gain and value of information can all perform very poorly. Introduces EC² (Equivalence Class Edge Cutting), which targets *which equivalence class* holds the truth. Its stated bound, (2 ln(1/p_min)+1)·OPT, predates the v5 correction above; verify it before quoting it.
- **R. D. Nowak.** "The Geometry of Generalized Binary Search." arXiv:0910.4397. https://arxiv.org/abs/0910.4397 — **[Abstract]**. Conditions under which GBS reaches O(log N) queries, and a noise-tolerant variant.
- **Y. Chen, S. H. Hassani, A. Karbasi, A. Krause.** "Sequential Information Maximization: When is Greedy Near-optimal?" COLT 2015. https://proceedings.mlr.press/v40/Chen15b.pdf — **[Abstract]**. Greedy mutual information is near-optimal under a separability condition on the noise; without it, it can fail.

**This matters directly for CircuitSight.** Different physical configurations (which hole, which of two interchangeable wires) can give the same netlist. The goal is to identify the netlist *equivalence class*, not the exact physical hypothesis. Plain hypothesis-level information gain can spend probes on distinctions that do not matter. Compute entropy over netlist classes, and include EC² as a baseline.

### 5d. Continuity testing as a query problem
This line of work is easy to miss and is very close to continuity probing.

- **W. Shi, D. B. West.** "Diagnosis of Wiring Networks: An Optimal Randomized Algorithm for Finding Connected Components of Unknown Graphs." SIAM J. Comput. 28(5):1541–1551, 1999. https://dwest.web.illinois.edu/pubs/weiping3.pdf — **[Abstract]**. Queries a *set* of vertices and learns what connects to it; O(min{k, lg n}) queries for n vertices and k components, with matching lower bounds.
- **W. Shi, D. B. West.** "Structural Diagnosis of Wiring Networks: Finding Connected Components of Unknown Subgraphs." SIAM J. Discrete Math. 14(4):510–523, 2001. https://doi.org/10.1137/S0895480100371286 — **[Abstract]** (via Crossref/OpenAlex). The same problem when only certain edges are possible, which is analogous to vision narrowing the candidate connections.
- **W. Shi, D. B. West.** "Optimal Structural Diagnosis of Wiring Networks." FTCS 1997. https://doi.org/10.1109/FTCS.1997.614089 — **[Abstract]**. Reports that adaptive diagnosis often uses exponentially fewer tests than non-adaptive.
- **A. Mazumdar, B. Saha.** "Clustering with Noisy Queries." arXiv:1706.07510, 2017. https://arxiv.org/abs/1706.07510 — **[Abstract]**. Recovers a partition from noisy "same cluster?" queries, with lower bounds; analogous to unreliable pairwise continuity readings.
- **S. Biradar, D. U. Patil.** "Topology Reconstruction of a Resistor Network with Limited Boundary Measurements." arXiv:2412.02315, 2024. https://arxiv.org/abs/2412.02315 — **[Abstract]**. Optimisation-based recovery of resistor topology and values from effective-resistance measurements, for circular planar networks with prior knowledge.

The Shi–West bounds assume set queries that a hand-held two-probe meter does not provide, so they do not apply directly.

---

## 6. Confidence calibration

- **C. Guo, G. Pleiss, Y. Sun, K. Q. Weinberger.** "On Calibration of Modern Neural Networks." ICML 2017. https://arxiv.org/abs/1706.04599 — **[Partial]**. Modern networks are poorly calibrated; temperature scaling is a simple, often effective fix.
- **M. Pakdaman Naeini, G. F. Cooper, M. Hauskrecht.** "Obtaining Well Calibrated Probabilities Using Bayesian Binning." AAAI 2015. https://doi.org/10.1609/aaai.v29i1.9602 — **[Abstract]**. Non-parametric binary recalibration.
- **F. Küppers, J. Kronenberger, A. Shantia, A. Haselhoff.** "Multivariate Confidence Calibration for Object Detection." CVPR 2020 Workshop (SAIAD). https://arxiv.org/abs/2004.13546 — **[Abstract]**. Detector calibration depends on box position and scale; proposes detection ECE.
- **J. Nixon et al.** "Measuring Calibration in Deep Learning." arXiv:1904.01685, 2019. https://arxiv.org/abs/1904.01685 — **[Abstract]**. ECE has several flaws, and metric choice can change method rankings.
- **A. Kumar, P. Liang, T. Ma.** "Verified Uncertainty Calibration." NeurIPS 2019. https://arxiv.org/abs/1909.10155 — **[Abstract]**. Scaling methods can be less calibrated than reported; proposes a scaling-binning calibrator and a better estimator.
- **A. N. Angelopoulos, S. Bates.** "A Gentle Introduction to Conformal Prediction and Distribution-Free Uncertainty Quantification." arXiv:2107.07511. https://arxiv.org/abs/2107.07511 — **[Abstract]**. Prediction sets with coverage guarantees; a possible way to decide which candidate netlists to retain.

**Recommendations (my inference, not results from these papers):**
- Calibrate at both the detection/endpoint level and the **netlist-posterior** level. Independent per-wire probabilities will likely misstate joint uncertainty, because occlusion errors are correlated.
- Measure how often the true netlist is in the candidate set at all. No probing policy over that set can recover a netlist that is missing from it, so an explicit "none of the above" state is needed.
- Report more than one calibration metric, with reliability diagrams and sample sizes. A small benchmark will give noisy ECE estimates.
- I did not search specifically for calibration of structured graph predictions.

---

## Positioning

### Already established — do not claim as new
| CircuitSight element | Prior work |
|---|---|
| Choosing the next probe by expected entropy reduction | de Kleer & Williams 1987 |
| Entropy-guided test sequencing and test-point selection for circuits | Pattipati & Alexandridis 1990; Starzyk et al. 2004 |
| Greedy guarantees and their limits; noisy tests; equivalence-class targets | Golovin, Krause et al.; Chen et al.; Nowak |
| Optimal probe sequencing is computationally hard | Hyafil & Rivest; Chakaravarthy et al. |
| Recovering connectivity from continuity-style queries | Shi & West |
| Electrically sensing a breadboard to produce a virtual circuit | CircuitSense (UIST 2017); Toastboard; Schematic-o-matic |
| Vision pipelines for breadboard grids, wires and netlists | Open-source projects such as BreadTopo and Breadboard-Vision |
| Schematic image to netlist | Extensive (section 3c, 3d) |
| Post-hoc confidence calibration | Guo et al. and others |

"Information-gain-driven measurement selection" is therefore an **application of known methods**, not an algorithmic contribution.

### Possibly new — unverified
I did not find a work that does the following. That is weak evidence, given the limits of this search.

1. **The combination:** a calibrated, vision-derived posterior over breadboard netlists, updated by *manual* continuity and resistance readings on an ordinary unpowered board, with probes chosen for netlist-level information, requiring no instrumented hardware.
2. **Provenance-preserving output** that keeps observed, inferred, verified and unresolved connectivity separate. This is a design property; I did not search the provenance literature, so claim nothing about its novelty.
3. **A public benchmark** of breadboard photos with netlist ground truth and deliberately ambiguous configurations. BreadTopo already lists image datasets, so check their contents before claiming a gap.
4. **Empirical findings:** how many probes are needed on real boards, and whether information gain beats simple heuristics there. This is likely the most defensible contribution, if the experiments are sound.

Before claiming any of these, search IEEE Xplore, the ACM DL and Google Scholar, and follow forward citations of the UIST 2017 paper, de Kleer & Williams and Shi & West.

### Implications for the hypothesis and experiments
These are my recommendations.

- **Reword "minimizing".** A testable form: "At equal numbers of measurements, netlist-level information-gain selection yields higher exact-netlist accuracy than random and lowest-confidence-first selection, and needs fewer measurements to reach a fixed accuracy."
- **Do not treat the accuracy gain over vision-only as the finding.** Adding correct measurements should improve accuracy under almost any policy. The informative comparison is between policies at equal probe budgets.
- **Baselines:** random; lowest-confidence-first; a split-the-posterior (GBS) rule; hypothesis-level information gain; netlist-class information gain; EC². On small instances, also the optimal policy by exhaustive search, to measure the greedy gap.
- **Lowest-confidence-first may be nearly as good** when ambiguities are few and independent. Plan to report that outcome, and include correlated ambiguities where the policies can differ.
- **Model measurement error**: wrong hole probed, poor contact, mis-entered reading. With noise, the simple greedy guarantees do not carry over.
- **Model resistance readings physically** (simulate them). Parallel paths, diode and LED junctions and charging capacitors can make in-circuit readings ambiguous or time-dependent. Some distinct netlists may be indistinguishable with these measurements, so report them as unresolved, never verified.
- **Define "verified" narrowly.** A continuity beep shows a low-resistance path between two points under the meter's threshold. It does not by itself show which physical wire provides it.
- **Separate simulated from physical results.** Simulated oracles are useful for policy comparison but are not evidence of real-board performance.

## Items I could not verify
- Which "CircuitSense" and "Breadboard-Vision" the project brief intended.
- Any accuracy figures for BreadTopo or Breadboard-Vision.
- Full texts of the works marked [Abstract], notably Pattipati & Alexandridis, Starzyk et al., Chakaravarthy et al. and the Shi & West structural-diagnosis paper.
- Whether the EC² bound survives the adaptive-submodularity correction unchanged.
