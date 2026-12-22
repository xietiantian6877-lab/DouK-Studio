"""DouK 声稿 • native Windows UI"""
import os,sys,threading,traceback,time,re,copy,datetime
from pathlib import Path
from PySide6.QtCore import Qt,QTimer,QObject,Signal,QUrl,QAbstractTableModel,QModelIndex,QSortFilterProxyModel,QRegularExpression,QLockFile
from PySide6.QtGui import QDesktopServices,QIcon,QColor,QAction
from PySide6.QtWidgets import (QApplication,QMainWindow,QWidget,QVBoxLayout,QHBoxLayout,QStackedWidget,
    QButtonGroup,QLineEdit,QProgressBar,QTableView,QHeaderView,QComboBox,QPlainTextEdit,QCheckBox,
    QFileDialog,QMessageBox,QDialog,QAbstractItemView,QSpinBox,QFormLayout,QSizePolicy)
from theme import *
import runtime as rt
from jobs import extract

def field(placeholder='',height=40):
    w=QLineEdit()
    w.setFixedHeight(height)
    w.setPlaceholderText(placeholder)
    w.setClearButtonEnabled(True)
    return w
def choice(values,width=0,h=36):
    cb=QComboBox()
    cb.addItems(values)
    cb.setFixedHeight(h)
    if width:cb.setFixedWidth(width)
    return cb
def pathbutton(path):
    if path and Path(path).is_dir():QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))
def separator():
    w=QFrame()
    w.setObjectName('sep')
    w.setFixedHeight(1)
    return w
def clock():
    return time.strftime('%H:%M:%S')
def open_report(rows,dest):
    from excel_exporter import export_to_excel
    import tempfile
    with tempfile.TemporaryDirectory(dir=dest.parent) as d:
        out=export_to_excel(rows,Path(d)/'export.xlsx')
        os.replace(out,dest)
class Bus(QObject):
    event=Signal(str,object)

class Rows(QAbstractTableModel):
    names=['视频标题','点赞数','口播文案','发布时间','状态']
    def __init__(self):
        super().__init__()
        self.rows=[]
    def rowCount(self,parent=QModelIndex()):return 0 if parent.isValid() else len(self.rows)
    def columnCount(self,parent=QModelIndex()):return len(self.names)
    def headerData(self,i,o,role):
        if role==Qt.DisplayRole and o==Qt.Horizontal:return self.names[i]
    def data(self,index,role):
        if not index.isValid():return None
        r=self.rows[index.row()]
        c=index.column()
        if role==Qt.TextAlignmentRole:return int((Qt.AlignRight if c==1 else Qt.AlignLeft)|Qt.AlignVCenter)
        if role==Qt.ForegroundRole:
            if c==4:
                return QColor('#108163' if r.transcript_status=='已完成' else '#C45A39' if '失败' in r.transcript_status else P)
            if c==2 or c==3:return QColor('#676E86')
        if role==Qt.UserRole:
            return (r.title,r.digg_count if r.digg_count is not None else -1,r.transcript,r.create_time,r.transcript_status)[c]
        if role==Qt.UserRole+1:return ' '.join([r.title,r.desc,r.nickname,r.transcript,r.transcript_status]) if c==0 else ''
        if role==Qt.ToolTipRole:return '双击查看全文和作品详情'
        if role==Qt.DisplayRole:
            return (r.title.replace('\n',' ') or '无标题',f'{r.digg_count:,}' if r.digg_count is not None else '—',
                    r.transcript[:90].replace('\n',' ') or '—',r.create_time[:10] or '—',r.transcript_status)[c]
    def add(self,rows):
        self.beginInsertRows(QModelIndex(),len(self.rows),len(self.rows)+len(rows)-1)
        self.rows.extend(rows)
        self.endInsertRows()
    def clear(self):
        self.beginResetModel()
        self.rows=[]
        self.endResetModel()
    def changed(self,i):
        self.dataChanged.emit(self.index(i,0),self.index(i,4),[])

