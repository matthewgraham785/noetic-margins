# Build from the repository root. SPECPATH is PyInstaller's spec directory.
from pathlib import Path

root = Path(SPECPATH).parent
assets = root / "assets"
data = [(str(assets), "assets"), (str(root / "THIRD_PARTY_NOTICES.md"), ".")]

a = Analysis([str(root / "main.py")], datas=data)

# PyInstaller's GUI hook also collects Qt's optional input-context plugin.
# These additional Qt libraries were reachable only through that plugin.
unused = {
    "qtvirtualkeyboardplugin.dll", "qt6virtualkeyboard.dll",
    "qt6quick.dll", "qt6qml.dll", "qt6qmlmeta.dll", "qt6qmlmodels.dll",
    "qt6qmlworkerscript.dll", "qt6opengl.dll", "opengl32sw.dll",
}
# Use Windows 10/11's UCRT and the separately installed Microsoft x64 runtime.
def system_runtime(name):
    return Path(name).name.lower().startswith(
        ("api-ms-win-", "vcruntime", "msvcp", "ucrtbase.")
    )

a.binaries = [entry for entry in a.binaries
              if Path(entry[0]).name.lower() not in unused and not system_runtime(entry[0])]
for name, _, _ in a.binaries + a.datas:
    if "virtualkeyboard" in name.lower() or system_runtime(name):
        raise SystemExit(f"Unexpected component: {name}")

pyz = PYZ(a.pure)
exe = EXE(
    pyz, a.scripts, [], exclude_binaries=True, name="Noetic Margins",
    console=False, upx=False, icon=str(assets / "icons/noetic-margins.ico"),
    version=str(root / "packaging/windows-version.txt"),
)
coll = COLLECT(exe, a.binaries, a.datas, name="Noetic Margins", upx=False)
