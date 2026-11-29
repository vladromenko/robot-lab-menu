#!/bin/bash
set -eu
umask 077
root="$1"
package="$root/source/Homebrain"
mkdir -p "$root/source"
/usr/bin/ditto -x -k "$root/package.zip" "$root/source"

install_package() {
    HOMEBRAIN_INSTALL_DESTINATION="$2" HOMEBRAIN_INSTALL_OPEN=0 /bin/bash "$1/Install Homebrain.command"
}

fingerprint() {
    (cd -- "$1" && /usr/bin/find . -type f ! -name unreadable-test-file -exec /usr/bin/shasum -a 256 {} \; | LC_ALL=C /usr/bin/sort | /usr/bin/shasum -a 256)
}

refresh_checksums() {
    (cd -- "$1"; while IFS= read -r checksum_line; do
        payload_path="${checksum_line#*  }"
        /usr/bin/shasum -a 256 "$payload_path"
    done < SHA256SUMS > SHA256SUMS.new
    /bin/mv SHA256SUMS.new SHA256SUMS)
}

baseline() {
    destination="$root/$1/Homebrain Launcher"
    install_package "$package" "$destination" > "$root/$1-install.log" 2>&1
    printf '%s\n' '{"test_setting":"preserve"}' > "$destination/configs/local.json"
    printf '%s\n' 'Preserve this unrelated file.' > "$destination/keep.txt"
    before="$(fingerprint "$destination")"
}

expect_failure() {
    if install_package "$1" "$destination" > "$root/$2-failure.log" 2>&1; then
        printf 'Expected failure did not occur: %s\n' "$2" >&2
        exit 1
    fi
    after="$(fingerprint "$destination")"
    test "$before" = "$after"
    /usr/bin/codesign --verify --deep --strict "$destination/Homebrain.app"
    test ! -e "$(dirname "$destination")/.Homebrain-installer.lock"
}

expect_fresh_failure() {
    destination="$root/fresh-$2/Homebrain Launcher"
    mkdir -p "$(dirname "$destination")"
    printf '%s\n' 'Preserve adjacent files.' > "$(dirname "$destination")/keep.txt"
    if install_package "$1" "$destination" > "$root/fresh-$2-failure.log" 2>&1; then exit 1; fi
    test ! -e "$destination"
    test "$(cat "$(dirname "$destination")/keep.txt")" = 'Preserve adjacent files.'
    test ! -e "$(dirname "$destination")/.Homebrain-installer.lock"
}

baseline fresh
/usr/bin/codesign --verify --deep --strict "$destination/Homebrain.app"
install_package "$package" "$destination" > "$root/upgrade.log" 2>&1
test "$(cat "$destination/keep.txt")" = 'Preserve this unrelated file.'
/usr/bin/grep -q 'preserve' "$destination/configs/local.json"

baseline compile
/usr/bin/ditto "$package" "$root/invalid-compile"
printf '%s\n' 'This is intentionally invalid AppleScript ((((' > "$root/invalid-compile/Homebrain.app/Contents/Resources/launcher.applescript"
refresh_checksums "$root/invalid-compile"
expect_failure "$root/invalid-compile" compile

baseline signature
/usr/bin/ditto "$package" "$root/invalid-signature"
/usr/bin/xattr -w com.apple.ResourceFork signing-failure "$root/invalid-signature/Homebrain.app/Contents/Resources/headless.js"
expect_failure "$root/invalid-signature" signature

expect_fresh_failure "$root/invalid-compile" compile
expect_fresh_failure "$root/invalid-signature" signature
/usr/bin/ditto "$package" "$root/invalid-copy"
printf '%s\n' 'Unreadable incoming file.' > "$root/invalid-copy/unreadable-test-file"
/bin/chmod 000 "$root/invalid-copy/unreadable-test-file"
expect_fresh_failure "$root/invalid-copy" copy
/bin/chmod 600 "$root/invalid-copy/unreadable-test-file"

baseline copy
printf '%s\n' 'Unreadable old companion test file.' > "$destination/unreadable-test-file"
/bin/chmod 000 "$destination/unreadable-test-file"
expect_failure "$package" copy
test "$(/usr/bin/stat -f %Lp "$destination/unreadable-test-file")" = 0
/bin/chmod 600 "$destination/unreadable-test-file"

baseline rollback
/usr/bin/ditto "$package" "$root/failed-move"
helper="$root/failed-move/Homebrain.app/Contents/Resources/install-move.js"
/usr/bin/awk '/ObjC.import/ {print "    if (argv[0].slice(-8) === \"/package\") throw new Error(\"Injected replacement failure\");"} {print}' "$helper" > "$helper.new"
/bin/mv "$helper.new" "$helper"
refresh_checksums "$root/failed-move"
expect_failure "$root/failed-move" replacement
/usr/bin/grep -q 'previous installation was restored' "$root/replacement-failure.log"

baseline duplicate
installer_lock="$(dirname "$destination")/.Homebrain-installer.lock"
mkdir "$installer_lock"
printf '%s\n' "$$" > "$installer_lock/pid"
if install_package "$package" "$destination" > "$root/duplicate-failure.log" 2>&1; then exit 1; fi
test "$before" = "$(fingerprint "$destination")"
/usr/bin/grep -q 'Another Homebrain installer is running' "$root/duplicate-failure.log"
/bin/rm "$installer_lock/pid"
/bin/rmdir "$installer_lock"

mkdir "$root/collision-source" "$root/collision-destination"
printf source > "$root/collision-source/keep"
printf destination > "$root/collision-destination/keep"
if /usr/bin/osascript -l JavaScript "$package/Homebrain.app/Contents/Resources/install-move.js" "$root/collision-source" "$root/collision-destination" > "$root/collision.log" 2>&1; then exit 1; else collision_result=$?; fi
test "$collision_result" -eq 1
test "$(cat "$root/collision-source/keep")" = source
test "$(cat "$root/collision-destination/keep")" = destination
test ! -e "$root/collision-destination/collision-source"

printf '%s\n' '{"platform":"macOS","scope":"isolated installer profiles; no applications opened","fresh_install":true,"fresh_compile_failure":true,"fresh_codesign_failure":true,"fresh_copy_failure":true,"upgrade_preserves_companions":true,"compile_failure_preserves_old":true,"real_codesign_failure_preserves_old":true,"real_copy_failure_preserves_old":true,"replacement_failure_rolls_back":true,"duplicate_installer_rejected":true,"destination_collision_preserved":true,"replacement_fault":"injected into isolated move-helper copy"}'
