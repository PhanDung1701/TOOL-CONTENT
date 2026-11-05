$ErrorActionPreference = "SilentlyContinue"
$ports = 8001, 5173
foreach ($port in $ports) {
    Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue |
        ForEach-Object {
            $procId = $_.OwningProcess
            if ($procId -and $procId -ne 0) {
                Write-Host "  kill PID $procId (port $port)"
                Stop-Process -Id $procId -Force -ErrorAction SilentlyContinue
            }
        }
}

# Also stop leftover uvicorn / vite started from this project
Get-CimInstance Win32_Process -Filter "Name='python.exe' OR Name='node.exe'" -ErrorAction SilentlyContinue |
    Where-Object {
        $_.CommandLine -match 'TOOL-CONTENT' -or
        $_.CommandLine -match 'uvicorn backend.app.main' -or
        ($_.CommandLine -match 'vite' -and $_.CommandLine -match '5173')
    } |
    ForEach-Object {
        Write-Host "  kill leftover PID $($_.ProcessId)"
        Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue
    }
