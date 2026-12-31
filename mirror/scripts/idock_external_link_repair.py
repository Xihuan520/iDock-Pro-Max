#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Resolve and preserve failed build-time external links for iDock mirror.

The main archiver records URLs containing shell variables without expanding
them. This script expands known versions/architectures, tries source mirrors
and the Wayback Machine, preserves HTTP error bodies, downloads verified
binary dependencies, and uploads a uniquely timestamped repair archive.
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
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def stamp() -> str:
    return datetime.now().strftime("%Y%m%d-%H%M%S")


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def run(cmd: list[str], cwd: Path | None = None, timeout: int = 1800) -> subprocess.CompletedProcess:
    return subprocess.run([str(x) for x in cmd], cwd=cwd, text=True,
                          capture_output=True, timeout=timeout)


def safe(name: str, maxlen: int = 160) -> str:
    name = re.sub(r"[^A-Za-z0-9._\-()\u4e00-\u9fff]+", "_", name)
    return name[:maxlen].strip("._") or "file"


def save_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, path)


def parse_assignments(text: str) -> dict[str, list[str]]:
    values: dict[str, list[str]] = {}
    # Match shell assignments even when preceded by `env:` in CI YAML, while
    # avoiding lowercase query parameters such as ?foo=bar.
    pattern = re.compile(
        r"(?<![A-Za-z0-9_])([A-Z_][A-Z0-9_]*)\s*=\s*"
        r"(?:\"([^\"]*)\"|'([^']*)'|([^\s#]+))"
    )
    for m in pattern.finditer(text):
        key = m.group(1)
        val = m.group(2) if m.group(2) is not None else (
            m.group(3) if m.group(3) is not None else m.group(4)
        )
        # Keep command substitutions; architecture expansion is handled later.
        if val is not None and val not in values.get(key, []):
            values.setdefault(key, []).append(val)
    return values


def expand_url(url: str, variables: dict[str, list[str]],
               archs: list[str]) -> list[str]:
    # First expand $(dpkg --print-architecture) for every target architecture.
    expanded_arch: list[str] = []
    for arch in archs:
        u = url.replace("$(dpkg --print-architecture)", arch)
        expanded_arch.append(u)

    out: set[str] = set()
    var_re = re.compile(r"\$\{([A-Za-z_][A-Za-z0-9_]*)\}|\$([A-Za-z_][A-Za-z0-9_]*)")

    def one(u: str, depth: int = 0) -> list[str]:
        if depth > 8:
            return [u]
        m = var_re.search(u)
        if not m:
            return [u]
        key = m.group(1) or m.group(2)
        vals = variables.get(key) or [""]
        prefix, suffix = u[:m.start()], u[m.end():]
        result = []
        for val in vals:
            result.extend(one(prefix + val + suffix, depth + 1))
        return result

    for u in expanded_arch:
        for expanded in one(u):
            # A variable value may contain $(dpkg --print-architecture);
            # architecture substitution must run after shell variables expand.
            out.add(expanded.replace("$(dpkg --print-architecture)", archs[0]))
    # The first loop only used the default architecture for nested command
    # substitutions. Explicitly generate every requested architecture here.
    final: set[str] = set()
    for u in out:
        for arch in archs:
            final.add(u.replace("$(dpkg --print-architecture)", arch))
    return sorted(final)


def download(url: str, dst: Path, timeout: int = 1800) -> dict[str, Any]:
    dst.parent.mkdir(parents=True, exist_ok=True)
    headers = dst.with_suffix(dst.suffix + ".headers")
    part = dst.with_name(dst.name + ".part")
    cmd = [
        "curl", "-L", "-sS", "--retry", "3", "--retry-delay", "2",
        "--connect-timeout", "20", "--max-time", str(timeout),
        "-A", "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
              "(KHTML, like Gecko) Chrome/126.0 Safari/537.36",
        "-H", "Accept: */*", "-D", str(headers), "-o", str(part),
        "-w", "%{http_code}\t%{content_type}\t%{size_download}\t%{url_effective}",
        url,
    ]
    p = run(cmd, timeout=timeout + 30)
    stdout = (p.stdout or "").strip().splitlines()
    code, ctype, size, effective = ("000", "", "0", url)
    if stdout:
        parts = stdout[-1].split("\t")
        if len(parts) >= 4:
            code, ctype, size, effective = parts[:4]
    result: dict[str, Any] = {
        "url": url, "effective_url": effective, "http_status": code,
        "content_type": ctype, "curl_exit": p.returncode,
        "curl_stderr": (p.stderr or "")[-500:],
    }
    headers_text = headers.read_text(errors="ignore") if headers.exists() else ""
    result["headers"] = headers_text[-2000:]

    if part.exists() and part.stat().st_size > 0:
        is_html = "text/html" in ctype.lower() or part.read_bytes()[:200].lstrip().lower().startswith(b"<!doctype")
        if code.startswith("2") and not is_html:
            if dst.exists():
                dst = dst.with_name(dst.stem + f"-{int(time.time())}" + dst.suffix)
            part.rename(dst)
            headers.unlink(missing_ok=True)
            result.update(ok=True, path=str(dst), size=dst.stat().st_size,
                          sha256=sha256(dst), saved_as=dst.name)
        else:
            err = dst.with_suffix(dst.suffix + (".html" if is_html else ".error"))
            if err.exists():
                err = err.with_name(err.stem + f"-{int(time.time())}" + err.suffix)
            part.rename(err)
            headers.rename(err.with_suffix(err.suffix + ".headers"))
            result.update(ok=False, error_body=str(err), size=err.stat().st_size)
    else:
        headers.unlink(missing_ok=True)
        result["ok"] = False
    if not result.get("ok") and not result.get("error_body"):
        result["error"] = result.get("curl_stderr") or f"HTTP {code}"
    return result


