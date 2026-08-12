#!/usr/bin/env python3
"""
Direct test of Scylla simulator with --sim parameter fix
"""
import tempfile
import json
from pathlib import Path
from src.simulation_pipeline.simulation.scylla_simulator import ScyllaSimulator

# Test paths
bpmn_path = r'c:\Users\Samira\OneDrive - GJU\Desktop\PhD Progress -Submissions\Sensitivity Analysis\bps_sensitivity_analysis\example_sensitivity_analysis_inputs\BPIC_2012\BPIC_2012_train.bpmn'
json_path = r'c:\Users\Samira\OneDrive - GJU\Desktop\PhD Progress -Submissions\Sensitivity Analysis\bps_sensitivity_analysis\example_sensitivity_analysis_inputs\BPIC_2012\BPIC_2012_train.json'

# Create test JSON config
test_json = {
    'total_cases': 50,
    'case_arrival_rate': '2 3',
    'inter_arrival_times': None,
    'gateway_probabilities': None
}

# Write temp JSON file
with tempfile.TemporaryDirectory() as tmpdir:
    tmpdir = Path(tmpdir)
    tmp_json_path = tmpdir / 'test_config.json'
    with open(tmp_json_path, 'w') as f:
        json.dump(test_json, f)
    
    print('[TEST] Scylla Simulator - Single Experiment (Cases=50)')
    print('=' * 60)
    print(f'BPMN: {bpmn_path}')
    print(f'JSON: {tmp_json_path}')
    print(f'Cases: 50')
    print(f'Seed: 100')
    print()
    
    try:
        simulator = ScyllaSimulator()
        result = simulator.simulate(
            bpmn_path=bpmn_path,
            json_path=str(tmp_json_path),
            total_cases=50,
            starting_at='2020-01-01 00:00:00',
            seed=100
        )
        
        print('[RESULT]')
        num_process = len(result['process_rows'])
        num_task = len(result['task_rows'])
        num_resource = len(result['resource_rows'])
        num_case = len(result['case_rows'])
        print(f'Process rows: {num_process}')
        print(f'Task rows: {num_task}')
        print(f'Resource rows: {num_resource}')
        print(f'Case rows: {num_case}')
        print(f'Error: {result["error"]}')
        
        if result['process_rows']:
            print()
            print('Sample process_rows:')
            for i, row in enumerate(result['process_rows'][:3]):
                print(f'  {i+1}: {row}')
                
            if num_process > 0:
                print()
                print('[SUCCESS] Scylla simulator is working with --sim parameter!')
        else:
            print()
            print('[WARNING] No process_rows extracted!')
            
    except Exception as e:
        print(f'[ERROR] {type(e).__name__}: {e}')
        import traceback
        traceback.print_exc()
