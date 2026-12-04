import json
import os
import subprocess
from pathlib import Path


def windows_command(mode, **parameters):
    powershell = Path(os.environ["SystemRoot"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"
    script = Path(__file__).with_name("windows.ps1")
    command = [
        str(powershell), "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
        "-File", str(script), "-Mode", mode,
    ]
    for parameter, value in parameters.items():
        command.extend((f"-{parameter}", str(value)))
    try:
        result = subprocess.run(
            command, capture_output=True, encoding="utf-8", errors="replace", timeout=30,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
    except subprocess.TimeoutExpired as error:
        raise RuntimeError("La lecture Windows a dépassé le délai de 30 secondes.") from error
    if result.returncode:
        message = result.stderr.splitlines()
        raise RuntimeError(message[0].strip() if message else "La lecture Windows a échoué.")
    return json.loads(result.stdout) if result.stdout.strip() else None


def game_windows():
    return windows_command("list")


def capture(window, path):
    windows_command("capture", Handle=window["handle"], ProcessId=window["process_id"], ImagePath=path)


def recognize(path, regions):
    regions_path = path.with_name("regions.json")
    regions_path.write_text(json.dumps(regions), encoding="utf-8")
    return windows_command("ocr", ImagePath=path, RegionsPath=regions_path)
