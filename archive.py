"""ResearchLog 3 — standard library only; no network needed for backup or restore."""
import hashlib, io, json, os, re, sqlite3, tempfile, zipfile
from pathlib import Path
from datetime import datetime, timezone
from contextlib import contextmanager
from xml.etree import ElementTree as ET

ROOT=Path(__file__).resolve().parent
FILE=ROOT/'researchlog.sqlite3'
def now(): return datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S')
def sha(data): return hashlib.sha256(data).hexdigest()
def require(ok,msg):
    if not ok: raise ValueError(msg)
def encode(obj): return json.dumps(obj,ensure_ascii=False,indent=2).encode()
@contextmanager
def access(path=None,write=False):
    path=Path(path or FILE)
    c=sqlite3.connect(path.resolve().as_uri()+('?mode=rw' if write else '?mode=ro'),uri=True,timeout=15)
    c.row_factory=sqlite3.Row
    c.execute('PRAGMA foreign_keys=ON')
    try:
        with c:
            c.execute('BEGIN IMMEDIATE' if write else 'BEGIN')
            yield c
    finally: c.close()

SCHEMA="""
PRAGMA user_version=3;
CREATE TABLE schema_documentation(subject TEXT PRIMARY KEY,description TEXT NOT NULL);
CREATE TABLE publications(record_id TEXT PRIMARY KEY,added TEXT NOT NULL,checked TEXT NOT NULL);
CREATE TABLE identifiers(record_id TEXT PRIMARY KEY REFERENCES publications,pmid TEXT NOT NULL DEFAULT '',doi TEXT NOT NULL DEFAULT '');
CREATE UNIQUE INDEX valid_pmid ON identifiers(pmid) WHERE pmid<>'';
CREATE INDEX known_doi ON identifiers(doi);
CREATE TABLE annotations(record_id TEXT PRIMARY KEY REFERENCES publications,tags TEXT NOT NULL DEFAULT '',funding TEXT NOT NULL DEFAULT '',note TEXT NOT NULL DEFAULT '');
CREATE TABLE people(id INTEGER PRIMARY KEY AUTOINCREMENT,name TEXT NOT NULL,member INTEGER NOT NULL DEFAULT 0 CHECK(member IN (0,1)));
CREATE TABLE versions(record_id TEXT REFERENCES publications,rev INTEGER NOT NULL,received TEXT NOT NULL,
 state TEXT NOT NULL CHECK(state IN ('current','past','pending','dismissed')),
 sha256 TEXT NOT NULL,xml BLOB NOT NULL,PRIMARY KEY(record_id,rev));
CREATE UNIQUE INDEX current_version ON versions(record_id) WHERE state='current';
CREATE UNIQUE INDEX review_queue ON versions(record_id) WHERE state='pending';
CREATE TABLE authors(record_id TEXT,seq INTEGER CHECK(seq>0),person INTEGER NOT NULL REFERENCES people,
 original TEXT NOT NULL,orcid TEXT NOT NULL,affiliations TEXT NOT NULL,roles TEXT NOT NULL DEFAULT '',
 PRIMARY KEY(record_id,seq),FOREIGN KEY(record_id) REFERENCES publications);
CREATE INDEX links ON authors(person);
CREATE TABLE previous_links(record_id TEXT,rev INTEGER,seq INTEGER,person INTEGER REFERENCES people,
 original TEXT,orcid TEXT,affiliations TEXT,roles TEXT,PRIMARY KEY(record_id,rev,seq),FOREIGN KEY(record_id,rev) REFERENCES versions);
CREATE VIEW papers AS SELECT p.*,a.tags,a.funding,a.note,v.rev,v.received,v.sha256,v.xml
 FROM publications p JOIN annotations a USING(record_id) JOIN versions v USING(record_id) WHERE v.state='current';
"""
DOC={
 'format':'ResearchLog 3 / SQLite user_version=3. UTF-8. Times UTC YYYY-MM-DD HH:MM:SS. record_id is a decimal string. No credentials. Tables below define the portable JSON arrays.',
 'identifiers':'Each record_id is a local key only. pmid is a real PubMed ID or empty. doi is normalized lowercase or empty. The PMID can point to a pending or dismissed XML revision. Never use the record_id as the PubMed identifier.',
 'publications':'record_id = stable local key. added = first registration, checked = last successful retrieval (legacy: registration until rechecked).',
 'versions':'(record_id,rev) monotonically increasing local revision. received UTC. xml = original bytes from NCBI (XML), Crossref or DataCite (JSON). sha256 lowercase hex over those bytes. current=active, past=superseded, pending=review, dismissed=not adopted. Parse PubmedArticle/MedlineCitation/Article at read time. Portable versions.json uses raw_path instead of BLOB.',
 'papers':'Convenience view of current XML + local annotations. Derived; not exported separately.',
 'annotations':'One row per record_id. tags, funding (local project links as free text), note = user text independent of PubMed. Empty string means unspecified.',
 'people':'id = stable local person ID. name = editable display name. member=1 marked lab member, 0 unmarked. IDs can be provisional or unreferenced. Never merge on name alone.',
 'authors':'Active authorships keyed by record_id and seq (1-based Article/AuthorList/Author order including groups). person -> people.id. roles = manual text. original, orcid, affiliations = derived XML display fields. Read XML for full affiliation structure.',
 'previous_links':'Same fields as authors plus rev for historical links at replacement time. Person names remain editable. Not a full log of manual edits.',
 'schema_documentation':'subject and description document the schema. Portable schema.json contains these descriptions, table columns and SQLite definitions. manifest.json lists counts and SHA-256 of every other file. Integrity checks are not signatures.'
}
TABLES=['publications','identifiers','annotations','people','versions','authors','previous_links']
def txt(e):
    return ' '.join(''.join(e.itertext()).split()) if e is not None else ''

