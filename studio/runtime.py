"""Windows preflight, bootstrap paths, subprocess transport, repair."""
import os,sys,json,re,time,threading,subprocess,queue,hashlib,shutil,ctypes,base64
from pathlib import Path
from ctypes import wintypes as w
from contextlib import suppress
ROOT=Path(__file__).resolve().parent
HOME=ROOT.parent
os.environ['PATH']=str(HOME/'runtime/ffmpeg')+os.pathsep+os.environ.get('PATH','')
DATA=HOME/'workspace'
MODEL=HOME/'models'/'large-v3-turbo'
REV='0a363e9161cbc7ed1431c9597a8ceaf0c4f78fcf'
REPO='mobiuslabsgmbh/faster-whisper-large-v3-turbo'
WHEELS=HOME/'speech_lib'
MANIFEST={
'config.json':(2263,'b0253ea6c0d3bea6b1e19e91a02acfd3b53f4467362efcb5a3e6b16c9b3a9b7e'),
'model.bin':(1617884929,'e76620f83d5f5b69efd3d87e3dc180c1bd21df9fbebacfd4335e5e1efcc018da'),
'preprocessor_config.json':(340,'7ccc62c6f2765af1f3b46c00c9b5894426835a05021c8b9c01eecb6dfb542711'),
'tokenizer.json':(2710337,'297b13372ac43916285644fb9687add3cc62ee2a1adb60da3dc25cc94c1871fd'),
'vocabulary.json':(1068114,'c69260f2ab26d659b7c398f9a2b2b48ed0df16c3b47d7326782fd9cba71690c1')}
FLAGS=getattr(subprocess,'CREATE_NO_WINDOW',0)
def jsonfile(p):
    try:return json.loads(p.read_text('utf-8-sig'))
    except (ValueError,OSError):return {}
def save(p,data):
    p.parent.mkdir(parents=True,exist_ok=True)
    tmp=p.with_suffix('.new')
    tmp.write_text(json.dumps(data,ensure_ascii=False,indent=2),'utf-8')
    os.replace(tmp,p)
def settings():
    legacy=jsonfile(HOME/'extractor_config.json')
    external=Path(r'D:\DouK-Downloader_V5.8_Windows_X64\DouK-Downloader.exe')
    default=external if (external.is_file() and (external.parent/'Volume/settings.json').is_file()) else HOME/'DouK/DouK-Downloader.exe'
    return dict(exe=legacy.get('douk_exe') or str(default),
        device='auto',workers=2,dl=3,folder='',keep=False,cache=True,reuse=True,
        asr=True,source='DouK',secret='',proxy='') | jsonfile(DATA/'settings.json')
class Blob(ctypes.Structure):
    _fields_=[('length',w.DWORD),('data',ctypes.c_void_p)]
def protect(value,encode=True):
    if not value:return ''
    b=value.encode() if encode else base64.b64decode(value)
    buf=ctypes.create_string_buffer(b)
    orig=Blob(len(b),ctypes.addressof(buf))
    dest=Blob()
    func=ctypes.windll.crypt32.CryptProtectData if encode else ctypes.windll.crypt32.CryptUnprotectData
    if not func(ctypes.byref(orig),None,None,None,None,1,ctypes.byref(dest)):raise OSError('DPAPI')
    try:
        result=ctypes.string_at(dest.data,dest.length)
        return base64.b64encode(result).decode() if encode else result.decode()
    finally:ctypes.windll.kernel32.LocalFree(ctypes.c_void_p(dest.data))
def login(cfg):
    if cfg['source']=='DouK':
        ck=jsonfile(Path(cfg['exe']).parent/'Volume'/'settings.json').get('cookie','')
        if isinstance(ck,dict):ck='; '.join(f'{k}={v}' for k,v in ck.items())
    else:
        try:ck=protect(cfg['secret'],False)
        except Exception:return ''
    if not isinstance(ck,str):return ''
    return ck.strip().removeprefix('Cookie:').strip().replace('\n','').replace('\r','')
