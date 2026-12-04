import json
import os
import subprocess
from pathlib import Path


def command(mode, **parameters):
    powershell = Path(os.environ["SystemRoot"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"
    script = Path(__file__).with_name("windows.ps1")
    command = [
        str(powershell), "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
        "-File", str(script), "-Mode", mode,
    ]
    for parameter, value in parameters.items():
        command.extend((f"-{parameter}", str(value)))
    return command


def windows_command(mode, **parameters):
    try:
        result = subprocess.run(
            command(mode, **parameters), capture_output=True, encoding="utf-8", errors="replace", timeout=30,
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


def inspect_image(path):
    return windows_command("inspect", ImagePath=path)


def watch(window):
    return subprocess.Popen(
        command("watch", Handle=window["handle"], ProcessId=window["process_id"]),
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, encoding="utf-8", errors="replace",
        creationflags=subprocess.CREATE_NO_WINDOW,
    )
