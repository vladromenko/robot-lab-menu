#!/bin/bash
set -eu
umask 077
root="$1"
counter="$2/count"
bundle="$root/Homebrain Launch Check.app"
/usr/bin/osacompile -s -l AppleScript -o "$bundle" "$root/launcher.applescript"
/usr/libexec/PlistBuddy -c 'Set :CFBundleIdentifier com.vladromenko.homebrain.launch-check' "$bundle/Contents/Info.plist" 2>/dev/null ||
    /usr/libexec/PlistBuddy -c 'Add :CFBundleIdentifier string com.vladromenko.homebrain.launch-check' "$bundle/Contents/Info.plist"
/usr/libexec/PlistBuddy -c 'Add :LSUIElement bool true' "$bundle/Contents/Info.plist"
/usr/bin/ditto "$root/headless.js" "$bundle/Contents/Resources/headless.js"
/usr/bin/codesign --force --sign - "$bundle" >/dev/null 2>&1

finish_check() {
    for check_pid in $(/usr/bin/pgrep -f "$bundle/Contents/MacOS/applet" || true); do
        check_command="$(/bin/ps -p "$check_pid" -o command= || true)"
        case "$check_command" in "$bundle/Contents/MacOS/applet"*) /bin/kill -TERM "$check_pid" ;; esac
    done
}
trap finish_check EXIT
/usr/bin/open "$bundle"
/bin/sleep 0.2
/usr/bin/open "$bundle"
/usr/bin/open "$bundle"
/bin/sleep 5
test "$(cat "$counter")" = 1
/bin/sleep 1
/usr/bin/open "$bundle"
/bin/sleep 3
test "$(cat "$counter")" = 2
printf '%s\n' '{"platform":"macOS","native_applet_event_test":true,"rapid_duplicate_opens_coalesced":true,"later_reopen_accepted":true,"worker":"isolated two-second fixture; no SSH, browser or robot operations","real_production_browser_test":false}'
