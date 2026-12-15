"""
Per-user portable installer for the Mu fork bundle.

Built with PyInstaller as MuSetup.exe with MuFork.zip embedded as
data. On run it:

* installs the bundle to %LOCALAPPDATA%\\MuFork (per-user: no admin
  rights, nothing under Program Files, fully removable by deleting
  the folder),
* creates Desktop and Start Menu shortcuts to the installed Mu.exe,
* launches Mu.

If the same bundle version is already installed, extraction is
skipped and Mu is launched directly.
"""
import os
import subprocess
import sys
import zipfile

BUNDLE_VERSION = "fork-build-2"
MARKER_NAME = ".mu-setup-version"


def target_dir():
    """Per-user install directory (no admin rights required)."""
    local = os.environ.get("LOCALAPPDATA")
    if local:
        return os.path.join(local, "MuFork")
    return os.path.join(os.path.expanduser("~"), "AppData", "Local", "MuFork")


def already_installed(target):
    """True if this bundle version is already extracted at target."""
    marker = os.path.join(target, MARKER_NAME)
    exe = os.path.join(target, "Mu.exe")
    if not (os.path.isfile(marker) and os.path.isfile(exe)):
        return False
    try:
        with open(marker, encoding="utf-8") as f:
            return f.read().strip() == BUNDLE_VERSION
    except OSError:
        return False


def install_bundle(zip_path, target):
    """Extract the bundle zip's MuFork/ tree to target; write marker."""
    parent = os.path.dirname(target)
    os.makedirs(parent, exist_ok=True)
    print("Extracting Mu (about 150 MB) to %s ..." % target, flush=True)
    with zipfile.ZipFile(zip_path) as zf:
        zf.extractall(parent)
    with open(os.path.join(target, MARKER_NAME), "w", encoding="utf-8") as f:
        f.write(BUNDLE_VERSION + "\n")
    print("Extraction complete.", flush=True)


def create_shortcuts(target):
    """Create Desktop + Start Menu shortcuts (best effort, per-user)."""
    exe = os.path.join(target, "Mu.exe")
    home = os.path.expanduser("~")
    locations = [
        os.path.join(home, "Desktop", "Mu.lnk"),
        os.path.join(
            home,
            "AppData",
            "Roaming",
            "Microsoft",
            "Windows",
            "Start Menu",
            "Programs",
            "Mu.lnk",
        ),
    ]
    try:
        from win32com.client import Dispatch

        shell = Dispatch("WScript.Shell")
        for lnk in locations:
            os.makedirs(os.path.dirname(lnk), exist_ok=True)
            shortcut = shell.CreateShortCut(lnk)
            shortcut.TargetPath = exe
            shortcut.WorkingDirectory = target
            shortcut.IconLocation = exe + ",0"
            shortcut.Description = "Mu fork (Python + Pygame Zero)"
            shortcut.save()
        print("Shortcuts created.", flush=True)
    except Exception as exc:  # shortcuts are a nicety, never fatal
        print("Warning: could not create shortcuts (%s)" % exc, flush=True)


def launch_mu(target):
    """Launch the installed Mu.exe."""
    exe = os.path.join(target, "Mu.exe")
    print("Launching Mu...", flush=True)
    subprocess.Popen([exe], cwd=target)


def _embedded_zip():
    if getattr(sys, "frozen", False):
        return os.path.join(sys._MEIPASS, "MuFork.zip")
    return os.environ.get(
        "MU_SETUP_ZIP",
        os.path.join(os.path.dirname(os.path.abspath(__file__)), "MuFork.zip"),
    )


def main():
    target = target_dir()
    if already_installed(target):
        print("Mu %s is already installed at %s" % (BUNDLE_VERSION, target),
              flush=True)
    else:
        install_bundle(_embedded_zip(), target)
        create_shortcuts(target)
    launch_mu(target)


if __name__ == "__main__":
    main()
