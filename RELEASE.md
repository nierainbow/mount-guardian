# 发布流程 / Release Runbook

插件的"家"有两个：本仓库（源码与开发）和 [cage-plugins](https://github.com/Lee-xeo/cage-plugins) 市场仓库（分发）。本文件约定从改动到上架的完整流程。

## 日常开发

```bash
make test      # 端到端测试（临时目录，13 项检查）
make install   # 部署到本机 ~/.claude-cage/plugins/mount-guardian/ 并在工作台重载
```

改完代码先在 Cage 里人工验证（侧栏打开「映射守护」面板，确认状态正常）。

## 发布新版本

1. ** bump 版本**：修改 `plugin/plugin.json` 的 `version`（市场规则：文件变了版本号必须变）。
2. **提交源码**：

   ```bash
   git add -A && git commit -m "..."
   python3 scripts/github_sync.py "release: vX.Y.Z"   # 推送到 nierainbow/mount-guardian（走 API，无需 git 传输）
   ```

3. **更新市场仓库**（需要本机有 cage-plugins 检出，没有就 `gh api repos/Lee-xeo/cage-plugins/tarball/main` 下载解压）：

   ```bash
   export CAGE_PLUGINS_DIR=/path/to/cage-plugins
   export LIMA_HOME=/Volumes/RainData/Rainbow/.claude-cage/state/lima
   export LIMA_INSTANCE=claude-cage-worksp-9eba6c2a
   bash scripts/release-market.sh
   ```

   脚本会：跑测试 → 把插件同步进市场检出 → **在 Debian 环境里运行 build.py**（见下方"zlib 注意"）→ 把 `dist/` 与 `index.json` 拷回。

4. **提 PR**：在市场仓库 fork 上建分支提交（可用 Git Data API 单 commit 上传，参考本次 PR #30 的做法），按 PR 模板填写，附真实运行截图（脱敏：邮箱/本机路径/出口 IP），PR 描述里引用图片用 fork 的独立 assets 分支，不进插件目录。

## zlib 注意（重要）

`scripts/build.py` 对 dist 做 **gzip 字节级**比对，而 gzip 输出随 zlib 版本变化：macOS 自带 Python（zlib 1.2.x）打出的包与上游 CI（Linux，zlib 1.3.x）字节不同，会误报 "files changed but its version did not"。**务必在 Debian 环境里跑 build.py**（release-market.sh 已内置这一步），不要在 macOS 上直接跑。

## 定期检查

- 上游规范可能更新：关注 `Lee-xeo/Claude-Cage` 的 `docs/plugins.md` 与 `cage-plugins` 的 `scripts/build.py` 变更。
- 每次 Cage 升级后：重跑一次 `make test` + 在工作台确认插件正常加载（特别是清单字段的版本要求）。
