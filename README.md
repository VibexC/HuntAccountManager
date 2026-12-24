# Hunt Account Manager v1.2.9.1

A Windows desktop utility for managing locally remembered Steam accounts and backing up/restoring Hunt: Showdown 1896 profile userdata.

## Application preview

The screenshot below is an illustrative privacy-safe mock-up. Account names, avatars, dates, and Steam identifiers are fictional or masked; it is not a screenshot of a real user's Steam library.

![Hunt Account Manager v1.2.9.1 privacy-safe preview](docs/screenshots/HuntAccountManager-v1.1.8-demo.png)

## Features

- Discover locally remembered Steam accounts from Steam's `config/loginusers.vdf`.
- Display Steam account names, persona names, last-login dates, and cached profile images where available.
- Show a consistent placeholder when a profile image cannot be loaded.
- Highlight the active and selected accounts separately.
- Back up the complete Hunt `USER/Profiles/default` directory, including nested files and folders.
- Select a saved backup when restoring.
- Override the live Hunt userdata only after confirmation and a safety-backup step.
- Monitor Steam account changes and manage saved backups.
- When switching accounts with the in-app **Switch Account** button, create a timestamped backup of the currently detected account before Steam is closed, then restore the selected account's latest backup after the new Steam session is detected.
- Record backup creation timestamps, file counts, and byte sizes in a sidecar metadata file so displayed “last saved” times do not depend on copied folder modification times.

## Requirements

- Windows 10 or Windows 11.
- Python 3.10 or newer for running from source.
- Steam installed and at least one account remembered locally.
- Pillow (installed by the launcher; used for profile-image handling).

## Run from source

1. Extract the ZIP, keeping the `HuntAccountManager-v1.2.9` folder intact.
2. Install Python 3.10+ if it is not already installed.
3. Double-click `START.bat`.

The launcher first checks for `python.exe` / `python3.exe` and only falls back to the Python launcher (`py -3`) if needed. It installs the dependency in `requirements.txt` and starts the application. The setup console closes automatically after the GUI launches successfully. If setup fails, the console remains open so the error can be read. The GUI is launched without an attached CMD window; startup details are written to the application log.

## Build a Windows executable

1. Run `BUILD_EXE.bat` on Windows.
2. The script prefers `python.exe` / `python3.exe` and uses `py -3` only as a fallback, then installs/checks PyInstaller and Pillow.
3. The executable is written to `dist/HuntAccountManager-v1.2.9.1.exe`.

The executable must be built on Windows; this source archive does not contain a prebuilt EXE.

## Data and backups

Settings, logs, avatar cache, backup metadata, and userdata backups are stored under:

`%LOCALAPPDATA%\\HuntAccountManager`

The live Hunt profile directory is the `default` **folder** under:

`steamapps\\common\\Hunt Showdown 1896\\USER\\Profiles\\default`

The application may need you to locate this folder if Steam's library layout is non-standard.

## Automatic backup behavior

- **In-app switching:** Before closing Steam, the app attempts to back up the currently detected account's live Hunt `default` folder. If the folder is missing or empty, it asks whether you want to continue without that backup.
- **After switching:** Once the new Steam account is stable and Hunt is closed, the app restores that account's latest saved backup, if one exists.
- **External Steam switching:** If you switch accounts outside Hunt Account Manager, the app cannot reliably back up the previous account after Steam has already changed users. It deliberately does **not** assign the post-switch live folder to the previous account, because that could overwrite the wrong user's data. Use the app's Switch Account button for the pre-switch backup workflow.
- **Backups are not overwritten:** New backups are timestamped and retained. The newest recorded backup is selected for automatic restore; manual Restore lets you choose an older backup.

## Important safety notes

- Close Hunt: Showdown before restoring or overriding userdata.
- Keep an independent copy of your `default` folder before your first restore/override.
- Review the selected account and backup before confirming an overwrite.
- Steam may still request a password or Steam Guard verification during account switching. Remembered Steam credentials are controlled by Steam; this app does not guarantee password-free switching.
- Do not share your `%LOCALAPPDATA%\\HuntAccountManager` directory publicly; it may contain userdata backups and logs.

## Troubleshooting

- **No Steam accounts appear:** Start Steam, sign in to the accounts you want remembered, then use Refresh.
- **No profile picture:** The profile image may be unavailable, private, or temporarily unreachable. The account tile should still show its placeholder.
- **Hunt userdata not found:** Use the in-app folder selection to choose the `default` directory itself, not a file inside it.
- **Startup error:** Check `%LOCALAPPDATA%\\HuntAccountManager\\logs\\` and retain the console output from `START.bat`.
- **Build error:** Run `BUILD_EXE.bat` again with an active internet connection so PyInstaller dependencies can be installed.

## Project files

- `HuntAccountManager.py` — application source.
- `requirements.txt` — runtime dependency list.
- `START.bat` — source launcher.
- `BUILD_EXE.bat` — Windows executable build script.
- `CHANGELOG.md` — version history.
- `THIRD_PARTY_NOTICES.md` — third-party acknowledgements.
- `SECURITY.md` — security reporting and data-handling notes.
- `CONTRIBUTING.md` — contribution and testing guidance.

## License

This project is licensed under the MIT License. See `LICENSE`.

## v1.2.7 fixes

- Backup ordering uses normalized Unix timestamps rather than comparing Python datetime objects. This avoids crashes when older backups contain timezone-naive dates and newer backups contain timezone-aware dates.
- New backup metadata stores a numeric creation timestamp; legacy ISO dates remain readable. Corrupt or missing dates fall back to the folder modification time and then a stable default. Existing backups are kept.
- The action buttons have consistent red styling for switching/restoring/overriding and blue-grey styling for backup/location.
- `START.bat` closes its CMD window after a successful GUI launch. Setup failures still leave the console open; the GUI writes startup errors to `%LOCALAPPDATA%\HuntAccountManager\logs`.
- `BUILD_EXE.bat` closes after a successful build and remains open on failure.


## v1.2.7 changes

- Reduced account tile and avatar dimensions to show more Steam accounts at once.
- Removed the last-login display row so missing Steam timestamps no longer show “Last login unavailable”.


### Account visibility and backup status (v1.2.7)

Use **Hide selected Steam account** in the bottom options row to hide the currently selected account from the dashboard. Enable **Show all hidden Steam accounts** to display hidden accounts again. These choices persist between launches. At startup, the app checks each account's `Userdata/<SteamID>` backup directory. If the directory is missing, **NO BACKUP FOLDER** appears directly below the Steam account name; if the directory exists but contains no usable backup, the app shows **NO BACKUP YET**.


## v1.2.9 release notes

- Based on the v1.2.7 codebase, not the experimental optimized-source build.
- Hide selected Steam account, show all hidden Steam accounts, and unhide a selected hidden account using the same checkbox.
- Check backup folders at startup and refresh; show **NO BACKUP FOLDER** below the Steam account name when absent, or **NO BACKUP YET** when the folder exists but has no usable backup.


## v1.2.9.1 hotfix

Fixed startup initialization of the Hide/Unhide selected Steam account control. The hide/show behavior follows the working v1.2.8 logic, with the selected account label synchronized safely.
