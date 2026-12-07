#!/usr/bin/env python3
"""Compile one deck into the engine's world config, typed C++ scene data, and panel textures."""
import hashlib
import io
import json
import math
from pathlib import Path
import re
import sys
from urllib.parse import urlsplit
from zipfile import ZIP_DEFLATED, ZipFile

from PIL import Image, ImageDraw, ImageFont, ImageOps
from gltf_model import compile_model

SLUG = re.compile(r"[a-z][a-z0-9-]*\Z")
COLOR = re.compile(r"#[0-9a-fA-F]{6}\Z")
SHAPES = {"box", "sphere", "cylinder", "gltf"}
NOTES = ("left", "right", "bottom", "none")
ALIGNS = ("left", "center", "right")
FITS = ("cover", "contain")
TEXT_FIELDS = ("text", "style", "align")
IMAGE_FIELDS = ("image", "alt", "fit")
# style: type size in metres on the panel, weight, line height as a multiple of the size, ink
STYLES = {
    "title": (0.30, 700, 1.12, "#f2f0e9"),
    "heading": (0.19, 700, 1.22, "#f2f0e9"),
    "label": (0.125, 600, 1.30, "#e0d8ff"),
    "body": (0.09, 400, 1.50, "#d5d2e3"),
    "caption": (0.062, 500, 1.40, "#b4b0c4"),
}
PIXELS_PER_METRE = 256
TEXTURE_LIMIT = 2048
PICTURES = {
    ".png": "PNG", ".jpg": "JPEG", ".jpeg": "JPEG", ".webp": "WEBP", ".gif": "GIF",
    ".bmp": "BMP", ".tif": "TIFF", ".tiff": "TIFF", ".ico": "ICO", ".avif": "AVIF",
}
ASSET_NAME = re.compile(r"[a-zA-Z0-9_ -][a-zA-Z0-9_. -]*\Z")
FONTS = {".ttf", ".otf", ".ttc"}
# (regular file, how to pick its regular face, bold file or None to reuse it, how to pick its bold face).
# A number selects a face in a collection; a name selects an instance of a variable font.
SYSTEM_FONTS = (
    ("/System/Library/Fonts/SFNS.ttf", "Regular", None, "Bold"),
    ("/System/Library/Fonts/Helvetica.ttc", 0, None, 1),
    ("/System/Library/Fonts/Supplemental/Arial.ttf", None,
     "/System/Library/Fonts/Supplemental/Arial Bold.ttf", None),
    ("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", None,
     "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", None),
    ("/usr/share/fonts/TTF/DejaVuSans.ttf", None,
     "/usr/share/fonts/TTF/DejaVuSans-Bold.ttf", None),
    ("/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf", None,
     "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf", None),
    ("/usr/share/fonts/truetype/noto/NotoSans-Regular.ttf", None,
     "/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf", None),
    ("C:/Windows/Fonts/segoeui.ttf", None, "C:/Windows/Fonts/segoeuib.ttf", None),
)


def require(condition, location, message):
    if not condition:
        raise ValueError(f"{location}: {message}")


def object_fields(value, required, location, optional=()):
    require(isinstance(value, dict), location, "expected an object")
    missing = set(required) - value.keys()
    unknown = value.keys() - set(required) - set(optional)
    require(not missing, location, "missing " + ", ".join(sorted(missing)))
    require(not unknown, location, "unknown " + ", ".join(sorted(unknown)))


def text(value, location):
    require(isinstance(value, str) and value.strip(), location, "expected nonempty text")


def number(value, location, low, high):
    require(type(value) in (int, float) and low <= value <= high, location,
            f"expected a number in [{low}, {high}]")


def vector(value, location, low=-100, high=100):
    require(isinstance(value, list) and len(value) == 3, location, "expected [x, y, z]")
    for axis, scalar in zip("xyz", value):
        number(scalar, f"{location}.{axis}", low, high)


