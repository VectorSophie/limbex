//! limbex Slint prototype — "archive dossier". Throwaway: reads the private data pack, exports nothing.
use protodata::{Identity, Pack};
use slint::{Image, Model, ModelNotify, ModelRc, ModelTracker, SharedString, VecModel};
use std::{cell::RefCell, collections::{BTreeMap, HashMap, HashSet}, rc::Rc};

slint::include_modules!();

struct State {
    pack: Rc<Pack>,
    img: HashMap<String, Image>,
    group: i32, kr: bool, list: bool, search: String, cols: usize,
    sinners: HashSet<String>, seasons: HashSet<String>, factions: HashSet<String>,
    order: Vec<usize>, selected: HashSet<String>, cursor: usize, anchor: usize, inspect: Option<String>,
    clip: usize, t: f32, scrub: Option<f32>,
}

impl State {
    fn image(&mut self, rel: &str) -> Image {
        if rel.is_empty() { return Image::default(); }
        let root = self.pack.root.clone();
        self.img.entry(rel.into()).or_insert_with(|| Image::load_from_path(&root.join(rel)).unwrap_or_default()).clone()
    }
    fn visible(&self) -> Vec<usize> {
        let q = self.search.to_lowercase();
        let p = &self.pack;
        p.identities.iter().enumerate().filter(|(_, i)| {
            (self.sinners.is_empty() || self.sinners.contains(&i.nn.to_string()))
                && (self.seasons.is_empty() || self.seasons.contains(&i.season.to_string()))
                && (self.factions.is_empty() || i.assoc.iter().any(|a| self.factions.contains(a)))
                && (q.is_empty() || [&i.id, &i.sinner, &i.sinner_kr, &i.title, &i.title_kr].iter().any(|s| s.to_lowercase().contains(&q))
                    || i.assoc.iter().chain(&i.keywords).any(|k| p.label(k, false).to_lowercase().contains(&q) || p.label(k, true).contains(&q)))
        }).map(|(n, _)| n).collect()
    }
    fn groups(&self) -> Vec<(String, Vec<usize>)> {
        let p = &self.pack;
        let mut g: BTreeMap<(i64, String), Vec<usize>> = BTreeMap::new();
        for n in self.visible() {
            let i = &p.identities[n];
            let keys: Vec<(i64, String)> = match self.group {
                0 => vec![(i.nn as i64, format!("{:02}   {}   {}", i.nn, i.sinner.to_uppercase(), i.sinner_kr))],
                1 => vec![(if i.season > 9000 { 100 + i.season % 100 } else { i.season }, p.season_name(i.season).to_uppercase())],
                2 => if i.assoc.is_empty() { vec![(999, "UNAFFILIATED".into())] } else { i.assoc.iter().map(|a| (0, format!("{}   {}", p.label(a, false).to_uppercase(), p.label(a, true)))).collect() },
                _ => i.keywords.iter().filter(|k| *k != "SMALL").map(|k| (0, format!("{}   {}", p.label(k, false).to_uppercase(), p.label(k, true)))).collect(),
            };
            for k in keys { g.entry(k).or_default().push(n); }
        }
        g.into_iter().map(|((_, k), v)| (k, v)).collect()
    }
}

fn chips(st: &State) -> (Vec<Chip>, Vec<Chip>, Vec<Chip>) {
    let p = &st.pack;
    let mut s: BTreeMap<u8, (String, usize)> = BTreeMap::new();
    let mut se: BTreeMap<i64, usize> = BTreeMap::new();
    let mut f: HashMap<String, usize> = HashMap::new();
    for i in &p.identities {
        s.entry(i.nn).or_insert((if st.kr { i.sinner_kr.clone() } else { format!("{}  {}", i.sinner, i.sinner_kr) }, 0)).1 += 1;
        *se.entry(i.season).or_default() += 1;
        for a in &i.assoc { *f.entry(a.clone()).or_default() += 1; }
    }
    let mut f: Vec<_> = f.into_iter().collect(); f.sort_by(|a, b| b.1.cmp(&a.1).then(a.0.cmp(&b.0)));
    (s.into_iter().map(|(nn, (t, c))| Chip { key: nn.to_string().into(), text: format!("{nn:02}  {t}").into(), count: c as i32, on: st.sinners.contains(&nn.to_string()) }).collect(),
     se.into_iter().map(|(k, c)| Chip { key: k.to_string().into(), text: if k < 0 { "unknown".into() } else { p.season_name(k).into() }, count: c as i32, on: st.seasons.contains(&k.to_string()) }).collect(),
     f.into_iter().map(|(k, c)| Chip { key: k.clone().into(), text: p.label(&k, st.kr).into(), count: c as i32, on: st.factions.contains(&k) }).collect())
}

