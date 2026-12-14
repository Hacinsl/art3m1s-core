# Artemis 上游差异

## 固定来源

- 上游：[Alphaly2K/art3m1s-core](https://github.com/Alphaly2K/art3m1s-core)；fork：[Project-Shinkirou/art3m1s-core](https://github.com/Project-Shinkirou/art3m1s-core)。迁移起点来自 fork 的 `shinki-android-isolation` 分支。
- 稳定版 `v0.4.0`（`d47e15e54e46fecfb99a0244c9fe7a4243cac895`）发布于 2026-09-09 14:40:30 UTC。最新稳定版 `v0.4.0-fix.1`（`13bbc8bf2bc36556f9037a65a4fcc3a8c239d07a`）发布于 2026-09-10 07:33:50 UTC，是前者的直接子提交，也是 fork 迁移起点 `a761f0926ee3c7280d696c8c36763500cd319194` 的祖先。两者之间的一笔提交增加了后端无关的视频表面导入（GL、Metal、Vulkan）、运行时图层接口及 C ABI；改用 `v0.4.0` 会退回这套行为。独立构建保留 `v0.4.0-fix.1` 归属及迁移起点，不合入私有渲染提交。
- `shinki-latest` 保留原生修复与嵌入适配历史。适配 crate 使用 Rust 1.99、edition 2024；不修改上游 crate 的 edition。
- 保留 NativeVulkan/NativeMetal、文字、FFmpeg 和许可证。所有平台沿用 vendored Luau 及 Artemis 旧 Lua API 兼容层，沿用产品锁定的 `mlua` 0.12.2、`mlua-sys` `ff96ed786295cae96f43ef1372bd22be0fbf7866` 与 Luau 744。

macOS 保持 NativeMetal，Windows、Linux 和 Android 保持 NativeVulkanHardware。独立 CI 覆盖这四个平台，不构建 iOS 或 OHOS。

Android 动态核心通过 `CoreApi.extension("shinki.emu.android_context", 1)` 在会话启动前绑定当前库的 `ndk_context`，供 CPAL 使用。宿主传入进程生命周期内有效的 `JavaVM*` 与 Application JNI 全局引用，同组参数可重复调用。静态注册与上游独立宿主不变。

## 差异分类

| 类别 | 当前内容 | 处置 |
| --- | --- | --- |
| 输出钩子 | fallible `try_advance_frame` / `try_capture_frame_into`，推进与捕获分离 | 原生 owner 自主调度；统一 C ABI 交付三个有界槽的不可变 CPU lease |
| 生命周期 | 视频音频提取归播放实例所有；停止/替换/关闭取消并 join，清理临时 WAV | 保留必要边界，与通用 AVIO 修复分开 |
| 原生功能修复 | PF8 路径分隔符、AVIO 释放与所有权、onLoad 等待归属 | 独立 PR #5/#7/#9 均已复现失败前/通过后，等待上游合并 |
| 产品策略 | 显式 `NativeVulkanHardware` 选择 Discrete/Integrated/Virtual，拒绝 CPU/未知 adapter | 原 `NativeVulkan`/`PlatformDefault`、FFI 映射及默认设备排序保留 |
| 恢复通知 | 完整成功 load/reset 后生成一次性通知 | 原生 owner 清时钟余量、失效 Host 上下文并增加输出代次；旧 CPU lease 保持有效 |
| 构建闭合 | 适配器使用独立 workspace 和 Cargo.lock，隔离 CPAL 0.18 与旧版桥 CPAL 0.15 的 ALSA 绑定。可选原作者桥使用精确 revision | 保留真实依赖，不改为相邻 Shinki Family 的另一运行路径 |

可选桥 pin：`Alphaly2K/rfvp@ec204312e123b4839cec8e69e6237fb0374e5518`、`Alphaly2K/siglus_rs@28917920a3e5eeb9a5fa60eac31400422cd41fe2`。ShinkiEMU 不启用这两条桥；后者实际提供 `art3m1s-host-audio`。FFmpeg 版本声明已恢复 `9.0.0`，解析版本不变。

## 原生嵌入适配与上游修复

适配入口切换为 `shinki_emu_query`；静态 `artemis_query` 返回同一 `CoreApi`，静态链接启用 `static-core`。删除旧 ProviderModule、Host advance 和必需 PCM sink。诊断先于 describe/probe/open；动态安装共享 diagnostic bridge，静态使用宿主 subscriber。不声明文字或资源 Hook。

会话专属 native owner 创建、驱动和销毁原 VM、Vulkan/Metal、FFmpeg、资源与存档。上游没有设备 mixer，沿用现有 SDK Symphonia/Kira 解码混音，改由该会话的 Kira CPAL backend 持有真实设备；设备失败直接返回错误，不选 NullAudio。取消独立设置原子状态、唤醒 owner 并失效阻塞的 Host window 服务；关闭等待 owner 和音频 worker，库继续驻留。未支持的原生 UI/media 命令仍明确报错。`bgm`、`se`、`voice` 引用的资源不存在时丢弃该条播放命令，缺失的 `loop_file` 只丢弃循环点；`SHINKI_EMU_ARTEMIS_AUDIO_SOURCE` 保留给真正的读取与设备故障。

Kira 采用 `0.12.5`，以发布来源 `v0.12.5` 为基线，使用重放到该版本的 native-owner 生命周期修复 [Project-Shinkirou/kira@d3b2c85160361adcd7c899bfd91c09b31cf7979c](https://github.com/Project-Shinkirou/kira/commit/d3b2c85160361adcd7c899bfd91c09b31cf7979c)。该补丁新增 `stop_and_join`、可 join 的 stream-manager worker、spawn/panic 错误及生命周期测试；Artemis 的 `audio::mixer::run` 在所有退出路径调用 `manager.backend_mut().stop_and_join()`。Artemis 与 ShinkiEMU workspace 统一使用该 0.12.5 revision，避免 `StaticSoundData` 跨 crate 实例不兼容。


音频取消使用独立结果：在源读取之间或 SDK 解码中取消时退出播放任务，再停止并 join 设备；不把正常关闭误报为 mixer 容量错误。只识别 SDK 的 `SHINKI_EMU_AUDIO_CANCELLED`，同时发生的真实读取/解码错误仍保留。音频命令发送区分成功入队、取消和队列故障；取消后 native owner 停止派发并走关闭路径，避免音频 worker 先退出时把正常关闭误报为 `SHINKI_EMU_ARTEMIS_AUDIO_QUEUE`。没有取消的队列断开及 join 后的真实 worker 错误仍返回失败。无窗口 Host 拒绝保留具体 `window.title` / `window.pointer` 操作，不跳过原生请求。

上游窗口位只来自 `WINDOW_QUERY_STATE` 的真实结果：bit0 为全屏、bit1 为最小化。首次运行及一批 `WindowState` 通知处理完后查询，不逐 tick 查询，也不把 `focused` 或 `suspended` 转成这些位。Host 必须同时提供有效 `MODE` 和 `MINIMIZED`；无窗口、不支持查询或返回字段不完整时明确报 `window.query_state` 错误。查询在 snapshot 锁外进行，取消结果结束当前任务并正常关闭，不发布缺失状态。原有失焦、挂起和显式暂停策略保持不变。

读档或重新启动成功后，适配层把新 context epoch 交给 Host。Host 拒绝旧上下文的窗口请求，新上下文继续工作。更换输出代次不会使已交付的 CPU 帧租约失效，也不会改变存档目录或格式。

配置保留 `archive` 文件选择，并增加默认空的 `extra_archive`。配置按字段 ID 解析，顺序不构成 ABI 契约；描述符报告实际 schema 长度。`extra_archive` 是基包父目录内、最多 4096 字节的相对文件路径，由原生 `HostResources::mount_pfs_with_extra` 校验路径及独立 PFS 身份。保留原基包和活动数字卷排序，显式补丁在其后覆盖；散文件、内存 override 和存档优先级不变。不扫描备份、不重命名原文件、不启动转换、不复制旧存档。空值完全保留原行为。

C ABI v3 描述符声明显示名 `Art3m1s`、引擎名 `Artemis`，只声明 `CAP_CPU_SURFACE`，不声明可调渲染分辨率；`open` 收到非 0×0 的 `render_extent` 时返回 `SHINKI_EMU_ARTEMIS_RENDER_EXTENT`。两个配置字段使用中文标签、说明和分组“文件”，并带 `CONFIG_FLAG_FILE_PATH | CONFIG_FLAG_GAME_RELATIVE`；解析与挂载规则不变。

资源挂载与 `system.ini` 读取可通过公开合成 PF6 夹具单独验证，不创建 VM、GPU 或存档目录。测试覆盖配置顺序、默认值、类型/重复/超长拒绝、配置到原生 reader 的实际消费者及输入/已有存档字节不变；这些测试不构成游戏验收。

终之空 2025 可显式选择已核验的停用独立 PFS 补丁，保留原基包、UTF-8 与原分支；不需要 Lua PFS 重写器。只读样本已核对额外 PFS 目录、UTF-8 AST 与所用字体字形覆盖；完整 AST 引用闭包、VM 流程与人工可玩性仍待验收。

Demo 的 cn/en/tw 资源已由原生读取机制覆盖，当前不新增虚构语言 ABI。游戏读取 `conf.language`、Steam 语言及原默认值，现有持久化状态不等于新的引擎配置契约。`bt_trial` 的 `gamestart_trial` 目标及实际图片缺失，`init.trial_script` 没有已安装的生产者。尚无权威 Create2/缺图输入语义或合法目标/别名证据，故保留阻塞；不隐藏按钮、吞掉目标错误或全局禁用有效的透明热区。

CPU 捕获沿用原生完整 stage target，报告实际 L=R；窗口 drawable 变化不改原生尺寸。指针按正在显示帧的会话/输出代次校验，再执行一次 raster→logical 映射。读取成功的存档通知换代，旧输出不再接受输入，但旧租约可在 close 后任意线程释放。

鼠标适配把原生 `hide` 读作空闲自动消隐的开关，而不是立即隐藏：`hide=0` 表示显式可见，非零 `hide` 只开启自动消隐，时长取 `autohide`（毫秒）；未给出正数时长时套用 1 秒默许值。`null` 不修改已有设置。上游 Art3m1s 把 `hide=1` 当成永久隐藏，但 Artemis 脚本自己只能配置 1/5/10 秒与不消去四档，默认档恰好发送 `hide=1, autohide=0`，且脚本层没有绘制光标贴图的入口，按显式隐藏处理会让进入游戏后系统指针永久消失。空闲隐藏在指针活动后解除；核心继续只发送原生命令，不增加绘制或窗口旁路。

宿主滚轮事件（ABI `INPUT_WHEEL`，`y` 为小数行数、正值向上）不再被当作无效输入拒绝。核心把它换算成 Artemis 的两个离散按键 `136`（滚轮上，缺省走日志）与 `137`（滚轮下，缺省走前进），每凑满一格在同一帧给出按下与抬起边沿；高精度滚轮的小数行数在会话内累积，帧末不清零，换会话时归零。此前 ABI 的滚轮事件会落到 `unsupported or invalid native input`，宿主随即把一次正常的滚动判为会话崩溃，而 Artemis 的 `[keyconfig]` 缺省表本来就按这两个键定义滚轮动作。

脚本的 `[mouse] left=/top=` 在核心把自己移到的点写回输入快照后才转给宿主，因此紧接着的 `e:getMousePoint()` 读到的是新位置。原版引擎同步移动游标，脚本的正则模式是“读当前点、加一个固定步长、再发 `[mouse]`”，十步累积到按钮中心；宿主要到下一次指针事件才能回投真实位置，若核心不同步快照，每一步都从同一旧点起算，指针只走完十分之一步就停在错误位置。单轴请求只改该轴，另一轴保持快照里的值。

宿主的指针事件如果是回投脚本刚设过的点（含 3 舞台像素的取整误差、一秒之内），核心只当作回显而不覆盖快照：采纳它会让快照退回上一步，追尾动画因此重复同一步。`mouse_reset` 会把游标“停”到 `(舞台宽, 舞台高)` 再挪回原位，这种越界坐标只写进快照、不转发给宿主，系统光标不会真的飞到右下角。

文本再现标签（`var system=get_message_tags` / `get_backlog_tags`）不再序列化成 `[font size="40"]` 这类标签源码，而是 `标签名,键,值,…` 的令牌串，与脚本用 `explode(",", …)` 两两取参数的读法一致。部分作品的文字排版脚本靠它读取正在生效的 `size`、`spacebottom` 等字体参数，括号写法会让这些查询返回无法解析的字符串。`get_message_tags` 遇到 `id` 为空或 `0`（未定义变量哨兵）时落到当前消息层，让未收到 `[chgmsg]` 前就查询的脚本也能拿到本页标签。

原生 `[dialog]` 的 `dialog_show` 改由 Host 的 `WINDOW_MODAL` 呈现：标题、正文、`hasCancel` 决定 OK/Cancel 按钮，`textfield` 映射为 `MODAL_TEXT_INPUT` 并带初值；答复经核心原有 `submit_dialog_response(accepted, text)` 写回。Host 取消模态视为 Cancel，会话取消时不提交答复。行为对应上游 [Art3m1s `submitDialog`](https://github.com/Alphaly2K/Art3m1s/blob/2234686b9ccde9a4d6721ff0bfe8cf5364472bf7/lib/engine/backends/art3m1s_engine_runtime.dart)。`[exit]` 与 Lua `e:exit()` 由会话以 `SESSION_FINISHED` 结束，不退出进程；`[exit]` 不阻塞脚本，同帧随后排队的 UI 不再呈现。`[yesno]` 在核心中既不发 UI 命令也无答复入口，维持原状。会话级回归（`tests/lifecycle.rs`，需真实 GPU 与音频，默认 `#[ignore]`）以合成 PF6 覆盖 exit、`e:exit()`、确认后退出与取消后继续运行。

Manager 的 `HostPointer` 统一管理原生光标可见性，Slint 游戏区域不再同时声明 `mouse-cursor: none`。Slint 1.17.1 更换控件光标形状时也调用 winit `set_cursor_visible`，Host 在事件分发后重新同步，不能用上次写入值缓存冒充当前 OS 状态。游戏区域以外、失焦、宿主模态/错误/工具面板显示时恢复系统指针并暂停空闲计时；重新进入后重新计时，仍遵守游戏显式隐藏。退出会话清除显式与空闲隐藏，重开不继承旧状态。窗口句柄和指针定位失败保留底层错误。纯逻辑回归覆盖这些状态转换和原生命令映射；Release 真实指针效果由用户人工验收，不自动启动游戏或注入输入。

原生修复分别提交 [PR #5](https://github.com/Alphaly2K/art3m1s-core/pull/5)（onLoad，`ad20b8afd01ce2807510fa4e08629afc8e62345b`）、[PR #7](https://github.com/Alphaly2K/art3m1s-core/pull/7)（PF8，`186ccc17fb10a6c6b3ee931d98a7c9d6830e722e`）及 [PR #9](https://github.com/Alphaly2K/art3m1s-core/pull/9)（AVIO，`348b931068d31bd75eb5ec804967ce4b86448aee`）。最新远端核对均为 open、未合并。packed stereo 使用显式 `(i16, i16)`；同一非对称双声道样本在原 scalar 和 tuple 路径均正确，不将其报告为已证实缺陷。

## 独立构建

各行用适配器目录的 `Cargo.lock` 构建 `shinki-emu-art3m1s-core` 的独立 ABI v3 动态库，导出 `shinki_emu_query`。不启用默认 features 或可选的 RFVP、KRKR、Siglus adapter；沿用官方原生路径的 Vulkan/Metal features 和本 fork 的 FFmpeg 解码。Rust 由 `rust-toolchain.toml` 固定为 1.99.1；本地需 Python 3.11+、rustup、Git、CMake 和 Ninja。

| Rust 目标 | Runner | 原生构建输入 |
| --- | --- | --- |
| `x86_64-pc-windows-msvc` | `windows-2025` | VS x64 C++ 工具链和可再分发库、LLVM/libclang；CoreKit `x64-windows` |
| `x86_64-unknown-linux-gnu` | `ubuntu-24.04` | C/C++、clang/libclang、pkg-config、ALSA 开发库及 patchelf；CoreKit `x64-linux-dynamic` |
| `aarch64-apple-darwin` | `macos-15`（arm64） | 原生 Xcode SDK、libclang 和 pkg-config；CoreKit `arm64-osx`，最低 macOS 13 |
| `x86_64-apple-darwin` | `macos-15-intel`（x64） | 同上，使用 Intel 原生 Xcode；CoreKit `x64-osx` |
| `aarch64-linux-android`、`x86_64-linux-android` | `ubuntu-24.04`（x64） | NDK `30.0.16248370`、API 28；CoreKit `arm64-android-ffmpeg`、`x64-android-ffmpeg` |

```sh
python .shinki/core-ci.py --target x86_64-pc-windows-msvc --mode standalone --out ../artemis-build-input
```

`shinki-emu-abi`、`shinki-emu-sdk`、`shinki-emu-build` 及 FFmpeg 构建辅助固定在 `Project-Shinkirou/ShinkiEMU-CoreKit@58d00070ebe02030de1cde9e3d91abd696201067`。FFmpeg 绑定 `4d990f745d3605142240cb897063af12e20f7c2d` 对旧仓库的引用由适配器 manifest 重定向到同一 CoreKit revision。固定 vcpkg manifest 在 Windows/Linux 提供动态 FFmpeg 7.1.2，在 macOS/Android 使用静态 FFmpeg 7.1.2。manifest 未启用独立的 FFmpeg `ass`/libass feature，本适配无需额外安装该库。源码构建的 shaderc、vendored Luau、Kira 0.12.5 生命周期补丁及适配层的 CPAL 0.18.2 均沿用原锁。

Linux 通过 `$ORIGIN` 加载同目录 FFmpeg，并用 Cargo 原生报告定位测试时的库，不使用系统 FFmpeg 替代。Android 本地把 `ANDROID_NDK_HOME` 设到对应 NDK；CI 从 SDK 选取或安装该 revision。Rust 链接、C/C++、shaderc、FFmpeg/vcpkg 与 bindgen 都以该 NDK 的 API 28 为准；CoreKit 从同一 NDK 解析运行库和许可。无需 cargo-ndk、Vulkan SDK 或 Android Java/AAR 项目。

桌面行运行原窗口上下文换代回归和非忽略的 ABI 生命周期测试，不需要 GPU、音频设备或游戏。Android 两行链接目标专用的单元和生命周期测试，但不在 Linux runner 执行；激活扩展的运行回归仍需要 Android 设备。脚本只将一次成功的 Release Cargo 构建写入 `cargo.jsonl`。CoreKit 从该报告校验库架构并解析 native/许可闭包，保留原 `core-build.json` 声明的通知。

普通 CI 到闭包为止。已审核的归属 JSON 随源提交入库后，可在其 `adapter_branch` 上手动填写 `attribution` 和 `stage-target`，为一个目标执行独立 staging。归属必须仍指向官方 `v0.4.0-fix.1`。固定的 [CoreKit 工作流](https://github.com/Project-Shinkirou/ShinkiEMU-CoreKit/blob/58d00070ebe02030de1cde9e3d91abd696201067/.github/workflows/core-ci.yml) 验证暂存产物和摘要，`upload: false` 禁止上传到公共仓库。本仓工作流不分配或沿用序号、不创建 tag 或 release。

## 人工验收记录

游戏验收由用户在真实 Manager 窗口中进行。独立 CI 不启动游戏。

原生失焦暂停策略保持不变，不添加后台绕过。上游生产前端 [Art3m1s `2234686b9ccde9a4d6721ff0bfe8cf5364472bf7`](https://github.com/Alphaly2K/art3m1s/blob/2234686b9ccde9a4d6721ff0bfe8cf5364472bf7/lib/screens/player_screen.dart#L217-L245) 在 `inactive` 时设置 `_appActive=false`；[帧调度](https://github.com/Alphaly2K/art3m1s/blob/2234686b9ccde9a4d6721ff0bfe8cf5364472bf7/lib/screens/player_screen.dart#L603-L620) 随之停止 ticker。该前端声明 core 0.4.0 兼容，但没有精确 core gitlink；这里只记录源码依据。

已观察到真实窗口可以启动会话，并曾取得实际前台焦点；日志出现字体加载、Ogg 解码和私有自动存档。随后仅得到 `SHINKI_EMU_SESSION_FAILED` 与 `SHINKI_EMU_ARTEMIS_CLOSED`，没有具体底层错误，故保留为未归因失败，不认定可玩流程通过，也不归入旧 PF8/AVIO/onLoad 问题。停止自动化后不继续复现，不主动关闭用户窗口；仍由窗口引用的私有游戏和 runtime 保留，错误日志留在 ignored 工作区。

严格最小钩子仍待上游修复合并。许可见 [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)。