class Main(QMainWindow):
    def __init__(self,auto=True):
        super().__init__()
        self.cfg=rt.settings()
        self.active=''
        self.results={}
        self.state={}
        self.bus=Bus()
        self.bus.event.connect(self.event_received,Qt.QueuedConnection)
        self.setWindowTitle('DouK 声稿  ·  抖音文案提取')
        self.setWindowIcon(QIcon(svg(LOGO,48,48)))
        area=QApplication.primaryScreen().availableGeometry()
        self.resize(min(1280,area.width()-32),min(844,area.height()-56))
        self.setMinimumSize(1030,676)
        self.setStyleSheet(STYLE.replace('ARROWFILE',(rt.ROOT/'arrow.svg').as_posix()).replace('CHECKFILE',(rt.ROOT/'tick.svg').as_posix()))
        base,l=box(False,'page',0,0)
        self.setCentralWidget(base)
        side,s=box(True,'side',(15,29,15,24),8)
        side.setFixedWidth(198)
        logo,a=box(False,'',(9,0,0,0),10)
        fill(a,pict(LOGO,38,38),label('DouK 声稿','brand'),None)
        fill(s,logo,33)
        self.nav=QButtonGroup(self)
        self.navicons=['home','chip','log','settings']
        for i,name in enumerate(['文案提取','运行环境','任务日志','偏好设置']):
            b=btn('  '+name,self.navicons[i],'nav',MUTED,46)
            b.setCheckable(True)
            self.nav.addButton(b,i)
            s.addWidget(b)
        self.nav.idClicked.connect(self.goto)
        self.gpu=label('正在检测设备','bold')
        self.gpusub=label('等待自检','small')
        gpu,g=box(True,'soft',14,5)
        fill(g,self.gpu,self.gpusub)
        self.sidehint=label('  DouK 5.8  /  声稿 2.0','small')
        fill(s,None,gpu,3,self.sidehint)
        self.pages=QStackedWidget()
        right,r=box(True,'',(30,24,30,17),12)
        self.task=label('正在准备…','muted')
        self.transfer=label('','accent')
        self.transfer.setMinimumWidth(0)
        self.prog=QProgressBar()
        self.prog.setTextVisible(False)
        self.stop=btn('停止','stop','danger','#B4342F',30)
        self.stop.clicked.connect(self.cancel)
        self.statusbox,sl=box(False,'',0,8)
        self.task.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Preferred)
        fill(sl,(self.task,1),self.transfer,self.stop)
        fill(r,(self.pages,1),self.statusbox,self.prog)
        fill(l,side,(right,1))
        self.main_page()
        self.env_page()
        self.log_page()
        self.config_page()
        self.auth_label()
        self.goto(1 if auto else 0)
        self.stop.hide()
        self.starting=auto
        self.set_ready()
        if auto:QTimer.singleShot(60,self.inspect)
    def goto(self,i):
        self.pages.setCurrentIndex(i)
        self.nav.button(i).setChecked(True)
        for j,k in enumerate(self.navicons):self.nav.button(j).setIcon(icon(k,P if i==j else MUTED,20))
    def page(self,title,*items):
        w,v=box(True,'',0,17)
        bar,l=box()
        fill(l,label(title,'heading'),None,*items)
        bar.setFixedHeight(46)
        v.addWidget(bar)
        self.pages.addWidget(w)
        return v
    def main_page(self):
        self.export=btn(' 导出 Excel','download','regular','#198567',40)
        self.export.clicked.connect(self.save_excel)
        v=self.page('文案提取',self.export)
        card,c=box(True,'card',(22,7,22,17),13)
        head,t=box(False,'',0,14)
        self.sources=QButtonGroup(self)
        for i,(k,title) in enumerate([('account','抖音账号'),('folder','本地文件')]):
            b=btn(' '+title,k,'tab',P if i==0 else MUTED,45)
            b.setCheckable(True)
            self.sources.addButton(b,i)
            t.addWidget(b)
        self.sources.button(0).setChecked(True)
        self.sources.idClicked.connect(self.source_changed)
        self.login=btn('登录设置','','ghost',h=32)
        self.login.clicked.connect(lambda:self.goto(3))
        fill(t,None,self.login)
        target,z=box(False,'',0,12)
        self.target=field('粘贴抖音主页、分享链接，或输入抖音号',48)
        self.target.setObjectName('target')
        self.target.addAction(icon('link'),QLineEdit.LeadingPosition)
        self.target.returnPressed.connect(self.start)
        self.localpath=field('选择音视频文件，或选择整个文件夹',48)
        self.localfile=btn('文件','file',h=46)
        self.localdir=btn('文件夹','folder',h=46)
        self.localfile.clicked.connect(lambda:self.browse_local(False))
        self.localdir.clicked.connect(lambda:self.browse_local(True))
        self.go=btn(' 开始提取','start','primary',h=48)
        self.go.setMinimumWidth(145)
        self.go.clicked.connect(self.start)
        fill(z,(self.target,1),(self.localpath,1),self.localfile,self.localdir,self.go)
        opt,o=box(False,'',0,12)
        self.asr=QCheckBox('提取口播')
        self.asr.setChecked(self.cfg['asr'])
        self.asr.toggled.connect(self.mode)
        self.compute=btn('自动 · 2 路','chip','ghost',MUTED,32)
        self.compute.clicked.connect(lambda:self.goto(3))
        self.limit=choice(['全部视频','前 1 页','前 3 页','前 10 页','前 30 页'],115,34)
        self.dates=btn('不限日期','calendar','ghost',MUTED,34)
        self.dates.clicked.connect(self.date_range)
        self.startday=self.endday=''
        self.keep=QCheckBox('保留视频')
        self.keep.setChecked(self.cfg['keep'])
        self.keep.setToolTip('保留本次下载的视频，默认只临时读取音轨。')
        fill(o,self.asr,self.compute,self.keep,None,self.limit,self.dates)
        self.destrow,d=box(False,'',0,7)
        self.dest=field('点击右侧选择文件夹，视频与临时文件都放在这里',36)
        self.dest.setReadOnly(True)
        self.dest.setText(self.cfg.get('folder',''))
        self.dest.setToolTip(self.dest.text())
        self.selectdir=btn('选择文件夹','folder','link',h=34)
        self.selectdir.clicked.connect(self.choose_folder)
        self.opendir=btn('','open','ghost',MUTED,34)
        self.opendir.setToolTip('打开下载目录')
        self.opendir.clicked.connect(lambda:pathbutton(self.dest.text()))
        self.opendir.setEnabled(bool(self.dest.text()))
        fill(d,label('下载位置','muted'),(self.dest,1),self.selectdir,self.opendir)
        fill(c,head,target,opt,self.destrow)
        v.addWidget(card)
        panel,p=box(True,'card',(20,15,20,12),11)
        tools,ll=box(False,'',0,9)
        self.summary=label('提取结果','section')
        self.stats=label('0 条','sub')
        self.search=field('搜索标题或文案',35)
        self.search.setFixedWidth(199)
        self.search.addAction(icon('search'),QLineEdit.LeadingPosition)
        self.again=btn('补转写','retry','ghost',MUTED,34)
        self.again.setToolTip('重试未完成条目，或为仅采集的作品补充口播')
        self.again.clicked.connect(lambda:self.start(True))
        fill(ll,self.summary,self.stats,None,self.again,self.search)
        self.content=QStackedWidget()
        self.blank,e=box(True,'',0,6)
        em=pict(EMPTY,154,96)
        self.empty=label('还没有提取结果','bold')
        self.hint=label('粘贴抖音主页或选择本地视频，即可开始提取','sub')
        e.addStretch()
        for w in [em,self.empty,self.hint]:e.addWidget(w,0,Qt.AlignHCenter)
        e.addStretch()
        self.content.addWidget(self.blank)
        self.table=QTableView()
        self.model=Rows()
        self.proxy=QSortFilterProxyModel(self)
        self.proxy.setSourceModel(self.model)
        self.proxy.setSortRole(Qt.UserRole)
        self.proxy.setFilterRole(Qt.UserRole+1)
        self.proxy.setFilterCaseSensitivity(Qt.CaseInsensitive)
        self.search.textChanged.connect(self.proxy.setFilterFixedString)
        self.table.setModel(self.proxy)
        self.table.verticalHeader().hide()
        self.table.verticalHeader().setDefaultSectionSize(49)
        self.table.setShowGrid(False)
        self.table.setWordWrap(False)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.table.setSortingEnabled(True)
        self.table.sortByColumn(-1,Qt.AscendingOrder)
        self.table.doubleClicked.connect(self.details)
        h=self.table.horizontalHeader()
        h.setFixedHeight(39)
        h.setDefaultAlignment(Qt.AlignLeft|Qt.AlignVCenter)
        for i,width in enumerate([0,103,0,125,126]):
            if width:self.table.setColumnWidth(i,width)
            else:h.setSectionResizeMode(i,QHeaderView.Stretch)
        self.content.addWidget(self.table)
        self.bottomline=label('双击查看全文和作品链接    ·    点击表头可排序    ·    导出包含全部结果','small')
        self.bottomline.hide()
        fill(p,tools,(self.content,1),self.bottomline)
        v.addWidget(panel,1)
        self.source_changed(0)
    def env_page(self):
        self.verify=btn('重新检测','retry')
        self.verify.clicked.connect(self.inspect)
        self.repair=btn('修复缺失组件','download','primary')
        self.repair.clicked.connect(self.fix)
        v=self.page('运行环境',self.verify,self.repair)
        card,c=box(True,'card',(24,17,24,18),5)
        self.envhead=label('正在进行启动自检…','section')
        fill(c,self.envhead,4)
        self.fields={}
        for k,title in [('ui','桌面与 Excel'),('douk','抖音采集'),('login','抖音登录'),('ff','音轨解码'),('speech','语音识别'),('model','识别模型'),('gpu','GPU 加速')]:
            row,r=box(False,'',0,12)
            a=label(title,'bold');a.setFixedWidth(116)
            desc=label('等待检查','sub')
            desc.setWordWrap(True)
            desc.setTextInteractionFlags(Qt.TextSelectableByMouse)
            mark=label('待检测','sub')
            mark.setFixedWidth(63)
            self.fields[k]=(desc,mark)
            fill(r,a,(desc,1),mark)
            fill(c,separator(),(row,1))
        bottom,bl=box()
        more=btn('打开模型目录','folder','link')
        more.clicked.connect(lambda:pathbutton(rt.MODEL if rt.MODEL.exists() else rt.HOME))
        pref=btn('设置 DouK 与登录','settings','link')
        pref.clicked.connect(lambda:self.goto(3))
        fill(bl,label('按需补齐模型、解码器与匹配的 CUDA 组件。','sub'),None,more,pref)
        fill(v,(card,1),bottom)
    def log_page(self):
        clear=btn('清空日志','clear')
        v=self.page('任务日志',clear)
        self.logs=QPlainTextEdit()
        self.logs.setReadOnly(True)
        self.logs.setMaximumBlockCount(1500)
        clear.clicked.connect(self.logs.clear)
        restored=rt.HOME/'startup_repaired.log'
        if restored.exists():
            self.note('启动器最近一次补齐的程序文件\n'+restored.read_text('utf-8-sig')[:1400])
        fill(v,(self.logs,1),label('只记录当前会话的进度和错误。关闭软件后自动清空。','sub'))
    def config_page(self):
        self.savebtn=btn('保存设置','check','primary')
        self.savebtn.clicked.connect(self.apply_config)
        v=self.page('偏好设置',self.savebtn)
        card,c=box(True,'card',22,12)
        self.path=field()
        self.path.setText(self.cfg['exe'])
        pick=btn('选择程序','folder')
        pick.clicked.connect(self.browse_exe)
        row,r=box()
        fill(r,(self.path,1),pick)
        self.auth=choice(['读取 DouK 登录配置','使用单独的 Cookie'],215)
        self.custom=field('粘贴新的 Cookie，使用 Windows 加密保存')
        self.custom.setMaxLength(96000)
        self.custom.setEchoMode(QLineEdit.Password)
        if self.cfg['secret']:self.custom.setPlaceholderText('已加密保存，留空保留原值')
        self.auth.setCurrentIndex(int(self.cfg['source']!='DouK'))
        self.auth.currentIndexChanged.connect(lambda x:self.custom.setEnabled(x==1))
        self.custom.setEnabled(self.auth.currentIndex()==1)
        login,a=box()
        fill(a,self.auth,(self.custom,1))
        self.net=field('默认国内直连。如需代理可填写 http://127.0.0.1:端口')
        self.net.setText(self.cfg['proxy'])
        self.device=choice(['自动选择','GPU · CUDA','CPU'],150)
        self.device.setCurrentIndex(['auto','cuda','cpu'].index(self.cfg['device']))
        self.workers=choice(['1 路','2 路','3 路','4 路'],94)
        self.workers.setCurrentIndex(self.cfg['workers']-1)
        self.dl=choice([f'{i} 路' for i in range(1,9)],94)
        self.dl.setCurrentIndex(self.cfg['dl']-1)
        engine,u=box()
        fill(u,label('计算设备'),self.device,None,label('GPU 并行'),self.workers,None,label('视频下载'),self.dl)
        options,o=box()
        self.reuse=QCheckBox('优先复用 DouK 已下载的视频')
        self.reuse.setChecked(self.cfg['reuse'])
        self.cache=QCheckBox('复用已完成的转写')
        self.cache.setChecked(self.cfg['cache'])
        fill(o,self.reuse,15,self.cache,None)
        model=label('模型目录   '+str(rt.MODEL),'sub')
        model.setWordWrap(True)
        model.setTextInteractionFlags(Qt.TextSelectableByMouse)
        fill(c,label('DouK 程序与登录','section'),row,login,self.net,
             label('仅连接中国大陆抖音。单独保存的 Cookie 仅当前 Windows 用户可解密。','sub'),
             3,separator(),4,label('语音识别与下载','section'),engine,options,
             label('Whisper large-v3-turbo    ·    简体中文    ·    使用 CPU 时为单路转写','muted'),model,None)
        v.addWidget(card,1)
    def source_changed(self,i):
        self.target.setVisible(i==0)
        for w in [self.localfile,self.localdir,self.localpath]:w.setVisible(i==1)
        for w in [self.asr,self.login,self.limit,self.dates]:w.setVisible(i==0)
        for j,k in enumerate(['account','folder']):self.sources.button(j).setIcon(icon(k,P if i==j else MUTED))
        self.mode()
    def mode(self):
        local=self.sources.checkedId()==1
        voice=self.asr.isChecked()
        self.destrow.setVisible(voice and not local)
        self.keep.setVisible(voice and not local)
        self.compute.setVisible(voice or local)
        self.go.setText(' 开始转写' if local else ' 开始提取' if voice else ' 采集数据')
        device={'auto':'自动','cuda':'GPU','cpu':'CPU'}[self.cfg['device']]
        if device=='自动' and self.state.get('gpu'):device='GPU'
        self.compute.setText(f" {device} · {self.cfg['workers'] if device!='CPU' else 1} 路")
    def browse_local(self,folder):
        parent=str(Path(self.cfg['exe']).parent/'Volume')
        p=QFileDialog.getExistingDirectory(self,'选择本地音视频目录',parent) if folder else QFileDialog.getOpenFileName(self,'选择文件',parent,'音视频 (*.mp4 *.mkv *.mov *.wav *.mp3 *.m4a *.flv *.webm *.avi *.aac *.ts)')[0]
        if p:self.localpath.setText(p)
    def choose_folder(self):
        p=QFileDialog.getExistingDirectory(self,'请选择视频下载与临时文件目录',self.dest.text() or str(rt.HOME))
        if not p:return False
        self.dest.setText(p)
        self.dest.setToolTip(p)
        self.opendir.setEnabled(True)
        self.cfg['folder']=p
        self.persist()
        return True
    def browse_exe(self):
        p=QFileDialog.getOpenFileName(self,'选择 DouK-Downloader.exe',self.path.text(),'DouK (DouK-Downloader.exe)')[0]
        if p:self.path.setText(p)
    def date_range(self):
        dlg=QDialog(self)
        dlg.setWindowTitle('筛选发布日期')
        dlg.setMinimumWidth(420)
        v=QVBoxLayout(dlg)
        v.setContentsMargins(22,20,22,20)
        a=field('开始日期，如 2025-01-01')
        b=field('结束日期，如 2025-12-31')
        a.setText(self.startday)
        b.setText(self.endday)
        row,l=box()
        reset=btn('清空')
        reset.clicked.connect(a.clear)
        reset.clicked.connect(b.clear)
        yes=btn('应用','','primary')
        yes.clicked.connect(dlg.accept)
        fill(l,reset,None,yes)
        fill(v,label('按北京时间筛选，留空代表不限','muted'),a,b,12,row)
        if dlg.exec():
            x,y=a.text().strip(),b.text().strip()
            try:
                for d in (x,y):
                    if d and datetime.date.fromisoformat(d).isoformat()!=d:raise ValueError
                if x and y and x>y:raise ValueError
            except ValueError:return self.warn('请按年-月-日填写有效的起止日期。')
            self.startday,self.endday=x,y
            self.dates.setText(f'{x or "不限"} 至 {y or "不限"}' if x or y else '不限日期')
    def warn(self,text):
        QMessageBox.warning(self,'DouK 声稿',text)
    def persist(self):
        self.cfg.update(asr=self.asr.isChecked(),keep=self.keep.isChecked())
        try:rt.save(rt.DATA/'settings.json',self.cfg)
        except OSError:self.warn('无法写入软件目录，请检查磁盘空间与写入权限。')
    def auth_label(self):
        ok=bool(rt.login(self.cfg))
        self.login.setText(('●  已读取 '+self.cfg['source']+' 登录配置' if ok else '更新抖音登录设置')+'  ›')
        self.login.setStyleSheet('color:#138366;' if ok else 'color:#B35C36;')
    def apply_config(self):
        proxy=self.net.text().strip()
        if proxy and not re.fullmatch(r'https?://[a-zA-Z0-9.-]+:\d{1,5}',proxy):return self.warn('请填写 http://主机:端口 或留空。')
        secret=self.cfg['secret']
        if self.auth.currentIndex():
            text=self.custom.text().strip().removeprefix('Cookie:').strip()
            if text:
                if '\n' in text or not text.isascii() or '](' in text or not re.search(r'(?:^|;\s*)sessionid(?:_ss)?=[^;]+',text):
                    return self.warn('请从抖音网页版复制原始 Cookie。当前内容不完整或有聊天格式标记。')
                secret=rt.protect(text)
            if not secret:return self.warn('请粘贴登录 Cookie 或选择读取 DouK 配置。')
        self.custom.clear()
        if secret:self.custom.setPlaceholderText('已加密保存，留空保留原值')
        self.cfg.update(exe=self.path.text().strip().strip('"'),source='DouK' if not self.auth.currentIndex() else '独立',
            secret=secret,proxy=proxy,device=['auto','cuda','cpu'][self.device.currentIndex()],workers=self.workers.currentIndex()+1,
            dl=self.dl.currentIndex()+1,cache=self.cache.isChecked(),reuse=self.reuse.isChecked())
        self.persist()
        self.auth_label()
        self.mode()
        self.goto(1)
        self.inspect()
    def set_ready(self):
        busy=bool(self.active) or self.starting
        for w in [self.verify,self.savebtn,self.go,self.target,self.localpath,self.localdir,self.localfile,self.asr,self.keep,
                  self.selectdir,self.limit,self.dates,*self.sources.buttons()]:w.setEnabled(not busy)
        self.stop.setVisible(self.active in ['提取','修复'] and not self.starting)
        self.stop.setEnabled(True)
        self.export.setEnabled(bool(self.model.rows) and self.active!='导出')
        self.again.setEnabled(not busy and any(not r.transcript for r in self.model.rows))
        self.repair.setEnabled(not busy and bool(self.state) and (any(not self.state.get(k) for k in ('ff','speech','model')) or '可自动匹配' in self.fields['gpu'][0].text()))
    def note(self,s):
        self.logs.appendPlainText(clock()+'    '+s)
    def cancel(self):
        self.stop.setEnabled(False)
        self.token.set()
        self.task.setText('正在停止，保留已有结果…')
    def run(self,name,fn):
        if self.active:return
        self.active=name
        self.issue=''
        self.token=threading.Event()
        stop=self.token
        self.set_ready()
        self.transfer.clear()
        self.task.setText('正在'+name+'…')
        self.prog.setRange(0,0)
        self.note('开始'+name)
        emit=self.bus.event.emit
        def execute():
            try:fn(emit,stop)
            except rt.Stopped:emit('error','已停止')
            except rt.UserError as e:emit('error',str(e))
            except PermissionError:emit('error','无法写入文件，请检查目录权限，或关闭正在使用的 Excel 文件。')
            except OSError as e:emit('error',f'文件操作失败，请检查磁盘空间和目录权限（{e.winerror if hasattr(e,"winerror") else e.errno}）。')
            except Exception as e:
                tb=traceback.extract_tb(e.__traceback__)[-1]
                emit('error',f'{name}失败（{type(e).__name__}，{Path(tb.filename).name} 第 {tb.lineno} 行）')
            finally:emit('end',name)
        self.thread=threading.Thread(target=execute,daemon=True)
        self.thread.start()
    def inspect(self):
        if self.active:return
        self.results={}
        for desc,mark in self.fields.values():
            desc.setText('等待检查')
            mark.setText('待检测')
            mark.setStyleSheet('color:#7F8599;')
        self.envhead.setText('正在检查文件与运行环境…')
        cfg=self.cfg.copy()
        self.run('自检',lambda emit,stop:rt.check(cfg,emit,stop))
    def fix(self):
        if self.active:return
        self.run('修复',lambda emit,stop:rt.repair(self.state,emit,stop))
    def event_received(self,k,data):
        if k=='progress':
            a,b,s=data
            self.task.setText(s)
            self.task.setToolTip(s)
            self.prog.setRange(0,b)
            self.prog.setValue(a)
            self.transfer.setText(f'{a*100/b:.0f}%' if b else '')
        elif k=='bytes':
            name,a,b,speed=data
            size=f'{a/1048576:.1f} MB'
            if b:size+=f' / {b/1048576:.1f} MB    {100*a/b:.1f}%'
            self.transfer.setText(f'{name}    {size}    {speed/1048576:.1f} MB/s')
            if self.active=='修复':
                self.prog.setRange(0,100 if b else 0)
                if b:self.prog.setValue(int(a/b*100))
        elif k=='note':self.note(data)
        elif k=='check':
            key,title,ok,detail=data
            self.results[key]=ok
            desc,mark=self.fields[key]
            desc.setText(detail)
            desc.setToolTip(detail)
            mark.setText('已就绪' if ok else '需检查')
            mark.setStyleSheet('color:#15866B;' if ok else 'color:#BD5C38;')
            self.note(title+'    '+detail)
            if key=='gpu':
                self.gpu.setText(detail.split(',')[0].replace('NVIDIA GeForce ','') if ok else 'CPU 模式可选')
                self.gpusub.setText('GPU 推理已验证' if ok else '请查看运行环境')
        elif k=='rows':
            if self.fresh:
                self.fresh=False
                self.model.clear()
                self.search.clear()
                self.lastcfg=self.pendingcfg.copy()
                self.content.setCurrentIndex(1)
                self.bottomline.show()
            self.model.add(data)
            self.export.setEnabled(True)
            self.stats.setText(f'{len(self.model.rows):,} 条   ·   {self.model.rows[0].nickname[:13] or ("本地文件" if self.lastcfg["local"] else "抖音账号")}')
        elif k=='update':
            i=data['index']
            row=self.model.rows[i]
            row.transcript_status=data['status']
            if 'text' in data:row.transcript=data['text']
            self.model.changed(i)
        elif k=='error':
            self.issue=data
            self.note(data)
        elif k=='saved':self.saved=data
        elif k=='end':self.finish(data)
    def finish(self,name):
        self.active=''
        self.transfer.clear()
        if self.issue:
            self.prog.setRange(0,100)
            self.prog.setValue(0)
            self.task.setText(self.issue)
            self.task.setToolTip(self.issue)
        else:
            self.prog.setRange(0,100)
            self.prog.setValue(100)
            self.note(name+'完成')
        if name=='自检':
            self.state=self.results.copy()
            good=sum(self.state.values())
            self.envhead.setText(f'启动自检    {good} / 7 项就绪')
            self.mode()
            if not self.issue:
                self.task.setText('自检通过，可以开始提取' if good==7 else '请查看需检查的项目，已就绪的功能可继续使用。')
            if good==7 and self.pages.currentIndex()==1:self.goto(0)
            self.starting=False
            if good==7:self.prog.setValue(0)
        elif name=='提取':
            if self.issue and self.fresh and self.model.rows:
                self.task.setText('本次未获取新数据，列表保留上一次结果。'+self.issue)
            if self.issue and not self.fresh:
                for i,r in enumerate(self.model.rows):
                    if r.transcript_status in ('下载中','等待转写','GPU 转写中','CPU 转写中'):
                        r.transcript_status='已中断'
                        self.model.changed(i)
            self.empty.setText('还没有提取结果')
        elif name=='修复' and not self.issue:
            self.inspect()
            return
        elif name=='导出' and not self.issue:
            self.task.setText('Excel 已保存到 '+str(self.saved))
            if QMessageBox.question(self,'已导出 Excel','文件已保存，是否立即打开？')==QMessageBox.Yes:
                QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.saved)))
        self.set_ready()
        if self.issue and self.issue!='已停止':self.warn(self.issue)
    def start(self,again=False):
        if self.active or self.starting:return
        again=bool(again)
        local=self.lastcfg['local'] if again else self.sources.checkedId()==1
        target=self.lastcfg['target'] if again else (self.localpath.text() if local else self.target.text()).strip().strip('"')
        if not target:return self.warn('请先选择本地音视频。' if local else '请先输入抖音主页、分享链接或抖音号。')
        if local and not Path(target).exists():return self.warn('找不到所选文件或目录。')
        voice=again or local or self.asr.isChecked()
        if not local and not again and not self.state.get('douk'):
            self.goto(1)
            return self.warn('请先在偏好设置中指定正确的 DouK 5.8 程序。')
        if voice and (not all(self.state.get(k) for k in ('speech','model','ff')) or self.cfg['device']=='cuda' and not self.state.get('gpu')):
            self.goto(1)
            return self.warn('语音组件未就绪，请检查环境。也可取消「提取口播」先采集标题和点赞。')
        if voice and not local:
            if not self.dest.text() and not self.choose_folder():return
            if not Path(self.dest.text()).is_dir():return self.warn('下载目录不存在，请重新选择。')
        self.persist()
        cfg=self.cfg | {'local':local,'target':target,'asr':voice,'limit':[0,1,3,10,30][self.limit.currentIndex()],
                         'from':self.startday,'to':self.endday}
        self.pendingcfg=cfg
        self.fresh=not again
        existing=copy.deepcopy(self.model.rows) if again else None
        if not self.model.rows:self.empty.setText('正在获取视频…')
        self.run('提取',lambda emit,stop:extract(cfg,emit,stop,existing))
    def save_excel(self):
        if not self.model.rows:return
        author=re.sub(r'[<>:"/\\|?*]','',self.model.rows[0].nickname)[:36] or '视频'
        output=Path(self.dest.text()) if self.dest.text() else rt.HOME
        p=QFileDialog.getSaveFileName(self,'导出全部提取结果',str(output/(author+time.strftime('_文案与点赞_%Y%m%d_%H%M.xlsx'))),'Excel 工作簿 (*.xlsx)')[0]
        if not p:return
        dest=Path(p)
        if dest.suffix.lower()!='.xlsx':dest=Path(p+'.xlsx')
        rows=copy.deepcopy(self.model.rows)
        if self.active:
            try:
                open_report(rows,dest)
                self.note('已导出当前进度的 Excel 表格')
            except Exception:self.warn('保存失败，请确认目标文件可写。')
        else:
            def write(emit,stop):
                open_report(rows,dest)
                emit('saved',dest)
            self.run('导出',write)
    def details(self,index):
        r=self.model.rows[self.proxy.mapToSource(index).row()]
        dialog=QDialog(self)
        dialog.resize(710,565)
        dialog.setWindowTitle('视频详情')
        l=QVBoxLayout(dialog)
        l.setContentsMargins(22,20,22,20)
        title=label(r.title[:125] or '无标题','section')
        title.setWordWrap(True)
        title.setTextInteractionFlags(Qt.TextSelectableByMouse)
        m='    ·    '.join(str(x) for x in (r.nickname,r.create_time,r.duration,f'{r.digg_count:,} 赞' if r.digg_count is not None else '',r.transcript_status) if x)
        desc=QPlainTextEdit(r.desc or '无发布文案')
        desc.setReadOnly(True)
        desc.setMaximumHeight(95)
        txt=QPlainTextEdit(r.transcript or '暂无口播文案')
        txt.setReadOnly(True)
        copybtn=btn(' 复制口播','copy','primary')
        copybtn.setEnabled(bool(r.transcript))
        copybtn.clicked.connect(lambda:(QApplication.clipboard().setText(r.transcript),copybtn.setText('已复制')))
        link=btn(' 打开作品','open')
        link.clicked.connect(lambda:QDesktopServices.openUrl(QUrl(r.share_url)) if r.share_url.startswith('https://www.douyin.com/') else pathbutton(Path(r.local_file).parent))
        row,u=box()
        fill(u,link,None,copybtn)
        fill(l,title,label(m,'muted'),8,label('发布文案','bold'),desc,6,label('口播文案','bold'),(txt,1),row)
        dialog.exec()
    def closeEvent(self,event):
        if self.active:
            if self.active=='导出':
                event.ignore()
                return
            if self.active!='自检' and QMessageBox.question(self,'退出','任务还在运行，停止并退出？已完成的转写会保留在缓存中。')!=QMessageBox.Yes:
                event.ignore()
                return
            self.token.set()
            self.thread.join(2)
            if self.thread.is_alive():
                event.ignore()
                QTimer.singleShot(800,self.close)
                return
        event.accept()

def main():
    app=QApplication(sys.argv)
    rt.DATA.mkdir(exist_ok=True)
    lock=QLockFile(str(rt.DATA/'app.lock'))
    if not lock.tryLock(50):
        QMessageBox.information(None,'DouK 声稿','软件已在运行，请从任务栏打开。')
        return
    window=Main()
    window.show()
    window.raise_()
    app.exec()
    lock.unlock()
if __name__=='__main__':main()

