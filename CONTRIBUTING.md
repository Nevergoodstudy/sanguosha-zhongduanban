# 贡献指南

感谢您有兴趣为三国杀终端版项目做出贡献！

## 快速开始

### 环境准备

```bash
# 克隆仓库
git clone https://github.com/Nevergoodstudy/sanguosha-zhongduanban.git
cd sanguosha-zhongduanban

# 安装依赖
python -m pip install ".[dev]"

# 运行测试
python -m pytest tests/ -v
```

### 运行游戏

```bash
python main.py
```

## 代码规范

以 `pyproject.toml` 和 `.github/workflows/ci.yml` 为准。Python 使用 4 空格缩进，Ruff 格式化的目标行长为 100。类名用 `PascalCase`，函数和变量用 `snake_case`。公共函数写清用途和类型。

```sh
ruff check . --select E9,F63,F7,F82
ruff check main.py logging_config.py tools/
ruff format --check main.py logging_config.py tools/
python -m mypy game/ ai/ ui/ main.py logging_config.py tools/
```

以上检查失败会阻止 CI 通过。PR 还会用 `python tools/check_changed_lint.py origin/main` 检查从合并基点到当前提交新增和修改的 Python 行。该命令只比较提交，未提交的文件可直接用 `ruff check 文件路径` 检查。

全仓 `ruff check .` 和 `ruff format --check .` 仍报告历史问题。只对正在修改的文件处理相关诊断，提交前检查差异。

## 提交规范

### Commit 消息格式

```
<type>: <简短描述>

[可选的详细描述]
```

**类型 (type)**:
- `feat`: 新功能
- `fix`: 修复bug
- `docs`: 文档更新
- `style`: 代码风格调整
- `refactor`: 重构
- `test`: 测试相关
- `chore`: 构建/工具相关

**示例**:
```
feat: 添加古锭刀武器效果
fix: 修复火攻处理器目标参数传递
docs: 更新卡牌覆盖率文档
test: 添加技能系统单元测试
```

## 测试要求

- 新功能需要添加对应的单元测试
- 修复 bug 时建议添加回归测试
- 确保所有测试通过后再提交

```bash
# 运行全部测试
python -m pytest tests/ -v

# 运行带覆盖率的测试
python -m pytest tests/ --cov=game --cov=ai --cov=ui --cov-report=term-missing

# 运行特定测试文件
python -m pytest tests/test_live_rules.py tests/test_skills.py -v
```

## 项目结构

详见 `ARCHITECTURE.md`。主要目录:

- `game/` — 核心游戏逻辑 (engine, combat, events, skills, cards, ...)
- `ai/` — 3层 AI (easy/normal/hard) + 决策日志
- `ui/` — Textual 终端 UI
- `i18n/` — 国际化 (zh_CN, en_US)
- `data/` — JSON 数据 (cards, heroes, skill_dsl, skill_config)
- `tools/` — 开发工具 (profiling, replay)
- `tests/` — 测试套件 (1400+ tests)

## 添加新技能

1. 在 `data/skill_config.json` 中添加技能参数
2. 在 `data/skill_dsl.json` 中添加 DSL 定义（如果 DSL 可表达）
3. 若 DSL 不足，在 `game/skills/<kingdom>.py` 中添加 Python handler
4. 在 `game/constants.py` 中添加 `SkillId` 条目
5. 在 `data/heroes.json` 中添加武将数据
6. 在 `tests/` 中编写测试

## 添加新卡牌

1. 在 `data/cards.json` 中添加卡牌数据
2. 更新 `game/card.py` `Deck.EXPECTED_CARD_COUNTS` 字典
3. 如有特殊效果，在 `game/effects/` 或 `game/card_resolver.py` 中添加 handler
4. 编写测试

## 问题反馈

如有问题或建议，请在 GitHub Issues 中提出。

## 许可证

本项目采用 MIT 许可证。
