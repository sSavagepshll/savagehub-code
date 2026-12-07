# Comandos de Seguranca e Deteccao de Ameacas (dot-sourced por hubcli.ps1).
# Usa helpers de hubcli.ps1: Fail, Get-Param, Get-Cred, New-ServerSession, Stop-OnRemoteError.

function Resolve-SecTarget {
    $cfg = Get-HubConfig
    $target = [string](Get-Param 'target' 'servidor')
    if (-not $target) { $target = 'servidor' }
    if ($target -eq 'servidor' -or $target -ieq [string]$cfg.Servidor.Nome) {
        return [ordered]@{ scope = 'servidor'; host = [string]$cfg.Servidor.Nome; is_server = $true }
    }
    $known = @($cfg.Estacoes | ForEach-Object { $_.Nome })
    $match = $known | Where-Object { $_ -ieq $target } | Select-Object -First 1
    if (-not $match) { Fail 'BAD_PARAMS' "Alvo desconhecido: '$target'." }
    [ordered]@{ scope = 'estacoes'; host = [string]$match; is_server = $false }
}

function New-TargetSession {
    param([hashtable]$TargetInfo)
    $cred = Get-Cred $TargetInfo.scope
    if ($TargetInfo.is_server) { return New-ServerSession $cred }
    $opt = New-PSSessionOption -OpenTimeout 8000 -OperationTimeout 120000 -CancelTimeout 5000
    try { New-PSSession -ComputerName $TargetInfo.host -Credential $cred -SessionOption $opt -ErrorAction Stop }
    catch {
        $m = ($_.Exception.Message -split "\r?\n")[0]
        if ((Get-ErrCode $m) -eq 'AUTH') { Fail 'AUTH' "Credencial recusada por $($TargetInfo.host). Verifique usuário e senha." }
        Fail 'UNREACHABLE' "Não foi possível conectar em $($TargetInfo.host): $m"
    }
}

# ---------------- 1. Processos em tempo real (varredura + cmdline) ----------------
$script:SecProcessesBlock = {
    param($whitelist)
    $wl = @($whitelist | Where-Object { $_ } | ForEach-Object { ([string]$_).ToLower() })

    $critRules = @(
        @{ rx = '(?i)\b(mimikatz|sekurlsa|lsadump|pypykatz|nanodump|lazagne|rubeus|sharphound|bloodhound|seatbelt|cobalt|meterpreter)\b'; reason = 'Ferramenta de roubo de credenciais / pós-exploração' }
        @{ rx = '(?i)(procdump.*lsass|comsvcs\.dll.*minidump)'; reason = 'Tentativa de dump de memória do LSASS' }
        @{ rx = '(?i)\b(psexec|psexesvc|paexec|wmiexec|smbexec|crackmapexec|netexec|impacket|evil-winrm|chisel|ligolo)\b'; reason = 'Ferramenta de movimentação lateral / túnel' }
        @{ rx = '(?i)(vssadmin.*(delete\s+shadows|resize\s+shadowstorage)|wmic.*shadowcopy.*delete|wbadmin.*delete\s+(catalog|systemstatebackup|backup)|bcdedit.*(recoveryenabled\s+no|bootstatuspolicy\s+ignoreallfailures))'; reason = 'Remoção de Shadow Copies / backup (indicador de ransomware)' }
        @{ rx = '(?i)(wevtutil.*\b(cl|clear-log)\b|Set-MpPreference.*DisableRealtimeMonitoring|Add-MpPreference.*ExclusionPath)'; reason = 'Desativação de logs ou Windows Defender' }
        @{ rx = '(?i)\b(xmrig|minerd|cgminer|bfgminer|nbminer|t-rex|lolminer|phoenixminer|gminer|stratum\+tcp|stratum\+ssl|cryptonight|randomx)\b'; reason = 'Minerador de criptomoedas detectado' }
    )
    $warnRules = @(
        @{ rx = '(?i)(powershell|pwsh).*(\s-e\b|\s-enc\b|-encodedcommand|frombase64string|downloadstring|invoke-expression|\biex\b|-w\s+hidden|-windowstyle\s+hidden)'; reason = 'PowerShell ofuscado / download em memória' }
        @{ rx = '(?i)(certutil.*-urlcache|mshta\s+https?:|regsvr32.*/i:https?:|rundll32.*javascript|bitsadmin.*/transfer|\b(nc|ncat|netcat)\.exe\b)'; reason = 'LOLBin / execução remota suspeita' }
        @{ rx = '(?i)\b(vssadmin|wbadmin|diskshadow|bcdedit|cipher\s+/w)\b'; reason = 'Utilitário sensível de recuperação/volume em execução' }
    )
    $suspPathRx = '(?i)^[a-z]:\\(Users\\Public|Windows\\Temp|ProgramData\\[^\\]+\.(exe|bat|ps1|vbs)|Users\\[^\\]+\\AppData\\Local\\Temp)\\'

    $procs = @(Get-CimInstance Win32_Process -ErrorAction Stop)
    $rows = [System.Collections.Generic.List[object]]::new()
    foreach ($p in $procs) {
        $name = [string]$p.Name
        $cmd = [string]$p.CommandLine
        $path = [string]$p.ExecutablePath
        $hay = "$name $cmd $path"
        $risk = 'ok'
        $reason = ''
        $isWl = ($wl -contains $name.ToLower())

        if (-not $isWl) {
            foreach ($r in $critRules) {
                if ($hay -match $r.rx) { $risk = 'crit'; $reason = $r.reason; break }
            }
            if ($risk -eq 'ok') {
                foreach ($r in $warnRules) {
                    if ($hay -match $r.rx) { $risk = 'warn'; $reason = $r.reason; break }
                }
            }
            if ($risk -eq 'ok' -and $path -and ($path -match $suspPathRx)) {
                $risk = 'warn'
                $reason = 'Executável rodando a partir de pasta temporária/pública'
            }
        }

        $owner = ''
        if ($risk -ne 'ok' -or [int64]$p.WorkingSetSize -ge 50MB) {
            try {
                $ow = Invoke-CimMethod -InputObject $p -MethodName GetOwner -ErrorAction Stop
                if ($ow -and $ow.User) { $owner = if ($ow.Domain) { "$($ow.Domain)\$($ow.User)" } else { [string]$ow.User } }
            } catch { }
        }
        $created = $null
        if ($p.CreationDate) { try { $created = ([datetime]$p.CreationDate).ToString('o') } catch { } }

        $rows.Add([pscustomobject]@{
                pid      = [int]$p.ProcessId
                ppid     = [int]$p.ParentProcessId
                name     = $name
                user     = $owner
                path     = $path
                cmdline  = if ($cmd.Length -gt 500) { $cmd.Substring(0, 500) } else { $cmd }
                mem_mb   = [math]::Round(([double]$p.WorkingSetSize) / 1MB, 1)
                created  = $created
                risk     = $risk
                reason   = $reason
            })
    }

    $susp = @($rows | Where-Object { $_.risk -ne 'ok' } | Sort-Object @{ e = { if ($_.risk -eq 'crit') { 0 } else { 1 } } }, @{ e = { -$_.mem_mb } })
    $norm = @($rows | Where-Object { $_.risk -eq 'ok' } | Sort-Object mem_mb -Descending | Select-Object -First ([math]::Max(0, 200 - $susp.Count)))
    $out = @($susp) + @($norm)
    [pscustomobject]@{
        total            = $rows.Count
        suspicious_count = $susp.Count
        crit_count       = @($susp | Where-Object { $_.risk -eq 'crit' }).Count
        warn_count       = @($susp | Where-Object { $_.risk -eq 'warn' }).Count
        processes        = $out
    }
}

