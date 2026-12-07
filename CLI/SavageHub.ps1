#Requires -Version 7
# Savage Hub - CLI de administração de TI (Empresa Exemplo)
# Menu principal: orquestra os módulos em Scripts\ usando o núcleo em Modules\ e a configuração em config\hub.json

$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8

$HubRoot = Split-Path $PSScriptRoot -Parent
Import-Module (Join-Path $HubRoot 'Modules\SavageHub.Core.psm1') -Force

try { $null = Get-HubConfig }
catch { Write-Host "Falha ao carregar a configuração: $($_.Exception.Message)" -ForegroundColor Red; Read-Host 'ENTER para sair'; return }

# Carrega os módulos de funcionalidade (cada arquivo define suas funções; Monitor.ps1 roda em janela própria)
foreach ($file in Get-ChildItem (Join-Path $HubRoot 'Scripts') -Filter '*.ps1' | Where-Object Name -ne 'Monitor.ps1') {
    . $file.FullName
}

function Start-HubMonitor {
    Start-Process pwsh.exe -ArgumentList '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', (Join-Path $HubRoot 'Scripts\Monitor.ps1')
    Write-Hub 'Monitor iniciado em nova janela. O Hub continua ativo.' OK
    Write-HubAudit -Action 'monitor.iniciar' -Target (Get-HubConfig).Servidor.Nome
    Start-Sleep 2
}

function Show-HubAjuda {
    Show-HubHeader 'Ajuda'
    @(
        'Digite o número da opção e pressione ENTER.'
        'Em listas: use vírgulas e faixas para escolher vários itens (ex: 1,3 | 2-5 | todos).'
        'A senha é pedida uma vez por sessão (servidor / estações); use [10] para esquecê-las.'
        'Ações que alteram a PRODUÇÃO (parar/reiniciar serviços) exigem digitar CONFIRMAR.'
        'Toda ação relevante é registrada em Logs\ (opção [9] para consultar).'
        'Máquinas, serviços e executáveis são editados em config\hub.json - sem mexer em código.'
    ) | ForEach-Object { Write-Hub $_ INFO }
    Wait-HubKey
}

$menu = @(
    @{ Section = 'MONITORAMENTO' }
    @{ Key = 1; Text = 'Monitor contínuo de serviços (nova janela)'; Run = { Start-HubMonitor } }
    @{ Key = 2; Text = 'Saúde do servidor (CPU, memória, discos)'; Run = { Invoke-HubSaudeServidor } }
    @{ Key = 3; Text = 'Diagnóstico de rede das máquinas (ping + WinRM)'; Run = { Invoke-HubDiagnostico } }
    @{ Section = 'SERVIDOR' }
    @{ Key = 4; Text = 'Serviços: status / iniciar / parar / reiniciar'; Run = { Invoke-HubServices } }
    @{ Key = 5; Text = 'Executar appservers (.exe)'; Run = { Invoke-HubExecutaveis } }
    @{ Key = 6; Text = 'Logs de erros e avisos (System, Application, RDP)'; Run = { Invoke-HubLogs } }
    @{ Section = 'ESTAÇÕES' }
    @{ Key = 7; Text = 'Acesso remoto (PS Remoting)'; Run = { Invoke-HubAcesso } }
    @{ Key = 8; Text = 'Padronizar wallpaper dos usuários'; Run = { Invoke-HubWallpaper } }
    @{ Section = 'HUB' }
    @{ Key = 9; Text = 'Auditoria (histórico de ações)'; Run = { Show-HubAuditoria } }
    @{ Key = 10; Text = 'Esquecer credenciais da sessão'; Run = { Clear-HubCredentials; Write-Hub 'Credenciais removidas da memória.' OK; Start-Sleep 1 } }
    @{ Key = 11; Text = 'Ajuda'; Run = { Show-HubAjuda } }
)
$actions = @{}
$menu | Where-Object { $_.Key } | ForEach-Object { $actions["$($_.Key)"] = $_.Run }
$actions['help'] = $actions['ajuda'] = $actions['11']

Write-HubAudit -Action 'hub.iniciar' -Target $env:COMPUTERNAME
while ($true) {
    $choice = Show-HubMenu -Title 'Menu principal' -Items $menu -BackText 'Sair'
    if ($choice -eq '0') { break }
    $run = $actions[$choice.ToLower()]
    if (-not $run) { Write-Hub 'Opção inválida.' ERR; Start-Sleep 1; continue }
    try { & $run }
    catch { Write-Hub "Erro inesperado: $($_.Exception.Message)" ERR; Write-HubAudit -Action 'hub.erro' -Target $choice -Result 'ERRO' -Detail $_.Exception.Message; Wait-HubKey }
}
Clear-HubCredentials
Write-HubAudit -Action 'hub.encerrar' -Target $env:COMPUTERNAME
Write-Host "`nAté a próxima!" -ForegroundColor Green
