# BoardDelta

当两端已经有同一张底图时，可以只发送下一张截图的差分补丁。收件方能恢复新文件的每一个字节。适合连续板书、演示文稿和变化范围较小的 JPEG 截图。

核心只有 [boarddelta.py](boarddelta.py)，使用 Python 3.11 及以上版本的标准库。它只处理传入的字节和文件，不会截屏或联网。

## 命令行

在仓库目录执行以下命令。两端需要完全相同的 `before.jpg`。输出路径必须是新文件。

```sh
python -m boarddelta pack before.jpg after.jpg update.bdl
python -m boarddelta unpack before.jpg update.bdl restored.jpg
```

也可运行 `python -m pip install .` 安装本地包，之后直接使用 `boarddelta pack` 和 `boarddelta unpack`。

## 在 Python 中使用

```python
from pathlib import Path
from boarddelta import pack, unpack

base = Path("before.jpg").read_bytes()
current = Path("after.jpg").read_bytes()
patch = pack(base, current)
assert unpack(base, patch) == current
```

生产端应先比较补丁和原文件的长度。如果补丁更大，直接传新文件并更新底图。底图和目标文件各允许 1 字节到 16 MiB。底图不符、补丁截断或还原结果校验失败时，`unpack` 抛出 `ValueError`。

## 实际能省多少

[示例](demo.py) 在内存中生成 1280 × 720 的合成板书，以相同参数编码 JPEG。下表来自一次 Python 3.11、Pillow 11.3.0、zlib 1.3.1 的运行，三次还原均与新文件逐字节相同。

| 变化 | 新图字节数 | 补丁字节数 | 补丁占新图 |
| --- | ---: | ---: | ---: |
| 进度条增加一个像素 | 100,978 | 17,754 | 17.58% |
| 再加三条笔迹 | 104,116 | 34,943 | 33.56% |
| 切换到另一页 | 98,305 | 84,742 | 86.20% |

这些比例只适用于该样本，未计入首次传输底图的成本。换页、噪点、编码参数变化都可能降低收益。复现示例需要额外安装 Pillow。

```sh
python -m pip install Pillow==11.3.0
python demo.py
```

## 原理与边界

JPEG 的一小处变化可能让后续编码发生比特错位。编码器将新文件分为 16 KiB 块，从底图相近位置取最多 32 KiB 作为 DEFLATE 字典。采样匹配较少时，再尝试平移 1 到 7 位，把选中的偏移量随块保存。解码器只需底图和补丁，无需图像解码器。

补丁记录底图和目标的 SHA-256 摘要，用于检查是否还原正确。补丁可能包含原始数据，和截图一样需要妥善保管。此工具不提供加密、身份验证或内容脱敏。

运行 `python -m unittest -v` 检查分块边界、错位、错误底图、损坏数据和命令行的文件保护。采用 [MIT 许可](LICENSE)。
