use rand::seq::{IndexedRandom, SliceRandom};
use rand::Rng;

const WORDS: &str = include_str!("eff_large.txt");
const LOWER: &str = "abcdefghijklmnopqrstuvwxyz";
const UPPER: &str = "ABCDEFGHIJKLMNOPQRSTUVWXYZ";
const DIGITS: &str = "0123456789";
const SYMBOLS: &str = "!@#$%^&*()-_=+[]{};:,.?/~";
const AMBIGUOUS: &str = "Il1O0o|`'\"";

pub fn wordlist() -> Vec<&'static str> {
    WORDS.lines().map(str::trim).filter(|w| !w.is_empty()).collect()
}

pub fn password(length: usize, lower: bool, upper: bool, digits: bool, symbols: bool, avoid_ambiguous: bool) -> Result<String, String> {
    let mut classes: Vec<Vec<char>> = Vec::new();
    for (on, set) in [(lower, LOWER), (upper, UPPER), (digits, DIGITS), (symbols, SYMBOLS)] {
        if on {
            let cs: Vec<char> = set.chars().filter(|c| !avoid_ambiguous || !AMBIGUOUS.contains(*c)).collect();
            if !cs.is_empty() {
                classes.push(cs);
            }
        }
    }
    if classes.is_empty() {
        return Err("select at least one character set".into());
    }
    let length = length.clamp(classes.len().max(4), 1024);
    let pool: Vec<char> = classes.iter().flatten().copied().collect();
    let mut rng = rand::rng();
    let mut out: Vec<char> = classes.iter().map(|c| *c.choose(&mut rng).unwrap()).collect();
    while out.len() < length {
        out.push(pool[rng.random_range(0..pool.len())]);
    }
    out.shuffle(&mut rng);
    Ok(out.into_iter().collect())
}

pub fn passphrase(words: usize, separator: &str, capitalize: bool, add_number: bool) -> String {
    let list = wordlist();
    let mut rng = rand::rng();
    let mut picked: Vec<String> = (0..words.clamp(3, 20))
        .map(|_| {
            let w = list[rng.random_range(0..list.len())];
            if capitalize {
                let mut c = w.chars();
                c.next().map(|f| f.to_uppercase().collect::<String>() + c.as_str()).unwrap_or_default()
            } else {
                w.to_string()
            }
        })
        .collect();
    if add_number {
        let i = rng.random_range(0..picked.len());
        picked[i].push_str(&rng.random_range(0..100).to_string());
    }
    picked.join(separator)
}

pub fn random_string(length: usize, charset: &str) -> Result<String, String> {
    let cs: Vec<char> = charset.chars().collect();
    if cs.is_empty() {
        return Err("charset is empty".into());
    }
    let mut rng = rand::rng();
    Ok((0..length.min(1 << 16)).map(|_| cs[rng.random_range(0..cs.len())]).collect())
}

pub fn random_bytes(n: usize) -> Vec<u8> {
    let mut v = vec![0u8; n.min(1 << 16)];
    rand::rng().fill(&mut v[..]);
    v
}
