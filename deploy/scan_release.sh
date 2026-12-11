#!/bin/sh
set -eu
scanner='aquasec/trivy:0.77.0@sha256:6c905f47039ccead7e05e9c452b9a880e02d5a410d7eb6b70fa71fd9f7f54a36'
[ "$#" -gt 0 ] || { echo "Pass at least one fully resolved Docker image" >&2; exit 2; }
scratch=$(mktemp -d)
trap 'rm -rf "$scratch"' EXIT HUP INT TERM
status=0
for image in "$@"; do
    echo "Scanning $image"
    docker save "$image" -o "$scratch/image.tar"
    if ! docker run --rm -v "$scratch:/scan" "$scanner" image         --cache-dir /scan/cache --input /scan/image.tar --scanners vuln --severity HIGH,CRITICAL --exit-code 1; then
        status=1
    fi
done
exit "$status"
