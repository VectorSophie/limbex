//! Reads the private prototype data pack written by prep_data.py. Shared by the egui and Slint prototypes.
use std::{collections::HashMap, fs, path::{Path, PathBuf}};

#[derive(Clone, Debug)]
pub struct Identity {
    pub id: String, pub nn: u8, pub sinner: String, pub sinner_kr: String,
    pub title: String, pub title_kr: String, pub rank: String, pub season: i64,
    pub assoc: Vec<String>, pub keywords: Vec<String>, pub folder: String,
    pub poses: usize, pub icons: usize, pub portraits: usize, pub fx: usize, pub spine: usize, pub other: usize,
    pub thumb: String,
}

#[derive(Clone, Debug)]
pub struct Asset { pub id: String, pub kind: String, pub name: String, pub path: String, pub thumb: String, pub w: u32, pub h: u32, pub bytes: u64 }

#[derive(Clone, Debug)]
pub struct Frame { pub t: f32, pub sprite: String, pub px: f32, pub py: f32, pub w: f32, pub h: f32 }

#[derive(Clone, Debug)]
pub struct Row { pub name: String, pub kind: String, pub container: String, pub bundle: String, pub pid: String }

pub struct Pack {
    pub root: PathBuf,
    pub identities: Vec<Identity>,
    pub assets: HashMap<String, Vec<Asset>>,          // identity id -> assets
    pub clips: HashMap<String, Vec<(String, Vec<Frame>)>>, // identity id -> [(clip, frames)]
    pub all: Vec<Row>,
    pub labels: serde_json::Value,
}

fn tsv(p: &Path) -> Vec<Vec<String>> {
    fs::read_to_string(p).unwrap_or_default().lines().map(|l| l.split('\t').map(str::to_owned).collect()).collect()
}

impl Pack {
    /// LIMBEX_PACK env var, else the first CLI argument, else ./proto-data
    pub fn locate() -> PathBuf {
        std::env::var("LIMBEX_PACK").ok().or_else(|| std::env::args().nth(1)).map(PathBuf::from)
            .unwrap_or_else(|| PathBuf::from("proto-data"))
    }

    pub fn load(root: &Path) -> Pack {
        let identities = tsv(&root.join("identities.tsv")).into_iter().skip(1).filter(|r| r.len() >= 18).map(|r| Identity {
            id: r[0].clone(), nn: r[1].parse().unwrap_or(0), sinner: r[2].clone(), sinner_kr: r[3].clone(),
            title: r[4].clone(), title_kr: r[5].clone(), rank: r[6].clone(), season: r[7].parse().unwrap_or(-1),
            assoc: r[8].split(',').filter(|s| !s.is_empty()).map(str::to_owned).collect(),
            keywords: r[9].split(',').filter(|s| !s.is_empty()).map(str::to_owned).collect(),
            folder: r[10].clone(), poses: r[11].parse().unwrap_or(0), icons: r[12].parse().unwrap_or(0),
            portraits: r[13].parse().unwrap_or(0), fx: r[14].parse().unwrap_or(0), spine: r[15].parse().unwrap_or(0),
            other: r[16].parse().unwrap_or(0), thumb: r[17].clone(),
        }).collect();
        let mut assets: HashMap<String, Vec<Asset>> = HashMap::new();
        for r in tsv(&root.join("assets.tsv")).into_iter().filter(|r| r.len() >= 8) {
            assets.entry(r[0].clone()).or_default().push(Asset {
                id: r[0].clone(), kind: r[1].clone(), name: r[2].clone(), path: r[3].clone(), thumb: r[4].clone(),
                w: r[5].parse().unwrap_or(0), h: r[6].parse().unwrap_or(0), bytes: r[7].parse().unwrap_or(0),
            });
        }
        let mut clips: HashMap<String, Vec<(String, Vec<Frame>)>> = HashMap::new();
        for r in tsv(&root.join("frames.tsv")).into_iter().filter(|r| r.len() >= 8 && !r[3].is_empty()) {
            let v = clips.entry(r[0].clone()).or_default();
            if v.last().map(|c| c.0 != r[1]).unwrap_or(true) { v.push((r[1].clone(), vec![])); }
            v.last_mut().unwrap().1.push(Frame { t: r[2].parse().unwrap_or(0.0), sprite: r[3].clone(),
                px: r[4].parse().unwrap_or(0.0), py: r[5].parse().unwrap_or(0.0), w: r[6].parse().unwrap_or(0.0), h: r[7].parse().unwrap_or(0.0) });
        }
        for v in clips.values_mut() { v.sort_by(|a, b| clip_rank(&a.0).cmp(&clip_rank(&b.0)).then(a.0.cmp(&b.0))); }
        let all = tsv(&root.join("all.tsv")).into_iter().filter(|r| r.len() >= 5).map(|r| Row {
            name: r[0].clone(), kind: r[1].clone(), container: r[2].clone(), bundle: r[3].clone(), pid: r[4].clone() }).collect();
        let labels = fs::read_to_string(root.join("labels.json")).ok().and_then(|s| serde_json::from_str(&s).ok()).unwrap_or_default();
        Pack { root: root.to_owned(), identities, assets, clips, all, labels }
    }

    /// Game display name for an association / keyword key (e.g. MIDDLE_FINGER -> "The Middle" / "중지").
    pub fn label(&self, key: &str, kr: bool) -> String {
        let (kw, asso) = if kr { ("kw_kr", "assoc_kr") } else { ("kw_en", "assoc_en") };
        let get = |t: &str, k: String| self.labels.get(t).and_then(|t| t.get(&k)).and_then(|v| v.as_str()).map(str::to_owned);
        let raw = get(kw, format!("UnitKeyword_{key}")).or_else(|| get(asso, format!("associationName_{key}")))
            .unwrap_or_else(|| key.to_owned());
        // game text is Unity rich text; <s>…</s> (struck through) marks a retired keyword
        let legacy = raw.contains("<s>");
        let mut out = String::new(); let mut tag = false;
        for c in raw.chars() { match c { '<' => tag = true, '>' => tag = false, _ if !tag => out.push(c), _ => {} } }
        if legacy { out + " (legacy)" } else { out }
    }

    /// "S7 · Kumo no ito…" style season label from the game's SeasonTitle table.
    pub fn season_name(&self, s: i64) -> String {
        let get = |k: String| self.labels.get("season_en").and_then(|t| t.get(&k)).and_then(|v| v.as_str()).map(str::to_owned);
        match s {
            0 => "Base".into(),
            9100..=9199 => format!("Walpurgis {}", s - 9100),
            8000 => "Collaboration".into(),
            _ => get(format!("season_title_{s}")).map(|t| format!("S{s} {t}")).unwrap_or(format!("Season {s}")),
        }
    }
}

/// Battle clips first, in the order a player thinks of them.
fn clip_rank(n: &str) -> u8 {
    let l = n.to_lowercase();
    for (i, k) in ["default", "move", "s1", "s2", "s3", "guard", "evade", "parrying", "damaged", "dead"].iter().enumerate() {
        if l.ends_with(&format!("_{k}")) { return i as u8; }
    }
    50
}