function Invoke-CmdSecProcesses {
    $cfg = Get-HubConfig
    $t = Resolve-SecTarget
    $wl = @()
    if ($cfg.Seguranca -and $cfg.Seguranca.ProcessosWhitelist) { $wl = @($cfg.Seguranca.ProcessosWhitelist) }
    $pWl = Get-Param 'whitelist'
    if ($pWl) { $wl = @($wl) + @($pWl) }

    $s = New-TargetSession $t
    try {
        $res = Invoke-Command -Session $s -ArgumentList (, @($wl)) -ErrorAction Stop -ScriptBlock $script:SecProcessesBlock
    } catch { Stop-OnRemoteError $_ $t.host } finally { Remove-PSSession $s -ErrorAction SilentlyContinue }

    $list = @($res.processes | ForEach-Object {
            [ordered]@{
                pid = [int]$_.pid; ppid = [int]$_.ppid; name = [string]$_.name; user = [string]$_.user
                path = [string]$_.path; cmdline = [string]$_.cmdline; mem_mb = [double]$_.mem_mb
                created = $_.created; risk = [string]$_.risk; reason = [string]$_.reason
            }
        })
    [ordered]@{
        host             = $t.host
        ts               = (Get-Date).ToString('o')
        total            = [int]$res.total
        suspicious_count = [int]$res.suspicious_count
        crit_count       = [int]$res.crit_count
        warn_count       = [int]$res.warn_count
        processes        = $list
    }
}

function Invoke-CmdSecProcessKill {
    $t = Resolve-SecTarget
    $pidVal = Get-Param 'pid'
    if ($null -eq $pidVal -or "$pidVal" -notmatch '^\d+$' -or [int]$pidVal -le 4) {
        Fail 'BAD_PARAMS' "Parâmetro 'pid' deve ser um inteiro maior que 4."
    }
    $pidInt = [int]$pidVal
    $s = New-TargetSession $t
    try {
        $res = Invoke-Command -Session $s -ArgumentList $pidInt -ErrorAction Stop -ScriptBlock {
            param($id)
            $p = Get-Process -Id $id -ErrorAction Stop
            $pname = [string]$p.ProcessName
            Stop-Process -Id $id -Force -ErrorAction Stop
            [pscustomobject]@{ pid = $id; name = $pname; ok = $true; error = $null }
        }
    } catch { Stop-OnRemoteError $_ $t.host } finally { Remove-PSSession $s -ErrorAction SilentlyContinue }

    Write-HubAudit -Action 'seguranca.process_kill' -Target "$($t.host)#$pidInt" -Result 'OK' -Detail "operador=$script:Operator; processo=$($res.name)"
    [ordered]@{ host = $t.host; pid = [int]$res.pid; name = [string]$res.name; ok = [bool]$res.ok; error = $res.error }
}

