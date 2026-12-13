"""Check the graph against the SHACL shapes and summarise the results."""

from collections import Counter

from pyshacl import validate
from rdflib import Graph, Namespace
from rdflib.namespace import RDF

SH = Namespace("http://www.w3.org/ns/shacl#")


def check(data: Graph, shapes: Graph) -> tuple[bool, Graph, Counter[tuple[str, str]]]:
    """Return (conforms, report graph, count of results by (severity, message))."""
    conforms, report, _ = validate(data, shacl_graph=shapes, allow_warnings=True)
    assert isinstance(report, Graph)
    counts: Counter[tuple[str, str]] = Counter()
    for result in report.subjects(RDF.type, SH.ValidationResult):
        severity = str(report.value(result, SH.resultSeverity)).split("#")[-1]
        message = str(report.value(result, SH.resultMessage))
        counts[(severity, message)] += 1
    return bool(conforms), report, counts
