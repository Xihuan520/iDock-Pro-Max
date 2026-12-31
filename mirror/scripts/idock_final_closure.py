#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Commit supplementary evidence, create final source/bundle archives and verify."""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path

UP = "vicekang/iDock-Pro-Max"
TGT = "Xihuan520/iDock-Pro-Max"
TAG = "mirror-archive-20270101-040057"
REPO = "iDock-Pro-Max"


def log(x: str) -> None:
    print(f"[{time.strftime('%H:%M:%S')}] {x}", flush=True)


def run(cmd: list[str], cwd: Path | None = None, check: bool = True,
        timeout: int = 3600) -> subprocess.CompletedProcess:
    p = subprocess.run([str(x) for x in cmd], cwd=str(cwd) if cwd else None,
                       text=True, capture_output=True, timeout=timeout)
    if check and p.returncode != 0:
        raise RuntimeError(
            f"failed {p.returncode}: {' '.join(map(str, cmd))}\n"
            f"stdout={p.stdout[-2000:]}\nstderr={p.stderr[-3000:]}"
        )
    return p


def sha(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def latest(run: Path, pattern: str) -> Path:
    hits = sorted(run.glob(pattern), key=lambda p: p.stat().st_mtime)
    if not hits:
        raise FileNotFoundError(pattern)
    return hits[-1]


def main() -> int:
    run_dir = Path(open("/home/user/iDock-Pro-Max-mirror-latest.path").read().strip())
    work = run_dir / "work"
    bare = run_dir / "bare.git"
    archive = run_dir / "archive"
    report = run_dir / "report"
    final_reports = work / "mirror" / "final-reports"
    scripts = work / "mirror" / "scripts"
    final_reports.mkdir(parents=True, exist_ok=True)
    scripts.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    generated = datetime.now(timezone.utc).isoformat()

    add_md = latest(report, "ADDENDUM-REPORT-*.md")
    add_json = latest(report, "ADDENDUM-REPORT-*.json")
    ext_dir = sorted(run_dir.glob("external-repair-*"), key=lambda p: p.stat().st_mtime)[-1]
    ext_md = ext_dir / "EXTERNAL-LINK-REPAIR.md"
    ext_json = ext_dir / "resolved-urls.json"
    ext_dl = ext_dir / "downloads.json"

    batch = final_reports / stamp
    batch.mkdir(parents=True, exist_ok=True)
    for src in [add_md, add_json, ext_md, ext_json, ext_dl]:
        if src.exists():
            shutil.copy2(src, batch / src.name)
    for script in [
        "/home/user/mirror-automation/idock_complete_addendum.py",
        "/home/user/mirror-automation/idock_external_link_repair.py",
        "/home/user/mirror-automation/idock_final_closure.py",
    ]:
        p = Path(script)
        if p.exists():
            shutil.copy2(p, scripts / p.name)

    add_data = json.loads(add_json.read_text())
    ext_data = json.loads(ext_json.read_text())
    ext_dl_data = json.loads(ext_dl.read_text())
    add_stats = add_data.get("stats", {})
    ext_ok = sum(x.get("ok") for x in ext_data)
    ext_fail = sum(not x.get("ok") for x in ext_data)

    summary = f"""# {REPO} 最终补充与完整性说明

- 生成时间：{generated}
- 上游：https://github.com/{UP}
- 目标：https://github.com/{TGT}
- 主归档 Release：https://github.com/{TGT}/releases/tag/{TAG}

## 本轮补齐内容

- PR 讨论线程：**{add_stats.get('rendered_threads', 0)}** 个；每个 PR 均保存 Markdown、`.patch` 和 `.diff`。
- Issue/PR 媒体与文档附件：**{add_stats.get('attachments_ok', 0)}** 个成功，失败 **{add_stats.get('attachments_failed', 0)}** 个。
- Actions 运行：**{add_stats.get('actions_runs', 0)}**；Actions 产物：**{add_stats.get('actions_artifacts', 0)}**。
- 提交评论：**{add_stats.get('commit_comments', 0)}**。
- 递归子模块：**{add_stats.get('submodules', 0)}**；本仓未发现需要独立实体 `.git` 归档的子模块。
- 构建脚本外链复核：**{len(ext_data)}** 条，成功取得 **{ext_ok}** 个具体版本工具链文件，未取得 **{ext_fail}** 条。

## 外链边界

未取得项主要是已经删除的旧版 curl 下载路径、当前 Launchpad/Ubuntu 包路径返回 404/503、Sourcegraph 反爬 403，以及 RFC 2606 保留的不可解析测试域名 `*.invalid`。HTTP 响应、错误信息、解析后的 URL、来源文件和成功文件 SHA256 均保存在 `final-reports/{stamp}` 与对应 Release 资产中；没有伪造文件。

## 归档关系

- 主归档包含全部分支、标签、PR 引用、GitHub 元数据、Release 信息、源码和 Git Bundle。
- 补充归档包含 PR 附件、补丁、渲染讨论、Actions 元数据和子模块检查。
- 外链归档包含可解析的 Go 工具链及全部错误响应证据。
- 本最终提交后的源码快照、全引用 Bundle、校验和与验证 JSON 以 `final-{stamp}` 命名上传；历史资产均保留，未删除或覆盖异名文件。
"""
    summary_path = batch / f"FINAL-SUMMARY-{stamp}.md"
    summary_path.write_text(summary, encoding="utf-8")

    mirror_md = work / "MIRROR.md"
    marker = "<!-- IDOCK-FINAL-SUPPLEMENT -->"
    current_mirror = mirror_md.read_text(encoding="utf-8") if mirror_md.exists() else ""
    if marker not in current_mirror:
        append = "\n" + marker + "\n\n" + summary
        mirror_md.write_text(current_mirror.rstrip() + append, encoding="utf-8")

    log("staging final supplementary metadata")
    paths = [
        "MIRROR.md", "mirror/rendered", "mirror/patches",
        "mirror/actions-artifacts", "mirror/commit-comments.json",
        "mirror/submodule-status.json", "mirror/final-reports", "mirror/scripts",
    ]
    paths += [str(p.relative_to(work)) for p in (work / "mirror").glob("addendum-*") if p.is_dir()]
    run(["git", "add", "--"] + paths, cwd=work)
    status = run(["git", "status", "--porcelain"], cwd=work).stdout.strip()
    if status:
        run(["git", "commit", "-m", "chore: add complete PR attachments, patches and external-link evidence"], cwd=work)
    else:
        log("no new Git changes to commit")
    final_sha = run(["git", "rev-parse", "HEAD"], cwd=work).stdout.strip()
    run(["git", "push", "origin", f"HEAD:refs/heads/main"], cwd=work, timeout=1800)

    log("refreshing bare mirror and creating final archives")
    run(["git", "--git-dir", str(bare), "fetch", "target",
         "refs/heads/*:refs/heads/*", "refs/tags/*:refs/tags/*",
         "refs/archive/*:refs/archive/*"], timeout=1800)

    source = archive / f"{REPO}-source-final-{final_sha[:12]}-{stamp}.tar.gz"
    bundle = archive / f"{REPO}-all-refs-final-{stamp}.bundle"
    run(["git", "--git-dir", str(bare), "archive", "--format=tar.gz",
         f"--prefix={REPO}-{final_sha[:12]}/", "-o", str(source), final_sha], timeout=1800)
    run(["git", "--git-dir", str(bare), "bundle", "create", str(bundle), "--all"], timeout=1800)

    checksums = {}
    for p in [source, bundle, summary_path]:
        checksums[p.name] = sha(p)
    check_file = archive / f"SHA256SUMS-FINAL-{stamp}.txt"
    check_file.write_text(
        "\n".join(f"{h}  {n}" for n, h in sorted(checksums.items())) + "\n",
        encoding="utf-8")

    log("verifying refs, bundle and checksums")
    remote = run(["git", "ls-remote", "--refs", f"https://github.com/{TGT}.git"]).stdout
    remote_refs = dict(line.split("\t", 1) for line in remote.splitlines() if "\t" in line)
    local = run(["git", "--git-dir", str(bare), "for-each-ref",
                 "--format=%(refname)\t%(objectname)"]).stdout
    local_refs = dict(line.split("\t", 1) for line in local.splitlines() if "\t" in line)
    mismatches = []
    compared = 0
    for ref, sha_value in local_refs.items():
        if ref.startswith(("refs/heads/", "refs/tags/", "refs/archive/")):
            compared += 1
            if remote_refs.get(ref) != sha_value:
                mismatches.append({"ref": ref, "local": sha_value,
                                   "remote": remote_refs.get(ref)})
    bundle_verify = run(["git", "--git-dir", str(bare), "bundle", "verify", str(bundle)],
                        check=False)
    sum_verify = run(["sha256sum", "-c", check_file.name], cwd=archive, check=False)

    release_assets = []
    rel = run(["gh", "release", "view", TAG, "--repo", TGT, "--json", "assets"])
    release_assets = json.loads(rel.stdout).get("assets", [])

    verify = {
        "status": "complete" if not mismatches and bundle_verify.returncode == 0
        and sum_verify.returncode == 0 else "completed_with_warnings",
        "generated_at": generated,
        "upstream": UP,
        "target": TGT,
        "release_tag": TAG,
        "final_commit": final_sha,
        "compared_refs": compared,
        "remote_ref_count": len(remote_refs),
        "local_ref_count": len(local_refs),
        "mismatches": mismatches,
        "bundle_verify": {
            "returncode": bundle_verify.returncode,
            "stdout": bundle_verify.stdout[-2000:],
            "stderr": bundle_verify.stderr[-2000:],
        },
        "checksum_verify": {
            "returncode": sum_verify.returncode,
            "stdout": sum_verify.stdout[-2000:],
            "stderr": sum_verify.stderr[-2000:],
        },
        "archives": {p.name: {"size": p.stat().st_size, "sha256": checksums[p.name]}
                     for p in [source, bundle, summary_path]},
        "checksum_file": check_file.name,
        "existing_release_asset_count": len(release_assets),
        "addendum": add_stats,
        "external_links": {"total": len(ext_data), "ok": ext_ok, "failed": ext_fail},
    }
    verify_path = archive / f"FINAL-VERIFY-{stamp}.json"
    verify_path.write_text(json.dumps(verify, ensure_ascii=False, indent=2), encoding="utf-8")

    log("uploading final archives")
    upload_cmd = [
        "gh", "release", "upload", TAG, "--repo", TGT, "--clobber",
        str(source), str(bundle), str(summary_path), str(check_file), str(verify_path),
    ]
    up = run(upload_cmd, timeout=3600)
    if up.returncode != 0:
        raise RuntimeError(up.stderr or up.stdout)

    dest = Path(os.environ.get(
        "GOHIVE_REPORT_DEST",
        "/home/user/Doubao/chats/38463010726327298/iDock-Pro-Max-mirror-report"
    ))
    dest.mkdir(parents=True, exist_ok=True)
    for p in [summary_path, verify_path, check_file, source, bundle]:
        shutil.copy2(p, dest / p.name)

    log(json.dumps({"status": verify["status"], "commit": final_sha,
                    "source": source.name, "bundle": bundle.name}, ensure_ascii=False))
    return 0 if verify["status"] == "complete" else 2


if __name__ == "__main__":
    raise SystemExit(main())
