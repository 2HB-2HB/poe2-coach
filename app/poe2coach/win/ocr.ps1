param([int]$X,[int]$Y,[int]$W,[int]$H,[string]$Language='ko-KR',[long]$GameHandle=0,[string]$ImagePath='')
$ErrorActionPreference='Stop'
[Console]::OutputEncoding=[System.Text.UTF8Encoding]::new($false)
Add-Type -AssemblyName System.Drawing,System.Runtime.WindowsRuntime
Add-Type -TypeDefinition @'
using System;
using System.Runtime.InteropServices;
public static class Poe2Guard {
  [DllImport("user32.dll")] public static extern IntPtr GetForegroundWindow();
}
'@
$null=[Windows.Globalization.Language,Windows.Globalization,ContentType=WindowsRuntime]
$null=[Windows.Media.Ocr.OcrEngine,Windows.Foundation,ContentType=WindowsRuntime]
$null=[Windows.Media.Ocr.OcrResult,Windows.Foundation,ContentType=WindowsRuntime]
$null=[Windows.Storage.StorageFile,Windows.Storage,ContentType=WindowsRuntime]
$null=[Windows.Storage.Streams.IRandomAccessStream,Windows.Storage.Streams,ContentType=WindowsRuntime]
$null=[Windows.Graphics.Imaging.BitmapDecoder,Windows.Graphics.Imaging,ContentType=WindowsRuntime]
$null=[Windows.Graphics.Imaging.SoftwareBitmap,Windows.Graphics.Imaging,ContentType=WindowsRuntime]
$asTask=[System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object {
 $_.Name -eq 'AsTask' -and $_.IsGenericMethod -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1'
} | Select-Object -First 1
function Await-WinRT($Operation,[Type]$Type) {
 $task=$asTask.MakeGenericMethod($Type).Invoke($null,@($Operation))
 $task.GetAwaiter().GetResult()
}
$engine=[Windows.Media.Ocr.OcrEngine]::TryCreateFromLanguage([Windows.Globalization.Language]::new($Language))
if (!$engine) { throw 'Windows OCR language unavailable. Install the selected language OCR capability.' }
# With -ImagePath the app already took its one screenshot for this key press: read text from that picture only.
$own=($ImagePath -eq '')
$path=if($own){Join-Path ([IO.Path]::GetTempPath()) ('poe2-local-'+[guid]::NewGuid()+'.png')}else{$ImagePath}
$bmp=$null;$gfx=$null;$software=$null;$stream=$null
try {
 if ($own) {
  $bmp=[System.Drawing.Bitmap]::new($W,$H)
  $gfx=[System.Drawing.Graphics]::FromImage($bmp)
  if ($GameHandle -eq 0 -or [Poe2Guard]::GetForegroundWindow().ToInt64() -ne $GameHandle) { throw 'Game window lost focus before capture. No screen read.' }
  $gfx.CopyFromScreen($X,$Y,0,0,$bmp.Size)
  $bmp.Save($path,[System.Drawing.Imaging.ImageFormat]::Png)
 }
 $file=Await-WinRT ([Windows.Storage.StorageFile]::GetFileFromPathAsync($path)) ([Windows.Storage.StorageFile])
 $stream=Await-WinRT ($file.OpenAsync([Windows.Storage.FileAccessMode,Windows.Storage,ContentType=WindowsRuntime]::Read)) ([Windows.Storage.Streams.IRandomAccessStream])
 $decoder=Await-WinRT ([Windows.Graphics.Imaging.BitmapDecoder]::CreateAsync($stream)) ([Windows.Graphics.Imaging.BitmapDecoder])
 $software=Await-WinRT ($decoder.GetSoftwareBitmapAsync()) ([Windows.Graphics.Imaging.SoftwareBitmap])
 $result=Await-WinRT ($engine.RecognizeAsync($software)) ([Windows.Media.Ocr.OcrResult])
 [string]::Join("`n",@($result.Lines | ForEach-Object {$_.Text}))
} finally {
 foreach($obj in @($software,$stream,$gfx,$bmp)) {if($obj -is [IDisposable]) { $obj.Dispose() }}
 if($own -and (Test-Path -LiteralPath $path)) { Remove-Item -LiteralPath $path -Force }
}
