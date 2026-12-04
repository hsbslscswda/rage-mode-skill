# 狂暴模式 / Rage Mode

一个面向长项目的 Agent Skill：主执行者继续做可做的工作，把需要升级的难题集中交接；每项都有可验证的保存点。与具体软件、项目、机器或代码代理无关。

- [SKILL.md](SKILL.md)：导入 Skill 的入口。
- [运行说明与命令示例](references/relay.md)：保存点、一次性定时、断线恢复、额度和派单。
- `python -m unittest discover -s tests -v`：运行台账与预算测试。Python 3.9+，不需第三方依赖。

将整个目录按使用环境的 Skill 安装方式导入，保留目录结构并禁止在模板里保存真实台账。本仓库不自动开启后台任务，不等同于无限运行，也不会替你创建定时或调用 Codex。

署名：bd
