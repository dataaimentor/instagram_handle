param(
    [Parameter(Mandatory=$true)][string]$SpecPath,
    [Parameter(Mandatory=$true)][string]$OutDir,
    [Parameter(Mandatory=$false)][string]$StageDir = ""
)

$ErrorActionPreference = "Stop"
Add-Type -AssemblyName System.Drawing

$spec = Get-Content -Raw -Encoding UTF8 $SpecPath | ConvertFrom-Json
$slides = $spec.slides
if (-not $slides -or $slides.Count -eq 0) {
    throw "No slides found in $SpecPath"
}

$brand = if ($spec.brand) { [string]$spec.brand } else { "@dataaimentor" }
New-Item -ItemType Directory -Force -Path $OutDir | Out-Null

function New-RoundedRectPath {
    param([float]$X, [float]$Y, [float]$W, [float]$H, [float]$R)
    $path = New-Object System.Drawing.Drawing2D.GraphicsPath
    $d = $R * 2
    $path.AddArc($X, $Y, $d, $d, 180, 90)
    $path.AddArc($X + $W - $d, $Y, $d, $d, 270, 90)
    $path.AddArc($X + $W - $d, $Y + $H - $d, $d, $d, 0, 90)
    $path.AddArc($X, $Y + $H - $d, $d, $d, 90, 90)
    $path.CloseFigure()
    return $path
}

function Measure-TextHeight {
    param([System.Drawing.Graphics]$G, [string]$Text, [System.Drawing.Font]$Font, [float]$MaxWidth)
    $sf = [System.Drawing.StringFormat]::GenericTypographic
    $size = $G.MeasureString($Text, $Font, [int]$MaxWidth, $sf)
    return [math]::Ceiling($size.Height)
}

function Draw-WrappedText {
    param(
        [System.Drawing.Graphics]$G,
        [string]$Text,
        [System.Drawing.Font]$Font,
        [System.Drawing.Brush]$Brush,
        [float]$X,
        [float]$Y,
        [float]$Width
    )
    $sf = [System.Drawing.StringFormat]::GenericTypographic
    $h = Measure-TextHeight -G $G -Text $Text -Font $Font -MaxWidth $Width
    $rect = New-Object System.Drawing.RectangleF($X, $Y, $Width, ($h + 24))
    $G.DrawString($Text, $Font, $Brush, $rect, $sf)
    return $h
}

$W = 1080
$H = 1350
$padX = 76
$contentW = $W - ($padX * 2)
$total = $slides.Count

# Colors & Brushes
$cBgTop     = [System.Drawing.Color]::FromArgb(255, 7, 11, 20)
$cBgBottom  = [System.Drawing.Color]::FromArgb(255, 15, 23, 42)
$cGrid      = [System.Drawing.Color]::FromArgb(16, 148, 163, 184)
$cCyan      = [System.Drawing.Color]::FromArgb(255, 34, 211, 238)
$cCyanFill  = [System.Drawing.Color]::FromArgb(28, 34, 211, 238)
$cCyanEdge  = [System.Drawing.Color]::FromArgb(130, 34, 211, 238)
$cAmber     = [System.Drawing.Color]::FromArgb(255, 251, 191, 36)
$cAmberFill = [System.Drawing.Color]::FromArgb(24, 245, 158, 11)
$cAmberEdge = [System.Drawing.Color]::FromArgb(140, 245, 158, 11)
$cCardFill  = [System.Drawing.Color]::FromArgb(225, 15, 23, 42)
$cCardEdge  = [System.Drawing.Color]::FromArgb(65, 148, 163, 184)
$cWhite     = [System.Drawing.Color]::FromArgb(255, 248, 250, 252)
$cSlate300  = [System.Drawing.Color]::FromArgb(255, 203, 213, 225)
$cSlate400  = [System.Drawing.Color]::FromArgb(255, 148, 163, 184)
$cDarkText  = [System.Drawing.Color]::FromArgb(255, 4, 16, 29)
$cCodeBg    = [System.Drawing.Color]::FromArgb(245, 2, 6, 23)
$cCodeText  = [System.Drawing.Color]::FromArgb(255, 103, 232, 249)

