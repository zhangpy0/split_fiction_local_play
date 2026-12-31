# GitHub Releases 发布指南

本项目**不将编译产物（`.exe` / `.zip`）提交进 Git 仓库**，所有预编译版本统一通过 **GitHub Releases** 分发。

## 1. 构建与校验

在干净的构建环境中执行：

```powershell
.\Build.cmd all
```

成功后会生成：

- `dist/SplitFictionDualKbm-<build_id>.zip`（仅包含 `SplitFictionDualKbm.exe`、便携说明与 `manifest.json`，不含本地设备配置和日志）
- `dist/SplitFictionDualKbm.exe`（本地日常启动入口，原子替换）

生成校验和文件（PowerShell）：

```powershell
$zip = Get-ChildItem dist\SplitFictionDualKbm-*.zip | Sort-Object LastWriteTime -Descending | Select-Object -First 1
$hash = (Get-FileHash -Algorithm SHA256 $zip.FullName).Hash.ToLower()
"$hash  $($zip.Name)" | Set-Content -Encoding ascii "dist\$($zip.BaseName).sha256"
```

也可以从 ZIP 中提取 `manifest.json` 一并上传，方便用户直接核对构建来源与测试状态：

```powershell
Add-Type -AssemblyName System.IO.Compression.FileSystem
$archive = [System.IO.Compression.ZipFile]::OpenRead($zip.FullName)
try {
    $entry = $archive.Entries | Where-Object { $_.Name -eq 'manifest.json' } | Select-Object -First 1
    [System.IO.Compression.ZipFileExtensions]::ExtractToFile($entry, "dist\manifest.json", $true)
} finally {
    $archive.Dispose()
}
```

## 2. 上传到 GitHub Release

每次发布上传以下资产（Assets）：

1. `SplitFictionDualKbm-<build_id>.zip`
2. `manifest.json`
3. `SplitFictionDualKbm-<build_id>.sha256`（或将 SHA-256 直接写在 Release 正文中）

> ⚠️ 确认不要误传 `config/`、`logs/`、`runtime/` 或本地 `reports/` 中的个人设备配置与运行日志。

## 3. Release 说明模板

```markdown
### 兼容版本 / Supported Game Build
- Steam `SplitFiction.exe` SHA-256: `b5abb4d50776e557264b9436e842179d913b38263c8643eb943d04e8d04617d1`

### 本次变更 / Changes
- ...

### 构建与验证边界 / Verification Status
- 离线构建与回归测试：已通过（详情见 `manifest.json`）
- 实机游玩验收：`live_gameplay_tested=false`（除非已完成人工实机验收并在此更新说明）

### 校验信息 / Checksums
- 文件：`SplitFictionDualKbm-<build_id>.zip`
- SHA-256：`<hash>`

### 安全提示
- 本工具不修改游戏安装文件，不包含游戏二进制或资源。
- 仅用于正版 Steam 本地同屏双人游玩；若杀软误报，请核对校验和或从源码自行构建。
```
