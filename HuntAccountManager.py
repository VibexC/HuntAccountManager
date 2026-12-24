from __future__ import annotations
import os, re, json, time, shutil, threading, urllib.request, urllib.error, subprocess, sys, hashlib, xml.etree.ElementTree as ET
from pathlib import Path
from datetime import datetime
import tkinter as tk
from tkinter import ttk, messagebox, filedialog, simpledialog
try:
    from PIL import Image, ImageTk
except Exception:
    Image = ImageTk = None

APP_NAME = "Hunt Account Manager"
APP_VERSION = "1.2.9"
STEAMID64_BASE = 76561197960265728
GAME_EXE_NAMES = {"hunt.exe", "huntgame.exe", "huntshowdown.exe"}


def app_data_root():
    """Use the existing Microsoft Store Python data folder where this user's
    Hunt backups already live. This keeps backup creation, listing, restore,
    deletion and metadata on exactly the same path. If that package folder is
    unavailable, fall back to the normal shared Windows Local AppData folder.
    """
    if os.name == "nt":
        user_profile = Path(os.environ.get("USERPROFILE", str(Path.home())))
        packages = user_profile / "AppData" / "Local" / "Packages"
        try:
            candidates = sorted(
                packages.glob("PythonSoftwareFoundation.Python*"),
                key=lambda p: p.name.lower()
            )
            for package in candidates:
                store_root = package / "LocalCache" / "Local" / "HuntAccountManager"
                store_userdata = store_root / "Userdata"
                # Prefer the package location that already contains this user's backups.
                if store_userdata.is_dir() and any(store_userdata.iterdir()):
                    return store_root
            if candidates:
                return candidates[0] / "LocalCache" / "Local" / "HuntAccountManager"
        except OSError:
            pass
        return user_profile / "AppData" / "Local" / "HuntAccountManager"
    return Path.home() / ".local" / "share" / "HuntAccountManager"


def steam_roots():
    roots = []
    candidates = [
        os.environ.get("PROGRAMFILES(X86)", ""),
        os.environ.get("PROGRAMFILES", ""),
        os.environ.get("LOCALAPPDATA", ""),
        r"C:\Program Files (x86)", r"C:\Program Files",
        r"D:\Steam", r"D:\Games\Steam", r"E:\Steam"
    ]
    for c in candidates:
        if c:
            p = Path(c)
            if p.name.lower() == "steam":
                roots.append(p)
            else:
                roots.extend([p / "Steam", p / "steam"])
    try:
        import winreg
        for hive in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
            for keypath in (r"Software\Valve\Steam", r"Software\WOW6432Node\Valve\Steam"):
                try:
                    with winreg.OpenKey(hive, keypath) as k:
                        val, _ = winreg.QueryValueEx(k, "SteamPath")
                        roots.append(Path(val))
                except OSError:
                    pass
    except Exception:
        pass
    unique = []
    seen = set()
    for p in roots:
        try:
            q = p.expanduser().resolve()
            if q.exists() and q not in seen:
                seen.add(q); unique.append(q)
        except Exception:
            pass
    return unique


def parse_vdf_objects(text: str):
    """Small Valve KeyValues block parser for loginusers.vdf."""
    tokens = re.findall(r'"((?:\\.|[^"\\])*)"|([{}])', text)
    values = []
    for quoted, brace in tokens:
        values.append(("s", quoted.replace('\\"', '"').replace('\\\\', '\\')) if brace == "" else (brace, brace))
    stack = [{}]
    pending = None
    for typ, val in values:
        if typ == "s":
            if pending is None:
                pending = val
            else:
                stack[-1][pending] = val
                pending = None
        elif typ == "{":
            key = pending
            pending = None
            obj = {}
            if key is not None:
                stack[-1][key] = obj
            stack.append(obj)
        elif typ == "}":
            if len(stack) > 1:
                stack.pop()
            pending = None
    return stack[0]


def discover_accounts(root: Path):
    f = root / "config" / "loginusers.vdf"
    if not f.exists():
        return []
    try:
        parsed = parse_vdf_objects(f.read_text(encoding="utf-8", errors="replace"))
        users = parsed.get("users", {})
        result = []
        if isinstance(users, dict):
            for sid, info in users.items():
                if not isinstance(info, dict) or not str(sid).isdigit():
                    continue
                result.append({
                    "steamid": str(sid),
                    "account": info.get("AccountName", "Unknown account"),
                    "persona": info.get("PersonaName", info.get("AccountName", "Unknown account")),
                    "most_recent": str(info.get("MostRecent", "0")) == "1",
                    "last_login": str(info.get("TimestampLastLogin", "")),
                })
        return sorted(result, key=lambda x: (not x["most_recent"], x["persona"].lower()))
    except Exception:
        return []


def find_game(root: Path):
    candidates = [root / "steamapps" / "common" / "Hunt Showdown 1896" / "USER" / "Profiles" / "default"]
    lf = root / "steamapps" / "libraryfolders.vdf"
    if lf.exists():
        try:
            text = lf.read_text(encoding="utf-8", errors="replace")
            for m in re.finditer(r'"path"\s*"([^"]+)"', text):
                lib = Path(m.group(1).replace('\\\\', '\\'))
                candidates.append(lib / "steamapps" / "common" / "Hunt Showdown 1896" / "USER" / "Profiles" / "default")
            # Older libraryfolders.vdf format: "1" "D:\\SteamLibrary"
            for m in re.finditer(r'"\d+"\s*"([A-Za-z]:\\\\[^\"]+)"', text):
                lib = Path(m.group(1).replace('\\\\', '\\'))
                candidates.append(lib / "steamapps" / "common" / "Hunt Showdown 1896" / "USER" / "Profiles" / "default")
        except Exception:
            pass
    for p in candidates:
        if p.exists():
            return p
    # Return conventional path for a useful not-found status; never create it automatically.
    return candidates[0]


def hunt_running():
    if os.name != "nt":
        return False
    try:
        out = subprocess.check_output(["tasklist", "/FO", "CSV", "/NH"], text=True, stderr=subprocess.DEVNULL)
        return any(name in out.lower() for name in GAME_EXE_NAMES)
    except Exception:
        return False


