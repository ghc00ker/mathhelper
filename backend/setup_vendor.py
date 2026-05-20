"""一键下载前端依赖到本地, 让项目可以完全离线 / 不依赖任何 CDN。

下载目标:
    frontend/vendor/
        tailwind.js
        marked.min.js
        katex.min.css        katex.min.js
        auto-render.min.js
        mathlive.min.js
        fonts/KaTeX_*.woff2   (约 20 个字体文件)

多个镜像源自动回退 (jsdelivr / unpkg / npmmirror), 已存在的文件会跳过。

用法:
    python setup_vendor.py            # 仅下载缺失文件
    python setup_vendor.py --force    # 强制重新下载所有文件
"""
from __future__ import annotations

import sys
from pathlib import Path
from urllib.error import URLError
from urllib.request import Request, urlopen

PROJ = Path(__file__).resolve().parent.parent
FRONTEND = PROJ / "frontend"
VENDOR = FRONTEND / "vendor"

# KaTeX 0.16.11 字体名 (只下 woff2 — 现代浏览器全支持)
KATEX_FONTS = [
    "KaTeX_AMS-Regular",
    "KaTeX_Caligraphic-Bold", "KaTeX_Caligraphic-Regular",
    "KaTeX_Fraktur-Bold", "KaTeX_Fraktur-Regular",
    "KaTeX_Main-Bold", "KaTeX_Main-BoldItalic",
    "KaTeX_Main-Italic", "KaTeX_Main-Regular",
    "KaTeX_Math-BoldItalic", "KaTeX_Math-Italic",
    "KaTeX_SansSerif-Bold", "KaTeX_SansSerif-Italic", "KaTeX_SansSerif-Regular",
    "KaTeX_Script-Regular",
    "KaTeX_Size1-Regular", "KaTeX_Size2-Regular",
    "KaTeX_Size3-Regular", "KaTeX_Size4-Regular",
    "KaTeX_Typewriter-Regular",
]


def _katex_urls(rel: str) -> list[str]:
    """KaTeX 0.16.11 资源的多镜像 URL 列表。"""
    return [
        f"https://cdn.jsdelivr.net/npm/katex@0.16.11/dist/{rel}",
        f"https://unpkg.com/katex@0.16.11/dist/{rel}",
        f"https://registry.npmmirror.com/katex/0.16.11/files/dist/{rel}",
    ]


# (本地相对路径, [候选 URL...]) 列表
ASSETS: list[tuple[str, list[str]]] = [
    # Tailwind Play CDN — 单文件运行时 (~80KB)
    ("tailwind.js", [
        "https://cdn.tailwindcss.com",
        "https://unpkg.com/@tailwindcss/browser",
    ]),

    # marked (Markdown 解析)
    ("marked.min.js", [
        "https://cdn.jsdelivr.net/npm/marked@13.0.3/marked.min.js",
        "https://unpkg.com/marked@13.0.3/marked.min.js",
        "https://registry.npmmirror.com/marked/13.0.3/files/marked.min.js",
    ]),

    # KaTeX
    ("katex.min.css",       _katex_urls("katex.min.css")),
    ("katex.min.js",        _katex_urls("katex.min.js")),
    ("auto-render.min.js",  _katex_urls("contrib/auto-render.min.js")),

    # MathLive — 始终用最新版, 一个文件
    ("mathlive.min.js", [
        "https://unpkg.com/mathlive/dist/mathlive.min.js",
        "https://cdn.jsdelivr.net/npm/mathlive/dist/mathlive.min.js",
        "https://registry.npmmirror.com/mathlive/latest/files/dist/mathlive.min.js",
    ]),
]

# 追加 KaTeX 字体 (放到 vendor/fonts/, 与 katex.min.css 的相对引用匹配)
for _font in KATEX_FONTS:
    ASSETS.append((
        f"fonts/{_font}.woff2",
        _katex_urls(f"fonts/{_font}.woff2"),
    ))


def _download(url: str, dest: Path, timeout: int = 30) -> bool:
    try:
        req = Request(url, headers={"User-Agent": "Mozilla/5.0 setup_vendor"})
        with urlopen(req, timeout=timeout) as resp:
            data = resp.read()
        if not data or len(data) < 32:
            print(f"    [warn] {url}: 内容过小 ({len(data)} 字节), 跳过", file=sys.stderr)
            return False
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(data)
        size_kb = len(data) / 1024
        print(f"    [ok ] {url}  ({size_kb:.1f} KB)")
        return True
    except (URLError, TimeoutError, ConnectionError) as e:
        print(f"    [fail] {url}: {e}", file=sys.stderr)
        return False
    except Exception as e:  # noqa: BLE001
        print(f"    [error] {url}: {type(e).__name__}: {e}", file=sys.stderr)
        return False


def _ensure_asset(rel_path: str, urls: list[str], force: bool) -> bool:
    dest = VENDOR / rel_path
    if dest.exists() and dest.stat().st_size > 0 and not force:
        return True
    print(f"  ↓ {rel_path}")
    for url in urls:
        if _download(url, dest):
            return True
    return False


def main() -> int:
    force = "--force" in sys.argv
    VENDOR.mkdir(parents=True, exist_ok=True)

    print(f"[setup_vendor] target = {VENDOR}")
    if force:
        print("[setup_vendor] --force: 重新下载全部文件")

    ok = skipped = fail = 0
    fail_files: list[str] = []
    for rel_path, urls in ASSETS:
        dest = VENDOR / rel_path
        if dest.exists() and dest.stat().st_size > 0 and not force:
            skipped += 1
            continue
        if _ensure_asset(rel_path, urls, force):
            ok += 1
        else:
            fail += 1
            fail_files.append(rel_path)

    print(f"\n[setup_vendor] 完成: ok={ok}, skipped={skipped}, fail={fail}")
    if fail:
        print("[setup_vendor] 以下文件下载失败 (会影响前端运行):", file=sys.stderr)
        for f in fail_files:
            print(f"  - {f}", file=sys.stderr)
        print("\n所有镜像都不通的话, 请手动从能上网的机器下载这些文件, 放到:",
              file=sys.stderr)
        print(f"  {VENDOR}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
