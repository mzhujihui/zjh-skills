---
name: batch-media-qa-pipeline
description: 面向大规模模糊/低质图片资产的端到端批处理流水线：表格拉取与 MD5 去重分流 → 按图类走高清重绘/保真超分/实拍修复 → 1:1 视觉质检与命名校准 → 自动生成交互式 HTML 对比审核页 → 人工确认后一键上传对象存储并导出/回写映射结果。
---

# Batch Media QA Pipeline

面对几百至数千张历史知识库、内容库或运营素材中的低分辨率/模糊图片，手工逐张找图、修图、命名、上传和回填表格成本极高，而“一刀切 AI 全重绘”又容易篡改真实实拍细节。本 Skill 提供一套**分流治理 + 人工把关 + 幂等发布**的端到端标准作业流。

## 核心红线

1. **严禁一刀切重绘真实写实/专业证据图**：
   - 涉及真实临床/检测/实证/实拍物证类图片，禁止 AI 自由发挥重绘（会制造失真或错误事实）；此类图仅允许**无损超分去噪**或保留原图。
2. **先哈希去重再生成**：
   - 下载原图后先按字节 MD5（并结合视觉核对）自动标记重复项；多行共用同一张图时**只生成 1 份高清图并统一复用新链接**，既省成本又保证跨条目一致。
3. **1:1 逐张核验，严禁凭缩略图放行**：
   - 每张成图必须逐张打开原尺寸对比检查：重点核对文字笔画、关键标注点位、数量与构图，无幻觉篡改与边缘裁切才标记 `qa_status: "passed"`。
4. **先审核、后上云，绝不硬编码覆盖线上旧路径**：
   - 必须先产出双图对比审核页并取得人工确认清单（`approved.json` 或明确行号），再上传至**全新版本目录**（通过 `--remote-prefix` 与 `--public-prefix` 显式传入），永远不覆写旧线上文件。

---

## 5 步标准工作流

### Step 1：导入清单、下载原图与自动去重（支持断点续传）

从通用 CSV 清单（支持自定义列名映射）批量下载原图、计算 MD5 去重，并生成/增量合并 `manifest.json`：

```bash
python3 scripts/pipeline.py fetch-csv \
  --csv ./input-assets.csv \
  --work-dir ./work-batch-01 \
  --id-col row_id \
  --url-col image_url \
  --name-col title \
  --skip-col decision --skip-value delete
```

### Step 2：看图分流与命名校准

逐张检查 `work-dir/orig/` 中的原图，在 `manifest.json` 中为每条标记处理通道（`route`）与校准名称（`final_name` / `final_reason`）：

| 通道代码 | 适用图类 | 处理方式 |
| --- | --- | --- |
| `diagram_redraw` | 线稿、示意图、标注图、老书扫描插图 | 统一现代高清矢量/淡彩风重绘（去扫描噪点与旧编号，100% 保留关键标注与汉字） |
| `evidence_enhance` | 真实实拍证据图、需严守色泽与细节的写实图 | 仅做高保真去噪超分与标注文字锐化，严禁改变主体特征 |
| `photo_restore` | 常规实物、步骤、场景、商品实拍图 | 摄影级去噪与清晰度修复，严格保留原构图、器皿、步骤序号 |
| `skip_reuse` | 与已有条目字节相同或画面完全一致 | 直接复用主条目的高清成图与远端新链接 |

分流与命名规范模板见 [references/triage-and-naming-guide.md](references/triage-and-naming-guide.md)。

### Step 3：并行生成高清图 & 1:1 质检

- 对非 `skip_reuse` 条目按批并行（建议每批 4–6 路）生成或超分，统一保存至 `<work-dir>/hd/item_<id>_hd.jpg`。
- 每张成图均做 1:1 人工/视觉 Agent 核验，将 `hd_path`、`hd_width`、`hd_height`、`qa_status`、`qa_note` 写回 `manifest.json`。

### Step 4：生成交互式批量对比审核页

一键生成可离线打开的独立 HTML 审核页（支持按通道筛选、展开大图、逐条勾选通过、在线微调名称并导出 `approved.json`）：

```bash
python3 scripts/pipeline.py review-html \
  --work-dir ./work-batch-01 \
  --out-html ./work-batch-01/review.html
```

### Step 5：预检（Dry-Run）后一键上传与导出回写结果

1. **先做零副作用预检**：核对待上传文件数（自动对复用条目去重）、远端路径与最终公网 URL：

```bash
python3 scripts/pipeline.py publish \
  --work-dir ./work-batch-01 \
  --approved-json ./work-batch-01/approved.json \
  --upload-cmd 'coscli cp {local_path} {remote_uri}' \
  --remote-prefix 'cos://your-bucket/assets/hd_20261222' \
  --public-prefix 'https://cdn.example.com/assets/hd_20261222' \
  --out-csv ./work-batch-01/published_mapping.csv \
  --dry-run
```

2. **确认无误后去掉 `--dry-run` 正式执行**：脚本会自动调用你配置的上传 CLI（兼容 `coscli`、`aws s3 cp`、`ossutil cp`、`rclone copyto` 等任意对象存储工具），逐条执行公网 HTTP `HEAD 200` 校验，并输出可直接回填业务系统或在线表格的 `published_mapping.csv` 与更新后的 `manifest.json`。

---

## 配套文件

- 分流策略、命名规范与质检 5 类硬伤清单：[references/triage-and-naming-guide.md](references/triage-and-naming-guide.md)
- 端到端批处理脚本：[scripts/pipeline.py](scripts/pipeline.py)
