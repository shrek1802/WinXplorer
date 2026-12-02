#!/usr/bin/env python3
"""WinXplorer v0.1 development preview. Native Qt UI, GIO file browsing."""
import os
import sys
from pathlib import Path
from datetime import datetime
from urllib.parse import urlparse
import gi
gi.require_version("Gio", "2.0")
from gi.repository import Gio, GLib
from PyQt6.QtCore import Qt, QThreadPool, QRunnable, QObject, pyqtSignal, QUrl, QStorageInfo, QTimer, QSize, QRectF
from PyQt6.QtGui import QIcon, QDesktopServices, QKeySequence, QShortcut, QFont, QPixmap, QPainter, QColor, QPen
from PyQt6.QtWidgets import (QApplication, QMainWindow, QWidget, QVBoxLayout,
    QHBoxLayout, QLabel, QToolButton, QPushButton, QLineEdit, QTabBar, QTreeWidget,
    QTreeWidgetItem, QSplitter, QProgressBar, QMenu, QMessageBox, QHeaderView,
    QStyle, QFrame, QScrollArea, QStackedWidget, QGridLayout)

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

def icon(name, fallback=QStyle.StandardPixmap.SP_FileIcon):
    # Original geometric artwork for the most important shell icons.
    if name.startswith("folder") or name in ("user-home","user-desktop","computer","drive-harddisk","network-workgroup"):
        canvas=QPixmap(64,64)
        canvas.fill(Qt.GlobalColor.transparent)
        p=QPainter(canvas)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        if name.startswith("folder") or name=="user-home":
            p.setBrush(QColor("#d9a13a")); p.drawRoundedRect(QRectF(4,11,28,23),5,5)
            p.setBrush(QColor("#e8b64c")); p.drawRoundedRect(QRectF(4,18,56,41),5,5)
            p.setBrush(QColor("#fff0bf")); p.drawRoundedRect(QRectF(9,22,46,29),3,3)
            p.setBrush(QColor("#ffd16a")); p.drawRoundedRect(QRectF(4,30,56,29),5,5)
        elif name=="drive-harddisk":
            p.setBrush(QColor("#aeb7c3")); p.drawRoundedRect(QRectF(6,14,52,38),7,7)
            p.setBrush(QColor("#e2e7ed")); p.drawRoundedRect(QRectF(9,17,46,24),4,4)
            p.setBrush(QColor("#536474")); p.drawRoundedRect(QRectF(9,42,46,7),2,2)
            p.setBrush(QColor("#68c7a0")); p.drawEllipse(QRectF(45,44,4,4))
        else:
            p.setBrush(QColor("#a9b7c6")); p.drawRoundedRect(QRectF(5,6,54,40),4,4)
            p.setBrush(QColor("#2478bd")); p.drawRoundedRect(QRectF(9,10,46,32),2,2)
            p.setBrush(QColor("#67b6e7")); p.drawRoundedRect(QRectF(10,11,43,15),2,2)
            p.setBrush(QColor("#a9b7c6")); p.drawRect(QRectF(28,46,8,10)); p.drawRoundedRect(QRectF(18,55,28,4),2,2)
        p.end()
        return QIcon(canvas)
    result = QIcon.fromTheme(name)
    return result if not result.isNull() else QApplication.style().standardIcon(fallback)

def title_for(location):
    if location == HOME: return "Home"
    if location == PC: return "This PC"
    if location == NET: return "Network"
    if location == TRASH: return "Recycle Bin"
    f = Gio.File.new_for_uri(location)
    return f.get_basename() or f.get_parse_name()

class Result(QObject):
    ready = pyqtSignal(int, object, str)

