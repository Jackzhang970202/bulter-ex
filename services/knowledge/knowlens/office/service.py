# -*- coding: utf-8 -*-
"""Office document transactions.

Windows uses Microsoft Office COM for high-fidelity edit/save/PDF. Other
platforms fall back to python-docx/openpyxl/python-pptx for supported
operations; unsupported operations fail explicitly instead of silently
corrupting the document.
"""
import difflib
import hashlib
import os
import shutil
import threading
import time
import uuid
from contextlib import contextmanager

from .. import config, db
from ..localfiles import service as localfiles
from ..platform import services

BACKUP_ROOT = os.path.join(config.DATA, "office_backups")
PREVIEW_ROOT = os.path.join(config.DATA, "office_previews")
TMP_ROOT = os.path.join(config.DATA, "office_tmp")
FORMATS = {".docx": "docx", ".docm": "docx", ".xlsx": "xlsx",
           ".xlsm": "xlsx", ".pptx": "pptx", ".pptm": "pptx"}
MAX_TEXT = 20000
_LOCK = threading.Lock()
_COM = {"checked": False, "ok": False}


class OfficeError(Exception):
    def __init__(self, code, message, status=400):
        super().__init__(message)
        self.code = code
        self.message = message
        self.status = status


def init():
    for path in (BACKUP_ROOT, PREVIEW_ROOT, TMP_ROOT):
        os.makedirs(path, exist_ok=True)


def _uid(prefix):
    return prefix + uuid.uuid4().hex[:16]


def _hash_file(path):
    digest = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _audit(user_id, action, target, detail=""):
    try:
        services.audit(user_id, action, target, detail)
    except Exception:
        pass


def com_available():
    if _COM["checked"]:
        return _COM["ok"]
    _COM["checked"] = True
    try:
        import pythoncom  # noqa: F401
        import win32com.client  # noqa: F401
        _COM["ok"] = os.name == "nt"
    except Exception:
        _COM["ok"] = False
    return _COM["ok"]


@contextmanager
def _com_app(name):
    import pythoncom
    import win32com.client
    pythoncom.CoInitialize()
    app = None
    try:
        app = win32com.client.DispatchEx(name)
        try:
            app.Visible = False
        except Exception:
            pass
        try:
            app.DisplayAlerts = 0
        except Exception:
            pass
        try:
            app.AutomationSecurity = 3  # msoAutomationSecurityForceDisable
        except Exception:
            pass
        yield app
    finally:
        if app is not None:
            try:
                app.Quit()
            except Exception:
                pass
        try:
            pythoncom.CoUninitialize()
        except Exception:
            pass


@contextmanager
def _word(path, readonly=False):
    with _com_app("Word.Application") as app:
        doc = app.Documents.Open(path, ReadOnly=readonly,
                                 AddToRecentFiles=False, Visible=False)
        try:
            yield app, doc
        finally:
            try:
                doc.Close(False)
            except Exception:
                pass


@contextmanager
def _excel(path, readonly=False):
    with _com_app("Excel.Application") as app:
        wb = app.Workbooks.Open(path, ReadOnly=readonly, UpdateLinks=0)
        try:
            yield app, wb
        finally:
            try:
                wb.Close(False)
            except Exception:
                pass


@contextmanager
def _ppt(path, readonly=False):
    with _com_app("PowerPoint.Application") as app:
        prs = app.Presentations.Open(path, ReadOnly=readonly, WithWindow=False)
        try:
            yield app, prs
        finally:
            try:
                prs.Close()
            except Exception:
                pass


def _word_text(doc, limit=MAX_TEXT):
    parts = []
    count = int(doc.Paragraphs.Count)
    for i in range(1, min(count, 4000) + 1):
        text = str(doc.Paragraphs(i).Range.Text or "").replace("\r", "").replace("\x07", "")
        if text.strip():
            parts.append(text)
        if sum(len(p) for p in parts) > limit:
            break
    return "\n".join(parts)[:limit]


def _excel_text(wb, limit=MAX_TEXT):
    parts = []
    for sheet in wb.Worksheets:
        parts.append(f"[{sheet.Name}]")
        used = sheet.UsedRange
        rows = int(used.Rows.Count)
        cols = int(used.Columns.Count)
        values = used.Value
        if rows <= 1 and cols <= 1:
            continue
        if not isinstance(values, tuple):
            values = ((values,),)
        for row in values[:min(rows, 200)]:
            cells = row if isinstance(row, tuple) else (row,)
            parts.append(" | ".join("" if v is None else str(v) for v in cells))
            if sum(len(p) for p in parts) > limit:
                break
    return "\n".join(parts)[:limit]


