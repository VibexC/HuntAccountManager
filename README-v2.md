# <img src="docs/v2/hunt.svg" width="32" alt=""> Hunt Account Manager · 2.0 and 2.1

Manage Steam accounts and keep a separate **Hunt: Showdown 1896** profile for each one on Windows. Version 2.0 introduced the new interface and backup controls. Version 2.1 puts the account tiles across the top and the selected profile underneath.

[What's new in 2.1](#version-21) · [What's new in 2.0](#version-20) · [Switching accounts](#switching-accounts) · [Restoring a profile](#restoring-a-profile)

> This guide covers the Windows 2.x builds. See the [build instructions](BUILD.md) to run v2.1 from source. The previews below use fictional demo accounts and sample backup dates.

## Version 2.1

![Version 2.1 with six account tiles above the selected Steam account, Hunt profile, safety backup and history](docs/v2/accounts-21.png)

| Control | What changed |
| --- | --- |
| <img src="docs/v2/users.svg" width="18" alt=""> **Accounts** | Select a tile at the top. Tiles wrap into rows when you resize the window. A gold outline marks your selection. A green dot marks the verified Steam session. |
| <img src="docs/v2/search.svg" width="18" alt=""> **Search** | Filter by display name, Steam login name or Steam ID. The eye button shows or hides accounts you previously hid. |
| <img src="docs/v2/archive.svg" width="18" alt=""> **Hunt profile** | See the latest backup date and number of saved backups alongside **Restore** and **Import backup**. |
| <img src="docs/v2/history.svg" width="18" alt=""> **Backup history** | Review saved profiles below the safety copy, with the newest entry first. |

The default window width dropped from 1,100 to 816 pixels. The content stays centered in a wider window. Backup locations and retention rules are unchanged from 2.0.

## Version 2.0

Version 2.0 replaced the Tkinter interface with a dark HTML, CSS and JavaScript interface hosted by Python through pywebview and Microsoft Edge WebView2. The Windows EXE runs without a separate Python installation.

<details>
<summary>View the original 2.0 sidebar layout</summary>

![Version 2.0 with a searchable account sidebar and the selected profile on the right](docs/v2/accounts-20.png)

</details>

### Backup storage

| Location | What it holds | How to open it |
| --- | --- | --- |
| **Account backups** | The five newest regular backups per account, including imports and pre-switch saves. | Select an account and click the folder icon in **Hunt profile**. |
| **Safety backup** | One shared copy of the live profile from before the last restore. It uses none of the five account slots. | Click the folder icon in **Safety backup** or choose **Settings → Open safety folder**. |
| **Archive** | Older regular backups moved out of the list on the next save. They still use disk space. | Choose **Settings → Open archive**. |

The app looks for existing Hunt Account Manager data, including backups from Microsoft Store Python installations. Open **Settings** to check the actual storage location. If Hunt is missing, choose **Locate** next to **Hunt profile** and select the game's `USER\Profiles\default` folder.

## Switching accounts

**Automatic restore is off by default.** Enable it under **Settings → Automatic restore** if you want to load the incoming account's newest saved profile.

1. Close Hunt and check which Steam account has the green dot.
2. Select the destination account and click **Switch account**. Confirm the Steam restart. The manager attempts to back up the verified outgoing account before Steam closes.
3. Steam handles sign-in and may ask for Steam Guard. The manager does not save your password.
4. With automatic restore enabled, the manager waits for a verified account change to remain stable for at least eight seconds. It waits for Hunt to close before restoring. If the incoming account has no usable backup, the live profile stays in place.

Switching directly in Steam can trigger automatic restore while the manager is running. To save the outgoing profile first, click **Back up now** before switching externally.

## Restoring a profile

- **Restore a saved profile.** Close Hunt, select the signed-in Steam account, click **Restore** and choose a dated backup. Confirm the source and destination.
- **Undo a restore.** Click **Restore safety** or choose the safety entry in the restore picker. Check the timestamp carefully. The safety copy is shared across accounts and may belong to a different Steam user. Restoring it makes the current live profile the next safety copy.
- **Recover an archived profile.** Open the archive in Settings. Select the intended account and use **Import backup** to choose the individual saved profile folder. Then select **Restore** to apply it.

The **Activity** tab shows the current session's operations. If a restore fails, check the message there before trying again.

---

Interface icons by [Lucide](https://lucide.dev/) · [Icon license](docs/v2/LUCIDE-LICENSE.txt)