fn refresh(ui: &MainWindow, st: &mut State) {
    let groups = st.groups();
    st.order = groups.iter().flat_map(|g| g.1.iter().copied()).collect();
    let mut rows = vec![];
    let mut pos = 0usize;
    for (name, items) in &groups {
        rows.push(Row { header: true, text: name.into(), count: items.len() as i32, cells: ModelRc::default() });
        for chunk in items.chunks(if st.list { 1 } else { st.cols.max(1) }) {
            let cells: Vec<Card> = chunk.iter().map(|&n| {
                let i = st.pack.identities[n].clone();
                let meta = format!("{}  ·  {}", st.pack.season_name(i.season), i.assoc.iter().map(|a| st.pack.label(a, st.kr)).collect::<Vec<_>>().join(", "));
                let c = Card { meta: meta.into(), counts: format!("{:>4} {:>3} {:>3} {:>3}", i.poses, i.icons, i.fx, i.spine).into(), id: i.id.clone().into(), title: (if st.kr && !i.title_kr.is_empty() { &i.title_kr } else { &i.title }).into(),
                    sinner: (if st.kr { &i.sinner_kr } else { &i.sinner }).into(), kr: i.title_kr.clone().into(), thumb: st.image(&i.thumb),
                    selected: st.selected.contains(&i.id), inspected: st.inspect.as_ref() == Some(&i.id), cursor: pos == st.cursor, pos: pos as i32 };
                pos += 1; c
            }).collect();
            rows.push(Row { header: false, text: "".into(), count: 0, cells: ModelRc::new(VecModel::from(cells)) });
        }
    }
    ui.set_rows(ModelRc::new(VecModel::from(rows)));
    let (a, b, c) = chips(st);
    ui.set_sinners(ModelRc::new(VecModel::from(a))); ui.set_seasons(ModelRc::new(VecModel::from(b))); ui.set_factions(ModelRc::new(VecModel::from(c)));
    let sel: Vec<&Identity> = st.pack.identities.iter().filter(|i| st.selected.contains(&i.id)).collect();
    let sn: HashSet<_> = sel.iter().map(|i| i.nn).collect();
    let fa: HashSet<_> = sel.iter().flat_map(|i| i.assoc.iter()).collect();
    let unique: HashSet<_> = st.order.iter().collect();
    ui.set_count_line(format!("{} identities   ·   {} selected across {} sinners", unique.len(), sel.len(), sn.len()).into());
    ui.set_export_line(format!("{} identities · {} sinners · {} factions", sel.len(), sn.len(), fa.len()).into());
    let files: usize = sel.iter().map(|i| i.poses + i.icons + i.portraits + i.spine).sum();
    ui.set_export_est(format!("≈ {files} files · {:.0} MB before compression", files as f32 * 0.21).into());
    ui.set_export_preview(sel.first().map(|i| format!("{}/{}/poses/idle.png …", i.sinner, i.id)).unwrap_or_default().into());
    inspector(ui, st);
}

