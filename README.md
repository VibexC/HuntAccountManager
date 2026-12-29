# Hunt Account Manager 2.1.1

Windows x64 test build. Use Python 3.12 with WebView2 installed and run Build_EXE.bat. Click Licenses for the bundled notices. See [third-party notices](THIRD_PARTY_NOTICES.md).

Switch between remembered Steam accounts and keep separate **Hunt: Showdown 1896** profiles on Windows.

[Windows releases](https://github.com/VibexC/HuntAccountManager/releases) · [2.0 and 2.1 guide](README-v2.md) · [Build from source](BUILD.md)

![The compact account tiles, profile actions and backup history in version 2.1, shown with fictional accounts](docs/v2/accounts-21.png)

## Get started

1. Use the supplied test EXE. The Windows x64 build uses Microsoft Edge WebView2. Python is only needed for the source version.
2. Close any earlier version of the manager. Open the EXE and check **Settings** for your Steam installation, live Hunt profile and backup folder.
3. Close Hunt. Select the account marked with a green dot and click **Back up now**. The gold border shows which account you selected.
4. To change accounts, select another tile and choose **Switch account**. Steam handles sign-in and may request Steam Guard.

**Automatic restore is off by default.** Enable it in Settings to apply the incoming account’s latest saved profile after a verified Steam account change. If you switch directly in Steam, back up your outgoing profile first.

## Backups and recovery

Each account shows its five newest backups. Older saves move to the archive on the next save. A separate safety copy is shared across accounts. Check its timestamp before using **Restore safety**, especially after switching accounts.

See the [illustrated guide](README-v2.md) for restoring a profile, opening the safety folder and importing archived backups. The [SHA-256 checksum](SHA256SUMS) applies to the standalone v2.1.1 local test EXE.

## Project

[Changelog](CHANGELOG.md) · [Contributing](CONTRIBUTING.md) · [Security](SECURITY.md) · [MIT license](LICENSE) · [Third-party notices](THIRD_PARTY_NOTICES.md)
