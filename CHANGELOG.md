## 1.2.7
- Fixed backup/restore/override paths to use the detected Store Python userdata root consistently.
- Removed the obsolete Windows backup migration action.
- Updated dashboard action colors and labels; added GitHub link.

## v1.2.7
- Reduced Steam account tile dimensions and avatar display size for a denser account overview.
- Removed the "Last login unavailable" line from account tiles; account cards now show the account name, persona, and backup/active status only.

## v1.1.8
- Fixed startup crash: implemented the missing `latest_backup_path` method.
- Selects the newest non-empty `default` / `default_*` backup safely.
- Preserves existing release documentation and screenshot assets.

# Changelog

## v1.1.6
- Fixed startup crash caused by comparing timezone-aware and timezone-naive backup timestamps.
- Normalized backup timestamps to local timezone-aware values before sorting and display.
- Updated START.bat and BUILD_EXE.bat to use `python`/`python3` on PATH; removed reliance on the `py` launcher.


## v1.1.6
- Restyled the running dashboard to match the fictional preview image.
- Changed account cards to wider landscape-avatar tiles with consistent placeholders and clearer status colors.
- Updated launch/build interpreter detection to prefer python.exe and avoid relying on `py` when unavailable.


## v1.1.4
- Replaced `py`-only batch launch/build commands with Python launcher detection (`py`, `python`, or `python3`).
- Fixed backup “last saved” timestamps using explicit sidecar metadata instead of copied directory modification times.
- Added pre-switch automatic backup when using the in-app Switch Account action.
- Prevented unsafe post-switch backups from being assigned to the previous Steam account during monitoring.
- Kept timestamped backups rather than overwriting prior backup folders.
- Adjusted account tile text spacing to reduce clipped/wrapped labels.
- Added a privacy-safe, fictional application preview to the README.

## v1.1.3
- Compact Steam account gallery with square avatar tiles.
- Consistent placeholder layout for accounts whose profile images are unavailable.
- Cached avatar display during refresh.
- Active and selected account outlines.
- Backup status indicators.


## v1.1.7
- Fixed backup date ordering by using numeric Unix timestamps, avoiding naive/aware datetime comparisons.
- Added robust fallback handling for missing or malformed legacy timestamps.
- Refreshed userdata action buttons with consistent red/blue-grey styling.
- START.bat now closes after successful launch; failures remain visible.
- BUILD_EXE.bat now closes after successful build; failures remain visible.
- Preserved the README history and screenshot assets from v1.1.6.
