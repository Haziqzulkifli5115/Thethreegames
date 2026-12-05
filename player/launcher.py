"""AI Arcade launcher: the program the Player build's Start-menu / applications-menu entry opens.

It starts the page server, the gateway and the three games on 127.0.0.1, opens the browser,
and stops them all when its window is closed. On the first start it asks for the model key
(with a Test key button) and an optional email account for Forgot password.

Everything the player owns lives in their own data folder, never in the install folder:
    Windows: %APPDATA%\\AI Arcade        Linux: ~/.local/share/ai-arcade
    settings.json (key, model, email), secrets.json (made here), arcade.db (players, SQLite),
    mystery.db, logs/, traces/
Updating or reinstalling the game replaces only the install folder, so all of this is kept.

Run from a source checkout too (it then uses the developer environments):
    python player/launcher.py                      # window
    python player/launcher.py --headless --practice --check   # start, play one round of each, stop
"""
import argparse
import json
import os
import secrets
import signal
import socket
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
import webbrowser
from pathlib import Path

HERE = Path(__file__).resolve().parent
APP_NAME = "AI Arcade"
DEFAULT_MODEL = "gpt-6-luna"
DEFAULT_PROVIDER = "openai"
# Model agnostic: the player picks any of these in the first-run window (or types another LiteLLM provider name).
PROVIDER_CHOICES = ["openai", "anthropic", "gemini", "mistral", "groq", "deepseek", "xai", "ollama"]
NO_KEY_PROVIDERS = {"ollama"}
# Where "Test key" lists the models a key can use (free, and proves the key works).
KEY_CHECKS = {
    "openai": ("https://api.openai.com/v1/models", "bearer"),
    "mistral": ("https://api.mistral.ai/v1/models", "bearer"),
    "groq": ("https://api.groq.com/openai/v1/models", "bearer"),
    "deepseek": ("https://api.deepseek.com/models", "bearer"),
    "xai": ("https://api.x.ai/v1/models", "bearer"),
    "anthropic": ("https://api.anthropic.com/v1/models", "anthropic"),
    "gemini": ("https://generativelanguage.googleapis.com/v1beta/models", "google"),
    "ollama": ("http://127.0.0.1:11434/api/tags", "none"),
}
SERVICES = ("gateway", "mystery", "kitchen", "quiz")
PREFERRED_PORTS = {"web": 3100, "gateway": 8300, "mystery": 8301, "kitchen": 8302, "quiz": 8303}
SMTP_GUESS = {
    "gmail.com": ("smtp.gmail.com", 587), "googlemail.com": ("smtp.gmail.com", 587),
    "outlook.com": ("smtp-mail.outlook.com", 587), "hotmail.com": ("smtp-mail.outlook.com", 587),
    "live.com": ("smtp-mail.outlook.com", 587), "yahoo.com": ("smtp.mail.yahoo.com", 465),
    "icloud.com": ("smtp.mail.me.com", 587),
}
DEV_ENVS = {"gateway": "gateway", "mystery": "game", "kitchen": "game-kitchen", "quiz": "game-quiz"}


# ---------------- Where things are ----------------

def layout():
    """Installed: <app>/python, <app>/envs/<service>, <app>/code/<service>, <app>/pages.
    Source checkout: the repository, with each service's own Python environment."""
    app = HERE.parent.parent
    if (app / "envs").is_dir() and (app / "code").is_dir():
        return {"mode": "installed", "app": app, "code": app / "code", "pages": app / "pages"}
    repo = HERE.parent
    candidates = [repo / "build" / "web" / ".output" / "public", Path.home() / "ai-arcade-build" / "work" / "web" / ".output" / "public",
                  Path.home() / "ai-arcade-build" / "build" / "web" / ".output" / "public", repo / "web" / ".output" / "public"]
    pages = next((p for p in candidates if p.is_dir()), candidates[0])
    return {"mode": "source", "app": repo, "code": repo, "pages": pages}


def data_dir():
    override = os.environ.get("ARCADE_DATA_DIR")
    if override:
        folder = Path(override)
    elif sys.platform == "win32":
        folder = Path(os.environ.get("APPDATA", Path.home() / "AppData" / "Roaming")) / APP_NAME
    else:
        folder = Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local" / "share")) / "ai-arcade"
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def bundled_python(where, windowless=False):
    root = where["app"] / "python"
    if sys.platform == "win32":
        return root / ("pythonw.exe" if windowless else "python.exe")
    return root / "bin" / "python3"


