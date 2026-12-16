param([string]$CommentsDirectory)
$ErrorActionPreference='Stop'
$projectRoot=Split-Path -Parent $PSScriptRoot
if (-not $CommentsDirectory) {$CommentsDirectory=Join-Path $projectRoot 'data/enrichment/comments'}
$batch=@()
foreach ($file in Get-ChildItem -LiteralPath $CommentsDirectory -Filter '*.json' | Sort-Object Name) {
    $data=Get-Content -LiteralPath $file.FullName -Raw -Encoding UTF8 | ConvertFrom-Json
    if ($data.selected_count -eq 0) {$batch+=@{subject_id=$data.subject_id;status='no_comments'};continue}
    try {
        & (Join-Path $PSScriptRoot 'analyze_sentiment.ps1') -InputPath $file.FullName
        $batch+=@{subject_id=$data.subject_id;status='labeled'}
    } catch {
        $batch+=@{subject_id=$data.subject_id;status='failed';error=$_.Exception.Message}
    }
    $batch | ConvertTo-Json -Depth 6 | Set-Content -LiteralPath (Join-Path $projectRoot 'data/enrichment/sentiment_batch_status.json') -Encoding UTF8
}
