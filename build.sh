#!/usr/bin/env bash
set -euo pipefail
caller=$PWD
cd "$(dirname "$0")"
root=$PWD
if (( $# > 2 )); then
    echo 'usage: ./build.sh [deck.json] [output-directory]' >&2
    exit 2
fi
deck=${1:-$root/deck.json}
output=${2:-$root/.build}
[[ "$deck" = /* ]] || deck="$caller/$deck"
[[ "$output" = /* ]] || output="$caller/$output"
revision=$(<engine/revision)
mkdir -p .build
staging=$(mktemp -d "$root/.build/compile.XXXXXXXX")
trap 'rm -rf -- "$staging"' EXIT
world="$staging/world"
engine="$staging/dessendre"
mkdir -p "$world/src" "$world/assets" "$engine"

python3 tools/compile_deck.py "$deck" "$world"
cp src/{world.cpp,presentation.h,shell.html} "$world/src/"
cp -R ui "$world/ui"

checkout=${DESSENDRE:-$root/../dessendre}
[[ "$checkout" = /* ]] || checkout="$caller/$checkout"
if [[ -z ${DESSENDRE:-} ]] && ! git -C "$checkout" cat-file -e "$revision^{commit}" 2>/dev/null; then
    checkout="$root/.build/upstream"
    if [[ ! -d "$checkout/.git" ]]; then
        git init -q "$checkout"
    fi
    if ! git -C "$checkout" cat-file -e "$revision^{commit}" 2>/dev/null; then
        git -C "$checkout" fetch --depth=1 https://github.com/JustinWoodring/dessendre.git "$revision"
    fi
fi
git -C "$checkout" archive "$revision" src include tools ui LICENSE | tar -xf - -C "$engine"
git init -q "$engine"
git -C "$engine" apply "$root/engine/camera.patch"
"$engine/tools/build.sh" "$world"
{
    printf '\n<!-- Dessendre dependency license\n'
    cat "$engine/LICENSE"
    printf '%s\n' '-->'
} >> "$world/.build/web/index.html"

cp "$world/canvas.json" "$world/.build/web/"
python3 tools/package_deck.py "$world/.build/web" "$output"
