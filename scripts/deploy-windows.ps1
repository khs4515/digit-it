#Requires -Version 5.1
<#
.SYNOPSIS
  ScholarPulse one-command deployment for Windows.
.DESCRIPTION
  Checks and (when missing) installs Python 3.11+, Node.js 20+, and MySQL 8.0.
  Creates the database and a least-privilege MySQL application user, writes
  backend/.env with strong random secrets, installs dependencies, builds the
  React frontend, and starts the app (FastAPI serves the built UI and API v1).
  Existing backend/.env values and secrets are preserved on reruns. Missing
  settings are added; explicit database parameters override DATABASE_URL.
.PARAMETER CheckOnly
  Read-only environment report. Starts no services, installs nothing, and
  changes no files (including backend/.env).
.PARAMETER SkipInstall
  Do not install missing software; stop or use fallback instead.
.PARAMETER SkipStart
  Prepare everything but do not start the server.
.PARAMETER UseSqliteFallback
  If MySQL cannot be provisioned, fall back to local SQLite (preview only).
.EXAMPLE
  powershell -NoProfile -ExecutionPolicy Bypass -File scripts\deploy-windows.ps1
.EXAMPLE
  powershell -NoProfile -ExecutionPolicy Bypass -File scripts\deploy-windows.ps1 -CheckOnly
#>
[CmdletBinding()]
param(
    [switch]$CheckOnly,
    [switch]$SkipInstall,
    [switch]$SkipStart,
    [switch]$UseSqliteFallback,
    [string]$BindHost = "127.0.0.1",
    [int]$BackendPort = 8000,
    [string]$DbName = "learnanalytics_db",
    [string]$DbUser = "scholarpulse_app",
    [string]$DbPassword = "",
    [string]$MysqlRootPassword = "",
    [int]$MysqlPort = 3306
)

$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"

$ProjectRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$BackendDir = Join-Path $ProjectRoot "backend"
$FrontendDir = Join-Path $ProjectRoot "frontend"
$IsAdmin = ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole(
    [Security.Principal.WindowsBuiltInRole]::Administrator
)
$InstallRoot = if ($IsAdmin) { Join-Path $env:ProgramData "ScholarPulse" } else { Join-Path $env:LOCALAPPDATA "ScholarPulse" }

function Write-Step([string]$Message) { Write-Host "`n==> $Message" -ForegroundColor Cyan }
function Write-Ok([string]$Message) { Write-Host "  [OK] $Message" -ForegroundColor Green }
function Write-Note([string]$Message) { Write-Host "  [INFO] $Message" -ForegroundColor Gray }
function Write-Warn([string]$Message) { Write-Host "  [WARN] $Message" -ForegroundColor Yellow }
function Fail([string]$Message) { Write-Host "  [ERROR] $Message" -ForegroundColor Red; throw $Message }

if ($DbName -notmatch '^[A-Za-z0-9_]+$') { Fail "DbName may contain only letters, digits, and underscore." }
if ($DbUser -notmatch '^[A-Za-z0-9_]+$') { Fail "DbUser may contain only letters, digits, and underscore." }

function Refresh-Path {
    $env:Path = [Environment]::GetEnvironmentVariable("Path", "Machine") + ";" + [Environment]::GetEnvironmentVariable("Path", "User")
}

function New-RandomHex([int]$Bytes = 32) {
    $buffer = New-Object byte[] $Bytes
    $rng = [System.Security.Cryptography.RandomNumberGenerator]::Create()
    try { $rng.GetBytes($buffer) } finally { $rng.Dispose() }
    return ([BitConverter]::ToString($buffer) -replace "-", "").ToLower()
}

function Test-TcpPort([string]$HostName, [int]$Port, [int]$TimeoutMs = 1500) {
    $client = New-Object System.Net.Sockets.TcpClient
    try {
        $result = $client.BeginConnect($HostName, $Port, $null, $null)
        if ($result.AsyncWaitHandle.WaitOne($TimeoutMs, $false)) {
            $client.EndConnect($result)
            return $true
        }
        return $false
    } catch {
        return $false
    } finally {
        $client.Close()
    }
}

function Invoke-WithTimeout {
    param([hashtable]$CommandInfo, [string[]]$Arguments)
    & $CommandInfo.Command @($CommandInfo.Prefix + $Arguments)
}

function Find-Python {
    $candidates = @(
        @{ Command = "py"; Prefix = @("-3.12") },
        @{ Command = "py"; Prefix = @("-3.13") },
        @{ Command = "py"; Prefix = @("-3.11") },
        @{ Command = "python"; Prefix = @() },
        @{ Command = "python3"; Prefix = @() }
    )
    foreach ($candidate in $candidates) {
        if (-not (Get-Command $candidate.Command -ErrorAction SilentlyContinue)) { continue }
        try {
            $out = Invoke-WithTimeout -CommandInfo $candidate -Arguments @(
                "-c", "import sys; print(str(sys.version_info[0]) + '.' + str(sys.version_info[1]))"
            ) 2>$null
            if ($LASTEXITCODE -eq 0 -and $out) {
                $version = [version]("$out".Trim())
                if ($version.Major -eq 3 -and $version.Minor -ge 11) {
                    return @{ Command = $candidate.Command; Prefix = $candidate.Prefix; Version = "$version" }
                }
            }
        } catch {
            continue
        }
    }
    return $null
}