def python(v):
    private=HOME/'runtime'/v.replace('.','')/'python.exe'
    if private.is_file():return [str(private)]
    for base in (Path(os.getenv('LOCALAPPDATA',''))/'Programs'/'Python',Path('C:/'),Path(os.environ.get('ProgramFiles','C:/Program Files'))):
        path=base/('Python'+v.replace('.',''))/'python.exe'
        if path.exists():return [str(path)]
    return ['py','-'+v]
def child_env():
    e={k:v for k,v in os.environ.items() if k.lower() not in ('http_proxy','https_proxy','all_proxy','pythonhome','pythonpath')}
    e.update(PYTHONUTF8='1',PYTHONDONTWRITEBYTECODE='1',DOUK_ASR_DIR=str(HOME))
    return e
class UserError(Exception):pass
class Stopped(Exception):pass
def lines(cmd,stop,payload=None,env=None,idle=150):
    # A dedicated pipe reader allows the UI to cancel even a silent network request.
    q=queue.SimpleQueue()
    pipe=subprocess.Popen(cmd,stdin=subprocess.PIPE,stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL if payload is not None else subprocess.STDOUT,
        creationflags=FLAGS,env=env or child_env(),cwd=ROOT)
    def io():
        try:
            if payload is not None:
                pipe.stdin.write((json.dumps(payload,ensure_ascii=False)+'\n').encode())
            pipe.stdin.close()
            for line in pipe.stdout:q.put(line.decode('utf8','replace').strip())
        except OSError:pass
        finally:q.put(None)
    reader=threading.Thread(target=io,daemon=True)
    reader.start()
    last=time.monotonic()
    try:
        while True:
            if stop.is_set():raise Stopped()
            try:s=q.get(timeout=.15)
            except queue.Empty:
                if time.monotonic()-last>idle:raise UserError('组件长时间未响应，请检查网络或运行环境后重试。')
                continue
            if s is None:break
            last=time.monotonic()
            if s:yield s
        if pipe.wait(timeout=8)!=0:raise UserError('子进程异常退出，请在运行环境中查看检查结果。')
    finally:
        if pipe.poll() is None:pipe.kill()
        pipe.wait()
        reader.join(1)
        pipe.stdout.close()
def worker(name,cfg,stop):
    version='3.12' if name=='collect58' else '3.14'
    seen=False
    for line in lines(python(version)+['-B','-X','utf8','-u',str(ROOT/(name+'.py'))],stop,cfg,
                      idle=90 if name=='collect58' or cfg.get('probe') or cfg.get('test') else 1200):
        try:item=json.loads(line)
        except ValueError:continue
        if not isinstance(item,dict):continue
        seen=True
        if item.get('error'):raise UserError(item['error'])
        yield item
    if not seen:raise UserError('未收到运行结果，请重新检测环境。')

def validate(p,expected,stop,progress=None):
    size,digest=expected
    if not p.is_file() or p.stat().st_size!=size:return False
    h=hashlib.sha256()
    with p.open('rb') as fin:
        while data:=fin.read(4*1024*1024):
            if stop.is_set():raise Stopped()
            h.update(data)
            if progress:progress(fin.tell()/size)
    return h.hexdigest()==digest

