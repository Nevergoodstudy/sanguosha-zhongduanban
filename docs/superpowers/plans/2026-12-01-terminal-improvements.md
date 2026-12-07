# 三国杀终端版改进执行计划

2026 年 12 月 1 日。基线为公开仓库 `Nevergoodstudy/sanguosha-zhongduanban` 的 `924e3eb`，正式包为 4.0.0，发布附件由 `32b9026` 构建。改动在本地分支 `codex/terminal-improvements` 交付。计划覆盖已确认缺陷、旧计划的剩余验收，以及本地源码与公开仓库的差异。

行数为生产代码、测试和文档的合计估算。验收以具体行为和证据为准。

| 优先级 | 改动批次 | 预计文件和范围 | 验收 |
|---|---|---|---|
| 高 | 装备和主菜单小修复 | `game/equipment_system.py`、`tests/test_equipment_effects.py`、`i18n/{zh_CN,en_US}.json`，约 30–50 行 | 正常出牌入口用八卦阵替换白银狮子时回 1 点体力，旧牌只弃一次，直接卸装和满血行为保持正确。中英文主菜单去掉固定错误版本号。 |
| 高 | 依赖兼容与 CI | `pyproject.toml`、`.github/workflows/ci.yml`、`README.md`，约 30–60 行 | 用实测最低支持版本修正 Textual 和 websockets 声明。最低版本组合能从菜单完成练习，并用真实本机 WebSocket 完成双人对局和恢复待处理请求。CI 阻断不兼容组合。 |
| 高 | 战报写入可靠性和回放 | `game/match_history.py`、`main.py`、`game/replay.py`、`tests/test_match_history.py`、`tests/test_replay_cli.py`，约 140–240 行 | 序列化跨进程的读取、合并、替换操作。两个进程同时保存不同 ID 时两份战报都存在，同一 ID 更新保留现有语义，坏历史保留。损坏 JSON、旧存档、gzip 回放通过 CLI 返回有用错误或正常播放，覆盖有效文件兼容性。 |
| 高 | 战报指标与续局 | `game/{engine,match_history,practice_checkpoint,save_system}.py`、`ui/textual_ui/screens/{main_menu,game_play,game_over}.py`、对应战报及存档测试、`docs/playing.md`，约 220–400 行 | 从结构化结算填充时长、出牌、伤害与击杀，用同一局日志和 JSON 互证，恢复旧存档时历史仍可读。设计普通身份局回合边界续局及历史选择入口，验证同种子连续运行与恢复等价、旧练习存档可恢复。 |
| 高 | LAN 与 Docker | `main.py`、`net/{client,server}.py`、`game/config.py`、`Dockerfile`、`docker-compose.yml`、`docs/{playing,tls_setup}.md`、联机集成测试，约 150–280 行 | 使用相同的受支持配置入口启动容器，连接上限实际生效，默认只发布宿主机回环地址。正式客户端接受明确的 `wss://` 地址并验证证书。以容器健康检查、本机加密连接和现有回环对局回归验收。公网服务另行定义交付范围。 |
| 中 | 规则、内容与 AI 视图 | `game/{actions,equipment_system,skill,skill_interpreter}.py`、`game/skill_plugin.py`、`ai/{hard_strategy,normal_strategy,strategy}.py`、`data/skill_dsl.json`、规则和 AI 测试，约 250–500 行 | AI 只使用自身及公开信息，隐藏信息变化时同一可见局面保持同种子决策。逐项核对部分实现装备和技能。技能代价与效果按一次提交结算，失败后牌区和次数不变。确认扩展入口契约后以真实开局证明扩展接入，逐次提高已验证的 DSL 覆盖。 |
| 中 | 英文、窄屏和无障碍 | `ui/textual_ui/screens/{game_play,hero_select,game_setup}.py`、`ui/textual_ui/themes/__init__.py`、两套翻译、`tests/{test_pilot_ui,test_accessibility}.py`、`docs/playing.md`，约 180–320 行 | 英文选将、出牌、弹窗、结算及错误提示完整。牌局反馈用结构化事件驱动。80×24 八人局的席位和操作支持键盘查看，正常入口可选高对比模式，并核对实际终端的焦点与读屏行为。 |
| 中 | 测试基线与运行指标 | `.github/workflows/ci.yml`、`pyproject.toml`、`tools/{macos_smoke,lan_cli_smoke,profiling}.py`、验收文档，约 100–220 行 | 纳入已验证的关键 UI 代码，报告联机客户端和主要终端路径的分支覆盖。逐步阻断新增 Ruff 问题。记录同一构建的启动时间、长局内存、联机延迟和环境，作为后续回归基线。 |
| 发布前 | 分发材料、平台验收和源码对齐 | `.github/workflows/release.yml`、`README.md`、`docs/research/phase-1-3-candidate.md`、发布记录和经确认的许可文件，约 90–180 行，另计许可原文 | 记录提交、构建依赖和附件 SHA-256 的对应关系，查明代码、数据和第三方声明的适用范围，核验签名身份。每个平台首次启动记录使用发布附件的哈希。本地干净分支基于公开仓库，旧备份迁移先逐项辨认未提交改动。 |