# ---------------- 2. Shadow Copies + vssadmin ----------------
$script:SecShadowsBlock = {
    $copies = @(try {
            Get-CimInstance Win32_ShadowCopy -ErrorAction Stop | Sort-Object InstallDate -Descending | ForEach-Object {
                [pscustomobject]@{
                    id           = [string]$_.ID
                    volume       = [string]$_.VolumeName
                    install_date = if ($_.InstallDate) { ([datetime]$_.InstallDate).ToString('o') } else { $null }
                    originating  = [string]$_.OriginatingMachine
                }
            }
        } catch { @() })

    $storage = @(try {
            Get-CimInstance Win32_ShadowStorage -ErrorAction Stop | ForEach-Object {
                [pscustomobject]@{
                    volume       = [string]$_.Volume
                    used_gb      = [math]::Round(([double]$_.UsedSpace) / 1GB, 2)
                    allocated_gb = [math]::Round(([double]$_.AllocatedSpace) / 1GB, 2)
                    max_gb       = if ($_.MaxSpace -and $_.MaxSpace -gt 0 -and $_.MaxSpace -lt 1e17) { [math]::Round(([double]$_.MaxSpace) / 1GB, 2) } else { $null }
                }
            }
        } catch { @() })

    $vss = try { [string](Get-Service -Name 'VSS' -ErrorAction Stop).Status } catch { 'NotFound' }
    $swprv = try { [string](Get-Service -Name 'swprv' -ErrorAction Stop).Status } catch { 'NotFound' }

    $tamperRx = '(?i)(vssadmin|wbadmin|diskshadow|shadowcopy|bcdedit.*(recoveryenabled|bootstatuspolicy))'
    $tamperProcs = @(try {
            Get-CimInstance Win32_Process -ErrorAction Stop | Where-Object {
                ("$($_.Name) $($_.CommandLine)") -match $tamperRx
            } | ForEach-Object {
                [pscustomobject]@{ pid = [int]$_.ProcessId; name = [string]$_.Name; cmdline = [string]$_.CommandLine }
            }
        } catch { @() })

    $start = (Get-Date).AddHours(-24)
    $tamperEvents = [System.Collections.Generic.List[object]]::new()
    try {
        Get-WinEvent -FilterHashtable @{ LogName = 'Security'; Id = 4688; StartTime = $start } -MaxEvents 400 -ErrorAction Stop |
            Where-Object { $_.Message -match $tamperRx } | Select-Object -First 30 | ForEach-Object {
                $tamperEvents.Add([pscustomobject]@{
                        time = $_.TimeCreated.ToString('o'); log = 'Security'; id = [int]$_.Id
                        severity = 'crit'; message = ($_.Message -replace '[\r\n]+', ' ').Substring(0, [math]::Min(300, $_.Message.Length))
                    })
            }
    } catch { }
    try {
        Get-WinEvent -FilterHashtable @{ LogName = 'System'; ProviderName = 'volsnap'; Id = 25, 35, 36; StartTime = $start } -MaxEvents 30 -ErrorAction Stop |
            ForEach-Object {
                $tamperEvents.Add([pscustomobject]@{
                        time = $_.TimeCreated.ToString('o'); log = 'System'; id = [int]$_.Id
                        severity = 'warn'; message = ($_.Message -replace '[\r\n]+', ' ').Substring(0, [math]::Min(300, $_.Message.Length))
                    })
            }
    } catch { }
    try {
        Get-WinEvent -FilterHashtable @{ LogName = 'Application'; ProviderName = 'VSS'; Level = 1, 2; StartTime = $start } -MaxEvents 30 -ErrorAction Stop |
            ForEach-Object {
                $tamperEvents.Add([pscustomobject]@{
                        time = $_.TimeCreated.ToString('o'); log = 'Application'; id = [int]$_.Id
                        severity = 'warn'; message = ($_.Message -replace '[\r\n]+', ' ').Substring(0, [math]::Min(300, $_.Message.Length))
                    })
            }
    } catch { }

    [pscustomobject]@{
        count            = $copies.Count
        vss_status       = $vss
        swprv_status     = $swprv
        copies           = $copies
        storage          = $storage
        tamper_processes = $tamperProcs
        tamper_events    = @($tamperEvents | Sort-Object time -Descending)
    }
}

function Invoke-CmdSecShadows {
    $cfg = Get-HubConfig
    $cred = Get-Cred 'servidor'
    $s = New-ServerSession $cred
    try {
        $res = Invoke-Command -Session $s -ErrorAction Stop -ScriptBlock $script:SecShadowsBlock
    } catch { Stop-OnRemoteError $_ 'servidor' } finally { Remove-PSSession $s -ErrorAction SilentlyContinue }

    [ordered]@{
        host             = [string]$cfg.Servidor.Nome
        ts               = (Get-Date).ToString('o')
        count            = [int]$res.count
        vss_status       = [string]$res.vss_status
        swprv_status     = [string]$res.swprv_status
        copies           = @($res.copies | ForEach-Object { [ordered]@{ id = $_.id; volume = $_.volume; install_date = $_.install_date; originating = $_.originating } })
        storage          = @($res.storage | ForEach-Object { [ordered]@{ volume = $_.volume; used_gb = $_.used_gb; allocated_gb = $_.allocated_gb; max_gb = $_.max_gb } })
        tamper_processes = @($res.tamper_processes | ForEach-Object { [ordered]@{ pid = [int]$_.pid; name = [string]$_.name; cmdline = [string]$_.cmdline } })
        tamper_events    = @($res.tamper_events | ForEach-Object { [ordered]@{ time = $_.time; log = $_.log; id = [int]$_.id; severity = $_.severity; message = $_.message } })
    }
}

