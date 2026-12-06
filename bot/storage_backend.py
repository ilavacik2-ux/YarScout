"""Authenticated encryption and atomic transactions for the local JSON backend."""
import base64
from contextlib import contextmanager
import fcntl
import hashlib
import hmac
import json
import os
from pathlib import Path
import tempfile


from cryptography.fernet import Fernet, InvalidToken

GROUPS = ("users", "tasks", "alerts", "blocked_sellers", "auth_codes", "admin_codes",
          "sessions", "promocodes", "audit_logs")
FORMAT = "yarscout-fernet-v1"


def atomic_write(path, content):
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as out:
        temp = Path(out.name)
        try:
            out.write(content)
            out.flush()
            os.fsync(out.fileno())
            os.replace(temp, path)
        finally:
            temp.unlink(missing_ok=True)
    fd = os.open(path.parent, os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


class StorageCipher:
    def __init__(self, *, database=False):
        key = os.environ.get("STORAGE_ENCRYPTION_KEY")
        if not key:
            filename = os.environ.get("STORAGE_KEY_FILE")
            if database and not filename:
                raise ValueError("Configure STORAGE_ENCRYPTION_KEY or STORAGE_KEY_FILE for PostgreSQL")
            path = Path(filename).expanduser() if filename else Path.home() / ".config/yarscout/storage.key"
            path.parent.mkdir(parents=True, mode=0o700, exist_ok=True)
            with open(str(path) + ".lock", "a+b") as lock:
                fcntl.flock(lock, fcntl.LOCK_EX)
                if not path.exists():
                    if database:
                        raise ValueError("STORAGE_KEY_FILE must already contain the encryption key")
                    atomic_write(path, Fernet.generate_key())
                key = path.read_bytes().strip()
        self.fernet = Fernet(key)
        self.index_key = hmac.digest(base64.urlsafe_b64decode(key), b"yarscout-lookup-v1", "sha256")

    def index(self, kind, value):
        return hmac.new(self.index_key, (kind + "\0" + str(value)).encode(), hashlib.sha256).hexdigest()

    def seal(self, value):
        return self.fernet.encrypt(json.dumps(value, ensure_ascii=False, allow_nan=False).encode())

    def open(self, token):
        try:
            raw = self.fernet.decrypt(token)
        except InvalidToken as exc:
            raise ValueError("Storage integrity check failed. Verify the encryption key and backup.") from exc
        return json.loads(raw)


def empty_state():
    return {**{group: {} for group in GROUPS}, "last_task_id": 0}


def read_state(path, cipher):
    """Return a detached snapshot and whether a legacy plaintext file needs conversion."""
    if not path.exists():
        return empty_state(), False
    data = json.loads(path.read_bytes())
    if not isinstance(data, dict):
        raise ValueError("Invalid storage file")
    legacy = "format" not in data
    if not legacy:
        if data.get("format") != FORMAT:
            raise ValueError("Unsupported storage format")
        data = cipher.open(data["ciphertext"].encode())
    if not isinstance(data, dict) or not any(k in data for k in GROUPS):
        raise ValueError("Unrecognized storage file")
    if legacy:
        # Legacy bearer tokens had no expiration. Require a fresh Telegram login.
        for group in ("sessions", "auth_codes", "admin_codes"):
            data[group] = {}
        if isinstance(data.get("audit_logs"), list):
            data["audit_logs"] = {"all": data["audit_logs"]}
    for group in GROUPS:
        if not isinstance(data.setdefault(group, {}), dict):
            raise ValueError("Invalid storage collection: " + group)
    task_ids = [int(k) for k in data["tasks"]]
    data["last_task_id"] = max([int(data.get("last_task_id", 0)), *task_ids])
    return data, legacy


def row_owner(group, key, value):
    if group in ("users", "alerts", "blocked_sellers"):
        return int(key)
    if group in ("tasks", "sessions", "auth_codes", "admin_codes"):
        return int(value["user_id"])
    return None


class FileTransaction:
    def __init__(self, data, owner, promo):
        self.data, self.owner, self.promo = data, owner, promo
        self.dirty = False

    def visible(self, group, key, value):
        return (self.owner is None or self.owner == row_owner(group, key, value)
                or (group == "promocodes" and key == self.promo))

    def get(self, group, key):
        key = str(key)
        value = self.data[group].get(key)
        if value is not None and self.visible(group, key, value):
            return value
        return None

    def values(self, group, *, owner=None):
        return [v for k, v in self.data[group].items() if self.visible(group, k, v)
                and (owner is None or row_owner(group, k, v) == owner)]

    def put(self, group, key, value):
        key = str(key)
        if not self.visible(group, key, value) or (
                key in self.data[group] and self.get(group, key) is None):
            raise PermissionError("Record belongs to another user")
        self.data[group][key] = value
        self.dirty = True

    def remove(self, group, key):
        key = str(key)
        if self.get(group, key) is None:
            return False
        del self.data[group][key]
        self.dirty = True
        return True

    def remove_for_owner(self, group, owner):
        for key, entry in list(self.data[group].items()):
            if row_owner(group, key, entry) == owner:
                self.remove(group, key)

    def purge_expired(self, group, now):
        for key, entry in list(self.data[group].items()):
            if entry["expires_at"] <= now:
                self.remove(group, key)

    def next_task_id(self):
        self.data["last_task_id"] += 1
        self.dirty = True
        return self.data["last_task_id"]


class FileBackend:
    def __init__(self, path, cipher):
        self.path, self.cipher = Path(path), cipher
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.transaction(write=True):
            pass  # Validate existing files and seal legacy data before serving requests.

    @contextmanager
    def transaction(self, owner=None, *, write=False, promo=None):
        with open(str(self.path) + ".lock", "a+b") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX if write else fcntl.LOCK_SH)
            data, legacy = read_state(self.path, self.cipher)
            tx = FileTransaction(data, owner, promo)
            yield tx
            if write and (tx.dirty or legacy):
                token = self.cipher.seal(data).decode()
                atomic_write(self.path, json.dumps({"format": FORMAT, "ciphertext": token}).encode())
