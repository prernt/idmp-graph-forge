"""IDMP Graph Forge dashboard: a small data quality risk assessment.

Run with:  uv run streamlit run app/dashboard.py

Everything shown here comes from `forge report` (data/reports/) and, for the
SPARQL tab, the graph itself (data/graph/graph.ttl). Set FORGE_DATA_DIR to read
from another folder.
"""

import json
import os
import sys
from pathlib import Path
from typing import Any

import altair as alt
import pandas as pd
import streamlit as st
from rdflib import Graph

try:
    import forge  # noqa: F401
except ImportError:  # hosted without `pip install .`: use the code in src/ directly
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from forge.report import READINESS_FIELDS, Query, load_queries, run_query

DATA = Path(os.environ.get("FORGE_DATA_DIR", "data"))
REPORTS = DATA / "reports"

# fixed colours per region (validated categorical slots 1 and 2), never re-ordered
REGION_COLORS = alt.Scale(domain=["EU", "US"], range=["#257de0", "#f47230"])
SINGLE = "#257de0"
SEVERITY = {"high": "🔴 High", "medium": "🟠 Medium", "low": "🟡 Low"}

st.set_page_config(page_title="IDMP Graph Forge", page_icon="🧬", layout="wide")


@st.cache_data
def load_report() -> dict[str, Any]:
    report: dict[str, Any] = json.loads(
        (REPORTS / "quality_report.json").read_text(encoding="utf-8")
    )
    return report


@st.cache_data
def load_csv(name: str) -> pd.DataFrame:
    return pd.read_csv(REPORTS / "queries" / f"{name}.csv")


@st.cache_resource
def load_graph() -> Graph | None:
    path = DATA / "graph" / "graph.ttl"
    return Graph().parse(path) if path.exists() else None


def bar(
    df: pd.DataFrame,
    x: str,
    y: str,
    *,
    color: str | None = None,
    x_title: str = "",
    fmt: str = "d",
) -> alt.LayerChart:
    """Horizontal bars with the value written at the end of each bar.

    The label means a 0% bar still shows "0", instead of looking like missing data.
    """
    enc: dict[str, Any] = {
        "x": alt.X(f"{x}:Q", title=x_title, axis=alt.Axis(format=fmt, grid=False)),
        "y": alt.Y(f"{y}:N", sort="-x", title=None, axis=alt.Axis(labelLimit=320)),
        "tooltip": list(df.columns),
    }
    if color:
        enc["color"] = alt.Color(f"{color}:N", scale=REGION_COLORS, title="Region")
        enc["yOffset"] = alt.YOffset(f"{color}:N")
    base = alt.Chart(df).encode(**enc)
    bars = base.mark_bar(cornerRadiusEnd=4, color=SINGLE)
    labels = base.mark_text(align="left", dx=4, color="#666666").encode(
        text=alt.Text(f"{x}:Q", format=fmt), color=alt.value("#666666")
    )
    return alt.layer(bars, labels).configure_view(stroke=None)


if not (REPORTS / "quality_report.json").exists():
    st.error(
        f"No report in {REPORTS}. Run `uv run forge build-graph` and "
        "`uv run forge report` first."
    )
    st.stop()

report = load_report()
graph_info = report["graph"]

st.title("IDMP Graph Forge")
st.caption(
    "A data quality risk assessment of public EMA and FDA product data for five "
    "substances, mapped to the IDMP Ontology (IDMP-O) and checked with SHACL and SPARQL. "
    f"Report generated {report['generated_at']}."
)

risk_tab, market_tab, substance_tab, php_tab, sparql_tab = st.tabs(
    [
        "Risk assessment",
        "Market",
        "Substances & combinations",
        "Pharmaceutical products",
        "Ask the graph (SPARQL)",
    ]
)

