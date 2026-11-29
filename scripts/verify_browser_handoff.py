"""Exercise the actual file-form session handoff in installed Linux Chromium."""

import argparse
import json
import os
import subprocess
import tempfile
from pathlib import Path

from verify_live_launcher import ROOT, SSHHarness, free_port, open_tunnel, read_remote, validate_descriptor
import shlex


def form(path: Path, deployment: dict, local: str, ticket: dict) -> None:
    script = "const c=require('./native/core.js'); const v=JSON.parse(require('fs').readFileSync(0)); process.stdout.write(c.form(v.local,v.deployment,v.ticket));"
    payload = json.dumps({"local": local, "deployment": deployment, "ticket": ticket}).encode()
    completed = subprocess.run(["node", "-e", script], input=payload, capture_output=True, cwd=ROOT, check=True)
    fd = os.open(path, os.O_CREAT | os.O_TRUNC | os.O_WRONLY, 0o600)
    with os.fdopen(fd, "wb") as stream:
        stream.write(completed.stdout)


def browser_check(page, context, server, reader: str, directory: Path, deployment: dict, local: str, private: Path) -> dict:
    expected = local + deployment["service"]["workspace_path"]
    failures = []
    page.on("response", lambda reply: failures.append(reply.status) if
            reply.url.startswith(local + "/api/") and reply.status in (401, 403) else None)
    for _ in range(2):
        ticket = read_remote(server, reader, directory, "handoff")
        file = private / "open-workspace.html"
        form(file, deployment, local, ticket)
        page.goto(file.as_uri())
        page.wait_for_url(expected, timeout=15000)
        page.wait_for_timeout(1200)
        file.unlink()
        if not context.cookies(local):
            raise ValueError("The real browser did not accept the handoff session cookie.")
    if failures:
        raise ValueError("The authenticated workspace returned unauthorized API responses after the handoff.")
    label = page.locator(".build-status").inner_text()
    if deployment["source_commit"][:7] not in label:
        raise ValueError("The loaded application's build label does not identify the deployed revision.")
    return {"platform": "Linux", "browser_engine": "Chromium", "file_origin_form_post": "passed",
            "workspace_loaded_twice": True, "session_cookie": "present", "unauthorized_workspace_responses": failures,
            "loaded_application_build_label": label, "tokens_in_url": False,
            "viewer_gamepad_audio": "pending_attended_mac", "physical_actions": 0}


def submit_ticket(page, private: Path, deployment: dict, local: str, ticket: dict) -> int:
    file = private / "lifecycle-open.html"
    form(file, deployment, local, ticket)
    endpoint = local + deployment["authentication"]["post_path"]
    with page.expect_response(lambda response: response.url == endpoint) as submitted:
        page.goto(file.as_uri())
    file.unlink()
    return submitted.value.status


def lifecycle_check(browser, server, reader: str, directory: Path, deployment: dict, local: str, private: Path) -> dict:
    context = browser.new_context()
    page = context.new_page()
    ticket = read_remote(server, reader, directory, "handoff")
    if submit_ticket(page, private, deployment, local, ticket) != 303:
        raise ValueError("The initial browser handoff was not accepted.")
    page.wait_for_url(local + deployment["service"]["workspace_path"])
    if submit_ticket(page, private, deployment, local, ticket) != 401:
        raise ValueError("A reused handoff ticket was accepted.")
    context.clear_cookies()
    rejected = page.request.get(local + "/api/lab/v1/overview").status
    if rejected not in (401, 403):
        raise ValueError("The protected application accepted an absent authentication cookie.")
    fresh = read_remote(server, reader, directory, "handoff")
    if submit_ticket(page, private, deployment, local, fresh) != 303:
        raise ValueError("A fresh handoff did not restore the expired-cookie case.")
    page.wait_for_url(local + deployment["service"]["workspace_path"])
    if not context.cookies(local):
        raise ValueError("The fresh handoff did not restore the session cookie.")
    expired = read_remote(server, reader, directory, "handoff")
    remaining = int(expired["expires_in_s"] * 1000) + 1000
    while remaining > 0:
        pause = min(30000, remaining)
        page.wait_for_timeout(pause)
        remaining -= pause
    if submit_ticket(page, private, deployment, local, expired) != 401:
        raise ValueError("An expired ticket was accepted by the actual browser handoff.")
    context.close()
    return {"reused_ticket_rejected": True, "expired_ticket_rejected": True,
            "expired_cookie_reopening": "passed with cookie removal in an isolated browser context",
            "natural_eight_hour_cookie_expiry": "not waited", "scope": "Linux Chromium; no Mac user cookies changed"}


def navigation_guard(route) -> None:
    request = route.request
    allowed = request.method == "GET" or (request.method == "POST" and request.url.endswith("/api/lab/v1/select"))
    if request.method == "POST" and request.url.endswith("/api/lab/v1/actions"):
        allowed = request.post_data_json.get("action") == "prepare_session"
    if allowed:
        route.continue_()
    else:
        route.abort()


