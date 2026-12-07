# Build and author a Canvas deck

## Setup and local previews

To build, install Git, Bash, Python 3.12+ with PyYAML and Pillow, a native C++26 compiler, and Emscripten. Use a Python virtual environment if needed.

```sh
python3 -m pip install PyYAML Pillow
./build.sh                         # deck.json → .build/site and .build/deck.zip
python3 -m http.server 8099 --directory .build/site
```

Open <http://localhost:8099/> in a browser with WebGL2. The default deck introduces Vane T1, a fictional industrial heat pump. To view **Beyond the Frame**, or build your own deck:

```sh
./build.sh walkthrough.json .build/walkthrough
python3 -m http.server 8100 --directory .build/walkthrough/site
```

Open <http://localhost:8100/>. For a new deck, start from `deck.json`, keep assets beside your source or in subfolders, and run `./build.sh my-deck.json .build/my-deck`. The build uses the Dessendre release pinned in [`engine/tag`](../engine/tag) (`v0.1.0`). It uses the pinned source from `$DESSENDRE` or a sibling `dessendre` checkout when available, or fetches it from upstream. Canvas uses Dessendre’s native world camera hook without modifying the engine checkout.

## Deck source

One scene persists across stops. A stop chooses what the audience sees and what they can inspect.

| Field | Meaning |
|---|---|
| `title`, `subtitle` | Deck header and Library metadata |
| `parts[]` | `id`, `shape` (`box`, `sphere`, `cylinder`, `gltf`), `size`, `at`; optional `color` (`#RRGGBB`). An inspectable part needs `label` and `detail`. |
| `slides[]` | `id`, `eyebrow`, `title`, `body` (array of paragraphs), `camera` (`eye`, `look`), and optional `components` (inspectable part IDs) |
| `slides[].offsets` | Part ID to translation from `at`; omitted offsets are zero at that stop, not cumulative. |
| `slides[].travel` | `seconds` and `via` (zero, one, or two Bézier control points) for camera travel **into** the stop |
| `slides[].light` | Optional point light: `at` in metres, `color` (`#RRGGBB`), `intensity` from 0 to 12. It moves and changes color with the camera. |
| `notes`, `slides[].notes` | Overlay placement: `left` (default), `right`, `bottom`, or `none` (screen-reader only). Visible notes stack below the scene on narrow screens. |
| `slides[].panels[]` | Text and image surfaces in the scene; see below. |
| `slides[].links[]` | Optional `label` and `url` (HTTPS) links below the exported site's notes. Sandboxed Library viewers omit external links. |
| `slides[].demo` | Optional `part` (a glTF part ID) and `still` (seconds into its clip, default `0`). The clip starts upon arrival and can be replayed. Reduced motion shows the authored still. |

Coordinates are `[x, y, z]` in metres, y up. `at` is the centre of a part, `size` its full size, and the shared floor is at y = 0. Walking backward between adjacent stops reverses the path. A jump to a nonadjacent stop moves directly; a deep link or reduced-motion preference opens at the target pose without camera travel. Put two stops at the same pose with different offsets to reveal a change without moving the camera.

### Panels

A panel has an `id`, a center `at`, and an optional `face` (a normal vector, default `[0,0,1]`, or `"camera"`). Choose one kind:

- **Text:** `text` accepts line breaks. Optional `size: [width, height]` wraps to a fixed width. Use `"auto"` for height or omit `size` to fit the text. Set `style` to `title`, `heading`, `label` (default), `body`, or `caption`. Optional `align`, `color`, and `background` control appearance.
- **Image:** Set `image` to a path relative to the deck, `alt` to a description, and `size` to `[width, height]` in metres. `fit` is `cover` (default) or `contain`; `contain` accepts a `background` color.

`displayScale` scales either kind at this stop without changing wrapping, cropping, or texture resolution. It defaults to `1` and ranges from `.05` to `20`. For fixed-size panels that need a close-up, `resolution: [width, height]` sets the texture size in pixels. Match the aspect ratio and keep each dimension at or below 2048. Reuse an `id` with the same content on adjacent stops to move an existing panel instead of replacing it. The build rasterizes text using system fonts or the deck-relative paths in `fonts.regular` and `fonts.bold`. The font must cover the characters you use. Textures ship in `index.data`; text and image descriptions are also available to screen readers.

### Models

A `gltf` part takes `model`, a path relative to the deck, to a self-contained glTF 2.0 `.glb`. Use untextured opaque triangles with positions and normals, and node translation, rotation, and scale. Canvas loops the first clip’s linear node animation unless a stop controls it through `demo`, and freezes it for reduced motion. Skins, morph targets, textures, and compressed meshes are not supported. The rest-pose bounds fit `size` around `at`; optional `color` tints the model’s material colors. Keep each model under 8 MiB and 40,000 triangles.

## Viewing and editing

Desktop controls: arrows or Page Up/Down, Space to advance, Home/End to jump, and F for fullscreen. On touch screens, use the visible navigation buttons. Click an exhibit part or choose it from the component list to inspect it.

In the private Canvas Library workspace, sign in as the owner, then open a deck packaged with source. Select an object in the editor’s preview. Drag it across the current view, or pull a corner handle to resize it proportionally. Arrow keys work when a handle is focused. Moving a part changes its offset at this stop; resizing a part changes it throughout the deck. A panel’s position and scale belong to its stop. Changes preview immediately; Save rebuilds the deck. Library previews require no local build tools.

## Publish or upload

Publish the `site/` directory on any static HTTP host, or upload `deck.zip` to Canvas Library. Viewing an already built deck takes a WebGL2 browser, not an engine checkout, compiler, CDN, or application server. Serve over HTTP rather than opening `index.html` from the filesystem.

`deck.zip` contains format 2 metadata (`canvas.json`), four runnable files (`index.html`, `index.js`, `index.wasm`, `index.data`), and `source.zip` with `deck.json` plus referenced assets. The Library uses the source to edit and rebuild, and still opens format 1 packages without source for viewing. The standalone `site/` does not expose `source.zip`; the downloadable archive does. Publish the site directory rather than sharing the ZIP if you do not want to distribute editable source.