def _ppt_text(prs, limit=MAX_TEXT):
    parts = []
    for index, slide in enumerate(prs.Slides, 1):
        parts.append(f"[第 {index} 页]")
        for shape in slide.Shapes:
            try:
                if shape.HasTextFrame and shape.TextFrame.HasText:
                    parts.append(str(shape.TextFrame.TextRange.Text))
            except Exception:
                continue
        if sum(len(p) for p in parts) > limit:
            break
    return "\n".join(parts)[:limit]


_COM_POOL = None
_COM_LOCK = threading.Lock()


def _com_init():
    try:
        import pythoncom
        pythoncom.CoInitialize()
    except Exception:
        pass


def _com_call(fn, *args, **kwargs):
    """Run Office COM work on one dedicated STA thread."""
    global _COM_POOL
    with _COM_LOCK:
        if _COM_POOL is None:
            from concurrent.futures import ThreadPoolExecutor
            _COM_POOL = ThreadPoolExecutor(max_workers=1,
                                           thread_name_prefix="office-com",
                                           initializer=_com_init)
    return _COM_POOL.submit(fn, *args, **kwargs).result()


def _read_text_com(full, fmt):
    if fmt == "docx":
        with _word(full, readonly=True) as (app, doc):
            return _word_text(doc)
    if fmt == "xlsx":
        with _excel(full, readonly=True) as (app, wb):
            return _excel_text(wb)
    if fmt == "pptx":
        with _ppt(full, readonly=True) as (app, prs):
            return _ppt_text(prs)
    raise OfficeError("OFFICE_UNSUPPORTED", "不支持的格式")


def _read_text_fallback(full, fmt):
    if fmt == "docx":
        from docx import Document
        doc = Document(full)
        parts = [p.text for p in doc.paragraphs if p.text.strip()]
        for table in doc.tables[:10]:
            for row in table.rows[:50]:
                parts.append(" | ".join(c.text for c in row.cells))
        return "\n".join(parts)[:MAX_TEXT]
    if fmt == "xlsx":
        from openpyxl import load_workbook
        wb = load_workbook(full, read_only=True, data_only=True)
        parts = []
        for sheet in wb.worksheets[:3]:
            parts.append(f"[{sheet.title}]")
            for row in sheet.iter_rows(max_row=200, values_only=True):
                parts.append(" | ".join("" if v is None else str(v) for v in row))
        return "\n".join(parts)[:MAX_TEXT]
    if fmt == "pptx":
        from pptx import Presentation
        prs = Presentation(full)
        parts = []
        for index, slide in enumerate(prs.slides, 1):
            parts.append(f"[第 {index} 页]")
            for shape in slide.shapes:
                if hasattr(shape, "text") and shape.text.strip():
                    parts.append(shape.text)
        return "\n".join(parts)[:MAX_TEXT]
    raise OfficeError("OFFICE_UNSUPPORTED", "不支持的格式")


MAX_UNCOMPRESSED = 300 * 1024 * 1024


def guard_file(full, fmt):
    """Reject macros, external links and zip bombs before opening."""
    try:
        size = os.path.getsize(full)
    except OSError:
        raise OfficeError("OFFICE_UNSUPPORTED", "文件不可读")
    if size <= 0:
        raise OfficeError("OFFICE_UNSUPPORTED", "文件为空")
    import zipfile
    try:
        with zipfile.ZipFile(full) as zf:
            infos = zf.infolist()
            names = {info.filename.lower() for info in infos}
    except zipfile.BadZipFile:
        raise OfficeError("OFFICE_UNSUPPORTED", "文件损坏或不是有效的 Office 文件")
    total = sum(info.file_size for info in infos)
    if total > MAX_UNCOMPRESSED or (size and total / size > 200):
        raise OfficeError("OFFICE_UNSUPPORTED", "疑似压缩炸弹，已拒绝")
    if any(name.endswith("vbaproject.bin") for name in names):
        raise OfficeError("OFFICE_UNSUPPORTED", "文件包含宏，已拒绝执行")
    if any(name.startswith("xl/externallinks/") for name in names):
        raise OfficeError("OFFICE_UNSUPPORTED", "文件包含外部链接，已拒绝")


