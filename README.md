# 三国杀终端版

![原创水墨封面，江上薄雾与临江布牌的谋士](docs/assets/cover.jpg)

在终端打一局三国题材的身份卡牌游戏。选武将、用手牌和技能推进回合，按主公、忠臣、反贼或内奸的目标争取胜利。支持 **2–8 人单机身份局**、**三档 AI**、**键盘练习局**和 **破围挑战**。

[下载三平台正式版](https://github.com/Nevergoodstudy/sanguosha-zhongduanban/releases/latest) · [新手指南](docs/playing.md) · [战报与续局](#战报与续局) · [更新记录](CHANGELOG.md)

## 快速开始

### 下载独立运行包

独立包无需安装 Python。下载与你的系统对应的文件和 `SHA256SUMS.txt`，在终端进入文件所在目录运行。[三平台正式版](https://github.com/Nevergoodstudy/sanguosha-zhongduanban/releases/latest)

| 平台 | 文件 | 启动方式 |
| --- | --- | --- |
| Apple Silicon Mac | `sanguosha-5.0.0-macos-arm64` | `chmod +x sanguosha-5.0.0-macos-arm64`，然后运行 `./sanguosha-5.0.0-macos-arm64` |
| Windows x64 | `sanguosha-5.0.0-windows-amd64.exe` | 在 Windows Terminal 的 PowerShell 中运行 `.\sanguosha-5.0.0-windows-amd64.exe` |
| Linux x64 | `sanguosha-5.0.0-linux-amd64` | `chmod +x sanguosha-5.0.0-linux-amd64`，然后运行 `./sanguosha-5.0.0-linux-amd64` |

在 macOS 或 Linux 用 `shasum -a 256 文件名`，在 Windows PowerShell 用 `Get-FileHash -Algorithm SHA256 文件名`。将结果与 `SHA256SUMS.txt` 中对应的一行比较。运行程序时可加 `--version` 查看版本。[5.0.0 发行说明](https://github.com/Nevergoodstudy/sanguosha-zhongduanban/releases/tag/v5.0.0)

### 从源码运行

使用 Python 3.10 或更高版本及 UTF-8 终端。macOS、Windows、Linux 均可使用源码方式。

```sh
git clone https://github.com/Nevergoodstudy/sanguosha-zhongduanban.git
cd sanguosha-zhongduanban
python -m pip install .
sanguosha
```

## 第一局怎么打

建议使用至少 80 列、24 行的终端。阅读规则或选择技能时，出牌倒计时暂停，回到牌桌后继续。

在主菜单按 `3` 进入 **练习局**，或用 `↑`、`↓` 选择后按 `Enter`。固定起手会依次带你体验出「杀」、选目标、弃牌、用「闪」响应和对局结算。打完可打开最近战报，或者立即重开。

![练习局实际界面，显示回合阶段、甘宁的状态、手牌和操作提示](docs/assets/gameplay.png)

| 按键 | 操作 |
|---|---|
| `1`–`9`、`0` | 选择对应顺序的手牌，`0` 选择第十张 |
| `Tab`、`Shift+Tab` | 在卡牌、目标和按钮间移动焦点 |
| `Enter` | 确认当前选项 |
| `Esc` | 取消目标选择或拒绝常用响应 |
| `E` | 结束出牌 |
| `H` | 查看规则 |
| `S` | 依次查看其他席位 |
| `Q`、`Ctrl+Q` | 退出对局 |

熟悉操作后选 **开始新游戏**，设置玩家数、AI 难度和身份偏好。标准身份局支持延时锦囊判定、装备与攻击距离、连锁「无懈可击」和濒死救援。规则和示例指令见[新手指南](docs/playing.md)。

从主菜单选 **破围挑战**，从四个势力的候选武将中选一名，在第 6 轮结束前击败两名 AI。

## 战报与续局

**战报**。结算后可从主菜单的「历史战报」选择已保存的对局。命令行可导出和重读最近一局的战报。

```sh
sanguosha --latest-report > report.json
sanguosha --replay report.json
```

<details>
<summary>查看实际战报截图</summary>

![完成两轮练习局后的战报，包括获胜方、游戏版本和逐回合记录](docs/assets/match-report.png)

</details>

**切换版本**。v4 无法读取部分 v5 战报。升级前请备份 `match_history.json`，并用 `SANGUOSHA_DATA_HOME` 为两个版本指定不同目录。[数据目录与兼容性](docs/playing.md#数据目录与兼容性)

**本地续局**。身份局和破围挑战在回合开始前自动保存。主菜单的「继续本地对局」恢复最近一局。练习局可通过启动参数指定存档。[保存和恢复命令](docs/playing.md#保存与恢复本地对局)

## 📖 游戏规则

### 身份与胜利条件

| 身份 | 胜利条件 |
|------|----------|
| 👑 主公 | 消灭所有反贼和内奸 |
| 忠臣 | 保护主公获胜 |
| 反贼 | 消灭主公 |
| 内奸 | 最后存活 |

### 回合流程

1. **准备阶段** — 触发准备阶段技能（观星等）
2. **判定阶段** — 处理判定区延时锦囊（后放先判）
3. **摸牌阶段** — 从牌堆摸 2 张牌
4. **出牌阶段** — 使用手牌和技能（每回合限 1 张杀，特殊情况除外）
5. **弃牌阶段** — 手牌超过体力值须弃牌
6. **结束阶段** — 触发结束阶段技能

## 🃏 卡牌一览

### 基本牌
杀、火杀🔥、雷杀⚡、闪、桃、酒🍺

### 锦囊牌
决斗、南蛮入侵、万箭齐发、无中生有、过河拆桥、顺手牵羊、借刀杀人、桃园结义、无懈可击、铁索连环🔗、乐不思蜀、兵粮寸断、闪电

### 装备牌
- **武器**：诸葛连弩(1)、寒冰剑(2)、古锭刀(2)、青龙偃月刀(3)、丈八蛇矛(3)、贯石斧(3)、方天画戟(4)、朱雀羽扇(4)、麒麟弓(5)
- **防具**：八卦阵、仁王盾、藤甲🌿、白银狮子
- **坐骑**：赤兔(-1)、大宛(-1)、紫骍(-1)、的卢(+1)、爪黄飞电(+1)、绝影(+1)

丈八蛇矛、贯石斧、麒麟弓、方天画戟和寒冰剑目前提供攻击距离。[装备实现清单](docs/CARD_COVERAGE.md#装备牌-equipment-cards)

## 武将和技能（27 名）

下列技能按武将数据列出。实际触发时机和已验证的交互见[新手指南](docs/playing.md#技能和救援)和[卡牌覆盖表](docs/CARD_COVERAGE.md)。

**蜀**：刘备(仁德/激将)、界关羽(武圣/整军)、界赵云(龙胆/蓄势)、张飞(咆哮)、诸葛亮(观星/空城)、马超(马术/铁骑)、黄月英(集智/奇才)、黄忠(烈弓)、魏延(狂骨)、徐庶(推心/祤福)

**魏**：曹操(奸雄/护驾)、司马懿(反馈/鬼才)、夏侯惇(刚烈)、界张辽(突袭)、徐晃(断粮)、曹仁(据守)、夏侯渊(神速)

**吴**：孙权(制衡/救援)、周瑜(英姿/反间)、大乔(国色/流离)、吕蒙(克己)、甘宁(奇袭)、黄盖(苦肉)、孙尚香(结姻/枭姬)

**群**：吕布(无双)、华佗(青囊/急救)、貂蝉(离间/闭月)

## 开发与验证

| 路径 | 内容 |
|---|---|
| `game/`、`data/` | 回合、卡牌、技能、武将和战报 |
| `ui/textual_ui/`、`i18n/` | Textual 界面、中英文翻译 |
| `ai/` | 本地 AI 策略 |
| `tests/`、`tools/` | 回归、打包和冒烟验证 |

```sh
python -m pip install ".[dev]"
python -m pytest tests/ --randomly-seed=42
python -m mypy game/ ai/ ui/ main.py logging_config.py tools/
ruff check main.py logging_config.py tools/
ruff format --check main.py logging_config.py tools/
```

在目标平台使用 Python 3.14.10 构建。下面的示例适用于 Apple Silicon，最后一条命令检查架构、签名、标准身份局启动、完整练习局和破围挑战存档。

```sh
python -m pip install -r requirements-release.txt
python -m pip install --no-deps --no-build-isolation ".[build]"
python build.py --name sanguosha-offline-macos-arm64
python tools/macos_smoke.py dist/sanguosha-offline-macos-arm64
```

构建脚本保留已有同名成品。用 `--output-dir` 指定新目录或用 `--name` 更换名称。为 Python 发行包安装 `build` 后运行 `pyproject-build`。

发布工作流按固定依赖版本构建，为每个附件记录提交、环境、依赖版本和 SHA-256，并生成三平台共用的 `SHA256SUMS.txt`。运行 `python -m tools.profiling` 可记录固定种子八人局的耗时和 Python 分配峰值。macOS 冒烟检查会输出启动至主菜单的耗时。

查阅对应版本的发行页面可获取文件清单和验证范围。[主分支 CI](https://github.com/Nevergoodstudy/sanguosha-zhongduanban/actions/workflows/ci.yml?query=branch%3Amain) · [4.0.0 历史验收记录](docs/research/phase-1-3-candidate.md)

欢迎通过 Issue 提交反馈。涉及对局行为时，可以附上系统版本、复现步骤和相关战报。[贡献指南](CONTRIBUTING.md) · [提交 Issue](https://github.com/Nevergoodstudy/sanguosha-zhongduanban/issues/new)

## 文档

- [Mac 改进计划与验收](docs/macos-improvement-plan.md)
- [项目审查报告](docs/project-review-2026-11-24.md)
- [开发与调研资料](docs/research/README.md)
- [项目架构](ARCHITECTURE.md)
- [更新记录](CHANGELOG.md)

## 项目声明

这是独立的社区项目。项目元数据沿用 MIT 声明，现有仓库未提供独立的 LICENSE 文件。三国杀为游卡桌游的商标。

封面为原创生成插画。练习局与战报图片由实际运行的 Textual 界面导出。
