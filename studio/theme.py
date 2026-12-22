from PySide6.QtCore import Qt,QSize,QByteArray
from PySide6.QtGui import QPixmap,QIcon,QPainter,QColor
from PySide6.QtWidgets import QWidget,QLabel,QHBoxLayout,QVBoxLayout,QPushButton,QFrame
from PySide6.QtSvg import QSvgRenderer

P='#5950D7'
INK='#30354B'
MUTED='#727A91'
PATH={
'home':'M3 4h7v7H3z M14 4h7v4h-7z M14 12h7v8h-7z M3 15h7v5H3z',
'chip':'M5 5h14v14H5z M9 9h6v6H9z M9 2v3m6-3v3m-6 14v3m6-3v3M2 9h3m-3 6h3m14-6h3m-3 6h3',
'log':'M5 3h11l4 4v14H5z M9 9h3m-3 4h7m-7 4h5',
'settings':'M4 7h4m4 0h8M4 17h9m4 0h3 M12 7a2.5 2.5 0 1 0-5 0 2.5 2.5 0 1 0 5 0 M18 17a2.5 2.5 0 1 0-5 0 2.5 2.5 0 1 0 5 0',
'link':'M10 13a5 5 0 0 0 7 .5l3-3a5 5 0 1 0-7-7L11 6 M14 11a5 5 0 0 0-7-.5l-3 3a5 5 0 1 0 7 7L13 18',
'folder':'M2.5 6a2 2 0 0 1 2-2H9l2.5 3H20a2 2 0 0 1 2 2l-1.5 10a1.5 1.5 0 0 1-1.5 1H4a2 2 0 0 1-2-2z M3 10h18',
'start':'M7 4l13 8-13 8z',
'stop':'M5 5h14v14H5z',
'close':'M6 6l12 12M18 6 6 18',
'file':'M6 3h8l5 5v13H6z M14 3v6h5M9 13h7m-7 4h5',
'download':'M12 3v12M7 10l5 5 5-5M3 15v4a2 2 0 002 2h14a2 2 0 002-2v-4',
'search':'M17 10.5a6.5 6.5 0 1 1-13 0 6.5 6.5 0 1 1 13 0M15.5 15.5L21 21',
'retry':'M4 11a8 8 0 0 1 14.5-4L21 10m0-6v6h-6 M20 14a8 8 0 0 1-14.5 3L3 14m0 6v-6h6',
'check':'M4 12l5 5L20 6',
'calendar':'M4 5h16v16H4zM4 10h16M8 3v4m8-4v4',
'mic':'M9 5a3 3 0 0 1 6 0v6a3 3 0 0 1-6 0zM5 10v1a7 7 0 0 0 14 0v-1M12 18v4M8 22h8',
'table':'M3 4h18v16H3z M3 10h18M9 10v10M3 15h18',
'copy':'M8 8h12v13H8z M4 16V3h11',
'account':'M16 8a4 4 0 1 1-8 0 4 4 0 1 1 8 0M4 21a8 7 0 0 1 16 0',
'arrow':'M5 12h14M14 7l5 5-5 5',
'warn':'M12 3 2 21h20z M12 10v4m0 3v.1',
'clear':'M4 6h16M7 6v14h10V6M10 3h4M10 10v6m4-6v6',
'open':'M13 4h7v7M20 4 10 14M10 5H4v15h15v-6',
}
LOGO='<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 48 48"><rect width="48" height="48" rx="14" fill="#5D54DC"/><path stroke="white" stroke-width="4" stroke-linecap="round" d="M10 21v7m7-13v19m7-24v28m7-21v14m7-11v6"/><circle cx="38" cy="13" r="3" fill="#76F2D9"/></svg>'
EMPTY='''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 180 112">
<ellipse cx="90" cy="99" rx="60" ry="7" fill="#F1F1FA"/>
<g transform="rotate(-12,78,58)"><rect x="43" y="21" width="78" height="72" rx="10" fill="#EAE8FF" stroke="#D2CEFC" stroke-width="1.7"/><path d="M52 32h55M52 39h25" stroke="#C7C1F6" stroke-width="4" stroke-linecap="round"/></g>
<rect x="60" y="18" width="78" height="78" rx="10" fill="white" stroke="#C4C1EF" stroke-width="2"/>
<rect x="70" y="29" width="58" height="34" rx="5" fill="#EFEEFF"/>
<path d="M78 44v5m6-10v13m6-16v20m6-14v8m6-15v22m6-17v12m6-15v18m6-13v7" stroke="#8177E8" stroke-width="3.1" stroke-linecap="round"/>
<path d="M72 74h52M72 82h27" stroke="#D7D6EB" stroke-width="4" stroke-linecap="round"/>
<circle cx="49" cy="74" r="18" fill="#655CE0"/><path d="M45 66L57 74 45 82z" fill="white"/>
<path d="M145 13v10m-5-5h10M24 38v8m-4-4h8" stroke="#B0ABF4" stroke-width="2.6" stroke-linecap="round"/>
<circle cx="151" cy="67" r="3.3" fill="#7BD7C2"/></svg>'''
def svg(src,w,h):
    p=QPixmap(w*2,h*2)
    p.fill(Qt.transparent)
    q=QPainter(p)
    QSvgRenderer(QByteArray(src.encode())).render(q)
    q.end()
    p.setDevicePixelRatio(2)
    return p