function Ensure-Python {
    $python = Find-Python
    if ($python) { Write-Ok "Python $($python.Version) found"; return $python }
    if ($SkipInstall) { return $null }

    Write-Step "Installing Python 3.12 (missing)"
    if (Get-Command winget -ErrorAction SilentlyContinue) {
        & winget install --id Python.Python.3.12 --exact --silent --accept-package-agreements --accept-source-agreements | Out-Host
        Refresh-Path
        $python = Find-Python
        if ($python) { Write-Ok "Python $($python.Version) installed with winget"; return $python }
    }
    $installer = Join-Path $env:TEMP "python-3.12.10-amd64.exe"
    if (-not (Test-Path $installer)) {
        Invoke-WebRequest -Uri "https://www.python.org/ftp/python/3.12.10/python-3.12.10-amd64.exe" -OutFile $installer -UseBasicParsing
    }
    Start-Process -FilePath $installer -Wait -ArgumentList "/quiet", "InstallAllUsers=0", "PrependPath=1", "Include_launcher=1", "Include_pip=1"
    Refresh-Path
    $python = Find-Python
    if (-not $python) {
        $fallback = Join-Path $env:LOCALAPPDATA "Programs\Python\Python312\python.exe"
        if (Test-Path $fallback) { $python = @{ Command = $fallback; Prefix = @(); Version = "3.12" } }
    }
    if (-not $python) { Fail "Could not install Python 3.11+. Install it manually from https://www.python.org/downloads/ and run again." }
    Write-Ok "Python $($python.Version) installed"
    return $python
}

function Find-Node {
    $node = Get-Command node.exe -ErrorAction SilentlyContinue
    $npm = Get-Command npm.cmd -ErrorAction SilentlyContinue
    if (-not $node) { $node = Get-Command node -ErrorAction SilentlyContinue }
    if (-not $npm) { $npm = Get-Command npm -ErrorAction SilentlyContinue }
    if (-not $node -or -not $npm) { return $null }
    try {
        $verText = (& $node.Source -v).Trim().TrimStart("v")
        $version = [version]$verText
        if ($version.Major -ge 20) { return @{ Node = $node.Source; Npm = $npm.Source; Version = $verText } }
    } catch {
        return $null
    }
    return $null
}

