use crate::images;
use std::fs;
use std::io::Cursor;
use std::path::{Path, PathBuf};

fn jpeg_orientation(data: &[u8]) -> Option<u16> {
    let exif = exif::Reader::new().read_from_container(&mut Cursor::new(data)).ok()?;
    let f = exif.get_field(exif::Tag::Orientation, exif::In::PRIMARY)?;
    f.value.get_uint(0).map(|v| v as u16)
}

fn orientation_app1(o: u16) -> Vec<u8> {
    let mut seg = vec![0xFF, 0xE1, 0x00, 0x22];
    seg.extend_from_slice(b"Exif\0\0");
    seg.extend_from_slice(&[b'M', b'M', 0x00, 0x2A, 0x00, 0x00, 0x00, 0x08]);
    seg.extend_from_slice(&[0x00, 0x01]);
    seg.extend_from_slice(&[0x01, 0x12, 0x00, 0x03, 0x00, 0x00, 0x00, 0x01]);
    seg.extend_from_slice(&o.to_be_bytes());
    seg.extend_from_slice(&[0x00, 0x00]);
    seg.extend_from_slice(&[0x00, 0x00, 0x00, 0x00]);
    seg
}

pub fn strip_jpeg(data: &[u8], keep_orientation: bool) -> Result<Vec<u8>, String> {
    if data.len() < 4 || data[0] != 0xFF || data[1] != 0xD8 {
        return Err("not a JPEG file".into());
    }
    let mut pending = if keep_orientation {
        jpeg_orientation(data).filter(|&o| o > 1 && o <= 8).map(orientation_app1)
    } else {
        None
    };
    let mut out = Vec::with_capacity(data.len());
    out.extend_from_slice(&[0xFF, 0xD8]);
    let mut i = 2;
    while i < data.len() {
        if data[i] != 0xFF {
            return Err("corrupt JPEG marker stream".into());
        }
        let mut j = i;
        while j < data.len() && data[j] == 0xFF {
            j += 1;
        }
        if j >= data.len() {
            break;
        }
        let marker = data[j];
        if marker != 0xE0 {
            if let Some(seg) = pending.take() {
                out.extend_from_slice(&seg);
            }
        }
        if marker == 0xD9 {
            out.extend_from_slice(&[0xFF, 0xD9]);
            break;
        }
        if (0xD0..=0xD7).contains(&marker) || marker == 0x01 {
            out.extend_from_slice(&[0xFF, marker]);
            i = j + 1;
            continue;
        }
        if marker == 0xDA {
            out.extend_from_slice(&[0xFF]);
            out.extend_from_slice(&data[j..]);
            return Ok(out);
        }
        if j + 2 >= data.len() {
            return Err("truncated JPEG segment".into());
        }
        let len = u16::from_be_bytes([data[j + 1], data[j + 2]]) as usize;
        let end = j + 1 + len;
        if len < 2 || end > data.len() {
            return Err("truncated JPEG segment".into());
        }
        let keep = !matches!(marker, 0xE1 | 0xE3..=0xED | 0xEF | 0xFE);
        if keep {
            out.extend_from_slice(&[0xFF]);
            out.extend_from_slice(&data[j..end]);
        }
        i = end;
    }
    Ok(out)
}

pub fn strip_png(data: &[u8]) -> Result<Vec<u8>, String> {
    const SIG: [u8; 8] = [0x89, b'P', b'N', b'G', 0x0D, 0x0A, 0x1A, 0x0A];
    if data.len() < 8 || data[..8] != SIG {
        return Err("not a PNG file".into());
    }
    let mut out = Vec::with_capacity(data.len());
    out.extend_from_slice(&SIG);
    let mut i = 8;
    while i + 12 <= data.len() {
        let len = u32::from_be_bytes([data[i], data[i + 1], data[i + 2], data[i + 3]]) as usize;
        let end = i + 12 + len;
        if end > data.len() {
            return Err("truncated PNG chunk".into());
        }
        let kind = &data[i + 4..i + 8];
        let drop = matches!(kind, b"eXIf" | b"tEXt" | b"zTXt" | b"iTXt" | b"tIME");
        if !drop {
            out.extend_from_slice(&data[i..end]);
        }
        i = end;
        if kind == b"IEND" {
            break;
        }
    }
    Ok(out)
}

