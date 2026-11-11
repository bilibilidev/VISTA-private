# RRSI + VISTA 使用文档

本文档对应当前分支：

```text
feature/rrsi-vista-integration
```

本分支只做代码融合，没有启动实验，也没有合并到 `main`。

---

## 1. 论文与代码对照

### 1.1 RRSI 核心

RRSI 论文的核心是 **harness 级递归自改进**，不是模型微调。论文 Sec. 2 定义
agent = policy + harness；Sec. 3 定义 proposal-side 和 selection-side 正则化。

| 论文内容 | 代码位置 | 作用 |
|---|---|---|
| Agent / harness / Evaluate | `rrsi/domain.py` | `Domain` 适配接口：任务集、run、score、trace、smoke、critic、guards |
| 经验分数 S 与 token 成本 C | `rrsi/evaluate.py` | `TaskResult`、`EvalResult`、`aggregate`；missing trial 计 0 |
| 超参数 T/k/m/b/δ/β | `rrsi/config.py` | `RRSIConfig` 和 `rrsi.json` 加载 |
| 一轮 Algorithm 1 + 2 | `rrsi/loop.py` | baseline、round、候选 draft/screen/evaluate/select、接受后 fast-forward |
| 候选隔离与 git worktree | `rrsi/gitops.py` | 每个候选独立 worktree/branch，接受后更新 `evolve/<domain>` |
| 证据历史、credit、stall、prune | `rrsi/history.py` | edit history、tried set、stall flag、prune set |
| 退火编辑预算 b_t | `rrsi/schedule.py` | 论文 Eq. (4) |
| 候选生成 | `rrsi/propose.py` | proposer；结构化 edit tags |
| Analyze / digester | `rrsi/analyst.py`、`rrsi/digester.py` | 失败模式、成功习惯、跨轮反馈 |
| 泄漏筛查 | `rrsi/critic.py` | 通用 + domain 正则 denylist，再交给 LLM critic |
| 选择规则 | `rrsi/selection.py` | noise floor、cost rule、novelty、guards、argmax |
| δ 校准 | `rrsi/calibrate.py` | baseline 的噪声带 |
| 组件 tag / novelty | `rrsi/components.py` | `prompt/control_flow/config/...` 标签归一化 |
| 搜索角色 LLM 客户端 | `rrsi/llm.py` | 默认 Anthropic Vertex；本分支增加 DeepSeek Anthropic-compatible 入口 |
| CLI 与顺序 driver | `rrsi.py`、`rrsi/driver.py` | baseline/calibrate/round/run/status 等 |

### 1.2 VISTA 核心

VISTA 论文里的 harness 对应这些文件：

| VISTA 组件 | 代码位置 |
|---|---|
| ARC3 游戏控制器：动作合法性、状态、关卡、rollback、日志 | `src/vista/benchmarks/arc3/claude/controller.py`（Claude/DSH 共用）；`src/vista/benchmarks/arc3/codex/controller.py`（Codex 版本） |
| 游戏 MCP 工具：play/inspect/read_pixels/history/guide/working | `src/vista/benchmarks/arc3/claude/tools.py`、`src/vista/benchmarks/arc3/codex/tools.py` |
| MCP host 与 action gate | `src/vista/backends/claude/mcp_host.py` |
| MCP stdio bridge | `src/vista/backends/claude/mcp_bridge.py` |
| Claude Code backend | `src/vista/backends/claude/runner.py`、`provider.py`、`lifecycle.py`、`compact_hook.py` |
| Codex CLI backend | `src/vista/backends/codex/runner.py`、`provider.py`、`lifecycle.py` |
| DSH backend | `src/vista/backends/dsh/runner.py` |
| Claude/DeepSeek ARC3 入口 | `src/vista/benchmarks/arc3/claude/harness.py` |
| Codex ARC3 入口 | `src/vista/benchmarks/arc3/codex/harness.py` |
| DSH ARC3 入口 / resume | `src/vista/benchmarks/arc3/dsh/harness.py` |
| 通用任务 runtime / session / recovery | `src/vista/core/runtime.py`、`session.py`、`player.py`、`dispatcher.py` |
| 系统 prompt | `src/vista/core/prompts/`、`src/vista/benchmarks/arc3/claude/prompt.md`、`src/vista/benchmarks/arc3/codex/prompt.md` |
| 视觉帧渲染 | `src/vista/benchmarks/arc3/render.py` |
| run 目录、scorecard、环境加载 | `src/vista/benchmarks/arc3/run.py` |
| 后端注册 / CLI | `src/vista/benchmarks/arc3/profile.py`、`src/vista/cli.py` |

