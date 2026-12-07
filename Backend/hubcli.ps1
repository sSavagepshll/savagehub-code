# Ponte nao-interativa Backend <-> Python (contrato: docs\ARQUITETURA.md, secao 1)
# stdin: JSON {params, credentials, operator}; stdout: UMA linha JSON {ok,data,error}.
param([string]$Command = '')

$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
$WarningPreference = 'SilentlyContinue'
$InformationPreference = 'SilentlyContinue'
$VerbosePreference = 'SilentlyContinue'

$utf8 = [System.Text.UTF8Encoding]::new($false)
try { [Console]::OutputEncoding = $utf8; [Console]::InputEncoding = $utf8 } catch { }

function Out-Json {
    param($Ok, $Data, $Err)
    $obj = [ordered]@{ ok = $Ok; data = $Data; error = $Err }
    $json = ConvertTo-Json -InputObject $obj -Compress -Depth 8
    $json = $json -replace "[\r\n]+", ' '
    $bytes = $utf8.GetBytes($json + "`n")
    $out = [Console]::OpenStandardOutput()
    $out.Write($bytes, 0, $bytes.Length)
    $out.Flush()
}

function Fail { param([string]$Code, [string]$Message) throw "HUBERR|$Code|$Message" }

function Get-ErrCode {
    param([string]$Msg)
    if ($Msg -match 'Access is denied|Acesso negado|logon failure|Falha de logon|nome de usu|unknown user name|bad password|senha') { return 'AUTH' }
    if ($Msg -match 'cannot connect|n.o foi poss.vel conectar|WinRM|WSMan|timed out|timeout|tempo limite|expirou|cannot be resolved|n.o p.de ser resolvido|no such host|host desconhecido|connection|conex|unreachable|network path|caminho de rede|server name|nome do servidor') { return 'UNREACHABLE' }
    'REMOTE'
}

function Stop-OnRemoteError {
    param($ErrorRecord, [string]$Host_ = '')
    $m = $ErrorRecord.Exception.Message
    $m = ($m -split "\r?\n")[0]
    $code = Get-ErrCode $m
    $txt = switch ($code) {
        'AUTH' { "Credencial recusada por ${Host_}. Verifique usuário e senha." }
        'UNREACHABLE' { "Não foi possível conectar em ${Host_} (host ou WinRM inacessível): $m" }
        default { "Erro ao executar em ${Host_}: $m" }
    }
    Fail $code $txt
}

function Get-Param {
    param([string]$Name, $Default = $null)
    if ($script:Params -and $script:Params.PSObject.Properties[$Name] -and $null -ne $script:Params.$Name) { return $script:Params.$Name }
    $Default
}

function Get-NameList {
    param([bool]$Required = $true)
    $v = Get-Param 'names'
    if ($null -eq $v) { if ($Required) { Fail 'BAD_PARAMS' "Parâmetro 'names' é obrigatório." } else { return @() } }
    $list = @($v | ForEach-Object { [string]$_ } | Where-Object { $_ })
    if ($Required -and $list.Count -eq 0) { Fail 'BAD_PARAMS' "Parâmetro 'names' está vazio." }
    $list
}

function Get-Cred {
    param([ValidateSet('servidor', 'estacoes')][string]$Scope)
    $c = $null
    if ($script:Creds -and $script:Creds.PSObject.Properties[$Scope]) { $c = $script:Creds.$Scope }
    if (-not $c -or -not $c.user -or -not $c.password) { Fail 'NO_CREDENTIAL' "Credencial do escopo '$Scope' não informada." }
    $sec = ConvertTo-SecureString -String ([string]$c.password) -AsPlainText -Force
    [pscredential]::new([string]$c.user, $sec)
}

