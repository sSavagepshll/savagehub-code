# Comandos da Fase 2 (dot-sourced por hubcli.ps1). Usa helpers de hubcli.ps1: Fail, Get-Param, Get-NameList, Get-Cred, New-ServerSession, Stop-OnRemoteError.

# ---------- WTS (executado NO servidor; testavel localmente com &) ----------
$script:WtsCode = @'
using System;
using System.Collections.Generic;
using System.Runtime.InteropServices;
namespace SavageHubWts {
  [StructLayout(LayoutKind.Sequential)] struct WTS_SESSION_INFO { public int SessionId; [MarshalAs(UnmanagedType.LPWStr)] public string WinStationName; public int State; }
  [StructLayout(LayoutKind.Sequential, CharSet = CharSet.Unicode)]
  struct WTSINFO {
    public int State; public int SessionId; public int InB; public int OutB; public int InF; public int OutF; public int InC; public int OutC;
    [MarshalAs(UnmanagedType.ByValTStr, SizeConst = 32)] public string WinStationName;
    [MarshalAs(UnmanagedType.ByValTStr, SizeConst = 17)] public string Domain;
    [MarshalAs(UnmanagedType.ByValTStr, SizeConst = 21)] public string UserName;
    public long ConnectTime; public long DisconnectTime; public long LastInputTime; public long LogonTime; public long CurrentTime;
  }
  public class SessionRow { public int Id; public string User; public string State; public string Name; public int IdleMin; public string LogonTime; }
  public static class Api {
    [DllImport("wtsapi32.dll", SetLastError = true, CharSet = CharSet.Unicode)] static extern bool WTSEnumerateSessions(IntPtr h, int r, int v, out IntPtr p, out int c);
    [DllImport("wtsapi32.dll")] static extern void WTSFreeMemory(IntPtr p);
    [DllImport("wtsapi32.dll", SetLastError = true, CharSet = CharSet.Unicode)] static extern bool WTSQuerySessionInformation(IntPtr h, int sid, int cls, out IntPtr buf, out int len);
    [DllImport("wtsapi32.dll", SetLastError = true)] static extern bool WTSLogoffSession(IntPtr h, int sid, bool wait);
    [DllImport("wtsapi32.dll", SetLastError = true, CharSet = CharSet.Unicode)]
    static extern bool WTSSendMessage(IntPtr h, int sid, string title, int tlen, string msg, int mlen, int style, int timeout, out int resp, bool wait);
    static readonly string[] States = { "Active", "Connected", "ConnectQuery", "Shadow", "Disconnected", "Idle", "Listen", "Reset", "Down", "Init" };
    static string Iso(long ft) { if (ft <= 0) return null; try { return DateTime.FromFileTime(ft).ToString("o"); } catch { return null; } }
    public static List<SessionRow> List() {
      var res = new List<SessionRow>(); IntPtr p; int c;
      if (!WTSEnumerateSessions(IntPtr.Zero, 0, 1, out p, out c)) throw new System.ComponentModel.Win32Exception(Marshal.GetLastWin32Error());
      try {
        int sz = Marshal.SizeOf(typeof(WTS_SESSION_INFO));
        for (int i = 0; i < c; i++) {
          var si = (WTS_SESSION_INFO)Marshal.PtrToStructure(new IntPtr(p.ToInt64() + (long)i * sz), typeof(WTS_SESSION_INFO));
          IntPtr b; int l;
          if (!WTSQuerySessionInformation(IntPtr.Zero, si.SessionId, 24, out b, out l)) continue;
          try {
            var inf = (WTSINFO)Marshal.PtrToStructure(b, typeof(WTSINFO));
            if (string.IsNullOrEmpty(inf.UserName)) continue;
            int idle = 0;
            if (inf.LastInputTime > 0 && inf.CurrentTime >= inf.LastInputTime) idle = (int)((inf.CurrentTime - inf.LastInputTime) / 600000000L);
            res.Add(new SessionRow { Id = si.SessionId, User = string.IsNullOrEmpty(inf.Domain) ? inf.UserName : inf.Domain + "\\" + inf.UserName,
              State = (si.State >= 0 && si.State < States.Length) ? States[si.State] : si.State.ToString(), Name = si.WinStationName ?? "", IdleMin = idle, LogonTime = Iso(inf.LogonTime) });
          } finally { WTSFreeMemory(b); }
        }
      } finally { WTSFreeMemory(p); }
      return res;
    }
    public static void Logoff(int sid) { if (!WTSLogoffSession(IntPtr.Zero, sid, false)) throw new System.ComponentModel.Win32Exception(Marshal.GetLastWin32Error()); }
    public static void Message(int sid, string title, string msg) {
      int r; if (!WTSSendMessage(IntPtr.Zero, sid, title, title.Length * 2, msg, msg.Length * 2, 0x40, 0, out r, false)) throw new System.ComponentModel.Win32Exception(Marshal.GetLastWin32Error());
    }
  }
}
'@

