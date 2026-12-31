# iDock-Pro-Max 完整镜像归档

- 上游仓库：https://github.com/vicekang/iDock-Pro-Max
- 镜像仓库：https://github.com/Xihuan520/iDock-Pro-Max
- 归档生成时间：2026-12-31 20:05:18 UTC
- 上游默认分支：`main`
- 上游 HEAD：`677b9ac3527db0e0d5a8ba95d6180cb95cc5c958`
- 镜像归档 Release：https://github.com/Xihuan520/iDock-Pro-Max/releases/tag/mirror-archive-20270101-040057

## 已保留内容

- Git 提交总数（含全部可达引用）：**25**
- 分支：**5**；标签：**6**；PR 引用：**8**
- Issue：**0**；PR：**4**；评论、时间线、Review、Review 评论、改动文件和提交均已导出。
- 外部链接：**339**；成功下载的可识别附件：**48**；失败：**12**。
- Wiki：`上游无可用 Wiki 或已关闭`。
- GitHub Actions 运行记录、工作流定义和可取得的日志已保存。
- 归档 Release 包含 Git Bundle、源码包、完整元数据包、SHA256 校验和与机器可读验证报告。

## 目录

```text
mirror/github/           # 仓库、Release、标签、分支、Actions 等 API 元数据
mirror/issues/           # Issue 正文、评论和时间线
mirror/pulls/            # PR 正文、评论、Review、文件和提交
mirror/attachments/       # 可直接下载的图片、文档、压缩包和 Release 附件
mirror/wiki/             # Wiki Git 历史（如存在）
mirror/external-urls.json # 源码中提取的全部外部 URL
mirror/INDEX.md          # Issue/PR 总索引
mirror/scripts/          # 可复跑的自动化脚本
```

## 复跑与校验

```bash
python3 mirror/scripts/full_github_mirror.py \
  --up vicekang/iDock-Pro-Max --target Xihuan520/iDock-Pro-Max --repo iDock-Pro-Max \
  --run-root /home/user
sha256sum -c SHA256SUMS.txt
git bundle verify <bundle-file>
```

## 边界与失败记录

本镜像不在线创建或改写上游 Issue/PR；协作数据以 JSON、补丁和 Git 引用形式归档。
若附件因上游删除、签名过期、权限不足或第三方限流无法取得，会保留 URL、HTTP 错误和失败清单，不会伪造文件或删除既有归档。

### 本次抓取失败/不可用项

- `attachment:https://curl.se/windows/dl-$CURL_VERSION/curl-$CURL_VERSION-win64-mingw.zip`：cannot access local variable 'failed' where it is not associated with a value
- `attachment:https://curl.se/windows/dl-$CURL_VERSION/curl-$CURL_VERSION-win64a-mingw.zip`：cannot access local variable 'failed' where it is not associated with a value
- `attachment:https://dl.google.com/go/go${GO_VERSION}.linux-amd64.tar.gz`：cannot access local variable 'failed' where it is not associated with a value
- `attachment:https://launchpad.net/ubuntu/+archive/primary/+files/gir1.2-qmi-1.0_$QMI_VERSION.deb`：cannot access local variable 'failed' where it is not associated with a value
- `attachment:https://launchpad.net/ubuntu/+archive/primary/+files/libqmi-glib-dev_$QMI_VERSION.deb`：cannot access local variable 'failed' where it is not associated with a value
- `attachment:https://launchpad.net/ubuntu/+archive/primary/+files/libqmi-glib5_$QMI_VERSION.deb`：cannot access local variable 'failed' where it is not associated with a value
- `attachment:https://launchpad.net/ubuntu/+archive/primary/+files/libqmi-proxy_$QMI_VERSION.deb`：cannot access local variable 'failed' where it is not associated with a value
- `attachment:https://launchpad.net/ubuntu/+archive/primary/+files/libqmi-utils_$QMI_VERSION.deb`：cannot access local variable 'failed' where it is not associated with a value
- `attachment:https://sourcegraph.com/github.com/pion/rtcp/-/badge.svg`：cannot access local variable 'failed' where it is not associated with a value
- `attachment:https://sourcegraph.com/github.com/pion/rtp/-/badge.svg`：cannot access local variable 'failed' where it is not associated with a value
- `attachment:https://sourcegraph.com/github.com/pion/srtp/-/badge.svg`：cannot access local variable 'failed' where it is not associated with a value
- `attachment:https://vowifi-go.invalid/schemas/tracefixture-transcript-v1.json`：cannot access local variable 'failed' where it is not associated with a value

## 许可证

上游许可证：**NOASSERTION**；源码与历史的版权归属原作者，详见上游 `LICENSE`。

## 最终镜像提交

`0349fdd525b6c6d7fee76cd58cf6ac49eab74325`
