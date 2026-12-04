param(
    [Parameter(Mandatory = $true)]
    [ValidateSet('list', 'capture', 'ocr')]
    [string] $Mode,
    [long] $Handle,
    [int] $ProcessId,
    [string] $ImagePath,
    [string] $RegionsPath
)

$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false)
trap {
    [Console]::Error.WriteLine($_.Exception.Message)
    exit 1
}

if ($Mode -in 'list', 'capture') {
    Add-Type -TypeDefinition @'
using System;
using System.Runtime.InteropServices;
using System.Text;

public static class GameWindow {
    [StructLayout(LayoutKind.Sequential)]
    public struct Rect { public int Left, Top, Right, Bottom; }
    [StructLayout(LayoutKind.Sequential)]
    public struct Point { public int X, Y; }

    [DllImport("user32.dll")]
    public static extern bool GetClientRect(IntPtr window, out Rect rectangle);
    [DllImport("user32.dll")]
    public static extern bool ClientToScreen(IntPtr window, ref Point point);
    [DllImport("user32.dll")]
    public static extern bool IsIconic(IntPtr window);
    [DllImport("user32.dll")]
    public static extern bool IsWindowVisible(IntPtr window);
    [DllImport("user32.dll")]
    public static extern IntPtr GetAncestor(IntPtr window, uint flags);
    [DllImport("user32.dll")]
    public static extern IntPtr GetWindow(IntPtr window, uint command);
    [DllImport("dwmapi.dll")]
    private static extern int DwmGetWindowAttribute(IntPtr window, int attribute, out Rect bounds, int size);
    [DllImport("dwmapi.dll")]
    private static extern int DwmGetWindowAttribute(IntPtr window, int attribute, out int value, int size);
    [DllImport("user32.dll")]
    public static extern uint GetWindowThreadProcessId(IntPtr window, out uint processId);
    [DllImport("user32.dll")]
    public static extern IntPtr SetThreadDpiAwarenessContext(IntPtr context);
    [DllImport("user32.dll", CharSet = CharSet.Unicode)]
    public static extern int GetClassName(IntPtr window, StringBuilder name, int capacity);

    public static string ClassName(IntPtr window) {
        var buffer = new StringBuilder(256);
        GetClassName(window, buffer, buffer.Capacity);
        return buffer.ToString();
    }

    public static uint Owner(IntPtr window) {
        uint processId;
        GetWindowThreadProcessId(window, out processId);
        return processId;
    }

    public static bool IsCovered(IntPtr window, int left, int top, int width, int height) {
        const uint rootWindow = 2;
        const uint previousInZOrder = 3;
        const int extendedFrameBounds = 9;
        const int cloaked = 14;
        var root = GetAncestor(window, rootWindow);
        for (var above = GetWindow(root, previousInZOrder);
                above != IntPtr.Zero; above = GetWindow(above, previousInZOrder)) {
            if (!IsWindowVisible(above) || IsIconic(above)) continue;
            int hidden;
            if (DwmGetWindowAttribute(above, cloaked, out hidden, sizeof(int)) == 0 && hidden != 0) continue;
            Rect bounds;
            if (DwmGetWindowAttribute(above, extendedFrameBounds, out bounds, Marshal.SizeOf(typeof(Rect))) != 0)
                continue;
            if (bounds.Left < left + width && bounds.Right > left &&
                    bounds.Top < top + height && bounds.Bottom > top)
                return true;
        }
        return false;
    }
}
'@
}

if ($Mode -eq 'list') {
    $windows = @(
        Get-Process -Name Dofus -ErrorAction SilentlyContinue | ForEach-Object {
            $window = $_.MainWindowHandle
            if ($window -ne [IntPtr]::Zero -and [GameWindow]::ClassName($window) -eq 'UnityWndClass') {
                @{ handle = $window.ToInt64(); process_id = $_.Id; title = $_.MainWindowTitle }
            }
        }
    )
    ConvertTo-Json -InputObject $windows -Compress
    exit
}

Add-Type -AssemblyName System.Drawing