# ---------------- 3. Rede / conexoes ativas (Get-NetTCPConnection) ----------------
$script:SecNetworkBlock = {
    function Test-IsExternalIp([string]$ip) {
        if (-not $ip -or $ip -in '0.0.0.0', '::', '::1', '127.0.0.1') { return $false }
        if ($ip -match '^127\.' -or $ip -match '^10\.' -or $ip -match '^192\.168\.' -or $ip -match '^169\.254\.') { return $false }
        if ($ip -match '^172\.(1[6-9]|2[0-9]|3[0-1])\.') { return $false }
        if ($ip -match '^(fe80|fc00|fd|::ffff:(10\.|127\.|192\.168\.|172\.(1[6-9]|2[0-9]|3[0-1])\.))') { return $false }
        return $true
    }

    $c2Ports = @(4444, 4445, 5555, 6666, 6667, 1337, 31337, 9001, 9050, 9150, 3333, 14444, 45700, 14433, 50050)
    $lolbins = @('powershell.exe', 'pwsh.exe', 'cmd.exe', 'wscript.exe', 'cscript.exe', 'mshta.exe', 'rundll32.exe', 'regsvr32.exe', 'certutil.exe', 'bitsadmin.exe', 'nc.exe', 'ncat.exe')
    $sensitive = @('sqlservr.exe', 'lsass.exe', 'services.exe', 'appserver.exe', 'dbaccess64.exe')
    $commonOut = @(80, 443, 53, 123, 25, 587, 465, 993, 995)
    $inboundSens = @(3389, 445, 5985, 5986, 1433)

    $pmap = @{}
    foreach ($p in (Get-CimInstance Win32_Process -ErrorAction SilentlyContinue)) {
        $pmap[[int]$p.ProcessId] = @{ name = [string]$p.Name; path = [string]$p.ExecutablePath }
    }

    $conns = @(Get-NetTCPConnection -ErrorAction Stop | Where-Object { $_.State -in 'Established', 'Listen', 'SynSent', 'CloseWait' })
    $extByPid = @{}
    foreach ($c in $conns) {
        if ($c.State -eq 'Established' -and (Test-IsExternalIp $c.RemoteAddress)) {
            $k = [int]$c.OwningProcess
            if (-not $extByPid.ContainsKey($k)) { $extByPid[$k] = [System.Collections.Generic.HashSet[string]]::new() }
            [void]$extByPid[$k].Add([string]$c.RemoteAddress)
        }
    }

    $rows = [System.Collections.Generic.List[object]]::new()
    $est = 0; $lis = 0; $extCnt = 0
    foreach ($c in $conns) {
        $st = [string]$c.State
        if ($st -eq 'Established') { $est++ } elseif ($st -eq 'Listen') { $lis++ }
        $procId = [int]$c.OwningProcess
        $pi = $pmap[$procId]
        $pname = if ($pi) { $pi.name } else { "PID $procId" }
        $ppath = if ($pi) { $pi.path } else { '' }
        $pLow = $pname.ToLower()
        $rAddr = [string]$c.RemoteAddress
        $rPort = [int]$c.RemotePort
        $lPort = [int]$c.LocalPort
        $isExt = ($st -ne 'Listen') -and (Test-IsExternalIp $rAddr)
        if ($isExt) { $extCnt++ }

        $risk = 'ok'; $reason = ''
        if ($isExt) {
            if ($rPort -in $c2Ports) {
                $risk = 'crit'; $reason = "Conexão externa em porta típica de C2/minerador/Tor (:$rPort)"
            } elseif ($pLow -in $lolbins -and $st -eq 'Established') {
                $risk = 'crit'; $reason = "LOLBin/script ($pname) com conexão externa ativa"
            } elseif ($lPort -in $inboundSens -and $st -eq 'Established') {
                $risk = 'crit'; $reason = "Acesso externo direto na porta administrativa :$lPort"
            } elseif ($pLow -in $sensitive -and $st -eq 'Established') {
                $risk = 'warn'; $reason = "Processo crítico de servidor ($pname) conectado a IP externo"
            } elseif ($extByPid.ContainsKey($procId) -and $extByPid[$procId].Count -ge 15) {
                $risk = 'warn'; $reason = "Processo com $($extByPid[$procId].Count) IPs externos distintos (possível scan/exfiltração)"
            } elseif ($rPort -notin $commonOut -and $st -eq 'Established' -and $pLow -notin 'chrome.exe', 'msedge.exe', 'firefox.exe', 'svchost.exe', 'system') {
                $risk = 'warn'; $reason = "Conexão externa em porta incomum (:$rPort)"
            }
        }

        $rows.Add([pscustomobject]@{
                local_addr  = [string]$c.LocalAddress
                local_port  = $lPort
                remote_addr = $rAddr
                remote_port = $rPort
                state       = $st
                pid         = $procId
                process     = $pname
                path        = $ppath
                is_external = $isExt
                risk        = $risk
                reason      = $reason
            })
    }

    $susp = @($rows | Where-Object { $_.risk -ne 'ok' } | Sort-Object @{ e = { if ($_.risk -eq 'crit') { 0 } else { 1 } } }, remote_addr)
    $rest = @($rows | Where-Object { $_.risk -eq 'ok' } | Sort-Object @{ e = { if ($_.is_external) { 0 } elseif ($_.state -eq 'Established') { 1 } else { 2 } } }, local_port | Select-Object -First ([math]::Max(0, 300 - $susp.Count)))
    [pscustomobject]@{
        total            = $rows.Count
        established      = $est
        listen           = $lis
        external_count   = $extCnt
        suspicious_count = $susp.Count
        crit_count       = @($susp | Where-Object { $_.risk -eq 'crit' }).Count
        warn_count       = @($susp | Where-Object { $_.risk -eq 'warn' }).Count
        connections      = @($susp) + @($rest)
    }
}

function Invoke-CmdSecNetwork {
    $t = Resolve-SecTarget
    $s = New-TargetSession $t
    try {
        $res = Invoke-Command -Session $s -ErrorAction Stop -ScriptBlock $script:SecNetworkBlock
    } catch { Stop-OnRemoteError $_ $t.host } finally { Remove-PSSession $s -ErrorAction SilentlyContinue }

    [ordered]@{
        host             = $t.host
        ts               = (Get-Date).ToString('o')
        total            = [int]$res.total
        established      = [int]$res.established
        listen           = [int]$res.listen
        external_count   = [int]$res.external_count
        suspicious_count = [int]$res.suspicious_count
        crit_count       = [int]$res.crit_count
        warn_count       = [int]$res.warn_count
        connections      = @($res.connections | ForEach-Object {
                [ordered]@{
                    local_addr = $_.local_addr; local_port = [int]$_.local_port
                    remote_addr = $_.remote_addr; remote_port = [int]$_.remote_port
                    state = $_.state; pid = [int]$_.pid; process = $_.process; path = $_.path
                    is_external = [bool]$_.is_external; risk = $_.risk; reason = $_.reason
                }
            })
    }
}

