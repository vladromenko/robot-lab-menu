#!/bin/bash
set -eu
umask 077
source_dir="$(cd -- "$(dirname "$0")" && pwd -P)"
destination="${HOMEBRAIN_INSTALL_DESTINATION:-$HOME/Applications/Homebrain Launcher}"
case "$destination" in /*) ;; *) printf '%s\n' 'The installation path must be absolute.' >&2; exit 1 ;; esac
parent="$(dirname "$destination")"
mkdir -p "$parent"
parent="$(cd -- "$parent" && pwd -P)"
destination="$parent/$(basename "$destination")"
lock="$parent/.Homebrain-installer.lock"
stage_dir=""
backup=""
placed_new=0
committed=0

move_install() {
    /usr/bin/osascript "$stage_dir/install-move.scpt" "$1" "$2"
}

restore_install() {
    if [ -n "$backup" ] && [ -d "$backup" ]; then
        if [ -e "$destination" ]; then
            move_install "$destination" "$destination.failed-${stage_dir##*.}" || return 1
        fi
        move_install "$backup" "$destination" || return 1
        printf '%s\n' 'The previous installation was restored.' >&2
    elif [ "$placed_new" = 1 ] && [ -e "$destination" ]; then
        move_install "$destination" "$destination.failed-${stage_dir##*.}" || return 1
    fi
}

finish_install() {
    install_result=$?
    trap - EXIT INT TERM
    if [ "$committed" != 1 ]; then
        if ! restore_install; then
            printf 'Automatic restore failed. The previous installation is preserved at %s\n' "$backup" >&2
            install_result=1
        fi
    fi
    if [ -n "$stage_dir" ]; then /bin/rm -rf "$stage_dir"; fi
    /bin/rm -f "$lock/pid"
    /bin/rmdir "$lock" 2>/dev/null || true
    exit "$install_result"
}

claim_install() {
    if ! /bin/mkdir "$lock" 2>/dev/null; then
        previous_pid="$(cat "$lock/pid" 2>/dev/null || true)"
        case "$previous_pid" in ''|*[!0-9]*) printf '%s\n' 'Another Homebrain installer owns the install lock.' >&2; exit 1 ;; esac
        if /bin/kill -0 "$previous_pid" 2>/dev/null; then
            printf '%s\n' 'Another Homebrain installer is running.' >&2
            exit 1
        fi
        /bin/rm -f "$lock/pid"
        /bin/rmdir "$lock"
        /bin/mkdir "$lock"
    fi
    printf '%s\n' "$$" > "$lock/pid"
    trap finish_install EXIT
    trap 'exit 130' INT
    trap 'exit 143' TERM
}

stage_install() {
    test ! -L "$destination"
    if [ -e "$destination" ] && [ ! -d "$destination" ]; then
        printf '%s\n' 'The installation path is an existing file. Choose a directory.' >&2
        exit 1
    fi
    stage_dir="$(mktemp -d "$parent/.Homebrain-stage.XXXXXX")"
    payload="$stage_dir/package"
    mkdir "$payload"
    if [ -d "$destination" ]; then /usr/bin/ditto "$destination" "$payload"; fi
    /usr/bin/ditto "$source_dir" "$payload"
    /usr/bin/ditto "$payload/Homebrain.app/Contents/Resources/install-move.js" "$stage_dir/install-move.js"
    /usr/bin/osacompile -l JavaScript -o "$stage_dir/install-move.scpt" "$stage_dir/install-move.js"
    backup="$destination.previous-${stage_dir##*.}"
}

verify_payload() {
    (cd -- "$1" && /usr/bin/shasum -a 256 -c SHA256SUMS >/dev/null)
    for name in 'Robot_Lab.command' 'Homebrain.command' 'Homebrain Settings.command' 'Install Homebrain.command'; do
        test -x "$1/$name"
        /bin/bash -n "$1/$name"
    done
    test -d "$1/src/robot_platform"
    test -f "$1/configs/runtime.example.json"
}

set_plist() {
    /usr/libexec/PlistBuddy -c "Set :$1 $3" "$plist" 2>/dev/null ||
        /usr/libexec/PlistBuddy -c "Add :$1 $2 $3" "$plist"
}

configure_bundle() {
    plist="$compiled/Contents/Info.plist"
    set_plist CFBundleName string Homebrain
    set_plist CFBundleDisplayName string Homebrain
    set_plist CFBundleIconFile string Homebrain.icns
    set_plist CFBundleIdentifier string com.vladromenko.homebrain.launcher
    set_plist NSAppleEventsUsageDescription string 'Homebrain can reuse its workspace tab in your chosen browser.'
    set_plist NSLocalNetworkUsageDescription string 'Homebrain connects to your saved laboratory SSH host.'
    set_plist LSMultipleInstancesProhibited bool true
    set_plist NSHighResolutionCapable bool true
    set_plist LSMinimumSystemVersion string 12.0
    set_plist CFBundleShortVersionString string 0.2.0
    set_plist CFBundleVersion string 0.2.2
}

compile_bundle() {
    compiled="$stage_dir/Homebrain.app"
    resources="$payload/Homebrain.app/Contents/Resources"
    /usr/bin/osacompile -s -l AppleScript -o "$compiled" "$resources/launcher.applescript"
    for name in homebrain.js headless.js remote.py ssh-askpass launcher.applescript Homebrain.icns install-move.js build-info.json; do
        /usr/bin/ditto "$resources/$name" "$compiled/Contents/Resources/$name"
    done
    configure_bundle
    /usr/bin/codesign --force --sign - "$compiled"
    /usr/bin/codesign --verify --deep --strict "$compiled"
    /bin/rm -rf "$payload/Homebrain.app"
    /bin/mv "$compiled" "$payload/Homebrain.app"
    verify_payload "$payload"
}

commit_install() {
    if [ -e "$destination" ]; then move_install "$destination" "$backup"; fi
    move_install "$payload" "$destination"
    placed_new=1
    verify_payload "$destination"
    /usr/bin/codesign --verify --deep --strict "$destination/Homebrain.app"
    if [ "${HOMEBRAIN_INSTALL_OPEN:-1}" = 1 ]; then /usr/bin/open "$destination/Homebrain.app"; fi
    committed=1
    printf 'Installed Homebrain in %s\n' "$destination"
    if [ -d "$backup" ]; then printf 'Previous installation preserved in %s\n' "$backup"; fi
}

claim_install
stage_install
verify_payload "$payload"
compile_bundle
commit_install
