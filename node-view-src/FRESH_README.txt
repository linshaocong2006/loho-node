LoHo 完整一键部署 10.4.0

在空白 VPS 的 root 终端执行以下一行即可从 GitHub 安装。
  apt-get update && apt-get install -y curl ca-certificates && curl -qfsSL --proto '=https' --proto-redir '=https' --retry 3 --connect-timeout 15 --max-time 120 https://raw.githubusercontent.com/linshaocong2006/loho-node/main/install.sh -o /root/loho-install.sh && bash /root/loho-install.sh
如果已手动上传完整安装包，执行 sudo bash /root/loho-node-onekey.sh。

支持范围：Debian 12、13；Ubuntu 22.04、24.04、26.04；x86_64 / aarch64；systemd。
这不是重装系统的工具，也不是已有节点的覆盖升级工具。
部署一个 VLESS + XHTTP(packet-up) + REALITY 节点（默认 TCP3000），以及独立的 Nginx HTTPS 面板（默认 TCP5000）。
节点与面板共用安装时填写的连接域名。面板证书由 Certbot 自动续期。
仅创建 ADMIN 一个代理用户，后续在用户管理网页新增、改名或删除。
节点账号用于代理连接，与网站登录账号独立设置。
包含当前仪表盘、连接历史、用户管理、通知、系统状态、登录设备管理。
支持记住设备30天；记录保留7天。不包含已放弃的 HTTP 内容采集。

安装前将节点域名的 A 记录指向服务器公网 IPv4。此版本需要移除该域名的 AAAA 记录。
使用普通 DNS 解析，不经 CDN 代理；域名每次安装时手动输入。
节点和面板对外端口可在安装时修改。TCP80 用于申请及续期面板证书。
REALITY 目标域名是供握手使用的 HTTPS 站点，默认为 www.apple.com。自定义时只填写域名，不带 https://、端口或路径。
目标需从 VPS 通过公网 TCP443 连接，支持 TLS 1.3 / HTTP/2，并与节点域名不同。
安装器不会关闭防火墙、修改 SSH 或重装内核；服务商安全组和主机防火墙须允许 TCP80 和所选 HTTPS、REALITY 端口。
证书申请默认跳过联系邮箱。到期监测不依赖证书机构邮件。
公网只提供一个代理节点。REALITY 后端只监听 127.0.0.1，公网入口只放行与目标完全一致的 TLS SNI，其他域名、无 SNI 及非 TLS 请求均拒绝。入口通过本机 PROXY protocol v2 保留来源地址，防护转发不计入用户连接历史。
安装时拒绝解析到 Cloudflare 已公布共享代理网段的目标（网段核对日期 2026-12-16），建议选择非共享 CDN 目标。此检查不能识别所有 CDN，也不能保证未来 DNS 记录不变。
SNI 过滤限制了借用其他域名转发流量的路径。同 SNI 的普通 TLS 访问仍可回落到目标网站。请保留流量监控并自行设置带宽告警。
每次新装独立生成密钥和非空 shortId。保留 TLS 证书校验，未启用 FinalMask 或 CA 证书固定。
Xray 服务和本机检查客户端显式关闭 Go 默认 MPTCP。请及时应用系统内核安全更新，本脚本不会替换内核或重启服务器。
客户端需支持 VLESS + XHTTP + REALITY。v2rayN/v2rayNG 使用兼容版本的 Xray 核心。

输入：域名、面板端口[5000]、网站用户名[loho]、密码、REALITY 端口[3000]和目标域名[www.apple.com]。
面板选用 3000 时，REALITY 默认使用 3001。
输入校验失败时会提示并重新询问当前项。两次密码不一致时重新输入并确认密码。REALITY 目标的连通性检查失败时可更换目标，已填写的其他设置会保留。
可选开启系统自带BBR；默认不修改。仅检测到内核支持时应用独立sysctl文件。
填写后核对安装摘要，输入 1 开始安装、2 返回修改、3 退出。返回修改时回车保留当前值，密码不会显示。
缺少 Python 3 的系统会先询问是否安装 Python 3，以便启动配置问答。
安装结束后：
  面板 https://你的域名:5000/node-view/
  sudo cat /root/loho-node-install.txt
