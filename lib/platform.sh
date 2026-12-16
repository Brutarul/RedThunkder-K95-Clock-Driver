OS_RELEASE_PATH=${OS_RELEASE_PATH:-/etc/os-release}

detect_platform() {
    local os_id=""

    if [[ -r "$OS_RELEASE_PATH" ]]; then
        os_id=$(
            . "$OS_RELEASE_PATH"
            printf '%s' "${ID:-}"
        )
    fi

    case "$os_id" in
        fedora|arch)
            printf '%s\n' "$os_id"
            ;;
        *)
            printf 'Unsupported operating system: %s\n' "${os_id:-unknown}" >&2
            return 1
            ;;
    esac
}

setup_platform() {
    PLATFORM=$(detect_platform) || return 1
    export PLATFORM

    case "$PLATFORM" in
        fedora)
            RELABEL_SELINUX=1
            ;;
        arch)
            RELABEL_SELINUX=0
            ;;
    esac
}
