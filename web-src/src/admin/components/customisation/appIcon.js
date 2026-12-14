// Draws the home-screen / favicon icon in the browser (3.3.0): a Material Icons glyph (or one or
// two typed characters) on a coloured square. The server only stores the PNGs, so it needs no
// image library and the icon looks exactly like the preview.

export const ICON_SIZES = [32, 180, 192, 512];

function isLigature(icon) {
    return /^[a-z0-9_]+$/.test(icon || '');
}

export async function ensureIconFontLoaded() {
    if (document.fonts && document.fonts.load) {
        try {
            await document.fonts.load('100px "Material Icons"', 'home');
        } catch (e) {
            // drawn with whatever is available
        }
    }
}

// size: the square's size in pixels. Small sizes (the browser tab) get rounded corners; home-screen
// sizes are full squares, because iPadOS and Android round or mask them themselves.
export function drawAppIcon(canvas, size, iconSettings) {
    canvas.width = size;
    canvas.height = size;
    const ctx = canvas.getContext('2d');
    ctx.clearRect(0, 0, size, size);

    ctx.fillStyle = iconSettings.background;
    if (size <= 64) {
        const radius = size * 0.2;
        ctx.beginPath();
        ctx.moveTo(radius, 0);
        ctx.arcTo(size, 0, size, size, radius);
        ctx.arcTo(size, size, 0, size, radius);
        ctx.arcTo(0, size, 0, 0, radius);
        ctx.arcTo(0, 0, size, 0, radius);
        ctx.closePath();
        ctx.fill();
    } else {
        ctx.fillRect(0, 0, size, size);
    }

    const icon = iconSettings.icon || 'dns';
    ctx.fillStyle = iconSettings.foreground;
    ctx.textAlign = 'center';
    ctx.textBaseline = 'middle';
    if (isLigature(icon)) {
        // 60% of the square: inside the safe zone of a masked (circular) Android icon too
        const glyphSize = Math.round(size * (size <= 64 ? 0.78 : 0.6));
        ctx.font = glyphSize + 'px "Material Icons"';
        ctx.fillText(icon, size / 2, size / 2);
    } else {
        const textSize = Math.round(size * (icon.length > 1 ? 0.42 : 0.56));
        ctx.font = '500 ' + textSize + 'px Roboto, -apple-system, "Segoe UI", sans-serif';
        ctx.fillText(icon, size / 2, size / 2 + size * 0.03);
    }
}

export async function renderAppIcons(iconSettings) {
    await ensureIconFontLoaded();
    const result = {};
    for (const size of ICON_SIZES) {
        const canvas = document.createElement('canvas');
        drawAppIcon(canvas, size, iconSettings);
        result[String(size)] = canvas.toDataURL('image/png');
    }
    return result;
}