def read_text(full, fmt):
    if com_available():
        try:
            return _com_call(_read_text_com, full, fmt)
        except Exception:
            pass
    return _read_text_fallback(full, fmt)


def _apply_ops_com(full, fmt, ops, track=False):
    if fmt == "docx":
        with _word(full, readonly=False) as (app, doc):
            if track:
                doc.TrackRevisions = True
            for op in ops:
                name = op.get("op")
                if name == "replace_text":
                    old = str(op.get("old") or "")
                    new = str(op.get("new") or "")
                    found = doc.Content.Find
                    # Word ignores named Find.Execute arguments in some
                    # pywin32 builds; positional order is stable:
                    # FindText, MatchCase, MatchWholeWord, MatchWildcards,
                    # MatchSoundsLike, MatchAllWordForms, Forward, Wrap,
                    # Format, ReplaceWith, Replace
                    ok = found.Execute(old, False, False, False, False, False,
                                       True, 1, False, new, 2)
                    if not ok:
                        raise OfficeError("OFFICE_UNSUPPORTED",
                                          f"未找到文本：{old[:40]}")
                elif name == "set_paragraph":
                    index = int(op.get("index") or 0)
                    if index < 1 or index > int(doc.Paragraphs.Count):
                        raise OfficeError("OFFICE_UNSUPPORTED", "段落索引越界")
                    doc.Paragraphs(index).Range.Text = str(op.get("text") or "")
                elif name == "append_paragraph":
                    doc.Content.InsertAfter("\r" + str(op.get("text") or ""))
                elif name == "insert_toc":
                    levels = int(op.get("levels") or 3)
                    doc.TablesOfContents.Add(doc.Range(0, 0), True, 1,
                                             max(1, min(levels, 9)))
                elif name == "add_bookmark":
                    bookmark = str(op.get("name") or "").strip()
                    index = int(op.get("index") or 1)
                    if not bookmark:
                        raise OfficeError("OFFICE_UNSUPPORTED", "书签名称不能为空")
                    if index < 1 or index > int(doc.Paragraphs.Count):
                        raise OfficeError("OFFICE_UNSUPPORTED", "段落索引越界")
                    doc.Bookmarks.Add(bookmark,
                                      doc.Paragraphs(index).Range)
                elif name == "add_cross_reference":
                    bookmark = str(op.get("bookmark") or "").strip()
                    index = int(op.get("index") or 1)
                    if not bookmark:
                        raise OfficeError("OFFICE_UNSUPPORTED", "缺少书签名称")
                    if index < 1 or index > int(doc.Paragraphs.Count):
                        raise OfficeError("OFFICE_UNSUPPORTED", "段落索引越界")
                    doc.Fields.Add(doc.Paragraphs(index).Range, -1,
                                   " REF " + bookmark + " \\h ")
                elif name == "add_comment":
                    index = int(op.get("index") or 0)
                    text = str(op.get("text") or "")
                    if index < 1 or index > int(doc.Paragraphs.Count):
                        raise OfficeError("OFFICE_UNSUPPORTED", "段落索引越界")
                    if not text:
                        raise OfficeError("OFFICE_UNSUPPORTED", "批注内容不能为空")
                    doc.Comments.Add(doc.Paragraphs(index).Range, text)
                else:
                    raise OfficeError("OFFICE_UNSUPPORTED", f"未知操作：{name}")
            doc.Save()
        return
    if fmt == "xlsx":
        with _excel(full, readonly=False) as (app, wb):
            for op in ops:
                name = op.get("op")
                if name == "set_cell":
                    sheet = wb.Worksheets(op.get("sheet") or 1)
                    cell = str(op.get("cell") or "A1")
                    value = op.get("value")
                    if op.get("formula"):
                        sheet.Range(cell).Formula = value
                    else:
                        sheet.Range(cell).Value = value
                elif name == "replace_text":
                    old = str(op.get("old") or "")
                    new = str(op.get("new") or "")
                    hit = False
                    for sheet in wb.Worksheets:
                        used = sheet.UsedRange
                        values = used.Value
                        if not isinstance(values, tuple):
                            values = ((values,),)
                        for r, row in enumerate(values, 1):
                            cells = row if isinstance(row, tuple) else (row,)
                            for c, value in enumerate(cells, 1):
                                if isinstance(value, str) and old in value:
                                    sheet.Cells(r, c).Value = value.replace(old, new)
                                    hit = True
                    if not hit:
                        raise OfficeError("OFFICE_UNSUPPORTED",
                                          f"未找到文本：{old[:40]}")
                else:
                    raise OfficeError("OFFICE_UNSUPPORTED", f"未知操作：{name}")
            wb.Save()
        return
    if fmt == "pptx":
        with _ppt(full, readonly=False) as (app, prs):
            for op in ops:
                name = op.get("op")
                if name == "replace_text":
                    old = str(op.get("old") or "")
                    new = str(op.get("new") or "")
                    hit = False
                    for slide in prs.Slides:
                        for shape in slide.Shapes:
                            try:
                                if shape.HasTextFrame and shape.TextFrame.HasText:
                                    text = str(shape.TextFrame.TextRange.Text)
                                    if old in text:
                                        shape.TextFrame.TextRange.Text = text.replace(old, new)
                                        hit = True
                            except Exception:
                                continue
                    if not hit:
                        raise OfficeError("OFFICE_UNSUPPORTED",
                                          f"未找到文本：{old[:40]}")
                elif name == "set_shape_text":
                    slide = prs.Slides(int(op.get("slide") or 1))
                    shape = slide.Shapes(int(op.get("shape") or 1))
                    shape.TextFrame.TextRange.Text = str(op.get("text") or "")
                else:
                    raise OfficeError("OFFICE_UNSUPPORTED", f"未知操作：{name}")
            prs.Save()
        return
    raise OfficeError("OFFICE_UNSUPPORTED", "不支持的格式")


