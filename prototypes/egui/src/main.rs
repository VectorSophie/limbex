//! limbex egui prototype — "field terminal" direction. Throwaway: reads the private data pack, exports nothing.
use eframe::egui::{self, Color32, CornerRadius, FontFamily, FontId, Key, RichText, Sense, Stroke, TextureHandle, Vec2};
use protodata::{Identity, Pack};
use std::collections::{BTreeMap, HashMap, HashSet};

const INK: Color32 = Color32::from_rgb(14, 15, 17);
const PANEL: Color32 = Color32::from_rgb(21, 23, 26);
const RAISED: Color32 = Color32::from_rgb(29, 31, 35);
const LINE: Color32 = Color32::from_rgb(46, 49, 54);
const TEXT: Color32 = Color32::from_rgb(200, 194, 180);
const DIM: Color32 = Color32::from_rgb(120, 116, 106);
const BRASS: Color32 = Color32::from_rgb(190, 152, 74);
const BLOOD: Color32 = Color32::from_rgb(120, 38, 36);

#[derive(PartialEq, Clone, Copy)]
enum Tab { Identities, Ego, Enemies, Audio, All, Queue }
#[derive(PartialEq, Clone, Copy)]
enum Group { Sinner, Season, Assoc, Keyword }
#[derive(PartialEq, Clone, Copy)]
enum View { Grid, List }

struct App {
    pack: Pack,
    tex: HashMap<String, Option<TextureHandle>>,
    loads_this_frame: usize,
    tab: Tab, group: Group, view: View, kr: bool,
    search: String, search_focus: bool,
    sinners: HashSet<u8>, seasons: HashSet<i64>, assocs: HashSet<String>,
    selected: HashSet<String>, cursor: usize, anchor: Option<usize>, inspect: Option<String>,
    clip: usize, playing: bool, t0: f64, speed: f32, scrub: Option<f32>,
    all_query: String, all_hits: Vec<u32>, all_sel: HashSet<u32>,
    // export panel
    kinds: [bool; 8], fmt: usize, png: usize, layout: usize, originals: bool, skel: bool, manifest: bool, out: String,
    queue: Vec<String>,
}

const KINDS: [&str; 8] = ["poses", "skill icons", "portraits", "fx", "spine", "clips", "voice", "other chars"];

impl App {
    fn new(cc: &eframe::CreationContext<'_>) -> Self {
        let pack = Pack::load(&Pack::locate());
        fonts(&cc.egui_ctx, &pack.root);
        style(&cc.egui_ctx);
        let all_hits = (0..pack.all.len() as u32).collect();
        let mut a = App {
            pack, tex: HashMap::new(), loads_this_frame: 0,
            tab: Tab::Identities, group: Group::Sinner, view: View::Grid, kr: false,
            search: String::new(), search_focus: false,
            sinners: HashSet::new(), seasons: HashSet::new(), assocs: HashSet::new(),
            selected: HashSet::new(), cursor: 0, anchor: None, inspect: None,
            clip: 0, playing: true, t0: 0.0, speed: 1.0, scrub: None,
            all_query: String::new(), all_hits, all_sel: HashSet::new(),
            kinds: [true, true, true, false, true, false, false, false], fmt: 1, png: 0, layout: 1,
            originals: true, skel: false, manifest: true, out: "~/Desktop/LimbusExtract".into(), queue: vec![],
        };
        if std::env::var("LIMBEX_DEMO").is_ok() {
            a.group = Group::Assoc;
            for id in ["10813", "10808", "10715", "10716", "10106", "10117", "10814", "10703"] { a.selected.insert(id.into()); }
            a.inspect = Some("10813".into());
            a.clip = 4;
            a.playing = false; a.scrub = Some(0.55);
            match std::env::var("LIMBEX_DEMO").as_deref() {
                Ok("2") => { a.view = View::List; a.kr = true; a.group = Group::Sinner; }
                Ok("3") => { a.tab = Tab::All; a.all_query = "ishmael".into();
                    a.all_hits = a.pack.all.iter().enumerate().filter(|(_, r)| r.name.to_lowercase().contains("ishmael") || r.container.to_lowercase().contains("ishmael")).map(|(n, _)| n as u32).collect(); }
                _ => {}
            }
        }
        a
    }

    fn texture(&mut self, ctx: &egui::Context, rel: &str, abs: bool) -> Option<TextureHandle> {
        if rel.is_empty() { return None; }
        if let Some(t) = self.tex.get(rel) { return t.clone(); }
        if self.loads_this_frame > 48 { ctx.request_repaint(); return None; } // spread disk loads over frames
        self.loads_this_frame += 1;
        let p = if abs { rel.into() } else { self.pack.root.join(rel) };
        let t = image::open(&p).ok().map(|im| {
            let im = im.to_rgba8();
            let ci = egui::ColorImage::from_rgba_unmultiplied([im.width() as usize, im.height() as usize], &im);
            ctx.load_texture(rel, ci, egui::TextureOptions::LINEAR)
        });
        self.tex.insert(rel.into(), t.clone());
        t
    }

