mod hashing;
mod images;
mod metadata;
mod qr;
mod secrets;

use pyo3::exceptions::PyValueError;
use pyo3::prelude::*;
use pyo3::types::PyBytes;
use rayon::prelude::*;
use std::collections::BTreeMap;
use std::path::{Path, PathBuf};
use std::sync::atomic::{AtomicBool, AtomicUsize, Ordering};

type Row = (String, Option<String>, Option<String>, u64, u64, u32, u32);

struct Tracker<'a> {
    done: AtomicUsize,
    cancelled: AtomicBool,
    total: usize,
    cb: Option<&'a Py<PyAny>>,
}

impl<'a> Tracker<'a> {
    fn new(total: usize, cb: Option<&'a Py<PyAny>>) -> Self {
        Tracker { done: AtomicUsize::new(0), cancelled: AtomicBool::new(false), total, cb }
    }
    fn cancelled(&self) -> bool {
        self.cancelled.load(Ordering::Relaxed)
    }
    fn tick(&self) {
        let d = self.done.fetch_add(1, Ordering::Relaxed) + 1;
        if let Some(cb) = self.cb {
            let keep = Python::attach(|py| {
                cb.call1(py, (d, self.total)).ok().and_then(|r| r.extract::<bool>(py).ok()).unwrap_or(true)
            });
            if !keep {
                self.cancelled.store(true, Ordering::Relaxed);
            }
        }
    }
}

fn run_batch<F>(py: Python<'_>, paths: Vec<String>, progress: Option<Py<PyAny>>, f: F) -> Vec<Row>
where
    F: Fn(&Path) -> Result<(PathBuf, u64, u64, u32, u32), String> + Sync + Send,
{
    let tracker = Tracker::new(paths.len(), progress.as_ref());
    py.detach(|| {
        paths
            .par_iter()
            .map(|p| {
                if tracker.cancelled() {
                    return (p.clone(), None, Some("cancelled".to_string()), 0, 0, 0, 0);
                }
                let r = match f(Path::new(p)) {
                    Ok((out, a, b, w, h)) => (p.clone(), Some(out.to_string_lossy().into_owned()), None, a, b, w, h),
                    Err(e) => (p.clone(), None, Some(e), 0, 0, 0, 0),
                };
                tracker.tick();
                r
            })
            .collect()
    })
}

#[pyfunction]
#[pyo3(signature = (paths, out_dir, format=None, quality=85, width=None, height=None, scale=None, keep_aspect=true, allow_upscale=false, rotate=0, flip_h=false, flip_v=false, crop=None, crop_ratio=None, png_optimize=true, suffix=String::new(), progress=None))]
#[allow(clippy::too_many_arguments)]
fn process_images(
    py: Python<'_>,
    paths: Vec<String>,
    out_dir: String,
    format: Option<String>,
    quality: u8,
    width: Option<u32>,
    height: Option<u32>,
    scale: Option<f32>,
    keep_aspect: bool,
    allow_upscale: bool,
    rotate: u32,
    flip_h: bool,
    flip_v: bool,
    crop: Option<(u32, u32, u32, u32)>,
    crop_ratio: Option<(u32, u32)>,
    png_optimize: bool,
    suffix: String,
    progress: Option<Py<PyAny>>,
) -> Vec<Row> {
    let o = images::Opts { format, quality, width, height, scale, keep_aspect, allow_upscale, rotate, flip_h, flip_v, crop, crop_ratio, png_optimize, suffix };
    let dir = PathBuf::from(out_dir);
    run_batch(py, paths, progress, |p| images::process(p, &dir, &o).map(|r| (r.output, r.in_size, r.out_size, r.width, r.height)))
}

#[pyfunction]
#[pyo3(signature = (paths, out_dir, suffix=String::from("_clean"), keep_orientation=true, progress=None))]
fn strip_metadata(py: Python<'_>, paths: Vec<String>, out_dir: String, suffix: String, keep_orientation: bool, progress: Option<Py<PyAny>>) -> Vec<Row> {
    let dir = PathBuf::from(out_dir);
    run_batch(py, paths, progress, |p| metadata::strip(p, &dir, &suffix, keep_orientation).map(|(o, a, b)| (o, a, b, 0, 0)))
}

#[pyfunction]
fn read_exif(py: Python<'_>, path: String) -> PyResult<Vec<(String, String, String)>> {
    py.detach(|| metadata::read_exif(Path::new(&path))).map_err(PyValueError::new_err)
}

#[pyfunction]
fn read_gps(path: String) -> Option<(f64, f64)> {
    metadata::gps(Path::new(&path))
}

#[pyfunction]
fn image_info(path: String) -> PyResult<(u32, u32)> {
    image::image_dimensions(&path).map_err(|e| PyValueError::new_err(e.to_string()))
}

#[pyfunction]
fn hash_algorithms() -> Vec<&'static str> {
    hashing::ALGOS.to_vec()
}

