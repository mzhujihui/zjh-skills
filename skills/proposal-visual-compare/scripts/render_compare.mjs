#!/usr/bin/env node
/**
 * Zero-dependency HTML -> 2x PNG renderer using local headless Chrome/Chromium.
 * Usage:
 *   node render_compare.mjs --html ./compare.html --out ./compare_2x.png [--width 1200] [--height 900] [--scale 2]
 */

import { execFileSync } from "node:child_process";
import fs from "node:fs";
import path from "node:path";
import { pathToFileURL } from "node:url";

function parseArgs(argv) {
  const args = { width: 1200, height: 900, scale: 2 };
  for (let i = 2; i < argv.length; i++) {
    const k = argv[i];
    const v = argv[i + 1];
    if (k === "--html") { args.html = v; i++; }
    else if (k === "--out") { args.out = v; i++; }
    else if (k === "--width") { args.width = Number(v); i++; }
    else if (k === "--height") { args.height = Number(v); i++; }
    else if (k === "--scale") { args.scale = Number(v); i++; }
    else if (k === "--chrome") { args.chrome = v; i++; }
  }
  if (!args.html || !args.out) {
    console.error("Usage: node render_compare.mjs --html <file.html> --out <file.png> [--width 1200] [--height 900] [--scale 2]");
    process.exit(2);
  }
  return args;
}

function findChrome(override) {
  const candidates = [
    override,
    process.env.CHROME_PATH,
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "/Applications/Chromium.app/Contents/MacOS/Chromium",
    "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
    "/usr/bin/google-chrome",
    "/usr/bin/chromium",
    "/usr/bin/chromium-browser",
  ].filter(Boolean);

  for (const bin of candidates) {
    if (fs.existsSync(bin)) return bin;
  }
  throw new Error("未找到本机 Chrome/Chromium，请通过 --chrome 或 CHROME_PATH 指定路径。");
}

function main() {
  const args = parseArgs(process.argv);
  const chrome = findChrome(args.chrome);
  const absHtml = path.resolve(args.html);
  const absOut = path.resolve(args.out);
  if (!fs.existsSync(absHtml)) {
    throw new Error(`HTML 文件不存在: ${absHtml}`);
  }
  fs.mkdirSync(path.dirname(absOut), { recursive: true });

  const fileUrl = pathToFileURL(absHtml).href;
  const flags = [
    "--headless=new",
    "--disable-gpu",
    "--hide-scrollbars",
    "--no-sandbox",
    `--force-device-scale-factor=${args.scale}`,
    `--window-size=${args.width},${args.height}`,
    `--screenshot=${absOut}`,
    fileUrl,
  ];

  execFileSync(chrome, flags, { stdio: "pipe" });
  const stat = fs.statSync(absOut);
  console.log(JSON.stringify({
    ok: true,
    output: absOut,
    bytes: stat.size,
    width: args.width,
    height: args.height,
    scale: args.scale,
  }, null, 2));
}

main();
