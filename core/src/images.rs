use image::codecs::jpeg::JpegEncoder;
use image::codecs::png::{CompressionType, FilterType as PngFilter, PngEncoder};
use image::imageops::FilterType;
use image::{DynamicImage, ImageDecoder, ImageFormat, ImageReader, Rgb, RgbImage};
use std::fs;
use std::io::Cursor;
use std::path::{Path, PathBuf};

#[derive(Clone, Debug, Default)]
pub struct Opts {
    pub format: Option<String>,
    pub quality: u8,
    pub width: Option<u32>,
    pub height: Option<u32>,
    pub scale: Option<f32>,
    pub keep_aspect: bool,
    pub allow_upscale: bool,
    pub rotate: u32,
    pub flip_h: bool,
    pub flip_v: bool,
    pub crop: Option<(u32, u32, u32, u32)>,
    pub crop_ratio: Option<(u32, u32)>,
    pub png_optimize: bool,
    pub suffix: String,
}

pub struct Outcome {
    pub output: PathBuf,
    pub in_size: u64,
    pub out_size: u64,
    pub width: u32,
    pub height: u32,
}

pub fn ext_for(fmt: &str) -> &'static str {
    match fmt {
        "jpg" | "jpeg" => "jpg",
        "png" => "png",
        "webp" => "webp",
        "bmp" => "bmp",
        "tif" | "tiff" => "tiff",
        "gif" => "gif",
        "ico" => "ico",
        _ => "png",
    }
}

pub fn unique_path(dir: &Path, stem: &str, ext: &str) -> PathBuf {
    let mut p = dir.join(format!("{stem}.{ext}"));
    let mut n = 1;
    while p.exists() {
        p = dir.join(format!("{stem} ({n}).{ext}"));
        n += 1;
    }
    p
}

pub fn load_oriented(path: &Path) -> Result<(DynamicImage, Option<ImageFormat>), String> {
    let mut reader = ImageReader::open(path).map_err(|e| e.to_string())?;
    reader.no_limits();
    let reader = reader.with_guessed_format().map_err(|e| e.to_string())?;
    let fmt = reader.format();
    let mut decoder = reader.into_decoder().map_err(|e| e.to_string())?;
    let orientation = decoder.orientation().ok();
    let mut img = DynamicImage::from_decoder(decoder).map_err(|e| e.to_string())?;
    if let Some(o) = orientation {
        img.apply_orientation(o);
    }
    Ok((img, fmt))
}

fn source_ext(fmt: Option<ImageFormat>) -> &'static str {
    match fmt {
        Some(ImageFormat::Jpeg) => "jpg",
        Some(ImageFormat::WebP) => "webp",
        Some(ImageFormat::Bmp) => "bmp",
        Some(ImageFormat::Tiff) => "tiff",
        Some(ImageFormat::Gif) => "gif",
        Some(ImageFormat::Ico) => "ico",
        _ => "png",
    }
}

fn flatten(img: &DynamicImage) -> RgbImage {
    if !img.color().has_alpha() {
        return img.to_rgb8();
    }
    let rgba = img.to_rgba8();
    let mut out = RgbImage::new(rgba.width(), rgba.height());
    for (x, y, p) in rgba.enumerate_pixels() {
        let a = p[3] as u32;
        let mix = |c: u8| ((c as u32 * a + 255 * (255 - a)) / 255) as u8;
        out.put_pixel(x, y, Rgb([mix(p[0]), mix(p[1]), mix(p[2])]));
    }
    out
}

fn center_crop_ratio(img: &DynamicImage, rw: u32, rh: u32) -> DynamicImage {
    let (w, h) = (img.width() as u64, img.height() as u64);
    let (rw, rh) = (rw.max(1) as u64, rh.max(1) as u64);
    let (cw, ch) = if w * rh > h * rw { (h * rw / rh, h) } else { (w, w * rh / rw) };
    let x = (w - cw) / 2;
    let y = (h - ch) / 2;
    img.crop_imm(x as u32, y as u32, cw.max(1) as u32, ch.max(1) as u32)
}

fn target_size(w: u32, h: u32, o: &Opts) -> Option<(u32, u32)> {
    if let Some(s) = o.scale {
        if (s - 1.0).abs() < f32::EPSILON || s <= 0.0 {
            return None;
        }
        return Some((((w as f32) * s).round().max(1.0) as u32, ((h as f32) * s).round().max(1.0) as u32));
    }
    let (tw, th) = match (o.width, o.height) {
        (None, None) => return None,
        (Some(tw), None) => (tw, ((h as u64 * tw as u64) / w.max(1) as u64) as u32),
        (None, Some(th)) => (((w as u64 * th as u64) / h.max(1) as u64) as u32, th),
        (Some(tw), Some(th)) => {
            if o.keep_aspect {
                let r = (tw as f64 / w as f64).min(th as f64 / h as f64);
                ((w as f64 * r).round() as u32, (h as f64 * r).round() as u32)
            } else {
                (tw, th)
            }
        }
    };
    let (tw, th) = (tw.max(1), th.max(1));
    if !o.allow_upscale && (tw > w || th > h) {
        return None;
    }
    Some((tw, th))
}