ADMIN 的专属链接保存在上述 root 私有文件内，二维码可在登录后的用户管理页面查看。
密码以散列保存，不保留明文。不要公开导入链接、二维码或安装结果文件。

维护命令（安装完成后才可用）：
  sudo loho-node status            检查服务、采集、证书及续期任务
  sudo loho-node check             检查Xray/Nginx配置及本机TLS网页登录保护
  sudo loho-node check --probe     实测 REALITY 代理链路
  sudo loho-node reset-password    修改网站密码，原记住设备会失效
  sudo loho-node renew-test        运行证书续期演练，不签发生产证书
  sudo loho-node links             查看当前用户的导入链接
初始安装结果文件仅是快照，新增/改名/删除后用网页或 links 命令读取当前配置。
安装器本身：--help / --check / --preflight / --extract-source DIR。
--check 只核验内置代码和资源，不能代替在目标VPS实际安装。

维护机制：Certbot定时自动续期，成功后检查并reload Nginx，Xray无需因续期重启。
日志每日或达到20MiB时轮换，最多保留7份；单独每小时检查轮换条件。
轮换使用本机Xray LoggerService重开日志，不通过重启节点切断现有连接。
独立的维护任务定期检查续期、证书过期时间、采集异常与磁盘余量；系统状态页显示结果。
ntfy功能初始关闭；到网页填入服务和主题后才能收到通知。
通知规则支持多选用户，每个用户独立计算冷却与无连接间隔；已有单用户规则自动兼容。
页头保留四个主菜单，圆形账号头像菜单集中系统状态、登录设备与退出登录；状态集中为紧凑一行。
在系统状态页的外观设置中切换深浅主题，浏览器记住选择。
手机客户端入口：/node-view/client.html。手机使用底部导航，iPad 使用侧栏和横屏用户分栏。
iPad 在 Safari 添加到主屏幕即可独立窗口使用；安卓 APK 首次输入服务器地址。
客户端沿用网站登录与通知服务；离线不缓存账号配置或连接记录。
配置和服务状态失败会自动停止本次新装并清理本次创建的应用文件；系统依赖与证书保留。
不提供用户操作的版本回退命令。已有生产节点会被拒绝覆盖。

内核固定 Xray 26.11.9，使用官方 Release，安装前核对内置SHA256。
Nginx/OpenSSL/Certbot采用发行版软件包；不编译旧版OpenSSL、不跳过下载证书校验。
支持系统版本是适配范围；实际全新VPS安装由你执行，不能把本地模拟验证当作每个发行版的实机验证。
安装后仍须从电脑/手机导入链接，确认外网至该服务器的实际可达性。
GitHub 仓库中的 install.sh 下载并校验新装包。旧版 upgrade.sh 属于旧站点维护流程，新装 REALITY 请使用 install.sh。

参考：
  https://github.com/wulabing/xray_docker （SNI 入口过滤参考）
  https://xtls.github.io/en/config/transports/reality.html
  https://github.com/XTLS/Xray-core/releases/tag/v26.11.9
  https://xtls.github.io/config/transports/splithttp.html
  https://eff-certbot.readthedocs.io/en/stable/using.html
二维码qrcode与图标授权：见 vendor/qrcode-LICENSE.txt 和 IDENTITY_NOTICES.txt。

安全核对资料（2026-12-16）：
  https://xtls.github.io/config/transports/reality.html
  https://github.com/XTLS/Xray-core/security/advisories/GHSA-5wf9-h793-w73c
  https://github.com/XTLS/Xray-core/releases/tag/v26.10.31
  https://www.cloudflare.com/ips/
  https://telegra.ph/DMIT-August-26-Network-Security-Bulletin-08-29
GHSA-5wf9-h793-w73c 的特定 CA 固定 / 缺少 serverName 配置在 Xray >=26.7.11 修复；本部署不使用该配置。不能把此公告等同于 REALITY 私钥泄漏或任意远程入侵。
