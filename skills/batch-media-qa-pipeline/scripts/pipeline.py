#!/usr/bin/env python3
"""
Generic Batch Media QA & Publishing Pipeline
- fetch-csv: Read a CSV manifest, download original images, detect MD5 duplicates, and write/merge manifest.json
- review-html: Generate a standalone interactive HTML comparison page (filter, approve, edit names, export approved.json)
- publish: Upload approved unique HD outputs via a user-supplied CLI template, verify HTTP 200, and export mapping CSV
"""

import argparse
import csv
import datetime
import hashlib
import html
import json
import os
import re
import shlex
import subprocess
import sys
import urllib.parse
import urllib.request
from typing import Any, Dict, List, Optional, Set, Tuple


def run_cmd(cmd: List[str], cwd: Optional[str] = None) -> Tuple[int, str, str]:
    proc = subprocess.run(cmd, text=True, capture_output=True, cwd=cwd)
    return proc.returncode, proc.stdout, proc.stderr


def parse_id_spec(spec: str) -> Set[str]:
    result: Set[str] = set()
    for part in spec.split(","):
        part = part.strip()
        if not part:
            continue
        if "-" in part and all(p.strip().isdigit() for p in part.split("-", 1)):
            a, b = part.split("-", 1)
            for n in range(int(a.strip()), int(b.strip()) + 1):
                result.add(str(n))
        else:
            result.add(part)
    return result


def md5_file(path: str) -> str:
    h = hashlib.md5()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def sanitize_relpath(orig_url: str, item_id: str, ext: str = ".jpg") -> str:
    parsed = urllib.parse.urlparse(orig_url)
    raw_path = urllib.parse.unquote(parsed.path).lstrip("/")
    parts = [p for p in raw_path.split("/") if p]
    folder = re.sub(r"[^A-Za-z0-9_\-]", "_", parts[-2]) if len(parts) >= 2 else "batch"
    stem = os.path.splitext(parts[-1])[0] if parts else f"asset_{item_id}"
    ascii_stem = re.sub(r"[^A-Za-z0-9_\-]", "_", stem).strip("_") or "asset"
    safe_id = re.sub(r"[^A-Za-z0-9_\-]", "_", str(item_id))
    return f"{folder}/id_{safe_id}_{ascii_stem}_hd{ext}"


def load_manifest(work_dir: str) -> Dict[str, Any]:
    path = os.path.join(work_dir, "manifest.json")
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    return {"meta": {}, "items": []}


