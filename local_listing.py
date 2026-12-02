"""Fast local directory enumeration, independent of GUI and desktop services."""
import mimetypes
import os
from pathlib import Path
from datetime import datetime

# Initialise MIME extension lookup once rather than per directory entry.
mimetypes.init()

def size_text(n):
    n=float(max(n,0))
    for unit in ("B","KB","MB","GB","TB"):
        if n<1024 or unit=="TB":
            return f"{n:.0f} {unit}" if unit=="B" else f"{n:.1f} {unit}"
        n/=1024

def scan_local(path,cancelled=lambda:False):
    """List one level only. Directory symlinks may be opened, not traversed here."""
    rows=[]
    with os.scandir(path) as entries:
        for entry in entries:
            if cancelled(): break
            try:
                directory=entry.is_dir()
                info=entry.stat(follow_symlinks=False)
                stamp=info.st_mtime
                size=info.st_size
            except OSError:
                # A disappearing or unreadable entry must not prevent browsing.
                directory=False; stamp=0; size=0
            try: date=datetime.fromtimestamp(stamp).strftime("%d/%m/%Y %H:%M") if stamp else ""
            except (ValueError,OSError,OverflowError): date=""
            if directory:
                icon="folder"
            else:
                mime=mimetypes.guess_type(entry.name,strict=False)[0]
                icon=mime.replace("/","-") if mime else "text-x-generic"
            rows.append(dict(name=entry.name,location=Path(entry.path).as_uri(),
                directory=directory,date=date,timestamp=stamp,size_bytes=size,
                kind="File folder" if directory else "File",
                size="" if directory else size_text(size),icon=icon))
    return rows
