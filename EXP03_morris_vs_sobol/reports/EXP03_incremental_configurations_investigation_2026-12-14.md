# EXP03: effort to process configurations incrementally instead of holding all in memory (2026-12-14, audited)

Request: Samira Khraiwesh, email 2026-12-14 13:19 — keep the current maxima for now; investigate the effort to process the configurations incrementally, and whether COMA could overcome the memory limit. Basis: code at 9ec6516 (cloud workspace checkout) and batch-5 measurements. Independent audit 2026-12-14 (two rounds): first draft corrected (the peak is in the EXP03 wrapper's verification, not in configuration generation); this version passed the re-check with its fixes applied.

## 1. Where the memory goes (measured + code)
- ACR N128 with gateways (batch 5, job start 15:54:13 UTC, 5-s system-wide memory samples): ramps before the simulation of 6.2 GB (+4–34 s), 5.35 GB (+44–69 s), **10.96 GB (+79–109 s)**, 6.07 GB (+120–145 s); then ≈ 1.0 GB, a 1.3–2.1 GB plateau during simulation, and a 6.3 GB ramp at the end (+1,380 s).
- These ramps are the EXP03 **wrapper** (`experiments/EXP03_morris_vs_sobol/run_job.py`), which reads every configuration file into one Python dictionary to check and compare them: `verify_preflight` for the with-gateway job (1,024 configurations) and the without-gateway job (896), `validate_matched_design` holding both at once (1,920 configurations, ≈ 5.5 MB each in memory → ≈ 11 GB), `verify_preflight` again inside `simulate_recoverable`, and `load_samples` again after the simulation. The standalone pair check (10.46 GB) and `prepare_extension.py` (8.9 GB, holding 512 + 1,024 configurations) peak in the same way.
- The backend generation subprocess (`run_configuration_g.py` → `run_simulation_pipeline`) peaked at only ≈ 1.8 GB system-wide at N128 (≈ 1.0 GB at N32, 1.35 GB at N64; incl. ≈ 0.4 GB baseline): `write_all_samples_to_json_files` already writes one chunk at a time; only `convert_samples` holds the converted parameter tables of all samples. Generation runs twice per job (preflight, and again at simulation start, where each regenerated configuration is hash-checked).
- Hence: the limit comes from how the wrapper verifies configurations (all held at once), not from the simulator.

## 2. Is per-file / per-chunk processing safe?
- Configuration G conversion is per sample: `run_simulation_pipeline` uses `calendar_rescaling_mode="corrected"`; cross-sample min/max exists only in the legacy "original" mode (Configuration A); gateway and resource-number conversions (`convert_resource_numbers_g`) are per sample.
- `prepare_extension.py` checks the design prefix, full configuration equality and hash equality of the reused samples; all extensions so far (BPIC 2012 N4→N1024, ACR N16→N128, BPIC 2017 N16→N512) passed, i.e. a sample's configuration does not depend on the other samples.
- Note: `configuration_g_diagnostics.json` aggregates across samples and is a preflight artifact; it must stay byte-identical.

## 3. What would have to change
1. **Required (wrapper):** read one configuration file at a time and compare per sample (content and hash) instead of loading all configurations — in `validate_preflight`/`verify_preflight`, `validate_matched_design` (compares the shared fields of the with- and without-gateway configurations), `prepare_extension.py` (compares whole configurations) and the post-simulation check. Same checks, same pass/fail results; only the memory use changes.
2. Optional (backend): convert samples block by block. With the wrapper fixed, generation alone is extrapolated (from three points, N32–N128) to ≈ 8–10 GB at ACR N1024 — below the VM's 17.5 GB, so probably not needed for N1024 (to be measured).
3. No change to sampling, conversion formulas, simulation or analysis.
4. Any change, including a wrapper-only change, gives new recovery identities (see §5).

## 4. How it would be verified (mostly without simulations)
- Run the new verification code on the existing 9ec6516 stages (ACR N128, BPIC 2017 N512, BPIC 2012 N1024): identical pass/fail results and identical configuration hashes; no simulation needed.
- Measure peak memory on ACR N256 (preflight + pair check, generate-only).
- Small simulation regression (as for the fixes branch, e.g. N16) showing identical results.

## 5. Important consequence: reuse of existing results
- The recovery identity of every record includes the package manifest hash (covers the EXP03 files), the SHA-256 of every backend and EXP01 source file, the exact Python environment (`sys.version`, pip freeze, platform), the job/manifest hashes (job files store absolute paths), the design and preflight artifact hashes, seeds and model hashes. By design (protocol: "no historical cross-version recovery import is implied"), any code change gives new identities: existing 9ec6516 records cannot be extended automatically.
- Hence, with new code, a larger ladder starts again from N16: ACR N16→N1024 = 15,360 simulations (≈ 12.4 h of simulation plus overhead), BPIC 2017 = 15,360 (≈ 10.7–11.1 h), instead of only the missing 13,440 / 7,680. A verified cross-version reuse would be extra work and a protocol deviation.
- Doğukan's Morris runs use the existing version → separate branch (as for the fixes).
- Disk: configurations are stored on disk (ACR N128 stage 7.2 GB) → ACR N1024 ≈ 58 GB for that stage alone; a full ACR ladder N256→N1024 would add ≈ 101 GB, which does not fit next to the other data (≈ 99 GB free after seeds 200/300) → earlier rungs must be compressed (allowed if restorable), or only selected rungs kept.

## 6. COMA instead (no code change)
- With the current code, ACR N1024 needs ≈ 84–88 GB RAM (×2 per doubling from the 10.96 GB system-wide peak of the pair/preflight verification at N128); BPIC 2017 N1024 ≈ 18 GB. A COMA node with ≥ 96–128 GB would suffice for ACR, any node ≥ 32 GB for BPIC 2017.
- Reusing the existing LRZ stages on COMA requires the identical environment and identical absolute paths (part of the identity). Otherwise the ladder starts again from N16 there too.
- Unknown until access: node memory, scheduler limits, storage.

## 7. Comparison
| Option | Code change | Reuse of existing seed-100 results | Simulations to reach N1024 (ACR / BPIC 2017) | Main risks |
|---|---|---|---|---|
| A. Keep maxima (current decision) | none | n/a | 0 | C3 not reached (reported as finding) |
| B. Per-file verification in the wrapper, LRZ | wrapper only (separate branch) | no (new identity) | 15,360 / 15,360 | must prove identical checks; disk (compression needed for ACR) |
| C. COMA, current code | none | only with identical environment and paths | 13,440 / 7,680 with reuse, else 15,360 / 15,360 | access, node memory, path/environment identity |