def save_manifest(work_dir: str, data: Dict[str, Any]) -> str:
    path = os.path.join(work_dir, "manifest.json")
    os.makedirs(work_dir, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    return path


def cmd_fetch_csv(args: argparse.Namespace) -> int:
    os.makedirs(args.work_dir, exist_ok=True)
    orig_dir = os.path.join(args.work_dir, "orig")
    os.makedirs(orig_dir, exist_ok=True)

    manifest = load_manifest(args.work_dir)
    existing_by_id = {str(it["id"]): it for it in manifest.get("items", [])}

    md5_first_id: Dict[str, str] = {}
    for item_id, it in existing_by_id.items():
        if it.get("orig_md5"):
            md5_first_id.setdefault(it["orig_md5"], item_id)

    fetched = 0
    skipped = 0

    with open(args.csv, encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        for idx, row in enumerate(reader, start=2):
            item_id = (row.get(args.id_col) or str(idx)).strip()
            url = (row.get(args.url_col) or "").strip()
            if args.skip_col and args.skip_value:
                if (row.get(args.skip_col) or "").strip() == args.skip_value:
                    skipped += 1
                    continue
            if not url:
                skipped += 1
                continue

            ext = os.path.splitext(urllib.parse.urlparse(url).path)[1] or ".png"
            safe_id = re.sub(r"[^A-Za-z0-9_\-]", "_", item_id)
            local_path = os.path.join(orig_dir, f"item_{safe_id}_orig{ext}")

            if not os.path.exists(local_path):
                if url.startswith(("http://", "https://")):
                    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
                    with urllib.request.urlopen(req, timeout=25) as resp, open(local_path, "wb") as out_f:
                        out_f.write(resp.read())
                elif os.path.exists(url):
                    with open(url, "rb") as src_f, open(local_path, "wb") as out_f:
                        out_f.write(src_f.read())
                else:
                    skipped += 1
                    continue

            file_md5 = md5_file(local_path)
            dup_of = md5_first_id.get(file_md5)
            if dup_of == item_id:
                dup_of = None
            if file_md5 not in md5_first_id:
                md5_first_id[file_md5] = item_id

            prev = existing_by_id.get(item_id, {})
            orig_name = (row.get(args.name_col) or "").strip() if args.name_col else ""
            suggested_name = (row.get(args.suggested_name_col) or orig_name).strip() if args.suggested_name_col else orig_name
            source_group = (row.get(args.group_col) or "").strip() if args.group_col else ""

            existing_by_id[item_id] = {
                "id": item_id,
                "group": source_group,
                "orig_url": url,
                "orig_name": orig_name,
                "suggested_name": suggested_name,
                "orig_path": local_path,
                "orig_bytes": os.path.getsize(local_path),
                "orig_md5": file_md5,
                "duplicate_of": prev.get("duplicate_of") or dup_of,
                "route": prev.get("route") or ("skip_reuse" if dup_of else ""),
                "final_name": prev.get("final_name") or suggested_name,
                "final_reason": prev.get("final_reason", ""),
                "hd_path": prev.get("hd_path", ""),
                "hd_width": prev.get("hd_width"),
                "hd_height": prev.get("hd_height"),
                "hd_bytes": prev.get("hd_bytes"),
                "qa_status": prev.get("qa_status", "pending"),
                "qa_note": prev.get("qa_note", ""),
                "target_relpath": prev.get("target_relpath") or sanitize_relpath(url, item_id),
                "published_url": prev.get("published_url", ""),
                "published_at": prev.get("published_at", ""),
            }
            fetched += 1

    manifest["meta"] = {
        **manifest.get("meta", {}),
        "source_csv": os.path.abspath(args.csv),
        "updated_at": datetime.datetime.now().isoformat(timespec="seconds"),
    }
    manifest["items"] = list(existing_by_id.values())
    m_path = save_manifest(args.work_dir, manifest)
    print(json.dumps({
        "ok": True,
        "manifest": m_path,
        "fetched": fetched,
        "skipped": skipped,
        "total_items": len(manifest["items"]),
    }, ensure_ascii=False, indent=2))
    return 0


def route_label(route: str) -> Tuple[str, str]:
    mapping = {
        "diagram_redraw": ("高清重绘", "badge-blue"),
        "evidence_enhance": ("保真超分", "badge-amber"),
        "photo_restore": ("实拍修复", "badge-green"),
        "skip_reuse": ("重复复用", "badge-purple"),
    }
    return mapping.get(route, (route or "待分流", "badge-gray"))


def cmd_review_html(args: argparse.Namespace) -> int:
    manifest = load_manifest(args.work_dir)
    items = manifest.get("items", [])
    if args.ids:
        wanted = parse_id_spec(args.ids)
        items = [it for it in items if str(it["id"]) in wanted]

    out_dir = os.path.dirname(os.path.abspath(args.out_html))
    os.makedirs(out_dir, exist_ok=True)
    pub_prefix = (args.public_prefix or manifest.get("meta", {}).get("public_prefix") or "").rstrip("/")

    cards = []
    for it in items:
        item_id = str(it["id"])
        orig_rel = os.path.relpath(it["orig_path"], out_dir) if it.get("orig_path") else ""
        hd_path = it.get("hd_path", "")
        hd_rel = os.path.relpath(hd_path, out_dir) if hd_path and os.path.exists(hd_path) else ""
        r_text, r_cls = route_label(it.get("route", ""))
        dup_badge = f'<span class="badge badge-purple">复用 #{html.escape(str(it["duplicate_of"]))}</span>' if it.get("duplicate_of") else ""
        renamed = it.get("final_name", "") != it.get("suggested_name", "")
        name_badge = '<span class="badge badge-orange">已校准命名</span>' if renamed else '<span class="badge badge-gray">沿用原名</span>'

        orig_meta = f'{round((it.get("orig_bytes") or 0) / 1024)}KB'
        hd_meta = f'{it.get("hd_width", "?")}×{it.get("hd_height", "?")} · {round((it.get("hd_bytes") or 0) / 1024)}KB' if hd_rel else "待生成"
        target_url = f'{pub_prefix}/{it.get("target_relpath", "")}' if pub_prefix else f'<public-prefix>/{it.get("target_relpath", "")}'

        cards.append(f'''
        <article class="card" data-id="{html.escape(item_id)}" data-route="{html.escape(it.get('route', ''))}">
          <div class="card-head">
            <div class="badges">
              <span class="id-tag">#{html.escape(item_id)}</span>
              <span class="badge {r_cls}">{html.escape(r_text)}</span>
              {dup_badge}
              {name_badge}
            </div>
            <div class="group-tag">{html.escape(it.get("group", ""))}</div>
          </div>
          <div class="pair">
            <div class="col">
              <div class="cap"><span>原图</span><span class="muted">{html.escape(orig_meta)}</span></div>
              <div class="stage"><img src="{html.escape(orig_rel)}" alt="Original {html.escape(item_id)}" loading="lazy" /></div>
            </div>
            <div class="col">
              <div class="cap"><span>高清新版</span><span class="muted">{html.escape(hd_meta)}</span></div>
              <div class="stage">{f'<img src="{html.escape(hd_rel)}" alt="HD {html.escape(item_id)}" loading="lazy" />' if hd_rel else '<span class="muted">尚未生成</span>'}</div>
            </div>
          </div>
          <div class="meta-box">
            <div><span class="k">原名：</span>{html.escape(it.get("orig_name") or "（空）")}</div>
            <div><span class="k">建议名：</span>{html.escape(it.get("suggested_name") or "（空）")}</div>
            <div class="span-2"><span class="k">质检备注：</span>{html.escape(it.get("final_reason") or it.get("qa_note") or "无")}</div>
            <div class="span-2"><span class="k">目标 URL：</span><code>{html.escape(target_url)}</code></div>
          </div>
          <div class="controls">
            <label class="chk"><input type="checkbox" class="row-approve" data-id="{html.escape(item_id)}" checked /> 审核通过</label>
            <input type="text" class="name-input" data-id="{html.escape(item_id)}" value="{html.escape(it.get('final_name', ''))}" placeholder="最终命名" />
          </div>
        </article>''')

    total = len(items)
    counts = {
        "diagram_redraw": sum(1 for x in items if x.get("route") == "diagram_redraw"),
        "evidence_enhance": sum(1 for x in items if x.get("route") == "evidence_enhance"),
        "photo_restore": sum(1 for x in items if x.get("route") == "photo_restore"),
        "skip_reuse": sum(1 for x in items if x.get("route") == "skip_reuse"),
    }

    doc = f'''<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1" />
<title>批量图片质检审核页（共 {total} 条）</title>
<style>
  *, *::before, *::after {{ box-sizing: border-box; }}
  body {{ margin: 0; padding: 20px; max-width: 1200px; margin-inline: auto; background: #f8fafc; color: #0f172a; font: 13px/1.5 -apple-system, BlinkMacSystemFont, "PingFang SC", sans-serif; }}
  .stats {{ display: grid; grid-template-columns: repeat(5, minmax(0, 1fr)); gap: 10px; margin-bottom: 14px; }}
  @media (max-width: 720px) {{ .stats {{ grid-template-columns: repeat(2, minmax(0, 1fr)); }} }}
  .stat {{ background: #fff; border: 1px solid #e2e8f0; border-radius: 10px; padding: 10px; text-align: center; }}
  .stat .n {{ font-size: 20px; font-weight: 700; }}
  .stat .l {{ font-size: 11px; color: #64748b; }}
  .toolbar {{ display: flex; gap: 8px; flex-wrap: wrap; align-items: center; background: #fff; border: 1px solid #e2e8f0; border-radius: 10px; padding: 10px 14px; margin-bottom: 14px; }}
  .btn {{ cursor: pointer; border: 1px solid #cbd5e1; background: #fff; border-radius: 8px; padding: 6px 12px; font-size: 12px; font-weight: 600; }}
  .btn.primary {{ background: #2563eb; border-color: #2563eb; color: #fff; }}
  .list {{ display: flex; flex-direction: column; gap: 12px; }}
  .card {{ background: #fff; border: 1px solid #e2e8f0; border-radius: 12px; padding: 14px 16px; display: flex; flex-direction: column; gap: 10px; }}
  .card-head {{ display: flex; justify-content: space-between; align-items: center; gap: 8px; flex-wrap: wrap; }}
  .badges {{ display: flex; gap: 6px; align-items: center; flex-wrap: wrap; }}
  .id-tag {{ font-weight: 700; }}
  .group-tag, .muted {{ font-size: 12px; color: #64748b; }}
  .badge {{ font-size: 11px; font-weight: 600; padding: 2px 8px; border-radius: 999px; }}
  .badge-blue {{ background: #dbeafe; color: #1d4ed8; }}
  .badge-amber {{ background: #fef3c7; color: #92400e; }}
  .badge-green {{ background: #dcfce7; color: #166534; }}
  .badge-purple {{ background: #f3e8ff; color: #6b21a8; }}
  .badge-orange {{ background: #ffedd5; color: #9a3412; }}
  .badge-gray {{ background: #f1f5f9; color: #475569; }}
  .pair {{ display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 10px; }}
  @media (max-width: 640px) {{ .pair {{ grid-template-columns: 1fr; }} }}
  .cap {{ display: flex; justify-content: space-between; font-weight: 600; margin-bottom: 6px; }}
  .stage {{ background: #fff; border: 1px solid #e2e8f0; border-radius: 8px; padding: 8px; min-height: 150px; display: flex; align-items: center; justify-content: center; }}
  .stage img {{ max-width: 100%; max-height: 280px; height: auto; border-radius: 4px; }}
  .meta-box {{ display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 4px 12px; background: #f8fafc; border-radius: 8px; padding: 8px 10px; font-size: 12px; }}
  .span-2 {{ grid-column: 1 / -1; }}
  .k {{ color: #64748b; }}
  .controls {{ display: flex; gap: 10px; align-items: center; flex-wrap: wrap; border-top: 1px dashed #e2e8f0; padding-top: 8px; }}
  .chk {{ display: inline-flex; align-items: center; gap: 6px; font-weight: 600; cursor: pointer; }}
  .name-input {{ flex: 1; min-width: 220px; border: 1px solid #cbd5e1; border-radius: 6px; padding: 5px 8px; font-size: 12px; }}
</style>
</head>
<body>
  <h2 style="margin:0 0 12px;">批量图片质检审核页（共 {total} 条）</h2>
  <div class="stats">
    <div class="stat"><div class="n">{total}</div><div class="l">总条数</div></div>
    <div class="stat"><div class="n">{counts["diagram_redraw"]}</div><div class="l">高清重绘</div></div>
    <div class="stat"><div class="n">{counts["evidence_enhance"]}</div><div class="l">保真超分</div></div>
    <div class="stat"><div class="n">{counts["photo_restore"]}</div><div class="l">实拍修复</div></div>
    <div class="stat"><div class="n">{counts["skip_reuse"]}</div><div class="l">重复复用</div></div>
  </div>
  <div class="toolbar">
    <button class="btn" onclick="setAll(true)">全部勾选通过</button>
    <button class="btn" onclick="setAll(false)">全部取消</button>
    <select class="btn" id="routeFilter" onchange="applyFilter()">
      <option value="">全部通道</option>
      <option value="diagram_redraw">仅高清重绘</option>
      <option value="evidence_enhance">仅保真超分</option>
      <option value="photo_restore">仅实拍修复</option>
      <option value="skip_reuse">仅重复复用</option>
    </select>
    <button class="btn primary" onclick="exportApproved()">导出审核清单 (approved.json)</button>
    <span id="statusText" class="muted"></span>
  </div>
  <div class="list">{"".join(cards)}</div>
<script>
function updateCount() {{
  const all = document.querySelectorAll('.row-approve');
  const checked = Array.from(all).filter(x => x.checked).length;
  document.getElementById('statusText').textContent = `已勾选通过：${{checked}} / ${{all.length}}`;
}}
function setAll(val) {{
  document.querySelectorAll('.row-approve').forEach(el => el.checked = val);
  updateCount();
}}
function applyFilter() {{
  const route = document.getElementById('routeFilter').value;
  document.querySelectorAll('.card').forEach(card => {{
    card.style.display = (!route || card.dataset.route === route) ? '' : 'none';
  }});
}}
function exportApproved() {{
  const approved_ids = [];
  const names = {{}};
  document.querySelectorAll('.row-approve').forEach(el => {{
    if (el.checked) {{
      const id = el.dataset.id;
      approved_ids.push(id);
      const inp = document.querySelector(`.name-input[data-id="${{CSS.escape(id)}}"]`);
      if (inp) names[id] = inp.value.trim();
    }}
  }});
  const blob = new Blob([JSON.stringify({{approved_ids, names}}, null, 2)], {{type: 'application/json'}});
  const a = document.createElement('a');
  a.href = URL.createObjectURL(blob);
  a.download = 'approved.json';
  a.click();
}}
document.querySelectorAll('.row-approve').forEach(el => el.addEventListener('change', updateCount));
updateCount();
</script>
</body>
</html>'''
    with open(args.out_html, "w", encoding="utf-8") as f:
        f.write(doc)
    print(f"Wrote review page: {args.out_html}")
    return 0


def cmd_publish(args: argparse.Namespace) -> int:
    manifest = load_manifest(args.work_dir)
    items_by_id = {str(it["id"]): it for it in manifest.get("items", [])}
    name_overrides: Dict[str, str] = {}

    if args.approved_json:
        with open(args.approved_json, encoding="utf-8") as f:
            ap = json.load(f)
        target_ids = [str(x) for x in ap.get("approved_ids", [])]
        name_overrides = {str(k): v for k, v in ap.get("names", {}).items()}
    elif args.ids:
        wanted = parse_id_spec(args.ids)
        target_ids = [str(it["id"]) for it in manifest.get("items", []) if str(it["id"]) in wanted]
    else:
        print("[ERROR] Must provide --approved-json or --ids", file=sys.stderr)
        return 2

    remote_prefix = args.remote_prefix.rstrip("/")
    public_prefix = args.public_prefix.rstrip("/")

    planned_uploads: List[Dict[str, Any]] = []
    uploaded_by_hd: Dict[str, str] = {}
    output_rows: List[Dict[str, Any]] = []

    for item_id in target_ids:
        it = items_by_id.get(item_id)
        if not it:
            print(f"[WARN] ID {item_id} not in manifest, skipping", file=sys.stderr)
            continue

        dup_id = str(it["duplicate_of"]) if it.get("duplicate_of") else None
        primary = items_by_id.get(dup_id) if dup_id else None
        hd_path = (primary.get("hd_path") if primary else None) or it.get("hd_path")
        relpath = (primary.get("target_relpath") if primary else None) or it.get("target_relpath")

        if not hd_path or not os.path.exists(hd_path):
            print(f"[ERROR] Item {item_id} missing hd_path: {hd_path}", file=sys.stderr)
            return 3

        remote_uri = f"{remote_prefix}/{relpath}"
        pub_url = f"{public_prefix}/{relpath}"

        if hd_path not in uploaded_by_hd:
            planned_uploads.append({
                "id": item_id,
                "local_path": hd_path,
                "remote_uri": remote_uri,
                "public_url": pub_url,
            })
            uploaded_by_hd[hd_path] = pub_url
        else:
            pub_url = uploaded_by_hd[hd_path]

        final_name = name_overrides.get(item_id) or it.get("final_name") or it.get("suggested_name")
        output_rows.append({
            "id": item_id,
            "orig_url": it.get("orig_url", ""),
            "new_url": pub_url,
            "final_name": final_name,
            "route": it.get("route", ""),
            "duplicate_of": dup_id or "",
        })
        it["_planned_url"] = pub_url

    if args.dry_run:
        print(json.dumps({
            "dry_run": True,
            "unique_uploads": len(planned_uploads),
            "mapped_items": len(output_rows),
            "uploads_preview": planned_uploads[:10],
            "mapping_preview": output_rows[:10],
        }, ensure_ascii=False, indent=2))
        return 0

    for up in planned_uploads:
        cmd_str = args.upload_cmd.format(
            local_path=shlex.quote(up["local_path"]),
            remote_uri=shlex.quote(up["remote_uri"]),
        )
        rc, out, err = run_cmd(shlex.split(cmd_str))
        if rc != 0:
            print(f"[ERROR] Upload failed for #{up['id']}: {err or out}", file=sys.stderr)
            return rc

        if not args.skip_http_check:
            req = urllib.request.Request(up["public_url"], method="HEAD", headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=15) as resp:
                if resp.status != 200:
                    print(f"[ERROR] Public URL check failed ({resp.status}): {up['public_url']}", file=sys.stderr)
                    return 4
        print(f"[UPLOAD OK] #{up['id']} -> {up['public_url']}")

    now = datetime.datetime.now().isoformat(timespec="seconds")
    for item_id in target_ids:
        it = items_by_id.get(item_id)
        if it and "_planned_url" in it:
            it["published_url"] = it.pop("_planned_url")
            it["published_at"] = now
            if item_id in name_overrides:
                it["final_name"] = name_overrides[item_id]

    save_manifest(args.work_dir, manifest)

    if args.out_csv:
        os.makedirs(os.path.dirname(os.path.abspath(args.out_csv)), exist_ok=True)
        with open(args.out_csv, "w", encoding="utf-8-sig", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=["id", "orig_url", "new_url", "final_name", "route", "duplicate_of"])
            writer.writeheader()
            writer.writerows(output_rows)

    print(json.dumps({
        "ok": True,
        "unique_uploads": len(planned_uploads),
        "updated_items": len(output_rows),
        "out_csv": args.out_csv or "",
    }, ensure_ascii=False, indent=2))
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Generic Batch Media QA & Publishing Pipeline")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_fetch = sub.add_parser("fetch-csv", help="Import CSV rows, download originals, and detect MD5 duplicates")
    p_fetch.add_argument("--csv", required=True)
    p_fetch.add_argument("--work-dir", required=True)
    p_fetch.add_argument("--id-col", default="id")
    p_fetch.add_argument("--url-col", default="url")
    p_fetch.add_argument("--name-col", default="name")
    p_fetch.add_argument("--suggested-name-col", default="")
    p_fetch.add_argument("--group-col", default="")
    p_fetch.add_argument("--skip-col", default="")
    p_fetch.add_argument("--skip-value", default="")

    p_rev = sub.add_parser("review-html", help="Generate standalone interactive comparison HTML")
    p_rev.add_argument("--work-dir", required=True)
    p_rev.add_argument("--out-html", required=True)
    p_rev.add_argument("--ids", default="")
    p_rev.add_argument("--public-prefix", default="")

    p_pub = sub.add_parser("publish", help="Upload approved outputs and export mapping CSV")
    p_pub.add_argument("--work-dir", required=True)
    p_pub.add_argument("--approved-json", default="")
    p_pub.add_argument("--ids", default="")
    p_pub.add_argument("--upload-cmd", required=True, help="CLI template e.g. 'aws s3 cp {local_path} {remote_uri}'")
    p_pub.add_argument("--remote-prefix", required=True, help="Target bucket prefix e.g. s3://bucket/assets/hd_v1")
    p_pub.add_argument("--public-prefix", required=True, help="Public HTTPS base URL e.g. https://cdn.example.com/assets/hd_v1")
    p_pub.add_argument("--out-csv", default="")
    p_pub.add_argument("--skip-http-check", action="store_true")
    p_pub.add_argument("--dry-run", action="store_true")

    args = parser.parse_args()
    if args.cmd == "fetch-csv":
        return cmd_fetch_csv(args)
    if args.cmd == "review-html":
        return cmd_review_html(args)
    if args.cmd == "publish":
        return cmd_publish(args)
    return 1


if __name__ == "__main__":
    sys.exit(main())