pub fn strip_webp(data: &[u8]) -> Result<Vec<u8>, String> {
    if data.len() < 12 || &data[..4] != b"RIFF" || &data[8..12] != b"WEBP" {
        return Err("not a WebP file".into());
    }
    let mut out = Vec::with_capacity(data.len());
    out.extend_from_slice(b"RIFF\0\0\0\0WEBP");
    let mut i = 12;
    while i + 8 <= data.len() {
        let size = u32::from_le_bytes([data[i + 4], data[i + 5], data[i + 6], data[i + 7]]) as usize;
        let padded = size + (size & 1);
        let end = (i + 8 + padded).min(data.len());
        let kind = &data[i..i + 4];
        if kind != b"EXIF" && kind != b"XMP " {
            let start = out.len();
            out.extend_from_slice(&data[i..end]);
            if kind == b"VP8X" && out.len() > start + 8 {
                out[start + 8] &= !0x0C;
            }
        }
        i = end;
    }
    let riff = (out.len() - 8) as u32;
    out[4..8].copy_from_slice(&riff.to_le_bytes());
    Ok(out)
}

pub fn strip(path: &Path, out_dir: &Path, suffix: &str, keep_orientation: bool) -> Result<(PathBuf, u64, u64), String> {
    let data = fs::read(path).map_err(|e| e.to_string())?;
    let ext = path.extension().and_then(|e| e.to_str()).unwrap_or("").to_lowercase();
    let (bytes, out_ext) = match ext.as_str() {
        "jpg" | "jpeg" | "jfif" => (strip_jpeg(&data, keep_orientation)?, "jpg"),
        "png" => (strip_png(&data)?, "png"),
        "webp" => (strip_webp(&data)?, "webp"),
        _ => {
            let (img, _) = images::load_oriented(path)?;
            let e = images::ext_for(&ext);
            (images::encode(&img, e, 95, false)?, e)
        }
    };
    fs::create_dir_all(out_dir).map_err(|e| e.to_string())?;
    let stem = path.file_stem().and_then(|s| s.to_str()).unwrap_or("image");
    let out = images::unique_path(out_dir, &format!("{stem}{suffix}"), out_ext);
    fs::write(&out, &bytes).map_err(|e| e.to_string())?;
    Ok((out, data.len() as u64, bytes.len() as u64))
}

pub fn read_exif(path: &Path) -> Result<Vec<(String, String, String)>, String> {
    let file = fs::File::open(path).map_err(|e| e.to_string())?;
    let mut reader = std::io::BufReader::new(file);
    let exif = match exif::Reader::new().read_from_container(&mut reader) {
        Ok(e) => e,
        Err(exif::Error::NotFound(_)) => return Ok(vec![]),
        Err(e) => return Err(e.to_string()),
    };
    let mut rows = Vec::new();
    for f in exif.fields() {
        if f.ifd_num == exif::In::THUMBNAIL {
            continue;
        }
        let group = format!("{:?}", f.tag.context());
        let value = f.display_value().with_unit(&exif).to_string();
        let value = if value.len() > 300 { format!("{}…", &value.chars().take(300).collect::<String>()) } else { value };
        rows.push((group, f.tag.to_string(), value));
    }
    Ok(rows)
}

pub fn gps(path: &Path) -> Option<(f64, f64)> {
    let file = fs::File::open(path).ok()?;
    let exif = exif::Reader::new().read_from_container(&mut std::io::BufReader::new(file)).ok()?;
    let coord = |tag, reftag| -> Option<f64> {
        let f = exif.get_field(tag, exif::In::PRIMARY)?;
        let v = match &f.value {
            exif::Value::Rational(r) if r.len() >= 3 => r[0].to_f64() + r[1].to_f64() / 60.0 + r[2].to_f64() / 3600.0,
            _ => return None,
        };
        let r = exif.get_field(reftag, exif::In::PRIMARY).map(|f| f.display_value().to_string()).unwrap_or_default();
        Some(if r.contains('S') || r.contains('W') { -v } else { v })
    };
    Some((coord(exif::Tag::GPSLatitude, exif::Tag::GPSLatitudeRef)?, coord(exif::Tag::GPSLongitude, exif::Tag::GPSLongitudeRef)?))
}
