# 可持续模式

让 Dot 这类 Agent 做长任务时，它常常只做一点就停，得你反复催。可持续模式就是为了解决这个问题：能做就继续，必须中断就留下可验证的保存点，下次从那里接着做，不用你一轮轮重新交代。

| Skill | 执行方式 |
| --- | --- |
| [`sustainable1`](.agents/skills/sustainable1/SKILL.md) | Codex 主导派单、验收和合入；Dot 只做明确派给它的基础建模，不写现役。 |
| [`sustainable2`](.agents/skills/sustainable2/SKILL.md) | 单人。同一助手负责执行、验收和续接，不委派。 |

从 [`.agents/skills/`](.agents/skills/) 分别导入。协作版在 Codex 项目对话中启动 `sustainable1`；单人版在要独自执行的对话中启动 `sustainable2`。客户端支持 `@` 时可直接选；Codex CLI / IDE 用 `# 可持续模式

让 Dot 这类 Agent 做长任务时，它常常只做一点就停，得你反复催。可持续模式就是为了解决这个问题：能做就继续，必须中断就留下可验证的保存点，下次从那里接着做，不用你一轮轮重新交代。

| Skill | 执行方式 |
| --- | --- |
| [`sustainable1`](.agents/skills/sustainable1/SKILL.md) | Codex 主导派单、验收和合入；Dot 只做明确派给它的基础建模，不写现役。 |
| [`sustainable2`](.agents/skills/sustainable2/SKILL.md) | 单人。同一助手负责执行、验收和续接，不委派。 |

从 [`.agents/skills/`](.agents/skills/) 分别导入。 或 `/skills`。默认沿用项目计划、保存点和额度底线。

同一项目只运行一种模式。会话中断时以单次定时接续；不保证准时或常驻运行。暂停时保留进度并撤销续接。

署名：bd
