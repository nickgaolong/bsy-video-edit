// bishengyun-shortvideo-2 / render_segments.mjs  (v2.2.1, frame-injection pipeline)
//
// 为什么不再用 <video> seek：页面用 Headless Edge + CDP 逐帧截图时，如果静态服务器不支持
// HTTP Range（python -m http.server 就是），video.currentTime 会被静默钳回 0，seeked 仍会触发
// → 原视频画面冻在第一帧、动效照常动（2026-12-24 V5 事故）。所以渲染一律走帧注入：
// ffmpeg 从 master 精确抽帧 → 以 JPEG dataURL 注入预览页 #pipeImg → 截图 → x264。
//
// Usage:
//   node render_segments.mjs --master <rough_cut_v3.mp4> --url http://127.0.0.1:8110/index.html?hi=1 \
//        --out final/v5_seg/seg_0.mp4 --start-frame 0 --frames 1382 --fps 30 --worker 0
import { spawn } from 'node:child_process';
import fs from 'node:fs';
import net from 'node:net';
import os from 'node:os';
import path from 'node:path';

const args = process.argv.slice(2);
const getArg = (name, def) => {
  const i = args.indexOf('--' + name);
  return i >= 0 && args[i + 1] && !args[i + 1].startsWith('--') ? args[i + 1] : def;
};
const W = parseInt(getArg('w', '720'), 10);
const H = parseInt(getArg('h', '1272'), 10);
const FPS = parseFloat(getArg('fps', '30'));
const START_FRAME = parseInt(getArg('start-frame', '0'), 10);
const FRAMES = parseInt(getArg('frames', '0'), 10);
const QUALITY = parseInt(getArg('jpeg-quality', '2'), 10); // ffmpeg mjpeg qscale (2 = near-lossless)
const SHOT_Q = parseInt(getArg('shot-quality', '92'), 10);
const CRF = getArg('crf', '18');
const PRESET = getArg('preset', 'veryfast');
const WORKER = parseInt(getArg('worker', '0'), 10);
const PORT_WANTED = parseInt(getArg('port', String(9250 + WORKER * 10)), 10);
const EDGE = process.env.BSY_BROWSER || getArg('edge', fs.existsSync('C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe')
  ? 'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe'
  : 'C:/Program Files/Microsoft/Edge/Application/msedge.exe');
const RAW_URL = getArg('url', 'http://127.0.0.1:8110/index.html?hi=1');
const MASTER = getArg('master', '');
const OUT = getArg('out', '');
const READY_TIMEOUT_MS = parseInt(getArg('ready-timeout-ms', '60000'), 10);
const FFMPEG = getArg('ffmpeg', 'ffmpeg');

if (!OUT || !(FRAMES > 0) || !MASTER) {
  console.error('ERROR: --master, --out and --frames N (>0) are required');
  process.exit(2);
}
if (!fs.existsSync(MASTER)) {
  console.error('ERROR: master not found: ' + MASTER);
  process.exit(2);
}
const expectedId = getArg("build-id","");
const pageUrl = (() => {
  const u = new URL(RAW_URL);
  u.searchParams.set('hi', '1');
  u.searchParams.set('pipe', '1');
  return u.toString();
})();
fs.mkdirSync(path.dirname(path.resolve(OUT)), { recursive: true });

const sleep = ms => new Promise(r => setTimeout(r, ms));

// 端口自检：上次崩溃/被 kill 的无头 Edge 可能还占着 9250/9260…，若直接复用会被 CDP 连到旧实例上
// （V7 首次渲染就是这样把 worker0 连到残留浏览器，画面整体错后 83 帧 → footage_match 66% 被闸门拦下）。
// 规则：从首选端口起找一个没人监听的端口再用。
function portBusy(port) {
  return new Promise(res => {
    const s = net.connect({ port, host: '127.0.0.1' });
    let done = false;
    const fin = v => { if (!done) { done = true; try { s.destroy(); } catch {} res(v); } };
    s.once('connect', () => fin(true));
    s.once('error', () => fin(false));
    setTimeout(() => fin(false), 400);
  });
}
let PORT = PORT_WANTED;
for (let k = 0; k < 40; k++) {
  if (!(await portBusy(PORT_WANTED + k))) { PORT = PORT_WANTED + k; break; }
}
if (PORT !== PORT_WANTED) console.error(`[port] ${PORT_WANTED} busy (stale headless Edge?) -> using ${PORT}`);

const profile = fs.mkdtempSync(path.join(os.tmpdir(), 'bsy-edge-cdp-'));
const edge = spawn(EDGE, [
  '--headless=new', '--disable-gpu', '--no-first-run', '--hide-scrollbars',
  '--mute-audio', '--autoplay-policy=no-user-gesture-required',
  `--user-data-dir=${profile}`, `--remote-debugging-port=${PORT}`,
  `--window-size=${W},${H}`, 'about:blank'
], { stdio: 'ignore' });

