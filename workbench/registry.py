from __future__ import annotations

from .specs import Opt, Spec, Tool

PDF = [".pdf"]
IMG = [".jpg", ".jpeg", ".jfif", ".png", ".webp", ".bmp", ".tif", ".tiff", ".gif", ".ico"]
OFFICE = [".doc", ".docx", ".odt", ".rtf", ".txt", ".ppt", ".pptx", ".odp", ".xls", ".xlsx", ".ods", ".csv", ".html"]
VIDEO = [".mp4", ".mov", ".mkv", ".webm", ".avi", ".m4v", ".wmv", ".flv", ".gif", ".mpg", ".mpeg", ".3gp", ".ts"]
AUDIO = [".mp3", ".wav", ".m4a", ".aac", ".flac", ".ogg", ".opus", ".wma", ".aiff"]
MEDIA = VIDEO + AUDIO

CATEGORIES = ["PDF", "Images", "Media", "QR", "Security", "Color"]
ACCENTS = {"PDF": "#e5484d", "Images": "#3e7bfa", "Media": "#8e4ec6", "QR": "#12a594", "Security": "#d97706", "Color": "#d6409f"}

PAGES_OPT = Opt("pages", "Pages", "text", "", placeholder="All pages  (e.g. 1-3, 5, 8-)")
QUALITY = Opt("quality", "Quality", "slider", 85, min=1, max=100)


def P(fn):
    return f"workbench.engines.pdf:{fn}"


def I(fn):
    return f"workbench.engines.images:{fn}"


def M(fn):
    return f"workbench.engines.media:{fn}"