# ---------------- 4. Arquivos / Ransomware (renames + extensoes + notas) ----------------
$script:SecRansomwareBlock = {
    param($paths, $windowMin)
    $targetPaths = @($paths | Where-Object { $_ -and (Test-Path $_) })
    if ($targetPaths.Count -eq 0) {
        try {
            $targetPaths = @(Get-SmbShare -ErrorAction Stop | Where-Object {
                    $_.ShareType -eq 'FileSystemDirectory' -and $_.Name -notmatch '\$$' -and $_.Path -and (Test-Path $_.Path)
                } | ForEach-Object { [string]$_.Path } | Select-Object -Unique -First 8)
        } catch { $targetPaths = @() }
    }
    if ($targetPaths.Count -eq 0 -and (Test-Path 'C:\Users\Public')) { $targetPaths = @('C:\Users\Public') }

    $cutoff = (Get-Date).AddMinutes(-[int]$windowMin)
    $extRx = '(?i)\.(locked|encrypted|enc|crypt|crypted|crypto|lockbit|blackcat|akira|play|royal|rhysida|clop|hive|conti|ryuk|wannacry|wncry|cerber|zepto|odin|aes|r5a|ransom|darkbit|bianlian|medusa)$'
    $noteRx = '(?i)(readme[_ -]?(decrypt|recover|restore|to[_ -]?decrypt)|how[_ -]?to[_ -]?(decrypt|recover|restore)|restore[_ -]?my[_ -]?files|decrypt[_ -]?instructions|recover[_ -]?files).*\.(txt|html?|hta)$'

    $recent = 0
    $suspExt = [System.Collections.Generic.List[object]]::new()
    $notes = [System.Collections.Generic.List[object]]::new()
    $samples = [System.Collections.Generic.List[object]]::new()
    $snapshot = @{}
    $maxVisitPerPath = 4000

    foreach ($root in $targetPaths) {
        $visited = 0
        try {
            foreach ($f in (Get-ChildItem -Path $root -File -Recurse -Depth 3 -ErrorAction SilentlyContinue)) {
                $visited++
                if ($visited -gt $maxVisitPerPath) { break }
                $full = [string]$f.FullName
                $nm = [string]$f.Name
                $isRecent = ($f.LastWriteTime -ge $cutoff -or $f.CreationTime -ge $cutoff)
                if ($isRecent) {
                    $recent++
                    if ($samples.Count -lt 60) {
                        $samples.Add([pscustomobject]@{
                                path = $full; ext = [string]$f.Extension; size_kb = [math]::Round($f.Length / 1KB, 1)
                                modified = $f.LastWriteTime.ToString('o')
                            })
                    }
                }
                if ($snapshot.Count -lt 1000) {
                    $dir = [string]$f.DirectoryName
                    $stem = [System.IO.Path]::GetFileNameWithoutExtension($nm)
                    $key = "$dir|$stem"
                    if (-not $snapshot.ContainsKey($key)) { $snapshot[$key] = ([string]$f.Extension).ToLower() }
                }
                if ($nm -match $extRx) {
                    if ($suspExt.Count -lt 50) {
                        $suspExt.Add([pscustomobject]@{ path = $full; ext = [string]$f.Extension; modified = $f.LastWriteTime.ToString('o') })
                    }
                }
                if ($nm -match $noteRx) {
                    if ($notes.Count -lt 30) {
                        $notes.Add([pscustomobject]@{ path = $full; name = $nm; modified = $f.LastWriteTime.ToString('o') })
                    }
                }
            }
        } catch { }
    }

    # Eventos de auditoria 4663 / 4660 (se Object Access estiver habilitado no servidor)
    $auditRenames = 0
    $auditEnabled = $false
    try {
        $evs = @(Get-WinEvent -FilterHashtable @{ LogName = 'Security'; Id = 4663, 4660; StartTime = $cutoff } -MaxEvents 400 -ErrorAction Stop)
        $auditEnabled = $true
        foreach ($e in $evs) {
            if ($e.Id -eq 4660 -or $e.Message -match 'DELETE|WriteData|0x10000|0x2') { $auditRenames++ }
        }
    } catch {
        if ($_.FullyQualifiedErrorId -like '*NoMatchingEventsFound*' -or $_.Exception.Message -match 'No events were found|Nenhum evento') {
            $auditEnabled = $false
        }
    }

    [pscustomobject]@{
        scanned_paths         = $targetPaths
        recent_changes        = $recent
        audit_rename_events   = $auditRenames
        auditing_enabled      = $auditEnabled
        suspicious_extensions = @($suspExt)
        ransom_notes          = @($notes)
        sample_files          = @($samples)
        file_snapshot         = $snapshot
    }
}

function Invoke-CmdSecRansomware {
    $cfg = Get-HubConfig
    $paths = @()
    $pPaths = Get-Param 'paths'
    if ($pPaths) { $paths = @($pPaths | ForEach-Object { [string]$_ } | Where-Object { $_ }) }
    elseif ($cfg.Seguranca -and $cfg.Seguranca.PastasRansomware) { $paths = @($cfg.Seguranca.PastasRansomware | ForEach-Object { [string]$_ } | Where-Object { $_ }) }
    $win = [int](Get-Param 'window_min' 10)
    if ($win -lt 1 -or $win -gt 1440) { Fail 'BAD_PARAMS' "Parâmetro 'window_min' deve estar entre 1 e 1440." }

    $cred = Get-Cred 'servidor'
    $s = New-ServerSession $cred
    try {
        $res = Invoke-Command -Session $s -ArgumentList @($paths), $win -ErrorAction Stop -ScriptBlock $script:SecRansomwareBlock
    } catch { Stop-OnRemoteError $_ 'servidor' } finally { Remove-PSSession $s -ErrorAction SilentlyContinue }

    $snap = [ordered]@{}
    if ($res.file_snapshot) {
        if ($res.file_snapshot -is [hashtable]) {
            foreach ($k in $res.file_snapshot.Keys) { $snap[[string]$k] = [string]$res.file_snapshot[$k] }
        } else {
            foreach ($p in $res.file_snapshot.PSObject.Properties) { $snap[[string]$p.Name] = [string]$p.Value }
        }
    }

    [ordered]@{
        host                  = [string]$cfg.Servidor.Nome
        ts                    = (Get-Date).ToString('o')
        window_min            = $win
        scanned_paths         = @($res.scanned_paths)
        recent_changes        = [int]$res.recent_changes
        audit_rename_events   = [int]$res.audit_rename_events
        auditing_enabled      = [bool]$res.auditing_enabled
        suspicious_extensions = @($res.suspicious_extensions | ForEach-Object { [ordered]@{ path = $_.path; ext = $_.ext; modified = $_.modified } })
        ransom_notes          = @($res.ransom_notes | ForEach-Object { [ordered]@{ path = $_.path; name = $_.name; modified = $_.modified } })
        sample_files          = @($res.sample_files | ForEach-Object { [ordered]@{ path = $_.path; ext = $_.ext; size_kb = $_.size_kb; modified = $_.modified } })
        file_snapshot         = $snap
    }
}