def slug(value, location):
    require(isinstance(value, str) and SLUG.fullmatch(value), location, "expected a lowercase slug")


def color(value, location):
    require(isinstance(value, str) and COLOR.fullmatch(value), location, "color must be #RRGGBB")
    return tuple(int(value[i:i + 2], 16) for i in (1, 3, 5)) + (255,)


def panel_size(value, location, image):
    require(isinstance(value, list) and len(value) == 2, location, "expected [width, height]")
    number(value[0], f"{location}[0]", .05, 40)
    if image or type(value[1]) in (int, float):
        number(value[1], f"{location}[1]", .05, 40)
    else:
        require(value[1] == "auto", f"{location}[1]", "expected a number or \"auto\"")


class Fonts:
    """The deck's two weights: files the deck names, or the first pair the system has."""

    def __init__(self, named, base):
        pairs = [(regular, regular_pick, regular if bold is None else bold, bold_pick)
                 for regular, regular_pick, bold, bold_pick in SYSTEM_FONTS]
        self.regular = self.resolve(named.get("regular"), base, [pair[:2] for pair in pairs])
        self.bold = self.resolve(named.get("bold"), base, [pair[2:] for pair in pairs])

    @staticmethod
    def resolve(named, base, candidates):
        if named:
            return str(base / named), None
        return next(((path, pick) for path, pick in candidates if Path(path).is_file()), (None, None))

    def load(self, weight, size):
        path, pick = self.bold if weight >= 600 and self.bold[0] else self.regular
        if path is None:
            raise ValueError("no usable font on this system; name one with fonts.regular and fonts.bold")
        font = ImageFont.truetype(path, size, index=pick if isinstance(pick, int) else 0)
        if isinstance(pick, str):
            font.set_variation_by_name(pick)
        return font


def source_assets(deck, base):
    """Collect only the inputs needed to rebuild, using the archive's relative names."""
    files = {}
    base = base.resolve()

    def record(name, suffixes, where):
        text(name, where)
        require(len(name) <= 512 and all(ASSET_NAME.fullmatch(p) and len(p) <= 255 and
                not p.startswith(" ") and not p.endswith((".", " ")) for p in name.split("/")),
                where, "use a relative asset path with no hidden or parent directories")
        source = base / name
        require(source.suffix.lower() in suffixes, where, "unsupported asset format")
        require(source.resolve().is_relative_to(base) and source.is_file(), where, "asset not found")
        files[name] = source

    for role, name in deck.get("fonts", {}).items():
        record(name, FONTS, f"fonts.{role}")
    for part in deck["parts"]:
        if part["shape"] == "gltf":
            record(part["model"], {".glb"}, f"{part['id']}.model")
    for slide in deck["slides"]:
        for panel in slide.get("panels", []):
            if isinstance(panel, dict) and "image" in panel:
                record(panel["image"], PICTURES, f"{slide['id']}.image")
    return files


