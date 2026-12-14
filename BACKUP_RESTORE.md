# 长远家训 · 备份与恢复手册

> 适用于 `changyuan-caishang` 项目（V2.0）。这份手册说明如何备份网站、如何回滚到历史版本，以及日常维护要注意什么。
> 最后更新：2026-12-14

---

## 一、项目基本信息

| 项目 | 内容 |
|---|---|
| GitHub 仓库 | `matchyang36-accp/changyuan-caishang` |
| 仓库地址 | https://github.com/matchyang36-accp/changyuan-caishang |
| 线上地址 | https://matchyang36-accp.github.io/changyuan-caishang/ |
| 默认分支 | `main` |
| 本地路径 | `D:\tencent\WorkBuddy\2026-12-13-19-06-16\changyuan-caishang` |
| 部署方式 | GitHub Pages（推送 `main` 后自动重新发布，通常几分钟内生效） |
| 数据说明 | 持仓为**演示数据**，非真实资产 |

### 仓库文件说明

| 文件 | 作用 |
|---|---|
| `index.html` | 主页面，含三个栏目（家训/财商/持仓），以及持仓离线快照 |
| `admin.html` | 访问统计后台页 |
| `holdings.json` | 持仓数据（演示数据），每日脚本自动更新 |
| `update_holdings.py` | 行情抓取脚本，三个数据源自动切换 |
| `.github/workflows/update-holdings.yml` | 定时任务配置（交易日 16:30 北京时间） |
| `BACKUP_RESTORE.md` | 本手册 |
| `.gitignore` | 忽略 Python 缓存文件 |

---

## 二、版本节点（回滚锚点）

每个阶段完成时都打了 tag，可以精确回退到任一节点：

| Tag | 对应版本 | 用途 |
|---|---|---|
| `v2.0-baseline` | 改版前的原始版本 | **终极回滚点**，回到一切改动之前 |
| `v2.0-stage0` | 阶段0：演示数据标注 | 回滚到仅标注演示数据的状态 |
| `v2.0-stage1` | 阶段1：家训解读 | 回滚到家训解读完成、财商未升级前 |
| `v2.0-stage2` | 阶段2：财商升级 | 回滚到负收益/通胀/对比功能完成后 |
| `v2.0-stage3` | 阶段3：持仓演示优化 | 回滚到持仓页优化完成后 |
| `v2.0-stage4` | 阶段4：本次收尾 | 当前最新版本 |

> 查看所有 tag：`git tag -l -n1`
> 查看某 tag 指向：`git rev-parse --short <tag名>`

---

## 三、日常备份

网站的所有内容都在 GitHub 仓库里，**GitHub 本身就是主备份**。建议再做一份本地副本，双保险。

### 方法 A：整仓库克隆（推荐，最完整）

在一个新目录执行：

```bash
git clone https://github.com/matchyang36-accp/changyuan-caishang.git
```

这会拿到全部文件和完整提交历史。以后要更新这份备份，进入目录执行：

```bash
git pull
```

### 方法 B：下载当前文件（最简单，不含历史）

打开 https://github.com/matchyang36-accp/changyuan-caishang ，点绿色按钮「Code」→「Download ZIP」，解压即可。缺点是不含 Git 历史，无法回滚。

### 方法 C：单独备份关键数据

如果只想备份持仓数据，下载这个文件即可：

```
https://raw.githubusercontent.com/matchyang36-accp/changyuan-caishang/main/holdings.json
```

---

## 四、回滚操作

> ⚠️ 回滚会覆盖当前线上内容，操作前先确认要回到哪个版本。所有回滚都以 tag 为目标。

### 场景 1：彻底回到改版前的原始版本

适用于"新版本整体不对，想全部撤销"。

```bash
# 1. 进入本地仓库
cd D:\tencent\WorkBuddy\2026-12-13-19-06-16\changyuan-caishang

# 2. 确认当前状态干净（有改动先处理）
git status

# 3. 基于基线 tag 创建一个回滚分支（不直接改 main，更安全）
git checkout -b rollback-to-baseline v2.0-baseline

# 4. 确认内容无误后，强制推送到 main
git push origin rollback-to-baseline:main --force
```

