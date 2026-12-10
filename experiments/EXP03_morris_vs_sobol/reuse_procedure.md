# Reuse verification procedure — not yet automated

Historical results must remain in their original location. Do not copy or
edit a recovery record's identity to make it look like a different job.

For each prospective source/target pair:

1. Verify complete original preflight manifests, saved designs, source
   package and dependency/environment fingerprints, model file hashes,
   KPI implementation and transformation settings.
2. Verify target preflight artifacts and their provenance independently.
   Compare exact latent coordinates in correct sample order and the full
   ordered generated JSON configuration for every candidate sample.
3. Check method, groups, calendar and allocation seeds, simulator and
   software, requested cases, seed schedule and replication identity.
4. Reconstruct the original recovery identity from its authenticated
   preflight and validate each record using the existing recovery validator.
   Verify completeness, diagnostics and the corresponding KPI records.
5. Record a separate audit trail containing both identities and mappings.
   Only use a result in offline analysis when every applicable check passes.
   If any field is absent or different, classify it as incompatible or
   unverifiable; do not infer compatibility from a filename or seed alone.

Sample prefixes, exact configurations and matching environments are necessary
but not sufficient to move or import a record. The current development
package supports validated within-EXP03 sample-size and replication
extensions, but does not implement cross-experiment recovery imports.
Existing EXP02 records may be analyzed in their original job context; no
cross-experiment record adoption is supported.
