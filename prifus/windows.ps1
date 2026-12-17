param(
    [Parameter(Mandatory = $true)]
    [ValidateSet('list', 'capture', 'inspect', 'watch')]
    [string] $Mode,
    [long] $Handle,
    [int] $ProcessId,
    [string] $ImagePath
)

$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false)
trap {
    [Console]::Error.WriteLine($_.Exception.Message)
    exit 1
}

if ($Mode -in 'list', 'capture', 'watch') {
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

    [DllImport("user32.dll")]
    private static extern bool PrintWindow(IntPtr window, IntPtr dc, uint flags);

    public static bool RenderClient(IntPtr window, IntPtr dc) {
        const uint clientOnly = 1, renderFullContent = 2;
        return PrintWindow(window, dc, clientOnly | renderFullContent);
    }

    public static bool IsHidden(IntPtr window) {
        int hidden;
        const int cloaked = 14;
        return IsIconic(window) || !IsWindowVisible(window) ||
            (DwmGetWindowAttribute(window, cloaked, out hidden, sizeof(int)) == 0 && hidden != 0);
    }

    public static bool IsCovered(IntPtr window, int left, int top, int width, int height) {
        const uint rootWindow = 2;
        const uint previousInZOrder = 3;
        const int extendedFrameBounds = 9;
        var root = GetAncestor(window, rootWindow);
        for (var above = GetWindow(root, previousInZOrder);
                above != IntPtr.Zero; above = GetWindow(above, previousInZOrder)) {
            if (IsHidden(above)) continue;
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

if ($Mode -in 'capture', 'watch') {
    Add-Type -AssemblyName System.Windows.Forms
    $null = [GameWindow]::SetThreadDpiAwarenessContext([IntPtr](-4))
}

function Get-Frame {
        $window = [IntPtr]$Handle
        $rectangle = [GameWindow+Rect]::new()
        $origin = [GameWindow+Point]::new()
        if ([GameWindow]::IsHidden($window) -or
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
        # GDI may leave the alpha channel unset when rendering a window.
        $bitmap = [System.Drawing.Bitmap]::new($width, $height, [System.Drawing.Imaging.PixelFormat]::Format32bppRgb)
        try {
            $graphics = [System.Drawing.Graphics]::FromImage($bitmap)
            try {
                $covered = [GameWindow]::IsCovered($window, $origin.X, $origin.Y, $width, $height)
                if (!$covered) {
                    $graphics.CopyFromScreen($origin.X, $origin.Y, 0, 0, $area.Size)
                    $covered = [GameWindow]::IsCovered($window, $origin.X, $origin.Y, $width, $height)
                }
                if ($covered) {
                    $graphics.Clear([System.Drawing.Color]::Black)
                    $dc = $graphics.GetHdc()
                    try {
                        $rendered = [GameWindow]::RenderClient($window, $dc)
                    } finally {
                        $graphics.ReleaseHdc($dc)
                    }
                    if (!$rendered) { throw 'Image de Dofus indisponible. Nouvelle tentative en cours.' }
                }
            } finally {
                $graphics.Dispose()
            }
            if ($covered) {
                # Some graphics drivers report success with an entirely black frame.
                $black = [System.Drawing.Color]::Black.ToArgb()
                for ($i = 1; $i -lt 10; $i++) {
                    if ($bitmap.GetPixel([int]($width * $i / 10), [int]($height / 2)).ToArgb() -ne $black) { break }
                }
                if ($i -eq 10) { throw 'Image de Dofus noire. Nouvelle tentative en cours.' }
            }
            if ([GameWindow]::IsHidden($window) -or [GameWindow]::Owner($window) -ne $ProcessId) {
                throw 'Fenetre Dofus indisponible.'
            }
            return $bitmap
        } catch {
            $bitmap.Dispose()
            throw
        }
}

if ($Mode -eq 'capture') {
    if ([GameWindow]::Owner([IntPtr]$Handle) -ne $ProcessId) { throw 'Fenetre Dofus fermee.' }
    $frame = Get-Frame
    try {
        $frame.Save($ImagePath, [System.Drawing.Imaging.ImageFormat]::Png)
    } finally {
        $frame.Dispose()
    }
    exit
}

Add-Type -AssemblyName System.Runtime.WindowsRuntime
$null = [Windows.Globalization.Language,Windows.Foundation,ContentType=WindowsRuntime]
$null = [Windows.Media.Ocr.OcrEngine,Windows.Foundation,ContentType=WindowsRuntime]
$null = [Windows.Media.Ocr.OcrResult,Windows.Foundation,ContentType=WindowsRuntime]
$null = [Windows.Graphics.Imaging.SoftwareBitmap,Windows.Foundation,ContentType=WindowsRuntime]
$null = [Windows.Graphics.Imaging.BitmapPixelFormat,Windows.Foundation,ContentType=WindowsRuntime]
$null = [Windows.Graphics.Imaging.BitmapAlphaMode,Windows.Foundation,ContentType=WindowsRuntime]
$asTask = [System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object {
    $_.Name -eq 'AsTask' -and $_.IsGenericMethodDefinition -and
    $_.GetParameters().Length -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1'
} | Select-Object -First 1
$ocrTask = $asTask.MakeGenericMethod([Windows.Media.Ocr.OcrResult])

$language = [Windows.Globalization.Language]::new('fr-FR')
$engine = [Windows.Media.Ocr.OcrEngine]::TryCreateFromLanguage($language)
if ($null -eq $engine) {
    throw 'Ajoutez la reconnaissance optique de caracteres pour le francais dans les options de langue Windows.'
}

$pixelBuffer = [byte[]]::new(0)

function Read-Frame($Image, $Left = 0, $Top = 0, $Width = $Image.Width, $Height = $Image.Height) {
    $scaled = $null
    $maximum = [Windows.Media.Ocr.OcrEngine]::MaxImageDimension
    $scale = [Math]::Min(1.0, $maximum / [Math]::Max($Image.Width, $Image.Height))
    if ($scale -lt 1.0) {
        $scaled = [System.Drawing.Bitmap]::new($Image, [int]($Image.Width * $scale), [int]($Image.Height * $scale))
        $Image = $scaled
    }
    try {
        # GDI+ and Windows OCR both accept BGRA pixels, so no image encoding is needed.
        $rowBytes = $Image.Width * 4
        $byteCount = $rowBytes * $Image.Height
        if ($script:pixelBuffer.Length -lt $byteCount) {
            $script:pixelBuffer = [byte[]]::new($byteCount)
        }
        $rectangle = [System.Drawing.Rectangle]::new(0, 0, $Image.Width, $Image.Height)
        $pixels = $Image.LockBits($rectangle, [System.Drawing.Imaging.ImageLockMode]::ReadOnly,
            [System.Drawing.Imaging.PixelFormat]::Format32bppArgb)
        try {
            if ($pixels.Stride -eq $rowBytes) {
                [Runtime.InteropServices.Marshal]::Copy($pixels.Scan0, $pixelBuffer, 0, $byteCount)
            } else {
                for ($row = 0; $row -lt $Image.Height; $row++) {
                    $source = [IntPtr]::Add($pixels.Scan0, $row * $pixels.Stride)
                    [Runtime.InteropServices.Marshal]::Copy($source, $pixelBuffer, $row * $rowBytes, $rowBytes)
                }
            }
        } finally {
            $Image.UnlockBits($pixels)
        }
        $buffer = [System.Runtime.InteropServices.WindowsRuntime.WindowsRuntimeBufferExtensions]::AsBuffer(
            $pixelBuffer, 0, $byteCount)
        $bitmap = [Windows.Graphics.Imaging.SoftwareBitmap]::CreateCopyFromBuffer(
            $buffer, [Windows.Graphics.Imaging.BitmapPixelFormat]::Bgra8, $Image.Width, $Image.Height,
            [Windows.Graphics.Imaging.BitmapAlphaMode]::Ignore)
        try {
            $task = $ocrTask.Invoke($null, @($engine.RecognizeAsync($bitmap)))
            $result = $task.GetAwaiter().GetResult()
            $xRatio = $Width / $Image.Width
            $yRatio = $Height / $Image.Height
            $lines = @(
                foreach ($line in $result.Lines) {
                    ,@(
                        foreach ($word in $line.Words) {
                            $bounds = $word.BoundingRect
                            ,@($word.Text, [int]($Left + $bounds.X * $xRatio), [int]($Top + $bounds.Y * $yRatio),
                                [int]($bounds.Width * $xRatio), [int]($bounds.Height * $yRatio))
                        }
                    )
                }
            )
            return @{ lines = $lines }
        } finally {
            $bitmap.Dispose()
        }
    } finally {
        if ($null -ne $scaled) { $scaled.Dispose() }
    }
}

function Read-Region($Image, $Left, $Top, $Right, $Bottom) {
    $width = $Right - $Left
    $height = $Bottom - $Top
    if ($width -le 0 -or $height -le 0) { return }
    $scale = [Math]::Min(3.0, 3600.0 / [Math]::Max($width, $height))
    if ($scale -lt 1.5) { return }
    $crop = [System.Drawing.Bitmap]::new([int]($width * $scale), [int]($height * $scale))
    try {
        $graphics = [System.Drawing.Graphics]::FromImage($crop)
        try {
            $graphics.InterpolationMode = [System.Drawing.Drawing2D.InterpolationMode]::HighQualityBicubic
            $graphics.DrawImage($Image, [System.Drawing.Rectangle]::new(0, 0, $crop.Width, $crop.Height),
                $Left, $Top, $width, $height, [System.Drawing.GraphicsUnit]::Pixel)
        } finally {
            $graphics.Dispose()
        }
        Read-Frame $crop $Left $Top $width $height
    } finally {
        $crop.Dispose()
    }
}

function Read-Scene($Image) {
    $result = Read-Frame $Image
    $prices = [System.Collections.Generic.List[object]]::new()
    $lots = [System.Collections.Generic.List[object]]::new()
    $means = [System.Collections.Generic.List[object]]::new()
    $purchaseWords = [System.Collections.Generic.List[object]]::new()
    foreach ($line in $result.lines) {
        foreach ($word in $line) {
            switch -Regex ($word[0]) {
                '^Prix$'     { $prices.Add($word) }
                '^Lot$'      { $lots.Add($word) }
                '^moyen:?$'  { $means.Add($word) }
                'achet[e]?'  { $purchaseWords.Add($word) }
            }
        }
    }
    $marketHeadings = [System.Collections.Generic.List[object]]::new()
    $markets = [System.Collections.Generic.List[object]]::new()
    $result.views = @(
        foreach ($price in $prices) {
            $height = $price[4]
            $lot = $lots | Where-Object {
                [Math]::Abs($_[2] - $price[2]) -le $_[4] -and
                $price[1] -gt ($_[1] + 7 * $_[4]) -and $price[1] -lt ($_[1] + 34 * $_[4])
            } | Select-Object -First 1
            if ($null -eq $lot) { continue }
            $buttons = @($purchaseWords | Where-Object {
                $_[0] -ieq 'Acheter' -and $_[2] -gt $price[2] -and
                $_[1] -gt ($price[1] + $price[3]) -and $_[1] -lt ($price[1] + 11 * $height) -and
                $_[2] -lt ($price[2] + 38 * $height)
            })
            $marketHeadings.Add($lot)
            $last = $buttons | Sort-Object -Property { $_[2] } -Descending | Select-Object -First 1
            $height = $lot[4]
            $left = [Math]::Max(0, $lot[1] - 8 * $height)
            $top = [Math]::Max(0, $lot[2] - 19 * $height)
            $right = [Math]::Min($Image.Width, $price[1] + 19 * $height)
            $bottom = $lot[2] + 19 * $height
            if ($null -ne $last) { $bottom = [Math]::Max($bottom, $last[2] + 3 * $height) }
            $bottom = [Math]::Min($Image.Height, $bottom)
            Read-Region $Image $left $top $right $bottom

            # Windows OCR can ignore isolated quantities when it sees the whole panel.
            # Keep the offer rows together and leave out the header and item icons.
            $left = [Math]::Max(0, [int]($lot[1] - .6 * $height))
            $top = [int]($lot[2] + 1.6 * $height)
            $table = Read-Region $Image $left $top $right $bottom
            if ($null -ne $table) {
                $market = @{ lot = @($lot[1], $lot[2]); lines = $table.lines }
                # Behind a short list the crop can contain unrelated game text.
                # Re-read the visible purchase rows with that area removed.
                if ($null -ne $last) {
                    $lastRowBottom = $last[2] + 3 * $height
                    if ($lastRowBottom -lt $bottom - $height) {
                        $focused = Read-Region $Image $left $top $right $lastRowBottom
                        if ($null -ne $focused) { $market.focused = $focused.lines }
                    }
                }
                $markets.Add($market)
            }
        }

        # A small HDV panel can lose both column titles in the full-window OCR.
        # Locate it from the average label and a purchase button below and to the right.
        foreach ($label in $prices) {
            $height = $label[4]
            $mean = $means | Where-Object {
                [Math]::Abs($_[2] - $label[2]) -le $height -and
                $_[1] -ge ($label[1] + $label[3] - 1) -and $_[1] -lt ($label[1] + 5 * $height)
            } | Select-Object -First 1
            if ($null -eq $mean) { continue }
            $heading = $marketHeadings | Where-Object {
                [Math]::Abs($_[1] - $label[1]) -lt 4 * $height -and
                $_[2] -gt ($label[2] + 3 * $height) -and $_[2] -lt ($label[2] + 11 * $height)
            } | Select-Object -First 1
            if ($null -ne $heading) { continue }
            $buttons = @($purchaseWords | Where-Object {
                $_[1] -gt ($label[1] + 14 * $height) -and
                $_[1] -lt ($label[1] + 31 * $height) -and $_[2] -gt ($label[2] + 6 * $height) -and
                $_[2] -lt ($label[2] + 27 * $height)
            })
            if (!$buttons.Count) { continue }
            $last = $buttons | Sort-Object -Property { $_[2] } -Descending | Select-Object -First 1
            $left = [Math]::Max(0, $label[1] - 9 * $height)
            $top = [Math]::Max(0, $label[2] - 10 * $height)
            $right = [Math]::Min($Image.Width, $last[1] + $last[3] + 4 * $height)
            $bottom = [Math]::Min($Image.Height, [Math]::Max($label[2] + 21 * $height, $last[2] + 5 * $height))
            Read-Region $Image $left $top $right $bottom
        }
    )
    $result.markets = $markets.ToArray()
    return $result
}

if ($Mode -eq 'inspect') {
    $image = [System.Drawing.Bitmap]::new($ImagePath)
    try {
        ConvertTo-Json -InputObject (Read-Scene $image) -Depth 9 -Compress
    } finally {
        $image.Dispose()
    }
    exit
}

while ([GameWindow]::Owner([IntPtr]$Handle) -eq $ProcessId) {
    $clock = [Diagnostics.Stopwatch]::StartNew()
    try {
        $frame = Get-Frame
        try {
            $result = Read-Scene $frame
        } finally {
            $frame.Dispose()
        }
    } catch {
        $result = @{ unavailable = $_.Exception.Message }
    }
    [Console]::WriteLine((ConvertTo-Json -InputObject $result -Depth 9 -Compress))
    Start-Sleep -Milliseconds ([Math]::Max(100, 500 - $clock.ElapsedMilliseconds))
}
throw 'Fenetre Dofus fermee.'