# Scriptblock unico: param($op, $ids, $title, $text, $code). op = list|logoff|message
$script:WtsBlock = {
    param($op, $ids, $title, $text, $code)
    if (-not ('SavageHubWts.Api' -as [type])) { Add-Type -TypeDefinition $code -ErrorAction Stop }
    $rows = @([SavageHubWts.Api]::List())
    if ($op -eq 'list') {
        return @($rows | ForEach-Object { [pscustomobject]@{ id = [int]$_.Id; user = [string]$_.User; state = [string]$_.State; session_name = [string]$_.Name; idle_min = [int]$_.IdleMin; logon_time = $_.LogonTime } })
    }
    $valid = @{}; foreach ($r in $rows) { $valid[[int]$r.Id] = $r }
    foreach ($id in @($ids)) {
        $id = [int]$id
        $o = [pscustomobject]@{ id = $id; ok = $false; error = $null }
        if ($id -le 0) { $o.error = 'Sessão 0 (serviços) não pode ser alterada.' }
        elseif (-not $valid.ContainsKey($id)) { $o.error = 'Sessão não encontrada na lista atual (já encerrada?).' }
        else {
            try {
                if ($op -eq 'logoff') { [SavageHubWts.Api]::Logoff($id) } else { [SavageHubWts.Api]::Message($id, [string]$title, [string]$text) }
                $o.ok = $true
            } catch { $o.error = $_.Exception.Message }
        }
        $o
    }
}

function Invoke-WtsRemote {
    param([string]$Op, $Ids = @(), [string]$Title = '', [string]$Text = '')
    $cred = Get-Cred 'servidor'
    $s = New-ServerSession $cred
    try { @(Invoke-Command -Session $s -ArgumentList $Op, @($Ids), $Title, $Text, $script:WtsCode -ScriptBlock $script:WtsBlock -ErrorAction Stop) }
    catch { Stop-OnRemoteError $_ 'servidor' } finally { Remove-PSSession $s -ErrorAction SilentlyContinue }
}

function Get-SessionIds {
    $v = Get-Param 'session_ids'
    if ($null -eq $v) { Fail 'BAD_PARAMS' "Parâmetro 'session_ids' é obrigatório." }
    $out = @()
    foreach ($x in @($v)) {
        if ("$x" -notmatch '^\d+$') { Fail 'BAD_PARAMS' "session_ids deve conter apenas inteiros não negativos." }
        $out += [int]$x
    }
    if ($out.Count -eq 0) { Fail 'BAD_PARAMS' "Parâmetro 'session_ids' está vazio." }
    @($out | Select-Object -Unique)
}

function Invoke-CmdSessionsList {
    $r = @(Invoke-WtsRemote -Op 'list')
    @($r | Sort-Object id | ForEach-Object {
            [ordered]@{ id = [int]$_.id; user = [string]$_.user; state = [string]$_.state; session_name = [string]$_.session_name; idle_min = [int]$_.idle_min; logon_time = $_.logon_time }
        })
}

function Invoke-CmdSessionsLogoff {
    $cfg = Get-HubConfig
    $ids = Get-SessionIds
    $r = @(Invoke-WtsRemote -Op 'logoff' -Ids $ids)
    @($r | ForEach-Object {
            Write-HubAudit -Action 'sessao.logoff' -Target "$($cfg.Servidor.Nome)#$($_.id)" -Result $(if ($_.ok) { 'OK' } else { 'ERRO' }) -Detail ("operador=$script:Operator" + $(if ($_.error) { "; $($_.error)" }))
            [ordered]@{ id = [int]$_.id; ok = [bool]$_.ok; error = $_.error }
        })
}

