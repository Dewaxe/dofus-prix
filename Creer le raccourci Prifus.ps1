$ErrorActionPreference = 'Stop'

$launcher = Get-Command pyw.exe, pythonw.exe -CommandType Application -ErrorAction SilentlyContinue |
    Select-Object -First 1
if (-not $launcher) {
    throw 'Installez Python 3.10 ou plus recent avec Tcl/Tk.'
}

$desktop = [Environment]::GetFolderPath('DesktopDirectory')
$linkPath = Join-Path $desktop 'Prifus.lnk'
$shell = New-Object -ComObject WScript.Shell
$shortcut = $shell.CreateShortcut($linkPath)
$shortcut.TargetPath = $launcher.Source
$shortcut.Arguments = '-m prifus'
$shortcut.WorkingDirectory = $PSScriptRoot
$shortcut.Description = 'Prifus'
$shortcut.IconLocation = "$(Join-Path $PSScriptRoot 'prifus\assets\icons\prifus.ico'),0"
$shortcut.Save()
Write-Output $linkPath