fn inspector(ui: &MainWindow, st: &mut State) {
    let Some(id) = st.inspect.clone() else { ui.set_has_inspect(false); return };
    let Some(i) = st.pack.identities.iter().find(|i| i.id == id).cloned() else { return };
    ui.set_has_inspect(true);
    ui.set_portrait(st.image(&i.thumb));
    ui.set_i_id(format!("{}  ·  {}  ·  RANK {}", i.id, st.pack.season_name(i.season).to_uppercase(), i.rank).into());
    ui.set_i_title(i.title.clone().into()); ui.set_i_title_kr(i.title_kr.clone().into());
    ui.set_i_sub(format!("{}   {}", i.sinner, i.sinner_kr).into());
    let p = &st.pack;
    ui.set_i_tags(i.assoc.iter().chain(i.keywords.iter().filter(|k| *k != "SMALL")).map(|k| p.label(k, st.kr)).collect::<Vec<_>>().join("  /  ").into());
    ui.set_i_counts(format!("POSES {}  ICONS {}  PORTRAITS {}  FX {}  SPINE {}  OTHER {}", i.poses, i.icons, i.portraits, i.fx, i.spine, i.other).into());
    let clips = st.pack.clips.get(&id).cloned().unwrap_or_default();
    ui.set_clips(ModelRc::new(VecModel::from(clips.iter().map(|c| SharedString::from(format!("{}   ·{}", c.0.splitn(2, '_').nth(1).unwrap_or(&c.0).replace('_', " "), c.1.len()))).collect::<Vec<_>>())));
    ui.set_clip_index(st.clip as i32);
    let assets = st.pack.assets.get(&id).cloned().unwrap_or_default();
    let mut tiles = vec![];
    for kind in ["skill_icons", "poses", "portraits", "fx"] {
        for a in assets.iter().filter(|a| a.kind == kind) { tiles.push(Tile { thumb: st.image(&a.thumb), name: a.name.clone().into(), size: format!("{}×{}", a.w, a.h).into() }); }
    }
    ui.set_tiles(ModelRc::new(VecModel::from(tiles)));
}

fn tick(ui: &MainWindow, st: &mut State, dt: f32) {
    let Some(id) = st.inspect.clone() else { return };
    let clips = st.pack.clips.get(&id).cloned().unwrap_or_default();
    if clips.is_empty() { ui.set_frame(Image::default()); ui.set_frame_info("no battle clips decoded".into()); return; }
    let frames = &clips[st.clip.min(clips.len() - 1)].1;
    let dur = frames.last().map(|f| f.t).unwrap_or(0.0) + 0.15;
    if ui.get_playing() { st.scrub = None; st.t = (st.t + dt) % dur; } else if let Some(s) = st.scrub { st.t = s * dur; }
    let k = frames.iter().rposition(|f| f.t <= st.t).unwrap_or(0);
    let f = frames[k].clone();
    let maxh = frames.iter().map(|f| f.h.max(f.py)).fold(1.0, f32::max);
    let s = (210.0 / maxh).min(1.0);
    ui.set_frame(st.image(&f.sprite));
    ui.set_frame_x(-f.px * s); ui.set_frame_y(-f.py * s); ui.set_frame_w(f.w * s); ui.set_frame_h(f.h * s);
    ui.set_frame_info(format!("FRAME {:>2}/{}   T={:.2}s", k + 1, frames.len(), st.t).into());
    ui.set_progress(st.t / dur);
    ui.set_ticks(ModelRc::new(VecModel::from(frames.iter().map(|f| f.t / dur).collect::<Vec<_>>())));
}

/// All-assets table: rows are produced on demand, so 270k entries cost nothing until scrolled into view.
struct AllModel { pack: Rc<Pack>, hits: RefCell<Vec<u32>>, sel: RefCell<HashSet<u32>>, notify: ModelNotify }
impl Model for AllModel {
    type Data = AssetRow;
    fn row_count(&self) -> usize { self.hits.borrow().len() }
    fn row_data(&self, row: usize) -> Option<AssetRow> {
        let n = *self.hits.borrow().get(row)?;
        let r = &self.pack.all[n as usize];
        Some(AssetRow { name: r.name.clone().into(), kind: r.kind.clone().into(), bundle: r.bundle.clone().into(),
            container: if r.container.is_empty() { "(no path — reached by reference)".into() } else { r.container.clone().into() }, selected: self.sel.borrow().contains(&n) })
    }
    fn model_tracker(&self) -> &dyn ModelTracker { &self.notify }
}

