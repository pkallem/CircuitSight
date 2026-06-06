"""Connectivity: union of breadboard strips, wires and closed switches into nets."""
from __future__ import annotations

import networkx as nx

from .board import strip_of
from .circuit import POLARIZED, Circuit


def strip_graph(circuit: Circuit) -> nx.Graph:
    g = nx.Graph()
    for c in circuit.components:
        strips = [strip_of(h) for h in c.pins]
        g.add_nodes_from(strips)
        if c.kind == "wire" or (c.kind == "switch" and c.attrs.get("closed")):
            g.add_edge(*strips)
    if circuit.supply:
        g.add_nodes_from([strip_of(circuit.supply.plus), strip_of(circuit.supply.minus)])
    return g


def net_map(circuit: Circuit) -> dict[str, str]:
    """strip -> net name. The supply return is net "0" (SPICE ground)."""
    groups = sorted(nx.connected_components(strip_graph(circuit)), key=lambda s: sorted(s))
    ground = strip_of(circuit.supply.minus) if circuit.supply else None
    result, index = {}, 1
    for group in groups:
        if ground in group:
            name = "0"
        else:
            name, index = f"N{index}", index + 1
        for strip in group:
            result[strip] = name
    return result


def electrical_graph(circuit: Circuit, values: bool = True) -> nx.Graph:
    """Bipartite part/net graph with wires absorbed: the electrical netlist.

    Two circuits have the same netlist iff these graphs are isomorphic, no
    matter which holes or wire routes were used.
    """
    nets = net_map(circuit)
    g = nx.Graph()
    for c in circuit.components:
        if c.kind == "wire":
            continue
        value = c.value if values else None
        g.add_node(("part", c.id), label=f"{c.kind}:{value}")
        for i, hole in enumerate(c.pins):
            net = ("net", nets[strip_of(hole)])
            if net not in g:
                g.add_node(net, label="net")
            role = str(i) if c.kind in POLARIZED else "*"
            if g.has_edge(("part", c.id), net):
                g[("part", c.id)][net]["role"] += "+" + role
            else:
                g.add_edge(("part", c.id), net, role=role)
    if circuit.supply:
        for name, hole in (("V+", circuit.supply.plus), ("V-", circuit.supply.minus)):
            net = ("net", nets[strip_of(hole)])
            if net not in g:
                g.add_node(net, label="net")
            g.add_node(("supply", name), label=name)
            g.add_edge(("supply", name), net, role="*")
    return g


def netlist_hash(circuit: Circuit) -> str:
    return nx.weisfeiler_lehman_graph_hash(electrical_graph(circuit), node_attr="label",
                                           edge_attr="role", iterations=5)


def same_netlist(a: Circuit, b: Circuit, values: bool = True) -> bool:
    return nx.is_isomorphic(
        electrical_graph(a, values), electrical_graph(b, values),
        node_match=lambda x, y: x["label"] == y["label"],
        edge_match=lambda x, y: x["role"] == y["role"])