def pubmed(raw,pid):
    t=ET.fromstring(raw)
    m=t.find('./PubmedArticle/MedlineCitation')
    if m is None or txt(m.find('PMID'))!=pid: raise ValueError('未収録または対象外の資料')
    a=m.find('Article')
    ids={x.get('IdType'):txt(x) for x in t.findall('./PubmedArticle/PubmedData/ArticleIdList/ArticleId')}
    def date(path):
        return '-'.join(txt(x) for x in a.findall(path+'/*'))
    def many(path): return [txt(x) for x in m.findall(path)]
    pub=date('Journal/JournalIssue/PubDate')
    online=date("ArticleDate[@DateType='Electronic']")
    year=re.search(r'\d{4}',pub or online)
    meta=dict(title=txt(a.find('ArticleTitle')) or txt(a.find('VernacularTitle')),year=year[0] if year else '',
        journal=txt(a.find('Journal/Title')),abbr=txt(a.find('Journal/ISOAbbreviation')),
        issue=txt(a.find('Journal/JournalIssue/Issue')),volume=txt(a.find('Journal/JournalIssue/Volume')),
        pages=txt(a.find('Pagination/MedlinePgn')) or txt(a.find("ELocationID[@EIdType='pii']")),
        doi=ids.get('doi') or txt(a.find("ELocationID[@EIdType='doi']")),pmcid=ids.get('pmc',''),
        publication_date=pub,electronic_date=online,types=many('Article/PublicationTypeList/PublicationType'),
        keywords=many('KeywordList/Keyword'),mesh=many('MeshHeadingList/MeshHeading/DescriptorName'),
        grants=[{y.tag:txt(y) for y in x} for x in a.findall('GrantList/Grant')],
        abstract='\n'.join((x.get('Label','')+' '+txt(x)).strip() for x in a.findall('Abstract/AbstractText')))
    authors=[]
    for x in a.findall('AuthorList/Author'):
        name=txt(x.find('CollectiveName')) or ' '.join(filter(None,[txt(x.find('ForeName')) or txt(x.find('Initials')),txt(x.find('LastName')),txt(x.find('Suffix'))]))
        authors.append((name or '名称未収録',txt(x.find("Identifier[@Source='ORCID']")),' | '.join(txt(y) for y in x.findall('AffiliationInfo/Affiliation'))))
    return meta,authors


