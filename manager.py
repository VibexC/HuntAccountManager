from __future__ import annotations
import os, re, json, time, shutil, threading, urllib.request, urllib.error, subprocess, sys, hashlib, xml.etree.ElementTree as ET
from pathlib import Path
from datetime import datetime
import webview,base64,ctypes,traceback
from collections import deque
APP_NAME = "Hunt Account Manager"
APP_VERSION = "2.1.1"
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
    result=subprocess.check_output(['tasklist','/FO','CSV','/NH'],creationflags=subprocess.CREATE_NO_WINDOW,timeout=10)
    return any(name.encode() in result.lower() for name in GAME_EXE_NAMES)

class Value:
    def __init__(self,x=None): self.value=x
    def get(self): return self.value
    def set(self,x): self.value=x

class Dialog:
    def __init__(self):
        self.event=threading.Event()
        self.pending=None
    def ask(self,title,msg,kind,options=None):
        self.answer=None
        self.event.clear()
        self.pending=dict(title=title,text=msg.replace(chr(92)+"n",chr(10)),kind=kind,options=options)
        self.event.wait()
        return self.answer
    def askyesno(self,title,msg,**kw): return self.ask(title,msg,"confirm") is True
    def askstring(self,title,msg,**kw): return self.ask(title,msg,"text")
    def showerror(self,title,msg,**kw): self.ask("Action failed" if title==APP_NAME else title,msg,"error")
    def showinfo(self,title,msg,**kw): self.ask(title,msg,"info")
    def showwarning(self,title,msg,**kw): self.ask("Check required",msg,"info")
    def askdirectory(self,**kw):
        result=w.create_file_dialog(webview.FileDialog.FOLDER,directory=kw.get("initialdir",""))
        return result[0] if result else None
