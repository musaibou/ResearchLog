import tkinter as tk
from tkinter import ttk,messagebox as msg,filedialog as fd
from pathlib import Path
import queue,threading,json,os,traceback
import archive as ar,core
nav='#650810';tile='#83313A';sea='#730C19';mint='#F2DED2';ink='#342526';bg='#F6F3EF';white='#FFFFFF';dim='#685952'
r=tk.Tk();r.title('ResearchLog   /   Desktop 1.2   •   論文業績');r.configure(bg=bg)
r.geometry('%dx%d'%(min(r.winfo_screenwidth()-25,1240),min(r.winfo_screenheight()-85,800)))
r.minsize(945,610)
def err(t,e,b):
    msg.showerror('ResearchLog',str(e) or t.__name__,parent=r.grab_current() or r)
r.report_callback_exception=err
def font(n,b=False):return ('Yu Gothic UI',n,'bold' if b else 'normal')
def frame(p,c=None):
    return tk.Frame(p,bg=c or p['bg'])
def label(p,s,n=11,c=ink,b=False,**kw):
    return tk.Label(p,text=s,bg=p['bg'],fg=c,font=font(n,b),anchor='w',justify='left',**kw)
def btn(p,s,fn,c=sea):
    return tk.Button(p,text=s,command=fn,bg=c,fg=white,activebackground='#520912',activeforeground=white,relief='flat',bd=0,font=font(11,True),padx=11,pady=7,cursor='hand2')
def dialog(title,w,h):
    d=tk.Toplevel(r);d.title(title);d.configure(bg=bg,padx=16,pady=12)
    d.geometry('%dx%d'%(min(w,r.winfo_screenwidth()-50),min(h,r.winfo_screenheight()-90)))
    d.transient(r);d.grab_set();return d
def table(p,cols):
    f=frame(p);f.pack(fill='both',expand=True)
    t=ttk.Treeview(f,columns=[x[0] for x in cols],show='headings',selectmode='browse',height=3)
    for k,w in cols:t.heading(k,text=k);t.column(k,width=w,minwidth=30,stretch=w>=150)
    bar=ttk.Scrollbar(f,command=t.yview);bar.pack(side='right',fill='y');t.configure(yscrollcommand=bar.set)
    t.pack(fill='both',expand=True);return t
excluded=set();rows={};visible=[];path=None;busy=False
def need():
    if not path:msg.showinfo('ResearchLog','先にDBを開くか、新規作成してください。');return False
    return True
def dest(ext='sqlite3',name='ResearchLog',parent=r):
    v=fd.asksaveasfilename(parent=parent,initialfile=name+'.'+ext,defaultextension='.'+ext,filetypes=[(ext,'*.'+ext)],confirmoverwrite=False)
    if not v:return
    if Path(v).exists():raise ValueError('既存ファイルは保護されています。新しい名前を指定してください。')
    return Path(v)
def open_db(mode):
    global path
    if mode=='new':
        p=dest()
        if not p:return
        ar.build(p,lambda c:None)
    else:
        v=fd.askopenfilename(filetypes=[('SQLite','*.sqlite3 *.db *.sqlite'),('All','*')])
        if not v:return
        p=Path(v)
    activate(p)
def activate(p):
    global path
    with ar.access(p) as c:ar.verify(c)
    path=ar.FILE=p
    r.title('ResearchLog   /   Desktop 1.2     '+str(p))
    dbname['text']=p.name
    excluded.clear();search.set('');reload()
    status['text']='開いています   '+str(path)
def reload():
    global rows
    rows={d['record_id']:d for d in core.records()}
    excluded.intersection_update(rows)
    for d in rows.values():d['_search']=json.dumps(d,ensure_ascii=False).casefold()
    show()
