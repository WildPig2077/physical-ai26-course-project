"""Relative Poses axis, dataset side: relative displacement cells, counts, and coverage tables."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from decimal import Decimal

from rdflib import RDF, XSD, Graph, Literal, URIRef

from ...graph import CP, index_literal
from ...grid import cell_edge, dec, lattice_index  # noqa: F401
from ...verifier import AxisCheck, ReportTable

RELATIVE_BOUNDS = (CP.deltaXMin, CP.deltaXMax, CP.deltaYMin, CP.deltaYMax)

REQUIREMENTS_QUERY = """
SELECT ?req ?src ?tgt ?grid ?x0 ?x1 ?y0 ?y1 ?nx ?ny ?min WHERE {
    ?dataset cp:hasGeneralizationAxis ?axis .
    ?axis cp:hasRequirement ?req .
    ?req a cp:RelativePositionRequirement ;
         cp:hasSourceObject ?srcObj ; cp:hasTargetObject ?tgtObj ;
         cp:minEpisodesPerCell ?min ; cp:hasRelativeArea ?area .
    ?srcObj cp:name ?src .
    ?tgtObj cp:name ?tgt .
    ?area cp:deltaXMin ?x0 ; cp:deltaXMax ?x1 ; cp:deltaYMin ?y0 ; cp:deltaYMax ?y1 ;
          cp:hasRelativeGrid ?grid .
    ?grid cp:numCellW ?nx ; cp:numCellH ?ny .
}
"""

REQUIRED_NAMES_QUERY = """
SELECT DISTINCT ?name WHERE {
    ?dataset cp:hasGeneralizationAxis ?axis .
    ?axis cp:hasRequirement ?req .
    ?req a cp:RelativePositionRequirement .
    { ?req cp:hasSourceObject ?obj . } UNION { ?req cp:hasTargetObject ?obj . }
    ?obj cp:name ?name .
}
"""


def expand_relative_cells(graph: Graph) -> None:
    """Normalize relative bounds to decimals and materialize cp:RelativeCell nodes."""
    for area in set(graph.subjects(RDF.type, CP.RelativeAreaConfiguration)):
        for prop in RELATIVE_BOUNDS:
            values = list(graph.objects(area, prop))
            value = values[0].toPython() if len(values) == 1 else None
            if isinstance(value, (int, float, Decimal)) and not isinstance(value, bool):
                graph.set((area, prop, Literal(Decimal(str(value)), datatype=XSD.decimal)))

    for grid in set(graph.subjects(RDF.type, CP.RelativeCoverageGrid)):
        try:
            nw, nh = int(graph.value(grid, CP.numCellW)), int(graph.value(grid, CP.numCellH))
        except (TypeError, ValueError):
            continue
        if nw < 1 or nh < 1:
            continue
        area = graph.value(None, CP.hasRelativeGrid, grid)
        bounds = [graph.value(area, p) for p in RELATIVE_BOUNDS] if area is not None else [None]
        base = str(grid) if isinstance(grid, URIRef) else f"urn:cp:rgrid:{grid}"
        for k in range(nw * nh):
            cell = URIRef(f"{base}/cell/{k}")
            graph.add((cell, RDF.type, CP.RelativeCell))
            graph.add((grid, CP.hasRelativeCell, cell))
            graph.add((cell, CP["index"], index_literal(k)))
            i, j = k % nw, k // nw
            graph.add((cell, CP.cellI, Literal(i, datatype=XSD.integer)))
            graph.add((cell, CP.cellJ, Literal(j, datatype=XSD.integer)))
            if None not in bounds:
                x0, x1, y0, y1 = (dec(v) for v in bounds)
                if x0 < x1 and y0 < y1:
                    for prop, value in (
                        (CP.cellDeltaXMin, cell_edge(x0, x1, nw, i)),
                        (CP.cellDeltaXMax, cell_edge(x0, x1, nw, i + 1)),
                        (CP.cellDeltaYMin, cell_edge(y0, y1, nh, j)),
                        (CP.cellDeltaYMax, cell_edge(y0, y1, nh, j + 1)),
                    ):
                        graph.add((cell, prop, Literal(value, datatype=XSD.decimal)))


def required_relative_names(graph: Graph, dataset: URIRef) -> set[str]:
    return {
        str(r.name)
        for r in graph.query(REQUIRED_NAMES_QUERY, initNs={"cp": CP}, initBindings={"dataset": dataset})
    }


def requirement_rows(graph: Graph, dataset: URIRef):
    return graph.query(REQUIREMENTS_QUERY, initNs={"cp": CP}, initBindings={"dataset": dataset})


def relative_cell_counts(graph: Graph, dataset: URIRef) -> dict[str, Counter]:
    """Requirement IRI -> Counter of episodes per relative cell index k = j * nw + i."""
    ep_positions: list[dict[str, tuple[Decimal, Decimal]]] = []
    for episode in graph.objects(dataset, CP.hasEpisode):
        pos_map: dict[str, tuple[Decimal, Decimal]] = {}
        for obj in graph.objects(episode, CP.hasTaskObject):
            p = graph.value(obj, CP.hasPosition)
            x, y = graph.value(p, CP.positionX), graph.value(p, CP.positionY)
            if x is not None and y is not None:
                pos_map[str(graph.value(obj, CP.name))] = (dec(x), dec(y))
        ep_positions.append(pos_map)

    counts: dict[str, Counter] = {}
    for row in requirement_rows(graph, dataset):
        x0, x1, y0, y1 = (dec(v) for v in (row.x0, row.x1, row.y0, row.y1))
        nw, nh = int(row.nx), int(row.ny)
        src, tgt = str(row.src), str(row.tgt)
        counter = counts.setdefault(str(row.req), Counter())
        if not (x0 < x1 and y0 < y1 and nw >= 1 and nh >= 1):
            continue
        for pos_map in ep_positions:
            if src not in pos_map or tgt not in pos_map:
                continue
            dx = pos_map[src][0] - pos_map[tgt][0]
            dy = pos_map[src][1] - pos_map[tgt][1]
            i, j = lattice_index(dx, x0, x1, nw), lattice_index(dy, y0, y1, nh)
            if 0 <= i < nw and 0 <= j < nh:
                counter[j * nw + i] += 1
    return counts


@dataclass
class RelativeCoverage:
    source_object: str
    target_object: str
    dx_range: tuple[float, float]
    dy_range: tuple[float, float]
    min_episodes_per_cell: int
    counts: list[list[int]]
    """counts[j][i]: episodes in column i (delta_x), row j (delta_y)."""

    @property
    def pair_label(self) -> str:
        return f"{self.source_object}->{self.target_object}"

    @property
    def file_stem(self) -> str:
        return f"{self.source_object}_to_{self.target_object}"

    @property
    def cells_covered(self) -> int:
        return sum(n >= self.min_episodes_per_cell for row in self.counts for n in row)

    @property
    def cells_total(self) -> int:
        return sum(len(row) for row in self.counts)


@dataclass
class RelativePositionCheck(AxisCheck):
    coverage: list[RelativeCoverage] = field(default_factory=list)

    def lines(self) -> list[str]:
        lines = []
        for t in self.coverage:
            lines.append(
                f"[{t.pair_label}] dx={t.dx_range[0]:.3f}..{t.dx_range[1]:.3f}  "
                f"dy={t.dy_range[0]:.3f}..{t.dy_range[1]:.3f}  "
                f"covered {t.cells_covered}/{t.cells_total} cells (>= {t.min_episodes_per_cell} each)"
            )
            lines.append("")
        return lines

    def tables(self) -> list[ReportTable]:
        rows = [
            [
                t.pair_label,
                f"{t.dx_range[0]:.3f} .. {t.dx_range[1]:.3f}",
                f"{t.dy_range[0]:.3f} .. {t.dy_range[1]:.3f}",
                f"{len(t.counts[0])} x {len(t.counts)}",
                f">= {t.min_episodes_per_cell}",
                f"{t.cells_covered}/{t.cells_total}",
                "met" if t.cells_covered == t.cells_total else "NOT met",
            ]
            for t in self.coverage
        ]
        return (
            [
                ReportTable(
                    "Relative Poses: dataset coverage",
                    ["Pair (source->target)", "dx (m)", "dy (m)", "Grid", "Episodes per cell", "Cells covered", "Status"],
                    rows,
                )
            ]
            if rows
            else []
        )


def check_relative_coverage(graph: Graph, dataset: URIRef, axis: str) -> RelativePositionCheck:
    counts = relative_cell_counts(graph, dataset)
    result = RelativePositionCheck(axis)
    for row in requirement_rows(graph, dataset):
        nx, ny = int(row.nx), int(row.ny)
        req_counts = counts.get(str(row.req), Counter())
        result.coverage.append(
            RelativeCoverage(
                source_object=str(row.src),
                target_object=str(row.tgt),
                dx_range=(float(row.x0), float(row.x1)),
                dy_range=(float(row.y0), float(row.y1)),
                min_episodes_per_cell=int(row.min),
                counts=[[req_counts[j * nx + i] for i in range(nx)] for j in range(ny)],
            )
        )
        for cell in graph.objects(row.grid, CP.hasRelativeCell):
            k = graph.value(cell, CP["index"])
            if k is not None:
                result.derived.add((cell, CP.episodeCount, index_literal(req_counts[int(k)])))
    result.coverage.sort(key=lambda t: t.pair_label)
    return result
