from pathlib import Path

sa_inputs = Path(r'C:\Users\Samira\Desktop\Sensitivity analysis results\Simulation and Sensitivity Analysis Results 20260806_133216\sensitivity_analysis_inputs')

print("Testing glob patterns:")

print("\n1. glob('process_kpis_*.parquet'):")
files1 = list(sa_inputs.glob('process_kpis_*.parquet'))
print(f"  Found: {len(files1)} files")
for f in files1:
    print(f"    {f.name}")

print("\n2. glob('**/process_kpis_*.parquet'):")
files2 = list(sa_inputs.glob('**/process_kpis_*.parquet'))
print(f"  Found: {len(files2)} files")
for f in files2:
    print(f"    {f.name}")

print("\n3. rglob('process_kpis_*.parquet'):")
files3 = list(sa_inputs.rglob('process_kpis_*.parquet'))
print(f"  Found: {len(files3)} files")
for f in files3:
    print(f"    {f.name}")
