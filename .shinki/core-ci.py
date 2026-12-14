#!/usr/bin/env python3
"""Build the native Artemis adapter and produce the CoreKit Cargo receipt."""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys


ROOT = Path(__file__).resolve().parents[1]
WINDOWS = "x86_64-pc-windows-msvc"
LINUX = "x86_64-unknown-linux-gnu"
MACOS = ("aarch64-apple-darwin", "x86_64-apple-darwin")
ANDROID = {"aarch64-linux-android": "arm64-v8a", "x86_64-linux-android": "x86_64"}
TARGETS = (WINDOWS, LINUX, *MACOS, *ANDROID)
NDK_REVISION = "30.0.16248370"
ANDROID_API = 28
PACKAGE = "shinki-emu-art3m1s-core"
ADAPTER_MANIFEST = ROOT / "crates" / PACKAGE / "Cargo.toml"


def command_output(env, *command):
    return subprocess.check_output(command, cwd=ROOT, env=env, text=True).strip()


def require_tools(env, *names):
    for name in names:
        if not shutil.which(name, path=env["PATH"]):
            raise RuntimeError(f"{name} is required on the native build PATH")


def export_for_closure(env, name, value):
    if path := env.get("GITHUB_ENV"):
        with Path(path).open("a", encoding="utf-8") as stream:
            print(f"{name}={value}", file=stream)


def add_link_flag(env, flag):
    flags = env.get("CARGO_ENCODED_RUSTFLAGS", "\x1f".join(env.get("RUSTFLAGS", "").split()))
    env["CARGO_ENCODED_RUSTFLAGS"] = f"{flags}\x1f-C\x1flink-arg={flag}" if flags else f"-C\x1flink-arg={flag}"


def check_reviewed_attribution(env):
    if not (attribution := env.get("CORE_ATTRIBUTION")):
        return
    path = Path(attribution)
    if path.is_absolute() or ".." in path.parts:
        raise RuntimeError("attribution must be a Git-tracked path relative to the producer")
    data = json.loads(command_output(env, "git", "show", f"HEAD:{path.as_posix()}"))
    upstream = data["upstream_identity"]
    repo = "https://github.com/Alphaly2K/art3m1s-core"
    if upstream["repo"] != repo or upstream["ref_kind"] != "tag":
        raise RuntimeError("attribution must name an official Artemis upstream tag")
    ref = f"refs/tags/{upstream['ref_name']}"
    command_output(env, "git", "check-ref-format", ref)
    peeled = f"{ref}^{{}}"
    listed = command_output(env, "git", "ls-remote", "--exit-code", repo, ref, peeled)
    refs = {name: commit for commit, name in (line.split("\t") for line in listed.splitlines())}
    commit = refs.get(peeled, refs[ref])
    if upstream["commit"] != commit:
        raise RuntimeError(f"reviewed commit differs from upstream tag {ref}")
    if command_output(env, "git", "rev-parse", "--is-shallow-repository") == "true":
        subprocess.run(["git", "fetch", "--no-tags", "--unshallow", "origin"],
                       cwd=ROOT, env=env, check=True)
    subprocess.run(["git", "merge-base", "--is-ancestor", commit, "HEAD"],
                   cwd=ROOT, env=env, check=True)


def windows_environment():
    env = os.environ.copy()
    if env.get("VSCMD_ARG_TGT_ARCH") != "x64":
        vswhere = Path(env["PROGRAMFILES(X86)"]) / "Microsoft Visual Studio/Installer/vswhere.exe"
        install = subprocess.check_output(
            [str(vswhere), "-latest", "-products", "*", "-requires",
             "Microsoft.VisualStudio.Component.VC.Tools.x86.x64", "-property", "installationPath"],
            text=True,
        ).strip()
        if not install:
            raise RuntimeError("Visual Studio with x64 C++ build tools is required")
        vcvars = Path(install) / "VC/Auxiliary/Build/vcvars64.bat"
        shell = env["COMSPEC"]
        settings = subprocess.check_output(
            f'"{shell}" /d /s /c ""{vcvars}" >nul && set"',
            executable=shell,
            text=True,
        )
        for line in settings.splitlines():
            if "=" in line and not line.startswith("="):
                key, value = line.split("=", 1)
                env[key.upper()] = value
    redist = env["VCTOOLSREDISTDIR"]
    if not Path(redist, "x64").is_dir():
        raise RuntimeError("MSVC x64 redistributables are required for the native closure")
    llvm = Path(env.setdefault("LIBCLANG_PATH", str(Path(env["PROGRAMFILES"]) / "LLVM/bin")))
    if not (llvm / "libclang.dll").is_file():
        raise RuntimeError(f"libclang.dll missing from {llvm}")
    for tool in ("git", "cl", "cmake", "ninja"):
        if not shutil.which(tool, path=env["PATH"]):
            raise RuntimeError(f"{tool} is not on the MSVC build PATH")
    export_for_closure(env, "VCToolsRedistDir", redist)
    return env


