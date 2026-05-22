# WTAH — Water Treatment Agent Harness

水处理智能体编排系统。基于 Anthropic 长运行智能体编排框架的最佳实践，为水处理工程设计提供 AI 驱动的自动化和质量保证。

## 架构

```
Session Layer (仅追加事件日志 JSONL)
    ↕
Harness Layer (Claude 调用循环 + 工具路由)
    ↕
Sandbox Layer (代码执行 + 工程计算 + 文件编辑)
```

四个协作智能体: **Planner** → **Generator** → **Evaluator** → **Reviewer**

## 项目结构

```
src/wtah/
├── session/        # 事件日志 + 会话状态 (Managed Agents 模式)
├── harness/        # Agent 调度循环 + 上下文工程 + 工具路由
├── agents/         # 四智能体实现 + 提示词模板
│   └── prompts/    # Planner/Generator/Evaluator/Reviewer 的系统提示词
├── sandbox/        # 安全沙箱 + 工程引擎集成
│   └── integrations/  # 桥接 wastewater-app / water_collab
├── checklist/      # JSON 功能清单 + 进度追踪
├── contracts/      # Sprint Contract 协商机制
├── verification/   # 规范校验 + 反向校核 + 一致性检查 + 冲突预警
├── export/         # 方案文档生成 (Markdown)
└── cli/            # CLI 入口 (wtah 命令)
```

## 快速开始

```bash
# 创建新项目
wtah new 某垃圾渗滤液处理项目 --flow 150 --cod 8000 --bod 3000 --nh3 500 --tn 600 --tp 15

# 逐步生成设计
wtah generate <session-id>

# 验证设计
wtah evaluate <session-id>

# 最终审查
wtah review <session-id>

# 导出方案文档
wtah export <session-id> --output 方案.md
```

## 核心原则

1. **经验优先**: 用户给定参数 > 经验库 > 规范 (参数优先级在提示词中编码)
2. **增量推进**: 每个 Sprint 只处理一个功能点，完成后 git 提交
3. **强制验证**: Evaluator 不通过则 Sprint 失败，Generator 必须修复
4. **凭据不可达**: Sandbox 内的代码无法访问 API token
5. **随模型进化删减**: 组件设计为可衰减测试，模型能力提升时可移除补偿逻辑

## 关键设计决策

- **模型策略**: 默认 Sonnet 4.6（日常任务），复杂推理 Opus 4.7（Reviewer）
- **上下文管理**: 依赖 SDK 自动 compaction，不预设 context reset
- **参数优先级**: 用户给定 > 历史经验库 > GB 规范兜底
- **自主推进**: Agent 间流转自动化，仅规范冲突时 Human-in-the-loop

## 测试

```bash
cd wtah
PYTHONPATH=src python -m pytest tests/ -v
```

目标覆盖率: 80%+

## 相关文档

- Anthropic 参考文章: Building Effective Agents, Effective Harnesses, Harness Design, Managed Agents
- 水处理 Agent 设定: ../water_collab_copilot.md
- 集成系统: ../wastewater-app, ../water_collab