let ws, nextId = 1;
const pending = new Map();
function send(method, params = {}) {
  return new Promise((resolve, reject) => {
    const id = nextId++;
    pending.set(id, { resolve, reject });
    ws.send(JSON.stringify({ id, method, params }));
  });
}
function onMessage(raw) {
  let msg;
  try { msg = JSON.parse(raw); } catch { return; }
  if (msg.id && pending.has(msg.id)) {
    const p = pending.get(msg.id);
    pending.delete(msg.id);
    if (msg.error) p.reject(new Error('CDP error: ' + JSON.stringify(msg.error)));
    else p.resolve(msg.result);
  }
}
async function waitForPage() {
  for (let i = 0; i < 120; i++) {
    try {
      const list = await (await fetch(`http://127.0.0.1:${PORT}/json/list`)).json();
      const page = list.find(x => x.type === 'page' && x.webSocketDebuggerUrl);
      if (page) return page.webSocketDebuggerUrl;
    } catch {}
    await sleep(250);
  }
  throw new Error('Edge CDP endpoint not ready on port ' + PORT);
}

// Split an MJPEG stream into individual JPEG buffers.
async function* jpegFrames(stream) {
  const SOI = Buffer.from([0xff, 0xd8, 0xff]);
  let buf = Buffer.alloc(0);
  let closed = false;
  let errMsg = '';
  stream.on('close', () => { closed = true; });
  stream.on('error', e => { errMsg = String(e); });
  for await (const chunk of stream) {
    buf = Buffer.concat([buf, chunk]);
    while (true) {
      const start = buf.indexOf(SOI);
      if (start < 0) { buf = buf.subarray(Math.max(0, buf.length - 2)); break; }
      if (start > 0) buf = buf.subarray(start);
      const next = buf.indexOf(SOI, 3);
      if (next < 0) break;
      yield buf.subarray(0, next);
      buf = buf.subarray(next);
    }
  }
  if (errMsg) throw new Error('producer error: ' + errMsg);
  // last frame: must end with EOI ff d9
  if (buf.length > 100 && buf[0] === 0xff && buf[1] === 0xd8) yield buf;
}

function startProducer() {
  // 用 select 按帧号取帧，不用 -ss：实测带 B 帧的 master 上 `-ss` 会把首帧重复一次并整体错后 1 帧；
  // select='between(n,S,E)' + fps_mode passthrough 才与 master 帧号逐帧一一对应。
  // 代价：每个 worker 从第 0 帧解码到本段起点（20 核机器上可忽略，且与页面截图并行）。
  const pargs = [
    '-hide_banner', '-loglevel', 'error',
    '-i', MASTER, '-an',
    '-vf', `select='between(n,${START_FRAME},${START_FRAME + FRAMES - 1})'`,
    '-fps_mode', 'passthrough', '-frames:v', String(FRAMES),
    '-f', 'image2pipe', '-vcodec', 'mjpeg', '-q:v', String(QUALITY), '-'
  ];
  const p = spawn(FFMPEG, pargs, { stdio: ['ignore', 'pipe', 'pipe'] });
  let err = '';
  p.stderr.on('data', d => { err += d.toString(); });
  p.on('close', code => { if (code !== 0) console.error('producer ffmpeg exit', code, err.slice(-800)); });
  return p;
}

