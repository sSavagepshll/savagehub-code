# Acesso remoto (Enter-PSSession) às estações e ao servidor, em janelas externas

function Start-HubRemoteWindow {
    param([Parameter(Mandatory)][string]$ComputerName, [Parameter(Mandatory)][pscredential]$Credential)

    # A credencial segue para a nova janela via Clixml (protegido por DPAPI: só o mesmo usuário/máquina lê)
    # e o arquivo é apagado assim que a janela o importa.
    $tmp = Join-Path $env:TEMP ("hub-{0}.cred" -f [guid]::NewGuid())
    $Credential | Export-Clixml -Path $tmp

    $cmd = @"
`$c = Import-Clixml -LiteralPath '$tmp'; Remove-Item -LiteralPath '$tmp' -Force
Write-Host 'Conectando a $ComputerName...' -ForegroundColor Green
Enter-PSSession -ComputerName '$ComputerName' -Credential `$c
"@
    $enc = [Convert]::ToBase64String([Text.Encoding]::Unicode.GetBytes($cmd))
    Start-Process pwsh.exe -ArgumentList '-NoExit', '-NoProfile', '-EncodedCommand', $enc
}

function Invoke-HubAcesso {
    $cfg = Get-HubConfig

    $targets = @([pscustomobject]@{ Nome = $cfg.Servidor.Nome; Tipo = 'Servidor' })
    $targets += $cfg.Estacoes | Where-Object { $_.Remoto -ne $false } |
        ForEach-Object { [pscustomobject]@{ Nome = $_.Nome; Tipo = 'Estacao' } }

    while ($true) {
        Show-HubHeader 'Acesso remoto (PS Remoting)'
        $cols = 3
        $rows = [math]::Ceiling($targets.Count / $cols)
        for ($r = 0; $r -lt $rows; $r++) {
            $line = ''
            for ($c = 0; $c -lt $cols; $c++) {
                $idx = $r + $c * $rows
                if ($idx -lt $targets.Count) { $line += ('  [{0,2}] {1,-14}' -f ($idx + 1), $targets[$idx].Nome) }
            }
            Write-Host $line -ForegroundColor Green
        }
        Write-Host "`n   Número(s) (ex: 3 | 2,5) ou parte do nome (ex: pc-012) | [0] Voltar" -ForegroundColor DarkGray
        Write-Host ('-' * 78) -ForegroundColor DarkGray
        $answer = (Read-Host 'Destino').Trim()
        if ($answer -eq '0') { return }
        if (-not $answer) { continue }

        $chosen = @()
        if ($answer -match '^[\d,\-\s;]+$') {
            try { $chosen = @(ConvertTo-HubSelection -Text $answer -Max $targets.Count | ForEach-Object { $targets[$_ - 1] }) }
            catch { Write-Hub $_.Exception.Message ERR; Start-Sleep 2; continue }
        } else {
            $chosen = @($targets | Where-Object { $_.Nome -ieq $answer })
            if (-not $chosen) { $chosen = @($targets | Where-Object { $_.Nome -like "*$answer*" }) }
            if ($chosen.Count -ne 1) {
                $msg = if ($chosen.Count -eq 0) { "Nenhum destino corresponde a '$answer'." } else { "Mais de um destino: $($chosen.Nome -join ', ')" }
                Write-Hub $msg ERR; Start-Sleep 2; continue
            }
        }

        foreach ($t in $chosen) {
            $cred = if ($t.Tipo -eq 'Servidor') { Get-HubServerCredential } else { Get-HubStationCredential }
            if (-not $cred) { continue }

            $probe = Test-HubHost -ComputerName $t.Nome
            if (-not $probe.WinRM) {
                $why = if ($probe.Ping) { 'responde ao ping, mas WinRM (5985) está fechado' } else { 'não responde (desligado ou fora da rede)' }
                if (-not (Confirm-HubAction "$($t.Nome) $why. Tentar conectar mesmo assim?")) { continue }
            }
            Start-HubRemoteWindow -ComputerName $t.Nome -Credential $cred
            Write-Hub "Janela aberta para $($t.Nome). O Hub continua ativo." OK
            Write-HubAudit -Action 'acesso.remoto' -Target $t.Nome
        }
        Start-Sleep 1
    }
}
