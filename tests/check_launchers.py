"""The `casino` and `blackjack` shell aliases: bin/casino and bin/blackjack run the games from any folder (nothing
there named casino or blackjack can be picked up instead, and the folder you're in stays yours), and
bin/install-aliases writes the aliases into a shell startup file in one marked block -- added once, updated in
place, backed up first, written through a symlink, nothing else in the file touched. On macOS, bin/build-app
builds the Mac app (in a throwaway folder, never registered with Launchpad): its Info.plist, version and notice,
the launcher and the command it has Terminal open, the icon in all ten sizes, a rebuild replacing only its own
app, and pictures it refuses or warns about. (The games themselves, run through the launchers in a terminal, are
in check_ui.py.)"""
import os
import runpy
import shlex
import shutil
import stat
import subprocess
import sys
import tempfile
from pathlib import Path

from _support import *  # noqa: F401,F403
import _support as S

check = S.Checker()
BIN = S.REPO / "bin"
installer = runpy.run_path(str(BIN / "install-aliases"), run_name="install_aliases")
install, alias_block, BEGIN = installer["install"], installer["alias_block"], installer["BEGIN"]

# =============================================================== A. the launchers, from somewhere else
elsewhere = Path(tempfile.mkdtemp(prefix="csbj-elsewhere-"))
(elsewhere / "casino").mkdir()
(elsewhere / "casino" / "__init__.py").write_text('raise SystemExit("the decoy casino package was imported")\n')
(elsewhere / "blackjack.py").write_text('raise SystemExit("the decoy blackjack module was imported")\n')
for name, usage in (("casino", "usage: casino [-h]"), ("blackjack", "usage: blackjack [-h] [--db FILE]")):
    res = subprocess.run([sys.executable, str(BIN / name), "--help"], cwd=elsewhere, capture_output=True, text=True)
    check(res.returncode == 0 and res.stdout.startswith(usage) and "decoy" not in res.stdout + res.stderr,
          f"bin/{name} runs from another folder -- and a '{name}' sitting in that folder isn't picked up instead")
check(all(os.access(BIN / n, os.X_OK) for n in ("casino", "blackjack", "install-aliases")), "the launchers and the installer are executable")

# =============================================================== B. the installer
rc = elsewhere / "zshrc"
mine = '# my own settings\nalias ll="ls -l"\nexport EDITOR=vim\n'
rc.write_text(mine)
os.chmod(rc, 0o600)
msg = install(rc)
text = rc.read_text()
backups = list(elsewhere.glob("zshrc.bak-*"))
check(text.startswith(mine) and text.count(BEGIN) == 1 and text.endswith(alias_block()), "the alias block is added after what was there, which is untouched")
check(f"alias casino='python3 {BIN / 'casino'}'" in text and f"alias blackjack='python3 {BIN / 'blackjack'}'" in text,
      "...with `casino` and `blackjack` running this repository's launchers")
check(len(backups) == 1 and backups[0].read_text() == mine and "backup" in msg, f"the file is backed up first: {msg}")
check(stat.S_IMODE(rc.stat().st_mode) == 0o600, "...and keeps its permissions")
msg = install(rc)
check(rc.read_text() == text and len(list(elsewhere.glob("zshrc.bak-*"))) == 1 and "nothing to change" in msg,
      "running it again changes nothing (and makes no new backup)")
moved = Path("/Volumes/Somewhere Else/Baddies-Casino")
install(rc, repo=moved)
text = rc.read_text()
alias_line = next(line for line in text.splitlines() if line.startswith("alias casino="))
words = shlex.split(shlex.split(alias_line)[1].split("=", 1)[1])          # what the shell runs for `casino`
check(text.count(BEGIN) == 1 and text.startswith(mine) and words == ["python3", str(moved / "bin" / "casino")],
      f"after the repository moves, the block is updated in place -- not added twice -- quoting a path with spaces: {words}")
with open(rc, "a") as fh:
    fh.write('alias blackjack="echo something else"\n')
check("note:" in install(rc) and "`blackjack`" in install(rc, repo=moved), "a `blackjack` defined elsewhere in the file is pointed out")

dotfiles = elsewhere / "dotfiles"
dotfiles.mkdir()
(dotfiles / "zshrc").write_text(mine)
link = elsewhere / "linked-zshrc"
link.symlink_to(dotfiles / "zshrc")
install(link)
check(link.is_symlink() and BEGIN in (dotfiles / "zshrc").read_text(), "a symlinked startup file is written through, and stays a symlink")
fresh = elsewhere / "brand-new-zshrc"
install(fresh)
check(fresh.read_text() == alias_block() and not list(elsewhere.glob("brand-new-zshrc.bak-*")), "a startup file that doesn't exist yet is created, with nothing to back up")

# =============================================================== C. the aliases themselves, in zsh
zsh = shutil.which("zsh")
if zsh:
    res = subprocess.run([zsh, "-f", "-c", f"source {fresh}; cd /; eval 'casino --help'; eval 'blackjack --help'"],
                         capture_output=True, text=True)
    check(res.returncode == 0 and "usage: casino" in res.stdout and "usage: blackjack" in res.stdout,
          "in zsh, the aliases run both games from any folder")