def _apply_ops_fallback(full, fmt, ops):
    if fmt == "docx":
        from docx import Document
        doc = Document(full)
        for op in ops:
            name = op.get("op")
            if name == "replace_text":
                old = str(op.get("old") or "")
                new = str(op.get("new") or "")
                hit = False
                for para in doc.paragraphs:
                    for run in para.runs:
                        if old in run.text:
                            run.text = run.text.replace(old, new)
                            hit = True
                for table in doc.tables:
                    for row in table.rows:
                        for cell in row.cells:
                            for para in cell.paragraphs:
                                for run in para.runs:
                                    if old in run.text:
                                        run.text = run.text.replace(old, new)
                                        hit = True
                if not hit:
                    raise OfficeError("OFFICE_UNSUPPORTED",
                                      "文本跨 run，需安装 Office 才能保格式替换")
            elif name == "set_paragraph":
                index = int(op.get("index") or 0)
                if index < 1 or index > len(doc.paragraphs):
                    raise OfficeError("OFFICE_UNSUPPORTED", "段落索引越界")
                doc.paragraphs[index - 1].text = str(op.get("text") or "")
            elif name == "append_paragraph":
                doc.add_paragraph(str(op.get("text") or ""))
            else:
                raise OfficeError("OFFICE_UNSUPPORTED", f"未知操作：{name}")
        doc.save(full)
        return
    if fmt == "xlsx":
        from openpyxl import load_workbook
        wb = load_workbook(full)
        for op in ops:
            if op.get("op") == "set_cell":
                ws = wb[op.get("sheet")] if op.get("sheet") in wb.sheetnames else wb.active
                ws[str(op.get("cell") or "A1")] = op.get("value")
            elif op.get("op") == "replace_text":
                old = str(op.get("old") or "")
                new = str(op.get("new") or "")
                hit = False
                for ws in wb.worksheets:
                    for row in ws.iter_rows():
                        for cell in row:
                            if isinstance(cell.value, str) and old in cell.value:
                                cell.value = cell.value.replace(old, new)
                                hit = True
                if not hit:
                    raise OfficeError("OFFICE_UNSUPPORTED",
                                      f"未找到文本：{old[:40]}")
            else:
                raise OfficeError("OFFICE_UNSUPPORTED", f"未知操作：{op.get('op')}")
        wb.save(full)
        return
    if fmt == "pptx":
        from pptx import Presentation
        prs = Presentation(full)
        for op in ops:
            if op.get("op") == "replace_text":
                old = str(op.get("old") or "")
                new = str(op.get("new") or "")
                hit = False
                for slide in prs.slides:
                    for shape in slide.shapes:
                        if hasattr(shape, "text") and old in shape.text:
                            shape.text = shape.text.replace(old, new)
                            hit = True
                if not hit:
                    raise OfficeError("OFFICE_UNSUPPORTED",
                                      f"未找到文本：{old[:40]}")
            elif op.get("op") == "set_shape_text":
                slide = prs.slides[int(op.get("slide") or 1) - 1]
                shape = slide.shapes[int(op.get("shape") or 1) - 1]
                shape.text = str(op.get("text") or "")
            else:
                raise OfficeError("OFFICE_UNSUPPORTED", f"未知操作：{op.get('op')}")
        prs.save(full)
        return
    raise OfficeError("OFFICE_UNSUPPORTED", "不支持的格式")


