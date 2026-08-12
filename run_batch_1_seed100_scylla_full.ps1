param([string]$BackendUrl = "http://localhost:5000")

$ScriptDir = Split-Path -Parent $PSCommandPath
$BpmnPath = "$ScriptDir\example_sensitivity_analysis_inputs\BPIC_2012\BPIC_2012_train.bpmn"
$JsonPath = "$ScriptDir\example_sensitivity_analysis_inputs\BPIC_2012\BPIC_2012_train.json"
$LogFile = "./batch_1_scylla_full.log"

$CasesList = @(50, 100, 200, 300, 500, 1000, 2000, 3000, 4000, 5000)
$Seed = 100
$NSamples = 32
$ReplicationRuns = 5
$Simulator = "scylla"

$StartTime = Get-Date
$Header = @"
BATCH 1: SCYLLA SIMULATOR - FULL INTEGRATION
Started: $StartTime
Dataset: BPIC_2012
Simulator: Scylla (Java 11 + XES parsing)
Seed: $Seed, Samples: $NSamples, Replications: $ReplicationRuns
Cases: $($CasesList -join ', ')
Total experiments: 10
Expected duration: 5-10 hours
"@

Write-Host $Header -ForegroundColor Cyan
Add-Content $LogFile -Value $Header

$Total = $CasesList.Count
$Success = 0
$Failed = 0

foreach ($Cases in $CasesList) {
    $Current = $Success + $Failed + 1
    Write-Host "[$Current/$Total] Running Cases=$Cases with Scylla..." -ForegroundColor Yellow
    
    try {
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
        
        if ($LASTEXITCODE -eq 0) {
            Write-Host "  [+] Cases=$Cases: Completed" -ForegroundColor Green
            $Success++
            Add-Content $LogFile -Value "[$Current/$Total] Cases=$Cases - SUCCESS"
        } else {
            Write-Host "  [-] Cases=$Cases: Failed" -ForegroundColor Red
            $Failed++
            Add-Content $LogFile -Value "[$Current/$Total] Cases=$Cases - FAILED"
        }
    } catch {
        Write-Host "  [!] Cases=$Cases: Error - $_" -ForegroundColor Red
        $Failed++
        Add-Content $LogFile -Value "[$Current/$Total] Cases=$Cases - ERROR: $_"
    }
    
    Write-Host "  Progress: $Success successful, $Failed failed" -ForegroundColor Cyan
}

$EndTime = Get-Date
$Duration = $EndTime - $StartTime
$Summary = @"

BATCH 1 COMPLETE
Total: $Total experiments
Successful: $Success
Failed: $Failed
Duration: $($Duration.Hours)h $($Duration.Minutes)m
Output: C:\Users\Samira\Desktop\Sensitivity analysis results
"@

Write-Host $Summary -ForegroundColor Cyan
Add-Content $LogFile -Value $Summary
