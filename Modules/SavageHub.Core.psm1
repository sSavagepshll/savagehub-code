# SavageHub.Core - funções compartilhadas (UI, config, credenciais, auditoria, rede)

$script:Root  = Split-Path $PSScriptRoot -Parent
$script:Config = $null
$script:Creds  = @{}
$script:Width  = 78

function Get-HubRoot { $script:Root }

function Get-HubConfig {
    if (-not $script:Config) {
        $path = Join-Path $script:Root 'config\hub.json'
        if (-not (Test-Path $path)) { throw "Arquivo de configuração não encontrado: $path" }
        $script:Config = Get-Content $path -Raw -Encoding UTF8 | ConvertFrom-Json
    }
    $script:Config
}

function Write-Hub {
    param(
        [Parameter(Mandatory, Position = 0)][string]$Message,
        [Parameter(Position = 1)][ValidateSet('OK', 'INFO', 'WARN', 'ERR', 'DIM')][string]$Level = 'INFO'
    )
    $map = @{
        OK   = @('[+]', 'Green');  INFO = @('[i]', 'Cyan');   WARN = @('[!]', 'Yellow')
        ERR  = @('[-]', 'Red');    DIM  = @('   ', 'DarkGray')
    }
    Write-Host "$($map[$Level][0]) $Message" -ForegroundColor $map[$Level][1]
}

function Show-HubHeader {
    param([string]$Title)
    $cfg = Get-HubConfig
    $line = '=' * $script:Width
    if (-not [Console]::IsInputRedirected -and -not [Console]::IsOutputRedirected) { Clear-Host }
    Write-Host $line -ForegroundColor Green
    Write-Host ("  SAVAGE HUB  |  {0}" -f $cfg.Empresa) -ForegroundColor Green
    Write-Host ("  {0}" -f $Title.ToUpper()) -ForegroundColor White
    Write-Host ("  {0}\{1}  |  v{2}  |  {3:dd/MM/yyyy HH:mm}" -f $env:USERDOMAIN, $env:USERNAME, $cfg.Versao, (Get-Date)) -ForegroundColor DarkGray
    Write-Host $line -ForegroundColor Green
}

# Items: hashtables @{Key=1; Text='...'} ou @{Section='Nome'} para separador.
function Show-HubMenu {
    param(
        [Parameter(Mandatory)][string]$Title,
        [Parameter(Mandatory)][object[]]$Items,
        [string]$BackText = 'Voltar',
        [string]$Prompt = 'Opção'
    )
    Show-HubHeader $Title
    foreach ($i in $Items) {
        if ($i.Section) { Write-Host "`n  $($i.Section)" -ForegroundColor Cyan; continue }
        Write-Host ("   [{0,2}] {1}" -f $i.Key, $i.Text) -ForegroundColor Green
    }
    Write-Host ("`n   [ 0] {0}" -f $BackText) -ForegroundColor Red
    Write-Host ('-' * $script:Width) -ForegroundColor DarkGray
    (Read-Host $Prompt).Trim()
}

function Wait-HubKey {
    param([string]$Message = 'Pressione ENTER para voltar')
    Write-Host "`n$Message" -ForegroundColor Yellow
    [void](Read-Host)
}

# Aceita "1,3", "2-5", "*" / "todos". Retorna int[] (1-based) validado contra $Max.
function ConvertTo-HubSelection {
    param([Parameter(Mandatory)][string]$Text, [Parameter(Mandatory)][int]$Max)
    $res = [System.Collections.Generic.List[int]]::new()
    foreach ($tok in ($Text -split '[,; ]+')) {
        $t = $tok.Trim()
        if (-not $t) { continue }
        if ($t -eq '*' -or $t -ieq 'todos' -or $t -ieq 'all') { 1..$Max | ForEach-Object { $res.Add($_) }; continue }
        if ($t -match '^(\d+)-(\d+)$') {
            $a = [int]$Matches[1]; $b = [int]$Matches[2]
            if ($a -gt $b) { $a, $b = $b, $a }
            $a..$b | ForEach-Object { $res.Add($_) }; continue
        }
        if ($t -match '^\d+$') { $res.Add([int]$t); continue }
        throw "Entrada inválida: '$t'"
    }
    if ($res.Count -eq 0) { throw 'Nenhuma opção informada.' }
    $bad = @($res | Where-Object { $_ -lt 1 -or $_ -gt $Max })
    if ($bad.Count) { throw "Fora do intervalo (1-$Max): $($bad -join ', ')" }
    @($res | Select-Object -Unique)
}