    fn visible(&self) -> Vec<usize> {
        let q = self.search.to_lowercase();
        self.pack.identities.iter().enumerate().filter(|(_, i)| {
            (self.sinners.is_empty() || self.sinners.contains(&i.nn))
                && (self.seasons.is_empty() || self.seasons.contains(&i.season))
                && (self.assocs.is_empty() || i.assoc.iter().any(|a| self.assocs.contains(a)))
                && (q.is_empty() || [&i.id, &i.sinner, &i.sinner_kr, &i.title, &i.title_kr].iter().any(|s| s.to_lowercase().contains(&q))
                    || i.assoc.iter().chain(&i.keywords).any(|k| self.pack.label(k, false).to_lowercase().contains(&q) || self.pack.label(k, true).contains(&q)))
        }).map(|(n, _)| n).collect()
    }

    fn groups(&self, vis: &[usize]) -> Vec<(String, Vec<usize>)> {
        let mut g: BTreeMap<(i64, String), Vec<usize>> = BTreeMap::new();
        for &n in vis {
            let i = &self.pack.identities[n];
            let keys: Vec<(i64, String)> = match self.group {
                Group::Sinner => vec![(i.nn as i64, format!("{:02}  {}  {}", i.nn, i.sinner.to_uppercase(), i.sinner_kr))],
                Group::Season => vec![(if i.season > 9000 { 100 + i.season % 100 } else { i.season }, self.pack.season_name(i.season))],
                Group::Assoc => if i.assoc.is_empty() { vec![(999, "—".into())] } else {
                    i.assoc.iter().map(|a| (0, format!("{}  {}", self.pack.label(a, false), self.pack.label(a, true)))).collect() },
                Group::Keyword => i.keywords.iter().filter(|k| *k != "SMALL").map(|k| (0, format!("{}  {}", self.pack.label(k, false), self.pack.label(k, true)))).collect(),
            };
            for k in keys { g.entry(k).or_default().push(n); }
        }
        g.into_iter().map(|((_, k), v)| (k, v)).collect()
    }

    fn click(&mut self, ui: &egui::Ui, order: &[usize], pos: usize) {
        let id = self.pack.identities[order[pos]].id.clone();
        let m = ui.input(|i| i.modifiers);
        if m.shift {
            let a = self.anchor.unwrap_or(pos);
            for p in a.min(pos)..=a.max(pos) { self.selected.insert(self.pack.identities[order[p]].id.clone()); }
        } else if m.command {
            if !self.selected.remove(&id) { self.selected.insert(id.clone()); }
            self.anchor = Some(pos);
        } else {
            self.anchor = Some(pos);
        }
        self.cursor = pos;
        if self.inspect.as_ref() != Some(&id) { self.clip = 0; self.scrub = None; }
        self.inspect = Some(id);
    }
}

fn fonts(ctx: &egui::Context, root: &std::path::Path) {
    let mut f = egui::FontDefinitions::default();
    for (name, file) in [("sans", "NanumBarunGothic.ttf"), ("sansb", "NanumBarunGothicBold.ttf"), ("mono", "NanumGothicCoding.ttf")] {
        if let Ok(b) = std::fs::read(root.join("fonts").join(file)) {
            f.font_data.insert(name.into(), std::sync::Arc::new(egui::FontData::from_owned(b)));
        }
    }
    f.families.entry(FontFamily::Proportional).or_default().insert(0, "sans".into());
    f.families.entry(FontFamily::Monospace).or_default().insert(0, "mono".into());
    f.families.insert(FontFamily::Name("bold".into()), vec!["sansb".into(), "sans".into()]);
    ctx.set_fonts(f);
}

fn style(ctx: &egui::Context) {
    ctx.set_visuals(egui::Visuals::dark());
    ctx.global_style_mut(|s| {
        use egui::TextStyle::*;
        s.wrap_mode = Some(egui::TextWrapMode::Extend); // dense rows: never wrap; table cells clip
        s.text_styles = [(Small, 10.5), (Body, 12.5), (Button, 12.5), (Heading, 13.0), (Monospace, 12.0)]
            .into_iter().map(|(k, z)| (k.clone(), FontId::new(z, if k == Monospace { FontFamily::Monospace } else { FontFamily::Proportional }))).collect();
        let sp = &mut s.spacing;
        sp.item_spacing = Vec2::new(6.0, 3.0); sp.button_padding = Vec2::new(6.0, 1.0);
        sp.interact_size = Vec2::new(18.0, 18.0); sp.window_margin = egui::Margin::same(6); sp.indent = 12.0;
        sp.scroll.bar_width = 6.0; sp.scroll.floating = false;
        let v = &mut s.visuals;
        v.panel_fill = PANEL; v.window_fill = PANEL; v.extreme_bg_color = INK; v.faint_bg_color = RAISED;
        v.window_corner_radius = CornerRadius::ZERO; v.menu_corner_radius = CornerRadius::ZERO;
        v.window_stroke = Stroke::new(1.0, LINE); v.window_shadow = egui::Shadow::NONE; v.popup_shadow = egui::Shadow::NONE;
        v.selection.bg_fill = BLOOD; v.selection.stroke = Stroke::new(1.0, BRASS);
        v.hyperlink_color = BRASS; v.override_text_color = Some(TEXT);
        for w in [&mut v.widgets.noninteractive, &mut v.widgets.inactive, &mut v.widgets.hovered, &mut v.widgets.active, &mut v.widgets.open] {
            w.corner_radius = CornerRadius::ZERO; w.expansion = 0.0;
        }
        v.widgets.noninteractive.bg_stroke = Stroke::new(1.0, LINE);
        v.widgets.noninteractive.fg_stroke = Stroke::new(1.0, TEXT);
        v.widgets.inactive.bg_fill = RAISED; v.widgets.inactive.weak_bg_fill = RAISED;
        v.widgets.inactive.bg_stroke = Stroke::new(1.0, LINE);
        v.widgets.inactive.fg_stroke = Stroke::new(1.0, TEXT);
        v.widgets.hovered.bg_fill = Color32::from_rgb(38, 40, 45); v.widgets.hovered.weak_bg_fill = Color32::from_rgb(38, 40, 45);
        v.widgets.hovered.bg_stroke = Stroke::new(1.0, BRASS);
        v.widgets.active.bg_fill = BLOOD; v.widgets.active.weak_bg_fill = BLOOD;
    });
}