def check(cfg,emit,stop):
    state={}
    def status(k,title,ok,detail):
        state[k]=ok
        emit('check',(k,title,ok,detail))
    def progress(x,txt):emit('progress',(x,100,txt))
    def verify_python(v):
        try:
            ret=subprocess.run(python(v)+['-c','import sys;print("%d.%d" % sys.version_info[:2])'],timeout=6,
                               capture_output=True,creationflags=FLAGS)
            return ret.stdout.strip()==v.encode()
        except (OSError,subprocess.SubprocessError):return False
    progress(3,'正在核对程序文件')
    import importlib.util
    missing=[k for k in ('PySide6','requests','openpyxl') if not importlib.util.find_spec(k)]
    status('ui','桌面与 Excel',not missing,'缺少 '+', '.join(missing) if missing else f'Python {sys.version.split()[0]}   ·   Qt 6   ·   openpyxl')
    exe=Path(cfg['exe'])
    absent=[str(p) for p in (exe,exe.parent/'lib'/'library.zip',exe.parent/'lib'/'curl_cffi'/'_wrapper.pyd',
                 ROOT/'upstream'/'src'/'interface'/'account.py') if not p.is_file()]
    if not verify_python('3.12'):absent.insert(0,'Python 3.12 x64 (python.exe)')
    progress(12,'正在加载 DouK 采集模块')
    try:
        if absent:raise UserError('找不到 '+ '、'.join(absent))
        list(worker('collect58',dict(exe=str(exe),probe=True),stop))
        status('douk','抖音采集',True,'DouK 5.8   ·   Python 3.12   ·   本机直连')
    except (UserError,OSError) as e:
        status('douk','抖音采集',False,str(e) if absent else '检查 Python 3.12、DouK 目录与 lib 依赖库')
    ck=login(cfg)
    ok=bool(re.search(r'(?:^|;\s*)sessionid(?:_ss)?=[^;]+',ck))
    status('login','抖音登录',ok,('已读取 '+cfg['source']+' 登录配置，采集时验证有效性') if ok else '未检测到登录凭据，请在设置中更新 Cookie')
    progress(25,'正在检查 FFmpeg 与语音依赖')
    ff=shutil.which('ffmpeg') or next((str(f) for f in WHEELS.glob('imageio_ffmpeg/binaries/ffmpeg*.exe')),None)
    if ff:
        try:subprocess.run([ff,'-version'],capture_output=True,timeout=8,check=True,creationflags=FLAGS)
        except Exception:ff=None
    status('ff','音轨解码',bool(ff),'FFmpeg   ·   '+ff if ff else '缺少可用的 ffmpeg.exe')
    speech_py=verify_python('3.14')
    try:
        if not speech_py:raise UserError('缺少 Python 3.14 x64')
        result=list(worker('recognize',dict(probe=True),stop))[0]
        status('speech','语音识别',True,'Faster-Whisper '+result['version']+'   ·   Python 3.14')
    except (UserError,OSError):
        detail='缺少 Python 3.14 x64 (python.exe)'
        if speech_py:
            script="import sys,importlib.util;sys.path.insert(0,sys.argv[1]);print(', '.join(x for x in ['faster_whisper','ctranslate2','requests','av','numpy','onnxruntime'] if not importlib.util.find_spec(x)))"
            modules=subprocess.run(python('3.14')+['-c',script,str(WHEELS)],capture_output=True,creationflags=FLAGS,timeout=10).stdout.decode().strip()
            detail=('未找到 '+modules) if modules else '语音组件加载异常，请尝试修复依赖'
        status('speech','语音识别',False,detail)
    bad=[]
    for i,(name,pair) in enumerate(MANIFEST.items()):
        progress(35+i*2,'正在校验 '+name)
        try:
            if not validate(MODEL/name,pair,stop): bad.append(name)
        except OSError:bad.append(name)
    status('model','识别模型',not bad,'缺失或损坏   '+ '、'.join(bad)+'   ·   '+str(MODEL) if bad else 'large-v3-turbo   ·   5 个文件校验通过   ·   '+str(MODEL))
    progress(75,'正在试运行 GPU 推理')
    from cuda_runtime import driver,select_major
    card=driver()
    if card and state['model'] and state['speech']:
        major=result.get('major',0)
        spec=f"{card['name']}, {card['memory']:.0f} GB   ·   驱动支持 CUDA {card['major']}.{card['minor']}   ·   引擎 CUDA {major or '待确认'}"
        try:
            list(worker('recognize',dict(test=True,workers=1,device='cuda',model=str(MODEL)),stop))
            status('gpu','GPU 加速',True,spec+'   ·   推理通过')
        except (UserError,OSError):
            tip='可自动匹配并修复 cuBLAS' if select_major(major,card) else '请检查显卡驱动'
            status('gpu','GPU 加速',False,spec+'   ·   推理未通过，'+tip)
    else:status('gpu','GPU 加速',False,'缺少语音组件，暂未试运行' if card else '未检测到可用 NVIDIA 驱动，可切换 CPU')
    progress(100,'自检完成')
    return state

