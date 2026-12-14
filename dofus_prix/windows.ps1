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

if ($Mode -in 'capture', 'watch') {
    Add-Type -AssemblyName System.Windows.Forms
    $null = [GameWindow]::SetThreadDpiAwarenessContext([IntPtr](-4))
}

function Get-Frame {
        $window = [IntPtr]$Handle
        $rectangle = [GameWindow+Rect]::new()
        $origin = [GameWindow+Point]::new()
        if ([GameWindow]::IsIconic($window) -or -not [GameWindow]::IsWindowVisible($window) -or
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

function Read-Frame($Image, $Left = 0, $Top = 0, $Width = $Image.Width, $Height = $Image.Height) {
    $scaled = $null
    $maximum = [Windows.Media.Ocr.OcrEngine]::MaxImageDimension
    $scale = [Math]::Min(1.0, $maximum / [Math]::Max($Image.Width, $Image.Height))
    if ($scale -lt 1.0) {
        $scaled = [System.Drawing.Bitmap]::new($Image, [int]($Image.Width * $scale), [int]($Image.Height * $scale))
        $Image = $scaled
    }
    $memory = [System.IO.MemoryStream]::new()
    try {
        $Image.Save($memory, [System.Drawing.Imaging.ImageFormat]::Bmp)
        $memory.Position = 0
        $stream = [System.IO.WindowsRuntimeStreamExtensions]::AsRandomAccessStream($memory)
        try {
            $decoder = Wait-Result ([Windows.Graphics.Imaging.BitmapDecoder]::CreateAsync($stream)) ([Windows.Graphics.Imaging.BitmapDecoder])
            $bitmap = Wait-Result ($decoder.GetSoftwareBitmapAsync()) ([Windows.Graphics.Imaging.SoftwareBitmap])
            try {
                $result = Wait-Result ($engine.RecognizeAsync($bitmap)) ([Windows.Media.Ocr.OcrResult])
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
            $stream.Dispose()
        }
    } finally {
        $memory.Dispose()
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
    $words = @(foreach ($line in $result.lines) { foreach ($word in $line) { ,$word } })
    $marketHeadings = [System.Collections.Generic.List[object]]::new()
    $markets = [System.Collections.Generic.List[object]]::new()
    $result.views = @(
        foreach ($price in $words) {
            if ($price[0] -ine 'Prix') { continue }
            $height = $price[4]
            $lot = $words | Where-Object {
                $_[0] -ieq 'Lot' -and [Math]::Abs($_[2] - $price[2]) -le $_[4] -and
                $price[1] -gt ($_[1] + 7 * $_[4]) -and $price[1] -lt ($_[1] + 34 * $_[4])
            } | Select-Object -First 1
            $buttons = @($words | Where-Object {
                $_[0] -ieq 'Acheter' -and $_[2] -gt $price[2] -and
                $_[1] -gt ($price[1] + $price[3]) -and $_[1] -lt ($price[1] + 11 * $height) -and
                $_[2] -lt ($price[2] + 38 * $height)
            })
            if ($null -eq $lot) { continue }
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
        foreach ($label in $words) {
            if ($label[0] -ine 'Prix') { continue }
            $height = $label[4]
            $mean = $words | Where-Object {
                $_[0] -imatch '^moyen:?$' -and [Math]::Abs($_[2] - $label[2]) -le $height -and
                $_[1] -ge ($label[1] + $label[3] - 1) -and $_[1] -lt ($label[1] + 5 * $height)
            } | Select-Object -First 1
            if ($null -eq $mean) { continue }
            $heading = $marketHeadings | Where-Object {
                [Math]::Abs($_[1] - $label[1]) -lt 4 * $height -and
                $_[2] -gt ($label[2] + 3 * $height) -and $_[2] -lt ($label[2] + 11 * $height)
            } | Select-Object -First 1
            if ($null -ne $heading) { continue }
            $buttons = @($words | Where-Object {
                $_[0] -imatch 'achet[e]?' -and $_[1] -gt ($label[1] + 14 * $height) -and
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
    Start-Sleep -Milliseconds ([Math]::Max(100, 850 - $clock.ElapsedMilliseconds))
}
throw 'Fenetre Dofus fermee.'
