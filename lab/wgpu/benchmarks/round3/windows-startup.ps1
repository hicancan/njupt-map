[CmdletBinding()]
param(
    [Parameter(Mandatory)][string]$Render, [Parameter(Mandatory)][string]$Baseline,
    [Parameter(Mandatory)][string]$Data, [Parameter(Mandatory)][string]$Out,
    [ValidateRange(3,12)][int]$Trials=3
)
$ErrorActionPreference='Stop'
$Data=[IO.Path]::GetFullPath($Data)
$Out=[IO.Path]::GetFullPath($Out)
if(Test-Path -LiteralPath $Out) { throw 'Use a new result directory to guarantee cache misses.' }
[IO.Directory]::CreateDirectory($Out)|Out-Null
$sha=(Get-FileHash -Algorithm SHA256 "$Data/twin.pack").Hash.ToLowerInvariant()
$packLength=(Get-Item -LiteralPath "$Data/twin.pack").Length
if($sha -ne 'e3043752e84d050ec9eae2233b3d9a5717e0eb9cbd3cd3d74d60f840ddd96595' -or $packLength -ne 2802268){throw 'Wrong scene for the matched benchmark.'}
$env:WGPU_BACKEND='vulkan'
$time='2026-06-21T10:00:00+08:00'
$common=@('--data',$Data,'--width','960','--height','540','--time',$time)
function Read-Result([string]$Exe,[string]$Name,[string[]]$Extra) {
    $temp=Join-Path $Out "$Name-private"
    [IO.Directory]::CreateDirectory($temp)|Out-Null
    $env:TEMP=$temp; $env:TMP=$temp
    $raw=& $Exe @common @Extra
    if($LASTEXITCODE) { throw "$Name native launch failed: exit $LASTEXITCODE" }
    $utf8=[Text.UTF8Encoding]::new($false)
    [IO.File]::WriteAllLines((Join-Path $Out "$Name.json"),[string[]]$raw,$utf8)
    $v=($raw -join [Environment]::NewLine) | ConvertFrom-Json
    if(($v.backend ?? $v.adapter) -notmatch '^Vulkan:.*RTX 5060 Laptop'){throw "$Name did not select RTX Vulkan"}
    return $v
}
$before=@();$cold=@();$warm=@();$serial=@()
$restoreTemp=$env:TEMP;$restoreTmp=$env:TMP
try{
    for($i=1;$i -le $Trials;$i++){
        $old=Read-Result $Baseline "before-$i" @('--out',"$Out/before-$i.png")
        $before += $old
        $root=Join-Path $Out "pair-$i"
        if(Test-Path -LiteralPath $root){throw 'First cache lookup would not be cold'}
        $a=Read-Result $Render "cold-$i" @('--bench','--pipeline-cache-dir',$root)
        if($a.startup.renderer.cache.input -ne 'miss' -or $a.startup.renderer.cache.input_bytes -ne 0 -or
            $a.startup.renderer.cache.output_bytes -le 0 -or $a.duration_ms -lt 30000 -or $a.total_pack_bytes -ne $packLength){throw "Invalid cold result: $i"}
        $cold += $a
        $b=Read-Result $Render "warm-$i" @('--bench','--pipeline-cache-dir',$root)
        if($b.startup.renderer.cache.input -ne 'loaded' -or
            $b.startup.renderer.cache.input_bytes -ne $a.startup.renderer.cache.output_bytes -or
            $b.duration_ms -lt 30000 -or $b.total_pack_bytes -ne $packLength){throw "Invalid warm result: $i"}
        $warm += $b
        $serial += (Read-Result $Render "serial-$i" @('--first-frame-only','--serial-startup','--pipeline-cache-dir',"$Out/serial-cache-$i"))
        Write-Output "Pair $i complete. Old/Cold/Warm first frame: $($old.first_eager_ms) / $($a.first_frame_ms) / $($b.first_frame_ms) ms"
    }
    [ordered]@{
        pack_sha256=$sha;pack_bytes=$packLength; time=$time; width=960;height=540
        baseline_renderer='lab-wgpu d4e16c5 / 946f079, wgpu 0.20; same first frame via render --out'
        baseline_before=$before;fresh_cache_miss=$cold;validated_cache_load=$warm;serial_startup_diagnostic=$serial
        driver_cache_scope='Fresh render process and private TEMP per sample. Fresh never-existing app pipeline cache directory for each cold case. Warm loads that same case output. System and NVIDIA driver caches were not changed.'
    } | ConvertTo-Json -Depth 16 | Set-Content (Join-Path $Out 'startup-raw.json') -Encoding utf8
} finally {
    $env:TEMP=$restoreTemp;$env:TMP=$restoreTmp
}
