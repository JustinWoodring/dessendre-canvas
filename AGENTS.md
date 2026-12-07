# Author presentations in Canvas

1. Start at the repository root. Read [the authoring guide](docs/authoring.md) and install its build dependencies. Copy `deck.json` to `my-deck.json` as a starting point; use `walkthrough.json` for examples of camera travel, panels, and animated exhibits. Keep images, models, and fonts beside the deck or in subdirectories. Reference them with paths relative to the deck JSON, not the repo root, a URL, or an absolute path.
2. Pick one thing the audience should notice that a still would miss. Set up what is, let the audience experience what could be, and end with a concrete action. Give each stop one job; use a short title and a short paragraph or a few compact notes. Let a camera move establish a relationship or a change in an exhibit prove the point before you explain it. Keep an object in view across stops when it gives the audience a useful point of reference.
3. Run `./build.sh my-deck.json .build/my-deck`, then `python3 -m http.server 8099 --directory .build/my-deck/site`. Open <http://localhost:8099/> in Chromium. Walk the deck forward and backward on desktop; verify jumping directly to a stop, replaying animations if used, and inspecting parts if offered. In Chromium mobile emulation, check touch navigation, note placement, and legibility. Check reduced motion when using travel or animation.
4. Serve `.build/my-deck/site/` to viewers or upload `.build/my-deck/deck.zip` to Canvas Library from its private workspace. The ZIP includes editable source; the standalone site does not.

For deck authoring, change only the deck JSON and its assets. Do not modify Dessendre, the Canvas build/runtime/UI, or Canvas Library to make a presentation work.

## Story references

[Duarte’s three-act structure](https://www.duarte.com/blog/business-communication-demands-3-act-story-structure/) puts the audience in the setup, contrasts what is with what could be in the middle, and resolves with a call to action. In the [2007 Macworld keynote](https://allaboutstevejobs.com/videos/keynotes/macworld_2007), the introduction makes the audience rethink the familiar category, then demonstrations make the change tangible. In **Beyond the Frame**, let viewers cross the threshold before explaining the value of a place, and let later exhibits demonstrate what Canvas can show.
