# Security policy

## Reporting a vulnerability

Please do not publish passwords, Steam Guard codes, session cookies, or private account data in an issue.

For a security concern, contact the project maintainer privately through the contact method listed on the project's repository page. Include the affected version, Windows version, reproduction steps, and relevant sanitized logs.

## Sensitive data

Hunt Account Manager stores its settings, logs, avatar cache, and userdata backups under `%LOCALAPPDATA%\\HuntAccountManager` by default. Treat this directory as sensitive because userdata backups may contain personal game settings or identifiers. Do not share it publicly without reviewing its contents.

The application should not ask users to paste Steam passwords or Steam Guard codes into issue reports. Steam may independently request authentication during account switching.
