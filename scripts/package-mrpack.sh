#!/bin/sh
set -eu

pack_version="${1:-1.0.0}"
script_dir="$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)"
repo_root="$(dirname "$script_dir")"
output_dir="$repo_root/dist"

mkdir -p "$output_dir"
rm -f "$output_dir/Water-Liorenna-$pack_version.mrpack"
cd "$repo_root"
zip -qr "$output_dir/Water-Liorenna-$pack_version.mrpack" modrinth.index.json overrides
printf 'Created %s\n' "$output_dir/Water-Liorenna-$pack_version.mrpack"
