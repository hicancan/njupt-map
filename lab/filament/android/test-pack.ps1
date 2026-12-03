param([Parameter(Mandatory)][string]$Data,[string]$Out)
$ErrorActionPreference='Stop'
if(!$Out){$Out=Join-Path ([System.IO.Path]::GetTempPath()) ("filament-pack-"+[Guid]::NewGuid().ToString('N'))}
New-Item -Type Directory -Force $Out | Out-Null
$m=Get-Content "$Data/manifest.json" -Raw -Encoding UTF8 | ConvertFrom-Json
$rows=@("$($m.buildings.Count) $($m.rooms.Count) $($m.materials.Count)","$($m.eager.offset) $($m.eager.length)")
foreach($c in $m.chunks){$rows+="$($c.offset) $($c.length) $($c.buildings -join ' ')"}
$rows | Set-Content "$Out/sections.txt" -Encoding utf8NoBOM
& javac -encoding UTF-8 -d $Out "$PSScriptRoot/src/edu/njupt/twin/filament/Packed.java" "$PSScriptRoot/tests/PackedCheck.java"; if($LASTEXITCODE){throw 'Java compilation failed'}
& java -Xmx256m -cp $Out edu.njupt.twin.filament.PackedCheck "$Data/twin.pack" "$Out/sections.txt";if($LASTEXITCODE){throw 'Pack verification failed'}