# ---------------- 5. Contas / Grupos privilegiados (estado atual) ----------------
$script:SecAccountsBlock = {
    $cs = Get-CimInstance Win32_ComputerSystem -ErrorAction SilentlyContinue
    $isDc = ($cs -and $cs.DomainRole -in 4, 5)
    $users = [System.Collections.Generic.List[object]]::new()

    if (-not $isDc -and (Get-Command Get-LocalUser -ErrorAction SilentlyContinue)) {
        try {
            foreach ($u in (Get-LocalUser -ErrorAction Stop)) {
                $users.Add([pscustomobject]@{
                        name              = [string]$u.Name
                        enabled           = [bool]$u.Enabled
                        last_logon        = if ($u.LastLogon) { ([datetime]$u.LastLogon).ToString('o') } else { $null }
                        password_last_set = if ($u.PasswordLastSet) { ([datetime]$u.PasswordLastSet).ToString('o') } else { $null }
                        sid               = [string]$u.SID
                        description       = [string]$u.Description
                    })
            }
        } catch { }
    }
    if ($users.Count -eq 0) {
        $filter = if ($isDc) { $null } else { 'LocalAccount=TRUE' }
        $wUsers = if ($filter) { Get-CimInstance Win32_UserAccount -Filter $filter -ErrorAction SilentlyContinue } else { Get-CimInstance Win32_UserAccount -ErrorAction SilentlyContinue | Select-Object -First 200 }
        foreach ($u in @($wUsers)) {
            $users.Add([pscustomobject]@{
                    name              = [string]$u.Name
                    enabled           = (-not [bool]$u.Disabled)
                    last_logon        = $null
                    password_last_set = $null
                    sid               = [string]$u.SID
                    description       = [string]$u.Description
                })
        }
    }

    $privNames = @(
        'Administrators', 'Administradores',
        'Remote Desktop Users', 'Usuários da área de trabalho remota',
        'Backup Operators', 'Operadores de cópia de segurança',
        'Power Users', 'Usuários avançados'
    )
    $groups = [System.Collections.Generic.List[object]]::new()
    if (-not $isDc -and (Get-Command Get-LocalGroup -ErrorAction SilentlyContinue)) {
        $allGrp = @(Get-LocalGroup -ErrorAction SilentlyContinue)
        foreach ($g in $allGrp) {
            if ($g.Name -in $privNames) {
                $mems = @(try {
                        Get-LocalGroupMember -Group $g.Name -ErrorAction Stop | ForEach-Object { [string]$_.Name } | Sort-Object
                    } catch { @() })
                $groups.Add([pscustomobject]@{ name = [string]$g.Name; members = $mems })
            }
        }
    }
    if ($isDc -and (Get-Module -ListAvailable ActiveDirectory)) {
        try {
            Import-Module ActiveDirectory -ErrorAction Stop
            foreach ($gn in @('Domain Admins', 'Enterprise Admins', 'Administrators', 'Remote Desktop Users', 'Backup Operators')) {
                try {
                    $mems = @(Get-ADGroupMember -Identity $gn -ErrorAction Stop | ForEach-Object { [string]$_.SamAccountName } | Sort-Object)
                    $groups.Add([pscustomobject]@{ name = $gn; members = $mems })
                } catch { }
            }
        } catch { }
    }

    [pscustomobject]@{
        is_dc  = [bool]$isDc
        users  = @($users | Sort-Object name)
        groups = @($groups | Sort-Object name)
    }
}

function Invoke-CmdSecAccounts {
    $cfg = Get-HubConfig
    $cred = Get-Cred 'servidor'
    $s = New-ServerSession $cred
    try {
        $res = Invoke-Command -Session $s -ErrorAction Stop -ScriptBlock $script:SecAccountsBlock
    } catch { Stop-OnRemoteError $_ 'servidor' } finally { Remove-PSSession $s -ErrorAction SilentlyContinue }

    [ordered]@{
        host   = [string]$cfg.Servidor.Nome
        ts     = (Get-Date).ToString('o')
        is_dc  = [bool]$res.is_dc
        users  = @($res.users | ForEach-Object {
                [ordered]@{
                    name = [string]$_.name; enabled = [bool]$_.enabled; last_logon = $_.last_logon
                    password_last_set = $_.password_last_set; sid = [string]$_.sid; description = [string]$_.description
                }
            })
        groups = @($res.groups | ForEach-Object {
                [ordered]@{ name = [string]$_.name; members = @($_.members | ForEach-Object { [string]$_ }) }
            })
    }
}

# ---------------- 6. Autenticacao (Security Log - IDs especificos) ----------------
$script:SecAuthBlock = {
    param($hours)
    $ids = @(4625, 4648, 4720, 4722, 4724, 4728, 4732, 4740, 4756, 4697, 4698, 1102)
    $meta = @{
        4625 = @{ cat = 'Falha de logon'; sev = 'warn' }
        4648 = @{ cat = 'Logon com credencial explícita'; sev = 'info' }
        4720 = @{ cat = 'Conta de usuário criada'; sev = 'crit' }
        4722 = @{ cat = 'Conta habilitada'; sev = 'warn' }
        4724 = @{ cat = 'Senha redefinida'; sev = 'warn' }
        4728 = @{ cat = 'Adicionado a grupo global privilegiado'; sev = 'crit' }
        4732 = @{ cat = 'Adicionado a grupo local privilegiado'; sev = 'crit' }
        4740 = @{ cat = 'Conta bloqueada (lockout)'; sev = 'warn' }
        4756 = @{ cat = 'Adicionado a grupo universal privilegiado'; sev = 'crit' }
        4697 = @{ cat = 'Novo serviço instalado (Security)'; sev = 'crit' }
        4698 = @{ cat = 'Tarefa agendada criada'; sev = 'warn' }
        1102 = @{ cat = 'Log de Auditoria/Security LIMPO!'; sev = 'crit' }
    }
    $start = (Get-Date).AddHours(-[int]$hours)
    $events = [System.Collections.Generic.List[object]]::new()
    $summary = @{}
    $failedSrc = @{}
    $errMsg = $null

    try {
        $raw = @(Get-WinEvent -FilterHashtable @{ LogName = 'Security'; Id = $ids; StartTime = $start } -MaxEvents 400 -ErrorAction Stop)
        foreach ($e in $raw) {
            $eid = [int]$e.Id
            $m = $meta[$eid]
            $k = [string]$eid
            $summary[$k] = ([int]$summary[$k]) + 1
            $msg = ([string]$e.Message -replace '[\r\n]+', ' ').Trim()
            if ($eid -eq 4625) {
                $src = 'desconhecido'
                if ($msg -match '(?:Source Network Address|Endereço de Rede de Origem)\s*:\s*([^\s,;]+)') { $src = $Matches[1] }
                $failedSrc[$src] = ([int]$failedSrc[$src]) + 1
            }
            $events.Add([pscustomobject]@{
                    time     = $e.TimeCreated.ToString('o')
                    id       = $eid
                    category = if ($m) { $m.cat } else { "Evento $eid" }
                    severity = if ($m) { $m.sev } else { 'info' }
                    message  = if ($msg.Length -gt 350) { $msg.Substring(0, 350) } else { $msg }
                })
        }
    } catch {
        if (-not ($_.FullyQualifiedErrorId -like '*NoMatchingEventsFound*' -or $_.Exception.Message -match 'No events were found|Nenhum evento')) {
            $errMsg = $_.Exception.Message
        }
    }

    $topFailed = @($failedSrc.GetEnumerator() | Sort-Object Value -Descending | Select-Object -First 10 | ForEach-Object {
            [pscustomobject]@{ source = [string]$_.Key; count = [int]$_.Value }
        })
    [pscustomobject]@{
        total              = $events.Count
        failed_logons      = [int]$summary['4625']
        summary            = $summary
        top_failed_sources = $topFailed
        events             = @($events | Sort-Object time -Descending | Select-Object -First 200)
        error              = $errMsg
    }
}

