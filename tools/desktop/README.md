# 拾贝桌面版 0.3.0

在 Windows x64 上运行 `tools/desktop/bin/Shibei.exe`。保留项目目录结构，程序会读取同一目录树中的 `tools/desk`、`tools/bin` 和学习资料。

- 双击程序或按 Ctrl + Alt + B 回到主窗口。
- 主窗口左上角可展开或收起侧栏。悬停显示快捷键 Ctrl + Shift + S。
- 双击桌面「拾贝 · 背单词」可单独启动小窗。拾贝已运行时，按 Ctrl + Alt + R 展开或收起小窗。主窗口能继续播视频。组合键被占用时可用托盘菜单。
- 拖动小窗顶部到任一屏幕边缘，移开鼠标后收成 VocabApp 样式的细长贴边条。收起和展开时将整张卡片的画面缩放，使用 140 毫秒减速动画。鼠标移入贴边条立即展开，也可点击展开。按 Esc 收起。小窗和贴边条拖动时始终限制在屏幕工作区内。点「×」同时关闭两者。
- 单词卡采用 VocabApp 1.5.3 的小窗布局。Enter 表示认识，M 表示模糊，空格表示不认识。答题后原位淡入释义，按 Enter 看下一个词。认识或模糊后，空格和 Z 可以改判为不认识；不认识后，空格也可以看下一个词。Ctrl + Z 撤销。仅碰边展开时不会抢走其他应用的键盘焦点，想用键盘可点一下卡片空白处，或通过快捷键唤出。
- 主窗口顶部「背单词」打开同一个小窗，只刷自己收录的单词。在「词句收录」切换单词、句子和句型，用顶部搜索框查找对应内容。按 Alt + J 可快速查找句型。在「设置」里点「单词卡设置」可调整复习方式、出题顺序和贴边自动收起。
- 点窗口的关闭按钮会收进托盘。要彻底退出，右击托盘图标并选择「退出拾贝」。正常退出时只通知本次启动的后台服务停止。
- 同一个用户在同一端口只运行一个桌面程序。启动参数支持 `--main`、`--mini`、`--review` 和 `--exit`。

## 从代码构建

需要 Windows 10 或 11、.NET Framework 4.8、[Microsoft Edge WebView2 Runtime](https://developer.microsoft.com/microsoft-edge/webview2/) 和已配置好依赖的项目 Python 3.12 x64 虚拟环境。构建前先从托盘退出拾贝。在项目根目录的 PowerShell 中运行以下命令。

```powershell
& .\tools\desktop\build.ps1
& .\tools\desktop\build-runtime.ps1 -VocabData 'D:\personal_project\doing\vocab-app\vocab-app\data'
```

第一条命令从 [官方 NuGet](https://www.nuget.org/packages/Microsoft.Web.WebView2/1.0.4402.50) 获取固定版本 SDK，校验后使用系统 C# 编译器。离线构建可把同一版本的 nupkg 放入 `tools/desktop/packages`。

第二条命令从 Python 安装目录与项目虚拟环境复制运行文件，从 vocab-app 的静态 data 目录复制词典与词书。构建会先用临时路径检查导入，旧版本保存在 `packages/previous-*`。启动时优先使用 `bin/runtime/pythonw.exe`，缺少它时才回退到 `tools/.venv`。词书默认读取 `bin/data`。可通过 `SHIBEI_VOCAB_DATA` 指向其他静态词书。

窗口位置、WebView2 配置和经 Windows 用户密钥加密的服务标识默认保存在 `%LOCALAPPDATA%\Shibei\Desktop\18764`。入口只允许本机对应地址的拾贝页面，外部网页由默认浏览器打开。首次跟读时按系统提示授权麦克风。旧浏览器窗口中的草稿不会自动迁移。

## 隔离验收

```powershell
& .\tools\.venv\Scripts\python.exe -B .\tools\desktop\verify.py
& .\tools\.venv\Scripts\python.exe -B .\tools\desktop\verify-service.py
```

第一条命令用临时网页验证应用窗口、身份校验、音频、全屏和双窗切换。第二条命令使用临时项目副本、只读备份的资料库与最近一次升级备份中的 userdata，测试小窗启动和后台退出。可把备份的 userdata 路径作为最后一个参数传入。两者均使用独立端口和临时 WebView2 配置。

开发时可以用 `STUDY_DESK_PORT` 和 `SHIBEI_DESKTOP_DATA_DIR` 隔离端口与窗口配置。独立运行测试后端时，需为两端设置相同的随机 `SHIBEI_DESKTOP_SESSION`，再为桌面程序设置 `SHIBEI_DESKTOP_NO_START=1`。如需保留由桌面版启动的后台服务，可设置 `SHIBEI_DESKTOP_KEEP_SERVICE=1`。

## 真实资料复测

在项目根目录运行 `tools/.venv/Scripts/python.exe tools/desktop/verify-learning.py <备份目录>`。目录应含 `desk.sqlite` 和 `userdata`。脚本使用临时副本和独立端口，启动隐藏的 WebView2 桌面窗口并验证双窗、单词、语法和视频控制。贴边测试向本次测试的窗体发送 Windows 移动和鼠标消息，不移动用户的鼠标。需要已缓存的 Code.org 神经网络示例。开发时可加 `--screenshots <输出目录>`。

如需恢复本机字幕组件，运行 `tools/desktop/bin/runtime/python.exe tools/desk/transcribe.py --install`。Whisper.cpp、base.en 和许可文件单独放在 `bin/asr`。只有安装命令需要下载，识别时只读本机媒体。构建前请准备 `tools/bin/ffmpeg.exe`。打印文稿通过本机 Edge 或 Chrome 的无界面模式生成 PDF。
