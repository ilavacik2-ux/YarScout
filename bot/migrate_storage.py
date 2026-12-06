"""With the bot stopped, import a JSON store into an empty PostgreSQL database."""
import argparse
import os

from .storage_backend import StorageCipher
from .storage_postgres import PostgresBackend


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source")
    args = parser.parse_args()
    db = PostgresBackend(os.environ["DATABASE_URL"], StorageCipher(database=True))
    changed = db.import_file(args.source)
    print("Import committed." if changed else "This snapshot has already been imported.")


if __name__ == "__main__":
    main()