function Invoke-CmdSecAuthEvents {
    $cfg = Get-HubConfig
    $hours = [int](Get-Param 'hours' 1)
    if ($hours -lt 1 -or $hours -gt 168) { Fail 'BAD_PARAMS' "Parâmetro 'hours' deve estar entre 1 e 168." }
    $cred = Get-Cred 'servidor'
    $s = New-ServerSession $cred
    try {
        $res = Invoke-Command -Session $s -ArgumentList $hours -ErrorAction Stop -ScriptBlock $script:SecAuthBlock
    } catch { Stop-OnRemoteError $_ 'servidor' } finally { Remove-PSSession $s -ErrorAction SilentlyContinue }

    $sum = [ordered]@{}
    if ($res.summary) {
        if ($res.summary -is [hashtable]) {
            foreach ($k in $res.summary.Keys) { $sum[[string]$k] = [int]$res.summary[$k] }
        } else {
            foreach ($p in $res.summary.PSObject.Properties) { $sum[[string]$p.Name] = [int]$p.Value }
        }
    }
    [ordered]@{
        host               = [string]$cfg.Servidor.Nome
        ts                 = (Get-Date).ToString('o')
        hours              = $hours
        total              = [int]$res.total
        failed_logons      = [int]$res.failed_logons
        summary            = $sum
        top_failed_sources = @($res.top_failed_sources | ForEach-Object { [ordered]@{ source = $_.source; count = [int]$_.count } })
        events             = @($res.events | ForEach-Object { [ordered]@{ time = $_.time; id = [int]$_.id; category = $_.category; severity = $_.severity; message = $_.message } })
        error              = $res.error
    }
}

# ---------------- 7. Servicos: parada anomala + servicos criticos de seguranca ----------------
$script:SecServiceAnomaliesBlock = {
    param($hours)
    $secNames = @('WinDefend', 'EventLog', 'VSS', 'MpsSvc', 'BFE', 'Schedule', 'wscsvc', 'Sense')
    $secSvcs = [System.Collections.Generic.List[object]]::new()
    foreach ($sn in $secNames) {
        $sv = Get-Service -Name $sn -ErrorAction SilentlyContinue
        if ($sv) {
            $secSvcs.Add([pscustomobject]@{ name = [string]$sv.Name; display = [string]$sv.DisplayName; status = [string]$sv.Status; start_type = [string]$sv.StartType })
        }
    }

    $start = (Get-Date).AddHours(-[int]$hours)
    $crashes = [System.Collections.Generic.List[object]]::new()
    $installs = [System.Collections.Generic.List[object]]::new()
    $changes = [System.Collections.Generic.List[object]]::new()

    try {
        $evs = @(Get-WinEvent -FilterHashtable @{ LogName = 'System'; ProviderName = 'Service Control Manager'; Id = 7031, 7034, 7040, 7045; StartTime = $start } -MaxEvents 200 -ErrorAction Stop)
        foreach ($e in $evs) {
            $eid = [int]$e.Id
            $msg = ([string]$e.Message -replace '[\r\n]+', ' ').Trim()
            $svcName = ''
            if ($e.Properties -and $e.Properties.Count -gt 0) { $svcName = [string]$e.Properties[0].Value }
            $row = [pscustomobject]@{
                time    = $e.TimeCreated.ToString('o')
                id      = $eid
                service = $svcName
                message = if ($msg.Length -gt 350) { $msg.Substring(0, 350) } else { $msg }
            }
            if ($eid -in 7031, 7034) { $crashes.Add($row) }
            elseif ($eid -eq 7045) { $installs.Add($row) }
            elseif ($eid -eq 7040) { $changes.Add($row) }
        }
    } catch { }

    [pscustomobject]@{
        security_services  = @($secSvcs)
        unexpected_stops   = @($crashes | Sort-Object time -Descending)
        new_services       = @($installs | Sort-Object time -Descending)
        start_type_changes = @($changes | Sort-Object time -Descending)
    }
}

function Invoke-CmdSecServiceAnomalies {
    $cfg = Get-HubConfig
    $hours = [int](Get-Param 'hours' 1)
    if ($hours -lt 1 -or $hours -gt 168) { Fail 'BAD_PARAMS' "Parâmetro 'hours' deve estar entre 1 e 168." }
    $cred = Get-Cred 'servidor'
    $s = New-ServerSession $cred
    try {
        $res = Invoke-Command -Session $s -ArgumentList $hours -ErrorAction Stop -ScriptBlock $script:SecServiceAnomaliesBlock
    } catch { Stop-OnRemoteError $_ 'servidor' } finally { Remove-PSSession $s -ErrorAction SilentlyContinue }

    [ordered]@{
        host               = [string]$cfg.Servidor.Nome
        ts                 = (Get-Date).ToString('o')
        hours              = $hours
        security_services  = @($res.security_services | ForEach-Object { [ordered]@{ name = $_.name; display = $_.display; status = $_.status; start_type = $_.start_type } })
        unexpected_stops   = @($res.unexpected_stops | ForEach-Object { [ordered]@{ time = $_.time; id = [int]$_.id; service = $_.service; message = $_.message } })
        new_services       = @($res.new_services | ForEach-Object { [ordered]@{ time = $_.time; id = [int]$_.id; service = $_.service; message = $_.message } })
        start_type_changes = @($res.start_type_changes | ForEach-Object { [ordered]@{ time = $_.time; id = [int]$_.id; service = $_.service; message = $_.message } })
    }
}