### 1.3 本分支新增的融合代码

| 文件 | 作用 |
|---|---|
| `rrsi/`、`rrsi.py` | vendored RRSI core / CLI（Apache-2.0） |
| `domains/arc3/adapter.py` | VISTA ↔ RRSI `Domain` 适配器 |
| `domains/arc3/rrsi.json` | pilot 实验配置 |
| `domains/arc3/SKILL.md` | harness 宪法：允许/禁止改什么 |
| `domains/arc3/PATTERNS.md` | 可复用模式和 anti-pattern |
| `domains/arc3/README.md` | 简版集成说明 |
| `rrsi/llm.py` | 增加 DeepSeek Anthropic-compatible 搜索角色客户端 |
| `pyproject.toml` | 新增可选依赖 `[rrsi]`（`anthropic`） |

之前已经在私人仓库 main 上的 DeepSeek/DSH 工作包括：

- `src/vista/backends/dsh/`
- `src/vista/benchmarks/arc3/dsh/`
- `src/vista/backends/codex/provider.py`
- `scripts/run_route_a.sh`、`run_codex_deepseek.sh`、`run_dsh_deepseek.sh`
- `scripts/run_full_experiment.py`、`run_full_experiment_at_1200.sh`
- `.devcontainer/`

---

## 2. 实验配置在哪里

### RRSI pilot

主配置：

```text
domains/arc3/rrsi.json
```

当前 pilot：

```text
backend:              dsh
model:                deepseek-flash
effort:               max
max_steps:            0        # 0 = 不限制动作数，跑到 WIN 或超时
timeout:              7200     # 每局 2 小时，是唯一的墙钟保护
parallel_games:       3        # 每个候选内同时跑几个游戏（DSH only）
max_invalid_retries:  10
evolve_ids:           6 games
heldout_ids:          6 games
T:                    5
k:                    1
m:                    2
```

`delta` 是 provisional（0.10）。正式搜索前应先：

```bash
.venv/bin/python rrsi.py --domain arc3 baseline
.venv/bin/python rrsi.py --domain arc3 calibrate
```

### RRSI 的 VISTA 适配

```text
domains/arc3/adapter.py
```

它负责：

- 用候选 worktree 的 `src/vista` 启动游戏；
- 固定 DSH + DeepSeek；
- 从 `manifest.json` / `scorecard_summary` 取官方 score；
- 从 DSH `status/step_end` 取 token；
- 从 `action_log.jsonl`、`GUIDE.md`、`WORKING.md` 生成 trace；
- critic 泄漏规则；
- component 信号；
- 非补偿 guard。

### 全量 3×25 实验（和 RRSI 不是同一个东西）

```text
scripts/run_full_experiment.py
scripts/run_full_experiment_at_1200.sh
```

这是之前写的 3 backend × 25 games 的 baseline 编排器，不经过 RRSI。

---

## 3. 分支与仓库

当前私人仓库：

```text
https://github.com/bilibilidev/VISTA-private
```

分支：

| 分支 | 内容 |
|---|---|
| `feature/rrsi-vista-integration` | 当前 RRSI + VISTA 融合分支；未合并 main |
| `feature/dsh-deepseek-experiment` | DeepSeek/DSH 实验分支，私人仓库 main 的内容 |
| `main` | 本地原始 main |

查看当前分支：

```bash
git branch --show-current
```

切换到融合分支：

```bash
git switch feature/rrsi-vista-integration
```

切回 DeepSeek/DSH 分支：

```bash
git switch feature/dsh-deepseek-experiment
```

切回原始 main：

```bash
git switch main
```

更新融合分支：

```bash
git switch feature/rrsi-vista-integration
git pull private feature/rrsi-vista-integration
```

推送融合分支：

```bash
git push private
```

远程：

```text
private  https://github.com/bilibilidev/VISTA-private.git
origin   https://github.com/joshhhhhan/VISTA.git   # upstream，不要 push
```

---

## 4. 在本机 Terminal 还是 VS Code 的 Docker 终端执行？

### 推荐：本机 macOS Terminal

对于 **RRSI + DSH + DeepSeek**，推荐在本机 Terminal 执行：

```bash
cd /Users/binglinli/Documents/VISTA-main
git switch feature/rrsi-vista-integration
```

