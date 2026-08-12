param([string]$BackendUrl = "http://localhost:5000")

$ScriptDir = Split-Path -Parent $PSCommandPath
$BpmnPath = "$ScriptDir\example_sensitivity_analysis_inputs\BPIC_2012\BPIC_2012_train.bpmn"
$JsonPath = "$ScriptDir\example_sensitivity_analysis_inputs\BPIC_2012\BPIC_2012_train.json"
$LogFile = "./batch_1_seed100_prosimos.log"

# Reference configuration from EXPERIMENT_CONFIGURATIONS_20260802.md
$CasesList = @(50, 100, 200, 300, 500, 1000, 2000, 3000, 4000, 5000)
$Seed = 100
$NSamples = 32
$ReplicationRuns = 5
$Simulator = "prosimos"

$StartTime = Get-Date
$Header = @"
================================================================================
BATCH 1: PROSIMOS SIMULATOR - REFERENCE CONFIGURATION
Started: $StartTime
Dataset: BPIC_2012
Simulator: Prosimos v2.0.6 (KPI-based, Excel export)
Seed: $Seed, Samples: $NSamples, Replications: $ReplicationRuns
Analysis: Sobol (Global Sensitivity Analysis)
Cases: $($CasesList -join ', ')
Total experiments: 10
Expected output: 120 Excel files (12 per experiment)
Expected duration: 5-10 hours
================================================================================
"@

Write-Host $Header -ForegroundColor Cyan
Add-Content $LogFile -Value $Header

$Total = $CasesList.Count
$Success = 0
$Failed = 0

foreach ($Cases in $CasesList) {
    $Current = $Success + $Failed + 1
    $PercentComplete = [math]::Round(($Current - 1) / $Total * 100, 1)
    Write-Host "[$Current/$Total] ($PercentComplete%) Running Cases=$Cases with Prosimos..." -ForegroundColor Yellow
    
    try {
        $ExperimentStart = Get-Date
        
        # Call backend API with reference configuration
        $Response = curl.exe -X POST "$BackendUrl/simulate" `
            -F "bpmn=@$BpmnPath" `
            -F "json=@$JsonPath" `
            -F "simulator=$Simulator" `
            -F "cases_list=[$Cases]" `
            -F "is_sobol=true" `
            -F "is_groups=true" `
            -F "is_gateway=true" `
            -F "is_arrival_distribution=true" `
            -F "is_arrival_calendar=true" `
            -F "is_tasks_resources=true" `
            -F "is_resource_calendars=true" `
            -F "is_resource_numbers=true" `
            -F "n_samples=$NSamples" `
            -F "seed=$Seed" `
            -F "replication_runs=$ReplicationRuns" `
            -F "calc_second_order=false" 2>&1
        
        $ExperimentEnd = Get-Date
        $ElapsedTime = $ExperimentEnd - $ExperimentStart
        
        if ($LASTEXITCODE -eq 0) {
            Write-Host "  [+] Cases=$($Cases): COMPLETED ($([math]::Round($ElapsedTime.TotalMinutes, 1)) min)" -ForegroundColor Green
            $Success++
            Add-Content $LogFile -Value "[$Current/$Total] Cases=$($Cases) - SUCCESS - $([math]::Round($ElapsedTime.TotalMinutes, 1)) minutes"
        } else {
            Write-Host "  [-] Cases=$($Cases): FAILED" -ForegroundColor Red
            $Failed++
            Add-Content $LogFile -Value "[$Current/$Total] Cases=$($Cases) - FAILED - $response"
        }
    } catch {
        Write-Host "  [!] Cases=$($Cases): ERROR - $_" -ForegroundColor Red
        $Failed++
        Add-Content $LogFile -Value "[$Current/$Total] Cases=$($Cases) - ERROR: $_"
    }
    
    Write-Host "  Progress: $Success successful, $Failed failed, Est. time remaining: $([math]::Round(($Total - $Current) * 7, 0)) min`n" -ForegroundColor Cyan
}

$EndTime = Get-Date
$Duration = $EndTime - $StartTime
$Summary = @"

================================================================================
BATCH 1 COMPLETION SUMMARY
Total experiments: $Total
Successful: $Success
Failed: $Failed
Total duration: $([math]::Round($Duration.TotalHours, 1)) hours
Output directory: C:\Users\Samira\Desktop\Sensitivity analysis results
Expected Excel files: ~120 (12 per experiment × 10 experiments)
================================================================================
"@

Write-Host $Summary -ForegroundColor Cyan
Add-Content $LogFile -Value $Summary
