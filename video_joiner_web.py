#!/usr/bin/env python3
"""
⚡ 闪电视频拼接器 (Lightning Video Joiner) — Web版
无重编码拼接同格式MP4，速度极快。
零依赖：只需 Python3 + ffmpeg

macOS安装ffmpeg: brew install ffmpeg
启动: python3 video_joiner_web.py
浏览器自动打开 http://localhost:8787
"""

import http.server
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import urllib.parse
import webbrowser
from pathlib import Path

PORT = 8787
UPLOAD_DIR = tempfile.mkdtemp(prefix="videojoiner_")
OUTPUT_DIR = str(Path.home() / "Desktop")

# Find ffmpeg
FFMPEG = shutil.which("ffmpeg") or "ffmpeg"
FFPROBE = shutil.which("ffprobe") or "ffprobe"

HTML = r"""<!DOCTYPE html>
<html lang="zh">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>⚡ 闪电视频拼接器</title>
<style>
* { margin: 0; padding: 0; box-sizing: border-box; }
body {
    font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
    background: #0f0f1a;
    color: #e0e0e0;
    min-height: 100vh;
}
.container { max-width: 800px; margin: 0 auto; padding: 24px; }
h1 { text-align: center; color: #00d4ff; font-size: 28px; margin-bottom: 4px; }
.subtitle { text-align: center; color: #666; font-size: 14px; margin-bottom: 24px; }

.drop-zone {
    border: 2px dashed #333;
    border-radius: 12px;
    padding: 40px;
    text-align: center;
    cursor: pointer;
    transition: all 0.2s;
    margin-bottom: 16px;
    background: #151525;
}
.drop-zone:hover, .drop-zone.drag-over {
    border-color: #00d4ff;
    background: #1a1a35;
}
.drop-zone .icon { font-size: 48px; margin-bottom: 8px; }
.drop-zone p { color: #888; font-size: 14px; }

.file-list {
    background: #151525;
    border-radius: 12px;
    overflow: hidden;
    margin-bottom: 16px;
    min-height: 60px;
}
.file-item {
    display: flex;
    align-items: center;
    padding: 10px 16px;
    border-bottom: 1px solid #222;
    transition: background 0.15s;
    cursor: grab;
}
.file-item:active { cursor: grabbing; }
.file-item.dragging { opacity: 0.4; }
.file-item.drag-target { border-top: 2px solid #00d4ff; }
.file-item:hover { background: #1a1a30; }
.file-idx { color: #00d4ff; font-weight: bold; width: 30px; font-size: 14px; }
.file-name { flex: 1; font-size: 13px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.file-meta { color: #888; font-size: 12px; margin-left: 12px; white-space: nowrap; }
.file-remove {
    margin-left: 12px; cursor: pointer; color: #f44; font-size: 18px;
    opacity: 0.5; transition: opacity 0.15s;
}
.file-remove:hover { opacity: 1; }

.controls { display: flex; gap: 8px; margin-bottom: 16px; flex-wrap: wrap; }
.btn {
    padding: 10px 20px; border: none; border-radius: 8px;
    font-size: 14px; cursor: pointer; font-weight: 600;
    transition: all 0.15s;
}
.btn-primary { background: #00d4ff; color: #000; flex: 1; font-size: 16px; }
.btn-primary:hover { background: #00b8e6; transform: translateY(-1px); }
.btn-primary:disabled { background: #333; color: #666; cursor: not-allowed; transform: none; }
.btn-secondary { background: #252535; color: #ccc; }
.btn-secondary:hover { background: #303045; }

.status {
    text-align: center; padding: 12px; border-radius: 8px;
    font-size: 14px; margin-bottom: 16px; display: none;
}
.status.info { display: block; background: #1a2a3a; color: #00d4ff; }
.status.success { display: block; background: #1a3a2a; color: #4f4; }
.status.error { display: block; background: #3a1a1a; color: #f44; }

.total-bar {
    display: flex; justify-content: space-between;
    padding: 8px 16px; color: #888; font-size: 13px;
}
.empty-msg { text-align: center; padding: 30px; color: #444; font-size: 14px; }
</style>
</head>
<body>
<div class="container">
<h1>⚡ 闪电视频拼接器</h1>
<p class="subtitle">无重编码 · 极速拼接 · 拖拽排序</p>

<div class="drop-zone" id="dropZone">
    <div class="icon">📎</div>
    <p>拖拽MP4文件到这里，或点击选择</p>
    <input type="file" id="fileInput" multiple accept=".mp4,video/mp4" style="display:none">
</div>

<div class="file-list" id="fileList">
    <div class="empty-msg" id="emptyMsg">还没有添加视频</div>
</div>
<div class="total-bar" id="totalBar" style="display:none">
    <span id="fileCount"></span>
    <span id="totalDuration"></span>
</div>

<div id="status" class="status"></div>

<div class="controls">
    <button class="btn btn-secondary" onclick="clearAll()">🗑 清空</button>
    <button class="btn btn-primary" id="joinBtn" onclick="joinVideos()" disabled>⚡ 开始拼接</button>
</div>
</div>

<script>
let files = []; // [{id, name, path, duration, resolution, codec}]
let dragIdx = null;

const dropZone = document.getElementById('dropZone');
const fileInput = document.getElementById('fileInput');
const fileList = document.getElementById('fileList');
const joinBtn = document.getElementById('joinBtn');

// Drop zone
dropZone.addEventListener('click', () => fileInput.click());
dropZone.addEventListener('dragover', e => { e.preventDefault(); dropZone.classList.add('drag-over'); });
dropZone.addEventListener('dragleave', () => dropZone.classList.remove('drag-over'));
dropZone.addEventListener('drop', e => {
    e.preventDefault();
    dropZone.classList.remove('drag-over');
    handleFiles(e.dataTransfer.files);
});
fileInput.addEventListener('change', e => handleFiles(e.target.files));

async function handleFiles(fileObjs) {
    const formData = new FormData();
    for (const f of fileObjs) {
        if (f.name.toLowerCase().endsWith('.mp4')) {
            formData.append('files', f);
        }
    }
    if (!formData.has('files')) return;

    showStatus('info', '正在分析视频...');
    try {
        const resp = await fetch('/upload', { method: 'POST', body: formData });
        const data = await resp.json();
        if (data.errors && data.errors.length) {
            showStatus('error', data.errors.join('\n'));
        } else {
            hideStatus();
        }
        if (data.added) {
            // Check resolution compatibility
            const firstRes = files.length > 0 ? files[0].resolution : null;
            for (const f of data.added) {
                if (firstRes && f.resolution !== firstRes) {
                    showStatus('error', `${f.name}: 分辨率 ${f.resolution} ≠ ${firstRes}，已跳过`);
                    continue;
                }
                files.push(f);
            }
        }
        render();
    } catch (e) {
        showStatus('error', '上传失败: ' + e.message);
    }
}

function render() {
    const empty = document.getElementById('emptyMsg');
    const totalBar = document.getElementById('totalBar');
    if (files.length === 0) {
        empty.style.display = 'block';
        totalBar.style.display = 'none';
        joinBtn.disabled = true;
        fileList.innerHTML = '<div class="empty-msg" id="emptyMsg">还没有添加视频</div>';
        return;
    }
    empty && (empty.style.display = 'none');
    joinBtn.disabled = files.length < 2;

    let html = '';
    let totalDur = 0;
    files.forEach((f, i) => {
        totalDur += f.duration;
        html += `<div class="file-item" draggable="true" data-idx="${i}"
            ondragstart="onDragStart(event,${i})" ondragover="onDragOver(event,${i})"
            ondragend="onDragEnd()" ondrop="onDrop(event,${i})">
            <span class="file-idx">${i+1}</span>
            <span class="file-name">${esc(f.name)}</span>
            <span class="file-meta">${f.resolution} · ${f.codec} · ${fmtDur(f.duration)}</span>
            <span class="file-remove" onclick="removeFile(${i})">✕</span>
        </div>`;
    });
    fileList.innerHTML = html;
    totalBar.style.display = 'flex';
    document.getElementById('fileCount').textContent = `${files.length} 个文件`;
    document.getElementById('totalDuration').textContent = `总时长 ${fmtDur(totalDur)}`;
}

function removeFile(i) { files.splice(i, 1); render(); hideStatus(); }
function clearAll() { files = []; render(); hideStatus(); }

// Drag-sort
function onDragStart(e, i) { dragIdx = i; e.target.classList.add('dragging'); }
function onDragOver(e, i) {
    e.preventDefault();
    document.querySelectorAll('.file-item').forEach(el => el.classList.remove('drag-target'));
    if (i !== dragIdx) e.currentTarget.classList.add('drag-target');
}
function onDragEnd() {
    dragIdx = null;
    document.querySelectorAll('.file-item').forEach(el => {
        el.classList.remove('dragging', 'drag-target');
    });
}
function onDrop(e, i) {
    e.preventDefault();
    if (dragIdx === null || dragIdx === i) return;
    const item = files.splice(dragIdx, 1)[0];
    files.splice(i, 0, item);
    dragIdx = null;
    render();
}

async function joinVideos() {
    if (files.length < 2) return;
    joinBtn.disabled = true;
    showStatus('info', '⚡ 拼接中...');
    try {
        const resp = await fetch('/join', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ files: files.map(f => f.path) })
        });
        const data = await resp.json();
        if (data.ok) {
            showStatus('success', `✅ 完成！${data.size_mb} MB → ${data.output}`);
        } else {
            showStatus('error', '❌ ' + data.error);
        }
    } catch (e) {
        showStatus('error', '❌ ' + e.message);
    }
    joinBtn.disabled = false;
}

function showStatus(cls, msg) {
    const el = document.getElementById('status');
    el.className = 'status ' + cls;
    el.textContent = msg;
}
function hideStatus() { document.getElementById('status').className = 'status'; }

function fmtDur(s) {
    const h = Math.floor(s / 3600), m = Math.floor((s % 3600) / 60), sec = Math.floor(s % 60);
    return h > 0 ? `${h}:${String(m).padStart(2,'0')}:${String(sec).padStart(2,'0')}`
                  : `${m}:${String(sec).padStart(2,'0')}`;
}
function esc(s) { return s.replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;'); }
</script>
</body>
</html>"""


