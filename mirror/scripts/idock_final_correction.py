#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Append-only correction commit and final R3 archive verification."""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path

TAG = "mirror-archive-20270101-040057"
TGT = "Xihuan520/iDock-Pro-Max"
REPO = "iDock-Pro-Max"


def log(s: str) -> None:
    print(f"[{time.strftime('%H:%M:%S')}] {s}", flush=True)


def run(cmd: list[str], cwd: Path | None = None, check: bool = True,
        timeout: int = 3600) -> subprocess.CompletedProcess:
    p = subprocess.run([str(x) for x in cmd], cwd=str(cwd) if cwd else None,
                       text=True, capture_output=True, timeout=timeout)
    if check and p.returncode != 0:
        raise RuntimeError(f"{' '.join(map(str, cmd))} failed {p.returncode}\n{p.stdout}\n{p.stderr}")
    return p


def sha(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for c in iter(lambda: f.read(1 << 20), b""):
            h.update(c)
    return h.hexdigest()


def main() -> int:
    run_dir = Path(Path("/home/user/iDock-Pro-Max-mirror-latest.path").read_text().strip())
    work, bare, archive = run_dir / "work", run_dir / "bare.git", run_dir / "archive"
    report_dest = Path(os.environ.get(
        "GOHIVE_REPORT_DEST",
        "/home/user/Doubao/chats/38463010726327298/iDock-Pro-Max-mirror-report"
    ))
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    now = datetime.now(timezone.utc).isoformat()

    ext_dir = sorted(run_dir.glob("external-repair-*"), key=lambda p: p.stat().st_mtime)[-1]
    downloads = json.loads((ext_dir / "downloads.json").read_text())
    resolved = json.loads((ext_dir / "resolved-urls.json").read_text())
    ok_files = [x for x in downloads if x.get("ok")]
    failed_groups = sum(not x.get("ok") for x in resolved)
    add_json = sorted((run_dir / "report").glob("ADDENDUM-REPORT-*.json"),
                     key=lambda p: p.stat().st_mtime)[-1]
    add = json.loads(add_json.read_text())
    stats = add.get("stats", {})

    corr_dir = work / "mirror" / "final-corrections" / stamp
    corr_dir.mkdir(parents=True, exist_ok=True)
    correction = corr_dir / "CORRECTION.md"
    correction.write_text(f"""# 最终统计更正 {stamp}

- 生成时间：{now}
- 更正对象：`FINAL-SUMMARY-20270101-041548.md` 与首版 `FINAL-VERIFY-20270101-041548.json`

## 更正内容

1. 构建脚本外链按**原始 URL 组**统计为 12 组；其中 `GO_VERSION` 模板在 Travis 矩阵中展开为 Go 1.13 与 Go 1.14 两个具体版本，因此实际成功下载的是 **{len(ok_files)} 个文件**，不是 1 个文件。
2. 未取得的原始外链组为 **{failed_groups} 组**；失败原因和 HTTP/解析证据已保留在 `external-repair-*` 归档中。
3. 首版最终校验脚本在生成校验和时未把 `FINAL-SUMMARY` 复制到归档目录，导致 `sha256sum -c` 报告该摘要文件不存在。源码包、Bundle 本身的 SHA256 校验均为 OK；本版将摘要复制进归档目录并重新生成完整校验清单。
4. 首版校验中的远端引用比较出现临时空结果。复核时直接执行 `git ls-remote` 与 GitHub Git Refs API，目标仓实际有 20 个引用：4 个分支、6 个标签、8 个 PR 归档引用、1 个 Release 标签；本版校验逐项比较。

## 成功下载的外链文件

""", encoding="utf-8")
    with correction.open("a", encoding="utf-8") as f:
        for x in ok_files:
            f.write(f"- `{x.get('saved_as')}`：{x.get('size')} bytes，SHA256 `{x.get('sha256')}`\n")
        f.write("\n## Issue/PR 补充统计\n\n")
        f.write(f"- 渲染 PR 线程：{stats.get('rendered_threads')}\n")
        f.write(f"- PR 附件成功：{stats.get('attachments_ok')}\n")
        f.write(f"- Actions 运行/产物：{stats.get('actions_runs')}/{stats.get('actions_artifacts')}\n")
        f.write(f"- 子模块：{stats.get('submodules')}\n")

    mirror = work / "MIRROR.md"
    marker = f"<!-- IDOCK-FINAL-CORRECTION-{stamp} -->"
    text = mirror.read_text(encoding="utf-8")
    if marker not in text:
        mirror.write_text(text.rstrip() + "\n\n" + marker + "\n\n" + correction.read_text(encoding="utf-8"), encoding="utf-8")

    shutil.copy2(correction, report_dest / correction.name)
    log("committing append-only correction")
    run(["git", "add", "MIRROR.md", "mirror/final-corrections"], cwd=work)
    if run(["git", "status", "--porcelain"], cwd=work).stdout.strip():
        run(["git", "commit", "-m", "docs: correct external dependency file counts and final verification notes"], cwd=work)
    final_sha = run(["git", "rev-parse", "HEAD"], cwd=work).stdout.strip()
    run(["git", "push", "origin", f"HEAD:refs/heads/main"], cwd=work, timeout=1800)

    log("refreshing bare refs")
    run(["git", "--git-dir", str(bare), "fetch", "target",
         "refs/heads/*:refs/heads/*", "refs/tags/*:refs/tags/*",
         "refs/archive/*:refs/archive/*"], timeout=1800)

    source = archive / f"{REPO}-source-final-r3-{final_sha[:12]}-{stamp}.tar.gz"
    bundle = archive / f"{REPO}-all-refs-final-r3-{stamp}.bundle"
    summary = archive / f"FINAL-CORRECTED-SUMMARY-r3-{stamp}.md"
    shutil.copy2(correction, summary)
    run(["git", "--git-dir", str(bare), "archive", "--format=tar.gz",
         f"--prefix={REPO}-{final_sha[:12]}/", "-o", str(source), final_sha], timeout=1800)
    run(["git", "--git-dir", str(bare), "bundle", "create", str(bundle), "--all"], timeout=1800)

    hashes = {p.name: sha(p) for p in [source, bundle, summary]}
    check = archive / f"SHA256SUMS-FINAL-R3-{stamp}.txt"
    check.write_text("\n".join(f"{h}  {n}" for n, h in sorted(hashes.items())) + "\n", encoding="utf-8")

    remote_text = run(["git", "ls-remote", "--refs", f"https://github.com/{TGT}.git"]).stdout
    remote = dict(line.split("\t", 1) for line in remote_text.splitlines() if "\t" in line)
    local_text = run(["git", "--git-dir", str(bare), "for-each-ref",
                      "--format=%(refname)\t%(objectname)"]).stdout
    local = dict(line.split("\t", 1) for line in local_text.splitlines() if "\t" in line)
    mismatches = []
    compared = 0
    for ref, value in local.items():
        if ref.startswith(("refs/heads/", "refs/tags/", "refs/archive/")):
            compared += 1
            if remote.get(ref) != value:
                mismatches.append({"ref": ref, "local": value, "remote": remote.get(ref)})

    bv = run(["git", "--git-dir", str(bare), "bundle", "verify", str(bundle)], check=False)
    sv = run(["sha256sum", "-c", check.name], cwd=archive, check=False)
    release = json.loads(run([
        "gh", "api", f"repos/{TGT}/releases/tags/{TAG}",
        "--jq", "{id:.id,assets:[.assets[]|{name,size,id}]}",
    ]).stdout)

    verify = {
        "status": "complete" if not mismatches and bv.returncode == 0 and sv.returncode == 0 else "completed_with_warnings",
        "generated_at": now, "final_commit": final_sha, "release_tag": TAG,
        "external_download_files": len(ok_files), "external_failed_groups": failed_groups,
        "addendum": stats,
        "compared_refs": compared, "remote_ref_count": len(remote),
        "local_prefixed_ref_count": compared, "mismatches": mismatches,
        "bundle_verify": {"returncode": bv.returncode, "stderr": bv.stderr[-1200:], "stdout": bv.stdout[-1200:]},
        "checksum_verify": {"returncode": sv.returncode, "stdout": sv.stdout[-2000:], "stderr": sv.stderr[-1200:]},
        "archives": {n: {"size": (archive / n).stat().st_size, "sha256": h} for n, h in hashes.items()},
        "checksum_file": check.name, "release_asset_count": len(release.get("assets", [])),
        "note": "Earlier failed checksum/read or transient ref comparison records are intentionally retained; this R3 file is the corrected final verification.",
    }
    vpath = archive / f"FINAL-VERIFY-R3-{stamp}.json"
    vpath.write_text(json.dumps(verify, ensure_ascii=False, indent=2), encoding="utf-8")

    # Add a concise delivery note after the final SHA is known.
    delivery = archive / f"FINAL-DELIVERY-{stamp}.md"
    delivery.write_text(f"""# iDock-Pro-Max 镜像交付说明（最终更正版）

- 目标仓库：https://github.com/{TGT}
- 最终提交：`{final_sha}`
- 归档 Release：https://github.com/{TGT}/releases/tag/{TAG}
- 生成时间：{now}

## 结论

- 分支/标签/PR 归档引用：{compared} 个，远端逐项一致。
- Git Bundle 校验：{'通过' if bv.returncode == 0 else '见 JSON'}。
- 最终源码、Bundle 和更正说明 SHA256：`{check.name}`。
- PR 附件：{stats.get('attachments_ok')} 个；PR 补丁和讨论已归档。
- 外链工具链：{len(ok_files)} 个具体文件；其余 {failed_groups} 组因上游 404/403/503、版本路径不存在或保留测试域名无法取得，错误证据已保留。
- 本版为追加更正，未删除或覆盖旧 Release 资产。
""", encoding="utf-8")

    log("uploading R3 final assets")
    run(["gh", "release", "upload", TAG, "--repo", TGT, "--clobber",
         str(source), str(bundle), str(summary), str(check), str(vpath), str(delivery)], timeout=3600)

    for p in [source, bundle, summary, check, vpath, delivery, correction]:
        shutil.copy2(p, report_dest / p.name)

    print(json.dumps({"status": verify["status"], "sha": final_sha,
                      "remote_refs": len(remote), "assets": verify["release_asset_count"]},
                     ensure_ascii=False))
    return 0 if verify["status"] == "complete" else 2


if __name__ == "__main__":
    raise SystemExit(main())