TOOLS = [
    Tool("pdf-merge", "Merge PDF", "PDF", "Combine PDFs in the order you set.",
         Spec(P("merge"), PDF, "Merge PDFs", [Opt("name", "Output name", "text", "merged")], min_files=2, reorderable=True), keywords="combine join"),
    Tool("pdf-split", "Split PDF", "PDF", "Split by page ranges or every N pages.",
         Spec(P("split"), PDF, "Split PDF", [
             Opt("mode", "Mode", "choice", "ranges", choices=[("Custom ranges, one file each", "ranges"), ("Every N pages", "every"), ("Selected pages into one file", "extract")]),
             Opt("ranges", "Ranges", "text", "", placeholder="1-3, 4-6, 7-", show_if=("mode", ["ranges", "extract"])),
             Opt("every", "Pages per file", "int", 1, min=1, max=10000, show_if=("mode", ["every"])),
         ]), keywords="separate break"),
    Tool("pdf-compress", "Compress PDF", "PDF", "Shrink PDFs by downsampling images.",
         Spec(P("compress"), PDF, "Compress PDF", [
             Opt("level", "Level", "choice", "recommended", choices=[("Recommended: 150 dpi images, good quality", "recommended"), ("Light: lossless clean-up only", "light"), ("Extreme: 96 dpi images, smallest file", "extreme")]),
         ]), keywords="reduce size smaller optimize"),
    Tool("pdf-organize", "Organize PDF", "PDF", "Drag pages to reorder, rotate or delete them.", page="workbench.tools.pdf_tools:OrganizePage", keywords="sort rearrange pages thumbnails visual"),
    Tool("pdf-rotate", "Rotate PDF", "PDF", "Rotate all pages or a selection.",
         Spec(P("rotate"), PDF, "Rotate pages", [
             Opt("angle", "Rotation", "choice", 90, choices=[("90° clockwise", 90), ("180°", 180), ("90° counter-clockwise", 270)]), PAGES_OPT,
         ]), keywords="turn orientation"),
    Tool("pdf-delete", "Delete pages", "PDF", "Remove pages you don't need.",
         Spec(P("delete_pages"), PDF, "Delete pages", [Opt("pages", "Pages to delete", "text", "", placeholder="e.g. 2, 5-7, last")]), keywords="remove"),
    Tool("pdf-extract", "Extract pages", "PDF", "Pull selected pages into a new PDF.",
         Spec(P("split"), PDF, "Extract pages", [Opt("mode", "", "hidden", "extract"), Opt("ranges", "Pages to keep", "text", "", placeholder="e.g. 1, 3-4, 10-")]), keywords="select"),
    Tool("pdf-reorder", "Reorder pages", "PDF", "Type a new page order or reverse it.",
         Spec(P("reorder"), PDF, "Reorder", [Opt("order", "New order", "text", "reverse", placeholder="e.g. 3,1,2,4-  or  reverse")]), keywords="sort reverse"),
    Tool("pdf-from-images", "Images to PDF", "PDF", "Turn JPG, PNG or WebP images into a PDF.",
         Spec(P("images_to_pdf"), IMG, "Create PDF", [
             Opt("page_size", "Page size", "choice", "Fit image", choices=["Fit image", "A4", "Letter", "Legal", "A3", "A5"]),
             Opt("orientation", "Orientation", "choice", "Auto", choices=["Auto", "Portrait", "Landscape"], show_if=("page_size", ["A4", "Letter", "Legal", "A3", "A5"])),
             Opt("margin", "Margin", "int", 0, min=0, max=200, suffix=" pt"),
             Opt("combine", "Combine into one PDF", "bool", True),
             Opt("name", "Output name", "text", "images", show_if=("combine", [True])),
         ], reorderable=True), keywords="jpg to pdf png convert"),
    Tool("pdf-to-images", "PDF to images", "PDF", "Export pages as PNG or JPG.",
         Spec(P("pdf_to_images"), PDF, "Export images", [
             Opt("dpi", "Resolution", "choice", 150, choices=[("72 dpi (screen)", 72), ("150 dpi", 150), ("200 dpi", 200), ("300 dpi (print)", 300)]),
             Opt("fmt", "Format", "choice", "png", choices=[("PNG", "png"), ("JPG", "jpg")]),
             Opt("quality", "JPG quality", "slider", 90, min=1, max=100, show_if=("fmt", ["jpg"])), PAGES_OPT,
         ]), keywords="pdf to jpg png convert render"),
    Tool("pdf-office", "Office to PDF", "PDF", "Word, Excel and PowerPoint to PDF (needs LibreOffice).",
         Spec(P("office_to_pdf"), OFFICE, "Convert to PDF"), keywords="word docx excel xlsx powerpoint pptx convert"),
    Tool("pdf-watermark", "Watermark", "PDF", "Stamp text across your pages.",
         Spec(P("watermark"), PDF, "Add watermark", [
             Opt("text", "Text", "text", "CONFIDENTIAL"),
             Opt("size", "Font size", "int", 60, min=6, max=300, suffix=" pt"),
             Opt("opacity", "Opacity", "float", 0.15, min=0.02, max=1.0, step=0.05),
             Opt("angle", "Angle", "int", 45, min=-180, max=180, suffix="°"),
             Opt("color", "Color", "color", "#d32f2f"), PAGES_OPT,
         ]), keywords="stamp"),
    Tool("pdf-numbers", "Page numbers", "PDF", "Add page numbers in the position you choose.",
         Spec(P("page_numbers"), PDF, "Add numbers", [
             Opt("position", "Position", "choice", "Bottom center", choices=["Bottom center", "Bottom right", "Bottom left", "Top center", "Top right", "Top left"]),
             Opt("template", "Format", "choice", "{n}", choices=[("1", "{n}"), ("1 of 9", "{n} of {total}"), ("Page 1", "Page {n}"), ("Page 1 of 9", "Page {n} of {total}"), ("- 1 -", "- {n} -")]),
             Opt("start", "Start at", "int", 1, min=0, max=100000),
             Opt("size", "Font size", "int", 10, min=6, max=48, suffix=" pt"),
             Opt("skip_first", "Skip the first page (cover)", "bool", False),
         ]), keywords="paginate numbering"),
    Tool("pdf-protect", "Protect PDF", "PDF", "Encrypt with a password (AES-256).",
         Spec(P("protect"), PDF, "Protect", [
             Opt("password", "Password", "password", ""),
             Opt("owner_password", "Owner password", "password", "", placeholder="Optional, for changing permissions"),
             Opt("allow_print", "Allow printing", "bool", True),
             Opt("allow_copy", "Allow copying text", "bool", True),
             Opt("allow_edit", "Allow editing", "bool", False),
         ]), keywords="encrypt password lock secure"),
    Tool("pdf-unlock", "Unlock PDF", "PDF", "Remove the password from a PDF you can open.",
         Spec(P("unlock"), PDF, "Unlock", [Opt("password", "Password", "password", "")]), keywords="decrypt remove password"),
    Tool("pdf-text", "PDF to text", "PDF", "Extract the text layer to a .txt file.",
         Spec(P("to_text"), PDF, "Extract text", [Opt("layout", "Sort text in reading order", "bool", True)]), keywords="extract txt"),
    Tool("pdf-meta", "PDF metadata", "PDF", "Clear or edit title, author and keywords.",
         Spec(P("metadata"), PDF, "Save metadata", [
             Opt("mode", "Action", "choice", "Remove all", choices=["Remove all", "Set fields"]),
             Opt("title", "Title", "text", "", show_if=("mode", ["Set fields"])),
             Opt("author", "Author", "text", "", show_if=("mode", ["Set fields"])),
             Opt("subject", "Subject", "text", "", show_if=("mode", ["Set fields"])),
             Opt("keywords", "Keywords", "text", "", show_if=("mode", ["Set fields"])),
         ]), keywords="properties author title privacy"),
    Tool("pdf-repair", "Repair PDF", "PDF", "Rebuild a damaged PDF's structure.",
         Spec(P("repair"), PDF, "Repair"), keywords="fix broken corrupt"),

    Tool("img-compress", "Compress images", "Images", "Smaller JPG, PNG and WebP files.",
         Spec(I("compress"), IMG, "Compress", [
             Opt("quality", "Quality", "slider", 75, min=1, max=100, help="JPG and WebP only. PNG is optimized losslessly."),
             Opt("format", "Output format", "choice", "Keep original", choices=["Keep original", ("JPG", "jpg"), ("WebP", "webp")]),
         ]), keywords="optimize reduce size shrink"),
    Tool("img-convert", "Convert images", "Images", "PNG, JPG, WebP, BMP, TIFF, GIF and ICO.",
         Spec(I("convert"), IMG, "Convert", [
             Opt("format", "Convert to", "choice", "jpg", choices=[("JPG", "jpg"), ("PNG", "png"), ("WebP", "webp"), ("BMP", "bmp"), ("TIFF", "tiff"), ("GIF", "gif"), ("ICO (favicon)", "ico")]),
             Opt("quality", "Quality", "slider", 90, min=1, max=100, show_if=("format", ["jpg", "webp"])),
         ]), keywords="png to jpg webp format"),
    Tool("img-resize", "Resize images", "Images", "By percentage or exact pixels.",
         Spec(I("resize"), IMG, "Resize", [
             Opt("mode", "Mode", "choice", "By percentage", choices=["By percentage", "By pixels"]),
             Opt("percent", "Scale", "int", 50, min=1, max=1000, suffix=" %", show_if=("mode", ["By percentage"])),
             Opt("width", "Width", "int", 1920, min=0, max=30000, suffix=" px", help="0 = auto", show_if=("mode", ["By pixels"])),
             Opt("height", "Height", "int", 0, min=0, max=30000, suffix=" px", show_if=("mode", ["By pixels"])),
             Opt("keep_aspect", "Keep aspect ratio", "bool", True, show_if=("mode", ["By pixels"])),
             Opt("allow_upscale", "Allow enlarging", "bool", False, show_if=("mode", ["By pixels"])),
         ]), keywords="scale dimensions smaller"),
    Tool("img-crop", "Crop images", "Images", "Center-crop to a ratio or exact box.",
         Spec(I("crop"), IMG, "Crop", [
             Opt("mode", "Mode", "choice", "Aspect ratio", choices=["Aspect ratio", "Exact pixels"]),
             Opt("ratio", "Ratio", "choice", "1:1", choices=["1:1", "4:3", "3:2", "16:9", "9:16", "4:5", "3:4", "2:3", "21:9"], show_if=("mode", ["Aspect ratio"])),
             Opt("x", "Left", "int", 0, min=0, max=30000, suffix=" px", show_if=("mode", ["Exact pixels"])),
             Opt("y", "Top", "int", 0, min=0, max=30000, suffix=" px", show_if=("mode", ["Exact pixels"])),
             Opt("width", "Width", "int", 1000, min=1, max=30000, suffix=" px", show_if=("mode", ["Exact pixels"])),
             Opt("height", "Height", "int", 1000, min=1, max=30000, suffix=" px", show_if=("mode", ["Exact pixels"])),
         ]), keywords="trim square"),
    Tool("img-rotate", "Rotate & flip", "Images", "Rotate by 90° steps or mirror.",
         Spec(I("rotate"), IMG, "Apply", [
             Opt("rotate", "Rotate", "choice", "90° clockwise", choices=["None", "90° clockwise", "180°", "90° counter-clockwise"]),
             Opt("flip_h", "Flip horizontally", "bool", False),
             Opt("flip_v", "Flip vertically", "bool", False),
         ]), keywords="mirror turn"),
    Tool("img-social", "Social media sizes", "Images", "Crop and resize to platform presets.",
         Spec(I("social"), IMG, "Export", [
             Opt("preset", "Preset", "choice", "Instagram post (1080×1080)", choices=["Instagram post (1080×1080)", "Instagram portrait (1080×1350)", "Instagram / TikTok story (1080×1920)", "X post (1600×900)", "X header (1500×500)", "LinkedIn post (1200×627)", "LinkedIn banner (1584×396)", "YouTube thumbnail (1280×720)", "YouTube banner (2560×1440)", "Open Graph image (1200×630)", "Profile picture (400×400)"]),
             Opt("format", "Format", "choice", "jpg", choices=[("JPG", "jpg"), ("PNG", "png"), ("WebP", "webp")]),
             QUALITY,
         ]), keywords="instagram twitter x linkedin youtube tiktok og banner thumbnail"),
    Tool("img-batch", "Batch processor", "Images", "Resize, convert and compress many images at once.",
         Spec(I("batch"), IMG, "Process all", [
             Opt("format", "Format", "choice", "webp", choices=[("WebP", "webp"), ("JPG", "jpg"), ("PNG", "png"), ("Keep original", "keep")]),
             Opt("quality", "Quality", "slider", 80, min=1, max=100),
             Opt("max_width", "Max width", "int", 1920, min=0, max=30000, suffix=" px", help="0 = no limit"),
             Opt("max_height", "Max height", "int", 1920, min=0, max=30000, suffix=" px"),
         ]), keywords="bulk many folder"),
    Tool("img-strip", "Remove metadata", "Images", "Strip EXIF, GPS and camera data without re-encoding.",
         Spec(I("strip"), IMG, "Remove metadata", [Opt("keep_orientation", "Keep orientation so photos stay upright", "bool", True)]), keywords="exif gps privacy location clean"),
    Tool("img-exif", "EXIF viewer", "Images", "See camera, lens, date and GPS data.", page="workbench.tools.image_tools:ExifPage", keywords="metadata gps camera inspect"),

    Tool("med-trim", "Trim", "Media", "Cut a video or audio clip to a time range.",
         Spec(M("trim"), MEDIA, "Trim", [
             Opt("start", "Start", "text", "0", placeholder="seconds, mm:ss or hh:mm:ss"),
             Opt("end", "End", "text", "", placeholder="blank = end of file"),
             Opt("precise", "Frame-accurate (re-encodes, slower)", "bool", False),
         ]), keywords="cut clip video audio"),
    Tool("med-compress", "Compress video", "Media", "H.264 MP4 at a smaller size.",
         Spec(M("compress"), VIDEO, "Compress", [
             Opt("quality", "Quality", "choice", "Balanced", choices=["High quality", "Balanced", "Small file"]),
             Opt("max_height", "Max resolution", "choice", "Original", choices=["Original", "1080p", "720p", "480p", "360p"]),
             Opt("audio_kbps", "Audio bitrate", "choice", 128, choices=[("96 kbps", 96), ("128 kbps", 128), ("192 kbps", 192)]),
         ]), keywords="reduce size mp4 shrink discord"),
    Tool("med-convert", "Convert media", "Media", "MP4, WebM, MOV, MKV, MP3, M4A, WAV, FLAC.",
         Spec(M("convert"), MEDIA, "Convert", [
             Opt("fmt", "Convert to", "choice", "mp4", choices=[("MP4 (H.264)", "mp4"), ("WebM (VP9)", "webm"), ("MOV", "mov"), ("MKV", "mkv"), ("MP3", "mp3"), ("M4A (AAC)", "m4a"), ("WAV", "wav"), ("FLAC", "flac"), ("OGG (Opus)", "ogg")]),
         ]), keywords="format video audio"),
    Tool("med-audio", "Extract audio", "Media", "Pull the soundtrack out of a video.",
         Spec(M("extract_audio"), VIDEO, "Extract", [Opt("fmt", "Format", "choice", "mp3", choices=[("MP3", "mp3"), ("M4A", "m4a"), ("WAV", "wav"), ("FLAC", "flac")])]), keywords="mp3 soundtrack"),
    Tool("med-gif", "Video to GIF", "Media", "Make a looping GIF with an optimized palette.",
         Spec(M("to_gif"), VIDEO, "Make GIF", [
             Opt("start", "Start", "text", "0", placeholder="seconds or mm:ss"),
             Opt("duration", "Length", "text", "5", placeholder="seconds"),
             Opt("fps", "Frame rate", "int", 12, min=1, max=50, suffix=" fps"),
             Opt("width", "Width", "int", 480, min=32, max=1920, suffix=" px"),
         ]), keywords="animation"),
    Tool("med-frames", "Extract frames", "Media", "Save stills from a video.",
         Spec(M("frames"), VIDEO, "Extract", [
             Opt("mode", "Mode", "choice", "Every N seconds", choices=["Every N seconds", "Total count"]),
             Opt("value", "Value", "float", 1.0, min=0.04, max=100000, step=0.5),
             Opt("fmt", "Format", "choice", "jpg", choices=[("JPG", "jpg"), ("PNG", "png")]),
         ]), keywords="thumbnail screenshot still"),
    Tool("med-volume", "Volume", "Media", "Boost, lower or normalize loudness.",
         Spec(M("volume"), MEDIA, "Apply", [
             Opt("normalize", "Normalize loudness (EBU R128)", "bool", False),
             Opt("gain_db", "Gain", "float", 3.0, min=-40, max=40, step=1, suffix=" dB", show_if=("normalize", [False])),
         ]), keywords="louder quieter audio gain"),
    Tool("med-fade", "Fade in / out", "Media", "Fade the audio at the start and end.",
         Spec(M("fade"), MEDIA, "Apply", [
             Opt("fade_in", "Fade in", "float", 2.0, min=0, max=60, step=0.5, suffix=" s"),
             Opt("fade_out", "Fade out", "float", 2.0, min=0, max=60, step=0.5, suffix=" s"),
         ]), keywords="audio"),
    Tool("med-mute", "Mute video", "Media", "Remove the audio track, keep the video.",
         Spec(M("mute"), VIDEO, "Mute"), keywords="silent remove audio"),

    Tool("qr", "QR code generator", "QR", "Links, text, Wi-Fi, contacts, email. PNG or SVG.", page="workbench.tools.qr_tool:QrPage", keywords="barcode wifi vcard"),

    Tool("sec-password", "Password generator", "Security", "Passwords, passphrases and secret keys.", page="workbench.tools.security_tools:PasswordPage", keywords="passphrase random key token secret"),
    Tool("sec-hash", "Hash generator", "Security", "MD5, SHA-1/256/512 and BLAKE3 for text or files.", page="workbench.tools.security_tools:HashPage", keywords="checksum sha256 md5 verify"),
    Tool("sec-redact", "Text redactor", "Security", "Black out emails, phones, card numbers and more.", page="workbench.tools.security_tools:RedactPage", keywords="privacy pii anonymize"),

    Tool("color", "Color & contrast", "Color", "Convert HEX, RGB, HSL, OKLCH and check WCAG contrast.", page="workbench.tools.color_tool:ColorPage", keywords="picker hex rgb hsl oklch wcag accessibility palette"),
]

BY_ID = {t.id: t for t in TOOLS}


def search(query):
    q = query.strip().lower()
    if not q:
        return list(TOOLS)
    words = q.split()
    scored = []
    for t in TOOLS:
        name = t.name.lower()
        hay = " ".join([name, t.category.lower(), t.blurb.lower(), t.keywords.lower()])
        if all(w in hay for w in words):
            score = 0 if name.startswith(q) else 1 if q in name else 2
            scored.append((score, TOOLS.index(t), t))
    return [t for _, _, t in sorted(scored, key=lambda x: (x[0], x[1]))]