async function main() {
  ws = new WebSocket(await waitForPage());
  await new Promise((resolve, reject) => {
    ws.addEventListener('open', resolve, { once: true });
    ws.addEventListener('error', reject, { once: true });
  });
  ws.addEventListener('message', e => onMessage(e.data));
  await send('Page.enable');
  await send('Runtime.enable');
  await send('Emulation.setDeviceMetricsOverride', { width: W, height: H, deviceScaleFactor: 1, mobile: false });
  await send('Page.navigate', { url: pageUrl });

  const tReady = Date.now();
  let ready = false;
  while (Date.now() - tReady < READY_TIMEOUT_MS) {
    try {
      // Require the NEW document (href carries pipe=1) so we never accept a stale about:/old context
      // during navigation — otherwise the first evaluate throws "Execution context was destroyed".
      const r = await send('Runtime.evaluate', {
        expression: '({build:window.__buildId,ready: window.__ready === true, seek: typeof window.__seekReady, pipe: (typeof PIPE !== "undefined" ? PIPE : null), dur: (typeof DURATION !== "undefined" ? DURATION : null), href: location.href, rs: document.readyState})',
        returnByValue: true
      });
      const v = r.result?.value;
      if (v && v.ready && String(v.href).includes('pipe=1') && v.rs !== 'loading') {
        if(expectedId && v.build !== expectedId) throw new Error('pipe mode: preview revision mismatch');
        if (v.seek !== 'function') throw new Error('preview page has no window.__seekReady(t, dataUrl)');
        if (v.pipe !== true) throw new Error('page is not in pipe mode (URL must carry pipe=1)');
        console.error(`page ready: ${JSON.stringify({ ready: v.ready, seek: v.seek, pipe: v.pipe, dur: v.dur })}`);
        ready = true;
        break;
      }
    } catch (e) {
      if (String(e).includes('__seekReady') || String(e).includes('pipe mode')) throw e;
    }
    await sleep(250);
  }
  if (!ready) throw new Error('preview did not become ready in ' + READY_TIMEOUT_MS + 'ms');
  await sleep(300); // let the freshly loaded page's first paint settle before the first seek

  const producer = startProducer();
  const encArgs = [
    '-hide_banner', '-y', '-loglevel', 'error',
    '-f', 'image2pipe', '-vcodec', 'mjpeg', '-framerate', String(FPS), '-i', 'pipe:0',
    '-an', '-c:v', 'libx264', '-preset', PRESET, '-crf', String(CRF),
    '-pix_fmt', 'yuv420p', '-r', String(FPS), '-movflags', '+faststart', OUT
  ];
  const enc = spawn(FFMPEG, encArgs, { stdio: ['pipe', 'ignore', 'pipe'] });
  let encErr = '';
  enc.stderr.on('data', d => { encErr += d.toString(); });
  const encDone = new Promise((resolve, reject) => {
    enc.on('close', code => code === 0 ? resolve() : reject(new Error('encoder exit ' + code + ': ' + encErr.slice(-1200))));
    enc.on('error', reject);
  });
  const writeFrame = buf => new Promise((resolve, reject) => {
    if (!enc.stdin || enc.stdin.destroyed) return reject(new Error('encoder stdin closed: ' + encErr.slice(-500)));
    if (enc.stdin.write(buf)) resolve();
    else enc.stdin.once('drain', resolve);
  });

  const t0 = Date.now();
  let i = 0;
  for await (const jpg of jpegFrames(producer.stdout)) {
    const t = (START_FRAME + i) / FPS;
    const dataUrl = 'data:image/jpeg;base64,' + jpg.toString('base64');
    let seek;
    for (let k = 0; ; k++) {
      try {
        seek = await send('Runtime.evaluate', {
          expression: `window.__seekReady(${t.toFixed(6)}, ${JSON.stringify(dataUrl)})`,
          awaitPromise: true, returnByValue: true
        });
        break;
      } catch (e) {
        if (k < 8 && /context|destroyed|navigat|Cannot find/i.test(String(e))) { await sleep(200); continue; }
        throw e;
      }
    }
    if (seek.exceptionDetails) {
      const msg = seek.exceptionDetails.exception?.description || JSON.stringify(seek.exceptionDetails);
      throw new Error('seek failed at frame ' + (START_FRAME + i) + ' t=' + t.toFixed(3) + ': ' + msg);
    }
    const shot = await send('Page.captureScreenshot', {
      format: 'jpeg', quality: SHOT_Q, optimizeForSpeed: true, fromSurface: true
    });
    await writeFrame(Buffer.from(shot.data, 'base64'));
    i++;
    if (i === 1 || i % 120 === 0 || i === FRAMES) {
      const sec = (Date.now() - t0) / 1000;
      const rate = i / sec;
      console.error(`frame ${i}/${FRAMES} f=${START_FRAME + i - 1} t=${t.toFixed(2)}s rate=${rate.toFixed(2)}fps eta=${((FRAMES - i) / rate).toFixed(0)}s`);
    }
    if (i >= FRAMES) break;
  }
  if (i !== FRAMES) {
    try { producer.kill('SIGKILL'); } catch {}
    throw new Error(`producer yielded ${i} frames, expected ${FRAMES}`);
  }
  try { producer.kill('SIGKILL'); } catch {}
  enc.stdin.end();
  await encDone;
  const size = fs.existsSync(OUT) ? fs.statSync(OUT).size : 0;
  if (!size) throw new Error('output missing: ' + OUT);
  console.log('RENDER_OK ' + JSON.stringify({ out: OUT, start_frame: START_FRAME, frames: i, bytes: size, elapsed_s: +((Date.now() - t0) / 1000).toFixed(1) }));
  ws.close();
  edge.kill('SIGKILL');
  try { fs.rmSync(profile, { recursive: true, force: true }); } catch {}
}
main().catch(e => {
  console.error('RENDER FAILED:', e && e.message ? e.message : e);
  try { edge.kill('SIGKILL'); } catch {}
  process.exit(1);
});