if ($Mode -eq 'capture') {
    Add-Type -AssemblyName System.Windows.Forms
    $previousDpi = [GameWindow]::SetThreadDpiAwarenessContext([IntPtr](-4))
    try {
        $window = [IntPtr]$Handle
        $rectangle = [GameWindow+Rect]::new()
        $origin = [GameWindow+Point]::new()
        if ([GameWindow]::Owner($window) -ne $ProcessId -or [GameWindow]::IsIconic($window) -or
            -not [GameWindow]::IsWindowVisible($window) -or
            -not [GameWindow]::GetClientRect($window, [ref]$rectangle) -or
            -not [GameWindow]::ClientToScreen($window, [ref]$origin)) {
            throw 'Ouvrez la fenetre Dofus et rendez-la visible avant la lecture.'
        }
        $width = $rectangle.Right - $rectangle.Left
        $height = $rectangle.Bottom - $rectangle.Top
        $area = [System.Drawing.Rectangle]::new($origin.X, $origin.Y, $width, $height)
        if ($width -le 0 -or $height -le 0 -or
            -not [System.Windows.Forms.SystemInformation]::VirtualScreen.Contains($area)) {
            throw 'Placez toute la fenetre Dofus dans la zone visible des ecrans.'
        }
        $coveredMessage = 'Une fenetre recouvre Dofus. Degagez la zone du jeu puis relancez la lecture.'
        if ([GameWindow]::IsCovered($window, $origin.X, $origin.Y, $width, $height)) {
            throw $coveredMessage
        }
        $bitmap = [System.Drawing.Bitmap]::new($width, $height)
        try {
            $graphics = [System.Drawing.Graphics]::FromImage($bitmap)
            try {
                try {
                    $graphics.CopyFromScreen($origin.X, $origin.Y, 0, 0, $area.Size)
                } catch {
                    throw 'Capture impossible. Verifiez que le bureau Windows est actif et que Dofus est visible.'
                }
            } finally {
                $graphics.Dispose()
            }
            if ([GameWindow]::IsCovered($window, $origin.X, $origin.Y, $width, $height)) {
                throw $coveredMessage
            }
            $bitmap.Save($ImagePath, [System.Drawing.Imaging.ImageFormat]::Png)
        } finally {
            $bitmap.Dispose()
        }
    } finally {
        if ($previousDpi -ne [IntPtr]::Zero) {
            $null = [GameWindow]::SetThreadDpiAwarenessContext($previousDpi)
        }
    }
    exit
}

Add-Type -AssemblyName System.Runtime.WindowsRuntime
$null = [Windows.Globalization.Language,Windows.Foundation,ContentType=WindowsRuntime]
$null = [Windows.Media.Ocr.OcrEngine,Windows.Foundation,ContentType=WindowsRuntime]
$null = [Windows.Media.Ocr.OcrResult,Windows.Foundation,ContentType=WindowsRuntime]
$null = [Windows.Graphics.Imaging.BitmapDecoder,Windows.Foundation,ContentType=WindowsRuntime]
$null = [Windows.Graphics.Imaging.SoftwareBitmap,Windows.Foundation,ContentType=WindowsRuntime]
$asTask = [System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object {
    $_.Name -eq 'AsTask' -and $_.IsGenericMethodDefinition -and
    $_.GetParameters().Length -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1'
} | Select-Object -First 1

function Wait-Result($Operation, [type] $ResultType) {
    $task = $asTask.MakeGenericMethod($ResultType).Invoke($null, @($Operation))
    return $task.GetAwaiter().GetResult()
}

$language = [Windows.Globalization.Language]::new('fr-FR')
$engine = [Windows.Media.Ocr.OcrEngine]::TryCreateFromLanguage($language)
if ($null -eq $engine) {
    throw 'Ajoutez la reconnaissance optique de caracteres pour le francais dans les options de langue Windows.'
}

$regions = Get-Content -Raw -LiteralPath $RegionsPath -Encoding UTF8 | ConvertFrom-Json
$image = [System.Drawing.Bitmap]::new($ImagePath)
$results = @{}
try {
    foreach ($region in $regions.PSObject.Properties) {
        $x, $y, $width, $height = $region.Value
        $scale = [Math]::Min(3, [Math]::Min(2000.0 / $width, 2000.0 / $height))
        $crop = [System.Drawing.Bitmap]::new([int]($width * $scale), [int]($height * $scale))
        try {
            $graphics = [System.Drawing.Graphics]::FromImage($crop)
            try {
                $graphics.InterpolationMode = [System.Drawing.Drawing2D.InterpolationMode]::HighQualityBicubic
                $graphics.DrawImage($image, [System.Drawing.Rectangle]::new(0, 0, $crop.Width, $crop.Height),
                    $x, $y, $width, $height, [System.Drawing.GraphicsUnit]::Pixel)
            } finally {
                $graphics.Dispose()
            }
            $memory = [System.IO.MemoryStream]::new()
            try {
                $crop.Save($memory, [System.Drawing.Imaging.ImageFormat]::Png)
                $memory.Position = 0
                $stream = [System.IO.WindowsRuntimeStreamExtensions]::AsRandomAccessStream($memory)
                try {
                    $decoder = Wait-Result ([Windows.Graphics.Imaging.BitmapDecoder]::CreateAsync($stream)) ([Windows.Graphics.Imaging.BitmapDecoder])
                    $bitmap = Wait-Result ($decoder.GetSoftwareBitmapAsync()) ([Windows.Graphics.Imaging.SoftwareBitmap])
                    try {
                        $result = Wait-Result ($engine.RecognizeAsync($bitmap)) ([Windows.Media.Ocr.OcrResult])
                        $results[$region.Name] = ($result.Lines | ForEach-Object { $_.Text }) -join "`n"
                    } finally {
                        $bitmap.Dispose()
                    }
                } finally {
                    $stream.Dispose()
                }
            } finally {
                $memory.Dispose()
            }
        } finally {
            $crop.Dispose()
        }
    }
} finally {
    $image.Dispose()
}
ConvertTo-Json -InputObject $results -Compress