$bWhite    = New-Object System.Drawing.SolidBrush($cWhite)
$bSlate300 = New-Object System.Drawing.SolidBrush($cSlate300)
$bSlate400 = New-Object System.Drawing.SolidBrush($cSlate400)
$bCyan     = New-Object System.Drawing.SolidBrush($cCyan)
$bAmber    = New-Object System.Drawing.SolidBrush($cAmber)
$bDarkText = New-Object System.Drawing.SolidBrush($cDarkText)
$bCardFill = New-Object System.Drawing.SolidBrush($cCardFill)
$bCyanFill = New-Object System.Drawing.SolidBrush($cCyanFill)
$bAmberFill= New-Object System.Drawing.SolidBrush($cAmberFill)
$bCodeBg   = New-Object System.Drawing.SolidBrush($cCodeBg)
$bCodeText = New-Object System.Drawing.SolidBrush($cCodeText)

$pGrid     = New-Object System.Drawing.Pen($cGrid, 1)
$pCardEdge = New-Object System.Drawing.Pen($cCardEdge, 2)
$pCyanEdge = New-Object System.Drawing.Pen($cCyanEdge, 2)
$pAmberEdge= New-Object System.Drawing.Pen($cAmberEdge, 2)
$pDivider  = New-Object System.Drawing.Pen([System.Drawing.Color]::FromArgb(50, 148, 163, 184), 1.5)

$fTag      = New-Object System.Drawing.Font("Segoe UI", 19, [System.Drawing.FontStyle]::Bold, [System.Drawing.GraphicsUnit]::Point)
$fCounter  = New-Object System.Drawing.Font("Segoe UI", 20, [System.Drawing.FontStyle]::Bold, [System.Drawing.GraphicsUnit]::Point)
$fCoverH1  = New-Object System.Drawing.Font("Segoe UI", 56, [System.Drawing.FontStyle]::Bold, [System.Drawing.GraphicsUnit]::Point)
$fH1       = New-Object System.Drawing.Font("Segoe UI", 44, [System.Drawing.FontStyle]::Bold, [System.Drawing.GraphicsUnit]::Point)
$fSubCover = New-Object System.Drawing.Font("Segoe UI", 26, [System.Drawing.FontStyle]::Regular, [System.Drawing.GraphicsUnit]::Point)
$fSub      = New-Object System.Drawing.Font("Segoe UI", 23, [System.Drawing.FontStyle]::Regular, [System.Drawing.GraphicsUnit]::Point)
$fCardH    = New-Object System.Drawing.Font("Segoe UI", 23, [System.Drawing.FontStyle]::Bold, [System.Drawing.GraphicsUnit]::Point)
$fCardB    = New-Object System.Drawing.Font("Segoe UI", 20, [System.Drawing.FontStyle]::Regular, [System.Drawing.GraphicsUnit]::Point)
$fNum      = New-Object System.Drawing.Font("Segoe UI", 19, [System.Drawing.FontStyle]::Bold, [System.Drawing.GraphicsUnit]::Point)
$fCode     = New-Object System.Drawing.Font("Consolas", 17, [System.Drawing.FontStyle]::Regular, [System.Drawing.GraphicsUnit]::Point)
$fCta      = New-Object System.Drawing.Font("Segoe UI", 21, [System.Drawing.FontStyle]::Bold, [System.Drawing.GraphicsUnit]::Point)
$fFooter   = New-Object System.Drawing.Font("Segoe UI", 19, [System.Drawing.FontStyle]::Bold, [System.Drawing.GraphicsUnit]::Point)