def python_for(service, where):
    """(interpreter, the service's package folder or None) for one service."""
    if where["mode"] == "installed":
        return str(bundled_python(where)), str(where["app"] / "envs" / service)
    chosen = os.environ.get(f"ARCADE_PYTHON_{service.upper()}")
    if chosen:
        return chosen, None
    repo = where["app"]
    candidates = [repo / ".venvs" / service / "Scripts" / "python.exe", repo / ".venvs" / service / "bin" / "python"]
    for home in (Path.home() / "anaconda3", Path.home() / "miniconda3", Path.home() / "miniforge3"):
        candidates += [home / "envs" / DEV_ENVS[service] / "python.exe", home / "envs" / DEV_ENVS[service] / "bin" / "python"]
    for exe in candidates:
        if exe.exists():
            return str(exe), None
    return sys.executable, None


# ---------------- Settings ----------------

def read_json(path):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def write_private(path, data):
    """Settings hold the player's key: readable by this user only."""
    path = Path(path)
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(data, indent=2), encoding="utf-8")
    if sys.platform != "win32":
        os.chmod(temp, 0o600)
    os.replace(temp, path)


def load_settings(folder):
    return read_json(folder / "settings.json")


def load_secrets(folder):
    """Made once on this computer; never in the installer or the repository."""
    path = folder / "secrets.json"
    values = read_json(path)
    changed = False
    for name in ("jwt_secret", "internal_secret"):
        if len(values.get(name, "")) < 32:
            values[name] = secrets.token_urlsafe(48)
            changed = True
    if changed:
        write_private(path, values)
    return values


def smtp_for(email, server=""):
    if server:
        host, _, port = server.partition(":")
        return host.strip(), int(port or 587)
    return SMTP_GUESS.get(email.rsplit("@", 1)[-1].lower(), ("", 587))


def test_key(key, base_url="", provider=DEFAULT_PROVIDER):
    """(ok, message). Lists the models the key can use: free, and proves the key works."""
    provider = (provider or DEFAULT_PROVIDER).strip().lower()
    url, style = KEY_CHECKS.get(provider, ("", "bearer"))
    if base_url:
        url = base_url.rstrip("/") + ("/api/tags" if provider == "ollama" else "/models")
    if not url:
        return True, f"Saved. There is no key test for '{provider}'; the first game move will show if it works."
    headers = {}
    if style == "bearer":
        headers["Authorization"] = f"Bearer {key.strip()}"
    elif style == "anthropic":
        headers.update({"x-api-key": key.strip(), "anthropic-version": "2023-06-01"})
    elif style == "google":
        headers["x-goog-api-key"] = key.strip()
    request = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(request, timeout=15) as reply:
            body = json.loads(reply.read())
        names = body.get("data") or body.get("models") or []
        return True, f"The key works ({len(names)} models available)."
    except urllib.error.HTTPError as error:
        return False, "The key was refused." if error.code in (401, 403) else f"The model service answered {error.code}."
    except (urllib.error.URLError, OSError, ValueError):
        return False, "Could not reach the model service. Check the internet connection."


def test_mail(email, password, server=""):
    import smtplib
    import ssl
    host, port = smtp_for(email, server)
    if not host:
        return False, "Unknown mail provider: type its SMTP server, e.g. smtp.example.com:587."
    try:
        context = ssl.create_default_context()
        if port == 465:
            box = smtplib.SMTP_SSL(host, port, timeout=15, context=context)
        else:
            box = smtplib.SMTP(host, port, timeout=15)
            box.starttls(context=context)
        with box:
            box.login(email, password)
        return True, "Signed in to the mail account."
    except smtplib.SMTPAuthenticationError:
        return False, "The mail account refused the password. Use an app password."
    except (OSError, smtplib.SMTPException):
        return False, f"Could not reach {host}:{port}."


# ---------------- Services ----------------

def port_free(port):
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        try:
            probe.bind(("127.0.0.1", port))
            return True
        except OSError:
            return False


def pick_ports():
    """The usual ports when free; otherwise any free port (another copy, or a developer's servers)."""
    ports = {}
    for name, port in PREFERRED_PORTS.items():
        if not port_free(port) or port in ports.values():
            with socket.socket() as probe:
                probe.bind(("127.0.0.1", 0))
                port = probe.getsockname()[1]
        ports[name] = port
    return ports