def verified_xml(raw,pid):
    require(re.fullmatch(r'[1-9][0-9]{0,9}',pid),'PMID形式エラー')
    require(b'<!ENTITY' not in raw and len(raw)<=8000000,'XML形式またはサイズエラー')
    tree=ET.fromstring(raw)
    require(tree.tag=='PubmedArticleSet' and len(tree)==1 and tree[0].tag=='PubmedArticle','通常のPubMed論文1件のみ対応')
    require(tree.find('PubmedArticle/MedlineCitation/Article') is not None,'Articleがありません')
    return pubmed(raw,pid)

def doi_key(value):
    import urllib.parse
    s=value.strip()
    if re.match(r'^https?://(?:dx\.)?doi\.org/',s,re.I):
        s=urllib.parse.unquote(urllib.parse.urlsplit(s).path[1:])
    s=re.sub(r'^doi:\s*','',s,flags=re.I).lower()
    require(len(s)<1024 and re.fullmatch(r'10\.[0-9]{4,9}/[^\s\x00-\x1f]+',s) and not set(s.split('/')) & {'.','..'},'DOIの形式を確認してください')
    return s
def isjson(raw): return raw.lstrip().startswith(b'{')

def from_json(raw):
    payload=json.loads(raw)
    dc='data' in payload
    m=payload['data']['attributes'] if dc else payload['message']
    doi=doi_key(m.get('doi') if dc else m.get('DOI',''))
    def first(k): return (m.get(k) or [''])[0]
    def date(k):
        return '-'.join(map(str,((m.get(k) or {}).get('date-parts') or [[]])[0]))
    if dc:
        title=first('titles')['title']
        journal=(m.get('container') or {}).get('title') or m.get('publisher','')
        pub=str(m.get('publicationYear') or '')
        typ=(m.get('types') or {}).get('resourceTypeGeneral','')
        abstract=next((x.get('description') for x in m.get('descriptions',[]) if x.get('descriptionType')=='Abstract'),'')
        kw=[x.get('subject','') for x in m.get('subjects',[])]
    else:
        title=first('title')
        journal=first('container-title') or m.get('publisher','')
        pub=date('published-print') or date('published') or date('issued') or date('published-online')
        typ=m.get('type','')
        abstract=m.get('abstract')
        kw=m.get('subject',[])
    require(bool(title),'タイトル欠落')
    meta=dict(source='DataCite' if dc else 'Crossref',pmid='',title=title,year=pub[:4],journal=journal,abbr=first('short-container-title') or journal,
        issue=str(m.get('issue') or ''),volume=str(m.get('volume') or ''),pages=str(m.get('page') or m.get('article-number') or ''),
        doi=doi,pmcid='',publication_date=pub,electronic_date=date('published-online'),types=[typ],keywords=kw,mesh=[],grants=m.get('funder',m.get('fundingReferences',[])),abstract=abstract or '')
    authors=[]
    for x in m.get('creators' if dc else 'author',[]) or []:
        name=' '.join(filter(None,[x.get('givenName' if dc else 'given'),x.get('familyName' if dc else 'family'),x.get('suffix')])) or x.get('name') or '名称未収録'
        oid=x.get('ORCID') or next((z.get('nameIdentifier') for z in x.get('nameIdentifiers',[]) if z.get('nameIdentifierScheme')=='ORCID'),'')
        aff=' | '.join((v if isinstance(v,str) else v.get('name') or '') for v in x.get('affiliation',[]) or [])
        authors.append((name,oid or '',aff))
    return meta,authors