pub fn encode(img: &DynamicImage, ext: &str, quality: u8, png_optimize: bool) -> Result<Vec<u8>, String> {
    let q = quality.clamp(1, 100);
    let mut buf = Vec::new();
    match ext {
        "jpg" => {
            let rgb = flatten(img);
            let mut enc = JpegEncoder::new_with_quality(&mut buf, q);
            enc.encode_image(&rgb).map_err(|e| e.to_string())?;
        }
        "png" => {
            let enc = PngEncoder::new_with_quality(&mut buf, CompressionType::Best, PngFilter::Adaptive);
            img.write_with_encoder(enc).map_err(|e| e.to_string())?;
            if png_optimize {
                let mut opts = oxipng::Options::from_preset(2);
                opts.strip = oxipng::StripChunks::Safe;
                if let Ok(optimized) = oxipng::optimize_from_memory(&buf, &opts) {
                    if optimized.len() < buf.len() {
                        buf = optimized;
                    }
                }
            }
        }
        "webp" => {
            let rgba = img.to_rgba8();
            let enc = webp::Encoder::from_rgba(rgba.as_raw(), rgba.width(), rgba.height());
            let mem = if q >= 100 { enc.encode_lossless() } else { enc.encode(q as f32) };
            buf.extend_from_slice(&mem);
        }
        "ico" => {
            let fitted = if img.width() > 256 || img.height() > 256 {
                img.resize(256, 256, FilterType::Lanczos3)
            } else {
                img.clone()
            };
            fitted.to_rgba8().write_to(&mut Cursor::new(&mut buf), ImageFormat::Ico).map_err(|e| e.to_string())?;
        }
        "gif" => {
            img.to_rgba8().write_to(&mut Cursor::new(&mut buf), ImageFormat::Gif).map_err(|e| e.to_string())?;
        }
        "bmp" => {
            DynamicImage::ImageRgb8(flatten(img)).write_to(&mut Cursor::new(&mut buf), ImageFormat::Bmp).map_err(|e| e.to_string())?;
        }
        "tiff" => {
            img.write_to(&mut Cursor::new(&mut buf), ImageFormat::Tiff).map_err(|e| e.to_string())?;
        }
        other => return Err(format!("unsupported output format: {other}")),
    }
    Ok(buf)
}

pub fn process(path: &Path, out_dir: &Path, o: &Opts) -> Result<Outcome, String> {
    let in_size = fs::metadata(path).map_err(|e| e.to_string())?.len();
    let (mut img, src_fmt) = load_oriented(path)?;

    if let Some((x, y, w, h)) = o.crop {
        let x = x.min(img.width().saturating_sub(1));
        let y = y.min(img.height().saturating_sub(1));
        let w = w.min(img.width() - x).max(1);
        let h = h.min(img.height() - y).max(1);
        img = img.crop_imm(x, y, w, h);
    } else if let Some((rw, rh)) = o.crop_ratio {
        img = center_crop_ratio(&img, rw, rh);
    }

    img = match o.rotate % 360 {
        90 => img.rotate90(),
        180 => img.rotate180(),
        270 => img.rotate270(),
        _ => img,
    };
    if o.flip_h {
        img = img.fliph();
    }
    if o.flip_v {
        img = img.flipv();
    }

    if let Some((tw, th)) = target_size(img.width(), img.height(), o) {
        img = img.resize_exact(tw, th, FilterType::Lanczos3);
    }

    let ext = match &o.format {
        Some(f) if !f.is_empty() && f != "same" => ext_for(&f.to_lowercase()),
        _ => source_ext(src_fmt),
    };
    let bytes = encode(&img, ext, o.quality, o.png_optimize)?;

    fs::create_dir_all(out_dir).map_err(|e| e.to_string())?;
    let stem = path.file_stem().and_then(|s| s.to_str()).unwrap_or("image");
    let out = unique_path(out_dir, &format!("{stem}{}", o.suffix), ext);
    fs::write(&out, &bytes).map_err(|e| e.to_string())?;

    Ok(Outcome { output: out, in_size, out_size: bytes.len() as u64, width: img.width(), height: img.height() })
}
