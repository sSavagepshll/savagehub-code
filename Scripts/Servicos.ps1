# Gerência de serviços do servidor: status / iniciar / parar / reiniciar (uma sessão, uma senha)

function Get-HubServiceState {
    param([Parameter(Mandatory)]$Session, [Parameter(Mandatory)][string[]]$Names)
    $found = Invoke-Command -Session $Session -ArgumentList (, $Names) -ScriptBlock {
        param($n)
        Get-Service -Name $n -ErrorAction SilentlyContinue |
            ForEach-Object { [pscustomobject]@{ Name = $_.Name; Status = [string]$_.Status; StartType = [string]$_.StartType } }
    }
    $map = @{}
    foreach ($f in $found) { $map[$f.Name] = $f }
    $map
}

function Write-HubServiceLine {
    param([int]$Index, [string]$Name, $State)
    $status = if ($State) { $State.Status } else { 'NãoEncontrado' }
    $color = switch ($status) { 'Running' { 'Green' } 'Stopped' { 'Red' } 'NãoEncontrado' { 'DarkGray' } default { 'Yellow' } }
    Write-Host ("  [{0,2}] {1,-45}" -f $Index, $Name) -NoNewline -ForegroundColor White
    Write-Host $status -ForegroundColor $color
}

function Invoke-HubServiceBatch {
    param([Parameter(Mandatory)]$Session, [string[]]$Names, [ValidateSet('Start', 'Stop')][string]$Action)
    Invoke-Command -Session $Session -ArgumentList $Names, $Action -ScriptBlock {
        param($names, $action)
        foreach ($n in $names) {
            $o = [pscustomobject]@{ Servico = $n; Antes = $null; Depois = $null; Erro = $null }
            try {
                $s = Get-Service -Name $n -ErrorAction Stop
                $o.Antes = [string]$s.Status
                if ($action -eq 'Start' -and $s.Status -ne 'Running') { Start-Service -InputObject $s -ErrorAction Stop }
                if ($action -eq 'Stop' -and $s.Status -ne 'Stopped') { Stop-Service -InputObject $s -ErrorAction Stop }
                $s.Refresh(); $o.Depois = [string]$s.Status
            } catch { $o.Erro = $_.Exception.Message }
            $o
        }
    }
}

function Invoke-HubServiceAction {
    param([Parameter(Mandatory)]$Session, [ValidateSet('Start', 'Stop', 'Restart')][string]$Action)
    $cfg = Get-HubConfig
    $names = @($cfg.Servicos | ForEach-Object Nome)
    $states = Get-HubServiceState -Session $Session -Names $names

    Show-HubHeader "Serviços - $Action"
    for ($i = 0; $i -lt $names.Count; $i++) { Write-HubServiceLine ($i + 1) $names[$i] $states[$names[$i]] }
    Write-Host "`nSelecione (ex: 1,3 | 2-5 | todos | 0 = voltar)" -ForegroundColor Green
    $answer = (Read-Host 'Serviços').Trim()
    if ($answer -in '', '0') { return }

    try { $sel = ConvertTo-HubSelection -Text $answer -Max $names.Count }
    catch { Write-Hub $_.Exception.Message ERR; Start-Sleep 2; return }
    $chosen = @($sel | ForEach-Object { $names[$_ - 1] })

    # Ordem: iniciar na ordem da lista (Dbaccess primeiro); parar na ordem inversa.
    $startOrder = @($names | Where-Object { $_ -in $chosen })
    $stopOrder = @($startOrder[($startOrder.Count - 1)..0])

    Write-Host ''
    $chosen | ForEach-Object { Write-Hub $_ DIM }
    $strict = $Action -ne 'Start'
    if (-not (Confirm-HubAction "$Action em $($chosen.Count) serviço(s) no servidor $($cfg.Servidor.Nome) (ambiente de PRODUÇÃO)." -Strict:$strict)) {
        Write-Hub 'Operação cancelada.' INFO; Start-Sleep 1; return
    }

    $results = @()
    if ($Action -in 'Stop', 'Restart') { $results += Invoke-HubServiceBatch -Session $Session -Names $stopOrder -Action Stop | ForEach-Object { $_ | Add-Member Acao Stop -PassThru } }
    if ($Action -in 'Start', 'Restart') { $results += Invoke-HubServiceBatch -Session $Session -Names $startOrder -Action Start | ForEach-Object { $_ | Add-Member Acao Start -PassThru } }

    Write-Host ''
    foreach ($r in $results) {
        $ok = -not $r.Erro
        $level = if ($ok) { 'OK' } else { 'ERR' }
        $msg = if ($ok) { "{0,-5} {1}: {2} -> {3}" -f $r.Acao, $r.Servico, $r.Antes, $r.Depois } else { "{0,-5} {1}: {2}" -f $r.Acao, $r.Servico, $r.Erro }
        Write-Hub $msg $level
        Write-HubAudit -Action "servico.$($r.Acao.ToLower())" -Target "$($cfg.Servidor.Nome)\$($r.Servico)" -Result $(if ($ok) { 'OK' } else { 'ERRO' }) -Detail $(if ($ok) { "$($r.Antes)->$($r.Depois)" } else { $r.Erro })
    }
    Wait-HubKey
}

function Show-HubServiceStatus {
    param([Parameter(Mandatory)]$Session)
    $cfg = Get-HubConfig
    $names = @($cfg.Servicos | ForEach-Object Nome)
    $states = Get-HubServiceState -Session $Session -Names $names
    Show-HubHeader 'Serviços - Status'
    for ($i = 0; $i -lt $names.Count; $i++) {
        $st = $states[$names[$i]]
        Write-HubServiceLine ($i + 1) $names[$i] $st
    }
    $running = @($names | Where-Object { $states[$_] -and $states[$_].Status -eq 'Running' }).Count
    Write-Host "`n  $running de $($names.Count) em execução." -ForegroundColor Cyan
    Wait-HubKey
}

function Invoke-HubServices {
    $cfg = Get-HubConfig
    $cred = Get-HubServerCredential
    if (-not $cred) { return }

    $session = $null
    try {
        $session = New-PSSession -ComputerName $cfg.Servidor.Nome -Credential $cred -ErrorAction Stop
    } catch {
        Write-Hub "Falha ao conectar em $($cfg.Servidor.Nome): $($_.Exception.Message)" ERR
        Reset-HubCredentialOnAuthError -ErrorRecord $_ -UserName $cfg.Servidor.Usuario -Scope 'Servidor'
        Wait-HubKey; return
    }

    try {
        while ($true) {
            $c = Show-HubMenu -Title 'Serviços do servidor' -BackText 'Voltar ao menu principal' -Items @(
                @{ Key = 1; Text = 'Status de todos os serviços' }
                @{ Key = 2; Text = 'Iniciar serviços' }
                @{ Key = 3; Text = 'Parar serviços' }
                @{ Key = 4; Text = 'Reiniciar serviços' }
            )
            try {
                switch ($c) {
                    '0' { return }
                    '1' { Show-HubServiceStatus -Session $session }
                    '2' { Invoke-HubServiceAction -Session $session -Action Start }
                    '3' { Invoke-HubServiceAction -Session $session -Action Stop }
                    '4' { Invoke-HubServiceAction -Session $session -Action Restart }
                    default { Write-Hub 'Opção inválida.' ERR; Start-Sleep 1 }
                }
            } catch {
                Write-Hub "Erro: $($_.Exception.Message)" ERR
                Wait-HubKey
            }
        }
    } finally {
        if ($session) { Remove-PSSession $session -ErrorAction SilentlyContinue }
    }
}
