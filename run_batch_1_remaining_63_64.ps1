# ========================================================================
# BATCH 1: Seed 100 - REMAINING EXPERIMENTS (63-64 ONLY)
# ========================================================================
# Runs only the final 2 Sobol experiments that were interrupted
# Estimated duration: 1-2 hours
# ========================================================================

param(
    [string]$BackendUrl = "http://localhost:5000",
    [string]$BpicDataset = "BPIC_2012",
    [string]$LogFile = "./batch_1_seed100_log.txt"
)

# Configuration
$BatchNumber = 1
$Seed = 100
$SampleSizes = @(16, 32, 64, 128, 256, 512, 1024, 2048)
$CasesList = @(50, 100, 200, 300)
$CalcSecondOrder = $false

# Paths
$ScriptDir = Split-Path -Parent $PSCommandPath
$BpmnPath = "$ScriptDir\example_sensitivity_analysis_inputs\$BpicDataset\${BpicDataset}_train.bpmn"
$JsonPath = "$ScriptDir\example_sensitivity_analysis_inputs\$BpicDataset\${BpicDataset}_train.json"

# Validate paths
if (-not (Test-Path $BpmnPath)) {
    Write-Host "ERROR: BPMN file not found at $BpmnPath" -ForegroundColor Red
    exit 1
}
if (-not (Test-Path $JsonPath)) {
    Write-Host "ERROR: JSON file not found at $JsonPath" -ForegroundColor Red
    exit 1
}

Write-Host @"
================================================================================
BATCH 1: COMPLETING REMAINING EXPERIMENTS (63-64)
================================================================================
Backend: $BackendUrl
Dataset: $BpicDataset
Seed: $Seed
Remaining experiments: Sobol_Samples2048_Cases200, Sobol_Samples2048_Cases300
Expected duration: 1-2 hours
================================================================================
"@ -ForegroundColor Cyan

# Add startup message to log
Add-Content -Path $LogFile -Value "`n`n================================================================================`nRESUMED: $(Get-Date -Format 'yyyy-MM-dd HH:mm:ss') - Completing experiments 63-64`n================================================================================"

# ========================================================================
# RUN FINAL 2 SOBOL EXPERIMENTS (63-64)
# ========================================================================
$ExperimentsToRun = @(
    @{NumSamples=2048; Cases=200; Index=63},
    @{NumSamples=2048; Cases=300; Index=64}
)

Write-Host "`n[BATCH 1] Starting SOBOL ANALYSIS for final 2 experiments..." -ForegroundColor Green

foreach ($Exp in $ExperimentsToRun) {
    $NumSamples = $Exp.NumSamples
    $Cases = $Exp.Cases
    $CurrentExperiment = $Exp.Index
    $TotalExperiments = 64
    
    $ExperimentName = "Batch1_Sobol_Seed${Seed}_Samples${NumSamples}_Cases${Cases}"
    $ExperimentTime = Get-Date -Format "yyyy-MM-dd HH:mm:ss"
    $ExperimentLog = "[$CurrentExperiment/$TotalExperiments] $ExperimentTime - $ExperimentName"
    
    Write-Host $ExperimentLog -ForegroundColor Yellow
    Add-Content -Path $LogFile -Value $ExperimentLog
    
    try {
        Write-Host "  → Sending request to backend..." -ForegroundColor Cyan
        $Response = curl.exe -X POST "$BackendUrl/simulate" `
            -F "bpmn=@$BpmnPath" `
            -F "json=@$JsonPath" `
            -F "simulator=scylla" `
            -F "cases_list=[$Cases]" `
            -F "n_samples=$NumSamples" `
            -F "sobol=true" `
            -F "calc_second_order=$($CalcSecondOrder.ToString().ToLower())" `
            -F "seed=$Seed" `
            2>&1
        
        if ($LASTEXITCODE -eq 0) {
            $Status = "[OK] COMPLETED"
            Write-Host "$Status - $ExperimentName" -ForegroundColor Green
        } else {
            $Status = "[FAILED]"
            Write-Host "$Status - $ExperimentName" -ForegroundColor Red
        }
        
        Add-Content -Path $LogFile -Value "Status: $Status`nResponse: $Response`n"
        
    } catch {
        Write-Host "[ERROR] - $ExperimentName" -ForegroundColor Red
        Add-Content -Path $LogFile -Value "Error: $_`n"
    }
    
    Start-Sleep -Seconds 5
}

# ========================================================================
# SUMMARY
# ========================================================================
$EndTime = Get-Date
$Summary = @"

================================================================================
BATCH 1 - FINAL 2 EXPERIMENTS COMPLETED
================================================================================
Completed: $EndTime
Experiments: 63-64 (Sobol analysis)
Seed: $Seed
All 64 experiments for Batch 1 now complete!
Next: Continue with Batch 2 (Seed 123)
================================================================================
"@

Write-Host $Summary -ForegroundColor Cyan
Add-Content -Path $LogFile -Value $Summary