function Invoke-CmdSessionsMessage {
    $cfg = Get-HubConfig
    $ids = Get-SessionIds
    $title = ([string](Get-Param 'title' 'Aviso do TI') -replace '[\x00-\x1f]', ' ').Trim()
    $text = ([string](Get-Param 'text' '') -replace '[\x00-\x08\x0b\x0c\x0e-\x1f]', ' ').Trim()
    if (-not $text) { Fail 'BAD_PARAMS' "Parâmetro 'text' é obrigatório." }
    if ($text.Length -gt 500) { Fail 'BAD_PARAMS' "Texto muito longo (máximo 500 caracteres)." }
    if ($title.Length -gt 80) { $title = $title.Substring(0, 80) }
    if (-not $title) { $title = 'Aviso do TI' }
    $r = @(Invoke-WtsRemote -Op 'message' -Ids $ids -Title $title -Text $text)
    @($r | ForEach-Object {
            Write-HubAudit -Action 'sessao.mensagem' -Target "$($cfg.Servidor.Nome)#$($_.id)" -Result $(if ($_.ok) { 'OK' } else { 'ERRO' }) -Detail ("operador=$script:Operator; titulo=$title" + $(if ($_.error) { "; $($_.error)" }))
            [ordered]@{ id = [int]$_.id; ok = [bool]$_.ok; error = $_.error }
        })
}

# ---------- inventario ----------
$script:InventoryBlock = {
    function Try-Get { param([scriptblock]$B) try { & $B } catch { $null } }
    $cs = Try-Get { Get-CimInstance Win32_ComputerSystem -ErrorAction Stop }
    $bios = Try-Get { Get-CimInstance Win32_BIOS -ErrorAction Stop }
    $cpu = Try-Get { @(Get-CimInstance Win32_Processor -ErrorAction Stop)[0] }
    $os = Try-Get { Get-CimInstance Win32_OperatingSystem -ErrorAction Stop }
    $nic = Try-Get { @(Get-CimInstance Win32_NetworkAdapterConfiguration -Filter 'IPEnabled=TRUE' -ErrorAction Stop | Where-Object { $_.IPAddress })[0] }
    $disks = Try-Get { @(Get-CimInstance Win32_LogicalDisk -Filter 'DriveType=3' -ErrorAction Stop | ForEach-Object {
                [pscustomobject]@{ unit = [string]$_.DeviceID; total_gb = [math]::Round($_.Size / 1GB, 1); free_gb = [math]::Round($_.FreeSpace / 1GB, 1) } }) }
    $def = Try-Get {
        $m = Get-MpComputerStatus -ErrorAction Stop
        $age = $null; if ($m.AntivirusSignatureLastUpdated) { $age = [int][math]::Floor(((Get-Date) - $m.AntivirusSignatureLastUpdated).TotalDays) }
        [pscustomobject]@{ enabled = [bool]$m.RealTimeProtectionEnabled; signature_age_days = $age }
    }
    if (-not $def) { $def = [pscustomobject]@{ enabled = $null; signature_age_days = $null } }
    $hf = Try-Get {
        $h = Get-HotFix -ErrorAction Stop | Where-Object { $_.InstalledOn } | Sort-Object InstalledOn -Descending | Select-Object -First 1
        if ($h) { [pscustomobject]@{ id = [string]$h.HotFixID; installed_on = ([datetime]$h.InstalledOn).ToString('o') } }
    }
    $boot = $null; $up = $null
    if ($os -and $os.LastBootUpTime) { $boot = $os.LastBootUpTime.ToString('o'); $up = [int64]((Get-Date) - $os.LastBootUpTime).TotalSeconds }
    [pscustomobject]@{
        manufacturer = if ($cs) { [string]$cs.Manufacturer } else { $null }
        model        = if ($cs) { [string]$cs.Model } else { $null }
        serial       = if ($bios) { [string]$bios.SerialNumber } else { $null }
        cpu          = if ($cpu) { ([string]$cpu.Name).Trim() } else { $null }
        ram_gb       = if ($cs -and $cs.TotalPhysicalMemory) { [math]::Round($cs.TotalPhysicalMemory / 1GB, 1) } else { $null }
        os           = if ($os) { [string]$os.Caption } else { $null }
        os_build     = if ($os) { [string]$os.BuildNumber } else { $null }
        last_boot    = $boot
        uptime_s     = $up
        ip           = if ($nic) { [string]@($nic.IPAddress | Where-Object { $_ -match '^\d+\.\d+\.\d+\.\d+$' })[0] } else { $null }
        mac          = if ($nic) { [string]$nic.MACAddress } else { $null }
        logged_user  = if ($cs -and $cs.UserName) { [string]$cs.UserName } else { $null }
        disks        = $disks
        defender     = $def
        last_hotfix  = $hf
    }
}