fn caps(s: &str) -> RichText { RichText::new(s.to_uppercase()).size(10.5).color(DIM).family(FontFamily::Monospace) }
fn rule(ui: &mut egui::Ui) { let r = ui.available_rect_before_wrap(); ui.painter().hline(r.x_range(), r.top(), Stroke::new(1.0, LINE)); ui.add_space(4.0); }

impl eframe::App for App {
    fn ui(&mut self, ui: &mut egui::Ui, _frame: &mut eframe::Frame) {
        self.loads_this_frame = 0;
        let ctx = ui.ctx().clone();
        let vis = self.visible();
        let groups = self.groups(&vis);
        let order: Vec<usize> = groups.iter().flat_map(|g| g.1.iter().copied()).collect();
        self.keys(&ctx, &order);

        egui::Panel::top("bar").frame(egui::Frame::new().fill(INK).inner_margin(egui::Margin::symmetric(8, 4))).show(ui, |ui| {
            ui.horizontal(|ui| {
                ui.label(RichText::new("LIMBEX").family(FontFamily::Name("bold".into())).size(13.0).color(BRASS));
                ui.label(RichText::new("workbench").color(DIM).size(11.0));
                ui.add_space(14.0);
                for (t, n) in [(Tab::Identities, "Identities"), (Tab::Ego, "E.G.O"), (Tab::Enemies, "Enemies"), (Tab::Audio, "Audio"),
                               (Tab::All, "All assets"), (Tab::Queue, "Queue")] {
                    let label = if t == Tab::All { format!("{n} {}", self.pack.all.len()) } else if t == Tab::Queue { format!("{n} {}", self.queue.len()) } else { n.into() };
                    if ui.selectable_label(self.tab == t, label).clicked() { self.tab = t; }
                }
                ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
                    ui.label(RichText::new(format!("● steam  ● cache 1644 bundles  ● {} identities indexed", self.pack.identities.len())).color(DIM).size(10.5).family(FontFamily::Monospace));
                    ui.checkbox(&mut self.kr, "한국어");
                });
            });
        });

        egui::Panel::bottom("export").resizable(true).default_size(178.0).frame(egui::Frame::new().fill(PANEL).inner_margin(8).stroke(Stroke::new(1.0, LINE))).show(ui, |ui| self.export_panel(ui));

        if self.tab == Tab::Identities {
            egui::Panel::left("filters").resizable(true).default_size(218.0).frame(egui::Frame::new().fill(PANEL).inner_margin(8).stroke(Stroke::new(1.0, LINE))).show(ui, |ui| self.filters(ui));
            egui::Panel::right("inspector").resizable(true).default_size(380.0).frame(egui::Frame::new().fill(PANEL).inner_margin(8).stroke(Stroke::new(1.0, LINE))).show(ui, |ui| self.inspector(ui));
        }
        egui::CentralPanel::default().frame(egui::Frame::new().fill(INK).inner_margin(6)).show(ui, |ui| match self.tab {
            Tab::Identities => self.browser(ui, &groups, &order, vis.len()),
            Tab::All => self.all_assets(ui),
            Tab::Queue => { ui.label(caps("export queue")); for q in &self.queue { ui.label(RichText::new(q).family(FontFamily::Monospace)); } }
            _ => { ui.label(RichText::new("Not in this prototype — same browser, different catalog query.").color(DIM)); }
        });
        if self.playing && self.inspect.is_some() { ctx.request_repaint(); }
    }
}

impl App {
    fn keys(&mut self, ctx: &egui::Context, order: &[usize]) {
        if ctx.memory(|m| m.focused().is_some()) { return; } // typing in a text field
        let cols = 6usize;
        ctx.input(|i| {
            let mut mv = |d: isize| { self.cursor = (self.cursor as isize + d).clamp(0, order.len().saturating_sub(1) as isize) as usize; };
            if i.key_pressed(Key::ArrowRight) { mv(1) } if i.key_pressed(Key::ArrowLeft) { mv(-1) }
            if i.key_pressed(Key::ArrowDown) { mv(if self.view == View::Grid { cols as isize } else { 1 }) }
            if i.key_pressed(Key::ArrowUp) { mv(if self.view == View::Grid { -(cols as isize) } else { -1 }) }
            if i.key_pressed(Key::Slash) { self.search_focus = true; }
            if i.key_pressed(Key::Escape) { self.selected.clear(); }
            if i.modifiers.command && i.key_pressed(Key::A) { for &n in order { self.selected.insert(self.pack.identities[n].id.clone()); } }
            if let Some(&n) = order.get(self.cursor) {
                let id = self.pack.identities[n].id.clone();
                if i.key_pressed(Key::Space) { if !self.selected.remove(&id) { self.selected.insert(id.clone()); } }
                if i.key_pressed(Key::ArrowRight) || i.key_pressed(Key::ArrowLeft) || i.key_pressed(Key::ArrowUp) || i.key_pressed(Key::ArrowDown) {
                    if self.inspect.as_ref() != Some(&id) { self.clip = 0; self.scrub = None; }
                    self.inspect = Some(id);
                }
            }
        });
    }