def environment(service, where, folder, settings, keys, ports, practice):
    env = {k: v for k, v in os.environ.items() if k.upper() in ("SYSTEMROOT", "WINDIR", "TEMP", "TMP", "PATH", "HOME", "USERPROFILE", "APPDATA", "LOCALAPPDATA", "LANG", "LC_ALL", "XDG_DATA_HOME")}
    python, packages = python_for(service, where)
    code = where["code"]
    env.update({
        "ARCADE_PACKAGES": packages or "-",
        "PYTHONPATH": os.pathsep.join([str(code / "shared"), str(code / service)]),
        "PYTHONNOUSERSITE": "1",
        "PYTHONDONTWRITEBYTECODE": "1",
        "PYTHONUTF8": "1",
        "ARCADE_NO_DOTENV": "1",
        "INTERNAL_SECRET": keys["internal_secret"],
        "LOG_DIR": str(folder / "logs"),
        "TRACE_DIR": str(folder / "traces"),
        "LOG_LEVEL": "info",
        # No calls home from the frameworks.
        "CREWAI_DISABLE_TELEMETRY": "true", "OTEL_SDK_DISABLED": "true", "CREWAI_STORAGE_DIR": "ai-arcade",
        "LITELLM_LOCAL_MODEL_COST_MAP": "True", "ANONYMIZED_TELEMETRY": "False",
        "DISABLE_TELEMETRY": "1", "LANGCHAIN_TRACING_V2": "false",
    })
    if service == "gateway":
        mail = settings.get("email", "")
        host, port = smtp_for(mail, settings.get("smtp_server", "")) if mail and settings.get("email_password") else ("", 587)
        env.update({
            "DATABASE_URL": f"sqlite:///{(folder / 'arcade.db').as_posix()}",
            "REDIS_URL": "memory://",
            "JWT_SECRET": keys["jwt_secret"],
            "SITE_URL": f"http://127.0.0.1:{ports['web']}",
            "COOKIE_SECURE": "false",
            "TRUSTED_PROXIES": "127.0.0.1",
            "MYSTERY_URL": f"http://127.0.0.1:{ports['mystery']}",
            "KITCHEN_URL": f"http://127.0.0.1:{ports['kitchen']}",
            "QUIZ_URL": f"http://127.0.0.1:{ports['quiz']}",
        })
        if host:
            env.update({"SMTP_HOST": host, "SMTP_PORT": str(port), "SMTP_USER": mail,
                        "SMTP_PASSWORD": settings["email_password"], "MAIL_FROM": mail})
    else:
        env.update({
            "LLM_PROVIDER": "fake" if practice else (settings.get("provider") or DEFAULT_PROVIDER),
            "LLM_API_KEY": "" if practice else settings.get("api_key", ""),
            "LLM_MODEL": settings.get("model") or DEFAULT_MODEL,
            "LLM_BASE_URL": settings.get("base_url", ""),
            "LLM_REASONING_EFFORT": "low",
        })
        if service == "mystery":
            env["MYSTERY_DB"] = str(folder / "mystery.db")
    return python, env