fn main() -> Result<(), slint::PlatformError> {
    let pack = Rc::new(Pack::load(&Pack::locate()));
    let ui = MainWindow::new()?;
    let st = Rc::new(RefCell::new(State { pack: pack.clone(), img: HashMap::new(), group: 0, kr: false, list: false, search: String::new(), cols: 6,
        sinners: HashSet::new(), seasons: HashSet::new(), factions: HashSet::new(), order: vec![], selected: HashSet::new(),
        cursor: 0, anchor: 0, inspect: None, clip: 0, t: 0.0, scrub: None }));
    if std::env::var("LIMBEX_DEMO").is_ok() {
        let mut s = st.borrow_mut();
        s.group = 2; ui.set_group(2);
        for id in ["10813", "10808", "10715", "10716", "10106", "10117", "10814", "10703"] { s.selected.insert(id.into()); }
        s.inspect = Some("10813".into()); s.clip = 4; s.scrub = Some(0.55); ui.set_playing(false);
        match std::env::var("LIMBEX_DEMO").as_deref() {
            Ok("2") => { s.kr = true; ui.set_kr(true); s.group = 0; ui.set_group(0); s.list = true; ui.set_list_mode(true); }
            Ok("3") => { ui.set_tab(4); ui.set_all_query("ishmael".into()); }
            _ => {}
        }
    }
    ui.set_status(format!("STEAM ✓   CACHE 1644 BUNDLES   {} IDENTITIES", pack.identities.len()).into());
    let all = Rc::new(AllModel { pack: pack.clone(), hits: RefCell::new((0..pack.all.len() as u32).collect()), sel: RefCell::default(), notify: ModelNotify::default() });
    ui.set_all_rows(ModelRc::from(all.clone() as Rc<dyn Model<Data = AssetRow>>));
    ui.set_all_count(format!("{} rows", pack.all.len()).into());
    refresh(&ui, &mut st.borrow_mut());
    if std::env::var("LIMBEX_DEMO").as_deref() == Ok("3") {
        *all.hits.borrow_mut() = pack.all.iter().enumerate().filter(|(_, r)| r.name.to_lowercase().contains("ishmael") || r.container.to_lowercase().contains("ishmael")).map(|(n, _)| n as u32).collect();
        all.notify.reset(); ui.set_all_count(format!("{} rows", all.hits.borrow().len()).into());
    }

    let w = ui.as_weak();
    let (s1, s2, s3, s4, s5, s6, s7, s8, s9) = (st.clone(), st.clone(), st.clone(), st.clone(), st.clone(), st.clone(), st.clone(), st.clone(), st.clone());
    ui.on_regroup({ let w = w.clone(); move || { let ui = w.unwrap(); let mut s = s1.borrow_mut(); s.group = ui.get_group(); s.kr = ui.get_kr(); s.list = ui.get_list_mode(); refresh(&ui, &mut s); } });
    ui.on_refilter({ let w = w.clone(); move || { let ui = w.unwrap(); let mut s = s2.borrow_mut(); s.search = ui.get_search().into(); s.cursor = 0; refresh(&ui, &mut s); } });
    ui.on_chip({ let w = w.clone(); move |kind, key| { let ui = w.unwrap(); let mut s = s3.borrow_mut(); let key = key.to_string();
        let set = match kind.as_str() { "sinner" => &mut s.sinners, "season" => &mut s.seasons, _ => &mut s.factions };
        if !set.remove(&key) { set.insert(key); } refresh(&ui, &mut s); } });
    ui.on_width_changed({ let w = w.clone(); move |px| { let ui = w.unwrap(); let mut s = s4.borrow_mut(); let c = ((px / 124.0).floor() as usize).max(1);
        if c != s.cols { s.cols = c; refresh(&ui, &mut s); } } });
    ui.on_card_clicked({ let w = w.clone(); move |p| { let ui = w.unwrap(); let mut s = s5.borrow_mut(); let p = p as usize;
        // Slint TouchArea doesn't pass modifiers on click; ctrl/shift selection goes through the keyboard path (space / shift+arrows)
        let id = s.pack.identities[s.order[p]].id.clone();
        if s.inspect.as_ref() != Some(&id) { s.clip = 0; s.scrub = None; }
        s.cursor = p; s.anchor = p; s.inspect = Some(id); refresh(&ui, &mut s); } });
    ui.on_card_toggled({ let w = w.clone(); move |p| { let ui = w.unwrap(); let mut s = s6.borrow_mut(); let id = s.pack.identities[s.order[p as usize]].id.clone();
        if !s.selected.remove(&id) { s.selected.insert(id); } refresh(&ui, &mut s); } });
    ui.on_key({ let w = w.clone(); move |t, ctrl, shift| { let ui = w.unwrap(); let mut s = s7.borrow_mut();
        use slint::platform::Key as K;
        let n = s.order.len().saturating_sub(1) as isize; let cols = if s.list { 1 } else { s.cols as isize };
        let mv = match &t { x if *x == SharedString::from(K::RightArrow) => 1, x if *x == SharedString::from(K::LeftArrow) => -1,
            x if *x == SharedString::from(K::DownArrow) => cols, x if *x == SharedString::from(K::UpArrow) => -cols, _ => 0 };
        if mv != 0 {
            let old = s.cursor; s.cursor = (s.cursor as isize + mv).clamp(0, n) as usize;
            if shift { for q in old.min(s.cursor)..=old.max(s.cursor) { let id = s.pack.identities[s.order[q]].id.clone(); s.selected.insert(id); } }
            let id = s.pack.identities[s.order[s.cursor]].id.clone(); if s.inspect.as_ref() != Some(&id) { s.clip = 0; } s.inspect = Some(id);
        } else if t == " " { if let Some(&o) = s.order.get(s.cursor) { let id = s.pack.identities[o].id.clone(); if !s.selected.remove(&id) { s.selected.insert(id); } } }
        else if t == "\u{1b}" { s.selected.clear(); }
        else if ctrl && (t == "a" || t == "A") { let ids: Vec<String> = s.order.iter().map(|&o| s.pack.identities[o].id.clone()).collect(); s.selected.extend(ids); }
        else { return; }
        refresh(&ui, &mut s); } });
    ui.on_clip_changed({ let w = w.clone(); move |c| { let _ = w.unwrap(); let mut s = s8.borrow_mut(); s.clip = c as usize; s.t = 0.0; } });
    ui.on_scrub({ let s = st.clone(); move |v| { s.borrow_mut().scrub = Some(v); } });
    ui.on_all_filter({ let w = w.clone(); let all = all.clone(); move || { let ui = w.unwrap(); let q = ui.get_all_query().to_lowercase();
        *all.hits.borrow_mut() = all.pack.all.iter().enumerate().filter(|(_, r)| q.is_empty() || r.name.to_lowercase().contains(&q) || r.container.to_lowercase().contains(&q)).map(|(n, _)| n as u32).collect();
        all.notify.reset(); ui.set_all_count(format!("{} rows · {} selected", all.hits.borrow().len(), all.sel.borrow().len()).into()); } });
    ui.on_all_click({ let all = all.clone(); move |i| { let n = all.hits.borrow()[i as usize]; { let mut sel = all.sel.borrow_mut(); if !sel.remove(&n) { sel.insert(n); } } all.notify.row_changed(i as usize); } });
    ui.on_queue(|| {});

    let timer = slint::Timer::default();
    timer.start(slint::TimerMode::Repeated, std::time::Duration::from_millis(16), { let w = w.clone(); move || {
        if let Some(ui) = w.upgrade() { tick(&ui, &mut s9.borrow_mut(), 0.016); } } });
    ui.run()
}