def _apply_ops(full, fmt, ops, track=False):
    if com_available():
        _com_call(_apply_ops_com, full, fmt, ops, track)
    else:
        _apply_ops_fallback(full, fmt, ops)


def _diff(before, after):
    lines = list(difflib.unified_diff(before.splitlines(), after.splitlines(),
                                      fromfile="before", tofile="after",
                                      lineterm=""))
    return lines[:400]


def _document(doc_id, user_id):
    row = db.one("SELECT * FROM office_documents WHERE id=? AND user_id=?",
                 (doc_id, user_id))
    if not row:
        raise OfficeError("OFFICE_UNSUPPORTED", "文档不存在", 404)
    return row


def _upsert_document(user_id, grant, full, rel, fmt):
    digest = _hash_file(full)
    row = db.one("SELECT * FROM office_documents WHERE grant_id=? AND path=?",
                 (grant["id"], rel))
    now = services.now()
    if row:
        if row.get("hash") != digest:
            db.x("UPDATE office_documents SET hash=?,bytes=?,updated_at=?,"
                 "current_version=current_version+1 WHERE id=?",
                 (digest, os.path.getsize(full), now, row["id"]))
            row = _document(row["id"], user_id)
        return row
    doc_id = _uid("doc_")
    db.x("INSERT INTO office_documents(id,user_id,grant_id,path,format,"
         "current_version,hash,bytes,created_at,updated_at) "
         "VALUES(?,?,?,?,?,?,?,?,?,?)",
         (doc_id, user_id, grant["id"], rel, fmt, 1, digest,
          os.path.getsize(full), now, now))
    return _document(doc_id, user_id)


def open_document(user_id, grant_id, path):
    grant, full, rel = localfiles.resolve_for_user(grant_id, user_id, path,
                                                   "read", True)
    ext = os.path.splitext(full)[1].lower()
    fmt = FORMATS.get(ext)
    if not fmt:
        raise OfficeError("OFFICE_UNSUPPORTED", "只支持 docx/xlsx/pptx")
    guard_file(full, fmt)
    with _LOCK:
        row = _upsert_document(user_id, grant, full, rel, fmt)
    text = read_text(full, fmt)
    return {"document": row, "preview": text, "hash": row["hash"],
            "bytes": row["bytes"], "format": fmt,
            "has_com": com_available()}


def document_text(doc_id, user_id):
    row = _document(doc_id, user_id)
    _, full, _ = localfiles.resolve_for_user(row["grant_id"], user_id,
                                             row["path"], "read", True)
    return {"document": row, "preview": read_text(full, row["format"])}


def create_changeset(doc_id, user_id, ops, preview=True):
    row = _document(doc_id, user_id)
    ops = ops or []
    if not isinstance(ops, list) or not ops:
        raise OfficeError("OFFICE_UNSUPPORTED", "变更集不能为空")
    if len(ops) > 1000:
        raise OfficeError("OFFICE_UNSUPPORTED", "单次变更过多")
    changeset_id = _uid("ch_")
    summary = "; ".join(str(op.get("op")) for op in ops)[:500]
    diff_lines = []
    preview_text = ""
    if preview:
        grant, full, rel = localfiles.resolve_for_user(
            row["grant_id"], user_id, row["path"], "read", True)
        guard_file(full, row["format"])
        before = read_text(full, row["format"])
        os.makedirs(TMP_ROOT, exist_ok=True)
        tmp = os.path.join(TMP_ROOT, f"{changeset_id}{os.path.splitext(full)[1]}")
        shutil.copy2(full, tmp)
        try:
            _apply_ops(tmp, row["format"], ops)
            after = read_text(tmp, row["format"])
            diff_lines = _diff(before, after)
            preview_text = after
        finally:
            if os.path.exists(tmp):
                os.remove(tmp)
    db.x("INSERT INTO office_changesets(id,document_id,base_version,status,ops,"
         "summary,diff,created_by,created_at,committed_at) "
         "VALUES(?,?,?,?,?,?,?,?,?,?)",
         (changeset_id, doc_id, row["current_version"], "preview", services.jdump(ops),
          summary, "\n".join(diff_lines), user_id, services.now(), ""))
    return {"changeset": _changeset(changeset_id, user_id),
            "preview": preview_text, "diff": diff_lines}