class Arcade:
    """Starts and stops the five processes."""

    def __init__(self, folder, settings, practice=False, on_change=None):
        self.where = layout()
        self.folder = folder
        self.settings = settings
        self.practice = practice
        self.on_change = on_change or (lambda name, state: None)
        self.processes = {}
        self.ports = {}
        self.job = None

    @property
    def url(self):
        return f"http://127.0.0.1:{self.ports['web']}"

    def start(self):
        keys = load_secrets(self.folder)
        self.ports = pick_ports()
        (self.folder / "logs").mkdir(exist_ok=True)
        self.job = kill_with_me()
        for service in ("mystery", "kitchen", "quiz", "gateway"):
            python, env = environment(service, self.where, self.folder, self.settings, keys, self.ports, self.practice)
            command = [python, str(self.where["code"] / "player" / "run_service.py"), env["ARCADE_PACKAGES"],
                       "-m", "uvicorn", "main:app", "--host", "127.0.0.1", "--port", str(self.ports[service]),
                       "--no-server-header", "--no-proxy-headers", "--no-access-log"]
            self.spawn(service, command, env, self.where["code"] / service)
        python, env = environment("gateway", self.where, self.folder, self.settings, keys, self.ports, self.practice)
        command = [python, str(self.where["code"] / "player" / "run_service.py"), env["ARCADE_PACKAGES"],
                   str(self.where["code"] / "player" / "web_server.py"), "--pages", str(self.where["pages"]),
                   "--gateway", f"http://127.0.0.1:{self.ports['gateway']}", "--port", str(self.ports["web"])]
        self.spawn("web", command, env, self.where["code"])

    def spawn(self, name, command, env, cwd):
        console = open(self.folder / "logs" / f"{name}.console.log", "w", encoding="utf-8")
        options = {"env": env, "cwd": str(cwd), "stdout": console, "stderr": subprocess.STDOUT, "stdin": subprocess.DEVNULL}
        if sys.platform == "win32":
            options["creationflags"] = 0x08000000  # CREATE_NO_WINDOW
        else:
            options["preexec_fn"] = die_with_parent
        process = subprocess.Popen(command, **options)
        if self.job:
            self.job.add(process)
        self.processes[name] = process
        self.on_change(name, "starting")

    def wait_ready(self, timeout=240):
        """True once every service answers /health (the page server answers through the gateway)."""
        pending = {name: f"http://127.0.0.1:{port}" + ("/api/health" if name == "web" else "/health") for name, port in self.ports.items()}
        deadline = time.time() + timeout
        while pending and time.time() < deadline:
            for name, url in list(pending.items()):
                if self.processes[name].poll() is not None:
                    self.on_change(name, "failed")
                    return False
                try:
                    with urllib.request.urlopen(url, timeout=3) as reply:
                        if reply.status == 200:
                            pending.pop(name)
                            self.on_change(name, "ready")
                except (urllib.error.URLError, OSError):
                    pass
            time.sleep(0.5)
        return not pending

    def stop(self):
        for name, process in self.processes.items():
            if process.poll() is None:
                process.terminate()
        deadline = time.time() + 10
        for name, process in self.processes.items():
            try:
                process.wait(max(0.1, deadline - time.time()))
            except subprocess.TimeoutExpired:
                process.kill()
            self.on_change(name, "stopped")
        self.processes = {}


# Closing the launcher (or it crashing) must stop the games too.

def die_with_parent():  # Linux: the kernel sends SIGTERM to the child when the launcher dies.
    try:
        import ctypes
        ctypes.CDLL("libc.so.6", use_errno=True).prctl(1, signal.SIGTERM)  # PR_SET_PDEATHSIG
    except (OSError, AttributeError):
        pass


class WindowsJob:
    """Windows: a job object that kills every child process when the launcher's last handle closes."""

    def __init__(self):
        import ctypes
        from ctypes import wintypes
        self.kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        self.handle = self.kernel.CreateJobObjectW(None, None)

        class Limits(ctypes.Structure):
            _fields_ = [("PerProcessUserTimeLimit", ctypes.c_int64), ("PerJobUserTimeLimit", ctypes.c_int64),
                        ("LimitFlags", wintypes.DWORD), ("MinimumWorkingSetSize", ctypes.c_size_t),
                        ("MaximumWorkingSetSize", ctypes.c_size_t), ("ActiveProcessLimit", wintypes.DWORD),
                        ("Affinity", ctypes.c_size_t), ("PriorityClass", wintypes.DWORD), ("SchedulingClass", wintypes.DWORD)]

        class Counters(ctypes.Structure):
            _fields_ = [(name, ctypes.c_uint64) for name in ("r", "w", "o", "rt", "wt", "ot")]

        class Extended(ctypes.Structure):
            _fields_ = [("BasicLimitInformation", Limits), ("IoInfo", Counters), ("ProcessMemoryLimit", ctypes.c_size_t),
                        ("JobMemoryLimit", ctypes.c_size_t), ("PeakProcessMemoryUsed", ctypes.c_size_t), ("PeakJobMemoryUsed", ctypes.c_size_t)]

        info = Extended()
        info.BasicLimitInformation.LimitFlags = 0x2000  # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
        self.kernel.SetInformationJobObject(self.handle, 9, ctypes.byref(info), ctypes.sizeof(info))

    def add(self, process):
        self.kernel.AssignProcessToJobObject(self.handle, int(process._handle))


def kill_with_me():
    if sys.platform != "win32":
        return None
    try:
        return WindowsJob()
    except Exception:
        return None


# ---------------- One copy at a time ----------------

