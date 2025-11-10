import tempfile
import os
from flask import Request
from typing import Tuple

def extract_uploaded_files(request: Request) -> Tuple[str, str]:
    """
    Extracts BPMN and JSON files from a POST request and saves them temporarily.
    Returns: (path_to_bpmn_file, path_to_json_file)
    """
    if 'bpmn' not in request.files or 'json' not in request.files:
        raise ValueError("Both BPMN and JSON files must be provided")

    bpmn_file = request.files['bpmn']
    json_file = request.files['json']

    bpmn_temp = tempfile.NamedTemporaryFile(delete=False, suffix=".bpmn")
    json_temp = tempfile.NamedTemporaryFile(delete=False, suffix=".json")

    bpmn_file.save(bpmn_temp.name)
    json_file.save(json_temp.name)

    return bpmn_temp.name, json_temp.name


def cleanup_files(*paths: str):
    """Removes temporary files if they exist."""
    for p in paths:
        if p and os.path.exists(p):
            os.unlink(p)