def unix_environment(env, target, scratch):
    if target in MACOS:
        if target == "x86_64-apple-darwin":
            if env.get("RUNNER_ENVIRONMENT") == "github-hosted" and not shutil.which("nasm", path=env["PATH"]):
                subprocess.run(["brew", "install", "nasm"], env=env, check=True)
            require_tools(env, "nasm")
        require_tools(env, "xcrun", "cmake", "git", "make", "ninja", "pkg-config")
        env["SDKROOT"] = command_output(env, "xcrun", "--sdk", "macosx", "--show-sdk-path")
        env["MACOSX_DEPLOYMENT_TARGET"] = "13.0"
        clang = Path(command_output(env, "xcrun", "--sdk", "macosx", "--find", "clang"))
        libclang = Path(env.setdefault("LIBCLANG_PATH", str(clang.parent.parent / "lib")))
        if not (libclang / "libclang.dylib").is_file():
            raise RuntimeError(f"libclang.dylib missing from {libclang}")
        add_link_flag(env, "-Wl,-headerpad_max_install_names")
        return ("xcrun", "nm", "-gUj")

    packages = ["build-essential", "clang", "libclang-dev", "ninja-build", "pkg-config"]
    if target.startswith("x86_64-"):
        packages.append("nasm")
    if target == LINUX:
        packages += ["libasound2-dev", "patchelf"]
    if env.get("RUNNER_ENVIRONMENT") == "github-hosted":
        subprocess.run(["sudo", "apt-get", "update"], env=env, check=True)
        subprocess.run(["sudo", "apt-get", "install", "-y", *packages], env=env, check=True)
    require_tools(env, "cc", "c++", "clang", "cmake", "git", "make", "ninja", "pkg-config")
    if target.startswith("x86_64-"):
        require_tools(env, "nasm")
    if target == LINUX:
        require_tools(env, "nm", "patchelf")
        add_link_flag(env, "-Wl,-rpath,$ORIGIN")
        return ("nm", "-D", "--defined-only")

    tools = android_environment(env, target, scratch)
    add_link_flag(env, "-Wl,--no-undefined,-z,max-page-size=16384,--enable-new-dtags,-rpath,$ORIGIN")
    return (str(tools / "llvm-nm"), "-D", "--defined-only")


def android_environment(env, target, scratch):
    sdk = env.get("ANDROID_HOME") or env.get("ANDROID_SDK_ROOT")
    configured = env.get("ANDROID_NDK_HOME") or env.get("ANDROID_NDK_ROOT")
    if env.get("RUNNER_ENVIRONMENT") == "github-hosted":
        if not sdk:
            raise RuntimeError("the Android SDK is required on the hosted runner")
        ndk = Path(sdk) / "ndk" / NDK_REVISION
        if not (ndk / "source.properties").is_file():
            sdkmanager = Path(sdk) / "cmdline-tools/latest/bin/sdkmanager"
            command = [str(sdkmanager), f"--sdk_root={sdk}"]
            subprocess.run([*command, "--licenses"], input="y\n" * 100, text=True, env=env, check=True)
            subprocess.run([*command, "--channel=0", f"ndk;{NDK_REVISION}"], env=env, check=True)
    elif configured:
        ndk = Path(configured)
    elif sdk:
        ndk = Path(sdk) / "ndk" / NDK_REVISION
    else:
        raise RuntimeError(f"set ANDROID_NDK_HOME to NDK {NDK_REVISION}")
    ndk = ndk.resolve()
    properties = ndk / "source.properties"
    if not properties.is_file() or not any(
        key.strip() == "Pkg.Revision" and value.strip() == NDK_REVISION
        for key, _, value in (line.partition("=") for line in properties.read_text().splitlines())
    ):
        raise RuntimeError(f"expected Android NDK {NDK_REVISION} at {ndk}")

    llvm = ndk / "toolchains/llvm/prebuilt/linux-x86_64"
    tools = llvm / "bin"
    clang = tools / f"{target}{ANDROID_API}-clang"
    clangxx = tools / f"{target}{ANDROID_API}-clang++"
    ar = tools / "llvm-ar"
    if not all(path.is_file() for path in (clang, clangxx, ar, tools / "llvm-nm")) or not (
        llvm / "sysroot/usr/lib" / target / str(ANDROID_API)
    ).is_dir():
        raise RuntimeError(f"NDK toolchain missing API {ANDROID_API} inputs for {target}")

    # shaderc uses cmake-rs; vcpkg selects its own matching CoreKit triplet.
    scratch.mkdir(parents=True, exist_ok=True)
    toolchain = scratch / "android.toolchain.cmake"
    toolchain.write_text(
        f"set(ANDROID_ABI {ANDROID[target]})\n"
        f"set(ANDROID_PLATFORM android-{ANDROID_API})\n"
        "set(ANDROID_STL c++_shared)\n"
        'include("$ENV{ANDROID_NDK_HOME}/build/cmake/android.toolchain.cmake")\n',
        encoding="utf-8",
    )
    key = target.replace("-", "_")
    env.update({
        "ANDROID_NDK_HOME": str(ndk),
        "ANDROID_NDK_ROOT": str(ndk),
        "CARGO_NDK_PLATFORM": str(ANDROID_API),
        "CARGO_NDK_SYSROOT_PATH": str(llvm / "sysroot"),
        f"CARGO_TARGET_{key.upper()}_LINKER": str(clang),
        f"CC_{key}": str(clang),
        f"CXX_{key}": str(clangxx),
        f"AR_{key}": str(ar),
        f"CMAKE_TOOLCHAIN_FILE_{key}": str(toolchain),
    })
    export_for_closure(env, "ANDROID_NDK_HOME", ndk)
    return tools