function Confirm-HubAction {
    param([Parameter(Mandatory)][string]$Message, [switch]$Strict)
    Write-Hub $Message WARN
    if ($Strict) { return ((Read-Host 'Digite CONFIRMAR para prosseguir') -ceq 'CONFIRMAR') }
    (Read-Host 'Continuar? (s/N)') -match '^(s|sim|y|yes)$'
}

# Credencial pedida uma única vez por alvo/usuário durante a sessão do Hub.
function Get-HubCredential {
    param([Parameter(Mandatory)][string]$UserName, [string]$Scope = 'default', [switch]$Reset)
    $key = "$Scope|$UserName"
    if ($Reset) { $script:Creds.Remove($key) }
    if (-not $script:Creds.ContainsKey($key)) {
        Write-Hub "Autenticação necessária ($Scope)" WARN
        $sec = Read-Host "Senha de $UserName" -AsSecureString
        if ($sec.Length -eq 0) { return $null }
        $script:Creds[$key] = [pscredential]::new($UserName, $sec)
    }
    $script:Creds[$key]
}

function Clear-HubCredentials { $script:Creds.Clear() }

# Esquece a credencial se o erro indicar falha de autenticação (permite redigitar).
function Reset-HubCredentialOnAuthError {
    param([Parameter(Mandatory)]$ErrorRecord, [Parameter(Mandatory)][string]$UserName, [string]$Scope = 'default')
    if ($ErrorRecord.Exception.Message -match 'Access is denied|Acesso negado|logon failure|Falha de logon|nome de usu') {
        [void]$script:Creds.Remove("$Scope|$UserName")
        Write-Hub 'Credencial rejeitada e descartada; será solicitada novamente.' WARN
    }
}

function Write-HubAudit {
    param([string]$Action, [string]$Target, [string]$Result = 'OK', [string]$Detail = '')
    try {
        $dir = Join-Path $script:Root 'Logs'
        New-Item -ItemType Directory -Force $dir | Out-Null
        $entry = [pscustomobject]@{
            Time = (Get-Date).ToString('s'); User = "$env:USERDOMAIN\$env:USERNAME"; Host = $env:COMPUTERNAME
            Action = $Action; Target = $Target; Result = $Result; Detail = $Detail
        } | ConvertTo-Json -Compress
        Add-Content -Path (Join-Path $dir ('audit-{0:yyyyMM}.log' -f (Get-Date))) -Value $entry -Encoding UTF8
    } catch { }
}

function Get-HubReportPath {
    param([Parameter(Mandatory)][string]$Name, [string]$Extension = 'csv')
    $dir = Join-Path $script:Root 'Reports'
    New-Item -ItemType Directory -Force $dir | Out-Null
    Join-Path $dir ('{0}-{1:yyyyMMdd-HHmmss}.{2}' -f $Name, (Get-Date), $Extension)
}

# Ping + porta WinRM (5985). Autocontido para poder ser recriado em runspaces paralelos.
function Test-HubHost {
    param([Parameter(Mandatory)][string]$ComputerName, [int]$TimeoutMs = 1500)
    $ping = [bool](Test-Connection -TargetName $ComputerName -Count 1 -Quiet -TimeoutSeconds 2 -ErrorAction SilentlyContinue)
    $winrm = $false
    $client = [System.Net.Sockets.TcpClient]::new()
    try { $winrm = $client.ConnectAsync($ComputerName, 5985).Wait($TimeoutMs) -and $client.Connected } catch { } finally { $client.Dispose() }
    [pscustomobject]@{ Nome = $ComputerName; Ping = $ping; WinRM = $winrm }
}

function Get-HubServerCredential {
    $cfg = Get-HubConfig
    Get-HubCredential -UserName $cfg.Servidor.Usuario -Scope 'Servidor'
}

