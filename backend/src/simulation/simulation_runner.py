from prosimos.simulation_engine import run_simulation

def run_process_simulation(bpmn_path: str, json_path: str) -> dict:
    START_ISO = "2023-01-01T00:00:00+02:00"

    result = run_simulation(
        bpmn_path=bpmn_path,
        json_path=json_path,
        total_cases=100,
        starting_at=START_ISO,
        stat_out_path=None,
        log_out_path=None,
    )

    process_kpi, task_kpi, resource_kpi, started, ended = result[0][:5]
    max_cycle_time = float(process_kpi.cycle_time.max)

    return {
        "status": "success",
        "max_cycle_time": max_cycle_time
    }
