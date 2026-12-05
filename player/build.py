"""Build the Player build (brief section 10): one installer for Windows, one for Linux.

Build each on its own system (or let .github/workflows/release.yml do both on a version tag):

    python player/build.py --target windows        # on Windows -> dist/AI-Arcade-<version>-windows-x64-setup.exe
    python player/build.py --target linux          # on Linux   -> dist/AI-Arcade-<version>-linux-x64.run

What goes in (and nothing else):
    python/           a portable CPython 3.12 (python-build-standalone, checksum verified)
    envs/<service>/   each service's own packages (the three AI frameworks need clashing versions)
    code/             shared/, gateway/, mystery/, kitchen/, quiz/, player/  (no tests, no data, no .env)
    pages/            the Nuxt 4 app, generated once as static files (it is ssr: false)
No key, no test accounts, no databases, no logs: the player's own data folder holds those.
"""
import argparse
import fnmatch
import hashlib
import json
import os
import platform
import shutil
import subprocess
import sys
import tarfile
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
VERSION = (ROOT / "player" / "VERSION").read_text().strip()
SERVICES = ("gateway", "mystery", "kitchen", "quiz")
CODE = ("shared", "gateway", "mystery", "kitchen", "quiz", "player")
SKIP = ["tests", "__pycache__", "*.pyc", "var", "*.db", "*.db-*", "*.sqlite*", ".env", ".env.*", "*.log", "check_env.py", "build.py", "windows", "linux"]
NOT_AT_RUN_TIME = {"pytest", "psycopg[binary]"}  # tests; PostgreSQL (the Player build uses SQLite)
PBS = "https://api.github.com/repos/astral-sh/python-build-standalone/releases/latest"
TRIPLES = {"windows": "x86_64-pc-windows-msvc", "linux": "x86_64-unknown-linux-gnu"}


def say(text):
    print(f"[build] {text}", flush=True)


def run(command, **options):
    say(" ".join(str(c) for c in command))
    subprocess.run([str(c) for c in command], check=True, **options)


def fetch(url, accept="application/octet-stream", tries=4):
    """Download url. On GitHub Actions the API call carries the job's own GITHUB_TOKEN, because
    anonymous API calls from shared runners hit GitHub's rate limit (HTTP 403). The token is only
    ever sent to api.github.com, never to the file downloads."""
    import time
    import urllib.error

    headers = {"User-Agent": "ai-arcade-build", "Accept": accept}
    token = os.environ.get("GITHUB_TOKEN", "").strip()
    if token and url.startswith("https://api.github.com/"):
        headers["Authorization"] = f"Bearer {token}"
    for attempt in range(1, tries + 1):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=120) as reply:
                return reply.read()
        except urllib.error.HTTPError as error:
            if error.code not in (403, 429, 500, 502, 503) or attempt == tries:
                raise
            wait = 15 * attempt
            say(f"GitHub answered {error.code}; trying again in {wait}s ({attempt}/{tries})")
            time.sleep(wait)


def portable_python(target, cache):
    """Download (once) the newest CPython 3.12 install_only build, verify its SHA-256, return the archive."""
    cache.mkdir(parents=True, exist_ok=True)
    release = json.loads(fetch(PBS, "application/vnd.github+json"))
    suffix = f"{TRIPLES[target]}-install_only.tar.gz"
    assets = {a["name"]: a["browser_download_url"] for a in release["assets"]}
    names = sorted(n for n in assets if n.startswith("cpython-3.12.") and n.endswith(suffix))
    if not names:
        raise SystemExit(f"No CPython 3.12 build for {target} in {release['tag_name']}")
    name = names[-1]
    archive = cache / name
    sums = fetch(assets["SHA256SUMS"]).decode()
    expected = next(line.split()[0] for line in sums.splitlines() if line.strip().endswith(name))
    if not archive.exists() or hashlib.sha256(archive.read_bytes()).hexdigest() != expected:
        say(f"downloading {name}")
        archive.write_bytes(fetch(assets[name]))
    actual = hashlib.sha256(archive.read_bytes()).hexdigest()
    if actual != expected:
        raise SystemExit(f"Checksum mismatch for {name}")
    say(f"{name} sha256 OK")
    return archive


