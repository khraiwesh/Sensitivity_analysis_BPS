from pathlib import Path
from typing import Dict, Any
from werkzeug.utils import secure_filename
from werkzeug.datastructures import FileStorage

from simod.event_log.event_log import EventLog
from simod.settings.simod_settings import SimodSettings
from simod.simod import Simod


def run_simod(
    train_file: FileStorage,
    test_file: FileStorage,
    config_file: FileStorage,
    output_folder: Path,
) -> Dict[str, Any]:
    """
    Executes a full SIMOD run:
    - creates output folder
    - saves uploaded files into output_folder/inputs/
    - loads SIMOD settings
    - preprocesses event log
    - runs SIMOD
    - outputs written into output_folder/outputs/
    """

    # --- 1) Create output_folder ---
    output_folder.mkdir(parents=True, exist_ok=False)

    # --- 2) Create inputs/ directory ---
    inputs_dir = output_folder / "inputs"
    inputs_dir.mkdir(parents=True, exist_ok=False)

    # --- 3) Save uploaded files into inputs/ ---
    train_path = inputs_dir / secure_filename(train_file.filename or "train.csv")
    test_path = inputs_dir / secure_filename(test_file.filename or "test.csv")
    config_path = inputs_dir / secure_filename(config_file.filename or "config.yml")

    train_file.save(str(train_path))
    test_file.save(str(test_path))
    config_file.save(str(config_path))

    # --- 4) Create outputs/ directory ---
    simod_output_dir = output_folder / "outputs"
    simod_output_dir.mkdir(parents=True, exist_ok=False)

    # --- 5) Load SIMOD settings ---
    settings = SimodSettings.from_path(config_path)

    # Override train/test paths to the uploaded files
    settings.common.train_log_path = Path(train_path)
    settings.common.test_log_path = Path(test_path)

    # --- 6) Build and preprocess event log ---
    event_log = EventLog.from_path(
        log_ids=settings.common.log_ids,
        train_log_path=settings.common.train_log_path,
        test_log_path=settings.common.test_log_path,
        preprocessing_settings=settings.preprocessing,
        need_test_partition=settings.common.perform_final_evaluation,
    )

    # --- 7) Run SIMOD (outputs now stored in output_folder/outputs/) ---
    simod = Simod(settings=settings, event_log=event_log, output_dir=simod_output_dir)
    simod.run()

    # --- 8) Return summary dict for the API ---
    return {
        "message": "SIMOD model discovery completed.",
        "output_folder": str(output_folder),
        "inputs": {
            "train_csv": str(train_path),
            "test_csv": str(test_path),
            "config_yaml": str(config_path),
        },
        "simod_outputs_dir": str(simod_output_dir),
    }