#[pyfunction]
fn hash_text(text: &str, algos: Vec<String>) -> PyResult<BTreeMap<String, String>> {
    hashing::hash_bytes(text.as_bytes(), &algos).map_err(PyValueError::new_err)
}

#[pyfunction]
#[pyo3(signature = (paths, algos, progress=None))]
fn hash_files(py: Python<'_>, paths: Vec<String>, algos: Vec<String>, progress: Option<Py<PyAny>>) -> Vec<(String, Option<BTreeMap<String, String>>, Option<String>)> {
    let tracker = Tracker::new(paths.len(), progress.as_ref());
    py.detach(|| {
        paths
            .par_iter()
            .map(|p| {
                let r = match hashing::hash_file(Path::new(p), &algos) {
                    Ok(m) => (p.clone(), Some(m), None),
                    Err(e) => (p.clone(), None, Some(e)),
                };
                tracker.tick();
                r
            })
            .collect()
    })
}

#[pyfunction]
#[pyo3(signature = (length=20, lower=true, upper=true, digits=true, symbols=true, avoid_ambiguous=false))]
fn password(length: usize, lower: bool, upper: bool, digits: bool, symbols: bool, avoid_ambiguous: bool) -> PyResult<String> {
    secrets::password(length, lower, upper, digits, symbols, avoid_ambiguous).map_err(PyValueError::new_err)
}

#[pyfunction]
#[pyo3(signature = (words=5, separator=String::from("-"), capitalize=false, add_number=false))]
fn passphrase(words: usize, separator: String, capitalize: bool, add_number: bool) -> String {
    secrets::passphrase(words, &separator, capitalize, add_number)
}

#[pyfunction]
fn wordlist_size() -> usize {
    secrets::wordlist().len()
}

#[pyfunction]
fn random_string(length: usize, charset: &str) -> PyResult<String> {
    secrets::random_string(length, charset).map_err(PyValueError::new_err)
}

#[pyfunction]
fn random_bytes<'py>(py: Python<'py>, n: usize) -> Bound<'py, PyBytes> {
    PyBytes::new(py, &secrets::random_bytes(n))
}

#[pyfunction]
#[pyo3(signature = (data, ec=String::from("M"), scale=10, border=4, dark=String::from("#000000"), light=String::from("#ffffff")))]
fn qr_png<'py>(py: Python<'py>, data: &str, ec: String, scale: u32, border: u32, dark: String, light: String) -> PyResult<Bound<'py, PyBytes>> {
    let bytes = qr::png(data, &ec, scale, border, &dark, &light).map_err(PyValueError::new_err)?;
    Ok(PyBytes::new(py, &bytes))
}

#[pyfunction]
#[pyo3(signature = (data, ec=String::from("M"), border=4, dark=String::from("#000000"), light=String::from("#ffffff")))]
fn qr_svg(data: &str, ec: String, border: u32, dark: String, light: String) -> PyResult<String> {
    qr::svg(data, &ec, border, &dark, &light).map_err(PyValueError::new_err)
}

#[pyfunction]
#[pyo3(signature = (data, ec=String::from("M")))]
fn qr_matrix(data: &str, ec: String) -> PyResult<(usize, Vec<bool>)> {
    qr::matrix(data, &ec).map_err(PyValueError::new_err)
}

#[pyfunction]
fn threads() -> usize {
    rayon::current_num_threads()
}

#[pymodule]
fn wb_core(m: &Bound<'_, PyModule>) -> PyResult<()> {
    m.add("__version__", env!("CARGO_PKG_VERSION"))?;
    m.add_function(wrap_pyfunction!(process_images, m)?)?;
    m.add_function(wrap_pyfunction!(strip_metadata, m)?)?;
    m.add_function(wrap_pyfunction!(read_exif, m)?)?;
    m.add_function(wrap_pyfunction!(read_gps, m)?)?;
    m.add_function(wrap_pyfunction!(image_info, m)?)?;
    m.add_function(wrap_pyfunction!(hash_algorithms, m)?)?;
    m.add_function(wrap_pyfunction!(hash_text, m)?)?;
    m.add_function(wrap_pyfunction!(hash_files, m)?)?;
    m.add_function(wrap_pyfunction!(password, m)?)?;
    m.add_function(wrap_pyfunction!(passphrase, m)?)?;
    m.add_function(wrap_pyfunction!(wordlist_size, m)?)?;
    m.add_function(wrap_pyfunction!(random_string, m)?)?;
    m.add_function(wrap_pyfunction!(random_bytes, m)?)?;
    m.add_function(wrap_pyfunction!(qr_png, m)?)?;
    m.add_function(wrap_pyfunction!(qr_svg, m)?)?;
    m.add_function(wrap_pyfunction!(qr_matrix, m)?)?;
    m.add_function(wrap_pyfunction!(threads, m)?)?;
    Ok(())
}