def show(*_):
    global visible
    words=search.get().casefold().split()
    visible=[d for d in rows.values() if all(x in d['_search'] for x in words)]
    t.delete(*t.get_children())
    for d in visible:
        pid=d['record_id']
        t.insert('','end',iid=pid,values=(mark(pid),d['year'],d['abbr'] or d['journal'],d['title']),tags=tags(pid))
    counts()
    summary['text']='左端で出力対象を選択    /    タイトルをダブルクリックで詳細・編集' if visible else ('該当する論文がありません' if path else '左の「DB を開く」からResearchLogのSQLiteを選択してください。')
def mark(pid):return '☐' if pid in excluded else '☑'
def tags(pid):return ('off',) if pid in excluded else ()
def chosen():return [d for pid,d in rows.items() if pid not in excluded]
def counts():
    n=len(rows)-len(excluded)
    for l,v in zip(metrics,[len(rows),len(visible),n,len(excluded)]):l['text']=str(v)
    hint['text']=f'出力対象  {n} 件   ·   検索で隠れたチェック済みの論文も含みます'
def toggle(pid):
    if pid and pid in rows:
        excluded.symmetric_difference_update({pid})
        t.set(pid,'選択',mark(pid));t.item(pid,tags=tags(pid));counts()
    return 'break'
def click(e):
    pid=t.identify_row(e.y)
    if pid and t.identify_column(e.x)=='#1' and t.identify_region(e.x,e.y)=='cell':
        t.focus_set();t.focus(pid);t.selection_set(pid);return toggle(pid)
def double(e):
    if t.identify_column(e.x)!='#1' and t.identify_row(e.y):detail()
    return 'break'
def bulk(mode):
    if mode=='only' and not visible:return
    excluded.clear()
    if mode=='none':excluded.update(rows)
    if mode=='only':excluded.update(rows.keys()-{d['record_id'] for d in visible})
    show()
def selected():
    return rows.get(t.selection()[0]) if t.selection() else None
def preview(*_):
    d=selected()
    if d:summary['text']=d['title']+'\n'+bib(d)
def bib(d):
    return '   ·   '.join(str(d[k]) for k in ('year','journal','volume','issue','pages') if d.get(k))
def save_db():
    if not chosen():return msg.showinfo('DB を保存','論文にチェックを入れてください。')
    v=fd.asksaveasfilename(parent=r,title=f'選択した {len(chosen())} 件を別のDBに保存',initialdir=str(path.parent),initialfile='ResearchLog-Selection.sqlite3',defaultextension='.sqlite3',filetypes=[('SQLite','*.sqlite3 *.db *.sqlite')],confirmoverwrite=True)
    if not v:return
    target=Path(v)
    if target.suffix.lower() not in ('.sqlite3','.db','.sqlite'):raise ValueError('保存名は .sqlite3 を推奨します。')
    core.save_selection(target,[d['record_id'] for d in chosen()])
    status['text']=f'{len(chosen())} 件を保存   '+str(target)
    msg.showinfo('DB を保存',f'{len(chosen())} 件を保存しました。\n{target}\n\n引き続き {path.name} を編集中です。')
def html_view():
    if not chosen():return msg.showinfo('論文一覧','論文にチェックを入れてください。')
    import viewer
    viewer.show(chosen(),path.name)
def export(ext):
    if not chosen():return msg.showinfo('出力','論文にチェックを入れてください')
    p=dest(ext,'Publications')
    if p:
        data=core.export([{k:v for k,v in d.items() if not k.startswith('_')} for d in chosen()],ext)
        with p.open('xb') as f:f.write(data)
        status['text']=f'{len(chosen())} 件を保存   {p}'