function Ensure-Node {
    $nodeInfo = Find-Node
    if ($nodeInfo) { Write-Ok "Node.js v$($nodeInfo.Version) found"; return $nodeInfo }
    if ($SkipInstall) { return $null }

    Write-Step "Installing Node.js 20 LTS (missing)"
    if (Get-Command winget -ErrorAction SilentlyContinue) {
        & winget install --id OpenJS.NodeJS.LTS --exact --silent --accept-package-agreements --accept-source-agreements | Out-Host
        Refresh-Path
        $nodeInfo = Find-Node
        if ($nodeInfo) { Write-Ok "Node.js v$($nodeInfo.Version) installed with winget"; return $nodeInfo }
    }
    $sums = (Invoke-WebRequest -Uri "https://nodejs.org/dist/latest-v20.x/SHASUMS256.txt" -UseBasicParsing).Content
    $line = ($sums -split "`n" | Where-Object { $_ -match "node-v20\.[0-9.]+-x64\.msi" } | Select-Object -First 1)
    if (-not $line) { Fail "Could not find the Node.js 20 installer. Install it manually from https://nodejs.org/ and run again." }
    $msiName = ($line -split "\s+")[-1]
    $msiPath = Join-Path $env:TEMP $msiName
    Invoke-WebRequest -Uri "https://nodejs.org/dist/latest-v20.x/$msiName" -OutFile $msiPath -UseBasicParsing
    Start-Process -FilePath "msiexec.exe" -ArgumentList "/i", "`"$msiPath`"", "/qn", "/norestart" -Wait
    Refresh-Path
    $nodeInfo = Find-Node
    if (-not $nodeInfo) { Fail "Node.js installation did not complete. Install Node.js 20+ manually and run again." }
    Write-Ok "Node.js v$($nodeInfo.Version) installed"
    return $nodeInfo
}

function Find-MySqlClient {
    $cmd = Get-Command mysql.exe -ErrorAction SilentlyContinue
    if (-not $cmd) { $cmd = Get-Command mysql -ErrorAction SilentlyContinue }
    if ($cmd) { return $cmd.Source }
    $portable = Join-Path $InstallRoot "mysql-8.0.40-winx64\bin\mysql.exe"
    if (Test-Path $portable) { return $portable }
    return $null
}

function Get-MySqlCheckStatus {
    # Read-only probe used by -CheckOnly. Do not start services or write files here.
    $client = Find-MySqlClient
    $service = Get-Service -ErrorAction SilentlyContinue | Where-Object { $_.Name -match "^(MySQL|MariaDB)" } | Select-Object -First 1
    $portableExe = Join-Path $InstallRoot "mysql-8.0.40-winx64\bin\mysqld.exe"
    return @{
        Running           = (Test-TcpPort "127.0.0.1" $MysqlPort)
        Client            = $client
        ServiceName       = if ($service) { $service.Name } else { $null }
        ServiceStatus     = if ($service) { "$($service.Status)" } else { $null }
        PortableInstalled = (Test-Path $portableExe)
    }
}

function Ensure-MySql {
    $mysqlPortOpen = Test-TcpPort "127.0.0.1" $MysqlPort
    if ($mysqlPortOpen) {
        $client = Find-MySqlClient
        if (-not $client) {
            Fail "A MySQL server is listening on port $MysqlPort, but the mysql client was not found. Add mysql.exe to PATH or stop that server."
        }
        Write-Ok "MySQL server is already running on port $MysqlPort"
        return @{ Client = $client; Managed = $false; RootPasswordFile = $null }
    }

    # Try to start an installed MySQL Windows service first.
    $service = Get-Service -ErrorAction SilentlyContinue | Where-Object { $_.Name -match "^(MySQL|MariaDB)" } | Select-Object -First 1
    if ($service) {
        if ($service.Status -eq "Running") {
            Write-Warn "MySQL service '$($service.Name)' is running, but port $MysqlPort is not open. Check -MysqlPort or the service configuration."
        } else {
            Write-Step "Starting MySQL service '$($service.Name)'"
            try {
                Start-Service -Name $service.Name -ErrorAction Stop
                for ($i = 0; $i -lt 30; $i++) {
                    if (Test-TcpPort "127.0.0.1" $MysqlPort) { break }
                    Start-Sleep -Seconds 1
                }
                if (Test-TcpPort "127.0.0.1" $MysqlPort) {
                    $client = Find-MySqlClient
                    if ($client) {
                        Write-Ok "MySQL service started"
                        return @{ Client = $client; Managed = $false; RootPasswordFile = $null }
                    }
                }
            } catch {
                Write-Warn "Could not start MySQL service automatically: $($_.Exception.Message)"
            }
        }
    }

    if ($SkipInstall) {
        Write-Warn "MySQL is not running on port $MysqlPort and -SkipInstall is set. Portable MySQL install skipped."
        return $null
    }

    Write-Step "Installing portable MySQL 8.0.40 (missing)"
    if (-not (Test-Path $InstallRoot)) { New-Item -ItemType Directory -Path $InstallRoot -Force | Out-Null }
    $mysqlVersion = "8.0.40"
    $mysqlDir = Join-Path $InstallRoot "mysql-$mysqlVersion-winx64"
    $mysqld = Join-Path $mysqlDir "bin\mysqld.exe"
    $mysqlExe = Join-Path $mysqlDir "bin\mysql.exe"
    if (-not (Test-Path $mysqld)) {
        $zipName = "mysql-$mysqlVersion-winx64.zip"
        $zipPath = Join-Path $InstallRoot $zipName
        Write-Note "Downloading $zipName (about 230 MB, one time)..."
        Invoke-WebRequest -Uri "https://cdn.mysql.com//archives/mysql-8.0/$zipName" -OutFile $zipPath -UseBasicParsing
        Write-Note "Extracting MySQL..."
        Expand-Archive -Path $zipPath -DestinationPath $InstallRoot -Force
        Remove-Item $zipPath -Force -ErrorAction SilentlyContinue
    }
    if (-not (Test-Path $mysqlExe)) { Fail "MySQL extraction failed. Install MySQL 8.0 manually and run again." }

    $dataDir = Join-Path $InstallRoot "mysql-data"
    if (-not (Test-Path (Join-Path $dataDir "mysql"))) {
        Write-Note "Initializing MySQL data directory..."
        if (-not (Test-Path $dataDir)) { New-Item -ItemType Directory -Path $dataDir -Force | Out-Null }
        & $mysqld --initialize-insecure "--basedir=$mysqlDir" "--datadir=$dataDir"
        if ($LASTEXITCODE -ne 0) { Fail "MySQL initialization failed." }
    }

    Write-Note "Starting MySQL on ${BindHost}:$MysqlPort..."
    $argLine = "--basedir=`"$mysqlDir`" --datadir=`"$dataDir`" --port=$MysqlPort --bind-address=$BindHost --mysqlx=0 --console"
    $proc = Start-Process -FilePath $mysqld -ArgumentList $argLine -PassThru -WindowStyle Hidden
    $ready = $false
    for ($i = 0; $i -lt 90; $i++) {
        if (Test-TcpPort "127.0.0.1" $MysqlPort) { $ready = $true; break }
        Start-Sleep -Seconds 1
    }
    if (-not $ready) { Fail "MySQL did not start on port $MysqlPort. Check port conflicts and run again." }
    Write-Ok "MySQL started (PID $($proc.Id))"
    $rootFile = Join-Path $InstallRoot "mysql-root-password.txt"
    return @{ Client = $mysqlExe; Managed = $true; RootPasswordFile = $rootFile; DataDir = $dataDir; Dir = $mysqlDir }
}

function Invoke-MySqlQuery {
    param(
        [string]$Client, [string]$Sql, [string]$Database = "",
        [string]$User = "root", [string]$Password = ""
    )
    $oldPwd = $env:MYSQL_PWD
    try {
        if ($Password) { $env:MYSQL_PWD = $Password } else { Remove-Item Env:MYSQL_PWD -ErrorAction SilentlyContinue }
        $arguments = @("--protocol=tcp", "-h", "127.0.0.1", "-P", "$MysqlPort", "-u", $User, "--batch", "--skip-column-names")
        if ($Database) { $arguments += $Database }
        $arguments += @("-e", $Sql)
        $output = & $Client @arguments 2>&1
        return @{ Success = ($LASTEXITCODE -eq 0); Output = (($output | Out-String).Trim()) }
    } catch {
        return @{ Success = $false; Output = $_.Exception.Message }
    } finally {
        if ($null -ne $oldPwd) { $env:MYSQL_PWD = $oldPwd } else { Remove-Item Env:MYSQL_PWD -ErrorAction SilentlyContinue }
    }
}