## 交付次序与依赖

- 先完成可独立验证的小修复。随后处理最低依赖、并发战报与回放、LAN 与 Docker。普通身份局续局依赖战报写入和动作契约稳定。
- 跨平台完整验收需要干净 Windows 实体机、同网的 Mac 与 Windows、3–5 位首次玩家。按原计划记录首次合法出牌耗时，并测试断线恢复、座位视图和两端结算。记录设备及终端，不用 CI runner 替代实体机结果。
- 许可声明和发布签名依赖实际权利人和可用签名身份。增加声明及签名之前确认其来源和适用范围。
- 按 AGENTS.md，跨文件或架构的较大改动在范围确认后实施。每批自行复跑所列验收并记录结果。

## 首批本地交付记录

- 白银狮子换装已接入已有脱装效果。回归先复现未回血，再验证换装回血、新防具保留和旧牌只入弃牌堆一次。
- 中英文主菜单移除固定的 `v2.0`。结算战报继续显示构建的版本。
- 依赖声明更新为 Textual `0.89.1+`、websockets `14.0+`。macOS arm64 上用这两个下限和常用依赖组合分别运行全量测试，两次均通过 1,580 项。CI 已加 Linux 和 Python 3.10 的阻断检查。本机从工作流提取原命令，在 Python 3.12 的新虚拟环境中运行，`pip check` 和 34 项终端、联机测试通过。GitHub 运行结果待分支提交后产生。
- 回放入口对文件读取或解析失败返回含文件名的错误。Apple Silicon 本地包接受有效战报 JSON 与 gzip 回放，截断文件返回退出码 1。回放内容结构校验和并发写入仍在战报批次内。
- 本地成品 `dist/sanguosha-4.0.0-local-improvements-macos-arm64` 完成 120×40 中文身份局启动，并跑通 80×24 中文和 120×40 英文键盘练习及战报导出。本机回环的双客户端建房、加入和退出也通过。
- 本地成品 SHA-256 为 `9dcb59f9728635c780c04f77355f0cbfb30b37d161335687e584efaaaecfcef4`。

## 整合版交付与验收

| 批次 | 本地结果 |
|---|---|
| 战报与回放 | 并发写入通过两个独立进程验收。保留不同对局，合并同一 ID，保留损坏文件。战报 JSON、旧存档和 gzip 回放经 CLI 校验，错误包含文件名。 |
| 指标与续局 | 战报记录用时、出牌、实际伤害和击杀。身份局从回合起点恢复，菜单跳过损坏或不兼容的较新存档。五人身份局在三档难度下分别通过连续运行与恢复等价检查。旧练习存档可继续，战报标明从恢复后开始统计的指标。 |
| 联机与容器 | Docker Compose 实测健康检查、宿主机回环绑定、房间开局和连接上限。整合版 Apple Silicon 成品通过本机 WSS，验证了信任链有效、缺少信任、主机名不匹配三种情况。回环对局测试覆盖断线并恢复待处理请求。 |
| 规则与内容 | AI 使用自己的牌及公开状态推断，隐藏手牌和未揭晓身份变化的回归通过。伤害与死亡日志使用实际来源，击杀奖惩同步归给实际击杀者。DSL 在修改牌区前检查合并代价，按手牌中的实际份数支付同一卡面的副本。结算只执行一种实现。整军与蓄势迁入 DSL 后，默认武将有 20/42 个技能 ID 可加载 DSL 定义。JSON 技能扩展需显式启用并通过正常开局和键盘选择验证。 |
| 终端体验 | macOS 终端用键盘验证 80×24 八人局，逐个查看七个对手席位。中英文本地化与高对比主题已接入。多技能对话框支持选择和取消。火杀和雷杀均通过从手牌选择目标到实际出牌的回归。 |
| CI 与测量 | Python 3.12 和 3.14 本机各通过 1,618 项，最低 Textual 0.89.1 与 websockets 14.0 通过 44 项专项。MyPy 检查 93 个源文件。新增 PR 改动行的 Ruff 阻断检查。纳入此前排除的终端代码后，综合覆盖率为 79.22%，分支覆盖率为 70.03%，联机客户端分支为 38.0%，对局主界面分支为 56.4%。 |
| 构建与源码 | 本地构建使用 Python 3.14.10 与 PyInstaller 6.22.3。发布流程固定依赖版本，逐平台产出构建清单和第三方许可资料，并检查源码提交与附件校验和。发布门槛在本地样本上能够拒绝内容被修改的附件。本地旧源码目录的 `origin` 和基线不同。忽略行尾后，61 个受跟踪差异中有 48 个文件与交付树内容不同，另有 4 个未跟踪文件。交付分支基于 `924e3eb`，旧目录作为历史副本保留。 |

