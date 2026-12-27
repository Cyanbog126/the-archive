# For whoever changes the program, person or agent

A single program in Python (3.10+, standard library only) that serves one page to the browser of the same computer, and to phones the user lets in. It has to run on Windows; tests also run on macOS and Linux.

## Rules

1. **Folders of the user are only read, with one exception.** Nothing in `scan.py`, `nfo.py`, `pictures.py`, `subtitles.py`, `measure.py` or `media.py` opens a file for writing; `tests/test_library.py` checks that a scan changes
   nothing. The exception is `rename.py`: it gives files another name in the same folder, only for the films he ticked in a list that showed exactly that. It writes down first what it will do, never takes the place
   of another file, renames a film with what belongs to it (`FOLLOWS`: subtitles, sound, NFO, pictures; not notes of the user) or not at all, and can take it back
   as long as the film is still the same file (size and time of change). It moves, writes and deletes nothing. `tests/test_rename.py` checks that the library is the same afterwards, and the
   disk the same after taking it back.
2. **No code goes to a web site unless the user ticked it.** A new site is off for a newcomer (`online=True, on=False`), and its robots.txt has to allow the pages it reads. The browser fetches covers and sample pictures from the servers of the makers; the page asks no other host (`tests/test_page.py`).
3. **This computer, and phones the user let in.** `desk.py` listens on 127.0.0.1 and may do everything. `phones.py` listens on the network only while the user has it open, knows a phone
   by a cookie it got for a code, and answers what the base class in `server.py` answers: looking, playing, marking, handing links over. So nothing that changes a setting, renames a file or names a folder may go
   into `server.py`. On a NAS (`SHELF_SERVER=1`, the Dockerfile sets it) `remote.py` stands in for `desk.py`: it answers in the network, so everything but its first page asks for the password in
   `SHELF_PASSWORD`; never let it listen without one. There 127.0.0.1 protects nothing: Tailscale hands connections from outside on to it. Both refuse other hosts, origins and requests without our header. Tests never open that door to the network (`tests/conftest.py`).
4. **The key of OpenList stays in `data/openlist.json`.** It is as good as its owner's password. No page gets it back, no message names it, and `openlist.py` sends it to the address the user typed only: no
   redirects, no proxy. OpenList is a program of its own under the AGPL: we use its web interface and take none of its code.
5. **No real people, titles or lists** in code, tests or screenshots: `tests/demo.py` makes an invented library.
6. **外出模式 changes what is shown, never the data.** Codes and names stay in the `data-*` attributes, so never read a text back from the page to keep it (`disguise.said()` has the real one). New words of the site go into
   `WORDS` in `disguise.js`, a place for a title into `TITLES`, a box with a picture gets `tone()`, a page about files or settings stays out of `OUT_PAGES` (`nav.js`). `tests/test_outing.py` reads every page for what is left.
7. No packages. If one seems necessary, ask first.

## Map

| File | What it does |
|---|---|
| `app/__main__.py` | start: port, browser |
| `app/scan.py`, `app/names.py` | folders -> films; name of a file -> code |
| `app/sources/` | what is known about a code: weekly file (`r18.py` answers out of it, `weekly.py` fetches and packs it), web sites (`jav321.py`, `fc2.py`, both through `web.py`) |
| `app/nfo.py`, `pictures.py`, `subtitles.py` | the files beside a film |
| `app/titles.py`, `tags.py`, `people.py` | one answer out of several; tags and names that mean the same |
| `app/library.py` | the job: scan, look up, build the page |
| `app/edits.py`, `app/web/edits.js` | Corrections to title, cast and release date (`data/edits.json`), by code and film. `library.py` applies them after caching source answers. Only `desk.py` serves the editor and the original values |
| `app/aliases.py`, `app/web/alias.js` | Names that are one woman, as the user said (`data/aliases.json`). `page._People.join` puts them together while the page is built, nowhere earlier; whatever looks for a name on the page asks `herNames`, `herWords` or `isHer` in `core.js` |
| `app/works.py` | what an actress made that is not in the library: puts the editions of a film in the weekly file together, less what is there. `her.js` shows it, `AWAY` holds those titles on the page |
| `app/measure.py`, `app/copies.py` | a film that is there more than once: size of the picture and length out of the head of the file; which copy has what, and which would do alone. `library.choose` keeps what he picked (`data/copies.json`). It advises, it never deletes |
| `app/namesakes.py` | a code that belongs to several films: which rows of the weekly file are one film, and which film is here. `library.mean` keeps what the user said (`data/namesakes.json`), `same.js` shows them |
| `app/rename.py` | tidy names (`names.tidy`) for the files: the list, doing it, taking it back |
| `app/page.py`, `app/web/` | data of the page; its scripts and styles, put into one file. `help.js` tells users what to do when something goes wrong: change it together with what it describes |
| `app/web/grow.js`, `grow.css` | 擴充: what goes well with the library, as a tree. Other people's programs: look their needs and prices up again before changing a word. Lit is only what the program itself can see |
| `app/links.py`, `openlist.py`, `downloads.py` | links in a pasted text; talking to OpenList; what was handed over and how far it is |
| `app/server.py`, `desk.py`, `phones.py` | what every page may ask; what only the computer may do; the way in for phones |
| `app/newname.py` | The renaming itself: never in the place of another file, also not of one that appears in that moment. `os.rename` would replace it everywhere but on Windows. A disk that cannot promise it (some network folders) gets no renaming: a second name first and then unlinking the old one can lose a file |
| `app/remote.py`, `Dockerfile`, `compose.yaml`, `docs/nas.md` | The program on a NAS, in Docker: the page of the owner behind a password. The cookie only shows the library, because browsers give it to every program at the same address; everything under `/api/` takes the key in its localStorage as well, and only that counts as being in use: ask with `reach()` (`core.js`), which sends the key and goes to the first page when it is not known any more. The page knows it as `SERVER` (`core.js`): no button that opens something on a screen, other words in `help.js`. Programs it calls (curl) have to be in the Dockerfile |
| `app/web/world.js`, `comic.js`, `disguise.js`, `outing.js`, `outing.css`, `app/comic/` | 外出模式: the page as an invented collection of comics. world: who and what stands for whom; comic: the pictures (`comic-art.js`: their shapes); disguise: puts both over the finished page and takes them off again; outing: the switch, and the block over a film he left |
| `docs/subtitles.md`, `subtitles.svg` | how the author makes subtitles, for people who want to build that themselves; the program makes none |
| `app/interleave.py` | films whose sound lies far from their picture: sent with both side by side, the file stays as it is |
| `app/stream.py`, `component.py` | An MKV on a phone: FFmpeg repacks it into pieces (HLS), in memory; where each begins comes from `measure.index`. `component.py` fetches FFmpeg when the user presses, one certain build with its checksum; when that build is changed, change `SOURCE`, `SHA256` and `SIZE` together |
| `app/media.py`, `watch.py`, `qr.py` | films in pieces; what was watched; the code a phone scans |
| `app/folders.py`, `chooser.py` | choosing a folder: in the window of Windows (`chooser.py`, a process of its own, tests must not start it), and the list in the page for when there is none |
| `app/web/start.js`, `tools/先看我.txt` | 開始用, the page of the first start: folder, weekly file, phone; the note in the zip that is read before that |

## Try it

```
python tests/demo.py ../demo 60          # an invented library in a new folder
SHELF_DATA=../demo-data python -m app    # with settings of its own
python -m pytest -q tests                # needs pytest; tests/test_outing.py also node, without it most of it is left out
python tools/pack.py ../packed           # the zip with Python in it, for people who have none
```
