# Contributing

Thanks for considering a contribution.

## Before submitting changes
- Keep the application compatible with the supported Windows environment.
- Do not introduce changes that can overwrite or delete Hunt userdata without an explicit user action and a safety backup.
- Preserve existing backup files; do not silently replace older backups.
- Keep Steam account switching separate from Hunt userdata operations where possible.
- Do not log passwords, Steam Guard codes, session cookies, or other authentication secrets.
- Update `CHANGELOG.md`, `README.md`, and `APP_VERSION` when preparing a release.

## Testing
- Run `START.bat` on Windows and verify startup.
- Test account discovery with more than one locally remembered Steam account.
- Test the account gallery refresh without losing selection or cached avatars.
- Test backup and restore against a disposable test folder before using a real Hunt profile.
- Confirm that a safety backup is created before any overwrite.
- Test account switching with Steam Guard enabled; do not assume remembered credentials guarantee password-free login.

## Pull requests
Describe the user-visible change, list the tests performed, and include sanitized logs or screenshots when relevant.
