# ⚡ 闪电视频拼接器 (Lightning Video Joiner)

无重编码拼接MP4视频，速度极快。

## macOS 使用

### 1. 安装ffmpeg（如果还没有）
```bash
brew install ffmpeg
```

### 2. 运行
```bash
python3 video_joiner_web.py
```

浏览器自动打开，拖拽视频进去就行。

### 功能
- ⚡ 无重编码 — 纯stream copy，10GB视频也秒拼
- 🖱 拖拽添加 + 拖拽排序
- 🔍 自动检测分辨率/编码/时长
- ❌ 分辨率不同自动拒绝
- 📁 输出到桌面

### 要求
- Python 3.6+（macOS自带）
- ffmpeg
- 零其他依赖
