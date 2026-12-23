param(
  [Parameter(Mandatory)] [string]$Jdk,
  [Parameter(Mandatory)] [string]$BuildTools,
  [Parameter(Mandatory)] [string]$PlatformJar,
  [Parameter(Mandatory)] [string]$ZxingJar,
  [Parameter(Mandatory)] [string]$BuildDir,
  [Parameter(Mandatory)] [string]$SigningDir
)
$ErrorActionPreference = 'Stop'

function Run([string]$command, [string[]]$arguments) {
    & $command @arguments
    if ($LASTEXITCODE) { throw "$(Split-Path -Leaf $command) exited with status $LASTEXITCODE" }
}

$env:JAVA_HOME = (Resolve-Path -LiteralPath $Jdk).ProviderPath
$bin = Join-Path $env:JAVA_HOME 'bin'
$tools = (Resolve-Path -LiteralPath $BuildTools).ProviderPath
$android = (Resolve-Path -LiteralPath $PlatformJar).ProviderPath
$zxing = (Resolve-Path -LiteralPath $ZxingJar).ProviderPath
$output = (New-Item -ItemType Directory -Path $BuildDir -Force).FullName
$signing = (New-Item -ItemType Directory -Path $SigningDir -Force).FullName
$classes = (New-Item -ItemType Directory -Path (Join-Path $output 'classes') -Force).FullName
$dex = (New-Item -ItemType Directory -Path (Join-Path $output 'dex') -Force).FullName
$resources = Join-Path $output 'resources.zip'
$base = Join-Path $output 'unsigned.apk'
$aligned = Join-Path $output 'aligned.apk'
$final = Join-Path $output 'MAİ DECK.apk'
$compiled = Join-Path $output 'classes.jar'
$sources = @(Get-ChildItem -LiteralPath (Join-Path $PSScriptRoot 'src') -Recurse -File -Filter *.java | ForEach-Object FullName)

Run (Join-Path $bin 'javac.exe') (@('-encoding','UTF-8','-source','8','-target','8','-classpath',"$android;$zxing",'-d',$classes) + $sources)
Run (Join-Path $bin 'jar.exe') @('--create','--file',$compiled,'-C',$classes,'.')
Run (Join-Path $tools 'd8.bat') @('--lib',$android,'--min-api','24','--output',$dex,$compiled,$zxing)
Run (Join-Path $tools 'aapt2.exe') @('compile','--dir',(Join-Path $PSScriptRoot 'res'),'-o',$resources)
Run (Join-Path $tools 'aapt2.exe') @('link','-I',$android,'--manifest',(Join-Path $PSScriptRoot 'AndroidManifest.xml'),
    '-A',(Join-Path $PSScriptRoot 'assets'),'-o',$base,$resources)
Run (Join-Path $bin 'jar.exe') @('--update','--file',$base,'-C',$dex,'classes.dex')
$manifest = [xml](Get-Content -LiteralPath (Join-Path $PSScriptRoot 'AndroidManifest.xml') -Raw)
$androidNamespace = 'http://schemas.android.com/apk/res/android'
$metadataRoot = Join-Path $output 'release-metadata'
$metadataFolder = (New-Item -ItemType Directory -Path (Join-Path $metadataRoot 'assets') -Force).FullName
$metadata = @{
    package = $manifest.manifest.GetAttribute('package')
    version_code = [int]$manifest.manifest.GetAttribute('versionCode', $androidNamespace)
    version_name = $manifest.manifest.GetAttribute('versionName', $androidNamespace)
}
[IO.File]::WriteAllText((Join-Path $metadataFolder 'maideck-release.json'), ($metadata | ConvertTo-Json -Compress))
Run (Join-Path $bin 'jar.exe') @('--update','--file',$base,'-C',$metadataRoot,'assets/maideck-release.json')
Run (Join-Path $tools 'zipalign.exe') @('-f','4',$base,$aligned)

$secret = Join-Path $signing 'password.txt'
$store = Join-Path $signing 'maideck.p12'
if (-not (Test-Path -LiteralPath $secret)) {
    if (Test-Path -LiteralPath $store) { throw 'The existing signing key has no password file.' }
    [IO.File]::WriteAllText($secret, [Guid]::NewGuid().ToString('N'))
}
$env:MAIDECK_KEY_PASS = [IO.File]::ReadAllText($secret).Trim()
try {
    if (-not (Test-Path -LiteralPath $store)) {
        Run (Join-Path $bin 'keytool.exe') @('-genkeypair','-storetype','PKCS12','-keystore',$store,
            '-alias','maideck','-storepass:env','MAIDECK_KEY_PASS','-keyalg','RSA','-keysize','3072',
            '-validity','10000','-dname','CN=MAI DECK Android, O=MAI DECK')
    }
    Run (Join-Path $tools 'apksigner.bat') @('sign','--ks',$store,'--ks-key-alias','maideck',
        '--ks-pass','env:MAIDECK_KEY_PASS','--out',$final,$aligned)
} finally {
    Remove-Item Env:MAIDECK_KEY_PASS -ErrorAction SilentlyContinue
}
Run (Join-Path $tools 'apksigner.bat') @('verify','--verbose','--print-certs',$final)
Run (Join-Path $tools 'aapt2.exe') @('dump','badging',$final)
