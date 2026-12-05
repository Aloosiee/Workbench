use md5::Md5;
use sha1::Sha1;
use sha2::{Digest, Sha256, Sha384, Sha512};
use std::collections::BTreeMap;
use std::fs::File;
use std::io::Read;
use std::path::Path;

pub const ALGOS: [&str; 6] = ["md5", "sha1", "sha256", "sha384", "sha512", "blake3"];

enum H {
    Md5(Md5),
    Sha1(Sha1),
    Sha256(Sha256),
    Sha384(Sha384),
    Sha512(Sha512),
    Blake3(Box<blake3::Hasher>),
}

impl H {
    fn new(name: &str) -> Option<H> {
        Some(match name {
            "md5" => H::Md5(Md5::new()),
            "sha1" => H::Sha1(Sha1::new()),
            "sha256" => H::Sha256(Sha256::new()),
            "sha384" => H::Sha384(Sha384::new()),
            "sha512" => H::Sha512(Sha512::new()),
            "blake3" => H::Blake3(Box::new(blake3::Hasher::new())),
            _ => return None,
        })
    }
    fn update(&mut self, d: &[u8]) {
        match self {
            H::Md5(h) => h.update(d),
            H::Sha1(h) => h.update(d),
            H::Sha256(h) => h.update(d),
            H::Sha384(h) => h.update(d),
            H::Sha512(h) => h.update(d),
            H::Blake3(h) => {
                h.update(d);
            }
        }
    }
    fn finish(self) -> String {
        match self {
            H::Md5(h) => hex::encode(h.finalize()),
            H::Sha1(h) => hex::encode(h.finalize()),
            H::Sha256(h) => hex::encode(h.finalize()),
            H::Sha384(h) => hex::encode(h.finalize()),
            H::Sha512(h) => hex::encode(h.finalize()),
            H::Blake3(h) => h.finalize().to_hex().to_string(),
        }
    }
}

fn hashers(algos: &[String]) -> Result<Vec<(String, H)>, String> {
    algos
        .iter()
        .map(|a| {
            let k = a.to_lowercase();
            H::new(&k).map(|h| (k.clone(), h)).ok_or_else(|| format!("unknown algorithm: {a}"))
        })
        .collect()
}

pub fn hash_bytes(data: &[u8], algos: &[String]) -> Result<BTreeMap<String, String>, String> {
    let mut hs = hashers(algos)?;
    for (_, h) in hs.iter_mut() {
        h.update(data);
    }
    Ok(hs.into_iter().map(|(k, h)| (k, h.finish())).collect())
}

pub fn hash_file(path: &Path, algos: &[String]) -> Result<BTreeMap<String, String>, String> {
    let mut hs = hashers(algos)?;
    let mut f = File::open(path).map_err(|e| e.to_string())?;
    let mut buf = vec![0u8; 1 << 20];
    loop {
        let n = f.read(&mut buf).map_err(|e| e.to_string())?;
        if n == 0 {
            break;
        }
        for (_, h) in hs.iter_mut() {
            h.update(&buf[..n]);
        }
    }
    Ok(hs.into_iter().map(|(k, h)| (k, h.finish())).collect())
}