def parse(raw,pid):
    if isjson(raw): return from_json(raw)
    import xml.etree.ElementTree as ET
    pm=ET.fromstring(raw).findtext('./PubmedArticle/MedlineCitation/PMID')
    meta,aa=verified_xml(raw,pm or '')
    meta.update(source='PubMed',pmid=pm)
    return meta,aa

def locate(c,pmid='',doi=''):
    rows=c.execute("SELECT record_id FROM identifiers WHERE (pmid=? AND pmid<>'') OR (doi=? AND doi<>'')",(pmid,doi)).fetchall()
    require(len(rows)<=1,'PMIDとDOIの対応が競合しています')
    return rows[0][0] if rows else None

def normalized(meta):
    value=meta.get('doi','')
    if not value:return ''
    try:return doi_key(value)
    except ValueError:return ''

def save_raw(raw):
    require(len(raw)<=8000000 and b'<!ENTITY' not in raw,'サイズまたは形式エラー')
    meta,authors=parse(raw,None)
    pm=meta['pmid']
    doi=normalized(meta)
    with access(write=True) as c:
        pid=locate(c,pm,doi)
        if not pid:
            pid=pm or str(c.execute('SELECT COALESCE(MAX(CAST(record_id AS INTEGER)),100000000000)+1 FROM publications WHERE length(record_id)>10').fetchone()[0])
        else:
            old=c.execute('SELECT * FROM identifiers WHERE record_id=?',(pid,)).fetchone()
            require(not (pm and old['pmid'] and old['pmid']!=pm),'同一DOIに異なるPMID。自動統合を停止')
            require(not (doi and old['doi'] and old['doi']!=doi),'DOIが変化。自動変更を停止')
            if not pm and old['pmid']: return pid,'PubMedで登録済み'
        result=apply_raw(c,pid,raw,authors)
        if result=='新規登録':
            c.execute('INSERT INTO identifiers VALUES(?,?,?)',(pid,pm,doi))
        else:
            c.execute("UPDATE identifiers SET pmid=coalesce(nullif(pmid,''),?),doi=coalesce(nullif(doi,''),?) WHERE record_id=?",(pm,doi,pid))
        return pid,result


def signature(raw):
    if isjson(raw): return ('json',from_json(raw)[1])
    return [ET.tostring(x,encoding='unicode').strip() for x in ET.fromstring(raw).findall('./PubmedArticle/MedlineCitation/Article/AuthorList/Author')]

def attach(c,pid,authors):
    for seq,(name,oid,aff) in enumerate(authors,1):
        person=c.execute('INSERT INTO people(name) VALUES(?)',(name,)).lastrowid
        c.execute('INSERT INTO authors VALUES(?,?,?,?,?,?,?)',(pid,seq,person,name,oid,aff,''))

def promote(c,pid,rev,reset):
    c.execute("""INSERT INTO previous_links SELECT a.record_id,v.rev,a.seq,a.person,a.original,a.orcid,a.affiliations,a.roles
    FROM authors a JOIN versions v ON a.record_id=v.record_id WHERE a.record_id=? AND v.state='current'""",(pid,))
    c.execute("UPDATE versions SET state='past' WHERE record_id=? AND state='current'",(pid,))
    require(c.execute("UPDATE versions SET state='current' WHERE record_id=? AND rev=? AND state='pending'",(pid,rev)).rowcount,'候補は変更済みです')
    if reset:
        raw=c.execute('SELECT xml FROM papers WHERE record_id=?',(pid,)).fetchone()[0]
        c.execute('DELETE FROM authors WHERE record_id=?',(pid,))
        attach(c,pid,parse(raw,pid)[1])