def detail(*_):
    d=selected()
    if not d:return
    pid=d['record_id'];w=dialog('論文の詳細   /   著者とメモ',865,720)
    label(w,d['title'],14,ink,True,wraplength=790).pack(fill='x')
    label(w,bib(d),12,sea,True,wraplength=790).pack(fill='x',pady=4)
    ids=tk.StringVar(value='PMID  '+(d['pmid'] or '—')+'       DOI  '+(d['doi'] or '—'))
    tk.Entry(w,textvariable=ids,state='readonly',font=font(11),relief='flat').pack(fill='x')
    foot=frame(w);foot.pack(side='bottom',fill='x',pady=6)
    note=tk.Text(w,height=3,font=font(11),relief='flat',wrap='word');note.pack(side='bottom',fill='x');note.insert('1.0',d['note'])
    label(w,'メモ',11,dim,True).pack(side='bottom',fill='x')
    label(w,'著者の役割   /   各列をクリックして複数選択',11,dim,True).pack(fill='x',pady=6)
    a=table(w,[('順',43),('著者名',355),('責任著者',125),('共同筆頭著者',145)])
    labs=list(core.roles.values());data={x['seq']:[v for v in labs if v in x['roles'].split('、')] for x in d['authors']}
    def marks(i):return ['✓' if s in data[i] else '—' for s in labs]
    for x in d['authors']:
        i=x['seq'];a.insert('','end',iid=str(i),values=(i,x['original'],*marks(i)))
    def toggle(e):
        row=a.identify_row(e.y);col=a.identify_column(e.x)
        if row and col in ('#3','#4'):
            i=int(row);s=labs[int(col[1])-3]
            if s in data[i]:data[i].remove(s)
            else:data[i].append(s)
            a.set(row,col,marks(i)[labs.index(s)])
    a.bind('<Button-1>',toggle)
    def close():
        if (note.get('1.0','end-1c')!=d['note'] or any(set(data[x['seq']])!=set(x['roles'].split('、'))&set(labs) for x in d['authors'])) and not msg.askyesno('未保存','変更を破棄しますか？',parent=w):return
        w.destroy()
    w.protocol('WM_DELETE_WINDOW',close)
    def commit(delete=False):
        if delete and not msg.askyesno('論文を削除','DB全体をバックアップしてから、この論文を削除しますか？\n\n'+d['title'],parent=w,default='no'):return
        if delete:core.backup()
        core.edit(d,data,note.get('1.0','end-1c'),delete)
        w.destroy();reload()
        if t.exists(pid):t.selection_set(pid);t.see(pid)
        status['text']='削除しました。復元用DBは ResearchLog-Backups 内にあります。' if delete else '著者の役割とメモを保存しました'
    def raw():
        with ar.access() as c:v=c.execute('select xml from papers where record_id=?',(pid,)).fetchone()[0]
        p=dest('json' if ar.isjson(v) else 'xml',pid,w)
        if p:
            with p.open('xb') as f:f.write(v)
    def info():
        import tkinter.scrolledtext as st
        win=dialog('書誌情報・要旨・更新履歴',760,570)
        win.transient(w)
        def back():
            win.destroy();w.grab_set()
        win.protocol('WM_DELETE_WINDOW',back)
        btn(win,'戻る',back).pack(side='bottom')
        box=st.ScrolledText(win,wrap='word',font=font(11),padx=12,pady=10)
        box.pack(fill='both',expand=True)
        box.insert('end',d['title']+'\n'+bib(d)+'\n\n'+(d.get('abstract') or '要旨なし')+'\n\n')
        for author in d['authors']:
            box.insert('end',str(author['seq'])+'. '+author['original']+'  '+author['roles']+'\n'+author['affiliations']+'\n')
        with ar.access() as con:
            for rev,received,state in con.execute('select rev,received,state from versions where record_id=? order by rev desc',(pid,)):
                box.insert('end',f'\nv{rev}  {received} UTC  {state}')
                if state=='pending':
                    blob=con.execute('select xml from versions where record_id=? and rev=?',(pid,rev)).fetchone()[0]
                    box.insert('end','\n確認待ち  '+', '.join(x[0] for x in ar.parse(blob,pid)[1]))
        box.config(state='disabled')
    btn(foot,'書誌・要旨',info,tile).pack(side='left',padx=4)
    btn(foot,'削除' ,lambda:commit(True),'#A53846').pack(side='left')
    btn(foot,'原本を保存',raw,tile).pack(side='left',padx=6)
    btn(foot,'保存',commit).pack(side='right')
    btn(foot,'閉じる',close,tile).pack(side='right',padx=6)
