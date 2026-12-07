# Execução dos appservers (.exe) no servidor, um após o outro

function Invoke-HubExecutaveis {
    $cfg = Get-HubConfig
    $exes = @($cfg.Executaveis)

    while ($true) {
        $items = for ($i = 0; $i -lt $exes.Count; $i++) { @{ Key = $i + 1; Text = $exes[$i].Nome } }
        $answer = Show-HubMenu -Title 'Executar appservers (.exe)' -Items $items -BackText 'Voltar ao menu principal' `
            -Prompt 'Opção (ex: 1,3 | 2-4 | todos)'
        if ($answer -eq '0') { return }

        try { $sel = ConvertTo-HubSelection -Text $answer -Max $exes.Count }
        catch { Write-Hub $_.Exception.Message ERR; Start-Sleep 2; continue }

        $chosen = @($sel | ForEach-Object { $exes[$_ - 1] })
        $chosen | ForEach-Object { Write-Hub "$($_.Nome)  ->  $($_.Caminho)" DIM }
        if (-not (Confirm-HubAction "Executar $($chosen.Count) executável(is) no servidor $($cfg.Servidor.Nome) (PRODUÇÃO).")) { continue }

        $cred = Get-HubServerCredential
        if (-not $cred) { continue }

        foreach ($exe in $chosen) {
            Write-Hub "Executando $($exe.Nome)..." INFO
            try {
                Invoke-Command -ComputerName $cfg.Servidor.Nome -Credential $cred -ArgumentList $exe.Caminho -ErrorAction Stop -ScriptBlock {
                    param($path)
                    if (-not (Test-Path -LiteralPath $path)) { throw "Executável não encontrado: $path" }
                    & $path
                }
                Write-Hub "$($exe.Nome) finalizado." OK
                Write-HubAudit -Action 'exe.executar' -Target "$($cfg.Servidor.Nome):$($exe.Caminho)"
            } catch {
                Write-Hub "$($exe.Nome): $($_.Exception.Message)" ERR
                Reset-HubCredentialOnAuthError -ErrorRecord $_ -UserName $cfg.Servidor.Usuario -Scope 'Servidor'
                Write-HubAudit -Action 'exe.executar' -Target "$($cfg.Servidor.Nome):$($exe.Caminho)" -Result 'ERRO' -Detail $_.Exception.Message
            }
            if ($chosen.Count -gt 1 -and $exe -ne $chosen[-1]) { Wait-HubKey 'Pressione ENTER para ir ao próximo' }
        }
        Wait-HubKey
    }
}
