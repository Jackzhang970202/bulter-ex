# -*- coding: utf-8 -*-
"""Mirror local accounts/sessions into PostgreSQL for shared identity."""
from .. import db, pg


def _upsert(cur, sql, values):
    cur.execute(sql, values)


def sync_user(user):
    with pg.connect() as conn:
        with conn.cursor() as cur:
            _upsert(cur, """INSERT INTO id_users(id,email,name,role,active,updated_at)
                VALUES(%s,%s,%s,%s,%s,%s)
                ON CONFLICT(id) DO UPDATE SET email=EXCLUDED.email,
                name=EXCLUDED.name, role=EXCLUDED.role, active=EXCLUDED.active,
                updated_at=EXCLUDED.updated_at""",
                    (user["id"], user.get("email") or "", user.get("name") or "",
                     user.get("role") or "viewer", int(user.get("active") or 0),
                     user.get("last_login_at") or ""))


def sync_tenant(tenant):
    with pg.connect() as conn:
        with conn.cursor() as cur:
            _upsert(cur, """INSERT INTO id_tenants(id,name,updated_at)
                VALUES(%s,%s,%s) ON CONFLICT(id) DO UPDATE SET
                name=EXCLUDED.name, updated_at=EXCLUDED.updated_at""",
                    (tenant["id"], tenant.get("name") or "",
                     tenant.get("created_at") or ""))


def sync_membership(member):
    with pg.connect() as conn:
        with conn.cursor() as cur:
            _upsert(cur, """INSERT INTO id_memberships(id,tenant_id,user_id,
                role,status,updated_at) VALUES(%s,%s,%s,%s,%s,%s)
                ON CONFLICT(tenant_id,user_id) DO UPDATE SET
                role=EXCLUDED.role, status=EXCLUDED.status,
                updated_at=EXCLUDED.updated_at""",
                    (member["id"], member["tenant_id"], member["user_id"],
                     member.get("role") or "viewer",
                     member.get("status") or "active",
                     member.get("created_at") or ""))


def sync_session(session_id):
    row = db.one("SELECT * FROM auth_sessions WHERE id=?", (session_id,))
    if not row:
        return False
    with pg.connect() as conn:
        with conn.cursor() as cur:
            _upsert(cur, """INSERT INTO id_sessions(id,user_id,tenant_id,
                token_hash,device,ip,created_at,expires_at,revoked_at)
                VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s)
                ON CONFLICT(id) DO UPDATE SET revoked_at=EXCLUDED.revoked_at""",
                    (row["id"], row["user_id"], row["tenant_id"],
                     row["token_hash"], row.get("device") or "",
                     row.get("ip") or "", row.get("created_at") or "",
                     row.get("expires_at") or "", row.get("revoked_at") or ""))
    return True


def revoke_session(session_id):
    if not pg.enabled():
        return False
    with pg.connect() as conn:
        with conn.cursor() as cur:
            cur.execute("UPDATE id_sessions SET revoked_at=%s WHERE id=%s",
                        (__import__("knowlens.platform.services",
                                    fromlist=["now"]).now(), session_id))
    return True


def sync_all():
    if not pg.enabled():
        return False
    pg.ensure_schema()
    for row in db.q("SELECT * FROM pf_users"):
        sync_user(row)
    for row in db.q("SELECT * FROM auth_tenants"):
        sync_tenant(row)
    for row in db.q("SELECT * FROM auth_memberships"):
        sync_membership(row)
    for row in db.q("SELECT * FROM auth_sessions"):
        sync_session(row["id"])
    return True


def session_from_pg(token_hash):
    if not pg.enabled():
        return None
    try:
        with pg.connect() as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT * FROM id_sessions WHERE token_hash=%s "
                            "AND COALESCE(revoked_at,'')=''", (token_hash,))
                row = cur.fetchone()
                if not row:
                    return None
                cols = [desc[0] for desc in cur.description]
                return dict(zip(cols, row))
    except Exception:
        return None
