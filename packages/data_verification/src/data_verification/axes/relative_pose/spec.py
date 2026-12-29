"""Relative pose spec validation checks that stop ``verify`` early."""

from __future__ import annotations

from decimal import Decimal

from rdflib import RDF, Graph

from ...graph import CP
from ...spec_template import todo_fields as _todo_fields
from ...spec_template import value_type_errors as _value_type_errors

_NUMBER_FIELDS = [CP.deltaXMin, CP.deltaXMax, CP.deltaYMin, CP.deltaYMax]
_WHOLE_FIELDS = [CP.numCellW, CP.numCellH, CP.minEpisodesPerCell]


def requirement_pair_label(graph: Graph, node) -> str | None:
    """'source->target' label for the RelativePositionRequirement owning ``node``."""
    if (None, CP.hasRelativeGrid, node) in graph:
        node = graph.value(None, CP.hasRelativeGrid, node)
    if (None, CP.hasRelativeArea, node) in graph:
        node = graph.value(None, CP.hasRelativeArea, node)
    src_obj = graph.value(node, CP.hasSourceObject)
    tgt_obj = graph.value(node, CP.hasTargetObject)
    src = graph.value(src_obj, CP.name) if src_obj is not None else None
    tgt = graph.value(tgt_obj, CP.name) if tgt_obj is not None else None
    if src is not None and tgt is not None:
        return f"{src}->{tgt}"
    return None


def todo_fields(graph: Graph) -> list[str]:
    return _todo_fields(graph, lambda node: requirement_pair_label(graph, node))


def value_type_errors(graph: Graph) -> list[str]:
    return _value_type_errors(graph, _NUMBER_FIELDS, _WHOLE_FIELDS, lambda node: requirement_pair_label(graph, node))


def value_range_errors(graph: Graph) -> list[str]:
    errors: list[str] = []
    for req in set(graph.subjects(RDF.type, CP.RelativePositionRequirement)):
        src_obj = graph.value(req, CP.hasSourceObject)
        tgt_obj = graph.value(req, CP.hasTargetObject)
        src = str(graph.value(src_obj, CP.name)) if src_obj is not None and graph.value(src_obj, CP.name) is not None else None
        tgt = str(graph.value(tgt_obj, CP.name)) if tgt_obj is not None and graph.value(tgt_obj, CP.name) is not None else None
        if src is not None and tgt is not None and src == tgt:
            errors.append(f"{src}->{tgt}: source and target objects must be distinct")

    for area in set(graph.subjects(CP.deltaXMin, None)) | set(graph.subjects(CP.deltaXMax, None)):
        vals = [graph.value(area, prop) for prop in _NUMBER_FIELDS]
        if None in vals:
            continue
        x0, x1, y0, y1 = (Decimal(str(v.toPython())) for v in vals)
        if not (x0 < x1 and y0 < y1):
            label = requirement_pair_label(graph, area) or area
            errors.append(
                f"{label}: relative area is empty: deltaXMin must be < deltaXMax and deltaYMin < deltaYMax, "
                f"got dx {x0}..{x1}, dy {y0}..{y1}"
            )

    for prop, field_name in ((CP.numCellW, "numCellW"), (CP.numCellH, "numCellH"), (CP.minEpisodesPerCell, "minEpisodesPerCell")):
        for subject, value in graph.subject_objects(prop):
            if int(value.toPython()) < 1:
                label = requirement_pair_label(graph, subject) or subject
                errors.append(f"{label}: {field_name} must be at least 1, got {value}")

    return sorted(errors)
