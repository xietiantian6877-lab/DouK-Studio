"""Normalized rows used by the native table, workers and spreadsheet."""
import hashlib
import re
from pathlib import Path
from datetime import datetime, timezone, timedelta
from dataclasses import dataclass, field, asdict

CN=timezone(timedelta(hours=8))

@dataclass
class VideoItem:
    aweme_id:str=""
    nickname:str=""
    create_time:str=""
    title:str=""
    desc:str=""
    digg_count:int|None=None
    comment_count:int|None=None
    collect_count:int|None=None
    share_count:int|None=None
    duration:str=""
    work_type:str="视频"
    share_url:str=""
    transcript:str=""
    transcript_status:str="待转写"
    local_file:str=""
    downloads:list=field(default_factory=list)
    key:str=""
    def public(self):
        row=asdict(self)
        row.pop('downloads')
        return row

def parse_douyin_item(raw):
    vid=str(raw['aweme_id'])
    if not re.fullmatch(r'\d{8,23}',vid): raise ValueError('作品 ID 格式错误')
    desc=str(raw.get('desc') or '').strip()
    title=str(raw.get('title') or '').strip() or desc.split('\n')[0]
    d=round(float(raw.get('duration') or 0)/1000)
    h,s=divmod(d,3600)
    m,s=divmod(s,60)
    date=datetime.fromtimestamp(raw['create_time'],CN).strftime('%Y-%m-%d %H:%M:%S') if raw.get('create_time') else ''
    fields={}
    for k in ('digg_count','comment_count','collect_count','share_count'):
        v=(raw.get('statistics') or {}).get(k)
        fields[k]=int(v) if str(v).isdigit() else None
    return VideoItem(vid,raw.get('nickname') or '',date,title,desc,**fields,
        share_url=f'https://www.douyin.com/video/{vid}',key='dy:'+vid,
        duration=((f'{h:02}:' if h else '')+f'{m:02}:{s:02}' if d else ''),
        downloads=raw.get('downloads') or [])

EXTS={'.mp4','.mov','.mkv','.mp3','.m4a','.wav','.flv','.webm','.aac','.avi','.ts'}
def file_key(p,stat):
    return 'file:'+hashlib.sha256(f'{str(p.resolve()).casefold()}|{stat.st_size}|{stat.st_mtime_ns}'.encode()).hexdigest()

def parse_filename(p):
    m=re.match(r'^(\d{4}-\d\d-\d\d )(\d\d[.-]\d\d[.-]\d\d)-视频-([^-]+)-(.+)$',p.stem)
    if m:
        return m[1]+re.sub(r'[.-]',':',m[2]),m[3],m[4]
    return '','',p.stem

def paths(root):
    return [root] if root.is_file() else root.rglob('*')

def scan_local(root,stop):
    rows=[]
    empty=0
    root=Path(root)
    for p in paths(root):
        if stop.is_set(): break
        if p.suffix.lower() not in EXTS or not p.is_file():continue
        try: st=p.stat()
        except OSError:continue
        if not st.st_size:
            empty+=1
            continue
        date,author,title=parse_filename(p)
        rows.append(VideoItem(nickname=author,create_time=date,title=title,work_type='本地音视频',
            local_file=str(p),share_url=str(p),key=file_key(p,st)))
    return sorted(rows,key=lambda r:r.create_time,reverse=True),empty

def match_local(rows,volume,stop):
    """Only reuse a unique nonempty download with matching date, author and title prefix."""
    by_date={}
    for row in rows:
        if row.create_time:
            k=(row.create_time,row.nickname)
            by_date[k]=None if k in by_date else row
    found={}
    if not volume.is_dir():return 0
    for path in volume.rglob('*.mp4'):
        if stop.is_set(): return 0
        date,author,title=parse_filename(path)
        r=by_date.get((date,author))
        if r is None: continue
        try:
            if not path.stat().st_size:continue
        except OSError:continue
        if any(s.strip().startswith(title[:10]) for s in (r.desc,r.title)):
            found[r.key]=None if r.key in found else str(path)
    for r in rows:
        r.local_file=found.get(r.key) or ''
    return sum(bool(r.local_file) for r in rows)