function Resolve-RootPassword([hashtable]$MySql) {
    $candidates = @()
    if ($MySql.RootPasswordFile -and (Test-Path $MySql.RootPasswordFile)) {
        $saved = Get-Content -Path $MySql.RootPasswordFile -Raw -Encoding UTF8
        if ($null -ne $saved) { $candidates += $saved.Trim() }
    }
    if ($MysqlRootPassword) { $candidates += $MysqlRootPassword }
    if ($env:MYSQL_ROOT_PASSWORD) { $candidates += $env:MYSQL_ROOT_PASSWORD }
    # Managed portable MySQL may still have a blank root password after a partial first run.
    if ($MySql.Managed) { $candidates += "" }
    $tried = @()
    foreach ($candidate in $candidates) {
        if ($tried -contains $candidate) { continue }
        $tried += $candidate
        $probe = Invoke-MySqlQuery -Client $MySql.Client -Sql "SELECT 1" -Password $candidate
        if ($probe.Success) { return $candidate }
    }
    Fail "Could not log in to MySQL as root. Pass -MysqlRootPassword (or set MYSQL_ROOT_PASSWORD) and run again."
}

function Protect-PortableRootAccount([hashtable]$MySql, [string]$CurrentRootPassword) {
    # Only secure a portable instance this script manages. Never change a manual MySQL root account.
    if (-not $MySql.Managed -or $CurrentRootPassword) { return $CurrentRootPassword }
    Write-Note "Securing the portable MySQL root account..."

    $hasTcpRoot = $false
    $hostProbe = Invoke-MySqlQuery -Client $MySql.Client -Sql "SELECT COUNT(*) FROM mysql.user WHERE User='root' AND Host='127.0.0.1'" -Password $CurrentRootPassword
    if ($hostProbe.Success) {
        $countLine = ($hostProbe.Output -split "`r?`n" | Where-Object { $_ -match '^\d+$' } | Select-Object -First 1)
        if ($countLine -and [int]$countLine -gt 0) { $hasTcpRoot = $true }
    }

    $newRootPwd = New-RandomHex 16
    $sql = "ALTER USER 'root'@'localhost' IDENTIFIED BY '$newRootPwd';"
    if ($hasTcpRoot) {
        $sql += " ALTER USER 'root'@'127.0.0.1' IDENTIFIED BY '$newRootPwd';"
    }
    $sql += " FLUSH PRIVILEGES;"
    $alter = Invoke-MySqlQuery -Client $MySql.Client -Sql $sql -Password $CurrentRootPassword
    if (-not $alter.Success) {
        Fail "Could not set the portable MySQL root password: $($alter.Output)"
    }

    if (-not $MySql.RootPasswordFile) {
        Fail "Could not set the portable MySQL root password: no password file path is available."
    }
    # Save first so a later verification failure cannot lose the new password.
    [System.IO.File]::WriteAllText($MySql.RootPasswordFile, $newRootPwd, (New-Object System.Text.UTF8Encoding($false)))

    $verify = Invoke-MySqlQuery -Client $MySql.Client -Sql "SELECT 1" -Password $newRootPwd
    if (-not $verify.Success) {
        $blankCheck = Invoke-MySqlQuery -Client $MySql.Client -Sql "SELECT 1" -Password ""
        if ($blankCheck.Success) {
            Remove-Item -Path $MySql.RootPasswordFile -Force -ErrorAction SilentlyContinue
            Fail "MySQL root password change could not be verified and root still accepts a blank password. Check the root@localhost and root@127.0.0.1 accounts manually."
        }
        Fail "MySQL root password was changed, but login with the new password failed: $($verify.Output). The new password is saved in $($MySql.RootPasswordFile) for recovery; verify MySQL accounts before the next run."
    }

    $saved = (Get-Content -Path $MySql.RootPasswordFile -Raw -Encoding UTF8).Trim()
    if ($saved -ne $newRootPwd) {
        Fail "Root password file verification failed at $($MySql.RootPasswordFile)."
    }
    $recheck = Invoke-MySqlQuery -Client $MySql.Client -Sql "SELECT 1" -Password $saved
    if (-not $recheck.Success) {
        Fail "Saved MySQL root password could not log in. Check MySQL root accounts before the next run."
    }
    Write-Ok "MySQL root password set, saved, and verified ($($MySql.RootPasswordFile))"
    return $saved
}

