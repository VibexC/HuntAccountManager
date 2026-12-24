# Changelog

## v1.2.1
- Added import of an existing Hunt userdata backup into the selected Steam account without overwriting existing backups.
- Added a button to open the selected account's backup folder.
- Fixed Steam avatar URL extraction by parsing the profile XML correctly, including CDATA values.
- Added the existing Tk feather symbol as the Windows executable icon.
- Added a silent VBS launcher for the Python GUI.
- Updated the EXE build script to package Pillow/PIL and apply the application icon.

## v1.2.0
- Added an action to open the selected Steam account's backup folder.
- Fixed Steam avatar URL extraction by parsing profile XML with ElementTree.
- Added backup storage location to the application log.