def copy_tree(source, target):
    def ignore(folder, names):
        return {n for n in names if any(fnmatch.fnmatch(n, pattern) for pattern in SKIP)}
    shutil.copytree(source, target, ignore=ignore)


def build_pages(work):
    """Generate the Nuxt pages in a copy of web/, so a running `nuxt dev` is not disturbed."""
    source = work / "web"
    if source.exists():
        shutil.rmtree(source)
    shutil.copytree(ROOT / "web", source, ignore=shutil.ignore_patterns("node_modules", ".nuxt", ".output", ".data"))
    npm = "npm.cmd" if sys.platform == "win32" else "npm"
    npx = "npx.cmd" if sys.platform == "win32" else "npx"
    run([npm, "ci", "--prefer-offline", "--no-audit", "--no-fund"], cwd=source)
    run([npx, "nuxi", "generate"], cwd=source)
    return source / ".output" / "public"


def python_exe(app, target):
    return app / "python" / ("python.exe" if target == "windows" else "bin/python3")


def assemble(target, out, pages, cache, clean=False):
    """Python and each service's packages are kept between builds while their inputs are unchanged
    (a marker holds a hash of them); code and pages are always copied fresh."""
    app = out / "AI Arcade"
    if clean and app.exists():
        shutil.rmtree(app)
    app.mkdir(parents=True, exist_ok=True)
    archive_path = portable_python(target, cache)
    if not done(app / "python", archive_path.name):
        say("portable Python")
        shutil.rmtree(app / "python", ignore_errors=True)
        with tarfile.open(archive_path) as archive:
            archive.extractall(app, filter="data") if sys.version_info >= (3, 12) else archive.extractall(app)
        mark(app / "python", archive_path.name)
    python = python_exe(app, target)
    for service in SERVICES:
        wanted = [line.strip() for line in (ROOT / service / "requirements.txt").read_text().splitlines()
                  if line.strip() and not line.startswith("#") and line.split(">")[0].split("=")[0].strip() not in NOT_AT_RUN_TIME]
        folder = app / "envs" / service
        key = archive_path.name + "\n" + "\n".join(wanted)
        if done(folder, key):
            say(f"packages for {service}: unchanged, kept")
            continue
        shutil.rmtree(folder, ignore_errors=True)
        requirements = out / f"{service}-requirements.txt"
        requirements.write_text("\n".join(wanted) + "\n")
        say(f"packages for {service}")
        run([python, "-m", "pip", "install", "--disable-pip-version-check", "--no-warn-script-location",
             "--target", folder, "-r", requirements])
        requirements.unlink()
        mark(folder, key)
    for name in ("code", "pages"):
        shutil.rmtree(app / name, ignore_errors=True)
    for folder in CODE:
        copy_tree(ROOT / folder, app / "code" / folder)
    shutil.copytree(pages, app / "pages")
    (app / "VERSION").write_text(VERSION + "\n")
    say("precompiling (faster first start)")
    # Best effort: packages ship templates and examples that are not valid Python and are never imported.
    result = subprocess.run([str(python), "-m", "compileall", "-q", "-j", "0", str(app / "envs"), str(app / "code")],
                            capture_output=True, text=True)
    failed = sorted({line.split("'")[1] for line in result.stdout.splitlines() if line.startswith("*** Error compiling '")})
    if failed:
        say(f"{len(failed)} package files are not compilable Python (left as they are), e.g. {failed[0]}")
    ours = [f for f in failed if str(app / "code") in f]
    if ours:
        raise SystemExit("Our own code does not compile:\n" + "\n".join(ours))
    check_clean(app)
    return app


def marker_text(key):
    return hashlib.sha256(key.encode()).hexdigest()


def done(folder, key):
    marker = folder / ".arcade-build"
    return marker.exists() and marker.read_text().strip() == marker_text(key)


def mark(folder, key):
    (folder / ".arcade-build").write_text(marker_text(key) + "\n")


def check_clean(app):
    """No key, no test accounts, no developer data in what we ship."""
    bad = []
    for path in app.rglob("*"):
        name = path.name.lower()
        if name in (".env", "settings.json", "secrets.json") or name.endswith((".db", ".sqlite", ".log")):
            if "site-packages" not in str(path) and "envs" not in path.parts:
                bad.append(path)
    for path in (app / "code").rglob("*.py"):
        text = path.read_text(encoding="utf-8", errors="ignore")
        if "sk-proj-" in text or "sk-svcacct-" in text:
            bad.append(path)
    if bad:
        raise SystemExit("Refusing to ship developer data:\n" + "\n".join(map(str, bad)))
    say("no key, settings, database or log in the build")


