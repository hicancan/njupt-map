param([Parameter(Mandatory)] [string]$Data,[string]$Sdk=$env:ANDROID_HOME,[string]$Platform='android-36',[string]$BuildTools='36.0.0',[string]$Out)
$ErrorActionPreference='Stop';$root=Split-Path -Parent $PSScriptRoot
if(!$Out){$Out=Join-Path $root 'out/android'};$Out=[IO.Path]::GetFullPath($Out);$bt=Join-Path $Sdk "build-tools/$BuildTools";$api=Join-Path $Sdk "platforms/$Platform/android.jar"
foreach($dir in @('assets/site/data','assets/site/vendor','classes','dex')){New-Item -ItemType Directory -Force "$Out/$dir"|Out-Null}
function check {if($LASTEXITCODE){throw "Tool exited $LASTEXITCODE"}}
Copy-Item "$root/web/*" "$Out/assets/site/" -Force;Copy-Item "$root/out/vendor/filament.js","$root/out/vendor/filament.wasm","$root/out/vendor/surface-web.filamat" "$Out/assets/site/vendor/" -Force
Copy-Item "$Data/manifest.json","$Data/twin.pack" "$Out/assets/site/data/" -Force
& javac --release 8 -encoding UTF-8 -classpath $api -d "$Out/classes" "$root/android/src/edu/njupt/twin/filament/CampusViewer.java";check
& jar cf "$Out/classes.jar" -C "$Out/classes" . ;check
& "$bt/d8.bat" --min-api 26 --lib $api --output "$Out/dex" "$Out/classes.jar";check
& "$bt/aapt2.exe" link -I $api --manifest "$root/android/AndroidManifest.xml" -A "$Out/assets" -0 pack -0 wasm -o "$Out/base.apk";check
& jar uf "$Out/base.apk" -C "$Out/dex" classes.dex;check
& "$bt/zipalign.exe" -f 4 "$Out/base.apk" "$Out/aligned.apk";check
$ks="$Out/local-test.jks";if(!(Test-Path $ks)){& keytool -genkeypair -alias campus -keyalg RSA -keysize 2048 -validity 365 -keystore $ks -storepass android -keypass android -dname 'CN=Local Test';check}
& "$bt/apksigner.bat" sign --ks $ks --ks-key-alias campus --ks-pass pass:android --key-pass pass:android --out "$Out/campus-filament.apk" "$Out/aligned.apk";check
& "$bt/apksigner.bat" verify --verbose "$Out/campus-filament.apk";check
Get-Item "$Out/campus-filament.apk" | Select Name,Length;Get-FileHash "$Out/campus-filament.apk"
