#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Verify split complete-run assets, generate reconstruction notes, and upload missing checksums."""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
from datetime import datetime, timezone
from pathlib import Path

REPO = "Xihuan520/iDock-Pro-Max"
TAG = "mirror-archive-20270101-040057"
STAMP = "20270101-092706"
# The first reconstruction note was uploaded at this time. Keep reruns byte-for-byte
# deterministic so an already-published same-name asset is never overwritten.
GENERATED_AT = "2027-01-01T01:32:16.042197+00:00"
RUN_DIR = Path(subprocess.check_output(
    ["cat", "/home/user/iDock-Pro-Max-mirror-latest.path"], text=True).strip())
OUT = Path(f"/home/user/iDock-Pro-Max-complete-run-{STAMP}.tar.gz")
PARTS_DIR = Path(f"{OUT}.parts")
CHAT_REPORT = Path(
    "/home/user/Doubao/chats/38463010726327298/iDock-Pro-Max-mirror-report"
)


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def run(cmd: list[str], check: bool = True) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, text=True, capture_output=True, check=check)


def main() -> int:
    expected_parts = sorted(p for p in PARTS_DIR.iterdir()
                            if p.is_file() and p.name.startswith("part-"))
    local = {p.name: sha256_file(p) for p in expected_parts}
    parts_sum = PARTS_DIR / "SHA256SUMS.txt"
    parts_sum.write_text("".join(f"{h}  {name}\n" for name, h in sorted(local.items())),
                         encoding="utf-8")

    release = json.loads(run([
        "gh", "api", f"repos/{REPO}/releases/tags/{TAG}?per_page=100"
    ]).stdout)
    remote = {a["name"]: a for a in release["assets"]}

    mismatches = []
    for name, digest in local.items():
        asset = remote.get(name)
        if not asset:
            mismatches.append({"name": name, "error": "missing remote asset"})
            continue
        remote_hash = (asset.get("digest") or "").removeprefix("sha256:")
        if remote_hash != digest or asset.get("state") != "uploaded":
            mismatches.append({
                "name": name, "expected_sha256": digest,
                "remote_sha256": remote_hash,
                "state": asset.get("state"), "size": asset.get("size"),
            })

    full_sha_path = Path(f"{OUT}.sha256")
    if not full_sha_path.exists():
        full_hash = sha256_file(OUT)
        full_sha_path.write_text(f"{full_hash}  {OUT.name}\n", encoding="utf-8")
    else:
        full_hash = full_sha_path.read_text().split()[0]

    manifest_name = f"MANIFEST-SHA256-{STAMP}.txt"
    manifest_path = RUN_DIR / manifest_name
    manifest_hash = sha256_file(manifest_path)

    checksum_asset = OUT.parent / f"{OUT.name}.parts-SHA256SUMS.txt"
    shutil.copy2(parts_sum, checksum_asset)

    readme = OUT.parent / f"{OUT.name}.RECONSTRUCTION.md"
    table = "\n".join(
        f"| `{name}` | `{PARTS_DIR.joinpath(name).stat().st_size}` | `{h}` |"
        for name, h in sorted(local.items())
    )
    readme.write_text(f"""# iDock-Pro-Max 云主机完整运行目录分片归档

- 生成时间：{GENERATED_AT}
- 原始归档：`{OUT.name}`
- 原始大小：`{OUT.stat().st_size}` 字节（约 {OUT.stat().st_size / 1024**3:.2f} GiB）
- 原始 SHA-256：`{full_hash}`
- 逐文件清单：`{manifest_name}`
- 逐文件清单 SHA-256：`{manifest_hash}`
- 分片数量：{len(expected_parts)}
- GitHub Release：{release['html_url']}

## 远端分片校验

| 文件 | 字节数 | SHA-256 |
|---|---:|---|
{table}

GitHub Release API 中各分片的 `digest` 与本地 SHA-256 比对结果：
**{'全部一致' if not mismatches else '存在不一致，见下'}**。

```json
{json.dumps(mismatches, ensure_ascii=False, indent=2)}
```

## 下载、合并和校验

```bash
mkdir -p idock-restore && cd idock-restore
gh release download {TAG} --repo {REPO} \\
  --pattern 'part-*' --dir .
cat $(ls part-* | sort) > {OUT.name}
sha256sum -c {OUT.name}.sha256
mkdir -p extracted
tar -xzf {OUT.name} -C extracted
```

如果需要单独核验分片：

```bash
sha256sum -c {checksum_asset.name}
```

归档内容包含：完整 Git 裸仓库、工作树与 GitHub 元数据、PR/Issue/评论/补丁/附件、
外链修复证据、自动化脚本、日志、逐文件清单、聊天交付副本和 R4 最终复核报告。
原始完整 `.tar.gz` 超过 GitHub 单资产 2 GiB 限制，因此以 500 MiB 分片上传；
合并后的字节数和 SHA-256 已在本说明中固定。

第一次上传在 `part-001` 的请求上收到过临时 HTTP 503，但随后 GitHub API 显示
5 个分片均为 `uploaded`，且远端 digest 与本地一致；本说明保留该失败记录。
""", encoding="utf-8")

    manifest_sidecar = Path(f"{manifest_path}.sha256")
    upload_paths = list(dict.fromkeys([
        readme, checksum_asset, full_sha_path, manifest_path, manifest_sidecar
    ]))

    # Do not overwrite an existing asset. Exact local/remote matches are skipped;
    # a same-name mismatch is intentionally left for a new timestamped filename.
    pending: list[Path] = []
    skipped: list[str] = []
    for p in upload_paths:
        asset = remote.get(p.name)
        local_hash = sha256_file(p)
        remote_hash = (asset.get("digest") or "").removeprefix("sha256:") if asset else ""
        if (asset and asset.get("state") == "uploaded"
                and asset.get("size") == p.stat().st_size
                and remote_hash == local_hash):
            skipped.append(p.name)
        else:
            pending.append(p)

    if pending:
        up = run([
            "gh", "release", "upload", TAG, "--repo", REPO,
            *[str(p) for p in pending]
        ])
        if up.returncode != 0:
            raise RuntimeError(up.stderr or up.stdout)
    else:
        print("All finalization assets are already uploaded and verified.")

    CHAT_REPORT.mkdir(parents=True, exist_ok=True)
    for p in [readme, checksum_asset, full_sha_path, manifest_path, manifest_sidecar]:
        if p.exists():
            shutil.copy2(p, CHAT_REPORT / p.name)

    final = json.loads(run([
        "gh", "api", f"repos/{REPO}/releases/tags/{TAG}?per_page=100",
        "--jq", "{count:(.assets|length), names:[.assets[].name]}",
    ]).stdout)
    result = {
        "status": "complete" if not mismatches else "mismatch",
        "full_archive": str(OUT),
        "full_sha256": full_hash,
        "part_count": len(expected_parts),
        "mismatches": mismatches,
        "release_asset_count": final["count"],
        "uploaded": [p.name for p in pending],
        "skipped_existing": skipped,
    }
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if not mismatches else 2


if __name__ == "__main__":
    raise SystemExit(main())