def already_running(folder):
    """If another launcher is serving the arcade, return its address."""
    state = read_json(folder / "running.json")
    url = state.get("url")
    if not url:
        return None
    try:
        with urllib.request.urlopen(url + "/api/health", timeout=2) as reply:
            return url if reply.status == 200 else None
    except (urllib.error.URLError, OSError):
        return None


# ---------------- Window ----------------

def first_run_dialog(root, settings):
    """The first-run pop-up. Returns new settings, or None if the player closed it."""
    import tkinter as tk
    from tkinter import ttk

    result = {}
    dialog = tk.Toplevel(root)
    dialog.title(f"{APP_NAME}: settings")
    dialog.resizable(False, False)
    dialog.grab_set()
    frame = ttk.Frame(dialog, padding=16)
    frame.grid()
    values = {name: tk.StringVar(value=settings.get(name, default)) for name, default in
              (("provider", DEFAULT_PROVIDER), ("api_key", ""), ("model", DEFAULT_MODEL), ("base_url", ""),
               ("email", ""), ("email_password", ""), ("smtp_server", ""))}
    status = tk.StringVar(value="Pick any model provider. The key is required (not for Ollama). Email is optional: it lets Forgot password send mail.")

    def row(r, label, name, secret=False, width=44):
        ttk.Label(frame, text=label).grid(row=r, column=0, sticky="w", pady=3)
        ttk.Entry(frame, textvariable=values[name], width=width, show="•" if secret else "").grid(row=r, column=1, sticky="we", pady=3)

    ttk.Label(frame, text="Welcome to the AI Arcade", font=("TkDefaultFont", 13, "bold")).grid(row=0, column=0, columnspan=3, sticky="w", pady=(0, 8))
    ttk.Label(frame, text="Model provider").grid(row=1, column=0, sticky="w", pady=3)
    ttk.Combobox(frame, textvariable=values["provider"], values=PROVIDER_CHOICES, width=42).grid(row=1, column=1, sticky="we", pady=3)
    row(2, "API key", "api_key", secret=True)
    key_button = ttk.Button(frame, text="Test key")
    key_button.grid(row=2, column=2, padx=(8, 0))
    row(3, "Model name", "model")
    row(4, "Base URL (optional)", "base_url")
    ttk.Separator(frame).grid(row=5, column=0, columnspan=3, sticky="we", pady=8)
    row(6, "Email (optional)", "email")
    row(7, "Email app password", "email_password", secret=True)
    row(8, "SMTP server (if not guessed)", "smtp_server")
    mail_button = ttk.Button(frame, text="Test email")
    mail_button.grid(row=7, column=2, padx=(8, 0))
    ttk.Label(frame, text="Saved only on this computer, in your own settings file.", foreground="#666").grid(row=9, column=0, columnspan=3, sticky="w", pady=(8, 0))
    ttk.Label(frame, textvariable=status, wraplength=520, foreground="#333").grid(row=10, column=0, columnspan=3, sticky="w", pady=8)
    buttons = ttk.Frame(frame)
    buttons.grid(row=11, column=0, columnspan=3, sticky="e")

    def needs_key():
        return values["provider"].get().strip().lower() not in NO_KEY_PROVIDERS

    def in_background(work, done):
        threading.Thread(target=lambda: (lambda r: root.after(0, done, r))(work()), daemon=True).start()

    def check_key():
        if needs_key() and not values["api_key"].get().strip():
            status.set("Type your API key first.")
            return
        status.set("Testing the key...")
        key_button.state(["disabled"])
        in_background(lambda: test_key(values["api_key"].get(), values["base_url"].get().strip(), values["provider"].get()),
                      lambda r: (status.set(("✓ " if r[0] else "✗ ") + r[1]), key_button.state(["!disabled"])))

    def check_mail():
        if not (values["email"].get().strip() and values["email_password"].get()):
            status.set("Type the email and its app password first.")
            return
        status.set("Signing in to the mail account...")
        in_background(lambda: test_mail(values["email"].get().strip(), values["email_password"].get(), values["smtp_server"].get().strip()),
                      lambda r: status.set(("✓ " if r[0] else "✗ ") + r[1]))

    def save():
        if needs_key() and not values["api_key"].get().strip():
            status.set("The API key is required for this provider.")
            return
        if not values["model"].get().strip():
            status.set("Type the model name from your provider.")
            return
        result.update({name: var.get().strip() for name, var in values.items()})
        if not result["email"]:
            result["email_password"] = result["smtp_server"] = ""
        dialog.destroy()

    key_button.configure(command=check_key)
    mail_button.configure(command=check_mail)
    ttk.Button(buttons, text="Cancel", command=dialog.destroy).grid(row=0, column=0, padx=4)
    ttk.Button(buttons, text="Save and start", command=save).grid(row=0, column=1)
    dialog.protocol("WM_DELETE_WINDOW", dialog.destroy)
    root.wait_window(dialog)
    return {**settings, **result} if result else None


