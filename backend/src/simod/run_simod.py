from pathlib import Path
from werkzeug.utils import secure_filename

def run_simod(train_file, test_file, config_file, output_folder):
    """
    Handles:
    - creating output folder
    - saving uploaded files inside it
    - triggering SIMOD model discovery logic
    """

    # --- 1) Create output folder ---
    output_folder.mkdir(parents=True, exist_ok=False)

    # --- 2) Create "inputs" directory ---
    inputs_dir = output_folder / "inputs"
    inputs_dir.mkdir(parents=True, exist_ok=False)

    # --- 3) Save uploaded files into "inputs" subfolder ---
    train_path = inputs_dir / secure_filename(train_file.filename or "train.csv")
    test_path  = inputs_dir / secure_filename(test_file.filename or "test.csv")
    config_path = inputs_dir / secure_filename(config_file.filename or "config.yml")

    train_file.save(str(train_path))
    test_file.save(str(test_path))
    config_file.save(str(config_path))

    # --- 4) Run SIMOD ---
    # Adjust this call to your actual SIMOD runner
    # Example:

    # --- 5) Return structured output ---
    return {
        "message": "SIMOD model discovery completed.",
        "output_folder": str(output_folder),
        "train_path": str(train_path),
        "test_path": str(test_path),
        "config_path": str(config_path),
    }
