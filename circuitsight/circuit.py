"""Circuit description: components whose terminals sit in breadboard holes."""
from __future__ import annotations

from dataclasses import asdict, dataclass, field

from .board import strip_of

KINDS = ("resistor", "capacitor", "led", "diode", "wire", "switch")
POLARIZED = ("led", "diode")  # pins are (anode, cathode)


@dataclass
class Component:
    id: str
    kind: str
    pins: tuple[str, str]
    value: float | None = None  # ohms or farads
    attrs: dict = field(default_factory=dict)

    def __post_init__(self) -> None:
        if self.kind not in KINDS:
            raise ValueError(f"unsupported component kind: {self.kind}")
        self.pins = tuple(self.pins)
        if len(self.pins) != 2:
            raise ValueError("only two-terminal parts are supported")
        for hole in self.pins:
            strip_of(hole)  # validates


@dataclass
class Supply:
    """External bench supply. It is declared by the user, never detected."""
    plus: str = "T+3"
    minus: str = "T-3"
    volts: float = 5.0


@dataclass
class Circuit:
    components: list[Component] = field(default_factory=list)
    supply: Supply | None = None
    name: str = "circuit"

    def get(self, cid: str) -> Component:
        for component in self.components:
            if component.id == cid:
                return component
        raise KeyError(cid)

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> "Circuit":
        parts = [Component(**{**c, "pins": tuple(c["pins"])}) for c in data.get("components", [])]
        supply = Supply(**data["supply"]) if data.get("supply") else None
        return cls(parts, supply, data.get("name", "circuit"))
