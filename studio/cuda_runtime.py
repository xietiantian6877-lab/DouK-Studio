"""Detect the CUDA driver API and match cuBLAS to the DLL actually loaded by CTranslate2."""
import ctypes, re, zipfile, shutil, time, os
from pathlib import Path
from urllib.parse import urljoin, urlparse, unquote
from runtime import UserError, Stopped, WHEELS, worker, validate

def driver():
    try:
        dll=ctypes.WinDLL('nvcuda.dll')
        if dll.cuInit(0)!=0:return None
        dev,ver,mem=ctypes.c_int(),ctypes.c_int(),ctypes.c_size_t()
        buf=ctypes.create_string_buffer(128)
        if any((dll.cuDeviceGet(ctypes.byref(dev),0),dll.cuDriverGetVersion(ctypes.byref(ver)),
                dll.cuDeviceGetName(buf,len(buf),dev),dll.cuDeviceTotalMem_v2(ctypes.byref(mem),dev))):
            return None
        return dict(name=buf.value.decode(errors='replace'),memory=mem.value/2**30,major=ver.value//1000,minor=ver.value%1000//10)
    except (AttributeError,OSError):return None

def select_major(required,card):
    if not card or required not in (11,12,13) or card['major']<required:return None
    return {11:'nvidia-cublas-cu11',12:'nvidia-cublas-cu12',13:'nvidia-cublas'}[required]

def candidates(html,base,major,card):
    choices=[]
    for link in re.findall(r'href=["\x27]([^"\x27]+)["\x27]',html,re.I):
        target=urljoin(base,link)
        u=urlparse(target)
        if u.scheme!='https' or u.hostname not in {'pypi.tuna.tsinghua.edu.cn','files.pythonhosted.org','pypi.org','pypi.mirrors.ustc.edu.cn'}:continue
        name=unquote(u.path.split('/')[-1])
        match=re.fullmatch(r'nvidia_cublas(?:_cu\d+)?-([0-9.]+)-py3-none-win_amd64\.whl',name)
        if not match or not re.fullmatch(r'sha256=[a-f0-9]{64}',u.fragment):continue
        version=tuple(map(int,match[1].split('.')))
        if version[0]!=major or version[:2]>(card['major'],card['minor']):continue
        choices.append((version,target.split('#')[0],u.fragment.split('=')[1]))
    return sorted(choices,reverse=True)

def install(stop,emit):
    import requests
    card=driver()
    major=list(worker('recognize',dict(library=True),stop))[0]['major']
    name=select_major(major,card)
    if not name:raise UserError('当前引擎与驱动未找到兼容版本。请更新显卡驱动或选择 CPU。')
    out=WHEELS/'cuda-bin'
    out.mkdir(exist_ok=True,parents=True)
    part=WHEELS/'cublas.whl.part'
    with requests.Session() as session:
        session.trust_env=False
        for source,host in [('清华镜像','pypi.tuna.tsinghua.edu.cn'),('PyPI','pypi.org')]:
            if stop.is_set():raise Stopped()
            url=f'https://{host}/simple/{name}/'
            emit('note',f'自动匹配 CUDA {major}，正在查询{source}的 Windows x64 包')
            try:
                resp=session.get(url,timeout=(6,16))
                resp.raise_for_status()
                matches=candidates(resp.text,url,major,card)
                if not matches:continue
                version,link,sha=matches[0]
                title='cuBLAS '+'.'.join(map(str,version))
                emit('progress',(0,0,f'{source}   ·   正在下载 {title}'))
                with session.get(link,stream=True,timeout=(8,32)) as r:
                    r.raise_for_status()
                    size=int(r.headers.get('Content-Length',0))
                    start=last=time.monotonic()
                    with part.open('wb') as f:
                        for chunk in r.iter_content(512*1024):
                            if stop.is_set():raise Stopped()
                            f.write(chunk)
                            now=time.monotonic()
                            if now-last>.18 or f.tell()==size:
                                emit('bytes',(title,f.tell(),size,f.tell()/max(now-start,.01)))
                                last=now
                if not validate(part,(size or part.stat().st_size,sha),stop):continue
                emit('progress',(0,0,'校验通过，正在部署到软件目录'))
                with zipfile.ZipFile(part) as z:
                    names={Path(k).name.lower():k for k in z.namelist() if k.lower().endswith('.dll')}
                    for base in ('cublaslt','cublas'):
                        dll=f'{base}64_{major}.dll'
                        if dll not in names:raise UserError('下载包不包含 '+dll)
                        tmp=out/(dll+'.tmp')
                        with z.open(names[dll]) as src,tmp.open('wb') as dst:
                            shutil.copyfileobj(src,dst,1024*1024)
                        os.replace(tmp,out/Path(names[dll]).name)
                emit('note',title+' 已安装，正在验证 GPU。')
                return
            except requests.RequestException:continue
            finally:part.unlink(missing_ok=True)
    raise UserError('未能下载与此显卡驱动及识别引擎匹配的 CUDA 组件。可重试或先使用 CPU。')