def obtain(name,stop,emit):
    import requests
    MODEL.mkdir(parents=True,exist_ok=True)
    dest=MODEL/name
    expected=MANIFEST[name]
    if validate(dest,expected,stop):return
    cache=Path.home()/'.cache/huggingface/hub'/('models--'+REPO.replace('/','--'))/'snapshots'/REV/name
    tmp=MODEL/(name+'.part')
    def transfer(parts):
        start=last=time.monotonic()
        with tmp.open('wb') as f:
            for chunk in parts:
                if stop.is_set():raise Stopped()
                f.write(chunk)
                now=time.monotonic()
                if now-last>.18 or f.tell()>=expected[0]:
                    emit('bytes',(name,f.tell(),expected[0],f.tell()/max(now-start,.01)))
                    last=now
        if not validate(tmp,expected,stop):raise UserError('模型校验失败   '+name)
        os.replace(tmp,dest)
    try:
        if validate(cache,expected,stop):
            with cache.open('rb') as f:transfer(iter(lambda:f.read(1024*1024),b''))
            return
        for host in ['hf-mirror.com','huggingface.co']:
            try:
                with requests.Session() as s:
                    s.trust_env=False
                    with s.get(f'https://{host}/{REPO}/resolve/{REV}/{name}',stream=True,timeout=(6,28)) as r:
                        r.raise_for_status()
                        transfer(r.iter_content(512*1024))
                        return
            except (requests.RequestException,UserError):continue
        raise UserError('无法下载并校验 '+name+'，请检查网络。')
    finally:tmp.unlink(missing_ok=True)

def repair(state,emit,stop):
    packages=[]
    if not state['speech']:packages+=['faster-whisper==1.2.1','requests']
    if not state['ff']:packages+=['imageio-ffmpeg']
    if packages:
        temp=DATA/'pip-temp'
        temp.mkdir(parents=True,exist_ok=True)
        env=child_env() | dict(TEMP=str(temp),TMP=str(temp),PIP_CONFIG_FILE=os.devnull)
        emit('progress',(0,0,'正在安装语音与解码组件'))
        cmd=python('3.14')+['-u','-m','pip','--isolated','install','--disable-pip-version-check',
            '--no-cache-dir','--progress-bar','raw','--target',str(WHEELS),'--upgrade',
            '-i','https://pypi.tuna.tsinghua.edu.cn/simple',*packages]
        start=time.monotonic()
        prev=0
        for s in lines(cmd,stop,env=env):
            m=re.search(r'Progress\s+(\d+)\s+of\s+(\d+)',s)
            if m:
                a,b=map(int,m.groups())
                if a<prev:start=time.monotonic()
                emit('bytes',('依赖下载',a,b,a/max(.01,time.monotonic()-start)))
                prev=a
            elif s.startswith(('Collecting ','Installing ','Downloading ')):
                emit('note',s.split('https://')[0].strip()[:90])
    if not state['model']:
        for name in MANIFEST:
            emit('progress',(0,0,'正在准备 '+name))
            obtain(name,stop,emit)
    from cuda_runtime import driver,install
    if driver() and not state.get("gpu"):
        try:
            list(worker('recognize',dict(test=True,workers=1,device='cuda',model=str(MODEL)),stop))
        except UserError: install(stop,emit)
    emit('note','修复完成，正在重新检测')

