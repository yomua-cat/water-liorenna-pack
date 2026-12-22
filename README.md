<p align="center">
  <img src="docs/water-liorenna.png" width="100%" alt="Water Liorenna · 苍白森林与雾中的湖泊">
</p>

<div align="center">

**Water Liorenna · Minecraft 1.21.11 克苏鲁题材 MMORPG**

*地图能告诉你谁拥有这片土地，却不会告诉你地底沉睡着什么。*

[![最新正式版](https://img.shields.io/github/v/release/yomua-cat/water-liorenna-pack?style=flat-square&label=Release&color=087e83)](https://github.com/yomua-cat/water-liorenna-pack/releases/latest)
![Minecraft 1.21.11](https://img.shields.io/badge/Minecraft-1.21.11-397849?style=flat-square)
![Fabric Loader 0.20.1](https://img.shields.io/badge/Fabric_Loader-0.20.1-365479?style=flat-square)
[![Modrinth mrpack](https://img.shields.io/badge/Modrinth-.mrpack-146c53?style=flat-square&logo=modrinth&logoColor=white)](https://modrinth.com/app)

🎮 服务器地址：`shenzhen.39network.cc`　｜　🗺️ **[打开 BlueMap 三维地图](http://shenzhen.39network.cc:8100/)**

**[下载最新版](https://github.com/yomua-cat/water-liorenna-pack/releases/latest)**　·　[安装指南](#安装指南)　·　[冒险体验](#冒险体验)　·　[自动更新](#自动更新)　·　[发行记录](https://github.com/yomua-cat/water-liorenna-pack/releases)

</div>

这套客户端整合包专为 **Water Liorenna 服务器** 构建和优化。

> [!IMPORTANT]
> **入服要求**：你必须已购买正版 **Minecraft: Java 版**，并使用 **Water Liorenna 客户端整合包** 进入服务器。

## 安装指南

> [!TIP]
> **第一次游玩？** 在[最新发行页](https://github.com/yomua-cat/water-liorenna-pack/releases/latest)的 **Assets** 中，只需下载以 `.mrpack` 结尾的文件。整合包已包含 Maintenance，无需单独下载更新器。

> [!IMPORTANT]
> **Punchy Moves 需要手动安装。** 受原作者的分发授权限制，Water Liorenna 的 GitHub 发行包无法将该模组自动安装到游戏实例中。整合包已预置该模组的镜头、表情和按键配置。
>
> 如需使用第三人称动作和表情，请先导入整合包，确保游戏已关闭，再打开 **Water Liorenna 实例文件夹**：
>
> 1. 从 [Modrinth 下载 Punchy! Moves（Minecraft 1.21.11 · Fabric）](https://modrinth.com/mod/punchymoves/versions?g=1.21.11&l=fabric)，将 `.jar` 文件放入 `mods` 文件夹。
> 2. 下载配套的 [Fluid & Foolish 动画资源包](https://modrinth.com/resourcepack/fluid-foolish)，将 `.zip` 文件放入 `resourcepacks` 文件夹，无需解压。启动游戏后，在「选项 → 资源包」中启用它。

1. **导入整合包**　在 [Modrinth App](https://modrinth.com/app) 或其他支持 `.mrpack` 的启动器中，选择刚下载的文件导入，无需解压。
2. **启动游戏**　使用已购买 Minecraft: Java 版的账号登录启动器，等待模组和资源包下载完成后，启动 **Water Liorenna** 实例。
3. **进入服务器**　打开「多人游戏」，选择预置的 **Water Liorenna**。如果列表里没有这条记录，点击「添加服务器」，在服务器地址栏填入 `shenzhen.39network.cc`。

默认按键为 <kbd>X</kbd> 快速施法、<kbd>Z</kbd> 不义游戏、<kbd>M</kbd> 世界地图。

**1.2.1 和 1.3.0 共用一次按键调整。** 尚未应用过预设的旧实例会在更新后首次启动时覆盖一次对应的按键。已在 1.2.1 完成调整的玩家不会再次被覆盖。原文件会备份到 `water-liorenna-update/keybinds-1.2.1/`。之后可在「选项 → 控制 → 按键绑定」中重新改键，后续启动和常规更新会保留你的设置。

### 旧实例修复

> [!IMPORTANT]
> **1.1.1 首次启动提示 IMBlocker 版本不兼容时，请手动修复一次。** 此时游戏会在自动更新启动前退出。1.1.0 及更早版本也需要手动修复一次。

1. 完全退出游戏，从[最新发行页](https://github.com/yomua-cat/water-liorenna-pack/releases/latest)下载 `water-liorenna-maintenance-版本号.jar`，保存在下载目录。
2. 用 Java 21 打开这个文件，点击「选择文件夹」，选择原实例中同时包含 `mods` 和 `config` 的目录。
3. 点击「修复并更新」，确认目录。看到「更新完成」后再启动游戏。无需重新导入整合包。请勿把下载的 JAR 与旧版一起放进 `mods`。

如果双击没有打开窗口，可在下载目录运行 `java -jar water-liorenna-maintenance-1.4.5.jar`。如果下载的是后续版本，替换成实际文件名即可。

## 冒险体验

### 🏘️ 在地图上看清城镇边界

Towny 自带的文字地图用字符表示地块，想看清领地的形状，还得对照自己的位置辨认。我们为 Xaero 开发了 **TownyXaero Client**，把领地范围直接叠加在小地图和世界地图上。赶路时看一眼小地图就能辨认附近的边界，规划路线时则可以打开世界地图查看整片领地。

### 🌌 探索与组队

| 旅途中 | 整合包提供的功能 | 主要模组 |
| :--- | :--- | :--- |
| 🏔️ 远眺山海 | 显示远处地形，支持加载光影包 | Voxy、Sodium、Iris |
| 🧭 探索地图 | 用小地图辨认方向，打开世界地图查看走过的区域 | Xaero’s Minimap、Xaero’s World Map、XaeroPlus |
| 🎧 听声辨路 | 脚步声随脚下材质变化，周围环境影响声音的回响 | Presence Footsteps、Sound Physics Remastered |
| 💬 组队交流 | 在支持语音的服务器中与附近的玩家交谈 | Plasmo Voice |

Water Liorenna 兼容模组集中处理整合包中的输入法和 Voxy 等兼容性问题。

### 🎨 资源包恢复

遇到「资源包重载失败」时，回到菜单，选择「恢复默认并重载」。Water Liorenna Resource Recovery 会按整合包的默认顺序启用可用的资源包，跳过缺失、校验不符或不兼容的文件。选择「取消」会保留游戏回退后的设置。

如果补齐了文件，点击恢复时会重新检查。若恢复仍然失败，客户端会停止重试。可在 `logs/latest.log` 中搜索「跳过资源包」，查看具体文件和原因。

## 自动更新

从整合包 **1.1.1** 起，**Water Liorenna Maintenance** 集成了自动检查和手动修复功能。启动游戏时，Maintenance 会在后台检查版本。发现新版后，更新器会等到游戏退出再更新文件，全程不弹窗。下次启动时即可使用更新后的内容。

从 **1.3.1** 起，更新检查和 GitHub 文件下载优先使用 GitHub，失败时自动尝试深圳服务器镜像。Modrinth 文件保持原下载来源。无法自动更新时，可下载发行页中的 `water-liorenna-maintenance-版本号.jar`，在游戏关闭后选择原实例进行修复；Maintenance 已包含更新检查和手动修复功能，无需另行下载 updater。若 GitHub 完全无法访问，请向管理员获取 Maintenance JAR。镜像部署与限额见[维护说明](docs/update-mirror.md)。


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
