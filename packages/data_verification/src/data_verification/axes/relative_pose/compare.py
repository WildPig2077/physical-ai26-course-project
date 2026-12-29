"""Relative Poses axis, rollout side: place each finished run in relative displacement space (dx, dy)."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from decimal import Decimal
from urllib.parse import quote

from rdflib import RDF, XSD, Graph, Literal, URIRef

from ...graph import CP
from ...verifier import AxisComparison, Finding, ReportTable, pct, rate
from .coverage import cell_edge, lattice_index, relative_cell_counts, requirement_rows

RUN_POSITIONS_QUERY = """
SELECT ?run ?index ?status ?name ?x ?y WHERE {
    ?rollout cp:hasRun ?run .
    ?run cp:index ?index ; cp:status ?status ; cp:hasTaskObject ?obj .
    FILTER (?status IN ("succeeded", "failed"))
    ?obj cp:name ?name ; cp:hasPosition ?p .
    ?p cp:positionX ?x ; cp:positionY ?y .
}
"""


@dataclass
class RelativeRunCell:
    i: int
    j: int
    dx_range: tuple[float, float]
    dy_range: tuple[float, float]
    inside: bool
    episodes: int = 0
    min_episodes: int = 0
    runs: int = 0
    successes: int = 0

    @property
    def sampled(self) -> bool:
        return self.runs > 0

    @property
    def covered(self) -> bool:
        return self.inside and self.episodes >= self.min_episodes

    @property
    def needed(self) -> int:
        return max(0, self.min_episodes - self.episodes) if self.inside else 0


@dataclass
class RelativeComparison:
    source_object: str
    target_object: str
    cell_size: tuple[float, float]
    requirement_area: tuple[float, float, float, float]
    min_episodes: int
    cells: list[list[RelativeRunCell]] = field(default_factory=list)
    outside: list[RelativeRunCell] = field(default_factory=list)
    runs: int = 0
    runs_covered: int = 0
    successes_covered: int = 0
    successes_not_covered: int = 0

    @property
    def pair_label(self) -> str:
        return f"{self.source_object}->{self.target_object}"

    @property
    def file_stem(self) -> str:
        return f"{self.source_object}_to_{self.target_object}"

    @property
    def runs_outside(self) -> int:
        return sum(c.runs for c in self.outside)

    @property
    def sampled_cells(self) -> int:
        return sum(c.sampled for row in self.cells for c in row) + len(self.outside)

    @property
    def covered_cells(self) -> int:
        return sum(c.sampled and c.covered for row in self.cells for c in row)


@dataclass
class RelativeFillTarget:
    pair_label: str
    i: int
    j: int
    dx_range: tuple[float, float]
    dy_range: tuple[float, float]
    episodes: int
    needed: int
    runs: int
    failed: int


@dataclass
class RelativePositionComparison(AxisComparison):
    pairs: list[RelativeComparison] = field(default_factory=list)
    to_fill: list[RelativeFillTarget] = field(default_factory=list)

    def lines(self) -> list[str]:
        out: list[str] = []
        for p in self.pairs:
            x0, x1, y0, y1 = p.requirement_area
            nw = len(p.cells[0])
            out.append(
                f"[{p.pair_label}] relative area dx={x0:.3f}..{x1:.3f} dy={y0:.3f}..{y1:.3f}, "
                f"cell {p.cell_size[0]:.4g} x {p.cell_size[1]:.4g}, {nw}x{len(p.cells)} cells, >= {p.min_episodes} episodes each"
            )
            if p.outside:
                out.append(f"  {p.runs_outside} run(s) started outside your relative area, in {len(p.outside)} cell(s)")
            not_covered = p.runs - p.runs_covered
            out.append(
                f"  covered: {p.covered_cells}/{p.sampled_cells} sampled cells, {p.runs_covered}/{p.runs} runs "
                f"({pct(p.runs_covered, p.runs)})\n  success: {rate(p.successes_covered, p.runs_covered)} covered vs "
                f"{rate(p.successes_not_covered, not_covered)} not covered"
            )
            out.append("")
        return out

    def tables(self) -> list[ReportTable]:
        rows, notes = [], []
        for p in self.pairs:
            x0, x1, y0, y1 = p.requirement_area
            if p.outside:
                notes.append(f"{p.pair_label}: {p.runs_outside} run(s) started outside your relative area, in {len(p.outside)} cell(s)")
            not_covered = p.runs - p.runs_covered
            rows.append(
                [
                    p.pair_label,
                    f"{x0:.3f} .. {x1:.3f}",
                    f"{y0:.3f} .. {y1:.3f}",
                    f"{len(p.cells[0])} x {len(p.cells)}",
                    f">= {p.min_episodes}",
                    f"{p.covered_cells}/{p.sampled_cells}",
                    f"{p.runs_covered}/{p.runs} ({pct(p.runs_covered, p.runs)})",
                    rate(p.successes_covered, p.runs_covered),
                    rate(p.successes_not_covered, not_covered),
                ]
            )
        columns = [
            "Pair (source->target)",
            "dx (m)",
            "dy (m)",
            "Grid",
            "Episodes per cell",
            "Sampled cells covered",
            "Runs covered",
            "Success covered",
            "Success not covered",
        ]
        return [ReportTable("Relative Poses: rollout runs", columns, rows, notes)] if rows else []

    def hint_lines(self) -> list[str]:
        if not self.to_fill:
            return []
        total = sum(t.needed for t in self.to_fill)
        lines = [f"Record more episodes at these relative offsets ({total} more at least; failed runs first):"]
        for t in self.to_fill:
            cx, cy = (t.dx_range[0] + t.dx_range[1]) / 2, (t.dy_range[0] + t.dy_range[1]) / 2
            lines.append(
                f"  {t.pair_label} cell (i={t.i}, j={t.j}) dx=[{t.dx_range[0]:.3f}, {t.dx_range[1]:.3f}] "
                f"dy=[{t.dy_range[0]:.3f}, {t.dy_range[1]:.3f}] centre ({cx:.3f}, {cy:.3f}): "
                f"has {t.episodes}, needs {t.needed} more; {t.runs} rollout run(s) started here, {t.failed} failed"
            )
        lines.append("")
        return lines


@dataclass
class _RelativeReq:
    iri: URIRef
    grid: URIRef
    src: str
    tgt: str
    x0: Decimal
    x1: Decimal
    y0: Decimal
    y1: Decimal
    nw: int
    nh: int
    min_episodes: int
    counts: Counter

    @property
    def pair_label(self) -> str:
        return f"{self.src}->{self.tgt}"

    @property
    def size(self) -> tuple[Decimal, Decimal]:
        return (self.x1 - self.x0) / self.nw, (self.y1 - self.y0) / self.nh

    def cell(self, i: int, j: int) -> RelativeRunCell:
        inside = 0 <= i < self.nw and 0 <= j < self.nh
        dx_r = cell_edge(self.x0, self.x1, self.nw, i), cell_edge(self.x0, self.x1, self.nw, i + 1)
        dy_r = cell_edge(self.y0, self.y1, self.nh, j), cell_edge(self.y0, self.y1, self.nh, j + 1)
        c = RelativeRunCell(i, j, (float(dx_r[0]), float(dx_r[1])), (float(dy_r[0]), float(dy_r[1])), inside)
        if inside:
            c.episodes, c.min_episodes = self.counts[j * self.nw + i], self.min_episodes
        return c


def compare_relative_position(
    graph: Graph,
    rollout: URIRef,
    dataset: URIRef,
    comparison: URIRef,
    axis: str,
) -> RelativePositionComparison:
    result = RelativePositionComparison(axis, {})
    counts = relative_cell_counts(graph, dataset)
    reqs: dict[str, _RelativeReq] = {}
    for row in requirement_rows(graph, dataset):
        label = f"{row.src}->{row.tgt}"
        if label in reqs:
            result.errors.append(f"Spec has more than one relative requirement for '{label}'; compare needs one per pair")
            continue
        reqs[label] = _RelativeReq(
            row.req,
            row.grid,
            str(row.src),
            str(row.tgt),
            *(Decimal(str(v.toPython())) for v in (row.x0, row.x1, row.y0, row.y1)),
            int(row.nx),
            int(row.ny),
            int(row.min),
            counts.get(str(row.req), Counter()),
        )
    if not reqs:
        result.errors.append("The spec has no relative position requirement; nothing to compare")
    if result.errors:
        return result

    run_positions: dict[int, dict[str, tuple[Decimal, Decimal]]] = {}
    outcome: dict[int, bool] = {}
    run_nodes: dict[int, URIRef] = {}
    for row in graph.query(RUN_POSITIONS_QUERY, initNs={"cp": CP}, initBindings={"rollout": rollout}):
        idx = int(row["index"])
        outcome[idx] = str(row.status) == "succeeded"
        run_nodes[idx] = row.run
        run_positions.setdefault(idx, {})[str(row.name)] = (Decimal(str(row.x)), Decimal(str(row.y)))

    result.run_covered = {idx: True for idx in outcome}
    fill_targets: list[RelativeFillTarget] = []

    for label, req in sorted(reqs.items()):
        dx_step, dy_step = req.size
        comp = RelativeComparison(
            req.src,
            req.tgt,
            (float(dx_step), float(dy_step)),
            (float(req.x0), float(req.x1), float(req.y0), float(req.y1)),
            req.min_episodes,
        )
        comp.cells = [[req.cell(i, j) for i in range(req.nw)] for j in range(req.nh)]
        outside: dict[tuple[int, int], RelativeRunCell] = {}

        for idx, pos_map in sorted(run_positions.items()):
            if req.src not in pos_map or req.tgt not in pos_map:
                result.run_covered[idx] = False
                continue
            dx = pos_map[req.src][0] - pos_map[req.tgt][0]
            dy = pos_map[req.src][1] - pos_map[req.tgt][1]
            i = lattice_index(dx, req.x0, req.x1, req.nw)
            j = lattice_index(dy, req.y0, req.y1, req.nh)
            inside = 0 <= i < req.nw and 0 <= j < req.nh
            cell = comp.cells[j][i] if inside else outside.setdefault((i, j), req.cell(i, j))
            ok = outcome[idx]
            cell.runs += 1
            cell.successes += ok
            comp.runs += 1
            if cell.covered:
                comp.runs_covered += 1
                comp.successes_covered += ok
            else:
                comp.successes_not_covered += ok
                result.run_covered[idx] = False
            _add_placement(result.derived, comparison, run_nodes[idx], req, i, j, inside, cell.covered)

        comp.outside = [outside[k] for k in sorted(outside, key=lambda key: (key[1], key[0]))]
        result.pairs.append(comp)
        not_covered = [c for row in comp.cells for c in row if c.sampled and not c.covered] + comp.outside
        if not_covered:
            runs = sum(c.runs for c in not_covered)
            failed = runs - sum(c.successes for c in not_covered)
            result.findings.append(
                Finding(
                    "Warning",
                    f"'{label}': {len(not_covered)} of {comp.sampled_cells} sampled relative cell(s) are not covered "
                    f"by the dataset ({runs} run(s), {failed} failed)",
                    [f"{label}/cell/({c.i}, {c.j})" for c in not_covered],
                    axis,
                )
            )
        for cell in (c for row in comp.cells for c in row if c.sampled and not c.covered):
            fill_targets.append(
                RelativeFillTarget(
                    label,
                    cell.i,
                    cell.j,
                    cell.dx_range,
                    cell.dy_range,
                    cell.episodes,
                    cell.needed,
                    cell.runs,
                    cell.runs - cell.successes,
                )
            )

    result.to_fill = sorted(fill_targets, key=lambda t: (-t.failed, -t.needed, t.pair_label, t.j, t.i))
    return result


def _add_placement(
    graph: Graph,
    comparison: URIRef,
    run: URIRef,
    req: _RelativeReq,
    i: int,
    j: int,
    inside: bool,
    covered: bool,
) -> None:
    placement = URIRef(f"{comparison}/rplacement/{run.rsplit('/', 1)[-1]}/{quote(req.pair_label, safe='')}")
    graph.add((comparison, CP.hasPlacement, placement))
    graph.add((placement, RDF.type, CP.RelativeRunPlacement))
    graph.add((placement, CP.ofRun, run))
    graph.add((placement, CP.ofRequirement, req.iri))
    graph.add((placement, CP.cellI, Literal(i, datatype=XSD.integer)))
    graph.add((placement, CP.cellJ, Literal(j, datatype=XSD.integer)))
    if inside:
        graph.add((placement, CP.inRelativeCell, URIRef(f"{req.grid}/cell/{j * req.nw + i}")))
    graph.add((placement, CP.covered, Literal(covered)))