# ---------------- 8. DNS (Log DNS Client + Cache DNS) ----------------
$script:SecDnsBlock = {
    param($hours)
    function Get-Entropy([string]$s) {
        if (-not $s -or $s.Length -lt 2) { return 0.0 }
        $freq = @{}
        foreach ($ch in $s.ToCharArray()) { $freq[$ch] = ([int]$freq[$ch]) + 1 }
        $ent = 0.0; $n = [double]$s.Length
        foreach ($v in $freq.Values) { $p = $v / $n; $ent -= $p * [math]::Log($p, 2) }
        [math]::Round($ent, 2)
    }
    $badTldRx = '(?i)\.(top|xyz|tk|ml|ga|cf|gq|pw|cc|onion|su|ru|cn|click|zip|mov)$'
    $abuseRx = '(?i)(duckdns\.org|no-ip\.|ngrok\.|trycloudflare\.com|pastebin\.com|transfer\.sh|serveo\.net|localtunnel\.me|interact\.sh|oastify\.com)$'

    function Classify-Domain([string]$dom) {
        $d = ([string]$dom).Trim().TrimEnd('.').ToLower()  # sem '??': o bloco roda no Windows PowerShell 5.1 do servidor
        if (-not $d -or $d -notmatch '\.') { return @{ risk = 'ok'; reason = '' } }
        if ($d -match $abuseRx) { return @{ risk = 'crit'; reason = 'Domínio de túnel/DDNS/exfiltração frequentemente abusado' } }
        $labels = $d.Split('.')
        $longest = ($labels | Sort-Object Length -Descending | Select-Object -First 1)
        if ($d.Length -ge 70 -or $longest.Length -ge 38) { return @{ risk = 'crit'; reason = 'Subdomínio muito longo (possível DNS tunneling)' } }
        if ($d -match $badTldRx) { return @{ risk = 'warn'; reason = "TLD de alto risco (.$($labels[-1]))" } }
        $core = if ($labels.Count -ge 2) { $labels[0] } else { $d }
        if ($core.Length -ge 16 -and $core -notmatch '-' -and (Get-Entropy $core) -ge 3.85) {
            return @{ risk = 'warn'; reason = 'Alta entropia no domínio (possível DGA)' }
        }
        return @{ risk = 'ok'; reason = '' }
    }

    $logName = 'Microsoft-Windows-DNS-Client/Operational'
    $logEnabled = $false
    try {
        $li = Get-WinEvent -ListLog $logName -ErrorAction Stop
        $logEnabled = [bool]$li.IsEnabled
    } catch { }

    $entries = [System.Collections.Generic.List[object]]::new()
    $seen = @{}
    $nx = 0; $totalQ = 0

    if ($logEnabled) {
        $start = (Get-Date).AddHours(-[int]$hours)
        try {
            $evs = @(Get-WinEvent -FilterHashtable @{ LogName = $logName; Id = 3006, 3008, 3010, 3018, 3020; StartTime = $start } -MaxEvents 400 -ErrorAction Stop)
            foreach ($e in $evs) {
                $totalQ++
                $dom = if ($e.Properties -and $e.Properties.Count -gt 0) { [string]$e.Properties[0].Value } else { '' }
                if (-not $dom) { continue }
                $status = if ($e.Properties.Count -gt 3) { [string]$e.Properties[3].Value } else { '' }
                if ($status -eq '9003' -or $e.Message -match '9003|name does not exist|n.o existe') { $nx++ }
                $cl = Classify-Domain $dom
                $key = "log|$($dom.ToLower())"
                if (-not $seen.ContainsKey($key)) {
                    $seen[$key] = $true
                    $entries.Add([pscustomobject]@{
                            time = $e.TimeCreated.ToString('o'); source = 'DNS-Client Log'; domain = $dom
                            data = $status; risk = $cl.risk; reason = $cl.reason
                        })
                }
            }
        } catch { }
    }

    $cacheCount = 0
    try {
        $cache = @(Get-DnsClientCache -ErrorAction Stop)
        $cacheCount = $cache.Count
        foreach ($c in $cache) {
            $dom = [string]$c.Entry
            if (-not $dom) { continue }
            $cl = Classify-Domain $dom
            $key = "cache|$($dom.ToLower())"
            if (-not $seen.ContainsKey($key)) {
                $seen[$key] = $true
                $entries.Add([pscustomobject]@{
                        time = (Get-Date).ToString('o'); source = 'Cache DNS'; domain = $dom
                        data = [string]$c.Data; risk = $cl.risk; reason = $cl.reason
                    })
            }
        }
    } catch { }

    $susp = @($entries | Where-Object { $_.risk -ne 'ok' } | Sort-Object @{ e = { if ($_.risk -eq 'crit') { 0 } else { 1 } } }, domain)
    $rest = @($entries | Where-Object { $_.risk -eq 'ok' } | Select-Object -First ([math]::Max(0, 200 - $susp.Count)))
    [pscustomobject]@{
        log_enabled      = $logEnabled
        total_queries    = $totalQ
        cache_count      = $cacheCount
        nxdomain_count   = $nx
        suspicious_count = $susp.Count
        entries          = @($susp) + @($rest)
    }
}

function Invoke-CmdSecDns {
    $cfg = Get-HubConfig
    $hours = [int](Get-Param 'hours' 1)
    if ($hours -lt 1 -or $hours -gt 168) { Fail 'BAD_PARAMS' "Parâmetro 'hours' deve estar entre 1 e 168." }
    $cred = Get-Cred 'servidor'
    $s = New-ServerSession $cred
    try {
        $res = Invoke-Command -Session $s -ArgumentList $hours -ErrorAction Stop -ScriptBlock $script:SecDnsBlock
    } catch { Stop-OnRemoteError $_ 'servidor' } finally { Remove-PSSession $s -ErrorAction SilentlyContinue }

    [ordered]@{
        host             = [string]$cfg.Servidor.Nome
        ts               = (Get-Date).ToString('o')
        hours            = $hours
        log_enabled      = [bool]$res.log_enabled
        total_queries    = [int]$res.total_queries
        cache_count      = [int]$res.cache_count
        nxdomain_count   = [int]$res.nxdomain_count
        suspicious_count = [int]$res.suspicious_count
        entries          = @($res.entries | ForEach-Object {
                [ordered]@{ time = $_.time; source = $_.source; domain = $_.domain; data = $_.data; risk = $_.risk; reason = $_.reason }
            })
    }
}
