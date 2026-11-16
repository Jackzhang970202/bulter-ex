# -*- coding: utf-8 -*-
"""Delivery artifacts: frozen files, SHA-256 and the delivery package."""
import hashlib
import json
import os
import zipfile

from .. import config, db
from ..platform import services

ROOT = os.path.join(config.DATA, "delivery_artifacts")
PACKAGES = os.path.join(config.DATA, "delivery")


def _sha(path):
    digest = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def save_text(run_id, node_id, name, text, step_id=""):
    folder = os.path.join(ROOT, run_id, node_id or "misc")
    os.makedirs(folder, exist_ok=True)
    safe = os.path.basename(name or "output.md")
    path = os.path.join(folder, safe)
    data = str(text or "").encode("utf-8")
    with open(path, "wb") as fh:
        fh.write(data)
    artifact_id = services.uid("art_")
    db.x("INSERT INTO pf_artifacts(id,run_id,name,kind,path,bytes,created_at,"
         "step_id,node_id,sha256,media_type) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
         (artifact_id, run_id, safe, "text", path, len(data), services.now(),
          step_id or "", node_id or "", hashlib.sha256(data).hexdigest(),
          "text/markdown"))
    return db.one("SELECT * FROM pf_artifacts WHERE id=?", (artifact_id,))


def list_artifacts(run_id):
    return db.q("SELECT * FROM pf_artifacts WHERE run_id=? ORDER BY created_at",
                (run_id,))


def package(run_id, manifest=None):
    artifacts = list_artifacts(run_id)
    folder = os.path.join(PACKAGES, run_id)
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, "delivery.zip")
    entries = []
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as zf:
        for artifact in artifacts:
            source = artifact.get("path") or ""
            if not source or not os.path.isfile(source):
                continue
            name = "artifacts/%s/%s" % (artifact.get("node_id") or "misc",
                                        artifact.get("name") or "file")
            zf.write(source, name)
            entries.append({"name": name, "sha256": artifact.get("sha256")})
        body = dict(manifest or {})
        body["artifacts"] = entries
        zf.writestr("manifest.json",
                    json.dumps(body, ensure_ascii=False, indent=2))
    artifact_id = services.uid("art_")
    db.x("INSERT INTO pf_artifacts(id,run_id,name,kind,path,bytes,created_at,"
         "step_id,node_id,sha256,media_type) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
         (artifact_id, run_id, "delivery.zip", "package", path,
          os.path.getsize(path), services.now(), "", "deliver",
          _sha(path), "application/zip"))
    return db.one("SELECT * FROM pf_artifacts WHERE id=?", (artifact_id,))