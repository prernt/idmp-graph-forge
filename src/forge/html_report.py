"""One self-contained HTML page of the quality report.

No JavaScript and no external files, so it opens offline, prints well and can be
attached to an email. The dashboard is for exploring; this page is for sharing.
"""

from html import escape
from typing import Any

from forge.report import READINESS_FIELDS, QueryResult

EU, US = "#257de0", "#f47230"  # same region colours as the dashboard
SEVERITY = {"high": ("●", "#dc3c3d", "High"), "medium": ("●", "#f18a59", "Medium")}

CSS = """
body { font-family: system-ui, -apple-system, "Segoe UI", sans-serif; color: #191919;
       max-width: 960px; margin: 40px auto; padding: 0 24px; line-height: 1.45; }
h1 { margin-bottom: 4px; } h2 { margin-top: 40px; border-bottom: 1px solid #e5e5e5;
     padding-bottom: 6px; }
.muted { color: #666; font-size: 14px; }
.tiles { display: grid; grid-template-columns: repeat(auto-fit, minmax(140px, 1fr));
         gap: 12px; margin: 24px 0; }
.tile { border: 1px solid #e5e5e5; border-radius: 8px; padding: 12px 14px; }
.tile b { display: block; font-size: 26px; } .tile span { color: #666; font-size: 13px; }
table { border-collapse: collapse; width: 100%; font-size: 14px; }
th, td { text-align: left; padding: 6px 8px; border-bottom: 1px solid #eee;
         vertical-align: top; }
th { color: #666; font-weight: 600; } td.num { text-align: right; white-space: nowrap; }
.bar { display: flex; align-items: center; gap: 6px; margin: 2px 0; font-size: 13px; }
.bar i { display: inline-block; height: 10px; border-radius: 0 4px 4px 0; min-width: 2px; }
.key i { display: inline-block; width: 10px; height: 10px; margin: 0 4px 0 12px; }
@media print { body { margin: 0; } h2 { break-after: avoid; } }
"""


def _bar(value: float, maximum: float, color: str, label: str) -> str:
    width = 0.0 if maximum == 0 else 260 * value / maximum
    return (
        f'<div class="bar"><i style="width:{width:.0f}px;background:{color}"></i>'
        f"{escape(label)}</div>"
    )


def _table(result: QueryResult, limit: int = 15) -> str:
    if not result.rows:
        return '<p class="muted">None found.</p>'
    head = "".join(f"<th>{escape(c.replace('_', ' '))}</th>" for c in result.columns)
    body = ""
    for row in result.rows[:limit]:
        cells = ""
        for c in result.columns:
            v = row[c]
            cls = ' class="num"' if isinstance(v, int | float) else ""
            cells += f"<td{cls}>{escape('' if v is None else str(v))}</td>"
        body += f"<tr>{cells}</tr>"
    more = len(result.rows) - limit
    note = (
        f'<p class="muted">… and {more} more rows in the CSV.</p>' if more > 0 else ""
    )
    return f"<table><tr>{head}</tr>{body}</table>{note}"


def render_html(report: dict[str, Any], results: dict[str, QueryResult]) -> str:
    g, ready = report["graph"], report["pms_readiness"]
    tiles = [
        (g["medicinal_products"], "medicinal products"),
        (g["pharmaceutical_products"], "pharmaceutical products"),
        (g["substances"], "substances"),
        (f"{g['triples']:,}", "RDF triples"),
        (report["shacl"]["violations"], "SHACL violations"),
        (report["quarantine"]["total"], "records quarantined"),
    ]
    tiles_html = "".join(
        f'<div class="tile"><b>{escape(str(v))}</b><span>{escape(t)}</span></div>'
        for v, t in tiles
    )

    score_tiles = "".join(
        f'<div class="tile"><b>{v["score"]}%</b><span>{escape(region)} readiness, '
        f"{v['products']} products</span></div>"
        for region, v in ready.items()
    )
    colors = {"EU": EU, "US": US}
    readiness_rows = ""
    for field, label in READINESS_FIELDS.items():
        bars = "".join(
            _bar(v[field], 100, colors.get(region, EU), f"{region} {v[field]:.0f}%")
            for region, v in ready.items()
        )
        readiness_rows += f"<tr><td>{escape(label)}</td><td>{bars}</td></tr>"

    risks = "".join(
        f'<tr><td style="white-space:nowrap"><span style="color:{SEVERITY[r["severity"]][1]}">'
        f"{SEVERITY[r['severity']][0]}</span> {SEVERITY[r['severity']][2]}</td>"
        f"<td>{escape(r['region'])}</td><td>{escape(r['finding'])}</td></tr>"
        for r in report["risks"]
        if r["severity"] in SEVERITY
    )

    by_substance: dict[str, dict[str, int]] = {}
    for row in results["01_products_by_substance"].rows:
        by_substance.setdefault(str(row["substance"]), {})[str(row["region"])] = int(
            row["products"]
        )
    top = max((n for d in by_substance.values() for n in d.values()), default=0)
    substance_rows = "".join(
        f"<tr><td>{escape(s)}</td><td>"
        + "".join(
            _bar(d.get(r, 0), top, colors[r], f"{r} {d.get(r, 0)}")
            for r in ("EU", "US")
        )
        + "</td></tr>"
        for s, d in sorted(by_substance.items())
    )

    reasons = report["quarantine"]["by_reason"]
    top_reason = max(reasons.values(), default=0)
    reason_rows = "".join(
        f"<tr><td>{escape(k)}</td><td>{_bar(n, top_reason, EU, str(n))}</td></tr>"
        for k, n in reasons.items()
    )

    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>IDMP data quality risk assessment</title><style>{CSS}</style></head>
<body>
<h1>IDMP data quality risk assessment</h1>
<p class="muted">Public EMA and openFDA product data, mapped to the IDMP Ontology (IDMP-O),
validated with SHACL and analysed with SPARQL. Generated {escape(report["generated_at"])}
by <a href="https://github.com/prernt/idmp-graph-forge">IDMP Graph Forge</a>.</p>
<div class="tiles">{tiles_html}</div>

<h2>EMA PMS readiness</h2>
<p class="muted">Share of products that have what EMA's Product Management Service needs.</p>
<div class="tiles">{score_tiles}</div>
<p class="key muted"><i style="background:{EU}"></i>EU<i style="background:{US}"></i>US</p>
<table><tr><th>Check</th><th>% of products</th></tr>{readiness_rows}</table>

<h2>Risks</h2>
<table><tr><th>Severity</th><th>Region</th><th>Finding</th></tr>{risks}</table>

<h2>Products per substance</h2>
<p class="muted">Salts are counted under their parent substance (ISO 11238).</p>
<table><tr><th>Substance</th><th>Products</th></tr>{substance_rows}</table>

<h2>Ingredients with no registered substance (no UNII)</h2>
{_table(results["05_unverified_ingredients"])}

<h2>Pharmaceutical products sold under more than one name</h2>
<p class="muted">ISO 11616: same substances, strengths and dose form.</p>
{_table(results["03_shared_pharmaceutical_products"], limit=10)}

<h2>Why records were quarantined</h2>
<table><tr><th>Reason</th><th>Records</th></tr>{reason_rows}</table>

<p class="muted" style="margin-top:40px">Sources: EMA medicine data, openFDA NDC and
Substance APIs. Public data only, for demonstration. Not affiliated with EMA, FDA or the
Pistoia Alliance.</p>
</body></html>
"""
