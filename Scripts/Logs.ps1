# Consulta de eventos (erros/avisos) do servidor, com resumo e exportação para CSV

function Invoke-HubLogs {
    $cfg = Get-HubConfig
    $sources = @($cfg.Logs)

    while ($true) {
        $items = for ($i = 0; $i -lt $sources.Count; $i++) { @{ Key = $i + 1; Text = $sources[$i].Nome } }
        $c = Show-HubMenu -Title "Logs do servidor $($cfg.Servidor.Nome)" -Items $items -BackText 'Voltar ao menu principal'
        if ($c -eq '0') { return }
        if ($c -notmatch '^\d+$' -or [int]$c -lt 1 -or [int]$c -gt $sources.Count) { Write-Hub 'Opção inválida.' ERR; Start-Sleep 1; continue }
        $src = $sources[[int]$c - 1]

        $hoursText = Read-Host 'Janela em horas [24]'
        $hours = 24
        if ($hoursText -and -not [int]::TryParse($hoursText, [ref]$hours) -or $hours -lt 1) { $hours = 24 }

        $cred = Get-HubServerCredential
        if (-not $cred) { continue }

        Write-Hub "Consultando $($src.Nome) (últimas $hours h)..." INFO
        try {
            $res = Invoke-Command -ComputerName $cfg.Servidor.Nome -Credential $cred -ErrorAction Stop `
                -ArgumentList @($src.Log), $hours -ScriptBlock {
                param($logs, $h)
                $start = (Get-Date).AddHours(-[int]$h)
                $evs = [System.Collections.Generic.List[object]]::new()
                $errs = [System.Collections.Generic.List[string]]::new()
                foreach ($l in @($logs)) {   # um log por vez: o erro real de cada um aparece
                    try {
                        Get-WinEvent -FilterHashtable @{ LogName = [string]$l; Level = 2, 3; StartTime = $start } -MaxEvents 2000 -ErrorAction Stop |
                            Select-Object TimeCreated, LogName, ProviderName, Id, LevelDisplayName, Message | ForEach-Object { $evs.Add($_) }
                    } catch {
                        if ($_.FullyQualifiedErrorId -like '*NoMatchingEventsFound*' -or $_.Exception.Message -match 'No events were found|Nenhum evento') { continue }
                        $errs.Add("${l}: $($_.Exception.Message)")
                    }
                }
                [pscustomobject]@{ Events = @($evs); Errors = @($errs) }
            }
            $events = @($res.Events)
            foreach ($e in @($res.Errors)) { Write-Hub $e ERR }
        } catch {
            Write-Hub $_.Exception.Message ERR
            Reset-HubCredentialOnAuthError -ErrorRecord $_ -UserName $cfg.Servidor.Usuario -Scope 'Servidor'
            Write-HubAudit -Action 'logs.consultar' -Target $src.Nome -Result 'ERRO' -Detail $_.Exception.Message
            Wait-HubKey; continue
        }
        Write-HubAudit -Action 'logs.consultar' -Target $src.Nome -Detail "$($events.Count) eventos em ${hours}h"

        if ($events.Count -eq 0) { Write-Hub "Nenhum erro/aviso nas últimas $hours h." OK; Wait-HubKey; continue }

        $errors = @($events | Where-Object { $_.LevelDisplayName -in 'Error', 'Erro' }).Count
        Write-Host ''
        Write-Hub "$($events.Count) eventos ($errors erros, $($events.Count - $errors) avisos)" WARN
        Write-Host "`nTop 10 por origem/ID:" -ForegroundColor Cyan
        $events | Group-Object ProviderName, Id | Sort-Object Count -Descending | Select-Object -First 10 |
            Format-Table @{ n = 'Qtde'; e = { $_.Count } }, @{ n = 'Origem / ID'; e = { $_.Name } } -AutoSize

        Write-Host 'Mais recentes (50):' -ForegroundColor Cyan
        $events | Sort-Object TimeCreated -Descending | Select-Object -First 50 |
            Format-Table @{ n = 'Data'; e = { $_.TimeCreated.ToString('dd/MM HH:mm:ss') } }, Id, @{ n = 'Nível'; e = { $_.LevelDisplayName } },
            @{ n = 'Mensagem'; e = { ($_.Message -split "`r?`n")[0] } } -AutoSize -Wrap

        if ((Read-Host 'Exportar todos para CSV? (s/N)') -match '^(s|sim)$') {
            $file = Get-HubReportPath -Name 'logs'
            $events | Export-Csv -Path $file -NoTypeInformation -Encoding UTF8
            Write-Hub "Exportado: $file" OK
        }
        Wait-HubKey
    }
}