def robot_navigation(browser, authenticated, local: str, robot: str, active: bool) -> dict:
    context = browser.new_context(storage_state={"cookies": authenticated.cookies(), "origins": []})
    context.route("**/api/**", navigation_guard)
    page = context.new_page()
    page.goto(local + "/lab")
    entry = page.locator(".robot-entry").filter(has=page.get_by_role("heading", name=robot.upper(), exact=True))
    entry.get_by_role("button", name="Control", exact=True).click()
    workspace = page.get_by_role("region", name=robot.upper() + " physical control")
    workspace.wait_for()
    result = {"robot": robot, "control_workspace": "opened", "start_control_clicked": False}
    if active:
        result["record_workspace"] = "not opened: an existing session is active or unresolved"
    else:
        with page.expect_response(lambda response: response.url.endswith("/api/lab/v1/actions")) as prepared:
            with page.expect_response(lambda response: response.url.endswith("/api/lab/v1/select")) as selected:
                entry.get_by_role("button", name="Record", exact=True).click()
        identifier = selected.value.json()["session_id"]
        page.wait_for_timeout(1800)
        snapshot = page.request.get(local + "/api/lab/v1/sessions/" + identifier).json()
        result.update(record_workspace="opened", session_id=identifier, state=snapshot["state"],
                      preparation=prepared.value.json(), visible_messages=page.get_by_role("alert").all_inner_texts(),
                      blockers=snapshot["blockers"], recording=snapshot["recording"], native_ids=snapshot["native_ids"])
        if snapshot["state"] in ("enabled", "starting", "recording") or snapshot["recording"].get("active"):
            raise ValueError("Navigation unexpectedly enabled a controller or recorder.")
    context.close()
    return result


def project_navigation(browser, authenticated, local: str) -> dict:
    context = browser.new_context(storage_state={"cookies": authenticated.cookies(), "origins": []})
    context.route("**/api/**", navigation_guard)
    page = context.new_page()
    page.goto(local + "/lab")
    page.get_by_role("button", name="Projects", exact=True).click()
    with page.expect_response(lambda response: "/tasks?project_id=smart-swarm" in response.url):
        page.locator(".project-card").filter(has_text="Smart Swarm").click()
    row = page.locator(".task-row").first
    title = row.get_by_role("heading").inner_text()
    with page.expect_response(lambda response: response.url.endswith("/api/lab/v1/select")) as selected:
        row.get_by_role("button", name="Open task", exact=True).click()
    page.locator(".workspace .instruction").wait_for()
    instruction = page.locator(".workspace .instruction").inner_text()
    identifier = selected.value.json()["session_id"]
    result = {"project": "Smart Swarm", "first_presented_task": title, "session_id": identifier,
              "instruction": instruction, "task_opened": True, "project_actions_clicked": False}
    context.close()
    return result


def navigation_check(browser, authenticated, local: str) -> dict:
    overview = authenticated.request.get(local + "/api/lab/v1/overview").json()
    active = any(row["state"] in ("enabled", "starting", "recording", "saving", "checking", "unknown")
                 or row.get("recording", {}).get("active") for row in overview["sessions"])
    robots = [robot_navigation(browser, authenticated, local, robot, active) for robot in ("so101", "rosmaster", "tank")]
    return {"scope": "actual deployed /lab in Linux Chromium; isolated cookies/storage; no motion or recording",
            "robots": robots, "smart_swarm": project_navigation(browser, authenticated, local),
            "physical_actions": 0, "mac_visual_acceptance": "pending"}


def run(directory: Path, private: Path, control: str, lifecycle: bool = False, navigation: bool = False) -> dict:
    from playwright.sync_api import sync_playwright

    server = SSHHarness(private)
    reader = "python3 -c " + shlex.quote((ROOT / "native/remote.py").read_text())
    try:
        deployment = read_remote(server, reader, directory, "descriptor")
        validate_descriptor(deployment)
        local = open_tunnel(server, control, free_port(), deployment)
        with sync_playwright() as engine:
            browser = engine.chromium.launch(headless=True, args=["--disable-gpu"])
            try:
                context = browser.new_context()
                page = context.new_page()
                report = browser_check(page, context, server, reader, directory, deployment, local, private)
                report["browser_version"] = browser.version
                report["source_commit"] = deployment["source_commit"]
                if lifecycle:
                    report["lifecycle"] = lifecycle_check(browser, server, reader, directory, deployment, local, private)
                if navigation:
                    report["navigation"] = navigation_check(browser, context, local)
                return report
            finally:
                browser.close()
    finally:
        subprocess.run(["ssh", "-F", str(server.config), "-S", control, "-O", "exit", "homebrain-test"],
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False)
        server.close()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--handover", type=Path, default=Path.home() / ".local/share/homebrain-lab/handover")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--lifecycle", action="store_true")
    parser.add_argument("--navigation", action="store_true")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="launcher-browser-", dir=ROOT.parents[1]) as private:
        with tempfile.TemporaryDirectory(prefix="hb-browser-socket-") as sockets:
            result = run(args.handover, Path(private), str(Path(sockets) / "ssh"), args.lifecycle, args.navigation)
    args.output.write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
