"""Run the SPARQL queries and turn the answers into a data quality report.

Each query lives in src/forge/queries/*.rq and starts with a '# Question:' line, so
the business question travels with the SPARQL. The report is plain JSON so the
dashboard (milestone 5) can read it without knowing any SPARQL.
"""

import csv
import json
from collections import Counter
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from rdflib import Graph, Literal
from rdflib.namespace import RDF
from rdflib.query import ResultRow
from rdflib.term import Node

from forge.graph import MPRD, SUB
from forge.model import QuarantineRecord

QUERY_DIR = Path(__file__).parent / "queries"

# fields EMA PMS needs, as named in 06_pms_readiness.rq
READINESS_FIELDS = {
    "with_dose_form": "a dose form",
    "with_strength": "a strength on every ingredient",
    "with_verified_substance": "a UNII on every ingredient",
    "with_pharmaceutical_product": "a pharmaceutical product (ISO 11616)",
}


@dataclass
class Query:
    name: str
    question: str
    sparql: str


@dataclass
class QueryResult:
    columns: list[str]
    rows: list[dict[str, Any]]


def load_queries(folder: Path = QUERY_DIR) -> list[Query]:
    """Every .rq file in the folder, in file-name order."""
    queries = []
    for path in sorted(folder.glob("*.rq")):
        text = path.read_text(encoding="utf-8")
        lines = [ln for ln in text.splitlines() if ln.startswith("# Question:")]
        question = lines[0].removeprefix("# Question:").strip() if lines else ""
        queries.append(Query(name=path.stem, question=question, sparql=text))
    return queries


def to_python(term: Node | None) -> Any:
    """Literal("5", xsd:integer) -> 5; an IRI stays a string."""
    if term is None:
        return None
    if isinstance(term, Literal):
        return term.toPython()
    return str(term)


def run_query(graph: Graph, query: Query) -> QueryResult:
    """Run one query; RDF terms become plain Python values (str, int, Decimal)."""
    result = graph.query(query.sparql)
    columns = [str(v) for v in result.vars or []]
    rows = []
    for row in result:
        assert isinstance(row, ResultRow)
        rows.append({c: to_python(row[c]) for c in columns})
    return QueryResult(columns=columns, rows=rows)


def write_csv(path: Path, result: QueryResult) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=result.columns)
        writer.writeheader()
        writer.writerows(result.rows)


def readiness(rows: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """Rows of 06_pms_readiness -> {region: {products, field: percent, ..., score}}."""
    out: dict[str, dict[str, Any]] = {}
    for row in rows:
        total = int(row["products"])
        pct = {
            f: round(100 * int(row[f]) / total, 1) if total else 0.0
            for f in READINESS_FIELDS
        }
        out[str(row["region"])] = {
            "products": total,
            **pct,
            "score": round(sum(pct.values()) / len(pct), 1),
        }
    return out


def find_risks(
    results: dict[str, QueryResult],
    ready: dict[str, dict[str, Any]],
    quarantine: list[QuarantineRecord],
) -> list[dict[str, Any]]:
    """Turn query answers into a short, ranked list of findings."""
    risks: list[dict[str, Any]] = []
    for region, values in ready.items():
        for field, label in READINESS_FIELDS.items():
            pct = values[field]
            # missing UNIIs are reported once below, ingredient by ingredient
            if pct < 100 and field != "with_verified_substance":
                missing = round(values["products"] * (100 - pct) / 100)
                risks.append(
                    {
                        "severity": "high" if pct < 50 else "medium",
                        "region": region,
                        "finding": f"{missing} of {values['products']} products "
                        f"lack {label} ({pct}% complete)",
                        "evidence": "queries/06_pms_readiness.csv",
                    }
                )

    unverified = results["05_unverified_ingredients"].rows
    if unverified:
        risks.append(
            {
                "severity": "high",
                "region": ", ".join(sorted({str(r["region"]) for r in unverified})),
                "finding": f"{len(unverified)} ingredient(s) not linked to a "
                "registered substance (no UNII)",
                "evidence": "queries/05_unverified_ingredients.csv",
            }
        )

    invalid = Counter(q.region for q in quarantine if q.kind == "invalid")
    for region, n in sorted(invalid.items()):
        risks.append(
            {
                "severity": "medium",
                "region": region,
                "finding": f"{n} source records could not be loaded "
                "(unreadable strength, unmapped dose form, ...)",
                "evidence": "data/staging/quarantine.jsonl",
            }
        )

    order = {"high": 0, "medium": 1, "low": 2}
    return sorted(risks, key=lambda r: (order[r["severity"]], r["region"]))


def build_report(
    graph: Graph,
    queries: list[Query],
    results: dict[str, QueryResult],
    quarantine: list[QuarantineRecord],
    shacl_conforms: bool,
    shacl_counts: Counter[tuple[str, str]],
) -> dict[str, Any]:
    """Everything the dashboard needs, in one JSON-friendly dict."""
    ready = readiness(results["06_pms_readiness"].rows)
    severities = Counter(sev for sev, _ in shacl_counts.elements())
    return {
        "generated_at": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "graph": {
            "triples": len(graph),
            "medicinal_products": len(set(graph.subjects(RDF.type, MPRD.MedicinalProduct))),
            "pharmaceutical_products": len(
                set(graph.subjects(RDF.type, MPRD.PharmaceuticalProduct))
            ),
            "substances": len(set(graph.subjects(RDF.type, SUB.Substance))),
        },
        "quarantine": {
            "total": len(quarantine),
            "by_kind": dict(Counter(q.kind for q in quarantine)),
            "by_reason": dict(Counter(q.reason for q in quarantine).most_common()),
        },
        "shacl": {
            "conforms": shacl_conforms,
            "violations": severities["Violation"],
            "warnings": severities["Warning"],
            "by_message": [
                {"severity": sev, "message": msg, "count": n}
                for (sev, msg), n in shacl_counts.most_common()
            ],
        },
        "pms_readiness": ready,
        "risks": find_risks(results, ready, quarantine),
        "queries": [
            {
                "name": q.name,
                "question": q.question,
                "rows": len(results[q.name].rows),
                "file": f"queries/{q.name}.csv",
            }
            for q in queries
        ],
    }


def write_report(path: Path, report: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    # default=str turns Decimal strength values into text
    path.write_text(json.dumps(report, indent=2, default=str), encoding="utf-8")
