param([string]$BackendUrl = "http://localhost:5000")

$ScriptDir = Split-Path -Parent $PSCommandPath
$BpmnPath = "$ScriptDir\example_sensitivity_analysis_inputs\BPIC_2012\BPIC_2012_train.bpmn"
$JsonPath = "$ScriptDir\example_sensitivity_analysis_inputs\BPIC_2012\BPIC_2012_train.json"
$LogFile = "./batch_1_scylla.log"

$CasesList = @(50, 100, 200, 300, 500, 1000, 2000, 3000, 4000, 5000)
$Seed = 100
$NSamples = 32
$ReplicationRuns = 5
$Simulator = "scylla"

$StartTime = Get-Date
Write-Host "Starting Batch 1 with Scylla Simulator at $StartTime" -ForegroundColor Cyan
Add-Content $LogFile -Value "BATCH 1 START: $StartTime`n"

$SuccessCount = 0
$FailureCount = 0

foreach ($Cases in $CasesList) {
    $TestNum = "$SuccessCount + $FailureCount + 1"
    Write-Host "[$TestNum / 10] Testing Cases=$Cases..." -ForegroundColor Yellow
    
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
            Write-Host "  [OK] Cases=$Cases completed" -ForegroundColor Green
            $SuccessCount++
        } else {
            Write-Host "  [FAILED] Cases=$Cases" -ForegroundColor Red
            $FailureCount++
        }
        
        Add-Content $LogFile -Value "Cases=$Cases - Status=Done"
    } catch {
        Write-Host "  [ERROR] Cases=$Cases - $_" -ForegroundColor Red
        $FailureCount++
    }
}

$EndTime = Get-Date
$Duration = $EndTime - $StartTime
Write-Host "`nBATCH 1 COMPLETED: $SuccessCount successful, $FailureCount failed in $($Duration.TotalHours.ToString('F1')) hours" -ForegroundColor Cyan
Add-Content $LogFile -Value "BATCH 1 END: $EndTime`nSuccess: $SuccessCount, Failed: $FailureCount"