def add(update=False):
    if not need():return
    batch=core.update_keys() if update else []
    if update and not batch:return msg.showinfo('アップデート','対象の論文がありません。')
    w=dialog('書誌情報のアップデート' if update else '論文登録',665,510)
    label(w,f'登録済みの全 {len(batch)} 件を再取得' if update else 'PMID・DOI で登録',16,ink,True).pack(fill='x')
    field=None
    if not update:
        label(w,'1行に1件。PMIDのみの行はカンマ区切りも可。既存IDは再取得します。',10).pack(fill='x')
        field=tk.Text(w,height=5,font=font(12));field.pack(fill='x',pady=5)
    else:
        label(w,'チェック・検索にかかわらず全件を確認します。著者が変わった論文は旧版を維持します。',10).pack(fill='x')
    label(w,'E-mail   /   NCBI連絡先（PMIDの場合のみ必須）').pack(fill='x')
    email=tk.Entry(w,font=font(12),textvariable=mailvar);email.pack(fill='x')
    label(w,'PMIDとメールはNCBI、DOIはCrossref・DataCiteへ送信します。',10,dim).pack(fill='x')
    import tkinter.scrolledtext as st
    foot=frame(w);foot.pack(side='bottom',fill='x')
    log=st.ScrolledText(w,height=4,font=font(10));log.pack(fill='both',expand=True,pady=6)
    q=queue.Queue();stop=threading.Event()
    def close():
        if busy:stop.set();cancel.config(text='中止中…')
        else:w.destroy()
    w.protocol('WM_DELETE_WINDOW',close)
    def go():
        global busy
        items=batch or core.keys(field.get('1.0','end'));mail=mailvar.get().strip()
        if any(p for p,_ in items) and not core.valid(mail):
            msg.showwarning('NCBI','連絡先のメールアドレスを入力してください。',parent=w);email.focus_set();return
        core.backup();busy=True;stop.clear()
        controls=[start,email]+([field] if field is not None else [])
        for ctrl in controls:ctrl.config(state='disabled')
        cancel.config(text='中止')
        log.delete('1.0','end')
        def worker():
            from collections import Counter
            stats=Counter()
            for i,(p,j) in enumerate(items,1):
                if stop.is_set():break
                try:result=core.retrieve(p,j,mail)[1]
                except Exception as e:result='失敗 '+type(e).__name__+' '+str(getattr(e,'code',''))
                stats[result]+=1
                q.put(f'{i}/{len(items)}  {p or j}   {result}\n')
            if sum(stats.values())<len(items):stats['中止・未処理']=len(items)-sum(stats.values())
            q.put(stats)
        def poll():
            global busy
            while not q.empty():
                s=q.get()
                if not isinstance(s,str):
                    busy=False
                    for ctrl in controls:ctrl.config(state='normal')
                    cancel.config(text='閉じる')
                    reload();status['text']='取得終了   全 '+str(len(rows))+' 件'
                    msg.showinfo('処理終了','\n'.join(f'{k}   {v} 件' for k,v in s.items()),parent=w);return
                log.insert('end',s);log.see('end')
            w.after(120,poll)
        threading.Thread(target=worker,daemon=True).start();poll()
    start=btn(foot,'全件アップデート開始' if update else '取得してDBに保存',go);start.pack(side='right')
    cancel=btn(foot,'閉じる',close,tile);cancel.pack(side='left')
style=ttk.Style();style.theme_use('clam')
style.configure('Treeview',fieldbackground=white,background=white,foreground=ink,font=font(11),rowheight=33,borderwidth=0)
style.configure('Treeview.Heading',font=font(10,True),background='#E5DCD1',foreground=ink,padding=5)
style.map('Treeview',background=[('selected','#EEDAD6')],foreground=[('selected',ink)])
rail=frame(r,'#B9AC9C');rail.pack(side='left',fill='y');rail.config(width=226);rail.pack_propagate(False)
side=frame(rail);side.pack(fill='both',expand=True,padx=15,pady=16)
brand=tk.Canvas(side,height=29,bg=side["bg"],bd=0,highlightthickness=0)
brand.pack(fill='x')
brand.create_polygon(0,0,29,0,0,29,fill=nav,outline='')
brand.create_text(34,14,text='R  /  L    D E S K T O P',anchor='w',fill=nav,font=font(10,True))
label(side,'ResearchLog',22,nav,True).pack(fill='x',pady=(2,8))
for s,fn in [('DB を開く',lambda:open_db('open')),('DB を保存（選択分）',save_db),('新規作成',lambda:open_db('new'))]:
    btn(side,s,fn,tile).pack(fill='x',pady=3)
