# Dessendre Canvas

Dessendre Canvas is a declarative presentation layer for [Dessendre](https://github.com/JustinWoodring/dessendre). A deck is a JSON source file. A frame is a camera stop, a set of exhibit positions, and a short piece of text. The audience can step forward or backward, inspect parts in the scene, enter fullscreen, and link to a specific stop.

The example deck **Why Dessendre Canvas?** opens a sensor module into layers, follows a signal across it, and explains when a flat PowerPoint deck is still the better choice.

## Compile and view

Requires Git, Bash, Python 3.12+ with `PyYAML`, a native C++26 compiler, and Emscripten. Use a virtual environment for Python dependencies when needed.

```sh
python3 -m pip install PyYAML
./build.sh                         # deck.json → .build/site and .build/deck.zip
python3 -m http.server 8099 --directory .build/site
```

Open `http://localhost:8099/`. The zip contains the same self-contained static site. Unzip it and serve it over HTTP, or upload it to a Canvas Library. No engine checkout, compiler, CDN, or application server is needed to **view** an already built deck. WebGL2 is required.

```sh
./build.sh my-deck.json .build/my-deck
```

The build uses the Dessendre commit in `engine/revision`. It reads that revision from `$DESSENDRE` or a sibling `dessendre` checkout when available; otherwise it fetches the revision. The build applies the small presentation camera adapter to a temporary copy. It does not modify either dependency checkout or the Atelier.

## Authoring a deck

Start with `deck.json`. The same model and stage persist across stops; a stop changes what people see and what they can inspect.

| Field | Meaning |
|---|---|
| `title`, `subtitle` | Deck header and library metadata |
| `parts[]` | `id`, `label`, `detail`, `color` (`#RRGGBB`), `shape` (`box`, `sphere`, `cylinder`), `size`, `at` |
| `slides[]` | `id`, `eyebrow`, `title`, `body` (paragraphs), `components` (inspectable part IDs), `camera` (`eye`, `look`) |
| `slides[].offsets` | Part ID to translation from `at`. Omission means zero at that stop; offsets are not cumulative. |
| `slides[].travel` | Seconds and `via`: zero, one, or two Bézier control points for the camera path **into** the stop |

Coordinates are `[x, y, z]` in metres, y up. `at` is the centre of a part; `size` is its full size. The shared floor is at y = 0. When walking the deck backward, adjacent stops traverse their path in reverse. A jump to a nonadjacent stop moves directly; a deep link or reduced-motion preference opens at the target pose without camera travel. Use two stops at the same pose with different offsets for a reveal without a camera move.

Desktop controls: arrows or Page Up/Down, Space to advance, Home/End to jump, and F for fullscreen. On touch screens, use the visible navigation buttons. Click an exhibit part or choose it from the component list to inspect it.

## Artifact contract

`deck.zip` contains `canvas.json` (format version, title, subtitle and stop list) and the four Dessendre web files at its root: `index.html`, `index.js`, `index.wasm`, `index.data`. The private Canvas Library is a separate service and is not required to author or run decks.
