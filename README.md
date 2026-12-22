# ResearchLog

A Windows desktop app for managing publication records in a local SQLite database. Import papers by PMID or DOI, track author roles, and create a publication list for a CV, grant application, or annual report.

**Windows · Python 3.11+ · Japanese interface**

[Download ResearchLog for Windows](https://github.com/musaibou/ResearchLog/releases/latest) · [日本語ガイド](#日本語ガイド)

![Browser preview of 82 publications with search and print controls](screenshots/library.webp)

## Quick start

1. Download the desktop ZIP from [Releases](https://github.com/musaibou/ResearchLog/releases/latest) and extract all files.
2. Install [Python for Windows](https://www.python.org/downloads/windows/) with Tk and SQLite. No additional packages are required.
3. Double-click `Start.cmd`. Choose **新規作成** to create a database or **DB を開く** to open a ResearchLog database.
4. Add PMIDs or DOIs, one per line. Enter a contact email for PubMed requests.
5. Select papers and preview them in your browser or export a separate SQLite database, CSV, or JSON file.

## Working with publication lists

- Double-click a record to review its abstract, mark corresponding and co-first authors, or add a note.
- All records start checked. Search only changes which rows you see. Click **検索結果のみ** to select just the matching papers.
- Edits affect the open database directly. Exporting a selection keeps the original database open.
- Refreshing metadata covers the entire database. ResearchLog retains source records in PubMed XML or Crossref/DataCite JSON.

## Screenshots

### Start a publication database

Create a new database or open an existing one. The counters show how many papers are visible, selected for export, or excluded.

![ResearchLog desktop before opening a database](screenshots/workspace.webp)

### Import by PMID or DOI

Paste one identifier per line. For PubMed requests, enter your own contact email.

![Registration dialog with a sample PMID and masked email](screenshots/import.webp)

### Record author roles

Click the corresponding author and co-first author columns to mark multiple authors. Use the note field for your own records.

![Author editor with two corresponding authors and two co-first authors](screenshots/authors.webp)

## Privacy

PMIDs and your contact email are sent to NCBI. DOI lookups use Crossref or DataCite. Local files are unencrypted. SQLite exports include source history, and SQLite, CSV, and JSON exports include notes and author roles. Check the contents before sharing. Keep databases and backups outside the source folder.

## 日本語ガイド

ResearchLog は、論文業績を手元の SQLite で管理する Windows アプリです。全業績をまとめたマスターから、申請書や年次報告に必要な論文だけを選んで出力できます。

1. ZIP をすべて展開し、`Start.cmd` をダブルクリックします。Python 3.11 以降が必要です。
2. 「新規作成」で空の DB を作り、PMID または DOI を登録します。既存の ResearchLog DB は「DB を開く」で選べます。
3. 論文をダブルクリックすると、責任著者・共同筆頭著者の指定やメモの編集ができます。
4. 例えば、年で検索して「検索結果のみ」を押すと、その年の業績だけを選択できます。「論文一覧を見る」で内容を確認し、必要に応じて別の DB、CSV、JSON に保存します。

**検索だけでは、非表示の論文もチェックが入っていれば出力されます。** チェックを外しても元の論文は残ります。「アップデート」は全件が対象です。

共有前にメモや原本の履歴をご確認ください。バックアップの復元方法やデータの送信先は[操作説明](README.txt)をご覧ください。

## License

[MIT](LICENSE) · Copyright (c) 2026 Yoshihiro Shimizu
