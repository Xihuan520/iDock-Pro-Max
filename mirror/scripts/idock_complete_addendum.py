#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Append-only iDock-Pro-Max completeness addendum.

Fills the parts that a source-tree scanner cannot see:
- issue/PR comment and timeline media attachments;
- PR .patch/.diff files and human-readable Markdown threads;
- Actions artifacts;
- commit comments;
- recursive submodule working trees with entity .git metadata.

Every run uses a unique directory and archive name. Existing files are never
deleted or overwritten except GitHub Release asset names with the same exact
generated name, which is avoided by the timestamped archive name.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import tarfile
import time
import urllib.parse
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

URL_RE = re.compile(r"https?://[^\s\"'<>\\\)\]]+")
DIRECT_EXT = {
    ".png", ".jpg", ".jpeg", ".gif", ".webp", ".avif", ".bmp", ".ico", ".svg",
    ".mp4", ".mov", ".webm", ".m4v", ".mkv", ".avi",
    ".mp3", ".wav", ".flac", ".ogg", ".m4a",
    ".pdf", ".doc", ".docx", ".xls", ".xlsx", ".ppt", ".pptx", ".txt", ".csv",
    ".zip", ".tar", ".gz", ".tgz", ".bz2", ".xz", ".7z", ".rar", ".exe", ".msi",
    ".apk", ".ipa", ".deb", ".rpm", ".dmg", ".pkg", ".bin", ".dat", ".db",
    ".sqlite", ".sqlite3", ".json", ".yaml", ".yml", ".toml", ".proto",
}
MEDIA_HOSTS = {
    "user-images.githubusercontent.com", "private-user-images.githubusercontent.com",
    "objects.githubusercontent.com", "camo.githubusercontent.com",
    "raw.githubusercontent.com", "githubusercontent.com",
}
MEDIA_TYPES = {
    "image/", "video/", "audio/", "application/zip", "application/x-zip-compressed",
    "application/pdf", "application/vnd.openxmlformats-officedocument",
    "application/vnd.ms-excel", "application/vnd.ms-powerpoint",
    "application/vnd.oasis.opendocument", "application/x-tar",
    "application/gzip", "application/x-7z-compressed", "application/x-rar-compressed",
}


def now_stamp() -> str:
    return datetime.now().strftime("%Y%m%d-%H%M%S")


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def run(cmd: list[str], cwd: Path | None = None, check: bool = True,
        timeout: int = 3600) -> subprocess.CompletedProcess:
    p = subprocess.run([str(x) for x in cmd], cwd=str(cwd) if cwd else None,
                       text=True, capture_output=True, timeout=timeout)
    if check and p.returncode != 0:
        raise RuntimeError(
            f"command failed {p.returncode}: {' '.join(map(str, cmd))}\n"
            f"stdout={p.stdout[-1600:]}\nstderr={p.stderr[-2200:]}"
        )
    return p


def gh_json(path: str, check: bool = True) -> Any:
    p = run(["gh", "api", path], check=False, timeout=300)
    if check and p.returncode != 0:
        raise RuntimeError(f"gh api {path} failed: {p.stderr[-1200:]}")
    if not p.stdout.strip():
        return None
    return json.loads(p.stdout)


def gh_paged(path: str, max_pages: int = 300) -> list[Any]:
    out: list[Any] = []
    sep = "&" if "?" in path else "?"
    for page in range(1, max_pages + 1):
        data = gh_json(f"{path}{sep}per_page=100&page={page}")
        if not isinstance(data, list):
            raise RuntimeError(f"expected list for {path} page {page}")
        if not data:
            break
        out.extend(data)
        if len(data) < 100:
            break
    return out


def save_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, path)


def safe_name(value: str, max_len: int = 150) -> str:
    value = re.sub(r"[^A-Za-z0-9._\-()\u4e00-\u9fff]+", "_", value or "file")
    return value[:max_len].strip("._") or "file"


