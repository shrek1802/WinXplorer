# WinXplorer

Windows familiarity. Linux freedom.

A Windows 11-inspired native Linux file manager, with original artwork and native GIO/GVfs integration. This is an early development project, not a stable replacement for Files/Nautilus.

## Design contract

The visual target is Windows 11 File Explorer: a compact tab strip, navigation arrows, breadcrumb/address and search fields, command bar, left navigation pane, grouped Home and This PC views, and detailed file rows. Both dark and light modes must preserve the same layout. The Network view groups computers and storage when reliable device metadata is available. Use original artwork, not Microsoft assets.

The project's owner must approve the actual running application's appearance before it is considered locked. Subsequent changes must preserve approved spacing, typography, colors, icons and layout unless explicitly approved. Screenshots must come from the application, not an aspirational mockup.

## Development

- `main`: project documentation and eventually stable tested releases.
- `develop`: experimental application code; do not use for irreplaceable files.
- Initial targets: Ubuntu and Linux Mint; Debian, Fedora, Arch and Flatpak are future packaging/testing targets.
- Network discovery: native GIO/GVfs, Samba and DNS-SD; WS-Discovery integration is planned. Discovery depends on network advertisements, firewall and available backends. Do not enable SMB1.
- File operations, preview, transfer queues, secure credential integration, packaging and accessibility need further testing and implementation.

See the develop branch for the current prototype when available. No stable release has been published.

License: to be selected by the project owner before public release; no third-party proprietary artwork is included.
