"""MCP server: a multimodal client (Claude Code, Claude Desktop) reads the photos, these
tools check what it read and draw it.

    claude mcp add circuitsight -- /path/to/.venv/bin/python -m circuitsight.mcp_server
"""
from __future__ import annotations

from pathlib import Path

from mcp.server.mcpserver import MCPServer

from .anycircuit import design, diagram, reader

mcp = MCPServer("circuitsight")


@mcp.tool()
def reading_instructions() -> dict:
    """Call first. How to read a circuit photo, the part library, and the design format."""
    return {"instructions": reader.instructions()
            + "\n\nRead the photos twice, independently if you can (for example with two sub-agents that "
              "do not see each other's answer), then pass both readings to check_circuit.",
            "design_schema": reader.SCHEMA}


@mcp.tool()
def check_circuit(reading: dict, second_reading: dict | None = None) -> dict:
    """Merge one or two readings, run electrical checks, and list what the person should verify.
    Nothing here is verified: only the person can confirm a connection on the board."""
    merged = design.merge(reading, second_reading)
    return {"design": merged, "findings": design.check(merged), "ask_the_person": design.questions(merged),
            "nets": [[f"{p}.{pin}" for p, pin in net] for net in design.nets(merged)]}


@mcp.tool()
def record_check(checked_design: dict, wire: int, connected: bool) -> dict:
    """Record what the PERSON found when they tested wire number `wire`. Never call this from
    your own reading of a photo."""
    updated = design.apply_check(checked_design, wire, connected)
    return {"design": updated, "findings": design.check(updated), "ask_the_person": design.questions(updated)}


@mcp.tool()
def draw_diagram(checked_design: dict, svg_path: str) -> str:
    """Write the wiring diagram of a design returned by check_circuit to a new .svg file."""
    path = Path(svg_path).expanduser().resolve()
    if path.suffix.lower() != ".svg" or path.exists():
        raise ValueError("give a path for a new .svg file")
    path.write_text(diagram.svg(checked_design))
    return str(path)


@mcp.tool()
def save_to_bench(project_name: str, objective: str, checked_design: dict) -> str:
    """Keep a design from check_circuit on the person's workbench, where they can see and edit it."""
    from .server.workbench import bench
    pid = bench().create({"name": project_name[:120] or "From MCP", "objective": objective[:2000]})
    bench().commit(pid, checked_design, "mcp", "Saved by an MCP client")
    return f"saved; open http://127.0.0.1:8000/#/p/{pid}"


if __name__ == "__main__":
    mcp.run()