def get_token() -> str | None:
    if os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN"):
        return os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN")
    p = subprocess.run(["gh", "config", "get", "oauth_token"],
                       text=True, capture_output=True)
    if p.returncode == 0 and p.stdout.strip():
        return p.stdout.strip()
    cfg = Path.home() / ".config" / "gh" / "hosts.yml"
    if cfg.exists():
        text = cfg.read_text(encoding="utf-8", errors="ignore")
        m = re.search(r"oauth_token:\s*([A-Za-z0-9_]+)", text)
        if m:
            return m.group(1)
    return None


def extract_urls(value: Any) -> set[str]:
    urls: set[str] = set()
    if isinstance(value, str):
        for u in URL_RE.findall(value):
            urls.add(u.rstrip(".,;:!?*"))
    elif isinstance(value, dict):
        for v in value.values():
            urls.update(extract_urls(v))
    elif isinstance(value, list):
        for v in value:
            urls.update(extract_urls(v))
    return urls


def is_attachment(url: str, content_type: str = "") -> bool:
    parsed = urllib.parse.urlparse(url)
    host = parsed.netloc.lower()
    path = urllib.parse.unquote(parsed.path).lower()
    ctype = (content_type or "").split(";", 1)[0].strip().lower()
    if host in MEDIA_HOSTS or "user-attachments/assets/" in path:
        return True
    if "/attachments/" in path and not path.endswith(("/issues/", "/pull/")):
        return True
    if any(path.endswith(ext) for ext in DIRECT_EXT):
        return True
    if ctype.startswith(("image/", "video/", "audio/")):
        return True
    if any(ctype.startswith(x) for x in MEDIA_TYPES):
        return True
    return False


def filename_from_headers(url: str, headers: str, content_type: str) -> str:
    name = None
    m = re.search(r"(?im)^content-disposition:\s*([^\r\n]+)", headers)
    if m:
        cd = m.group(1)
        fm = re.search(r"filename\*\s*=\s*(?:UTF-8'')?([^;]+)", cd, re.I)
        if fm:
            name = urllib.parse.unquote(fm.group(1).strip().strip('"'))
        else:
            fm = re.search(r'filename\s*=\s*"([^"]+)"', cd, re.I)
            if fm:
                name = fm.group(1)
    if not name:
        path = urllib.parse.urlparse(url).path
        name = Path(urllib.parse.unquote(path)).name
    if not name or name in {".", ".."}:
        name = "attachment"
    if "." not in Path(name).name:
        ext = {
            "image/png": ".png", "image/jpeg": ".jpg", "image/gif": ".gif",
            "image/webp": ".webp", "video/mp4": ".mp4", "audio/mpeg": ".mp3",
            "application/pdf": ".pdf", "application/zip": ".zip",
        }.get(content_type.split(";", 1)[0].strip().lower(), ".bin")
        name += ext
    return safe_name(name)


def download(url: str, dst_dir: Path, token: str | None,
             index: int, source: str) -> dict[str, Any]:
    dst_dir.mkdir(parents=True, exist_ok=True)
    url_hash = hashlib.sha1(url.encode()).hexdigest()[:16]
    final = dst_dir / f"{index:04d}-{url_hash}.bin"
    part = final.with_suffix(final.suffix + ".part")
    headers_path = final.with_suffix(".headers")
    cmd = [
        "curl", "-L", "--retry", "4", "--retry-delay", "2",
        "--connect-timeout", "20", "--max-time", "900", "--silent", "--show-error",
        "-A", "github-idock-addendum/1.0", "-D", str(headers_path),
        "-o", str(part), "-w", "%{http_code}", url,
    ]
    if token and ("github.com" in url or "githubusercontent.com" in url):
        cmd[1:1] = ["-H", f"Authorization: Bearer {token}"]
    p = subprocess.run(cmd, text=True, capture_output=True, timeout=960)
    code = (p.stdout or "").strip().splitlines()[-1] if p.stdout.strip() else "000"
    headers = headers_path.read_text(errors="ignore") if headers_path.exists() else ""
    ctype = ""
    hm = re.search(r"(?im)^content-type:\s*([^\r\n]+)", headers)
    if hm:
        ctype = hm.group(1).strip()
    result: dict[str, Any] = {
        "url": url, "sources": [source], "http_status": code,
        "content_type": ctype, "ok": False,
    }
    if p.returncode != 0 or not part.exists() or part.stat().st_size == 0 or code.startswith("4") or code.startswith("5"):
        failed_dir = dst_dir / "failed"
        failed_dir.mkdir(exist_ok=True)
        if part.exists():
            failed = failed_dir / f"{url_hash}-{int(time.time())}.part"
            shutil.move(str(part), str(failed))
            result["partial_path"] = str(failed)
        if headers_path.exists():
            hfail = failed_dir / f"{url_hash}-{int(time.time())}.headers"
            shutil.move(str(headers_path), str(hfail))
        result["error"] = (p.stderr or f"curl exit {p.returncode}").strip()[:800]
        return result

    name = filename_from_headers(url, headers, ctype)
    final = dst_dir / f"{index:04d}-{url_hash}-{safe_name(name)}"
    if final.exists():
        final = dst_dir / f"{index:04d}-{url_hash}-{int(time.time())}-{safe_name(name)}"
    part.rename(final)
    if headers_path.exists():
        headers_path.unlink(missing_ok=True)
    result.update({
        "ok": True, "local_path": str(final), "name": final.name,
        "size": final.stat().st_size, "sha256": sha256(final),
    })
    return result


