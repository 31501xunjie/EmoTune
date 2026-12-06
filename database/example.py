import sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def get_query(number):
    text = (ROOT / "queries.sql").read_text(encoding="utf-8")
    part = text.split(f"-- Q{number} ", 1)[1]
    return part.split("\n", 1)[1].split(";", 1)[0]


conn = sqlite3.connect(ROOT.parent / "data/catalog.db")
conn.row_factory = sqlite3.Row

songs = conn.execute(
    get_query(3), {"campaign_id": 1, "limit": 10, "offset": 0}
).fetchall()

print("Campaign candidates:")
for song in songs:
    print(dict(song))

playlist = conn.execute(get_query(7), {"playlist_id": 1}).fetchall()
print("\nSample playlist:")
for item in playlist:
    print(dict(item))

conn.close()