function New-ServerSession {
    param([pscredential]$Cred, [int]$OperationTimeoutMs = 120000)
    $cfg = Get-HubConfig
    $opt = New-PSSessionOption -OpenTimeout 8000 -OperationTimeout $OperationTimeoutMs -CancelTimeout 5000
    try { New-PSSession -ComputerName $cfg.Servidor.Nome -Credential $Cred -SessionOption $opt -ErrorAction Stop }
    catch {
        $m = ($_.Exception.Message -split "\r?\n")[0]
        if ((Get-ErrCode $m) -eq 'AUTH') { Fail 'AUTH' "Credencial recusada pelo servidor $($cfg.Servidor.Nome). Verifique usuário e senha." }
        Fail 'UNREACHABLE' "Não foi possível conectar no servidor $($cfg.Servidor.Nome): $m"
    }
}

# ---------------- comandos ----------------

function Invoke-CmdHostsTest {
    $cfg = Get-HubConfig
    $names = Get-NameList -Required $false
    if ($names.Count -eq 0) { $names = @($cfg.Servidor.Nome) + @($cfg.Estacoes | ForEach-Object { $_.Nome }) }
    $def = ${function:Test-HubHost}.ToString()
    $res = @($names | ForEach-Object -ThrottleLimit 20 -Parallel {
            $r = & ([scriptblock]::Create($using:def)) -ComputerName $_
            [pscustomobject]@{ name = $_; ping = [bool]$r.Ping; winrm = [bool]$r.WinRM }
        })
    $order = @{}; for ($i = 0; $i -lt $names.Count; $i++) { $order[$names[$i]] = $i }
    @($res | Sort-Object { $order[$_.name] })
}

function Invoke-CmdServerHealth {
    $cred = Get-Cred 'servidor'
    $s = New-ServerSession $cred
    try {
        $h = Invoke-Command -Session $s -ErrorAction Stop -ScriptBlock {
            $os = Get-CimInstance Win32_OperatingSystem
            [pscustomobject]@{
                uptime_s     = [int64]((Get-Date) - $os.LastBootUpTime).TotalSeconds
                cpu_pct      = [double]([math]::Round((Get-CimInstance Win32_Processor | Measure-Object LoadPercentage -Average).Average))
                mem_total_gb = [math]::Round($os.TotalVisibleMemorySize / 1MB, 1)
                mem_free_gb  = [math]::Round($os.FreePhysicalMemory / 1MB, 1)
                disks        = @(Get-CimInstance Win32_LogicalDisk -Filter 'DriveType=3' | ForEach-Object {
                        [pscustomobject]@{ unit = [string]$_.DeviceID; total_gb = [math]::Round($_.Size / 1GB, 1); free_gb = [math]::Round($_.FreeSpace / 1GB, 1) } })
                top          = @(Get-Process | Sort-Object WorkingSet64 -Descending | Select-Object -First 5 | ForEach-Object {
                        [pscustomobject]@{ name = [string]$_.ProcessName; mem_mb = [math]::Round($_.WorkingSet64 / 1MB) } })
            }
        }
    } catch { Stop-OnRemoteError $_ 'servidor' } finally { Remove-PSSession $s -ErrorAction SilentlyContinue }
    [ordered]@{
        uptime_s = $h.uptime_s; cpu_pct = $h.cpu_pct; mem_total_gb = $h.mem_total_gb; mem_free_gb = $h.mem_free_gb
        disks = @($h.disks | ForEach-Object { [ordered]@{ unit = $_.unit; total_gb = $_.total_gb; free_gb = $_.free_gb } })
        top = @($h.top | ForEach-Object { [ordered]@{ name = $_.name; mem_mb = $_.mem_mb } })
    }
}

function Invoke-CmdServicesStatus {
    $cfg = Get-HubConfig
    $cred = Get-Cred 'servidor'
    $names = @($cfg.Servicos | ForEach-Object { $_.Nome })
    $s = New-ServerSession $cred
    try {
        $found = @(Invoke-Command -Session $s -ArgumentList (, $names) -ErrorAction Stop -ScriptBlock {
                param($n)
                Get-Service -Name $n -ErrorAction SilentlyContinue |
                    ForEach-Object { [pscustomobject]@{ Name = $_.Name; Status = [string]$_.Status; StartType = [string]$_.StartType } }
            })
    } catch { Stop-OnRemoteError $_ 'servidor' } finally { Remove-PSSession $s -ErrorAction SilentlyContinue }
    $map = @{}; foreach ($f in $found) { $map[$f.Name.ToLower()] = $f }
    @($cfg.Servicos | ForEach-Object {
            $st = $map[$_.Nome.ToLower()]
            [ordered]@{
                name = $_.Nome
                status = $(if ($st) { $st.Status } else { 'NotFound' })
                start_type = $(if ($st) { $st.StartType } else { '' })
                monitor = ($_.Monitorar -ne $false)
            }
        })
}

