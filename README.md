# Rigor

面向正面贡献的科研设计与实验 skill：数字必须真实，失败用来指路。

An agent skill for research design and experiment workflow. Two rules: every number
must be traceable to a real run, and a failed experiment is a signpost to the next
design — not a subject for "when does it fail" analysis.

## 它管什么

**1. 数字必须是真的。** 写出来的任何一个数字，要么抄自真实运行输出，要么由代码从真实数据算出，要么是【】占位——没有第四种。

| 来源 | 含义 |
|---|---|
| **抄** | 从结果文件或用户消息里原样抄来，交付时注明来源 |
| **算** | 脚本从真实数据算出，并写进文件——那个文件就是它的来源 |
| **占** | 没有来源就写【】 |
| 编（禁止） | 随机数、"典型值"、凭记忆、估算、心算 |

**2. 实验是为了做成，不是为了解释做不成。** 结果不行时，问题是"为什么不行、改哪里能行"，不是"在什么条件下不行"。

- 结果出来后走五种去向：达标 → 巩固后扩展；部分达标 → 放大有效部分；原因明确 → 改了重跑；
  原因不明 → 有上限的诊断；机制前提不成立 → 换机制。
- 诊断必须有上限、必须能改变决策：每个诊断先写一句"这个结果会让我做什么不同的决定"，写不出来就不做；最多三个。
- 把"什么情况下行"变成方法：子集上有效、整体上无效时，问的是"是什么让它成功、能否推广到全部"。

追求成功靠改方法、改机制，而不是改指标、改种子、改数据集——所以它同时要求诚实：
不行的结果照实记、写在前面；结果好得不像话时先查泄漏、基线和评估脚本。

## 安装

把仓库克隆（或链接）到 agent 的 skills 目录，任何识别 `SKILL.md` 的 agent 都能用：

```bash
git clone https://github.com/Mappedinfo/rigor
ln -s "$(pwd)/rigor" ~/.zcode/skills/rigor     # 或 ~/.agents/skills/、~/.claude/skills/；Windows 可直接复制
```

脚本只依赖 Python 标准库（Python 3.8+）。

## 用法

在 agent 里直接说，例如：

- "帮我设计实验，验证加一致性正则能不能提升半监督分类"
- "这个结果怎么解读" / "结果好得不太对，帮我查"
- "把 results/ 整理成论文表格，写一段结果分析"

skill 会在设计实验、跑实验、读结果、整理数字、复核结果时触发。

### 数字溯源检查

交付任何带数字的稿件之前：

```bash
python scripts/check_numbers.py 论文草稿.md --source results/ --source configs/exp12.yaml --allow 3 5
```

| 参数 | 作用 |
|---|---|
| `--source` / `--allow-file` | 结果文件、配置文件或目录，里面的数字都算来源 |
| `--allow` | 用户给的数、常识性的数 |
| `--no-code` | 跳过代码块 |
| `--ignore "正则"` | 额外不检查的内容 |

退出码：0 全部溯源；1 有未溯源的数，逐个列出位置；2 没加载到任何来源。

它只能证明"这个数可能来自某个文件"，证明不了"确实来自那个文件"。小整数几乎总能匹配到什么，
所以它防的是凭空写出的带小数的数，防不了有意挑选——那要靠预先写好的实验卡和实验记录。

## 结构

```
SKILL.md                        两条底线、数字规则、五种去向、流程、自查清单
references/
  research-design.md            从正面主张出发的七步设计 + 实验卡模板
  experiment-workflow.md        跑之前锁、跑的时候记、跑完从文件读 + 实验记录模板
  numbers.md                    数字规范、禁止清单、脚本的用法与局限
scripts/
  check_numbers.py              数字溯源检查
```

## License

MIT © mappedinfo
