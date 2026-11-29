# Homebrain Mac launcher

Homebrain.app opens the existing Homebrain Lab application through one SSH tunnel bound to Mac loopback. The integration project owns the interface, sessions, native controllers and recordings. This repository supplies the Mac app, connection setup and independent Robot Lab recovery menu.

Quit the Homebrain applet before upgrading so the next open loads the replacement applet. Install Homebrain.command stages the complete package, checks its SHA256SUMS, compiles and signs the app with built-in macOS tools, and only then replaces ~/Applications/Homebrain Launcher. Failed compilation, signing or copying leaves the previous installation intact. Replacement failure restores it. Successful upgrades retain a sibling Homebrain Launcher.previous-* backup, local recovery configuration and unrelated companion files. The installer does not change Dock preferences; the existing Homebrain Dock item keeps the same application path and bundle ID.

Homebrain.command opens the installed app from Terminal. Homebrain Settings.command opens connection dialogs. Robot_Lab.command remains the five-program recovery menu. Keep the extracted package together. The main app requires no Mac Python or robotics environment.

## Opening and identity

The saved locator is ~/Library/Application Support/Homebrain/locator.json. It uses the existing SSH alias, trusted host key and credentials, the remote handover directory, local port and browser. HOMEBRAIN_LAB_HANDOVER_DIR can override the remote directory. Routine opening uses these saved settings.

The canonical Mac address is **http://127.0.0.1:18490/lab**. Port 8090 belongs to Homebrain's internal service and is not the Mac entry point. A busy local port or different service produces an error rather than opening that service.

Each explicit opening reads the current homebrain-lab.json through SSH, validates homebrain.lab.v1 and the pinned allowlisted operations, and compares the tunneled service revision. It then compares health.frontend, /lab-assets/build.json, the /lab document and every declared served asset by SHA256. After a full successful check of the same revision/manifest, subsequent opens reuse its large WASM checksum proof while rechecking /lab and the JavaScript/CSS files. Health still verifies all server assets; a changed revision or manifest requires a full new check. The backend and frontend must identify the same revision. Missing, stale, dirty or mismatched application files fail visibly. The launcher saves the checked build in application-build.json, separately from connection status. The packaged build-info.json identifies the launcher source revision.

Standard browser opening uses macOS Launch Services. Saved automation preferences migrate to this mode, avoiding the previously observed Chrome Apple-events timeout. The current Mac preference remains Safari. Explicit later opens may create another tab; rapid duplicate app events are coalesced. Browser capabilities are accepted separately from entry to the page.

The one-use handoff ticket travels in a private temporary form POST, never in a URL. The form is removed after at most 30 seconds. Reopening issues a fresh ticket after cookie expiry. The server retains selected tasks and owns native disconnect behavior. The applet checks the current published descriptor and restores its viewing tunnel every 20 seconds without issuing authentication, bootstrap, robot or recording operations.

## Status and browser limits

**Connected** means the tunnel reached the declared service. **Opened** means macOS accepted the browser-opening request. An **authenticated workspace** requires application acknowledgement; the current deployment declares no bounded per-open receipt operation. The launcher therefore does not claim authenticated readiness from an opening request. workspace-status.json and connection-status.json keep these facts separate.

The integration currently declares Chrome, with viewer/gamepad/audio marked pending. The actual installed Safari path previously consumed its one-use ticket. This establishes Safari page entry only. Actual Mac camera display, websocket control transport, gamepad, microphone/audio and embedded viewer remain attended checks. Linux Chromium authentication/navigation evidence does not substitute for them. The integration owner has the capability reconciliation and per-open receipt requests in the existing shared handover.

The intended current landing screen is **Choose your robot**, with **SO101**, **ROSMASTER** and **TANK** cards and **Control / Record / Sensors / Simulation**. Smart Swarm is under **Projects → Smart Swarm → Open task**. Navigation does not require Start control or Start recording. Availability and task blockers belong to the existing application.

## Validation and scope

The finishing pass checks 23 JavaScript cases, 15 Python cases, native style and shell syntax. Real macOS isolated installer profiles cover fresh installation, successful upgrade, fresh/upgrade copy/compile/signing failures, replacement rollback, duplicate installer exclusion and destination collision. No production application is opened by the installer checks.

A real isolated Mac SSH tunnel verified refreshed deployment discovery, duplicate reuse, disconnect/reconnect and all served operator build hashes against integration revision a128ff77403c9ba695e1df1c8efa64b1d8b5990b, UI hash 00f7400ea43216c993004d73a9204179d3cec3d91797ae479842d54142095689. A native applet with an inert worker verified duplicate open events. These checks preserve the user's existing tunnel and host programs. They do not establish Wi-Fi interruption or sleep/wake behavior.

Linux Chromium checks use the real deployed service, private file-form POST, reused/expired ticket rejection, and renewal after removing only the test context's cookie. Natural eight-hour cookie expiry is not waited out. Navigation checks permit only selection and nonactuating preparation; they never click enable, start control or start recording. Physical STOP and robot behavior require the attended native procedure.

Evidence is in mac-install-check.json, mac-installer-check.json, mac-transport-check.json, mac-duplicate-check.json, browser-handoff-check.json and served-application-check.json in this docs directory. Literal Finder double-click, actual Mac visual acceptance and sleep/Wi-Fi remain separately labeled. No training or optimizer operation was launched.

## Build and checks

Run npm ci, npm test, npm run check, python3 scripts/check_style.py, and PYTHONPATH=src python3 -m unittest discover -s tests -v. Build from a clean committed source into a new directory with python3 scripts/build_mac.py --output /absolute/output/path. --allow-dirty is reserved for isolated development checks. Pillow is needed only on the build host for the existing Homebrain icon.