def apply_raw(c,pid,raw,authors):
    stamp=now()
    digest=sha(raw)
    current=c.execute('SELECT * FROM papers WHERE record_id=?',(pid,)).fetchone()
    if current is None:
        c.execute('INSERT INTO publications VALUES(?,?,?)',(pid,stamp,stamp))
        c.execute('INSERT INTO annotations(record_id) VALUES(?)',(pid,))
        c.execute("INSERT INTO versions VALUES(?,1,?,'current',?,?)",(pid,stamp,digest,raw))
        attach(c,pid,authors)
        return '新規登録'
    c.execute('UPDATE publications SET checked=? WHERE record_id=?',(stamp,pid))
    last=c.execute('SELECT * FROM versions WHERE record_id=? ORDER BY rev DESC LIMIT 1',(pid,)).fetchone()
    if last['sha256']==digest:
        return {'pending':'著者の確認待ち','dismissed':'保留版と同一'}.get(last['state'],'変更なし')
    c.execute("UPDATE versions SET state='dismissed' WHERE record_id=? AND state='pending'",(pid,))
    if current['sha256']==digest: return '現行版と同一'
    rev=last['rev']+1
    c.execute("INSERT INTO versions VALUES(?,?,?,'pending',?,?)",(pid,rev,stamp,digest,raw))
    if signature(raw)!=signature(current['xml']) or authors!=parse(current['xml'],pid)[1]: return '著者の確認待ち'
    promote(c,pid,rev,False)
    return '更新済み'

def verify(c):
    require(c.execute('PRAGMA user_version').fetchone()[0]==3,'版が違います')
    require(c.execute('PRAGMA integrity_check').fetchone()[0]=='ok','SQLite整合性エラー')
    require(not c.execute('PRAGMA foreign_key_check').fetchall(),'参照エラー')
    counts={t:c.execute('SELECT count(*) FROM '+t).fetchone()[0] for t in TABLES}
    require(counts['publications']==c.execute('SELECT count(*) FROM papers').fetchone()[0],'原本または注記の欠落')
    for v in c.execute('SELECT * FROM versions'):
        pid=v['record_id']
        require(sha(v['xml'])==v['sha256'],'XML不一致 '+pid)
        meta,aa=parse(v['xml'],pid)
        ids=c.execute('SELECT * FROM identifiers WHERE record_id=?',(pid,)).fetchone()
        require(ids and re.fullmatch('[1-9][0-9]{0,17}',pid),'ID不正')
        require(not meta['pmid'] or ids['pmid']==meta['pmid'],'PMID不一致')
        if isjson(v['xml']): require(ids['doi']==normalized(meta),'DOI不一致')
        if v['state'] not in ('current','past'): continue
        source,params=('authors',(pid,)) if v['state']=='current' else ('previous_links',(pid,v['rev']))
        rows=c.execute('SELECT seq,original,orcid,affiliations FROM '+source+' WHERE record_id=?'+(' AND rev=?' if len(params)==2 else '')+' ORDER BY seq',params)
        require([tuple(x) for x in rows]==[(i,*a) for i,a in enumerate(aa,1)],'著者の対応が不一致 '+pid)
    return counts

def build(path,fill):
    path=Path(path)
    require(not path.exists(),'既存ファイルのため中止 '+str(path))
    with tempfile.TemporaryDirectory(dir=path.parent) as tmp:
        new=Path(tmp)/'new.db'
        con=sqlite3.connect(new)
        try: con.executescript(SCHEMA)
        finally: con.close()
        with access(new,True) as c:
            c.executemany('INSERT INTO schema_documentation VALUES(?,?)',DOC.items())
            fill(c)
            counts=verify(c)
        os.chmod(new,0o600)
        os.link(new,path)
    return counts

