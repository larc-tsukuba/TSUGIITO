# Register the monthly update with the Windows Task Scheduler: the first Saturday of every month at 02:00, or at the next start of
# the PC when it was off. It runs as the signed-in user, without administrator rights, and never two at a time.
#   powershell -ExecutionPolicy Bypass -File pipeline\register_task.ps1            build only; the author publishes
#   powershell -ExecutionPolicy Bypass -File pipeline\register_task.ps1 -Publish   build and publish
# Remove it with: Unregister-ScheduledTask -TaskName "TSUGIITO monthly update"
param([switch]$Publish)
$ErrorActionPreference = "Stop"
$source = (& wsl.exe -e wslpath -a ($PSScriptRoot -replace '\\', '/')).Trim()
& wsl.exe -e bash -c "mkdir -p ~/tsugiito-update && cp '$source/scheduled_update.sh' ~/tsugiito-update/"
if ($LASTEXITCODE) { throw "The script could not be copied into WSL" }
$command = "PUBLISH=$([int][bool]$Publish) bash ~/tsugiito-update/scheduled_update.sh"
$user = [Security.Principal.WindowsIdentity]::GetCurrent().User.Value
$xml = @"
<?xml version="1.0" encoding="UTF-16"?>
<Task version="1.2" xmlns="http://schemas.microsoft.com/windows/2004/02/mit/task">
  <RegistrationInfo><Description>Monthly data update of TSUGIITO</Description></RegistrationInfo>
  <Triggers>
    <CalendarTrigger>
      <StartBoundary>2027-01-01T02:00:00</StartBoundary>
      <ScheduleByMonthDayOfWeek>
        <Weeks><Week>1</Week></Weeks>
        <DaysOfWeek><Saturday /></DaysOfWeek>
        <Months><January /><February /><March /><April /><May /><June /><July /><August /><September /><October /><November /><December /></Months>
      </ScheduleByMonthDayOfWeek>
    </CalendarTrigger>
  </Triggers>
  <Principals><Principal id="Author"><UserId>$user</UserId><LogonType>InteractiveToken</LogonType><RunLevel>LeastPrivilege</RunLevel></Principal></Principals>
  <Settings>
    <MultipleInstancesPolicy>IgnoreNew</MultipleInstancesPolicy>
    <DisallowStartIfOnBatteries>false</DisallowStartIfOnBatteries>
    <StopIfGoingOnBatteries>false</StopIfGoingOnBatteries>
    <StartWhenAvailable>true</StartWhenAvailable>
    <WakeToRun>false</WakeToRun>
    <ExecutionTimeLimit>P2D</ExecutionTimeLimit>
  </Settings>
  <Actions Context="Author"><Exec>
    <Command>conhost.exe</Command>
    <Arguments>--headless wsl.exe -e bash -lc "$command"</Arguments>
  </Exec></Actions>
</Task>
"@
Register-ScheduledTask -TaskName "TSUGIITO monthly update" -Xml $xml -Force | Out-Null
Get-ScheduledTask -TaskName "TSUGIITO monthly update" | Get-ScheduledTaskInfo | Select-Object TaskName, NextRunTime