原因：

- VISTA 的 Python harness 直接在本机运行；
- DSH 安装在 `~/.local/share/deepseek-harness/...`，是本地 Node；
- `.env`、ARC API、DSH 二进制都在本机；
- 不需要 Docker，不受 Docker VM 8 GiB 限制；
- RRSI 的 git worktree 和 candidate 运行路径也都在本机。

### VS Code Dev Container

VSCode 的 Dev Container 是 linux/amd64 的 `vista-dev` 环境，适合：

- 在 Linux x86_64 下编辑/运行 VISTA Python 代码；
- 使用 `/opt/vista-venv/bin/python`；
- 查看项目根目录 `/workspaces/VISTA-main`。

进入方式：

1. VS Code 打开 `/Users/binglinli/Documents/VISTA-main`
2. Command Palette：`Dev Containers: Reopen in Container`
3. 等 `.devcontainer/Dockerfile` 构建完成
4. 使用 `Terminal > New Terminal`，终端会在容器内，cwd 为 `/workspaces/VISTA-main`

但当前 devcontainer **没有**：

- Node 24 / DSH；
- Docker socket（不能从容器里启动 Claude/Codex 的 sibling 容器）；
- `~/.local/share/deepseek-harness`。

所以：

| 任务 | 推荐位置 |
|---|---|
| 编辑代码 / Python 静态检查 | VSCode Dev Container 或本机 Terminal |
| RRSI + DSH + DeepSeek 搜索 | **本机 macOS Terminal** |
| Claude Code / Codex Docker player | **本机 macOS Terminal**（需要 Docker Desktop） |
| 全量 3×25 实验 | **本机 macOS Terminal** |
| 仅运行纯 Python 单元测试 | 两边都可以（但当前 venv 没装 pytest） |

如果一定要在 devcontainer 内跑 RRSI/DSH，需要额外改 `.devcontainer`：

- 安装 Node 24 + DSH；
- 把 Docker socket 挂进容器；
- 把 DSH 目录和 `.env` 以只读/受控方式挂载；
- 配置 `ARC3_*` 环境变量。

当前分支没有做这些改动。

---

## 5. 启动项目

### 5.1 本机 Terminal

```bash
cd /Users/binglinli/Documents/VISTA-main
git switch feature/rrsi-vista-integration
.venv/bin/python --version
```

安装 RRSI 可选依赖：

```bash
.venv/bin/pip install -e ".[rrsi]"
```

检查 RRSI 能加载 ARC3 domain（不运行游戏、不调用 API）：

```bash
.venv/bin/python - <<'PY'
from pathlib import Path
from rrsi.domain import load_domain
d = load_domain("arc3")
print(d.name, d.harness_path)
print(d.harness_dir(Path.cwd()))
print(d.evolve_ids())
print(d.heldout_ids())
print(d.smoke_ids())
PY
```

预期：

```text
arc3 ../../src/vista
/Users/binglinli/Documents/VISTA-main/src/vista
['cd82', 'ft09', 'sb26', 'r11l', 'sc25', 'tn36']
['lp85', 's5i5', 'su15', 'tr87', 'ar25', 'g50t']
['cd82']
```

查看 RRSI CLI：

```bash
.venv/bin/python rrsi.py --help
```

### 5.2 VS Code Dev Container

1. VS Code 打开项目根目录。
2. `Dev Containers: Reopen in Container`。
3. 容器内终端：

```bash
cd /workspaces/VISTA-main
/opt/vista-venv/bin/python --version
```

如果只做 Python 编辑/检查，可以在容器内运行 `.venv/bin/python` 对应的检查；但 RRSI + DSH 建议回本机 Terminal。

---

## 6. 以后如何运行 RRSI（当前不要执行）

以下命令都会调用 ARC/DeepSeek 并消耗额度。本分支没有执行过。

```bash
cd /Users/binglinli/Documents/VISTA-main
git switch feature/rrsi-vista-integration

# 1. liveness：1 个游戏，极短预算
.venv/bin/python rrsi.py --domain arc3 smoke

# 2. baseline H0：6 个 evolve 游戏
.venv/bin/python rrsi.py --domain arc3 baseline

# 3. 估噪声带 delta
.venv/bin/python rrsi.py --domain arc3 calibrate

# 4. 5 轮搜索
.venv/bin/python rrsi.py --domain arc3 run

# 5. 查看 frontier/history
.venv/bin/python rrsi.py --domain arc3 status

# 6. held-out 评估（需要已有 frontier）
.venv/bin/python rrsi.py --domain arc3 heldout --label final
```

