<p align="center">
  <img src="docs/water-liorenna.png" width="100%" alt="Water Liorenna · 暮色下的山林与湖泊">
</p>

<div align="center">

**Water Liorenna · 服务器专用客户端整合包**

[![最新正式版](https://img.shields.io/github/v/release/yomua-cat/water-liorenna-pack?style=flat-square&label=Release&color=087e83)](https://github.com/yomua-cat/water-liorenna-pack/releases/latest)
![Minecraft 1.21.11](https://img.shields.io/badge/Minecraft-1.21.11-397849?style=flat-square)
![Fabric Loader 0.20.1](https://img.shields.io/badge/Fabric_Loader-0.20.1-365479?style=flat-square)
[![Modrinth mrpack](https://img.shields.io/badge/Modrinth-.mrpack-146c53?style=flat-square&logo=modrinth&logoColor=white)](https://modrinth.com/app)

🎮 服务器地址：`shenzhen.39network.cc`　｜　🗺️ **[打开 BlueMap 三维地图](http://shenzhen.39network.cc:8100/)**

**[下载最新版](https://github.com/yomua-cat/water-liorenna-pack/releases/latest)**　·　[安装指南](#安装指南)　·　[冒险体验](#冒险体验)　·　[自动更新](#自动更新)　·　[发行记录](https://github.com/yomua-cat/water-liorenna-pack/releases)

</div>

这套 Minecraft 客户端整合包专为 **Water Liorenna 服务器** 构建和优化。部分自研模组与服务器同步开发，专门用来改善服内体验。比如，**TownyXaero Client** 会在 Xaero 的小地图和世界地图上标出城镇领地，探索时抬眼就能看到边界。

## 安装指南

> [!TIP]
> **第一次游玩？** 在[最新发行页](https://github.com/yomua-cat/water-liorenna-pack/releases/latest)的 **Assets** 中，只需下载以 `.mrpack` 结尾的文件。两个 `.jar` 都不用单独安装。

1. **导入整合包**　在 [Modrinth App](https://modrinth.com/app) 或其他支持 `.mrpack` 的启动器中，选择刚下载的文件导入，无需解压。
2. **启动游戏**　等待启动器下载模组和资源包，选择 **Water Liorenna** 实例启动。
3. **进入服务器**　打开「多人游戏」，选择预置的 **Water Liorenna**。如果列表里没有这条记录，点击「添加服务器」，在服务器地址栏填入 `shenzhen.39network.cc`。

<details>
<summary><strong>已有旧实例？查看三个下载文件的用途</strong></summary>

| 发行附件 | 什么时候用 |
| :--- | :--- |
| `Water-Liorenna-版本号.mrpack` | 新建实例，包含默认配置和服务器列表。 |
| `water-liorenna-updater.jar` | 手动更新，或为旧实例安装 Maintenance，之后即可自动检查更新。 |
| `water-liorenna-maintenance-版本号.jar` | 负责后台检查更新的客户端模组，供整合包和更新器安装。 |

</details>

## 冒险体验

| 旅途中 | 整合包提供的功能 | 主要模组 |
| :--- | :--- | :--- |
| 🏔️ 远眺山海 | 显示远处地形，支持加载光影包 | Voxy、Sodium、Iris |
| 🧭 探索地图 | 用小地图辨认方向，打开世界地图查看走过的区域 | Xaero’s Minimap、Xaero’s World Map、XaeroPlus |
| 🎧 听声辨路 | 脚步声随脚下材质变化，周围环境影响声音的回响 | Presence Footsteps、Sound Physics Remastered |
| 💬 组队交流 | 在支持语音的服务器中与附近的玩家交谈 | Plasmo Voice |

[1.1.0](https://github.com/yomua-cat/water-liorenna-pack/releases/tag/v1.1.0) 针对 macOS Golden Gate 更新了自研的 Voxy macOS ARM64 兼容补丁（1.4.1）。整合包还包含 TownyXaero Client 0.1.0 和 Water Liorenna Maintenance 1.4.0。

## 自动更新

从 **1.0.1** 起，Maintenance 会在启动游戏时检查版本。发现新版后，更新器会等到游戏退出再更新文件，全程不弹窗。下次启动时即可使用更新后的内容。

| 实例中的内容 | 后台更新时如何处理 |
| :--- | :--- |
| 与上次官方版本一致的受管理文件 | 跟随新版更新或移除 |
| 你改过的受管理配置 | 保留本地修改 |
| 你主动删除的受管理配置 | 保持删除状态 |
| 你自行添加的非受管模组和资源包 | 原样保留 |
| 多人游戏服务器列表 | 仅新建实例时预置，后台更新不会覆盖 |

<details>
<summary><strong>如何查看更新结果？旧实例没有更新记录怎么办？</strong></summary>

打开实例目录中的 `water-liorenna-update/background.log` 查看后台更新日志。

更新器会用 `water-liorenna-update/state.tsv` 记录上一次的官方文件校验值。记录缺失或无法读取时，更新器会通过 [bootstrap.tsv](bootstrap.tsv) 识别旧实例。识别成功后立即更新；无法识别时，只补齐缺失文件，并为下次更新建立记录。

</details>
