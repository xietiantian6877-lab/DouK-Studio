import tempfile
from pathlib import Path
from runtime import MODEL,login,Stopped,UserError,worker
from douk_client import scan_local,match_local,parse_douyin_item

def extract(cfg,emit,stop,existing=None):
    rows=[]
    seen=set()
    local=cfg['local']
    if existing:
        rows=existing
    elif local:
        emit('progress',(0,0,'正在扫描本地音视频'))
        rows,empty=scan_local(cfg['target'],stop)
        emit('note',f'扫描到 {len(rows)} 个可用文件，已跳过 {empty} 个空文件')
        if rows:emit('rows',rows)
    else:
        data=dict(exe=cfg['exe'],cookie=login(cfg),target=cfg['target'],limit=cfg['limit'],proxy=cfg['proxy'])
        emit('progress',(0,0,'正在连接抖音，读取作品列表…'))
        for event in worker('collect58',data,stop):
            batch=[]
            for raw in event['items']:
                row=parse_douyin_item(raw)
                date=row.create_time[:10]
                if row.aweme_id in seen:continue
                if cfg.get('from') and date<cfg['from']:continue
                if cfg.get('to') and date>cfg['to']:continue
                seen.add(row.aweme_id)
                if not cfg['asr']:row.transcript_status='仅采集'
                batch.append(row)
            if batch:
                rows+=batch
                emit('rows',batch)
            page=event['page']
            msg=f'已读取第 {page} 页，共 {len(rows)} 条视频'
            emit('progress',(page,cfg['limit'],msg))
            emit('note',msg)
        if rows:
            emit('note','已到达所选页数上限' if event['more'] else '已读取至抖音返回的最后一页')
    if stop.is_set():raise Stopped()
    if not rows:raise UserError('未发现有效音视频，请检查文件大小和格式。' if local else '没有可见视频。请检查账号、日期范围和登录状态。')
    if not cfg['asr']:
        emit('progress',(len(rows),len(rows),f'采集完成，共 {len(rows)} 条视频'))
        return
    if not local and cfg['reuse'] and not existing:
        count=match_local(rows,Path(cfg['exe']).parent/'Volume',stop)
        emit('note',f'匹配到 {count} 个已下载视频，优先读取本地音轨')
    jobs=[]
    for i,r in enumerate(rows):
        if existing and r.transcript:continue
        jobs.append(dict(i=i,key=r.key,path=r.local_file,urls=r.downloads,title=r.title))
    if not jobs:return
    folder=Path(cfg['folder']) if not local else MODEL.parent.parent/'workspace'/'temp'
    folder.mkdir(exist_ok=True,parents=True)
    with tempfile.TemporaryDirectory(prefix='.DouK-',dir=folder) as tmp:
        opts=dict(model=str(MODEL),temp=tmp,folder=str(folder),keep=cfg['keep'] and not local,device=cfg['device'],
                  dl=cfg['dl'],cache=cfg['cache'],workers=cfg['workers'],jobs=jobs,proxy=cfg['proxy'])
        done=cached=fail=no_voice=0
        total=len(jobs)
        emit('progress',(0,total,f'正在准备 {total} 条音轨'))
        for ev in worker('recognize',opts,stop):
            if 'note' in ev:
                emit('note',ev['note'])
                emit('progress',(done,total,ev['note']))
            elif 'transfer' in ev:
                emit('bytes',(f"视频 {ev['transfer']+1}",ev['done'],ev['size'],ev['speed']))
            elif 'index' in ev:
                emit('update',ev)
                if 'text' in ev:
                    done+=1
                    cached+=int(ev.get('cached',False))
                    if ev['status']=='未检测到语音':no_voice+=1
                    elif not ev['text']:fail+=1
                    emit('progress',(done,total,f'已处理 {done} / {total} 条   ·   无语音 {no_voice}   ·   失败 {fail}'))
        if done!=total:raise UserError('任务提前结束，已保留当前结果。')
        emit('note',f'已处理 {done} 条，复用缓存 {cached} 条，无语音 {no_voice} 条，失败 {fail} 条')

