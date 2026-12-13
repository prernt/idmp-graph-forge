from collections import Counter
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest
from test_queries import INDEX, LABELS, PRODUCTS, QUERIES, SUBSTANCES

from forge.graph import build_graph
from forge.report import build_report, run_query, write_csv, write_report

APP = str(Path(__file__).parents[1] / "app" / "dashboard.py")


def test_dashboard_renders_every_tab(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    graph = build_graph(PRODUCTS, INDEX, SUBSTANCES, LABELS)
    (tmp_path / "graph").mkdir()
    graph.serialize(tmp_path / "graph" / "graph.ttl", format="turtle")
    results = {name: run_query(graph, q) for name, q in QUERIES.items()}
    for name, result in results.items():
        write_csv(tmp_path / "reports" / "queries" / f"{name}.csv", result)
    report = build_report(graph, list(QUERIES.values()), results, [], True, Counter())
    write_report(tmp_path / "reports" / "quality_report.json", report)
    monkeypatch.setenv("FORGE_DATA_DIR", str(tmp_path))

    app = AppTest.from_file(APP, default_timeout=30).run()

    assert not app.exception
    assert app.title[0].value == "IDMP Graph Forge"
    assert app.metric[0].value == "5"  # medicinal products
    app.button[0].click().run()  # run the saved SPARQL query
    assert not app.exception
    assert not app.error


def test_dashboard_explains_missing_report(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("FORGE_DATA_DIR", str(tmp_path))
    app = AppTest.from_file(APP, default_timeout=30).run()
    assert "forge report" in app.error[0].value