def windows_installer(app, dist):
    candidates = [Path(os.environ.get("ISCC", "")), Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "Inno Setup 6" / "ISCC.exe",
                  Path(r"C:\Program Files (x86)\Inno Setup 6\ISCC.exe"), Path(r"C:\Program Files\Inno Setup 6\ISCC.exe")]
    iscc = next((c for c in candidates if c.name and c.is_file()), None)
    if not iscc:
        raise SystemExit("Inno Setup 6 (ISCC.exe) not found. Install it, or set ISCC to its path.")
    # Inno Setup reads relative paths from the .iss file's own folder, so always pass absolute ones.
    app, dist = Path(app).resolve(), Path(dist).resolve()
    run([iscc, f"/DAppVersion={VERSION}", f"/DSourceDir={app}", f"/DOutputDir={dist}", ROOT / "player" / "windows" / "arcade.iss"])
    return dist / f"AI-Arcade-{VERSION}-windows-x64-setup.exe"


def linux_installer(app, dist, work):
    """A self-extracting installer: a short shell script followed by a tar.gz of the app."""
    payload = work / "payload.tar.gz"
    with tarfile.open(payload, "w:gz", compresslevel=6) as archive:
        archive.add(app, arcname="AI Arcade")
        archive.add(ROOT / "player" / "linux" / "ai-arcade.desktop", arcname="ai-arcade.desktop")
    header = (ROOT / "player" / "linux" / "install.sh").read_text().replace("@VERSION@", VERSION)
    target = dist / f"AI-Arcade-{VERSION}-linux-x64.run"
    with open(target, "wb") as out:
        out.write(header.encode())
        out.write(b"\n__PAYLOAD_BELOW__\n")
        with open(payload, "rb") as data:
            shutil.copyfileobj(data, out)
    target.chmod(0o755)
    payload.unlink()
    return target


def default_output():
    """build/ and dist/ next to the code, unless the code is in a synced folder (OneDrive, Dropbox):
    then ~/ai-arcade-build, so gigabytes of build files are not uploaded."""
    if any(part.lower().startswith(("onedrive", "dropbox", "google drive", "icloud")) for part in ROOT.parts):
        return Path.home() / "ai-arcade-build"
    return ROOT


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--target", choices=("windows", "linux"), default="windows" if sys.platform == "win32" else "linux")
    parser.add_argument("--pages", help="use these generated pages (web/.output/public) instead of building them")
    parser.add_argument("--work", default=str(default_output() / "build"))
    parser.add_argument("--dist", default=str(default_output() / "dist"))
    parser.add_argument("--no-installer", action="store_true", help="stop after assembling the app folder")
    parser.add_argument("--clean", action="store_true", help="reinstall Python and every package from scratch")
    args = parser.parse_args(argv)
    if (args.target == "windows") != (sys.platform == "win32") or platform.machine().lower() not in ("amd64", "x86_64"):
        raise SystemExit(f"Build the {args.target} installer on {args.target} x64 (the bundled packages are platform-specific).")
    work, dist = Path(args.work).resolve(), Path(args.dist).resolve()
    out = work / args.target
    dist.mkdir(parents=True, exist_ok=True)
    pages = Path(args.pages).resolve() if args.pages else build_pages(work)
    if not (pages / "index.html").exists() and not (pages / "200.html").exists():
        raise SystemExit(f"No generated pages in {pages}")
    app = assemble(args.target, out, pages, work / "cache", clean=args.clean)
    say(f"app folder ready: {app}")
    if args.no_installer:
        return 0
    installer = windows_installer(app, dist) if args.target == "windows" else linux_installer(app, dist, work)
    size = installer.stat().st_size / 1e6
    digest = hashlib.sha256(installer.read_bytes()).hexdigest()
    (installer.parent / (installer.name + ".sha256")).write_text(f"{digest}  {installer.name}\n")
    say(f"installer: {installer} ({size:.0f} MB) sha256 {digest}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
