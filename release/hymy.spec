from importlib.metadata import distribution
import os
from pathlib import Path
import plistlib
import sysconfig

from PyInstaller.utils.hooks import collect_dynamic_libs

from model import FILES

project = Path(SPECPATH).parent
staging = Path(os.environ["HYMY_RELEASE_BUILD"])
licenses = staging / "licenses"
models = project / "models" / "zipformer-zh-en"
plist = plistlib.loads((project / "native" / "Info.plist").read_bytes())

datas = [(str(licenses), "Licenses")]
datas += [
    (str(models / name), str(Path("models/zipformer-zh-en", name).parent))
    for name in FILES
]
datas += [
    (str(Path(sysconfig.get_path("stdlib")) / "LICENSE.txt"), "Licenses/Python"),
    (str(project / "release" / "Model-notice.txt"), "Licenses/Zipformer"),
]
for name in ("numpy", "packaging", "pyobjc-framework-Cocoa", "sherpa-onnx", "pyinstaller"):
    package = distribution(name)
    for path in package.files or ():
        if "licenses" in path.parts and path.parts[0].endswith(".dist-info"):
            location = path.parts.index("licenses")
            dest = Path("Licenses", name, *path.parts[location + 1 : -1])
            datas.append((str(package.locate_file(path)), str(dest)))

apache = distribution("sherpa-onnx")
datas.append((str(apache.locate_file(next(
    path for path in apache.files if path.name == "LICENSE" and "licenses" in path.parts
))), "Licenses/Zipformer"))

analysis = Analysis(
    [str(project / "hymy.py")],
    pathex=[str(project)],
    binaries=[(str(staging / "hymy-audio"), ".")] + collect_dynamic_libs("sherpa_onnx"),
    datas=datas,
)
pyz = PYZ(analysis.pure)
executable = EXE(
    pyz,
    analysis.scripts,
    [],
    exclude_binaries=True,
    name="hymy",
    console=False,
    target_arch=os.environ["HYMY_RELEASE_ARCH"],
)
collected = COLLECT(executable, analysis.binaries, analysis.datas, name="hymy")
release = BUNDLE(
    collected,
    name="hymy.app",
    bundle_identifier=plist["CFBundleIdentifier"],
    info_plist={key: plist[key] for key in (
        "CFBundleDisplayName", "CFBundleShortVersionString", "CFBundleVersion",
        "LSMinimumSystemVersion", "NSAudioCaptureUsageDescription",
    )},
)
