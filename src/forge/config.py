"""Source URLs and the substances in scope."""

EMA_MEDICINES_URL = "https://www.ema.europa.eu/en/documents/report/medicines-output-medicines-report_en.xlsx"
OPENFDA_NDC_URL = "https://api.fda.gov/drug/ndc.json"
# FDA substance registry (UNII codes and names), served through openFDA
OPENFDA_SUBSTANCE_URL = "https://api.fda.gov/other/substance.json"
SUBSTANCES = ["apixaban", "rivaroxaban", "sitagliptin", "empagliflozin", "dapagliflozin"]