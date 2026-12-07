# Diagnóstico de rede (ping + WinRM) de todas as estações e do servidor, e saúde do servidor

function Invoke-HubDiagnostico {
    $cfg = Get-HubConfig
    $names = @($cfg.Servidor.Nome) + @($cfg.Estacoes | ForEach-Object Nome)
    Show-HubHeader 'Diagnóstico de rede'
    Write-Hub "Testando $($names.Count) máquinas (ping + WinRM 5985)..." INFO

    $def = ${function:Test-HubHost}.ToString()
    $results = $names | ForEach-Object -ThrottleLimit 20 -Parallel {
        & ([scriptblock]::Create($using:def)) -ComputerName $_
    }
    $results = $results | Sort-Object Nome

    Write-Host ''
    foreach ($r in $results) {
        $level = if ($r.Ping -and $r.WinRM) { 'OK' } elseif ($r.Ping) { 'WARN' } else { 'ERR' }
        $note = if ($r.Ping -and $r.WinRM) { 'ok' } elseif ($r.Ping) { 'ping ok, WinRM fechado' } else { 'offline' }
        Write-Hub ("{0,-12} ping:{1,-5} winrm:{2,-5} {3}" -f $r.Nome, $r.Ping, $r.WinRM, $note) $level
    }
    $ready = @($results | Where-Object { $_.Ping -and $_.WinRM }).Count
    Write-Host "`n  $ready de $($results.Count) prontas para administração remota." -ForegroundColor Cyan
    Write-HubAudit -Action 'diagnostico.rede' -Target 'todas' -Detail "$ready/$($results.Count) prontas"

    if ((Read-Host "`nExportar para CSV? (s/N)") -match '^(s|sim)$') {
        $file = Get-HubReportPath -Name 'diagnostico-rede'
        $results | Export-Csv -Path $file -NoTypeInformation -Encoding UTF8
        Write-Hub "Exportado: $file" OK
    }
    Wait-HubKey
}

function Invoke-HubSaudeServidor {
    $cfg = Get-HubConfig
    $cred = Get-HubServerCredential
    if (-not $cred) { return }

    Show-HubHeader "Saúde do servidor $($cfg.Servidor.Nome)"
    try {
        $h = Invoke-Command -ComputerName $cfg.Servidor.Nome -Credential $cred -ErrorAction Stop -ScriptBlock {
            $os = Get-CimInstance Win32_OperatingSystem
            [pscustomobject]@{
                Uptime   = (Get-Date) - $os.LastBootUpTime
                Cpu      = [math]::Round((Get-CimInstance Win32_Processor | Measure-Object LoadPercentage -Average).Average)
                MemTotal = [math]::Round($os.TotalVisibleMemorySize / 1MB, 1)
                MemLivre = [math]::Round($os.FreePhysicalMemory / 1MB, 1)
                Discos   = @(Get-CimInstance Win32_LogicalDisk -Filter 'DriveType=3' | ForEach-Object {
                        [pscustomobject]@{ Unidade = $_.DeviceID; TotalGB = [math]::Round($_.Size / 1GB, 1); LivreGB = [math]::Round($_.FreeSpace / 1GB, 1) }
                    })
                Top      = @(Get-Process | Sort-Object WorkingSet64 -Descending | Select-Object -First 5 |
                        ForEach-Object { [pscustomobject]@{ Nome = $_.ProcessName; MemMB = [math]::Round($_.WorkingSet64 / 1MB) } })
            }
        }
    } catch {
        Write-Hub $_.Exception.Message ERR
        Reset-HubCredentialOnAuthError -ErrorRecord $_ -UserName $cfg.Servidor.Usuario -Scope 'Servidor'
        Wait-HubKey; return
    }

    $level = { param($pct, $warn, $crit) if ($pct -ge $crit) { 'ERR' } elseif ($pct -ge $warn) { 'WARN' } else { 'OK' } }
    Write-Hub ("Uptime : {0}d {1}h {2}m" -f $h.Uptime.Days, $h.Uptime.Hours, $h.Uptime.Minutes) INFO
    Write-Hub ("CPU    : {0}%" -f $h.Cpu) (& $level $h.Cpu 70 90)
    $memPct = [math]::Round(100 * ($h.MemTotal - $h.MemLivre) / $h.MemTotal)
    Write-Hub ("Memória: {0} GB usados de {1} GB ({2}%)" -f ($h.MemTotal - $h.MemLivre), $h.MemTotal, $memPct) (& $level $memPct 80 92)
    foreach ($d in $h.Discos) {
        $usedPct = if ($d.TotalGB) { [math]::Round(100 * ($d.TotalGB - $d.LivreGB) / $d.TotalGB) } else { 0 }
        Write-Hub ("Disco {0} {1} GB livres de {2} GB ({3}% usado)" -f $d.Unidade, $d.LivreGB, $d.TotalGB, $usedPct) (& $level $usedPct 80 90)
    }
    Write-Host "`n  Maiores consumidores de memória:" -ForegroundColor Cyan
    foreach ($p in $h.Top) { Write-Hub ("{0,-30} {1,6} MB" -f $p.Nome, $p.MemMB) DIM }
    Write-HubAudit -Action 'servidor.saude' -Target $cfg.Servidor.Nome
    Wait-HubKey
}
