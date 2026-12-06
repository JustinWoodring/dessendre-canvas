#!/usr/bin/env python3
"""Compile one deck into the engine's world config and typed C++ scene data."""
import json
import math
from pathlib import Path
import re
import sys

SLUG = re.compile(r"[a-z][a-z0-9-]*\Z")
COLOR = re.compile(r"#[0-9a-fA-F]{6}\Z")
SHAPES = {"box", "sphere", "cylinder"}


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


def validate(deck):
    object_fields(deck, ("title", "subtitle", "parts", "slides"), "deck")
    for key in ("title", "subtitle"):
        text(deck[key], key)
    parts = deck["parts"]
    slides = deck["slides"]
    require(isinstance(parts, list), "parts", "expected an array")
    require(isinstance(slides, list) and slides, "slides", "expected a nonempty array")
    part_ids = set()
    for i, part in enumerate(parts):
        where = f"parts[{i}]"
        object_fields(part, ("id", "label", "detail", "color", "shape", "size", "at"), where)
        slug(part["id"], where + ".id")
        require(part["id"] not in part_ids, where, f"duplicate part {part['id']}")
        part_ids.add(part["id"])
        for key in ("label", "detail"):
            text(part[key], f"{where}.{key}")
        require(isinstance(part["color"], str) and COLOR.fullmatch(part["color"]), where, "color must be #RRGGBB")
        require(isinstance(part["shape"], str) and part["shape"] in SHAPES, where,
                "shape must be box, sphere, or cylinder")
        vector(part["at"], where + ".at")
        vector(part["size"], where + ".size", .02, 40)
        if part["shape"] == "cylinder":
            require(part["size"][0] == part["size"][2], where, "a cylinder needs equal x and z diameters")
    slide_ids = set()
    for i, slide in enumerate(slides):
        where = f"slides[{i}]"
        object_fields(slide, ("id", "eyebrow", "title", "body", "components", "camera"), where, ("travel", "offsets"))
        slug(slide["id"], where + ".id")
        require(slide["id"] not in slide_ids, where, f"duplicate slide {slide['id']}")
        slide_ids.add(slide["id"])
        for key in ("eyebrow", "title"):
            text(slide[key], f"{where}.{key}")
        body = slide["body"]
        require(isinstance(body, list), where, "body must be an array of paragraphs")
        for j, paragraph in enumerate(body):
            text(paragraph, f"{where}.body[{j}]")
        components = slide["components"]
        require(isinstance(components, list), where, "components must be an array")
        require(all(isinstance(part, str) and part in part_ids for part in components), where, "unknown component")
        require(len(set(components)) == len(components), where, "duplicate component")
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
        offsets = slide.get("offsets", {})
        require(isinstance(offsets, dict), where, "offsets must map part IDs to vectors")
        for part, offset in offsets.items():
            require(part in part_ids, where, f"unknown offset part {part}")
            vector(offset, f"{where}.offsets.{part}")


def scalar(value):
    return str(float(value)) + "f"


def vec(values):
    return "{" + ", ".join(map(scalar, values)) + "}"


def linear(value):
    return value / 12.92 if value <= .04045 else ((value + .055) / 1.055) ** 2.4


def scene_header(deck):
    parts, slides = deck["parts"], deck["slides"]
    out = [f"inline constexpr std::size_t part_count = {len(parts)};",
           f"inline constexpr std::size_t slide_count = {len(slides)};",
           "inline const std::array<Part, part_count> parts{{"]
    for part in parts:
        color = [linear(int(part["color"][i:i+2], 16) / 255) for i in (1, 3, 5)]
        out.append(f"    {{{vec(part['at'])}, {vec(part['size'])}, {vec(color)}, Shape::{part['shape']}}},")
    out += ["}};", "inline const std::array<Slide<part_count>, slide_count> slides{{"]
    zero = [0, 0, 0]
    for slide in slides:
        camera = slide["camera"]
        travel = slide.get("travel", {"seconds": 1, "via": []})
        via = travel["via"] + [zero] * (2 - len(travel["via"]))
        offsets = [slide.get("offsets", {}).get(part["id"], zero) for part in parts]
        flags = ["true" if part["id"] in slide["components"] else "false" for part in parts]
        out += [f"    {{{{{vec(camera['eye'])}, {vec(camera['look'])}, field_of_view}},",
                f"     {{{{{', '.join(map(vec, via))}}}}}, {len(travel['via'])}, {scalar(travel['seconds'])},",
                f"     {{{{{', '.join(map(vec, offsets))}}}}},",
                f"     {{{', '.join(flags)}}}}},"]
    return "\n".join(out + ["}};", ""])


def main():
    if len(sys.argv) != 3:
        sys.exit("usage: compile_deck.py <deck.json> <world-dir>")
    source, world = map(Path, sys.argv[1:])
    try:
        deck = json.loads(source.read_text(encoding="utf-8"))
        validate(deck)
        (world / "src").mkdir(parents=True, exist_ok=True)
        config = {"id": "dessendre-canvas", "deck": deck, "loading": {"entry": True},
                  "guide": {"name": "Canvas"}, "voice": {"enabledByDefault": False},
                  "audio": {"lofiByDefault": False}}
        (world / "world.yaml").write_text(json.dumps(config, ensure_ascii=False), encoding="utf-8")
        metadata = {"format": 1, "title": deck["title"], "subtitle": deck["subtitle"],
                    "slides": [{key: slide[key] for key in ("id", "title")} for slide in deck["slides"]]}
        (world / "canvas.json").write_text(json.dumps(metadata, ensure_ascii=False) + "\n", encoding="utf-8")
        (world / "src" / "deck_data.h").write_text(scene_header(deck), encoding="utf-8")
    except (ValueError, OSError) as error:
        sys.exit(f"{source}: {error}")


if __name__ == "__main__":
    main()
