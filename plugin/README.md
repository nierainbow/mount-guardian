# Mount Guardian · 映射守护

[English](#english) | 中文

> 监控共享项目文件夹的健康状态；对**你显式授权**的项目，在映射在线时镜像其 git 元数据到本地，掉线断链时可从镜像恢复。

---

## 中文

### 解决什么问题

共享项目文件夹是按需挂载的：重启、断连之后映射可能悄悄消失。目录骨架还在，但 `.git` 已不可达——依赖 git 元数据解析的工具会集体失灵，且故障表现隐蔽（列表为空、代理不可见）。

Mount Guardian 把这件事分成了三层授权，每层都由你决定：

| 层 | 什么行为 | 谁授权 |
| --- | --- | --- |
| **看护（默认）** | 只读监控所有共享目录的挂载与 git 状态，面板展示 | 安装即生效，零风险 |
| **镜像** | 把授权项目的 `.git` 复制到本地镜像目录 | 你在设置里逐项目声明 |
| **恢复** | 掉线断链时从镜像回填，恢复 git 解析 | 声明项目 **并且** 显式开启恢复开关（默认关） |

共享目录本身由应用管理——插件永远不会替你共享或卸载任何目录。

### 安装与使用

插件市场搜索 Mount Guardian 安装，侧栏出现「Mount Guardian」页面。后台每 5 分钟（可调）自动巡检一次，无需配置。

**页面**：顶部状态灯（绿=全部正常 / 蓝=映射离线镜像兜底 / 红=存在断链）、每个项目的卡片（共享在线 / git 状态 / 镜像时间 / 是否已授权 / 是否处于恢复态）、底部三个操作按钮：

- **刷新**：立即重新检查
- **同步镜像**：立即同步所有已授权项目的镜像
- **恢复**：对"已授权 + 离线 + git 断链"的项目从镜像恢复（会先弹确认框）
- **释放**：撤销恢复——把恢复进去的元数据移到一旁（带日期保留），让目录恢复为空、便于从宿主机重新共享

### MCP 工具

| 工具 | 作用 |
| --- | --- |
| `mount_health` | 报告每个项目的挂载/git/镜像状态与整体结论（ok / degraded / broken） |
| `mount_mirror_sync` | 同步已授权项目的镜像；未授权项目会被拒绝 |
| `mount_heal` | 从镜像恢复；校验镜像来源与目标完全一致，映射在线时拒绝执行，原元数据永不删除 |
| `mount_release` | 撤销一次恢复，为重新共享腾出空目录 |

**给 Agent 的建议**：依赖共享项目文件夹的工作开始前先调 `mount_health`；`broken` 时调 `mount_heal` 并确认 `healed: true` 再继续；`degraded` 状态下只读可用但文件可能是镜像快照；永远不要试图自己挂载/卸载共享目录。

### 设置

| 设置 | 默认 | 说明 |
| --- | --- | --- |
| Auto mirror | 开 | 镜像**已授权**项目（未授权项目永远不会被复制） |
| Auto heal | **关** | 允许自动恢复；开启前请理解后果（见下） |
| Check interval | 300 秒 | 巡检间隔 |
| Mirror projects (JSON) | 空 | 授权列表：`[{"name":"my-app","path":"/共享/路径"}]`；留空 = 纯看护 |
| Catalog command (JSON) | 空 | 可选：某个能报告工作区目录计数的外部命令 |

### 安全模型

- **零权限声明、零网络**：全部操作在环境内完成。
- **镜像身份唯一**：镜像按"项目完整路径的哈希"命名，两个同名不同路径的仓库互不干扰；恢复前校验镜像记录的来源路径与目标完全一致。
- **恢复无删除**：新副本先在旁边完整就位（staging 校验通过）才切换；原有 `.git` 移到带日期的保留名，永不 `rm -rf`。
- **写保护**：映射在线（或探测不可达）时恢复一律拒绝；`.git` 是符号链接或文件（worktree/子模块）时拒绝处理。
- **可撤销**：只有本工具恢复过的目录才能被"释放"，释放也是移动而非删除。

### 已知限制

- worktree / 子模块式 `.git`（文件而非目录）不支持镜像，会明确报告原因。
- 恢复会在（当前离线的）目录骨架里放置 `.git` 副本。若之后从宿主机**重新共享**该目录，请先在面板执行"释放"，否则共享可能因目录非空而失败。
- 挂载点探测有 5 秒超时：网络严重卡顿时按离线处理（安全方向）。

## English

### What it does

Shared project folders are mounted on demand and can silently vanish after a
restart. The folder skeleton stays, but its `.git` metadata becomes
unreachable and tools that resolve it fail in confusing ways.

Mount Guardian splits this into three authorization layers:

| Layer | Behavior | Authorized by |
| --- | --- | --- |
| **Watch (default)** | Read-only health reporting for every shared folder | Install, zero risk |
| **Mirror** | Copy an authorized project's `.git` into a local mirror | You list the project in the settings |
| **Restore** | Refill git metadata from the mirror after a drop | Listing the project **and** enabling healing (off by default) |

Sharing itself stays with the app: the plugin never shares or unshares anything.

### Page and tools

The sidebar page shows an overall light plus one card per project (shared /
git / mirror / authorized / restored) and four actions: Refresh, Sync mirrors,
Restore (with a confirmation dialog), and Release (undo a restore, keeping the
copy under a dated name so the folder can be re-shared empty).

MCP tools: `mount_health`, `mount_mirror_sync`, `mount_heal`, `mount_release`.

**For agents**: call `mount_health` before work that depends on a shared
folder; when it reports broken, call `mount_heal` and continue only after
`healed: true`; in degraded state read-only work is fine but files may be a
mirror snapshot; never attempt to mount or unshare folders yourself.

### Safety

- No permissions declared, no network, environment-local only.
- Mirror identity is a hash of the full project path — same-named repos never
  collide; a restore verifies the mirror's recorded source matches the target.
- Restores stage a complete copy, verify it, then switch; the previous
  metadata is moved aside under a dated name — never deleted, no `rm -rf`.
- Restores refuse to run while a mapping is live or unreachable, and refuse
  symlink or file-style `.git` (worktree/submodule) checkouts.
- Only folders this tool restored can be released; release moves, not deletes.

### Known limits

- Worktree/submodule `.git` files are not mirrored (reported, not crashed).
- A restore places a copy inside the (currently unshared) folder; run
  Release before re-sharing that folder from the host, or sharing may fail
  because the folder is no longer empty.
- Reachability probes use a 5s timeout; a badly stalled network is treated
  as offline (the safe direction).
