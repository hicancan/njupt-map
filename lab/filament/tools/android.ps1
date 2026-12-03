[CmdletBinding()]
param(
    [Parameter(Mandatory)] [string]$Data,
    [string]$Sdk=$env:ANDROID_HOME,
    [string]$Platform='android-36', [string]$BuildTools='36.0.0',
    [string]$Matc, [string]$MaterialSource, [string]$Aar, [string]$Out
)
$ErrorActionPreference='Stop'
$root=Split-Path -Parent $PSScriptRoot
if (!$Out) { $Out=Join-Path $root 'out/android-native' }
if (!$Matc) { $Matc=(Get-Command matc -ErrorAction Stop).Source }
if (!$MaterialSource) { $MaterialSource=Join-Path $root 'materials/surface.mat' }
$Data=(Resolve-Path -LiteralPath $Data).Path
$Out=[IO.Path]::GetFullPath($Out); [IO.Directory]::CreateDirectory($Out) | Out-Null
$bt=Join-Path $Sdk "build-tools/$BuildTools"; $api=Join-Path $Sdk "platforms/$Platform/android.jar"
$version='1.81.0'; $digest='69b6cf9eb37ce1ae14b84a7c1c116795d76068e9a9fe7440672a990466228f8a'
if (!$Aar) {
    $Aar=Join-Path $Out "filament-android-$version.aar"
    if (!(Test-Path -LiteralPath $Aar)) {
        $url="https://repo.maven.apache.org/maven2/com/google/android/filament/filament-android/$version/filament-android-$version.aar"
        Invoke-WebRequest $url -OutFile $Aar
    }
}
$Aar=(Resolve-Path -LiteralPath $Aar).Path
if ((Get-FileHash -LiteralPath $Aar).Hash -ne $digest) { throw 'Unexpected Filament Android archive' }
function Check([string]$stage) { if ($LASTEXITCODE) { throw "$stage exited $LASTEXITCODE" } }
# Each run uses a fresh, owned staging directory so stale dex, browser resources or native libraries cannot enter the APK.
$stage=Join-Path $Out ("stage-"+[Guid]::NewGuid().ToString('N'))
foreach ($n in @('aar','classes','dex','assets','extra/lib/arm64-v8a','extra/lib/x86_64')) { [IO.Directory]::CreateDirectory((Join-Path $stage $n)) | Out-Null }
[IO.Compression.ZipFile]::ExtractToDirectory($Aar,(Join-Path $stage aar))
$classesJar=Join-Path $stage 'aar/classes.jar'
foreach ($abi in @('arm64-v8a','x86_64')) { Copy-Item "$stage/aar/jni/$abi/libfilament-jni.so" "$stage/extra/lib/$abi/" }
Copy-Item -LiteralPath "$Data/manifest.json","$Data/twin.pack" -Destination "$stage/assets/"
Copy-Item "$root/android/cameras/*.json" "$stage/assets/"
& $Matc -p mobile -a opengl -a vulkan -o "$stage/assets/surface.filamat" $MaterialSource; Check 'matc'
$java=@(Get-ChildItem "$root/android/src" -Recurse -Filter '*.java' | % FullName)
& javac --release 8 -encoding UTF-8 -classpath "$api;$classesJar" -d "$stage/classes" @java; Check javac
& jar cf "$stage/app.jar" -C "$stage/classes" .; Check jar
& "$bt/d8.bat" --min-api 26 --lib $api --output "$stage/dex" "$stage/app.jar" $classesJar; Check d8
& "$bt/aapt2.exe" link -I $api --manifest "$root/android/AndroidManifest.xml" -A "$stage/assets" -0 pack -0 filamat -o "$stage/base.apk"; Check aapt2
Copy-Item "$stage/dex/*.dex" "$stage/extra/"
& jar u0f "$stage/base.apk" -C "$stage/extra" .; Check 'APK bytecode and native libraries'
& "$bt/zipalign.exe" -P 16 -f 4 "$stage/base.apk" "$stage/aligned.apk"; Check '16 KiB page alignment'
$ks=Join-Path $Out 'local-test.jks'
if (!(Test-Path -LiteralPath $ks)) {
    & keytool -genkeypair -alias campus -keyalg RSA -keysize 2048 -validity 3650 -keystore $ks -storepass android -keypass android -dname 'CN=Local Test'; Check keytool
}
$apk=Join-Path $Out 'campus-filament-native.apk'
& "$bt/apksigner.bat" sign --ks $ks --ks-key-alias campus --ks-pass pass:android --key-pass pass:android --out $apk "$stage/aligned.apk"; Check apksigner
& "$bt/apksigner.bat" verify --verbose $apk; Check 'APK signatures'
& "$bt/zipalign.exe" -P 16 -c 4 $apk; Check 'final alignment'
& "$bt/aapt2.exe" dump badging $apk | Select-String "^(package:|launchable-activity:|native-code:|uses-feature:|uses-permission:)"; Check 'badging'
$z=[IO.Compression.ZipFile]::OpenRead($apk)
try {
    $files=@($z.Entries.FullName)
    foreach ($n in 'classes.dex','lib/arm64-v8a/libfilament-jni.so','lib/x86_64/libfilament-jni.so','assets/surface.filamat','assets/twin.pack','assets/manifest.json') {
        if ($n -notin $files) { throw "Missing $n" }
    }
    if (@($files | Where-Object {$_ -match '\.(html?|js|wasm)$|^assets/site/'}).Count) { throw 'Browser resources found in native archive' }
    foreach ($n in 'twin.pack','manifest.json') {
        $s=$z.GetEntry("assets/$n").Open()
        try {$h=(Get-FileHash -InputStream $s -Algorithm SHA256).Hash} finally {$s.Dispose()}
        if ($h -ne (Get-FileHash "$Data/$n").Hash) {throw "Embedded $n differs"}
        Write-Host "$n SHA-256 $h"
    }
} finally {$z.Dispose()}
Get-Item $apk | Select-Object FullName,Length
Get-FileHash $apk
