# WinXplorer development preview v0.1

## Ubuntu / Linux Mint test

Install distro packages, not pip packages:

```bash
sudo apt update
sudo apt install git python3-pyqt6 python3-gi gir1.2-glib-2.0 gvfs gvfs-backends gvfs-fuse
git clone --branch develop https://github.com/shrek1802/WinXplorer.git
cd WinXplorer
/usr/bin/python3 -m py_compile winxplorer.py
/usr/bin/python3 winxplorer.py
```

Use the system Python (not a virtual environment). No changes to your default file manager, graphics drivers, or file associations are made.

## Actual UI screenshot test

```bash
/usr/bin/python3 winxplorer.py --smoke-test
```

This constructs the Home and This PC views and captures the running window into two PNG files in the current working directory. Compare these with the owner's Windows 11-style references. This is a basic smoke test only; not a full functionality test.

## Implemented in the source

- Custom Qt shell and light/dark styles, tabs and history, editable address and search fields.
- Home shortcuts, mounted local drive tiles and capacity indicators.
- File detail view, local directory browsing, open files with system applications.
- GIO network namespace enumeration when Network is opened, periodic refresh while on Network, direct server URI browsing when accessible.
- Copy path and basic properties; read-only Trash browsing when supported.
- Original folder, drive and computer illustrations; other icons come from the installed theme.

## Still to implement/test

The app has not yet been run on a real Ubuntu desktop by the authoring environment. The appearance is not yet approved. Network results depend on GVfs backends, local network advertisements and permissions. Modern Windows WS-Discovery integration, SMB login/mount UI and persistent mapped drives are not implemented. Do not enable SMB1 as a workaround.

No copy/move/delete/rename actions yet. No recursive search, drag-and-drop, thumbnail previews, native breadcrumb buttons, installer, or default-file-manager integration. No claim of feature parity with Windows Explorer. Do not publish a stable release until these features and file safety are tested. Current Network tiles are not classified into device types unless metadata can reliably support it in a future build.

## Updating

```bash
cd WinXplorer
git pull
/usr/bin/python3 winxplorer.py
```

## Visual refinement preview

The current shell integrates tabs into the title bar using compositor-managed move/resize requests. To restore the native desktop frame if custom controls cause problems on your compositor:

```bash
/usr/bin/python3 winxplorer.py --native-frame
```

Home shows existing local files from the XDG recent-file history when available. Nothing is uploaded. Sort by name, modification time, type or size in normal folders. The New command can create a folder in local directories. The custom frame, Home history, sort controls and visual refinements require real desktop testing; no visual approval or stable-release claim has been made.

## Windows 11 Home visual target (2024 design)

Reference family: https://www.phonandroid.com/windows-11-va-faciliter-la-gestion-de-vos-fichiers-partages-voici-comment.html (dark Home screenshot with Recent, Favorites and Shared pills). Design measurements use logical pixels; compare at matching scale and window dimensions. Original coloured artwork is drawn by the app, not copied from Windows. Preserve dark blue-grey title/navigation area, neutral content surface, grouped sidebar with expandable drives, three-column quick access where space permits, and compact toolbar sequence.

Recent reads XDG history; Favourites are stored locally; Shared lists currently mounted non-local GVfs shares, not cloud-shared documents. Toolbar copy/cut/paste currently supports individual local files only; no overwrite, no recursive transfer or progress queue. Rename and trash use GIO, trash requests confirmation. Test on disposable files only. Share-like button copies the location, not a cloud share. All new behavior and visuals remain unverified on a real desktop. GitHub Actions workflow is intended to capture screenshots of the actual UI; it has not yet been confirmed successful.

## Drive inventory update

This PC uses lsblk (util-linux) plus QStorageInfo, instead of filtering only /media, /mnt and /run/media. It shows ordinary mounted data filesystems at other paths and ordinary unmounted filesystems, plus blank whole disks with no recognised filesystem. System/EFI/recovery partitions and swap, encrypted or RAID/LVM member containers are intentionally not offered as normal mountable data volumes. Click an unmounted data volume to request a mount through udisksctl (udisks2); no sudo, formatting, partition edits or automatic mounting. Refresh with F5. Drive tiles and the sidebar share the same inventory. The inventory is not a full disk-management tool. Test on Ubuntu before release.

If a disk is missing, compare with:

```bash
lsblk -o NAME,TYPE,SIZE,FSTYPE,LABEL,MOUNTPOINTS,MODEL
```

## Network discovery preview

Install the optional Ubuntu discovery tools and ensure GVfs SMB support is present:

```bash
sudo apt install avahi-utils iproute2 gvfs-backends gvfs-fuse
/usr/bin/python3 -m unittest -v test_network_discovery
/usr/bin/python3 winxplorer.py
```

Open Network. GIO network enumeration, IPv4 WS-Discovery (UDP multicast port 3702, TTL 1), and Avahi SMB DNS-SD run concurrently in a worker. Devices are grouped as Computers, Network storage (name-based NAS heuristic), or Other network locations. WSD-only devices display their IP address; a DNS-SD name is preferred if both advertisements resolve to the same IP. Some duplicate records can remain if their addresses cannot be matched. F5 or the Refresh button starts a new discovery; the open Network page refreshes every 30 seconds when idle. No general port scan, SMB1 enablement, or firewall changes are performed.

Click a discovered device to browse its SMB shares. If the native backend requests authentication, enter credentials in the GIO mount dialog; passwords are not saved by WinXplorer. If server-level browsing is blocked, use Connect to server with the exact URI (smb://HOST/SHARE), not a username/password embedded in a URL. Existing GVfs mounts can be shown in Home > Shared. Persistent mapped drives and automatic reconnection are not implemented yet.

Windows must have network discovery and sharing enabled; NAS devices must advertise SMB services to be discovered automatically. This release uses IPv4 for discovery and has not been tested against real Windows or QNAP hardware in the authoring environment. The parser tests are included but have not been executed there. Keep Nautilus installed as a fallback.

## Windows 11-style context menu

Right-click a file, folder, drive tile, navigation entry or empty file pane. A compact icon strip contains Cut, Copy, Paste, Rename, Path (copy location), and Delete (move to Trash). Disabled actions are contextual. The lower menu offers Open, Open in new tab/window, Open with registered Linux apps, Open in Terminal, favourites, New folder, Refresh, Properties including Unix ownership and permissions, and Show more options as an expanded text menu. Availability depends on the selected item and installed applications. Theme follows WinXplorer. No change to the main shell layout.

Single local file/folder clipboard entries use standard URI MIME and GNOME/KDE cut indicators. Multiple selected items and remote copy/paste are not supported yet. Transfers run in a worker, do not overwrite an existing destination, and refuse copying a folder into itself. Folder copies preserve symlinks. Cross-filesystem moves may be rejected rather than falling back to copy/delete. An interrupted directory copy can leave a partial destination; no automatic removal is attempted. Delete requests confirmation and uses GIO Trash, not permanent deletion. Test file operations on disposable data. The Properties dialog displays permissions but does not edit them. Path is deliberately not labelled Share because sharing is not implemented.

The smoke workflow now captures winxplorer-context-menu.png from the real Qt menu. Neither the desktop appearance nor file transfer behavior has been verified in the authoring environment.
