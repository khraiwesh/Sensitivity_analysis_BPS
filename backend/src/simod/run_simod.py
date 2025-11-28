from werkzeug.datastructures import FileStorage
from werkzeug.utils import secure_filename
from typing import Dict, Any
from pathlib import Path

from simod.settings.simod_settings import SimodSettings
from simod.event_log.event_log import EventLog
from simod.simod import Simod


def run_simod(
    train_file: FileStorage,
    test_file: FileStorage,
    config_file: FileStorage,
    output_folder: Path,
) -> Dict[str, Any]:
    """
    Run a complete SIMOD discovery pipeline for uploaded event logs.

    The function:
      1. Creates an `output_folder` with `inputs/` and `outputs/` subfolders.
      2. Saves the uploaded training log, test log, and configuration file
         into `output_folder/inputs/`.
      3. Loads SIMOD settings from the uploaded config file.
      4. Builds and preprocesses the event log (train/test split as needed).
      5. Executes SIMOD, writing all results into `output_folder/outputs/`.

    Parameters
    ----------
    train_file : FileStorage
        Uploaded training event log file (typically a CSV) from the request.
    test_file : FileStorage
        Uploaded test event log file (CSV) for model evaluation.
    config_file : FileStorage
        Uploaded SIMOD configuration file (YAML).
    output_folder : Path
        Target directory where inputs and outputs will be created.

    Returns
    -------
    dict
        Summary of the SIMOD run, including:
        - "message" : str
            Status message about the completed discovery.
        - "output_folder" : str
            Absolute or relative path to the main output folder.
        - "inputs" : dict
            Paths to the stored training log, test log, and config file.
        - "simod_outputs_dir" : str
            Path to the directory containing SIMOD-generated outputs.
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