class Addendum:
    def __init__(self, run_dir: Path, up: str, target: str, stamp: str):
        self.run_dir = run_dir
        self.up = up
        self.target = target
        self.stamp = stamp
        self.work = run_dir / "work"
        self.meta = self.work / "mirror"
        self.github = self.meta / "github"
        self.thread_dir = self.meta / "threads"
        self.render_dir = self.meta / "rendered"
        self.patch_dir = self.meta / "patches"
        self.artifact_dir = self.meta / "actions-artifacts"
        self.add_dir = self.meta / f"addendum-{stamp}"
        self.attach_dir = self.add_dir / "attachments"
        self.report_dir = run_dir / "report"
        self.archive_dir = run_dir / "archive"
        for d in (self.render_dir, self.patch_dir, self.artifact_dir,
                  self.add_dir, self.attach_dir, self.report_dir, self.archive_dir):
            d.mkdir(parents=True, exist_ok=True)
        self.token = get_token()
        self.manifest: list[dict[str, Any]] = []
        self.failures: list[dict[str, Any]] = []
        self.stats: dict[str, Any] = {}

    def save(self, name: str, obj: Any) -> Path:
        p = self.add_dir / name
        save_json(p, obj)
        return p

    def thread_files(self) -> list[tuple[int, str, Path]]:
        out = []
        for kind, dirname in (("issue", "issues"), ("pr", "pulls")):
            d = self.meta / dirname
            if not d.exists():
                continue
            for p in sorted(d.glob("*.json")):
                m = re.match(r"(\d+)", p.name)
                if m:
                    out.append((int(m.group(1)), kind, p))
        return out

    def collect_attachments(self) -> None:
        log("scanning issue/PR bodies, comments, reviews and timelines")
        urls: dict[str, set[str]] = {}
        thread_data: list[dict[str, Any]] = []
        for number, kind, path in self.thread_files():
            data = json.loads(path.read_text(encoding="utf-8", errors="replace"))
            thread_data.append(data)
            label = f"{kind}-{number}"
            for u in extract_urls(data):
                urls.setdefault(u, set()).add(label)

        # Also scan rendered Markdown later? JSON already contains all text.
        candidates = []
        for url, sources in sorted(urls.items()):
            # GitHub release assets were handled by the main archiver.
            if "/releases/download/" in urllib.parse.urlparse(url).path:
                continue
            ctype = ""
            # We cannot know type without a request; obvious extensions and
            # GitHub attachment hosts are enough. Others are probed by GET.
            if is_attachment(url):
                candidates.append((url, sorted(sources)))
        self.stats["thread_urls"] = len(urls)
        self.stats["attachment_candidates"] = len(candidates)

        def one(item: tuple[str, list[str]], idx: int) -> dict[str, Any]:
            url, sources = item
            rec = download(url, self.attach_dir, self.token, idx, ",".join(sources))
            rec["sources"] = sources
            if not rec["ok"]:
                self.failures.append({"where": f"attachment:{url[:220]}",
                                      "error": rec.get("error") or rec.get("http_status")})
            return rec

        with ThreadPoolExecutor(max_workers=4) as pool:
            futs = [pool.submit(one, item, i) for i, item in enumerate(candidates, 1)]
            for fut in as_completed(futs):
                rec = fut.result()
                self.manifest.append(rec)

        save_json(self.add_dir / "attachment-manifest.json", self.manifest)
        save_json(self.add_dir / "url-sources.json",
                  [{"url": u, "sources": sorted(s)} for u, s in sorted(urls.items())])
        self.stats["attachments_ok"] = sum(x["ok"] for x in self.manifest)
        self.stats["attachments_failed"] = sum(not x["ok"] for x in self.manifest)

    def render_threads(self) -> None:
        log("rendering issue/PR Markdown and saving patch files")
        index: list[dict[str, Any]] = []
        for number, kind, path in self.thread_files():
            data = json.loads(path.read_text(encoding="utf-8", errors="replace"))
            issue = data.get("issue") or {}
            title = issue.get("title") or f"#{number}"
            lines = [
                f"# {kind.upper()} #{number}: {title}", "",
                f"- 状态：{issue.get('state')}",
                f"- 作者：{(issue.get('user') or {}).get('login')}",
                f"- 创建：{issue.get('created_at')}",
                f"- 更新：{issue.get('updated_at')}",
                f"- 上游：{issue.get('html_url')}", "",
                "## 正文", "", issue.get("body") or "", "",
            ]
            for c in data.get("comments") or []:
                lines += [
                    f"## 评论 by {(c.get('user') or {}).get('login')} "
                    f"at {c.get('created_at')}", "", c.get("body") or "", ""
                ]
            if kind == "pr":
                for r in data.get("reviews") or []:
                    lines += [
                        f"## Review by {(r.get('user') or {}).get('login')} "
                        f"at {r.get('submitted_at')} ({r.get('state')})",
                        "", r.get("body") or "", ""
                    ]
                for c in data.get("review_comments") or []:
                    lines += [
                        f"## Review comment by {(c.get('user') or {}).get('login')} "
                        f"at {c.get('created_at')} on {c.get('path')}:{c.get('line')}",
                        "", c.get("body") or "", ""
                    ]
            out = self.render_dir / f"{kind}-{number:04d}.md"
            out.write_text("\n".join(lines), encoding="utf-8")
            index.append({"number": number, "kind": kind, "title": title,
                          "state": issue.get("state"), "markdown": out.name})

            if kind == "pr":
                for suffix, ext in ((".patch", "patch"), (".diff", "diff")):
                    dst = self.patch_dir / f"{number:04d}{suffix}"
                    url = f"https://github.com/{self.up}/pull/{number}{suffix}"
                    try:
                        p = subprocess.run(
                            ["curl", "-fL", "--retry", "3", "--connect-timeout", "20",
                             "--max-time", "300", "-A", "idock-addendum/1.0",
                             "-H", f"Authorization: Bearer {self.token}" if self.token else "X-No-Auth: 1",
                             "-o", str(dst), url],
                            text=True, capture_output=True, timeout=360,
                        )
                        if p.returncode != 0:
                            raise RuntimeError(p.stderr[-500:])
                    except Exception as e:
                        err = self.patch_dir / f"{number:04d}{suffix}.error.txt"
                        err.write_text(str(e), encoding="utf-8")
                        self.failures.append({"where": f"pr-{number}-{ext}", "error": str(e)[:500]})
        save_json(self.add_dir / "rendered-index.json", index)
        self.stats["rendered_threads"] = len(index)

    def actions_artifacts(self) -> None:
        log("collecting Actions artifacts")
        runs_path = self.github / "actions-runs.json"
        runs: list[dict[str, Any]] = []
        if runs_path.exists():
            data = json.loads(runs_path.read_text(encoding="utf-8"))
            runs = data.get("workflow_runs", []) if isinstance(data, dict) else data
        artifact_index = []
        for run_info in runs:
            rid = run_info.get("id")
            if not rid:
                continue
            try:
                artifacts = gh_paged(f"repos/{self.up}/actions/runs/{rid}/artifacts")
            except Exception as e:
                self.failures.append({"where": f"actions-artifacts-index-{rid}",
                                      "error": str(e)[:500]})
                continue
            for art in artifacts:
                aid = art.get("id")
                name = safe_name(art.get("name") or f"artifact-{aid}")
                dst = self.artifact_dir / str(rid) / f"{aid}-{name}.zip"
                dst.parent.mkdir(parents=True, exist_ok=True)
                rec = {**{k: art.get(k) for k in ("id", "name", "size_in_bytes",
                                                  "archive_download_url", "expired")},
                       "run_id": rid, "local_path": str(dst), "ok": False}
                try:
                    if art.get("expired"):
                        raise RuntimeError("artifact expired by GitHub")
                    if dst.exists() and dst.stat().st_size > 0:
                        rec.update(ok=True, size=dst.stat().st_size, sha256=sha256(dst))
                    else:
                        url = f"https://api.github.com/repos/{self.up}/actions/artifacts/{aid}/zip"
                        cmd = ["curl", "-fL", "--retry", "3", "--connect-timeout", "20",
                               "--max-time", "1800", "-o", str(dst), url]
                        if self.token:
                            cmd[1:1] = ["-H", f"Authorization: Bearer {self.token}",
                                        "-H", "Accept: application/vnd.github+json"]
                        p = subprocess.run(cmd, text=True, capture_output=True, timeout=1900)
                        if p.returncode != 0:
                            raise RuntimeError(p.stderr[-500:])
                        rec.update(ok=True, size=dst.stat().st_size, sha256=sha256(dst))
                except Exception as e:
                    rec["error"] = str(e)[:600]
                    self.failures.append({"where": f"actions-artifact-{aid}", "error": str(e)[:500]})
                artifact_index.append(rec)
        save_json(self.add_dir / "actions-artifacts-manifest.json", artifact_index)
        self.stats["actions_runs"] = len(runs)
        self.stats["actions_artifacts"] = len(artifact_index)
        self.stats["actions_artifacts_ok"] = sum(x.get("ok") for x in artifact_index)

    def commit_comments(self) -> None:
        try:
            data = gh_paged(f"repos/{self.up}/comments")
            save_json(self.meta / "commit-comments.json", data)
            self.stats["commit_comments"] = len(data)
        except Exception as e:
            self.failures.append({"where": "commit-comments", "error": str(e)[:500]})

    def submodules(self) -> None:
        log("checking recursive submodules and offline entity .git metadata")
        status_path = self.meta / "submodule-status.json"
        if not (self.work / ".gitmodules").exists():
            save_json(status_path, {"has_submodules": False, "submodules": []})
            self.stats["submodules"] = 0
            return
        try:
            run(["git", "submodule", "sync", "--recursive"], cwd=self.work)
            run(["git", "submodule", "update", "--init", "--recursive"],
                cwd=self.work, timeout=3600)
            p = run(["git", "submodule", "status", "--recursive"], cwd=self.work)
            lines = p.stdout.splitlines()
            subs = []
            for line in lines:
                m = re.match(r"^.\s*[0-9a-f-]+\s+(\S+)", line)
                if m:
                    subs.append(m.group(1))
            save_json(status_path, {"has_submodules": True, "submodules": subs,
                                    "raw_status": lines})
            self.stats["submodules"] = len(subs)

            offline = self.run_dir / "offline-submodules"
            if offline.exists():
                # Unique recovery copy; never delete an existing offline tree.
                offline = self.run_dir / f"offline-submodules-{self.stamp}"
            shutil.copytree(self.work, offline, symlinks=True)
            for rel in subs:
                sub = offline / rel
                git_file = sub / ".git"
                if git_file.is_file():
                    text = git_file.read_text(encoding="utf-8", errors="ignore")
                    m = re.search(r"gitdir:\s*(.+)", text)
                    if not m:
                        raise RuntimeError(f"cannot parse gitdir for {rel}")
                    src_git = (sub / m.group(1).strip()).resolve()
                    if not src_git.is_dir():
                        raise RuntimeError(f"missing submodule git dir {src_git}")
                    git_file.unlink()
                    shutil.copytree(src_git, git_file)
                elif not git_file.is_dir():
                    raise RuntimeError(f"submodule git metadata missing: {git_file}")
                run(["git", "config", "-f", str(git_file / "config"),
                     "core.worktree", ".."], timeout=120)
                head = run(["git", "-C", str(sub), "rev-parse", "HEAD"]).stdout.strip()
                if not re.fullmatch(r"[0-9a-f]{40}", head):
                    raise RuntimeError(f"invalid HEAD for {rel}: {head}")
            archive = self.archive_dir / f"iDock-Pro-Max-offline-submodules-{self.stamp}.tar.gz"
            with tarfile.open(archive, "w:gz") as tf:
                tf.add(offline, arcname=f"iDock-Pro-Max-offline-submodules-{self.stamp}")
            self.stats["offline_submodule_archive"] = str(archive)
        except Exception as e:
            self.failures.append({"where": "recursive-submodules", "error": str(e)[:900]})
            save_json(status_path, {"has_submodules": True, "error": str(e)})

    def report(self, release_tag: str | None) -> tuple[Path, Path]:
        self.stats["generated_at"] = datetime.now(timezone.utc).isoformat()
        self.stats["release_tag"] = release_tag
        self.stats["failures"] = len(self.failures)
        save_json(self.add_dir / "stats.json", self.stats)
        save_json(self.add_dir / "failures.json", self.failures)

        md = [
            f"# iDock-Pro-Max 补充完整性报告 {self.stamp}", "",
            f"- 上游：https://github.com/{self.up}",
            f"- 目标：https://github.com/{self.target}",
            f"- Release：{release_tag or '未取得'}", "",
            "## 统计", "",
        ]
        for k, v in sorted(self.stats.items()):
            md.append(f"- `{k}`: {v}")
        md += ["", "## 附件", "",
               f"- 扫描 Issue/PR 文本 URL：{self.stats.get('thread_urls', 0)}",
               f"- 识别候选附件：{self.stats.get('attachment_candidates', 0)}",
               f"- 成功：{self.stats.get('attachments_ok', 0)}；"
               f"失败：{self.stats.get('attachments_failed', 0)}", "",
               "## 补丁、讨论与 Actions", "",
               f"- 渲染线程：{self.stats.get('rendered_threads', 0)}",
               f"- Actions 运行：{self.stats.get('actions_runs', 0)}；"
               f"产物：{self.stats.get('actions_artifacts', 0)}；"
               f"成功下载：{self.stats.get('actions_artifacts_ok', 0)}",
               f"- 提交评论：{self.stats.get('commit_comments', 0)}",
               f"- 子模块：{self.stats.get('submodules', 0)}", "",
               "## 失败与边界", ""]
        if self.failures:
            for f in self.failures[:300]:
                md.append(f"- `{f['where']}`: {f['error']}")
        else:
            md.append("无补充抓取失败项。")
        report_path = self.report_dir / f"ADDENDUM-REPORT-{self.stamp}.md"
        report_path.write_text("\n".join(md) + "\n", encoding="utf-8")
        save_json(self.report_dir / f"ADDENDUM-REPORT-{self.stamp}.json",
                  {"stats": self.stats, "failures": self.failures,
                   "manifest": self.manifest})
        return report_path, self.report_dir / f"ADDENDUM-REPORT-{self.stamp}.json"

    def archive_extra(self) -> Path:
        top = f"iDock-Pro-Max-addendum-{self.stamp}"
        archive = self.archive_dir / f"{top}.tar.gz"
        paths = [
            (self.render_dir, "rendered"),
            (self.patch_dir, "patches"),
            (self.artifact_dir, "actions-artifacts"),
            (self.add_dir, f"addendum-{self.stamp}"),
        ]
        for extra in ("commit-comments.json", "submodule-status.json"):
            p = self.meta / extra
            if p.exists():
                paths.append((p, extra))
        with tarfile.open(archive, "w:gz") as tf:
            for src, arc in paths:
                if not src.exists():
                    continue
                if src.is_file():
                    tf.add(src, arcname=f"{top}/{arc}")
                else:
                    tf.add(src, arcname=f"{top}/{arc}")
        sums = {}
        for f in sorted(self.archive_dir.glob(f"*{self.stamp}.tar.gz")):
            sums[f.name] = sha256(f)
        # Include the report in checksums only after it is copied into archive.
        report_md = self.report_dir / f"ADDENDUM-REPORT-{self.stamp}.md"
        report_json = self.report_dir / f"ADDENDUM-REPORT-{self.stamp}.json"
        for f in (report_md, report_json):
            if f.exists():
                shutil.copy2(f, self.archive_dir / f.name)
                sums[f.name] = sha256(f)
        check = self.archive_dir / f"SHA256SUMS-ADDENDUM-{self.stamp}.txt"
        check.write_text("\n".join(f"{h}  {n}" for n, h in sorted(sums.items())) + "\n",
                         encoding="utf-8")
        return archive

    def upload(self, release_tag: str, archive: Path, report_md: Path,
               report_json: Path, checksum: Path) -> None:
        files = [archive, report_md, report_json, checksum]
        for f in files:
            if not f.exists() or f.stat().st_size == 0:
                raise RuntimeError(f"missing upload file: {f}")
        cmd = ["gh", "release", "upload", release_tag, "--repo", self.target,
               "--clobber"] + [str(f) for f in files]
        run(cmd, timeout=3600)

    def run(self, release_tag: str | None) -> dict[str, Any]:
        self.collect_attachments()
        self.render_threads()
        self.actions_artifacts()
        self.commit_comments()
        self.submodules()
        report_md, report_json = self.report(release_tag)
        archive = self.archive_extra()
        if release_tag:
            self.upload(release_tag, archive, report_md, report_json,
                        self.archive_dir / f"SHA256SUMS-ADDENDUM-{self.stamp}.txt")
        result = {
            "status": "completed_with_warnings" if self.failures else "complete",
            "stamp": self.stamp, "archive": str(archive),
            "report_markdown": str(report_md), "report_json": str(report_json),
            "release_tag": release_tag, "stats": self.stats,
            "failures": self.failures,
        }
        save_json(self.report_dir / f"ADDENDUM-RESULT-{self.stamp}.json", result)
        latest = self.run_dir / "ADDENDUM-LATEST.json"
        save_json(latest, result)
        return result


