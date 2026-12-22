from html import escape as h
from pathlib import Path
from urllib.parse import quote
import tempfile,os,webbrowser

def render(rows,name):
    cards=[]
    for i,d in enumerate(rows,1):
        authors=', '.join(h(a['original']) for a in d['authors'])
        journal=h(d['abbr'] or d['journal'])
        title=h(d['title']); year=h(d['year'])
        vol=h(d['volume'])+(' ('+h(d['issue'])+')' if d['issue'] else '')
        pages=h(d['pages'])
        info=' · '.join(filter(None,[year,journal,vol,pages]))
        links=''
        if d['pmid'].isdigit():links+=f'<a href="https://pubmed.ncbi.nlm.nih.gov/{d["pmid"]}/" target="_blank" rel="noreferrer">PMID {d["pmid"]} ↗</a>'
        if d['doi']:links+=f'<a href="https://doi.org/{quote(d["doi"],safe="/")}" target="_blank" rel="noreferrer">DOI {h(d["doi"])} ↗</a>'
        body=f'<div class="info">{info}</div><h2>{title}</h2><div class="by">{authors}</div>'
        if d['abstract']:body+='<details><summary>要旨を読む</summary><p>'+h(str(d['abstract']))+'</p></details>'
        ref=(authors.rstrip('.')+'. ' if authors else '')+title.rstrip('.')+'. <i>'+journal+'</i> <b>'+vol+'</b>'+(', '+pages if pages else '')+(' ('+year+')' if year else '')+'.'
        cards.append(f'<article><span>{i:02}</span><div><div class="card">{body}<footer>{links}</footer></div><div class="ref">{ref}</div></div></article>')
    return TEMPLATE.replace('@@N@@',str(len(cards))).replace('@@NAME@@',h(name).replace('@','&#64;')).replace('@@CARDS@@',''.join(cards))
def show(rows,name):
    with tempfile.NamedTemporaryFile(mode='w',encoding='utf8',prefix='ResearchLog-',suffix='.html',delete=False) as f:f.write(render(rows,name))
    if os.name=='nt':os.startfile(f.name)
    else:webbrowser.open(Path(f.name).as_uri())
TEMPLATE=r"""<!doctype html><html lang="ja"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'">
<title>文献一覧 | @@NAME@@</title><style>
*{box-sizing:border-box}body{margin:0;background:#f6f3ef;color:#362627;font:15px/1.6 system-ui,sans-serif}header{background:#650810;color:white;border-top:5px solid #b9ab99}main,header div,nav div{max-width:1020px;margin:auto;padding:20px 26px}strong{font-size:12px;letter-spacing:2px;color:#f2ded2}h1{margin:5px 0;font-size:26px}header small{color:#e7dcd0;overflow-wrap:anywhere}nav{position:sticky;top:0;background:#f6f3ef;border-bottom:1px solid #dfD6cc;z-index:1}nav div{display:flex;flex-wrap:wrap;gap:8px;padding-block:12px;align-items:center}
input,button,select{border:1px solid #d7ccc1;border-radius:7px;background:white;color:inherit;padding:9px;font:inherit;font-size:14px}input{flex:1;min-width:140px}button,summary{cursor:pointer}button.on{color:white;background:#730c19;border-color:#730c19}article[hidden]{display:none}article{display:grid;grid-template-columns:42px 1fr;background:white;padding:21px;margin-bottom:13px;border-radius:12px;border:1px solid #e2d9d0;overflow-wrap:anywhere}article[hidden]{display:none}span{font-weight:700;color:#827264;font-variant-numeric:tabular-nums}.info,summary,a{color:#790d19;font-weight:600;font-size:14px}h2{font-size:19px;line-height:1.35;margin:6px 0}.by{color:#574645}footer{margin-top:10px;display:flex;flex-wrap:wrap;gap:5px 16px;align-items:center}a{text-decoration:none}a:hover{text-decoration:underline}small{color:#685952}details{margin-top:8px}p{white-space:pre-wrap}.ref,.compact .card{display:none}.compact .ref{display:block;font:17px/1.55 Georgia,serif}.compact article{border:none;margin:0;padding:12px 18px;border-radius:0}header{background:linear-gradient(135deg,#650810 75%,#8b3940 75%,#8b3940 85%,#b9ab99 85%)}
@media print{nav,details,footer,strong{display:none}article[hidden]{display:none}article{break-inside:avoid}header,body,header small{background:white;color:black}main{padding:0}}
</style><header><div><strong>RESEARCHLOG　 /　 LIBRARY</strong><h1>文献一覧　@@N@@ 件</h1><small>@@NAME@@　 · 　発表年順</small></div></header>
<nav><div><input id="search" placeholder="著者・タイトル・年・PMID・DOIで検索"><button id="list" class="on">一覧</button><button id="refs">引用形式（概略）</button><button onclick="window.print()">印刷</button><small id="count"></small></div></nav>
<main>@@CARDS@@</main><script>
const $=id=>document.getElementById(id);
function mode(v){document.body.classList.toggle('compact',v);$('list').classList.toggle('on',!v);$('refs').classList.toggle('on',v)}
$('refs').onclick=()=>mode(true);$('list').onclick=()=>mode(false);
function update(){let n=0;const terms=$('search').value.toLowerCase().trim().split(/\s+/);
document.querySelectorAll('article').forEach(a=>{a.hidden=!!(terms.some(t=>!a.textContent.toLowerCase().includes(t)));if(!a.hidden)n++});$('count').textContent=n+' 件'}
$('search').oninput=update;update()</script></html>"""