def migrate(old,path):
    def copy(c):
        with access(old) as src:
            require(src.execute('pragma user_version').fetchone()[0]==2,'ResearchLog 2 の DB が必要です')
            for t in TABLES:
                if t=='identifiers': continue
                cols=[x[1] for x in c.execute('pragma table_info('+t+')')]
                query='SELECT '+','.join(cols)+' FROM '+t+' ORDER BY 1,2,3'
                for r in src.execute(query.replace('record_id','pmid')):
                    c.execute('INSERT INTO '+t+' VALUES('+','.join('?' for _ in cols)+')',tuple(r))
                require([tuple(x) for x in src.execute(query.replace('record_id','pmid'))]==[tuple(x) for x in c.execute(query)],'移行不一致 '+t)
            for pid,b in c.execute('SELECT record_id,xml FROM papers'):
                meta,_=verified_xml(b,pid)
                c.execute('INSERT INTO identifiers VALUES(?,?,?)',(pid,pid,normalized(meta)))
    return build(path,copy)

def backup(path=None):
    with tempfile.TemporaryDirectory() as tmp:
        dest=Path(tmp)/'snapshot.sqlite3'
        out=sqlite3.connect(dest)
        try:
            with access(path) as c: c.backup(out)
        finally: out.close()
        with access(dest) as c: verify(c)
        return dest.read_bytes()

def portable(path=None):
    data=io.BytesIO()
    sums={}
    with access(path) as c,zipfile.ZipFile(data,'w',zipfile.ZIP_DEFLATED) as z:
        counts=verify(c)
        def put(name,b):
            z.writestr(name,b)
            sums[name]=sha(b)
        put('README.md',('# ResearchLog 3\n\n'+'\n\n'.join(k+' — '+v for k,v in DOC.items())).encode())
        put('schema.json',encode(dict(documentation=DOC,sql=SCHEMA,columns={t:[x[1] for x in c.execute('PRAGMA table_info('+t+')')] for t in TABLES})))
        for t in TABLES:
            rows=[]
            for r in c.execute('SELECT * FROM '+t+' ORDER BY 1,2'):
                d=dict(r)
                if t=='versions':
                    name=f"publications/{d['record_id']}/v{d['rev'] }."+('json' if isjson(d['xml']) else 'xml')
                    put(name,d.pop('xml'))
                    d['raw_path']=name
                rows.append(d)
            put(t+'.json',encode(rows))
        z.writestr('manifest.json',encode(dict(version=3,created=now(),counts=counts,files=sums)))
    return data.getvalue()

def restore(source,path):
    with zipfile.ZipFile(source) as z:
        m=json.loads(z.read('manifest.json'))
        require(m['version']==3 and len(z.namelist())==len(set(z.namelist())) and set(z.namelist())==set(m['files'])|{'manifest.json'},'ファイル一覧不一致')
        for f,digest in m['files'].items(): require(sha(z.read(f))==digest,'破損 '+f)
        def fill(c):
            for t in TABLES:
                cols=[x[1] for x in c.execute('PRAGMA table_info('+t+')')]
                for r in json.loads(z.read(t+'.json')):
                    if t=='versions': r['xml']=z.read(r.pop('raw_path'))
                    require(set(cols)==set(r),'列不一致')
                    c.execute('INSERT INTO '+t+' VALUES('+','.join('?' for _ in cols)+')',[r[k] for k in cols])
            require(verify(c)==m['counts'],'件数不一致')
        return build(path,fill)

if __name__=='__main__':
    import argparse
    os.umask(0o077)
    parser=argparse.ArgumentParser(description='ResearchLog 3 | 既存ファイルは上書きしません')
    parser.add_argument('action',choices=['init','migrate','verify','backup','export','restore'])
    parser.add_argument('paths',nargs='*',type=Path)
    a=parser.parse_args()
    n={'init':1,'verify':1}.get(a.action,2)
    if len(a.paths)!=n: parser.error('init/verify DB | migrate OLD NEW | backup/export DB OUT | restore ZIP NEW')
    p=a.paths[0]
    if a.action=='verify':
        with access(p) as c: print(verify(c))
    elif a.action=='init': print(build(p,lambda c:None))
    elif a.action=='migrate': print(migrate(*a.paths))
    elif a.action=='restore': print(restore(*a.paths))
    else:
        result=(backup if a.action=='backup' else portable)(p)
        with a.paths[1].open('xb') as f: f.write(result)