def log(msg: str) -> None:
    print(f"[{datetime.now().strftime('%H:%M:%S')}] {msg}", flush=True)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--run-dir", required=True)
    ap.add_argument("--up", default="vicekang/iDock-Pro-Max")
    ap.add_argument("--target", default="Xihuan520/iDock-Pro-Max")
    ap.add_argument("--release-tag", default="")
    ap.add_argument("--wait-release-minutes", type=int, default=30)
    args = ap.parse_args()

    run_dir = Path(args.run_dir).expanduser().resolve()
    tag = args.release_tag
    if not tag:
        stats = run_dir / "work" / "mirror" / "STATS.json"
        if stats.exists():
            tag = json.loads(stats.read_text()).get("release_tag")
    if not tag:
        deadline = time.time() + args.wait_release_minutes * 60
        while time.time() < deadline:
            p = subprocess.run(
                ["gh", "release", "list", "--repo", args.target, "--limit", "5",
                 "--json", "tagName"], text=True, capture_output=True)
            if p.returncode == 0:
                tags = json.loads(p.stdout or "[]")
                if tags:
                    tag = tags[0]["tagName"]
                    break
            time.sleep(30)

    stamp = now_stamp()
    add = Addendum(run_dir, args.up, args.target, stamp)
    result = add.run(tag)
    log(json.dumps({"status": result["status"], "archive": result["archive"],
                    "release": tag}, ensure_ascii=False))
    return 0 if result["status"] == "complete" else 2


if __name__ == "__main__":
    raise SystemExit(main())
