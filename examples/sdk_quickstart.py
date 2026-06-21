"""SDK tour with no photos or trained model: an ambiguous LED circuit."""
from circuitsight import Circuit, Component, Supply
from circuitsight.active import Session
from circuitsight.candidates import Observation
from circuitsight.export import to_spice
from circuitsight.sim import operating_point

truth = Circuit([Component("W1", "wire", ("T+4", "a10")), Component("R1", "resistor", ("b10", "b15"), 330.0),
                 Component("D1", "led", ("c15", "c18")), Component("W2", "wire", ("a18", "T-5"))], Supply())

observation = Observation.certain(truth)
observation.parts[0].holes[1] = {"a10": 0.4, "a11": 0.6}         # which column is this wire in?
observation.parts[1].values = {330.0: 0.6, 3300.0: 0.4}         # which multiplier band?

session = Session(observation, truth.supply)
while session.confidence() < 0.99 and (choice := session.next_probe()):
    probe, gain = choice
    reading = session.predicted(truth, probe)                    # a real user types the meter reading
    print(f"{probe.mode:11s} {probe.a} <-> {probe.b}: {reading} ({gain:.2f} bits expected)")
    session.record(probe, reading)

best = session.map_hypothesis().circuit
print(f"confidence {session.confidence():.3f}")
print(to_spice(best)[0])
print(operating_point(best)["components"]["D1"])
