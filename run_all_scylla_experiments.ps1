# ========================================================================
# Automated Scylla Sensitivity Analysis - All Combinations
# ========================================================================
# Runs all seed + sample size + case volume combinations for Morris and Sobol
# Total runtime: ~200-240 hours (8+ days, runs sequentially)
# 
# Configuration (Matching previous comprehensive approach):
# - Seeds: 100, 123, 456, 789, 999 (5 seeds)
# - Sample sizes: 16, 32, 64, 128, 256, 512, 1024, 2048 (8 sizes)
# - Case volumes: 50, 100, 200, 300 (4 volumes)
# - Analysis types: Morris, Sobol (2 types)
# - Total experiments: 5 × 8 × 4 × 2 = 320 experiments
# ========================================================================

param(
    [string]$BackendUrl = "http://localhost:5000",
    [string]$BpicDataset = "BPIC_2012",
    [int]$Cases = 100,
    [string]$LogFile = "./scylla_experiments_log.txt"
)

# Configuration (Matching previous comprehensive approach)
$Seeds = @(100, 123, 456, 789, 999)
$SampleSizes = @(16, 32, 64, 128, 256, 512, 1024, 2048)
$CasesList = @(50, 100, 200, 300)
$Trajectories = 30
$NumLevels = 6
$CalcSecondOrder = $false

# Paths
$ProjectRoot = Split-Path -Parent $PSScriptRoot
$BpmnPath = "$ProjectRoot\example_sensitivity_analysis_inputs\$BpicDataset\${BpicDataset}_train.bpmn"
$JsonPath = "$ProjectRoot\example_sensitivity_analysis_inputs\$BpicDataset\${BpicDataset}_train.json"

# Validate paths exist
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
SCYLLA SENSITIVITY ANALYSIS - ALL COMBINATIONS
================================================================================
Started: $StartTime
Backend: $BackendUrl
Dataset: $BpicDataset
Cases per run: $Cases
Seeds: $($Seeds -join ', ')
Sample sizes: $($SampleSizes -join ', ')
Analysis types: Morris, Sobol
Total experiments: $($Seeds.Count * $SampleSizes.Count * 2)
Expected duration: 52-57 hours
================================================================================

"@

Add-Content -Path $LogFile -Value $LogHeader
Write-Host $LogHeader -ForegroundColor Cyan

# Counter
$TotalExperiments = $Seeds.Count * $SampleSizes.Count * $CasesList.Count * 2
$CurrentExperiment = 0

# ========================================================================
# MORRIS ANALYSIS
# ========================================================================
Write-Host "Starting MORRIS ANALYSIS experiments..." -ForegroundColor Green

foreach ($Seed in $Seeds) {
    foreach ($NumSamples in $SampleSizes) {
        foreach ($Cases in $CasesList) {
            $CurrentExperiment++
            $ExperimentName = "Morris_Seed${Seed}_Samples${NumSamples}_Cases${Cases}"
            $ExperimentTime = Get-Date -Format "yyyy-MM-dd HH:mm:ss"
            $ExperimentLog = "[$CurrentExperiment/$TotalExperiments] $ExperimentTime - $ExperimentName"
            
            Write-Host $ExperimentLog -ForegroundColor Yellow
            Add-Content -Path $LogFile -Value $ExperimentLog
            
            try {
                $Response = curl.exe -X POST "$BackendUrl/simulate" `
                    -F "bpmn=@$BpmnPath" `
                    -F "json=@$JsonPath" `
                    -F "simulator=scylla" `
                    -F "cases_list=[$Cases]" `
                    -F "is_morris=true" `
                    -F "n_trajectories=$Trajectories" `
                    -F "num_levels=$NumLevels" `
                    -F "seed=$Seed" `
                    -F "sobol=false" `
                    2>&1
                
                if ($LASTEXITCODE -eq 0) {
                    $Status = "✓ COMPLETED"
                    Write-Host "$Status - $ExperimentName" -ForegroundColor Green
                } else {
                    $Status = "✗ FAILED"
                    Write-Host "$Status - $ExperimentName" -ForegroundColor Red
                }
                
                Add-Content -Path $LogFile -Value "Status: $Status`nResponse: $Response`n"
                
            } catch {
                Write-Host "✗ ERROR - $ExperimentName" -ForegroundColor Red
                Add-Content -Path $LogFile -Value "Error: $_`n"
            }
            
            # Add delay between requests
            Start-Sleep -Seconds 5
        }
    }
}

# ========================================================================
# SOBOL ANALYSIS
# ========================================================================
Write-Host "`nStarting SOBOL ANALYSIS experiments..." -ForegroundColor Green

foreach ($Seed in $Seeds) {
    foreach ($NumSamples in $SampleSizes) {
        foreach ($Cases in $CasesList) {
            $CurrentExperiment++
            $ExperimentName = "Sobol_Seed${Seed}_Samples${NumSamples}_Cases${Cases}"
            $ExperimentTime = Get-Date -Format "yyyy-MM-dd HH:mm:ss"
            $ExperimentLog = "[$CurrentExperiment/$TotalExperiments] $ExperimentTime - $ExperimentName"
            
            Write-Host $ExperimentLog -ForegroundColor Yellow
            Add-Content -Path $LogFile -Value $ExperimentLog
            
            try {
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
                    $Status = "✓ COMPLETED"
                    Write-Host "$Status - $ExperimentName" -ForegroundColor Green
                } else {
                    $Status = "✗ FAILED"
                    Write-Host "$Status - $ExperimentName" -ForegroundColor Red
                }
                
                Add-Content -Path $LogFile -Value "Status: $Status`nResponse: $Response`n"
                
            } catch {
                Write-Host "✗ ERROR - $ExperimentName" -ForegroundColor Red
                Add-Content -Path $LogFile -Value "Error: $_`n"
            }
            
            # Add delay between requests
            Start-Sleep -Seconds 5
        }
    }
}

# ========================================================================
# SUMMARY
# ========================================================================
$EndTime = Get-Date
$Duration = $EndTime - $StartTime
$Summary = @"

================================================================================
EXPERIMENT EXECUTION COMPLETE
================================================================================
Completed: $EndTime
Total time: $($Duration.Hours) hours $($Duration.Minutes) minutes
Total experiments: $TotalExperiments
Results location: docker_build/output/simulation_and_sensitivity_analysis_outputs/
Log file: $LogFile
================================================================================
"@

Write-Host $Summary -ForegroundColor Cyan
Add-Content -Path $LogFile -Value $Summary