def run_window(folder, practice):
    import tkinter as tk
    from tkinter import messagebox, ttk

    root = tk.Tk()
    root.title(APP_NAME)
    root.resizable(False, False)
    settings = load_settings(folder)
    if not practice and not settings.get("api_key") and (settings.get("provider") or DEFAULT_PROVIDER) not in NO_KEY_PROVIDERS:
        root.withdraw()
        settings = first_run_dialog(root, settings)
        if settings is None:
            root.destroy()
            return 0
        write_private(folder / "settings.json", settings)
        root.deiconify()

    frame = ttk.Frame(root, padding=16)
    frame.grid()
    ttk.Label(frame, text=APP_NAME, font=("TkDefaultFont", 14, "bold")).grid(row=0, column=0, columnspan=2, sticky="w")
    headline = tk.StringVar(value="Starting the games...")
    ttk.Label(frame, textvariable=headline).grid(row=1, column=0, columnspan=2, sticky="w", pady=(4, 10))
    states = {}
    for i, name in enumerate(("web", "gateway", "mystery", "kitchen", "quiz")):
        ttk.Label(frame, text={"web": "Page", "gateway": "Accounts", "mystery": "Midnight Mansion", "kitchen": "Fridge Wars", "quiz": "Quiz Showdown"}[name]).grid(row=2 + i, column=0, sticky="w")
        states[name] = tk.StringVar(value="waiting")
        ttk.Label(frame, textvariable=states[name], width=12).grid(row=2 + i, column=1, sticky="w")
    buttons = ttk.Frame(frame)
    buttons.grid(row=8, column=0, columnspan=2, pady=(12, 0), sticky="we")
    open_button = ttk.Button(buttons, text="Open the arcade", state="disabled")
    open_button.grid(row=0, column=0, padx=(0, 6))
    settings_button = ttk.Button(buttons, text="Settings...")
    settings_button.grid(row=0, column=1, padx=6)
    ttk.Button(buttons, text="Stop and quit", command=lambda: close()).grid(row=0, column=2, padx=(6, 0))
    ttk.Label(frame, text="Closing this window stops the games.", foreground="#666").grid(row=9, column=0, columnspan=2, sticky="w", pady=(10, 0))

    arcade = Arcade(folder, settings, practice, on_change=lambda n, s: root.after(0, states[n].set, s))

    def boot():
        arcade.start()
        ok = arcade.wait_ready()
        root.after(0, booted, ok)

    def booted(ok):
        if ok:
            write_private(folder / "running.json", {"url": arcade.url, "pid": os.getpid()})
            headline.set(f"Ready at {arcade.url}")
            open_button.configure(state="normal", command=lambda: webbrowser.open(arcade.url))
            webbrowser.open(arcade.url)
        else:
            headline.set("A game did not start. See the logs folder.")
            messagebox.showerror(APP_NAME, f"A game did not start.\n\nDetails are in:\n{folder / 'logs'}")

    def change_settings():
        nonlocal settings
        updated = first_run_dialog(root, settings)
        if updated:
            settings = updated
            write_private(folder / "settings.json", settings)
            headline.set("Restarting with the new settings...")
            open_button.configure(state="disabled")
            arcade.settings = settings
            threading.Thread(target=lambda: (arcade.stop(), boot()), daemon=True).start()

    def close():
        headline.set("Stopping...")
        root.update_idletasks()
        arcade.stop()
        (folder / "running.json").unlink(missing_ok=True)
        root.destroy()

    settings_button.configure(command=change_settings)
    root.protocol("WM_DELETE_WINDOW", close)
    threading.Thread(target=boot, daemon=True).start()
    root.mainloop()
    return 0


# ---------------- Headless (tests, troubleshooting) ----------------