class HuntAccountManager:
    def __init__(self, window, steam_root):
        # Keep the Tk window separate from the filesystem Steam path.
        self.root = window
        self.steam_root = Path(steam_root)
        self.accounts = discover_accounts(self.steam_root)
        self.selected_sid = None
        self.profile_file = find_game(self.steam_root)
        self.data_root = app_data_root()
        self.userdata_root = self.data_root / "Userdata"
        self.config_file = self.data_root / "settings.json"
        self.log_file = self.data_root / "logs" / "application.log"
        self.data_root.mkdir(parents=True, exist_ok=True)
        self.userdata_root.mkdir(parents=True, exist_ok=True)
        (self.data_root / "logs").mkdir(parents=True, exist_ok=True)
        self.settings = self.load_settings()
        self.auto_enabled = self.settings.get("automatic_monitoring", True)
        self.hidden_accounts = set(str(x) for x in self.settings.get("hidden_steam_accounts", []))
        self.show_hidden_accounts = bool(self.settings.get("show_hidden_steam_accounts", False))
        self.last_account = None
        self.pending_account = None
        self.pending_since = 0
        self.initialized_monitor = False
        self.avatar_refs = []
        self.avatar_photos = {}
        self.avatar_cache = self.data_root / "AvatarCache"
        self.avatar_cache.mkdir(parents=True, exist_ok=True)
        self.avatar_request_id = 0
        self.deferred_switch = False
        self.build_ui()
        self.refresh_accounts(initial=True)
        self.log(f"Started {APP_NAME} {APP_VERSION}")
        self.log(f"Steam: {self.steam_root}")
        self.log(f"Hunt userdata folder: {self.profile_file}")
        self.log(f"Backup storage folder: {self.userdata_root}")
        self.root.after(1500, self.monitor_tick)

    def load_settings(self):
        try:
            return json.loads(self.config_file.read_text(encoding="utf-8"))
        except Exception:
            return {}

    def save_settings(self):
        self.settings["automatic_monitoring"] = bool(self.auto_var.get())
        self.settings["hidden_steam_accounts"] = sorted(self.hidden_accounts)
        self.settings["show_hidden_steam_accounts"] = bool(self.show_hidden_var.get()) if hasattr(self, "show_hidden_var") else self.show_hidden_accounts
        self.config_file.write_text(json.dumps(self.settings, indent=2), encoding="utf-8")

    def log(self, msg):
        line = f"[{datetime.now():%Y-%m-%d %H:%M:%S}] {msg}"
        try:
            with self.log_file.open("a", encoding="utf-8") as f: f.write(line + "\n")
        except Exception: pass
        if hasattr(self, "log_text"):
            self.log_text.configure(state="normal")
            self.log_text.insert("end", line + "\n")
            self.log_text.see("end")
            self.log_text.configure(state="disabled")

    def build_ui(self):
        """Build the modern dashboard shown in the v1.1.5 README preview."""
        self.root.title(f"{APP_NAME}  |  v{APP_VERSION}")
        self.root.geometry("1536x1024")
        self.root.minsize(1120, 780)
        self.root.configure(bg="#0b1118")
        style = ttk.Style()
        try: style.theme_use("clam")
        except Exception: pass
        style.configure("TFrame", background="#0b1118")
        style.configure("Panel.TFrame", background="#111b25", relief="flat")
        style.configure("TLabel", background="#0b1118", foreground="#eaf0f7", font=("Segoe UI", 10))
        style.configure("Muted.TLabel", background="#0b1118", foreground="#a7b5c5", font=("Segoe UI", 9))
        style.configure("Header.TLabel", background="#0b1118", foreground="#f4f7fb", font=("Segoe UI", 19, "bold"))
        style.configure("TButton", font=("Segoe UI", 10), padding=(12, 8), background="#243748", foreground="#f5f8fc")
        style.map("TButton", background=[("active", "#34516a"), ("disabled", "#202b36")])
        style.configure("Accent.TButton", background="#a8323c", foreground="white")
        style.map("Accent.TButton", background=[("active", "#c3444d")])
        style.configure("Small.TCheckbutton", background="#111b25", foreground="#d7e1eb", font=("Segoe UI", 9))

        top = ttk.Frame(self.root, padding=(24, 16, 24, 8)); top.pack(fill="x")
        ttk.Label(top, text="HUNT ACCOUNT MANAGER", style="Header.TLabel").pack(anchor="w")

        body = ttk.Frame(self.root, padding=(22, 8, 22, 10)); body.pack(fill="both", expand=True)
        accounts_panel = tk.Frame(body, bg="#111b25", highlightthickness=1, highlightbackground="#294052", padx=12, pady=10)
        accounts_panel.pack(fill="x")
        account_heading = tk.Frame(accounts_panel, bg="#111b25")
        account_heading.pack(fill="x", pady=(0, 8))
        self.accounts_heading = tk.Label(account_heading, text="STEAM ACCOUNTS", bg="#111b25", fg="#f2f6fb", font=("Segoe UI", 10, "bold"))
        self.accounts_heading.pack(side="left")
        ttk.Button(account_heading, text="⟳  Refresh", command=self.refresh_accounts).pack(side="right")
        self.tile_frame = tk.Frame(accounts_panel, bg="#111b25")
        self.tile_frame.pack(fill="x", expand=True)
        self.tile_widgets = {}; self.tile_avatar_labels = {}
        self.tree = None
        self.root.bind("<Configure>", self._reflow_tiles)

        info_row = tk.Frame(body, bg="#111b25", highlightthickness=1, highlightbackground="#294052", padx=14, pady=12)
        info_row.pack(fill="x", pady=(12, 0))
        selected = tk.Frame(info_row, bg="#111b25"); selected.pack(side="left", fill="both", expand=True, padx=(0, 16))
        tk.Label(selected, text="STEAM ACCOUNT · SELECTED ACCOUNT", bg="#111b25", fg="#f2f6fb", font=("Segoe UI", 10, "bold")).pack(anchor="w", pady=(0, 8))
        self.account_detail = tk.StringVar(value="Select an account to view its backup status.")
        tk.Label(selected, textvariable=self.account_detail, bg="#111b25", fg="#d5e0eb", justify="left", anchor="w", font=("Segoe UI", 10)).pack(side="left", fill="x", expand=True)
        current = tk.Frame(info_row, bg="#172535", padx=14, pady=12); current.pack(side="right", fill="y")
        tk.Label(current, text="CURRENT LOGGED-IN ACCOUNT", bg="#172535", fg="#f2f6fb", font=("Segoe UI", 10, "bold")).pack(anchor="w", pady=(0, 8))
        self.current_label = tk.StringVar(value="Detecting Steam session…")
        tk.Label(current, textvariable=self.current_label, bg="#172535", fg="#d5e0eb", justify="left", anchor="nw", wraplength=350, font=("Segoe UI", 10)).pack(anchor="w")

        actions = tk.Frame(body, bg="#111b25", highlightthickness=1, highlightbackground="#294052", padx=14, pady=12)
        actions.pack(fill="x", pady=(12, 0))
        tk.Label(actions, text="USERDATA ACTIONS", bg="#111b25", fg="#f2f6fb", font=("Segoe UI", 10, "bold")).pack(anchor="w", pady=(0, 9))
        button_row = tk.Frame(actions, bg="#111b25"); button_row.pack(fill="x")
        # Consistent high-contrast action buttons: destructive actions red,
        # non-destructive backup/location actions blue-grey.
        action_buttons = [
            ("⇄  Switch Account", self.switch_account, "#a8323c", "#c3444d"),
            ("⬇  Backup selected account", self.manual_backup, "#c87824", "#e18d32"),
            ("⟲  Restore selected account", self.manual_restore, "#287a45", "#369b5b"),
            ("▤  Override userdata…", self.override_userdata, "#a8323c", "#c3444d"),
            ("▱  Locate Hunt userdata folder…", self.locate_userdata, "#294f6b", "#356789"),
            ("📂  Open selected backup folder", self.open_selected_backup_folder, "#294f6b", "#356789"),
            ("⇧  Import backup…", self.import_backup, "#294f6b", "#356789"),
        ]
        for label, command, normal, hover in action_buttons:
            button = tk.Button(button_row, text=label, command=command,
                               bg=normal, activebackground=hover, fg="#ffffff",
                               activeforeground="#ffffff", relief="flat", bd=0,
                               padx=16, pady=10, cursor="hand2",
                               font=("Segoe UI", 10, "bold"),
                               highlightthickness=1, highlightbackground="#496276")
            button.pack(side="left", padx=(0, 10), pady=2)
            button.bind("<Enter>", lambda _e, b=button, c=hover: b.configure(bg=c))
            button.bind("<Leave>", lambda _e, b=button, c=normal: b.configure(bg=c))

        monitor = tk.Frame(body, bg="#111b25", highlightthickness=1, highlightbackground="#294052", padx=12, pady=8)
        monitor.pack(fill="x", pady=(10, 0))
        self.auto_var = tk.BooleanVar(value=self.auto_enabled)
        ttk.Checkbutton(monitor, text="Automatic account monitoring", variable=self.auto_var, command=self.on_auto_toggle, style="Small.TCheckbutton").pack(side="left", anchor="w")
        self.delete_backup_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(monitor, text="Delete selected account backup", variable=self.delete_backup_var, command=self.delete_selected_backup, style="Small.TCheckbutton").pack(side="left", anchor="w", padx=(22, 0))
        # Keep the visibility control fully initialized before the first account refresh.
        self.hide_selected_var = tk.BooleanVar(value=False)
        self.hide_selected_text = tk.StringVar(value="Hide selected Steam account")
        ttk.Checkbutton(monitor, textvariable=self.hide_selected_text, variable=self.hide_selected_var, command=self.toggle_selected_hidden, style="Small.TCheckbutton").pack(side="left", anchor="w", padx=(22, 0))
        self.show_hidden_var = tk.BooleanVar(value=self.show_hidden_accounts)
        ttk.Checkbutton(monitor, text="Show all hidden Steam accounts", variable=self.show_hidden_var, command=self.toggle_show_hidden, style="Small.TCheckbutton").pack(side="left", anchor="w", padx=(18, 0))
        tk.Label(monitor, text="ⓘ  Restores and overrides create safety copies · Passwords are never stored", bg="#111b25", fg="#9eafbf", font=("Segoe UI", 9)).pack(side="right")

        footer = tk.Frame(self.root, bg="#111b25", highlightthickness=1, highlightbackground="#294052", padx=14, pady=9)
        footer.pack(fill="x", padx=22, pady=(0, 10))
        self.status_var = tk.StringVar(value="Ready")
        self.footer_status = tk.Label(footer, textvariable=self.status_var, bg="#111b25", fg="#b9c8d7", anchor="w", font=("Segoe UI", 9))
        self.footer_status.pack(side="left", fill="x", expand=True)
        github_button = tk.Button(footer, text="GitHub ↗", command=lambda: self.open_github_page(),
                                  bg="#243748", activebackground="#34516a", fg="#ffffff",
                                  activeforeground="#ffffff", relief="flat", bd=0,
                                  padx=14, pady=6, cursor="hand2", font=("Segoe UI", 9, "bold"))
        github_button.pack(side="right", padx=(12, 0))
        # Keep the existing logging backend without taking space from the dashboard.
        self.log_text = tk.Text(self.root, height=1, bg="#090d12", fg="#aeb7c5", relief="flat", font=("Consolas", 8), state="disabled")

    def open_github_page(self):
        url = "https://github.com/VibexC/HuntAccountManager"
        try:
            import webbrowser
            webbrowser.open(url)
        except Exception as exc:
            messagebox.showerror(APP_NAME, f"Could not open GitHub page:\n{url}\n\n{exc}")

    def _reflow_tiles(self, _event=None):
        """Six-column dashboard tiles at 1536px; wrap cleanly at narrower widths."""
        if not hasattr(self, "tile_widgets"):
            return
        width = max(600, self.tile_frame.winfo_width() or self.root.winfo_width() - 90)
        card_width = 190
        columns = max(1, width // (card_width + 10))
        for index, sid in enumerate(self.tile_widgets):
            card = self.tile_widgets[sid]
            card.grid_configure(row=index // columns, column=index % columns, padx=5, pady=5, sticky="n")
        for col in range(columns):
            self.tile_frame.grid_columnconfigure(col, weight=1, uniform="account_tiles")

    def toggle_selected_hidden(self):
        account = self.selected_account()
        if not account:
            self.hide_selected_var.set(False)
            messagebox.showinfo(APP_NAME, "Select a Steam account first.")
            return
        sid = str(account["steamid"])
        if self.hide_selected_var.get():
            self.hidden_accounts.add(sid)
            self.log(f"Hidden Steam account {sid} ({account['persona']})")
            self.save_settings()
            self.refresh_accounts()
        else:
            self.hidden_accounts.discard(sid)
            self.log(f"Unhidden Steam account {sid} ({account['persona']})")
            self.save_settings()
            self.refresh_accounts()

    def toggle_show_hidden(self):
        self.show_hidden_accounts = bool(self.show_hidden_var.get())
        self.save_settings()
        self.refresh_accounts()

    def delete_selected_backup(self):
        if not self.delete_backup_var.get():
            return
        account = self.selected_account()
        if not account:
            self.delete_backup_var.set(False)
            messagebox.showinfo(APP_NAME, "Select an account first.")
            return
        folder = self.userdata_root / account["steamid"]
        backups = [p for p in folder.iterdir() if p.is_dir() and (p.name == "default" or p.name.startswith("default_"))] if folder.exists() else []
        if not backups:
            self.delete_backup_var.set(False)
            messagebox.showinfo(APP_NAME, "No backups exist for this account.")
            return
        names = "\n".join(p.name for p in backups)
        if not messagebox.askyesno("Delete backups?", f"Permanently delete ALL {len(backups)} backup folder(s) for {account['persona']}?\n\n{names}\n\nThis cannot be undone.", icon="warning"):
            self.delete_backup_var.set(False); return
        try:
            for item in backups: shutil.rmtree(item)
            self.log(f"Deleted {len(backups)} backup(s) for {account['steamid']}")
            self.status_var.set(f"Deleted backups for {account['persona']}")
            self.delete_backup_var.set(False)
            self.refresh_accounts()
        except Exception as exc:
            self.delete_backup_var.set(False)
            messagebox.showerror(APP_NAME, f"Could not delete backups: {exc}")

    def open_selected_backup_folder(self):
        """Open the selected Steam account's backup directory in File Explorer."""
        account = self.selected_account()
        if not account:
            messagebox.showinfo(APP_NAME, "Select a Steam account first.")
            return
        folder = self.userdata_root / account["steamid"]
        folder.mkdir(parents=True, exist_ok=True)
        self.log(f"Opening backup folder for {account['steamid']}: {folder}")
        try:
            if os.name == "nt":
                os.startfile(str(folder))
            elif sys.platform == "darwin":
                subprocess.Popen(["open", str(folder)])
            else:
                subprocess.Popen(["xdg-open", str(folder)])
        except Exception as exc:
            self.log(f"Could not open backup folder {folder}: {exc}")
            messagebox.showerror(APP_NAME, f"Could not open backup folder:\\n{folder}\\n\\n{exc}")

    def import_backup(self):
        """Import an existing backup folder for the currently selected Steam account."""
        account = self.selected_account()
        if not account:
            messagebox.showinfo(APP_NAME, "Select a Steam account first.")
            return
        if hunt_running():
            messagebox.showwarning(APP_NAME, "Close Hunt: Showdown before importing a backup.")
            return
        source = filedialog.askdirectory(
            parent=self.root,
            title=f"Select backup folder to import for {account['persona']}"
        )
        if not source:
            return
        source = Path(source)
        if not source.is_dir() or not any(p.is_file() for p in source.rglob("*")):
            messagebox.showerror(APP_NAME, "The selected folder does not contain any files.")
            return
        account_dir = self.userdata_root / account["steamid"]
        account_dir.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        destination = account_dir / f"default_imported_{stamp}"
        temporary = account_dir / f"{destination.name}.partial"
        try:
            shutil.copytree(source, temporary)
            file_count = sum(1 for p in temporary.rglob("*") if p.is_file())
            total_bytes = sum(p.stat().st_size for p in temporary.rglob("*") if p.is_file())
            if not file_count or not total_bytes:
                shutil.rmtree(temporary, ignore_errors=True)
                raise RuntimeError("The imported backup is empty after copying.")
            os.replace(temporary, destination)
            self._record_backup_metadata(account["steamid"], destination, file_count, total_bytes, "import")
            self.log(f"Imported backup for {account['steamid']}: {file_count} files, {total_bytes} bytes <- {source} -> {destination}")
            self.status_var.set(f"Imported backup for {account['persona']}")
            self.refresh_accounts()
            messagebox.showinfo(APP_NAME, f"Backup imported successfully.\\n\\nAccount: {account['persona']}\\nFiles: {file_count}\\nSize: {total_bytes:,} bytes")
        except Exception as exc:
            shutil.rmtree(temporary, ignore_errors=True)
            self.log(f"Backup import failed for {account['steamid']}: {exc}")
            messagebox.showerror(APP_NAME, f"Could not import backup:\\n{exc}")

    def on_auto_toggle(self):
        self.save_settings()
        self.log("Automatic monitoring " + ("enabled" if self.auto_var.get() else "disabled"))

    def current_account(self):
        """Resolve the logged-in Steam user from Steam's live ActiveProcess registry key.
        loginusers.vdf MostRecent is only a fallback because it can be stale with multiple accounts.
        """
        fresh = discover_accounts(self.steam_root)
        try:
            import winreg
            key_path = r"Software\Valve\Steam\ActiveProcess"
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key_path) as key:
                account_id, _ = winreg.QueryValueEx(key, "ActiveUser")
            account_id = int(account_id)
            if account_id:
                steamid64 = str(STEAMID64_BASE + account_id)
                match = next((a for a in fresh if a["steamid"] == steamid64), None)
                if match:
                    match["detection_source"] = "Steam live session"
                    return match
                self.log(f"Steam ActiveProcess reports account ID {account_id}, but it is not in loginusers.vdf")
        except FileNotFoundError:
            pass
        except OSError:
            pass
        except Exception as exc:
            self.log(f"Live Steam account detection failed: {exc}")
        # Fallback is deliberately identified as uncertain; do not pretend MostRecent is live proof.
        for a in fresh:
            if a["most_recent"]:
                a["detection_source"] = "MostRecent fallback (not verified live)"
                return a
        return None

    def switch_account(self):
        """Switch using Steam's own remembered credentials; never stores passwords here."""
        account = self.selected_account()
        if not account:
            messagebox.showwarning(APP_NAME, "Select a Steam account first.")
            return
        if os.name != "nt":
            messagebox.showerror(APP_NAME, "Steam account switching is supported on Windows only.")
            return
        steam_exe = self.steam_root / "steam.exe"
        if not steam_exe.exists():
            messagebox.showerror(APP_NAME, f"steam.exe was not found at {steam_exe}")
            return
        if not messagebox.askyesno(APP_NAME, f"Switch Steam to {account['persona']} ({account['account']})?\n\nSteam will close and restart. This uses credentials already remembered by Steam; Hunt Account Manager will not save your password. Steam Guard may still be requested."):
            return
        try:
            import winreg
            active_before = self.current_account()
            if active_before and active_before["steamid"] != account["steamid"]:
                if hunt_running():
                    messagebox.showwarning(APP_NAME, "Close Hunt: Showdown before switching accounts. The current profile must be backed up before Steam changes users.")
                    return
                if active_before.get("detection_source") != "Steam live session":
                    if not messagebox.askyesno(APP_NAME, "Steam's live active-account value is unavailable. The app cannot safely identify which account owns the current Hunt folder. Switch anyway WITHOUT an automatic pre-switch backup?"):
                        return
                    self.log("Pre-switch backup skipped because the active Steam account was not verified by ActiveProcess.")
                else:
                    saved = self.safe_backup_current(active_before["steamid"], "pre_switch")
                    if not saved and not messagebox.askyesno(APP_NAME, "The current account's Hunt userdata could not be backed up (missing or empty folder). Switch anyway?"):
                        return
                    if saved:
                        self.log(f"Pre-switch backup completed for {active_before['steamid']} before switching to {account['steamid']}")
            elif not active_before:
                if not messagebox.askyesno(APP_NAME, "The currently logged-in Steam account could not be verified. Switch anyway WITHOUT an automatic pre-switch backup?"):
                    return
            # Preserve the selected login name for Steam's own sign-in flow.
            subprocess.run([str(steam_exe), "-shutdown"], check=False, timeout=20, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            deadline = time.time() + 25
            while time.time() < deadline:
                try:
                    running = subprocess.run(["tasklist", "/FI", "IMAGENAME eq steam.exe", "/NH"], capture_output=True, text=True, timeout=5).stdout.lower()
                    if "steam.exe" not in running:
                        break
                except Exception:
                    break
                time.sleep(1)
            with winreg.CreateKey(winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam") as key:
                winreg.SetValueEx(key, "AutoLoginUser", 0, winreg.REG_SZ, account["account"])
            subprocess.Popen([str(steam_exe)], cwd=str(self.steam_root))
            self.log(f"Requested Steam switch to {account['persona']} ({account['steamid']}); Steam handles remembered credentials and Steam Guard.")
            self.status_var.set(f"Restarting Steam for {account['persona']}…")
            self.root.after(7000, self.refresh_accounts)
        except Exception as exc:
            self.log(f"Steam account switch failed: {exc}")
            messagebox.showerror(APP_NAME, f"Could not switch Steam account:\n{exc}")

    def selected_account(self):
        return next((a for a in self.accounts if a["steamid"] == self.selected_sid), None)

    def select_account(self, sid):
        self.selected_sid = sid
        if hasattr(self, "hide_selected_var"):
            is_hidden = str(sid) in self.hidden_accounts
            self.hide_selected_var.set(is_hidden)
            if hasattr(self, "hide_selected_text"):
                self.hide_selected_text.set(
                    "Unhide selected Steam account" if is_hidden
                    else "Hide selected Steam account"
                )
        for key, card in self.tile_widgets.items():
            account = next((a for a in self.accounts if a["steamid"] == key), None)
            is_active = bool(account and self.current_account() and self.current_account()["steamid"] == key)
            card.configure(bg="#101820", highlightbackground="#55d68b" if is_active else ("#7ba7e8" if key == sid else "#273543"))
            for child in card.winfo_children():
                try: child.configure(bg="#101820")
                except Exception: pass
        self.on_select()

    def refresh_accounts(self, initial=False):
        previous_selection = self.selected_sid
        self.accounts = discover_accounts(self.steam_root)
        for child in self.tile_frame.winfo_children():
            child.destroy()
        self.tile_widgets = {}
        self.tile_avatar_labels = {}
        current = self.current_account()
        visible_accounts = self.accounts if self.show_hidden_var.get() else [a for a in self.accounts if str(a["steamid"]) not in self.hidden_accounts]
        if hasattr(self, "accounts_heading"):
            hidden_count = sum(1 for a in self.accounts if str(a["steamid"]) in self.hidden_accounts)
            suffix = f" · {hidden_count} hidden" if hidden_count else ""
            self.accounts_heading.configure(text=f"STEAM ACCOUNTS ({len(visible_accounts)}){suffix}")
        for a in visible_accounts:
            sid = a["steamid"]
            account_folder = self.userdata_root / str(sid)
            backup = self.latest_backup_path(sid)
            has_backup = backup.is_dir() and any(f.is_file() for f in backup.rglob("*"))
            has_backup_folder = account_folder.is_dir()
            is_active = bool(current and current["steamid"] == sid)
            status = "NO BACKUP FOLDER" if not has_backup_folder else ("ACTIVE" if is_active else ("BACKUP SAVED" if has_backup else "NO BACKUP YET"))
            status_color = "#55d878" if status in ("ACTIVE", "BACKUP SAVED") else "#f05b60"
            card = tk.Frame(self.tile_frame, bg="#101923", width=190, height=184,
                            highlightthickness=2,
                            highlightbackground="#55d878" if is_active else ("#7ba7e8" if sid == previous_selection else "#2b4052"))
            card.grid(row=0, column=0, padx=5, pady=5, sticky="n")
            card.pack_propagate(False)
            avatar = tk.Label(card, text="?", bg="#202c3a", fg="#eaf0f7", font=("Segoe UI", 32, "bold"), anchor="center")
            avatar.place(x=35, y=9, width=120, height=78)
            self.tile_avatar_labels[sid] = avatar
            cached_tile = self.avatar_photos.get(sid + "_tile")
            if cached_tile is not None:
                avatar.configure(image=cached_tile, text="")
                avatar.image = cached_tile
            account_label = tk.Label(card, text=a["account"], bg="#101923", fg="#dce4ed", font=("Segoe UI", 8), wraplength=174, justify="center")
            account_label.place(x=6, y=91, width=174, height=20)
            # Backup-folder status is shown directly beneath the Steam account name.
            status_label = tk.Label(card, text=status, bg="#101923", fg=status_color, font=("Segoe UI", 8, "bold"))
            status_label.place(x=6, y=111, width=174, height=18)
            persona_label = tk.Label(card, text=a["persona"], bg="#101923", fg="#f5f7fa", font=("Segoe UI", 10, "bold"), wraplength=174, justify="center")
            persona_label.place(x=6, y=132, width=174, height=24)
            for widget in (card, avatar, account_label, persona_label, status_label):
                widget.bind("<Button-1>", lambda e, account_id=sid: self.select_account(account_id))
            self.tile_widgets[sid] = card
            self.load_avatar(a)
        self._reflow_tiles()
        if current:
            self.current_label.set(f"Account: {current['persona']}\nSteam username: {current['account']}\nSteamID64: {current['steamid']}")
        else:
            self.current_label.set("No verified active Steam account detected\nSteam may not expose an active session yet.")
        if not initial:
            self.log(f"Account list refreshed ({len(self.accounts)} account(s))")
        visible_ids = {str(a["steamid"]) for a in visible_accounts}
        target = previous_selection if previous_selection and previous_selection in visible_ids else (current["steamid"] if current and str(current["steamid"]) in visible_ids else (visible_accounts[0]["steamid"] if visible_accounts else None))
        if target:
            self.select_account(target)
        else:
            self.selected_sid = None
            self.hide_selected_var.set(False)
            self.account_detail.set("No visible Steam account selected. Enable 'Show all hidden Steam accounts' to display hidden accounts.")
            self.on_select()
        active_text = f"Steam: Detected · {current['persona']}" if current else "Steam: active account not verified"
        monitor_text = "Monitoring: Active" if self.auto_var.get() else "Monitoring: Off"
        self.status_var.set(f"●  {monitor_text}     |     {active_text}     |     Hunt userdata: {self.profile_file}")

    def locate_userdata(self):
        chosen = filedialog.askdirectory(title=r"Select the Hunt Profiles\default folder", initialdir=str(self.profile_file.parent) if self.profile_file.parent.exists() else str(self.steam_root))
        if not chosen: return
        selected = Path(chosen)
        if selected.name.lower() != "default" and not messagebox.askyesno(APP_NAME, "The selected folder is not named 'default'. Use it anyway?"):
            return
        if not selected.is_dir():
            messagebox.showerror(APP_NAME, "Please select the default userdata folder, not a file.")
            return
        self.profile_file = selected
        self.settings["hunt_profile_dir"] = str(selected)
        self.settings.pop("hunt_profile_file", None)
        self.save_settings()
        self.log(f"Hunt userdata folder set to: {selected}")
        self.status_var.set(f"Hunt userdata folder: {selected}")

    def override_userdata(self):
        account = self.selected_account()
        if not account:
            messagebox.showinfo(APP_NAME, "Select the account whose saved userdata should be applied."); return
        if hunt_running():
            messagebox.showwarning(APP_NAME, "Close Hunt: Showdown completely before overriding userdata."); return
        account_backup_root = self.userdata_root / str(account["steamid"])
        source = self.latest_backup_path(account["steamid"])
        self.log(f"OVERRIDE PATH CHECK: data_root={self.data_root.resolve()}; userdata_root={self.userdata_root.resolve()}; account_root={account_backup_root.resolve()}; selected_source={source.resolve()}")
        if not source.is_dir() or not any(x.is_file() for x in source.rglob("*")):
            messagebox.showerror(APP_NAME, f"No usable folder backup exists for {account['persona']}.\nChecked: {account_backup_root}\nExpected latest backup: {source}"); return
        destination = self.profile_file
        if not destination.parent.exists():
            messagebox.showerror(APP_NAME, f"Hunt Profiles folder not found: {destination.parent}\nUse Locate Hunt userdata folder first."); return
        warning = (f"You are about to replace the live Hunt userdata folder with the backup for:\n\n{account['persona']} ({account['account']})\nSteamID64: {account['steamid']}\n\nDestination: {destination}\n\nThe current folder will be copied to SafetyBackups first. This may overwrite another user's data.")
        if not messagebox.askyesno("Confirm override — 1 of 2", warning, icon="warning"): return
        typed = simpledialog.askstring("Confirm override — 2 of 2", "Type exactly OVERWRITE to continue:", parent=self.root)
        if typed != "OVERWRITE":
            messagebox.showinfo(APP_NAME, "Override cancelled. No data was changed."); return
        try:
            safety = "No previous folder existed"
            if destination.is_dir():
                safety_dir = self.data_root / "SafetyBackups" / datetime.now().strftime("%Y%m%d")
                safety_dir.mkdir(parents=True, exist_ok=True)
                safety = safety_dir / f"override_{datetime.now():%H%M%S}_{account['steamid']}_default"
                shutil.copytree(destination, safety)
            temp = destination.with_name(destination.name + ".ham_tmp")
            if temp.exists(): shutil.rmtree(temp)
            shutil.copytree(source, temp)
            if destination.exists(): shutil.rmtree(destination)
            os.replace(temp, destination)
            self.log(f"OVERRIDE: applied folder backup {source} to {destination}; safety={safety}")
            self.status_var.set(f"Overrode live userdata with {account['persona']} backup")
            messagebox.showinfo(APP_NAME, f"Override completed for {account['persona']}.\nSafety backup: {safety}")
        except Exception as exc:
            self.log(f"Override failed: {exc}"); messagebox.showerror(APP_NAME, f"Override failed:\n{exc}")

    def backup_path(self, steamid):
        return self.userdata_root / steamid / "default"

    def latest_backup_path(self, steamid):
        """Return the newest non-empty backup folder for a Steam account.

        Supports the original `default` folder and timestamped `default_*`
        backups. Missing, malformed, or legacy date metadata is handled by
        backup_created_epoch(), which falls back to the folder modification
        time and finally a stable epoch value.
        """
        account_dir = self.userdata_root / str(steamid)
        if not account_dir.is_dir():
            return self.backup_path(str(steamid))

        candidates = []
        try:
            for path in account_dir.iterdir():
                if not path.is_dir():
                    continue
                if path.name != "default" and not path.name.startswith("default_"):
                    continue
                try:
                    if any(item.is_file() for item in path.rglob("*")):
                        candidates.append(path)
                except OSError:
                    continue
        except OSError:
            return self.backup_path(str(steamid))

        if not candidates:
            return self.backup_path(str(steamid))

        # Stable tie-breaker ensures deterministic selection for equal dates.
        candidates.sort(
            key=lambda path: (self.backup_created_epoch(str(steamid), path), path.name),
            reverse=True,
        )
        return candidates[0]

    def _backup_meta_file(self, steamid):
        return self.userdata_root / steamid / "backup_metadata.json"

    def _read_backup_metadata(self, steamid):
        try:
            return json.loads(self._backup_meta_file(steamid).read_text(encoding="utf-8"))
        except Exception:
            return {}

    def backup_created_epoch(self, steamid, backup_path):
        """Return a comparable Unix timestamp; never compare naive/aware datetimes.

        New metadata stores an epoch number. Legacy ISO timestamps are accepted,
        but malformed or timezone-mismatched values fall back to the folder mtime.
        A fixed epoch fallback keeps sorting deterministic if filesystem metadata
        is also unavailable.
        """
        try:
            meta = self._read_backup_metadata(steamid)
            entry = meta.get(backup_path.name, {})
            epoch = entry.get("created_at_epoch")
            if epoch is not None:
                value = float(epoch)
                if value > 0:
                    return value
            created = entry.get("created_at")
            if created:
                parsed = datetime.fromisoformat(str(created).replace("Z", "+00:00"))
                # timestamp() handles both naive local time and aware offsets.
                value = parsed.timestamp()
                if value > 0:
                    return value
        except (TypeError, ValueError, OverflowError, OSError):
            pass
        try:
            value = float(backup_path.stat().st_mtime)
            if value > 0:
                return value
        except (OSError, ValueError, OverflowError):
            pass
        return 1.0  # deterministic default for legacy/corrupt date metadata

    def backup_created_at(self, steamid, backup_path):
        """Return a local display datetime from the normalized epoch value."""
        try:
            return datetime.fromtimestamp(self.backup_created_epoch(steamid, backup_path)).astimezone()
        except (OSError, OverflowError, ValueError):
            # Stable, readable default instead of failing application startup.
            return datetime.fromtimestamp(1).astimezone()

    def _record_backup_metadata(self, steamid, backup_path, file_count, total_bytes, reason):
        meta = self._read_backup_metadata(steamid)
        meta[backup_path.name] = {
            "created_at_epoch": time.time(),
            "created_at": datetime.now().astimezone().isoformat(timespec="seconds"),
            "files": int(file_count),
            "bytes": int(total_bytes),
            "reason": reason,
        }
        target = self._backup_meta_file(steamid)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(meta, indent=2), encoding="utf-8")

    def load_avatar(self, account):
        """Load cached avatar immediately; fetch missing/stale public avatars asynchronously."""
        sid = account["steamid"]
        tile_label = self.tile_avatar_labels.get(sid)
        if Image is None:
            return

        def apply_image(path):
            try:
                if not path.exists():
                    return
                source = Image.open(path).convert("RGB")
                # Use the dashboard preview aspect ratio; crop to fill without stretching.
                try:
                    from PIL import ImageOps
                    tile_img = ImageOps.fit(source, (145, 98), method=Image.Resampling.LANCZOS)
                except Exception:
                    tile_img = source.resize((145, 98))
                tile_photo = ImageTk.PhotoImage(tile_img)
                self.avatar_photos[sid + "_tile"] = tile_photo
                current_label = self.tile_avatar_labels.get(sid)
                if current_label and current_label.winfo_exists():
                    current_label.configure(image=tile_photo, text="")
                    current_label.image = tile_photo
            except Exception as exc:
                self.log(f"Could not display avatar for {sid}: {exc}")

        cache = self.avatar_cache / f"{sid}.jpg"
        # Show a cached image immediately after every refresh.
        if cache.exists():
            self.root.after(0, lambda p=cache: apply_image(p))
            if time.time() - cache.stat().st_mtime <= 7 * 86400:
                return

        def worker():
            try:
                if not cache.exists() or time.time() - cache.stat().st_mtime > 7 * 86400:
                    url = f"https://steamcommunity.com/profiles/{sid}?xml=1"
                    req = urllib.request.Request(url, headers={"User-Agent": "HuntAccountManager/1.1.5"})
                    with urllib.request.urlopen(req, timeout=8) as response:
                        xml = response.read().decode("utf-8", errors="replace")
                    # Parse XML correctly; ElementTree unwraps CDATA into element text.
                    xml_root = ET.fromstring(xml)
                    avatar_node = xml_root.find(".//avatarFull")
                    avatar_url = (avatar_node.text or "").strip() if avatar_node is not None else ""
                    if not avatar_url.lower().startswith(("https://", "http://")):
                        raise ValueError("Steam profile XML did not contain a valid avatarFull URL")
                    req = urllib.request.Request(avatar_url, headers={"User-Agent": "HuntAccountManager/1.1.5"})
                    with urllib.request.urlopen(req, timeout=8) as response:
                        cache.write_bytes(response.read())
                self.root.after(0, lambda p=cache: apply_image(p))
            except Exception as exc:
                self.root.after(0, lambda sid=sid, err=str(exc): self.log(f"Avatar unavailable for {sid}: {err}"))
        threading.Thread(target=worker, daemon=True).start()

    def on_select(self, _event=None):
        a = self.selected_account()
        if not a:
            self.account_detail.set("Select an account to view its backup status."); return
        self.selected_sid = a["steamid"]
        self.load_avatar(a)
        account_folder = self.userdata_root / str(a["steamid"])
        p = self.latest_backup_path(a["steamid"])
        if not account_folder.is_dir():
            info = "No backup folder"
        elif p.is_dir() and any(f.is_file() for f in p.rglob("*")):
            saved_at = self.backup_created_at(a["steamid"], p)
            st = saved_at.astimezone().strftime("%Y-%m-%d %H:%M:%S %Z")
            meta = self._read_backup_metadata(a["steamid"]).get(p.name, {})
            if meta and "bytes" in meta and "files" in meta:
                total, count = meta["bytes"], meta["files"]
            else:
                files = [f for f in p.rglob("*") if f.is_file()]
                total, count = sum(f.stat().st_size for f in files), len(files)
            info = f"Backup available · {count} files · {total:,} bytes · last saved {st}"
        else:
            info = "No backup yet"
        self.account_detail.set(f"{a['persona']}  |  {a['account']}\n{info}\nSteamID64: {a['steamid']}")

    def safe_backup_current(self, steamid, reason="manual"):
        """Create a backup transactionally and verify the final on-disk folder."""
        src = self.profile_file
        dest_dir = self.userdata_root / str(steamid)
        stage = "initialization"
        temp = None
        dest = None
        self.log(f"BACKUP START: steamid={steamid}, reason={reason}, source={src}")
        try:
            if not src.is_dir():
                self.log(f"BACKUP ABORT: source folder does not exist or is not a directory: {src}")
                return False

            source_files = [f for f in src.rglob("*") if f.is_file()]
            source_bytes = sum(f.stat().st_size for f in source_files)
            self.log(
                f"BACKUP SOURCE CHECK: {len(source_files)} file(s), {source_bytes} bytes; "
                f"source_exists={src.exists()}, source_is_dir={src.is_dir()}"
            )
            if not source_files or source_bytes <= 0:
                self.log(f"BACKUP ABORT: source folder is empty: {src}")
                return False

            stage = "create-account-folder"
            dest_dir.mkdir(parents=True, exist_ok=True)
            dest = self.backup_path(str(steamid))
            if dest.exists():
                stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
                dest = dest_dir / f"default_{stamp}_{reason}"
            # Avoid even a highly unlikely timestamp collision.
            suffix = 1
            base_dest = dest
            while dest.exists():
                dest = base_dest.with_name(f"{base_dest.name}_{suffix}")
                suffix += 1
            temp = dest_dir / (dest.name + ".partial")
            self.log(f"BACKUP DESTINATION RESERVED: final={dest}; temporary={temp}")

            stage = "prepare-temporary-folder"
            if temp.exists():
                self.log(f"BACKUP CLEANUP: removing stale temporary folder: {temp}")
                shutil.rmtree(temp) if temp.is_dir() else temp.unlink()

            stage = "copy-source-to-temporary"
            self.log(f"BACKUP COPY BEGIN: {src} -> {temp}")
            shutil.copytree(src, temp)
            temp_files = [f for f in temp.rglob("*") if f.is_file()]
            copied_files = len(temp_files)
            copied_bytes = sum(f.stat().st_size for f in temp_files)
            self.log(f"BACKUP TEMP VERIFICATION: {temp}; {copied_files} file(s), {copied_bytes} bytes")
            if copied_files != len(source_files) or copied_bytes != source_bytes or copied_files == 0:
                raise RuntimeError(
                    "Temporary backup verification failed: "
                    f"source={len(source_files)} files/{source_bytes} bytes, "
                    f"copy={copied_files} files/{copied_bytes} bytes"
                )

            stage = "move-temporary-to-final"
            self.log(f"BACKUP FINALIZE BEGIN: {temp} -> {dest}")
            os.replace(temp, dest)

            stage = "verify-final-folder"
            if not dest.is_dir():
                raise RuntimeError(f"Final backup folder is missing after move: {dest}")
            final_files = [f for f in dest.rglob("*") if f.is_file()]
            final_count = len(final_files)
            final_bytes = sum(f.stat().st_size for f in final_files)
            self.log(f"BACKUP FINAL VERIFICATION: {dest}; {final_count} file(s), {final_bytes} bytes")
            if final_count != len(source_files) or final_bytes != source_bytes or final_count == 0:
                raise RuntimeError(
                    "Final backup verification failed: "
                    f"source={len(source_files)} files/{source_bytes} bytes, "
                    f"final={final_count} files/{final_bytes} bytes at {dest}"
                )

            stage = "write-backup-metadata"
            self._record_backup_metadata(str(steamid), dest, final_count, final_bytes, reason)
            # Verify once more after metadata is written; metadata is outside the backup folder.
            if not dest.is_dir() or sum(1 for f in dest.rglob("*") if f.is_file()) != final_count:
                raise RuntimeError(f"Final backup folder changed unexpectedly after metadata write: {dest}")

            self.log(
                f"BACKUP SUCCESS: steamid={steamid}; {final_count} file(s), {final_bytes} bytes; "
                f"final_folder={dest}; exists={dest.exists()}"
            )
            return True
        except Exception as exc:
            self.log(
                f"BACKUP FAILURE: stage={stage}; steamid={steamid}; "
                f"source={src}; temporary={temp}; final={dest}; "
                f"error={type(exc).__name__}: {exc}"
            )
            # Keep any finalized folder for diagnosis/recovery. Only remove an incomplete
            # temporary copy; never delete an existing valid backup here.
            if temp is not None and temp.exists():
                try:
                    shutil.rmtree(temp) if temp.is_dir() else temp.unlink()
                    self.log(f"BACKUP CLEANUP COMPLETE: removed incomplete temporary folder {temp}")
                except Exception as cleanup_exc:
                    self.log(f"BACKUP CLEANUP FAILURE: {temp}; {type(cleanup_exc).__name__}: {cleanup_exc}")
            raise

    def manual_backup(self):
        self.log(f"MANUAL BACKUP BUTTON: profile={Path(self.profile_file).resolve()}; userdata_root={Path(self.userdata_root).resolve()}; python={sys.executable}")
        a = self.selected_account()
        if not a:
            messagebox.showinfo(APP_NAME, "Select a Steam account first."); return
        active = self.current_account()
        if not active or active["steamid"] != a["steamid"]:
            messagebox.showwarning(APP_NAME, "Manual backup is only allowed for the currently active Steam account. Select the account marked Current."); return
        if hunt_running():
            self.log("MANUAL BACKUP BLOCKED: Hunt: Showdown process detected")
            messagebox.showwarning(APP_NAME, "Close Hunt: Showdown before creating a backup."); return
        self.log(f"MANUAL BACKUP CHECKS PASSED: steamid={a['steamid']}; source={Path(self.profile_file).resolve()}; account_target={(self.userdata_root / str(a['steamid'])).resolve()}")
        try:
            ok = self.safe_backup_current(a["steamid"], "manual")
            if ok:
                self.status_var.set(f"Backup saved for {a['persona']}")
                self.refresh_accounts()
            else: messagebox.showerror(APP_NAME, f"The Hunt userdata folder was not found:\n{self.profile_file}")
        except Exception as e:
            self.log(f"Backup failed: {e}"); messagebox.showerror(APP_NAME, str(e))

    @staticmethod
    def _folder_manifest(folder):
        """Return a content manifest keyed by relative path (size + SHA-256)."""
        root = Path(folder)
        manifest = {}
        for item in root.rglob("*"):
            if item.is_file():
                digest = hashlib.sha256()
                with item.open("rb") as stream:
                    for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                        digest.update(chunk)
                manifest[str(item.relative_to(root)).replace("\\", "/")] = (item.stat().st_size, digest.hexdigest())
        return manifest

    def manual_restore(self):
        a = self.selected_account()
        if not a:
            messagebox.showinfo(APP_NAME, "Select a Steam account first."); return
        active = self.current_account()
        if not active or active["steamid"] != a["steamid"]:
            messagebox.showwarning(APP_NAME, "Manual restore is only allowed for the currently active Steam account. Select the account marked ACTIVE."); return
        if hunt_running():
            messagebox.showwarning(APP_NAME, "Close Hunt: Showdown before restoring userdata."); return

        account_dir = (self.userdata_root / str(a["steamid"])).resolve()
        self.log(f"RESTORE SCAN: steamid={a['steamid']}; userdata_root={self.userdata_root.resolve()}; account_dir={account_dir}; exists={account_dir.is_dir()}")
        backups = []
        if account_dir.is_dir():
            try:
                for candidate in account_dir.iterdir():
                    if not candidate.is_dir() or (candidate.name != "default" and not candidate.name.startswith("default_")):
                        continue
                    try:
                        manifest = self._folder_manifest(candidate)
                    except OSError as scan_error:
                        self.log(f"RESTORE SKIP unreadable candidate: {candidate}; {scan_error}")
                        continue
                    if manifest:
                        backups.append(candidate)
                    else:
                        self.log(f"RESTORE SKIP empty candidate: {candidate}")
            except OSError as scan_error:
                self.log(f"RESTORE SCAN FAILURE: {account_dir}; {scan_error}")
                messagebox.showerror(APP_NAME, f"Could not read backup directory:\n{account_dir}\n\n{scan_error}")
                return
        if not backups:
            messagebox.showwarning(APP_NAME, f"No usable backup folders exist for this account.\n\nChecked:\n{account_dir}"); return
        backups.sort(key=lambda path: (path.stat().st_mtime, path.name), reverse=True)
        chosen = self._choose_backup_dialog(a, backups)
        if chosen is None:
            return
        # Revalidate after the dialog: the folder may have been moved/deleted meanwhile.
        chosen = Path(chosen)
        self.log(f"RESTORE SELECTED: path={chosen}; exists={chosen.is_dir()}; account_dir={account_dir}")
        if not chosen.is_dir() or chosen.parent.resolve() != account_dir or not self._folder_manifest(chosen):
            messagebox.showerror(APP_NAME, f"The selected backup no longer exists or is empty:\n{chosen}\n\nNo data was changed.")
            self.log(f"RESTORE ABORT: selected backup missing, outside account folder, or empty: {chosen}")
            return
        if not self.profile_file.parent.exists():
            messagebox.showerror(APP_NAME, f"Hunt profile folder was not found:\n{self.profile_file.parent}\n\nStart Hunt once or use Locate Hunt userdata folder."); return
        destination = self.profile_file.resolve()
        if not messagebox.askyesno(APP_NAME, f"Restore this backup for {a['persona']}?\n\nBackup: {chosen.name}\nSource: {chosen.resolve()}\nDestination: {destination}\n\nThe current profile will first be copied to a safety backup.", icon="warning"):
            return
        try:
            self.restore_from_path(a, chosen, "manual")
            self.status_var.set(f"Restored {chosen.name} for {a['persona']}")
            self.on_select()
            messagebox.showinfo(APP_NAME, f"Restore verified successfully.\n\nBackup: {chosen.resolve()}\nDestination: {destination}")
        except Exception as e:
            self.log(f"RESTORE FAILURE: {type(e).__name__}: {e}")
            messagebox.showerror(APP_NAME, f"Restore failed; success was NOT reported.\n\n{e}")

    def _choose_backup_dialog(self, account, backups):
        # Only pass paths that still exist and contain files into the selector.
        valid = []
        for path in backups:
            path = Path(path)
            try:
                if path.is_dir() and any(item.is_file() for item in path.rglob("*")):
                    valid.append(path.resolve())
            except OSError as exc:
                self.log(f"BACKUP SELECTOR SKIP: {path}; {exc}")
        backups = valid
        if not backups:
            return None

        dialog = tk.Toplevel(self.root)
        dialog.title(f"Choose backup — {account['persona']}")
        dialog.configure(bg="#171d25")
        dialog.transient(self.root); dialog.grab_set()
        dialog.geometry("760x440")
        tk.Label(dialog, text=f"Select the backup to restore for {account['persona']}", bg="#171d25", fg="#f2f5f8", font=("Segoe UI", 12, "bold")).pack(anchor="w", padx=18, pady=(16, 8))
        tk.Label(dialog, text="Only existing, non-empty folders are listed. The full source path is shown below.", bg="#171d25", fg="#aab5c3", font=("Segoe UI", 9)).pack(anchor="w", padx=18, pady=(0, 10))
        frame = tk.Frame(dialog, bg="#171d25"); frame.pack(fill="both", expand=True, padx=18, pady=4)
        listing = tk.Listbox(frame, bg="#202a36", fg="#edf2f7", selectbackground="#8f303a", relief="flat", font=("Segoe UI", 10), activestyle="none")
        scroll = ttk.Scrollbar(frame, orient="vertical", command=listing.yview); listing.configure(yscrollcommand=scroll.set)
        listing.pack(side="left", fill="both", expand=True); scroll.pack(side="right", fill="y")
        for backup in backups:
            manifest = self._folder_manifest(backup)
            count = len(manifest)
            size = sum(item[0] for item in manifest.values())
            stamp = datetime.fromtimestamp(backup.stat().st_mtime).astimezone().strftime("%Y-%m-%d %H:%M:%S %Z")
            listing.insert("end", f"{stamp}   |   {count} files   |   {size:,} bytes   |   {backup.name}")
        path_var = tk.StringVar(value=str(backups[0]))
        tk.Label(dialog, textvariable=path_var, bg="#171d25", fg="#aab5c3", font=("Segoe UI", 8), wraplength=710, justify="left").pack(anchor="w", padx=18, pady=(4, 8))
        result = {"path": None}
        def selected_path():
            sel = listing.curselection()
            return backups[sel[0]] if sel else None
        def update_path(_event=None):
            chosen = selected_path()
            if chosen:
                path_var.set(str(chosen))
        def open_selected():
            chosen = selected_path()
            if chosen is None:
                messagebox.showinfo(APP_NAME, "Select a backup first.", parent=dialog); return
            if not chosen.is_dir():
                messagebox.showerror(APP_NAME, f"Backup folder no longer exists:\n{chosen}", parent=dialog); return
            try:
                if os.name == "nt": os.startfile(str(chosen))
                elif sys.platform == "darwin": subprocess.Popen(["open", str(chosen)])
                else: subprocess.Popen(["xdg-open", str(chosen)])
                self.log(f"Opened exact selected backup folder: {chosen}")
            except Exception as exc:
                messagebox.showerror(APP_NAME, f"Could not open backup folder:\n{chosen}\n\n{exc}", parent=dialog)
        def use_selected():
            chosen = selected_path()
            if chosen is None:
                messagebox.showinfo(APP_NAME, "Select a backup first.", parent=dialog); return
            if not chosen.is_dir() or not any(item.is_file() for item in chosen.rglob("*")):
                messagebox.showerror(APP_NAME, f"Selected backup is no longer available:\n{chosen}", parent=dialog); return
            result["path"] = chosen
            dialog.destroy()
        listing.bind("<<ListboxSelect>>", update_path)
        listing.selection_set(0)
        buttons = tk.Frame(dialog, bg="#171d25"); buttons.pack(fill="x", padx=18, pady=14)
        ttk.Button(buttons, text="Cancel", command=dialog.destroy).pack(side="right", padx=(8, 0))
        ttk.Button(buttons, text="Open backup folder", command=open_selected).pack(side="right", padx=(0, 8))
        ttk.Button(buttons, text="Use selected backup", command=use_selected, style="Accent.TButton").pack(side="right")
        listing.bind("<Double-Button-1>", lambda _e: use_selected())
        self.root.wait_window(dialog)
        return result["path"]

    def restore_from_path(self, account, src, reason="manual"):
        """Restore transactionally; verify file contents before and after activation."""
        if hunt_running():
            raise RuntimeError("Close Hunt: Showdown before restoring userdata.")
        src = Path(src).resolve()
        destination = Path(self.profile_file).resolve()
        self.log(f"RESTORE START: source={src}; source_exists={src.is_dir()}; destination={destination}; userdata_root={self.userdata_root.resolve()}")
        if not src.is_dir():
            raise RuntimeError(f"Selected backup folder does not exist:\n{src}")
        source_manifest = self._folder_manifest(src)
        if not source_manifest:
            raise RuntimeError(f"Selected backup is empty or unavailable:\n{src}")
        if not destination.parent.is_dir():
            raise RuntimeError(f"Hunt profile parent folder does not exist:\n{destination.parent}")
        if src == destination or src in destination.parents or destination in src.parents:
            raise RuntimeError("Source and destination paths overlap; restore was blocked for safety.")

        stamp = datetime.now().strftime("%H%M%S_%f")
        safety = None
        if destination.is_dir():
            safety_dir = self.data_root / "SafetyBackups" / datetime.now().strftime("%Y%m%d")
            safety_dir.mkdir(parents=True, exist_ok=True)
            safety = safety_dir / f"{account['steamid']}_default_{stamp}_{reason}"
            shutil.copytree(destination, safety)
            self.log(f"RESTORE SAFETY COPY: {safety}")

        temp = destination.with_name(destination.name + f".ham_tmp_{stamp}")
        old = destination.with_name(destination.name + f".ham_old_{stamp}")
        try:
            shutil.copytree(src, temp)
            staged_manifest = self._folder_manifest(temp)
            if staged_manifest != source_manifest:
                raise RuntimeError(
                    "Restore staging verification failed: copied files do not exactly match the selected backup.\n"
                    f"Source: {len(source_manifest)} files / {sum(v[0] for v in source_manifest.values())} bytes\n"
                    f"Staged: {len(staged_manifest)} files / {sum(v[0] for v in staged_manifest.values())} bytes\n"
                    f"Staging folder: {temp}"
                )
            self.log(f"RESTORE STAGE VERIFIED: {len(staged_manifest)} files; source={src}; staging={temp}")

            if destination.exists():
                os.replace(destination, old)
            try:
                os.replace(temp, destination)
            except Exception:
                if old.exists() and not destination.exists():
                    os.replace(old, destination)
                raise

            final_manifest = self._folder_manifest(destination)
            if final_manifest != source_manifest:
                # Roll back to the previous live profile whenever possible.
                if destination.exists():
                    shutil.rmtree(destination)
                if old.exists():
                    os.replace(old, destination)
                raise RuntimeError(
                    "Final restore verification failed; the previous live profile was restored when available.\n"
                    f"Expected: {len(source_manifest)} files; found: {len(final_manifest)} files.\n"
                    f"Destination: {destination}"
                )
            if old.exists():
                shutil.rmtree(old)
            self.log(
                f"RESTORE SUCCESS VERIFIED: source={src}; destination={destination}; "
                f"files={len(final_manifest)}; bytes={sum(v[0] for v in final_manifest.values())}; safety={safety}"
            )
            return True
        except Exception as exc:
            if temp.exists():
                shutil.rmtree(temp, ignore_errors=True)
            self.log(f"RESTORE FAILURE: source={src}; destination={destination}; temp={temp}; old={old}; {type(exc).__name__}: {exc}")
            raise

    def restore_for_account(self, account, reason="automatic"):
        if hunt_running():
            self.log("Restore postponed because Hunt is running")
            return False
        src = self.latest_backup_path(account["steamid"])
        if not src.is_dir() or not any(item.is_file() for item in src.rglob("*")):
            self.log(f"No usable saved userdata folder for {account['steamid']}; restore skipped; checked={src}")
            return False
        if not self.profile_file.parent.exists():
            self.log(f"Restore skipped: profile folder does not exist: {self.profile_file.parent}")
            return False
        try:
            return self.restore_from_path(account, src, reason)
        except Exception as exc:
            self.log(f"Automatic restore failed for {account['steamid']}: {type(exc).__name__}: {exc}")
            return False

    def monitor_tick(self):
        try:
            if self.auto_var.get():
                current = self.current_account()
                sid = current["steamid"] if current else None
                if sid != self.pending_account:
                    self.pending_account = sid
                    self.pending_since = time.time()
                elif sid and time.time() - self.pending_since >= 8:
                    if not self.initialized_monitor:
                        self.initialized_monitor = True
                        self.last_account = sid
                        self.log(f"Monitoring active Steam account: {sid}")
                        # On app startup, restore only if a saved profile exists; never back up an unknown profile to this account.
                        if not hunt_running():
                            self.restore_for_account(current, "startup")
                        self.refresh_accounts()
                    elif sid != self.last_account:
                        if hunt_running():
                            self.deferred_switch = True
                            self.status_var.set("Steam account changed; waiting for Hunt to close…")
                        else:
                            old = self.last_account
                            # Never label the post-switch live folder as the previous account's data.
                            # The in-app Switch Account action performs the pre-switch backup before Steam closes.
                            if old:
                                self.log("Steam account change detected. No post-switch backup was assigned to the previous account; that could misattribute the new user's data.")
                            self.restore_for_account(current, "autoswitch")
                            self.last_account = sid
                            self.deferred_switch = False
                            self.status_var.set(f"Switched userdata to {current['persona']}")
                            self.refresh_accounts()
                if current:
                    self.current_label.set(f"Steam account: {current['persona']}\nAccount: {current['account']}\nSteamID64: {current['steamid']}")
            else:
                self.initialized_monitor = False
                self.last_account = None
        except Exception as e:
            self.log(f"Monitoring error: {e}")
        self.root.after(2500, self.monitor_tick)


def main():
    roots = steam_roots()
    if not roots:
        temp = tk.Tk(); temp.withdraw()
        messagebox.showerror(APP_NAME, "Steam installation could not be found. Install or start Steam, then launch this app again.")
        return
    # Prefer the Steam root containing loginusers.vdf.
    root = next((p for p in roots if (p / "config" / "loginusers.vdf").exists()), roots[0])
    window = tk.Tk()
    app = HuntAccountManager(window, root)
    window.mainloop()

if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        logdir = app_data_root() / "logs"
        logdir.mkdir(parents=True, exist_ok=True)
        with (logdir / "startup_error.log").open("a", encoding="utf-8") as f:
            f.write(f"[{datetime.now()}] {type(exc).__name__}: {exc}\n")
        try:
            tk.Tk().withdraw(); messagebox.showerror(APP_NAME, f"Startup error:\n{exc}\n\nDetails saved to:\n{logdir / 'startup_error.log'}")
        except Exception: pass
