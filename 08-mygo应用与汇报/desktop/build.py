"""Build a universal macOS disk image and a self-contained Windows x64 app on macOS."""
import argparse
import os
from pathlib import Path
import plistlib
import shutil
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent
CLT = Path("/Library/Developer/CommandLineTools/usr/bin")
SDK = CLT.parent.parent / "SDKs/MacOSX.sdk"


def run(*args, **kwargs):
    subprocess.run([str(a) for a in args], check=True, **kwargs)


def build(tmp, output, go):
    output.mkdir(parents=True, exist_ok=True)
    src = tmp / "src"
    src.mkdir()
    shutil.copy(HERE / "main.go", src)
    (src / "web").mkdir()
    for name in (HERE.parent / "app-web-files.txt").read_text().splitlines():
        shutil.copy2(HERE.parent / "web" / name, src / "web" / name)
    index = src / "web/index.html"
    heartbeat = '<script>setInterval(()=>fetch("/_mygo_alive").catch(()=>{}),60000)</script>'
    index.write_text(index.read_text().replace("</body>", heartbeat + "</body>"))
    volume = tmp / "volume"
    app = volume / "mygo.app"
    mac = app / "Contents/MacOS"
    mac.mkdir(parents=True)
    resources = app / "Contents/Resources"
    resources.mkdir()
    shutil.copy(HERE / "verify-macos.js", resources)
    info = dict(CFBundleName="mygo", CFBundleDisplayName="mygo", CFBundleExecutable="mygo",
                CFBundleIdentifier="io.github.ylris.mygo.apple", CFBundlePackageType="APPL",
                CFBundleShortVersionString="1.4.1", CFBundleVersion="10",
                LSMinimumSystemVersion="14.0", NSHighResolutionCapable=True,
                NSAppTransportSecurity={"NSAllowsLocalNetworking":True})
    (app / "Contents/Info.plist").write_bytes(plistlib.dumps(info))
    for system, arch, target in (("darwin","amd64",tmp/"engine-amd64"),
                                 ("darwin","arm64",tmp/"engine-arm64"),
                                 ("windows","amd64",output/"mygo.exe")):
        flags = "-s -w" + (" -H=windowsgui" if system == "windows" else "")
        run(go, "build", "-trimpath", "-buildvcs=false", "-ldflags", flags, "-o", target, "main.go",
            cwd=src, env=dict(os.environ, GOOS=system, GOARCH=arch, CGO_ENABLED="0", GO111MODULE="off"))
    run(CLT/"lipo", "-create", tmp/"engine-amd64", tmp/"engine-arm64", "-output", mac/"engine")
    run(CLT/"clang", "-O2", "-fobjc-arc", "-mmacosx-version-min=14.0", "-arch","arm64",
        "-arch","x86_64","-isysroot",SDK,"-framework","Cocoa","-framework","WebKit",
        HERE/"main.m","-o",mac/"mygo")
    run("codesign","--force","--sign","-",mac/"engine")
    run("codesign","--force","--sign","-",app)
    run("codesign","--verify","--strict","--deep",app)
    (volume/"Applications").symlink_to("/Applications",target_is_directory=True)
    run("hdiutil","create","-ov","-quiet","-volname","mygo","-srcfolder",volume,
        "-format","UDZO",output/"mygo.dmg")


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--go", default=shutil.which("go"))
    parser.add_argument("--out",type=Path, default=Path.home()/"Desktop")
    args=parser.parse_args()
    if not args.go:
        parser.error("Install Go or pass --go /path/to/go")
    with tempfile.TemporaryDirectory(prefix="mygo-build-") as folder:
        build(Path(folder),args.out.resolve(),args.go)