function Invoke-CmdInventoryCollect {
    $cfg = Get-HubConfig
    $known = @($cfg.Estacoes | ForEach-Object { $_.Nome })
    $names = Get-NameList -Required $false
    if ($names.Count -eq 0) { $names = $known }
    $unknown = @($names | Where-Object { $_ -notin $known })
    if ($unknown.Count) { Fail 'BAD_PARAMS' "Estação(ões) fora da configuração: $($unknown -join ', ')" }
    if ($names.Count -eq 0) { return @() }
    $cred = Get-Cred 'estacoes'
    $blk = $script:InventoryBlock.ToString()
    $par = [int]$(if ($cfg.Wallpaper.Paralelismo) { $cfg.Wallpaper.Paralelismo } else { 10 })
    $results = @($names | ForEach-Object -ThrottleLimit $par -Parallel {
            $name = $_
            $out = [pscustomobject]@{ name = $name; status = 'OK'; collected_at = (Get-Date).ToString('o'); detail = ''; data = $null }
            try {
                if (-not (Test-Connection -TargetName $name -Count 1 -Quiet -TimeoutSeconds 2)) { $out.status = 'OFFLINE'; $out.detail = 'sem resposta ao ping'; return $out }
                $opt = New-PSSessionOption -OpenTimeout 8000 -OperationTimeout 120000
                $out.data = Invoke-Command -ComputerName $name -Credential $using:cred -SessionOption $opt -ErrorAction Stop -ScriptBlock ([scriptblock]::Create($using:blk))
            } catch { $out.status = 'ERRO'; $out.detail = ($_.Exception.Message -split "\r?\n")[0] }
            $out
        })
    $by = @{}; foreach ($r in $results) { $by[$r.name] = $r }
    @($names | ForEach-Object {
            $r = $by[$_]
            if (-not $r) { $r = [pscustomobject]@{ name = $_; status = 'ERRO'; collected_at = (Get-Date).ToString('o'); detail = 'sem resultado'; data = $null } }
            $d = $null
            if ($r.data) {
                $x = $r.data
                $d = [ordered]@{
                    manufacturer = $x.manufacturer; model = $x.model; serial = $x.serial; cpu = $x.cpu; ram_gb = $x.ram_gb; os = $x.os; os_build = $x.os_build
                    last_boot = $x.last_boot; uptime_s = $x.uptime_s; ip = $x.ip; mac = $x.mac; logged_user = $x.logged_user
                    disks = @($x.disks | Where-Object { $_ } | ForEach-Object { [ordered]@{ unit = $_.unit; total_gb = $_.total_gb; free_gb = $_.free_gb } })
                    defender = [ordered]@{ enabled = $x.defender.enabled; signature_age_days = $x.defender.signature_age_days }
                    last_hotfix = $(if ($x.last_hotfix) { [ordered]@{ id = $x.last_hotfix.id; installed_on = $x.last_hotfix.installed_on } } else { $null })
                }
            }
            [ordered]@{ name = $r.name; status = $r.status; collected_at = $r.collected_at; detail = $r.detail; data = $d }
        })
}