class Scan(QRunnable):
    def __init__(self, token, location, signal):
        super().__init__()
        self.token, self.location, self.signal = token, location, signal
    def run(self):
        rows = []
        try:
            folder = Gio.File.new_for_uri(self.location)
            enum = folder.enumerate_children(ATTR, Gio.FileQueryInfoFlags.NONE, None)
            try:
                while True:
                    info = enum.next_file(None)
                    if info is None: break
                    child = enum.get_child(info)
                    kind = info.get_file_type()
                    target = info.get_attribute_string("standard::target-uri")
                    directory = kind == Gio.FileType.DIRECTORY
                    shortcut = kind in (Gio.FileType.SHORTCUT, Gio.FileType.MOUNTABLE)
                    stamp = info.get_attribute_uint64("time::modified")
                    try: date = datetime.fromtimestamp(stamp).strftime("%d/%m/%Y %H:%M") if stamp else ""
                    except (ValueError, OSError, OverflowError): date = ""
                    gicon = info.get_icon()
                    names = gicon.get_names() if isinstance(gicon, Gio.ThemedIcon) else []
                    rows.append(dict(name=info.get_display_name(), location=target or child.get_uri(),
                                     directory=directory or shortcut, date=date,
                                     kind="File folder" if directory else ("Network location" if shortcut else "File"),
                                     size="" if directory or shortcut else size_text(info.get_size()),
                                     icon=names[0] if names else ("folder" if directory else "text-x-generic")))
            finally: enum.close(None)
            rows.sort(key=lambda r: (not r["directory"], r["name"].casefold()))
            self.signal.ready.emit(self.token, rows, "")
        except Exception as e:
            self.signal.ready.emit(self.token, [], str(e))

def stylesheet(dark):
    bg, panel, field, hover, selected, fg, muted, border = (
        ("#202020","#191919","#303030","#353535","#414b59","#f2f2f2","#bcbcbc","#3a3a3a") if dark else
        ("#f3f3f3","#ffffff","#ffffff","#e8eef6","#cce1f9","#202020","#5c5c5c","#dddddd"))
    return f"""
    QWidget {{ background: {bg}; color: {fg}; font-size: 13px; }}
    QMainWindow {{ background: {bg}; }}
    QWidget#surface, QTreeWidget {{ background: {panel}; }}
    QTabBar::tab {{ background: {bg}; min-width: 146px; padding: 10px 14px; border: 0; margin-right: 2px; }}
    QTabBar::tab:selected {{ background: {field}; border-top-left-radius: 7px; border-top-right-radius: 7px; }}
    QTabBar::tab:hover {{ background: {hover}; }}
    QLineEdit {{ background: {field}; border: 1px solid {border}; padding: 7px 10px; border-radius: 5px; selection-background-color: #2679cb; }}
    QPushButton, QToolButton {{ background: transparent; border: 0; border-radius: 4px; padding: 6px 10px; }}
    QPushButton:hover, QToolButton:hover {{ background: {hover}; }}
    QPushButton:disabled, QToolButton:disabled {{ color: {muted}; }}
    QTreeWidget {{ border: 0; outline: 0; alternate-background-color: {panel}; }}
    QTreeWidget::item {{ padding: 4px 6px; border: 1px solid transparent; }}
    QTreeWidget::item:hover {{ background: {hover}; }}
    QTreeWidget::item:selected {{ background: {selected}; color: {fg}; border-color: #54769b; }}
    QHeaderView::section {{ background: {panel}; color: {muted}; border: 0; border-right: 1px solid {border}; padding: 7px; }}
    QSplitter::handle {{ background: {border}; width: 1px; }}
    QLabel#muted {{ color: {muted}; }}
    QLabel#heading {{ font-size: 17px; font-weight: 600; }}
    QMenu {{ background: {field}; border: 1px solid {border}; padding: 5px; }}
    QMenu::item {{ padding: 7px 22px; }}
    QMenu::item:selected {{ background: {hover}; }}
    QProgressBar {{ background: {border}; border: 0; height: 6px; text-align: center; }}
    QProgressBar::chunk {{ background: #2588de; }}
    """

