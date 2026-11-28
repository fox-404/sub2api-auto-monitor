# 注册 Windows 计划任务：每天 08:00 启动，程序跑到次日 02:00 自动退出
# 用管理员 PowerShell 运行：  powershell -ExecutionPolicy Bypass -File install_task.ps1
# 卸载：                      powershell -ExecutionPolicy Bypass -File install_task.ps1 -Uninstall

param(
    [switch]$Uninstall,
    [switch]$UpdateLogon,
    [string]$TaskName = "Sub2API自动签到抽奖",
    [string]$StartAt  = "08:00"
)

$ErrorActionPreference = "Stop"
$botDir  = Split-Path -Parent $MyInvocation.MyCommand.Path
$pyw     = "D:\program\anaconda\pythonw.exe"
$py      = "D:\program\anaconda\python.exe"
$script  = Join-Path $botDir "main.py"

# 仅更新现有任务的登录方式（不动触发器/动作，不打断正在运行的实例）。
# 用途：解决了"锁屏/未登录时任务不运行"——改成 S4U，不管用户是否登录都跑。
if ($UpdateLogon) {
    $t = Get-ScheduledTask -TaskName $TaskName -ErrorAction Stop
    $t.Principal.LogonType = 'S4U'
    $t.Settings.IdleSettings.StopOnIdleEnd = $false
    Set-ScheduledTask -TaskName $TaskName -Principal $t.Principal -Settings $t.Settings -ErrorAction Stop | Out-Null
    Write-Host "已更新：$TaskName → LogonType=S4U（不管是否登录都运行），StopOnIdleEnd=false" -ForegroundColor Green
    return
}

if ($Uninstall) {
    $t = Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue
    if ($t) {
        Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false
        Write-Host "已删除计划任务：$TaskName" -ForegroundColor Green
    } else {
        Write-Host "未找到计划任务：$TaskName" -ForegroundColor Yellow
    }
    return
}

# ---- 前置检查 ----
if (-not (Test-Path $pyw))    { throw "找不到 pythonw.exe：$pyw" }
if (-not (Test-Path $script)) { throw "找不到 main.py：$script" }
if (-not (Test-Path (Join-Path $botDir "accounts.json"))) {
    throw "找不到 accounts.json，请先填好账号密码"
}

# ---- 已存在则先删掉，避免参数冲突 ----
$existing = Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue
if ($existing) {
    Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false
    Write-Host "已移除同名旧任务，准备重建" -ForegroundColor Yellow
}

# ---- 动作：用 pythonw 无窗口运行 main.py ----
$action = New-ScheduledTaskAction `
    -Execute $pyw `
    -Argument "`"$script`"" `
    -WorkingDirectory $botDir

# ---- 触发器：每天 08:00 ----
$trigger = New-ScheduledTaskTrigger -Daily -At $StartAt

# ---- 设置 ----
# ExecutionTimeLimit 20 小时作为兜底：程序自己会在 02:00 退出，
# 万一卡死，任务计划到点也会强杀，不会拖到第二天。
$settings = New-ScheduledTaskSettingsSet `
    -AllowStartIfOnBatteries `
    -DontStopIfGoingOnBatteries `
    -StartWhenAvailable `
    -ExecutionTimeLimit (New-TimeSpan -Hours 20) `
    -MultipleInstances IgnoreNew `
    -RestartCount 3 `
    -RestartInterval (New-TimeSpan -Minutes 10) `
    -DontStopOnIdleEnd

# ---- 主体：S4U —— 不管用户是否登录都运行（锁屏/注销/重启停在登录界面也能跑）----
# S4U 无需存储密码；如需访问网络共享/映射盘再改用 -LogonType Password -User/-Password。
$principal = New-ScheduledTaskPrincipal -UserId $env:USERNAME -LogonType S4U -RunLevel Limited

Register-ScheduledTask `
    -TaskName $TaskName `
    -Action $action `
    -Trigger $trigger `
    -Settings $settings `
    -Principal $principal `
    -Description "每天 08:00 启动，跑至次日 02:00 自动退出。签到 + 抽奖；S4U 不管是否登录都运行。" `
    -Force | Out-Null

Write-Host ""
Write-Host "计划任务已创建：$TaskName" -ForegroundColor Green
Write-Host "  启动时间 : 每天 $StartAt（错过会尽快补跑）"
Write-Host "  自动退出 : 次日 02:00（程序自身逻辑）"
Write-Host "  强制上限 : 20 小时（任务计划兜底）"
Write-Host "  运行目录 : $botDir"
Write-Host "  执行程序 : $pyw"
Write-Host "  登录方式 : S4U（不管是否登录都运行）"
Write-Host ""
Write-Host "仅更新现有任务的登录方式（不重建）：" -NoNewline
Write-Host "powershell -ExecutionPolicy Bypass -File `"$($MyInvocation.MyCommand.Path)`" -UpdateLogon" -ForegroundColor Cyan
Write-Host "查看：" -NoNewline; Write-Host "Get-ScheduledTask -TaskName '$TaskName'" -ForegroundColor Cyan
Write-Host "立即测试：" -NoNewline; Write-Host "Start-ScheduledTask -TaskName '$TaskName'" -ForegroundColor Cyan
Write-Host "卸载：" -NoNewline; Write-Host "powershell -ExecutionPolicy Bypass -File `"$($MyInvocation.MyCommand.Path)`" -Uninstall" -ForegroundColor Cyan
