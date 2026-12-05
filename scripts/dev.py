"""Developer build: set up, start, test and stop the arcade from a clone (standard library only).

    python scripts/dev.py setup     # once: checks tools, makes .env, a virtual env per service, npm packages, Docker services
    python scripts/dev.py start     # PostgreSQL + Redis + Mailpit in Docker, the four services and Nuxt dev server
    python scripts/dev.py status
    python scripts/dev.py test      # every test suite, then the eval gate (practice model)
    python scripts/dev.py stop      # stops what start started (add --docker to stop the Docker services too)

scripts/setup.ps1 / setup.sh and start.ps1 / start.sh / stop.* just call this file.
"""
import argparse
import json
import os
import re
import secrets
import shutil
import signal
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
# ARCADE_DEV_PORT_OFFSET=10000 moves every port (13100, 18300...) to run beside another copy.
OFFSET = int(os.environ.get("ARCADE_DEV_PORT_OFFSET", "0") or 0)
SERVICES = {name: port + OFFSET for name, port in {"gateway": 8300, "mystery": 8301, "kitchen": 8302, "quiz": 8303}.items()}
WEB_PORT = 3100 + OFFSET
STATE = ROOT / "var" / "run" / "dev.json"
LOGS = ROOT / "var" / "logs"
WINDOWS = sys.platform == "win32"
DEV_SETTINGS = {
    "DB_HOST": "localhost", "DB_PORT": "55432", "DB_NAME": "threegames", "DB_USER": "postgres",
    "REDIS_URL": "redis://localhost:56379/0", "SITE_URL": "http://localhost:3100", "COOKIE_SECURE": "false",
    "TRUSTED_PROXIES": "127.0.0.1", "SMTP_HOST": "localhost", "SMTP_PORT": "1025", "MAIL_FROM": "arcade@localhost",
    "LLM_MODEL": "gpt-6-luna", "LLM_REASONING_EFFORT": "low",
}
GENERATED = ("DB_PASSWORD", "JWT_SECRET", "INTERNAL_SECRET")


def say(text):
    print(f"[dev] {text}", flush=True)


def venv_python(service):
    folder = ROOT / ".venvs" / service
    return folder / ("Scripts/python.exe" if WINDOWS else "bin/python")


def run(command, **options):
    say(" ".join(str(c) for c in command))
    return subprocess.run([str(c) for c in command], check=True, **options)


def tool(name):
    found = shutil.which(name + (".cmd" if WINDOWS and name in ("npm", "npx") else "")) or shutil.which(name)
    if not found:
        raise SystemExit(f"{name} is not installed (see DEVELOPING.md, 'What you need').")
    return found


# ---------------- setup ----------------

SUPPORTED = ((3, 11), (3, 12), (3, 13))  # CrewAI does not support 3.14 yet


def services_python():
    """A Python 3.11-3.13 for the service environments (ARCADE_PYTHON wins; then this one; then py / python3.x)."""
    chosen = os.environ.get("ARCADE_PYTHON")
    if chosen:
        return chosen
    if sys.version_info[:2] in SUPPORTED:
        return sys.executable
    tries = [["py", f"-{a}.{b}"] for a, b in reversed(SUPPORTED)] if WINDOWS else [[f"python{a}.{b}"] for a, b in reversed(SUPPORTED)]
    for command in tries:
        if not shutil.which(command[0]):
            continue
        found = subprocess.run(command + ["-c", "import sys; print(sys.executable)"], capture_output=True, text=True)
        if found.returncode == 0 and found.stdout.strip():
            return found.stdout.strip()
    raise SystemExit("Python 3.11, 3.12 or 3.13 is needed for the services (CrewAI does not support 3.14 yet). "
                     "Install one, or set ARCADE_PYTHON to its python executable.")


