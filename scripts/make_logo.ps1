# Prepare les variantes du logo a partir de frontend/Logo.png (fond transparent, 2172x724).
# Sorties : complet (avec slogan), compact (sans slogan), icone (bouclier), en clair et en sombre.
# Aucune dependance : System.Drawing de Windows.
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Drawing
$root = Split-Path $PSScriptRoot -Parent
$out = Join-Path $root 'frontend\src\assets\logo'
New-Item -ItemType Directory -Force $out | Out-Null

Add-Type -ReferencedAssemblies System.Drawing -TypeDefinition @'
using System;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.Drawing.Imaging;
using System.Runtime.InteropServices;

public static class LogoMaker {
  // mode : "full" (slogan), "compact" (sans slogan), "icon" (bouclier seul)
  public static void Export(string source, string target, string mode, bool dark, int width, bool square) {
    using (var src = new Bitmap(source)) {
      int w = src.Width, h = src.Height;
      var data = src.LockBits(new Rectangle(0, 0, w, h), ImageLockMode.ReadOnly, PixelFormat.Format32bppArgb);
      var px = new byte[w * h * 4];
      Marshal.Copy(data.Scan0, px, 0, px.Length);
      src.UnlockBits(data);
      for (int y = 0; y < h; y++) for (int x = 0; x < w; x++) {
        int i = (y * w + x) * 4;
        double b = px[i], g = px[i + 1], r = px[i + 2];
        bool erase = px[i + 3] < 40;                                   // poussieres du detourage
        if (mode == "compact" && x >= 768 && y >= 482) erase = true;   // slogan
        if (mode == "icon") {
          if (x >= 768 && y >= 500) erase = true;
          if (x >= 662 && y <= 478 && x >= 668 + (468 - y) * 0.62) erase = true; // jambe du A
        }
        if (erase) { px[i + 3] = 0; continue; }
        if (dark && x >= 672) {                                         // lettres bleu marine -> clair
          double l = 0.3 * r + 0.59 * g + 0.11 * b;
          if (l < 135) {
            double t = Math.Min(1.0, (135 - l) / 75.0) * 0.92;
            px[i]     = (byte)(b + (255 - b) * t);
            px[i + 1] = (byte)(g + (234 - g) * t);
            px[i + 2] = (byte)(r + (218 - r) * t);
          }
        }
      }
      using (var work = new Bitmap(w, h, PixelFormat.Format32bppArgb)) {
        var wd = work.LockBits(new Rectangle(0, 0, w, h), ImageLockMode.WriteOnly, PixelFormat.Format32bppArgb);
        Marshal.Copy(px, 0, wd.Scan0, px.Length);
        work.UnlockBits(wd);
        var crop = mode == "icon" ? new Rectangle(188, 128, 590, 424)
                 : mode == "compact" ? new Rectangle(188, 128, 1800, 428)
                 : new Rectangle(188, 128, 1800, 432);
        int height = square ? width : (int)Math.Round(width * (double)crop.Height / crop.Width);
        int drawH = (int)Math.Round(width * (double)crop.Height / crop.Width);
        using (var dst = new Bitmap(width, height, PixelFormat.Format32bppArgb))
        using (var gr = Graphics.FromImage(dst))
        using (var attr = new ImageAttributes()) {
          gr.InterpolationMode = InterpolationMode.HighQualityBicubic;
          gr.SmoothingMode = SmoothingMode.HighQuality;
          gr.PixelOffsetMode = PixelOffsetMode.HighQuality;
          gr.CompositingQuality = CompositingQuality.HighQuality;
          attr.SetWrapMode(WrapMode.TileFlipXY);
          gr.DrawImage(work, new Rectangle(0, (height - drawH) / 2, width, drawH),
                       crop.X, crop.Y, crop.Width, crop.Height, GraphicsUnit.Pixel, attr);
          dst.Save(target, ImageFormat.Png);
        }
      }
    }
  }
}
'@

$source = Join-Path $root 'frontend\Logo.png'
foreach ($theme in 'light', 'dark') {
  $dark = $theme -eq 'dark'
  [LogoMaker]::Export($source, (Join-Path $out "full-$theme.png"), 'full', $dark, 1200, $false)
  [LogoMaker]::Export($source, (Join-Path $out "compact-$theme.png"), 'compact', $dark, 720, $false)
}
[LogoMaker]::Export($source, (Join-Path $out 'icon.png'), 'icon', $false, 256, $true)
[LogoMaker]::Export($source, (Join-Path $root 'frontend\public\favicon.png'), 'icon', $false, 64, $true)
Get-ChildItem $out, (Join-Path $root 'frontend\public\favicon.png') | ForEach-Object { '{0} {1} Ko' -f $_.Name, [int]($_.Length / 1KB) }
