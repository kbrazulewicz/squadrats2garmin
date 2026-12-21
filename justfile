set dotenv-load

garmin_vol := "/Volumes/GARMIN"
garmin_directory := garmin_vol / "Garmin"

typ_directory := "src/squadrats2garmin/config/mkgmap/typ"

default_img_file := "output/squadrats-visited.img"

krystian_squadrats_id := "P2NkzJ2UfnOGnq7DNaA1Y1JZYkl1"

# List available recipes
default:
    @just --list

# Remove built wheels and generated output
clean:
    rm -f dist/squadrats2garmin-*-py3-none-any.whl
    rm -f docker/squadrats2garmin-*-py3-none-any.whl
    rm -rf output/*

# Build wheel and copy to docker context
uv-build:
    uv build --wheel

uv-publish: uv-build
    uv publish

# Build Docker image
docker: uv-build
    cp "dist/squadrats2garmin-$(uv version --short)-py3-none-any.whl" docker
    docker build \
        --build-arg MKGMAP_VERSION=r4924 \
        --build-arg SQUADRATS2GARMIN_VERSION="$(uv version --short)" \
        --tag kbrazulewicz/visitedsquadrats2garmin \
        docker

# Push Docker image
docker-push: docker
    docker push kbrazulewicz/visitedsquadrats2garmin:latest

# Run Docker image
docker-run:
    docker run \
        --env SQUADRATS_USERID={{krystian_squadrats_id}} \
        --env SQUADRATS2GARMIN_VERBOSE=true \
        --mount type=bind,source=.,target=/output \
        kbrazulewicz/visitedsquadrats2garmin

# Run tests (optionally pass file paths or pytest args)
test *args:
    uv run --all-groups pytest -v {{args}}

# Generate a grid map (pl, pl-single, es, mt, or a config file path)
grid target: clean
    #!/usr/bin/env bash
    set -euo pipefail
    case "{{target}}" in
        pl)        config="config/PL-Polska.json"; pattern="dist/europe/*-PL-*.img" ;;
        pl-single) config="tests/config/PL-Polska-single.json"; pattern="dist/europe/*-PL-*.img" ;;
        es)        config="config/ES-España.json"; pattern="dist/europe/*-ES-*.img" ;;
        mt)        config="config/MT-Malta.json"; pattern="dist/europe/*-MT-*.img" ;;
        *)         config="{{target}}"; pattern="dist/europe/*.img" ;;
    esac
    uv run grid --verbose --config-files "$config"
    ls -l $pattern
    #cp $pattern {{garmin_directory}}

# Generate visited map from KML
visited-kml kml="squadrats.kml": clean
    uv run visited --verbose --kml {{kml}} --output {{default_img_file}}

# Generate visited map from a Squadrats user ID
visited-user user_id output: clean
    uv run visited --verbose --keep --user-id {{user_id}} --output {{output}}

# Generate visited map from GeoJSON
visited-geojson geojson output=default_img_file: clean
    uv run visited --verbose --keep --geojson {{geojson}} --output {{output}}

# Generate visited map for default user and copy to Garmin
[group('visited')]
visited: visited-krystian

# Generate visited map for Krystian
[group('visited')]
visited-krystian: (visited-user krystian_squadrats_id default_img_file)

# Run mkgmap from output config and copy to Garmin
mkgmap:
    mkgmap --read-config=output/mkgmap.cfg
    mv output/gmapsupp.img {{default_img_file}}

# Compile all TYP files
typ:
    #!/usr/bin/env bash
    set -euo pipefail
    for txt in {{typ_directory}}/*.txt; do
        mkgmap --output-dir={{typ_directory}} "$txt"
        rm -f {{typ_directory}}/osmmap.*
    done

[private]
garmin-edge-check:
    [ -d "{{garmin_directory}}" ] || { echo "Target folder not found: {{garmin_directory}}" >&2; exit 1; }

[group('garmin')]
garmin-edge: garmin-edge-check visited-krystian && garmin-eject
    cp {{default_img_file}} {{garmin_directory}}

[group('garmin')]
garmin-fenix: visited-krystian (garmin-fenix-copy default_img_file)

[group('garmin')]
garmin-fenix-copy file=default_img_file:
    #!/usr/bin/env bash
    set -euo pipefail

    LOCAL_FILE="{{file}}"
    [ -f "$LOCAL_FILE" ] || { echo "Local file not found: $LOCAL_FILE" >&2; exit 1; }
    BASENAME=$(basename "$LOCAL_FILE")

    echo "Waiting for Garmin Fenix device to connect..."
    (end=$((SECONDS + 10)); until mtp-detect 2>/dev/null | grep -qi "Garmin.*Fenix"; do [ $SECONDS -ge $end ] && exit 1; sleep 1; done) && echo "Garmin Fenix connected"

    echo "Looking for top-level Garmin folder..."
    GARMIN_ID=$(
        mtp-folders | \
        awk '/^[0-9]/ && tolower($2) == "garmin" {print $1; exit}'
    )
    [ -n "$GARMIN_ID" ] || { echo "Top-level Garmin folder not found" >&2; exit 1; }

    echo "Reading Garmin file list..."
    OLD_FILE_ID=$(
        mtp-files | \
        awk -v name="$BASENAME" -v pid="$GARMIN_ID" '
            /^File ID:/ { id=$3; match_name=0 }
            $1 == "Filename:" && $2 == name { match_name=1 }
            $1 == "Parent" && $2 == "ID:" && $3 == pid && match_name { print id; exit }
        '
    )

    if [ -n "$OLD_FILE_ID" ]; then
        echo "Removing existing $BASENAME (ID: $OLD_FILE_ID)..."
        mtp-delfile -n "$OLD_FILE_ID" >/dev/null
    fi

    echo "Uploading $BASENAME to Garmin (folder ID: $GARMIN_ID)..."
    mtp-sendfile "$LOCAL_FILE" "$GARMIN_ID" >/dev/null
    echo "Uploading complete"

# Eject Garmin volume
[group('garmin')]
garmin-eject:
    diskutil eject {{garmin_vol}}