def check_tools():
    if sys.version_info < (3, 11):
        raise SystemExit(f"Python 3.11 or newer is needed (this is {sys.version.split()[0]}).")
    node = subprocess.run([tool("node"), "--version"], capture_output=True, text=True).stdout.strip()
    if int(node.lstrip("v").split(".")[0]) < 20:
        raise SystemExit(f"Node.js 20 or newer is needed (this is {node}).")
    docker = subprocess.run([tool("docker"), "compose", "version"], capture_output=True, text=True)
    if docker.returncode != 0:
        raise SystemExit("Docker with 'docker compose' is needed, and Docker must be running.")
    python = services_python()
    version = subprocess.run([python, "--version"], capture_output=True, text=True).stdout.strip()
    say(f"services use {version} ({python}); Node {node}; {docker.stdout.strip()}")


def make_env():
    """A .env for this computer: dev defaults, fresh random secrets, the model key left for you to add."""
    target = ROOT / ".env"
    if target.exists():
        say(".env exists: left as it is")
        return
    lines = []
    for line in (ROOT / ".env.example").read_text(encoding="utf-8").splitlines():
        match = re.match(r"^([A-Z_]+)=$", line)
        if match and match.group(1) in DEV_SETTINGS:
            line = f"{match.group(1)}={DEV_SETTINGS[match.group(1)]}"
        elif match and match.group(1) in GENERATED:
            line = f"{match.group(1)}={secrets.token_urlsafe(32)}"
        lines.append(line)
    target.write_text("\n".join(lines) + "\n", encoding="utf-8")
    if not WINDOWS:
        os.chmod(target, 0o600)
    say("made .env with random secrets. To use a real model set LLM_PROVIDER, LLM_MODEL and LLM_API_KEY (LLM_PROVIDER=fake = practice model).")


def make_venvs():
    for service in SERVICES:
        python = venv_python(service)
        if not python.exists():
            run([services_python(), "-m", "venv", ROOT / ".venvs" / service])
        run([python, "-m", "pip", "install", "--disable-pip-version-check", "-q", "--upgrade", "pip"])
        run([python, "-m", "pip", "install", "--disable-pip-version-check", "-q", "-r", ROOT / service / "requirements.txt"])
    run([venv_python("gateway"), "-m", "pip", "install", "--disable-pip-version-check", "-q", "-r", ROOT / "requirements-dev.txt"])


def docker_services():
    run([tool("docker"), "compose", "up", "-d", "--wait", "postgres", "redis", "mailpit"], cwd=ROOT)


def setup(args):
    check_tools()
    make_env()
    make_venvs()
    run([tool("npm"), "ci", "--no-audit", "--no-fund"], cwd=ROOT / "web")
    if not args.no_docker:
        docker_services()
    say("setup done. Next: python scripts/dev.py start")


# ---------------- start / stop ----------------

def healthy(url):
    try:
        with urllib.request.urlopen(url, timeout=2) as reply:
            return reply.status == 200
    except OSError:
        return False


