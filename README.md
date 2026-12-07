# Dessendre Canvas

Dessendre Canvas is a declarative presentation layer for [Dessendre](https://github.com/JustinWoodring/dessendre). A deck is a JSON source file. A frame is a camera stop, a set of exhibit positions, and a short piece of text. The audience can step forward or backward, inspect parts in the scene, enter fullscreen, and link to a specific stop.

The bundled deck pitches Vane T1, a fictional industrial heat pump. Run `./build.sh walkthrough.json .build/walkthrough` for **Beyond the Frame**: why Dessendre turns pages into places, why Canvas turns places into presentations, and three animated examples you can open and edit.

## Compile and view

Requires Git, Bash, Python 3.12+ with PyYAML and Pillow, a native C++26 compiler, and Emscripten. Use a virtual environment for Python dependencies when needed.

```sh
python3 -m pip install PyYAML Pillow
./build.sh                         # deck.json → .build/site and .build/deck.zip
python3 -m http.server 8099 --directory .build/site
```

Open `http://localhost:8099/`. The zip contains the same self-contained static site. Unzip it and serve it over HTTP, or upload it to a Canvas Library. No engine checkout, compiler, CDN, or application server is needed to **view** an already built deck. WebGL2 is required.

```sh
./build.sh my-deck.json .build/my-deck
```

The build uses the Dessendre commit in `engine/revision`. It reads that revision from `$DESSENDRE` or a sibling `dessendre` checkout when available; otherwise it fetches the revision. It uses Dessendre’s native world camera hook and does not modify the engine checkout.

## Authoring a deck

Start with `deck.json`. The same model and stage persist across stops; a stop changes what people see and what they can inspect.

| Field | Meaning |
|---|---|
| `title`, `subtitle` | Deck header and library metadata |
| `parts[]` | `id`, `shape` (`box`, `sphere`, `cylinder`, `gltf`), `size`, `at`; optional `color` (`#RRGGBB`). An inspectable part needs `label` and `detail`. |
| `slides[]` | `id`, `eyebrow`, `title`, `body` (paragraphs), `camera` (`eye`, `look`), and optional `components` (inspectable part IDs) |
| `slides[].offsets` | Part ID to translation from `at`. Omission means zero at that stop; offsets are not cumulative. |
| `slides[].travel` | Seconds and `via`: zero, one, or two Bézier control points for the camera path **into** the stop |
| `slides[].light` | Optional point light: `at` in metres, `color` (`#RRGGBB`), `intensity` from 0 to 12. The light travels and changes color with the camera. |
| `notes`, `slides[].notes` | Where the HTML copy overlays the view: `left` (default), `right`, `bottom`, or `none` (screen-reader only). On narrow screens visible notes stack below the scene. |
| `slides[].panels[]` | Scene text and image surfaces; see below. |
| `slides[].links[]` | Optional `label` and `url` (HTTPS) links below the notes on the exported static site. Sandboxed Library viewers omit external links. |
| `slides[].demo` | Optional `part` (a glTF part ID) and `still` (seconds into its clip, default `0`). The clip starts when the camera arrives and viewers can replay it. Reduced motion shows the authored still. |

Coordinates are `[x, y, z]` in metres, y up. `at` is the centre of a part; `size` is its full size. The shared floor is at y = 0. When walking the deck backward, adjacent stops traverse their path in reverse. A jump to a nonadjacent stop moves directly; a deep link or reduced-motion preference opens at the target pose without camera travel. Use two stops at the same pose with different offsets for a reveal without a camera move.

A panel has an `id`, a center `at`, and an optional `face` (a normal vector, default `[0,0,1]`, or `"camera"`). Choose one kind:

- **Text:** `text` accepts line breaks. Optional `size: [width, height]` wraps to a fixed width; use `"auto"` for height or omit `size` to fit the text. Set `style` to `title`, `heading`, `label` (default), `body`, or `caption`; optional `align`, `color`, and `background` control its appearance.
- **Image:** `image` is a path relative to the deck, `alt` is the description, and `size` is `[width, height]` in metres. `fit` is `cover` (default) or `contain`; `contain` accepts a `background` color.
- **Display scale:** `displayScale` scales either kind of panel at this stop without changing text wrapping, cropping, or texture resolution. It defaults to `1` and ranges from `.05` to `20`.

Set `resolution: [width, height]` in pixels for a fixed-size panel that needs a close-up. Match the panel’s aspect ratio and keep each dimension at or below 2048 pixels. Reuse an `id` with the same content on adjacent stops to move the same panel instead of replacing it. Text is rasterized when the deck builds, using system fonts or the paths in `fonts.regular` and `fonts.bold`. The selected font must cover the text’s characters. Panel textures ship inside `index.data`; their text and image descriptions are also available to screen readers.

A `gltf` part also takes `model`, a relative path to a self-contained glTF 2.0 `.glb`. Use untextured opaque triangles with positions and normals, and node translation, rotation and scale. Canvas loops the first clip's linear node animation and freezes it for reduced motion. Skins, morph targets, textures and compressed meshes are not supported. The rest-pose bounds fit `size` around `at`; optional `color` tints the model's material colors. Keep a model under 8 MiB and 40,000 triangles.

Desktop controls: arrows or Page Up/Down, Space to advance, Home/End to jump, and F for fullscreen. On touch screens, use the visible navigation buttons. Click an exhibit part or choose it from the component list to inspect it.

In the Library editor, select an object in the preview. Drag it to move it across the current view, or pull the corner handle to resize it proportionally. Arrow keys work when a handle is focused. Moving a part changes its offset at this stop; resizing a part changes it throughout the deck. A panel’s position and scale belong to its stop. Geometry previews immediately; Save rebuilds the published deck.

## Artifact contract

`deck.zip` contains format 2 metadata (`canvas.json`), the four runnable files (`index.html`, `index.js`, `index.wasm`, `index.data`), and `source.zip` with `deck.json` and its referenced assets. The Library uses the source to edit and rebuild the deck, and still opens format 1 packages without source. The standalone `site` directory does not expose `source.zip`; the downloadable archive does. Publish the site directory, rather than sharing the ZIP, if you do not want to distribute the editable source.
