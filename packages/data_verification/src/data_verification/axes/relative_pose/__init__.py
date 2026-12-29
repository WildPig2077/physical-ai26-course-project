"""Relative Poses axis (STAR-Gen VB-POSE extension): pairwise relative XY coverage between task objects."""

from __future__ import annotations

from rdflib import Graph, URIRef

from ...graph import CP
from ...verifier import AxisCheck, AxisComparison, Verifier
from .compare import compare_relative_position
from .coverage import check_relative_coverage, expand_relative_cells, required_relative_names
from .spec import todo_fields, value_range_errors, value_type_errors


class RelativePoseVerifier(Verifier):
    name = "relative_pose"
    axis_class = CP.RelativePoseAxis
    package = __name__

    def spec_errors(self, spec: Graph) -> list[str]:
        todo = todo_fields(spec)
        if todo:
            return ["Spec still has TODO values: " + ", ".join(todo)]
        errors = value_type_errors(spec) or value_range_errors(spec)
        if (
            not errors
            and any(spec.subjects(None, CP.RelativePoseAxis))
            and not any(spec.subjects(None, CP.RelativePositionRequirement))
        ):
            errors = ["Spec declares no cp:RelativePositionRequirement; nothing to check"]
        return errors

    def derive_spec(self, spec: Graph) -> None:
        expand_relative_cells(spec)

    def dataset_errors(self, graph: Graph, dataset: URIRef) -> list[str]:
        recorded = {str(n) for n in graph.objects(dataset, CP.recordedObject)}
        return [
            f"Dataset has no 'object_position.{name}' column, which the relative pose spec requires"
            for name in sorted(required_relative_names(graph, dataset) - recorded)
        ]

    def check(self, graph: Graph, dataset: URIRef) -> AxisCheck:
        return check_relative_coverage(graph, dataset, self.name)

    def compare(self, graph: Graph, rollout: URIRef, dataset: URIRef, comparison: URIRef) -> AxisComparison:
        return compare_relative_position(graph, rollout, dataset, comparison, self.name)
