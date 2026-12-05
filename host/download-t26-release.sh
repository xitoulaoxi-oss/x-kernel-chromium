#!/bin/sh
# Download and verify the complete T26 release ZIP.
set -eu

if [ "$#" -gt 1 ]; then
    printf 'Usage: %s [output-directory]\n' "$0" >&2
    exit 2
fi

base='https://github.com/xitoulaoxi-oss/x-kernel-chromium/releases/download/t26-watchdog-off-v2'
archive='XKernel-T26-Finals-20261201-Watchdog-Off-v2.zip'
sha256='dd747af4e3477f35020f509f6623937686997b1e1e77a38f34e1f4c1c816e85b'
dest="${1:-.}"
mkdir -p -- "$dest"
dest=$(CDPATH= cd -- "$dest" && pwd)

verify() {
    (cd -- "$1" && printf '%s  %s\n' "$sha256" "$archive" | sha256sum -c -)
}

if [ -e "$dest/$archive" ]; then
    verify "$dest"
    printf '%s\n' "$dest/$archive"
    exit 0
fi

work=$(mktemp -d "$dest/.xk-t26-download.XXXXXXXX")
cleanup() {
    rm -f -- "$work/$archive.part01" "$work/$archive.part02" "$work/$archive"
    rmdir -- "$work"
}
trap cleanup 0
trap 'exit 130' INT
trap 'exit 143' HUP TERM

for part in 01 02; do
    curl --fail --location --retry 3 --output "$work/$archive.part$part" \
        "$base/$archive.part$part"
done
cat -- "$work/$archive.part01" "$work/$archive.part02" > "$work/$archive"
verify "$work"
mv --no-clobber -- "$work/$archive" "$dest/$archive"
verify "$dest"
printf '%s\n' "$dest/$archive"
