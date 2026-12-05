use image::{ImageFormat, Rgba, RgbaImage};
use qrcode::{Color, EcLevel, QrCode};
use std::io::Cursor;

fn level(ec: &str) -> EcLevel {
    match ec.to_uppercase().as_str() {
        "L" => EcLevel::L,
        "Q" => EcLevel::Q,
        "H" => EcLevel::H,
        _ => EcLevel::M,
    }
}

fn parse_hex(s: &str) -> Result<[u8; 4], String> {
    let h = s.trim().trim_start_matches('#');
    let p = |i: usize| u8::from_str_radix(&h[i..i + 2], 16).map_err(|_| format!("bad color: {s}"));
    match h.len() {
        6 => Ok([p(0)?, p(2)?, p(4)?, 255]),
        8 => Ok([p(0)?, p(2)?, p(4)?, p(6)?]),
        _ => Err(format!("bad color: {s}")),
    }
}

pub fn matrix(data: &str, ec: &str) -> Result<(usize, Vec<bool>), String> {
    let code = QrCode::with_error_correction_level(data.as_bytes(), level(ec)).map_err(|e| e.to_string())?;
    let w = code.width();
    Ok((w, code.to_colors().into_iter().map(|c| c == Color::Dark).collect()))
}

pub fn png(data: &str, ec: &str, scale: u32, border: u32, dark: &str, light: &str) -> Result<Vec<u8>, String> {
    let (w, cells) = matrix(data, ec)?;
    let (d, l) = (parse_hex(dark)?, parse_hex(light)?);
    let scale = scale.clamp(1, 64);
    let side = (w as u32 + 2 * border) * scale;
    let mut img = RgbaImage::from_pixel(side, side, Rgba(l));
    for y in 0..w {
        for x in 0..w {
            if cells[y * w + x] {
                let (px, py) = ((x as u32 + border) * scale, (y as u32 + border) * scale);
                for dy in 0..scale {
                    for dx in 0..scale {
                        img.put_pixel(px + dx, py + dy, Rgba(d));
                    }
                }
            }
        }
    }
    let mut buf = Vec::new();
    img.write_to(&mut Cursor::new(&mut buf), ImageFormat::Png).map_err(|e| e.to_string())?;
    Ok(buf)
}

pub fn svg(data: &str, ec: &str, border: u32, dark: &str, light: &str) -> Result<String, String> {
    let (w, cells) = matrix(data, ec)?;
    let side = w as u32 + 2 * border;
    let mut path = String::new();
    for y in 0..w {
        let mut x = 0;
        while x < w {
            if cells[y * w + x] {
                let start = x;
                while x < w && cells[y * w + x] {
                    x += 1;
                }
                path.push_str(&format!("M{} {}h{}v1h-{}z", start as u32 + border, y as u32 + border, x - start, x - start));
            } else {
                x += 1;
            }
        }
    }
    Ok(format!(
        "<svg xmlns=\"http://www.w3.org/2000/svg\" viewBox=\"0 0 {side} {side}\" shape-rendering=\"crispEdges\"><rect width=\"{side}\" height=\"{side}\" fill=\"{light}\"/><path d=\"{path}\" fill=\"{dark}\"/></svg>"
    ))
}