with risk_tab:
    cols = st.columns(6)
    cols[0].metric("Medicinal products", graph_info["medicinal_products"])
    cols[1].metric("Pharmaceutical products", graph_info["pharmaceutical_products"])
    cols[2].metric("Substances", graph_info["substances"])
    cols[3].metric("RDF triples", f"{graph_info['triples']:,}")
    cols[4].metric("SHACL violations", report["shacl"]["violations"])
    cols[5].metric("Records quarantined", report["quarantine"]["total"])

    st.subheader("EMA PMS readiness")
    ready = report["pms_readiness"]
    score_cols = st.columns(len(ready) or 1)
    for col, (region, values) in zip(score_cols, ready.items(), strict=False):
        col.metric(
            f"{region} readiness score",
            f"{values['score']}%",
            help=f"Average of the four checks below, over {values['products']} products",
        )
    readiness_rows = [
        {"Region": region, "Check": label, "Complete (%)": values[field]}
        for region, values in ready.items()
        for field, label in READINESS_FIELDS.items()
    ]
    if readiness_rows:
        chart = bar(
            pd.DataFrame(readiness_rows),
            "Complete (%)",
            "Check",
            color="Region",
            x_title="% of products",
            fmt=".0f",
        )
        st.altair_chart(chart, use_container_width=True)

    st.subheader("Risks")
    risks = pd.DataFrame(report["risks"])
    if risks.empty:
        st.success("No risks found.")
    else:
        risks["severity"] = risks["severity"].map(SEVERITY)
        st.dataframe(risks, hide_index=True, use_container_width=True)

    st.subheader("Why records were quarantined")
    reasons = pd.DataFrame(
        list(report["quarantine"]["by_reason"].items()), columns=["Reason", "Records"]
    )
    if not reasons.empty:
        st.altair_chart(bar(reasons, "Records", "Reason"), use_container_width=True)

    with st.expander("SHACL results"):
        st.dataframe(
            pd.DataFrame(report["shacl"]["by_message"]),
            hide_index=True,
            use_container_width=True,
        )

with market_tab:
    st.subheader("Products per substance")
    st.caption("Salts are counted under their parent substance (ISO 11238).")
    by_substance = load_csv("01_products_by_substance")
    if not by_substance.empty:
        st.altair_chart(
            bar(
                by_substance,
                "products",
                "substance",
                color="region",
                x_title="Products",
            ),
            use_container_width=True,
        )
    left, right = st.columns(2)
    with left:
        st.subheader("On the market in both EU and US")
        st.dataframe(
            load_csv("02_eu_us_overlap"), hide_index=True, use_container_width=True
        )
    with right:
        st.subheader("Top marketing authorisation holders")
        st.dataframe(
            load_csv("07_top_holders"), hide_index=True, use_container_width=True
        )

with substance_tab:
    st.subheader("Ingredients with no registered substance (no UNII)")
    st.caption("The data steward's work list.")
    st.dataframe(
        load_csv("05_unverified_ingredients"), hide_index=True, use_container_width=True
    )
    st.subheader("Salt forms and their parent substance")
    st.dataframe(load_csv("04_salt_forms"), hide_index=True, use_container_width=True)
    st.subheader("Combination products")
    combos = load_csv("08_combination_products")
    search = st.text_input("Filter by product or ingredient", "")
    if search:
        text = combos["product_name"].str.cat(combos["ingredients"], sep=" ")
        combos = combos[text.str.contains(search, case=False, regex=False)]
    st.dataframe(combos, hide_index=True, use_container_width=True)

with php_tab:
    st.subheader("Pharmaceutical products sold under more than one name")
    st.caption(
        "ISO 11616: the same substances, strengths and dose form make one "
        "pharmaceutical product, whatever the brand or company."
    )
    shared = load_csv("03_shared_pharmaceutical_products")
    if not shared.empty:
        top = shared.head(15)
        st.altair_chart(
            bar(
                top, "products", "pharmaceutical_product", x_title="Medicinal products"
            ),
            use_container_width=True,
        )
    st.dataframe(shared, hide_index=True, use_container_width=True)

with sparql_tab:
    graph = load_graph()
    if graph is None:
        st.info("data/graph/graph.ttl not found: run `uv run forge build-graph`.")
    else:
        queries = {q.name: q for q in load_queries()}
        name = st.selectbox("Start from a saved query", list(queries))
        st.caption(queries[name].question)
        sparql = st.text_area("SPARQL", queries[name].sparql, height=320)
        if st.button("Run query"):
            try:
                query = Query(name="custom", question="", sparql=sparql)
                result = run_query(graph, query)
                st.dataframe(
                    pd.DataFrame(result.rows, columns=result.columns),
                    hide_index=True,
                    use_container_width=True,
                )
            except Exception as exc:  # noqa: BLE001 - any SPARQL error is shown, not raised
                st.error(f"Query failed: {exc}")
