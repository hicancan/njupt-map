param([Parameter(Mandatory)][string]$Baseline,[Parameter(Mandatory)][string]$New,[Parameter(Mandatory)][string]$Out)
$ErrorActionPreference='Stop'
Add-Type -AssemblyName System.Drawing
Add-Type -TypeDefinition 'public static class R3Pixels{public static double[] Diff(byte[]a, byte[]b){int d=0, hi=0, max=0;double ss=0;for(int i=0;i<a.Length;i+=4){int v=0;for(int ch=0;ch<3;ch++){int e=System.Math.Abs(a[i+ch]-b[i+ch]);v=System.Math.Max(v,e);ss+=e*e;}if(v>0)d++;if(v>32)hi++;max=System.Math.Max(max,v);}return new double[]{d,hi,max,System.Math.Sqrt(ss/(a.Length/4*3.0))};}}'
function Pixels($p){
    $b=[Drawing.Bitmap]::new($p)
    try{
        if($b.Width -ne 1920 -or $b.Height -ne 1080){throw 'Not a matched image resolution'}
        $x=$b.LockBits([Drawing.Rectangle]::new(0,0,$b.Width,$b.Height),[Drawing.Imaging.ImageLockMode]::ReadOnly,[Drawing.Imaging.PixelFormat]::Format32bppArgb)
        try { $a=[byte[]]::new($x.Stride*$b.Height);[Runtime.InteropServices.Marshal]::Copy($x.Scan0,$a,0,$a.Length);return ,$a }
        finally { $b.UnlockBits($x) }
    } finally {$b.Dispose()}
}
$files=@(Get-ChildItem -LiteralPath $Baseline -Filter '*.png' -File |? Name -Match '^[ABCD]-' |sort-object Name)
if($files.Count -ne 4){throw 'Expected four round-two baseline images'}
$rows=@()
for($i=0;$i -lt $files.Count;$i++){
    $b=$files[$i];$n=Join-Path $New "$($b.Name.Substring(0,1)).png"
    $d=[R3Pixels]::Diff((Pixels $b.FullName),(Pixels $n))
    $rows+=[ordered]@{
        reference=$b.Name;candidate=(Split-Path $n -Leaf);changed_pixels=[int]$d[0]
        pixels_over_32=[int]$d[1];max_channel_delta=[int]$d[2];rgb_rmse=$d[3]
        reference_sha256=(Get-FileHash -Algorithm SHA256 -LiteralPath $b.FullName).Hash.ToLowerInvariant()
        candidate_sha256=(Get-FileHash -Algorithm SHA256 -LiteralPath $n).Hash.ToLowerInvariant()
    }
}
$rows | ConvertTo-Json -Depth 4 | Set-Content -LiteralPath $Out -Encoding utf8