def _changeset(changeset_id, user_id):
    row = db.one("SELECT * FROM office_changesets WHERE id=?",
                 (changeset_id,))
    if not row:
        raise OfficeError("OFFICE_UNSUPPORTED", "变更集不存在", 404)
    _document(row["document_id"], user_id)
    row["ops"] = services.jload(row.get("ops"), [])
    row["rejected"] = services.jload(row.get("rejected"), [])
    return row


def commit_changeset(doc_id, user_id, changeset_id, expected_hash="",
                     selected=None, track=False):
    row = _document(doc_id, user_id)
    change = _changeset(changeset_id, user_id)
    if change["document_id"] != doc_id:
        raise OfficeError("OFFICE_UNSUPPORTED", "变更集不属于该文档")
    if change["status"] in ("committed", "partial"):
        return {"ok": True, "changeset": change, "idempotent": True}
    ops = change["ops"]
    rejected = []
    if selected is not None:
        try:
            indices = {int(index) for index in selected}
        except (TypeError, ValueError):
            raise OfficeError("OFFICE_UNSUPPORTED", "变更索引必须是整数")
        if not indices:
            raise OfficeError("OFFICE_UNSUPPORTED", "至少接受一条变更")
        if any(index < 0 or index >= len(ops) for index in indices):
            raise OfficeError("OFFICE_UNSUPPORTED", "变更索引越界")
        rejected = [op for index, op in enumerate(ops)
                    if index not in indices]
        ops = [op for index, op in enumerate(ops) if index in indices]
    grant, full, rel = localfiles.resolve_for_user(
        row["grant_id"], user_id, row["path"], "write", True)
    guard_file(full, row["format"])
    current_hash = _hash_file(full)
    if expected_hash and current_hash != expected_hash:
        raise OfficeError("OFFICE_VERSION_CONFLICT", "文件已被外部修改", 409)
    before = read_text(full, row["format"])
    backup_dir = os.path.join(BACKUP_ROOT, doc_id)
    os.makedirs(backup_dir, exist_ok=True)
    version = int(row["current_version"] or 1) + 1
    backup = os.path.join(backup_dir,
                          f"v{version}_{current_hash[:12]}_{os.path.basename(full)}")
    shutil.copy2(full, backup)
    version_id = _uid("ov_")
    db.x("INSERT INTO office_versions(id,document_id,version,backup_path,hash,"
         "bytes,created_by,reason,created_at) VALUES(?,?,?,?,?,?,?,?,?)",
         (version_id, doc_id, version, backup, current_hash,
          os.path.getsize(full), user_id, change["summary"], services.now()))
    try:
        with _LOCK:
            _apply_ops(full, row["format"], ops, bool(track))
        after = read_text(full, row["format"])
        new_hash = _hash_file(full)
        status = "partial" if rejected else "committed"
        db.x("UPDATE office_documents SET current_version=?,hash=?,bytes=?,"
             "updated_at=? WHERE id=?",
             (version, new_hash, os.path.getsize(full), services.now(), doc_id))
        db.x("UPDATE office_changesets SET status=?,diff=?,rejected=?,"
             "committed_at=? WHERE id=?",
             (status, "\n".join(_diff(before, after)),
              services.jdump(rejected), services.now(), changeset_id))
        _audit(user_id, "office.commit", rel, f"{doc_id}:{changeset_id}")
        return {"ok": True, "document": _document(doc_id, user_id),
                "changeset": _changeset(changeset_id, user_id),
                "version_id": version_id, "diff": _diff(before, after),
                "rejected": rejected, "hash": new_hash}
    except Exception as exc:
        try:
            shutil.copy2(backup, full)
        except Exception:
            pass
        raise OfficeError("OFFICE_VALIDATE_FAILED", f"提交失败，已回滚：{exc}", 500)


