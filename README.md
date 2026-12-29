# zjh-skills

面向 AI Coding Agent（Claude Code、Codex、Antigravity / Gemini CLI 等）的个人工程化 Skill 武器库，聚焦**原生移动端（iOS / Android）并行交付、架构守门、UI 视觉验收闭环、跨端对齐与多模态资产批处理**。

<p align="center">
  <img src="https://img.shields.io/badge/Skills-8-2563eb" alt="8 Skills" />
  <img src="https://img.shields.io/badge/Focus-Mobile%20%26%20AI%20Engineering-0f766e" alt="Mobile & AI Engineering" />
  <img src="https://img.shields.io/badge/License-MIT-yellow" alt="MIT License" />
</p>

## Skills 总览

### 移动端 AI 工程化核心套件

| Skill | 解决什么问题 | 安装命令 |
| --- | --- | --- |
| [**parallel-mobile-delivery**](./skills/parallel-mobile-delivery/) | 多 Worktree 并行调度（重编译池 vs 轻只读池）、热点文件独占、分层验证砍“高频税”与线性 Rebase 合流 | `npx skills add mzhujihui/zjh-skills --path skills/parallel-mobile-delivery` |
| [**mobile-architecture-gate**](./skills/mobile-architecture-gate/) | 编码前只读架构红灯闸门：按需触发/豁免、动工前 3 问、端云职责收敛准则与五维反腐化红灯表 | `npx skills add mzhujihui/zjh-skills --path skills/mobile-architecture-gate` |
| [**mobile-ui-visual-loop**](./skills/mobile-ui-visual-loop/) | L0–L3 分层取证 × 正交终审模型、严禁 AI 自造配色红线、6 项读图 + 5 类微观硬伤与防“假绿灯”双色快拍架构 | `npx skills add mzhujihui/zjh-skills --path skills/mobile-ui-visual-loop` |
| [**cross-platform-parity-port**](./skills/cross-platform-parity-port/) | 单端先行到多端（iOS / Android / 鸿蒙）1:1 移植、新端冷启动六大基座先行红线、里程碑 X 光体检、防假绿灯静态门禁与双向反向纠偏闭环 | `npx skills add mzhujihui/zjh-skills --path skills/cross-platform-parity-port` |

### 设计协作与多模态资产流水线

| Skill | 解决什么问题 | 安装命令 |
| --- | --- | --- |
| [**figma-batch-icons**](./skills/figma-batch-icons/) | 将 Figma 容器节点下的成组 Icon 批量导出为配对 SVG（高亮/置灰态）并生成资源映射表 | `npx skills add mzhujihui/zjh-skills --path skills/figma-batch-icons` |
| [**proposal-visual-compare**](./skills/proposal-visual-compare/) | 基于真实界面截图叠加红框标注与方案 A/B 对比卡，零依赖调用无头 Chrome 一键输出 2x PNG 决策图 | `npx skills add mzhujihui/zjh-skills --path skills/proposal-visual-compare` |
| [**batch-media-qa-pipeline**](./skills/batch-media-qa-pipeline/) | 大规模低质图片 MD5 去重分流、1:1 质检、离线交互式 HTML 双图对比审核页与对象存储预检发布流水线 | `npx skills add mzhujihui/zjh-skills --path skills/batch-media-qa-pipeline` |
| [**drawcast-video**](./skills/drawcast-video/) | 本地 `drawcast@2.0.0` CLI + 双轨并发中文配音（免费 `edge-tts` / `gemini-api tts`），按独立观众视角自动生成并视觉验收 1080p 白板科普 MP4 | `npx skills add mzhujihui/zjh-skills --path skills/drawcast-video` |

---

## Quick Start

按需安装单个 Skill：

```bash
npx skills add mzhujihui/zjh-skills --path skills/<skill-name>
```

安装完成后，在 Agent 终端中直接调用：

```bash
/parallel-mobile-delivery      # 规划多工作树并行交付与分层验证
/mobile-architecture-gate      # 编码前执行只读架构红灯体检
/mobile-ui-visual-loop         # 执行 L0–L3 双色视觉验收闭环
/cross-platform-parity-port    # 执行跨端 1:1 移植与双向反向纠偏
/proposal-visual-compare       # 渲染基于真实截图的 2x 方案对比图
/batch-media-qa-pipeline       # 跑批量低质图片去重质检与审核页生成
/figma-batch-icons             # 批量导出 Figma 图标并生成映射表
/drawcast-video                # 生成并视觉验收 1080p 中文配音白板动画视频
```

## 配套个人全局规则

跨设备共享的全局 AI 工程协作规则与多工具软链装配脚本参见 [dot-agents](https://github.com/mzhujihui/dot-agents)。

## License

MIT
