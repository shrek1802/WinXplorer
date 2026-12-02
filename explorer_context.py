"""Windows-style context menu; uses actual Qt actions and keyboard navigation."""
from PyQt6.QtCore import Qt,QSize
from PyQt6.QtWidgets import QMenu,QWidget,QWidgetAction,QHBoxLayout,QToolButton,QSizePolicy

class ExplorerMenu(QMenu):
    def __init__(self,parent,dark,icon_factory):
        super().__init__(parent)
        self.setObjectName("explorerContext")
        self.icons=icon_factory
        self.chosen=None
        surface,hover,fg,muted,border=("#282828","#404040","#f4f4f4","#858585","#474747") if dark else ("#f9f9f9","#e7eef7","#202020","#a0a0a0","#d6d6d6")
        self.setStyleSheet(f"""
            QMenu#explorerContext {{background:{surface}; color:{fg}; border:1px solid {border}; border-radius:9px; padding:5px; font-size:14px;}}
            QMenu#explorerContext::item {{padding:7px 20px 7px 10px; margin:1px 0; border-radius:4px; min-height:21px;}}
            QMenu#explorerContext::item:selected {{background:{hover};}}
            QMenu#explorerContext::item:disabled {{color:{muted};}}
            QMenu#explorerContext::separator {{height:1px; background:{border}; margin:4px 3px;}}
            QWidget#contextStrip {{background:{surface};}}
            QToolButton#contextAction {{background:transparent; color:{fg}; border:1px solid transparent; border-radius:5px; padding:4px 2px; font-size:12px;}}
            QToolButton#contextAction:hover,QToolButton#contextAction:focus {{background:{hover};border:1px solid {border};}}
            QToolButton#contextAction:disabled {{color:{muted};}}
        """)
        self.setMinimumWidth(352)
    def choose(self,callback):
        self.chosen=callback
        self.close()
    def strip(self,items):
        container=QWidget(self,objectName="contextStrip")
        row=QHBoxLayout(container)
        row.setContentsMargins(1,2,1,3); row.setSpacing(3)
        for name,label,callback,enabled in items:
            button=QToolButton(container,objectName="contextAction")
            button.setText(label); button.setToolTip(label); button.setAccessibleName(label)
            button.setIcon(self.icons(name)); button.setIconSize(QSize(23,23))
            button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextUnderIcon)
            button.setFixedSize(53,57); button.setEnabled(enabled)
            button.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
            button.clicked.connect(lambda checked=False,cb=callback:self.choose(cb))
            row.addWidget(button)
        row.addStretch()
        action=QWidgetAction(self); action.setDefaultWidget(container); self.addAction(action)
        self.addSeparator()
    def entry(self,label,callback,ico=None,enabled=True):
        action=self.addAction(self.icons(ico),label) if ico else self.addAction(label)
        action.setEnabled(enabled)
        action.triggered.connect(lambda checked=False,cb=callback:setattr(self,"chosen",cb))
        return action
    def run(self,pos):
        self.exec(pos)
        callback=self.chosen
        self.deleteLater()
        if callback: callback()
