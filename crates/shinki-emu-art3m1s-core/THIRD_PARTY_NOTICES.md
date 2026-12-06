# Artemis 第三方说明

Art3m1s Core 来源于 Alphaly2K/art3m1s-core，采用 MPL-2.0。公开 fork 为 [`Project-Shinkirou/art3m1s-core`](https://github.com/Project-Shinkirou/art3m1s-core) 的 `shinki-android-isolation` 分支，基于上游 `6a12864cc8387e4b98e09017a9697ec239c386d8`，包含归属标签 `v0.4.0-fix.1`。本适配 crate 与核心同属该 fork，采用 MPL-2.0；完整许可证见仓库根 [LICENSE](../../LICENSE)。

其内部 PF8 库来自 sakarie9/pfs-rs，采用 MIT，保留 [原许可证](../pf8/LICENSE)。其他内部依赖继续保留各自许可证和归属，不因 Family 适配改变授权。

脚本解码依赖 [`asb-decrypt` 1.1.0（`824663bd`）](https://github.com/Alphaly2K/asb-decrypt/tree/824663bd41388ee701ee10348a069005f4b72a1d)，采用 BSD-3-Clause；[原许可证](licenses/asb-decrypt.txt) 随核心二进制分发。此版本的 Cargo 清单未声明许可证，以该提交的 LICENSE 为准。

ShinkiEMU C ABI、SDK 与 host-side 构建辅助来自 [Project-Shinkirou/ShinkiEMU-CoreKit@58d00070ebe02030de1cde9e3d91abd696201067](https://github.com/Project-Shinkirou/ShinkiEMU-CoreKit/tree/58d00070ebe02030de1cde9e3d91abd696201067)，采用 MIT OR Apache-2.0。SDK 共享底层来自 [Project-Shinkirou/RoukakuEngine@794891a13f4daae32046871cba5fa4ca3e3b87db](https://github.com/Project-Shinkirou/RoukakuEngine/tree/794891a13f4daae32046871cba5fa4ca3e3b87db)。可选旧版桥的 CPAL 0.15.3 来自 [RustAudio/cpal](https://github.com/RustAudio/cpal)，采用 Apache-2.0，使用 [Project-Shinkirou/cpal@ecfda841a9140d60bbec1630d47ca91f1a77b8f3](https://github.com/Project-Shinkirou/cpal/blob/ecfda841a9140d60bbec1630d47ca91f1a77b8f3/LICENSE)。

Kira 0.12.5 来自 [tesselode/kira](https://github.com/tesselode/kira)，采用 MIT OR Apache-2.0；[原 MIT 许可证](https://github.com/Project-Shinkirou/kira/blob/d3b2c85160361adcd7c899bfd91c09b31cf7979c/LICENSE-MIT)与[原 Apache-2.0 许可证](https://github.com/Project-Shinkirou/kira/blob/d3b2c85160361adcd7c899bfd91c09b31cf7979c/LICENSE-APACHE)保留。native-owner 生命周期修复与精确来源记录在 MODIFICATIONS。

TLG 图像解码使用 libtlg-rs 0.2.4，采用 MIT。[许可证](../../LICENSES/libtlg-rs-0.2.4.txt)随核心二进制分发。

固定版本及本地差异见 [MODIFICATIONS.md](MODIFICATIONS.md)。商业游戏内容不属于本仓分发内容。
