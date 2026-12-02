#!/usr/bin/env python3
"""WinXplorer v0.1 development preview. Native Qt UI, GIO file browsing."""
import os
import sys
from pathlib import Path
import xml.etree.ElementTree as ET
import json
import subprocess
import shutil
import stat
from explorer_context import ExplorerMenu
from local_listing import scan_local
from functools import lru_cache
import time
import threading
from concurrent.futures import ThreadPoolExecutor
from network_discovery import discover_wsd, discover_mdns, merge_rows
from datetime import datetime
from urllib.parse import urlparse
import gi
gi.require_version("Gio", "2.0")
from gi.repository import Gio, GLib
from PyQt6.QtCore import Qt, QThreadPool, QRunnable, QObject, pyqtSignal, QUrl, QStorageInfo, QTimer, QSize, QRectF, QPointF, QEvent, QProcess, QMimeData, QByteArray
from PyQt6.QtGui import QIcon, QDesktopServices, QKeySequence, QShortcut, QFont, QPixmap, QPainter, QColor, QPen, QPainterPath, QLinearGradient, QPolygonF, QBrush
from PyQt6.QtWidgets import (QApplication, QMainWindow, QWidget, QVBoxLayout,
    QHBoxLayout, QLabel, QToolButton, QPushButton, QLineEdit, QTabBar, QTreeWidget,
    QTreeWidgetItem, QSplitter, QProgressBar, QMenu, QMessageBox, QHeaderView,
    QStyle, QFrame, QScrollArea, QStackedWidget, QGridLayout, QInputDialog, QSizePolicy, QButtonGroup, QDialog, QDialogButtonBox, QFormLayout, QCheckBox)

HOME = "winxplorer:home"
PC = "winxplorer:pc"
NET = "network:///"
TRASH = "trash:///"
ATTR = "standard::name,standard::display-name,standard::type,standard::size,standard::icon,time::modified,standard::target-uri"
FOLDERS = [("Desktop","user-desktop", "DESKTOP"), ("Downloads","folder-download","DOWNLOAD"),
           ("Documents","folder-documents","DOCUMENTS"), ("Pictures","folder-pictures","PICTURES"),
           ("Music","folder-music","MUSIC"), ("Videos","folder-videos","VIDEOS")]

def user_dir(key, fallback):
    enum = getattr(GLib.UserDirectory, "DIRECTORY_" + key)
    return GLib.get_user_special_dir(enum) or str(Path.home() / fallback)

def uri(value):
    if value.startswith("/") or value.startswith("~"):
        return Gio.File.new_for_path(os.path.expanduser(value)).get_uri()
    return value

def size_text(n):
    n = float(max(n, 0))
    for unit in ("B","KB","MB","GB","TB"):
        if n < 1024 or unit == "TB":
            return f"{n:.0f} {unit}" if unit == "B" else f"{n:.1f} {unit}"
        n /= 1024

@lru_cache(maxsize=256)
def icon(name, fallback=QStyle.StandardPixmap.SP_FileIcon):
    palette={
        "user-desktop":("#0877ae","#25b1dc","#0965ad"),
        "folder-download":("#168e82","#43c8af","#078a86"),
        "folder-documents":("#527fa6","#a6c3de","#527da5"),
        "folder-pictures":("#126eb7","#4cb8f2","#1364b1"),
        "folder-music":("#d76871","#f9a4ae","#bc4d80"),
        "folder-videos":("#7446af","#bf8ce9","#7644bb"),
        "folder":("#c38a20","#ffda78","#e7a52f"),
        "folder-home":("#c38a20","#ffda78","#e7a52f"),
    }
    if name not in palette and name not in ("user-home","computer","drive-harddisk","network-workgroup","user-trash","network-storage"):
        if name.startswith("folder"): name="folder"
        else:
            result=QIcon.fromTheme(name)
            return result if not result.isNull() else QApplication.style().standardIcon(fallback)
    canvas=QPixmap(96,96); canvas.fill(Qt.GlobalColor.transparent)
    p=QPainter(canvas); p.setRenderHint(QPainter.RenderHint.Antialiasing); p.scale(1.5,1.5)
    p.setPen(Qt.PenStyle.NoPen)
    def gradient(y,h,colors):
        g=QLinearGradient(0,y,0,y+h); g.setColorAt(0,QColor(colors[0])); g.setColorAt(1,QColor(colors[1])); return QBrush(g)
    def poly(points,color):
        p.setBrush(QColor(color)); p.drawPolygon(QPolygonF([QPointF(x,y) for x,y in points]))
    def line(x,y,a,b): p.drawLine(QPointF(x,y),QPointF(a,b))
    if name in palette:
        back,top,bottom=palette[name]
        p.setBrush(QColor(back)); p.drawRoundedRect(QRectF(3,9,28,23),3,3)
        p.setBrush(gradient(16,40,(top,back))); p.drawRoundedRect(QRectF(3,16,58,40),4,4)
        p.setBrush(QColor("#e7f2fb")); p.drawRoundedRect(QRectF(8,19,48,30),2,2)
        p.setBrush(gradient(25,34,(top,bottom))); p.drawRoundedRect(QRectF(3,25,58,33),4,4)
        pen=QPen(QColor("#f6fbff"),3.5); pen.setCapStyle(Qt.PenCapStyle.RoundCap); pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin); p.setPen(pen)
        if name=="folder-download":
            line(32,30,32,46); line(25,39,32,46); line(39,39,32,46); line(23,51,41,51)
        elif name=="folder-documents":
            p.setBrush(Qt.BrushStyle.NoBrush); p.drawRoundedRect(QRectF(23,29,18,24),2,2)
            for y in (35,41,47): line(27,y,37,y)
        elif name=="folder-pictures":
            p.setPen(Qt.PenStyle.NoPen); poly([(12,54),(28,34),(43,54)],"#e8f5ff"); poly([(29,54),(45,40),(56,54)],"#a6d7f7")
            p.setBrush(QColor("#e9f6ff")); p.drawEllipse(QRectF(44,30,8,8))
        elif name=="folder-music":
            p.setBrush(QColor("#fff2f4")); p.drawEllipse(QRectF(21,44,9,7)); line(30,47,30,31); line(30,31,42,36); line(42,36,42,40)
        elif name=="folder-videos":
            p.setPen(Qt.PenStyle.NoPen); poly([(25,29),(44,41),(25,53)],"#fff4ff")
        elif name=="user-desktop":
            p.setBrush(Qt.BrushStyle.NoBrush); p.drawRoundedRect(QRectF(19,30,26,17),2,2); line(32,47,32,52); line(26,52,38,52)
    elif name=="user-home":
        poly([(6,30),(32,7),(58,30),(52,36),(32,19),(12,36)],"#d9a78c")
        p.setBrush(QColor("#e8e0d6")); p.drawRoundedRect(QRectF(13,29,38,29),3,3)
        p.setBrush(QColor("#8699a8")); p.drawRoundedRect(QRectF(27,39,12,19),2,2)
    elif name=="user-trash":
        p.setBrush(QColor("#b8c5ce")); p.drawRoundedRect(QRectF(14,16,36,42),5,5); p.drawRoundedRect(QRectF(10,10,44,7),2,2)
        p.setBrush(QColor("#679987")); p.drawEllipse(QRectF(24,29,16,16))
    elif name=="network-storage":
        p.setBrush(gradient(5,53,("#b7c2d1","#536174"))); p.drawRoundedRect(QRectF(11,5,42,54),5,5)
        for x in (16,34):
            p.setBrush(QColor("#263746")); p.drawRoundedRect(QRectF(x,12,14,39),2,2)
            p.setBrush(QColor("#70d5ad")); p.drawEllipse(QRectF(x+5,43,4,4))
    elif name=="drive-harddisk":
        p.setBrush(gradient(10,42,("#e3e8ee","#8e9cae"))); p.drawRoundedRect(QRectF(5,12,54,41),6,6)
        p.setBrush(QColor("#4d5968")); p.drawRoundedRect(QRectF(8,41,48,9),2,2)
        p.setBrush(QColor("#67d4a7")); p.drawEllipse(QRectF(46,44,4,4))
    else:
        p.setBrush(QColor("#a9b7c6")); p.drawRoundedRect(QRectF(4,6,56,42),4,4)
        p.setBrush(gradient(10,32,("#55c5f5","#1265b3"))); p.drawRoundedRect(QRectF(8,10,48,33),2,2)
        p.setBrush(QColor("#a9b7c6")); p.drawRect(QRectF(28,48,8,9)); p.drawRoundedRect(QRectF(19,56,26,4),2,2)
        if name=="network-workgroup":
            p.setBrush(QColor("#63c9a9")); p.drawEllipse(QRectF(39,33,23,23))
            p.setPen(QPen(QColor("#e1fff7"),1.5)); p.drawEllipse(QRectF(44,33,13,23)); p.drawLine(QPointF(40,44),QPointF(61,44))
    p.end()
    return QIcon(canvas)

