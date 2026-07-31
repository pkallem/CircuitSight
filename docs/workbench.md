# Projects and the editor

Each project has an objective (plus optional constraints, parts on hand and experience level), a
design, its revision history, photos and the advice agents have given.

## Workbench and Archive
The Workbench holds builds in progress. The **Archive** is a record of things already built:
photos, date, tags, notes, parts and wiring, searchable by any of them. Add a past build there, or
press **Archive** on a finished project. **Reuse** starts a new build from an old one.

Photos you add stay on your computer. A diagram is drawn from them only if you ask, which sends
up to three of them to the model provider.

## The bench
Drag parts, scroll to zoom, click two pins to add a wire, click a wire to confirm or remove it.
Dashed wires are not confirmed. **Power** animates current using the simulation. **Build** walks
through unconfirmed connections, power and ground first. Part positions are kept in your browser.

## Agents
| Agent | Gives |
|---|---|
| Draft | a design from the objective |
| Review | safety and reliability improvements |
| Simplify | fewer parts or wires, and what is given up |
| Trade-offs | options for the decisions that matter |
| Build plan | ordered steps with checks, a shopping list, starter firmware |
| Ask | an answer to your question, with changes if needed |

Each is one structured model call with no tools. It sends the brief and the netlist to the model provider (Anthropic).

## Why an agent cannot quietly break a design
Agents propose typed operations (add, remove, update, connect, detach). The server applies them to
a copy and runs the same electrical rules used on photo readings, so every proposal shows what it
resolves and what it would cause, and can be previewed. Applying makes a new revision; old
revisions can be restored. Advice written for an older revision is re-checked when applied.

The rules are few. **Passing them does not show that a design works**, that a value is right, or
that firmware is correct. Read the plan before powering anything, and do not rely on it for mains
or high voltage.

## Numbers and firmware
A built-in DC solver (checked against ngspice) computes the passive circuit with each LED-driving pin held HIGH (logic level behind 25 ohm,
generic part models). Sensors, displays and chips are not modelled. Sketches are checked by
pattern matching for pins that disagree with the wiring; they are not compiled.
An agent whose answer fails these checks is asked once to correct it.

## Connection status
`to build` (proposed by an agent), `read twice` / `disputed` / `guessed` (from photos), and
`confirmed` (you checked it). Only you can confirm.

## Exports
Build sheet (Markdown), KiCad netlist (not yet opened in KiCad) and SVG.

## Not done
- Only DC operating points; no timing, AC or power-supply budget.
- A new photo reading replaces the current design; the old one stays in history.
- No password reset or email verification yet.
