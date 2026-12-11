# PDF 连续编号转图片（Windows 11）

## 功能
- 添加多份 PDF，支持拖放。
- 可选择文件夹批量导入 PDF；勾选“包含子文件夹”后会递归扫描下级目录。
- 列表顺序就是转换顺序，可上移/下移。
- 所有 PDF 输出到同一目录，编号跨 PDF 连续递增。
- 默认输出 `001.png、002.png、003.png`。
- 支持 PNG / JPG、起始编号、补零位数、DPI。
- 检测到同名输出文件时会停止，不会静默覆盖。

## 运行源码
安装 Python 3.10 或更新版本，然后在此文件夹打开终端执行：

```bat
python -m pip install -r requirements.txt
python app.py
```

## 打包成独立 EXE
在 Windows 11 上双击 `build_exe.bat`。首次打包需要联网安装依赖。
完成后 EXE 位于 `dist\PDF连续编号转换器.exe`。

注意：本压缩包提供源码和打包脚本，不包含已编译的 Windows EXE。

## 不在本机安装 Python：通过 GitHub 自动打包
项目已附带 GitHub Actions 配置：`.github/workflows/build-windows.yml`。

1. 将整个项目文件夹上传到你自己的 GitHub 仓库（包含隐藏的 `.github` 文件夹）。
2. 打开仓库的 **Actions** 页面，选择 **Build Windows EXE**。
3. 点击 **Run workflow** 并等待运行完成。
4. 打开成功的工作流记录，在页面底部 **Artifacts** 下载 `PDF连续编号转换器-Windows-x64`，解压即可得到 EXE。

GitHub 会在 Windows 构建环境中生成 EXE；当前提供的源码包本身不含已编译程序。
