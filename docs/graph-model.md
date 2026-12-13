# Graph model

The graph uses **classes from the IDMP Ontology (IDMP-O)** by the Pistoia Alliance, so every node
says what it is in IDMP terms. Links between nodes use a small project vocabulary (`forge:`),
because IDMP-O's own properties model far more detail (roles, basis of strength, authorisations)
than this project has data for. Replacing `forge:` properties with IDMP-O ones is the next step.

## Namespaces

| Prefix | IRI | What |
| --- | --- | --- |
| `mprd:` | `https://spec.pistoiaalliance.org/idmp/ontology/ISO/ISO11615-MedicinalProducts/` | IDMP-O, ISO 11615 |
| `sub:` | `https://spec.pistoiaalliance.org/idmp/ontology/ISO/ISO11238-Substances/` | IDMP-O, ISO 11238 |
| `forge:` | `https://github.com/prernt/idmp-graph-forge/vocab#` | project vocabulary |
| `id:` | `https://github.com/prernt/idmp-graph-forge/id/` | data (instances) |

## Nodes

| Node | IDMP-O class | IRI pattern | Notes |
| --- | --- | --- | --- |
| Medicinal product | `mprd:MedicinalProduct` | `id:product/{region}/{source id}` | EMA product number or FDA NDC |
| Pharmaceutical product | `mprd:PharmaceuticalProduct` | `id:pharmaceutical-product/{substance}-{strength}-per-{unit}-{dose form}` | shared across brands and regions |
| Ingredient | `sub:ActiveIngredientRole` | `{product}/ingredient/{n}` | the role a substance plays in a product |
| Strength | `mprd:Strength` | `{ingredient}/strength` | value, unit, per |
| Substance | `sub:Substance` | `id:substance/{UNII}` | salts link to their base with `sub:hasParentSubstance` |
| Holder | `mprd:MarketingAuthorizationHolder` | `id:organisation/{name}` | |

IRIs are built only from source identifiers, so re-running the pipeline gives the same IRIs.

## Provenance

Every medicinal product has `forge:sourceFile`, `forge:sourceRecord` and `forge:snapshot`,
so each fact can be traced back to one raw file with a checksum.

## Validation (SHACL)

`src/forge/shapes/shapes.ttl` holds the rules.
- **Violation:** the graph is wrong (no name, unknown region, no ingredient, no source file,
  bad strength value). The build fails.
- **Warning:** the data is incomplete (no dose form, no strength, ingredient without UNII).
  These are the PMS-readiness gaps, mostly EU products whose details are in the SmPC.
