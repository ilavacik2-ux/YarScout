"""Install one local administrator credential and keep the readable copy outside Git."""
import argparse
import hashlib
import hmac
import os
from pathlib import Path
import secrets
import tempfile


def private_write(path, text):
    with tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False) as output:
        try:
            output.write(text)
            output.flush()
            os.fsync(output.fileno())
            output.close()
            os.replace(output.name, path)
        finally:
            Path(output.name).unlink(missing_ok=True)


def provision(env, destination, rotate):
    lines = env.read_text().splitlines() if env.exists() else []
    values = dict(line.split("=", 1) for line in lines if "=" in line and not line.startswith("#"))
    existing = values.get("ADMIN_PASSWORD_HASH", "").strip("'")
    if existing and not rotate:
        if destination.exists():
            parts = existing.split("$")
            if len(parts) == 3:
                digest = hashlib.pbkdf2_hmac("sha256", destination.read_text().strip().encode(),
                                             parts[1].encode(), 200000).hex()
                if hmac.compare_digest(parts[2], digest):
                    return
        raise SystemExit("Хэш уже задан. Для замены используйте --rotate.")
    secret = secrets.token_urlsafe(32)
    salt = secrets.token_hex(16)
    hashed = hashlib.pbkdf2_hmac("sha256", secret.encode(), salt.encode(), 200000).hex()
    destination.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    private_write(destination, secret + "\n")
    lines = [line for line in lines if line.partition("=")[0] not in {"ADMIN_PASSWORD", "ADMIN_PASSWORD_HASH"}]
    lines.append(f"ADMIN_PASSWORD_HASH='pbkdf2_sha256${salt}${hashed}'")
    private_write(env, "\n".join(lines) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rotate", action="store_true")
    args = parser.parse_args()
    destination = Path.home() / ".config" / "yarscout" / "admin-token.txt"
    provision(Path(__file__).resolve().parents[1] / ".env", destination, args.rotate)
    print(f"Токен для /admin сохранён в {destination}")
