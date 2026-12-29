param(
  [Parameter(Mandatory)][ValidateSet('Launcher','Setup','Probe')] [string]$Target,
  [Parameter(Mandatory)][string]$Version,
  [Parameter(Mandatory)][string]$Output,
  [string]$Payload
)
$ErrorActionPreference='Stop'
$Root=(Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '../..')).Path
if ($Version -notmatch '^\d+\.\d+\.\d+$') { throw 'Invalid version' }
$Output=[IO.Path]::GetFullPath($Output)
if (-not $Output.StartsWith(($Root+'\'),[StringComparison]::OrdinalIgnoreCase)) { throw 'Output outside project' }
[void][IO.Directory]::CreateDirectory([IO.Path]::GetDirectoryName($Output))
$Framework=Join-Path $env:WINDIR 'Microsoft.NET\Framework64\v4.0.30319'
$References=[Microsoft.CodeAnalysis.MetadataReference[]]@(
  foreach($Name in 'mscorlib','System','System.Core','System.Windows.Forms','System.Drawing',
      'System.Web.Extensions','System.IO.Compression','System.IO.Compression.FileSystem','Microsoft.CSharp'){
    [Microsoft.CodeAnalysis.MetadataReference]::CreateFromFile((Join-Path $Framework "$Name.dll"))
  }
)
$BuildName=if($Target -eq 'Launcher'){'Verid'}else{'VeridSetup'}
$Sources=if($Target -eq 'Launcher'){@('Common.cs','Launcher.cs')}else{@('Common.cs','Install.cs','Setup.cs')}
if ($Target -eq 'Probe') { $Sources += 'Probe.cs' }
$Digest=''
$Resources=[Microsoft.CodeAnalysis.ResourceDescription[]]@()
if($Target -ne 'Launcher'){
  $Payload=[IO.Path]::GetFullPath($Payload)
  if (-not $Payload.StartsWith(($Root+'\'),[StringComparison]::OrdinalIgnoreCase)) {throw 'Payload outside project'}
  $Digest=(Get-FileHash -LiteralPath $Payload -Algorithm SHA256).Hash.ToLowerInvariant()
  $Provider=[Func[IO.Stream]]{[IO.File]::OpenRead($Payload)}
  $Resources=[Microsoft.CodeAnalysis.ResourceDescription[]]@(
    [Microsoft.CodeAnalysis.ResourceDescription]::new('verid.zip',$Provider,$true)
  )
}
$Trees=[Microsoft.CodeAnalysis.SyntaxTree[]]@(
  foreach($Name in $Sources){
    $Text=[IO.File]::ReadAllText((Join-Path $PSScriptRoot $Name)).Replace('@VERSION@',$Version).Replace('@TITLE@',$BuildName).Replace('@PAYLOAD_SHA@',$Digest)
    [Microsoft.CodeAnalysis.CSharp.CSharpSyntaxTree]::ParseText($Text,$null,$Name,[Text.Encoding]::UTF8)
  }
)
$Options=[Microsoft.CodeAnalysis.CSharp.CSharpCompilationOptions]::new([Microsoft.CodeAnalysis.OutputKind]::WindowsApplication)
$Options=$Options.WithDeterministic($true).WithConcurrentBuild($false).WithOptimizationLevel([Microsoft.CodeAnalysis.OptimizationLevel]::Release).WithPlatform([Microsoft.CodeAnalysis.Platform]::X64)
if ($Target -eq 'Probe') { $Options=$Options.WithMainTypeName('VeridDesktop.Probe') }
$Program=[Microsoft.CodeAnalysis.CSharp.CSharpCompilation]::Create($BuildName,$Trees,$References,$Options)
$Icon=[IO.File]::OpenRead((Join-Path $Root 'verid/static/brand/favicon.ico'))
$ManifestText=[IO.File]::ReadAllText((Join-Path $PSScriptRoot 'app.manifest')).Replace('@VERSION@.0',"$Version.0")
$Manifest=[IO.MemoryStream]::new([Text.Encoding]::UTF8.GetBytes($ManifestText))
$Binary=[IO.MemoryStream]::new()
try{
  $Win32=$Program.CreateDefaultWin32Resources($true,$false,$Manifest,$Icon)
  $Result=$Program.Emit($Binary,$null,$null,$Win32,$Resources)
  if (!$Result.Success) {
    $Result.Diagnostics | ForEach-Object {$_.ToString()} | Write-Output
    throw 'Build failed'
  }
  [IO.File]::WriteAllBytes($Output,$Binary.ToArray())
  "$BuildName $Version $($Binary.Length) bytes"
}finally{
  $Icon.Dispose()
  $Manifest.Dispose()
  $Binary.Dispose()
  if($Win32){$Win32.Dispose()}
}
