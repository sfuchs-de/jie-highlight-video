#!/usr/bin/env node
/**
 * capture_reel.mjs — Zero-dependency Chrome CDP -> ffmpeg MP4 renderer.
 *
 * Works on macOS, Linux, and Windows (Node 22+ built-in WebSocket).
 * Steps window.__setReelTime(t) frame-by-frame at locked 30fps (1920x1080)
 * and pipes frames directly to ffmpeg (H.264 yuv420p +faststart).
 */

import { spawn } from "node:child_process";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { pathToFileURL } from "node:url";

function parseArgs(argv) {
  const args = {};
  for (let i = 2; i < argv.length; i++) {
    const k = argv[i];
    if (k.startsWith("--")) {
      const key = k.slice(2);
      const val = argv[i + 1] && !argv[i + 1].startsWith("--") ? argv[++i] : "true";
      args[key] = val;
    }
  }
  return args;
}

function findChrome(explicitPath) {
  if (explicitPath && fs.existsSync(explicitPath)) return explicitPath;
  const candidates = [
    process.env.CHROME_PATH,
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "/Applications/Chromium.app/Contents/MacOS/Chromium",
    "/usr/bin/google-chrome",
    "/usr/bin/google-chrome-stable",
    "/usr/bin/chromium",
    "/usr/bin/chromium-browser",
    "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe",
    "C:\\Program Files (x86)\\Google\\Chrome\\Application\\chrome.exe",
  ].filter(Boolean);
  for (const c of candidates) {
    if (fs.existsSync(c)) return c;
  }
  throw new Error("Google Chrome or Chromium not found. Set CHROME_PATH or pass --chrome.");
}

const args = parseArgs(process.argv);
const htmlPath = path.resolve(args.html);
const outMp4 = path.resolve(args.out);
const ffmpegBin = args.ffmpeg;
const width = parseInt(args.width || "1920", 10);
const height = parseInt(args.height || "1080", 10);
const fps = parseInt(args.fps || "30", 10);
const duration = parseFloat(args.duration || "30.5");
const chromeBin = findChrome(args.chrome);
const snapshotsDir = args["snapshots-dir"] ? path.resolve(args["snapshots-dir"]) : null;
const snapshotTimes = args.snapshots
  ? args.snapshots.split(",").map((s) => parseFloat(s.trim())).filter((n) => !Number.isNaN(n))
  : [];

if (!htmlPath || !outMp4 || !ffmpegBin) {
  console.error("Missing required arguments: --html, --out, --ffmpeg");
  process.exit(1);
}

fs.mkdirSync(path.dirname(outMp4), { recursive: true });
if (snapshotsDir) fs.mkdirSync(snapshotsDir, { recursive: true });

const totalFrames = Math.round(duration * fps);
const snapshotFrameMap = new Map();
for (const t of snapshotTimes) {
  const f = Math.max(0, Math.min(totalFrames - 1, Math.round(t * fps)));
  snapshotFrameMap.set(f, t);
}

const userDataDir = fs.mkdtempSync(path.join(os.tmpdir(), "jie_reel_chrome_"));

