# Hunt Account Manager v1.2.1

A Windows desktop utility for managing locally remembered Steam accounts and backing up/restoring Hunt: Showdown 1896 profile userdata.

## Features
- Discover locally remembered Steam accounts from Steam's `config/loginusers.vdf`.
- Display Steam account names, persona names, and cached public profile images where available.
- Highlight the active and selected accounts separately.
- Back up the complete Hunt `USER/Profiles/default` directory, including nested files and folders.
- Import an existing backup folder into the selected Steam account without overwriting earlier backups.
- Select a saved backup when restoring.
- Create a safety backup before restore or override.
- Open the selected account's backup folder directly in File Explorer.
- Monitor Steam account changes and manage saved backups.
- Preserve timestamped backups rather than silently replacing previous backups.

## Requirements
- Windows 10 or Windows 11.
- Python 3.10+ for running from source.
- Steam installed with at least one remembered account.
- Pillow (installed by the launcher; used for profile-image handling).

## Run from source
1. Extract the ZIP, keeping the folder structure intact.
2. Run `START.bat` to install/check dependencies and launch the app.
3. Alternatively, run `START_HuntAccountManager.vbs` to start the GUI without a visible CMD window (requires `pythonw.exe` on PATH).

## Build a Windows executable
Run `BUILD_EXE.bat` on Windows. The script creates the existing feather-symbol ICO from the included base64 asset, installs/checks PyInstaller and Pillow, and builds:
`dist/HuntAccountManager-v1.2.1.exe`

The executable must be built on Windows; no prebuilt EXE is included in this source repository.

## Data and backups
Settings, logs, avatar cache, backup metadata, and userdata backups are stored under:
`%LOCALAPPDATA%\\HuntAccountManager`

Backups are stored under `Userdata/<SteamID64>/`. Existing backups are retained. The live Hunt profile is:
`steamapps\\common\\Hunt Showdown 1896\\USER\\Profiles\\default`

## Safety
- Close Hunt: Showdown before backing up, importing, restoring, or overriding userdata.
- Manual backup and restore are restricted to the currently active Steam account.
- Restore creates a safety copy of the current live profile before replacing it.
- Automatic account-change monitoring cannot safely reconstruct a pre-switch profile if the account was changed outside this app; use the in-app Switch Account action for the pre-switch backup workflow.
- Passwords are never stored by this application.
