"""Fail-closed release qualification. Canonical copy: private ecosystem hub.

Standard library only. Does not create/move/delete tags or releases.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
from pathlib import Path
from shutil import which
from urllib.error import HTTPError
from urllib.parse import quote
from urllib.request import Request, urlopen

GIT = which("git")


class Rejected(ValueError):
    """The source is not qualified for publication."""


def version_tuple(value):
    value = value.removeprefix("v")
    if not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", value):
        raise Rejected("A stable three-part numeric version is required")
    return tuple(int(part) for part in value.split("."))


def validate_event(event_name, event, repository, branch, sha, policy):
    if not re.fullmatch(r"[0-9a-f]{40}", sha):
        raise Rejected("Expected a full immutable commit SHA")
    if event_name == "workflow_run" and policy["trigger"] == "workflow_run":
        run = event.get("workflow_run", {})
        expected = {
            "conclusion": "success",
            "event": "push",
            "head_branch": branch,
            "head_sha": sha,
            "path": policy["validation_workflow"],
        }
        if any(run.get(key) != value for key, value in expected.items()):
            raise Rejected(
                "Only successful exact default-branch push validation qualifies"
            )
        if run.get("head_repository", {}).get("full_name") != repository:
            raise Rejected("Fork validation cannot publish")
    elif event_name == "push" and policy["trigger"] == "release_branch":
        if event.get("repository", {}).get("full_name") != repository:
            raise Rejected("Unexpected source repository")
        if event.get("deleted") or event.get("after") != sha:
            raise Rejected("Release branch does not identify this commit")
        if not re.fullmatch(
            r"refs/heads/release/v[0-9]+\.[0-9]+\.[0-9]+", event.get("ref", "")
        ):
            raise Rejected("Only the established numbered release branch can publish")
    else:
        raise Rejected("PR, manual dispatch and unsupported triggers cannot publish")


def decision(
    version,
    sha,
    current_sha,
    existing_release,
    existing_tag,
    same_content,
    latest_versions,
):
    requested = version_tuple(version)
    if sha != current_sha:
        raise Rejected("Default branch advanced; qualify the current reconciled source")
    if existing_release is not None:
        if existing_release.get("draft") or existing_release.get("prerelease"):
            raise Rejected("Existing release is not a published stable release")
        if not existing_tag or not same_content:
            raise Rejected(
                "Published version reused with different installable content or missing tag"
            )
        return False
    if existing_tag is not None:
        raise Rejected("Tag already exists without a stable release; never retarget it")
    if any(version_tuple(other) >= requested for other in latest_versions):
        raise Rejected("New release must advance the published numeric version")
    return True


class GitHub:
    def __init__(self, repository, token):
        if not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", repository):
            raise Rejected("Invalid repository")
        self.base = "https://api.github.com/repos/" + repository + "/"
        self.token = token

    def get(self, path, *, missing=False):
        # Fixed HTTPS API origin plus a validated repository; callers supply API paths.
        request = Request(  # noqa: S310
            self.base + path,
            headers={
                "Authorization": "Bearer " + self.token,
                "Accept": "application/vnd.github+json",
                "User-Agent": "ha-release-guard",
                "X-GitHub-Api-Version": "2022-11-28",
            },
        )
        try:
            with urlopen(request, timeout=30) as response:  # noqa: S310
                return json.load(response)
        except HTTPError as exc:
            if missing and exc.code == 404:
                return None
            raise Rejected(
                f"GitHub qualification read failed (HTTP {exc.code})"
            ) from exc

    def tag_commit(self, tag):
        ref = self.get("git/ref/tags/" + quote(tag, safe=""), missing=True)
        if ref is None:
            return None
        obj = ref["object"]
        for _ in range(8):
            if obj["type"] == "commit":
                return obj["sha"]
            if obj["type"] != "tag":
                break
            obj = self.get("git/tags/" + obj["sha"])["object"]
        raise Rejected("Cannot resolve release tag to a commit")


def fingerprint(sha, paths):
    if GIT is None:
        raise Rejected("Git executable is required")
    if not re.fullmatch(r"[0-9a-f]{40}", sha):
        raise Rejected("Unsafe comparison ref")
    result = []
    for path in paths:
        if path.startswith(("/", "-")) or ".." in path.split("/"):
            raise Rejected("Unsafe installable path")
        result.append(
            subprocess.check_output(  # noqa: S603 - fixed executable, validated refs/paths, no shell
                [GIT, "rev-parse", "--verify", sha + ":" + path],
                text=True,
            ).strip()
        )
    return result


def main():
    if GIT is None:
        raise Rejected("Git executable is required")
    policy = json.loads(Path(".github/release-policy.json").read_text())
    repository = os.environ["GITHUB_REPOSITORY"]
    sha = os.environ.get("VALIDATED_SHA", os.environ["GITHUB_SHA"])
    event = json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_text())
    validate_event(
        os.environ["GITHUB_EVENT_NAME"],
        event,
        repository,
        policy["default_branch"],
        sha,
        policy,
    )
    api = GitHub(repository, os.environ["GH_TOKEN"])
    current = api.get("git/ref/heads/" + quote(policy["default_branch"], safe=""))[
        "object"
    ]["sha"]
    if subprocess.check_output([GIT, "rev-parse", "HEAD"], text=True).strip() != sha:  # noqa: S603
        raise Rejected("Checkout differs from validated source")
    domain = policy["domain"]
    if not re.fullmatch(r"[a-z][a-z0-9_]*", domain):
        raise Rejected("Invalid integration domain")
    manifest = json.loads(Path(f"custom_components/{domain}/manifest.json").read_text())
    if manifest["domain"] != domain:
        raise Rejected("Manifest domain mismatch")
    version = manifest["version"].removeprefix("v")
    version_tuple(version)
    tag = "v" + version
    if (
        policy["trigger"] == "release_branch"
        and event["ref"] != "refs/heads/release/" + tag
    ):
        raise Rejected("Release branch and manifest version differ")
    released = api.get("releases/tags/" + quote(tag, safe=""), missing=True)
    tagged = api.tag_commit(tag)
    identical = False
    if tagged:
        if not re.fullmatch(r"[0-9a-f]{40}", tagged):
            raise Rejected("Release tag does not resolve to a full commit SHA")
        subprocess.run(  # noqa: S603 - fixed executable and validated immutable SHA, no shell
            [GIT, "fetch", "--no-tags", "--depth=1", "origin", tagged],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        paths = [f"custom_components/{domain}", "hacs.json"]
        identical = fingerprint(tagged, paths) == fingerprint(sha, paths)
    versions = []
    if released is None:
        for page in range(1, 101):
            rows = api.get(f"releases?per_page=100&page={page}")
            for row in rows:
                if not row["draft"] and not row["prerelease"]:
                    # Ignore unrelated upstream prerelease/non-numeric tags.
                    try:
                        version_tuple(row["tag_name"])
                    except Rejected:
                        continue
                    versions.append(row["tag_name"])
            if len(rows) < 100:
                break
        else:
            raise Rejected("Release inventory exceeds bounded pagination")
    publish = decision(version, sha, current, released, tagged, identical, versions)
    notes = policy["notes"].format(version=version)
    if publish and not Path(notes).is_file():
        raise Rejected("Matching release notes are required")
    # Recheck after network/metadata work, immediately before publication.
    final_sha = api.get("git/ref/heads/" + quote(policy["default_branch"], safe=""))[
        "object"
    ]["sha"]
    if final_sha != sha:
        raise Rejected("Default branch moved during qualification")
    output = f"publish={str(publish).lower()}\ntag={tag}\nnotes={notes}\nsha={sha}\n"
    with Path(os.environ["GITHUB_OUTPUT"]).open("a") as stream:
        stream.write(output)
    print(f"Qualified {tag} at {sha}; publish={publish}")


if __name__ == "__main__":
    main()