def icon(key,color=MUTED,n=18):
    return QIcon(svg(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><path d="{PATH[key]}" stroke="{color}" fill="none" stroke-width="1.85" stroke-linecap="round" stroke-linejoin="round"/></svg>',n,n))
def label(text='',role=''):
    x=QLabel(text)
    x.setTextFormat(Qt.PlainText)
    if role:x.setObjectName(role)
    return x
def btn(text,ic='',role='regular',color='',h=38):
    b=QPushButton(text)
    b.setObjectName(role)
    if ic:b.setIcon(icon(ic,color or ('white' if role=='primary' else P if role=='link' else INK)))
    b.setIconSize(QSize(18,18))
    b.setFixedHeight(h)
    b.setCursor(Qt.PointingHandCursor)
    return b
def box(vertical=False,role='',pad=0,space=10):
    w=QFrame()
    if role:w.setObjectName(role)
    l=(QVBoxLayout if vertical else QHBoxLayout)(w)
    l.setSpacing(space)
    l.setContentsMargins(*((pad,)*4 if type(pad)==int else pad))
    return w,l
def fill(l,*widgets):
    for item in widgets:
        if item==None:l.addStretch()
        elif type(item)==int:l.addSpacing(item)
        elif isinstance(item,tuple):l.addWidget(*item)
        else:l.addWidget(item)
def pict(src,w,h):
    x=QLabel()
    x.setPixmap(svg(src,w,h))
    x.setFixedSize(w,h)
    return x
STYLE="""
* {font-family:"Microsoft YaHei UI";font-size:14px;color:#282E45;outline:none;}
QMainWindow,QDialog,#page {background:#F5F6FA;}
#side {background:white;border-right:1px solid #E7E9F1;}
#card {background:white;border:1px solid #E7E9F1;border-radius:15px;}
#soft {background:#F5F5FC;border-radius:10px;}
#brand {font-size:21px;font-weight:800;color:#262744;}
#heading {font-weight:700;font-size:25px;color:#1F2539;}
#section {font-size:17px;font-weight:700;color:#25293F;}
#bold {font-weight:600;color:#363A51;}
#sub {font-size:13px;color:#747D94;}
#muted {font-size:14px;color:#717990;}
#small {font-size:12px;color:#80869C;}
#accent {font-size:13px;color:#5D51CC;font-weight:600;}
#good {font-size:13px;color:#128468;}
#bad {font-size:13px;color:#BA5737;}
#sep {background:#ECEEF4;}
QPushButton {background:white;border:1px solid #DBDEE9;border-radius:8px;padding:0 15px;font-weight:500;}
QPushButton:hover {background:#F5F5FE;border-color:#C7C2F3;}
QPushButton:pressed {background:#EAE9FB;}
QPushButton#primary {background:#5E54DB;border:none;color:white;font-weight:600;padding:0 21px;}
QPushButton#primary:hover {background:#5146C6;}
QPushButton#primary:pressed {background:#473DB6;}
QPushButton#primary:disabled {background:#AAA5E5;color:#F8F7FE;}
QPushButton#danger {background:#FEEFED;color:#B4342F;border:1px solid #FFD9D4;}
QPushButton#link,QPushButton#ghost,QPushButton#tab,QPushButton#nav {border:none;background:transparent;padding:0 7px;}
QPushButton#link {color:#5B52CF;font-size:13px;font-weight:600;}
QPushButton#ghost {color:#68718D;font-size:13px;}
QPushButton#nav {text-align:left;padding-left:16px;font-size:15px;color:#626981;}
QPushButton#nav:checked {background:#EEEDFF;color:#564ACD;font-weight:600;}
QPushButton#nav:!checked:hover,QPushButton#ghost:hover,QPushButton#link:hover {background:#F6F6FC;}
QPushButton#tab {font-size:15px;color:#717791;border-radius:0;border-bottom:3px solid transparent;}
QPushButton#tab:checked {color:#5145CD;border-bottom:3px solid #6053DA;font-weight:700;}
QPushButton:disabled,QPushButton#link:disabled,QPushButton#ghost:disabled {color:#ABB1BF;background:#F8F9FC;border-color:#E8EAF2;}
QLineEdit,QComboBox,QSpinBox,QPlainTextEdit {border:1px solid #DBDFEA;background:#FCFCFE;border-radius:8px;padding:0 12px;selection-background-color:#7064D9;}
QLineEdit:focus,QComboBox:focus,QSpinBox:focus,QPlainTextEdit:focus {border:1px solid #8177E8;background:white;}
QLineEdit:disabled,QComboBox:disabled,QSpinBox:disabled {color:#9DA3B6;background:#F4F5F9;}
QLineEdit#target {font-size:15px;padding:0 14px;}
QPlainTextEdit {padding:12px;}
QComboBox {padding:0 11px;background:white;}
QComboBox QAbstractItemView {background:white;selection-background-color:#EDEBFF;selection-color:#5248CD;padding:6px;}
QComboBox::drop-down {width:23px;border:0;}
QComboBox::down-arrow {image:url(ARROWFILE);width:12px;height:12px;}
QCheckBox {spacing:8px;font-size:14px;}
QCheckBox::indicator {width:16px;height:16px;border:1px solid #C9CDD9;border-radius:5px;background:white;}
QCheckBox::indicator:checked {background:#635BDD;border-color:#635BDD;image:url(CHECKFILE);}
QProgressBar {height:6px;max-height:6px;border:none;background:#ECECF7;border-radius:3px;}
QProgressBar::chunk {background:#655BDF;border-radius:3px;}
QTableView {border:0;gridline-color:#F0F1F6;background:white;selection-color:#373455;selection-background-color:#EFEEFF;}
QTableView::item {padding:0 7px;border-bottom:1px solid #EFF0F6;}
QTableView::item:hover {background:#F6F6FF;}
QHeaderView::section {padding:0 8px;font-size:13px;font-weight:600;color:#68728B;border:0;background:#F6F7FB;}
QScrollBar:vertical {width:9px;margin:0;background:transparent;}
QScrollBar:horizontal {height:9px;margin:0;background:transparent;}
QScrollBar::handle {background:#D7DBE6;border-radius:4px;min-height:26px;min-width:26px;}
QScrollBar::add-line,QScrollBar::sub-line {height:0;width:0;}
QToolTip {background:white;border:1px solid #E1E2F0;padding:6px;color:#37374D;}
"""