function Get-HubStationCredential {
    $cfg = Get-HubConfig
    Get-HubCredential -UserName $cfg.UsuarioEstacoes -Scope 'Estacoes'
}

# Resolve e valida a imagem de wallpaper. Tolera extensão ausente (tenta .png/.jpg/.jpeg/.bmp)
# e rejeita arquivo inexistente, vazio ou que não seja imagem (assinatura PNG/JPG/BMP).
function Resolve-HubWallpaperSource {
    param([Parameter(Mandatory)][string]$Path, [int]$Style = 2, [scriptblock]$CredentialProvider)
    if ($Style -notin 0, 2, 6, 10, 22) { throw "Estilo de wallpaper inválido: $Style (use 0, 2, 6, 10 ou 22)." }
    if ([string]::IsNullOrWhiteSpace($Path)) { throw "Caminho do wallpaper não configurado (Wallpaper.Origem)." }
    $Path = $Path.Trim().Trim('"')

    # Lê o arquivo inteiro com novas tentativas. Distingue o erro real (não existe, acesso negado,
    # compartilhamento inacessível, em uso) em vez de tratar toda falha de UNC como "não encontrado".
    $candidates = @($Path) + @('.png', '.jpg', '.jpeg', '.bmp' | ForEach-Object { $Path + $_ })
    $read = {
        $r = [pscustomobject]@{ Bytes = $null; File = $null; Err = $null; Auth = $false }
        foreach ($c in $candidates) {
            try { $r.Bytes = [System.IO.File]::ReadAllBytes($c); $r.File = $c; break }
            catch [System.IO.FileNotFoundException] { }
            catch [System.IO.DirectoryNotFoundException] { }
            catch {
                if (-not $r.Err) { $r.Err = $_.Exception }   # guarda o primeiro erro real
                $code = $_.Exception.HResult -band 0xFFFF
                $inner = if ($_.Exception.InnerException) { $_.Exception.InnerException.HResult -band 0xFFFF } else { 0 }
                # 5 acesso negado, 1326 usuário/senha incorretos, 1219 conflito de credenciais, 1312 sessão inexistente
                if ($_.Exception -is [System.UnauthorizedAccessException] -or $code -in 5, 1326, 1219, 1312 -or $inner -in 5, 1326, 1219, 1312 -or
                    $_.Exception.Message -match 'user name or password|nome de usu|logon failure') { $r.Auth = $true }
            }
        }
        $r
    }
    $res = & $read
    $drive = $null
    try {
        # Sem sessão válida no compartilhamento: autentica com a credencial do servidor e tenta de novo.
        if (-not $res.Bytes -and $res.Auth -and $CredentialProvider -and $Path -match '^\\\\[^\\]+\\[^\\]+') {
            $share = $Matches[0]
            $cred = & $CredentialProvider
            if ($cred) {
                # Conta local do servidor: qualifica com o host do UNC (ti -> server\ti)
                if ($cred.UserName -notmatch '[\\@]') {
                    $cred = [pscredential]::new(('{0}\{1}' -f ($share -split '\\')[2], $cred.UserName), $cred.Password)
                }
                try {
                    $drive = New-PSDrive -Name ('HubWp' + [guid]::NewGuid().ToString('N').Substring(0, 6)) -PSProvider FileSystem -Root $share -Credential $cred -ErrorAction Stop
                } catch {
                    throw "Falha ao autenticar em ${share} com o usuário '$($cred.UserName)': $($_.Exception.Message)"
                }
                $res = & $read
            }
        }
        for ($try = 1; $try -le 3 -and -not $res.Bytes -and $res.Err -and -not $res.Auth; $try++) {
            Start-Sleep -Milliseconds (400 * $try); $res = & $read   # falha de rede momentânea
        }
    } finally { if ($drive) { Remove-PSDrive $drive -ErrorAction SilentlyContinue } }
    $bytes = $res.Bytes; $file = $res.File
    if (-not $bytes) {
        if ($res.Err) {
            $why = if ($res.Auth) { 'sem permissão/credencial para o compartilhamento' } else { 'erro de leitura/rede' }
            throw "Imagem não pôde ser lida ($why): $Path — $($res.Err.Message)"
        }
        $cut = $Path.LastIndexOfAny([char[]]'\/')
        $parent = if ($cut -gt 0) { $Path.Substring(0, $cut) } else { $Path }
        $parentOk = $false
        try { $parentOk = [System.IO.Directory]::Exists($parent) } catch { }
        if (-not $parentOk) { throw "Pasta/compartilhamento inacessível: $parent (verifique rede, VPN ou permissão)." }
        throw "Imagem não encontrada (nem com .png/.jpg/.bmp): $Path"
    }

    if ($bytes.Length -lt 100) { throw "Imagem vazia ou corrompida: $file" }
    $isPng = $bytes[0] -eq 0x89 -and $bytes[1] -eq 0x50
    $isJpg = $bytes[0] -eq 0xFF -and $bytes[1] -eq 0xD8
    $isBmp = $bytes[0] -eq 0x42 -and $bytes[1] -eq 0x4D
    if (-not ($isPng -or $isJpg -or $isBmp)) { throw "O arquivo não é uma imagem PNG/JPG/BMP válida: $file" }
    $ext = if ($isPng) { '.png' } elseif ($isJpg) { '.jpg' } else { '.bmp' }

    # Cópia local de trabalho: as sessões paralelas leem do disco local, não do UNC.
    $stageDir = Join-Path ([System.IO.Path]::GetTempPath()) 'SavageHub\Wallpaper'
    [void][System.IO.Directory]::CreateDirectory($stageDir)
    $sha = [System.Security.Cryptography.SHA256]::HashData($bytes)
    $local = Join-Path $stageDir ('wp_{0}{1}' -f ([System.BitConverter]::ToString($sha, 0, 6) -replace '-'), $ext)
    [System.IO.File]::WriteAllBytes($local, $bytes)
    [pscustomobject]@{ Path = $local; Source = $file; Extension = $ext; Style = $Style }
}

