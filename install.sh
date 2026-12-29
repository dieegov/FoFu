#!/usr/bin/env bash
set -euo pipefail

die() {
    printf 'FoFu: %s\n' "$*" >&2
    exit 1
}

download() {
    if command -v curl >/dev/null; then
        curl -fsSL --retry 2 "$1" -o "$2"
    else
        wget -qO "$2" "$1"
    fi
}

install_fofu() {
    [[ $(uname -s) == Linux ]] || die 'Run this on the Linux server that will host FoFu.'
    command -v docker >/dev/null || die 'Install Docker Engine and the Compose plugin first: https://docs.docker.com/engine/install/'
    command -v ip >/dev/null || die 'Install iproute2 and try again.'
    docker compose version || die 'Install the Docker Compose plugin.'
    docker compose up --help | grep -- '--wait-timeout' >/dev/null || die 'Update Docker Compose to a version with up --wait-timeout.'
    local endpoint
    endpoint=${DOCKER_HOST:-$(docker context inspect --format '{{.Endpoints.docker.Host}}')}
    [[ $endpoint == unix://* ]] || die 'Run this installer on the Docker host using a local Docker socket.'
    docker info >/dev/null || die 'Start Docker and check that your user can run docker info.'
    [[ -t 0 ]] || die 'Open a terminal to answer the setup questions.'
    umask 077
    if [[ ${1:-} == --local ]]; then
        [[ -f compose.yaml && -f bootstrap.py && -f config.example.json ]] || die 'Run bash install.sh --local from the FoFu repository.'
    else
        local dest=${FOFU_DIR:-$HOME/fofu}
        [[ ! -e $dest && ! -L $dest ]] || die "$dest already exists. For an existing checkout run cd \"$dest\" and bash install.sh --local."
        stage=$(mktemp -d)
        trap 'rm -rf -- "$stage"' EXIT
        printf 'Downloading FoFu into %s\n' "$dest"
        download https://codeload.github.com/dieegov/FoFu/tar.gz/refs/heads/main "$stage/source.tar.gz" || die 'Download failed. Check your connection and the repository URL.'
        mkdir "$stage/source"
        tar -xzf "$stage/source.tar.gz" --strip-components=1 -C "$stage/source"
        [[ -f $stage/source/bootstrap.py && -f $stage/source/compose.yaml ]] || die 'Incomplete source archive.'
        mv -T -n "$stage/source" "$dest"
        [[ ! -d $stage/source ]] || die "Could not create $dest."
        cd "$dest"
    fi
    if [[ -f fofu-data/config.json ]]; then
        printf 'Existing configuration preserved in %s/fofu-data. To start it, run docker compose up -d\n' "$PWD"
        return
    fi
    [[ ! -e .env && ! -e fofu-data ]] || die 'Found .env or fofu-data. Use a clean directory to avoid replacing settings.'
    local active
    active=$(docker compose ps --all --quiet fofu)
    [[ -z $active ]] || die 'This Compose project already has a FoFu container. Choose another directory name.'
    export FOFU_UID FOFU_GID FOFU_LAN FOFU_SERVICES FOFU_TVS
    FOFU_UID=$(id -u)
    FOFU_GID=$(id -g)
    FOFU_LAN=$(ip -4 -o addr show scope global | awk '$2 !~ /^(docker|br-|veth|tailscale|wg|tun|virbr)/ {print $2, $4}')
    FOFU_SERVICES=$(docker ps --format '{{.Names}} {{.Ports}}' | awk 'tolower($1) ~ /arvio|jellyfin/')
    FOFU_TVS=''
    if command -v sdb >/dev/null; then
        FOFU_TVS=$(sdb devices 2>/dev/null | awk '$2=="device" {split($1,a,":");print a[1]}' || true)
    fi
    printf 'Building FoFu. The first build downloads Python and FFmpeg.\n'
    docker compose build --quiet fofu
    mkdir -m 700 fofu-data
    if ! docker compose run --rm --no-deps -e FOFU_LAN -e FOFU_SERVICES -e FOFU_TVS fofu python bootstrap.py; then
        rmdir fofu-data 2>/dev/null || true
        die "Setup stopped. To retry, run cd \"$PWD\" and bash install.sh --local."
    fi
    printf 'FOFU_UID=%s\nFOFU_GID=%s\n' "$FOFU_UID" "$FOFU_GID" > .env
    docker compose up -d --wait --wait-timeout 75 fofu || die 'Settings saved. Run docker compose logs --tail 30 fofu to diagnose startup.'
    printf '\nFoFu is ready. Copy %s/fofu-data/dist/tv to the signing computer.\n' "$PWD"
    printf 'Next: enable Developer Mode on your TV and follow step 3 of README.md.\n'
}

install_fofu "$@" </dev/tty