macOS 27.2.1 / arm64 上，最终包三次启动至主菜单约 10.05–11.55 秒，回环建房加加入约 3.5 毫秒。种子 0–19、2／4／8 人、三档难度共 180 局，在 100 轮限制内全部结算，最长 34 轮。种子 42–46 的五局八人困难模式，无界面性能测试进程的常驻内存峰值约 36.35 MiB，其中每局经 `tracemalloc` 测得的 Python 分配峰值约 0.31–1.13 MiB。

交付文件位于 `dist/`。每个构建有同名 `.notices.zip`，并纳入 `SHA256SUMS-20261201.txt`。

| 本地构建 | 验证环境与结果 |
|---|---|
| macOS Apple Silicon | 本机完成中英文练习、战报导出、回环联机及 WSS 证书校验。签名完整性检查通过，签名类型为 ad hoc。 |
| Linux x64 | BuildKit 中的 Debian 12（glibc 2.36）通过 80×24 中文及 120×40 英文终端练习、战报导出、中文回放及双客户端回环联机。 |
| Windows x64 预览 | Wine 中生成 PE x64 控制台程序，实测帮助和中文回放。两个 Windows Python 进程通过 `msvcrt` 并发锁测试。打包客户端联机时，Wine／Rosetta 环境报 `invalid gdt selector index 5` 并退出。 |

### 剩余验收

- Windows x64 实体首启、终端练习、进程间战报锁与联机均需在原生环境复验。Mac 与 Windows 双机断线恢复、首次玩家计时和 VoiceOver 实机结果待采集。GitHub Actions 的三平台构建与冒烟仍待对应发布候选运行。
- 第三方许可资料由实际构建环境导出。项目代码、卡牌与武将数据、文本的再分发范围以及签名身份仍需权利人材料和正式签名凭据。
- 丈八蛇矛、贯石斧、麒麟弓、方天画戟和寒冰剑目前提供攻击距离，界面与卡牌覆盖表已统一说明。默认技能 DSL 定义覆盖率为 20/42，历史计划的 70% 目标仍待继续扩展和逐技能验收。英文界面目前有 2/42 个默认技能说明译文，其余说明暂不显示。补齐武器效果和技能说明仍需原创规则设计或获准使用的素材。

## 2026 年 12 月 7 日复审与迭代