    fn filters(&mut self, ui: &mut egui::Ui) {
        let r = ui.add(egui::TextEdit::singleline(&mut self.search).hint_text("search  /   이름, id, faction").desired_width(f32::INFINITY));
        if self.search_focus { r.request_focus(); self.search_focus = false; }
        ui.add_space(6.0);
        ui.label(caps("group by"));
        ui.horizontal(|ui| {
            ui.spacing_mut().item_spacing.x = 0.0;
            for (g, n) in [(Group::Sinner, "Sinner"), (Group::Season, "Season"), (Group::Assoc, "Faction"), (Group::Keyword, "Trait")] {
                if ui.selectable_label(self.group == g, n).clicked() { self.group = g; }
            }
        });
        ui.add_space(6.0); rule(ui);
        egui::ScrollArea::vertical().auto_shrink(false).show(ui, |ui| {
            ui.label(caps("sinner"));
            let mut seen = BTreeMap::new();
            for i in &self.pack.identities { *seen.entry((i.nn, i.sinner.clone(), i.sinner_kr.clone())).or_insert(0) += 1; }
            for ((nn, en, kr), n) in seen {
                let mut on = self.sinners.contains(&nn);
                ui.horizontal(|ui| {
                    if ui.checkbox(&mut on, RichText::new(format!("{nn:02} {}  {kr}", if self.kr { &kr } else { &en })).family(FontFamily::Monospace)).changed() {
                        if on { self.sinners.insert(nn); } else { self.sinners.remove(&nn); }
                    }
                    ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| ui.label(RichText::new(n.to_string()).color(DIM).size(10.5)));
                });
            }
            ui.add_space(6.0); ui.label(caps("season"));
            let mut ss: Vec<i64> = self.pack.identities.iter().map(|i| i.season).collect::<HashSet<_>>().into_iter().collect(); ss.sort();
            ui.horizontal_wrapped(|ui| for s in ss {
                let on = self.seasons.contains(&s);
                let t = match s { 0 => "Base".into(), 9100..=9199 => format!("W{}", s - 9100), 8000 => "Collab".into(), x if x < 0 => "unknown".into(), _ => format!("S{s}") };
                if ui.selectable_label(on, t).on_hover_text(self.pack.season_name(s)).clicked() { if on { self.seasons.remove(&s); } else { self.seasons.insert(s); } }
            });
            ui.add_space(6.0); ui.label(caps("faction"));
            let mut aa: BTreeMap<String, usize> = BTreeMap::new();
            for i in &self.pack.identities { for a in &i.assoc { *aa.entry(a.clone()).or_default() += 1; } }
            let mut aa: Vec<_> = aa.into_iter().collect(); aa.sort_by(|a, b| b.1.cmp(&a.1));
            for (a, n) in aa {
                let mut on = self.assocs.contains(&a);
                if ui.checkbox(&mut on, format!("{}  {n}", self.pack.label(&a, self.kr))).changed() {
                    if on { self.assocs.insert(a); } else { self.assocs.remove(&a); }
                }
            }
        });
    }

    fn browser(&mut self, ui: &mut egui::Ui, groups: &[(String, Vec<usize>)], order: &[usize], nvis: usize) {
        ui.horizontal(|ui| {
            ui.label(RichText::new(format!("{nvis} identities")).color(TEXT));
            ui.label(RichText::new(format!("· {} selected across {} sinners", self.selected.len(),
                self.pack.identities.iter().filter(|i| self.selected.contains(&i.id)).map(|i| i.nn).collect::<HashSet<_>>().len())).color(BRASS));
            ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
                ui.spacing_mut().item_spacing.x = 0.0;
                if ui.selectable_label(self.view == View::List, "≡ list").clicked() { self.view = View::List; }
                if ui.selectable_label(self.view == View::Grid, "▦ grid").clicked() { self.view = View::Grid; }
                ui.add_space(8.0);
                ui.label(RichText::new("↑↓←→ move  space select  shift/ctrl click  ctrl+A  esc").color(DIM).size(10.5));
            });
        });
        rule(ui);
        match self.view { View::Grid => self.grid(ui, groups, order), View::List => self.list(ui, groups, order) }
    }

    fn grid(&mut self, ui: &mut egui::Ui, groups: &[(String, Vec<usize>)], order: &[usize]) {
        let (cw, ch, gap, hh) = (118.0, 150.0, 4.0, 24.0);
        let cols = ((ui.available_width() / (cw + gap)).floor() as usize).max(1);
        // variable-height rows (short headers, card rows); only rows inside the viewport are painted
        let mut rows: Vec<(f32, Option<&str>, std::ops::Range<usize>)> = vec![];
        let (mut y, mut pos) = (0.0, 0usize);
        for (name, items) in groups {
            rows.push((y, Some(name), 0..0)); y += hh;
            for c in items.chunks(cols) { rows.push((y, None, pos..pos + c.len())); pos += c.len(); y += ch + gap; }
            y += 6.0;
        }
        let ctx = ui.ctx().clone();
        egui::ScrollArea::vertical().auto_shrink(false).show_viewport(ui, |ui, vp| {
            ui.set_min_size(Vec2::new(ui.available_width(), y));
            let origin = ui.min_rect().min;
            for (ry, head, cells) in rows.iter().filter(|r| r.0 + ch + gap >= vp.min.y && r.0 <= vp.max.y) {
                let top = origin + Vec2::new(0.0, *ry);
                if let Some(h) = head {
                    let n = groups.iter().find(|g| g.0 == *h).map(|g| g.1.len()).unwrap_or(0);
                    ui.painter().text(top + Vec2::new(0.0, 14.0), egui::Align2::LEFT_CENTER, h, FontId::monospace(12.0), BRASS);
                    ui.painter().text(top + Vec2::new(ui.available_width() - 4.0, 14.0), egui::Align2::RIGHT_CENTER, n.to_string(), FontId::monospace(10.5), DIM);
                    ui.painter().hline(origin.x..=origin.x + ui.available_width(), top.y + hh - 2.0, Stroke::new(1.0, LINE));
                    continue;
                }
                for (c, p) in cells.clone().enumerate() {
                    let rect = egui::Rect::from_min_size(top + Vec2::new(c as f32 * (cw + gap), 0.0), Vec2::new(cw, ch));
                    let i = self.pack.identities[order[p]].clone();
                    let resp = ui.interact(rect, ui.id().with(("card", &i.id)), Sense::click());
                    let sel = self.selected.contains(&i.id);
                    let insp = self.inspect.as_ref() == Some(&i.id);
                    ui.painter().rect_filled(rect, 0.0, if sel { Color32::from_rgb(40, 24, 23) } else if resp.hovered() { Color32::from_rgb(34, 36, 40) } else { RAISED });
                    let img = rect.shrink(3.0).with_max_y(rect.top() + 112.0);
                    if let Some(t) = self.texture(&ctx, &i.thumb, false) {
                        let s = t.size_vec2(); let k = (img.width() / s.x).min(img.height() / s.y);
                        ui.painter().image(t.id(), egui::Rect::from_center_size(img.center(), s * k), egui::Rect::from_min_max(egui::pos2(0.0, 0.0), egui::pos2(1.0, 1.0)), Color32::WHITE);
                    }
                    let pnt = ui.painter();
                    pnt.text(rect.left_top() + Vec2::new(6.0, 115.0), egui::Align2::LEFT_TOP, &i.id, FontId::monospace(10.5), if sel { BRASS } else { DIM });
                    pnt.text(rect.right_top() + Vec2::new(-4.0, 115.0), egui::Align2::RIGHT_TOP, if self.kr { &i.sinner_kr } else { &i.sinner }, FontId::proportional(10.5), DIM);
                    let title = if self.kr && !i.title_kr.is_empty() { &i.title_kr } else { &i.title };
                    pnt.text(rect.left_top() + Vec2::new(6.0, 130.0), egui::Align2::LEFT_TOP, ellipsize(title, 17), FontId::proportional(12.0), TEXT);
                    let stroke = if insp { Stroke::new(1.0, BRASS) } else if sel { Stroke::new(1.0, Color32::from_rgb(150, 60, 55)) } else if p == self.cursor { Stroke::new(1.0, DIM) } else { Stroke::new(1.0, LINE) };
                    pnt.rect_stroke(rect, 0.0, stroke, egui::StrokeKind::Inside);
                    if sel { pnt.rect_filled(egui::Rect::from_min_size(rect.left_top(), Vec2::new(3.0, rect.height())), 0.0, BLOOD); }
                    let resp = resp.on_hover_text(format!("{}  {}\n{}  {}", i.sinner, i.title, i.sinner_kr, i.title_kr));
                    if resp.clicked() { self.click(ui, order, p); }
                    if resp.double_clicked() { if !self.selected.remove(&i.id) { self.selected.insert(i.id.clone()); } }
                }
            }
        });
    }

    fn list(&mut self, ui: &mut egui::Ui, groups: &[(String, Vec<usize>)], order: &[usize]) {
        use egui_extras::{Column, TableBuilder};
        let mut rows: Vec<(Option<String>, usize)> = vec![];
        let mut pos = 0;
        for (name, items) in groups { rows.push((Some(name.clone()), 0)); for _ in items { rows.push((None, pos)); pos += 1; } }
        let ctx = ui.ctx().clone();
        TableBuilder::new(ui).striped(false).resizable(true).sense(Sense::click())
            .column(Column::exact(18.0)).column(Column::exact(24.0)).column(Column::exact(44.0)).column(Column::initial(84.0))
            .column(Column::initial(190.0)).column(Column::initial(150.0)).column(Column::initial(96.0)).column(Column::initial(120.0))
            .columns(Column::exact(40.0), 4).column(Column::remainder())
            .header(18.0, |mut h| for c in ["", "", "id", "sinner", "identity", "이름", "season", "faction", "poses", "icons", "fx", "spine", "traits"] {
                h.col(|ui| { ui.label(caps(c)); });
            })
            .body(|body| body.rows(20.0, rows.len(), |mut row| {
                let (head, p) = rows[row.index()].clone();
                if let Some(h) = head {
                    row.col(|_| {}); row.col(|_| {}); row.col(|_| {});
                    row.col(|ui| { ui.label(RichText::new(h).color(BRASS).family(FontFamily::Monospace)); });
                    return;
                }
                let i = self.pack.identities[order[p]].clone();
                let sel = self.selected.contains(&i.id);
                row.set_selected(sel || self.inspect.as_ref() == Some(&i.id));
                row.col(|ui| { let mut s = sel; if ui.checkbox(&mut s, "").changed() { if s { self.selected.insert(i.id.clone()); } else { self.selected.remove(&i.id); } } });
                row.col(|ui| { if let Some(t) = self.texture(&ctx, &i.thumb, false) { ui.add(egui::Image::new((t.id(), Vec2::splat(18.0))).fit_to_exact_size(Vec2::splat(18.0))); } });
                row.col(|ui| { ui.label(RichText::new(&i.id).family(FontFamily::Monospace).color(DIM)); });
                row.col(|ui| { ui.label(&i.sinner); });
                row.col(|ui| { ui.label(&i.title); });
                row.col(|ui| { ui.label(&i.title_kr); });
                row.col(|ui| { ui.label(RichText::new(self.pack.season_name(i.season)).size(11.0)); });
                row.col(|ui| { ui.label(i.assoc.iter().map(|a| self.pack.label(a, self.kr)).collect::<Vec<_>>().join(", ")); });
                for n in [i.poses, i.icons, i.fx, i.spine] { row.col(|ui| { ui.label(RichText::new(n.to_string()).family(FontFamily::Monospace)); }); }
                row.col(|ui| { ui.label(RichText::new(i.keywords.iter().filter(|k| *k != "SMALL").map(|k| self.pack.label(k, self.kr)).collect::<Vec<_>>().join(" · ")).color(DIM)); });
                if row.response().clicked() { let ui = row.response(); let _ = ui; }
                if row.response().clicked() { self.cursor = p; self.inspect = Some(i.id.clone()); self.clip = 0; self.scrub = None;
                    if ctx.input(|i| i.modifiers.command) { if !self.selected.remove(&i.id) { self.selected.insert(i.id.clone()); } } }
            }));
    }

    fn inspector(&mut self, ui: &mut egui::Ui) {
        let ctx = ui.ctx().clone();
        let Some(id) = self.inspect.clone() else { ui.label(RichText::new("Select an identity").color(DIM)); return; };
        let Some(i) = self.pack.identities.iter().find(|i| i.id == id).cloned() else { return };
        ui.horizontal(|ui| {
            if let Some(t) = self.texture(&ctx, &i.thumb, false) { ui.add(egui::Image::new((t.id(), t.size_vec2())).fit_to_exact_size(Vec2::splat(72.0))); }
            ui.vertical(|ui| {
                ui.label(RichText::new(format!("{}  ·  {}", i.id, self.pack.season_name(i.season))).family(FontFamily::Monospace).color(DIM).size(10.5));
                ui.label(RichText::new(&i.title).family(FontFamily::Name("bold".into())).size(14.0));
                ui.label(RichText::new(&i.title_kr).color(DIM));
                ui.label(RichText::new(format!("{}  {}   rank {}", i.sinner, i.sinner_kr, i.rank)).size(11.5));
            });
        });
        ui.horizontal_wrapped(|ui| for k in i.assoc.iter().chain(i.keywords.iter().filter(|k| *k != "SMALL")) {
            ui.label(RichText::new(format!(" {} ", self.pack.label(k, self.kr))).background_color(RAISED).size(11.0));
        });
        ui.add_space(4.0); rule(ui);
        self.anim(ui, &i);
        ui.add_space(4.0); rule(ui);
        ui.label(caps(&format!("assets   poses {}  icons {}  portraits {}  fx {}  spine {}  other {}", i.poses, i.icons, i.portraits, i.fx, i.spine, i.other)));
        let assets = self.pack.assets.get(&id).cloned().unwrap_or_default();
        egui::ScrollArea::vertical().auto_shrink(false).show(ui, |ui| {
            for kind in ["skill_icons", "poses", "portraits", "fx", "other"] {
                let v: Vec<_> = assets.iter().filter(|a| a.kind == kind).collect();
                if v.is_empty() { continue; }
                ui.label(RichText::new(format!("{kind}  {}", v.len())).family(FontFamily::Monospace).color(if kind == "other" { BLOOD } else { DIM }).size(10.5));
                ui.horizontal_wrapped(|ui| {
                    ui.spacing_mut().item_spacing = Vec2::splat(2.0);
                    for a in v {
                        let (r, resp) = ui.allocate_exact_size(Vec2::splat(46.0), Sense::hover());
                        ui.painter().rect_filled(r, 0.0, checker(r));
                        if let Some(t) = self.texture(&ctx, &a.thumb, false) {
                            let s = t.size_vec2(); let k = (44.0 / s.x).min(44.0 / s.y);
                            ui.painter().image(t.id(), egui::Rect::from_center_size(r.center(), s * k), egui::Rect::from_min_max(egui::pos2(0.0, 0.0), egui::pos2(1.0, 1.0)), Color32::WHITE);
                        }
                        resp.on_hover_text(format!("{}\n{}×{}  {} KB", a.name, a.w, a.h, a.bytes / 1024));
                    }
                });
            }
        });
    }

    fn anim(&mut self, ui: &mut egui::Ui, i: &Identity) {
        let ctx = ui.ctx().clone();
        let clips = self.pack.clips.get(&i.id).cloned().unwrap_or_default();
        if clips.is_empty() { ui.label(RichText::new("no battle clips decoded").color(DIM)); return; }
        self.clip = self.clip.min(clips.len() - 1);
        ui.horizontal(|ui| {
            ui.label(caps("battle"));
            egui::ComboBox::from_id_salt("clip").width(190.0).selected_text(short(&clips[self.clip].0)).show_ui(ui, |ui| {
                for (n, (c, f)) in clips.iter().enumerate() { if ui.selectable_label(self.clip == n, format!("{}  ·{}", short(c), f.len())).clicked() { self.clip = n; self.scrub = None; } }
            });
            if ui.button(if self.playing { "❚❚" } else { "▶" }).clicked() { self.playing = !self.playing; self.t0 = ctx.input(|i| i.time); }
            ui.add(egui::DragValue::new(&mut self.speed).range(0.1..=2.0).speed(0.05).suffix("×"));
        });
        let frames = &clips[self.clip].1;
        let dur = frames.last().map(|f| f.t).unwrap_or(0.0) + 0.15;
        let now = ctx.input(|i| i.time);
        let t = match self.scrub { Some(s) if !self.playing => s * dur, _ => (((now - self.t0) as f32 * self.speed) % dur) };
        let k = frames.iter().rposition(|f| f.t <= t).unwrap_or(0);
        let (rect, _) = ui.allocate_exact_size(Vec2::new(ui.available_width(), 230.0), Sense::hover());
        ui.painter().rect_filled(rect, 0.0, Color32::from_rgb(24, 25, 27));
        let base = rect.center_bottom() - Vec2::new(0.0, 22.0);
        ui.painter().hline(rect.x_range().shrink(10.0), base.y, Stroke::new(1.0, LINE));
        let maxh = frames.iter().map(|f| f.h.max(f.py)).fold(1.0, f32::max);
        let scale = ((rect.height() - 34.0) / maxh).min(1.0);
        let f = &frames[k];
        if let Some(tex) = self.texture(&ctx, &f.sprite, false) {
            let top_left = base - Vec2::new(f.px, f.py) * scale;
            ui.painter().with_clip_rect(rect).image(tex.id(), egui::Rect::from_min_size(top_left, Vec2::new(f.w, f.h) * scale), egui::Rect::from_min_max(egui::pos2(0.0, 0.0), egui::pos2(1.0, 1.0)), Color32::WHITE);
        }
        ui.painter().text(rect.left_top() + Vec2::new(6.0, 4.0), egui::Align2::LEFT_TOP, format!("frame {:>2}/{}  t={:.2}s", k + 1, frames.len(), t), FontId::monospace(10.5), DIM);
        // timeline: one tick per key, filled up to the playhead
        let tl = egui::Rect::from_min_size(rect.left_bottom() + Vec2::new(8.0, -14.0), Vec2::new(rect.width() - 16.0, 8.0));
        for (n, fr) in frames.iter().enumerate() {
            let x = tl.left() + tl.width() * fr.t / dur;
            ui.painter().vline(x, tl.y_range(), Stroke::new(1.0, if n <= k { BRASS } else { LINE }));
        }
        let mut s = t / dur;
        if ui.add(egui::Slider::new(&mut s, 0.0..=1.0).show_value(false)).changed() { self.playing = false; self.scrub = Some(s); }
    }

    fn all_assets(&mut self, ui: &mut egui::Ui) {
        use egui_extras::{Column, TableBuilder};
        ui.horizontal(|ui| {
            if ui.add(egui::TextEdit::singleline(&mut self.all_query).hint_text("filter 270k sprites/textures by name or path").desired_width(360.0)).changed() {
                let q = self.all_query.to_lowercase();
                self.all_hits = self.pack.all.iter().enumerate().filter(|(_, r)| q.is_empty() || r.name.to_lowercase().contains(&q) || r.container.to_lowercase().contains(&q)).map(|(n, _)| n as u32).collect();
            }
            ui.label(RichText::new(format!("{} rows · {} selected", self.all_hits.len(), self.all_sel.len())).color(DIM));
        });
        rule(ui);
        TableBuilder::new(ui).striped(true).resizable(true).sense(Sense::click())
            .column(Column::initial(260.0)).column(Column::exact(70.0)).column(Column::exact(70.0)).column(Column::exact(150.0)).column(Column::remainder())
            .header(18.0, |mut h| for c in ["name", "type", "bundle", "path id", "container"] { h.col(|ui| { ui.label(caps(c)); }); })
            .body(|body| body.rows(18.0, self.all_hits.len(), |mut row| {
                let n = self.all_hits[row.index()];
                let r = &self.pack.all[n as usize];
                row.set_selected(self.all_sel.contains(&n));
                row.col(|ui| { ui.label(&r.name); });
                row.col(|ui| { ui.label(RichText::new(&r.kind).color(DIM)); });
                row.col(|ui| { ui.label(RichText::new(&r.bundle).family(FontFamily::Monospace).color(DIM)); });
                row.col(|ui| { ui.label(RichText::new(&r.pid).family(FontFamily::Monospace).color(DIM)); });
                row.col(|ui| { ui.label(RichText::new(if r.container.is_empty() { "(no path — reached by reference)" } else { &r.container }).color(if r.container.is_empty() { DIM } else { TEXT })); });
                if row.response().clicked() { if !self.all_sel.remove(&n) { self.all_sel.insert(n); } }
            }));
    }

    fn export_panel(&mut self, ui: &mut egui::Ui) {
        let sel: Vec<Identity> = self.pack.identities.iter().filter(|i| self.selected.contains(&i.id)).cloned().collect();
        ui.horizontal(|ui| {
            ui.label(RichText::new("EXPORT").family(FontFamily::Name("bold".into())).color(BRASS));
            let sinners: HashSet<_> = sel.iter().map(|i| &i.sinner).collect();
            let fac: HashSet<_> = sel.iter().flat_map(|i| i.assoc.iter()).collect();
            ui.label(RichText::new(format!("{} identities · {} sinners · {} factions", sel.len(), sinners.len(), fac.len())).color(TEXT));
            ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
                if ui.add_enabled(!sel.is_empty(), egui::Button::new(RichText::new("  EXPORT NOW  ").color(INK)).fill(BRASS)).clicked() {}
                if ui.add_enabled(!sel.is_empty(), egui::Button::new("add to queue")).clicked() {
                    self.queue.push(format!("{} identities → {} ({})", sel.len(), self.out, ["folder", "zip", "tar.gz"][self.fmt]));
                }
                egui::ComboBox::from_id_salt("preset").selected_text("preset: custom").width(150.0).show_ui(ui, |ui| {
                    for p in ["custom", "Everything (archive)", "Sprites only", "StS2 mod kit", "Voice + subtitles"] { let _ = ui.selectable_label(false, p); }
                });
            });
        });
        rule(ui);
        ui.columns(4, |c| {
            c[0].label(caps("contents"));
            egui::Grid::new("kinds").num_columns(2).spacing([10.0, 2.0]).show(&mut c[0], |ui| {
                for (n, k) in KINDS.iter().enumerate() { ui.checkbox(&mut self.kinds[n], *k); if n % 2 == 1 { ui.end_row(); } }
            });
            c[1].label(caps("formats"));
            c[1].checkbox(&mut self.originals, "original files (png, spine .json/.atlas)");
            c[1].checkbox(&mut self.skel, "convert spine → .skel 4.2.11");
            c[1].horizontal(|ui| { ui.label("png"); for (n, t) in ["fast", "balanced", "smallest"].iter().enumerate() { if ui.selectable_label(self.png == n, *t).clicked() { self.png = n; } } });
            c[1].checkbox(&mut self.manifest, "manifest + provenance (json)");
            c[2].label(caps("layout"));
            for (n, t) in ["by asset type / identity", "by sinner / identity / type", "by faction / identity", "by season / sinner", "game's original paths"].iter().enumerate() {
                c[2].radio_value(&mut self.layout, n, *t);
            }
            c[3].label(caps("output"));
            c[3].horizontal(|ui| { for (n, t) in ["folder", "zip", "tar.gz"].iter().enumerate() { if ui.selectable_label(self.fmt == n, *t).clicked() { self.fmt = n; } } });
            c[3].add(egui::TextEdit::singleline(&mut self.out).desired_width(f32::INFINITY));
            let files: usize = sel.iter().map(|i| [i.poses, i.icons, i.portraits, i.fx, i.spine, 0, 0, i.other].iter().zip(self.kinds).filter(|(_, k)| *k).map(|(n, _)| n).sum::<usize>()).sum();
            c[3].label(RichText::new(format!("≈ {files} files · {:.0} MB before compression", files as f32 * 0.21)).family(FontFamily::Monospace).color(DIM).size(11.0));
            let first = sel.first().map(|i| format!("{}/{}_{}/poses/", i.sinner, i.id, i.title.split_whitespace().last().unwrap_or(""))).unwrap_or_default();
            c[3].label(RichText::new(format!("preview: {first}…")).family(FontFamily::Monospace).color(DIM).size(10.5));
        });
    }
}

fn checker(_r: egui::Rect) -> Color32 { Color32::from_rgb(34, 35, 38) }
fn ellipsize(s: &str, n: usize) -> String { if s.chars().count() > n { s.chars().take(n - 1).collect::<String>() + "…" } else { s.into() } }
fn short(c: &str) -> String { c.splitn(2, '_').nth(1).unwrap_or(c).replace('_', " ") }

fn main() -> eframe::Result {
    let opts = eframe::NativeOptions { viewport: egui::ViewportBuilder::default().with_inner_size([1440.0, 900.0]).with_title("limbex — egui prototype"), ..Default::default() };
    eframe::run_native("limbex-egui", opts, Box::new(|cc| Ok(Box::new(App::new(cc)))))
}
