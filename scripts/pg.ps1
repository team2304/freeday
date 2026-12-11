# Local PostgreSQL without admin rights or Docker, kept entirely in .localpg/ (git-ignored).
# Usage: powershell -ExecutionPolicy Bypass -File scripts\pg.ps1 setup|start|stop|status
# Do not run this while the docker compose Postgres is up: both use port 5432.
param(
    [Parameter(Mandatory = $true)]
    [ValidateSet('setup', 'start', 'stop', 'status')]
    [string]$Action
)

$ErrorActionPreference = 'Stop'
$version = '17.12-1'
$url = "https://get.enterprisedb.com/postgresql/postgresql-$version-windows-x64-binaries.zip"
$sha256 = 'A2CD8A774389347B70BE7748AC4A37EF43CB6EE539C5FC3E85AE264B15E4A04C'
$base = Join-Path (Split-Path $PSScriptRoot -Parent) '.localpg'
$zip = Join-Path $base 'download\pg.zip'
$bin = Join-Path $base 'dist\pgsql\bin'
$data = Join-Path $base 'data'
$log = Join-Path $base 'postgres.log'

function Invoke-PgTool([string]$Name, [string[]]$Arguments) {
    # Start-Process, not "&": the server would otherwise inherit our output pipe and hang the caller.
    $process = Start-Process -FilePath (Join-Path $bin "$Name.exe") -ArgumentList $Arguments `
        -NoNewWindow -PassThru
    $null = $process.Handle # without this, ExitCode is empty in Windows PowerShell
    $process.WaitForExit()
    return $process.ExitCode
}

switch ($Action) {
    'setup' {
        if (-not (Test-Path (Join-Path $bin 'pg_ctl.exe'))) {
            New-Item -ItemType Directory -Force (Split-Path $zip) | Out-Null
            if (-not (Test-Path $zip)) {
                $ProgressPreference = 'SilentlyContinue'
                Invoke-WebRequest -UseBasicParsing $url -OutFile $zip
            }
            if ((Get-FileHash $zip -Algorithm SHA256).Hash -ne $sha256) {
                throw "Checksum mismatch for $zip. Delete it and run setup again."
            }
            New-Item -ItemType Directory -Force (Join-Path $base 'dist') | Out-Null
            tar -xf $zip -C (Join-Path $base 'dist') pgsql/bin pgsql/lib pgsql/share
        }
        if (-not (Test-Path (Join-Path $data 'PG_VERSION'))) {
            # Local development credentials only; the server listens on 127.0.0.1.
            $passwordFile = Join-Path $base 'pwfile'
            Set-Content -Path $passwordFile -Value 'freeday' -Encoding ascii
            $code = Invoke-PgTool 'initdb' @('-D', "`"$data`"", '-U', 'freeday', '-E', 'UTF8',
                '--locale=C', '--auth=scram-sha-256', "--pwfile=`"$passwordFile`"")
            Remove-Item $passwordFile
            if ($code -ne 0) { throw "initdb failed ($code)" }
        }
        'Ready. Start it with: scripts\pg.ps1 start'
    }
    'start' {
        $code = Invoke-PgTool 'pg_ctl' @('-D', "`"$data`"", '-l', "`"$log`"", '-w',
            '-o', '"-h 127.0.0.1 -p 5432"', 'start')
        if ($code -ne 0) { throw "pg_ctl start failed ($code). See $log" }
        $env:PGPASSWORD = 'freeday'
        $exists = & (Join-Path $bin 'psql.exe') -h 127.0.0.1 -U freeday -d postgres -tAc `
            "SELECT 1 FROM pg_database WHERE datname = 'freeday'"
        if (-not $exists) {
            & (Join-Path $bin 'createdb.exe') -h 127.0.0.1 -U freeday freeday
        }
    }
    'stop' { exit (Invoke-PgTool 'pg_ctl' @('-D', "`"$data`"", '-w', '-m', 'fast', 'stop')) }
    'status' { exit (Invoke-PgTool 'pg_ctl' @('-D', "`"$data`"", 'status')) }
}