else:
    check(True, "(no zsh on this machine -- the aliases weren't run)")

# =============================================================== D. the Mac app (bin/build-app)
import plistlib  # noqa: E402

builder = runpy.run_path(str(BIN / "build-app"), run_name="build_app")
build, BuildError, built_here = builder["build"], builder["BuildError"], builder["built_here"]
check(os.access(BIN / "build-app", os.X_OK), "the app builder is executable")
res = subprocess.run([sys.executable, str(BIN / "casino"), "--help"], capture_output=True, text=True)
check(res.returncode == 0 and "--app" not in res.stdout, "the app's --app flag stays out of `casino --help`")

if sys.platform == "darwin" and shutil.which("sips") and shutil.which("iconutil"):
    apps = elsewhere / "Apps"
    app, notes = build(apps, register=False)
    contents = app / "Contents"
    with open(contents / "Info.plist", "rb") as fh:
        info = plistlib.load(fh)
    check(app.name == "Baddie's Casino.app" and info["CFBundleName"] == "Baddie's Casino" and info["CFBundlePackageType"] == "APPL",
          f"the app is built as {app.name}")
    check(info["CFBundleShortVersionString"] == S.importlib.import_module("blackjack").__version__,
          "...carrying the casino's version")
    check(info["NSHumanReadableCopyright"] == S.importlib.import_module("casino.floor").NOTICE,
          "...and the floor's intellectual-property notice as its copyright")
    executable = contents / "MacOS" / info["CFBundleExecutable"]
    command = contents / "Resources" / "casino.command"
    check(os.access(executable, os.X_OK) and os.access(command, os.X_OK), "its launcher and the command it opens are executable")
    check("open -b com.apple.Terminal" in executable.read_text() and "casino.command" in executable.read_text(),
          "the app opens the command in Terminal")
    run_line = next(line for line in command.read_text().splitlines() if "bin/casino" in line)
    check(shlex.split(run_line)[:3] == ["python3", str(BIN / "casino"), "--app"] and run_line.endswith("&& exit"),
          f"...which runs this repository's casino with --app, leaving the window open only after an error: {run_line}")
    sizes = subprocess.run(["iconutil", "-c", "iconset", str(contents / "Resources" / "AppIcon.icns"), "-o", str(elsewhere / "check.iconset")],
                           capture_output=True)
    pngs = sorted(p.name for p in (elsewhere / "check.iconset").glob("*.png")) if sizes.returncode == 0 else []
    check(info["CFBundleIconFile"] == "AppIcon" and "icon_512x512@2x.png" in pngs and "icon_16x16.png" in pngs and len(pngs) == 10,
          f"the icon is made in all ten sizes, 16 up to 1024: {len(pngs)} found")
    check(not notes, f"the placeholder icon raises no notes: {notes}")

    executable.write_text("# an older build\n")
    app2, _ = build(apps, register=False)
    check(app2 == app and "open -b com.apple.Terminal" in executable.read_text() and [p.name for p in apps.iterdir()] == [app.name],
          "building again replaces the app it built before, and leaves nothing else behind")

    moved = Path("/Volumes/Somewhere Else/Baddies-Casino")
    run_line = next(line for line in builder["command_script"](moved).splitlines() if "bin/casino" in line)
    check(shlex.split(run_line)[:3] == ["python3", str(moved / "bin" / "casino"), "--app"],
          f"a repository whose path has spaces is quoted in the command: {run_line}")

    stranger = elsewhere / "Stranger" / "Baddie's Casino.app" / "Contents"
    stranger.mkdir(parents=True)
    with open(stranger / "Info.plist", "wb") as fh:
        plistlib.dump({"CFBundleIdentifier": "com.example.something-else"}, fh)
    try:
        build(stranger.parent.parent, register=False)
        refused = False
    except BuildError as exc:
        refused = "didn't build it" in str(exc)
    check(refused and not built_here(stranger.parent) and (stranger / "Info.plist").exists(),
          "an app of the same name that this didn't build is never replaced")

    wide = elsewhere / "wide.png"
    subprocess.run(["sips", "-z", "512", "1024", str(S.REPO / "assets" / "app-icon.png"), "--out", str(wide)], capture_output=True)
    try:
        build(elsewhere / "Wide", icon=wide, register=False)
        refused = ""
    except BuildError as exc:
        refused = str(exc)
    check("square" in refused and not (elsewhere / "Wide" / "Baddie's Casino.app").exists(), f"an icon that isn't square is refused: {refused}")
    small = elsewhere / "small.png"
    subprocess.run(["sips", "-z", "256", "256", str(S.REPO / "assets" / "app-icon.png"), "--out", str(small)], capture_output=True)
    _, notes = build(elsewhere / "Small", icon=small, register=False)
    check(any("256 x 256" in n for n in notes), f"a small icon is built, with a note that it may look soft: {notes}")
    try:
        build(elsewhere / "Missing", icon=elsewhere / "no-such-icon.png", register=False)
        refused = ""
    except BuildError as exc:
        refused = str(exc)
    check("no icon" in refused, f"a missing icon is reported plainly: {refused}")
else:
    check(True, "(not macOS, or no sips/iconutil -- the app wasn't built)")

check.finish("check_launchers")
