#Requires -Version 7
# Monitor contínuo dos serviços do servidor. Roda em janela própria (iniciado pelo Hub) ou standalone.
# Alerta somente quando o estado MUDA (e a cada N ciclos enquanto persistir) e avisa na recuperação.

Import-Module (Join-Path (Split-Path $PSScriptRoot -Parent) 'Modules\SavageHub.Core.psm1') -Force
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
Add-Type -AssemblyName System.Windows.Forms, System.Drawing

$cfg      = Get-HubConfig
$server   = $cfg.Servidor.Nome
$names    = @($cfg.Servicos | Where-Object { $_.Monitorar -ne $false } | ForEach-Object Nome)
$interval = [int]$cfg.Monitor.IntervaloSegundos
$realert  = [int]$cfg.Monitor.RealertarACadaCiclos
$logSource = 'MonitoramentoERP'

# Fonte do Event Log (criar exige administrador; sem isso segue só com console + balão)
$canLog = $false
try {
    if (-not [System.Diagnostics.EventLog]::SourceExists($logSource)) { [System.Diagnostics.EventLog]::CreateEventSource($logSource, 'Application') }
    $canLog = $true
} catch { Write-Hub "Event Log indisponível (execute como administrador uma vez para criar a fonte '$logSource')." WARN }

$notify = [System.Windows.Forms.NotifyIcon]::new()
$notify.Icon = [System.Drawing.SystemIcons]::Application
$notify.Visible = $true

function Send-Alert {
    param([string]$Title, [string]$Message, [ValidateSet('Error', 'Warning', 'Information')][string]$Type, [int]$EventId)
    if ($canLog) { try { [System.Diagnostics.EventLog]::WriteEntry($logSource, $Message, $Type, $EventId) } catch { } }
    $notify.ShowBalloonTip(5000, $Title, $Message, [System.Windows.Forms.ToolTipIcon]::$(if ($Type -eq 'Information') { 'Info' } else { $Type }))
    Write-HubAudit -Action 'monitor.alerta' -Target $server -Result $Type -Detail $Message
}

$cred = Get-HubServerCredential
if (-not $cred) { Write-Hub 'Sem credencial. Encerrando.' ERR; Start-Sleep 2; return }

Write-Hub "Monitorando $($names.Count) serviços em '$server' a cada ${interval}s. Pressione Q para sair." INFO
$state = @{}; $lastAlert = @{}; $cycle = 0

function Update-State {
    param([string]$Key, [string]$New, [string]$BadMessage, [string]$Title, [int]$EventId)
    $prev = $state[$Key]
    if ($New -ne 'OK') {
        $due = ($null -eq $lastAlert[$Key]) -or (($cycle - $lastAlert[$Key]) -ge $realert)
        if ($prev -ne $New -or $due) { Send-Alert $Title $BadMessage Error $EventId; $lastAlert[$Key] = $cycle }
    } elseif ($prev -and $prev -ne 'OK') {
        Send-Alert 'Serviço recuperado' "$Key voltou ao normal em '$server'." Information 1010
        $lastAlert.Remove($Key)
    }
    $state[$Key] = $New
}

try {
    while ($true) {
        $cycle++
        Write-Host "`n--- Verificação #$cycle às $(Get-Date -Format 'HH:mm:ss') ---" -ForegroundColor Green
        $services = $null
        try {
            $services = @(Invoke-Command -ComputerName $server -Credential $cred -ArgumentList (, $names) -ErrorAction Stop -ScriptBlock {
                    param($n) Get-Service -Name $n -ErrorAction SilentlyContinue | ForEach-Object { [pscustomobject]@{ Name = $_.Name; Status = [string]$_.Status } }
                })
            Update-State '__conexao' 'OK' '' '' 1000
        } catch {
            Write-Hub "Sem conexão com $server : $($_.Exception.Message)" ERR
            if ($_.Exception.Message -match 'Access is denied|Acesso negado|logon failure') {
                Write-Hub 'Credencial recusada. Encerrando o monitor.' ERR; Start-Sleep 3; return
            }
            Update-State '__conexao' 'FALHA' "Não foi possível conectar em $server (rede/WinRM 5985)." 'ERRO DE CONEXÃO WINRM' 1000
        }

        if ($null -ne $services) {
            $byName = @{}; $services | ForEach-Object { $byName[$_.Name] = $_.Status }
            $running = 0
            foreach ($n in $names) {
                $st = if ($byName.ContainsKey($n)) { $byName[$n] } else { 'Inexistente' }
                if ($st -eq 'Running') {
                    $running++; Write-Hub "$n em execução" OK; Update-State $n 'OK' '' '' 1001
                } elseif ($st -eq 'Inexistente') {
                    Write-Hub "$n NÃO EXISTE no servidor" WARN; Update-State $n $st "O serviço '$n' não existe em '$server'." 'SERVIÇO INEXISTENTE' 1002
                } else {
                    Write-Hub "$n está $st" ERR; Update-State $n $st "O serviço '$n' está $st em '$server'." 'SERVIÇO PARADO!' 1001
                }
            }
            Write-Host "  Resumo: $running/$($names.Count) em execução" -ForegroundColor Cyan
        }

        while ([Console]::KeyAvailable) { [void][Console]::ReadKey($true) }
        for ($t = 0; $t -lt $interval; $t++) {
            Start-Sleep -Seconds 1
            if ([Console]::KeyAvailable -and [Console]::ReadKey($true).Key -eq 'Q') { Write-Hub 'Encerrando monitor.' INFO; return }
        }
    }
} finally {
    $notify.Visible = $false
    $notify.Dispose()
}
