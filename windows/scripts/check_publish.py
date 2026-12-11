"""Pre-publish privacy check (AGENTS.md: never publish addresses, keys, captures).

Scans the files git would commit (staged, or all tracked+untracked-not-ignored
with --all) for:
  * this PC's real Bluetooth addresses (local radio + every paired device the
    Windows PnP tree knows), in any byte order or separator;
  * any MAC-looking string not in the allowlist of test dummies;
  * the Windows user profile path or user name;
  * forbidden file types (ETL traces, IQ captures, firmware images).
Prints only file:line and the category, never the matched value.
Exit 1 on any finding. Installed as .git/hooks/pre-commit.
"""

import getpass
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DUMMY = {"11:22:33:44:55:66", "00:00:00:00:00:00", "aa:bb:cc:dd:ee:ff"}
MAC = re.compile(r"\b(?:[0-9A-Fa-f]{2}[:-]){5}[0-9A-Fa-f]{2}\b")
FORBIDDEN = {".etl", ".cf32", ".iq", ".ipsw", ".bin", ".img4", ".im4p", ".pcap", ".pcapng"}


def real_addresses():
    if sys.platform != "win32":
        return set()
    ps = (
        "Get-PnpDevice | ? { $_.InstanceId -match 'BTH|BLUETOOTH' } | % { "
        "if ($_.InstanceId -match '(?<![0-9A-F])([0-9A-F]{12})(?![0-9A-F])') { $Matches[1] } }"
    )
    out = subprocess.run(["powershell.exe", "-NoProfile", "-Command", ps],
                         capture_output=True, text=True).stdout.split()
    try:
        sys.path.insert(0, str(ROOT / "development/ULLA"))
        from ntpods_ulla_probe import local_radio_address
        out.append(local_radio_address()[::-1].hex().upper())
    except Exception:
        pass
    forms = set()
    for a in {x.upper() for x in out if re.fullmatch(r"[0-9A-Fa-f]{12}", x)}:
        pairs = [a[i:i + 2] for i in range(0, 12, 2)]
        for seq in (pairs, pairs[::-1]):
            for sep in ("", ":", "-", " "):
                forms.add(sep.join(seq).lower())
    return forms


def candidate_files(all_files):
    if all_files:
        cmd = ["git", "ls-files", "--cached", "--others", "--exclude-standard"]
    else:
        cmd = ["git", "diff", "--cached", "--name-only", "--diff-filter=ACMR"]
    out = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, check=True)
    return [ROOT / f for f in out.stdout.splitlines() if f]


def main():
    forms = real_addresses()
    user = getpass.getuser().lower()
    profile = re.compile(r"[A-Za-z]:[\\/]+Users[\\/]+" + re.escape(user), re.I)
    findings = 0
    for path in candidate_files("--all" in sys.argv):
        rel = path.relative_to(ROOT).as_posix()
        if path.suffix.lower() in FORBIDDEN:
            print(f"{rel}: forbidden file type"); findings += 1
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        for n, line in enumerate(text.splitlines(), 1):
            low = line.lower()
            if any(f in low for f in forms):
                print(f"{rel}:{n}: real Bluetooth address"); findings += 1
            for m in MAC.finditer(line):
                if m.group(0).lower().replace("-", ":") not in DUMMY:
                    print(f"{rel}:{n}: MAC-like value"); findings += 1
            if profile.search(line):
                print(f"{rel}:{n}: user profile path"); findings += 1
            if path.name != "check_publish.py" and re.search(rf"\b{re.escape(user)}\b", low):
                print(f"{rel}:{n}: user name"); findings += 1
    print(f"check_publish: {findings} finding(s), {len(forms) // 8} real address(es) checked")
    return 1 if findings else 0


if __name__ == "__main__":
    sys.exit(main())
