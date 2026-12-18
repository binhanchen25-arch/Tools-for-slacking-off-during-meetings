<p align="center">
  <img alt="macOS" src="https://img.shields.io/badge/macOS-14.2%2B-000000?logo=apple&logoColor=white">
  <img alt="Python" src="https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white">
  <img alt="Git LFS" src="https://img.shields.io/badge/Git-LFS-F64935?logo=gitlfs&logoColor=white">
  <img alt="GitHub stars" src="https://img.shields.io/github/stars/binhanchen25-arch/Tools-for-slacking-off-during-meetings">
  <img alt="GitHub forks" src="https://img.shields.io/github/forks/binhanchen25-arch/Tools-for-slacking-off-during-meetings">
</p>

# hymy · Mac 实时字幕

[English](README_EN.md)

在 macOS 上实时采集系统正在播放的音频，并用内置的 Zipformer 模型离线转写成字幕，以浮动窗口展示。开会时开启「静音采集」，可以无声地看到正在播放内容的文字，识别历史保存在本机。

> 仓库名取自「会议摸鱼工具」，应用名为 **hymy**。 认证，组会摸鱼很爽，不听的是时候导师问你，可以吧记录扔给ai，然后回答，还可以作为会议记录，甚至可以用来当视频的字幕，中英文都可以

## 特性

- 🎙️ **系统音频采集**：通过 Core Audio Process Tap 采集 Mac 正在播放的声音，无需麦克风
- 📝 **实时字幕**：本地离线转写，识别结果以字幕浮窗实时显示
- 🔇 **静音采集**：采集期间暂停扬声器播放，停止后自动恢复
- 🕘 **识别历史**：历史记录存入本机 SQLite（`~/Library/Application Support/hymy/history.sqlite3`）
- 🎬 **体验字幕**：内置一段示例音频，无需权限即可先试
- 🔒 **完全离线**：模型内置，转写不依赖网络

## 环境要求

- macOS 14.2 或更新版本
- Xcode 命令行工具（`xcode-select --install`）
- Python 3.11 或更新版本（`model.py` 依赖 `hashlib.file_digest`）
- Git LFS（仓库中的模型大文件通过 LFS 托管）

```bash
# 安装 Git LFS（Homebrew）
brew install git-lfs
git lfs install
```

## 安装（开发运行）

```bash
# 1. 克隆仓库
git clone https://github.com/binhanchen25-arch/Tools-for-slacking-off-during-meetings.git
cd Tools-for-slacking-off-during-meetings

# 2. 拉取模型大文件（未安装 LFS 时克隆得到的是指针文件）
git lfs pull

# 3. 安装依赖、编译音频采集组件、校验模型
./setup.sh
```

`setup.sh` 会完成：创建 `.venv` 虚拟环境 → 安装依赖 → 用 Swift 编译 `native/tap.swift` → 生成 `hymy.app` → 校验/下载模型。

> 若默认 Python 版本低于 3.11，可用 `PYTHON=/路径/python3 ./setup.sh` 指定解释器。

运行：

```bash
open ./hymy.app
```

## 打包（正式分发）

```bash
./release/package.sh
```

脚本会自动检测当前机器架构（Apple 芯片 / Intel），用 PyInstaller 把 Python 运行时和模型一并打入 `.app`，输出到 `dist/`：

- `hymy-0.1-macOS-Apple-Silicon.zip`
- `hymy-0.1-macOS-Intel.zip`

> 打包只能在对应架构的 Mac 上进行，无法交叉打包；打包过程需要联网下载第三方许可证文本。

## 使用

1. 解压 ZIP，把 `hymy.app` 拖入「应用程序」，然后打开。
2. 点击「开始采集」，按系统提示允许**系统音频录制**权限，再播放一段有讲话的音频。
3. 勾选「静音采集」后，采集期间可保持无声；识别历史在主窗口查看。
4. 点击「体验字幕」可先试内置样例，无需授权。
5. 点击「显示浮窗」在屏幕上悬浮展示字幕。

**首次打开提示**：当前版本尚未经过 Apple 公证，下载到其他 Mac 后系统可能拦截首次打开，请先确认文件来源。如信任来源，可参考 Apple 的说明处理：<https://support.apple.com/zh-cn/102445>

## 目录结构

```
.
├── hymy.py               # 主程序：macOS 窗口、会话控制、字幕展示
├── model.py              # 模型校验与下载（sha256 校验）
├── recognition.py        # 音频流接入 + Zipformer 识别
├── history.py            # 本地 SQLite 历史记录
├── native/
│   ├── tap.swift         # Core Audio 系统音频采集（Swift）
│   └── Info.plist        # 应用元数据
├── models/               # Zipformer 模型（onnx 走 Git LFS）
│   └── zipformer-zh-en/
├── release/
│   ├── package.sh        # 正式打包脚本
│   ├── hymy.spec         # PyInstaller 配置
│   ├── 使用说明.txt       # 分发版说明书
│   └── Model-notice.txt  # 模型来源说明
├── setup.sh              # 开发环境安装脚本
└── requirements.txt      # Python 依赖
```

## 模型与许可

内置模型为 sherpa-onnx 的中英双语流式 Zipformer，来源见 `release/Model-notice.txt`，采用 Apache License 2.0。第三方组件（ONNX Runtime、PyObjC、Python 等）的许可证随应用提供，位于 `hymy.app/Contents/Resources/Licenses`。
