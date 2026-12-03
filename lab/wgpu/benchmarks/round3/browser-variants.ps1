[CmdletBinding()]
param(
    [Parameter(Mandatory)][string]$Data, [Parameter(Mandatory)][string]$WebRoot,
    [Parameter(Mandatory)][string]$Out, [int]$Port=18565
)
$ErrorActionPreference='Stop'
$root=(Resolve-Path "$PSScriptRoot/../..").Path
$node=(Get-Command node -ErrorAction Stop).Source
$chrome=@("$env:ProgramFiles/Google/Chrome/Application/chrome.exe","${env:ProgramFiles(x86)}/Google/Chrome/Application/chrome.exe","$env:LOCALAPPDATA/Google/Chrome/Application/chrome.exe") |
    Where-Object {Test-Path -LiteralPath $_} | Select-Object -First 1
if(!$chrome){throw 'No Chrome executable'}
$Out=[IO.Path]::GetFullPath($Out)
if(Test-Path -LiteralPath $Out){throw 'Use a new output folder with three fresh browser profiles'}
[IO.Directory]::CreateDirectory($Out)|Out-Null
$cases=@(@('dual','webgpu'),@('dual','gl'),@('webgpu-only','webgpu'))
$rows=@()
for($j=0;$j -lt $cases.Count;$j++){
    $v=$cases[$j][0];$backend=$cases[$j][1];$label="$v-$backend";$http=$Port+$j*2;$devtools=$http+1
    $cp=$null;$np=$null;$probe=$null
    try{
        if(Get-NetTCPConnection -State Listen -EA SilentlyContinue|? LocalPort -in @($http,$devtools)){throw 'QA ports are already active'}
        $np=Start-Process $node -PassThru -ArgumentList @("$root/serve.mjs",$Data,"$http",'127.0.0.1',"$WebRoot/$v")
        $chromeArgs=@('--headless=new',"--user-data-dir=$Out/profiles/$label","--remote-debugging-port=$devtools",'--remote-debugging-address=127.0.0.1',
            '--no-first-run','--no-default-browser-check','--disable-extensions','--disable-background-networking','--window-size=960,540','about:blank')
        $cp=Start-Process $chrome -PassThru -ArgumentList $chromeArgs
        $ready=$false
        for($i=0;$i -lt 32;$i++){
            try{Invoke-RestMethod "http://127.0.0.1:$devtools/json/version" -TimeoutSec .3 | Out-Null;$ready=$true;break}
            catch{Start-Sleep -Milliseconds 250}
        }
        if(!$ready){throw "$label DevTools endpoint unavailable"}
        $uri="http://127.0.0.1:$http/?backend=$backend&smoke=1"
        $probe=Start-Process $node -PassThru -ArgumentList @("$root/tests/browser-smoke.mjs","$devtools",$uri,"$Out/$label") -RedirectStandardOutput "$Out/$label.stdout" -RedirectStandardError "$Out/$label.stderr"
        if(!$probe.WaitForExit(18000) -or $probe.ExitCode -ne 0){throw "$label failed browser smoke, inspect $Out/$label.stderr"}
        $r=Get-Content -LiteralPath "$Out/$label.json" -Raw|ConvertFrom-Json
        if(!$r.done -or !$r.ready -or $r.variant -ne $v -or $r.errors.Count -gt 0 -or !$r.pick_sample -or $r.ranges.Count -lt 2){throw "$label contract failed"}
        if(($backend -eq 'gl' -and $r.backend -notmatch '^Gl:') -or ($backend -eq 'webgpu' -and $r.backend -notmatch '^BrowserWebGpu:')){throw "$label unexpected backend"}
        $rows+=$r
        Write-Output "$label OK $($r.backend) $($r.pick_sample)"
    } finally {
        if($probe -and !$probe.HasExited){Stop-Process -Id $probe.Id -ErrorAction SilentlyContinue}
        if($cp -and !$cp.HasExited){& taskkill.exe /PID $cp.Id /T /F|Out-Null}
        if($np -and !$np.HasExited){Stop-Process -Id $np.Id -ErrorAction SilentlyContinue}
    }
}
[ordered]@{chrome=(Get-Item -LiteralPath $chrome).VersionInfo.ProductVersion;unsafe_webgpu_flag=$false;tests=$rows} |
    ConvertTo-Json -Depth 12 | Set-Content -LiteralPath "$Out/browser-smoke.json" -Encoding utf8
