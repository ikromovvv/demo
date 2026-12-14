"""Start the agent when the user signs in (spec §4.2: auto-start). Per-user, no administrator rights, easy to undo.

Windows: a value in HKCU\\Software\\Microsoft\\Windows\\CurrentVersion\\Run (pythonw.exe, so no console window).
Linux:   ~/.config/autostart/demolens-agent.desktop.     macOS: ~/Library/LaunchAgents/com.demolens.agent.plist.
Nothing is installed unless the user runs `agent.py --install-autostart`; `--uninstall-autostart` removes exactly that entry."""
from __future__ import annotations

import sys
from pathlib import Path

NAME = "DemoLensAgent"
RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"


def command(script: Path, python: str | None = None, extra: tuple[str, ...] = ()) -> list[str]:
    if getattr(sys, "frozen", False):  # packaged build: the program is the exe; start the windowless twin when it is installed beside it
        exe = Path(sys.executable)
        bg = exe.with_name(exe.stem + "Bg" + exe.suffix)
        return [str(bg if bg.exists() else exe), *extra]
    py = Path(python or sys.executable)
    if sys.platform == "win32" and py.name.lower() == "python.exe" and (py.with_name("pythonw.exe")).exists():
        py = py.with_name("pythonw.exe")  # windowless
    return [str(py), str(script), *extra]


def _quote(parts: list[str]) -> str:
    return " ".join(f'"{p}"' for p in parts)


def linux_path(home: Path) -> Path:
    return home / ".config" / "autostart" / "demolens-agent.desktop"


def mac_path(home: Path) -> Path:
    return home / "Library" / "LaunchAgents" / "com.demolens.agent.plist"


def install(script: Path, *, platform: str = sys.platform, home: Path | None = None, winreg=None, python: str | None = None, extra: tuple[str, ...] = ()) -> str:
    cmd = command(script, python, extra)
    home = home or Path.home()
    if platform == "win32":
        winreg = winreg or __import__("winreg")
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as k:
            winreg.SetValueEx(k, NAME, 0, winreg.REG_SZ, _quote(cmd))
        return f"registry Run entry '{NAME}'"
    if platform.startswith("linux"):
        p = linux_path(home)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(f"[Desktop Entry]\nType=Application\nName=DemoLens agent\nExec={_quote(cmd)}\nX-GNOME-Autostart-enabled=true\n")
        return str(p)
    if platform == "darwin":
        p = mac_path(home)
        p.parent.mkdir(parents=True, exist_ok=True)
        args = "".join(f"<string>{a}</string>" for a in cmd)
        p.write_text('<?xml version="1.0" encoding="UTF-8"?><plist version="1.0"><dict><key>Label</key><string>com.demolens.agent</string>'
                     f"<key>ProgramArguments</key><array>{args}</array><key>RunAtLoad</key><true/></dict></plist>")
        return str(p)
    raise SystemExit(f"auto-start is not supported on {platform}")


def uninstall(*, platform: str = sys.platform, home: Path | None = None, winreg=None) -> bool:
    home = home or Path.home()
    if platform == "win32":
        winreg = winreg or __import__("winreg")
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as k:
                winreg.DeleteValue(k, NAME)
            return True
        except FileNotFoundError:
            return False
    p = linux_path(home) if platform.startswith("linux") else mac_path(home) if platform == "darwin" else None
    if p and p.exists():
        p.unlink()
        return True
    return False


def installed(*, platform: str = sys.platform, home: Path | None = None, winreg=None) -> bool:
    home = home or Path.home()
    if platform == "win32":
        winreg = winreg or __import__("winreg")
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as k:
                winreg.QueryValueEx(k, NAME)
            return True
        except FileNotFoundError:
            return False
    p = linux_path(home) if platform.startswith("linux") else mac_path(home) if platform == "darwin" else None
    return bool(p and p.exists())