dbname=label(side,'DB未選択',10,ink,wraplength=190,height=2);dbname.pack(fill='x',pady=7)
mailvar=tk.StringVar()
label(side,'E-mail   /   NCBI 連絡先',10,ink,True).pack(fill='x',pady=(0,4))
tk.Entry(side,textvariable=mailvar,font=font(11),relief='flat',fg=ink).pack(fill='x',ipady=6,pady=(0,7))
btn(side,'＋  PMID・DOI 登録',add,nav).pack(fill='x',pady=3)
btn(side,'アップデート',lambda:add(True),tile).pack(fill='x',pady=3)
label(side,'チェックした論文を出力',10,ink,True).pack(fill='x',pady=(13,5))
ex=frame(side);ex.pack(fill='x')
for ext in ('csv','json'):btn(ex,ext.upper(),lambda x=ext:export(x),tile).pack(side='left',expand=True,fill='x',padx=2)
main=frame(r);main.pack(fill='both',expand=True,padx=18,pady=14)
head=frame(main);head.pack(fill='x')
label(head,'論文業績',21,ink,True).pack(side='left')
btn(head,'詳細・編集',detail,tile).pack(side='right')
btn(head,'論文一覧を見る',html_view).pack(side='right',padx=7)
bar=frame(main);bar.pack(fill='x',pady=12);metrics=[]
for i,(name,col) in enumerate([('全論文',ink),('表示中',sea),('出力対象',sea),('除外',dim)]):
    bar.columnconfigure(i,weight=1,uniform='x');card=frame(bar,'#E7DCD0' if i==2 else white);card.grid(row=0,column=i,sticky='ew',padx=3)
    label(card,name,10,ink,True).pack(fill='x',padx=10,pady=(6,0))
    l=label(card,'0',19,col,True);l.pack(fill='x',padx=10,pady=(0,4));metrics.append(l)
line=frame(main);line.pack(fill='x',pady=(0,9))
search=tk.StringVar()
label(line,'検索',11,dim,True).pack(side='left')
tk.Entry(line,textvariable=search,font=font(12),relief='flat').pack(side='left',fill='x',expand=True,ipady=5,padx=7)
for text,action in [('全選択','all'),('全解除','none'),('検索結果のみ','only')]:
    btn(line,text,lambda m=action:bulk(m),tile).pack(side='left',padx=2)
hint=label(main,'',10,dim);hint.pack(fill='x',pady=(0,5))
status=label(main,'検索対象   タイトル・著者・雑誌・年・PMID・DOI・メモ',10,dim);status.pack(side='bottom',fill='x')
summary=label(main,'',11,sea,True,height=3,wraplength=750);summary.pack(side='bottom',fill='x')
summary.bind('<Configure>',lambda e:summary.configure(wraplength=e.width-5))
t=table(main,[('選択',54),('年',58),('雑誌',170),('タイトル',496)])
t.column('選択',anchor='center')
t.tag_configure('off',foreground='#796E68',background='#F1EDEA')
t.bind('<Button-1>',click);t.bind('<space>',lambda e:toggle(t.focus()))
t.bind('<<TreeviewSelect>>',preview);t.bind('<Double-1>',double);t.bind('<Return>',detail)
search.trace_add('write',show)
show()
r.protocol('WM_DELETE_WINDOW',lambda:None if busy else r.destroy())
if __name__=='__main__':r.mainloop()
