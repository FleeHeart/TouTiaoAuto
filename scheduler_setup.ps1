$ProjectDir = "D:\项目\TouTiaoAuto"
$VenvPython = "$ProjectDir\venv\Scripts\python.exe"

$MorningAction = New-ScheduledTaskAction -Execute $VenvPython -Argument "$ProjectDir\run.py --morning" -WorkingDirectory $ProjectDir
$EveningAction = New-ScheduledTaskAction -Execute $VenvPython -Argument "$ProjectDir\run.py --evening" -WorkingDirectory $ProjectDir

$MorningTrigger = New-ScheduledTaskTrigger -Daily -At "09:30"
$EveningTrigger = New-ScheduledTaskTrigger -Daily -At "16:30"

$Principal = New-ScheduledTaskPrincipal -UserId $env:USERNAME -LogonType S4U -RunLevel Limited

Register-ScheduledTask -TaskName "TouTiaoAuto_Morning" `
    -Action $MorningAction `
    -Trigger $MorningTrigger `
    -Principal $Principal `
    -Description "每日早间科技头条草稿生成 (9:30)" `
    -Force

Register-ScheduledTask -TaskName "TouTiaoAuto_Evening" `
    -Action $EveningAction `
    -Trigger $EveningTrigger `
    -Principal $Principal `
    -Description "每日傍晚商业头条草稿生成 (16:30)" `
    -Force

Write-Host "任务计划注册完成！"
Write-Host "  早间科技: 每天 09:30"
Write-Host "  傍晚商业: 每天 16:30"
Write-Host ""
Write-Host "在「任务计划程序」中搜索 TouTiaoAuto 可查看和管理。"
