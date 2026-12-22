# DouK 声稿 · DouK Studio

Windows 64 位桌面工具。粘贴抖音作者主页链接，可以把每条视频的标题、发布文案、口播和互动数据整理到 Excel。也可以直接转写本地音视频。

**[下载 Windows 离线安装包](https://github.com/xietiantian6877-lab/DouK-Studio/releases/latest)**　·　[使用说明](使用说明.md)

## 安装

在发行页下载 `Install-DouK.cmd` 和文件名以 `.001` 到 `.004` 结尾的四个分卷，放在同一个文件夹，保留原文件名。双击 `Install-DouK.cmd`，脚本会合并分卷、核对 SHA-256 并打开安装向导。选择一个空目录安装。

分卷总计约 2.36 GB。下载、合并和安装都在同一块硬盘时，建议开始前预留 9 GB 空间。安装成功后可以删除分卷和合并出的安装文件。GitHub 自动生成的 Source code 压缩包只包含源码。

安装版内置 DouK-Downloader 5.8、Python、FFmpeg、Whisper large-v3-turbo 模型和 CUDA 12 运行组件。支持 CPU 转写，使用 NVIDIA GPU 需要兼容的显卡驱动。安装和本地转写可以离线完成，抖音采集需要联网和有效登录。

## 第一次使用

1. 启动 **DouK-Studio.exe**，等待自检。采集抖音作品前，在「偏好设置」中指定已登录的 DouK，或填写自己的独立 Cookie，点击「保存设置」。
2. 在「文案提取」粘贴作者主页或分享链接，选择全部视频或指定页数。只需要标题、发布文案和互动数据时，取消「提取口播」即可跳过视频下载。
3. 需要口播时选择下载目录，按需勾选「保留视频」。已有音视频可以直接选「本地文件」，无需抖音登录。
4. 双击一行查看全文，点击列名排序，点击「导出 Excel」保存所有已取得的结果。开始新任务前，请先导出要保留的数据。

## 导出内容

工作簿按点赞数降序排列，含视频明细和账号汇总。明细分列保存视频标题、发布文案、口播、作品 ID、链接、发布时间、时长、点赞、评论、收藏和分享数。超长文本会拆到续页。本地文件没有平台互动数据时，对应单元格留空。

采集范围取决于当前账号可见且平台实际返回的视频，不包含图集。语音识别结果可能有误，请在引用前核对原音。请只处理有权访问和使用的内容。

## 本地数据

独立 Cookie 由当前 Windows 用户加密保存。偏好设置位于 `workspace/settings.json`，转写缓存位于 `workspace/speech.db`。分享问题截图、日志或源码前，请移除个人信息，不要上传配置目录。

## 开发与许可

桌面端使用 Python 3.13 和 PySide6，采集进程使用 Python 3.12，语音进程使用 Python 3.14。准备好对应依赖后可以运行 `py -3.13 -B -X utf8 studio\bootstrap.py`。

本项目基于 JoeanAmier 的 [TikTokDownloader 5.8](https://github.com/JoeanAmier/TikTokDownloader/tree/207e2184e1004f4f5bf87fb69231f3bb5731adbb) 扩展，属于独立项目。上游源码位于 [studio/upstream](studio/upstream)。扩展与上游同按 [GNU GPL v3](LICENSE) 提供，第三方组件沿用各自许可。
