param(
  [Parameter(Mandatory=$true)][string]$DeckPath,
  [Parameter(Mandatory=$true)][string]$PreviewPath,
  [int[]]$SlideNumbers = @(),
  [string]$OnlySlides = '',
  [string]$PdfPath = ''
)
$ErrorActionPreference = 'Stop'
New-Item -ItemType Directory -Path $PreviewPath -Force | Out-Null
$app = $null
$pres = $null
$existing = 0
$issues = @()
try {
  $app = New-Object -ComObject PowerPoint.Application
  $existing = $app.Presentations.Count
  $app.DisplayAlerts = 1
  $pres = $app.Presentations.Open($DeckPath, $true, $false, $false)
  if ($OnlySlides) { $SlideNumbers = @($OnlySlides.Split(',') | ForEach-Object { [int]$_ }) }
  if ($SlideNumbers.Count -eq 0) { $SlideNumbers = @(1..$pres.Slides.Count) }
  foreach ($i in @(1..$pres.Slides.Count)) {
    $slide = $pres.Slides.Item($i)
    $outPath = Join-Path $PreviewPath ('slide{0:D2}.png' -f $i)
    if ($SlideNumbers -contains $i) { $slide.Export($outPath, 'PNG', 1600, 900) }
    foreach ($shape in $slide.Shapes) {
      if ($shape.HasTextFrame -eq -1 -and $shape.TextFrame2.HasText -eq -1 -and $shape.HasTable -ne -1) {
        $tf = $shape.TextFrame2
        $range = $tf.TextRange
        $availableHeight = $shape.Height - $tf.MarginTop - $tf.MarginBottom
        $availableWidth = $shape.Width - $tf.MarginLeft - $tf.MarginRight
        if ($range.BoundHeight -gt ($availableHeight + 1.5) -or $range.BoundWidth -gt ($availableWidth + 1.5)) {
          $issues += [pscustomobject]@{slide=$i;shape=$shape.Name;text=$range.Text;boundHeight=$range.BoundHeight;availableHeight=$availableHeight;boundWidth=$range.BoundWidth;availableWidth=$availableWidth}
        }
      }
    }
    [System.Runtime.InteropServices.Marshal]::ReleaseComObject($slide) | Out-Null
  }
  if ($PdfPath) { $pres.SaveCopyAs($PdfPath, 32) }
  $audit = [pscustomobject]@{slides=$pres.Slides.Count;rendered=$SlideNumbers;audited=@(1..$pres.Slides.Count);overflow_candidates=@($issues)}
  $audit | ConvertTo-Json -Depth 6 | Set-Content -LiteralPath (Join-Path $PreviewPath 'powerpoint_layout_audit.json') -Encoding UTF8
  Write-Output ('RENDERED {0} SLIDES; OVERFLOW CANDIDATES {1}' -f $SlideNumbers.Count,$issues.Count)
} finally {
  if ($null -ne $pres) { $pres.Close(); [System.Runtime.InteropServices.Marshal]::ReleaseComObject($pres) | Out-Null }
  if ($null -ne $app) {
    if ($existing -eq 0) { $app.Quit() }
    [System.Runtime.InteropServices.Marshal]::ReleaseComObject($app) | Out-Null
  }
  [GC]::Collect()
  [GC]::WaitForPendingFinalizers()
}