def storage_rows():
    """Read-only inventory: mounted volumes, and ordinary unmounted filesystems."""
    rows=[]
    seen=set()
    devices=set()
    errors=[]
    def mounted(path, name, device=""):
        if path in seen: return
        st=QStorageInfo(path)
        if not st.isValid() or not st.isReady() or st.bytesTotal()<=0: return
        seen.add(path)
        total=st.bytesTotal(); free=max(0,st.bytesAvailable())
        rows.append(dict(name="Local Disk (System)" if path=="/" else name,
            location=uri(path),directory=True,kind="Drive",icon="drive-harddisk",
            size=f"{size_text(free)} free of {size_text(total)}",
            percent=max(0,min(100,int(100*(total-free)/total))),device=device,
            drive=True,mounted=True))
    mounted("/","Local Disk (System)")
    try:
        proc=subprocess.run(["lsblk","--json","--bytes","--output",
            "NAME,PATH,TYPE,FSTYPE,LABEL,SIZE,MOUNTPOINTS,MODEL,PARTTYPE"],
            capture_output=True,text=True,check=True,timeout=4)
        roots=json.loads(proc.stdout).get("blockdevices",[])
        excluded={"swap","crypto_LUKS","LVM2_member","linux_raid_member","zfs_member","swsuspend","BitLocker"}
        special_types={"c12a7328-f81f-11d2-ba4b-00a0c93ec93b","21686148-6449-6e6f-744e-656564454649","e3c9e316-0b5c-4db8-817d-f92df00215ae","de94bba4-06d1-4d40-a16a-bfd50179d6ac","0xef","0x27"}
        def visit(node, model=""):
            dev=node.get("path") or ""
            typ=node.get("type") or ""
            fs=node.get("fstype") or ""
            model=(node.get("model") or model).strip()
            label=node.get("label") or ""
            children=node.get("children") or []
            points=[p for p in node.get("mountpoints") or [] if p and p.startswith("/")]
            partition=(node.get("parttype") or "").lower()
            if dev and typ not in ("loop","rom") and dev not in devices:
                devices.add(dev)
                name=label or ((model+" ("+node["name"]+")") if model else node["name"])
                ordinary=partition not in special_types and fs not in excluded
                for path in points:
                    if path in ("/boot","/boot/efi") or path.startswith(("/snap/","/boot/","/var/lib/snapd/","/run/snapd/")): continue
                    if ordinary: mounted(path,label or (Path(path).name if path!="/" else name),dev)
                if ordinary and not points and fs and not children:
                    rows.append(dict(name=name,location="winxplorer:device:"+dev,directory=True,
                        kind="Unmounted drive",icon="drive-harddisk",size=f"{size_text(node.get('size') or 0)} • Click to mount",
                        drive=True,mounted=False,device=dev,can_mount=True))
                elif not points and not children and typ=="disk" and not fs:
                    rows.append(dict(name=name,location="winxplorer:device:"+dev,directory=True,
                        kind="No recognised filesystem",icon="drive-harddisk",size=f"{size_text(node.get('size') or 0)} • No filesystem",
                        drive=True,mounted=False,device=dev,can_mount=False))
            for child in children: visit(child,model)
        for node in roots: visit(node)
    except (OSError,ValueError,subprocess.SubprocessError) as e:
        errors.append(str(e))
    # Preserve other real mounted data volumes, including mountpoints outside
    # /media and /mnt, without listing pseudo-filesystems or container mounts.
    for st in QStorageInfo.mountedVolumes():
        path=st.rootPath()
        dev=bytes(st.device()).decode(errors="replace")
        if path in ("/boot","/boot/efi") or path.startswith(("/snap/","/boot/","/var/lib/snapd/","/run/snapd/")): continue
        if dev.startswith("/dev/") and not dev.startswith(("/dev/loop","/dev/ram")):
            mounted(path,st.displayName() or Path(path).name or path,dev)
    return rows,errors

def title_for(location):
    if location == HOME: return "Home"
    if location == PC: return "This PC"
    if location == NET: return "Network"
    if location == TRASH: return "Recycle Bin"
    f = Gio.File.new_for_uri(location)
    return f.get_basename() or f.get_parse_name()

class Result(QObject):
    ready = pyqtSignal(int, object, str)

def gio_rows(location, timeout=12, cancellable=None):
    rows=[]
    cancellable=cancellable if cancellable is not None else Gio.Cancellable()
    timer=threading.Timer(timeout,cancellable.cancel)
    timer.daemon=True; timer.start()
    try:
        folder=Gio.File.new_for_uri(location)
        enum=folder.enumerate_children(ATTR,Gio.FileQueryInfoFlags.NONE,cancellable)
        try:
            while True:
                info=enum.next_file(cancellable)
                if info is None: break
                child=enum.get_child(info)
                kind=info.get_file_type()
                target=info.get_attribute_string("standard::target-uri")
                directory=kind==Gio.FileType.DIRECTORY
                shortcut=kind in (Gio.FileType.SHORTCUT,Gio.FileType.MOUNTABLE)
                stamp=info.get_attribute_uint64("time::modified")
                try: date=datetime.fromtimestamp(stamp).strftime("%d/%m/%Y %H:%M") if stamp else ""
                except (ValueError,OSError,OverflowError): date=""
                gicon=info.get_icon()
                names=gicon.get_names() if isinstance(gicon,Gio.ThemedIcon) else []
                row=dict(name=info.get_display_name(),location=target or child.get_uri(),
                    directory=directory or shortcut,date=date,timestamp=stamp,size_bytes=info.get_size(),
                    kind="File folder" if directory else ("Network location" if shortcut else "File"),
                    size="" if directory or shortcut else size_text(info.get_size()),
                    icon=names[0] if names else ("folder" if directory else "text-x-generic"))
                if location==NET:
                    row["network_group"]="Other network locations"
                    row["source"]="gio"
                    if row["location"].startswith("smb://"):
                        parsed=urlparse(row["location"])
                        if parsed.hostname and parsed.path in ("","/"):
                            row.update(network_group="Computers",kind="SMB file server",icon="computer")
                            try:
                                import ipaddress
                                row["address"]=str(ipaddress.ip_address(parsed.hostname))
                            except ValueError: pass
                    row["directory"]=True
                rows.append(row)
        finally: enum.close(cancellable)
        return rows,""
    except GLib.Error as e:
        prefix="AUTH_REQUIRED: " if e.matches(Gio.io_error_quark(),Gio.IOErrorEnum.NOT_MOUNTED) or e.matches(Gio.io_error_quark(),Gio.IOErrorEnum.PERMISSION_DENIED) else ""
        return rows,prefix+str(e)
    finally: timer.cancel()

class StorageResult(QObject):
    ready=pyqtSignal(object,object)

class StorageScan(QRunnable):
    def __init__(self,signal):
        super().__init__()
        self.signal=signal
    def run(self):
        try: rows,errors=storage_rows()
        except Exception as e: rows,errors=[],[str(e)]
        self.signal.ready.emit(rows,errors)

class TransferResult(QObject):
    done=pyqtSignal(str,bool,str,str)

class LocalTransfer(QRunnable):
    def __init__(self,source_uri,destination_uri,move,signal):
        super().__init__()
        self.source_uri,self.destination_uri,self.move,self.signal=source_uri,destination_uri,move,signal
    def run(self):
        error=""
        try:
            source=Gio.File.new_for_uri(self.source_uri)
            directory=Gio.File.new_for_uri(self.destination_uri)
            src=source.get_path(); parent=directory.get_path()
            if not src or not parent or not os.path.isdir(parent) or not os.path.lexists(src):
                raise ValueError("Source or destination is not an accessible local path.")
            if not source.get_basename() or os.path.realpath(src)=="/":
                raise ValueError("Cannot transfer a filesystem root.")
            target=directory.get_child(source.get_basename())
            dst=target.get_path()
            if os.path.lexists(dst): raise FileExistsError("An item with that name already exists. Nothing was overwritten.")
            if os.path.isdir(src) and not os.path.islink(src):
                real_source=os.path.realpath(src)
                if os.path.commonpath([real_source,os.path.realpath(parent)])==real_source:
                    raise ValueError("Cannot copy or move a folder into itself.")
            flags=Gio.FileCopyFlags.NOFOLLOW_SYMLINKS
            if self.move:
                source.move(target,flags|Gio.FileCopyFlags.NO_FALLBACK_FOR_MOVE,None,None,None)
            elif os.path.isdir(src) and not os.path.islink(src):
                shutil.copytree(src,dst,symlinks=True,dirs_exist_ok=False)
            elif os.path.islink(src) or os.path.isfile(src):
                source.copy(target,flags,None,None,None)
            else: raise ValueError("This file type cannot be copied.")
        except Exception as e: error=str(e)
        self.signal.done.emit(self.source_uri,self.move,self.destination_uri,error)

class Scan(QRunnable):
    def __init__(self, token, location, signal, cancel):
        super().__init__()
        self.token,self.location,self.signal=token,location,signal
        self.cancel=cancel
    def run(self):
        try:
            if self.cancel.is_cancelled(): return
            if self.location.startswith("file://"):
                path=Gio.File.new_for_uri(self.location).get_path()
                if not path: raise ValueError("Invalid local path")
                rows=scan_local(path,self.cancel.is_cancelled)
                rows.sort(key=lambda r:(not r["directory"],r["name"].casefold()))
                if not self.cancel.is_cancelled(): self.signal.ready.emit(self.token,rows,"")
            elif self.location==NET:
                with ThreadPoolExecutor(max_workers=3) as pool:
                    native=pool.submit(gio_rows,NET,8,self.cancel)
                    wsd=pool.submit(discover_wsd)
                    mdns=pool.submit(discover_mdns)
                    rows,error=native.result()
                    for future in (wsd,mdns):
                        try: rows.extend(future.result())
                        except Exception: pass
                if not self.cancel.is_cancelled(): self.signal.ready.emit(self.token,merge_rows(rows),"")
            else:
                rows,error=gio_rows(self.location,cancellable=self.cancel)
                rows.sort(key=lambda r:(not r["directory"],r["name"].casefold()))
                if not self.cancel.is_cancelled(): self.signal.ready.emit(self.token,rows,error)
        except Exception as e:
            if not self.cancel.is_cancelled(): self.signal.ready.emit(self.token,[],str(e))

