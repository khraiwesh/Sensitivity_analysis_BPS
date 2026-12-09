import re
from pathlib import Path

import pandas as pd


def load_process_kpis(input_dir: Path) -> pd.DataFrame:
    """Load case-count-specific process KPI files for sensitivity analysis."""
    files = sorted(Path(input_dir).rglob("process_kpis_*_cases.parquet"))
    if not files:
        raise FileNotFoundError(
            f"No processed KPI Parquet files found in {input_dir}."
        )

    frames = []
    for path in files:
        frame = pd.read_parquet(path)
        if "num_cases" not in frame.columns:
            match = re.fullmatch(r"process_kpis_(\d+)_cases", path.stem)
            if match is None:
                raise ValueError(
                    f"Cannot determine case count for KPI file without num_cases: {path}"
                )
            frame["num_cases"] = int(match.group(1))
        frames.append(frame)

    return pd.concat(frames, ignore_index=True)
