import math

import numpy as np
import pytest

from circuitsight.active import STRATEGIES, Probe, Session, optimal_expected_tests, run
from circuitsight.candidates import Observation, generate
from circuitsight.graph import same_netlist

from test_core import led_circuit


def ambiguous():
    truth = led_circuit()
    obs = Observation.certain(truth)
    obs.parts[0].holes[1] = {"a10": 0.4, "a11": 0.6}  # vision prefers the wrong column
    return truth, obs


def test_candidates_respect_one_lead_per_hole():
    truth, obs = ambiguous()
    obs.parts[1].holes[0] = {"b10": 0.6, "a10": 0.4}
    for h in generate(obs, truth.supply):
        holes = [x for c in h.circuit.components for x in c.pins]
        assert len(holes) == len(set(holes))
    assert sum(h.prior for h in generate(obs, truth.supply)) == pytest.approx(1)


@pytest.mark.parametrize("strategy", STRATEGIES)
def test_every_strategy_recovers_the_truth(strategy):
    truth, obs = ambiguous()
    session = Session(obs, truth.supply)
    assert not same_netlist(session.map_hypothesis().circuit, truth)
    run(session, truth, strategy, np.random.default_rng(0), noise=0.0)
    assert same_netlist(session.map_hypothesis().circuit, truth)


def test_inference_is_never_reported_as_verified():
    truth, obs = ambiguous()
    session = Session(obs, truth.supply)
    assert "verified" not in {c["status"] for c in session.connections()}
    probe = Probe("continuity", ("lead", "R1", 0), ("strip", "T+"))
    session.record(probe, True)
    verified = [c for c in session.connections() if c["status"] == "verified"]
    assert len(verified) == 1
    assert {tuple(verified[0]["a"]), tuple(verified[0]["b"])} == {probe.a, probe.b}


def test_crossed_wires_are_resolved_by_probing():
    truth = led_circuit()
    obs = Observation.certain(truth)
    obs.swaps = [{"prob": 0.6, "a": ["W1", 1], "b": ["W2", 1]}]
    session = Session(obs, truth.supply)
    run(session, truth, "eig", np.random.default_rng(0), noise=0.0)
    assert same_netlist(session.map_hypothesis().circuit, truth)


def test_polarity_cannot_be_settled_by_an_ohmmeter():
    truth = led_circuit()
    obs = Observation.certain(truth)
    obs.parts[2].flip_prob = 0.4
    session = Session(obs, truth.supply)
    assert session.next_probe("eig") is None
    assert session.confidence() == pytest.approx(0.6)
    assert session.indistinguishable()


def test_impossible_reading_is_flagged_and_bad_input_rejected():
    truth, obs = ambiguous()
    session = Session(obs, truth.supply)
    probe = Probe("resistance", ("lead", "R1", 0), ("lead", "R1", 1))
    with pytest.raises(ValueError):
        session.record(probe, -5)
    with pytest.raises(ValueError):
        session.record(probe, math.nan)
    session.record(probe, 47_000)
    assert session.inconsistent


def test_optimal_search_on_a_case_with_known_answer():
    bins = np.array([[0, 0, 1, 1], [0, 1, 0, 1]])
    best, greedy = optimal_expected_tests(bins, np.full(4, 0.25), np.arange(4))
    assert best == greedy == pytest.approx(2)


def test_simulated_meter_follows_physical_leads_not_names():
    truth = led_circuit()
    obs = Observation.certain(truth)
    obs.parts[0].holes[1], obs.parts[3].holes[1] = obs.parts[3].holes[1], obs.parts[0].holes[1]
    obs.swaps = [{"prob": 0.7, "a": ["W1", 1], "b": ["W2", 1]}]  # vision really did mix them up
    leads = {(c.id, t): h for c in truth.components for t, h in enumerate(c.pins)}
    leads[("W1", 1)], leads[("W2", 1)] = leads[("W2", 1)], leads[("W1", 1)]
    session = Session(obs, truth.supply)
    run(session, truth, "eig", np.random.default_rng(0), noise=0.0, lead_holes=leads)
    assert not session.inconsistent
    assert same_netlist(session.map_hypothesis().circuit, truth)


def test_seeing_a_wire_does_not_verify_it():
    truth, obs = ambiguous()
    session = Session(obs, truth.supply)
    session.record(Probe("continuity", ("lead", "R1", 0), ("lead", "W1", 1)), True)
    session.record(Probe("continuity", ("lead", "W1", 0), ("strip", "T+")), True)
    verified = {(tuple(c["a"]), tuple(c["b"])) for c in session.connections() if c["status"] == "verified"}
    assert (("lead", "R1", 0), ("strip", "T+")) not in verified