async function startChrome() {
  const chrome = spawn(
    chromeBin,
    [
      "--headless=new",
      "--disable-gpu",
      "--no-first-run",
      "--no-default-browser-check",
      "--hide-scrollbars",
      "--disable-background-timer-throttling",
      "--disable-renderer-backgrounding",
      "--remote-debugging-port=0",
      `--user-data-dir=${userDataDir}`,
      `--window-size=${width},${height}`,
      "about:blank",
    ],
    { stdio: ["ignore", "pipe", "pipe"] }
  );

  const wsUrl = await new Promise((resolve, reject) => {
    let stderrBuf = "";
    const timer = setTimeout(() => {
      reject(new Error(`Chrome DevTools startup timeout. stderr:\n${stderrBuf}`));
    }, 15000);

    chrome.stderr.on("data", (chunk) => {
      stderrBuf += chunk.toString();
      const m = stderrBuf.match(/DevTools listening on (ws:\/\/[^\s]+)/);
      if (m) {
        clearTimeout(timer);
        resolve(m[1]);
      }
    });

    chrome.on("exit", (code) => {
      clearTimeout(timer);
      reject(new Error(`Chrome exited prematurely (${code}). stderr:\n${stderrBuf}`));
    });
  });

  const port = wsUrl.match(/:(\d+)\//)[1];
  let pageWs = null;
  for (let attempt = 0; attempt < 20; attempt++) {
    const res = await fetch(`http://127.0.0.1:${port}/json`);
    const targets = await res.json();
    const page = targets.find((t) => t.type === "page" && t.webSocketDebuggerUrl);
    if (page) {
      pageWs = page.webSocketDebuggerUrl;
      break;
    }
    await new Promise((r) => setTimeout(r, 150));
  }
  if (!pageWs) throw new Error("No Chrome page target found");
  return { chrome, pageWs };
}

class CDPClient {
  constructor(wsUrl) {
    this.ws = new WebSocket(wsUrl);
    this.nextId = 1;
    this.pending = new Map();
    this.events = new Map();
  }

  async connect() {
    await new Promise((resolve, reject) => {
      this.ws.addEventListener("open", resolve, { once: true });
      this.ws.addEventListener("error", reject, { once: true });
    });
    this.ws.addEventListener("message", (evt) => {
      const msg = JSON.parse(evt.data.toString());
      if (msg.id && this.pending.has(msg.id)) {
        const { resolve, reject } = this.pending.get(msg.id);
        this.pending.delete(msg.id);
        if (msg.error) reject(new Error(msg.error.message || JSON.stringify(msg.error)));
        else resolve(msg.result);
      } else if (msg.method && this.events.has(msg.method)) {
        for (const fn of this.events.get(msg.method)) fn(msg.params);
      }
    });
  }

  send(method, params = {}) {
    const id = this.nextId++;
    return new Promise((resolve, reject) => {
      this.pending.set(id, { resolve, reject });
      this.ws.send(JSON.stringify({ id, method, params }));
    });
  }

  once(method) {
    return new Promise((resolve) => {
      if (!this.events.has(method)) this.events.set(method, []);
      const arr = this.events.get(method);
      const handler = (params) => {
        const idx = arr.indexOf(handler);
        if (idx >= 0) arr.splice(idx, 1);
        resolve(params);
      };
      arr.push(handler);
    });
  }

  close() {
    try { this.ws.close(); } catch {}
  }
}

async function writeChunk(stream, buf) {
  if (!stream.write(buf)) {
    await new Promise((resolve) => stream.once("drain", resolve));
  }
}

async function main() {
  const t0 = Date.now();
  const { chrome, pageWs } = await startChrome();
  const cdp = new CDPClient(pageWs);

  const ffmpeg = spawn(
    ffmpegBin,
    [
      "-y",
      "-f", "image2pipe",
      "-vcodec", "mjpeg",
      "-r", String(fps),
      "-i", "-",
      "-c:v", "libx264",
      "-preset", "medium",
      "-crf", "17",
      "-pix_fmt", "yuv420p",
      "-movflags", "+faststart",
      "-an",
      outMp4,
    ],
    { stdio: ["pipe", "ignore", "pipe"] }
  );

  let ffmpegErr = "";
  ffmpeg.stderr.on("data", (d) => { ffmpegErr += d.toString(); });

  try {
    await cdp.connect();
    await cdp.send("Page.enable");
    await cdp.send("Runtime.enable");
    await cdp.send("Emulation.setDeviceMetricsOverride", {
      width, height, deviceScaleFactor: 1, mobile: false,
    });

    const loadDone = cdp.once("Page.loadEventFired");
    await cdp.send("Page.navigate", { url: `${pathToFileURL(htmlPath).href}?capture=1` });
    await loadDone;

    await cdp.send("Runtime.evaluate", {
      expression: "document.fonts ? document.fonts.ready : Promise.resolve()",
      awaitPromise: true,
    });

    console.log(`Rendering ${totalFrames} frames (${duration}s @ ${fps}fps, ${width}x${height}) -> ${outMp4}`);

    for (let f = 0; f < totalFrames; f++) {
      const t = f / fps;
      await cdp.send("Runtime.evaluate", {
        expression: `window.__setReelTime(${t.toFixed(6)});`,
        returnByValue: true,
      });

      const shot = await cdp.send("Page.captureScreenshot", {
        format: "jpeg", quality: 96, fromSurface: true,
      });
      await writeChunk(ffmpeg.stdin, Buffer.from(shot.data, "base64"));

      if (snapshotsDir && snapshotFrameMap.has(f)) {
        const pngShot = await cdp.send("Page.captureScreenshot", { format: "png", fromSurface: true });
        const ts = snapshotFrameMap.get(f);
        const name = `frame_${String(f).padStart(4, "0")}_${ts.toFixed(1).replace(".", "p")}s.png`;
        fs.writeFileSync(path.join(snapshotsDir, name), Buffer.from(pngShot.data, "base64"));
      }

      if ((f + 1) % 150 === 0 || f === totalFrames - 1) {
        const elapsed = ((Date.now() - t0) / 1000).toFixed(1);
        console.log(`  frame ${f + 1}/${totalFrames} (${elapsed}s)`);
      }
    }

    ffmpeg.stdin.end();
    const exitCode = await new Promise((resolve) => ffmpeg.on("close", resolve));
    if (exitCode !== 0) {
      throw new Error(`ffmpeg exited with code ${exitCode}:\n${ffmpegErr}`);
    }

    const sizeMB = (fs.statSync(outMp4).size / (1024 * 1024)).toFixed(2);
    const totalSec = ((Date.now() - t0) / 1000).toFixed(1);
    console.log(`DONE: ${outMp4} (${sizeMB} MB) in ${totalSec}s`);
  } finally {
    cdp.close();
    try { chrome.kill("SIGKILL"); } catch {}
    await new Promise((r) => setTimeout(r, 100));
    try { fs.rmSync(userDataDir, { recursive: true, force: true }); } catch {}
  }
}

main().catch((err) => {
  console.error(err);
  process.exit(1);
});
