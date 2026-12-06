# EmoTune

EmoTune is a local web app for making campaign playlists. A user can set tag rules, check matching songs and their lyric evidence, review the tracks, arrange a playlist and export it as CSV.

This is the integrated version of our project. Part A's prepared data is included in the catalog, with supporting notes in `docs/`. The Part B database work is in `database/` and `data/`, the Part C backend work is in `backend/` and `tests/`, and the Part D frontend is in `web/`. Everything is already connected, so there are no separate parts to install.

## Requirements

- Python 3.10 or later
- A browser

The app uses SQLite and the Python standard library. No package installation is needed.

## Run the app

On Windows, double-click `Launch EmoTune.cmd`. Keep the terminal window open while using the app.

You can also open a terminal in this folder and run:

```sh
python -B run.py --open
```

Then go to **http://127.0.0.1:5173/** if the browser does not open automatically. Press Ctrl+C in the terminal to stop the app.

If port 5173 is already in use, try another port:

```sh
python -B run.py --port 5174 --open
```

Use `python3` instead of `python` if that is how Python is installed on your system.

## Folder structure

| File or folder       | What it contains                                                               |
| -------------------- | ------------------------------------------------------------------------------ |
| `run.py`             | Starts the integrated app and prepares the working database                    |
| `Launch EmoTune.cmd` | Windows shortcut for starting the app                                          |
| `web/`               | Frontend: HTML, CSS and JavaScript for the browser interface                   |
| `backend/`           | Code: HTTP API, campaign matching, imports and playlist operations             |
| `database/`          | Code: schemas, inpdexes, ten core queries and a query example                  |
| `data/`              | The data in the SQLite catalog, plus the original CSV file                     |
| `tests/`             | Checks for the database, backend and HTTP API                                  |
| `examples/`          | A sample import file and an example playlist CSV                               |
| `docs/`              | Shared documentation: data definitions, data model, import rules and API notes |
| `workspace/`         | Local working data created when the app runs                                   |

## Try the sample campaign

1. Open **Sample Campaign**. The catalog has 4,067 songs. The sample rules give 31 eligible tracks, 3 tracks needing review and 4,033 exclusions. Choose **All decisions** and click **Search** to see the full result.
2. Expand a track to see how the required, excluded and preferred tags were used. Click the track title for its source records, annotations and chart history.
3. To make your own campaign, enter a brief and use **Edit rules** to choose tags. You can then add matching tracks or tracks from the **Song library** to a playlist.
4. In a playlist, use **Move up** and **Move down** to change the order. Use **Review** to approve or reject a track and add a note. The order and review decisions are saved.
5. Use **Export approved as CSV** for approved tracks only, or **Export all as CSV** for every review state. The included Sample Playlist has two approved tracks. An example export is in `examples/approved_playlist.csv`.
6. To test importing, open **Imports** and choose `examples/sample.json`. Preview it and then confirm. A new working database gets one synthetic song. Importing the same file again skips it instead of adding a duplicate.

## Data storage

The included `data/catalog.db` is the seed catalog. On first launch, the app copies it to `workspace/emotune.db`. Later launches reuse that working copy, so changes made in the app are kept.

The `workspace/` database is local runtime data and is ignored by Git. If you want a separate session, start the app with your own database path:

```sh
python -B run.py --database workspace/another.db
```

## Run the checks

From the project folder, run:

```sh
python -B tests/verify_database.py
python -B -m unittest discover -s tests -p test_backend.py -v
python -B database/example.py
```

The database check should report `ok`, no foreign-key violations and 4,067 songs. The current version passes all 8 backend tests. The tests use temporary databases and do not change the included catalog.

The source platform is recorded as `legacy_unconfirmed` because it has not been independently confirmed. Lyric cues are used for screening only. We did not collect formal GEMS listening ratings.

The video demonstration link is included in the final project report.
