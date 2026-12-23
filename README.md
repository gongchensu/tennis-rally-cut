# Tennis Rally Cut · 网球回合剪辑

在 Codex 中剪辑本地网球录像和直播回放。按原片顺序，把发球到得分结果剪成一分一个章节，导出带原声的 MP4 和回合时间表。适合固定底线机位、16:9、带原声的素材。

[English quick start](README.en.md)

## v1.5.0 集锦逐分核验发球

比赛和个人集锦默认从发球准备保留到得分结果。只有明确要求截取局部时才从中途开始。用 `render --highlights 全回合表 发球复核目录` 导出时，逐分核对原编号、所有发球片段、起止时间和已核发球记录。漏掉一发、只剩相持、裁掉结果或发球待核都会中止导出。复用片段时同样先执行 `starts --check --full-cuts 全回合表`。具体步骤见技能目录的 SKILL.md。

## v1.4.0 预览限量和断点恢复

本地生成的复核图和现场报分音频可能在多轮对话中累积，触发 HTTP 413。每批预览前预估用量，默认 30 MiB 起缩小批次，预计达到 45 MiB 时停止回传媒体。实际服务限制可能不同。没有可用会话记录时采用较小的本地额度。逐分结果按批保存，恢复时校验副本再复核未决项。只压缩预览，不改变原片或成片。详见[使用步骤](tennis-rally-cut/references/previews.md)。

v1.2.0 为每个切点增加全场球路图，复核最后触拍、仍在飞行的球和最终结果。同分内每次发球都要核对落地反弹、网底落球或凌空处理。看不清界内外时保留接发反应，不推定下一次是二发。已有剪辑表可继续用，旧复核记录需补证据。


## 可选的逐分比分条

v1.3.0 可配合 [tennis-match-analysis 1.1.0 以上](https://github.com/gongchensu/tennis-match-analysis) 使用。分别安装后，先用分析技能核对逐分得主，生成 scores.json，再从原片和同编号分段表导出。在解压目录运行以下示例时请使用已安装技能的 scripts/run.py 路径。

```sh
python3 tennis-rally-cut/scripts/run.py render source.mp4 cuts.csv scored.mp4 --scoreboard scores.json --cache scored-parts
```

左上角显示姓名、发球人、回合编号、局次、各盘局分及开球前小分。同一分多段共用一个比分。改判后按相同缓存路径另存新版。暂判需要 --score-preview，可用 --score-font 指定中文字体。盘末有足够死球尾留时可加 --score-tail 0.5。普通剪辑仍可独立使用。

## 安装

**用 Codex 安装**。把下面这段发给能访问本机文件和网络的 Codex。

> 请从 https://github.com/gongchensu/tennis-rally-cut/releases/latest 下载 tennis-rally-cut 安装包，解压并阅读使用说明。用 Python 3.12 运行 install.py，安装到当前用户目录并验证 doctor 通过。如已有同名技能，保留现有版本并告诉我。安装完成后告诉我如何调用。

**手动安装**。从 [Releases](https://github.com/gongchensu/tennis-rally-cut/releases/latest) 的 Assets 下载 `tennis-rally-cut-v1.5.0.zip`，解压后在 `install.py` 所在目录运行对应命令。建议使用 64 位 Python 3.12。首次安装需要联网获取依赖。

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