def spawn(name, command, cwd, env=None):
    LOGS.mkdir(parents=True, exist_ok=True)
    out = open(LOGS / f"{name}.console.log", "w", encoding="utf-8")
    options = {"cwd": str(cwd), "stdout": out, "stderr": subprocess.STDOUT, "stdin": subprocess.DEVNULL, "env": env}
    if WINDOWS:
        options["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP | 0x08000000  # no console window
    else:
        options["start_new_session"] = True
    return subprocess.Popen([str(c) for c in command], **options).pid


def start(args):
    if STATE.exists():
        raise SystemExit("Already started (var/run/dev.json). Run: python scripts/dev.py stop")
    for service in SERVICES:
        if not venv_python(service).exists():
            raise SystemExit("Run python scripts/dev.py setup first.")
    busy = [p for p in [WEB_PORT, *SERVICES.values()] if healthy(f"http://127.0.0.1:{p}/health")]
    if busy:
        raise SystemExit(f"Something already answers on port(s) {busy}. Stop it first.")
    if not args.no_docker:
        docker_services()
    pids = {}
    # Settings here win over .env (python-dotenv never overrides), so the ports always agree.
    env = {**os.environ, **{f"{name.upper()}_URL": f"http://127.0.0.1:{port}" for name, port in SERVICES.items() if name != "gateway"},
           "SITE_URL": f"http://localhost:{WEB_PORT}", "NUXT_GATEWAY_URL": f"http://127.0.0.1:{SERVICES['gateway']}"}
    for service, port in SERVICES.items():
        pids[service] = spawn(service, [venv_python(service), "-m", "uvicorn", "main:app", "--host", "127.0.0.1",
                                        "--port", port, "--reload", "--no-server-header", "--no-access-log"], ROOT / service, env)
    pids["web"] = spawn("web", [tool("npm"), "run", "dev", "--", "--port", WEB_PORT], ROOT / "web", env)
    STATE.parent.mkdir(parents=True, exist_ok=True)
    STATE.write_text(json.dumps(pids))
    say("waiting for the services...")
    urls = {s: f"http://127.0.0.1:{p}/health" for s, p in SERVICES.items()}
    urls["web"] = f"http://127.0.0.1:{WEB_PORT}/api/health"
    deadline = time.time() + 180
    while urls and time.time() < deadline:
        for name, url in list(urls.items()):
            if healthy(url):
                say(f"{name} ready")
                urls.pop(name)
        time.sleep(1)
    if urls:
        say(f"not ready yet: {', '.join(urls)}. See var/logs/<name>.console.log")
        return 1
    say(f"open http://localhost:{WEB_PORT}  (mail: http://localhost:8025)")
    return 0


def kill(pid):
    if WINDOWS:
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(pid)], capture_output=True)
    else:
        try:
            os.killpg(pid, signal.SIGTERM)
        except ProcessLookupError:
            pass


def stop(args):
    if STATE.exists():
        for name, pid in json.loads(STATE.read_text()).items():
            kill(pid)
            say(f"stopped {name}")
        STATE.unlink()
    else:
        say("nothing started by dev.py is running")
    if args.docker:
        run([tool("docker"), "compose", "stop", "postgres", "redis", "mailpit"], cwd=ROOT)
    return 0


def status(args):
    for name, port in [*SERVICES.items(), ("web", WEB_PORT)]:
        path = "/api/health" if name == "web" else "/health"
        say(f"{name:8} {port}  {'up' if healthy(f'http://127.0.0.1:{port}{path}') else 'down'}")
    return 0


# ---------------- test ----------------

def test(args):
    env = {**os.environ, "LLM_PROVIDER": "fake"}
    failed = []
    for service in SERVICES:
        say(f"tests: {service}")
        if subprocess.run([venv_python(service), "-m", "pytest", "-q", "-p", "no:cacheprovider"], cwd=ROOT / service, env=env).returncode:
            failed.append(service)
    say("tests: shared, report, evals, player")
    if subprocess.run([venv_python("gateway"), "-m", "pytest", "-q", "-p", "no:cacheprovider", "tests"], cwd=ROOT, env=env).returncode:
        failed.append("tests")
    say("eval gate (practice model)")
    if subprocess.run([venv_python("gateway"), "evals/run.py", "--model", "fake"], cwd=ROOT, env=env).returncode:
        failed.append("evals")
    say("PASS" if not failed else "FAIL: " + ", ".join(failed))
    return 1 if failed else 0


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("setup", "start", "status", "test"):
        command = sub.add_parser(name)
        if name in ("setup", "start"):
            command.add_argument("--no-docker", action="store_true",
                                 help="skip PostgreSQL/Redis/Mailpit in Docker (you provide DATABASE_URL and REDIS_URL yourself)")
    stopper = sub.add_parser("stop")
    stopper.add_argument("--docker", action="store_true", help="also stop PostgreSQL, Redis and Mailpit")
    args = parser.parse_args(argv)
    return {"setup": setup, "start": start, "stop": stop, "status": status, "test": test}[args.command](args) or 0


if __name__ == "__main__":
    sys.exit(main())