messagebox=simpledialog=filedialog=Dialog()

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
        self.events=deque(maxlen=150)
        self.status_var=Value("Ready")
        self.delete_backup_var=Value()
        self.avatars={}
        self.last=None
        self.since=0
        self.due=None
        self.data_root.mkdir(parents=True, exist_ok=True)
        self.userdata_root.mkdir(parents=True, exist_ok=True)
        (self.data_root / "logs").mkdir(parents=True, exist_ok=True)

        self.settings=self.load_settings()
        self.auto_var=Value(bool(self.settings.get("automatic_monitoring",False)))
        self.hidden_accounts=set(self.settings.get("hidden_steam_accounts",[]))
        self.show_hidden_accounts=bool(self.settings.get("show_hidden_steam_accounts",False))
        self.avatar_cache=self.data_root/"AvatarCache"
        self.avatar_cache.mkdir(exist_ok=True)
        if self.settings.get("hunt_profile_dir"): self.profile_file=Path(self.settings["hunt_profile_dir"])
        self.log("Hunt Account Manager 2.1.1 started")
    def load_settings(self):
        try:
            return json.loads(self.config_file.read_text(encoding="utf-8"))
        except Exception:
            return {}

    def save_settings(self):
        self.settings["restore_on_switch_v2"] = bool(self.auto_var.get())
        self.settings["hidden_steam_accounts"] = sorted(self.hidden_accounts)
        self.settings["show_hidden_steam_accounts"] = bool(self.show_hidden_var.get()) if hasattr(self, "show_hidden_var") else self.show_hidden_accounts
        temp=self.config_file.with_suffix(".json.new")
        temp.write_text(json.dumps(self.settings, indent=2),encoding="utf-8")
        os.replace(temp,self.config_file)

    def log(self, msg):
        line = f"[{datetime.now():%Y-%m-%d %H:%M:%S}] {msg}"
        try:
            with self.log_file.open("a", encoding="utf-8") as f: f.write(line + "\n")
        except Exception: pass

        self.events.appendleft(line)
    def open_github_page(self):
        url = "https://github.com/VibexC/HuntAccountManager"
        try:
            import webbrowser
            webbrowser.open(url)
        except Exception as exc:
            messagebox.showerror(APP_NAME, f"Could not open GitHub page:\n{url}\n\n{exc}")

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
        source = Path(source).resolve()
        if source == self.data_root.resolve() or source in self.data_root.resolve().parents or source==self.userdata_root.resolve():
            raise ValueError("Choose an individual backup folder.")
        if not source.is_dir() or not any(p.is_file() for p in source.rglob("*")):
            messagebox.showerror(APP_NAME, "The selected folder does not contain any files.")
            return
        account_dir = self.userdata_root / account["steamid"]
        account_dir.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        destination = account_dir / f"default_imported_{stamp}"
        if source in account_dir.resolve().parents or source == account_dir.resolve():
            raise ValueError("Choose an individual backup folder.")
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
            if hunt_running(): raise RuntimeError("Close Hunt before switching.")
            subprocess.run([str(steam_exe), "-shutdown"], check=False, timeout=20, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            running="steam.exe"
            deadline = time.time() + 25
            while time.time() < deadline:
                try:
                    running = subprocess.run(["tasklist", "/FI", "IMAGENAME eq steam.exe", "/NH"], capture_output=True, text=True, timeout=5).stdout.lower()
                    if "steam.exe" not in running:
                        break
                except Exception:
                    break
                time.sleep(1)
            if "steam.exe" in running: raise RuntimeError("Steam did not exit. Close it and retry.")
            with winreg.CreateKey(winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam") as key:
                winreg.SetValueEx(key, "AutoLoginUser", 0, winreg.REG_SZ, account["account"])
            subprocess.Popen([str(steam_exe)], cwd=str(self.steam_root))
            self.log(f"Requested Steam switch to {account['persona']} ({account['steamid']}); Steam handles remembered credentials and Steam Guard.")
            self.status_var.set(f"Restarting Steam for {account['persona']}…")
            self.refresh_accounts()
        except Exception as exc:
            self.log(f"Steam account switch failed: {exc}")
            messagebox.showerror(APP_NAME, f"Could not switch Steam account:\n{exc}")

    def selected_account(self):
        return next((a for a in self.accounts if a["steamid"] == self.selected_sid), None)
    def locate_userdata(self):
        chosen = filedialog.askdirectory(title=r"Select the Hunt Profiles\default folder", initialdir=str(self.profile_file.parent) if self.profile_file.parent.exists() else str(self.steam_root))
        if not chosen: return
        selected = Path(chosen)
        if selected.name.lower() != "default" or self.data_root.resolve() in selected.resolve().parents:
            messagebox.showwarning(APP_NAME,"Choose the live Hunt Profiles/default folder outside your backup storage.")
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
        if simpledialog.askstring("Confirm override", "Type OVERWRITE to replace the live profile.") != "OVERWRITE": return
        self.restore_from_path(account,source,"override")
        self.status_var.set("Profile override verified")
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
                if path.name.endswith('.partial') or not path.is_dir():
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
        try:self.rotate(str(steamid))
        except OSError as e:self.log("Could not archive older backup: "+str(e))

    def safe_backup_current(self, steamid, reason="manual"):
        """Create a backup transactionally and verify the final on-disk folder."""
        src = self.profile_file
        if src.resolve()==self.data_root.resolve() or src.resolve() in self.data_root.resolve().parents or self.data_root.resolve() in src.resolve().parents: raise ValueError("Invalid Hunt profile location")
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
        backups = self.regular(a["steamid"])[:5]
        if self.safety_info():backups.append(None)
        if not backups:
            messagebox.showwarning(APP_NAME, f"No usable backup folders exist for this account.\n\nChecked:\n{account_dir}"); return

        chosen = self._choose_backup_dialog(a, backups)
        if chosen=="safety":return self.recover()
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

    def restore_from_path(self, account, src, reason="manual"):
        """Restore transactionally; verify file contents before and after activation."""
        if hunt_running():
            raise RuntimeError("Close Hunt: Showdown before restoring userdata.")
        src = Path(src).resolve()
        destination = Path(self.profile_file).resolve()
        if destination.name.lower()!="default" or self.data_root.resolve() in destination.parents or destination in self.data_root.resolve().parents: raise ValueError("Choose the live Hunt Profiles/default folder in Settings.")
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
        if destination.is_dir() and self._folder_manifest(destination):
            safety_dir = self.data_root / "SafetyBackups" / datetime.now().strftime("%Y%m%d")
            safety_dir.mkdir(parents=True, exist_ok=True)
            safety = safety_dir / f"v2_{account['steamid']}_default_{stamp}_{reason}"
            pending=safety.with_name(safety.name+".partial")
            shutil.copytree(destination,pending)
            if self._folder_manifest(destination)!=self._folder_manifest(pending):raise RuntimeError("Safety copy failed verification")
            pending.rename(safety)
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
            if safety:
                try:self.retire_safety(safety)
                except OSError as e:self.log(str(e))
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



    def regular(self,sid):
        d=self.userdata_root/sid
        if not d.is_dir():return []
        items=[p for p in d.iterdir() if (p.name=="default" or p.name.startswith("default_")) and not p.name.endswith(".partial") and p.is_dir() and not p.is_symlink() and not p.is_junction() and any(x.is_file() for x in p.rglob("*"))]
        return sorted(items,key=lambda p:(self.backup_created_epoch(sid,p),p.name),reverse=True)
    def rotate(self,sid):
        for old in self.regular(sid)[5:]:
            archive=self.data_root/"Archive"/sid/(datetime.now().strftime("%Y%m%d_%H%M%S_%f"))
            archive.mkdir(parents=True,exist_ok=False)
            old.rename(archive/old.name)
            self.log("Archived older backup: "+str(archive/old.name))
    def safety_list(self):
        base=self.data_root/"SafetyBackups"
        if not base.is_dir():return []
        entries=[]
        for d in base.iterdir():
            if not d.is_dir() or not re.fullmatch(r"[0-9]{8}",d.name) or d.is_symlink() or d.is_junction():continue
            for p in d.iterdir():
                if not p.is_dir() or p.is_symlink() or p.is_junction() or p.name.endswith(".partial"):continue
                t=re.search(r"(?:^|_)([0-9]{6})(?:_([0-9]{6}))?(?:_|$)",p.name)
                if t and any(x.is_file() for x in p.rglob("*")):
                    entries.append((d.name+t[1]+(t[2] or "000000"),p))
        return sorted(entries,reverse=True)
    def safety_info(self):
        items=self.safety_list()
        if not items:return ""
        t=items[0][0]
        return f"{t[:4]}-{t[4:6]}-{t[6:8]} {t[8:10]}:{t[10:12]}:{t[12:14]}"
    def recover(self):
        items=self.safety_list()
        if not items:raise ValueError("No safety backup found.")
        src=items[0][1]
        if not messagebox.askyesno("Restore safety backup?",f"Replace the live Hunt profile with the safety copy from {self.safety_info()}? This copy belongs to the last restore on this PC and may come from another Steam account.\\n\\n{src}\\n\\nYour current live profile becomes the new safety copy."):return
        a=self.live() or {"steamid":"unknown"}
        self.restore_from_path(a,src,"undo")
        self.status_var.set("Safety backup restored and verified")
    def retire_safety(self,new):
        for _,previous in self.safety_list():
            if previous==new:continue
            try:
                if re.fullmatch(r"v2_(?:[0-9]+|unknown)_default_[0-9]{6}_[0-9]{6}_(?:undo|manual|override|autoswitch|automatic)",previous.name):
                    shutil.rmtree(previous)
                else:
                    archive=self.data_root/"Archive"/"SafetyBackups"/previous.parent.name
                    archive.mkdir(parents=True,exist_ok=True)
                    previous.rename(archive/previous.name)
            except OSError as e:self.log("Could not rotate old safety copy: "+str(e))

    def refresh_accounts(self):
        self.accounts=discover_accounts(self.steam_root)
    def on_select(self): pass
    def _choose_backup_dialog(self,account,backups):
        idx=messagebox.ask("Restore backup","Choose a saved profile for "+account["persona"],"choice",
            [self.backup_created_at(account['steamid'],p).strftime('%d %b %Y · %H:%M:%S')+"   /   "+p.name if p is not None else "Safety backup · "+self.safety_info() for p in backups])
        if type(idx)==int and 0<=idx<len(backups) and backups[idx] is None:return "safety"
        return backups[idx] if type(idx)==int and 0<=idx<len(backups) else None
    def avatar(self,sid):
        if sid in self.avatars:return self.avatars[sid]
        cache=self.avatar_cache/(sid+".jpg")
        def encode():
            if cache.is_file() and cache.stat().st_size<1500000:
                self.avatars[sid]="data:image/jpeg;base64,"+base64.b64encode(cache.read_bytes()).decode()
        self.avatars[sid]=""
        encode()
        def fetch():
            try:
                def read(url):
                    with urllib.request.urlopen(urllib.request.Request(url,headers={"User-Agent":"HuntAccountManager/2.0"}),timeout=7) as f:return f.read(1500000)
                url=ET.fromstring(read("https://steamcommunity.com/profiles/"+sid+"?xml=1")).findtext(".//avatarFull","").strip()
                if re.fullmatch(r"https://[a-zA-Z0-9.-]+\.(?:steamstatic\.com|akamaihd\.net)/[A-Za-z0-9._/-]+",url):
                    b=read(url)
                    if b.startswith(b'\xff\xd8') and len(b)<1500000:
                        cache.write_bytes(b)
                        encode()
            except Exception: pass
        if not TEST and (not cache.exists() or time.time()-cache.stat().st_mtime>604800):
            threading.Thread(target=fetch,daemon=True).start()
        return self.avatars[sid]
    def live(self):
        a=self.current_account()
        if a and a.get("detection_source")=="Steam live session":return a
    def monitor(self):
        while not stop.wait(3):
            if not lock.acquire(False):continue
            try:
                if not self.auto_var.get(): continue
                a=self.live()
                sid=a and a["steamid"]
                if self.due!=sid:
                    self.due=sid
                    self.since=time.monotonic()
                if not sid or time.monotonic()-self.since<8:continue
                if self.last is None:self.last=sid
                elif self.last!=sid:
                    if hunt_running():
                        self.status_var.set("Waiting for Hunt to close")
                        continue
                    if self.restore_for_account(a,"autoswitch"):
                        self.status_var.set("Restored "+a["persona"])
                    else:self.status_var.set("No restore applied · Check activity")
                    self.last=sid
            except Exception as e:self.log(str(e))
            finally: lock.release()
    def state(self):
        self.refresh_accounts()
        live=self.live()
        rows=[]
        for a in self.accounts:
            sid=a["steamid"]
            folder=self.userdata_root/sid
            paths=self.regular(sid)[:5]
            dates=sorted([self.backup_created_at(sid,p).strftime("%Y-%m-%d %H:%M:%S") for p in paths],reverse=True)
            rows.append(dict(**a,hidden=sid in self.hidden_accounts,avatar=self.avatar(sid),dates=dates))
        return dict(rows=rows,safety=self.safety_info(),live=live and live["steamid"],auto=self.auto_var.get(),show=self.show_hidden_accounts,
            profile=str(self.profile_file),found=self.profile_file.is_dir(),storage=str(self.userdata_root),
            steam=str(self.steam_root),status=self.status_var.get(),events=list(self.events))
lock=threading.Lock()
stop=threading.Event()
TEST='--ui-test' in sys.argv
class API:
    def licenses(self):
        os.startfile(str(Path(__file__).with_name('THIRD_PARTY_LICENSES.txt')))
    def answer(self,value):
        if messagebox.pending:
            messagebox.answer=value
            messagebox.pending=None
            messagebox.event.set()
    def action(self,cmd,sid=""):
        if not lock.acquire(False):return {"busy":True}
        try:
            if cmd=="state":return m.state()
            m.refresh_accounts()
            m.selected_sid=sid
            if cmd=="auto":
                m.auto_var.set(not m.auto_var.get())
                a=m.live()
                m.last=a and a['steamid']
                m.due=None
                m.settings["restore_on_switch_v2"]=m.auto_var.get()
            elif cmd=="show":m.show_hidden_accounts=not m.show_hidden_accounts
            elif cmd=="locate":m.locate_userdata()
            elif cmd=="undo":m.recover()
            elif cmd in ("safety","archive"):
                folder=m.data_root/("SafetyBackups" if cmd=="safety" else "Archive")
                folder.mkdir(exist_ok=True)
                items=m.safety_list() if cmd=="safety" else []
                os.startfile(str(items[0][1] if items else folder))
            elif cmd=="storage":os.startfile(str(m.userdata_root))
            elif cmd=="github":m.open_github_page()
            elif cmd=="steam":
                path=filedialog.askdirectory()
                if path:
                    p=Path(path)
                    if not (p/'steam.exe').is_file():raise ValueError("Select the folder containing steam.exe")
                    m.steam_root=p
                    m.settings["steam_folder_v2"]=path
                    if not m.settings.get("hunt_profile_dir"):m.profile_file=find_game(p)
                    m.last=None
            elif not m.selected_account():raise ValueError("Refresh the account list and try again.")
            elif cmd=="hide":m.hidden_accounts.symmetric_difference_update([sid])
            else:
                if cmd in ('backup','restore'):
                    a=m.live()
                    if not a or a["steamid"]!=sid: raise ValueError("Sign in to this account in Steam first.")
                if cmd=="switch" and hunt_running():raise ValueError("Close Hunt before switching.")
                if cmd=="delete":m.delete_backup_var.set(True)
                if cmd=="backup" and m.profile_file.resolve() in m.data_root.resolve().parents:raise ValueError("Invalid source folder")
                m.status_var.set("Ready")
                {"backup":m.manual_backup,"restore":m.manual_restore,"switch":m.switch_account,"open":m.open_selected_backup_folder,
                "import":m.import_backup,"delete":m.delete_selected_backup,"override":m.override_userdata}[cmd]()
            if cmd in ('auto','show','hide','steam'):m.save_settings()
            return m.state()
        except Exception as e:
            m.log(str(e))
            return {"error":str(e)}
        finally:lock.release()
    def question(self): return messagebox.pending
    def window(self,cmd):
        if cmd=="close":
            if not lock.locked():w.destroy()
        elif cmd=="min":w.minimize()
        elif cmd=="max": w.toggle_fullscreen() if False else (w.restore() if maximized.get() else w.maximize())

def main():
    global m,w,app_data_root,maximized
    maximized=Value(False)
    if TEST:
        import tempfile
        temp=Path(tempfile.mkdtemp(dir=Path.cwd()))
        app_data_root=lambda:temp/"app"
        root=temp/"Steam"
        (root/"config").mkdir(parents=True,exist_ok=True)
        (root/"config/loginusers.vdf").write_text('"users"\n{\n"76561198000000001"\n{\n"AccountName" "sandbox"\n"PersonaName" "Cypress"\n}\n}')
    else:
        roots=steam_roots()
        root=next((p for p in roots if (p/"config/loginusers.vdf").exists()),roots[0] if roots else Path(r"C:\Program Files (x86)\Steam"))
    m=HuntAccountManager(None,root)
    if m.settings.get("steam_folder_v2"):
        m.steam_root=Path(m.settings["steam_folder_v2"])
        if not m.settings.get("hunt_profile_dir"):m.profile_file=find_game(m.steam_root)
    m.auto_var.set(bool(m.settings.get("restore_on_switch_v2",False)))
    if TEST:
        vdf=root/"config/loginusers.vdf"
        vdf.write_text(vdf.read_text()[:-1]+''.join(f'"765611980000000{i:02d}"\n{{\n"AccountName" "mock{i}"\n"PersonaName" "Test profile {i}"\n}}\n' for i in range(2,12))+'}')
        m.live=lambda:None
        find_game(root).mkdir(parents=True,exist_ok=True)
        m.profile_file=find_game(root)
        file=m.profile_file/"test.txt"
        file.write_text("before")
        test_id="76561198000000001"
        assert m.safe_backup_current(test_id)
        file.write_text("changed")
        globals()["hunt_running"]=lambda:False
        assert m.restore_from_path({"steamid":test_id},m.backup_path(test_id))
        assert file.read_text()=="before"

    html=Path(__file__).with_name("ui.html").read_text(encoding="utf-8")
    w=webview.create_window(APP_NAME,html=html,js_api=API(),width=816,height=min(785,max(525,ctypes.windll.user32.GetSystemMetrics(1)-90)),min_size=(600,525),frameless=True,easy_drag=False,shadow=True,background_color="#111416",hidden=TEST)
    w.events.maximized+=lambda:maximized.set(True)
    w.events.restored+=lambda:maximized.set(False)
    w.events.closing+=lambda: TEST or not lock.locked()
    def run():
        if TEST:
            try:
                for i in range(60):
                    time.sleep(.25)
                    if w.evaluate_js('document.body.innerText.includes("Cypress")'):break
                assert w.evaluate_js("document.querySelectorAll('.profile').length===11")
                assert w.evaluate_js("document.querySelector('#list').getBoundingClientRect().bottom<=document.querySelector('.hero').getBoundingClientRect().top")
                w.evaluate_js("document.querySelectorAll('.profile')[1].click()")
                assert w.evaluate_js("document.querySelector('.hero h1').innerText.includes('Test profile')")
                w.evaluate_js("document.querySelectorAll('.profile')[0].click()")
                Path("ui-result.txt").write_text(w.evaluate_js("document.body.innerText"),encoding="utf8")
                assert w.evaluate_js('document.body.innerText.includes("Restore safety")')
                w.evaluate_js("document.querySelector('[title^=Restore][title$=safety]').click()")
                time.sleep(2.1)
                assert w.evaluate_js("dlg.open")
                w.evaluate_js("finish()")
                time.sleep(2.1)
                assert file.read_text()=="before" and not lock.locked()
                w.evaluate_js("more()")
                assert w.evaluate_js("document.querySelector('dialog').open")
                w.evaluate_js("finish();page('settings')")
                w.evaluate_js("document.querySelector('button.switch').click()")
                time.sleep(.45)
                assert w.evaluate_js("dlg.open")
                w.evaluate_js("finish()")
                time.sleep(.2)
                w.evaluate_js("document.querySelectorAll('button.switch')[1].click()")
                time.sleep(.75)
                assert m.show_hidden_accounts
                assert not m.auto_var.get()

                time.sleep(.4)
                Path("settings-result.txt").write_text(w.evaluate_js("document.body.innerText"),encoding="utf8")
            except Exception:Path("ui-error.txt").write_text(traceback.format_exc())
            finally:
                if messagebox.pending: API().answer(None)
                time.sleep(.25)
                w.destroy()
        else:m.monitor()
    w.events.closed+=stop.set
    if hasattr(sys,'_MEIPASS'):
        for arch in ('win-arm64','win-x86'):
            (Path(sys._MEIPASS)/'webview/lib/runtimes'/arch/'native').mkdir(parents=True,exist_ok=True)
    webview.start(run,gui="edgechromium")
if __name__=="__main__":
    try:
        if not TEST:
            kernel=ctypes.windll.kernel32
            kernel.CreateMutexW.restype=ctypes.c_void_p
            mutex=kernel.CreateMutexW(None,False,"Local\\HuntAccountManager2")
            if kernel.GetLastError()==183:raise RuntimeError("Hunt Account Manager is already running.")
        main()
    except Exception as e:
        if TEST:Path("ui-error.txt").write_text(traceback.format_exc())
        else:ctypes.windll.user32.MessageBoxW(None,str(e),APP_NAME,16)