def smoke(url):
    """Sign up, play one step of each game, sign out. Returns a list of failures."""
    import http.cookiejar
    jar = http.cookiejar.CookieJar()
    opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))
    failures = []

    def call(method, path, body=None):
        data = json.dumps(body).encode() if body is not None else None
        request = urllib.request.Request(url + "/api/" + path, data=data, method=method, headers={"Content-Type": "application/json"})
        try:
            with opener.open(request, timeout=120) as reply:
                return reply.status, json.loads(reply.read() or b"{}")
        except urllib.error.HTTPError as error:
            return error.code, {}

    name = "smoke" + secrets.token_hex(3)
    password = "Smoke-" + secrets.token_hex(8)
    steps = [("register", lambda: call("POST", "auth/register", {"email": f"{name}@example.com", "username": name, "password": password, "password_again": password}), 201)]
    status, _ = steps[0][1]()
    if status != 201:
        return [f"register {status}"]
    status, game = call("POST", "games/mystery/games", {})
    if status != 200 or call("POST", f"games/mystery/games/{game.get('id')}/ask", {"suspect": "s1", "question": "Where were you?"})[0] != 200:
        failures.append("mystery")
    status, order = call("POST", "games/kitchen/orders", {"ingredients": ["cooked rice", "eggs", "spring onions", "frozen peas", "soy sauce"], "allergies": [], "servings": 2})
    if status != 202:
        failures.append(f"kitchen {status}")
    else:
        for _ in range(240):
            status, order = call("GET", f"games/kitchen/orders/{order['id']}")
            if order.get("status") not in ("queued", "cooking"):
                break
            time.sleep(1)
        if order.get("status") != "served":
            failures.append(f"kitchen {order.get('status')}")
    status, quiz = call("POST", "games/quiz/games", {"topic": "Space"})
    if status != 201 or call("POST", f"games/quiz/games/{quiz.get('id')}/answer", {"choice": 0})[0] != 200:
        failures.append("quiz")
    for game_name in ("mystery", "kitchen", "quiz"):
        if call("GET", f"leaderboard/{game_name}")[0] != 200:
            failures.append(f"leaderboard {game_name}")
    page = urllib.request.urlopen(url + "/", timeout=10).read().decode("utf-8", "replace")
    if "<div id=\"__nuxt\"" not in page and "__nuxt" not in page:
        failures.append("page")
    call("POST", "auth/logout", {})
    return failures


def run_headless(folder, practice, check, open_browser):
    settings = load_settings(folder)
    if not practice and not settings.get("api_key") and (settings.get("provider") or DEFAULT_PROVIDER) not in NO_KEY_PROVIDERS:
        print("No model key yet: start the launcher with its window once, or use --practice.", file=sys.stderr)
        return 2
    arcade = Arcade(folder, settings, practice, on_change=lambda n, s: print(f"{n}: {s}", flush=True))
    stop = threading.Event()
    signal.signal(signal.SIGTERM, lambda *_: stop.set())
    try:
        arcade.start()
        if not arcade.wait_ready():
            print("A service did not start. Logs: " + str(folder / "logs"), file=sys.stderr)
            return 1
        print(f"ready {arcade.url}", flush=True)
        if check:
            failures = smoke(arcade.url)
            print("check: " + ("PASS" if not failures else "FAIL " + ", ".join(failures)), flush=True)
            return 1 if failures else 0
        write_private(folder / "running.json", {"url": arcade.url, "pid": os.getpid()})
        if open_browser:
            webbrowser.open(arcade.url)
        while not stop.is_set():
            stop.wait(1)
        return 0
    except KeyboardInterrupt:
        return 0
    finally:
        arcade.stop()
        (folder / "running.json").unlink(missing_ok=True)


def main(argv=None):
    parser = argparse.ArgumentParser(description="Start the AI Arcade on this computer.")
    parser.add_argument("--headless", action="store_true", help="no window (for tests and troubleshooting)")
    parser.add_argument("--practice", action="store_true", help="use the free practice model (no key needed)")
    parser.add_argument("--check", action="store_true", help="with --headless: start, play one step of each game, stop")
    parser.add_argument("--no-browser", action="store_true")
    args = parser.parse_args(argv)
    folder = data_dir()
    running = None if args.check else already_running(folder)
    if running:
        if not args.no_browser:
            webbrowser.open(running)
        print(f"Already running at {running}")
        return 0
    if args.headless:
        return run_headless(folder, args.practice, args.check, not args.no_browser)
    return run_window(folder, args.practice)


if __name__ == "__main__":
    sys.exit(main())