class Window(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("WinXplorer — Development preview")
        self.resize(1120, 720)
        self.setMinimumSize(760, 460)
        self.dark = True
        self.setStyleSheet(stylesheet(self.dark))
        self.tabs_data = []
        self.token = 0
        self.signal = Result()
        self.signal.ready.connect(self.render_result)
        self.pool = QThreadPool.globalInstance()
        self.rows = []
        self.root = QWidget()
        self.setCentralWidget(self.root)
        outer = QVBoxLayout(self.root)
        outer.setContentsMargins(0,0,0,0)
        outer.setSpacing(0)
        tabrow = QHBoxLayout()
        tabrow.setContentsMargins(8,5,8,0)
        self.tabs = QTabBar()
        self.tabs.setExpanding(False)
        self.tabs.setTabsClosable(True)
        self.tabs.currentChanged.connect(self.switch_tab)
        self.tabs.tabCloseRequested.connect(self.close_tab)
        tabrow.addWidget(self.tabs)
        tabrow.addWidget(self.button("+", lambda: self.add_tab(HOME), "New tab"))
        tabrow.addStretch()
        outer.addLayout(tabrow)
        nav = QHBoxLayout()
        nav.setContentsMargins(8,8,8,8)
        self.back = self.button("←", lambda: self.go(-1), "Back")
        self.forward = self.button("→", lambda: self.go(1), "Forward")
        nav.addWidget(self.back); nav.addWidget(self.forward)
        nav.addWidget(self.button("↑", self.up, "Up"))
        nav.addWidget(self.button("↻", self.refresh, "Refresh"))
        self.address = QLineEdit()
        self.address.setPlaceholderText("Enter a path or smb://server/share")
        self.address.returnPressed.connect(self.enter_address)
        nav.addWidget(self.address, 4)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search current folder")
        self.search.textChanged.connect(self.filter_rows)
        nav.addWidget(self.search, 2)
        outer.addLayout(nav)
        command = QHBoxLayout()
        command.setContentsMargins(10,2,10,6)
        for name, cb in [("Open",self.open_selected),("Copy path",self.copy_path),
                         ("Properties",self.properties),("Connect to server",self.connect_server),
                         ("View",self.toggle_details),("Light / Dark",self.toggle_theme)]:
            command.addWidget(self.button(name,cb))
        command.addStretch()
        outer.addLayout(command)
        split = QSplitter(Qt.Orientation.Horizontal)
        self.side = QTreeWidget()
        self.side.setHeaderHidden(True)
        self.side.setRootIsDecorated(False)
        self.side.setIndentation(0)
        self.side.setMinimumWidth(172)
        self.side.setMaximumWidth(320)
        self.side.itemClicked.connect(lambda item,_: self.navigate(item.data(0,Qt.ItemDataRole.UserRole)))
        entries = [("Home",HOME,"user-home"),("Home folder",uri(str(Path.home())),"folder-home")]
        entries += [(name,uri(user_dir(key,name)),ico) for name,ico,key in FOLDERS]
        entries += [("This PC",PC,"computer"),("Network",NET,"network-workgroup"),("Recycle Bin",TRASH,"user-trash")]
        for name,loc,ico in entries:
            item = QTreeWidgetItem([name])
            item.setIcon(0,icon(ico,QStyle.StandardPixmap.SP_DirIcon))
            item.setData(0,Qt.ItemDataRole.UserRole,loc)
            self.side.addTopLevelItem(item)
        split.addWidget(self.side)
        surface = QWidget(objectName="surface")
        right = QVBoxLayout(surface)
        right.setContentsMargins(16,12,16,6)
        self.heading = QLabel("Home",objectName="heading")
        right.addWidget(self.heading)
        self.table = QTreeWidget()
        self.table.setHeaderLabels(["Name","Date modified","Type","Size"])
        self.table.setRootIsDecorated(False)
        self.table.setIndentation(0)
        self.table.setUniformRowHeights(True)
        self.table.setIconSize(QSize(20,20))
        self.table.header().setSectionResizeMode(0,QHeaderView.ResizeMode.Stretch)
        for idx in (1,2,3): self.table.header().setSectionResizeMode(idx,QHeaderView.ResizeMode.ResizeToContents)
        self.table.itemDoubleClicked.connect(lambda item,_: self.open_item(item))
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
        self.status = QLabel("Ready",objectName="muted")
        right.addWidget(self.status)
        split.addWidget(surface)
        split.setSizes([210,910])
        split.setStretchFactor(1,1)
        outer.addWidget(split,1)
        self.shortcuts = []
        for key, cb in [("Ctrl+T",lambda:self.add_tab(self.current())),("Ctrl+W",lambda:self.close_tab(self.tabs.currentIndex())),
                        ("Ctrl+L",self.address.setFocus),("F5",self.refresh),
                        ("Alt+Left",lambda:self.go(-1)),("Alt+Right",lambda:self.go(1)),("Alt+Up",self.up),
                        ("Ctrl+Return",self.open_selected)]:
            shortcut=QShortcut(QKeySequence(key),self)
            shortcut.activated.connect(cb)
            self.shortcuts.append(shortcut)
        self.add_tab(HOME)
        self.network_timer=QTimer(self)
        self.network_timer.timeout.connect(self.auto_discover)
        self.network_timer.start(30000)

    def auto_discover(self):
        if self.current()==NET and not self.search.text() and self.pool.activeThreadCount()==0:
            self.refresh()

    def button(self,text,callback,tip=None):
        b=QPushButton(text)
        if tip: b.setToolTip(tip)
        b.clicked.connect(callback)
        return b

    def current(self):
        i=self.tabs.currentIndex()
        if i < 0: return HOME
        history, pos=self.tabs_data[i]
        return history[pos]

    def add_tab(self,location):
        self.tabs.blockSignals(True)
        self.tabs_data.append(([location],0))
        idx=self.tabs.addTab(title_for(location))
        self.tabs.setCurrentIndex(idx)
        self.tabs.blockSignals(False)
        self.refresh()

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
        if ok and "://" in value: self.navigate(value.strip())

    def refresh(self):
        self.token+=1
        loc=self.current()
        hist,pos=self.tabs_data[self.tabs.currentIndex()]
        self.back.setEnabled(pos>0); self.forward.setEnabled(pos<len(hist)-1)
        self.tabs.setTabText(self.tabs.currentIndex(),title_for(loc))
        self.heading.setText(title_for(loc))
        display=title_for(loc) if loc in (HOME,PC,NET,TRASH) else Gio.File.new_for_uri(loc).get_parse_name()
        self.address.setText(display)
        self.search.clear()
        self.rows=[]
        self.stack.setCurrentIndex(0)
        self.table.clear()
        self.status.setText("Loading…")
        if loc==HOME:
            rows=[dict(name=name,location=uri(user_dir(key,name)),directory=True,kind="Pinned folder",icon=ico) for name,ico,key in FOLDERS]
            rows.append(dict(name="Home folder",location=uri(str(Path.home())),directory=True,kind="Folder",icon="user-home"))
            self.render_result(self.token,rows,"")
        elif loc==PC:
            rows=[]
            seen=set()
            for storage in QStorageInfo.mountedVolumes():
                path=storage.rootPath()
                if not storage.isValid() or not storage.isReady() or path in seen: continue
                if path!="/" and not path.startswith(("/media/","/mnt/","/run/media/")): continue
                seen.add(path)
                total=storage.bytesTotal(); free=storage.bytesAvailable()
                rows.append(dict(name=storage.displayName() or path, location=uri(path),directory=True,
                    kind="Drive",icon="drive-harddisk",size=f"{size_text(free)} free of {size_text(total)}",
                    percent=int(100*(total-free)/total) if total>0 else 0))
            self.render_result(self.token,rows,"")
        else:
            self.pool.start(Scan(self.token,loc,self.signal))

    def render_result(self,token,rows,error):
        if token!=self.token: return
        self.rows=rows
        if error:
            self.table.clear()
            self.status.setText(error)
            return
        self.filter_rows()

    def filter_rows(self,*_):
        if not hasattr(self,"table"): return
        term=self.search.text().casefold()
        self.table.clear()
        visible=[r for r in self.rows if term in r["name"].casefold()]
        if self.current() in (HOME,PC,NET) and not self.details_only:
            self.render_tiles(visible)
            self.status.setText(f"{len(visible)} items" + (" • F5 to refresh network discovery" if self.current()==NET else ""))
            return
        self.stack.setCurrentIndex(0)
        count=0
        for row in self.rows:
            if term not in row["name"].casefold(): continue
            item=QTreeWidgetItem([row["name"],row.get("date",""),row.get("kind",""),row.get("size","")])
            item.setData(0,Qt.ItemDataRole.UserRole,row)
            item.setIcon(0,icon(row.get("icon","folder"),QStyle.StandardPixmap.SP_DirIcon if row["directory"] else QStyle.StandardPixmap.SP_FileIcon))
            self.table.addTopLevelItem(item)
            count+=1
        self.status.setText(f"{count} items" + (" • Refresh to discover network devices" if self.current()==NET else ""))

    def render_tiles(self,rows):
        page=QWidget(objectName="surface")
        layout=QVBoxLayout(page)
        layout.setContentsMargins(4,8,4,8)
        layout.setSpacing(12)
        label=QLabel({HOME:"Quick access",PC:"Devices and drives",NET:"Discovered network locations"}[self.current()],objectName="heading")
        layout.addWidget(label)
        line=QFrame()
        line.setFrameShape(QFrame.Shape.HLine)
        layout.addWidget(line)
        grid=QGridLayout()
        grid.setHorizontalSpacing(12); grid.setVerticalSpacing(12)
        for index,row in enumerate(rows):
            tile=QWidget(objectName="surface")
            t=QHBoxLayout(tile)
            t.setContentsMargins(4,4,4,4)
            b=QToolButton()
            b.setIcon(icon(row.get("icon","folder"),QStyle.StandardPixmap.SP_DirIcon))
            b.setIconSize(QSize(48,48))
            b.setToolTip(row["location"])
            b.clicked.connect(lambda checked=False,r=row:self.open_row(r))
            t.addWidget(b)
            col=QVBoxLayout()
            name=QPushButton(row["name"])
            name.setStyleSheet("text-align:left; padding:3px;")
            name.clicked.connect(lambda checked=False,r=row:self.open_row(r))
            col.addWidget(name)
            if "percent" in row:
                bar=QProgressBar(); bar.setRange(0,100); bar.setValue(row["percent"]); bar.setTextVisible(False); bar.setFixedHeight(7)
                col.addWidget(bar)
            label=QLabel(row.get("size") or row.get("kind",""),objectName="muted")
            label.setWordWrap(True)
            col.addWidget(label)
            t.addLayout(col,1)
            grid.addWidget(tile,index//3,index%3)
        for i in range(3): grid.setColumnStretch(i,1)
        layout.addLayout(grid)
        if not rows: layout.addWidget(QLabel("No locations found. Refresh or enter a server address."))
        layout.addStretch()
        self.tile_scroll.setWidget(page)
        self.stack.setCurrentIndex(1)

    def open_row(self,row):
        if row["directory"]: self.navigate(row["location"])
        elif not QDesktopServices.openUrl(QUrl(row["location"])):
            QMessageBox.warning(self,"Open","No application could open this file.")

    def selected(self):
        item=self.table.currentItem()
        return item.data(0,Qt.ItemDataRole.UserRole) if item else None

    def open_item(self,item):
        row=item.data(0,Qt.ItemDataRole.UserRole)
        if not row: return
        self.open_row(row)

    def open_selected(self):
        if self.table.currentItem(): self.open_item(self.table.currentItem())

    def copy_path(self):
        row=self.selected()
        location=row["location"] if row else self.current()
        if location not in (HOME,PC):
            QApplication.clipboard().setText(Gio.File.new_for_uri(location).get_parse_name())

    def properties(self):
        row=self.selected()
        if row:
            QMessageBox.information(self,"Properties",f'{row["name"]}\n{row.get("kind","")}\n{row.get("size","")}\n{row["location"]}')

    def context_menu(self,point):
        item=self.table.itemAt(point)
        if not item: return
        self.table.setCurrentItem(item)
        menu=QMenu(self)
        menu.addAction("Open",self.open_selected)
        menu.addAction("Copy path",self.copy_path)
        menu.addAction("Properties",self.properties)
        menu.exec(self.table.viewport().mapToGlobal(point))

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

def main():
    app=QApplication(sys.argv)
    app.setApplicationName("WinXplorer")
    app.setStyle("Fusion")
    app.setFont(QFont("Noto Sans",10))
    window=Window()
    window.show()
    if "--smoke-test" in sys.argv:
        def capture():
            try:
                window.grab().save("winxplorer-home.png")
                window.navigate(PC)
                window.grab().save("winxplorer-this-pc.png")
                window.navigate(HOME)
                print("WinXplorer smoke test: home and drive views constructed")
                app.exit(0)
            except Exception as e:
                print(f"WinXplorer smoke test failed: {e}",file=sys.stderr)
                app.exit(1)
        QTimer.singleShot(350,capture)
    sys.exit(app.exec())

if __name__=="__main__":
    main()
