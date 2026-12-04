# Run on native Windows PowerShell from the adapted Peewee 4.2.6 tree.
# Install the matching ksycopg2 wheel and pinned asynckb source first.
# Supply KINGBASE_HOST, KINGBASE_USER, KINGBASE_PASSWORD and each mode's
# KINGBASE_*_PORT / database variables in this PowerShell process.
# KINGBASE_<MODE>_HOST/USER/PASSWORD optionally override shared credentials.

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

if ([Environment]::OSVersion.Platform -ne [PlatformID]::Win32NT) {
    throw 'This test entry must run in native Windows, not Linux or WSL.'
}

$root = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
$python = Join-Path $root '.venv\Scripts\python.exe'
if (-not (Test-Path $python)) {
    throw "Create a Windows virtual environment at $python before testing."
}
if (-not (Test-Path (Join-Path $PSScriptRoot 'test_field_result_crud_parity.py'))) {
    throw 'The current three-mode parity test file is missing from this copy.'
}

function Get-RequiredSetting([string] $name) {
    $value = [Environment]::GetEnvironmentVariable($name, 'Process')
    if ([string]::IsNullOrWhiteSpace($value)) {
        throw "Set $name in the current PowerShell process before testing."
    }
    return $value
}

function Get-ModeSetting([string] $mode, [string] $part) {
    $specific = [Environment]::GetEnvironmentVariable(
        "KINGBASE_${mode}_$part", 'Process')
    if (-not [string]::IsNullOrWhiteSpace($specific)) {
        return $specific
    }
    return (Get-RequiredSetting "KINGBASE_$part")
}

$cases = @(
    @{ Mode = 'MYSQL'; Name = 'mysql'; Port = 'KINGBASE_MYSQL_PORT';
       Database = 'KINGBASE_DB'; Class = 'TestMySQLFieldResultCrud';
       AsyncModule = 'tests.kingbase.mysql.test_async_mysql_orm' },
    @{ Mode = 'ORACLE'; Name = 'oracle'; Port = 'KINGBASE_ORACLE_PORT';
       Database = 'KINGBASE_ORACLE_DB'; Class = 'TestOracleFieldResultCrud';
       AsyncModule = 'tests.kingbase.oracle.test_async_oracle_orm' },
    @{ Mode = 'SQLSERVER'; Name = 'sqlserver'; Port = 'KINGBASE_SQLSERVER_PORT';
       Database = 'KINGBASE_SQLSERVER_DB'; Class = 'TestSQLServerFieldResultCrud';
       AsyncModule = 'tests.kingbase.sqlserver.test_async_sqlserver_orm' }
)

Push-Location $root
try {
    & $python -c 'import ksycopg2, asynckb; print("drivers imported")'
    if ($LASTEXITCODE -ne 0) { throw 'A Windows driver failed to import.' }

    $results = @()
    foreach ($item in $cases) {
        $env:KINGBASE_HOST = Get-ModeSetting $item.Mode 'HOST'
        $env:KINGBASE_USER = Get-ModeSetting $item.Mode 'USER'
        $env:KINGBASE_PASSWORD = Get-ModeSetting $item.Mode 'PASSWORD'
        $env:KINGBASE_PORT = Get-RequiredSetting $item.Port
        $database = Get-RequiredSetting $item.Database
        [Environment]::SetEnvironmentVariable($item.Database, $database, 'Process')
        if ($item.Name -eq 'oracle') { $env:PGTZ = 'UTC' }
        else { Remove-Item Env:PGTZ -ErrorAction SilentlyContinue }

        Write-Host ("Testing {0} at {1}:{2}" -f $item.Name,
                    $env:KINGBASE_HOST, $env:KINGBASE_PORT)
        $reachable = Test-NetConnection -ComputerName $env:KINGBASE_HOST `
            -Port ([int] $env:KINGBASE_PORT) -InformationLevel Quiet `
            -WarningAction SilentlyContinue
        if (-not $reachable) {
            Write-Warning ("{0}: TCP port is unreachable" -f $item.Name)
            $results += ("{0}: network failure" -f $item.Name)
            continue
        }

        $connectionClass = 'tests.kingbase.test_sync_connection_modes.' +
            'TestSyncConnectionModes'
        $targets = @(
            "$connectionClass.test_$($item.Name)_connect_and_mode",
            "$connectionClass.test_$($item.Name)_invalid_connections",
            "tests.kingbase.test_field_result_crud_parity.$($item.Class)",
            $item.AsyncModule
        )
        & $python -m unittest -v @targets
        if ($LASTEXITCODE -eq 0) {
            $results += ("{0}: PASS" -f $item.Name)
        } else {
            $results += ("{0}: FAIL (exit {1})" -f $item.Name,
                         $LASTEXITCODE)
        }
    }

    $results | ForEach-Object { Write-Host $_ }
    if ($results.Where({ $_ -notlike '*: PASS' }).Count -gt 0) {
        throw 'One or more Windows mode suites did not pass.'
    }
} finally {
    Pop-Location
}