def validate(deck):
    object_fields(deck, ("title", "subtitle", "parts", "slides"), "deck", ("fonts", "notes"))
    if "notes" in deck:
        require(deck["notes"] in NOTES, "deck.notes", "notes must be left, right, bottom, or none")
    for key in ("title", "subtitle"):
        text(deck[key], key)
    if "fonts" in deck:
        object_fields(deck["fonts"], (), "deck.fonts", ("regular", "bold"))
        for key, value in deck["fonts"].items():
            text(value, f"deck.fonts.{key}")
    parts = deck["parts"]
    slides = deck["slides"]
    require(isinstance(parts, list) and len(parts) <= 512, "parts", "expected up to 512 parts")
    require(isinstance(slides, list) and 0 < len(slides) <= 128, "slides", "expected 1–128 slides")
    part_ids = {}
    for i, part in enumerate(parts):
        where = f"parts[{i}]"
        object_fields(part, ("id", "shape", "size", "at"), where, ("label", "detail", "color", "model"))
        slug(part["id"], where + ".id")
        require(part["id"] not in part_ids, where, f"duplicate part {part['id']}")
        part_ids[part["id"]] = part
        for key in ("label", "detail"):
            if key in part:
                text(part[key], f"{where}.{key}")
        if "color" in part:
            color(part["color"], where + ".color")
        require(isinstance(part["shape"], str) and part["shape"] in SHAPES, where,
                "shape must be box, sphere, cylinder, or gltf")
        require(("model" in part) == (part["shape"] == "gltf"), where, "only gltf parts require a model file")
        vector(part["at"], where + ".at")
        vector(part["size"], where + ".size", .02, 40)
        if part["shape"] == "cylinder":
            require(part["size"][0] == part["size"][2], where, "a cylinder needs equal x and z diameters")
    slide_ids = set()
    for i, slide in enumerate(slides):
        where = f"slides[{i}]"
        optional = ("components", "travel", "offsets", "panels", "notes", "light", "links", "demo")
        object_fields(slide, ("id", "eyebrow", "title", "body", "camera"), where, optional)
        slug(slide["id"], where + ".id")
        require(slide["id"] not in slide_ids, where, f"duplicate slide {slide['id']}")
        slide_ids.add(slide["id"])
        for key in ("eyebrow", "title"):
            text(slide[key], f"{where}.{key}")
        body = slide["body"]
        require(isinstance(body, list), where, "body must be an array of paragraphs")
        for j, paragraph in enumerate(body):
            text(paragraph, f"{where}.body[{j}]")
        links = slide.get("links", [])
        require(isinstance(links, list) and len(links) <= 4, where + ".links", "expected up to four links")
        for j, link in enumerate(links):
            here = f"{where}.links[{j}]"
            object_fields(link, ("label", "url"), here)
            text(link["label"], here + ".label")
            url = link["url"]
            text(url, here + ".url")
            parsed = urlsplit(url)
            require(parsed.scheme == "https" and parsed.hostname and parsed.username is None
                    and not any(c.isspace() or ord(c) < 32 or c == "\\" for c in url),
                    here + ".url", "expected an HTTPS URL without credentials")
        if "demo" in slide:
            demo = slide["demo"]
            object_fields(demo, ("part",), where + ".demo", ("still",))
            part = demo["part"]
            require(isinstance(part, str) and part in part_ids and part_ids[part]["shape"] == "gltf",
                    where + ".demo.part", "expected the ID of a glTF part")
            if "still" in demo:
                number(demo["still"], where + ".demo.still", 0, 30)
        components = slide.get("components", [])
        require(isinstance(components, list), where, "components must be an array")
        require(all(isinstance(part, str) and part in part_ids for part in components), where,
                "unknown component")
        require(len(set(components)) == len(components), where, "duplicate component")
        for part in components:
            missing = [key for key in ("label", "detail") if key not in part_ids[part]]
            require(not missing, where, f"component {part} is inspected and needs {', '.join(missing)}")
        camera = slide["camera"]
        object_fields(camera, ("eye", "look"), where + ".camera")
        for key in ("eye", "look"):
            vector(camera[key], f"{where}.camera.{key}")
        require(math.hypot(camera["eye"][0] - camera["look"][0], camera["eye"][2] - camera["look"][2]) > .01,
                where, "camera must not look straight up or down")
        if "travel" in slide:
            travel = slide["travel"]
            object_fields(travel, ("seconds", "via"), where + ".travel")
            number(travel["seconds"], where + ".travel.seconds", .1, 12)
            require(isinstance(travel["via"], list) and len(travel["via"]) <= 2,
                    where, "travel.via takes up to two Bézier control points")
            for j, point in enumerate(travel["via"]):
                vector(point, f"{where}.travel.via[{j}]")
        if "notes" in slide:
            require(slide["notes"] in NOTES, where, "notes must be left, right, bottom, or none")
        if "light" in slide:
            light = slide["light"]
            object_fields(light, ("at", "color", "intensity"), where + ".light")
            vector(light["at"], where + ".light.at")
            color(light["color"], where + ".light")
            number(light["intensity"], where + ".light.intensity", 0, 12)
        offsets = slide.get("offsets", {})
        require(isinstance(offsets, dict), where, "offsets must map part IDs to vectors")
        for part, offset in offsets.items():
            require(part in part_ids, where, f"unknown offset part {part}")
            vector(offset, f"{where}.offsets.{part}")
        panels = slide.get("panels", [])
        require(isinstance(panels, list) and len(panels) <= 48, where, "expected up to 48 panels")


