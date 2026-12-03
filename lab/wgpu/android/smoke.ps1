[CmdletBinding()]
param([Parameter(Mandatory)][string]$Apk, [Parameter(Mandatory)][string]$Temp,
    [string]$Sdk=$env:ANDROID_HOME, [int]$Port=5594, [int]$ServerPort=5053)
$ErrorActionPreference='Stop'
$Temp=[IO.Path]::GetFullPath($Temp)
$Apk=[IO.Path]::GetFullPath($Apk)
$env:ANDROID_USER_HOME=Join-Path $Temp 'android'
$env:ANDROID_EMULATOR_HOME=$env:ANDROID_USER_HOME
$env:ANDROID_AVD_HOME=Join-Path $env:ANDROID_USER_HOME 'avd'
$env:ANDROID_ADB_SERVER_PORT="$ServerPort"
$env:ADB_SERVER_SOCKET="tcp:127.0.0.1:$ServerPort"
$serial="emulator-$Port"; $adb="$Sdk/platform-tools/adb.exe"; $emu="$Sdk/emulator/emulator.exe"
$component='org.twinview.nativepreview/android.app.NativeActivity'
foreach($p in @($Temp,$env:ANDROID_USER_HOME,$env:ANDROID_AVD_HOME)){[IO.Directory]::CreateDirectory($p)|Out-Null}
if (Get-NetTCPConnection -State Listen -EA SilentlyContinue | Where-Object LocalPort -in @($Port,($Port+1),$ServerPort)) {throw 'Choose unused emulator and ADB server ports'}
$name='twinview-parity-smoke';$avd=Join-Path $env:ANDROID_AVD_HOME "$name.avd"
if(!(Test-Path "$avd/config.ini")){
    'no' | & "$Sdk/cmdline-tools/latest/bin/avdmanager.bat" create avd --name $name --path $avd --package 'system-images;android-36;google_apis;x86_64' --device pixel_2
    if($LASTEXITCODE){throw 'Could not create isolated x86_64 device'}
}
$cfg="$avd/config.ini";$txt=[IO.File]::ReadAllText($cfg)
foreach($pair in @(@('hw.lcd.width','640'),@('hw.lcd.height','480'),@('hw.lcd.density','160'),@('hw.cpu.ncore','2'),@('hw.ramSize','2048'))){
    $pat='(?m)^'+[regex]::Escape($pair[0])+'\s*=.*$'
    if([regex]::IsMatch($txt,$pat)){$txt=[regex]::Replace($txt,$pat,$pair[0]+'='+$pair[1])}else{$txt+=[Environment]::NewLine+$pair[0]+'='+$pair[1]}
}
[IO.File]::WriteAllText($cfg,$txt)
function Device {
    & $adb -P $ServerPort -s $serial @args
    if($LASTEXITCODE){throw "ADB command failed: $args"}
}
function Logs { Device logcat -d -s Twinview:I AndroidRuntime:E }
function Wait-Scene([int]$count) {
    for($i=0;$i -lt 50;$i++){
        $lines=@(Logs)
        $hits=@($lines | Select-String 'scene-ready: Vulkan:')
        if($hits.Count -ge $count) { return $hits[-1].Line }
        if($lines -match 'startup failed|rendering failed|FATAL EXCEPTION'){throw ($lines -join [Environment]::NewLine)}
        Start-Sleep -Seconds 2
    }
    throw "No native Vulkan scene-$count log."
}
function Snapshot([string]$name){
    Device shell screencap -p /data/local/tmp/twinview-parity.png | Out-Null
    $p=Join-Path $Temp "$name.png"
    Device pull /data/local/tmp/twinview-parity.png $p | Out-Null
    return $p
}
function Pixels([string]$p) {
    $bm=[Drawing.Bitmap]::FromFile($p)
    try{
        $luma=[Collections.Generic.List[int]]::new()
        $color=[Collections.Generic.HashSet[int]]::new()
        $nonBlack=0
        for($y=[int]($bm.Height*.18);$y -lt $bm.Height*.80;$y+=8){for($x=[int]($bm.Width*.1);$x -lt $bm.Width*.9;$x+=8){
            $c=$bm.GetPixel($x,$y)
            if([Math]::Max([int]$c.R,[Math]::Max([int]$c.G,[int]$c.B)) -gt 18){$nonBlack++}
            [void]$color.Add((($c.R -shr 4) -shl 8) -bor (($c.G -shr 4) -shl 4) -bor ($c.B -shr 4))
            $luma.Add((54*[int]$c.R + 183*[int]$c.G + 19*[int]$c.B) -shr 8)
        }}
        $luma.Sort()
        return [ordered]@{width=$bm.Width;height=$bm.Height;sample_pixels=$luma.Count;nonblack=$nonBlack;colors=$color.Count;median_luma=$luma[[int]($luma.Count/2)]}
    }finally{$bm.Dispose()}
}
$started=$null;$booted=$false
try{
    & $adb -P $ServerPort start-server
    if($LASTEXITCODE){throw 'ADB startup failed'}
    $pa=@('-avd',$name,'-port',"$Port",'-no-window','-no-snapshot','-no-audio','-no-boot-anim','-camera-back','none','-camera-front','none','-gpu','swangle','-cores','2','-memory','2048','-no-metrics')
    $started=Start-Process $emu -ArgumentList $pa -RedirectStandardOutput "$Temp/emulator.stdout.log" -RedirectStandardError "$Temp/emulator.stderr.log" -PassThru
    $clock=[Diagnostics.Stopwatch]::StartNew()
    while($clock.Elapsed.TotalSeconds -lt 175){
        Start-Sleep 2
        $value=& $adb -P $ServerPort -s $serial shell getprop sys.boot_completed 2>$null
        if("$value".Trim() -eq '1'){$booted=$true;break}
        if($started.HasExited){throw "Emulator exit $($started.ExitCode): $(Get-Content "$Temp/emulator.stderr.log" -Tail 4)"}
    }
    if(!$booted){throw 'Isolated Android guest did not complete boot'}
    Device shell wm size 640x480
    Device shell wm density 160
    Device shell svc wifi disable
    Device shell svc data disable
    Device shell input keyevent 82
    Device install -r $Apk
    Device logcat -c
    Device shell am start -n $component
    $ready=Wait-Scene 1
    Add-Type -AssemblyName System.Drawing
    $day=$null
    for($n=0;$n -lt 12;$n++){
        Start-Sleep 2
        $day=Pixels (Snapshot 'day')
        if($day.nonblack -gt $day.sample_pixels*.85 -and $day.colors -ge 14){break}
    }
    if($day.colors -lt 14 -or $day.nonblack -lt $day.sample_pixels*.85){throw 'Native scene reached draw path but visible surface pixel check failed'}
    Device shell input tap ([int]($day.width*.52)) ([int]($day.height*.57))
    Device shell input keyevent 10 # Android KEYCODE_3: lock the camera and switch to 20:00.
    Start-Sleep 4
    $nightLog=@(Logs | Select-String 'time=2026-09-21T20:00:00\+08:00 rooms=[1-9][0-9]*')
    $night=Pixels (Snapshot 'night')
    if(!$nightLog.Count -or $night.median_luma -gt $day.median_luma-20){throw '20:00 control did not produce a distinct native frame'}
    Device shell input keyevent 3
    Start-Sleep 2
    Device shell am start -n $component
    $resume=Wait-Scene 2
    $resumed=Pixels (Snapshot 'resumed')
    if($resumed.nonblack -le 0){throw 'No visible image after NativeActivity resume'}
    $log=Logs
    $result=[ordered]@{
        app='org.twinview.nativepreview';device='isolated emulator, Android 36 x86_64, swangle'
        network_disabled=$true;scene_ready=$ready;resumed_scene_ready=$resume
        day=$day;night=$night;night_log=$nightLog[-1].Line
        picked=@($log | Select-String 'picked:' | % Line)
        day_sha256=(Get-FileHash -Algorithm SHA256 "$Temp/day.png").Hash.ToLowerInvariant()
        night_sha256=(Get-FileHash -Algorithm SHA256 "$Temp/night.png").Hash.ToLowerInvariant()
    }
    $result|ConvertTo-Json -Depth 8 | Set-Content "$Temp/smoke.json" -Encoding utf8
    Get-Content "$Temp/smoke.json"
} finally {
    if($booted){& $adb -P $ServerPort -s $serial logcat -d > "$Temp/logcat.txt";& $adb -P $ServerPort -s $serial emu kill 2>$null | Out-Null}
    if($started -and !$started.HasExited -and !$started.WaitForExit(6000)){& taskkill.exe /PID $started.Id /T /F | Out-Null}
    & $adb -P $ServerPort kill-server 2>$null | Out-Null
}