def symbol(name, dark=True):
    pix=QPixmap(48,48)
    pix.fill(Qt.GlobalColor.transparent)
    p=QPainter(pix)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.scale(2,2)
    pen=QPen(QColor("#e0e0e0" if dark else "#343434"),1.5)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    p.setPen(pen)
    def line(x,y,a,b): p.drawLine(QPointF(x,y),QPointF(a,b))
    if name in ("back","forward","up","chevron"):
        if name=="back": line(4,12,20,12); line(4,12,11,5); line(4,12,11,19)
        elif name=="forward": line(4,12,20,12); line(20,12,13,5); line(20,12,13,19)
        elif name=="up": line(12,20,12,4); line(12,4,5,11); line(12,4,19,11)
        else: line(9,6,15,12); line(15,12,9,18)
    elif name=="refresh":
        p.drawArc(QRectF(4,4,16,16),40*16,300*16); line(19,3,19,10); line(19,10,12,10)
    elif name=="plus": line(5,12,19,12); line(12,5,12,19)
    elif name=="close": line(6,6,18,18); line(18,6,6,18)
    elif name=="minimize": line(5,12,19,12)
    elif name=="maximize": p.drawRect(QRectF(5,5,14,14))
    elif name=="restore": p.drawRect(QRectF(4,8,12,12)); line(8,4,20,4); line(20,4,20,16)
    elif name=="search": p.drawEllipse(QRectF(3,3,12,12)); line(14,14,21,21)
    elif name=="cut":
        p.setPen(QPen(QColor("#71b9dc"),1.5)); p.drawEllipse(QRectF(3,15,6,6)); p.drawEllipse(QRectF(15,15,6,6)); line(7,15,19,3); line(17,15,5,3)
    elif name=="paste":
        p.drawRoundedRect(QRectF(5,5,14,16),2,2); p.drawRoundedRect(QRectF(8,2,8,5),2,2)
    elif name=="rename":
        p.drawRoundedRect(QRectF(3,6,18,12),2,2); line(12,4,12,20); line(9,4,15,4); line(9,20,15,20)
    elif name=="trash":
        p.drawRoundedRect(QRectF(6,7,12,14),2,2); line(4,5,20,5); line(9,3,15,3); line(10,10,10,17); line(14,10,14,17)
    elif name=="share":
        p.drawRoundedRect(QRectF(3,9,15,12),2,2); line(11,11,21,3); line(14,3,21,3); line(21,3,21,10)
    elif name=="copy":
        p.drawRoundedRect(QRectF(8,7,12,14),2,2); line(4,16,4,3); line(4,3,15,3)
    elif name=="new":
        p.drawRoundedRect(QRectF(4,4,16,16),3,3); line(8,12,16,12); line(12,8,12,16)
    elif name=="properties":
        p.drawEllipse(QRectF(3,3,18,18)); line(12,11,12,17); p.drawPoint(QPointF(12,7))
    elif name=="sort":
        for y,w in ((6,17),(12,12),(18,7)): line(4,y,w+4,y)
    elif name=="view":
        for y in (6,12,18):
            p.drawPoint(QPointF(4,y)); line(8,y,20,y)
    elif name=="open":
        p.drawRoundedRect(QRectF(3,5,14,15),2,2); line(10,12,21,12); line(17,8,21,12); line(17,16,21,12)
    elif name=="network":
        p.drawRoundedRect(QRectF(3,3,18,12),2,2); line(12,15,12,20); line(7,20,17,20)
    elif name=="terminal":
        p.drawRoundedRect(QRectF(3,4,18,16),2,2); line(7,9,11,12); line(11,12,7,15); line(13,15,17,15)
    elif name=="star":
        path=QPainterPath(); path.moveTo(12,3)
        for x,y in ((15,9),(22,9),(17,14),(19,21),(12,17),(5,21),(7,14),(2,9),(9,9),(12,3)): path.lineTo(x,y)
        p.drawPath(path)
    elif name=="more":
        for x in (5,12,19): p.drawEllipse(QRectF(x-0.8,11.2,1.6,1.6))
    p.end()
    return QIcon(pix)

class TitleGrip(QWidget):
    """Empty title-strip space: compositor-managed move and maximize."""
    def mousePressEvent(self,event):
        if event.button()==Qt.MouseButton.LeftButton:
            handle=self.window().windowHandle()
            if handle: handle.startSystemMove()
            event.accept()
        else: super().mousePressEvent(event)

    def mouseDoubleClickEvent(self,event):
        if event.button()==Qt.MouseButton.LeftButton:
            self.window().toggle_maximize()
            event.accept()
        else: super().mouseDoubleClickEvent(event)

def recent_files(limit=16):
    source=Path(os.environ.get("XDG_DATA_HOME",str(Path.home()/".local/share")))/"recently-used.xbel"
    try:
        if source.stat().st_size>10_000_000: return []
        root=ET.parse(source).getroot()
    except (OSError,ET.ParseError):
        return []
    rows=[]
    bookmarks=sorted(root.findall("bookmark"),key=lambda b:b.get("modified",""),reverse=True)
    for book in bookmarks:
        loc=book.get("href","")
        if not loc.startswith("file://"): continue
        f=Gio.File.new_for_uri(loc)
        path=f.get_path()
        if not path or not os.path.isfile(path): continue
        try: stat=os.stat(path)
        except OSError: continue
        rows.append(dict(name=f.get_basename() or path,location=loc,directory=False,
                         kind=Path(path).suffix.upper().lstrip(".") or "File",
                         date=datetime.fromtimestamp(stat.st_mtime).strftime("%d/%m/%Y %H:%M"),
                         size=size_text(stat.st_size),icon="text-x-generic",
                         folder=str(Path(path).parent)))
        if len(rows)>=limit: break
    return rows

def stylesheet(dark):
    bg, panel, field, hover, selected, fg, muted, border, accent = (
        ("#202020","#191919","#292c34","#303030","#343434","#f5f5f5","#b7b7b7","#343434","#63c8f5") if dark else
        ("#f3f3f3","#ffffff","#ffffff","#e8eef6","#cce1f9","#202020","#606060","#dcdcdc","#145da0"))
    return f"""
    QWidget {{ color: {fg}; font-size: 15px; }}
    QMainWindow, QWidget#shell, QWidget#tabStrip, QWidget#navBar {{ background: {bg}; }}
    QWidget#surface, QWidget#sidePanel, QWidget#tilePage, QTreeWidget, QScrollArea {{ background: {panel}; }}
    QWidget#commandBar {{ background: {bg}; border-top: 1px solid {border}; border-bottom: 1px solid {border}; }}
    QTabBar::tab {{ background: {bg}; width: 210px; height: 39px; padding: 0 12px; border: 0; margin-right: 2px; }}
    QTabBar::tab:selected {{ background: {field}; border-top-left-radius: 7px; border-top-right-radius: 7px; }}
    QTabBar::tab:hover {{ background: {hover}; }}
    QLineEdit, QWidget#addressShell {{ background: {field}; border: 1px solid {border}; border-radius: 6px; }}
    QLineEdit {{ padding: 6px 10px; selection-background-color: #2679cb; min-height: 24px; }}
    QWidget#addressShell QLineEdit {{ border: 0; background: transparent; }}
    QWidget#crumbs {{ background: transparent; }}
    QPushButton, QToolButton {{ background: transparent; border: 1px solid transparent; border-radius: 5px; padding: 5px 8px; }}
    QPushButton:hover, QToolButton:hover {{ background: {hover}; }}
    QPushButton:disabled, QToolButton:disabled {{ color: {muted}; }}
    QToolButton#navButton {{ padding: 3px; }}
    QToolButton#windowButton {{ border: 0; border-radius: 0; padding: 0; }}
    QToolButton#windowClose:hover {{ background: #c42b35; border-radius: 0; }}
    QWidget#tabStrip {{ border-bottom: 1px solid {border}; background: {("#131a28" if dark else "#e5ebf3")}; }}
    QWidget#navBar {{ background: {("#20252f" if dark else "#edf1f6")}; }}
    QPushButton#homePill {{ background: {hover}; border: 0; border-radius: 16px; padding: 7px 14px; }}
    QPushButton#homePill:checked {{ background: {accent}; color: {("#14222d" if dark else "#ffffff")}; }}
    QTreeWidget#recentList::item {{ height: 44px; border: 1px solid transparent; }}
    QTreeWidget#recentList::item:selected {{ border: 1px solid {accent}; border-radius: 4px; }}
    QLabel#tileSub {{ color: {muted}; font-size: 13px; }}
    QLabel#pinMark {{ color: {muted}; font-size: 12px; }}
    QLabel#sectionHeading {{ font-size: 17px; font-weight: 600; color: {fg}; }}
    QTreeWidget {{ border: 0; outline: 0; }}
    QTreeWidget::item {{ height: 28px; padding: 1px 6px; border: 1px solid transparent; }}
    QTreeWidget::item:hover {{ background: {hover}; }}
    QTreeWidget::item:selected {{ background: {selected}; color: {fg}; border-color: #607080; }}
    QTreeWidget#sidebar::item {{ height: 36px; padding-left: 8px; border-radius: 0; border: none; }}
    QTreeWidget#sidebar::item:selected {{ background: {selected}; border: none; }}
    QHeaderView::section {{ background: {panel}; color: {muted}; border: 0; border-right: 1px solid {border}; padding: 8px; }}
    QSplitter::handle {{ background: {border}; width: 1px; }}
    QLabel#muted {{ color: {muted}; font-size: 13px; background: transparent; }}
    QLabel#groupTitle {{ font-size: 15px; font-weight: 600; color: {accent}; }}
    QWidget#tile {{ background: transparent; border-radius: 5px; }}
    QWidget#tile:hover {{ background: {hover}; }}
    QFrame#rule {{ background: {border}; border: 0; max-height: 1px; }}
    QMenu {{ background: {field}; border: 1px solid {border}; padding: 5px; }}
    QMenu::item {{ padding: 7px 22px; }}
    QMenu::item:selected {{ background: {hover}; }}
    QProgressBar {{ background: {border}; border: 0; height: 7px; }}
    QProgressBar::chunk {{ background: #2588de; }}
    """