def wrap(paragraphs, font, width, where):
    """Break paragraphs at spaces so no line exceeds `width` pixels."""
    lines = []
    for paragraph in paragraphs:
        current = ""
        for word in paragraph.split(" "):
            trial = f"{current} {word}" if current else word
            if not current or font.getlength(trial) <= width:
                current = trial
            else:
                lines.append(current)
                current = word
        lines.append(current)
        for word in paragraph.split(" "):
            require(not word or font.getlength(word) <= width, where, f"“{word}” does not fit the panel width")
    return lines


def text_panel(panel, where, fonts):
    """Rasterize text at the panel's resolution; return the image and its size in metres."""
    metres, weight, leading, default_ink = STYLES[panel.get("style", "label")]
    size, resolution = panel.get("size"), panel.get("resolution")
    density = resolution[0] / size[0] if resolution else min(
        PIXELS_PER_METRE, TEXTURE_LIMIT / size[0],
        TEXTURE_LIMIT / size[1] if size[1] != "auto" else PIXELS_PER_METRE,
    ) if size else PIXELS_PER_METRE
    type_size = max(1, round(metres * density))
    font = fonts.load(weight, type_size)
    ascent, descent = font.getmetrics()
    line_height = round(type_size * leading)
    pad_x, pad_y = round(type_size * .45), max(4, round(type_size * .30))
    paragraphs = panel["text"].split("\n")
    lines = wrap(paragraphs, font, round(size[0] * density) - 2 * pad_x, where) if size else paragraphs
    advances = [font.getlength(line) for line in lines]
    content = math.ceil(max(advances)), line_height * len(lines)
    width = content[0] + 2 * pad_x if size is None else round(size[0] * density)
    height = (resolution[1] if resolution else content[1] + 2 * pad_y
              if size is None or size[1] == "auto" else round(size[1] * density))
    require(height >= content[1] + 2 * pad_y, where,
            "the text does not fit the panel height; make the panel taller or the text shorter")
    require(max(width, height) <= TEXTURE_LIMIT, where,
            f"the panel exceeds {TEXTURE_LIMIT} pixels; give it a smaller size or resolution")
    if "background" in panel:
        # Supersample the card so its corners stay smooth.
        corners = Image.new("L", (width * 4, height * 4), 0)
        radius = min(160, round(.2 * min(width, height)))
        ImageDraw.Draw(corners).rounded_rectangle((0, 0, width * 4 - 1, height * 4 - 1), radius, fill=255)
        image = Image.new("RGBA", (width, height), color(panel["background"], where + ".background"))
        image.putalpha(corners.resize((width, height), Image.LANCZOS))
    else:
        image = None
    mask = Image.new("L", (width, height), 0)
    draw = ImageDraw.Draw(mask)
    align = panel.get("align", "left")
    for i, (line, advance) in enumerate(zip(lines, advances)):
        spare = width - 2 * pad_x - advance
        x = pad_x + {"left": 0, "center": spare / 2, "right": spare}[align]
        baseline = (height - content[1]) // 2 + i * line_height + (line_height - ascent - descent) // 2 + ascent
        draw.text((x, baseline), line, font=font, fill=255, anchor="ls")
    glyphs = Image.new("RGBA", (width, height), color(panel.get("color", default_ink), where + ".color"))
    glyphs.putalpha(mask)
    return (Image.alpha_composite(image, glyphs) if image is not None else glyphs), [width / density, height / density]


