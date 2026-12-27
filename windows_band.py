"""Windows adapter preference. Never accepts a command or adapter name from a router."""
import base64
import json
import os
from pathlib import Path
import subprocess
import sys

CHOICES = ("Automatic", "Prefer 2.4 GHz", "Prefer 5 GHz")
QUERY = r"""
$ErrorActionPreference='Stop'
[Console]::OutputEncoding=[Text.Encoding]::UTF8
$items=@(Get-NetAdapterAdvancedProperty -Name '*' -RegistryKeyword RoamingPreferredBandType -ErrorAction SilentlyContinue)
if ($items.Count -ne 1) {exit 2}
$p=$items[0]
if (($p.ValidRegistryValues -join ',') -ne '0,1,2' -or
    $p.ValidDisplayValues[1] -notmatch '2[.,]4\s*GHz' -or
    $p.ValidDisplayValues[2] -notmatch '5\s*GHz') {exit 3}
$adapter=Get-NetAdapter -InterfaceDescription ([WildcardPattern]::Escape($p.InterfaceDescription))
"""
READ = QUERY + """
@{id=$adapter.ifIndex;name=$p.InterfaceDescription;value=$p.RegistryValue[0]} | ConvertTo-Json -Compress
"""


def execute(script):
    exe = Path(os.environ["SystemRoot"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"
    try:
        result = subprocess.run(
            [str(exe), "-NoProfile", "-NonInteractive", "-Command", script],
            capture_output=True, timeout=75, creationflags=subprocess.CREATE_NO_WINDOW,
        )
    except (OSError, subprocess.TimeoutExpired):
        raise RuntimeError("Windows could not confirm the preference. Read it again.") from None
    if result.returncode:
        raise RuntimeError("Check Windows approval and adapter support. This feature requires one compatible Wi-Fi adapter.")
    return result.stdout.decode("utf-8-sig").strip()


def read():
    reply = json.loads(execute(READ))
    if str(reply["value"]) not in ("0", "1", "2") or type(reply["id"]) is not int:
        raise ValueError("Unrecognized Windows adapter preference.")
    return reply["id"], reply["name"], int(reply["value"])


def apply(previous, selection):
    index, _, old = previous
    target = CHOICES.index(selection)
    if type(index) is not int or type(old) is not int or old not in range(3):
        raise ValueError("Read the adapter settings again.")
    if old == target:
        return read()
    # Only validated integers enter the elevated command. Confirm identity and state again.
    script = QUERY + f"""
if ($adapter.ifIndex -ne {index} -or $p.RegistryValue[0] -ne '{old}') {{exit 4}}
Set-NetAdapterAdvancedProperty -Name ([WildcardPattern]::Escape($adapter.Name)) -RegistryKeyword RoamingPreferredBandType -RegistryValue '{target}'
"""
    encoded = base64.b64encode(script.encode("utf-16le")).decode("ascii")
    execute("$ErrorActionPreference='Stop'; $proc=Start-Process -FilePath "
            "([IO.Path]::Combine($PSHOME,'powershell.exe')) -Verb RunAs -WindowStyle Hidden "
            f"-ArgumentList '-NoProfile -NonInteractive -EncodedCommand {encoded}' -Wait -PassThru; exit $proc.ExitCode")
    current = read()
    if current[1:] != (previous[1], target):
        raise RuntimeError("Could not verify the new adapter preference. Read it again.")
    return current


def render(app, parent):
    if sys.platform != "win32" or not hasattr(app.ui, "ttk"):
        return
    ui = app.ui
    box = ui.panel(parent)
    ui.label(box, "Wi-Fi band for this Windows PC", 12, bold=True)
    ui.label(box, "Applies to all Wi-Fi networks on this adapter. Windows may use the other band if necessary. Ethernet and other devices are unaffected.", 10, wraplength=540, justify="left")
    area = ui.panel(box)

    def display(state):
        ui.clear(area)
        ui.label(area, state[1], 10)
        choice = ui.field(area, "Preferred band", CHOICES[state[2]], CHOICES)

        def change():
            selected = choice.get()
            if app.busy or selected == CHOICES[state[2]]:
                return
            if ui.messagebox.askokcancel("Change Windows Wi-Fi preference?",
                    f"{state[1]}\n{CHOICES[state[2]]} → {selected}\n\nWindows may ask for administrator approval and restart Wi-Fi. This affects every Wi-Fi network on this PC.",
                    default="cancel"):
                app.run(lambda: apply(state, selected), display, "Updating and verifying Windows Wi-Fi…")
        ui.button(ui.panel(area), "Apply to this PC", change)

    ui.button(ui.panel(box), "Read Windows band preference", lambda: app.run(read, display, "Checking Wi-Fi adapter…"), False)