for ($i = 0; $i -lt $total; $i++) {
    $slide = $slides[$i]
    $idx = $i + 1
    $bmp = New-Object System.Drawing.Bitmap($W, $H)
    $g = [System.Drawing.Graphics]::FromImage($bmp)
    $g.SmoothingMode = [System.Drawing.Drawing2D.SmoothingMode]::AntiAlias
    $g.TextRenderingHint = [System.Drawing.Text.TextRenderingHint]::AntiAliasGridFit

    # Background gradient
    $bgRect = New-Object System.Drawing.Rectangle(0, 0, $W, $H)
    $bgBrush = New-Object System.Drawing.Drawing2D.LinearGradientBrush($bgRect, $cBgTop, $cBgBottom, 135)
    $g.FillRectangle($bgBrush, $bgRect)
    $bgBrush.Dispose()

    # Subtle ambient glow circles
    $glow1 = New-Object System.Drawing.SolidBrush([System.Drawing.Color]::FromArgb(26, 34, 211, 238))
    $g.FillEllipse($glow1, 680, -120, 560, 560)
    $glow1.Dispose()
    $glow2 = New-Object System.Drawing.SolidBrush([System.Drawing.Color]::FromArgb(20, 245, 158, 11))
    $g.FillEllipse($glow2, -160, 920, 520, 520)
    $glow2.Dispose()

    # Grid lines
    for ($gx = 0; $gx -le $W; $gx += 54) { $g.DrawLine($pGrid, $gx, 0, $gx, $H) }
    for ($gy = 0; $gy -le $H; $gy += 54) { $g.DrawLine($pGrid, 0, $gy, $W, $gy) }

    # Top Bar: Tag pill + slide counter
    $tagText = if ($slide.tag) { ([string]$slide.tag).ToUpper() } else { "DATA & AI" }
    $tagSize = $g.MeasureString($tagText, $fTag)
    $tagW = [math]::Min(($tagSize.Width + 48), 720)
    $tagPath = New-RoundedRectPath -X $padX -Y 68 -W $tagW -H 54 -R 27
    $g.FillPath($bCyanFill, $tagPath)
    $g.DrawPath($pCyanEdge, $tagPath)
    $g.DrawString($tagText, $fTag, $bCyan, ($padX + 24), 79)
    $tagPath.Dispose()

    $counterText = "{0:D2} / {1:D2}" -f $idx, $total
    $counterSize = $g.MeasureString($counterText, $fCounter)
    $g.DrawString($counterText, $fCounter, $bSlate400, ($W - $padX - $counterSize.Width), 78)

    # Vertical layout starting Y
    $isCover = ($slide.type -eq "cover")
    $curY = if ($isCover) { 270 } else { 195 }

    # Title
    if ($slide.title) {
        $titleFont = if ($isCover) { $fCoverH1 } else { $fH1 }
        $th = Draw-WrappedText -G $g -Text ([string]$slide.title) -Font $titleFont -Brush $bWhite -X $padX -Y $curY -Width $contentW
        $curY += $th + 26
    }

    # Subtitle
    if ($slide.subtitle) {
        $subFont = if ($isCover) { $fSubCover } else { $fSub }
        $sh = Draw-WrappedText -G $g -Text ([string]$slide.subtitle) -Font $subFont -Brush $bSlate300 -X $padX -Y $curY -Width $contentW
        $curY += $sh + 34
    }

    # Cards
    if ($slide.cards) {
        foreach ($card in $slide.cards) {
            $heading = [string]$card.heading
            $body = [string]$card.body
            $hh = Measure-TextHeight -G $g -Text $heading -Font $fCardH -MaxWidth ($contentW - 68)
            $bh = Measure-TextHeight -G $g -Text $body -Font $fCardB -MaxWidth ($contentW - 68)
            $cardH = 28 + $hh + 14 + $bh + 32

            $cp = New-RoundedRectPath -X $padX -Y $curY -W $contentW -H $cardH -R 24
            if ($card.tone -eq "amber") {
                $g.FillPath($bCardFill, $cp)
                $g.FillPath($bAmberFill, $cp)
                $g.DrawPath($pAmberEdge, $cp)
                $hBrush = $bAmber
            } else {
                $g.FillPath($bCardFill, $cp)
                $g.FillPath($bCyanFill, $cp)
                $g.DrawPath($pCyanEdge, $cp)
                $hBrush = $bCyan
            }
            $cp.Dispose()

            Draw-WrappedText -G $g -Text $heading -Font $fCardH -Brush $hBrush -X ($padX + 34) -Y ($curY + 26) -Width ($contentW - 68) | Out-Null
            Draw-WrappedText -G $g -Text $body -Font $fCardB -Brush $bWhite -X ($padX + 34) -Y ($curY + 26 + $hh + 14) -Width ($contentW - 68) | Out-Null
            $curY += $cardH + 24
        }
    }

    # Bullets
    if ($slide.bullets) {
        $bIdx = 1
        foreach ($b in $slide.bullets) {
            $hasLabel = $null -ne $b.label
            $label = if ($hasLabel) { [string]$b.label } else { "" }
            $text  = if ($hasLabel) { [string]$b.text } else { [string]$b }

            $textMaxW = $contentW - 134
            $lh = if ($label) { Measure-TextHeight -G $g -Text $label -Font $fCardH -MaxWidth $textMaxW } else { 0 }
            $bh = Measure-TextHeight -G $g -Text $text -Font $fCardB -MaxWidth $textMaxW
            $innerH = if ($label) { $lh + 8 + $bh } else { $bh }
            $boxH = [math]::Max(96, (26 + $innerH + 28))

            $bp = New-RoundedRectPath -X $padX -Y $curY -W $contentW -H $boxH -R 22
            $g.FillPath($bCardFill, $bp)
            $g.DrawPath($pCardEdge, $bp)
            $bp.Dispose()

            # Number badge
            $np = New-RoundedRectPath -X ($padX + 26) -Y ($curY + 26) -W 54 -H 54 -R 14
            $g.FillPath($bCyanFill, $np)
            $g.DrawPath($pCyanEdge, $np)
            $np.Dispose()
            $numStr = "{0:D2}" -f $bIdx
            $numSize = $g.MeasureString($numStr, $fNum)
            $g.DrawString($numStr, $fNum, $bCyan, ($padX + 26 + (54 - $numSize.Width) / 2), ($curY + 36))

            $tx = $padX + 102
            $ty = $curY + 24
            if ($label) {
                Draw-WrappedText -G $g -Text $label -Font $fCardH -Brush $bWhite -X $tx -Y $ty -Width $textMaxW | Out-Null
                Draw-WrappedText -G $g -Text $text -Font $fCardB -Brush $bSlate300 -X $tx -Y ($ty + $lh + 8) -Width $textMaxW | Out-Null
            } else {
                Draw-WrappedText -G $g -Text $text -Font $fCardB -Brush $bWhite -X $tx -Y $ty -Width $textMaxW | Out-Null
            }

            $curY += $boxH + 22
            $bIdx++
        }
    }

    # Optional Code Snippet
    if ($slide.code) {
        $codeStr = [string]$slide.code
        $ch = Measure-TextHeight -G $g -Text $codeStr -Font $fCode -MaxWidth ($contentW - 60)
        $codeBoxH = $ch + 48
        $cbp = New-RoundedRectPath -X $padX -Y $curY -W $contentW -H $codeBoxH -R 20
        $g.FillPath($bCodeBg, $cbp)
        $g.DrawPath($pCyanEdge, $cbp)
        $cbp.Dispose()
        Draw-WrappedText -G $g -Text $codeStr -Font $fCode -Brush $bCodeText -X ($padX + 30) -Y ($curY + 24) -Width ($contentW - 60) | Out-Null
        $curY += $codeBoxH + 24
    }

    # Optional CTA Pill
    if ($slide.cta) {
        $ctaText = [string]$slide.cta
        $ctaSize = $g.MeasureString($ctaText, $fCta)
        $ctaW = [math]::Min(($ctaSize.Width + 68), $contentW)
        $ctaY = [math]::Max($curY + 14, 1080)
        if ($ctaY -gt 1125) { $ctaY = 1125 }
        $ctaPath = New-RoundedRectPath -X $padX -Y $ctaY -W $ctaW -H 74 -R 37
        $ctaBrush = New-Object System.Drawing.Drawing2D.LinearGradientBrush(
            (New-Object System.Drawing.RectangleF($padX, $ctaY, $ctaW, 74)),
            [System.Drawing.Color]::FromArgb(255, 6, 182, 212),
            [System.Drawing.Color]::FromArgb(255, 59, 130, 246),
            0
        )
        $g.FillPath($ctaBrush, $ctaPath)
        $ctaBrush.Dispose()
        $ctaPath.Dispose()
        $g.DrawString($ctaText, $fCta, $bDarkText, ($padX + 34), ($ctaY + 18))
    }

    # Footer
    $g.DrawLine($pDivider, $padX, 1234, ($W - $padX), 1234)
    $g.DrawString($brand, $fFooter, $bWhite, $padX, 1258)
    $swipeText = if ($idx -lt $total) { "Swipe ->" } else { "Save & Follow" }
    $swipeSize = $g.MeasureString($swipeText, $fFooter)
    $g.DrawString($swipeText, $fFooter, $bSlate400, ($W - $padX - $swipeSize.Width), 1258)

    $outFile = Join-Path $OutDir ("slide-{0}.png" -f $idx)
    $bmp.Save($outFile, [System.Drawing.Imaging.ImageFormat]::Png)
    if ($StageDir) {
        New-Item -ItemType Directory -Force -Path $StageDir | Out-Null
        Copy-Item -Force $outFile (Join-Path $StageDir ("slide-{0}.png" -f $idx))
    }
    $g.Dispose()
    $bmp.Dispose()
    Write-Output $outFile
}
