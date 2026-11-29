"""Verify the installer in isolated Mac folders without opening any applications."""

import argparse
import hashlib
import json
import re
import shlex
import subprocess
from pathlib import Path
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]


def ssh_arguments(args) -> list:
    if not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_.@-]{0,199}", args.ssh):
        raise ValueError("Use an existing SSH alias or user@host.")
    values = ["ssh", "-o", "BatchMode=yes", "-o", "StrictHostKeyChecking=yes", "-o", "ConnectTimeout=6"]
    if args.identity:
        values += ["-i", str(args.identity), "-o", "IdentitiesOnly=yes"]
    if args.host_key_alias:
        if not re.fullmatch(r"[A-Za-z0-9_.-]+", args.host_key_alias):
            raise ValueError("Invalid existing host-key alias.")
        values += ["-o", "HostKeyAlias=" + args.host_key_alias]
    return values + [args.ssh]


def run_checks(args) -> dict:
    ssh = ssh_arguments(args)
    command = 'umask 077; /usr/bin/mktemp -d "$HOME/Downloads/Homebrain-installer-check.XXXXXX"'
    remote = subprocess.check_output(ssh + [command], text=True).strip()
    if not re.fullmatch(r"/Users/[^/\n]+/Downloads/Homebrain-installer-check\.[A-Za-z0-9]+", remote):
        raise ValueError("The Mac did not return the expected isolated test directory.")
    scp = ["scp", *ssh[1:-1]]
    for source, name in [(args.package, "package.zip"), (ROOT / "scripts/mac_installer_checks.sh", "checks.sh")]:
        subprocess.run(scp + [str(source), args.ssh + ":" + remote + "/" + name], capture_output=True, check=True)
    result = subprocess.run(ssh + ["/bin/bash " + shlex.quote(remote + "/checks.sh") + " " + shlex.quote(remote)],
                            text=True, capture_output=True, check=False)
    if result.returncode:
        raise RuntimeError("Mac installer checks failed. Logs are preserved in " + remote + ". " + result.stderr[-1000:])
    report = json.loads(result.stdout.splitlines()[-1])
    with ZipFile(args.package) as archive:
        installer = archive.read("Homebrain/Install Homebrain.command")
    report["installer_sha256"] = hashlib.sha256(installer).hexdigest()
    report["package_sha256"] = hashlib.sha256(args.package.read_bytes()).hexdigest()
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ssh", required=True)
    parser.add_argument("--identity", type=Path)
    parser.add_argument("--host-key-alias")
    parser.add_argument("--package", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    report = run_checks(args)
    args.output.write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
