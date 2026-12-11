"""Offline repository guard. Read exact Git objects, never execute repository files."""
import collections
import os
from pathlib import Path
import re
import subprocess
import sys
import unicodedata

ROOT = Path(__file__).resolve().parents[1]
# Only hashes of reviewed public assets are allowed for opaque content.
ASSETS = set()  # generated per repository
HUB = False
DENY = re.compile(
    r"(?i)(?:^|/)(?:\.storage|secrets?|backups?|imports?|exports?|\.ssh|\.aws|"
    r"gateway-config|\.kube|\.gnupg|node_modules|\.venv|__pycache__)(?:/|$)"
    r"|(?:^|/)(?:\.env(?:\..*)?|\.netrc|\.npmrc|id_(?:rsa|dsa|ecdsa|ed25519)|"
    r"secrets?\.ya?ml|(?:clients|credentials?|config\.local|auth|tokens?|service[-_]account)\.json|"
    r"(?:credentials?|secrets?|passwords?)\.(?:ini|txt|toml)|configuration\.ya?ml)$"
    r"|\.(?:env|pem|pfx|p12|p8|jks|key|kdbx|ovpn|sqlite\d*|db\d*|dump|bak|backup|"
    r"sql|har|pcap(?:ng)?|log|xlsx?|xls[mxb]|ods|ofx|qif|mt940|pdf|zip|gz|bz2|7z|tgz|rar|tar|"
    r"csv|tsv|ndjson|jsonl|pyc|jpe?g|heic|tiff?)(?:[-.](?:wal|shm|journal|old|bak|\d+))?$"
)
RULES = {
    "private key": r"-----BEGIN (?:[A-Z0-9 ]+ )?PRIVATE KEY(?: BLOCK)?-----",
    "provider credential": r"(?:gh[pousr]_[\w-]{25,}|github_pat_[\w-]{30,}|(?:AKIA|ASIA)[A-Z0-9]{16}|"
                           r"sk-(?:proj-|svcacct-)?[\w-]{21,}|(?:sk|rk)_live_\w{12,}|AIza[\w-]{32,}|"
                           r"xox[baprs]-[\w-]{16,}|glpat-[\w-]{16,}|eyJ[\w-]{8,}\.[\w-]{8,}\.[\w-]{10,})",
    "credential URL": r"\b[a-z][a-z0-9+.-]*://[^\s/:@'\"$<>]+:[^\s/@'\"$<>]+@|"
                      r"(?:/api/webhook/|hooks\.slack\.com/services/|discord\.com/api/webhooks/)[\w/-]{14,}",
    "authorization": r"\b(?:bearer|basic)\s+[a-z0-9._+/=-]{20,}",
    "financial identifier": r"(?<!\w)(?:BE(?:[ .-]?\d){14}|LV[ .-]?\d{2}[ .-]?[A-Z]{4}(?:[ .-]?\d){13})(?!\w)",
    "hardware identifier": r"(?<![a-z])(?:va|ib|ru|bu|su|br|tr|wr)\d{9,12}(?!\d)|"
                           r"(?<![\da-f])(?:[a-f0-9]{2}[:-]){5}[a-f0-9]{2}(?![\da-f])|(?<!\d)54\d{16}(?!\d)",
    "household mapping": r"(?:^|[^\w]|_)-?\d{1,2}fl(?:[_. -]|$)|\bnotify\.(?:email_|mobile_app_)\w+|"
                         r"\b(?:person|device_tracker)\.(?!example|synthetic|test_)[a-z]\w{3,}",
    "hardcoded origin": r"""(?i)["']origin["']\s*:\s*["']https?://(?!(?:localhost|127\.0\.0\.1|example\.(?:org|com|invalid))\b)[a-z0-9.-]+""",
    "location": r"(?:latitude|longitude|gps_(?:lat|lon))['\"]?\s*[:=]\s*['\"]?-?\d{1,3}\.\d{4,}",
    "private contact": r"(?<!\w)\+(?:32|371)(?:[ -]?\d){8,9}\b",
    "personal email": r"(?<![\w.+-])[\w.+-]{1,90}@(?:gmail|googlemail|hotmail|outlook|yahoo|icloud|protonmail|proton|live|me)\.(?:[a-z]{2,})\b",
    "private network": r"(?<![\d.])(?:192\.168|10\.\d{1,3}|172\.(?:1[6-9]|2\d|3[01]))(?:\.\d{1,3}){2}(?![\d.])",
    "local artifacts": r"version https://git-lfs\.github\.com/spec/v1",
}
RX = {name: re.compile(value, re.I | re.M) for name, value in RULES.items()}
ASSIGN = re.compile(
    r"""(?ix)(?:^|[^a-z0-9])(?:password|passwd|passphrase|api_?key|(?:access|refresh|auth)_?token|
        token|local_?key|(?:client_?)?secret|private_?key|secret_?key|webhook_?id)
        [\x22']?\s*[:=]\s*([\x22']?)([\w+/.@!#%~=-]{6,})\1(?=\s|[,;}\])]|$)""", re.M)
