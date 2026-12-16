Water Liorenna 更新镜像的部署与维护说明

GitHub 是更新的主来源。整合包 1.3.1 内的 Maintenance 1.4.5 已实现先请求 GitHub，再在连接、状态码、清单解析或文件 SHA-512 校验失败时尝试镜像。整合包 1.3.0 包含 Maintenance 1.4.4，首次获取 1.3.1 仍依赖 GitHub，可在访问困难时由玩家手动运行新版独立更新器。

镜像地址为 `https://shenzhen.39network.cc:8101/water-liorenna-pack/`。端口可通过服务的 `--port` 修改，客户端内置地址也需要同步修改。镜像每 5 分钟从官方 GitHub Pages 清单同步一次，仅缓存清单中属于本整合包 GitHub 仓库或 GitHub Release 的文件。Modrinth 文件保留原下载来源。镜像不接收玩家上传，不提供代理转发、目录浏览或整包历史归档下载。

| 已部署设置 | 当前值与作用 |
| --- | --- |
| 总下载速率 | 2 MiB/s，所有下载共享同一个限速器 |
| 同时连接 | 总计 8 个，每个 IP 最多 2 个，包含 TLS 握手中的连接 |
| 请求频率 | 每个 IP 每分钟最多 600 次 GET/HEAD |
| 每日额度 | 北京时间每天 5 GiB 响应正文，使用量与下载预留量写入磁盘，重启继续计算 |
| 历史文件 | 保留至少 7 天，并始终保留最近 3 份快照及其引用文件 |
| 日志 | 单份最多 5 MiB，保留当前文件与 4 份轮转文件 |
| 同步中断 | 保留上次完整快照，超过一小时未成功核对上游时拒绝提供清单 |
| 下载完整性 | 同步和客户端安装均检查 SHA-512，下载成功后再替换 |

这些数值是初始运维设置，可通过脚本参数修改。限额统计应用层响应正文，TLS、HTTP 头、网络重传等仍产生额外流量。下载中途断开时保守计入已尝试发送的数据，异常退出时保守计入尚未完成的预留量。并发达到上限时直接关闭新连接，额度或请求频率超限时返回错误，让客户端尝试另一来源。多人共用同一公网 IP 时也共用该 IP 的限制。

服务要求 HTTPS 与请求头中的共享访问凭证。客户端使用专用证书信任配置并校验服务器主机名，镜像请求不跟随重定向，凭证不会发给 GitHub 或 Modrinth。当前证书为自签名证书，浏览器不会自动信任它，客户端已内置对应证书。证书私钥仅保留在服务器。共享凭证可以从发行 JAR 中提取，它用于阻止无凭证的随意访问，无法证明请求者的玩家身份。运营商是否限流仍取决于实际流量及其规则。

部署前创建专用目录、TLS 证书与权限为 600 的访问凭证文件，然后运行一次同步。

```sh
/usr/bin/python3 mirror-updates.py --root ./data --sync-only
```

确认同步成功后启动 HTTPS 服务。

```sh
/usr/bin/python3 mirror-updates.py --root ./data --port 8101 \
  --cert ./tls/server.pem --key ./tls/server.key \
  --token-file ./access.token --log-file ./logs/mirror.log
```

深圳服务器使用现有 macOS 用户的 LaunchAgent 托管，服务名为 `com.waterliorenna.update-mirror`，目录为 `~/water-liorenna-mirror`。与现有游戏服、BlueMap 和 8123 资源包服务分别运行。LaunchAgent 随该用户的登录会话运行并在进程退出后重启，服务器整机重启后仍需要该用户建立登录会话。

```sh
launchctl print gui/$(id -u)/com.waterliorenna.update-mirror
launchctl kickstart -k gui/$(id -u)/com.waterliorenna.update-mirror
tail -n 30 ~/water-liorenna-mirror/logs/mirror.log
cat ~/water-liorenna-mirror/data/traffic.json
```

需要停服时卸载本服务的 LaunchAgent。客户端会继续先请求 GitHub，镜像不可用会记录在实例的后台更新日志中。

```sh
launchctl bootout gui/$(id -u) ~/Library/LaunchAgents/com.waterliorenna.update-mirror.plist
```

更新脚本前保留原文件，先在临时端口测试，再替换并重启本服务。手动同步和后台同步使用同一文件锁，避免同时切换快照。中断同步的临时目录满一天后自动清理。单次同步失败不会切换现有快照，客户端也拒绝低于本地已记录版本的清单。需要真正回滚客户端时应发布更高版本的修复包。证书或凭证轮换需要先规划客户端迁移，避免让已发行客户端失去访问能力，GitHub 始终保留为主来源。

本地离线检查使用 `python3 -B scripts/test_mirror.py -v`，覆盖 TLS、认证、请求路径、额度、限速、重启、并发连接释放、同步失败和历史保留。公网验证应使用内置信任证书与凭证读取清单并下载一个哈希文件，不应使用跳过证书校验的方式代替验证。
