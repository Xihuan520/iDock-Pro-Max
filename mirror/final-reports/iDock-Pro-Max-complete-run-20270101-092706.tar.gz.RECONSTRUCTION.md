# iDock-Pro-Max 云主机完整运行目录分片归档

- 生成时间：2027-01-01T01:32:16.042197+00:00
- 原始归档：`iDock-Pro-Max-complete-run-20270101-092706.tar.gz`
- 原始大小：`2394976946` 字节（约 2.23 GiB）
- 原始 SHA-256：`ea486000837d0f815819ec974cc91bb6f82fa8e37db2fbab3428866f87687356`
- 逐文件清单：`MANIFEST-SHA256-20270101-092706.txt`
- 逐文件清单 SHA-256：`588e806782112f81c0a66ac82fa8123c6d8ba48528bdded92f5651e92370caf6`
- 分片数量：5
- GitHub Release：https://github.com/Xihuan520/iDock-Pro-Max/releases/tag/mirror-archive-20270101-040057

## 远端分片校验

| 文件 | 字节数 | SHA-256 |
|---|---:|---|
| `part-000` | `524288000` | `67d761f39239dbdf6e940e261b7b2d6da859a6177775a70978ebd7b2ba105886` |
| `part-001` | `524288000` | `83278f5621c9d3f04d98736ce3aeeddea7bb9867d990b3cb9989309d25bf5096` |
| `part-002` | `524288000` | `3aeeaa4b2e2574e8fe73ef4b8a361664fb94a0d5d6f01cde7fbe680aa379dfe2` |
| `part-003` | `524288000` | `5ce9cba0fc94ce36be103cbaa6f878f494f44c4e17bf0caa1b11bc70c755da6c` |
| `part-004` | `297824946` | `9443250c6098f2b7834bc888d6d18d232865c9d81c1831f80e7044c31948fa59` |

GitHub Release API 中各分片的 `digest` 与本地 SHA-256 比对结果：
**全部一致**。

```json
[]
```

## 下载、合并和校验

```bash
mkdir -p idock-restore && cd idock-restore
gh release download mirror-archive-20270101-040057 --repo Xihuan520/iDock-Pro-Max \
  --pattern 'part-*' --dir .
cat $(ls part-* | sort) > iDock-Pro-Max-complete-run-20270101-092706.tar.gz
sha256sum -c iDock-Pro-Max-complete-run-20270101-092706.tar.gz.sha256
mkdir -p extracted
tar -xzf iDock-Pro-Max-complete-run-20270101-092706.tar.gz -C extracted
```

如果需要单独核验分片：

```bash
sha256sum -c iDock-Pro-Max-complete-run-20270101-092706.tar.gz.parts-SHA256SUMS.txt
```

归档内容包含：完整 Git 裸仓库、工作树与 GitHub 元数据、PR/Issue/评论/补丁/附件、
外链修复证据、自动化脚本、日志、逐文件清单、聊天交付副本和 R4 最终复核报告。
原始完整 `.tar.gz` 超过 GitHub 单资产 2 GiB 限制，因此以 500 MiB 分片上传；
合并后的字节数和 SHA-256 已在本说明中固定。

第一次上传在 `part-001` 的请求上收到过临时 HTTP 503，但随后 GitHub API 显示
5 个分片均为 `uploaded`，且远端 digest 与本地一致；本说明保留该失败记录。