def cargo_messages(messages):
    with messages.open(encoding="utf-8") as stream:
        yield from map(json.loads, stream)


def ffmpeg_runtime_dir(messages):
    """Take the desktop test loader path from FFmpeg's own native build report."""
    dirs = set()
    for message in cargo_messages(messages):
        if message["reason"] != "build-script-executed":
            continue
        path = Path(message["out_dir"]) / "native-inputs.json"
        if not path.is_file():
            continue
        report = json.loads(path.read_text(encoding="utf-8"))
        if any(asset["dest"] == "licenses/ffmpeg/copyright" for asset in report["licenses"]):
            dirs.update(str(Path(dll).parent) for dll in report["runtime"] if Path(dll).is_file())
    if len(dirs) != 1:
        raise RuntimeError("expected a single pinned FFmpeg runtime directory in Cargo's native inputs")
    return dirs.pop()


def check_export(messages, target, nm, env):
    suffix = ".dylib" if target in MACOS else ".so"
    images = [
        path
        for message in cargo_messages(messages)
        if message["reason"] == "compiler-artifact"
        and Path(message["manifest_path"]).resolve() == ADAPTER_MANIFEST
        and "cdylib" in message["target"]["crate_types"]
        for path in message["filenames"]
        if path.endswith(suffix)
    ]
    if len(images) != 1:
        raise RuntimeError("expected one adapter cdylib in the Cargo build receipt")
    symbol = "_shinki_emu_query" if target in MACOS else "shinki_emu_query"
    if not any(line.split()[-1:] == [symbol] for line in command_output(env, *nm, images[0]).splitlines()):
        raise RuntimeError(f"{images[0]} does not export {symbol}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--target", required=True, choices=TARGETS)
    parser.add_argument("--mode", required=True, choices=["standalone"])
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    target = args.target
    env = os.environ.copy()
    expected_host = LINUX if target in ANDROID else target
    host = command_output(env, "rustc", "--print", "host-tuple")
    if host != expected_host:
        parser.error(f"{target} requires a {expected_host} runner, found {host}")
    check_reviewed_attribution(env)

    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    messages = out / "cargo.jsonl"
    partial = out / "cargo.jsonl.partial"
    messages.unlink(missing_ok=True)
    partial.unlink(missing_ok=True)
    if target == WINDOWS:
        env = windows_environment()
    scratch = (Path(env.get("RUNNER_TEMP", str(out.parent))) / "artemis").resolve()
    if target == WINDOWS and env.get("RUNNER_ENVIRONMENT") == "github-hosted":
        # SPIRV-Tools produces deeply nested MSVC object paths.
        scratch = Path(scratch.anchor) / "art"
    if target != WINDOWS:
        scratch /= target
        nm = unix_environment(env, target, scratch)
    if target in ANDROID:
        subprocess.run(["rustup", "target", "add", target], cwd=ROOT, env=env, check=True)
    env.setdefault("CARGO_TARGET_DIR", str(scratch / "target"))
    env.setdefault("SHINKI_EMU_WORK_ROOT", str(scratch / "native"))
    flags = ["--manifest-path", str(ADAPTER_MANIFEST), "--locked", "--release", "-p", PACKAGE, "--target", target, "--no-default-features"]

    with partial.open("wb") as stream:
        build = subprocess.run(
            ["cargo", "build", *flags, "--lib", "--message-format=json"],
            cwd=ROOT, env=env, stdout=stream,
        )
    if build.returncode:
        for message in cargo_messages(partial):
            if text := message.get("message", {}).get("rendered"):
                print(text, file=sys.stderr, end="")
        build.check_returncode()

    if target != WINDOWS:
        check_export(partial, target, nm, env)
    if target in ANDROID:
        subprocess.run(
            ["cargo", "test", *flags, "--lib", "--test", "lifecycle", "--no-run"],
            cwd=ROOT, env=env, check=True,
        )
    else:
        loader = {WINDOWS: "PATH", LINUX: "LD_LIBRARY_PATH"}.get(target)
        if loader is not None:
            paths = [ffmpeg_runtime_dir(partial)]
            if env.get(loader):
                paths.append(env[loader])
            env[loader] = os.pathsep.join(paths)
        subprocess.run(
            ["cargo", "test", *flags, "--lib", "--",
             "session::tests::timeline_reset_retires_old_context_and_accepts_new_window_request", "--exact"],
            cwd=ROOT, env=env, check=True,
        )
        subprocess.run(["cargo", "test", *flags, "--test", "lifecycle"], cwd=ROOT, env=env, check=True)
    partial.replace(messages)


if __name__ == "__main__":
    main()
