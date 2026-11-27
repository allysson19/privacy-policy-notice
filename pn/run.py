"""Ponto de entrada: python3 run.py [--port 8000] [--db privacy.db]"""
import argparse

from app.db import AcceptanceRepository, Database, SettingsRepository, UserRepository
from app.server import make_server
from app.service import PrivacyNoticeService


def build_service(db: Database) -> PrivacyNoticeService:
    return PrivacyNoticeService(UserRepository(db), SettingsRepository(db), AcceptanceRepository(db))


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--db", default="privacy.db")
    args = parser.parse_args()

    db = Database(args.db)
    db.init()
    server = make_server(build_service(db), port=args.port)
    print(f"Site:  http://localhost:{args.port}/\nAdmin: http://localhost:{args.port}/admin")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nEncerrado.")


if __name__ == "__main__":
    main()
