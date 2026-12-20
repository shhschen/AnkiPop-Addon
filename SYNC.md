# Keeping the copied modules in step

An Anki add-on ships as one self-contained folder, so three modules and
the note type are copied in from [AnkiPop](https://github.com/shhschen/AnkiPop) rather than
imported:

| Here | There | What it does |
| --- | --- | --- |
| `src/ankipop_addon/dictionary.py` | `ankipop/mw.py` | Merriam-Webster lookups, API and website |
| `src/ankipop_addon/catcher.py` | `ankipop/catcher.py` | double-click → Ctrl+C → clipboard → word |
| `src/ankipop_addon/winapi.py` | `ankipop/winapi.py` | the ctypes bindings underneath it |
| `src/ankipop_addon/notetype/` | `notetype/MW_Word_of_the_day/` | the note type: two templates, the stylesheet, the field list |

The note type is four data files, not code, so it carries no vendoring
note; keep the two folders byte-identical and run
`notetype/install_notetype.py --update` in AnkiPop after changing them.

Renamed on the way in: `mw.py` became `dictionary.py`. In a package's
`__init__.py` the module globals *are* the package attributes, so
`from . import mw` would have quietly replaced the `mw` imported from
`aqt` — Anki's main window object — with this module. Renaming removes the
whole class of mistake rather than relying on import order.

Everything else differs by design, because the two programs reach Anki
differently:

| | AnkiPop | this add-on |
| --- | --- | --- |
| Reaches Anki through | AnkiConnect over HTTP | the collection API directly |
| Interface | tkinter, with its own zoom | Qt, inheriting Anki's scaling |
| Adding a note | `addNote` | `CollectionOp`, so it is undoable |
| Media | base64 through AnkiConnect | `col.media.write_data` |
| The hook | its own process | a thread of Anki's process |

To pull a fix across, copy the file and put the vendoring note back at the
top. The test suite is the same in both repositories, so run it afterwards:

```
python -m unittest discover -s tests
```
