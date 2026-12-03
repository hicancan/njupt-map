[CmdletBinding()]
param([Parameter(Mandatory)][string]$Apk,[Parameter(Mandatory)][string]$Temp,[string]$Sdk=$env:ANDROID_HOME,
      [int]$Port=5588,[int]$ServerPort=5047,[ValidateSet("vulkan","opengl")][string]$Backend="vulkan")
$ErrorActionPreference='Stop'
$Temp=[IO.Path]::GetFullPath($Temp)
$env:ANDROID_USER_HOME=Join-Path $Temp android
$env:ANDROID_EMULATOR_HOME=$env:ANDROID_USER_HOME
$env:ANDROID_AVD_HOME=Join-Path $env:ANDROID_USER_HOME avd
$env:ANDROID_ADB_SERVER_PORT="$ServerPort"
$env:ADB_SERVER_SOCKET="tcp:127.0.0.1:$ServerPort"
$serial="emulator-$Port"; $adb="$Sdk/platform-tools/adb.exe"; $emu="$Sdk/emulator/emulator.exe"
foreach($v in @($Temp,$env:ANDROID_USER_HOME,$env:ANDROID_AVD_HOME)){[IO.Directory]::CreateDirectory($v)|Out-Null}
if (Get-NetTCPConnection -State Listen -EA SilentlyContinue | Where-Object LocalPort -in @($Port,($Port+1),$ServerPort)) {throw 'Choose unused emulator and adb server ports'}
$name='filament-smoke-native'; $avd=Join-Path $env:ANDROID_AVD_HOME "$name.avd"
if(!(Test-Path "$avd/config.ini")){
    'no' | & "$Sdk/cmdline-tools/latest/bin/avdmanager.bat" create avd --name $name --path $avd --package 'system-images;android-36;google_apis;x86_64' --device pixel_2
    if($LASTEXITCODE){throw 'Could not create isolated Android 36 virtual device'}
}
$cfg="$avd/config.ini";$txt=[IO.File]::ReadAllText($cfg)
foreach($pair in @(@('hw.lcd.width','640'),@('hw.lcd.height','480'),@('hw.lcd.density','160'),@('hw.cpu.ncore','2'),@('hw.ramSize','2048'))){
    $pat='(?m)^'+[regex]::Escape($pair[0])+'\s*=.*$'
    if([regex]::IsMatch($txt,$pat)){$txt=[regex]::Replace($txt,$pat,$pair[0]+'='+$pair[1])}else{$txt+=[Environment]::NewLine+$pair[0]+'='+$pair[1]}
}
[IO.File]::WriteAllText($cfg,$txt)
$started=$null;$booted=$false
try {
    & $adb -P $ServerPort start-server; if($LASTEXITCODE){throw 'ADB startup failed'}
    $pa=@('-avd',$name,'-port',"$Port",'-no-window','-no-snapshot','-no-audio','-no-boot-anim','-camera-back','none','-camera-front','none','-gpu','swangle','-cores','2','-memory','2048','-no-metrics')
    $started=Start-Process $emu -ArgumentList $pa -RedirectStandardOutput "$Temp/stdout.log" -RedirectStandardError "$Temp/stderr.log" -PassThru
    $clock=[Diagnostics.Stopwatch]::StartNew()
    while($clock.Elapsed.TotalSeconds -lt 140){
        Start-Sleep 2
        $state=& $adb -P $ServerPort -s $serial shell getprop sys.boot_completed 2>$null
        if("$state".Trim() -eq '1'){$booted=$true;break}
        if($started.HasExited -and $started.ExitCode -ne 0){throw "Emulator exit $($started.ExitCode): $(Get-Content "$Temp/stderr.log" -Tail 3)"}
    }
    if(!$booted){throw "Emulator did not complete isolated boot: $(Get-Content "$Temp/stdout.log" -Tail 5)"}
    function Device { & $adb -P $ServerPort -s $serial @args; if($LASTEXITCODE){throw "ADB failed: $args"} }
    Device shell wm size 640x480; Device shell wm density 160
    Device shell input keyevent 82; Device install -r $Apk
    Device logcat -c; Device shell am start -n edu.njupt.twin.filament/.CampusViewer --es preset teaching --ei time 0 --es backend $Backend
    $ok=$false
    for($i=0;$i -lt 50;$i++){Start-Sleep 2;$lines=& $adb -P $ServerPort -s $serial logcat -d -s XianlinFilament:I AndroidRuntime:E; if($lines -match 'scene-ready'){$ok=$true;break}; if($lines -match 'Startup failed|Campus rendering failed|FATAL EXCEPTION'){break}}
    # Scene-ready proves geometry submission. Separately require a visible, non-uniform native surface, excluding all UI.
    Add-Type -AssemblyName System.Drawing
    $painted=$false
    if($ok){for($i=0;$i -lt 14;$i++){
        Start-Sleep 2
        Device shell screencap -p /data/local/tmp/filament-smoke.png;Device pull /data/local/tmp/filament-smoke.png "$Temp/native-screen.png" | Out-Null
        $bm=[Drawing.Bitmap]::FromFile("$Temp/native-screen.png")
        try{$n=0;$visible=0;$bins=[Collections.Generic.HashSet[int]]::new()
        for($y=[int]($bm.Height*.18);$y -lt $bm.Height*.80;$y+=8){for($x=[int]($bm.Width*.1);$x -lt $bm.Width*.9;$x+=8){$c=$bm.GetPixel($x,$y);$n++;if([Math]::Max([int]$c.R,[Math]::Max([int]$c.G,[int]$c.B)) -gt 18){$visible++};[void]$bins.Add((($c.R -shr 4) -shl 8) -bor (($c.G -shr 4) -shl 4) -bor ($c.B -shr 4))}}
        $painted=$visible -gt $n*.15 -and $bins.Count -ge 14
        }finally{$bm.Dispose()}
        if($painted){Write-Host "Native surface pixels: $visible/$n nonblack samples; $($bins.Count) quantized colors";break}
    }}
    Device logcat -d | Set-Content "$Temp/logcat.txt" -Encoding utf8
    if(!$painted){Device shell screencap -p /data/local/tmp/filament-smoke.png;Device pull /data/local/tmp/filament-smoke.png "$Temp/native-screen.png"}
    Select-String 'XianlinFilament|FATAL EXCEPTION|OpenGL ES|SwiftShader Device' "$Temp/logcat.txt" | Select-Object -Last 24 | % Line
    if(!$ok -or !$painted){throw 'Native scene or surface pixel check failed; inspect logcat and screenshot'}
    Write-Host "Verified native frame: $Temp/native-screen.png"
} finally {
    if($booted){& $adb -P $ServerPort -s $serial emu kill 2>$null | Out-Null}
    if($started -and !$started.HasExited){if(!$started.WaitForExit(5500)){& taskkill.exe /PID $started.Id /T /F | Out-Null}}
    & $adb -P $ServerPort kill-server 2>$null | Out-Null
}
