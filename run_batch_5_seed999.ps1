# ========================================================================
# BATCH 5: Seed 999
# ========================================================================
# Runs Morris + Sobol for Seed 999 with all sample sizes and case volumes
# 64 experiments × 2 analysis types = 64 total
# Estimated duration: 40-50 hours (2 days)
# ========================================================================

param(
    [string]$BackendUrl = "http://localhost:5000",
    [string]$BpicDataset = "BPIC_2012",
    [string]$LogFile = "./batch_5_seed999_log.txt"
)

# Configuration
$BatchNumber = 5
$Seed = 999
$SampleSizes = @(16, 32, 64, 128, 256, 512, 1024, 2048)
$CasesList = @(50, 100, 200, 300)
$Trajectories = 30
$NumLevels = 6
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

# Initialize log
$StartTime = Get-Date
$LogHeader = @"
================================================================================
BATCH 5: SCYLLA SENSITIVITY ANALYSIS - SEED 999
================================================================================
Started: $StartTime
Backend: $BackendUrl
Dataset: $BpicDataset
Seed: $Seed
Sample sizes: $($SampleSizes -join ', ')
Case volumes: $($CasesList -join ', ')
Analysis types: Morris, Sobol
Total experiments: $($SampleSizes.Count * $CasesList.Count * 2) (64 experiments)
Expected duration: 40-50 hours (2 days)
================================================================================

"@

Add-Content -Path $LogFile -Value $LogHeader
Write-Host $LogHeader -ForegroundColor Cyan

# Counter
$TotalExperiments = $SampleSizes.Count * $CasesList.Count * 2
$CurrentExperiment = 0

# ========================================================================
# MORRIS ANALYSIS
# ========================================================================
Write-Host "[BATCH 5] Starting MORRIS ANALYSIS for Seed $Seed..." -ForegroundColor Green

foreach ($NumSamples in $SampleSizes) {
    foreach ($Cases in $CasesList) {
        $CurrentExperiment++
        $ExperimentName = "Batch5_Morris_Seed${Seed}_Samples${NumSamples}_Cases${Cases}"
        $ExperimentTime = Get-Date -Format "yyyy-MM-dd HH:mm:ss"
        $ExperimentLog = "[$CurrentExperiment/$TotalExperiments] $ExperimentTime - $ExperimentName"
        
        Write-Host $ExperimentLog -ForegroundColor Yellow
        Add-Content -Path $LogFile -Value $ExperimentLog
        
        try {
            $Response = curl.exe -X POST "$BackendUrl/simulate" `
                -F "bpmn=@$BpmnPath" `
                -F "json=@$JsonPath" `
                -F "simulator=prosimos" `
                -F "cases_list=[$Cases]" `
                -F "is_morris=true" `
                -F "n_trajectories=$Trajectories" `
                -F "num_levels=$NumLevels" `
                -F "seed=$Seed" `
                -F "sobol=false" `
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
}

# ========================================================================
# SOBOL ANALYSIS
# ========================================================================
Write-Host "`n[BATCH 5] Starting SOBOL ANALYSIS for Seed $Seed..." -ForegroundColor Green

foreach ($NumSamples in $SampleSizes) {
    foreach ($Cases in $CasesList) {
        $CurrentExperiment++
        $ExperimentName = "Batch5_Sobol_Seed${Seed}_Samples${NumSamples}_Cases${Cases}"
        $ExperimentTime = Get-Date -Format "yyyy-MM-dd HH:mm:ss"
        $ExperimentLog = "[$CurrentExperiment/$TotalExperiments] $ExperimentTime - $ExperimentName"
        
        Write-Host $ExperimentLog -ForegroundColor Yellow
        Add-Content -Path $LogFile -Value $ExperimentLog
        
        try {
            $Response = curl.exe -X POST "$BackendUrl/simulate" `
                -F "bpmn=@$BpmnPath" `
                -F "json=@$JsonPath" `
                -F "simulator=prosimos" `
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
}

# ========================================================================
# SUMMARY
# ========================================================================
$EndTime = Get-Date
$Duration = $EndTime - $StartTime
$Summary = @"

================================================================================
BATCH 5 EXECUTION COMPLETE
================================================================================
Completed: $EndTime
Total time: $($Duration.Hours) hours $($Duration.Minutes) minutes
Total experiments: $TotalExperiments
Seed: $Seed
Results location: docker_build/output/simulation_and_sensitivity_analysis_outputs/
Log file: $LogFile
ALL 5 BATCHES COMPLETED! Total: 320 experiments
================================================================================
"@

Write-Host $Summary -ForegroundColor Cyan
Add-Content -Path $LogFile -Value $Summary