PUBLIC_EXAMPLE = re.compile(
    r"(?i)^(?:example(?:_|$)|synthetic(?:[_-]|$)|dummy$|placeholder$|test[_-]|your[_-]|change[_-]?me$|replace[_-]|"
    r"followed$|process\.env\.|os\.environ\.|self\.|this\.|hass\.|settings\.|config\.|options\.|data\.|"
    r"undefined$|boolean$|password$|secret$|string$|refresh_token$|access_token$|local_key$|"
    r"initial$|invalid$|redacted$|false$|true$)")
# A private denylist for local domains, names, account references and device aliases
# belongs outside the checkout. Never put its entries in diagnostics or fixtures.
def local_terms():
    path = os.environ.get("PRIVACY_TERMS_FILE")
    if not path:
        return ()
    f = Path(path).resolve()
    if f.is_relative_to(ROOT):
        raise ValueError("use an external terms file")
    return tuple(s.strip().casefold() for s in f.read_text(encoding="utf-8").splitlines() if s.strip())


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT, stderr=subprocess.DEVNULL)


def classify(text, terms=()):
    text = unicodedata.normalize("NFKC", text)
    found = {name for name, rx in RX.items() if rx.search(text)}
    if any(t in text.casefold() for t in terms):
        found.add("private term")
    for match in ASSIGN.finditer(text):
        quote, val = match.groups()
        if PUBLIC_EXAMPLE.match(val) or val in {"Passwort", "Wachtwoord", "ローカルキー",
                "at_xyz", "rt_xyz", "new_token", "new_key", "badkey", "hubkey", "subkey", "local_key_123", "secret_token"}:
            continue
        if quote or re.search(r"\d", val) or ("=" in match.group() and val.isascii() and val.isalpha() and val.islower()):
            found.add("credential assignment")
    return found


def path_rules(path):
    normalized = unicodedata.normalize("NFKC", path).replace("\\", "/").casefold()
    found = set()
    if any(part in {".private", "private-data", "production-data", "runtime-data", "client-secrets"} for part in normalized.split("/")):
        found.add("private directory")
    if DENY.search(normalized) and normalized.split("/")[-1] not in {".env.example", ".env.sample"}:
        found.add("private file type")
    if HUB and not re.fullmatch(
        r"(?:\.github/(?:workflows/[^/]+\.yml|issue_template/[\w-]+\.md|pull_request_template\.md)|"
        r"\.privacy/[\w.-]+|(?:readme|agents|privacy)\.md|\.gitignore|governance-version\.json|"
        r"(?:templates|scripts|tests/governance)/[\w-]+\.py|docs/ecosystem/(?:releases/)?[\w.-]+\.md|"
        r"coordination/claims\.json|contracts/[\w.-]+\.json|inventory/(?:ecosystem|repository-settings-plan)\.json)",
        normalized):
        found.add("outside governance scope")
    return found


def entries(ref=None):
    raw = git("ls-tree", "-r", "-z", ref) if ref else git("ls-files", "-s", "-z")
    for rec in raw.split(b"\0"):
        if not rec:
            continue
        meta, name = rec.split(b"\t", 1)
        mode, a, b = meta.decode().split()
        if not ref and b != "0":
            raise ValueError("unmerged index")
        yield name.decode(), mode, b if ref else a


