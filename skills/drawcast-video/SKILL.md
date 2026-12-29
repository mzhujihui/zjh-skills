---
name: drawcast-video
description: 使用本地 drawcast@2.0.0 CLI 与双轨中文配音（默认免费 edge-tts，可一键切换 gemini-api tts）将技术原理、架构设计或主题创意渲染为面向独立观众（如 B 站 / 视频号 / YouTube）的 1080p 白板动画 MP4，并强制执行视觉拼图与成片抽帧验收。
---

# Drawcast 2.0 本地白板动画视频工作流

## 1. 环境准备（首次安装）

- **Node.js ≥ 22.12** 与本机 Chrome / Chromium / Edge 浏览器
- **Drawcast 2.0 CLI**：`npm i -g drawcast@2.0.0`（官方声明 npm 既有版本持续可用，包内自带 `ffmpeg`）
- **配音运行时**：
  - 免费默认轨：`uv` / `uvx`（零全局污染调用 `edge-tts`，中文清晰自然，推荐沉稳男声 `zh-CN-YunxiNeural` 或温和女声 `zh-CN-XiaoxiaoNeural`）
  - 高品质可选轨：任意本机 TTS CLI（配套脚本内置 `--provider gemini` 支持 `gemini-api tts`），以及本机 `ffmpeg`（用于 48kHz 单声道标准化与防爆音限幅）
- **配套双轨并发合成脚本**：见本 Skill 同级 [scripts/synthesize_narration.py](scripts/synthesize_narration.py)（4 线程并发 + 按句内容哈希缓存 `~/.drawcast/cache/`，修改画面重渲不重录配音）。

---

## 2. 独立观众视角创作红线（Cold-Viewer First，严禁做成文章浓缩 PPT）

凡制作面向 B 站、视频号、YouTube 或独立观看场景的白板科普/讲解视频，**必须假设观众从未读过任何前置文章、零背景知识**，严格遵守 4 条硬红线：

1. **钩子开篇，先立悬念再解谜**：禁止第一句就甩文章摘要式结论（如“上文说过”“结论就是……”）；必须走 **反直觉提问（Hook）→ 具体困境/冲突 → 逐层视觉推演 → 恍然大悟（Aha Moment）→ 一句话带走** 的独立叙事弧线。
2. **先见现象，后贴术语；一幕只讲一个念头**：绝不在一句口播里连砸三四个陌生英文缩写。先用生活画面让观众亲眼看到“哪里卡住了/变慢了”，再自然引出专业名词（口播用大白话，画布小字标英文术语）。
3. **画布是“演动画的舞台”，不是“贴长句的 PPT”**：禁止往矩形框里塞两三行解释性长句！画布只保留极短对象名、关键数字与动态过程（`send` 光点流动、`update` 尺寸/颜色变化、`point` 激光笔圈出瓶颈、`pulse` 高亮变化），用动画真正“演”出因果，嘴里讲故事、眼耳互补。
4. **轻快碎步节奏**：2–4 分钟科普片拆成 **14–22 个小步**，每步画布只发生 1–2 个清晰可见的变化，避免憋大招一次性弹满屏卡片；口播像真人聊天，有设问、停顿与反差感。

---

## 3. 标准出片五步闭环（严禁跳步）

1. **读规范定分镜**：首次或用到新原语时运行 `drawcast guide [topic]`，确保所有绘制元素落在 `y < 620`（避开底部字幕区）、容器自身不写 `label`（改用顶部 `text`）。
2. **静态校验**：`drawcast check <script.drawcast.json>`，修复所有重叠、越界与无效 `at` 关键词报错。
3. **视觉拼图自检**：
   ```bash
   drawcast snapshot <script.drawcast.json> --sheet -o /tmp/sheet.png
   ```
   必须**亲眼读图**核查每一步无文字截断、无孤字折行、无重叠、无 PPT 堆字感、留白干净；不达标原地调坐标重拍。
4. **导出台词并合成配音**：
   ```bash
   drawcast narration export <script.drawcast.json> -o /tmp/drawcast-work/request.json
   python3 scripts/synthesize_narration.py \
     --request /tmp/drawcast-work/request.json \
     --out-dir /tmp/drawcast-work/audio \
     --provider edge \
     --voice zh-CN-YunxiNeural \
     --rate '+8%'
   ```
5. **渲染 1080p 成片并验片**：
   ```bash
   drawcast render <script.drawcast.json> --narration /tmp/drawcast-work/audio/result.json -o <out.mp4>
   ```
   渲染完成后用 `ffprobe` 核查分辨率（`1920x1080`）、时长与音轨存在，并用 `ffmpeg` 抽关键帧复核画面演进与底部字幕无遮挡。

---

## 4. 资产归档建议

- 仅将轻量的 `.drawcast.json` 白板脚本源码纳入 Git 版本管理；
- 渲染产出的 `.mp4` 成片与临时 `.wav` 音频放入 `.gitignore` 忽略的输出目录（如 `videos/out/`、`videos/tmp/`），避免二进制大文件撑爆代码仓库。
