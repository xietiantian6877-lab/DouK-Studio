"""DouK V5.8 adapter. JSON lines on private stdio, no listening sockets."""
import asyncio
import json
import os
import re
import sys
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import urljoin, urlparse

ROOT = Path(__file__).resolve().parent
OUT = sys.stdout

def send(**event):
    print(json.dumps(event,ensure_ascii=False),file=OUT,flush=True)

class Problem(Exception):
    pass

class Quiet:
    def info(self,*args,**kwargs): pass
    warning = error = debug = info

def init(exe):
    lib = Path(exe).parent / "lib"
    if not lib.is_dir():
        raise Problem("找不到 DouK 5.8 的 lib 目录，请在设置中选择原版程序。")
    sys.path.insert(0, str(ROOT / "upstream"))
    sys.path.extend([str(lib),str(lib / "library.zip")])
    if os.name == "nt":
        for sub in (lib,lib/'curl_cffi.libs',lib.parent):
            if sub.is_dir():
                DLLS.append(os.add_dll_directory(str(sub)))
    from src.interface.account import Account
    from src.encrypt import DouYinParams
    from src.custom import DATA_HEADERS, IMPERSONATE, USERAGENT
    from src.tools import ColorfulConsole
    from curl_cffi.requests import AsyncSession
    return SimpleNamespace(headers=DATA_HEADERS.copy(),logger=Quiet(),
        douyin_params=DouYinParams(),console=ColorfulConsole(),timeout=18,max_retry=1,
        user_agent=USERAGENT,impersonate=IMPERSONATE,max_pages=99999)

DLLS = []
UID = r'MS4w[A-Za-z0-9_-]{16,160}'
def get_uid(text):
    m = re.search(r'(?:/user/|sec_uid=|sec_user_id=)('+UID+r')',text)
    if m: return m[1]
    return text if re.fullmatch(UID,text) else None

async def resolve(p, text, cookie):
    from src.interface.detail import Detail
    from src.interface.search import Search
    text = text.strip()
    if uid:=get_uid(text):
        return uid
    if re.fullmatch(r'@?[A-Za-z0-9_.-]{2,40}',text):
        handle=text.lstrip('@')
        search=Search(p,cookie=cookie,keyword=handle,channel=2,pages=1)
        matches=set()
        for item in await search.run(single_page=True):
            if not isinstance(item,dict): continue
            u=item.get('user_info') or item.get('user') or item
            if str(u.get('unique_id') or u.get('short_id') or '').casefold()==handle.casefold():
                if uid:=u.get('sec_uid'): matches.add(uid)
        if len(matches)==1:
            return matches.pop()
        raise Problem("没有找到唯一匹配的抖音号。请粘贴该作者的主页链接。")
    match=re.search(r'https?://[A-Za-z0-9.-]+\.douyin\.com/[a-zA-Z0-9?_/&=.%~-]+',text)
    if not match: raise Problem("请粘贴抖音主页、分享链接或准确的抖音号。")
    url=match[0].replace('http://','https://',1)
    for i in range(6):
        parsed=urlparse(url)
        if parsed.scheme!='https' or parsed.hostname not in {'v.douyin.com','www.douyin.com','www.iesdouyin.com','m.douyin.com','douyin.com'}: break
        if uid:=get_uid(url): return uid
        if video:=re.search(r'/(?:video|note|share/video)/(\d{10,22})',url):
            d=await Detail(p,cookie=cookie,detail_id=video[1]).run()
            if d and (uid:=d.get('author',{}).get('sec_uid')): return uid
            break
        reply=await p.client.get(url,allow_redirects=False)
        if not reply.headers.get("location"): break
        url=urljoin(url,reply.headers['location'])
    raise Problem("分享链接没有返回作者信息，请直接复制网页版抖音的作者主页链接。")

def media_urls(raw):
    video=raw.get('video') or {}
    urls=[]
    for addr in [video.get('play_addr'),*(r.get('play_addr') for r in (video.get('bit_rate') or []) if isinstance(r,dict)),video.get('download_addr')]:
        if not isinstance(addr,dict):continue
        for url in addr.get('url_list') or []:
            if isinstance(url,str) and url.startswith(('https://','http://')) and url not in urls:
                urls.append(url)
    return urls[:8]

def simple(raw):
    stats=raw.get('statistics') or {}
    author=raw.get('author') or {}
    return dict(aweme_id=str(raw.get('aweme_id') or ''),nickname=author.get('nickname'),
        create_time=raw.get('create_time'),title=raw.get('item_title') or raw.get('title'),
        desc=raw.get('desc'),duration=(raw.get('video') or {}).get('duration') or raw.get('duration'),
        downloads=media_urls(raw),statistics={k:stats.get(k) for k in
        ('digg_count','collect_count','comment_count','share_count')})

async def collect(cfg):
    p=init(cfg['exe'])
    if cfg.get('probe'):
        send(ready=True)
        return
    from src.interface.account import Account
    from src.interface.template import API
    from curl_cffi.requests import AsyncSession
    cookie=cfg.get("cookie","")
    pairs={k.strip().lower():v.strip() for x in cookie.split(';') if '=' in x for k,v in [x.split('=',1)]}
    API.params.update(uifid=pairs.get("uifid",""),msToken=pairs.get("mstoken",""))
    class Page(Account):
        def check_response(self,data_dict,*args,**kwargs):
            self.payload=data_dict
    async with AsyncSession(impersonate=p.impersonate,timeout=18,allow_redirects=False,
            verify=True,trust_env=False,proxy=cfg.get('proxy') or None) as p.client:
        uid=await resolve(p,cfg['target'],cookie)
        cursors=set()
        cursor=0
        for number in range(1,100000):
            if str(cursor) in cursors: raise Problem("返回了重复分页，采集已中止。请更新登录状态后重试。")
            cursors.add(str(cursor))
            query=Page(p,cookie=cookie,sec_user_id=uid,cursor=cursor,count=18)
            await query.run(single_page=True)
            data=getattr(query,'payload',{}) or {}
            entries=data.get('aweme_list')
            if not isinstance(entries,list) or data.get('status_code',0)!=0 or 'has_more' not in data:
                raise Problem("抖音没有返回有效作品页。请在网页确认可以访问该主页，刷新登录 Cookie 后重试。")
            videos=[simple(x) for x in entries if x and not x.get('images') and x.get("aweme_type") not in (68,150) and x.get('aweme_id')]
            more=bool(int(data['has_more']))
            send(page=number,items=videos,more=more,other=len(entries)-len(videos))
            if not more or (cfg.get('limit') and number>=cfg['limit']): return
            cursor=data.get('max_cursor')
            if not cursor: raise Problem('抖音未返回下一页位置，当前结果可能不完整。')

if __name__=='__main__':
    sys.stdout=sys.stderr
    for key in list(os.environ):
        if key.lower() in ('all_proxy','http_proxy','https_proxy'):os.environ.pop(key)
    try:
        asyncio.run(collect(json.loads(sys.stdin.readline())))
    except Problem as e: send(error=str(e))
    except Exception as e: send(error=f'采集组件出错（{type(e).__name__}），请检查 DouK 路径、直连网络或登录状态。')

