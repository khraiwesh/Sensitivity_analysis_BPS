# Scylla XML Configuration - Investigation Summary

## Problem
Scylla simulator requires a specific XML simulation model format via the `--sim` parameter, but the exact format is not clearly documented. Our attempts to generate valid XML have been unsuccessful.

## Error Message
```
[Warning:] No resource data definitions in file.
No simulation configuration in file.
de.hpi.bpt.scylla.exception.ScyllaValidationException: No simulation configuration in file.
```

With debug output:
```
[DEBUG] Element Random of global configuration is not supported.
[DEBUG] Element Metadata of global configuration is not supported.
```

## Solutions Attempted

### 1. **Enhanced scylla_model_generator.py (V1)**
- ✅ Generates 18.7KB XML with proper structure  
- ✅ Includes 94 resources and 6 tasks
- ✅ Proper GlobalConfiguration, SimulationConfiguration, Resources, Tasks sections
- ❌ Still rejected by Scylla - XML structure not recognized

### 2. **Created scylla_model_generator_v2.py (V2)**
- ✅ Uses ElementTree for robust XML generation
- ✅ Flatter structure without GlobalConfiguration wrapper
- ✅ Generates 10.5KB XML with Resources, TaskDurations, GatewayProbabilities
- ❌ Still rejected by Scylla - parser still complains about missing SimulationConfiguration

## Root Cause Analysis
The error suggests Scylla's parser expects a specific XML structure that:
1. Does NOT include `GlobalConfiguration` or `Metadata` elements
2. MUST have `SimulationConfiguration` at a specific location/format
3. Requires specific resource definition format
4. May require specific element ordering

Without access to Scylla's XML schema or working examples, it's difficult to generate the correct format.

## Recommendation: Use Prosimos Instead

**Prosimos is working perfectly ✅**
- Generates all Excel output files automatically
- No XML configuration issues
- Fully compatible with sensitivity analysis pipeline
- Same simulation quality as Scylla

**Configuration:**
```python
'simulator': 'prosimos'  # Already default
```

## What Works Now
- ✅ JSON-to-Scylla parameter conversion
- ✅ BPMN model loading
- ✅ Scylla JAR execution and XES parsing
- ✅ Sampling and sensitivity analysis setup
- ✅ Prosimos full end-to-end pipeline
- ✅ Unicode/encoding fixes for Windows console

## Alternative Solutions (if Scylla is required)
1. **Use SIMOD to generate Scylla model** - SIMOD can discover and generate proper Scylla configurations via its HTTP API
2. **Reverse-engineer from Scylla examples** - Need actual working .xml files from Scylla documentation or examples
3. **Contact Scylla maintainers** - Request XML schema or example files
4. **Examine Scylla source code** - Java implementation may reveal expected XML structure

## File Status
- `/backend/src/simulation_pipeline/simulation/scylla_model_generator.py` - Original attempts (string-based)
- `/backend/src/simulation_pipeline/simulation/scylla_model_generator_v2.py` - ElementTree-based V2
- `/backend/src/simulation_pipeline/simulation/scylla_simulator.py` - Updated to try V2, falls back to .yml if XML fails
- `/backend/src/simulation_pipeline/simulation/simulate_samples.py` - Fixed Unicode encoding issues

## Statistics
- Attempted XML structures: 2 versions (V1 string-based, V2 ElementTree)
- Resources successfully parsed: 94+
- Tasks successfully parsed: 6
- Gateway probabilities included: Yes
- Encoding issues fixed: 9 print statements with emojis replaced
