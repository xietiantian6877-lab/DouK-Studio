"""ASR process, runs in the interpreter that owns CTranslate2 (separate from Qt)."""
import os,sys,json,threading,sqlite3,shutil,tempfile,time,contextlib,subprocess,re
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor,wait,FIRST_COMPLETED
from urllib.parse import urlparse
from contextlib import closing

ROOT=Path(__file__).resolve().parent
DATA=ROOT.parent/'workspace'
LOCK=threading.Lock()
OUT=sys.stdout
RUNTIME=Path(os.environ.get('DOUK_ASR_DIR') or ROOT.parent)/'speech_lib'
sys.path.insert(0,str(RUNTIME))
os.environ.setdefault("HF_HUB_OFFLINE","1")
os.environ.setdefault("HF_HUB_DISABLE_TELEMETRY","1")

def send(**kw):
    with LOCK:print(json.dumps(kw,ensure_ascii=False),file=OUT,flush=True)

def cuda_bins():
    handles=[]
    for p in [*RUNTIME.glob('nvidia/*/bin'),*RUNTIME.glob('nvidia/*/lib'),RUNTIME/'cuda-bin']:
        if not p.is_dir():continue
        os.environ['PATH']=str(p)+os.pathsep+os.environ['PATH']
        if os.name=='nt':handles.append(os.add_dll_directory(str(p)))
    return handles

def required_cuda():
    """Read CTranslate2's actual dynamic cuBLAS library name without importing torch."""
    import importlib.util
    spec=importlib.util.find_spec('ctranslate2')
    if not spec:return 0
    lib=Path(spec.origin).parent/'ctranslate2.dll'
    if not lib.exists():return 0
    hits=set(re.findall(rb'cublas64_(\d+)\.dll',lib.read_bytes(),re.I))
    return int(next(iter(hits))) if len(hits)==1 else 0

def load(cfg, test=False):
    import ctranslate2
    from faster_whisper import WhisperModel
    device=cfg.get('device','auto')
    if device=='auto':
        device='cuda' if ctranslate2.get_cuda_device_count() else 'cpu'
    workers=cfg['workers'] if device=='cuda' else 1
    def create(device,n):
        model=WhisperModel(cfg['model'],device=device,num_workers=n,cpu_threads=4,
                         compute_type='float16' if device=='cuda' else 'int8',local_files_only=True)
        import numpy as np
        list(model.transcribe(np.zeros(16000,dtype='float32'),language='zh',beam_size=1)[0])
        return model
    try:
        model=create(device,workers)
    except Exception:
        if cfg.get('device')!='auto' or device!='cuda' or test: raise
        send(note='GPU 初始化失败，自动切换到 CPU 单路。可在运行环境中检查加速组件。')
        device,workers='cpu',1
        model=create(device,workers)
    return model,device,workers

def allowed(url):
    host=(urlparse(url).hostname or '').lower()
    return urlparse(url).scheme in ('http','https') and any(host==d or host.endswith('.'+d)
        for d in ['douyinvod.com','douyin.com','douyincdn.com','bytecdn.cn','byteimg.com',
                  'byteoversea.com','bytedance.com','douyinpic.com','zjcdn.com','amemv.com',
                  'ixigua.com','snssdk.com','pstatp.com','toutiaovod.com','bytedvod.com'])

def decode(path):
    """Pass PCM samples instead of a filename. PyAV versions differ on metadata_errors."""
    import numpy as np
    exe=shutil.which('ffmpeg')
    if not exe:
        import imageio_ffmpeg
        exe=imageio_ffmpeg.get_ffmpeg_exe()
    cmd=[exe,'-nostdin','-loglevel','error','-threads','1','-i',str(path),'-vn','-map','0:a:0',
         '-ac','1','-ar','16000','-f','s16le','pipe:1']
    p=subprocess.run(cmd,capture_output=True,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0),timeout=600)
    if p.returncode or not p.stdout:raise ValueError('无法解码音轨')
    return np.frombuffer(p.stdout,np.int16).astype(np.float32)/32768.0

def download(urls,path,idx,proxy):
    import requests
    from urllib.parse import urljoin
    from urllib3.util.retry import Retry
    session=requests.Session()
    session.trust_env=False
    if proxy:session.proxies.update(http=proxy,https=proxy)
    session.headers.update({'User-Agent':'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/146.0.0.0 Safari/537.36','Referer':'https://www.douyin.com/'})
    with session:
        for u in urls:
            try:
                for redirect in range(5):
                    if not allowed(u):break
                    with session.get(u,stream=True,allow_redirects=False,timeout=(6,22)) as r:
                        if r.is_redirect:
                            u=urljoin(u,r.headers['Location'])
                            continue
                        r.raise_for_status()
                        if r.headers.get('Content-Type','').startswith(('text/','application/json')):break
                        total=int(r.headers.get('Content-Length') or 0)
                        received=0
                        start=last=time.monotonic()
                        with path.open('wb') as f:
                            for chunk in r.iter_content(256*1024):
                                received+=len(chunk)
                                f.write(chunk)
                                now=time.monotonic()
                                if now-last>=0.55:
                                    send(transfer=idx,done=received,size=total,speed=received/(now-start))
                                    last=now
                        if received and (not total or received==total):return path
                        break
            except (requests.RequestException,ValueError):
                continue
    raise ValueError('下载失败')