function Setup-Database([hashtable]$MySql) {
    Write-Step "Creating database and least-privilege application user"
    if ($DbName -notmatch '^[A-Za-z0-9_]+$') { Fail "Database name may contain only letters, digits, and underscore." }
    if ($DbUser -notmatch '^[A-Za-z0-9_]+$') { Fail "Database user may contain only letters, digits, and underscore." }

    $rootPwd = Resolve-RootPassword -MySql $MySql
    $escapedDbPassword = $DbPassword.Replace("\", "\\").Replace("'", "''")

    $statements = @(
        "CREATE DATABASE IF NOT EXISTS ``$DbName`` CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci",
        "CREATE USER IF NOT EXISTS '$DbUser'@'localhost' IDENTIFIED BY '$escapedDbPassword'",
        "ALTER USER '$DbUser'@'localhost' IDENTIFIED BY '$escapedDbPassword'",
        "CREATE USER IF NOT EXISTS '$DbUser'@'127.0.0.1' IDENTIFIED BY '$escapedDbPassword'",
        "ALTER USER '$DbUser'@'127.0.0.1' IDENTIFIED BY '$escapedDbPassword'",
        "GRANT SELECT, INSERT, UPDATE, DELETE, CREATE, ALTER, INDEX, REFERENCES ON ``$DbName``.* TO '$DbUser'@'localhost'",
        "GRANT SELECT, INSERT, UPDATE, DELETE, CREATE, ALTER, INDEX, REFERENCES ON ``$DbName``.* TO '$DbUser'@'127.0.0.1'",
        "FLUSH PRIVILEGES"
    )
    foreach ($statement in $statements) {
        $result = Invoke-MySqlQuery -Client $MySql.Client -Sql "$statement;" -Password $rootPwd
        if (-not $result.Success) { Fail "MySQL setup failed for statement [$statement]: $($result.Output)" }
    }

    if (-not $MySql.Managed -and -not $rootPwd) {
        Write-Warn "MySQL root has an empty password. This script does not change an existing MySQL installation's root account. Set a root password manually."
    }
    $rootPwd = Protect-PortableRootAccount -MySql $MySql -CurrentRootPassword $rootPwd

    $verify = Invoke-MySqlQuery -Client $MySql.Client -Sql "SELECT 1" -User $DbUser -Password $DbPassword -Database $DbName
    if (-not $verify.Success) { Fail "Application database user could not connect: $($verify.Output)" }
    Write-Ok "Database '$DbName' and user '$DbUser' are ready (least privilege: no DROP/GRANT/FILE/SUPER)"
}

function Read-EnvFile([string]$Path) {
    $map = [ordered]@{}
    if (-not (Test-Path -Path $Path)) { return $map }
    foreach ($line in (Get-Content -Path $Path -Encoding UTF8)) {
        $trim = "$line".Trim()
        if (-not $trim -or $trim.StartsWith("#")) { continue }
        $idx = $trim.IndexOf("=")
        if ($idx -lt 1) { continue }
        $key = $trim.Substring(0, $idx).Trim()
        $eq = $line.IndexOf("=")
        if ($eq -lt 1) { continue }
        $value = $line.Substring($eq + 1)
        if ($key -and -not $map.Contains($key)) { $map[$key] = $value }
    }
    return $map
}

function Get-EnvPlainValue([string]$Value) {
    if ($null -eq $Value) { return "" }
    $v = "$Value".Trim()
    if ($v.Length -ge 2) {
        $first = $v.Substring(0, 1)
        $last = $v.Substring($v.Length - 1, 1)
        if (($first -eq '"' -and $last -eq '"') -or ($first -eq "'" -and $last -eq "'")) {
            return $v.Substring(1, $v.Length - 2)
        }
    }
    return $v
}

function Parse-MySqlUrl([string]$Url) {
    if (-not $Url) { return $null }
    $match = [regex]::Match($Url.Trim(), '^mysql\+pymysql://(?<user>[^:]+):(?<pass>[^@]*)@(?<host>[^:/]+)(?::(?<port>\d+))?/(?<db>[^?]+)')
    if (-not $match.Success) { return $null }
    return @{
        User     = [System.Uri]::UnescapeDataString($match.Groups["user"].Value)
        Password = [System.Uri]::UnescapeDataString($match.Groups["pass"].Value)
        Host     = $match.Groups["host"].Value
        Port     = if ($match.Groups["port"].Success) { [int]$match.Groups["port"].Value } else { 3306 }
        DbName   = $match.Groups["db"].Value
    }
}

function Test-LocalDbHost([string]$HostName) {
    if (-not $HostName) { return $false }
    return @("localhost", "127.0.0.1", "::1") -contains $HostName.Trim().ToLowerInvariant()
}

function Write-EnvFile {
    param(
        [string]$Path,
        [System.Collections.Specialized.OrderedDictionary]$Values
    )
    $lines = @(
        "# Generated by scripts/deploy-windows.ps1 on $(Get-Date -Format o)",
        "# Keep this file private. Never commit it to GitHub."
    )
    foreach ($key in $Values.Keys) { $lines += "$key=$($Values[$key])" }
    [System.IO.File]::WriteAllText($Path, (($lines -join "`n") + "`n"), (New-Object System.Text.UTF8Encoding($false)))
}

function Merge-EnvFile {
    param(
        [string]$Path,
        [System.Collections.Specialized.OrderedDictionary]$Defaults,
        [string[]]$ForceKeys = @()
    )
    if (-not (Test-Path -Path $Path)) {
        Write-EnvFile -Path $Path -Values $Defaults
        Write-Ok "Configuration written to backend/.env (new random secrets generated)"
        return
    }

    $existing = Read-EnvFile -Path $Path
    $lines = @(Get-Content -Path $Path -Encoding UTF8)
    $newLines = New-Object System.Collections.Generic.List[string]
    $replaced = @()
    $seenKeys = @{}
    foreach ($line in $lines) {
        $trim = "$line".Trim()
        if ($trim -and -not $trim.StartsWith("#") -and $trim.Contains("=")) {
            $key = $trim.Substring(0, $trim.IndexOf("=")).Trim()
            if ($key) {
                $seenKeys[$key] = $true
                if (($ForceKeys -contains $key) -and $Defaults.Contains($key)) {
                    $newValue = "$($Defaults[$key])"
                    $oldValue = $line.Substring($line.IndexOf("=") + 1)
                    if ($oldValue -cne $newValue) {
                        $newLines.Add("$key=$newValue")
                        $replaced += $key
                        continue
                    }
                }
            }
        }
        $newLines.Add($line)
    }

    $missing = @()
    foreach ($key in $Defaults.Keys) {
        if (-not $seenKeys.ContainsKey($key)) { $missing += $key }
    }
    if ($replaced.Count -eq 0 -and $missing.Count -eq 0) {
        Write-Ok "Existing backend/.env kept unchanged (existing values and secrets preserved)"
        return
    }

    $stamp = Get-Date -Format "yyyyMMdd-HHmmss-fff"
    $backup = "$Path.bak-$stamp"
    $counter = 1
    while (Test-Path -Path $backup) {
        $backup = "$Path.bak-$stamp-$counter"
        $counter++
    }
    Copy-Item -Path $Path -Destination $backup -Force
    if ($missing.Count -gt 0) {
        $newLines.Add("# Added missing settings by scripts/deploy-windows.ps1 on $(Get-Date -Format o)")
        foreach ($key in $missing) { $newLines.Add("$key=$($Defaults[$key])") }
    }
    [System.IO.File]::WriteAllText($Path, (($newLines -join "`n") + "`n"), (New-Object System.Text.UTF8Encoding($false)))

    $changed = @()
    if ($replaced.Count -gt 0) { $changed += "updated: $($replaced -join ', ')" }
    if ($missing.Count -gt 0) { $changed += "added missing: $($missing -join ', ')" }
    Write-Ok "Updated backend/.env ($($changed -join '; ')). Existing manual values were kept. Backup: $backup"
}

Write-Host ""
Write-Host "==========================================================" -ForegroundColor DarkCyan
Write-Host "  ScholarPulse Deployment - Windows" -ForegroundColor Cyan
Write-Host "==========================================================" -ForegroundColor DarkCyan

# ------------------------- Read-only check mode -------------------------
# This branch exits before any Ensure-* function runs. It must not start
# services, install software, create directories, or write backend/.env.
if ($CheckOnly) {
    Write-Host "Mode: CHECK ONLY (read-only; no files, services, or packages will change)`n" -ForegroundColor Yellow
    Write-Step "Checking required software (read-only)"
    $checkPython = Find-Python
    if ($checkPython) { Write-Ok "Python $($checkPython.Version) found" } else { Write-Warn "Python 3.11+ is missing or too old" }
    $checkNode = Find-Node
    if ($checkNode) { Write-Ok "Node.js v$($checkNode.Version) found" } else { Write-Warn "Node.js 20+ is missing or too old" }

    $mysqlCheck = Get-MySqlCheckStatus
    $mysqlLine = "NOT RUNNING / NOT INSTALLED"
    if ($mysqlCheck.Running) {
        Write-Ok "MySQL server is accepting connections on port $MysqlPort"
        $mysqlLine = "RUNNING on port $MysqlPort"
    } elseif ($mysqlCheck.ServiceName) {
        Write-Warn "MySQL service '$($mysqlCheck.ServiceName)' is $($mysqlCheck.ServiceStatus); port $MysqlPort is not open"
        $mysqlLine = "STOPPED (service $($mysqlCheck.ServiceName), port $MysqlPort not open)"
    } elseif ($mysqlCheck.PortableInstalled) {
        Write-Warn "Portable MySQL files exist, but no server is running on port $MysqlPort"
        $mysqlLine = "INSTALLED BUT NOT RUNNING"
    } else {
        Write-Warn "MySQL 8.0 is not running or installed"
    }
    if (-not $mysqlCheck.Client) {
        Write-Warn "MySQL client (mysql.exe) is not available yet"
    }

    Write-Host "`nCheck summary (read-only):" -ForegroundColor Cyan
    Write-Host ("  Python 3.11+ : " + $(if ($checkPython) { "OK ($($checkPython.Version))" } else { "MISSING" }))
    Write-Host ("  Node.js 20+  : " + $(if ($checkNode) { "OK (v$($checkNode.Version))" } else { "MISSING" }))
    Write-Host ("  MySQL 8.0    : " + $mysqlLine)
    Write-Host ("  MySQL client : " + $(if ($mysqlCheck.Client) { $mysqlCheck.Client } else { "MISSING" }))
    Write-Host ("  Portable DB  : " + $(if ($mysqlCheck.PortableInstalled) { "installed" } else { "not installed" }))
    Write-Host "`nNo files, services, or packages were changed. Run without -CheckOnly to install what is missing and deploy." -ForegroundColor Gray
    exit 0
}

# ------------------------- 1. Existing configuration -------------------------
Write-Step "Reading existing configuration"
$envPath = Join-Path $BackendDir ".env"
$existingEnv = Read-EnvFile -Path $envPath
$existingHasDbKey = $existingEnv.Contains("DATABASE_URL")
$existingDbUrl = $null
if ($existingHasDbKey) {
    $existingDbUrl = Get-EnvPlainValue $existingEnv["DATABASE_URL"]
    if (-not $existingDbUrl) { $existingDbUrl = $null }
}
$existingDb = Parse-MySqlUrl -Url $existingDbUrl
$existingIsSqlite = [bool]($existingDbUrl -and $existingDbUrl.StartsWith("sqlite:"))

$dbOverride = $false
foreach ($key in @("DbName", "DbUser", "DbPassword", "MysqlPort")) {
    if ($PSBoundParameters.ContainsKey($key)) { $dbOverride = $true }
}

# Existing DB values are the base even when one explicit DB parameter overrides another.
if ($existingDb) {
    if (-not $PSBoundParameters.ContainsKey("DbName")) { $DbName = $existingDb.DbName }
    if (-not $PSBoundParameters.ContainsKey("DbUser")) { $DbUser = $existingDb.User }
    if (-not $PSBoundParameters.ContainsKey("DbPassword")) { $DbPassword = $existingDb.Password }
    if (-not $PSBoundParameters.ContainsKey("MysqlPort")) { $MysqlPort = $existingDb.Port }
}

$preservedDbUrl = $null
if ($existingDbUrl -and -not $dbOverride) {
    $preservedDbUrl = $existingDbUrl
    if ($existingDb) {
        Write-Note "Reusing database settings from existing backend/.env (secrets are kept)."
    } else {
        Write-Note "Existing DATABASE_URL is kept unchanged (SQLite or non-MySQL value)."
    }
} elseif ($existingEnv.Count -gt 0) {
    Write-Note "Found backend/.env. Existing values and secrets will be kept unless an explicit DB parameter overrides them."
}
if ($MysqlPort -lt 1 -or $MysqlPort -gt 65535) { Fail "MysqlPort must be between 1 and 65535." }

$forceEnvKeys = @()
if ($existingHasDbKey -and -not $existingDbUrl) { $forceEnvKeys += "DATABASE_URL" }

# ------------------------- 2. Environment checks -------------------------
Write-Step "Checking required software"
$python = Ensure-Python
if (-not $python) { Write-Warn "Python 3.11+ is missing or too old" }
$nodeInfo = Ensure-Node
if (-not $nodeInfo) { Write-Warn "Node.js 20+ is missing or too old" }

$needsLocalMySql = $true
if ($preservedDbUrl) {
    if ($existingDb) {
        $needsLocalMySql = Test-LocalDbHost -HostName $existingDb.Host
    } else {
        $needsLocalMySql = $false
    }
}

$mysqlInfo = $null
if ($needsLocalMySql) {
    $mysqlInfo = Ensure-MySql
    if (-not $mysqlInfo) { Write-Warn "MySQL 8.0 server is not running on port $MysqlPort" }
} else {
    Write-Note "Existing DATABASE_URL does not point to a local MySQL server. Local MySQL setup is skipped."
}

if (-not $python) { Fail "Python 3.11+ is required. Remove -SkipInstall or install Python manually, then run again." }
if (-not $nodeInfo) { Fail "Node.js 20+ is required. Remove -SkipInstall or install Node.js manually, then run again." }
if ($needsLocalMySql -and -not $mysqlInfo) {
    if ($preservedDbUrl) {
        Fail "Existing backend/.env points to local MySQL on port $MysqlPort, but no MySQL server is running on that port. Start MySQL or use the existing database credentials."
    }
    if (-not $UseSqliteFallback) {
        Fail "MySQL 8.0 is required. Remove -SkipInstall, install MySQL, or use -UseSqliteFallback for a preview-only SQLite database."
    }
}

# ------------------------- 3. Secrets & database -------------------------
Write-Step "Preparing secrets and configuration"
$databaseUrl = $null
$databaseSummary = ""
if ($preservedDbUrl) {
    $databaseUrl = $preservedDbUrl
    if ($existingDb -and $needsLocalMySql) {
        $appProbe = Invoke-MySqlQuery -Client $mysqlInfo.Client -Sql "SELECT 1" -User $DbUser -Password $DbPassword -Database $DbName
        if ($appProbe.Success) {
            Write-Ok "Existing database settings connect; database changes skipped"
        } else {
            Write-Note "Existing database login failed. Running idempotent database setup with the existing credentials..."
            Setup-Database -MySql $mysqlInfo
        }
        $databaseSummary = "MySQL 8.0 ($DbName, app user: $DbUser, port $MysqlPort)"
    } elseif ($existingDb) {
        $databaseSummary = "MySQL ($($existingDb.Host):$MysqlPort/$DbName, existing DATABASE_URL kept)"
        Write-Note "Using existing remote MySQL DATABASE_URL; local database setup skipped."
    } elseif ($existingIsSqlite) {
        $databaseSummary = "SQLite (existing DATABASE_URL kept)"
        Write-Note "Using existing SQLite DATABASE_URL; database setup skipped."
    } else {
        $databaseSummary = "Existing DATABASE_URL kept (not managed by this script)"
        Write-Warn "Existing DATABASE_URL is not a recognized MySQL URL. It is kept unchanged."
    }
} else {
    if ($mysqlInfo) {
        if ($UseSqliteFallback) { Write-Note "MySQL is available; using MySQL (SQLite fallback is ignored)." }
        if (-not $DbPassword) { $DbPassword = New-RandomHex 24 }
        Setup-Database -MySql $mysqlInfo
        $encodedDbPassword = [System.Uri]::EscapeDataString($DbPassword)
        $databaseUrl = "mysql+pymysql://${DbUser}:${encodedDbPassword}@127.0.0.1:${MysqlPort}/${DbName}"
        if ($dbOverride) { $forceEnvKeys += "DATABASE_URL" }
        $databaseSummary = "MySQL 8.0 ($DbName, app user: $DbUser, port $MysqlPort)"
    } else {
        Write-Warn "Using SQLite fallback. This is not recommended for the final submission."
        $databaseUrl = "sqlite:///./scholarpulse_preview.db"
        if ($dbOverride) { $forceEnvKeys += "DATABASE_URL" }
        $databaseSummary = "SQLite preview fallback"
    }
}

$jwtSecret = New-RandomHex 48
if ($existingEnv.Contains("JWT_SECRET_KEY")) {
    $existingJwt = Get-EnvPlainValue $existingEnv["JWT_SECRET_KEY"]
    if ($existingJwt) {
        $jwtSecret = $existingJwt
        if ($existingJwt.Length -lt 32 -or $existingJwt -like "*change-in-production*") {
            Write-Warn "Existing JWT_SECRET_KEY is weak (shorter than 32 characters or a placeholder). It is kept; update it manually if you use ENVIRONMENT=production."
        }
    } else {
        Write-Note "Existing JWT_SECRET_KEY is empty. A new random secret will replace it."
        $forceEnvKeys += "JWT_SECRET_KEY"
    }
}
$forceEnvKeys = @($forceEnvKeys | Select-Object -Unique)

$defaults = [ordered]@{
    APP_NAME                  = "ScholarPulse"
    ENVIRONMENT               = "production"
    API_VERSION               = "v1"
    DATABASE_URL              = $databaseUrl
    JWT_SECRET_KEY            = $jwtSecret
    JWT_ALGORITHM             = "HS256"
    JWT_ACCESS_EXPIRE_MINUTES = "30"
    JWT_ISSUER                = "scholarpulse-api"
    JWT_AUDIENCE              = "scholarpulse-clients"
    BCRYPT_ROUNDS             = "12"
    MAX_FAILED_LOGIN_ATTEMPTS = "5"
    ACCOUNT_LOCKOUT_MINUTES   = "15"
    ENFORCE_CAPTCHA           = "true"
    CAPTCHA_TTL_SECONDS       = "300"
    AUTH_RATE_LIMIT_PER_MIN   = "20"
    AI_RATE_LIMIT_PER_MIN     = "15"
    CORS_ORIGINS              = "http://localhost:$BackendPort,http://127.0.0.1:$BackendPort,http://localhost:5173,http://127.0.0.1:5173"
    LOG_DIR                   = "logs"
    LOG_RETENTION_DAYS        = "7"
    UPLOAD_DIR                = "uploads"
    GEMINI_API_KEY            = ""
    GEMINI_MODEL              = "gemini-2.0-flash"
    AUTO_SEED                 = "true"
}
Merge-EnvFile -Path $envPath -Defaults $defaults -ForceKeys $forceEnvKeys

# ------------------------- 4. Backend virtualenv -------------------------
Write-Step "Setting up Python virtual environment"
$venvDir = Join-Path $BackendDir ".venv"
$venvPython = Join-Path $venvDir "Scripts\python.exe"
$needsNewVenv = $true
if (Test-Path $venvPython) {
    try {
        $venvVersion = & $venvPython -c "import sys; print('ok' if sys.version_info >= (3, 11) else 'old')" 2>$null
        if ("$venvVersion".Trim() -eq "ok") { $needsNewVenv = $false }
    } catch { $needsNewVenv = $true }
}
if ($needsNewVenv) {
    if (Test-Path $venvDir) { Remove-Item -Path $venvDir -Recurse -Force }
    Invoke-WithTimeout -CommandInfo $python -Arguments @("-m", "venv", $venvDir)
    if ($LASTEXITCODE -ne 0) { Fail "Could not create the Python virtual environment." }
    Write-Ok "Virtual environment created in backend/.venv"
} else {
    Write-Note "Reusing existing backend/.venv"
}

Write-Step "Installing Python dependencies"
& $venvPython -m pip install --quiet --disable-pip-version-check --upgrade pip
& $venvPython -m pip install --quiet --disable-pip-version-check -r (Join-Path $BackendDir "requirements.txt")
if ($LASTEXITCODE -ne 0) { Fail "Python dependency installation failed." }
Write-Ok "Python dependencies installed"

# ------------------------- 5. Frontend build -------------------------
Write-Step "Installing frontend dependencies and building the React app"
Push-Location $FrontendDir
try {
    $oldApiUrl = $env:VITE_API_URL
    $env:VITE_API_URL = "/api/v1"
    [System.IO.File]::WriteAllText((Join-Path $FrontendDir ".env"), "VITE_API_URL=/api/v1`n", (New-Object System.Text.UTF8Encoding($false)))
    & $nodeInfo.Npm ci --no-audit --no-fund
    if ($LASTEXITCODE -ne 0) {
        Write-Warn "npm ci failed; trying npm install"
        & $nodeInfo.Npm install --no-audit --no-fund
        if ($LASTEXITCODE -ne 0) { Fail "Frontend dependency installation failed." }
    }
    & $nodeInfo.Npm run build
    if ($LASTEXITCODE -ne 0) { Fail "Frontend production build failed." }
    if ($oldApiUrl) { $env:VITE_API_URL = $oldApiUrl } else { Remove-Item Env:VITE_API_URL -ErrorAction SilentlyContinue }
} finally {
    Pop-Location
}
if (-not (Test-Path (Join-Path $FrontendDir "dist\index.html"))) { Fail "Frontend build output was not created." }
Write-Ok "Frontend built at frontend/dist (served automatically by FastAPI)"

# ------------------------- 6. Start -------------------------
Write-Host ""
Write-Host "==========================================================" -ForegroundColor Green
Write-Host "  ScholarPulse deployment finished" -ForegroundColor Green
Write-Host "==========================================================" -ForegroundColor Green
Write-Host "  App URL      : http://localhost:$BackendPort"
Write-Host "  API health   : http://localhost:$BackendPort/api/v1/health"
Write-Host "  API docs     : http://localhost:$BackendPort/docs"
Write-Host "  Demo Admin   : admin@scholarpulse.edu / Admin@123"
Write-Host "  Demo Teacher : rajesh.kulkarni@scholarpulse.edu / Instructor@123"
Write-Host "  IT Teacher   : anirudh@scholarpulse.edu / Instructor@123"
Write-Host "  Demo Student : aarav.sharma@gmail.com / Student@123"
Write-Host "  Database     : $databaseSummary"
Write-Host "  Reminder     : Change all demo passwords before real use." -ForegroundColor Yellow
if ($mysqlInfo -and $mysqlInfo.RootPasswordFile -and (Test-Path $mysqlInfo.RootPasswordFile)) {
    Write-Host "  Root secret  : saved in $($mysqlInfo.RootPasswordFile) (keep private)"
}
Write-Host ""

$startCommand = "& '$venvPython' -m uvicorn app.main:app --host $BindHost --port $BackendPort"
if ($SkipStart) {
    Write-Note "Server not started (-SkipStart). Start it later from the backend folder with:"
    Write-Host "  cd `"$BackendDir`"; $startCommand"
    exit 0
}

Write-Note "Starting ScholarPulse at http://localhost:$BackendPort (press Ctrl+C to stop)"
Push-Location $BackendDir
try {
    & $venvPython -m uvicorn app.main:app --host $BindHost --port $BackendPort
} finally {
    Pop-Location
}
