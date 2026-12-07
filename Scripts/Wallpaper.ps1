# Padroniza o wallpaper dos usuários (online e offline) nas estações, em paralelo

function Invoke-HubWallpaper {
    $cfg = Get-HubConfig
    $wp = $cfg.Wallpaper
    $stations = @($cfg.Estacoes | Where-Object { $_.Wallpaper -ne $false } | ForEach-Object Nome)

    Show-HubHeader 'Wallpaper dos usuários'
    Write-Hub "Imagem: $($wp.Origem)" INFO
    try { $img = Resolve-HubWallpaperSource -Path ([string]$wp.Origem) -Style ([int]$wp.Estilo) -CredentialProvider { Get-HubStationCredential } }
    catch { Write-Hub $_.Exception.Message ERR; Wait-HubKey; return }
    if ($img.Source -ne $wp.Origem) { Write-Hub "Usando arquivo: $($img.Source)" WARN }
    $par = [int]$(if ($wp.Paralelismo) { $wp.Paralelismo } else { 10 })
    for ($i = 0; $i -lt $stations.Count; $i++) { Write-Host ('  [{0,2}] {1}' -f ($i + 1), $stations[$i]) -ForegroundColor Green }

    Write-Host "`nENTER = todas | ex: 1,4,7-9 | 0 = voltar" -ForegroundColor Green
    $answer = (Read-Host 'Estações').Trim()
    if ($answer -eq '0') { return }
    if ($answer) {
        try { $stations = @(ConvertTo-HubSelection -Text $answer -Max $stations.Count | ForEach-Object { $stations[$_ - 1] }) }
        catch { Write-Hub $_.Exception.Message ERR; Start-Sleep 2; return }
    }

    if (-not (Confirm-HubAction "Alterar o wallpaper em $($stations.Count) estação(ões).")) { return }
    $cred = Get-HubStationCredential
    if (-not $cred) { return }

    $worker = Get-HubWallpaperWorker
    $src = $img.Path; $ext = $img.Extension; $estilo = $img.Style
    Write-Hub "Aplicando em $($stations.Count) estação(ões) (paralelo: $par)..." INFO
    $results = @($stations | ForEach-Object -ThrottleLimit $par -Parallel {
            & ([scriptblock]::Create($using:worker)) $_ $using:cred $using:src $using:ext $using:estilo
        })

    Write-Host ''
    foreach ($r in ($results | Sort-Object name)) {
        $level = switch ($r.Status) { 'OK' { 'OK' } 'PARCIAL' { 'WARN' } default { 'ERR' } }
        Write-Hub ("{0,-10} {1,-8} online:{2} offline:{3} {4}" -f $r.name, $r.status, $r.online, $r.offline, $r.detail) $level
        Write-HubAudit -Action 'wallpaper.aplicar' -Target $r.name -Result $r.status -Detail $r.detail
    }
    $ok = @($results | Where-Object status -eq 'OK').Count
    Write-Host "`n  $ok de $($results.Count) concluídas com sucesso." -ForegroundColor Cyan
    if ($ok -lt $results.Count -and $answer -eq '') { Write-Hub 'Dica: refaça apenas as falhas escolhendo os números na lista.' DIM }
    Wait-HubKey
}
