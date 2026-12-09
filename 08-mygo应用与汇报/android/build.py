"""Build mygo with Android SDK 35, a JDK, and Python 3."""
from hashlib import sha256
import os
from pathlib import Path
import secrets
import shutil
import subprocess
import sys
import tempfile
from zipfile import ZIP_STORED, ZipFile

ROOT = Path(__file__).resolve().parent
WEB = Path(os.getenv("MYGO_WEB", ROOT.parent / "web")).resolve()
SDK = Path(os.getenv("ANDROID_HOME", Path.home() / "Library/Android/sdk"))
TOOLS = Path(os.getenv("MYGO_BUILD_TOOLS", SDK / "build-tools/35.0.0"))
API = Path(os.getenv("MYGO_ANDROID_JAR", SDK / "platforms/android-35/android.jar"))
OUT = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else Path.home() / "Desktop/mygo.apk"
KEY_DIR = Path(os.getenv("MYGO_SIGNING_DIR", Path.home() / ".config/mygo-android"))
KEY = KEY_DIR / "mygo.p12"
PASSWORD = KEY_DIR / "password"


def run(*args):
    subprocess.run(list(map(str, args)), check=True)


def signing_key():
    KEY_DIR.mkdir(parents=True, exist_ok=True, mode=0o700)
    if not PASSWORD.exists() and not KEY.exists():
        with os.fdopen(os.open(PASSWORD, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as output:
            output.write(secrets.token_urlsafe(32) + "\n")
    if not KEY.exists():
        run("keytool", "-genkeypair", "-keystore", KEY, "-storetype", "PKCS12", "-storepass:file", PASSWORD,
            "-alias", "mygo", "-keyalg", "RSA", "-keysize", "3072", "-validity", "10000",
            "-dname", "CN=mygo classroom release")
        KEY.chmod(0o600)


def build():
    assets = {}
    manifest = ROOT.parent / "app-web-files.txt"
    for line in manifest.read_text(encoding="utf-8").splitlines():
        name = line.strip()
        if not name or name.startswith("#"):
            continue
        relative = Path(name)
        if relative.is_absolute() or ".." in relative.parts or name != relative.as_posix() or name in assets:
            raise ValueError(f"Invalid or duplicate web asset in {manifest.name}: {name}")
        path = WEB / relative
        if WEB not in path.resolve().parents or not path.is_file():
            raise ValueError(f"Missing or invalid web asset: {path}")
        assets[name] = path
    if "index.html" not in assets:
        raise ValueError(f"Missing index.html in {manifest.name}")
    signing_key()
    with tempfile.TemporaryDirectory(prefix="mygo-android-") as temp:
        dest = Path(temp)
        classes = dest / "classes"
        classes.mkdir()
        run("javac", "-encoding", "UTF-8", "-source", "8", "-target", "8", "-bootclasspath", API,
            "-d", classes, *sorted((ROOT / "src").rglob("*.java")))
        run(TOOLS / "d8", "--min-api", "28", "--lib", API, "--output", dest, *sorted(classes.rglob("*.class")))
        run(TOOLS / "aapt2", "compile", "--dir", ROOT / "res", "-o", dest / "res.zip")
        unsigned = dest / "unsigned.apk"
        run(TOOLS / "aapt2", "link", "-I", API, "--manifest", ROOT / "AndroidManifest.xml", "-o", unsigned, dest / "res.zip")
        with ZipFile(unsigned, "a", compression=ZIP_STORED) as apk:
            apk.write(dest / "classes.dex", "classes.dex")
            for relative, asset in assets.items():
                apk.write(asset, "assets/web/" + relative)
        run(TOOLS / "zipalign", "-f", "-p", "4", unsigned, dest / "aligned.apk")
        run(TOOLS / "apksigner", "sign", "--v4-signing-enabled", "false", "--ks", KEY,
            "--ks-key-alias", "mygo", "--ks-pass", "file:" + str(PASSWORD),
            "--out", dest / "mygo.apk", dest / "aligned.apk")
        run(TOOLS / "apksigner", "verify", "--verbose", "--print-certs", dest / "mygo.apk")
        run(TOOLS / "zipalign", "-c", "-p", "4", dest / "mygo.apk")
        with ZipFile(dest / "mygo.apk") as signed:
            packaged = {name.removeprefix("assets/web/") for name in signed.namelist() if name.startswith("assets/web/")}
            if packaged != set(assets):
                raise RuntimeError("Packaged asset list differs from web source")
            for name, asset in assets.items():
                info = signed.getinfo("assets/web/" + name)
                if info.compress_type != ZIP_STORED or sha256(signed.read(info)).digest() != sha256(asset.read_bytes()).digest():
                    raise RuntimeError(f"Packaged asset differs from web source: {name}")
        print(f"Verified {len(assets)} offline assets.")
        OUT.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=OUT.parent, delete=False) as stage, (dest / "mygo.apk").open("rb") as source:
            shutil.copyfileobj(source, stage)
        os.replace(stage.name, OUT)
    print(OUT)


if __name__ == "__main__":
    build()
