# Tennis Rally Cut · 网球回合剪辑

在 Codex 中剪辑本地网球录像和直播回放。按原片顺序，把发球到得分结果剪成一分一个章节，导出带原声的 MP4 和回合时间表。适合固定底线机位、16:9、带原声的素材。

[English quick start](README.en.md)

v1.1.0 会单独检查球的落点和接球方最后一次救球。高压后对方还在起跳、追球或被遮挡时，需确认结果在剪辑中可见。旧的分末复核表需补填接球方动作，已有剪辑表仍可使用。导出默认优先 H.265，支持用 `--h264` 选择 H.264，并报告每分钟文件大小。

## 安装

**用 Codex 安装**。把下面这段发给能访问本机文件和网络的 Codex。

> 请从 https://github.com/gongchensu/tennis-rally-cut/releases/latest 下载 tennis-rally-cut 安装包，解压并阅读使用说明。用 Python 3.12 运行 install.py，安装到当前用户目录并验证 doctor 通过。如已有同名技能，保留现有版本并告诉我。安装完成后告诉我如何调用。

**手动安装**。从 [Releases](https://github.com/gongchensu/tennis-rally-cut/releases/latest) 的 Assets 下载 `tennis-rally-cut-v1.1.0.zip`，解压后在 `install.py` 所在目录运行对应命令。建议使用 64 位 Python 3.12。首次安装需要联网获取依赖。

macOS 和 Linux

```sh
python3 install.py
```

Windows

```powershell
py -3.12 install.py
```

看到 `PASS` 后打开新的 Codex 对话。技能默认安装在当前用户的 `.agents/skills/tennis-rally-cut` 下。若新对话仍找不到技能，重启 Codex。安装器会为技能创建独立 Python 环境，并自检识别模型、FFmpeg 和剪辑回归用例。

## 使用

在 Codex 可访问视频的本机目录中发起请求。

> 用 $tennis-rally-cut 剪这段网球直播回放。保留完整回合和原声，一发失误与二发放在同一章。去掉捡球、送球、换边和卡顿整分。请复核最后一球的落点，输出本地 MP4 和回合时间表。

提供一个现有回合表时，Codex 可复用原片时间和缓存做局部修改。脚本先用小图和摘要筛查，再按需要查看原帧，减少反复读取整片的开销。

## 适用范围

- 自动检测生成候选。精剪时需核实真实的发球动作、回合结束、球的落点和卡顿。快速粗剪可先看候选和疑点。
- 换机位后建议先试一小段。静音素材的渲染需要额外适配。
- 已在 Apple 芯片 Mac 上试装，并跑通带原声样片的分析、复核图生成、卡顿筛查和导出。Windows 和 Linux 有安装入口，尚未实机验证。
- 安装器下载运行依赖，剪辑脚本在本机执行。发布包包含脚本和识别模型。需要处理的视频请放在 Codex 能读取的本地目录。

## 更新与反馈

下载新版后，确认要替换本机同名技能时给安装命令追加 `--upgrade`。安装器会先备份旧版。自定义技能父目录可用 `--root`。

遇到剪早、留尾太长或误收送球时，可以在 [Issues](https://github.com/gongchensu/tennis-rally-cut/issues) 提供技能版本、操作系统、机位和出问题的成片时间。有回合表时可补充对应的原片时间。
