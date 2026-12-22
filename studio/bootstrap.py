"""Small Windows startup path that can report UI dependency errors without importing Qt."""
import sys,importlib.util,ctypes,os,traceback,subprocess
from pathlib import Path
ROOT=Path(__file__).resolve().parent
HOME=ROOT.parent
sys.path.insert(0,str(HOME/'desktop_lib'))
def fatal(exc_type,exc,tb):
    frame=traceback.extract_tb(tb)[-1] if tb else None
    note=exc_type.__name__
    if frame:note+=f'   {Path(frame.filename).name}   行 {frame.lineno}'
    if isinstance(exc,ImportError) and exc.name:note+='   '+exc.name
    try:(HOME/'startup_error.log').write_text(note,'utf-8')
    except OSError:pass
    ctypes.windll.user32.MessageBoxW(None,'软件遇到错误\n'+note,'DouK 声稿',0x10)
sys.excepthook=fatal
def prepare():
    missing=[p for mod,p in [('PySide6','PySide6-Essentials'),('openpyxl','openpyxl'),('requests','requests')] if importlib.util.find_spec(mod) is None]
    if not missing:return
    import tkinter as tk
    from tkinter import ttk,messagebox
    import threading,queue,re
    app=tk.Tk()
    app.title('DouK 声稿  ·  启动自检')
    app.geometry('580x185')
    q=queue.SimpleQueue()
    title=tk.StringVar(value='缺少桌面组件    '+'、'.join(missing))
    ttk.Label(app,textvariable=title,font=('Microsoft YaHei UI',11)).pack(pady=17)
    bar=ttk.Progressbar(app,length=515)
    bar.pack()
    state=tk.StringVar(value='将安装到软件目录下的 desktop_lib 文件夹')
    ttk.Label(app,textvariable=state).pack(pady=10)
    proc=None
    def quit_now():
        if proc and proc.poll() is None:proc.kill()
        app.destroy()
        sys.exit(0)
    def download():
        nonlocal proc
        temp=HOME/'workspace'/'installer'
        temp.mkdir(exist_ok=True,parents=True)
        cmd=[sys.executable,'-u','-m','pip','--isolated','install','--disable-pip-version-check','--progress-bar','raw',
            '--no-cache-dir','--upgrade','--target',str(HOME/'desktop_lib'),'-i','https://pypi.tuna.tsinghua.edu.cn/simple',*missing]
        env=os.environ.copy()
        for k in list(env):
            if k.lower() in ('http_proxy','https_proxy','all_proxy'):env.pop(k)
        env.update(TMP=str(temp),TEMP=str(temp),PYTHONUTF8='1')
        proc=subprocess.Popen(cmd,stdout=-1,stderr=-2,env=env,creationflags=subprocess.CREATE_NO_WINDOW)
        def read():
            for line in proc.stdout:q.put(line.decode('utf8','replace'))
            q.put(proc.wait())
        threading.Thread(target=read,daemon=True).start()
        button.configure(text='取消',command=quit_now)
        title.set('正在准备桌面组件…')
        bar.configure(mode='indeterminate')
        bar.start()
        def step():
            while not q.empty():
                line=q.get()
                if isinstance(line,int):
                    if line:
                        messagebox.showerror('修复失败','请检查网络以及 Python 3.13 的 pip 是否可用。')
                        quit_now()
                    app.destroy()
                    return
                m=re.search(r'Progress\s+(\d+)\s+of\s+(\d+)',line)
                if m:
                    a,b=map(int,m.groups())
                    if b:
                        bar.stop()
                        bar.configure(mode='determinate',value=a/b*100)
                        state.set(f'{a/1048576:.1f} / {b/1048576:.1f} MB    {a/b:.1%}')
                elif line.startswith('Installing'):state.set('正在安装到软件目录…')
            app.after(120,step)
        step()
    button=ttk.Button(app,text='下载并修复',command=download)
    button.pack()
    app.protocol('WM_DELETE_WINDOW',quit_now)
    app.mainloop()
    importlib.invalidate_caches()
prepare()
from main import main
main()