class Window(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("WinXplorer")
        self.custom_frame="--native-frame" not in sys.argv
        if self.custom_frame:
            self.setWindowFlag(Qt.WindowType.FramelessWindowHint,True)
        self.resize(1120, 720)
        self.setMinimumSize(760, 460)
        self.dark = True
        self.home_mode="Recent"
        self.clipboard_file=None
        self.transfer_busy=False
        self.transfer_result=TransferResult()
        self.transfer_result.done.connect(self.transfer_finished)
        self.remote_mount=None
        self.mount_attempted=set()
        self.favorites_path=Path(os.environ.get("XDG_CONFIG_HOME",str(Path.home()/".config")))/"winxplorer"/"favorites.json"
        try: self.favorites=set(json.loads(self.favorites_path.read_text()))
        except (OSError,ValueError,TypeError): self.favorites=set()
        self.setStyleSheet(stylesheet(self.dark))
        self.tabs_data = []
        self.token = 0
        self.signal = Result()
        self.signal.ready.connect(self.render_result)
        self.pool = QThreadPool.globalInstance()
        self.nav_pool=QThreadPool(self)
        self.nav_pool.setMaxThreadCount(4)
        self.scan_cancel=None
        self.storage_result=StorageResult()
        self.storage_result.ready.connect(self.storage_finished)
        self.storage_busy=False
        self.storage_rescan=False
        self.pending_mount=None
        self.rows = []
        self.render_queue=[]
        self.clipboard_cached=None
        self.resize_timer=QTimer(self)
        self.resize_timer.setSingleShot(True)
        self.resize_timer.timeout.connect(self.resize_tiles)
        self.row_timer=QTimer(self)
        self.row_timer.setSingleShot(True)
        self.row_timer.timeout.connect(self.append_rows)
        self.root = QWidget(objectName="shell")
        self.setCentralWidget(self.root)
        outer = QVBoxLayout(self.root)
        outer.setContentsMargins(0,0,0,0)
        outer.setSpacing(0)
        self.symbols=[]
        tabstrip=QWidget(objectName="tabStrip")
        tabrow = QHBoxLayout(tabstrip)
        tabrow.setContentsMargins(8,5,8,0)
        tabrow.setSpacing(3)
        self.tabs = QTabBar()
        self.tabs.setExpanding(False)
        self.tabs.setTabsClosable(False)
        self.tabs.setIconSize(QSize(19,19))
        self.tabs.currentChanged.connect(self.switch_tab)
        self.tabs.tabCloseRequested.connect(self.close_tab)
        tabrow.addWidget(self.tabs)
        tabrow.addWidget(self.tool("plus", lambda: self.add_tab(HOME), "New tab"))
        grip=TitleGrip()
        grip.setMinimumWidth(28)
        grip.setSizePolicy(QSizePolicy.Policy.Expanding,QSizePolicy.Policy.Expanding)
        tabrow.addWidget(grip,1)
        self.max_button=None
        if self.custom_frame:
            for sym,callback,tip in [("minimize",self.showMinimized,"Minimize"),("maximize",self.toggle_maximize,"Maximize or restore"),("close",self.close,"Close window")]:
                b=self.tool(sym,callback,tip)
                b.setObjectName("windowClose" if sym=="close" else "windowButton")
                b.setFixedSize(46,40)
                b.setIconSize(QSize(17,17))
                tabrow.addWidget(b)
                if sym=="maximize": self.max_button=b
        outer.addWidget(tabstrip)
        navbox=QWidget(objectName="navBar")
        nav = QHBoxLayout(navbox)
        nav.setContentsMargins(8,8,8,8)
        self.back = self.tool("back", lambda: self.go(-1), "Back")
        self.forward = self.tool("forward", lambda: self.go(1), "Forward")
        nav.addWidget(self.back); nav.addWidget(self.forward)
        nav.addWidget(self.tool("up", self.up, "Up"))
        nav.addWidget(self.tool("refresh", self.refresh, "Refresh"))
        self.address = QLineEdit()
        self.address.setPlaceholderText("Enter a path or smb://server/share")
        self.address.returnPressed.connect(self.enter_address)
        self.address_shell=QWidget(objectName="addressShell")
        address_layout=QHBoxLayout(self.address_shell)
        address_layout.setContentsMargins(4,0,4,0)
        address_layout.setSpacing(0)
        self.address_stack=QStackedWidget()
        self.crumbs=QWidget(objectName="crumbs")
        self.crumb_layout=QHBoxLayout(self.crumbs)
        self.crumb_layout.setContentsMargins(0,0,0,0)
        self.crumb_layout.setSpacing(1)
        self.address_stack.addWidget(self.crumbs)
        self.address_stack.addWidget(self.address)
        address_layout.addWidget(self.address_stack,1)
        edit=self.tool("chevron",self.edit_address,"Edit address")
        address_layout.addWidget(edit)
        self.address_shell.setFixedHeight(38)
        nav.addWidget(self.address_shell,1)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search current folder")
        self.search.textChanged.connect(self.filter_rows)
        self.search_action=self.search.addAction(symbol("search",self.dark),QLineEdit.ActionPosition.LeadingPosition)
        self.search.setFixedHeight(38)
        self.search.setMinimumWidth(160)
        self.search.setMaximumWidth(330)
        self.search.setSizePolicy(QSizePolicy.Policy.Preferred,QSizePolicy.Policy.Fixed)
        nav.addWidget(self.search,1)
        nav.setStretchFactor(self.address_shell,4)
        outer.addWidget(navbox)
        commandbox=QWidget(objectName="commandBar")
        commandbox.setFixedHeight(52)
        command = QHBoxLayout(commandbox)
        command.setContentsMargins(10,3,10,3)
        command.setSpacing(5)
        self.new_button=self.tool("new",self.new_folder,"New folder","New")
        command.addWidget(self.new_button)
        self.file_buttons={}
        for sym,cb,tip in [("cut",lambda:self.stage_file(True),"Cut"),("copy",lambda:self.stage_file(False),"Copy"),
                           ("paste",self.paste_file,"Paste"),("rename",self.rename_file,"Rename"),
                           ("share",self.copy_path,"Copy location"),("trash",self.trash_file,"Move to Recycle Bin")]:
            button=self.tool(sym,cb,tip)
            command.addWidget(button); self.file_buttons[sym]=button
        divider=QFrame(); divider.setFrameShape(QFrame.Shape.VLine); divider.setFixedHeight(28); command.addWidget(divider)
        command.addWidget(self.tool("sort",self.sort_menu,"Sort files","Sort"))
        command.addWidget(self.tool("view",self.toggle_details,"Change view","View"))
        command.addWidget(self.tool("more",self.more_menu,"More options"))
        command.addStretch()
        outer.addWidget(commandbox)
        split = QSplitter(Qt.Orientation.Horizontal)
        self.side = QTreeWidget()
        self.side.setHeaderHidden(True)
        self.side.setRootIsDecorated(True)
        self.side.setIndentation(15)
        self.side.setObjectName("sidebar")
        self.side.setIconSize(QSize(22,22))
        self.side.setColumnCount(2)
        self.side.header().setStretchLastSection(False)
        self.side.header().setSectionResizeMode(0,QHeaderView.ResizeMode.Stretch)
        self.side.header().setSectionResizeMode(1,QHeaderView.ResizeMode.Fixed)
        self.side.setColumnWidth(1,22)
        self.side.setMinimumWidth(220)
        self.side.setMaximumWidth(320)
        self.side.itemClicked.connect(self.sidebar_clicked)
        self.side.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.side.customContextMenuRequested.connect(self.sidebar_context)
        entries = [("Home",HOME,"user-home"),("Home folder",uri(str(Path.home())),"folder-home")]
        entries += [(name,uri(user_dir(key,name)),ico) for name,ico,key in FOLDERS]
        entries += [("This PC",PC,"computer"),("Network",NET,"network-workgroup"),("Recycle Bin",TRASH,"user-trash")]
        for name,loc,ico in entries:
            item = QTreeWidgetItem([name])
            item.setIcon(0,icon(ico,QStyle.StandardPixmap.SP_DirIcon))
            item.setData(0,Qt.ItemDataRole.UserRole,loc)
            if any(name==folder[0] for folder in FOLDERS): item.setText(1,"⌖")
            self.side.addTopLevelItem(item)
            if name=="This PC": self.pc_item=item
            if name=="Network": self.network_item=item
            if name in ("Home folder","Videos"):
                spacer=QTreeWidgetItem(["────────────────"])
                spacer.setFlags(Qt.ItemFlag.NoItemFlags)
                spacer.setForeground(0,QColor("#555555"))
                self.side.addTopLevelItem(spacer)
        self.drive_rows,self.drive_errors=[],[]
        self.mount_process=None
        self.sync_drive_tree()
        self.pc_item.setExpanded(True)
        sidepanel=QWidget(objectName="sidePanel")
        side_layout=QVBoxLayout(sidepanel)
        side_layout.setContentsMargins(8,8,8,0)
        side_layout.addWidget(self.side)
        split.addWidget(sidepanel)
        surface = QWidget(objectName="surface")
        right = QVBoxLayout(surface)
        right.setContentsMargins(12,8,12,4)
        right.setSpacing(5)
        self.heading = QLabel("Home",objectName="groupTitle")
        self.heading.setParent(surface)
        self.heading.hide()
        self.table = QTreeWidget()
        self.table.setHeaderLabels(["Name","Date modified","Type","Size"])
        self.table.setRootIsDecorated(False)
        self.table.setIndentation(0)
        self.table.setUniformRowHeights(True)
        self.table.setIconSize(QSize(20,20))
        self.table.header().setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        self.table.header().setStretchLastSection(True)
        for idx,width in enumerate((330,180,150,120)): self.table.setColumnWidth(idx,width)
        self.table.itemDoubleClicked.connect(lambda item,_: self.open_item(item))
        self.table.itemSelectionChanged.connect(self.update_commands)
        self.table.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.table.customContextMenuRequested.connect(self.context_menu)
        self.stack=QStackedWidget()
        self.stack.addWidget(self.table)
        self.tile_scroll=QScrollArea()
        self.tile_scroll.setWidgetResizable(True)
        self.tile_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.stack.addWidget(self.tile_scroll)
        right.addWidget(self.stack,1)
        self.details_only=False
        self.recent_table=None
        self.sort_key="name"
        self.sort_reverse=False
        self.status = QLabel("Ready",objectName="muted")
        right.addWidget(self.status)
        split.addWidget(surface)
        split.setSizes([245,875])
        split.setStretchFactor(1,1)
        outer.addWidget(split,1)
        self.shortcuts = []
        for key, cb in [("Ctrl+T",lambda:self.add_tab(self.current())),("Ctrl+W",lambda:self.close_tab(self.tabs.currentIndex())),
                        ("Ctrl+L",self.edit_address),("F5",self.refresh),
                        ("Alt+Left",lambda:self.go(-1)),("Alt+Right",lambda:self.go(1)),("Alt+Up",self.up),
                        ("Ctrl+Return",self.open_selected)]:
            shortcut=QShortcut(QKeySequence(key),self)
            shortcut.activated.connect(cb)
            self.shortcuts.append(shortcut)
        self.add_tab(HOME)
        QApplication.clipboard().dataChanged.connect(self.clipboard_changed)
        QTimer.singleShot(0,self.clipboard_changed)
        QTimer.singleShot(0,self.request_storage)
        self.network_timer=QTimer(self)
        self.network_timer.timeout.connect(self.auto_discover)
        self.network_timer.start(30000)
        self.glib_timer=QTimer(self)
        self.glib_timer.timeout.connect(self.pump_glib)
        self.glib_timer.start(50)
        if self.custom_frame: QApplication.instance().installEventFilter(self)

    def toggle_maximize(self):
        if self.isMaximized(): self.showNormal()
        else: self.showMaximized()

    def changeEvent(self,event):
        super().changeEvent(event)
        if event.type()==QEvent.Type.WindowStateChange and getattr(self,"max_button",None):
            self.max_button.setIcon(symbol("restore" if self.isMaximized() else "maximize",self.dark))

    def eventFilter(self,watched,event):
        if (self.custom_frame and event.type()==QEvent.Type.MouseButtonPress and
            isinstance(watched,QWidget) and watched.window() is self and
            event.button()==Qt.MouseButton.LeftButton and not self.isMaximized()):
            point=self.mapFromGlobal(event.globalPosition().toPoint())
            edge=None
            if point.x()<5: edge=Qt.Edge.LeftEdge
            elif point.x()>=self.width()-5: edge=Qt.Edge.RightEdge
            if point.y()<5: edge=(edge|Qt.Edge.TopEdge) if edge else Qt.Edge.TopEdge
            elif point.y()>=self.height()-5: edge=(edge|Qt.Edge.BottomEdge) if edge else Qt.Edge.BottomEdge
            if edge and self.windowHandle() and self.windowHandle().startSystemResize(edge): return True
        return super().eventFilter(watched,event)

    def sort_menu(self):
        menu=QMenu(self)
        for label,key in (("Name","name"),("Date modified","date"),("Type","kind"),("Size","size_bytes")):
            action=menu.addAction(label,lambda checked=False,k=key:self.set_sort(k,self.sort_reverse))
            action.setCheckable(True)
            action.setChecked(self.sort_key==key)
        menu.addSeparator()
        for label,reverse in (("Ascending",False),("Descending",True)):
            action=menu.addAction(label,lambda checked=False,r=reverse:self.set_sort(self.sort_key,r))
            action.setCheckable(True); action.setChecked(self.sort_reverse==reverse)
        b=self.sender()
        menu.exec(b.mapToGlobal(b.rect().bottomLeft()) if isinstance(b,QWidget) else self.mapToGlobal(self.rect().center()))

    def set_sort(self,key,reverse):
        self.sort_key=key; self.sort_reverse=reverse
        self.filter_rows()

    def request_storage(self,force=False):
        if self.storage_busy:
            if force: self.storage_rescan=True
            return
        self.storage_busy=True
        self.pool.start(StorageScan(self.storage_result))

    def storage_finished(self,rows,errors):
        self.storage_busy=False
        if self.storage_rescan:
            self.storage_rescan=False
            self.request_storage()
            return
        # Retain the last successful inventory on an unexpected scan failure.
        if rows or not errors: self.drive_rows=rows
        self.drive_errors=errors
        self.sync_drive_tree()
        pending=self.pending_mount
        self.pending_mount=None
        if pending:
            device,origin=pending
            mounted=next((r for r in self.drive_rows if r.get("device")==device and r.get("mounted")),None)
            if mounted and self.current()==origin:
                self.navigate(mounted["location"])
                return
            if not mounted and self.current()==origin:
                QMessageBox.information(self,"Mount drive","Mount completed, but the mounted location was not found. Refresh This PC to try again.")
        if self.current()==PC:
            self.render_result(self.token,self.drive_rows,"")
            if self.drive_errors: self.status.setText(self.status.text()+" • Some device information unavailable")

    def sync_drive_tree(self):
        self.pc_item.takeChildren()
        for row in self.drive_rows:
            child=QTreeWidgetItem([row["name"]])
            child.setIcon(0,icon("drive-harddisk"))
            child.setData(0,Qt.ItemDataRole.UserRole,row["location"])
            child.setToolTip(0,row.get("size",""))
            self.pc_item.addChild(child)

    def sidebar_clicked(self,item,column):
        loc=item.data(0,Qt.ItemDataRole.UserRole)
        if loc and loc.startswith("winxplorer:device:"):
            row=next((r for r in self.drive_rows if r["location"]==loc),None)
            if row: self.open_row(row)
        elif loc: self.navigate(loc)

    def sidebar_context(self,point):
        item=self.side.itemAt(point)
        if not item: return
        location=item.data(0,Qt.ItemDataRole.UserRole)
        if not location: return
        row=next((r for r in self.drive_rows if r["location"]==location),None)
        if row is None:
            row=dict(name=item.text(0),location=location,directory=True,kind="Stored locally" if location.startswith("file://") else "Location")
        self.show_context(self.side.viewport().mapToGlobal(point),row)

    def mount_drive(self,row):
        if not row.get("can_mount"):
            QMessageBox.information(self,"Drive", "No ordinary mountable filesystem was detected. Use Ubuntu Disks to inspect this device. WinXplorer will not format or modify partitions.")
            return
        if self.mount_process is not None: return
        dev=row["device"]
        process=QProcess(self)
        self.mount_process=process
        origin=self.current()
        self.status.setText("Mounting "+row["name"]+"…")
        def complete(code,status):
            msg=bytes(process.readAllStandardError()).decode(errors="replace")
            self.mount_process=None
            process.deleteLater()
            if code!=0:
                QMessageBox.warning(self,"Mount drive",msg or "Unable to mount the device.")
                self.refresh()
                return
            self.pending_mount=(dev,origin)
            self.request_storage(force=True)
        def failed(error):
            if error==QProcess.ProcessError.FailedToStart:
                self.mount_process=None
                process.deleteLater()
                QMessageBox.warning(self,"Mount drive","udisksctl is unavailable. Install the udisks2 package.")
        process.finished.connect(complete)
        process.errorOccurred.connect(failed)
        process.start("udisksctl",["mount","--block-device",dev])

    def pump_glib(self):
        context=GLib.MainContext.default()
        for _ in range(8):
            if not context.pending(): break
            context.iteration(False)

    def sync_network_tree(self,rows):
        expanded=self.network_item.isExpanded()
        self.network_item.takeChildren()
        for row in rows:
            child=QTreeWidgetItem([row["name"]])
            child.setIcon(0,icon(row.get("icon","computer")))
            child.setData(0,Qt.ItemDataRole.UserRole,row["location"])
            child.setToolTip(0,row["location"])
            self.network_item.addChild(child)
        self.network_item.setExpanded(expanded or self.current()==NET)

    def ask_credentials(self,operation,message,default_user,default_domain,flags):
        # GTK/GVfs supplies the authentication challenge; no password is put into a URI or log.
        dialog=QDialog(self)
        dialog.setWindowTitle("Connect to network share")
        form=QFormLayout(dialog)
        label=QLabel(message); label.setWordWrap(True); form.addRow(label)
        username=QLineEdit(default_user or "")
        domain=QLineEdit(default_domain or "")
        password=QLineEdit(); password.setEchoMode(QLineEdit.EchoMode.Password)
        guest=QCheckBox("Connect as guest")
        if flags & Gio.AskPasswordFlags.ANONYMOUS_SUPPORTED: form.addRow(guest)
        if flags & Gio.AskPasswordFlags.NEED_USERNAME: form.addRow("Username",username)
        if flags & Gio.AskPasswordFlags.NEED_DOMAIN: form.addRow("Domain / workgroup",domain)
        if flags & Gio.AskPasswordFlags.NEED_PASSWORD: form.addRow("Password",password)
        buttons=QDialogButtonBox(QDialogButtonBox.StandardButton.Ok|QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(dialog.accept); buttons.rejected.connect(dialog.reject); form.addRow(buttons)
        if dialog.exec()!=QDialog.DialogCode.Accepted:
            operation.reply(Gio.MountOperationResult.ABORTED); return
        operation.set_anonymous(guest.isChecked())
        operation.set_username(username.text()); operation.set_domain(domain.text()); operation.set_password(password.text())
        operation.set_password_save(Gio.PasswordSave.NEVER)
        operation.reply(Gio.MountOperationResult.HANDLED)

    def ask_mount_question(self,operation,message,choices):
        choice,ok=QInputDialog.getItem(self,"Connect to server",message,list(choices),0,False)
        if ok:
            operation.set_choice(list(choices).index(choice)); operation.reply(Gio.MountOperationResult.HANDLED)
        else: operation.reply(Gio.MountOperationResult.ABORTED)

    def authenticate_remote(self,location):
        if self.remote_mount is not None: return
        file=Gio.File.new_for_uri(location)
        operation=Gio.MountOperation()
        operation.connect("ask-password",self.ask_credentials)
        operation.connect("ask-question",self.ask_mount_question)
        cancel=Gio.Cancellable()
        self.remote_mount=(file,operation,cancel)
        self.mount_attempted.add(location)
        self.status.setText("Connecting to network share…")
        def done(source,result,*_):
            self.remote_mount=None
            try: source.mount_enclosing_volume_finish(result)
            except GLib.Error as e:
                if not e.matches(Gio.io_error_quark(),Gio.IOErrorEnum.ALREADY_MOUNTED):
                    self.status.setText("Connection failed: "+str(e))
                    QMessageBox.warning(self,"Connect to server","Unable to connect. "+str(e)+"\\nTry entering the full share address, for example smb://server/share.")
                    return
            if self.current()==location: self.refresh()
        try: file.mount_enclosing_volume(Gio.MountMountFlags.NONE,operation,cancel,done,None)
        except Exception as e:
            self.remote_mount=None
            self.status.setText(str(e))

    def auto_discover(self):
        if self.current()==NET and not self.search.text() and self.nav_pool.activeThreadCount()==0 and QApplication.activePopupWidget() is None:
            self.refresh()

    def button(self,text,callback,tip=None):
        b=QPushButton(text)
        if tip: b.setToolTip(tip)
        b.clicked.connect(callback)
        return b

    def tool(self,sym,callback,tip,text=None):
        b=QToolButton(objectName="navButton")
        b.setIcon(symbol(sym,self.dark))
        b.setIconSize(QSize(20,20))
        b.setToolTip(tip)
        b.setAccessibleName(tip)
        b.setFixedHeight(34)
        if text:
            b.setText(text)
            b.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        else:
            b.setFixedWidth(36)
        b.clicked.connect(callback)
        self.symbols.append((b,sym))
        return b

    def edit_address(self):
        self.address_stack.setCurrentIndex(1)
        self.address.setFocus()
        self.address.selectAll()

    def update_crumbs(self,loc):
        while self.crumb_layout.count():
            child=self.crumb_layout.takeAt(0)
            if child.widget(): child.widget().deleteLater()
        if loc in (HOME,PC,NET,TRASH):
            chain=[(title_for(loc),loc)]
        else:
            f=Gio.File.new_for_uri(loc)
            chain=[]
            for _ in range(24):
                chain.insert(0,(f.get_basename() or f.get_parse_name(),f.get_uri()))
                parent=f.get_parent()
                if parent is None or parent.equal(f): break
                f=parent
            if len(chain)>4: chain=chain[:1]+[("…",chain[-4][1])]+chain[-3:]
        for idx,(name,location) in enumerate(chain):
            if idx:
                marker=QLabel("›")
                marker.setObjectName("muted")
                self.crumb_layout.addWidget(marker)
            b=QToolButton()
            b.setText(name)
            if idx==0:
                b.setIcon(icon({HOME:"user-home",PC:"computer",NET:"network-workgroup",TRASH:"user-trash"}.get(loc,"folder")))
                b.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
            b.setToolTip(location)
            b.clicked.connect(lambda checked=False,target=location:self.navigate(target))
            self.crumb_layout.addWidget(b)
        self.crumb_layout.addStretch()
        self.address_stack.setCurrentIndex(0)

    def more_menu(self):
        menu=QMenu(self)
        menu.addAction("Light mode" if self.dark else "Dark mode",self.toggle_theme)
        menu.addAction("Connect to server",self.connect_server)
        menu.addAction("Copy path",self.copy_path)
        menu.addAction("Properties",self.properties)
        button=self.sender()
        if isinstance(button,QWidget): menu.exec(button.mapToGlobal(button.rect().bottomLeft()))
        else: menu.exec(self.mapToGlobal(self.rect().topRight()))

    def new_folder(self,location=None):
        location=location or self.current()
        if not location.startswith("file://"): return
        name,ok=QInputDialog.getText(self,"New folder","Folder name:",text="New folder")
        if not ok: return
        name=name.strip()
        if not name or name in (".","..") or "/" in name:
            QMessageBox.warning(self,"New folder","Enter a valid folder name.")
            return
        try:
            Gio.File.new_for_uri(location).get_child(name).make_directory(None)
            self.refresh()
        except GLib.Error as e:
            QMessageBox.warning(self,"New folder",str(e))

    def current(self):
        i=self.tabs.currentIndex()
        if i < 0: return HOME
        history, pos=self.tabs_data[i]
        return history[pos]

    def add_tab(self,location):
        self.tabs.blockSignals(True)
        self.tabs_data.append(([location],0))
        idx=self.tabs.addTab(icon("folder"),title_for(location))
        close=QToolButton()
        close.setIcon(symbol("close",self.dark))
        close.setIconSize(QSize(15,15))
        close.setFixedSize(22,22)
        close.setToolTip("Close tab")
        close.clicked.connect(lambda checked=False,b=close:self.close_button(b))
        self.tabs.setTabButton(idx,QTabBar.ButtonPosition.RightSide,close)
        self.tabs.setCurrentIndex(idx)
        self.tabs.blockSignals(False)
        self.refresh()

    def close_button(self,b):
        for i in range(self.tabs.count()):
            if self.tabs.tabButton(i,QTabBar.ButtonPosition.RightSide) is b:
                self.close_tab(i)
                return

    def close_tab(self,idx):
        if idx<0 or self.tabs.count()==1: return
        self.tabs.blockSignals(True)
        self.tabs_data.pop(idx)
        self.tabs.removeTab(idx)
        self.tabs.blockSignals(False)
        self.refresh()

    def switch_tab(self,idx):
        if idx>=0: self.refresh()

    def navigate(self,location):
        if not location or location==self.current(): return
        i=self.tabs.currentIndex()
        hist,pos=self.tabs_data[i]
        self.tabs_data[i]=(hist[:pos+1]+[location],pos+1)
        self.refresh()

    def go(self,delta):
        i=self.tabs.currentIndex()
        hist,pos=self.tabs_data[i]
        if 0<=pos+delta<len(hist):
            self.tabs_data[i]=(hist,pos+delta)
            self.refresh()

    def up(self):
        location=self.current()
        if location in (HOME,PC,NET,TRASH): return
        parent=Gio.File.new_for_uri(location).get_parent()
        self.navigate(parent.get_uri() if parent else PC)

    def enter_address(self):
        value=self.address.text().strip()
        if value in ("Home","This PC","Network","Recycle Bin"):
            self.navigate(dict(zip(("Home","This PC","Network","Recycle Bin"),(HOME,PC,NET,TRASH)))[value])
        elif value.startswith(("/","~")) or "://" in value:
            self.navigate(uri(value))
        else:
            self.status.setText("Enter an absolute path or a URI such as smb://server/share.")

    def connect_server(self):
        from PyQt6.QtWidgets import QInputDialog
        value,ok=QInputDialog.getText(self,"Connect to server","Server address (e.g. smb://nas/share):",text="smb://")
        if ok and "://" in value:
            location=value.strip()
            self.mount_attempted.discard(location)
            if location==self.current(): self.refresh()
            else: self.navigate(location)

    def refresh(self):
        if self.scan_cancel is not None: self.scan_cancel.cancel()
        self.nav_pool.clear()
        self.scan_cancel=Gio.Cancellable()
        self.row_timer.stop()
        self.render_queue=[]
        self.token+=1
        loc=self.current()
        hist,pos=self.tabs_data[self.tabs.currentIndex()]
        self.back.setEnabled(pos>0); self.forward.setEnabled(pos<len(hist)-1)
        self.tabs.setTabText(self.tabs.currentIndex(),title_for(loc))
        self.tabs.setTabIcon(self.tabs.currentIndex(),icon({HOME:"user-home",PC:"computer",NET:"network-workgroup",TRASH:"user-trash"}.get(loc,"folder")))
        self.heading.setText(title_for(loc))
        display=title_for(loc) if loc in (HOME,PC,NET,TRASH) else Gio.File.new_for_uri(loc).get_parse_name()
        self.address.setText(display)
        self.update_crumbs(loc)
        self.new_button.setEnabled(loc.startswith("file://"))
        self.search.setPlaceholderText("Search "+title_for(loc))
        self.side.clearSelection()
        for n in range(self.side.topLevelItemCount()):
            item=self.side.topLevelItem(n)
            if item.data(0,Qt.ItemDataRole.UserRole)==loc:
                item.setSelected(True)
                break
        self.rows=[]
        self.search.blockSignals(True)
        self.search.clear()
        self.search.blockSignals(False)
        self.recent_table=None
        self.stack.setCurrentIndex(0)
        self.table.clear()
        self.update_commands()
        self.status.setText("Loading…")
        if loc==HOME:
            rows=[dict(name=name,location=uri(user_dir(key,name)),directory=True,kind="Stored locally",icon=ico) for name,ico,key in FOLDERS]
            self.render_result(self.token,rows,"")
        elif loc==PC:
            if self.drive_rows: self.render_result(self.token,self.drive_rows,"")
            self.request_storage()
        else:
            self.nav_pool.start(Scan(self.token,loc,self.signal,self.scan_cancel))

    def render_result(self,token,rows,error):
        if token!=self.token: return
        self.rows=rows
        if error:
            self.table.clear()
            self.status.setText(error.removeprefix("AUTH_REQUIRED: "))
            location=self.current()
            if error.startswith("AUTH_REQUIRED: ") and location.startswith(("smb://","sftp://","ftp://","ftps://")) and location not in self.mount_attempted:
                self.authenticate_remote(location)
            return
        if self.current()==NET: self.sync_network_tree(rows)
        self.filter_rows()

    def filter_rows(self,*_):
        if not hasattr(self,"table"): return
        self.row_timer.stop()
        self.render_queue=[]
        term=self.search.text().casefold()
        self.recent_table=None
        self.table.clear()
        visible=[r for r in self.rows if term in r["name"].casefold()]
        if self.current() not in (HOME,PC,NET):
            key=self.sort_key
            def sort_value(row):
                return row.get("timestamp",0) if key=="date" else (row.get("size_bytes",0) if key=="size_bytes" else str(row.get(key,"")).casefold())
            visible.sort(key=sort_value,reverse=self.sort_reverse)
            visible.sort(key=lambda row:not row["directory"])
        if self.current() in (HOME,PC,NET) and not self.details_only:
            self.render_tiles(visible)
            self.status.setText(f"{len(visible)} items" + (" • Local network discovery • F5 to refresh" if self.current()==NET else ""))
            return
        self.stack.setCurrentIndex(0)
        self.render_queue=visible
        self.render_index=0
        self.render_total=len(visible)
        self.append_rows()

    def append_rows(self):
        if not self.render_queue:
            self.status.setText(f"{getattr(self,'render_total',0)} items")
            return
        start=self.render_index
        end=min(start+160,len(self.render_queue))
        items=[]
        for row in self.render_queue[start:end]:
            item=QTreeWidgetItem([row["name"],row.get("date",""),row.get("kind",""),row.get("size","")])
            item.setData(0,Qt.ItemDataRole.UserRole,row)
            item.setIcon(0,icon(row.get("icon","folder"),QStyle.StandardPixmap.SP_DirIcon if row["directory"] else QStyle.StandardPixmap.SP_FileIcon))
            items.append(item)
        self.table.setUpdatesEnabled(False)
        try: self.table.addTopLevelItems(items)
        finally: self.table.setUpdatesEnabled(True)
        self.render_index=end
        if end<len(self.render_queue):
            self.status.setText(f"Showing {end} of {self.render_total} items…")
            self.row_timer.start(1)
        else:
            self.render_queue=[]
            self.status.setText(f"{self.render_total} items")

    def render_tiles(self,rows):
        page=QWidget(objectName="tilePage")
        layout=QVBoxLayout(page)
        layout.setContentsMargins(9,8,9,8)
        layout.setSpacing(10)
        label=QLabel({HOME:"⌄  Quick access",PC:"⌄  Devices and drives",NET:"⌄  Network locations"}[self.current()],objectName="sectionHeading")
        layout.addWidget(label)
        grid=QGridLayout()
        grid.setHorizontalSpacing(10); grid.setVerticalSpacing(8)
        grid.setAlignment(Qt.AlignmentFlag.AlignTop|Qt.AlignmentFlag.AlignLeft)
        columns=max(1,min(3 if self.current()==HOME else 5,max(1,self.stack.width()-30)//(312 if self.current()==PC else 270)))
        group_name=None
        group_index=0
        if self.current()==NET:
            controls=QHBoxLayout()
            controls.addWidget(self.button("Connect to server",self.connect_server))
            controls.addWidget(self.button("Refresh",self.refresh))
            controls.addStretch(); layout.addLayout(controls)
        for index,row in enumerate(rows):
            if self.current()==NET and group_name!=row.get("network_group","Other network locations"):
                if group_name is not None: layout.addLayout(grid)
                group_name=row.get("network_group","Other network locations")
                layout.addWidget(QLabel("⌄  "+group_name,objectName="sectionHeading"))
                grid=QGridLayout(); grid.setHorizontalSpacing(10); grid.setVerticalSpacing(8)
                grid.setAlignment(Qt.AlignmentFlag.AlignTop|Qt.AlignmentFlag.AlignLeft)
                group_index=0
            tile=QWidget(objectName="tile")
            tile.setFixedSize(300,88) if self.current()==PC else tile.setFixedSize(258,78)
            t=QHBoxLayout(tile)
            t.setContentsMargins(5,4,6,4)
            t.setSpacing(8)
            b=QToolButton()
            b.setIcon(icon(row.get("icon","folder"),QStyle.StandardPixmap.SP_DirIcon))
            b.setIconSize(QSize(72,72) if self.current()==PC else QSize(58,58))
            b.setFixedSize(80,80) if self.current()==PC else b.setFixedSize(66,66)
            b.setToolTip(row["location"])
            b.clicked.connect(lambda checked=False,r=row:self.open_row(r))
            t.addWidget(b)
            col=QVBoxLayout()
            col.setContentsMargins(0,2,0,2)
            col.setSpacing(2)
            name=QPushButton(row["name"])
            name.setStyleSheet("text-align:left; padding:0;")
            name.setSizePolicy(QSizePolicy.Policy.Ignored,QSizePolicy.Policy.Fixed)
            name.clicked.connect(lambda checked=False,r=row:self.open_row(r))
            col.addWidget(name)
            if "percent" in row:
                bar=QProgressBar(); bar.setRange(0,100); bar.setValue(row["percent"]); bar.setTextVisible(False); bar.setFixedHeight(12)
                if row["percent"]>=90: bar.setStyleSheet("QProgressBar::chunk { background: #d54b4b; }")
                col.addWidget(bar)
            label=QLabel(row.get("size") or row.get("kind",""),objectName="tileSub")
            label.setWordWrap(True)
            col.addWidget(label)
            if self.current()==HOME: col.addWidget(QLabel("⌖",objectName="pinMark"))
            t.addLayout(col,1)
            for widget in (tile,b,name,label):
                widget.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
                widget.customContextMenuRequested.connect(lambda point,w=widget,r=row:self.show_context(w.mapToGlobal(point),r))
            n=group_index if self.current()==NET else index
            grid.addWidget(tile,n//columns,n%columns)
            group_index+=1
        layout.addLayout(grid)
        if not rows: layout.addWidget(QLabel("No network locations found. Check network discovery / SMB sharing on the other devices or enter a server address." if self.current()==NET else "No locations found."))
        if self.current()==HOME:
            layout.addSpacing(13)
            pills=QHBoxLayout(); pills.setSpacing(7)
            pills.addWidget(QLabel("⌄"))
            group=QButtonGroup(page); group.setExclusive(True)
            for label,text in (("Recent","◷  Recent"),("Favourites","☆  Favourites"),("Shared","♧  Shared")):
                button=QPushButton(text,objectName="homePill")
                button.setCheckable(True); button.setChecked(self.home_mode==label)
                group.addButton(button)
                button.clicked.connect(lambda checked=False,mode=label:self.set_home_mode(mode))
                pills.addWidget(button)
            pills.addStretch(); layout.addLayout(pills)
            recent=QTreeWidget(objectName="recentList")
            self.recent_table=recent
            recent.setHeaderLabels(["Name","Date modified","Location"])
            recent.setRootIsDecorated(False); recent.setIconSize(QSize(30,30))
            recent.header().setSectionResizeMode(0,QHeaderView.ResizeMode.Stretch)
            recent.header().setSectionResizeMode(1,QHeaderView.ResizeMode.ResizeToContents)
            recent.header().setSectionResizeMode(2,QHeaderView.ResizeMode.Stretch)
            if self.home_mode=="Recent": found=recent_files(30)
            elif self.home_mode=="Favourites":
                found=[]
                for loc in sorted(self.favorites):
                    f=Gio.File.new_for_uri(loc); path=f.get_path()
                    if not path or not os.path.exists(path): continue
                    found.append(dict(name=f.get_basename() or path,location=loc,directory=os.path.isdir(path),date="",folder=str(Path(path).parent),kind="Favourite"))
            else:
                found=[]
                for mount in Gio.VolumeMonitor.get().get_mounts():
                    if mount.get_root().is_native(): continue
                    loc=mount.get_root().get_uri()
                    found.append(dict(name=mount.get_name(),location=loc,directory=True,date="",folder=loc,kind="Mounted network share"))
            found=[r for r in found if self.search.text().casefold() in r["name"].casefold()]
            for row in found:
                item=QTreeWidgetItem([row["name"],row.get("date",""),row.get("folder","")])
                file=Gio.File.new_for_uri(row["location"])
                path=file.get_path()
                thumb=QPixmap()
                if path and Path(path).suffix.lower() in (".jpg",".jpeg",".png",".webp"):
                    from PyQt6.QtGui import QImageReader
                    reader=QImageReader(path)
                    dimensions=reader.size()
                    if dimensions.isValid():
                        dimensions.scale(QSize(40,40),Qt.AspectRatioMode.KeepAspectRatio)
                        reader.setScaledSize(dimensions)
                        thumb=QPixmap.fromImage(reader.read())
                item.setIcon(0,QIcon(thumb) if not thumb.isNull() else icon("folder" if row["directory"] else "text-x-generic"))
                item.setData(0,Qt.ItemDataRole.UserRole,row); recent.addTopLevelItem(item)
            recent.itemDoubleClicked.connect(lambda item,_:self.open_row(item.data(0,Qt.ItemDataRole.UserRole)))
            recent.itemSelectionChanged.connect(self.update_commands)
            recent.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
            recent.customContextMenuRequested.connect(lambda point,w=recent:self.recent_menu(w,point))
            recent.setMinimumHeight(min(500,40+46*len(found)))
            layout.addWidget(recent,1)
            if not found:
                message={"Recent":"No recent local files in Ubuntu's history.","Favourites":"Right-click a file and choose Add to favourites.","Shared":"No mounted network shares. Open Network to discover available locations."}[self.home_mode]
                layout.addWidget(QLabel(message,objectName="muted"))
        if self.current()!=HOME: layout.addStretch()
        page.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        page.customContextMenuRequested.connect(lambda point,w=page:self.show_context(w.mapToGlobal(point),None))
        self.tile_scroll.setWidget(page)
        self.stack.setCurrentIndex(1)
        self.update_commands()

    def open_row(self,row):
        if row.get("drive") and not row.get("mounted"):
            self.mount_drive(row)
            return
        if row["directory"]: self.navigate(row["location"])
        elif not QDesktopServices.openUrl(QUrl(row["location"])):
            QMessageBox.warning(self,"Open","No application could open this file.")

    def local_actionable(self,row):
        if not row or row.get("drive") or not row["location"].startswith("file://"): return False
        path=Gio.File.new_for_uri(row["location"]).get_path()
        return bool(path and os.path.abspath(path)!="/" and os.path.lexists(path))

    def clipboard_source(self):
        mime=QApplication.clipboard().mimeData()
        if mime is None: return None
        if mime.hasFormat("x-special/gnome-copied-files"):
            lines=bytes(mime.data("x-special/gnome-copied-files")).decode("utf-8",errors="replace").splitlines()
            if len(lines)!=2 or lines[0] not in ("cut","copy"): return None
            url=QUrl(lines[1]); move=lines[0]=="cut"
        elif mime.hasUrls():
            urls=mime.urls()
            if len(urls)!=1: return None
            url=urls[0]
            move=mime.hasFormat("application/x-kde-cutselection") and bytes(mime.data("application/x-kde-cutselection"))==b"1"
        else: return None
        if not url.isLocalFile() or not os.path.isabs(url.toLocalFile()): return None
        return url.toString(QUrl.ComponentFormattingOption.FullyEncoded),move

    def clipboard_changed(self):
        self.clipboard_cached=self.clipboard_source()
        self.update_commands()

    def update_commands(self):
        if not hasattr(self,"stack") or not hasattr(self,"recent_table"): return
        row=self.selected()
        local=bool(row and not row.get("drive") and row["location"].startswith("file://"))
        for key in ("cut","copy","rename","trash"):
            self.file_buttons[key].setEnabled(local and not self.transfer_busy)
        self.file_buttons["share"].setEnabled(bool(row))
        self.file_buttons["paste"].setEnabled(bool(not self.transfer_busy and self.clipboard_cached and self.current().startswith("file://")))

    def stage_file(self,move,row=None):
        row=row if row is not None else self.selected()
        if not self.local_actionable(row) or self.transfer_busy: return
        location=row["location"]
        mime=QMimeData()
        mime.setUrls([QUrl(location)])
        mime.setData("x-special/gnome-copied-files",QByteArray((("cut" if move else "copy")+"\\n"+location).encode("utf-8")))
        mime.setData("application/x-kde-cutselection",QByteArray(b"1" if move else b"0"))
        QApplication.clipboard().setMimeData(mime)
        self.update_commands()

    def paste_file(self,destination=None):
        destination=destination or self.current()
        source=self.clipboard_source()
        if not source or self.transfer_busy or not destination.startswith("file://"): return
        path=Gio.File.new_for_uri(destination).get_path()
        if not path or not os.path.isdir(path): return
        self.transfer_busy=True
        self.update_commands()
        self.status.setText("Moving…" if source[1] else "Copying…")
        self.pool.start(LocalTransfer(source[0],destination,source[1],self.transfer_result))

    def transfer_finished(self,source_uri,move,destination,error):
        self.transfer_busy=False
        if error:
            QMessageBox.warning(self,"File transfer",error+"\\nIf a folder copy was interrupted, check the destination for a partial copy.")
        elif move and self.clipboard_source()==(source_uri,True):
            QApplication.clipboard().clear()
        self.refresh()
        if not error: self.status.setText("Move complete" if move else "Copy complete")
        self.update_commands()

    def rename_file(self,row=None):
        row=row if row is not None else self.selected()
        if not self.local_actionable(row) or self.transfer_busy: return
        f=Gio.File.new_for_uri(row["location"])
        name,ok=QInputDialog.getText(self,"Rename","New name:",text=f.get_basename())
        if not ok or not name or name in (".","..") or "/" in name: return
        try: f.set_display_name(name,None); self.refresh()
        except GLib.Error as e: QMessageBox.warning(self,"Rename",str(e))

    def trash_file(self,row=None):
        row=row if row is not None else self.selected()
        if not self.local_actionable(row) or self.transfer_busy: return
        if QMessageBox.question(self,"Move to Recycle Bin",f'Move {row["name"]} to the Recycle Bin?')!=QMessageBox.StandardButton.Yes: return
        try: Gio.File.new_for_uri(row["location"]).trash(None); self.refresh()
        except GLib.Error as e: QMessageBox.warning(self,"Recycle Bin",str(e))

    def set_home_mode(self,mode):
        self.home_mode=mode
        self.filter_rows()

    def recent_menu(self,widget,point):
        self.context_for(widget,point)

    def selected(self):
        widget=self.recent_table if self.stack.currentIndex()==1 else self.table
        if widget is None: return None
        items=widget.selectedItems()
        return items[0].data(0,Qt.ItemDataRole.UserRole) if items else None

    def toggle_favourite(self,row=None):
        row=row if row is not None else self.selected()
        if not row: return
        loc=row["location"]
        if loc in self.favorites: self.favorites.remove(loc)
        else: self.favorites.add(loc)
        try:
            self.favorites_path.parent.mkdir(parents=True,exist_ok=True)
            tmp=self.favorites_path.with_suffix(".tmp")
            tmp.write_text(json.dumps(sorted(self.favorites))); tmp.replace(self.favorites_path)
        except OSError as e: QMessageBox.warning(self,"Favourites",str(e))
        if self.current()==HOME: self.filter_rows()

    def open_item(self,item):
        row=item.data(0,Qt.ItemDataRole.UserRole)
        if not row: return
        self.open_row(row)

    def open_selected(self):
        row=self.selected()
        if row: self.open_row(row)

    def copy_path(self,row=None,location=None):
        if location is None:
            row=row if row is not None else self.selected()
            location=row["location"] if row else self.current()
        if location not in (HOME,PC) and not location.startswith("winxplorer:"):
            QApplication.clipboard().setText(Gio.File.new_for_uri(location).get_parse_name())

    def properties(self,row=None):
        row=row if row is not None else self.selected()
        if not row: return
        lines=[row["name"],row.get("kind",""),row.get("size",""),row["location"]]
        if row["location"].startswith("file://"):
            path=Gio.File.new_for_uri(row["location"]).get_path()
            try:
                info=os.lstat(path)
                import pwd,grp
                try: owner=pwd.getpwuid(info.st_uid).pw_name
                except KeyError: owner=str(info.st_uid)
                try: group=grp.getgrgid(info.st_gid).gr_name
                except KeyError: group=str(info.st_gid)
                lines.extend(["","Permissions: "+stat.filemode(info.st_mode),
                    "Owner: "+owner,"Group: "+group,
                    "Modified: "+datetime.fromtimestamp(info.st_mtime).strftime("%d/%m/%Y %H:%M")])
            except (OSError,ValueError,OverflowError): pass
        QMessageBox.information(self,"Properties","\\n".join(lines))

    def open_terminal(self,location):
        path=Gio.File.new_for_uri(location).get_path() if location.startswith("file://") else None
        if not path or not os.path.isdir(path): return
        for command in (["xdg-terminal-exec"],["gnome-terminal","--working-directory",path],
                        ["kgx","--working-directory",path],["xfce4-terminal","--working-directory",path],
                        ["konsole","--workdir",path],["xterm"]):
            if shutil.which(command[0]):
                try: subprocess.Popen(command,cwd=path,start_new_session=True); return
                except OSError: continue
        QMessageBox.warning(self,"Open in Terminal","No supported terminal application was found.")

    def open_with(self,row):
        try:
            file=Gio.File.new_for_uri(row["location"])
            info=file.query_info("standard::content-type",Gio.FileQueryInfoFlags.NONE,None)
            apps=[app for app in Gio.AppInfo.get_all_for_type(info.get_content_type()) if app.should_show()]
            if not apps:
                QMessageBox.information(self,"Open with","No registered applications were found for this file type."); return
            labels=[f"{app.get_display_name()} ({app.get_id() or app.get_executable()})" for app in apps]
            label,ok=QInputDialog.getItem(self,"Open with","Choose an installed application:",labels,0,False)
            if ok: apps[labels.index(label)].launch([file],None)
        except GLib.Error as e: QMessageBox.warning(self,"Open with",str(e))

    def context_menu(self,point):
        self.context_for(self.table,point)

    def context_for(self,widget,point):
        item=widget.itemAt(point)
        if item:
            widget.setCurrentItem(item)
            row=item.data(0,Qt.ItemDataRole.UserRole)
        else:
            widget.clearSelection()
            row=None
        self.show_context(widget.viewport().mapToGlobal(point),row)

    def show_context(self,position,row=None,classic=False):
        self.build_context(position,row,classic).run(position)

    def build_context(self,position,row=None,classic=False):
        current=self.current()
        location=row["location"] if row else current
        local=bool(location.startswith("file://"))
        folder=bool(row["directory"] if row else local)
        # Home shortcuts are links to the real folders, not deletable pins.
        shortcut=bool(row and row.get("kind")=="Stored locally")
        actionable=self.local_actionable(row) and not shortcut and not self.transfer_busy
        paste_target=location if folder and local else current
        paste_ok=bool(not self.transfer_busy and self.clipboard_source() and paste_target.startswith("file://"))
        can_path=not location.startswith("winxplorer:")
        menu=ExplorerMenu(self,self.dark,lambda name:symbol(name,self.dark))
        commands=[
            ("cut","Cut",lambda:self.stage_file(True,row),actionable),
            ("copy","Copy",lambda:self.stage_file(False,row),actionable),
            ("paste","Paste",lambda:self.paste_file(paste_target),paste_ok),
            ("rename","Rename",lambda:self.rename_file(row),actionable),
            ("share","Path",lambda:self.copy_path(location=location),can_path),
            ("trash","Delete",lambda:self.trash_file(row),actionable)]
        if not classic: menu.strip(commands)
        else:
            for sym,label,callback,enabled in commands:
                menu.entry("Move to Recycle Bin" if sym=="trash" else ("Copy as path" if sym=="share" else label),callback,sym,enabled)
            menu.addSeparator()
        if row:
            menu.entry("Open",lambda:self.open_row(row),"open")
            if folder and (location in (HOME,PC,NET,TRASH) or not location.startswith("winxplorer:")):
                menu.entry("Open in new tab",lambda:self.add_tab(location),"new")
                menu.entry("Open in new window",lambda:subprocess.Popen([sys.executable,os.path.abspath(__file__),"--location",location],start_new_session=True),"open")
            if local and not folder: menu.entry("Open with…",lambda:self.open_with(row),"open")
            if local and folder:
                menu.entry("Open in Terminal",lambda:self.open_terminal(location),"terminal")
                menu.entry("New folder",lambda:self.new_folder(location),"new")
            if local and not row.get("drive"):
                menu.entry("Remove from favourites" if location in self.favorites else "Add to favourites",lambda:self.toggle_favourite(row),"star")
            if not classic:
                menu.addSeparator()
                if can_path: menu.entry("Copy as path",lambda:self.copy_path(location=location),"copy")
            menu.entry("Properties",lambda:self.properties(row),"properties")
        else:
            if local:
                menu.entry("New folder",lambda:self.new_folder(current),"new")
                menu.entry("Open in Terminal",lambda:self.open_terminal(current),"terminal")
            menu.entry("Refresh",self.refresh,"refresh")
            menu.entry("Sort by",self.sort_menu,"sort")
            menu.entry("View",self.toggle_details,"view")
            if current==NET: menu.entry("Connect to server",self.connect_server,"network")
            if local: menu.entry("Properties",lambda:self.properties(dict(name=title_for(current),location=current,directory=True,kind="File folder")),"properties")
        if not classic:
            menu.addSeparator()
            menu.entry("Show more options",lambda:self.show_context(position,row,True),"more")
        return menu

    def toggle_details(self):
        if self.current() in (HOME,PC,NET):
            self.details_only=not self.details_only
            self.filter_rows()
        else:
            hidden=not self.table.isColumnHidden(1)
            for idx in (1,2,3): self.table.setColumnHidden(idx,hidden)

    def toggle_theme(self):
        self.dark=not self.dark
        self.setStyleSheet(stylesheet(self.dark))
        for b,sym in self.symbols: b.setIcon(symbol(sym,self.dark))
        self.search_action.setIcon(symbol("search",self.dark))
        if self.max_button: self.max_button.setIcon(symbol("restore" if self.isMaximized() else "maximize",self.dark))
        for i in range(self.tabs.count()):
            b=self.tabs.tabButton(i,QTabBar.ButtonPosition.RightSide)
            if b: b.setIcon(symbol("close",self.dark))

    def resize_tiles(self):
        if hasattr(self,"stack") and self.stack.currentIndex()==1 and QApplication.activePopupWidget() is None:
            self.filter_rows()

    def resizeEvent(self,event):
        super().resizeEvent(event)
        if hasattr(self,"stack") and self.stack.currentIndex()==1:
            self.resize_timer.start(180)

def main():
    app=QApplication(sys.argv)
    app.setApplicationName("WinXplorer")
    app.setStyle("Fusion")
    app.setFont(QFont("Noto Sans",11))
    window=Window()
    window.show()
    if "--location" in sys.argv:
        index=sys.argv.index("--location")+1
        if index<len(sys.argv): window.navigate(sys.argv[index])
    if "--smoke-test" in sys.argv:
        def capture():
            try:
                window.grab().save("winxplorer-home.png")
                window.navigate(PC)
                deadline=time.monotonic()+8
                while window.storage_busy and time.monotonic()<deadline:
                    app.processEvents(); time.sleep(0.02)
                app.processEvents()
                window.grab().save("winxplorer-this-pc.png")
                window.navigate(HOME)
                app.processEvents()
                pos=window.mapToGlobal(window.rect().center())
                row=dict(name="Example folder",location=uri(str(Path.home())),directory=True,kind="File folder")
                menu=window.build_context(pos,row)
                menu.popup(pos)
                app.processEvents()
                if not menu.grab().save("winxplorer-context-menu.png"):
                    raise RuntimeError("Could not capture context menu")
                menu.close(); menu.deleteLater()
                print("WinXplorer smoke test: home, drive views and context menu constructed")
                app.exit(0)
            except Exception as e:
                print(f"WinXplorer smoke test failed: {e}",file=sys.stderr)
                app.exit(1)
        QTimer.singleShot(350,capture)
    sys.exit(app.exec())

if __name__=="__main__":
    main()
