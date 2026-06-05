#!/usr/bin/env python3
"""Initialize git repo and push truefalse to a new public GitHub repository."""

from __future__ import annotations

import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPO_NAME = os.environ.get("GITHUB_REPO_NAME", "truefalse")


def load_token() -> str:
    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    if token:
        return token.strip()

    env_file = ROOT / ".github_token"
    if env_file.exists():
        return env_file.read_text(encoding="utf-8").strip()

    print(
        "GitHub 토큰이 필요합니다.\n"
        "1) https://github.com/settings/tokens 에서 repo 권한 토큰 생성\n"
        "2) 아래 중 하나로 설정 후 다시 실행:\n"
        "   set GITHUB_TOKEN=ghp_...\n"
        "   또는 truefalse/.github_token 파일에 토큰 저장",
        file=sys.stderr,
    )
    sys.exit(1)


def github_request(token: str, method: str, path: str, body: dict | None = None):
    data = None
    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json",
        "User-Agent": "truefalse-publish-script",
    }
    if body is not None:
        data = json.dumps(body).encode("utf-8")
        headers["Content-Type"] = "application/json"

    request = urllib.request.Request(
        f"https://api.github.com{path}",
        data=data,
        headers=headers,
        method=method,
    )
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            raw = response.read().decode("utf-8")
            return json.loads(raw) if raw else {}
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"GitHub API {method} {path} failed ({exc.code}): {detail}") from exc


def ensure_repo(token: str) -> tuple[str, str]:
    user = github_request(token, "GET", "/user")
    login = user["login"]

    try:
        repo = github_request(token, "GET", f"/repos/{login}/{REPO_NAME}")
    except RuntimeError as exc:
        if "404" not in str(exc):
            raise
        repo = github_request(
            token,
            "POST",
            "/user/repos",
            {
                "name": REPO_NAME,
                "description": "국세청 사업자등록 진위·상태 확인 웹앱",
                "private": False,
                "auto_init": False,
            },
        )

    clone_url = repo["clone_url"]
    html_url = repo["html_url"]
    return login, clone_url.replace("https://", f"https://{token}@"), html_url


def collect_files() -> list[tuple[str, bytes]]:
    ignore = {".env", ".github_token", ".git"}
    ignore_dirs = {".git", "__pycache__", ".venv", "venv", "tools"}

    files: list[tuple[str, bytes]] = []
    for path in ROOT.rglob("*"):
        if not path.is_file():
            continue
        rel = path.relative_to(ROOT).as_posix()
        parts = rel.split("/")
        if parts[0] in ignore_dirs or any(part in ignore_dirs for part in parts):
            continue
        if path.name in ignore or path.suffix == ".pyc":
            continue
        files.append((rel, path.read_bytes()))
    files.sort(key=lambda item: item[0])
    return files


def push_with_dulwich(token_url: str, files: list[tuple[str, bytes]]):
    from dulwich import porcelain
    from dulwich.repo import Repo

    git_dir = ROOT / ".git"
    if git_dir.exists():
        repo = Repo(str(git_dir))
    else:
        repo = Repo.init(str(ROOT), default_branch=b"main")

    porcelain.add(str(ROOT), paths=[rel for rel, _ in files])
    porcelain.commit(
        str(ROOT),
        message="Initial commit: business registration verification web app",
        author=b"truefalse <truefalse@local>",
        committer=b"truefalse <truefalse@local>",
    )
    porcelain.push(str(ROOT), token_url, refspecs=[b"refs/heads/main:refs/heads/main"])


def main():
    os.chdir(ROOT)
    token = load_token()
    login, push_url, html_url = ensure_repo(token)
    files = collect_files()
    if not files:
        raise RuntimeError("커밋할 파일이 없습니다.")

    push_with_dulwich(push_url, files)
    print(f"GitHub 저장소: {html_url}")
    print("Render 배포: https://dashboard.render.com → New → Blueprint → 저장소 연결")
    print("환경변수 ODCLOUD_SERVICE_KEY 설정 후 공개 URL에서 앱 사용 가능")


if __name__ == "__main__":
    main()
