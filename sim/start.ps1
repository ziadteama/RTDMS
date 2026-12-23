<#
.SYNOPSIS
  Starts the whole sim: the CARLA server, the webcam Pi (or the fake Pi) and the driving window.

.EXAMPLE
  .\sim\start.ps1                          # Epic quality, full screen, clear afternoon, 40 cars, webcam
  .\sim\start.ps1 -Weather ClearSunset     # also: HardRainNight, WetCloudyNoon, ClearNight ...
  .\sim\start.ps1 -Quality Low -Windowed   # lighter, for a hot laptop
  .\sim\start.ps1 -FakePi                  # no webcam: F-keys play the driver
  .\sim\start.ps1 -Pi 100.113.107.122      # the real Pi: its camera watches you, crashes reach the phone
  .\sim\start.ps1 -Pi 100.113.107.122 -Phone   # also show the phone (Sahi app) in the window, over USB
  .\sim\start.ps1 -FakePi -PhoneDemo           # the Sahi app with no phone; it never sends an SOS
  .\sim\start.ps1 -Stop                    # close everything
#>
param(
    [ValidateSet('Low', 'Epic')][string]$Quality = 'Epic',
    [int]$Traffic = 40,
    [string]$Weather = 'ClearAfternoon',
    [switch]$Windowed,
    [switch]$FakePi,
    [string]$Pi,
    [switch]$Phone,
    [switch]$PhoneDemo,
    [switch]$Stop
)

$ErrorActionPreference = 'Stop'
$repo = Split-Path $PSScriptRoot -Parent
$carla = 'D:\CARLA\CARLA_0.9.16\CarlaUE4.exe'
$simPy = 'D:\CARLA\venv\Scripts\python.exe'
$facePy = 'D:\CARLA\face-venv\Scripts\python.exe'

function Stop-Sim {
    # Close the driving window like Esc first: it renders any crash's road clips from the
    # recording before it exits (needs CARLA still up), so it is not killed straight away.
    $win = Get-Process python -ErrorAction SilentlyContinue | Where-Object MainWindowTitle -eq 'RTDMS driving sim'
    if ($win) {
        $win | ForEach-Object { $null = $_.CloseMainWindow() }
        'closing the driving window (saving dash cam clips if there was a crash)...'
        $win | Wait-Process -Timeout 180 -ErrorAction SilentlyContinue
    }
    Get-CimInstance Win32_Process -Filter "Name='python.exe'" |
        Where-Object { $_.CommandLine -match 'rtdms_sim\.(app|webcam_pi)' } |
        ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
    Get-Process | Where-Object { $_.ProcessName -match '^CarlaUE4' } |
        Stop-Process -Force -ErrorAction SilentlyContinue
}

if ($Stop) { Stop-Sim; 'stopped'; return }
Stop-Sim  # one session at a time: the ports and the CARLA world are shared
Start-Sleep 2

# The CARLA server only spectates, so it renders off screen: the GPU goes to the driving view.
Start-Process $carla -ArgumentList '-RenderOffScreen', '-prefernvidia', "-quality-level=$Quality"
"CARLA starting ($Quality)..."

$simArgs = @('-m', 'rtdms_sim.app', '--traffic', "$Traffic")
if ($Pi) {
    $simArgs += '--pi', $Pi
    "real Pi at $Pi"
} elseif ($FakePi) {
    $simArgs += '--fake-pi'
} else {
    New-Item -ItemType Directory -Force "$repo\sim\sessions" | Out-Null
    $log = "$repo\sim\sessions\webcam_$(Get-Date -Format yyyyMMdd_HHmmss).csv"
    Start-Process $facePy -ArgumentList '-m', 'rtdms_sim.webcam_pi', '--log', $log -WorkingDirectory $repo
    $simArgs += '--pi', '127.0.0.1', '--driver-keys'
    "webcam Pi starting (log $log)"
}
if ($PhoneDemo) {
    # Current app code each time (about 2 s, longer the first time); a failed build keeps the last one.
    # The Headlights redesign lives in its own worktree until pull request 103 is merged into app/.
    $app = "$(Split-Path $repo -Parent)\RTDMS-headlights\app"
    if (-not (Test-Path $app)) { $app = "$repo\app" }
    node "$repo\sim\src\rtdms_sim\phone_demo.mjs" --build $app | Out-Null
    if ($LASTEXITCODE) { Write-Warning 'the Sahi web build failed: showing the last one, if there is one' }
    $simArgs += '--phone', 'demo'
} elseif ($Phone) { $simArgs += '--phone' }
if ($Weather) { $simArgs += '--weather', $Weather }
if ($Windowed) { $simArgs += '--res', '1600x900' } else { $simArgs += '--fullscreen' }

for ($i = 0; $i -lt 90; $i++) {  # wait for the server's RPC port
    if (Test-NetConnection 127.0.0.1 -Port 2000 -InformationLevel Quiet -WarningAction SilentlyContinue) { break }
    Start-Sleep 2
}
Start-Sleep 10  # the port opens before the world is ready
Start-Process $simPy -ArgumentList $simArgs -WorkingDirectory "$repo\sim"
"driving window starting: $($simArgs -join ' ')"
