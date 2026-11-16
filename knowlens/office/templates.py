# -*- coding: utf-8 -*-
"""Word template center: import, version, placeholders and instantiation."""
import hashlib
import os
import re
import shutil
import tempfile

from .. import config, db
from ..localfiles import service as localfiles
from ..platform import services
from . import service as office_service

ROOT = os.path.join(config.DATA, "office_templates")
PLACEHOLDER = re.compile(r"\{\{\s*([A-Za-z0-9_一-龥.-]+)\s*\}\}")


class TemplateError(Exception):
    def __init__(self, code, message, status=400):
        super().__init__(message)
        self.code = code
        self.message = message
        self.status = status


def _sha(path):
    digest = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _placeholders(path):
    from docx import Document
    try:
        doc = Document(path)
    except Exception as exc:
        raise TemplateError("TEMPLATE_INVALID", f"无法读取模板: {exc}")
    texts = [p.text for p in doc.paragraphs]
    for table in doc.tables:
        for row in table.rows:
            for cell in row.cells:
                texts.append(cell.text)
    found = []
    for text in texts:
        for match in PLACEHOLDER.finditer(text or ""):
            name = match.group(1)
            if name not in found:
                found.append(name)
    return found


def import_template(user_id, grant_id, path, name="", description=""):
    _, source, rel = localfiles.resolve_for_user(
        grant_id, user_id, path, "read", True)
    if os.path.splitext(source)[1].lower() != ".docx":
        raise TemplateError("TEMPLATE_UNSUPPORTED", "模板只支持 .docx")
    office_service.guard_file(source, "docx")
    name = str(name or os.path.splitext(os.path.basename(source))[0]).strip()
    if not name:
        raise TemplateError("TEMPLATE_INVALID", "模板名称不能为空")
    existing = db.one("SELECT * FROM office_templates WHERE name=?", (name,))
    template_id = existing["id"] if existing else services.uid("tpl_")
    version = int(existing["version"] or 0) + 1 if existing else 1
    folder = os.path.join(ROOT, template_id)
    os.makedirs(folder, exist_ok=True)
    target = os.path.join(folder, "v%d.docx" % version)
    shutil.copy2(source, target)
    placeholders = _placeholders(target)
    now = services.now()
    if existing:
        db.x("UPDATE office_templates SET description=?,version=?,hash=?,"
             "path=?,placeholders=?,updated_at=? WHERE id=?",
             (description or existing.get("description") or "", version,
              _sha(target), target, services.jdump(placeholders), now,
              template_id))
    else:
        db.x("INSERT INTO office_templates(id,name,description,version,hash,"
             "path,placeholders,created_by,created_at,updated_at) "
             "VALUES(?,?,?,?,?,?,?,?,?,?)",
             (template_id, name, description or "", version, _sha(target),
              target, services.jdump(placeholders), user_id, now, now))
    services.audit(user_id, "office.template.import", template_id,
                   f"{name} v{version}")
    return get_template(template_id)


def get_template(template_id):
    row = db.one("SELECT * FROM office_templates WHERE id=?", (template_id,))
    if not row:
        raise TemplateError("TEMPLATE_NOT_FOUND", "模板不存在", 404)
    row["placeholders"] = services.jload(row.get("placeholders"), [])
    return row


def list_templates():
    rows = db.q("SELECT * FROM office_templates ORDER BY updated_at DESC")
    for row in rows:
        row["placeholders"] = services.jload(row.get("placeholders"), [])
    return rows


def delete_template(template_id, user_id=""):
    row = db.one("SELECT * FROM office_templates WHERE id=?", (template_id,))
    if not row:
        raise TemplateError("TEMPLATE_NOT_FOUND", "模板不存在", 404)
    folder = os.path.join(ROOT, template_id)
    if os.path.abspath(folder).startswith(os.path.abspath(ROOT) + os.sep):
        shutil.rmtree(folder, ignore_errors=True)
    db.x("DELETE FROM office_templates WHERE id=?", (template_id,))
    services.audit(user_id, "office.template.delete", template_id,
                   row.get("name") or "")
    return {"ok": True}


def _replace_com(source, values):
    with office_service._word(source, readonly=False) as (app, doc):
        for key, value in values.items():
            found = doc.Content.Find
            found.Execute("{{" + key + "}}", False, False, False, False, False,
                          True, 1, False, str(value), 2)
        doc.Save()


def _replace_docx(source, values):
    from docx import Document
    doc = Document(source)
    wanted = {"{{" + key + "}}": str(value) for key, value in values.items()}

    def fix_paragraph(paragraph):
        for run in paragraph.runs:
            for token, value in wanted.items():
                if token in run.text:
                    run.text = run.text.replace(token, value)
        full = paragraph.text
        if any(token in full for token in wanted):
            for token, value in wanted.items():
                full = full.replace(token, value)
            if paragraph.runs:
                paragraph.runs[0].text = full
                for run in paragraph.runs[1:]:
                    run.text = ""

    for paragraph in doc.paragraphs:
        fix_paragraph(paragraph)
    for table in doc.tables:
        for row in table.rows:
            for cell in row.cells:
                for paragraph in cell.paragraphs:
                    fix_paragraph(paragraph)
    doc.save(source)


def instantiate(user_id, template_id, output_grant_id, output_path, values):
    row = get_template(template_id)
    values = values or {}
    missing = [name for name in row["placeholders"] if name not in values]
    if missing:
        raise TemplateError("TEMPLATE_FIELDS_MISSING",
                            "缺少占位符：" + ", ".join(missing))
    _, target, rel = localfiles.resolve_for_user(
        output_grant_id, user_id, output_path, "write", False)
    os.makedirs(os.path.dirname(target), exist_ok=True)
    workdir = tempfile.mkdtemp(prefix="kl_tpl_")
    temp = os.path.join(workdir, "render.docx")
    try:
        shutil.copy2(row["path"], temp)
        if office_service.com_available():
            try:
                _replace_com(temp, values)
            except Exception:
                _replace_docx(temp, values)
        else:
            _replace_docx(temp, values)
        shutil.copy2(temp, target)
    finally:
        shutil.rmtree(workdir, ignore_errors=True)
    services.audit(user_id, "office.template.render", template_id, rel)
    return {"ok": True, "path": rel, "template_id": template_id,
            "version": row["version"], "bytes": os.path.getsize(target),
            "placeholders": list(values)}