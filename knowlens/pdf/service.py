# -*- coding: utf-8 -*-
"""Merge, split, rotate and reorder PDF pages inside a local grant."""
import io
import os

from ..localfiles import service as localfiles

MAX_PAGES = 5000


class PdfError(Exception):
    def __init__(self, code, message, status=400):
        super().__init__(message)
        self.code = code
        self.message = message
        self.status = status


def _resolve(grant_id, user_id, path, mode="read", must_exist=True):
    try:
        _, full, rel = localfiles.resolve_for_user(
            grant_id, user_id, path, mode, must_exist)
    except localfiles.LocalFileError as exc:
        raise PdfError(exc.code, exc.message, getattr(exc, "status", 400))
    return full, rel


def _reader(path):
    from pypdf import PdfReader
    try:
        return PdfReader(path)
    except Exception as exc:
        raise PdfError("PDF_INVALID", f"无法读取 PDF: {exc}")


def parse_pages(spec, total):
    """Parse ``1-3,5`` into zero-based page indexes."""
    total = int(total)
    indexes = []
    for part in str(spec or "").replace("，", ",").split(","):
        part = part.strip()
        if not part:
            continue
        if "-" in part:
            start, end = part.split("-", 1)
            try:
                start, end = int(start), int(end)
            except ValueError:
                raise PdfError("PDF_PAGE_INVALID", "页范围格式错误: " + part)
        else:
            try:
                start = end = int(part)
            except ValueError:
                raise PdfError("PDF_PAGE_INVALID", "页范围格式错误: " + part)
        if start < 1 or end < start or end > total:
            raise PdfError("PDF_PAGE_INVALID", f"页范围越界: {part}")
        indexes.extend(range(start - 1, end))
    if not indexes:
        raise PdfError("PDF_PAGE_INVALID", "请提供页码")
    if len(indexes) > MAX_PAGES:
        raise PdfError("PDF_PAGE_INVALID", "页数过多")
    return indexes


def info(grant_id, user_id, path):
    full, rel = _resolve(grant_id, user_id, path)
    reader = _reader(full)
    return {"path": rel, "pages": len(reader.pages),
            "bytes": os.path.getsize(full)}


def merge(grant_id, user_id, paths, output):
    if not isinstance(paths, list) or len(paths) < 2:
        raise PdfError("PDF_INVALID", "至少需要两个 PDF")
    from pypdf import PdfWriter
    writer = PdfWriter()
    total = 0
    for path in paths:
        full, _ = _resolve(grant_id, user_id, path)
        reader = _reader(full)
        total += len(reader.pages)
        if total > MAX_PAGES:
            raise PdfError("PDF_PAGE_INVALID", "页数过多")
        for page in reader.pages:
            writer.add_page(page)
    return _save(writer, grant_id, user_id, output, total)


def split(grant_id, user_id, path, pages, output):
    full, rel = _resolve(grant_id, user_id, path)
    reader = _reader(full)
    indexes = parse_pages(pages, len(reader.pages))
    from pypdf import PdfWriter
    writer = PdfWriter()
    for index in indexes:
        writer.add_page(reader.pages[index])
    data = _save(writer, grant_id, user_id, output, len(indexes))
    data["source"] = rel
    data["pages"] = indexes
    return data


def rotate(grant_id, user_id, path, pages, degrees, output):
    full, rel = _resolve(grant_id, user_id, path)
    reader = _reader(full)
    indexes = set(parse_pages(pages, len(reader.pages)))
    degrees = int(degrees or 90)
    if degrees % 90 != 0:
        raise PdfError("PDF_INVALID", "旋转角度必须是 90 的倍数")
    from pypdf import PdfWriter
    writer = PdfWriter()
    for index, page in enumerate(reader.pages):
        if index in indexes:
            page.rotate(degrees)
        writer.add_page(page)
    data = _save(writer, grant_id, user_id, output, len(reader.pages))
    data["source"] = rel
    return data


def delete_pages(grant_id, user_id, path, pages, output):
    full, rel = _resolve(grant_id, user_id, path)
    reader = _reader(full)
    total = len(reader.pages)
    drop = set(parse_pages(pages, total))
    keep = [index for index in range(total) if index not in drop]
    if not keep:
        raise PdfError("PDF_PAGE_INVALID", "不能删除全部页面")
    from pypdf import PdfWriter
    writer = PdfWriter()
    for index in keep:
        writer.add_page(reader.pages[index])
    data = _save(writer, grant_id, user_id, output, len(keep))
    data["source"] = rel
    return data


def ocr(grant_id, user_id, path, pages="", limit=20):
    """OCR a PDF or image through the configured vision model."""
    from .. import ingest
    full, rel = _resolve(grant_id, user_id, path)
    ext = os.path.splitext(full)[1].lower()
    results = []
    if ext == ".pdf":
        import pypdfium2 as pdfium
        document = pdfium.PdfDocument(full)
        total = len(document)
        indexes = parse_pages(pages, total) if pages else list(range(
            min(total, limit)))
        if len(indexes) > limit:
            raise PdfError("PDF_PAGE_INVALID", f"一次最多 OCR {limit} 页")
        for index in indexes:
            page = document[index]
            image = page.render(scale=2.0).to_pil()
            buffer = io.BytesIO()
            image.save(buffer, format="PNG")
            text = ingest.vision_ocr_image(buffer.getvalue())
            results.append({"page": index + 1, "text": text})
    elif ext in (".png", ".jpg", ".jpeg", ".webp", ".bmp"):
        with open(full, "rb") as fh:
            text = ingest.vision_ocr_image(fh.read())
        results.append({"page": 1, "text": text})
    else:
        raise PdfError("PDF_UNSUPPORTED", "只支持 PDF 或常见图片格式")
    return {"path": rel, "pages": len(results), "results": results}


def _save(writer, grant_id, user_id, output, pages):
    if not output:
        raise PdfError("PDF_INVALID", "请提供输出路径")
    full, rel = _resolve(grant_id, user_id, output, "write", False)
    os.makedirs(os.path.dirname(full), exist_ok=True)
    tmp = full + ".tmp"
    try:
        with open(tmp, "wb") as fh:
            writer.write(fh)
        os.replace(tmp, full)
    except Exception as exc:
        try:
            os.remove(tmp)
        except OSError:
            pass
        raise PdfError("PDF_WRITE_FAILED", f"写入失败: {exc}")
    return {"ok": True, "path": rel, "pages": pages,
            "bytes": os.path.getsize(full)}