# Worker de uma estação (texto, para recriar em runspaces paralelos via [scriptblock]::Create).
# Params: $Name, $Cred, $Src (caminho local/UNC já validado), $Ext, $Style
# Copia a imagem para a estação e aponta o registro de cada perfil para a cópia LOCAL
# (evita fundo preto quando o usuário não alcança o compartilhamento).
function Get-HubWallpaperWorker {
@'
param($Name, $Cred, $Src, $Ext, $Style)
$out = [pscustomobject]@{ name = $Name; status = 'OK'; online = 0; offline = 0; detail = '' }
$session = $null
try {
    if (-not (Test-Connection -TargetName $Name -Count 1 -Quiet -TimeoutSeconds 2)) {
        $out.status = 'OFFLINE'; $out.detail = 'sem resposta ao ping'; return $out
    }
    $opt = New-PSSessionOption -OpenTimeout 8000 -OperationTimeout 120000
    $session = New-PSSession -ComputerName $Name -Credential $Cred -SessionOption $opt -ErrorAction Stop
    $destDir = 'C:\ProgramData\SavageHub\Wallpaper'
    # Nome varia com o conteúdo: o Windows ignora a troca quando o caminho do wallpaper não muda (cache).
    $hash = (Get-FileHash -LiteralPath $Src -Algorithm SHA256).Hash.Substring(0, 12)
    $destName = "wallpaper_$hash$Ext"
    $dest = Join-Path $destDir $destName
    Invoke-Command -Session $session -ErrorAction Stop -ScriptBlock { param($d) New-Item -ItemType Directory -Force $d | Out-Null } -ArgumentList $destDir
    $copied = $false; $copyErr = $null
    for ($try = 1; $try -le 3 -and -not $copied; $try++) {
        try {
            Copy-Item -LiteralPath $Src -Destination $dest -ToSession $session -Force -ErrorAction Stop
            $remoteHash = Invoke-Command -Session $session -ErrorAction Stop -ScriptBlock { param($f) (Get-FileHash -LiteralPath $f -Algorithm SHA256).Hash.Substring(0, 12) } -ArgumentList $dest
            if ($remoteHash -eq $hash) { $copied = $true } else { $copyErr = "cópia corrompida na estação (hash $remoteHash != $hash)" }
        } catch { $copyErr = $_.Exception.Message }
        if (-not $copied -and $try -lt 3) { Start-Sleep -Seconds $try }
    }
    if (-not $copied) { throw "falha ao copiar imagem para a estação: $copyErr" }
    # Remove cópias antigas e o cache de wallpaper dos perfis (arquivos em uso são ignorados)
    Invoke-Command -Session $session -ErrorAction SilentlyContinue -ScriptBlock {
        param($d, $keep)
        Get-ChildItem $d -File | Where-Object Name -ne $keep | Remove-Item -Force -ErrorAction SilentlyContinue
        Get-ChildItem 'C:\Users' -Directory -ErrorAction SilentlyContinue | ForEach-Object {
            $themes = Join-Path $_.FullName 'AppData\Roaming\Microsoft\Windows\Themes'
            Remove-Item (Join-Path $themes 'TranscodedWallpaper') -Force -ErrorAction SilentlyContinue
            Remove-Item (Join-Path $themes 'CachedFiles\*') -Force -ErrorAction SilentlyContinue
        }
    } -ArgumentList $destDir, $destName
    $remote = {
        param($img, $estilo)
        $falhas = @()
        if (-not (Test-Path -LiteralPath $img) -or (Get-Item -LiteralPath $img).Length -lt 100) {
            return [pscustomobject]@{ Online = 0; Offline = 0; Falhas = @("imagem não chegou à estação: $img") }
        }
        $apply = {
            param($path)
            if (-not (Test-Path $path)) { New-Item -Path $path -Force | Out-Null }
            Set-ItemProperty -Path $path -Name Wallpaper -Value $img -Type String -Force
            Set-ItemProperty -Path $path -Name WallpaperStyle -Value ([string]$estilo) -Type String -Force
            Set-ItemProperty -Path $path -Name TileWallpaper -Value '0' -Type String -Force
        }
        $online = 0; $offline = 0
        Get-ChildItem 'Registry::HKEY_USERS' | Where-Object { $_.PSChildName -match '^S-1-5-21-[\d-]+$' } | ForEach-Object {
            try { & $apply "Registry::HKEY_USERS\$($_.PSChildName)\Control Panel\Desktop"; $online++ }
            catch { $falhas += "$($_.PSChildName): $($_.Exception.Message)" }
        }
        Get-ChildItem 'C:\Users' -Directory | Where-Object { $_.Name -notin 'Public', 'Default', 'All Users', 'Default User' } | ForEach-Object {
            $hive = Join-Path $_.FullName 'NTUSER.DAT'
            $key = "HubTmp_$($_.Name -replace '[^\w]', '_')"
            if (-not (Test-Path $hive)) { return }
            reg load "HKU\$key" $hive 2>$null | Out-Null
            if ($LASTEXITCODE -ne 0) { return }   # em uso: já tratado como online
            try { & $apply "Registry::HKEY_USERS\$key\Control Panel\Desktop"; $offline++ }
            catch { $falhas += "$($_.Name): $($_.Exception.Message)" }
            finally { [gc]::Collect(); [gc]::WaitForPendingFinalizers(); reg unload "HKU\$key" 2>$null | Out-Null }
        }
        [pscustomobject]@{ Online = $online; Offline = $offline; Falhas = $falhas }
    }
    $r = Invoke-Command -Session $session -ScriptBlock $remote -ArgumentList $dest, $Style -ErrorAction Stop
    $out.online = [int]$r.Online; $out.offline = [int]$r.Offline
    if ($r.Falhas) { $out.status = 'PARCIAL'; $out.detail = @($r.Falhas) -join '; ' }
    elseif (($out.online + $out.offline) -eq 0) { $out.status = 'PARCIAL'; $out.detail = 'nenhum perfil de usuário encontrado' }
    elseif ($out.online -gt 0) { $out.detail = 'usuários logados verão a mudança após bloquear/relogar' }
} catch { $out.status = 'ERRO'; $out.detail = ($_.Exception.Message -split "\r?\n")[0] }
finally { if ($session) { Remove-PSSession $session -ErrorAction SilentlyContinue } }
$out
'@
}

Export-ModuleMember -Function *-Hub*, Test-HubHost
