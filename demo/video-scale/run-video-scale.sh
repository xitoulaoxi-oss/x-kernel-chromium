#!/usr/bin/env bash
set -euo pipefail

if [[ $# -ne 2 || ( "$1" != --check && "$1" != --bench ) ]]; then
    printf 'Usage: bash run-video-scale.sh --check|--bench OUTPUT_DIRECTORY\n' >&2
    exit 2
fi

source_dir="$(cd -- "$(dirname -- "$0")" && pwd)"
mkdir -- "$2"
out="$(cd -- "$2" && pwd)"
compiler="${CXX:-c++}"
"$compiler" -std=c++20 -O3 -Wall -Wextra -Werror "$source_dir/bench.cpp" -o "$out/video-scale"
"$out/video-scale" "$1" | tee "$out/result.json"