def list_revisions(doc_id, user_id):
    """List Word tracked revisions (other formats return an empty list)."""
    row = _document(doc_id, user_id)
    _, full, _ = localfiles.resolve_for_user(row["grant_id"], user_id,
                                             row["path"], "read", True)
    if row["format"] != "docx" or not com_available():
        return {"count": 0, "items": [], "tracked": False}
    return _com_call(_list_revisions_com, full)


def _list_revisions_com(full):
    with _word(full, readonly=True) as (app, doc):
        revisions = doc.Revisions
        count = int(revisions.Count)
        items = []
        for index in range(1, min(count, 200) + 1):
            item = revisions(index)
            try:
                text = str(item.Range.Text or "")
            except Exception:
                text = ""
            items.append({"index": index,
                          "type": int(getattr(item, "Type", 0) or 0),
                          "author": str(getattr(item, "Author", "") or ""),
                          "text": text[:300]})
        comments = []
        try:
            collection = doc.Comments
            comment_count = int(collection.Count)
            for index in range(1, min(comment_count, 200) + 1):
                comment = collection(index)
                try:
                    scope = str(comment.Scope.Text or "")
                except Exception:
                    scope = ""
                comments.append({
                    "index": index,
                    "author": str(getattr(comment, "Author", "") or ""),
                    "text": str(getattr(comment.Range, "Text", "") or "")[:300],
                    "scope": scope[:300]})
        except Exception:
            comment_count = 0
    return {"count": count, "items": items, "tracked": True,
            "comment_count": comment_count, "comments": comments}


def structure(doc_id, user_id):
    """Word document structure: TOC, bookmarks, fields, comments, revisions."""
    row = _document(doc_id, user_id)
    if row["format"] != "docx":
        raise OfficeError("OFFICE_UNSUPPORTED", "只有 Word 文档支持结构读取")
    _, full, rel = localfiles.resolve_for_user(row["grant_id"], user_id,
                                               row["path"], "read", True)
    if not com_available():
        return {"path": rel, "engine": "fallback", "com": False}
    return _com_call(_structure_com, full, rel)


def _structure_com(full, rel):
    with _word(full, readonly=True) as (app, doc):
        data = {
            "path": rel, "engine": "com", "com": True,
            "paragraphs": int(doc.Paragraphs.Count),
            "tables": int(doc.Tables.Count),
            "sections": int(doc.Sections.Count),
            "toc": int(doc.TablesOfContents.Count),
            "bookmarks": int(doc.Bookmarks.Count),
            "fields": int(doc.Fields.Count),
            "comments": int(doc.Comments.Count),
            "revisions": int(doc.Revisions.Count),
            "words": int(doc.Words.Count),
        }
    return data


def _resolve_com(full, action):
    with _word(full, readonly=False) as (app, doc):
        try:
            doc.Activate()
        except Exception:
            pass
        try:
            if action == "accept":
                doc.Revisions.AcceptAll()
            else:
                doc.Revisions.RejectAll()
        except Exception:
            # Headless Word can report "window inactive" for AcceptAll;
            # resolving revision by revision works without activating.
            revisions = doc.Revisions
            for index in range(int(revisions.Count), 0, -1):
                item = revisions(index)
                if action == "accept":
                    item.Accept()
                else:
                    item.Reject()
        doc.Save()


def resolve_revisions(doc_id, user_id, action):
    """Accept or reject all tracked revisions, keeping a versioned backup."""
    row = _document(doc_id, user_id)
    if row["format"] != "docx":
        raise OfficeError("OFFICE_UNSUPPORTED", "只有 Word 文档支持修订")
    if not com_available():
        raise OfficeError("OFFICE_UNSUPPORTED", "需要安装 Microsoft Word")
    if action not in ("accept", "reject"):
        raise OfficeError("OFFICE_UNSUPPORTED", "action 只能是 accept/reject")
    _, full, rel = localfiles.resolve_for_user(row["grant_id"], user_id,
                                               row["path"], "write", True)
    guard_file(full, row["format"])
    with _LOCK:
        current_hash = _hash_file(full)
        backup_dir = os.path.join(BACKUP_ROOT, doc_id)
        os.makedirs(backup_dir, exist_ok=True)
        version = int(row["current_version"] or 1) + 1
        backup = os.path.join(
            backup_dir,
            f"v{version}_{current_hash[:12]}_{os.path.basename(full)}")
        shutil.copy2(full, backup)
        db.x("INSERT INTO office_versions(id,document_id,version,backup_path,"
             "hash,bytes,created_by,reason,created_at) "
             "VALUES(?,?,?,?,?,?,?,?,?)",
             (_uid("ov_"), doc_id, version, backup, current_hash,
              os.path.getsize(full), user_id, "resolve revisions " + action,
              services.now()))
        _com_call(_resolve_com, full, action)
        new_hash = _hash_file(full)
        db.x("UPDATE office_documents SET current_version=?,hash=?,bytes=?,"
             "updated_at=? WHERE id=?",
             (version, new_hash, os.path.getsize(full), services.now(), doc_id))
    _audit(user_id, "office.revisions." + action, rel, doc_id)
    return {"ok": True, "action": action, "document": _document(doc_id, user_id),
            "hash": new_hash}


