import csv,io,json,os,re,secrets,sqlite3,threading,time,urllib.parse,urllib.request
import archive as ar, secrets
lock=threading.Lock()
roles={"corresponding":"責任著者","co_first":"共同筆頭著者"}
def fetch(pid,email):
    params=urllib.parse.urlencode(dict(db='pubmed',id=pid,retmode='xml',tool='ResearchLogLocal',email=email))
    with lock:
        try:
            with urllib.request.urlopen('https://eutils.ncbi.nlm.nih.gov/entrez/eutils/efetch.fcgi?'+params,timeout=15) as r:
                return r.read(8000001)
        finally: time.sleep(.45)

def valid(email):
    return bool(re.fullmatch(r'[^@\s]+@[^@\s]+\.[^@\s]+',email))
def getdoi(doi):
    from urllib.error import HTTPError
    value=urllib.parse.quote(doi,safe='/')
    with lock:
        for base in ('https://api.crossref.org/works/','https://api.datacite.org/dois/'):
            try:
                req=urllib.request.Request(base+value,headers={'User-Agent':'ResearchLog/3.0','Accept':'application/json'})
                with urllib.request.urlopen(req,timeout=18) as r:
                    raw=r.read(8000001)
                ar.require(len(raw)<=8000000 and ar.from_json(raw)[0]['doi']==doi,'DOI照合エラー')
                return raw
            except HTTPError as exc:
                if exc.code!=404: raise
            finally: time.sleep(.65)
    raise ValueError('Crossref・DataCiteに公開データなし')

def retrieve(pm,doi,email):
    raw=fetch(pm,email) if pm else getdoi(doi)
    if pm: ar.verified_xml(raw,pm)
    return ar.save_raw(raw)

def records(q=''):
    rows=[]
    with ar.access() as c:
        for p in c.execute('SELECT record_id,xml,note,rev,checked,sha256 FROM papers'):
            d=dict(p)
            d.update(ar.parse(d.pop('xml'),d['record_id'])[0])
            d['authors']=[dict(a) for a in c.execute('SELECT seq,original,orcid,affiliations,roles FROM authors WHERE record_id=? ORDER BY seq',(d['record_id'],))]
            for k,label in roles.items():
                d[k]='; '.join(a['original'] for a in d['authors'] if label in a['roles'].split('、'))
            hay=json.dumps(d,ensure_ascii=False).casefold()
            if all(w in hay for w in q.casefold().split()): rows.append(d)
    return sorted(rows,key=lambda d:(d['year'],int(d['record_id'])),reverse=True)

from pathlib import Path
def copydb(src,dest):
    data=ar.backup(src)
    with Path(dest).open('xb') as f:f.write(data)
def backup():
    folder=ar.FILE.parent/'ResearchLog-Backups'
    folder.mkdir(exist_ok=True)
    dest=folder/(ar.FILE.stem+'-'+time.strftime('%Y%m%d-%H%M%S')+'-'+secrets.token_hex(3)+'.sqlite3')
    copydb(ar.FILE,dest)
    return dest
def edit(d,labels,note,delete=False):
    pid=d['record_id']
    with ar.access(write=True) as c:
        p=c.execute('SELECT sha256,note FROM papers WHERE record_id=?',(pid,)).fetchone()
        au=c.execute('SELECT seq,roles FROM authors WHERE record_id=? ORDER BY seq',(pid,)).fetchall()
        ar.require(p and tuple(p)==(d['sha256'],d['note']) and list(map(tuple,au))==[(a['seq'],a['roles']) for a in d['authors']],'別の変更があります。DBを開き直してください。')
        if delete:
            ids=c.execute('SELECT person FROM authors WHERE record_id=? UNION SELECT person FROM previous_links WHERE record_id=?',(pid,pid)).fetchall()
            for t in ('previous_links','authors','versions','annotations','identifiers','publications'):
                c.execute('DELETE FROM '+t+' WHERE record_id=?',(pid,))
            c.executemany('DELETE FROM people WHERE id=? AND id NOT IN (SELECT person FROM authors UNION SELECT person FROM previous_links)',ids)
            ar.verify(c)
        else:
            for seq,old in au:
                keep=[v for v in old.split('、') if v and v not in roles.values()]
                c.execute('UPDATE authors SET roles=? WHERE record_id=? AND seq=?',('、'.join(keep+labels[seq]),pid,seq))
            c.execute('UPDATE annotations SET note=? WHERE record_id=?',(note,pid))
def export(rows,fmt):
    if fmt=='json':return ar.encode(rows)
    b=io.StringIO()
    w=csv.writer(b)
    fields='year title journal volume issue pages pmid doi authors corresponding co_first note'.split()
    w.writerow(fields)
    def safe(v):
        return "'"+v if v.lstrip().startswith(('=','+','-','@')) else v
    for d in rows:
        w.writerow([safe('; '.join(a['original'] for a in d[k]) if k=='authors' else str(d.get(k) or '')) for k in fields])
    return b.getvalue().encode('utf-8-sig')
def keys(s):
    result=[]
    for line in s.splitlines():
        line=line.strip()
        if not line:continue
        if re.fullmatch(r'[0-9,、\s]+',line):
            for v in re.split(r'[,、\s]+',line):
                if v:
                    ar.require(re.fullmatch('[1-9][0-9]{0,8}',v),'PMIDを確認してください')
                    result.append((v,''))
        else:result.append(('',ar.doi_key(line)))
    ar.require(result,'PMID または DOI を入力してください')
    return list(dict.fromkeys(result))

def save_selection(target,ids):
    import tempfile
    target=Path(target)
    ids=set(ids)
    ar.require(ids,'出力する論文にチェックを入れてください。')
    def guard():
        ar.require(not target.is_symlink() and not (target.exists() and target.samefile(ar.FILE)),
                   '開いているDBを保護するため、別のファイル名を指定してください。')
        ar.require(not any(Path(str(target)+s).exists() for s in ('-wal','-shm','-journal')),
                   '保存先のDBを閉じてから再試行してください。')
    guard()
    def fill(out):
        with ar.access() as src:
            src.execute('CREATE TEMP TABLE chosen(id TEXT PRIMARY KEY)')
            src.executemany('INSERT INTO chosen VALUES(?)',[(i,) for i in ids])
            where='record_id IN (SELECT id FROM chosen)'
            for table in ('publications','identifiers','annotations','people','versions','authors','previous_links'):
                query='SELECT * FROM '+table+' WHERE '+where
                if table=='people':
                    query='SELECT * FROM people WHERE id IN (SELECT person FROM authors WHERE '+where+' UNION SELECT person FROM previous_links WHERE '+where+')'
                cur=src.execute(query)
                out.executemany('INSERT INTO '+table+' VALUES('+','.join('?' for _ in cur.description)+')',cur)
            ar.require(out.execute('SELECT count(*) FROM publications').fetchone()[0]==len(ids),'DBに変更があります。開き直してください。')
    with tempfile.TemporaryDirectory(dir=target.parent) as tmp:
        new=Path(tmp)/'selection.sqlite3'
        ar.build(new,fill)
        guard()
        os.replace(new,target)

def update_keys():
    with ar.access() as c:
        return [(pm,'' if pm else doi) for pm,doi in c.execute('select pmid,doi from identifiers order by record_id') if pm or doi]