def wayback_cdx(url: str) -> list[dict[str, str]]:
    api = (
        "https://web.archive.org/cdx/search/cdx?url="
        + urllib.parse.quote(url, safe="")
        + "&output=json&limit=5&filter=statuscode:200&collapse=urlkey"
    )
    p = run(["curl", "-L", "--max-time", "60", "-sS", api], timeout=90)
    if p.returncode != 0 or not p.stdout.strip():
        return []
    try:
        rows = json.loads(p.stdout)
    except json.JSONDecodeError:
        return []
    if len(rows) <= 1:
        return []
    out = []
    for row in rows[1:]:
        if len(row) >= 3:
            out.append({"timestamp": row[1], "original": row[2],
                       "archive_url": f"https://web.archive.org/web/{row[1]}/{row[2]}"})
    return out


def source_mirrors(url: str) -> list[str]:
    mirrors = []
    if "launchpad.net/ubuntu/+archive/primary/+files/" in url:
        name = url.rsplit("/", 1)[-1]
        mirrors.append(
            "https://archive.ubuntu.com/ubuntu/pool/universe/libq/libqmi/" + name
        )
    return mirrors


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--run-dir", required=True)
    ap.add_argument("--release-tag", required=True)
    args = ap.parse_args()

    run_dir = Path(args.run_dir).resolve()
    work = run_dir / "work"
    out = run_dir / f"external-repair-{stamp()}"
    files = out / "files"
    files.mkdir(parents=True, exist_ok=True)

    verify = json.loads((run_dir / "report" / "VERIFY.json").read_text())
    failed = [x["where"].replace("attachment:", "").strip()
              for x in verify.get("failures", [])
              if x.get("where", "").startswith("attachment:")]
    # Deduplicate while preserving order.
    failed = list(dict.fromkeys(failed))

    variables: dict[str, list[str]] = {}
    source_map: dict[str, list[str]] = {}
    for src in (work / "mirror" / "external-urls.json").exists() and [
        work / "mirror" / "external-urls.json"
    ] or []:
        data = json.loads(src.read_text())
        for item in data:
            u = item.get("url")
            if u in failed:
                source_map[u] = item.get("sources", [])

    # Parse every shell/text source referenced by a failed URL.
    for rels in source_map.values():
        for rel in rels:
            p = work / rel
            if p.is_file() and p.stat().st_size <= 2_000_000:
                try:
                    text = p.read_text(encoding="utf-8", errors="ignore")
                except Exception:
                    continue
                for k, vals in parse_assignments(text).items():
                    for v in vals:
                        if v not in variables.setdefault(k, []):
                            variables[k].append(v)

    archs = ["amd64", "arm64"]
    report: list[dict[str, Any]] = []
    downloads: list[dict[str, Any]] = []

    for original in failed:
        sources = source_map.get(original, [])
        attempts: list[dict[str, Any]] = []
        expanded = expand_url(original, variables, archs)
        # Avoid downloading the same resolved URL twice.
        expanded = list(dict.fromkeys(expanded))
        for url in expanded:
            parsed = urllib.parse.urlparse(url)
            name = safe(parsed.path.rsplit("/", 1)[-1] or "asset")
            source_dir = safe(sources[0].split("/")[0] if sources else "unknown")
            dst = files / source_dir / name
            rec = download(url, dst)
            rec.update(original_url=original, source_files=sources, kind="expanded")
            attempts.append(rec)
            if rec.get("ok"):
                downloads.append(rec)
                # Different CI matrix values or architectures are distinct
                # artifacts; continue through every resolved URL.

        # If primary expansion failed, try source mirrors and Wayback.
        if not any(a.get("ok") for a in attempts):
            last_expanded = expanded[-1] if expanded else original
            for url in source_mirrors(last_expanded):
                parsed = urllib.parse.urlparse(url)
                dst = files / "ubuntu-pool" / safe(parsed.path.rsplit("/", 1)[-1])
                rec = download(url, dst)
                rec.update(original_url=original, source_files=sources, kind="ubuntu-mirror")
                attempts.append(rec)
                if rec.get("ok"):
                    downloads.append(rec)
                    break

        if not any(a.get("ok") for a in attempts) and "sourcegraph.com" in original:
            for snap in wayback_cdx(original):
                dst = files / "wayback" / safe(urllib.parse.urlparse(snap["archive_url"]).path.rsplit("/", 1)[-1] or "badge.svg")
                rec = download(snap["archive_url"], dst)
                rec.update(original_url=original, source_files=sources,
                           kind="wayback", wayback=snap)
                attempts.append(rec)
                if rec.get("ok"):
                    downloads.append(rec)
                    break

        report.append({
            "original_url": original,
            "sources": sources,
            "resolved_urls": expanded,
            "attempts": attempts,
            "ok": any(a.get("ok") for a in attempts),
        })

    save_json(out / "resolved-urls.json", report)
    save_json(out / "downloads.json", downloads)

    md = [
        "# iDock-Pro-Max 外部构建依赖与失效链接复核", "",
        f"- 生成时间：{datetime.now(timezone.utc).isoformat()}",
        f"- 原始失败 URL：{len(report)}",
        f"- 成功取得文件：{len(downloads)}",
        f"- 仍未取得：{sum(not x['ok'] for x in report)}", "",
        "## 明细", "",
        "| 原始 URL | 来源 | 结果 | 说明 |",
        "|---|---|---|---|",
    ]
    for item in report:
        last = item["attempts"][-1] if item["attempts"] else {}
        status = "OK" if item["ok"] else "FAILED"
        detail = last.get("error") or f"HTTP {last.get('http_status')} {last.get('content_type','')}"
        if item["ok"]:
            detail = f"saved {last.get('size')} bytes; {last.get('sha256','')[:16]}"
        md.append(
            f"| `{item['original_url']}` | "
            f"{', '.join('`'+s+'`' for s in item['sources'][:2])} | "
            f"{status} | {detail.replace('|', '/').replace(chr(10), ' ')[:500]} |"
        )
    md += [
        "", "## 说明", "",
        "- 这些地址主要是构建脚本中的第三方工具链、系统软件包、徽标或测试用保留域名，"
        "不是 GitHub Release 附件或 Issue 附件。",
        "- `vowifi-go.invalid` 是 RFC 2606 保留的不可解析测试域名；未伪造本地文件。",
        "- 对仍返回 403/404/503 的地址，已保留 HTTP 状态、响应体和错误记录。",
        "- 成功下载的文件按来源目录保存在 `files/`，并随本归档上传。",
    ]
    (out / "EXTERNAL-LINK-REPAIR.md").write_text("\n".join(md) + "\n", encoding="utf-8")

    archive = run_dir / "archive" / f"iDock-Pro-Max-external-build-assets-{out.name.split('-')[-1]}.tar.gz"
    with tarfile.open(archive, "w:gz") as tf:
        tf.add(out, arcname=out.name)

    sums = {archive.name: sha256(archive)}
    for p in [out / "EXTERNAL-LINK-REPAIR.md", out / "resolved-urls.json", out / "downloads.json"]:
        sums[p.name] = sha256(p)
    check = run_dir / "archive" / f"SHA256SUMS-EXTERNAL-{out.name.split('-')[-1]}.txt"
    check.write_text("\n".join(f"{h}  {n}" for n, h in sorted(sums.items())) + "\n", encoding="utf-8")

    # Copy human-readable report to chat deliverable folder.
    dest = Path(os.environ.get(
        "GOHIVE_REPORT_DEST",
        "/home/user/Doubao/chats/38463010726327298/iDock-Pro-Max-mirror-report"
    ))
    dest.mkdir(parents=True, exist_ok=True)
    for p in [out / "EXTERNAL-LINK-REPAIR.md", out / "resolved-urls.json",
              out / "downloads.json", archive, check]:
        shutil.copy2(p, dest / p.name)

    upload_cmd = [
        "gh", "release", "upload", args.release_tag, "--repo", "Xihuan520/iDock-Pro-Max",
        "--clobber", str(archive), str(out / "EXTERNAL-LINK-REPAIR.md"),
        str(out / "resolved-urls.json"), str(out / "downloads.json"), str(check),
    ]
    up = run(upload_cmd, timeout=3600)
    if up.returncode != 0:
        raise RuntimeError(up.stderr or up.stdout)

    print(json.dumps({
        "out": str(out), "archive": str(archive),
        "original": len(report), "downloads": len(downloads),
        "failed": sum(not x["ok"] for x in report),
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