def list_versions(doc_id, user_id):
    _document(doc_id, user_id)
    rows = db.q("SELECT * FROM office_versions WHERE document_id=? "
                "ORDER BY version DESC LIMIT 100", (doc_id,))
    for row in rows:
        row.pop("backup_path", None)
    return {"items": rows}


def rollback(doc_id, user_id, version_id):
    row = _document(doc_id, user_id)
    version = db.one("SELECT * FROM office_versions WHERE id=? AND document_id=?",
                     (version_id, doc_id))
    if not version or not os.path.isfile(version.get("backup_path") or ""):
        raise OfficeError("OFFICE_UNSUPPORTED", "版本不存在", 404)
    grant, full, rel = localfiles.resolve_for_user(
        row["grant_id"], user_id, row["path"], "write", True)
    backup_dir = os.path.join(BACKUP_ROOT, doc_id)
    os.makedirs(backup_dir, exist_ok=True)
    current_hash = _hash_file(full)
    version_no = int(row["current_version"] or 1) + 1
    backup = os.path.join(backup_dir,
                          f"v{version_no}_{current_hash[:12]}_{os.path.basename(full)}")
    shutil.copy2(full, backup)
    db.x("INSERT INTO office_versions(id,document_id,version,backup_path,hash,"
         "bytes,created_by,reason,created_at) VALUES(?,?,?,?,?,?,?,?,?)",
         (_uid("ov_"), doc_id, version_no, backup, current_hash,
          os.path.getsize(full), user_id, f"rollback {version_id}",
          services.now()))
    shutil.copy2(version["backup_path"], full)
    db.x("UPDATE office_documents SET current_version=?,hash=?,bytes=?,"
         "updated_at=? WHERE id=?",
         (version_no, _hash_file(full), os.path.getsize(full),
          services.now(), doc_id))
    _audit(user_id, "office.rollback", rel, version_id)
    return {"ok": True, "document": _document(doc_id, user_id)}


def export_pdf(doc_id, user_id):
    row = _document(doc_id, user_id)
    grant, full, rel = localfiles.resolve_for_user(
        row["grant_id"], user_id, row["path"], "read", True)
    if not com_available():
        raise OfficeError("OFFICE_UNSUPPORTED", "PDF 导出需要 Windows Office")
    out = os.path.join(PREVIEW_ROOT, f"{doc_id}.pdf")
    os.makedirs(PREVIEW_ROOT, exist_ok=True)
    with _LOCK:
        if row["format"] == "docx":
            with _word(full, readonly=True) as (app, doc):
                doc.ExportAsFixedFormat(OutputFileName=out, ExportFormat=17)
        elif row["format"] == "xlsx":
            with _excel(full, readonly=True) as (app, wb):
                wb.ExportAsFixedFormat(0, out)
        elif row["format"] == "pptx":
            with _ppt(full, readonly=True) as (app, prs):
                prs.SaveAs(out, 32)
        else:
            raise OfficeError("OFFICE_UNSUPPORTED", "不支持的格式")
    return {"path": out, "name": os.path.basename(out),
            "bytes": os.path.getsize(out),
            "download": f"/api/office/{doc_id}/preview.pdf"}


def _doc_paths(doc_id, user_id):
    row = _document(doc_id, user_id)
    _, full, _ = localfiles.resolve_for_user(row["grant_id"], user_id,
                                             row["path"], "read", True)
    return row, full