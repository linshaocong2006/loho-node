# LoHo Node v10.4.0

在空白 VPS 上部署一个 **VLESS + XHTTP（packet-up）+ REALITY** 节点和独立的 HTTPS 管理后台。每个用户只有一条导入链接和一个二维码。初始代理用户为 `ADMIN`，后台登录名默认为 `loho`，密码由安装者设置。

## 新服务器完整安装

使用 systemd 启动的 Debian 12 / 13 或 Ubuntu 22.04 / 24.04 / 26.04，支持 x86_64 和 aarch64。安装前请应用系统安全更新。检测到已有节点时，安装器会停止，保留原配置。

1. 把自有域名的 A 记录指向 VPS 公网 IPv4，关闭 CDN 代理，移除该域名的 AAAA 记录。
2. 放行 TCP 80 用于申请和续期证书，TCP 3000 用于节点，TCP 5000 用于后台。可以仅允许自己的管理 IP 访问后台。自定义端口时按实际选择放行。
3. 在服务器的 root SSH 终端执行下面一行。安装器会显示配置摘要，可选择开始安装、返回修改或退出。

```bash
apt-get update && apt-get install -y curl ca-certificates && curl -qfsSL --proto '=https' --proto-redir '=https' --retry 3 --connect-timeout 15 --max-time 120 https://raw.githubusercontent.com/linshaocong2006/loho-node/main/install.sh -o /root/loho-install.sh && bash /root/loho-install.sh
```

节点和后台共用自有域名。REALITY 目标是另一个支持 TLS 1.3 和 HTTP/2 的 HTTPS 站点，默认填写 `www.apple.com`。只填域名。安装器会检查目标的可用性，失败时可重新输入。

完成后访问 `https://你的域名:5000/node-view/`，在「用户管理」查看二维码。也可在服务器上用 `loho-node links` 查看当前用户链接。请勿公开链接、二维码或安装结果文件。

## 维护和安全

- `loho-node status` 查看服务、证书、采集与磁盘状态。用 `loho-node check --probe` 核验入口、登录保护和本机代理链路。外部设备可达性需从实际使用的网络测试。
- `install.sh` 下载固定提交中的完整包并核对 SHA-256。安装器再核对 [Xray-core v26.11.9](https://github.com/XTLS/Xray-core/releases/tag/v26.11.9) 的归档散列。旧版 `upgrade.sh` 仅供原有站点维护，不会将旧节点迁到本版本。
- 公网入口精确匹配目标 SNI，并将符合条件的流量送到仅监听本机的 REALITY 服务。无需开放任何内部端口。浏览器使用正确的 SNI 仍可回落到指定目标。根据 [REALITY 官方提示](https://xtls.github.io/config/transports/reality.html)，请避免选用共享 CDN 作为目标。安装时检查 [Cloudflare 已公布的网段](https://www.cloudflare.com/ips/)，无法涵盖所有 CDN 或后续 DNS 变更。
- Xray 以独立的低权限用户运行，服务和本机检查客户端默认关闭 MPTCP。按照 [Xray 安全更新说明](https://github.com/XTLS/Xray-core/releases/tag/v26.10.31)，请同时维护 Linux 内核安全补丁。安装器不会更换内核或重启 VPS。

[完整配置说明与维护命令](node-view-src/FRESH_README.txt)

## 验证安装包

在仓库根目录运行 `bash node-view-src/test_fresh_release.sh`，可离线检查包内容、安装问答、节点配置与链接。若已将官方归档中的 `xray` 和 `geoip.dat` 解压到同一目录，可把 xray 可执行文件路径作为参数，额外运行本机回环测试。测试不会安装服务或使用生产密钥。
