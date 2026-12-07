# 卡牌覆盖率映射表

牌种按 `data/cards.json` 中的不同名称统计。下表列出对应的引擎入口和部分代表性测试。

## 概览

| 分类 | 牌种 | 引擎和装备效果 |
|------|------|----------------|
| 基本牌 | 6 | 均有处理入口 |
| 锦囊牌 | 14 | 均有处理入口 |
| 装备牌 | 19 | 14 种提供表列效果，5 种武器仅提供攻击距离 |

## 基本牌 (Basic Cards)

| 卡牌名 | 引擎处理器 | 状态 | 测试用例 |
|--------|-----------|------|----------|
| 杀 | `CombatSystem.use_sha` | ✅ 完成 | `test_sha_hits_when_no_shan` |
| 火杀 | `CombatSystem.use_sha` | ✅ 完成 | `test_fire_sha_damage_type` |
| 雷杀 | `CombatSystem.use_sha` | ✅ 完成 | `test_thunder_sha_damage_type` |
| 闪 | `CombatSystem.request_shan` | ✅ 完成 | `test_shan_played_returns_one` |
| 桃 | `CardResolver.use_tao` | ✅ 完成 | `test_use_tao_heal` |
| 酒 | `CardResolver.use_jiu` | ✅ 完成 | `test_use_jiu_alcohol` |

## 锦囊牌 (Trick Cards)

### 即时锦囊

| 卡牌名 | 引擎处理器 | 状态 | 测试用例 |
|--------|-----------|------|----------|
| 决斗 | `CombatSystem.use_juedou` | ✅ 完成 | `test_use_juedou_with_target` |
| 南蛮入侵 | `CardResolver.use_nanman` | ✅ 完成 | - |
| 万箭齐发 | `CardResolver.use_wanjian` | ✅ 完成 | - |
| 无中生有 | `CardResolver.use_wuzhong` | ✅ 完成 | `test_use_wuzhong` |
| 过河拆桥 | `CardResolver.use_guohe` | ✅ 完成 | - |
| 顺手牵羊 | `CardResolver.use_shunshou` | ✅ 完成 | - |
| 借刀杀人 | `CardResolver.use_jiedao` | ✅ 完成 | - |
| 桃园结义 | `CardResolver.use_taoyuan` | ✅ 完成 | `test_use_taoyuan` |
| 无懈可击 | `CombatSystem.request_wuxie` | ✅ 完成 | - |
| 火攻 | `CardResolver.use_huogong` | ✅ 完成 | `test_huogong_basic` |
| 铁索连环 | `CardResolver.use_tiesuo` | ✅ 完成 | `test_chain_damage_propagation` |

### 延时锦囊

| 卡牌名 | 引擎处理器 | 状态 | 测试用例 |
|--------|-----------|------|----------|
| 乐不思蜀 | `CardResolver.use_lebusishu` | ✅ 完成 | `test_phase_judge_lebusishu` |
| 兵粮寸断 | `CardResolver.use_bingliang` | ✅ 完成 | `test_phase_judge_bingliang` |
| 闪电 | `CardResolver.use_shandian` | ✅ 完成 | `test_use_shandian` |

## 装备牌 (Equipment Cards)

### 武器

| 卡牌名 | 攻击范围 | 效果实现 | 状态 | 测试用例 |
|--------|---------|----------|------|----------|
| 青龙偃月刀 | 3 | `_trigger_qinglong` | ✅ 完成 | - |
| 丈八蛇矛 | 3 | 攻击距离 | ⚠️ 部分 | - |
| 诸葛连弩 | 1 | 无限出杀 | ✅ 完成 | - |
| 贯石斧 | 3 | 攻击距离 | ⚠️ 部分 | - |
| 麒麟弓 | 5 | 攻击距离 | ⚠️ 部分 | - |
| 方天画戟 | 4 | 攻击距离 | ⚠️ 部分 | - |
| 寒冰剑 | 2 | 攻击距离 | ⚠️ 部分 | - |
| 古锭刀 | 2 | 空手+1伤 | ✅ 完成 | `test_gudingdao_extra_damage` |
| 朱雀羽扇 | 4 | 杀变火杀 | ✅ 完成 | - |

### 防具

| 卡牌名 | 效果实现 | 状态 | 测试用例 |
|--------|----------|------|----------|
| 八卦阵 | `_trigger_bagua` | ✅ 完成 | - |
| 仁王盾 | 黑杀无效 | ✅ 完成 | - |
| 藤甲 | 普杀/AOE无效,火+1 | ✅ 完成 | - |
| 白银狮子 | 伤害≤1,失去回血 | ✅ 完成 | `test_baiyinshizi_damage_reduction`、`test_replacing_baiyinshizi_heals_and_keeps_new_armor` |

### 坐骑

| 卡牌名 | 距离修正 | 状态 | 测试用例 |
|--------|---------|------|----------|
| 赤兔 | -1马 | ✅ 完成 | `test_horse_distance_modifier` |
| 的卢 | +1马 | ✅ 完成 | - |
| 爪黄飞电 | +1马 | ✅ 完成 | - |
| 绝影 | +1马 | ✅ 完成 | - |
| 大宛 | -1马 | ✅ 完成 | - |
| 紫骍 | -1马 | ✅ 完成 | - |

更新于 2026 年 12 月 1 日。