推送后 GitHub Pages 会自动重新发布，几分钟后线上即恢复为原始版本。

### 场景 2：只回退某一个阶段

适用于"阶段2没问题，但阶段3改坏了，想退回阶段2"。

```bash
# 退回阶段2完成时的状态
git checkout -b rollback-to-stage2 v2.0-stage2
git push origin rollback-to-stage2:main --force
```

把 `v2.0-stage2` 换成你想要的任意 tag 即可。

### 场景 3：只想恢复某一个文件

适用于"只是 index.html 改坏了，其他都不动"。

```bash
# 从基线 tag 取出原始 index.html，覆盖当前文件
git checkout v2.0-baseline -- index.html

# 提交并推送
git add index.html
git commit -m "恢复 index.html 到基线版本"
git push origin main
```

对 `holdings.json`、`admin.html` 等文件同理，把文件名换掉即可。

### 场景 4：撤销最近一次提交（改动还在本地）

适用于"刚推送的提交想撤回"，用 GitHub 网页操作最安全：

1. 打开仓库的 Actions 页面
2. 找到对应的提交记录，用 `git revert` 生成反向提交（不改写历史）：
   ```bash
   git revert <提交号>
   git push origin main
   ```

---

## 五、数据备份与自动更新

### 持仓数据（`holdings.json`）

- 数据是**演示数据**，每天由定时任务自动更新现价、盈亏、收益率
- 脚本同时更新 `index.html` 里的离线快照，两者保持一致
- 抓取失败时**保留原数据不覆盖**，不会清空或写坏

### 自动更新脚本（`update_holdings.py`）

- 数据源按 **东方财富 → 腾讯财经 → 新浪财经** 顺序自动切换，每个源内部重试 2 次
- 三个源全部失败时，GitHub Actions 会自动开一个 Issue 告警（不重复开，已有则追加评论）
- 交易日（周一至周五）北京时间 16:30 自动运行；也可手动触发

### 手动跑一次更新（本地）

```bash
cd D:\tencent\WorkBuddy\2026-12-13-19-06-16\changyuan-caishang
python update_holdings.py
```

### 手动触发云端更新

```bash
gh workflow run "每日更新持仓行情" --repo matchyang36-accp/changyuan-caishang
```

---

## 六、常见问题排查

### Q：本地 `git pull` 报 SSL / TLS 握手失败

A：这是本机网络偶发问题，不影响线上。可稍后重试；急用时可改用 GitHub 接口读取文件内容：

```bash
# 读取远程文件（base64 解码）
gh api repos/matchyang36-accp/changyuan-caishang/contents/holdings.json?ref=main --jq '.content' | base64 -d
```

### Q：推送后线上没更新

A：GitHub Pages 部署有延迟，通常几分钟。可检查部署状态：

```bash
gh api repos/matchyang36-accp/changyuan-caishang/pages/builds/latest --jq '{status:.status, error:.error.message}'
```

`status` 为 `built` 即部署成功；`building`/`pending` 时耐心等待；短时间多次推送可能导致排队，属正常。

### Q：Pages 状态显示 `errored`

A：多为多个部署短时间内排队造成的临时状态，等最新一次构建完成通常自动恢复。若持续 errored，检查最近一次构建的错误信息。

### Q：忘记了当前线上是哪个版本

A：对比线上和 tag：

```bash
# 线上最新提交
gh api repos/matchyang36-accp/changyuan-caishang/commits/main --jq '.sha[0:7]'
# 各 tag 指向
git log --oneline --decorate -10
```

---

## 七、维护原则（V2.0）

1. **一次只改一处**，改完立即验证、提交、推送。
2. **大改动前先打 tag**，方便精确回退。
3. **持仓始终是演示数据**，不要在其中填入真实家庭资产。
4. **九条家训原文不动**，新增内容一律作为独立解读。
5. **计算器公式改动要做回归测试**，确保原有结果不变。

V2.1 待办（本轮不实施，见方案文档）：家族故事、成长记录、私密相册、长期资料管理等——这些涉及真实隐私，需要新建带身份认证的私密区后再做。