复审基于公开 `main` 的 `924e3eb` 和 12 月 1 日本地分支 `codex/terminal-improvements`。公开正式版为 `terminal-2026.11.29`。正在迭代的源码包含此前本地改动。OneDrive 下的五套阶段和候选备份均通过各自的 SHA-256 清单与 ZIP 归档完整性检查。公开仓库历史含 33 个提交，`game_play.py` 同时出现在改动和修复频率榜单。[公开主分支](https://github.com/Nevergoodstudy/sanguosha-zhongduanban/commit/924e3eb4ab28bc60a442d8862eb1ffce155c5fd6) · [公开正式版](https://github.com/Nevergoodstudy/sanguosha-zhongduanban/releases/tag/terminal-2026.11.29)

清单覆盖工作副本中的 228 个文件，其中 169 个 Python 文件。全量检查了 Python 3.10 语法、JSON 重复键、TOML、YAML、覆盖率 XML 及演示文档归档结构。31 份 Markdown 的相对链接目标均可解析。中英文翻译键与插值字段一致。行为审阅重点包括 CLI、回合调度与选手状态、存档与战报、终端选将和结算、AI、LAN、构建与校验。历史压缩包和可执行文件按完整性核对。

| 复审证据 | 变更与验收 |
| --- | --- |
| Python 安装范围允许 Pydantic 2.5.0，终端界面在解析续局模型时加载失败。Textual 0.89.1 声明 Rich 13.3.3 起。 | 声明 Pydantic 2.10、Rich 13.3.3 和 typing-extensions 4.12.2 下限。CI 同时钉住五个直接运行时依赖，执行终端、存档、回放和 LAN 回归。[Pydantic 注解解析](https://docs.pydantic.dev/latest/internals/resolving_annotations/) |
| 无终端启动时，默认命令会输出控制序列并等待按键。多个主模式参数同时提供时，原入口按代码顺序择一执行。 | 全屏入口检查 Textual 使用的终端流，缺少终端时返回 2。服务端、客户端、回放和战报导出提示为互斥主模式。 |
| 损坏战报被误报为空历史。非有限用时和平台本地时间无法表示的历史日期会导致界面异常。 | 战报菜单和导出区分空历史与读盘失败。保留损坏文件。历史用时必须为有限非负数，日历超出本地转换范围时显示 UTC 日期。[Python 时间戳转换](https://docs.python.org/3/library/datetime.html#datetime.datetime.fromtimestamp) |
| 中英文练习在结算后选择「再来一局」会留下上局屏幕，并继续增加界面栈。 | 用结算页替换游戏页，并让游戏页保留自己的引擎引用。中文 80×24 和英文 120×40 测到从战报返回、重新选将、开始独立新对局。[Textual Pilot 测试](https://textual.textualize.io/guide/testing/) |
| CI 候选构建与 Release 使用的 Python 版本和依赖来源不同。 | 两条工作流使用 Python 3.14.10 和同一份版本清单。CI 另审计固定版本，并以清单确定 pip 缓存键。[PyPA 可重复安装](https://pip.pypa.io/en/stable/topics/repeatable-installs/) · [setup-python 缓存配置](https://github.com/actions/setup-python#caching-packages-dependencies) |

Python 3.14.10 与 Python 3.10.22 最低依赖组合各通过 1,623 项全量测试，使用种子 42。最低依赖专项另通过 151 项。MyPy 检查 93 个文件，Ruff 阻断规则、改动行检查、actionlint 和 Compose 配置检查通过。完整 Ruff 仍有 1,402 项历史诊断，主要涉及文档字符串。Bandit 在 CI 的阈值下有 0 项中高严重度结果，低严重度共 20 项。pip-audit 在扫描时未发现已知问题。

综合覆盖率 79.17%，语句覆盖率 82.39%，纯分支覆盖率 69.95%。LAN 客户端分支覆盖率为 38.00%，对局主界面为 57.81%，属于下一轮风险优先项。wheel 和源码分发包均可构建，干净环境安装 wheel 后从仓库外验证了 CLI、引擎、双语资源、Textual 样式和服务端导入。

macOS arm64 本机构建通过架构及 ad hoc 签名完整性校验，真实 PTY 完成标准局启动。macOS 与 Linux x64 成品各通过中文 80×24、英文 120×40 练习及战报导出，成品双客户端均通过建房、加入、退出命令与 EOF。Linux 在本机 Docker Desktop 的 Debian 12 x64 环境构建和验证。独立的 Linux arm64 服务端镜像通过健康检查与回环绑定核对，macOS 成品连接该服务端完成建房。macOS 成品还通过无终端退出码 2、损坏战报退出码 1、标准输出为空和原始损坏文件保留验证。两个独立运行包及第三方声明的校验和位于 `dist/SHA256SUMS-20261207.txt`。

本次构建来自本地未提交源码。Windows x64 新构建与实体首次启动、Linux 实体终端、双机联机、VoiceOver 和首批玩家体验仍待实测。正式分发还需确认项目内容授权范围与签名身份。
