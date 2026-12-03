param([Parameter(Mandatory)] [string]$Data,[Parameter(Mandatory)] [string]$Chrome,[string]$Python='python',[string]$Node='node',[int]$Port=8862,[int]$CDP=9662,[string]$OutputDir='out')
$ErrorActionPreference='Stop'
$Root=Split-Path -Parent $PSScriptRoot
$Data=(Resolve-Path -LiteralPath $Data).Path
$OutputDir=[IO.Path]::GetFullPath($OutputDir)
New-Item -ItemType Directory $OutputDir -Force|Out-Null
$profile=Join-Path $OutputDir ('chrome-'+[Guid]::NewGuid().ToString('N'))
$serverCmd=@((Join-Path $PSScriptRoot 'serve.py'),'--data',$Data,'--vendor',(Join-Path $Root 'out/vendor'),'--port',"$Port")
$server=Start-Process -PassThru -WindowStyle Hidden -FilePath $Python -ArgumentList ($serverCmd |% {'"'+$_+'"'}) -RedirectStandardError "$OutputDir/server.err"
$browser=$null
try {
    $ok=$false
    for($i=0;$i -lt 45;$i++){try{$null=Invoke-WebRequest "http://127.0.0.1:$Port/" -TimeoutSec 2;$ok=$true;break}catch{Start-Sleep -Milliseconds 300}}
    if(!$ok){throw 'Local server did not start.'}
    $args=@('--headless=new','--no-first-run','--disable-default-apps','--no-default-browser-check','--disable-extensions','--disable-background-timer-throttling','--disable-renderer-backgrounding','--force_high_performance_gpu','--use-angle=d3d11',"--remote-debugging-port=$CDP",'--window-size=960,540',('--user-data-dir="'+$profile+'"'),"http://127.0.0.1:$Port/?bench=1&width=960&height=540")
    $browser=Start-Process -PassThru -WindowStyle Hidden -FilePath $Chrome -ArgumentList $args
    $ok=$false;for($i=0;$i -lt 65;$i++){try{$null=Invoke-RestMethod "http://127.0.0.1:$CDP/json/list" -TimeoutSec 1;$ok=$true;break}catch{Start-Sleep -Milliseconds 300}}
    if(!$ok){throw 'Browser debugging port did not open.'}
    & $Node (Join-Path $PSScriptRoot 'probe.mjs') "http://127.0.0.1:$CDP" (Join-Path $OutputDir windows-web) 160
    if($LASTEXITCODE){throw "Probe exited $LASTEXITCODE"}
} finally {
    if($browser -and !$browser.HasExited){Stop-Process -Id $browser.Id -ErrorAction SilentlyContinue}
    if(!$server.HasExited){Stop-Process -Id $server.Id -ErrorAction SilentlyContinue}
}
