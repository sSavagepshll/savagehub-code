# Visualiza o log de auditoria do Hub (quem fez o quê, onde e quando)

function Show-HubAuditoria {
    $dir = Join-Path (Get-HubRoot) 'Logs'
    $files = @(Get-ChildItem $dir -Filter 'audit-*.log' -ErrorAction SilentlyContinue | Sort-Object Name -Descending)
    Show-HubHeader 'Auditoria'
    if (-not $files) { Write-Hub 'Nenhum registro de auditoria ainda.' INFO; Wait-HubKey; return }

    $entries = foreach ($f in ($files | Select-Object -First 2)) {
        Get-Content $f.FullName -Encoding UTF8 -Tail 500 | ForEach-Object { try { $_ | ConvertFrom-Json } catch { } }
    }
    $entries = @($entries | Sort-Object Time -Descending | Select-Object -First 40)

    foreach ($e in $entries) {
        $level = if ($e.Result -eq 'OK') { 'DIM' } else { 'ERR' }
        Write-Hub ("{0} {1,-18} {2,-22} {3,-6} {4}" -f ($e.Time -replace 'T', ' '), $e.Action, $e.Target, $e.Result, $e.Detail) $level
    }
    Write-Host "`n  Últimos $($entries.Count) registros. Arquivos em: $dir" -ForegroundColor Cyan
    Wait-HubKey
}