def scan_tree(ref, seen, terms, issues):
    pending = []
    for path, mode, oid in entries(ref):
        if (path, mode, oid) in seen:
            continue
        seen.add((path, mode, oid))
        issues.update(classify(path, terms))
        if mode not in ("100644", "100755"):
            issues.update(["link or submodule"])
            continue
        if (path, oid) in ASSETS:
            continue
        issues.update(path_rules(path))
        pending.append(oid)
    if not pending:
        return
    with subprocess.Popen(["git", "cat-file", "--batch"], cwd=ROOT, stdin=subprocess.PIPE,
                          stdout=subprocess.PIPE, stderr=subprocess.DEVNULL) as reader:
        for oid in pending:
            reader.stdin.write(oid.encode() + b"\n")
            reader.stdin.flush()
            key, kind, size = reader.stdout.readline().split()
            if key.decode() != oid or kind != b"blob" or int(size) > 4000000:
                reader.kill()
                raise ValueError("invalid or oversized object")
            data = reader.stdout.read(int(size))
            if len(data) != int(size) or reader.stdout.read(1) != b"\n":
                raise ValueError("truncated object")
            try:
                if b"\0" in data:
                    issues.update(["opaque file"])
                else:
                    issues.update(classify(data.decode("utf-8-sig"), terms))
            except UnicodeDecodeError:
                issues.update(["opaque file"])
        reader.stdin.close()
        if reader.wait():
            raise ValueError("object reader failed")


def new_commits(head, base=None):
    zero = {"0" * 40, "0" * 64}
    if head in zero:
        return []
    if not re.fullmatch(r"[a-f0-9]{40,64}", head):
        raise ValueError("invalid revision")
    if base and base not in zero:
        if not re.fullmatch(r"[a-f0-9]{40,64}", base):
            raise ValueError("invalid base")
        return git("rev-list", head, "^" + base).decode().split()
    return git("rev-list", head, "--not", "--remotes=origin").decode().split()


def main(args):
    issues = collections.Counter()
    terms = local_terms()
    seen = set()
    if args == ["--text"]:
        issues.update(classify(sys.stdin.read(), terms))
    elif args == ["--staged"]:
        scan_tree(None, seen, terms, issues)
        for role in ("AUTHOR", "COMMITTER"):
            identity = git("var", "GIT_" + role + "_IDENT").decode()
            if not re.search(r"@(?:users\.noreply\.github\.com|example\.invalid)>", identity, re.I):
                issues.update(["use a GitHub no-reply address"])
    elif len(args) == 2 and args[0] == "--message":
        issues.update(classify(Path(args[1]).read_text(encoding="utf-8"), terms))
    else:
        tips = []
        if args == ["--push"]:
            for line in sys.stdin:
                _, head, remote, base = line.split()
                issues.update(classify(remote, terms))
                if head.strip("0"):
                    tips.append((head, base))
        elif args == ["--ci"]:
            tips.append((git("rev-parse", "HEAD").decode().strip(), os.environ.get("PRIVACY_BASE")))
        elif args == ["--head"]:
            tips.append((git("rev-parse", "HEAD").decode().strip(), None))
        else:
            raise ValueError("expected --staged, --head, --message FILE, --push or --ci")
        visited = set()
        for head, base in tips:
            if args == ["--ci"] and (not base or not base.strip("0")):
                # A freshly published branch is already in origin's remote refs.
                # Compare it to the default branch, not to itself.
                default = os.environ.get("PRIVACY_DEFAULT")
                if default:
                    tip = git("rev-parse", "--verify", "refs/remotes/origin/" + default).decode().strip()
                    if head != tip:
                        base = tip
            revisions = [] if args == ["--head"] else new_commits(head, base)
            for rev in [head, *revisions]:
                if rev in visited:
                    continue
                visited.add(rev)
                issues.update(classify(git("show", "-s", "--format=%ae%n%ce%n%B", rev).decode(), terms))
                scan_tree(rev, seen, terms, issues)
    if issues:
        print("Confidentiality check blocked changes. Review locally. No matches or paths are logged.")
        for reason, count in sorted(issues.items()):
            print(f"{reason} ({count})")
        return 1
    print("Confidentiality check passed.")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except Exception:
        print("Confidentiality check incomplete. Check Git objects, file size, encoding and configuration.")
        sys.exit(2)