输出目录：

```text
runs/arc3/
  frontier.json
  history.jsonl
  jobs/
  r0/
  r1/
  ...
```

`runs/` 已被 `.gitignore` 忽略。

### 6.1 断点续跑

中断后不要新建目录、不要加 `--force`，直接重跑同一条命令即可。三层恢复：

| 层级 | 行为 | 依据 |
|---|---|---|
| 单局游戏 | 从 `action_log.jsonl` 回放后继续，不重开 | `domains/arc3/adapter.py` 的 `_unfinished_run` + VISTA `--resume-from` |
| 单个 trial | 已有官方 scorecard 结果的 trial 直接复用 | `_scorable_run` / `evaluate` |
| 整轮 round | 已提交候选复用 `prep.json`，已测量候选复用 `eval.json` | `rrsi/loop.py` |
| 整个 run | 已结算的 round 跳过，未结算的继续 | `rrsi/driver.py` |

推荐用包装脚本，它会加载 `.env` 并自动跳过已完成的 baseline：

```bash
scripts/rrsi_arc3.sh run        # 续跑：没有 baseline 就先做，然后跑完未结算的轮次
scripts/rrsi_arc3.sh status     # 看 frontier / history
scripts/rrsi_arc3.sh stop       # 当前轮结束后停止（写 runs/arc3/STOP）
scripts/rrsi_arc3.sh clear-stop # 解除停止
```

`baseline` 默认在 `runs/arc3/frontier.json` 已存在时跳过；确实要重做才加 `--force`：

```bash
scripts/rrsi_arc3.sh baseline --force
```

单局续跑的判断逻辑：

1. 如果 trial 目录里有**带官方 scorecard 结果**的 run，直接复用；
2. 否则找最新的、`action_log.jsonl` 非空的 run，调用 VISTA `--resume-from`；
3. VISTA 在本地回放该日志、校验最终帧 SHA-256，一致才继续；
4. 同一 checkpoint 连续失败两次后，自动改为重开新局，避免死循环。

续跑记录写在 `runs/arc3/jobs/<job>/<task>/trial_XX/resume.json`。

注意：

- 续跑仍受每局 `timeout`（当前 7200 秒）限制，计时从本次进程启动重新开始；
- 若中断发生在 `402` 或网络故障，先确认 ARC 与 DeepSeek 都可达再续跑；
- 不要删除 `runs/arc3/jobs/`，否则单局续跑无从恢复。

---

## 7. 以后如何运行全量 3×25 baseline（当前不要执行）

这是另一条实验线，不经过 RRSI：

```bash
cd /Users/binglinli/Documents/VISTA-main
git switch feature/dsh-deepseek-experiment

# 立即启动
VISTA_EXPERIMENT_GAME_WORKERS=4 \
scripts/run_full_experiment_at_1200.sh --run-now
```

或者：

```bash
.venv/bin/python scripts/run_full_experiment.py \
  --backends codex,claude,dsh \
  --game-workers 4 \
  --parallel-backends
```

注意：

- 这会调用 ARC/DeepSeek，消耗大量额度；
- Claude/Codex 会启动 linux/amd64 Docker 容器；
- 本机 Docker VM 只有约 8 GiB，不建议盲目把 `--game-workers` 开到 25；
- `GAME_OVER` 的 scorecard state 是粘滞的，最终 observation 状态要单独看；
- 当前批次如果遇到 `402 Insufficient Balance`，充值后再 resume。

---

## 8. 安全与实验有效性

RRSI 的 critic / guard 已经约束：

- 不能按游戏 ID、关卡、像素坐标写死；
- 不能读取 `environment_files/`、`runs/`、scorecard；
- 不能绕过 `GameController.play` / MCP bridge；
- 不能改 action budget、timeout、retry、scorecard/评分；
- 不能删除 `inspect` / `read_pixels` / `history`；
- 不能改 backend/provider/credential。

如果人工修改 harness，也要遵守 `domains/arc3/SKILL.md` 和
`domains/arc3/PATTERNS.md`。

---

## 9. 许可

- VISTA：MIT；
- vendored RRSI core：Apache-2.0，见 `rrsi/LICENSE`。

RRSI 原始项目：https://github.com/google-research/rrsi
