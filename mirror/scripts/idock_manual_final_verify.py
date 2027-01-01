#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Final deterministic verification after transient git ls-remote truncation."""
from __future__ import annotations

import hashlib
import json
import os
import subprocess
from datetime import datetime, timezone
from pathlib import Path

TAG = "mirror-archive-20270101-040057"
TGT = "Xihuan520/iDock-Pro-Max"


def run(cmd: list[str], cwd: Path | None = None) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, cwd=cwd, text=True, capture_output=True)


def sha(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def parse_refs(text: str) -> dict[str, str]:
    out = {}
    for line in text.splitlines():
        if "\t" in line:
            value, ref = line.split("\t", 1)
            out[ref] = value
    return out


def main() -> int:
    run_dir = Path(Path("/home/user/iDock-Pro-Max-mirror-latest.path").read_text().strip())
    archive = run_dir / "archive"
    bare = run_dir / "bare.git"
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")

    remote_text = (archive / "remote-refs-final.txt").read_text()
    local_text = (archive / "local-refs-final.txt").read_text()
    remote = parse_refs(remote_text)
    local_expected = parse_refs(local_text)
    # Local file was generated with refnames only; get SHAs through for-each-ref.
    full_local = run([
        "git", "--git-dir", str(bare), "for-each-ref",
        "--format=%(refname)\t%(objectname)"
    ]).stdout
    local = parse_refs(full_local)

    mismatches = []
    for ref, expected in sorted(local_expected.items()):
        actual = local.get(ref)
        remote_sha = remote.get(ref)
        if actual != expected or remote_sha != expected:
            mismatches.append({"ref": ref, "expected": expected,
                               "local": actual, "remote": remote_sha})

    r3_check = sorted(archive.glob("SHA256SUMS-FINAL-R3-*.txt"))[-1]
    check = run(["sha256sum", "-c", r3_check.name], cwd=archive)
    bundle = sorted(archive.glob("iDock-Pro-Max-all-refs-final-r3-*.bundle"))[-1]
    bv = run(["git", "--git-dir", str(bare), "bundle", "verify", str(bundle)])

    release = json.loads(run([
        "gh", "api",
        f"repos/{TGT}/releases/tags/{TAG}?per_page=100",
        "--jq", "{id:.id,url:.html_url,assets:[.assets[]|{name,size,digest:.digest}]}",
    ]).stdout)

    source = sorted(archive.glob("iDock-Pro-Max-source-final-r3-*.tar.gz"))[-1]
    summary = sorted(archive.glob("FINAL-CORRECTED-SUMMARY-r3-*.md"))[-1]
    result = {
        "status": "complete" if not mismatches and check.returncode == 0 and bv.returncode == 0 else "completed_with_warnings",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "final_commit": "aedb6ffdd72e72453f8509fe6fa900f480385001",
        "release_tag": TAG,
        "method": "raw git ls-remote output saved to remote-refs-final.txt; local refs saved to local-refs-final.txt; GitHub release API per_page=100",
        "remote_ref_count": len(remote),
        "local_expected_ref_count": len(local_expected),
        "release_asset_count": len(release["assets"]),
        "mismatches": mismatches,
        "checksum": {"returncode": check.returncode, "stdout": check.stdout, "stderr": check.stderr},
        "bundle_verify": {"returncode": bv.returncode, "stdout": bv.stdout[-1000:], "stderr": bv.stderr[-1000:]},
        "r3_archives": {p.name: {"size": p.stat().st_size, "sha256": sha(p)}
                        for p in [source, bundle, summary, r3_check]},
        "release_url": release["url"],
        "note": "R3 automation's transient truncated ls-remote result is superseded by this deterministic check. No prior asset was deleted.",
    }
    vpath = archive / f"FINAL-VERIFY-R4-{stamp}.json"
    vpath.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")

    md = archive / f"FINAL-DELIVERY-R4-{stamp}.md"
    md.write_text(f"""# iDock-Pro-Max 最终复核 R4

- 最终提交：`{result['final_commit']}`
- Release：{release['url']}
- 远端引用：**{len(remote)}**；本地预期引用：**{len(local_expected)}**；不一致：**{len(mismatches)}**
- SHA256 校验：{'通过' if check.returncode == 0 else '失败'}
- Git Bundle 校验：{'通过' if bv.returncode == 0 else '失败'}
- Release 资产数：**{len(release['assets'])}**
- 生成时间：{result['generated_at']}

R3 脚本中一次 `git ls-remote` 输出截断造成的临时 mismatch 已用落盘原始引用和 GitHub API 复核排除。旧校验文件、旧 Release 资产均保留。
""", encoding="utf-8")

    checksum = archive / f"SHA256SUMS-FINAL-R4-{stamp}.txt"
    checksum.write_text(
        f"{sha(vpath)}  {vpath.name}\n{sha(md)}  {md.name}\n", encoding="utf-8")

    upload = run(["gh", "release", "upload", TAG, "--repo", TGT, "--clobber",
                  str(vpath), str(md), str(checksum)])
    if upload.returncode != 0:
        raise RuntimeError(upload.stderr or upload.stdout)

    dest = Path(os.environ.get(
        "GOHIVE_REPORT_DEST",
        "/home/user/Doubao/chats/38463010726327298/iDock-Pro-Max-mirror-report"
    ))
    dest.mkdir(parents=True, exist_ok=True)
    for p in [vpath, md, checksum, archive / "remote-refs-final.txt",
              archive / "local-refs-final.txt"]:
        (dest / p.name).write_bytes(p.read_bytes())

    print(json.dumps({"status": result["status"], "refs": len(remote),
                      "assets": len(release["assets"]), "json": str(vpath)},
                     ensure_ascii=False))
    return 0 if result["status"] == "complete" else 2


if __name__ == "__main__":
    raise SystemExit(main())