# ---------- acoes em estacoes ----------
$script:StationActionBlock = {
    param($action, $text, $delay)
    switch ($action) {
        'restart' { & shutdown.exe /r /t $delay /c $text 2>&1 | Out-Null; if ($LASTEXITCODE -ne 0) { throw "shutdown.exe retornou $LASTEXITCODE" }; "reinício agendado em ${delay}s" }
        'shutdown' { & shutdown.exe /s /t $delay /c $text 2>&1 | Out-Null; if ($LASTEXITCODE -ne 0) { throw "shutdown.exe retornou $LASTEXITCODE" }; "desligamento agendado em ${delay}s" }
        'message' { & msg.exe * $text 2>&1 | Out-Null; if ($LASTEXITCODE -ne 0) { throw "msg.exe retornou $LASTEXITCODE" }; 'mensagem enviada' }
        'gpupdate' { $o = & gpupdate.exe /force 2>&1 | Out-String; if ($LASTEXITCODE -ne 0) { throw "gpupdate retornou $LASTEXITCODE" }; 'gpupdate /force executado' }
        'spooler_restart' { Restart-Service -Name Spooler -Force -ErrorAction Stop; 'spooler reiniciado' }
    }
}

function Invoke-CmdStationsAction {
    $cfg = Get-HubConfig
    $action = [string](Get-Param 'action')
    if ($action -notin 'restart', 'shutdown', 'message', 'gpupdate', 'spooler_restart') { Fail 'BAD_PARAMS' "Parâmetro 'action' inválido (restart, shutdown, message, gpupdate ou spooler_restart)." }
    $names = Get-NameList
    $known = @($cfg.Estacoes | ForEach-Object { $_.Nome })
    $unknown = @($names | Where-Object { $_ -notin $known })
    if ($unknown.Count) { Fail 'BAD_PARAMS' "Estação(ões) fora da configuração: $($unknown -join ', ')" }
    $dv = Get-Param 'delay_s' 30
    if ("$dv" -notmatch '^\d+$' -or [int]$dv -gt 3600) { Fail 'BAD_PARAMS' "Parâmetro 'delay_s' deve ser inteiro entre 0 e 3600." }
    $delay = [int]$dv
    $text = ([string](Get-Param 'text' '') -replace '[\x00-\x1f]', ' ').Trim()
    if ($text.Length -gt 250) { Fail 'BAD_PARAMS' "Texto muito longo (máximo 250 caracteres)." }
    if ($action -eq 'message' -and -not $text) { Fail 'BAD_PARAMS' "Parâmetro 'text' é obrigatório para a ação 'message'." }
    if (-not $text -and $action -in 'restart', 'shutdown') { $text = 'Manutenção programada pelo TI.' }
    $cred = Get-Cred 'estacoes'
    $blk = $script:StationActionBlock.ToString()
    $par = [int]$(if ($cfg.Wallpaper.Paralelismo) { $cfg.Wallpaper.Paralelismo } else { 10 })
    $results = @($names | ForEach-Object -ThrottleLimit $par -Parallel {
            $name = $_
            $out = [pscustomobject]@{ name = $name; status = 'OK'; detail = '' }
            try {
                if (-not (Test-Connection -TargetName $name -Count 1 -Quiet -TimeoutSeconds 2)) { $out.status = 'OFFLINE'; $out.detail = 'sem resposta ao ping'; return $out }
                $opt = New-PSSessionOption -OpenTimeout 8000 -OperationTimeout 120000
                $out.detail = [string](Invoke-Command -ComputerName $name -Credential $using:cred -SessionOption $opt -ErrorAction Stop `
                        -ScriptBlock ([scriptblock]::Create($using:blk)) -ArgumentList $using:action, $using:text, $using:delay)
            } catch { $out.status = 'ERRO'; $out.detail = ($_.Exception.Message -split "\r?\n")[0] }
            $out
        })
    $by = @{}; foreach ($r in $results) { $by[$r.name] = $r }
    @($names | ForEach-Object {
            $r = $by[$_]
            if (-not $r) { $r = [pscustomobject]@{ name = $_; status = 'ERRO'; detail = 'sem resultado' } }
            Write-HubAudit -Action "estacao.$action" -Target $r.name -Result $r.status -Detail "operador=$script:Operator; $($r.detail)"
            [ordered]@{ name = $r.name; status = $r.status; detail = $r.detail }
        })
}