class Handler(http.server.BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        pass  # silence logs

    def do_GET(self):
        if self.path == "/" or self.path == "/index.html":
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            self.wfile.write(HTML.encode())
        else:
            self.send_error(404)

    def do_POST(self):
        if self.path == "/upload":
            self._handle_upload()
        elif self.path == "/join":
            self._handle_join()
        else:
            self.send_error(404)

    def _handle_upload(self):
        content_type = self.headers.get("Content-Type", "")
        if "multipart/form-data" not in content_type:
            self._json_response({"errors": ["Invalid content type"]})
            return

        # Parse boundary
        boundary = content_type.split("boundary=")[-1].encode()
        content_length = int(self.headers.get("Content-Length", 0))
        body = self.rfile.read(content_length)

        added = []
        errors = []

        parts = body.split(b"--" + boundary)
        for part in parts:
            if b'filename="' not in part:
                continue
            # Extract filename
            header_end = part.find(b"\r\n\r\n")
            if header_end < 0:
                continue
            header = part[:header_end].decode("utf-8", errors="replace")
            file_data = part[header_end + 4:]
            if file_data.endswith(b"\r\n"):
                file_data = file_data[:-2]

            fn_start = header.find('filename="') + 10
            fn_end = header.find('"', fn_start)
            filename = header[fn_start:fn_end]

            if not filename.lower().endswith(".mp4"):
                errors.append(f"{filename}: 不是MP4")
                continue

            # Save to temp
            safe_name = filename.replace("/", "_").replace("\\", "_")
            filepath = os.path.join(UPLOAD_DIR, f"{int(time.time()*1000)}_{safe_name}")
            with open(filepath, "wb") as f:
                f.write(file_data)

            # Probe
            info = self._probe(filepath)
            if not info:
                errors.append(f"{filename}: 无法读取视频信息")
                os.unlink(filepath)
                continue

            added.append({
                "name": filename,
                "path": filepath,
                "duration": info["duration"],
                "resolution": info["resolution"],
                "codec": info["codec"],
            })

        self._json_response({"added": added, "errors": errors})

    def _handle_join(self):
        content_length = int(self.headers.get("Content-Length", 0))
        body = json.loads(self.rfile.read(content_length))
        paths = body.get("files", [])

        if len(paths) < 2:
            self._json_response({"ok": False, "error": "至少需要2个文件"})
            return

        # Generate output filename
        ts = time.strftime("%Y%m%d_%H%M%S")
        output = os.path.join(OUTPUT_DIR, f"joined_{ts}.mp4")

        try:
            concat_file = tempfile.NamedTemporaryFile(
                mode='w', suffix='.txt', delete=False, dir=UPLOAD_DIR
            )
            for p in paths:
                escaped = p.replace("'", "'\\''")
                concat_file.write(f"file '{escaped}'\n")
            concat_file.close()

            cmd = [FFMPEG, "-y", "-f", "concat", "-safe", "0",
                   "-i", concat_file.name, "-c", "copy", output]
            r = subprocess.run(cmd, capture_output=True, text=True, timeout=600)
            os.unlink(concat_file.name)

            if r.returncode == 0:
                size_mb = f"{os.path.getsize(output) / (1024*1024):.1f}"
                self._json_response({"ok": True, "output": output, "size_mb": size_mb})
            else:
                self._json_response({"ok": False, "error": r.stderr[-300:]})
        except Exception as e:
            self._json_response({"ok": False, "error": str(e)})

    def _probe(self, path):
        try:
            r = subprocess.run(
                [FFPROBE, "-v", "quiet", "-print_format", "json",
                 "-show_format", "-show_streams", path],
                capture_output=True, text=True, timeout=10
            )
            data = json.loads(r.stdout)
            vs = next((s for s in data.get("streams", []) if s["codec_type"] == "video"), None)
            if not vs:
                return None
            return {
                "duration": float(data.get("format", {}).get("duration", 0)),
                "resolution": f"{vs.get('width', '?')}x{vs.get('height', '?')}",
                "codec": vs.get("codec_name", "?"),
            }
        except Exception:
            return None

    def _json_response(self, data, code=200):
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(json.dumps(data, ensure_ascii=False).encode())


def main():
    print(f"⚡ 闪电视频拼接器")
    print(f"   打开浏览器: http://localhost:{PORT}")
    print(f"   输出目录: {OUTPUT_DIR}")
    print(f"   ffmpeg: {FFMPEG}")
    print(f"   Ctrl+C 退出\n")

    server = http.server.HTTPServer(("127.0.0.1", PORT), Handler)

    # Auto-open browser
    threading.Timer(0.5, lambda: webbrowser.open(f"http://localhost:{PORT}")).start()

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n再见！")
        # Cleanup
        shutil.rmtree(UPLOAD_DIR, ignore_errors=True)
        server.server_close()


if __name__ == "__main__":
    main()