def image_panel(panel, where, base):
    """Fit a picture to the panel; return the image, its file format, and its size in metres."""
    size, resolution = panel["size"], panel.get("resolution")
    try:
        path = base / panel["image"]
        with Image.open(path, formats=[PICTURES[path.suffix.lower()]]) as opened:
            require(opened.width * opened.height <= 20_000_000, where, "image exceeds 20 megapixels")
            source = ImageOps.exif_transpose(opened).convert("RGBA")
    except OSError as error:
        raise ValueError(f"{where}.image: {error}") from None
    translucent = source.getextrema()[3][0] < 255
    if not translucent:
        source = source.convert("RGB")
    density = min(PIXELS_PER_METRE, source.width / size[0], source.height / size[1], TEXTURE_LIMIT / max(size))
    pixels = tuple(resolution) if resolution else tuple(max(1, round(side * density)) for side in size)
    if panel.get("fit", "cover") == "cover":
        return ImageOps.fit(source, pixels, Image.LANCZOS), "PNG" if translucent else "JPEG", size
    image = Image.new("RGB", pixels, color(panel.get("background", "#181924"), where + ".background")[:3])
    fitted = ImageOps.contain(source, pixels, Image.LANCZOS)
    image.paste(fitted, ((pixels[0] - fitted.width) // 2, (pixels[1] - fitted.height) // 2),
                fitted.getchannel("A") if translucent else None)
    return image, "JPEG", size


def store(image, encoding, world):
    """Write a texture once per distinct content; return its path under the asset root."""
    options = {"quality": 88, "optimize": True, "progressive": True} if encoding == "JPEG" else {"optimize": True}
    data = io.BytesIO()
    image.save(data, encoding, **options)
    relative = f"panels/{hashlib.sha256(data.getvalue()).hexdigest()[:16]}.{encoding.lower()}"
    (world / "assets" / "panels").mkdir(parents=True, exist_ok=True)
    (world / "assets" / relative).write_bytes(data.getvalue())
    return relative


def compile_panels(deck, base, world, fonts):
    """Rasterize every panel; return the panels in order of first use and every slide's stops."""
    panels, stops = [], []
    for i, slide in enumerate(deck["slides"]):
        seen = set()
        for j, panel in enumerate(slide.get("panels", [])):
            where = f"slides[{i}].panels[{j}]"
            require(isinstance(panel, dict), where, "expected an object")
            require(("text" in panel) != ("image" in panel), where, "expected exactly one of text, image")
            is_text = "text" in panel
            object_fields(panel, ("id", "at"), where,
                          ("size", "face", "resolution", "background", "displayScale")
                          + (("color",) + TEXT_FIELDS if is_text else IMAGE_FIELDS))
            slug(panel["id"], where + ".id")
            require(panel["id"] not in seen, where, f"duplicate panel {panel['id']}")
            seen.add(panel["id"])
            vector(panel["at"], where + ".at")
            if "size" in panel:
                panel_size(panel["size"], where + ".size", not is_text)
            else:
                require(is_text, where, "an image panel needs size")
            display_scale = panel.get("displayScale", 1)
            number(display_scale, where + ".displayScale", .05, 20)
            face = panel.get("face", [0, 0, 1])
            billboard = face == "camera"
            if not billboard:
                vector(face, where + ".face")
                require(any(face), where + ".face", "expected \"camera\" or a direction")
            if "resolution" in panel:
                require("size" in panel and panel["size"][1] != "auto", where, "resolution needs a fixed size")
                pixels = panel["resolution"]
                require(isinstance(pixels, list) and len(pixels) == 2 and
                        all(type(value) is int and 1 <= value <= TEXTURE_LIMIT for value in pixels),
                        where, f"resolution must be [width, height] in pixels, up to {TEXTURE_LIMIT}")
                width, height = panel["size"]
                require(abs(pixels[1] - pixels[0] * height / width) <= 1, where,
                        "resolution must match the panel's aspect ratio")
            resolution = tuple(panel.get("resolution", ()))
            if is_text:
                text(panel["text"], where + ".text")
                style = panel.get("style", "label")
                require(isinstance(style, str) and style in STYLES, where + ".style", "unknown style")
                require(panel.get("align", "left") in ALIGNS, where + ".align",
                        "align must be left, center, or right")
                key = ("text", panel["text"], panel.get("style", "label"), panel.get("align", "left"),
                       panel.get("color"), panel.get("background"), resolution)
            else:
                text(panel["image"], where + ".image")
                require("alt" in panel, where, "an image panel needs alt")
                text(panel["alt"], where + ".alt")
                fit = panel.get("fit", "cover")
                require(fit in FITS, where + ".fit", "fit must be cover or contain")
                if "background" in panel:
                    require(fit == "contain", where, 'background applies to fit "contain"')
                    color(panel["background"], where + ".background")
                path = (base / panel["image"]).resolve()
                key = ("image", path, fit, panel.get("background"), resolution)
            index = next((k for k, known in enumerate(panels) if known["id"] == panel["id"]), None)
            if index is None:
                if is_text:
                    image, size = text_panel(panel, where, fonts)
                    encoding = "PNG"
                else:
                    image, encoding, size = image_panel(panel, where, base)
                panels.append({"id": panel["id"], "key": key,
                               "file": store(image, encoding, world), "size": size})
                index = len(panels) - 1
            else:
                require(panels[index]["key"] == key, where,
                        f"panel {panel['id']} shows different content on another slide; give it a new id")
            size = panel.get("size") or panels[index]["size"]
            height = panels[index]["size"][1] if size[1] == "auto" else size[1]
            # Display scaling changes only this stop's geometry, not the shared panel texture.
            stops.append({"slide": i, "panel": index, "at": panel["at"],
                          "face": [0, 0, 1] if billboard else face,
                          "size": [size[0] * display_scale, height * display_scale], "billboard": billboard})
    return panels, stops


def scalar(value):
    return str(float(value)) + "f"


def vec(values):
    return "{" + ", ".join(map(scalar, values)) + "}"


def linear(value):
    return value / 12.92 if value <= .04045 else ((value + .055) / 1.055) ** 2.4


def scene_header(deck, panels, stops, models):
    parts, slides = deck["parts"], deck["slides"]
    zero = [0, 0, 0]
    shown = [[stop for stop in stops if stop["slide"] == i] for i in range(len(slides))]
    out = [f"inline constexpr std::size_t part_count = {len(parts)};",
           f"inline constexpr std::size_t slide_count = {len(slides)};",
           f"inline constexpr std::size_t panel_count = {len(panels)};",
           f"inline constexpr std::size_t panel_max = {max(map(len, shown))};"]
    out.append("inline constexpr std::array<const char*, panel_count> panel_files{"
               + ", ".join(f'"{panel["file"]}"' for panel in panels) + "};")
    out.append(f"inline constexpr std::array<const char*, {len(models)}> model_files{{"
               + ", ".join(f'\"{file}\"' for _, file in models.values()) + "};")
    out.append("inline const std::array<Part, part_count> parts{{")
    for part in parts:
        is_model = part["shape"] == "gltf"
        model = models[part["model"]][0] if is_model else -1
        shade = color(part.get("color", "#ffffff" if is_model else "#5d6478"), "")[:3]
        out.append(f"    {{{vec(part['at'])}, {vec(part['size'])}, "
                   f"{{{', '.join(scalar(linear(value / 255)) for value in shade)}}}, Shape::{part['shape']}, {model}}},")
    out.append("}};")
    out.append("inline const std::array<Slide<part_count, panel_max>, slide_count> slides{{")
    for slide, stop_list in zip(slides, shown):
        camera = slide["camera"]
        travel = slide.get("travel", {"seconds": 1, "via": []})
        via = travel["via"] + [zero] * (2 - len(travel["via"]))
        offsets = [slide.get("offsets", {}).get(part["id"], zero) for part in parts]
        flags = ["true" if part["id"] in slide.get("components", []) else "false" for part in parts]
        shown_stops = ", ".join(
            f"{{{stop['panel']}, {vec(stop['at'])}, {vec(stop['face'])}, "
            f"{{{scalar(stop['size'][0])}, {scalar(stop['size'][1])}}}, "
            f"{'true' if stop['billboard'] else 'false'}}}" for stop in stop_list)
        light = slide.get("light")
        spotlight = "{}"
        if light:
            tint = [linear(value / 255) for value in color(light["color"], "")[:3]]
            spotlight = f"{{{vec(light['at'])}, {vec(tint)}, {scalar(light['intensity'])}}}"
        out += [f"    {{{{{vec(camera['eye'])}, {vec(camera['look'])}, field_of_view}},",
                f"     {{{{{', '.join(map(vec, via))}}}}}, {len(travel['via'])}, {scalar(travel['seconds'])},",
                "     " + ("{{" + ", ".join(map(vec, offsets)) + "}}" if offsets else "{}") + ",",
                f"     {{{', '.join(flags)}}},",
                "     " + ("{{" + shown_stops + "}}" if shown_stops else "{}") +
                f", {len(stop_list)}, {spotlight}}},"]
    return "\n".join(out + ["}};", ""])


def main():
    if len(sys.argv) != 3:
        sys.exit("usage: compile_deck.py <deck.json> <world-dir>")
    source, world = map(Path, sys.argv[1:])
    try:
        deck = json.loads(source.read_text(encoding="utf-8"))
        validate(deck)
        assets = source_assets(deck, source.parent)
        models = {}
        for part in deck["parts"]:
            if part["shape"] != "gltf" or part["model"] in models:
                continue
            name = part["model"]
            i = len(models)
            file = f"canvas-models/{i}.mesh"
            target = world / "assets" / file
            target.parent.mkdir(parents=True, exist_ok=True)
            compile_model(assets[name], target)
            models[name] = i, file
        (world / "src").mkdir(parents=True, exist_ok=True)
        fonts = Fonts(deck.get("fonts", {}), source.parent)
        panels, stops = compile_panels(deck, source.parent, world, fonts)
        config = {"id": "dessendre-canvas", "deck": deck, "loading": {"entry": True},
                  "guide": {"name": "Canvas"}, "voice": {"enabledByDefault": False},
                  "audio": {"lofiByDefault": False}}
        (world / "world.yaml").write_text(json.dumps(config, ensure_ascii=False), encoding="utf-8")
        metadata = {"format": 2, "title": deck["title"], "subtitle": deck["subtitle"],
                    "slides": [{key: slide[key] for key in ("id", "title")} for slide in deck["slides"]]}
        (world / "canvas.json").write_text(json.dumps(metadata, ensure_ascii=False) + "\n", encoding="utf-8")
        (world / "src" / "deck_data.h").write_text(scene_header(deck, panels, stops, models), encoding="utf-8")
        with ZipFile(world / "source.zip", "w", ZIP_DEFLATED) as bundle:
            bundle.writestr("deck.json", json.dumps(deck, ensure_ascii=False) + "\n")
            for name, path in sorted(assets.items()):
                bundle.write(path, name)
    except (ValueError, OSError, RecursionError, Image.DecompressionBombError) as error:
        sys.exit(f"{source}: {error}")


if __name__ == "__main__":
    main()
