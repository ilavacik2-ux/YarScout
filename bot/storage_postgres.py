"""Parameterized PostgreSQL repository with transaction-local row ownership."""
from contextlib import contextmanager
import hashlib
import json
from pathlib import Path

import psycopg

from .storage_backend import GROUPS, read_state, row_owner


class PostgresTransaction:
    def __init__(self, conn, cipher):
        self.conn, self.cipher = conn, cipher

    def key(self, group, key):
        if group == "promocodes":
            return self.cipher.index(group, key)
        return str(key)

    def decode(self, group, key, ciphertext):
        saved_group, saved_key, value = self.cipher.open(bytes(ciphertext))
        if (saved_group, saved_key) != (group, key):
            raise ValueError("Encrypted record identity mismatch")
        return value

    def get(self, group, key):
        key = self.key(group, key)
        row = self.conn.execute(
            "SELECT ciphertext FROM yarscout.records WHERE kind=%s AND record_key=%s",
            (group, key)).fetchone()
        return self.decode(group, key, row[0]) if row else None

    def values(self, group, *, owner=None):
        sql = "SELECT record_key,ciphertext FROM yarscout.records WHERE kind=%s"
        if owner is None:
            rows = self.conn.execute(sql, (group,))
        else:
            rows = self.conn.execute(sql + " AND owner_id=%s", (group, owner))
        return [self.decode(group, key, ciphertext) for key, ciphertext in rows]

    def put(self, group, key, value):
        owner = row_owner(group, key, value)
        key = self.key(group, key)
        expires = value.get("expires_at") if group in ("sessions", "admin_codes", "auth_codes") else None
        ciphertext = self.cipher.seal([group, key, value])
        self.conn.execute("""
            INSERT INTO yarscout.records (kind,record_key,owner_id,expires_at,ciphertext)
            VALUES (%s,%s,%s,%s,%s)
            ON CONFLICT (kind,record_key) DO UPDATE SET
                owner_id=excluded.owner_id, expires_at=excluded.expires_at, ciphertext=excluded.ciphertext
            """, (group, key, owner, expires, ciphertext))

    def remove(self, group, key):
        return bool(self.conn.execute(
            "DELETE FROM yarscout.records WHERE kind=%s AND record_key=%s",
            (group, self.key(group, key))).rowcount)

    def remove_for_owner(self, group, owner):
        self.conn.execute("DELETE FROM yarscout.records WHERE kind=%s AND owner_id=%s", (group, owner))

    def purge_expired(self, group, now):
        self.conn.execute("DELETE FROM yarscout.records WHERE kind=%s AND expires_at<=%s", (group, now))

    def next_task_id(self):
        return self.conn.execute("SELECT nextval('yarscout.task_id')").fetchone()[0]


class PostgresBackend:
    def __init__(self, url, cipher):
        self.url, self.cipher = url, cipher
        with self.transaction(write=True) as tx:
            checked = tx.conn.execute("""
                SELECT NOT r.rolsuper AND NOT r.rolbypassrls AND NOT r.rolinherit
                       AND c.relrowsecurity AND c.relforcerowsecurity AND c.relowner <> r.oid
                FROM pg_roles r, pg_class c
                WHERE r.rolname=session_user AND c.oid='yarscout.records'::regclass
                """).fetchone()
            if checked != (True,):
                raise ValueError("PostgreSQL requires enforced RLS and a restricted NOINHERIT app login")
            if tx.get("migration", "key-check") is None:
                tx.put("migration", "key-check", True)
        with self.transaction(owner=1) as tx:
            if tx.get("migration", "key-check") is not None:
                raise ValueError("Tenant database role can read service records")

    @contextmanager
    def transaction(self, owner=None, *, write=False, promo=None):
        with psycopg.connect(self.url) as conn:
            if not write:
                conn.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
            if owner is None:
                conn.execute("SET LOCAL ROLE yarscout_service")
            else:
                conn.execute("SET LOCAL ROLE yarscout_tenant")
                conn.execute("SELECT set_config('yarscout.owner_id', %s, true)", (str(int(owner)),))
                if promo is not None:
                    conn.execute("SELECT set_config('yarscout.promo', %s, true)",
                                 (self.cipher.index("promocodes", promo),))
            if write:
                # The same lock covers reward, redemption count, code exchange and legacy import.
                # Take it before reading under READ COMMITTED, including on separate app instances.
                conn.execute("SELECT pg_advisory_xact_lock(1532095104)")
            yield PostgresTransaction(conn, self.cipher)

    def import_file(self, path):
        path = Path(path)
        if not path.is_file():
            raise ValueError("Storage import source is missing")
        data, _ = read_state(path, self.cipher)
        if set(data).difference(GROUPS, {"last_task_id"}):
            raise ValueError("Unrecognized legacy collection; review the source before importing")
        digest = hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()
        with self.transaction(write=True) as tx:
            previous = tx.get("migration", "import")
            if previous == digest:
                return False
            if tx.conn.execute("SELECT EXISTS(SELECT FROM yarscout.records WHERE kind <> 'migration')").fetchone()[0] or previous:
                raise ValueError("Refusing to overwrite an existing PostgreSQL store")
            for group in GROUPS:
                for key, value in data[group].items():
                    tx.put(group, key, value)
            if data["last_task_id"]:
                tx.conn.execute("SELECT setval('yarscout.task_id', %s)", (data["last_task_id"],))
            tx.put("migration", "import", digest)
        return True