function Invoke-CmdServicesAction {
    $cfg = Get-HubConfig
    $action = [string](Get-Param 'action')
    if ($action -notin 'start', 'stop', 'restart') { Fail 'BAD_PARAMS' "Parâmetro 'action' deve ser start, stop ou restart." }
    $req = Get-NameList
    $all = @($cfg.Servicos | ForEach-Object { $_.Nome })
    $unknown = @($req | Where-Object { $_ -notin $all })
    if ($unknown.Count) { Fail 'BAD_PARAMS' "Serviço(s) fora da configuração: $($unknown -join ', ')" }
    $cred = Get-Cred 'servidor'

    $startOrder = @($all | Where-Object { $_ -in $req })
    $stopOrder = @($startOrder | Sort-Object { [array]::IndexOf($all, $_) } -Descending)

    $batch = {
        param($names, $act)
        # A sessão remota tem preferências próprias: sem isso os avisos "Waiting for service..." e o progresso
        # voltam pela sessão e podem vazar no stdout antes da linha JSON de resposta.
        $ProgressPreference = 'SilentlyContinue'; $WarningPreference = 'SilentlyContinue'
        $InformationPreference = 'SilentlyContinue'; $VerbosePreference = 'SilentlyContinue'
        $want = if ($act -eq 'Start') { 'Running' } else { 'Stopped' }
        foreach ($n in $names) {
            $o = [pscustomobject]@{ Servico = $n; Antes = $null; Depois = $null; Erro = $null }
            try {
                $s = Get-Service -Name $n -ErrorAction Stop
                $o.Antes = [string]$s.Status
                $actErr = $null
                if ($act -eq 'Start' -and $s.Status -ne 'Running') {
                    if ($s.Status -ne 'StartPending') {
                        try { Start-Service -InputObject $s -ErrorAction Stop -WarningAction SilentlyContinue } catch { $actErr = $_.Exception.Message }
                    }
                } elseif ($act -eq 'Stop' -and $s.Status -ne 'Stopped') {
                    if ($s.Status -ne 'StopPending') {
                        try { Stop-Service -InputObject $s -Force -ErrorAction Stop -WarningAction SilentlyContinue } catch { $actErr = $_.Exception.Message }
                    }
                }
                # Aguarda e confirma o estado real no servidor (serviços do ERP podem concluir após o timeout inicial do SCM)
                $deadline = (Get-Date).AddSeconds(90)
                while ($true) {
                    $s.Refresh()
                    $cur = [string]$s.Status
                    if ($cur -eq $want) { break }
                    if ((Get-Date) -ge $deadline) { break }
                    if ($cur -notin 'StartPending', 'StopPending', 'ContinuePending', 'PausePending') {
                        Start-Sleep -Milliseconds 1500
                        $s.Refresh()
                        break
                    }
                    Start-Sleep -Milliseconds 1000
                }
                $s.Refresh()
                $o.Depois = [string]$s.Status
                if ($o.Depois -ne $want) {
                    $o.Erro = if ($actErr) { $actErr } else { "Serviço permaneceu em '$($o.Depois)' após aguardar 90s (esperado: $want)." }
                }
            } catch { $o.Erro = $_.Exception.Message }
            $o
        }
    }

    $rec = [ordered]@{}
    foreach ($n in $startOrder) { $rec[$n] = [ordered]@{ name = $n; action = $action; before = $null; after = $null; error = $null } }

    $mult = if ($action -eq 'restart') { 2 } else { 1 }
    $opTimeoutMs = [math]::Min(900000, [math]::Max(180000, 95000 * $startOrder.Count * $mult))
    $s = New-ServerSession $cred -OperationTimeoutMs $opTimeoutMs
    try {
        $phases = @()
        if ($action -in 'stop', 'restart') { $phases += , @('Stop', $stopOrder) }
        if ($action -in 'start', 'restart') { $phases += , @('Start', $startOrder) }
        foreach ($ph in $phases) {
            $out = @(Invoke-Command -Session $s -ArgumentList $ph[1], $ph[0] -ScriptBlock $batch -ErrorAction Stop)
            foreach ($r in $out) {
                $x = $rec[[string]$r.Servico]
                if ($null -eq $x.before) { $x.before = $r.Antes }
                if ($r.Depois) { $x.after = $r.Depois }
                if ($r.Erro) { $x.error = $(if ($x.error) { "$($x.error); $($r.Erro)" } else { $r.Erro }) }
            }
        }
    } catch { Stop-OnRemoteError $_ 'servidor' } finally { Remove-PSSession $s -ErrorAction SilentlyContinue }

    $items = @($rec.Values)
    foreach ($x in $items) {
        $ok = -not $x.error
        Write-HubAudit -Action "servico.$action" -Target "$($cfg.Servidor.Nome)\$($x.name)" -Result $(if ($ok) { 'OK' } else { 'ERRO' }) `
            -Detail ("operador=$script:Operator; " + $(if ($ok) { "$($x.before)->$($x.after)" } else { $x.error }))
    }
    $items
}

function Invoke-CmdLogsQuery {
    $cfg = Get-HubConfig
    $sources = @($cfg.Logs)
    $idx = Get-Param 'source_index'
    if ($null -eq $idx -or "$idx" -notmatch '^\d+$' -or [int]$idx -ge $sources.Count) { Fail 'BAD_PARAMS' "Parâmetro 'source_index' inválido (0 a $($sources.Count - 1))." }
    $hours = [int](Get-Param 'hours' 24); if ($hours -lt 1) { Fail 'BAD_PARAMS' "Parâmetro 'hours' deve ser >= 1." }
    $max = [int](Get-Param 'max' 500); if ($max -lt 1) { Fail 'BAD_PARAMS' "Parâmetro 'max' deve ser >= 1." }
    $src = $sources[[int]$idx]
    $cred = Get-Cred 'servidor'
    $logs = @($src.Log)
    $ids = if ($src.PSObject.Properties['Ids'] -and $src.Ids) { @($src.Ids | ForEach-Object { [int]$_ }) } else { @() }
    $allLevels = [bool]($src.PSObject.Properties['AllLevels'] -and $src.AllLevels)
    $s = New-ServerSession $cred
    try {
        $res = Invoke-Command -Session $s -ArgumentList $logs, $hours, $max, $ids, $allLevels -ErrorAction Stop -ScriptBlock {
            param($logs, $h, $mx, $ids, $allLevels)
            # Um log por vez: um log problemático não derruba os demais e o erro real aparece.
            $start = (Get-Date).AddHours(-[int]$h)
            $evs = [System.Collections.Generic.List[object]]::new()
            $errs = [System.Collections.Generic.List[string]]::new()
            foreach ($l in @($logs)) {
                try {
                    $flt = @{ LogName = [string]$l; StartTime = $start }
                    if ($ids -and @($ids).Count -gt 0) { $flt['Id'] = @($ids | ForEach-Object { [int]$_ }) }
                    if (-not $allLevels) { $flt['Level'] = 2, 3 }
                    Get-WinEvent -FilterHashtable $flt -MaxEvents ([int]$mx) -ErrorAction Stop |
                        ForEach-Object {
                            $evs.Add([pscustomobject]@{
                                    time = $_.TimeCreated.ToString('o'); log = [string]$_.LogName; provider = [string]$_.ProviderName
                                    id = [int]$_.Id; level = [string]$_.LevelDisplayName; message = [string]$_.Message
                                })
                        }
                } catch {
                    if ($_.FullyQualifiedErrorId -like '*NoMatchingEventsFound*' -or $_.Exception.Message -match 'No events were found|Nenhum evento') { continue }
                    $errs.Add("${l}: $($_.Exception.Message)")
                }
            }
            [pscustomobject]@{ events = @($evs); errors = @($errs) }
        }
    } catch { Stop-OnRemoteError $_ 'servidor' } finally { Remove-PSSession $s -ErrorAction SilentlyContinue }
    $ev = @($res.events)
    $errs = @($res.errors)
    if ($errs.Count -and -not $ev.Count) { Fail 'REMOTE' "Falha ao ler o(s) log(s) no servidor: $($errs -join ' | ')" }
    Write-HubAudit -Action 'logs.consultar' -Target $src.Nome -Result $(if ($errs.Count) { 'PARCIAL' } else { 'OK' }) -Detail "operador=$script:Operator; $($ev.Count) eventos em ${hours}h$(if ($errs.Count) { '; erros: ' + ($errs -join ' | ') })"
    $list = @($ev | Sort-Object time -Descending | Select-Object -First $max | ForEach-Object {
            [ordered]@{ time = $_.time; log = $_.log; provider = $_.provider; id = $_.id; level = $_.level; message = $_.message }
        })
    [ordered]@{ total = $ev.Count; events = $list; errors = $errs }
}

function Invoke-CmdWallpaperApply {
    $cfg = Get-HubConfig
    $wp = $cfg.Wallpaper
    $names = Get-NameList
    $known = @($cfg.Estacoes | ForEach-Object { $_.Nome })
    $unknown = @($names | Where-Object { $_ -notin $known })
    if ($unknown.Count) { Fail 'BAD_PARAMS' "Estação(ões) fora da configuração: $($unknown -join ', ')" }
    $cred = Get-Cred 'estacoes'

    try { $img = Resolve-HubWallpaperSource -Path ([string]$wp.Origem) -Style ([int]$wp.Estilo) -CredentialProvider { $cred } }
    catch { Fail 'BAD_PARAMS' $_.Exception.Message }
    $worker = Get-HubWallpaperWorker
    $src = $img.Path; $ext = $img.Extension; $estilo = $img.Style
    $par = [int]$(if ($wp.Paralelismo) { $wp.Paralelismo } else { 10 })
    $results = @($names | ForEach-Object -ThrottleLimit $par -Parallel {
            & ([scriptblock]::Create($using:worker)) $_ $using:cred $using:src $using:ext $using:estilo
        })
    $byName = @{}; foreach ($r in $results) { $byName[$r.name] = $r }
    $items = @($names | ForEach-Object {
            $r = $byName[$_]
            if (-not $r) { $r = [pscustomobject]@{ name = $_; status = 'ERRO'; online = 0; offline = 0; detail = 'sem resultado' } }
            Write-HubAudit -Action 'wallpaper.aplicar' -Target $r.name -Result $r.status -Detail "operador=$script:Operator; $($r.detail)"
            [ordered]@{ name = $r.name; status = $r.status; online = $r.online; offline = $r.offline; detail = $r.detail }
        })
    $items
}

function Invoke-CmdAuditRead {
    $limit = [int](Get-Param 'limit' 100); if ($limit -lt 1) { Fail 'BAD_PARAMS' "Parâmetro 'limit' deve ser >= 1." }
    $dir = Join-Path (Get-HubRoot) 'Logs'
    $out = [System.Collections.Generic.List[object]]::new()
    if (Test-Path $dir) {
        $files = @(Get-ChildItem $dir -Filter 'audit-*.log' -File | Sort-Object Name -Descending)
        foreach ($f in $files) {
            $lines = @(Get-Content $f.FullName -Encoding UTF8 -ErrorAction SilentlyContinue)
            for ($i = $lines.Count - 1; $i -ge 0 -and $out.Count -lt $limit; $i--) {
                if (-not $lines[$i].Trim()) { continue }
                try { $e = $lines[$i] | ConvertFrom-Json -DateKind String } catch { continue }
                $out.Add([ordered]@{ time = [string]$e.Time; user = [string]$e.User; host = [string]$e.Host; action = [string]$e.Action
                        target = [string]$e.Target; result = [string]$e.Result; detail = [string]$e.Detail })
            }
            if ($out.Count -ge $limit) { break }
        }
    }
    @($out | Sort-Object { $_.time } -Descending)
}

# Comandos da Fase 2 e Seguranca (Fase 3)
. (Join-Path $PSScriptRoot 'commands\fase2.ps1')
. (Join-Path $PSScriptRoot 'commands\seguranca.ps1')

# ---------------- principal ----------------
try {
    $reader = [System.IO.StreamReader]::new([Console]::OpenStandardInput(), $utf8)
    $raw = $reader.ReadToEnd()
    $script:Params = $null; $script:Creds = $null; $script:Operator = ''
    if ($raw -and $raw.Trim()) {
        try { $req = $raw | ConvertFrom-Json } catch { Fail 'BAD_PARAMS' 'JSON de entrada inválido.' }
        if ($req -isnot [pscustomobject]) { Fail 'BAD_PARAMS' 'JSON de entrada deve ser um objeto.' }
        $script:Params = $req.params; $script:Creds = $req.credentials
        if ($req.operator) { $script:Operator = [string]$req.operator }
    }
    if (-not $script:Operator) { $script:Operator = "$env:USERDOMAIN\$env:USERNAME" }

    $handlers = @{
        'hosts.test' = 'Invoke-CmdHostsTest'; 'server.health' = 'Invoke-CmdServerHealth'; 'services.status' = 'Invoke-CmdServicesStatus'
        'services.action' = 'Invoke-CmdServicesAction'; 'logs.query' = 'Invoke-CmdLogsQuery'; 'wallpaper.apply' = 'Invoke-CmdWallpaperApply'
        'audit.read' = 'Invoke-CmdAuditRead'
        'sessions.list' = 'Invoke-CmdSessionsList'; 'sessions.logoff' = 'Invoke-CmdSessionsLogoff'; 'sessions.message' = 'Invoke-CmdSessionsMessage'
        'inventory.collect' = 'Invoke-CmdInventoryCollect'; 'stations.action' = 'Invoke-CmdStationsAction'
        'security.processes' = 'Invoke-CmdSecProcesses'; 'security.process_kill' = 'Invoke-CmdSecProcessKill'
        'security.shadows' = 'Invoke-CmdSecShadows'; 'security.network' = 'Invoke-CmdSecNetwork'
        'security.ransomware' = 'Invoke-CmdSecRansomware'; 'security.accounts' = 'Invoke-CmdSecAccounts'
        'security.auth_events' = 'Invoke-CmdSecAuthEvents'; 'security.service_anomalies' = 'Invoke-CmdSecServiceAnomalies'
        'security.dns' = 'Invoke-CmdSecDns'
    }
    if (-not $Command -or -not $handlers.ContainsKey($Command)) { Fail 'BAD_PARAMS' "Comando desconhecido: '$Command'." }

    Import-Module (Join-Path (Split-Path $PSScriptRoot -Parent) 'Modules\SavageHub.Core.psm1') -Force -DisableNameChecking 3>$null 6>$null

    $data = & $handlers[$Command] 6>$null 5>$null 4>$null 3>$null
    if ($Command -in 'hosts.test', 'services.status', 'services.action', 'wallpaper.apply', 'audit.read', 'sessions.list', 'sessions.logoff', 'sessions.message', 'inventory.collect', 'stations.action') { $data = @($data) }
    Out-Json $true $data $null
} catch {
    $m = $_.Exception.Message
    if ($m -match '^HUBERR\|([A-Z_]+)\|(.*)$') { $code = $Matches[1]; $msg = $Matches[2] }
    else { $code = 'INTERNAL'; $msg = "Erro interno: $m" }
    [Console]::Error.WriteLine("[hubcli] $Command -> $code : $msg")
    Out-Json $false $null ([ordered]@{ code = $code; message = $msg })
}
exit 0
