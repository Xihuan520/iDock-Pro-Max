# iDock-Pro-Max 外部构建依赖与失效链接复核

- 生成时间：2026-12-31T20:14:19.765162+00:00
- 原始失败 URL：12
- 成功取得文件：2
- 仍未取得：11

## 明细

| 原始 URL | 来源 | 结果 | 说明 |
|---|---|---|---|
| `https://curl.se/windows/dl-$CURL_VERSION/curl-$CURL_VERSION-win64-mingw.zip` | `Sources/CEuiccCore/Vendor/lpac/.github/scripts/functions.sh` | FAILED | HTTP 404 text/html |
| `https://curl.se/windows/dl-$CURL_VERSION/curl-$CURL_VERSION-win64a-mingw.zip` | `Sources/CEuiccCore/Vendor/lpac/.github/scripts/functions.sh` | FAILED | HTTP 404 text/html |
| `https://dl.google.com/go/go${GO_VERSION}.linux-amd64.tar.gz` | `ThirdParty/vowifi-go/vendor/github.com/pion/randutil/.travis.yml` | OK | saved 123550266 bytes; 08df79b46b0adf49 |
| `https://launchpad.net/ubuntu/+archive/primary/+files/gir1.2-qmi-1.0_$QMI_VERSION.deb` | `Sources/CEuiccCore/Vendor/lpac/.github/scripts/setup-qmi.sh` | FAILED | HTTP 404 text/html; charset=iso-8859-1 |
| `https://launchpad.net/ubuntu/+archive/primary/+files/libqmi-glib-dev_$QMI_VERSION.deb` | `Sources/CEuiccCore/Vendor/lpac/.github/scripts/setup-qmi.sh` | FAILED | HTTP 404 text/html; charset=iso-8859-1 |
| `https://launchpad.net/ubuntu/+archive/primary/+files/libqmi-glib5_$QMI_VERSION.deb` | `Sources/CEuiccCore/Vendor/lpac/.github/scripts/setup-qmi.sh` | FAILED | HTTP 404 text/html; charset=iso-8859-1 |
| `https://launchpad.net/ubuntu/+archive/primary/+files/libqmi-proxy_$QMI_VERSION.deb` | `Sources/CEuiccCore/Vendor/lpac/.github/scripts/setup-qmi.sh` | FAILED | HTTP 404 text/html; charset=iso-8859-1 |
| `https://launchpad.net/ubuntu/+archive/primary/+files/libqmi-utils_$QMI_VERSION.deb` | `Sources/CEuiccCore/Vendor/lpac/.github/scripts/setup-qmi.sh` | FAILED | HTTP 404 text/html; charset=iso-8859-1 |
| `https://sourcegraph.com/github.com/pion/rtcp/-/badge.svg` | `ThirdParty/vowifi-go/vendor/github.com/pion/rtcp/README.md` | FAILED | HTTP 403 text/html; charset=UTF-8 |
| `https://sourcegraph.com/github.com/pion/rtp/-/badge.svg` | `ThirdParty/vowifi-go/vendor/github.com/pion/rtp/README.md` | FAILED | HTTP 403 text/html; charset=UTF-8 |
| `https://sourcegraph.com/github.com/pion/srtp/-/badge.svg` | `ThirdParty/vowifi-go/vendor/github.com/pion/srtp/v3/README.md` | FAILED | HTTP 403 text/html; charset=UTF-8 |
| `https://vowifi-go.invalid/schemas/tracefixture-transcript-v1.json` | `ThirdParty/vowifi-go/internal/tracefixture/transcript.go` | FAILED | curl: (6) Could not resolve host: vowifi-go.invalid curl: (6) Could not resolve host: vowifi-go.invalid curl: (6) Could not resolve host: vowifi-go.invalid curl: (6) Could not resolve host: vowifi-go.invalid  |

## 说明

- 这些地址主要是构建脚本中的第三方工具链、系统软件包、徽标或测试用保留域名，不是 GitHub Release 附件或 Issue 附件。
- `vowifi-go.invalid` 是 RFC 2606 保留的不可解析测试域名；未伪造本地文件。
- 对仍返回 403/404/503 的地址，已保留 HTTP 状态、响应体和错误记录。
- 成功下载的文件按来源目录保存在 `files/`，并随本归档上传。