def transcribe(cfg):
    DATA.mkdir(exist_ok=True)
    jobs=cfg['jobs']
    with closing(sqlite3.connect(DATA/'speech.db',timeout=20)) as db:
        db.execute("CREATE TABLE IF NOT EXISTS speech(key TEXT PRIMARY KEY, body TEXT NOT NULL)")
        todo=[]
        for j in jobs:
            cached=db.execute('SELECT body FROM speech WHERE key=?',(j['key'],)).fetchone() if cfg.get('cache',True) else None
            if cached and cached[0]:
                send(index=j['i'],status="已完成",text=cached[0],cached=True)
            else:todo.append(j)
        if not todo:return
        send(note='正在加载本地 Whisper 模型并试运行…')
        cfg['workers']=min(cfg['workers'],len(todo))
        model,device,n=load(cfg)
        label='GPU' if device=='cuda' else 'CPU'
        send(note=f'{label} 已启动  ·  {n} 路并行  ·  {len(todo)} 条待识别',device=label)
        slot=threading.Semaphore(n)
        dl=threading.Semaphore(cfg['dl'])
        tmp=Path(cfg['temp'])
        def recognize(path,i):
            with slot:
                send(index=i,status=label+' 转写中')
                audio=decode(path)
                segments,info=model.transcribe(audio,language='zh',beam_size=3,
                       vad_filter=True,vad_parameters={'min_silence_duration_ms':600},
                       condition_on_previous_text=False,initial_prompt='以下是简体中文普通话的口播文案，包含正确的标点符号。')
                return ''.join(seg.text.strip() for seg in segments).strip()
        def job(j):
            i=j['i']
            kept=None
            if j['urls'] and cfg.get('keep'):
                name=re.sub(r'[<>:"/\\|?*\x00-\x1f]', '_', j['title'])[:50].strip('. ')
                kept=Path(cfg['folder'])/(j['key'].split(':')[-1]+'_'+name+'.mp4')
                if kept.is_file() and kept.stat().st_size:j['path']=str(kept)
            if j['path']:
                try:
                    text=recognize(Path(j['path']),i)
                    return text,'已完成' if text else '未检测到语音'
                except Exception:
                    if not j['urls']:return '','解码或转写失败'
            if not j['urls']:return '','无视频地址'
            path=tmp/f'{i}.mp4'
            try:
                with dl:
                    send(index=i,status='下载中')
                    download(j['urls'],path,i,cfg['proxy'])
                if kept:
                    try:
                        path.rename(kept)
                        path_to_read=kept
                    except FileExistsError:
                        path_to_read=path
                else:path_to_read=path
                send(index=i,status='等待转写')
                text=recognize(path_to_read,i)
                return text,'已完成' if text else '未检测到语音'
            except ValueError as ex:
                return '',('下载失败' if str(ex)=='下载失败' else '解码失败')
            except OSError:return '','文件读写失败'
            except Exception:return '','转写失败'
            finally:
                with contextlib.suppress(OSError):path.unlink(missing_ok=True)
        # Bound work in flight. No producer can block indefinitely on a missing consumer.
        pool_size=n+cfg['dl']
        with ThreadPoolExecutor(max_workers=pool_size) as pool:
            todo=iter(todo)
            pending={}
            while True:
                while len(pending)<pool_size:
                    j=next(todo,None)
                    if not j:break
                    pending[pool.submit(job,j)]=j
                if not pending:break
                finished,_=wait(pending,return_when=FIRST_COMPLETED)
                for f in finished:
                    j=pending.pop(f)
                    text,status=f.result()
                    if text:
                        db.execute("INSERT OR REPLACE INTO speech VALUES(?,?)",(j['key'],text))
                        db.commit()
                    send(index=j['i'],status=status,text=text)

if __name__=='__main__':
    sys.stdout=sys.stderr
    cfg=json.loads(sys.stdin.readline())
    dlls=cuda_bins()
    try:
        if cfg.get('library'):
            send(major=required_cuda())
        elif cfg.get('probe'):
            import ctranslate2, faster_whisper, av,requests
            send(ready=True,version=faster_whisper.__version__,gpu=ctranslate2.get_cuda_device_count(),av=av.__version__,major=required_cuda())
        elif cfg.get('test'):
            _,device,n=load(cfg,True)
            send(tested=device)
        else:transcribe(cfg)
    except Exception as e:
        kind=type(e).__name__
        hint='显存不足，请切换为 1 路或 CPU。' if 'out of memory' in str(e).lower() else '请检查运行环境、模型文件和显卡驱动。'
        send(error=f'语音组件异常（{kind}）。{hint}')

