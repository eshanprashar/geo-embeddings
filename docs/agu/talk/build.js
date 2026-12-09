// AGU26 talk decks (#35), both from this one script so they share every number and chart:
//   node build.js            → both decks
//   node build.js master     → agu26_talk.pptx: the full master deck (31 slides)
//   node build.js geoburst   → agu26_geoburst.pptx: the 5-minute GeoBurst talk + backup slides
// Numbers from results/ (poster_table, held_out, stress_fires, fire_year_new, clay_event_responders).
// Speaker notes mark internal references (decisions, issues, results/ paths) as [[...]]; notes() drops them
// from the decks, so they stay traceable here and never reach a public file.
const DECK = process.argv[2];
if (!DECK) {
  const { execFileSync } = require("child_process");
  for (const d of ["master", "geoburst"]) execFileSync(process.execPath, [__filename, d], { stdio: "inherit" });
  return;
}
if (!["master", "geoburst"].includes(DECK)) throw new Error("deck must be master or geoburst, not " + DECK);
const GB = DECK === "geoburst";
const pptxgen = require("pptxgenjs");
const { applyTheme } = require("./apply_theme.js");

const THEME = {
  name: "AGU26",
  headFontFace: "Montserrat ExtraBold",
  bodyFontFace: "Montserrat",
  colors: {
    dk1: "1E3E49", lt1: "FFFFFF", dk2: "582F8C", lt2: "EEF3F5",
    accent1: "49A5DC", accent2: "EF5857", accent3: "582F8C",
    accent4: "7FC347", accent5: "FCDF3E", accent6: "1E3E49",
    hlink: "49A5DC", folHlink: "582F8C",
  },
};
const HEX = { teal: "1E3E49", purple: "582F8C", blue: "49A5DC", yellow: "FCDF3E", green: "7FC347",
  coral: "EF5857", white: "FFFFFF", tint: "EEF3F5", grid: "D5DEE2", ink2: "4A626B" };
// Product colours, fixed across the deck: reference (ΔNDVI) = teal ink.
const PROD = { ndvi: "5E6B70", ae: HEX.blue, tessera: HEX.coral, clay: HEX.purple };
// Fire groups (dashed boxes on the x-axis); never used for products.
const GROUP = { forest: "2F6A20", grass: "C98E0C" };

const pres = new pptxgen();
pres.layout = "LAYOUT_WIDE"; // 13.333 x 7.5
pres.theme = { headFontFace: THEME.headFontFace, bodyFontFace: THEME.bodyFontFace };
pres.title = "Do Earth embeddings see fire?";
pres.author = "Eshan Prashar";
const C = pres.SchemeColor;
const W = 13.333, H = 7.5, M = 0.6;
const SEMI = "Montserrat SemiBold";

// ---------- layouts ----------
// pptxgenjs layouts cannot hold shapes, so the ring motif is drawn as PNGs by motif.py.
const motif = (f) => ({ image: { x: 0, y: 0, w: W, h: H, path: "img/" + f } });
pres.defineSlideMaster({
  title: "DARK_TITLE",
  background: { color: HEX.teal },
  objects: [
    motif("motif_title.png"),
    { placeholder: { options: { name: "title", type: "title", x: M, y: 1.3, w: 7.7, h: 2.85,
      fontFace: THEME.headFontFace, fontSize: 36, color: C.background1, align: "left", valign: "bottom", margin: 0 },
      text: "Title" } },
    { placeholder: { options: { name: "body", type: "body", x: M, y: 4.4, w: 7.7, h: 2.3,
      fontFace: THEME.bodyFontFace, fontSize: 16, color: C.background1, valign: "top", margin: 0 },
      text: "Subtitle" } },
  ],
});

const footer = [
  { image: { x: 0, y: 6.7, w: 1.0, h: 0.8, path: "img/motif_footer.png" } },
  { text: { text: "AGU26 ANNUAL MEETING  |  EMBEDDINGS AND WILDFIRE", options: { x: 1.05, y: 7.01, w: 7.7, h: 0.32,
    fontFace: "Montserrat Bold", fontSize: 9, color: HEX.teal, margin: 0, valign: "middle" } } },
];
pres.defineSlideMaster({
  title: "CONTENT",
  background: { color: HEX.white },
  objects: [
    ...footer,
    { placeholder: { options: { name: "title", type: "title", x: M, y: 0.35, w: W - 2 * M, h: 0.95,
      fontFace: THEME.headFontFace, fontSize: 28, color: C.text1, align: "left", valign: "middle", margin: 0 },
      text: "Title" } },
  ],
  slideNumber: { x: 0.35, y: 6.97, w: 0.4, h: 0.4, fontFace: "Montserrat Bold", fontSize: 10, color: HEX.white, align: "center", valign: "middle" },
});
pres.defineSlideMaster({
  title: "DARK_CLOSE",
  background: { color: HEX.teal },
  objects: [
    motif("motif_close.png"),
    { placeholder: { options: { name: "title", type: "title", x: M, y: 0.55, w: 8.2, h: 1.0,
      fontFace: THEME.headFontFace, fontSize: 32, color: C.background1, align: "left", valign: "middle", margin: 0 },
      text: "Title" } },
  ],
});

// ---------- helpers ----------
// Sections: the master deck names each slide's section; the GeoBurst deck uses its own (Talk, Backup) from the deck order
let CUR = null;
const sec = (name) => (GB ? CUR : name);
function notes(s, text) {
  const clean = text.replace(/\[\[[\s\S]*?\]\]/g, "").replace(/\(\s*\)/g, "").replace(/ {2,}/g, " ").replace(/ ([.,;:)])/g, "$1").trim();
  const left = clean.match(/[Dd]ecisions? \d|#\d{2,3}\b|results\/|(?<![.,\d])\b0\d\d\b|\[\[|\]\]/);
  if (left) throw new Error("internal reference left in speaker notes: '" + left[0] + "' in: …" + clean.slice(Math.max(0, left.index - 60), left.index + 40));
  s.addNotes(clean);
}
function content(title, section) {
  const s = pres.addSlide({ masterName: "CONTENT", sectionTitle: sec(section) });
  s.addText(title, { placeholder: "title" });
  return s;
}
function txt(s, text, o) {
  s.addText(text, Object.assign({ isTextBox: true, fontFace: THEME.bodyFontFace, fontSize: 14, color: HEX.teal,
    margin: 0, valign: "top" }, o));
}
function badge(s, x, y, d, color, label, name) {
  s.addShape(pres.ShapeType.ellipse, { x: x, y: y, w: d, h: d, fill: { color: color }, line: { type: "none" }, objectName: name });
  s.addText(label, { isTextBox: true, x: x, y: y, w: d, h: d, align: "center", valign: "middle", margin: 0,
    fontFace: THEME.headFontFace, fontSize: Math.round(d * 30), color: HEX.white });
}
function card(s, x, y, w, h, name, fill) {
  s.addShape(pres.ShapeType.roundRect, { x: x, y: y, w: w, h: h, rectRadius: 0.12,
    fill: { color: fill || HEX.tint }, line: { type: "none" }, objectName: name });
}
function source(s, text) {
  // Internal references (decision numbers, results/ paths) stay in the code and notes, never on the slide
  text = text.split(" · ").filter(t => !/^Decisions? |^results\/|^#\d/.test(t)).join(" · ");
  if (!text) return;
  txt(s, text, { x: 9.3, y: 6.98, w: 3.45, h: 0.36, fontSize: 8, color: HEX.ink2, align: "right", valign: "middle" });
}
// ---------- the talk's questions: agenda slide + a dark divider before each section ----------
const QS = [
  { sec: "1 · Severity", c: HEX.blue, q: "Does embedding change track burn severity?",
    a: "Yes on forest fires (median r 0.84–0.88), weakly on grass fires. A plain Landsat ΔNDVI tracks it more closely (0.97)." },
  { sec: "2 · Extent", c: HEX.coral, q: "Does it separate burned from unburned ground?",
    a: "Yes, at every fire: median AUC 0.94–0.98 on forest fires and 0.77–0.97 on grass fires, where ΔNDVI drops to about 0.6 at two of three." },
  { sec: "3 · Prediction", c: HEX.green, q: "Trained on five fires, does it predict severity on fires it has never seen?",
    a: "Yes: all four rank the tiles well (r 0.93–0.995). Clay also gets the dNBR values right (R² 0.92–0.99, slope near 1)." },
  { sec: "4 · Beyond an index", c: HEX.purple, q: "Does it add anything a spectral index doesn't?",
    a: "Over greenness, yes: Clay a little on forest fires, all three a lot on grass. Over a shortwave-infrared index (Sentinel-2 ΔNBR), barely; but the dNBR target is itself such an index, so this test leaves little room." },
  { sec: "5 · Timing", c: HEX.yellow, q: "Does when you look matter?",
    a: "Yes. Using the fire-year embedding as “after” lowers r by up to 0.49. For Clay, images from weeks after the fire match the severity maps made then; summer images match MTBS, made a year later." },
  { sec: "6 · Recovery", c: HEX.blue, q: "How fast does a burned forest recover?",
    a: "Slowly. At Camp, six years on, high-severity tiles have closed 38–62% of their 2019 gap. One fire: a first look." },
  { sec: "7 · Tile size", c: HEX.coral, q: "Does tile size change the answer?",
    a: "No. The ranking of the three embeddings holds at 240 m; leads move by at most 0.03." },
  { sec: "8 · Which one?", c: HEX.green, q: "So which one should you use?",
    a: "No single winner. A spectral index where greenness works, embeddings where it fails, Clay when the image date matters." },
];
// Short answers: the Q/A summary (slide 5) and the closing takeaways
const SHORT = [
  "Yes on forest fires (median r 0.84–0.88), weakly on grass. Landsat ΔNDVI tracks it more closely (0.97).",
  "Yes, at every fire: AUC 0.94–0.98 on forest, 0.77–0.97 on grass, where ΔNDVI drops to about 0.6 at two of three.",
  "Yes: all four rank the tiles well (r 0.93–0.995). Clay also gets the dNBR values right (R² 0.92–0.99).",
  "Over greenness, yes: Clay a little (Δr 0.01–0.03). Over a SWIR index, close to the dNBR target itself, nothing adds.",
  "Yes: the fire-year embedding as “after” lowers r by up to 0.49, more than switching models does. Skip the fire year.",
  "Slowly: at Camp, high-severity tiles closed 38–62% of their 2019 gap in six years. One fire.",
  "No: the ranking of the three embeddings holds at 240 m.",
  "No single winner: an index where greenness works, embeddings where it fails, Clay when dates or values matter.",
];
// Takeaways (close slide): no questions beside them, so no yes / no verdicts (same text as the poster's key findings)
const TAKE = [
  "On forest fires, embedding change tracks MTBS severity (median r 0.84–0.88); Landsat ΔNDVI tracks it more closely (0.97).",
  "It separates burned from unburned ground: AUC 0.94–0.98 on forest, 0.77–0.97 on grass, where ΔNDVI drops to about 0.6 at two of three.",
  "On three unseen fires all four rank the tiles well (r 0.93–0.995); Clay also gets the dNBR values right (R² 0.92–0.99).",
  "Clay adds a little over greenness (Δr 0.01–0.03). Over a SWIR index, close to the dNBR target itself, nothing adds.",
  "The fire year's annual embedding as “after” lowers severity r by up to 0.49, more than switching models does. Skip the fire year.",
  "At Camp, high-severity tiles closed 38–62% of their 2019 gap in six years (one fire).",
  "The three embeddings rank the same at 240 m as at 480 m.",
  "An index where greenness works; embeddings where it fails; Clay when image dates or predicted values matter.",
];
function divider(i) {
  if (GB) return CUR;   // the short deck has no question dividers
  const d = QS[i - 1], label = d.sec.split(" · ")[1];
  pres.addSection({ title: d.sec });
  const s = pres.addSlide({ masterName: "DARK_TITLE", sectionTitle: d.sec });
  s.addText("QUESTION " + i + " OF " + QS.length + "   ·   " + label.toUpperCase(), { isTextBox: true, x: M, y: 0.85, w: 8, h: 0.4,
    fontFace: "Montserrat Bold", fontSize: 13, color: HEX.yellow, charSpacing: 2, margin: 0 });
  s.addText(d.q, { placeholder: "title" });
  s.addText([{ text: "Short answer:  ", options: { fontFace: "Montserrat Bold", color: HEX.yellow } }, { text: d.a }], { placeholder: "body" });
  notes(s, "Section divider, question " + i + ": " + d.q + " Short answer: " + d.a);
  return d.sec;
}
// A list item starting with "**" is the slide's main takeaway: drawn bold, the "**" dropped.
const item = (t, last) => {
  const b = t.startsWith("**");
  return { text: b ? t.slice(2) : t, options: Object.assign({ bullet: true, breakLine: !last }, b ? { fontFace: "Montserrat Bold", bold: true } : {}) };
};
const axisFont = { catAxisLabelFontFace: "Montserrat", valAxisLabelFontFace: "Montserrat", legendFontFace: "Montserrat",
  dataLabelFontFace: "Montserrat", titleFontFace: "Montserrat", valAxisTitleFontFace: "Montserrat",
  catAxisLabelColor: HEX.teal, valAxisLabelColor: HEX.ink2, catAxisLabelFontSize: 12, valAxisLabelFontSize: 11,
  legendFontSize: 12, legendColor: HEX.teal, valGridLine: { color: HEX.grid, size: 0.75 }, catGridLine: { style: "none" },
  catAxisLineShow: true, catAxisLineColor: "9AAAB0", valAxisLineShow: false };

// ======================= 1. Title =======================
// (section added by the deck order at the end)
function sTitle() {
  const s = pres.addSlide({ masterName: "DARK_TITLE", sectionTitle: sec("Opening") });
  s.addText("Do Earth embeddings see fire? A comparative analysis of multi-sensor foundation models for wildfire", { placeholder: "title" });
  s.addText([
    { text: "AlphaEarth, TESSERA and Clay against MTBS at ten US fires", options: { fontFace: SEMI, fontSize: 18, breakLine: true } },
    { text: " ", options: { fontSize: 10, breakLine: true } },
    { text: "Eshan Prashar  ·  University of Chicago", options: { fontSize: 15, breakLine: true } },
    { text: "NH52D-02  ·  GeoBurst talk  ·  Fri 11 Dec 2026, 10:35 PST  ·  Moscone Center, 2 South", options: { fontSize: 13, color: HEX.yellow } },
  ], { placeholder: "body" });
  notes(s, GB ? SAY.title : "Title. Abstract 2070739, paper NH52D-02, session NH52D (From Detection to Decision: Environmental and Societal Impacts of Disaster and Conflict in the Era of AI and New Earth Observation IV, GeoBurst), Friday 11 Dec 2026, 10:30–12:00 PST; this talk 10:35–10:40 PST, Moscone Center 2 South, in person. One line: I asked whether general-purpose embeddings of the land surface can map wildfire burn extent and severity, and compared them with a simple vegetation index.");
}

// ======================= 1b. The questions (agenda) =======================
function sAgenda() {
  const s = content("Eight questions", "Opening");
  QS.forEach((d, i) => {
    const col = i < 4 ? 0 : 1, row = i % 4, x = M + col * 6.2, y = 1.35 + row * 1.24, w = 5.93;
    card(s, x, y, w, 1.1, "question " + (i + 1));
    badge(s, x + 0.22, y + 0.3, 0.55, d.c, String(i + 1), "question badge " + (i + 1));
    txt(s, d.sec.split(" · ")[1].toUpperCase(), { x: x + 1.0, y: y + 0.12, w: w - 1.2, h: 0.28, fontFace: "Montserrat Bold", fontSize: 10, color: HEX.ink2, charSpacing: 1 });
    txt(s, d.q, { x: x + 1.0, y: y + 0.4, w: w - 1.2, h: 0.68, fontFace: SEMI, fontSize: 14, valign: "top" });
  });
  txt(s, "Each section opens with its question and a short answer. Throughout, Landsat ΔNDVI, a simple greenness index, is the bar to beat.",
    { x: M, y: 6.33, w: W - 2 * M, h: 0.4, fontSize: 11, color: HEX.ink2 });
  notes(s, "The talk as eight questions. 1–2 training-free (severity, extent); 3–4 trained (prediction on held-out fires; beyond an index); 5 timing (annual year, Clay's dates); 6 recovery (Camp teaser; with 5's Clay slide, the two Camp-only analyses sit together); 7 tile size; 8 which product to use. Context: recent AlphaEarth work (Crennen et al. 2026, prescribed fire) shows embeddings detect fire but leaves severity, transfer to unseen fires, timing and grass open.");
}

// ======================= 2. Glossary =======================
function sGlossary() {
  const s = content("Glossary", "Opening");
  const terms = [
    ["Tile", "Smallest unit of analysis: a 480 m × 480 m square (16 × 16 MTBS pixels). Every product is averaged onto the same tiles."],
    ["Albers", "CONUS Albers Equal Area (EPSG:5070), the map projection MTBS uses. Equal area, so every tile covers the same 0.23 km²."],
    ["MTBS", "Monitoring Trends in Burn Severity: a USGS and US Forest Service program that maps large US fires from Landsat."],
    ["dNBR", "Differenced Normalized Burn Ratio: pre-fire minus post-fire NBR, a near- vs shortwave-infrared index. MTBS's severity measure."],
    ["Severity", "How much a fire changed vegetation and soil. Here: a tile's mean MTBS dNBR."],
    ["NDVI", "Normalized Difference Vegetation Index, a greenness index. ΔNDVI is its drop from pre- to post-fire (Landsat, June–September median)."],
    ["Foundation models", "Models pretrained on huge satellite archives and reused across tasks. AlphaEarth, TESSERA and Clay are three of many."],
    ["Embeddings", "The vector a foundation model gives each place: 64 (AlphaEarth), 128 (TESSERA) or 1,024 (Clay) numbers."],
    ["Cosine distance", "1 − cosine similarity of two embeddings. 0 = unchanged; larger = more change."],
    ["Pre-fire", "The last full year before the fire (a November fire such as Camp: the fire year). Clay: one summer scene in that year."],
    ["Post-fire", "The first full year after the fire. Clay: one summer scene in that year."],
    ["Pearson r", "Correlation from −1 to 1. Here: does more embedding change go with higher dNBR?"],
    ["AUC", "The chance that a burned tile scores higher than an unburned one. 0.5 = chance, 1 = perfect."],
  ];
  const cols = [terms.slice(0, 7), terms.slice(7)];
  cols.forEach((col, c) => {
    const rows = col.map((t, i) => [
      { text: t[0], options: { fontFace: "Montserrat Bold", bold: true, fill: { color: i % 2 ? HEX.white : HEX.tint } } },
      { text: t[1], options: { fill: { color: i % 2 ? HEX.white : HEX.tint } } },
    ]);
    s.addTable(rows, { x: M + c * 6.2, y: 1.4, w: 5.9, colW: [1.55, 4.35], rowH: 0.74,
      fontFace: THEME.bodyFontFace, fontSize: 11.5, color: HEX.teal, valign: "middle", margin: [0.03, 0.1, 0.03, 0.1],
      border: { type: "none" }, objectName: "glossary " + (c + 1) });
  });
  notes(s, "Glossary, ordered so each term can use the ones before it. Tile → Albers (the grid's projection) → MTBS (whose projection and pixels I use) → dNBR (MTBS's measure) → severity (what dNBR stands for) → NDVI (my simple baseline) → foundation models → embeddings → cosine distance (how I compare two embeddings) → pre-fire / post-fire (which two). Pearson r and AUC are the two scores on the results slides.");
}

// ======================= 3. Setup =======================
// (section added by the deck order at the end)
function sWhatIDid() {
  const s = content("What I did", "Setup");
  const steps = [
    ["1", "Ten US fires, 2018–2022", "Camp (2018), Woolsey (2018), Creek (2020), Cameron Peak (2020), Dixie (2021), Schneider Springs (2021), Marshall (2021), Shovel Creek (2021), Hermits Peak (2022), Moose (2022). Seven forest, three grass and shrub."],
    ["2", "Measure embedding change", "For every 480 m tile: the cosine distance between the pre-fire and post-fire embedding, for each of the three models."],
  ];
  steps.forEach((st, i) => {
    const y = 1.4 + i * 1.5;
    badge(s, M, y + 0.05, 0.5, HEX.teal, st[0], "setup step " + st[0]);
    txt(s, st[1], { x: M + 0.7, y: y, w: 6.0, h: 0.4, fontFace: SEMI, fontSize: 15, valign: "middle" });
    txt(s, st[2], { x: M + 0.7, y: y + 0.42, w: 6.0, h: 1.0, fontSize: 11.5, color: HEX.ink2 });
  });
  badge(s, M, 4.45, 0.5, HEX.teal, "3", "setup step 3");
  txt(s, "Test whether embedding change:", { x: M + 0.7, y: 4.4, w: 6.4, h: 0.4, fontFace: SEMI, fontSize: 15, valign: "middle" });
  // the GeoBurst deck keeps the four tests it shows (the two beyond-greenness tests are backup there)
  const tests = [
    ["Tracks severity: ", "correlation with MTBS dNBR inside the perimeter", "correlation with MTBS dNBR"],
    ["Separates burned from unburned: ", "AUC against unburned tiles nearby", "AUC vs nearby unburned tiles"],
    ["Is more than greenness: ", "correlation with Landsat NDVI loss", null],
    ["Works as features: ", "predicts dNBR on fires it never saw (PCA + ridge)", "predicts dNBR on fires it never saw"],
    ["Adds to a simple index: ", "does it improve on Landsat ΔNDVI alone?", null],
    ["Depends on the embedding year: ", "does using the fire year change the answer?", "does the fire year change it?"],
  ].filter(b => !GB || b[2]).map(b => [b[0], GB ? b[2] : b[1]]);
  const dy = GB ? 0.42 : 0.32, bfs = GB ? 12.5 : 11;
  tests.forEach((b, i) => {
    const y = 4.88 + i * dy;
    s.addShape(pres.ShapeType.ellipse, { x: M + 0.75, y: y + (GB ? 0.13 : 0.11), w: 0.09, h: 0.09, fill: { color: HEX.teal }, line: { type: "none" } });
    txt(s, [{ text: b[0], options: { fontFace: SEMI } }, { text: b[1], options: { color: HEX.ink2 } }],
      { x: M + 0.95, y: y, w: 5.8, h: 0.4, fontSize: bfs, valign: "top" });
  });
  const mh = 5.5, mw = mh * 1303 / 1372;
  s.addImage({ path: "img/fire_map.png", x: W - M - mw, y: 1.3, w: mw, h: mh, objectName: "fire map",
    altText: "Map of the western US with the ten fire perimeters: seven forest fires (circles) and three grass and shrub fires (squares)." });
  source(s, "Perimeters: MTBS · states: US Census");
  notes(s, GB ? SAY.setup : "Setup at a glance. Step 3's 'works as features' is the trained test: target MTBS dNBR per tile; predictors the principal components of the embedding's difference vector (post minus pre), ridge regression, trained on the study fires and applied to fires it never saw. The extent test also has a trained version (logistic regression). Landsat ΔNDVI is run beside every test as the reference. 'Adds to a simple index' is the trained beyond-NDVI test [[(decisions 011, 015)]]: index alone vs index + embedding PCs. The last bullet is the fire-year test[[ (decisions 002, 021)]].");
}

// ======================= 4. Key results: the eight questions, short answers =======================
function sShortAnswers() {
  const s = content("Eight questions, short answers", "Setup");
  QS.forEach((d, i) => {
    const col = i < 4 ? 0 : 1, row = i % 4, x = M + col * 6.2, y = 1.3 + row * 1.33, w = 5.93;
    card(s, x, y, w, 1.22, "answer " + (i + 1));
    badge(s, x + 0.2, y + 0.33, 0.55, d.c, String(i + 1), "answer badge " + (i + 1));
    txt(s, [{ text: d.q, options: { fontFace: SEMI, fontSize: 12.5, breakLine: true } },
            { text: SHORT[i], options: { color: HEX.ink2, fontSize: 11 } }],
      { x: x + 0.95, y: y + 0.08, w: w - 1.1, h: 1.06, valign: "middle", paraSpaceAfter: 3 });
  });
  notes(s, "The whole talk on one slide: each question with its short answer (the same answers as the section dividers, shortened).[[ Numbers: seven-fire medians (023) for forest severity and extent; grass fires per fire (019); held-out r (014); slopes (#130); 011/015 and #133 for question 4; 002/021 for timing; 022 for recovery; 018 for tile size.]]");
}

// ======================= 5. Setup details 1/2: products and measures =======================
function sProducts() {
  const s = content("Setup details: three embeddings, two reference measures", "Setup");
  const hdr = ["Product", "Made by", "What it is", "Built from", "Pixel", "Time window"];
  const rows = [
    [PROD.ae, "AlphaEarth", "Google DeepMind", "Embedding, 64 numbers", "Sentinel-1 and -2, Landsat and more", "10 m", "One calendar year"],
    [PROD.tessera, "TESSERA v1.1", "Univ. of Cambridge", "Embedding, 128 numbers", "Sentinel-1 and -2", "10 m", "One calendar year"],
    [PROD.clay, "Clay v1.5", "Clay Foundation", "Embedding, 1,024 numbers", "One Sentinel-2 scene", "80 m patches", "One date I choose (summer)"],
    [HEX.teal, "MTBS dNBR", "USGS · US Forest Service", "Severity label", "Landsat (Sentinel-2 at Woolsey)", "30 m", "Scenes ~1 year apart (extended) or weeks after the fire (initial)"],
    [PROD.ndvi, "Landsat ΔNDVI", "My baseline", "Greenness change", "Landsat 8 and 9", "30 m", "June–September median, same years as the embeddings"],
  ];
  const head = hdr.map(h => ({ text: h, options: { fontFace: "Montserrat Bold", bold: true, color: HEX.white, fill: { color: HEX.teal } } }));
  const body = rows.map((r, i) => r.slice(1).map((c, j) => ({ text: j === 0 ? [{ text: "■  ", options: { color: r[0] } }, { text: c }] : c,
    options: { fill: { color: i === 3 ? "E4EBEE" : (i % 2 ? HEX.white : HEX.tint) }, fontFace: j === 0 ? "Montserrat Bold" : THEME.bodyFontFace, bold: j === 0 } })));
  s.addTable([head].concat(body), { x: M, y: 1.45, w: W - 2 * M, colW: [2.0, 1.95, 2.05, 2.4, 1.2, 2.53], rowH: 0.72,
    fontFace: THEME.bodyFontFace, fontSize: 12, color: HEX.teal, valign: "middle", margin: [0.03, 0.1, 0.03, 0.1], border: { type: "none" }, objectName: "products table" });
  card(s, M, 5.95, W - 2 * M, 0.75, "timing note");
  txt(s, [
    { text: "Why the time window matters  ", options: { fontFace: SEMI } },
    { text: "AlphaEarth and TESSERA summarise a calendar year, so a mid-year fire falls inside one. Clay sees one image, so I pick its dates.", options: { color: HEX.ink2 } },
  ], { x: M + 0.3, y: 5.95, w: W - 2 * M - 0.6, h: 0.75, fontSize: 12.5, valign: "middle" });
  source(s, "Decisions 003, 008, 010");
  notes(s, "The three embeddings and the two measures I compare against. Clay's 80 m patches: 8 × 8 Sentinel-2 pixels of 10 m. Clay's dates[[ (recipe A, decision 003)]]: one clear summer scene in the pre and post year, about a year apart, like MTBS's extended assessment. MTBS extended assessments use summer Landsat scenes about a year apart; initial assessments use scenes close to the fire (Marshall, Woolsey, Shovel Creek). Woolsey's MTBS label is from Sentinel-2 scenes.");
}

// ======================= 6. Setup details 2/2: fires =======================
function sFires() {
  const s = content("Setup details: ten fires", "Setup");
  const hdr = ["Fire", "State", "Ignition", "Main cover", "Share of the year after ignition", "MTBS label", "Role"];
  const rows = [
    ["Camp", "CA", "Nov 2018", "Forest 61%", "15%", "Extended", "Study"],
    ["Creek", "CA", "Sep 2020", "Mixed 56%", "32%", "Extended", "Study"],
    ["Dixie", "CA", "Jul 2021", "Forest 57%", "47%", "Extended", "Study"],
    ["Hermits Peak", "NM", "Apr 2022", "Forest 67%", "74%", "Extended", "Study"],
    ["Cameron Peak", "CO", "Aug 2020", "Forest 58%", "39%", "Extended", "Held out"],
    ["Moose", "ID", "Jul 2022", "Forest 48%", "46%", "Extended", "Held out"],
    ["Schneider Springs", "WA", "Aug 2021", "Forest 80%", "41%", "Extended", "Held out"],
    ["Marshall", "CO", "Dec 2021", "Grass 61%", "0.5%", "Initial", "Study"],
    ["Shovel Creek", "ID", "Jul 2021", "Grass 60%", "49%", "Initial", "Stress test"],
    ["Woolsey", "CA", "Nov 2018", "Grass/open 51%", "15%", "Initial", "Stress test"],
  ];
  const roleColor = { "Study": HEX.blue, "Held out": HEX.purple, "Stress test": HEX.coral };
  const head = hdr.map(h => ({ text: h, options: { bold: true, fontFace: "Montserrat Bold", color: HEX.white, fill: { color: HEX.teal } } }));
  const body = rows.map((r, i) => r.map((c, j) => ({ text: c, options: {
    fill: { color: i % 2 ? HEX.white : HEX.tint },
    color: j === 6 ? roleColor[c] : HEX.teal, bold: j === 0 || j === 6,
    fontFace: j === 0 || j === 6 ? "Montserrat Bold" : THEME.bodyFontFace,
    border: i === 6 ? [{ type: "none" }, { type: "none" }, { pt: 2, color: GROUP.grass }, { type: "none" }] : { type: "none" } } })));
  s.addTable([head].concat(body), { x: M, y: 1.4, w: 8.75, colW: [1.75, 0.65, 1.1, 1.5, 1.5, 1.1, 1.15], rowH: 0.42,
    fontFace: THEME.bodyFontFace, fontSize: 11.5, color: HEX.teal, valign: "middle", margin: [0, 0.08, 0, 0.08],
    border: { type: "none" }, objectName: "fires table" });
  const roles = [
    [HEX.blue, "Study", "Methods built and compared here. Trained models learn from these five."],
    [HEX.purple, "Held out", "Forest fires picked in advance; models trained on the study fires are tested once."],
    [HEX.coral, "Stress test", "Fires where greenness should fail, chosen in advance; one run with rules set beforehand."],
  ];
  roles.forEach((r, i) => {
    const y = 1.4 + i * 1.62;
    card(s, 9.65, y, 3.08, 1.45, "role card " + r[1]);
    s.addShape(pres.ShapeType.ellipse, { x: 9.9, y: y + 0.22, w: 0.3, h: 0.3, fill: { color: r[0] }, line: { type: "none" } });
    txt(s, r[1], { x: 10.3, y: y + 0.17, w: 2.3, h: 0.4, fontFace: SEMI, fontSize: 15, valign: "middle" });
    txt(s, r[2], { x: 9.9, y: y + 0.62, w: 2.7, h: 0.8, fontSize: 11, color: HEX.ink2 });
  });
  txt(s, "Rows 1–7 forest, rows 8–10 grass and shrub (below the line). Cover: share of tiles by summer NDVI. Extended label: Landsat scenes about a year apart. Initial: scenes close to the fire.",
    { x: M, y: 6.15, w: 8.75, h: 0.55, fontSize: 10, color: HEX.ink2 });
  notes(s, "Ten fires. Study five built the methods; held-out three test trained models once[[ (decision 014)]]; stress fires Woolsey and Shovel Creek test the Marshall extent result once[[ (decision 019)]]. 'Share of the year after ignition' matters for annual embeddings: a fire in November leaves only 15% of its calendar year after ignition, so that year's embedding is mostly pre-fire. Marshall's label is an initial assessment; Woolsey and Shovel Creek also have initial labels.");
}

// ======================= 7. Grid =======================
function sGrid() {
  const s = content("From pixels to tiles", "Setup");
  const gw = 6.3, gh = gw * 1020 / 2340;
  s.addImage({ path: "img/grid.png", x: W - M - gw, y: 1.45, w: gw, h: gh, objectName: "Camp grid figure",
    altText: "Camp Fire: every 480 m tile within 2 km of the perimeter, coloured by MTBS severity class, with a zoom on nine edge tiles." });
  txt(s, "Camp Fire: 4,398 tiles within 2 km of the perimeter. Right: nine tiles at the edge, each 16 × 16 MTBS pixels.",
    { x: W - M - gw, y: 1.5 + gh, w: gw, h: 0.5, fontSize: 10.5, color: HEX.ink2 });
  const steps = [
    ["Albers grid", "Tiles sit on MTBS's own Albers projection and 30 m pixel lattice, so one grid covers the whole US."],
    ["Tile = smallest unit", "480 m × 480 m: exactly 16 × 16 MTBS pixels."],
    ["Burned vs control", "Tiles inside the perimeter are burned. A 2 km ring gives controls: at least 480 m outside, never burned by another fire."],
    ["Fetch only what's needed", "Each product is read inside the box around the perimeter and its ring."],
    ["Centre-in rule", "A pixel belongs to the tile its centre falls in; each tile averages its pixels (48 × 48 at 10 m; 6 × 6 Clay patches)."],
    ["One row per tile", "Per tile and year: one mean embedding per model, plus mean ΔNDVI and mean MTBS dNBR."],
  ];
  steps.forEach((st, i) => {
    const y = 1.35 + i * 0.9;
    badge(s, M, y + 0.1, 0.45, [HEX.blue, HEX.coral, HEX.green, HEX.purple, HEX.teal, HEX.blue][i], String(i + 1), "grid step " + (i + 1));
    txt(s, [{ text: st[0] + "  ", options: { fontFace: SEMI, breakLine: true } }, { text: st[1], options: { color: HEX.ink2, fontSize: 11 } }],
      { x: M + 0.65, y: y, w: 5.0, h: 0.85, fontSize: 13, valign: "top" });
  });
  source(s, "Decisions 001, 005, 013");
  notes(s, GB ? SAY.grid : "The grid[[ (decision 001)]]: 480 m tiles on the MTBS pixel lattice in EPSG:5070, corners at 15 + 480·k metres, tile IDs from one national lattice. Every tile within 2 km of the perimeter is kept. Extent controls[[ (decision 013)]]: clean unburned tiles at least 480 m outside the perimeter, not burned by another fire in the window. Each product is fetched over the grid's bounding box; pixels are assigned by centre-in and averaged without weights (it also keeps std, min and max per dimension[[; decision 005]]). Landsat NDVI: 16 × 16 pixels at 30 m; AlphaEarth and TESSERA: 48 × 48 at 10 m; Clay: 6 × 6 patches of 80 m.");
}

// ======================= 8. Forest vs grass summary =======================
// (section added by the deck order at the end)
function sForestGrass() {
  const s = content("Forest fires and grass fires behave differently", "Results");
  s.addShape(pres.ShapeType.roundRect, { x: M, y: 1.3, w: W - 2 * M, h: 0.8, rectRadius: 0.4, fill: { color: HEX.teal }, line: { type: "none" }, objectName: "message" });
  txt(s, "On forest fires, embeddings and ΔNDVI both find the burn and rank its severity. On grass fires, embeddings still find the burn where ΔNDVI misses it, but neither ranks severity well.",
    { x: M + 0.35, y: 1.3, w: W - 2 * M - 0.7, h: 0.8, fontSize: 13.5, color: HEX.white, valign: "middle" });
  // decision 023: seven-fire median, shown beside the four study-fire median
  const med = (v7, v4) => [{ text: v7, options: { fontFace: SEMI, color: HEX.teal } }, { text: "   4 study fires: " + v4, options: { fontSize: 9.5, color: HEX.ink2 } }];
  const inputs = [[PROD.ae, "AlphaEarth"], [PROD.tessera, "TESSERA v1.1"], [PROD.clay, "Clay v1.5"], [PROD.ndvi, "Landsat ΔNDVI"]];
  const forest = {
    sev: [med("0.84", "0.83"), med("0.88", "0.89"), med("0.87", "0.85"), med("0.97", "0.97")],
    ext: [med("0.98", "0.97"), med("0.96", "0.96"), med("0.94", "0.94"), med("0.99", "0.99")],
  };
  const grass = {
    sev: [["0.03", "0.37", "0.58"], ["0.18", "0.01", "0.58"], ["−0.07", "0.36", "0.56"], ["0.12", "0.29", "0.56"]],
    ext: [["0.87", "0.77", "0.97"], ["0.85", "0.81", "0.96"], ["0.77", "0.80", "0.80"], ["0.58", "0.60", "0.91"]],
  };
  const hcell = (t, o) => ({ text: t, options: Object.assign({ fontFace: "Montserrat Bold", bold: true, color: HEX.white, fill: { color: HEX.teal }, align: "center" }, o || {}) });
  const grpRow = (t, col) => [{ text: t, options: { colspan: 7, fontFace: "Montserrat Bold", bold: true, color: HEX.teal, fill: { color: HEX.white }, border: [{ type: "none" }, { type: "none" }, { pt: 1.5, color: col }, { type: "none" }] } }];
  const rows = [
    [hcell("", { align: "left" }), hcell("Severity r (vs MTBS dNBR)", { colspan: 3 }), hcell("Extent AUC (burned vs unburned)", { colspan: 3 })],
    grpRow("FOREST FIRES (7): median over Camp, Creek, Dixie, Hermits Peak, Cameron Peak, Moose, Schneider Springs", GROUP.forest),
  ];
  inputs.forEach((p, i) => rows.push([
    { text: [{ text: "■  ", options: { color: p[0] } }, { text: p[1] }], options: { fontFace: SEMI } },
    { text: forest.sev[i], options: { colspan: 3, align: "center" } },
    { text: forest.ext[i], options: { colspan: 3, align: "center" } },
  ]));
  rows.push(grpRow("GRASS AND SHRUB FIRES (3): fire by fire", GROUP.grass));
  rows.push([{ text: "", options: {} }].concat(["Marshall", "Shovel Creek", "Woolsey", "Marshall", "Shovel Creek", "Woolsey"].map(f => ({ text: f, options: { align: "center", fontSize: 10.5, color: HEX.ink2 } }))));
  inputs.forEach((p, i) => rows.push([
    { text: [{ text: "■  ", options: { color: p[0] } }, { text: p[1] }], options: { fontFace: SEMI } },
  ].concat(grass.sev[i].concat(grass.ext[i]).map(v => ({ text: v, options: { align: "center" } })))));
  s.addTable(rows, { x: M, y: 2.3, w: W - 2 * M, colW: [2.35, 1.6, 1.6, 1.6, 1.65, 1.65, 1.68], rowH: 0.3,
    fontFace: THEME.bodyFontFace, fontSize: 11.5, color: HEX.teal, valign: "middle", margin: [0.02, 0.1, 0.02, 0.1],
    border: { type: "none" }, objectName: "forest vs grass table" });
  txt(s, [
    { text: "Forest: median over the seven forest fires, beside the median over the four study forest fires. Which embedding leads is read fire by fire (next slide), never from a median.", options: { bullet: true, breakLine: true } },
    { text: "Grass and shrub fires are shown one by one and never pooled. Woolsey is chaparral: there ΔNDVI still works (0.91).", options: { bullet: true, breakLine: true } },
    { text: "Severity: Pearson r of the change (cosine distance or ΔNDVI) with tile-mean MTBS dNBR inside the perimeter. Extent: AUC of burned tiles vs unburned tiles in the 2 km ring.", options: { bullet: true } },
  ], { x: M, y: 5.95, w: W - 2 * M, h: 0.8, fontSize: 10, color: HEX.ink2, paraSpaceAfter: 2 });
  source(s, "Decisions 009, 013, 019, 023");
  notes(s, "Summary of the next two slides. Forest medians over the seven large forest fires[[ (decision 023, accepted 4 Dec)]]: severity r AlphaEarth 0.840, TESSERA 0.878, Clay 0.868, ΔNDVI 0.971; extent AUC 0.981, 0.962, 0.945, 0.992. Each within 0.015 of the four-study-fire median. ΔNDVI has the highest median on every metric; product ranking is read per fire[[ (017)]], not from medians. Grass and shrub fires shown individually: Marshall is a study fire with an initial label and too few blocks for a CI; Shovel Creek and Woolsey are stress fires[[ (decision 019)]], never pooled[[ (019, 023)]]. Severity at grass fires is weak for every input: embeddings −0.07 to 0.58, ΔNDVI 0.12 to 0.56. Extent: ΔNDVI fails at Marshall (0.58) and Shovel Creek (0.60), embeddings 0.77 to 0.87 there; at Woolsey ΔNDVI 0.91, so Woolsey did not test the claim.");
}

// ======================= 9 + 10. Severity and extent, every fire =======================
// ---------- every-fire dot charts: the master's severity and extent slides, the GeoBurst forest-vs-grass slide ----------
const FIRE_CATS = ["Camp", "Creek", "Dixie", "Hermits Peak", "Cameron Peak", "Moose", "Schneider Springs", "Marshall", "Shovel Creek", "Woolsey"];
const NF = 7;   // the first seven are forest fires
// training-free severity r and extent AUC per fire: AlphaEarth, TESSERA, Clay (emb) and Landsat ΔNDVI
const SEV = { emb: [
  [0.869, 0.687, 0.840, 0.816, 0.800, 0.935, 0.917, 0.029, 0.368, 0.584],
  [0.916, 0.897, 0.878, 0.817, 0.793, 0.847, 0.914, 0.175, 0.014, 0.582],
  [0.931, 0.858, 0.846, 0.752, 0.868, 0.869, 0.934, -0.066, 0.355, 0.561],
], ndvi: [0.976, 0.980, 0.969, 0.868, 0.954, 0.971, 0.991, 0.118, 0.292, 0.564] };
const EXT = { emb: [
  [0.989, 0.981, 0.957, 0.964, 0.985, 0.972, 0.997, 0.865, 0.772, 0.968],
  [0.968, 0.962, 0.956, 0.913, 0.986, 0.955, 0.966, 0.853, 0.807, 0.958],
  [0.959, 0.942, 0.945, 0.855, 0.974, 0.934, 0.999, 0.774, 0.804, 0.802],
], ndvi: [0.992, 0.992, 0.986, 0.954, 0.996, 0.985, 1.000, 0.584, 0.603, 0.906] };
const SEV_AXIS = { valAxisMinVal: -0.2, valAxisMaxVal: 1.0, valAxisMajorUnit: 0.2, valAxisLabelFormatCode: "0.0" };
const EXT_AXIS = { valAxisMinVal: 0.5, valAxisMaxVal: 1.0, valAxisMajorUnit: 0.1, valAxisLabelFormatCode: "0.0" };
// dashed forest / grass boxes around the category labels under a chart at CH with plot layout LAY
function groupBoxes(s, CH, LAY) {
  const N = FIRE_CATS.length, px = CH.x + LAY.x * CH.w, pw = LAY.w * CH.w, cw = pw / N, yb = CH.y + (LAY.y + LAY.h) * CH.h + 0.04;
  [[0, NF, GROUP.forest, "FOREST FIRES"], [NF, N, GROUP.grass, "GRASS AND SHRUB FIRES"]].forEach(([a, b, col, lab]) => {
    s.addShape(pres.ShapeType.roundRect, { x: px + a * cw + 0.05, y: yb, w: (b - a) * cw - 0.1, h: 0.62, rectRadius: 0.08,
      fill: { type: "none" }, line: { color: col, width: 1.5, dashType: "dash" }, objectName: "group box " + lab });
    txt(s, lab, { x: px + a * cw + 0.05, y: yb + 0.65, w: (b - a) * cw - 0.1, h: 0.25, fontFace: "Montserrat Bold", fontSize: 9.5, color: HEX.teal, align: "center" });
  });
}
function dotChart(s, d, CH, LAY, o, boxes) {
  const cats = FIRE_CATS, emb = d.emb, ndvi = d.ndvi;
  s.addChart([
    { type: pres.ChartType.line, data: [{ name: "Landsat ΔNDVI", labels: cats, values: ndvi }],
      options: { chartColors: [PROD.ndvi], lineSize: 0, lineDataSymbol: "diamond", lineDataSymbolSize: 13, lineDataSymbolLineColor: HEX.white, lineDataSymbolLineSize: 1 } },
    { type: pres.ChartType.line, data: [
      { name: "AlphaEarth", labels: cats, values: emb[0] },
      { name: "TESSERA v1.1", labels: cats, values: emb[1] },
      { name: "Clay v1.5", labels: cats, values: emb[2] }],
      // pptxgenjs 3.12: in a combo, marker fills index chartColors by the series' position in the whole chart
      // (and pick a random colour past the end), so both parts get the full four-colour list
      options: { chartColors: [PROD.ndvi, PROD.ae, PROD.tessera, PROD.clay], lineSize: 0, lineDataSymbol: "circle", lineDataSymbolSize: 11, lineDataSymbolLineColor: HEX.white, lineDataSymbolLineSize: 1 } },
  ], Object.assign({}, axisFont, CH, { layout: LAY, catAxisLabelFontSize: 10, showLegend: true, legendPos: "t",
    valAxisTitleFontSize: 11, valAxisTitleColor: HEX.ink2, showValAxisTitle: true }, o));
  if (boxes !== false) groupBoxes(s, CH, LAY);
}
function sSevExt() {
  const PW = 3.3, CH = { x: M, y: 1.3, w: W - 2 * M - PW - 0.2, h: 4.15 };
  const LAY = { x: 0.07, y: 0.12, w: 0.92, h: 0.66 };
  // "Likely why" panel: hypotheses, labelled as such, beside each chart
  function whyPanel(s, items) {
    const x = W - M - PW, y = 1.3, h = 4.5;
    card(s, x, y, PW, h, "likely why");
    txt(s, [{ text: "LIKELY WHY ", options: { fontFace: "Montserrat Bold" } }, { text: "(hypotheses based on research)", options: { color: HEX.ink2 } }],
      { x: x + 0.2, y: y + 0.14, w: PW - 0.4, h: 0.3, fontSize: 10.5 });
    const runs = [];
    items.forEach((it, i) => {
      runs.push({ text: it[0], options: { fontFace: SEMI, breakLine: true } });
      runs.push({ text: it[1], options: { color: HEX.ink2, breakLine: i < items.length - 1 } });
    });
    txt(s, runs, { x: x + 0.2, y: y + 0.5, w: PW - 0.4, h: h - 0.6, fontSize: 10.5, paraSpaceAfter: 4 });
  }
  function bullets(s, items) {
    txt(s, items.map((t, i) => item(t, i === items.length - 1)),
      { x: M, y: 5.95, w: W - 2 * M, h: 0.85, fontSize: 11.5, paraSpaceAfter: 2 });
  }

  // ---- Severity
  const s1 = content("Severity: strong on forest fires, weak on grass fires", divider(1));
  dotChart(s1, SEV, CH, LAY, Object.assign({ objectName: "severity r chart", valAxisTitle: "Severity r (change vs MTBS dNBR)" }, SEV_AXIS));
  bullets(s1, [
    "**Forest fires: every embedding tracks severity (r 0.69–0.94), but Landsat ΔNDVI tracks it more closely (0.87–0.99). The leader changes from fire to fire: AlphaEarth is lowest at Creek and highest at Moose.",
    "Grass and shrub fires: no input ranks severity well (embeddings −0.07 to 0.58; ΔNDVI 0.12–0.56).",
    "Pearson r inside the perimeter; forest 95% CIs ±0.01–0.07.",
  ]);
  whyPanel(s1, [
    ["Little to rank", "Inside Marshall and Shovel Creek, dNBR barely varies (SD 47 and 90, vs 155–206 on forest fires): almost all low or moderate."],
    ["Label and images at different times", "MTBS mapped all three grass fires from scenes close to the fire (initial assessment); my images are summers a year or more later. At Marshall even ΔNDVI on the label's own March scenes fails (r −0.29): the grass was dormant. Clay images from weeks after the Camp Fire also track severity the wrong way on grass."],
    ["Homes, not plants", "Marshall destroyed about 1,000 homes; dNBR measures burnt vegetation."],
  ]);
  source(s1, "Decisions 009, 011, 017, 019, 020, 023");
  notes(s1, "Training-free severity: Pearson r of cosine distance (embeddings) or NDVI loss (ΔNDVI) against tile-mean MTBS dNBR, inside the perimeter, on one shared tile set per fire. Forest: 0.69 (AlphaEarth, Creek) to 0.94. Ranking: at the study fires TESSERA or Clay led AlphaEarth, by up to 0.21 at Creek; at the held-out fires the lead did not carry over ([[decision 017: ]]ties at Cameron Peak and Schneider Springs, AlphaEarth led at Moose). Grass: Marshall r 0.03, 0.18, −0.07 (no CI, 4 blocks); Shovel Creek 0.37, 0.01, 0.36, ΔNDVI 0.29; Woolsey 0.58, 0.58, 0.56, ΔNDVI 0.56 (stress-test run: severity reported, not read[[; decision 019]]). Initial MTBS labels at all three grass fires. dNBR spread inside the perimeter (SD of tile means): Marshall 47, Shovel Creek 90, Woolsey 156; forest fires 155 (Hermits Peak) to 206 (Dixie); high-severity share 0–2% at grass fires vs 10–24% at forest fires. Hypotheses on the panel are untested, except the label-timing one for ΔNDVI at Marshall (appendix)[[; #118]]. ΔNDVI r (training-free[[, 011 Q1]]): Camp 0.976, Creek 0.980, Dixie 0.969, Hermits Peak 0.868, Marshall 0.118; held out ([[decision 023, ]]one run on 4 Dec, same tiles minus those without NDVI): Cameron Peak 0.954 [0.941, 0.964] on 3,356 of 3,607 tiles (251 lack NDVI; 2–3 clear Landsat observations per pixel), Moose 0.971 [0.960, 0.977], Schneider Springs 0.991 [0.989, 0.993].");

  // ---- Extent
  const s2 = content("Extent: embeddings find the burn on every fire", divider(2));
  dotChart(s2, EXT, CH, LAY, Object.assign({ objectName: "extent AUC chart", valAxisTitle: "Extent AUC (0.5 = chance)" }, EXT_AXIS));
  bullets(s2, [
    "Forest fires: embeddings AUC 0.86–1.00; Landsat ΔNDVI 0.95–1.00, as good or better.",
    "**Grass fires: ΔNDVI 0.58 at Marshall and 0.60 at Shovel Creek; embeddings 0.77–0.87 there. Shovel Creek was tested once with rules set in advance: all three beat ΔNDVI, by 0.17–0.20.",
    "Woolsey did not test the claim (ΔNDVI 0.91). AUC: burned tiles vs unburned tiles in the 2 km ring; 0.5 = chance.",
  ]);
  whyPanel(s2, [
    ["Grass greens up, or was never green", "By the next summer burned grass is about as green as before. Marshall burned in December on dormant grass: even the label's March scenes show no greenness loss."],
    ["Embeddings see more than greenness", "AlphaEarth and TESSERA summarise the whole year's seasonal cycle and add radar. Burned grass and sagebrush is green again but different: sagebrush does not resprout, green-up timing shifts, and at Marshall homes were lost."],
    ["Woolsey fits too", "Chaparral takes years to regrow, so ΔNDVI still finds the burn (0.91)."],
  ]);
  source(s2, "Decisions 013, 017, 019");
  notes(s2, "Training-free extent: AUC of cosine distance (embeddings) or NDVI loss (ΔNDVI), burned tiles (at least half burned) vs clean unburned controls in the 2 km ring. Forest: every input above 0.85; the index matches or beats every embedding at every forest fire except AlphaEarth at Hermits Peak (0.964 vs 0.954). Marshall: ΔNDVI 0.584, embeddings 0.77 to 0.87; no CI (8 blocks). Shovel Creek: pre-registered stress test[[ (decision 019)]]; ΔNDVI 0.603 is in the 'partial' band, so it is a partial test; D = AUC(product) − AUC(ΔNDVI) = +0.169 AlphaEarth, +0.204 TESSERA, +0.201 Clay, all CIs above 0: agrees. Woolsey: ΔNDVI 0.906, did not test the claim; Clay's 0.80 there is unexplained. The 'likely why' panel is hypotheses only, none tested: grass green-up within a season (ΔNDVI blind by the next summer); embeddings carry the seasonal cycle, radar and 10 m texture (shrub loss, green-up timing, structure loss at Marshall); Woolsey's chaparral regrows slowly. Clay (no radar) still beats ΔNDVI at Marshall and Shovel Creek.");
}

// ======================= 11. Predicting a new fire =======================
// Layout rule (round 2): title · setup left · visual right · takeaways along the bottom
function setupBlock(s, x, y, w, paras, h, fs) {
  txt(s, "SETUP", { x: x, y: y, w: w, h: 0.3, fontFace: "Montserrat Bold", fontSize: 10.5, color: HEX.ink2, charSpacing: 1 });
  txt(s, paras.map((p, i) => ({ text: p, options: { breakLine: i < paras.length - 1 } })),
    { x: x, y: y + 0.32, w: w, h: h || 1.3, fontSize: fs || 12, paraSpaceAfter: 5 });
}
function takeaways(s, items, y) {
  const y0 = y || 5.72;
  card(s, M, y0, W - 2 * M, 6.82 - y0, "takeaways");
  txt(s, items.map((t, i) => item(t, i === items.length - 1)),
    { x: M + 0.25, y: y0 + 0.08, w: W - 2 * M - 0.5, h: 6.82 - y0 - 0.16, fontSize: 11.5, paraSpaceAfter: 3, valign: "middle" });
}
function sUnseen() {
  const s = content("Embeddings predict severity on unseen fires; ΔNDVI matches all but Clay", divider(3));
  const LW = 6.35;
  setupBlock(s, M, 1.3, LW, [
    "Target: MTBS dNBR per tile. Predictors: each embedding's change (post − pre) → principal components → ridge regression; or Landsat ΔNDVI alone.",
    "Trained on the five study fires, then scored once on each held-out fire.",
  ], 1.2);
  const prods = ["AlphaEarth", "TESSERA", "Clay", "ΔNDVI"];
  const colW = [1.95, 1.1, 1.1, 1.05, 1.15];
  const r = [["Cameron Peak", "0.926", "0.959", "0.987", "0.953"], ["Moose", "0.978", "0.959", "0.991", "0.971"], ["Schneider Springs", "0.978", "0.969", "0.995", "0.991"]];
  const r2 = [["Cameron Peak", "0.81", "0.81", "0.92", "0.85"], ["Moose", "0.84", "0.78", "0.97", "0.82"], ["Schneider Springs", "0.91", "0.82", "0.99", "0.94"]];
  const prodCol = [PROD.ae, PROD.tessera, PROD.clay, PROD.ndvi];
  const head = [{ text: "Held-out fire", options: { fontFace: "Montserrat Bold", bold: true, color: HEX.white, fill: { color: HEX.teal } } }]
    .concat(prods.map((p, j) => ({ text: p,
      options: { fontFace: "Montserrat Bold", bold: true, color: HEX.white, fill: { color: HEX.teal }, align: "center" } })));
  const sub = (t) => [{ text: t, options: { colspan: 5, fontFace: SEMI, color: HEX.teal, fill: { color: HEX.white },
    border: [{ type: "none" }, { type: "none" }, { pt: 1, color: HEX.grid }, { type: "none" }] } }];
  const body = (rows) => rows.map((row, i) => row.map((c, j) => ({ text: c, options: { fill: { color: i % 2 ? HEX.white : HEX.tint },
    align: j ? "center" : "left", fontFace: j === 0 ? SEMI : THEME.bodyFontFace } })));
  const TY = 2.75, RH = 0.3;
  s.addTable([head, sub("r: ranks the tiles")].concat(body(r), [sub("R²: gets the dNBR values right")], body(r2)),
    { x: M, y: TY, w: LW, colW: colW, rowH: RH, fontFace: THEME.bodyFontFace, fontSize: 11.5, color: HEX.teal, valign: "middle",
      margin: [0, 0.08, 0, 0.08], border: { type: "none" }, objectName: "held-out r and R2 table" });
  // Clay is highest at every held-out fire on both measures: dashed green box around its column
  const cx = M + colW[0] + colW[1] + colW[2];
  s.addShape(pres.ShapeType.rect, { x: cx + 0.02, y: TY - 0.04, w: colW[3] - 0.04, h: RH * 9 + 0.08,
    fill: { type: "none" }, line: { color: HEX.green, width: 2, dashType: "dash" }, objectName: "Clay highest box" });
  // Right: predicted vs observed dNBR at Moose (held out), ΔNDVI | Clay (#130, scatter.py)
  const RX = 7.25, RW = W - M - RX, IH = RW * 3.35 / 5.9;
  txt(s, "Moose (held out): predicted vs observed dNBR", { x: RX, y: 1.3, w: RW, h: 0.35, fontFace: SEMI, fontSize: 13 });
  txt(s, "Same 2,427 tiles. Dashed: the 1 : 1 line. Solid: the fitted line; slope below 1 means squeezed.", { x: RX, y: 1.65, w: RW, h: 0.5, fontSize: 10.5, color: HEX.ink2 });
  s.addImage({ path: "img/scatter_moose_fire.png", x: RX, y: 2.2, w: RW, h: IH, objectName: "Moose predicted vs observed scatter",
    altText: "Moose Fire, held out: predicted vs observed MTBS dNBR per tile. Landsat ΔNDVI: slope 0.67, R² 0.82, predictions squeezed toward the middle. Clay: slope 0.97, R² 0.97, along the 1:1 line." });
  takeaways(s, [
    "Ranking (r): all four rank the tiles about equally well (0.93–0.995). Landsat ΔNDVI is level with AlphaEarth and TESSERA; Clay is highest on every fire (next slide: why).",
    "**Values (R²): only Clay's predictions follow the 1 : 1 line (slope 0.96–0.99). ΔNDVI, AlphaEarth and TESSERA are squeezed toward the middle (0.62–0.78): high severity under-predicted, low over-predicted. That squeeze is most of the R² gap.",
    "Which of AlphaEarth and TESSERA leads changes from fire to fire.",
  ]);
  source(s, "Decisions 004, 014, 017 · results/held_out, held_out_predictions");
  notes(s, "Held-out trained severity ([[decision 014, ]]run once on 23 Nov). Target MTBS dNBR; predictors: StandardScaler, PCA of the difference vector (post minus pre tile means: 64 AlphaEarth, 128 TESSERA, 1,024 Clay), ridge; or ΔNDVI alone. Penalty from an inner CV that leaves one training fire out. r: AlphaEarth 0.926/0.978/0.978, TESSERA 0.959/0.959/0.969, Clay 0.987/0.991/0.995, ΔNDVI 0.953/0.971/0.991 (Cameron Peak/Moose/Schneider Springs). R²: 0.81/0.84/0.91, 0.81/0.78/0.82, 0.92/0.97/0.99, 0.85/0.82/0.94. RMSE (dNBR units): Clay 66/38/25, ΔNDVI 90/94/59; one MTBS severity class spans about 170 units. Scatter (a predictions-only refit that reproduced every held-out score to 1e-14[[; #130, approved 4 Dec]]): OLS slope of predicted on observed, k = all, shared tiles. Cameron Peak / Moose / Schneider Springs: AlphaEarth 0.65/0.68/0.76, TESSERA 0.63/0.62/0.70, Clay 0.99/0.97/0.96, ΔNDVI 0.69/0.67/0.78. Moose shown: ΔNDVI and Clay on the same 2,427 tiles, largest R² gap.");
}

// ======================= 10b. More than greenness =======================
function sGreenness() {
  const s = content("Embedding change is largely, but not only, greenness", divider(4));
  const LW = 5.1;
  setupBlock(s, M, 1.3, LW, [
    "Question: how much of an embedding's change is just greenness loss? No training; the same tiles as the severity slide.",
    "For each tile inside the perimeter: d = cosine distance (the embedding's change), g = Landsat NDVI loss.",
    "Fit one straight line across the tiles:  d = a + b·g + e.",
    "r² = 1 − Σe² / Σ(d − mean d)²: the share of the variation in d the line explains. For a straight line, it is the squared correlation of d and g.",
    "Plotted: 1 − r², the share greenness does not explain. 0% = the change is only greenness; higher = more beyond greenness (or noise).",
  ], 4.1);
  const cats = ["Camp", "Creek", "Dixie", "Hermits Peak", "Marshall"];
  const rest = (v) => v.map(x => Math.round((1 - x * x) * 10000) / 10000);   // 1 − r²
  const CX = M + LW + 0.35;
  s.addChart(pres.ChartType.bar, [
    { name: "AlphaEarth", labels: cats, values: rest([0.855, 0.693, 0.837, 0.791, 0.127]) },
    { name: "TESSERA v1.1", labels: cats, values: rest([0.904, 0.912, 0.901, 0.796, 0.037]) },
    { name: "Clay v1.5", labels: cats, values: rest([0.902, 0.871, 0.842, 0.824, 0.524]) },
  ], Object.assign({}, axisFont, {
    x: CX, y: 1.3, w: W - M - CX, h: 3.9, barDir: "col", barGrouping: "clustered", barGapWidthPct: 60, barOverlapPct: -5,
    objectName: "beyond greenness chart", chartColors: [PROD.ae, PROD.tessera, PROD.clay], catAxisLabelPos: "low",
    valAxisMinVal: 0, valAxisMaxVal: 1, valAxisMajorUnit: 0.2, valAxisLabelFormatCode: "0%",
    showValue: true, dataLabelPosition: "outEnd", dataLabelFormatCode: "0%", dataLabelFontSize: 9, dataLabelColor: HEX.teal,
    showValAxisTitle: true, valAxisTitle: "Change not explained by NDVI loss (1 − r²)", valAxisTitleFontSize: 11, valAxisTitleColor: HEX.ink2,
    showLegend: true, legendPos: "t", legendFontSize: 11,
  }));
  txt(s, "Study fires. Marshall (grass): 104 tiles, too few for a confidence interval.",
    { x: CX, y: 5.22, w: W - M - CX, h: 0.3, fontSize: 10, color: HEX.ink2 });
  takeaways(s, [
    "**Forest fires: 17–52% of each embedding's change is not greenness loss. Largely greenness, but not only.",
    "Marshall (grass): 73–100% is not greenness. The embeddings change for other reasons there, which fits them still finding a burn that ΔNDVI misses.",
    "The unexplained share includes noise, so it is an upper bound. And in California, NDVI loss is itself almost dNBR (r 0.97–0.98), so the trained test (next slide) is the sharper one.",
  ], 5.6);
  source(s, "Decision 011 · results/beyond_ndvi");
  notes(s, "Untrained part of the beyond-NDVI test[[ Q1; (decision 011; Clay rows from #69)]]. Pearson r of cosine distance (pre → post, primary pair) with NDVI loss (= −ΔNDVI), inside the perimeter, the shared tile set with NDVI[[ (009)]]; 95% block-bootstrap CIs. r: AlphaEarth Camp 0.855, Creek 0.693, Dixie 0.837, Hermits Peak 0.791, Marshall 0.127; TESSERA 0.904, 0.912, 0.901, 0.796, 0.037; Clay 0.902, 0.871, 0.842, 0.824, 0.524. Plotted 1 − r² (r² of a least-squares line equals the squared Pearson r). Cosine distance tracks NDVI loss about as well as it tracks dNBR (within 0.03 at every large fire). The change-vector length ‖d‖ gives similar r except TESSERA at Camp (0.64). Marshall: 4 blocks, no CI. Not run on the held-out or stress fires.");
}

// ======================= 12. Beyond an index: trained =======================
function sBeyond() {
  const s = content("Beyond an index: the answer depends on which index", "4 · Beyond an index");
  const LW = 4.75;
  setupBlock(s, M, 1.3, LW, [
    "Target: MTBS dNBR per tile. Trained on four study fires, scored on the fifth (leave one fire out), ridge regression:",
    "Model A:  dNBR ~ index",
    "Model B:  dNBR ~ index + PCs of the embedding's change",
    "Gain Δr = r(B) − r(A). Above 0: the embedding adds something the index lacks.",
    "Two indices. Landsat ΔNDVI: red and near-infrared, June–September median. Sentinel-2 ΔNBR: near- and shortwave infrared (SWIR), like the dNBR label.",
    "Images: Clay and Sentinel-2 ΔNBR use the same single clear summer scene per year (within 30 days of MTBS's scene date), as in every Clay result. AlphaEarth and TESSERA: calendar years.",
  ], 4.05);
  const cats = ["Camp", "Creek", "Dixie", "Hermits Peak"];
  const CX = M + LW + 0.3, GW = (W - M - CX - 0.15) / 2;
  const panel = (x, title, vals, legend) => s.addChart(pres.ChartType.bar, [
    { name: "AlphaEarth", labels: cats, values: vals[0] },
    { name: "TESSERA v1.1", labels: cats, values: vals[1] },
    { name: "Clay v1.5", labels: cats, values: vals[2] },
  ], Object.assign({}, axisFont, {
    x: x, y: 1.3, w: GW, h: 3.55, barDir: "col", barGrouping: "clustered", barGapWidthPct: 55, barOverlapPct: -5,
    objectName: "gain chart " + title, chartColors: [PROD.ae, PROD.tessera, PROD.clay], catAxisLabelPos: "low", catAxisLabelFontSize: 10,
    valAxisMinVal: -0.04, valAxisMaxVal: 0.08, valAxisMajorUnit: 0.02, valAxisLabelFormatCode: "+0.00;-0.00;0",
    showTitle: true, title: title, titleFontSize: 12, titleColor: HEX.teal,
    showValAxisTitle: legend, valAxisTitle: "Gain in r (Δr)", valAxisTitleFontSize: 11, valAxisTitleColor: HEX.ink2,
    showLegend: legend, legendPos: "b", legendFontSize: 10,
  }));
  // one tile set for both panels: the Sentinel-2 (s2a) reduced set of decision 015
  panel(CX, "Over Landsat ΔNDVI (greenness)", [
    [-0.0075, -0.0246, 0.0003, 0.0128], [-0.0021, -0.0143, -0.0045, 0.0652], [0.0184, 0.0093, 0.0190, 0.0322]], true);
  panel(CX + GW + 0.15, "Over Sentinel-2 ΔNBR (with SWIR)", [
    [-0.0214, -0.0096, -0.0307, -0.0011], [-0.0209, -0.0174, -0.0077, -0.0021], [-0.0030, -0.0042, -0.0073, -0.0362]], true);
  txt(s, "Forest study fires, the same tiles in both panels. Marshall (grass, 104 tiles, no CI) AlphaEarth / TESSERA / Clay: over ΔNDVI +0.36 / +0.53 / +0.61; over S2 ΔNBR −0.03 / +0.04 / +0.07.",
    { x: CX, y: 4.9, w: W - M - CX, h: 0.48, fontSize: 9.5, color: HEX.ink2 });
  takeaways(s, [
    "**Over greenness, Clay adds; over a SWIR index, nothing does. Clay gains over Landsat ΔNDVI at all four forest fires (by 0.01–0.03, CIs above 0) and at none over S2 ΔNBR.",
    "A narrow test: the target, MTBS dNBR, is itself a SWIR index, which leaves an embedding little room. To measure what an embedding adds beyond its imagery, I next need targets not built from the same bands: field-plot severity (CBI), building damage, recovery in later years.",
    "AlphaEarth and TESSERA also take in Sentinel-2 SWIR, yet add little or nothing even over ΔNDVI (TESSERA at Hermits Peak, +0.07, is the exception). Hypothesis: a yearly summary blurs the post-fire signal that one well-timed image keeps." + (GB ? "" : " Next: timing."),
  ], 5.45);
  source(s, "Decisions 011, 015 · results/beyond_ndvi_s2a_landsat, beyond_ndvi_s2a_nbr");
  notes(s, "Beyond the index[[ (decisions 011, 015)]]. Target: MTBS dNBR. Model A: the index alone; model B: the index plus the principal components (k = all) of the embedding's difference vector (post − pre tile means). Ridge regression, penalty from an inner CV that leaves one training fire out; scored leave-one-fire-out; Δr = r(B) − r(A) with paired block-bootstrap CIs. Both panels on the reduced tile set (tiles with Sentinel-2 same-scene indices)[[ (015)]]; Landsat ΔNDVI rerun on that set (within 0.001 of the full-set values)[[ results/beyond_ndvi_s2a_landsat]]. Over Landsat ΔNDVI: Clay +0.018 [+0.013, +0.026] Camp, +0.009 Creek, +0.019 Dixie, +0.032 Hermits Peak, all CIs above 0; AlphaEarth −0.025 to +0.013; TESSERA −0.014 to +0.065 (Hermits Peak, CI above 0). Over S2 ΔNBR: every product ≤ 0 at every forest fire. Sentinel-2 ΔNDVI (same scenes, red + NIR) behaves like Landsat ΔNDVI for Clay (+0.002 to +0.033), not shown. Held out: Clay +0.033 Cameron Peak, +0.023 Moose, +0.004 Schneider Springs over Landsat ΔNDVI; −0.000, −0.003, −0.001 over S2 ΔNBR. Images: Clay's images[[ (recipe A, decision 003)]]: one ≥ 95%-clear Sentinel-2 scene per year within ±30 days of a target date set from MTBS's scene day-of-year, pre and post within 30 days of each other; the same scenes feed severity, extent, the trained models and the Sentinel-2 indices. Marshall: 4 blocks, no CI; MTBS initial assessment from March scenes vs Clay's July. Extent against S2 ΔNBR [[(#133, talk only)]]: Marshall S2 ΔNBR 0.769, S2 ΔNDVI 0.695, Landsat ΔNDVI 0.584; AlphaEarth 0.865, TESSERA 0.853, Clay 0.773; forest fires every index ≥ 0.95.");
}

// ======================= 13. Timing: the year of an annual embedding =======================
// Moose timeline for the fire-year slides: the two pairs as arrows over 2021–2023 (x, w: the column; ty: the line's y)
function timeline(s, x, w, ty) {
  // one line, ticks at 1 January, the after-ignition part of 2022 in coral, the two pairs as arrows
  const tx0 = x + 0.15, tw = w - 0.5, yw = tw / 3, mid = (i) => tx0 + (i + 0.5) * yw;
  s.addShape(pres.ShapeType.line, { x: tx0, y: ty, w: tw, h: 0, line: { color: HEX.ink2, width: 1.5 } });
  s.addShape(pres.ShapeType.line, { x: tx0 + yw * 1.54, y: ty, w: yw * 0.46, h: 0, line: { color: HEX.coral, width: 5 }, objectName: "after-ignition share" });
  for (let i = 0; i <= 3; i++) s.addShape(pres.ShapeType.line, { x: tx0 + i * yw, y: ty - 0.1, w: 0, h: 0.2, line: { color: HEX.ink2, width: 1.25 } });
  ["2021", "2022", "2023"].forEach((yr, i) => txt(s, yr, { x: tx0 + i * yw, y: ty + 0.08, w: yw, h: 0.25, fontFace: SEMI, fontSize: 11, align: "center" }));
  s.addShape(pres.ShapeType.ellipse, { x: tx0 + yw * 1.54 - 0.07, y: ty - 0.07, w: 0.14, h: 0.14, fill: { color: HEX.coral }, line: { color: HEX.white, width: 1 } });
  txt(s, "fire, July", { x: tx0 + yw * 1.54 - 0.45, y: ty + 0.3, w: 0.9, h: 0.22, fontSize: 9.5, color: HEX.coral, align: "center" });
  const arrow = (i0, i1, y, col, label) => {
    s.addShape(pres.ShapeType.line, { x: mid(i0), y: y, w: mid(i1) - mid(i0), h: 0, line: { color: col, width: 2, endArrowType: "triangle" } });
    s.addShape(pres.ShapeType.ellipse, { x: mid(i0) - 0.04, y: y - 0.04, w: 0.08, h: 0.08, fill: { color: col }, line: { type: "none" } });
    txt(s, label, { x: mid(i1) + 0.08, y: y - 0.12, w: 2.2, h: 0.24, fontSize: 9.5, color: col, fontFace: SEMI, valign: "middle" });
  };
  arrow(0, 2, ty - 0.62, HEX.teal, "r₂: my pair");
  arrow(0, 1, ty - 0.32, HEX.coral, "r₁: fire year as “after”");
}
// Δr per forest fire with the fire year as “after” (chart from x = CX to the right margin, top at top)
function fireYearChart(s, CX, top) {
  // Δr per forest fire, ordered by share after ignition; two-line labels drawn under the plot
  const fires = [["Camp", "15%"], ["Creek", "32%"], ["Cameron Peak", "39%"], ["Schneider Springs", "41%"], ["Moose", "46%"], ["Dixie", "47%"], ["Hermits Peak", "74%"]];
  const cats = fires.map(f => f[0]);
  const CH = { x: CX, y: top, w: W - M - CX, h: 3.65 }, LAY = { x: 0.12, y: 0.13, w: 0.86, h: 0.75 };
  s.addChart(pres.ChartType.line, [
    { name: "AlphaEarth", labels: cats, values: [-0.491, 0.045, -0.402, -0.374, -0.343, 0.005, -0.103] },
    { name: "TESSERA v1.1", labels: cats, values: [-0.450, -0.198, -0.287, -0.201, -0.358, -0.311, -0.061] },
  ], Object.assign({}, axisFont, CH, { layout: LAY, objectName: "fire-year after chart", chartColors: [PROD.ae, PROD.tessera],
    lineSize: 0, lineDataSymbol: "circle", lineDataSymbolSize: 11, lineDataSymbolLineColor: HEX.white, lineDataSymbolLineSize: 1,
    valAxisMinVal: -0.6, valAxisMaxVal: 0.2, valAxisMajorUnit: 0.2, valAxisLabelFormatCode: "0.0", catAxisLabelPos: "low",
    catAxisLabelColor: HEX.white, catAxisLabelFontSize: 6, showLegend: true, legendPos: "t", legendFontSize: 11,
    showValAxisTitle: true, valAxisTitle: "Δr, fire year as “after”", valAxisTitleFontSize: 11, valAxisTitleColor: HEX.ink2 }));
  const px = CH.x + LAY.x * CH.w, cw = LAY.w * CH.w / fires.length, ly = CH.y + (LAY.y + LAY.h) * CH.h + 0.08;
  fires.forEach((f, i) => txt(s, [{ text: f[0], options: { breakLine: true } }, { text: "(" + f[1] + ")", options: { color: HEX.ink2, fontSize: 9.5 } }],
    { x: px + i * cw, y: ly, w: cw, h: 0.62, fontSize: 10, align: "center", valign: "top" }));
  txt(s, "Forest fires, by share of the fire year after ignition. Camp burned in November, so its own pair is 2018 → 2019.",
    { x: CX, y: ly + 0.6, w: W - M - CX, h: 0.42, fontSize: 9.5, color: HEX.ink2 });
}
function sTimingYear() {
  const s = content("When you look matters: the year of an annual embedding", divider(5));
  const LW = 5.75;
  txt(s, "SETUP, WITH MOOSE AS THE EXAMPLE", { x: M, y: 1.3, w: LW, h: 0.3, fontFace: "Montserrat Bold", fontSize: 10.5, color: HEX.ink2, charSpacing: 1 });
  const e = (y) => [{ text: "e" }, { text: y, options: { subscript: true } }];
  const r = (i) => [{ text: "r" }, { text: i, options: { subscript: true } }];
  const bul = (runs, last) => runs.map((x, i) => ({ text: x.text, options: Object.assign({}, x.options || {},
    i === runs.length - 1 && !last ? { breakLine: true } : {}) }));
  txt(s, [].concat(
    bul([].concat(e("y"), [{ text: " = the annual embedding of calendar year y. Moose started in July 2022." }])),
    bul([{ text: "s = share of the fire year after ignition. Moose: s = 46%." }]),
    bul([{ text: "Think of the fire-year embedding as a blend: " }].concat(e("2022"), [{ text: " ≈ 0.54 · before + 0.46 · after.", options: { fontFace: SEMI } }])),
    bul([{ text: "So far: change from the year before the fire to the year after, " }].concat(e("2021"), [{ text: " → " }], e("2023"),
      [{ text: ". Its correlation with MTBS dNBR is " }], r("2"), [{ text: "." }])),
    bul([{ text: "Here: the fire year as “after”, " }].concat(e("2021"), [{ text: " → " }], e("2022"), [{ text: ", gives " }], r("1"),
      [{ text: ".  Δr = ", options: { fontFace: SEMI } }], r("1").map(x => ({ text: x.text, options: Object.assign({ fontFace: SEMI }, x.options || {}) })),
      [{ text: " − ", options: { fontFace: SEMI } }], r("2").map(x => ({ text: x.text, options: Object.assign({ fontFace: SEMI }, x.options || {}) })),
      [{ text: "." }])),
    bul([{ text: "Moose, AlphaEarth: " }].concat(r("2"), [{ text: " = 0.93 and " }], r("1"), [{ text: " = 0.59, so " }],
      [{ text: "Δr = −0.34", options: { fontFace: SEMI } }], [{ text: ". With 2022 as “after”, the change ranks severity much worse: about half of 2022 is still before the fire." }]), true)
  ), { x: M, y: 1.62, w: LW, h: 2.6, fontSize: 11, paraSpaceAfter: 3 });
  timeline(s, M, LW, 4.95);
  fireYearChart(s, M + LW + 0.35, 1.3);
  takeaways(s, [
    "**Fire year as “after” lowers r at most forest fires: by up to 0.49 (AlphaEarth) and 0.45 (TESSERA). Camp, which burned in November, loses most; Hermits Peak, which burned in April, least, as the blend predicts. Mid-year fires are mixed.",
    "Fire year as “before” (Moose: 2022 → 2023) costs less: TESSERA −0.05 to +0.02 at mid-season fires; AlphaEarth up to −0.20.",
    "The year choice moves r more than the choice of model (largest gap between two models at any fire: 0.21). Skip the fire year, for both.",
  ], 5.75);
  source(s, "Decisions 002, 021 · results/fire_year_a480, fire_year_new");
  notes(s, "Annual embeddings: a fire that starts mid-year sits inside the fire-year embedding (E0). The blend is a way to think about it, not a model: embeddings are not linear averages. r is scale-free, so a weaker burn signal lowers r only because ordinary year-to-year change (noise) stays the same size. r₂: my primary pair E−1→E+1 (Camp: 2018→2019, because its 2018 is 85% before ignition). r₁: E−1→E0 (fire year as 'after') or E0→E+1 ('before'). Δr = r₁ − r₂, Pearson, inside perimeter, one cross-pair tile set per fire, paired block-bootstrap CIs. 'After', AlphaEarth: Camp −0.49, Creek +0.05, Cameron Peak −0.40, Schneider Springs −0.37, Moose −0.34, Dixie +0.01, Hermits Peak −0.10; TESSERA −0.45, −0.20, −0.29, −0.20, −0.36, −0.31, −0.06. 'Before': TESSERA Creek −0.03, Cameron Peak +0.02, Schneider Springs −0.01, Dixie −0.04, Moose −0.05, Hermits Peak −0.17; AlphaEarth +0.09, −0.20, −0.06, −0.03, −0.10, −0.17. Held-out values pre-registered ([[decision 021, ]]run once 3 Dec). 'TESSERA pays more than AlphaEarth' did NOT replicate: do not say TESSERA is more sensitive. Grass fires not shown: Woolsey (15%) AlphaEarth −0.29, TESSERA −0.20; Shovel Creek's initial label favours the fire year (+0.17, +0.33); Marshall 0.5%, no CI. Δr is a difference of two dependent correlations (same tiles, same dNBR); I use paired spatial block-bootstrap CIs rather than Steiger's test, which assumes independent tiles.");
}

// ======================= 14. Timing: the dates of a single-image embedding =======================
function sTimingClay() {
  const s = content("When you look matters for single-image embeddings too", "5 · Timing");
  const LW = 5.5;
  setupBlock(s, M, 1.3, LW, [
    "Clay embeds one image, so I choose its dates. Camp Fire, two Clay pairs: event-timed (6 Nov → 31 Dec 2018, around the fire) and summer (Jul 2018 → Jul 2019).",
    "Measure: for each tile, the cosine distance between Clay's before and after embeddings (as on every slide), ranked against four severity maps made at different times:",
    "•  BAER soil burn severity, mid-Nov 2018: Forest Service emergency teams, Sentinel-2 checked in the field; 4 classes; guides erosion and flood work.",
    "•  RAVG, Dec 2018: Forest Service rapid assessment from Landsat; a 0–3 burn index (CBI) and dNBR; guides replanting.",
    "•  MTBS dNBR, Jul 2019: the national record, a year after.",
    "Spearman ρ, not Pearson r: BAER is 4 ordered classes and CBI a 0–3 index, so I compare rankings, which treats all four maps alike.",
  ], 3.6, 11);
  const cats = ["BAER, Nov 2018", "RAVG burn index, Dec 2018", "RAVG dNBR, Dec 2018", "MTBS dNBR, Jul 2019"];
  const data = [
    { name: "Clay, event-timed pair (Nov → Dec 2018)", labels: cats, values: [0.673, 0.867, 0.869, 0.676] },
    { name: "Clay, summer pair (Jul 2018 → Jul 2019)", labels: cats, values: [0.528, 0.641, 0.717, 0.958] },
  ];
  const CX = M + LW + 0.35;
  s.addChart(pres.ChartType.bar, data, Object.assign({}, axisFont, {
    x: CX, y: 1.3, w: W - M - CX, h: 3.55, barDir: "col", barGrouping: "clustered", barGapWidthPct: 70, barOverlapPct: -8,
    objectName: "responders chart", chartColors: [HEX.purple, HEX.blue], catAxisLabelFontSize: 10.5,
    valAxisMinVal: 0, valAxisMaxVal: 1.0, valAxisMajorUnit: 0.2, valAxisLabelFormatCode: "0.0",
    showValue: true, dataLabelPosition: "outEnd", dataLabelFormatCode: "0.00", dataLabelFontSize: 10, dataLabelColor: HEX.teal,
    showValAxisTitle: true, valAxisTitle: "Spearman ρ with each map", valAxisTitleFontSize: 11, valAxisTitleColor: HEX.ink2,
    showLegend: true, legendPos: "t", legendFontSize: 11,
  }));
  txt(s, "Camp Fire only. Forest tiles inside the perimeter (935), the same tiles for every map.",
    { x: CX, y: 4.88, w: W - M - CX, h: 0.3, fontSize: 10, color: HEX.ink2 });
  takeaways(s, [
    "Forest: weeks after the fire, the event-timed pair matches the maps made then (ρ 0.87 with RAVG); the summer pair matches the map made a year later (MTBS, 0.96).",
    "**Same Clay change, same index, two map dates: ρ is 0.51 higher against RAVG's dNBR (Dec 2018) than MTBS's dNBR (Jul 2019), all tiles. The map's date decides the score.",
    "Grass and open tiles (432, not in the chart): the event pair ranks them opposite to BAER (ρ −0.46). Likely why (untested): its “after” image is 31 Dec, after the November rains greened the grass, so the change there tracks regrowth, not the burn.",
    "As with the year of an annual embedding: time the images to the map you score against, or the comparison measures the timing, not the model.",
  ], 5.3);
  source(s, "Decisions 016, 020 · Camp Fire only");
  notes(s, "Camp Fire only[[ (decision 020)]]. Both Clay pairs scored against four maps on the same 935 forest tiles: BAER soil burn severity (Sentinel-2, mid-November 2018), RAVG continuous CBI and dNBR (Landsat 8, 7 Dec 2017 → 10 Dec 2018), MTBS dNBR (Landsat, July 2018 → July 2019). Event pair 6 Nov → 31 Dec 2018; summer pair 24 Jul 2018 → 24 Jul 2019. Forest ρ, event vs summer: BAER 0.67 vs 0.53, RAVG CBI 0.87 vs 0.64, RAVG dNBR 0.87 vs 0.72, MTBS 0.68 vs 0.96. Lead line: RAVG dNBR minus MTBS dNBR for the event pair, all tiles, +0.51 [+0.35, +0.67]. Grass/open tiles (432): event pair vs BAER −0.46 [−0.67, −0.09]. Spearman because BAER is ordinal (4 classes) and CBI is a bounded index; Pearson gives the same picture (in the table). Say 'mid-November' for the BAER dates (exact dates unverified).");
}

// ======================= 15. Recovery (next) =======================
function sRecovery() {
  const s = content("After the fire: a first look at recovery", divider(6));
  const LW = 4.6;
  setupBlock(s, M, 1.3, LW, [
    "Question: how fast do burned tiles move back toward their pre-fire state? Camp Fire only (November 2018).",
    "Each year 2019–2024: each tile's distance from its 2018 state. Cosine distance for AlphaEarth and TESSERA; NDVI loss for Landsat.",
    "Burned tiles grouped by MTBS severity class, minus unburned tiles nearby, to remove ordinary year-to-year swings.",
    "Remaining share: that gap in 2024 as a share of 2019 (1 = no recovery; 0 = back to 2018).",
  ], 4.1);
  const CX = M + LW + 0.3, IW = W - M - CX;
  s.addImage({ path: "img/recovery.png", x: CX, y: 1.35, w: IW, h: IW * 1720 / 3000, objectName: "recovery figure",
    altText: "Camp Fire: distance of tiles from their 2018 state, 2019–2024, by severity class, for Landsat NDVI, AlphaEarth and TESSERA." });
  takeaways(s, [
    "**High severity: NDVI and TESSERA close 57–62% of the 2019 gap by 2024; AlphaEarth only 38%.",
    "Read with care: salvage logging, which I cannot see, would look the same, and part of AlphaEarth's path is a year effect in its unburned tiles. One fire, suggestive only.",
    "Next: check against an independent tree-cover record (RAP).",
  ], 5.65);
  source(s, "Decision 022 · Camp Fire only");
  notes(s, "Camp recovery teaser[[ (decision 022)]]. Distance from the 2018 state each year 2019–2024; burned minus unburned controls; 'remaining share' = that gap as a share of 2019. High severity in 2024: NDVI 0.43, TESSERA 0.38, AlphaEarth 0.62 (AlphaEarth − NDVI +0.19 [+0.11, +0.28]). Part of AlphaEarth's path is a year effect (its controls peak in 2022), so read it as suggestive. Main alternative: salvage logging. Not in the abstract; backup slide.");
}

// ======================= 14b. Tile size: 240 m vs 480 m =======================
function sTileSize() {
  const s = content("Smaller tiles, same ranking: 240 m vs 480 m", divider(7));
  const LW = 5.3;
  setupBlock(s, M, 1.3, LW, [
    "Question: does the ranking of the three embeddings change with tile size?",
    "Each 480 m tile split into its four 240 m children (8 × 8 MTBS pixels each): about 4× the tiles, e.g. Dixie 16,874 → 67,109 inside the perimeter.",
    "Same products, measures and study fires. Compared on the same ground at both sizes: each embedding's lead over AlphaEarth in severity r, with paired confidence intervals.",
    "Why it might change: each AlphaEarth pixel carries about 1 km of context, so smaller tiles could blur its signal more than the others'.",
  ], 4.1);
  const cats = ["Camp", "Creek", "Dixie", "Hermits Peak"];
  const CX = M + LW + 0.35;
  s.addChart(pres.ChartType.bar, [
    { name: "TESSERA − AlphaEarth, 480 m", labels: cats, values: [0.047, 0.210, 0.038, 0.001] },
    { name: "TESSERA − AlphaEarth, 240 m", labels: cats, values: [0.047, 0.185, 0.031, -0.003] },
    { name: "Clay − AlphaEarth, 480 m", labels: cats, values: [0.062, 0.171, 0.006, -0.064] },
    { name: "Clay − AlphaEarth, 240 m", labels: cats, values: [0.062, 0.147, 0.001, -0.092] },
  ], Object.assign({}, axisFont, {
    x: CX, y: 1.3, w: W - M - CX, h: 4.15, barDir: "col", barGrouping: "clustered", barGapWidthPct: 60, barOverlapPct: -5,
    objectName: "240 m chart", chartColors: ["F7B3B2", HEX.coral, "B9A6D1", HEX.purple], catAxisLabelPos: "low",
    valAxisMinVal: -0.1, valAxisMaxVal: 0.25, valAxisMajorUnit: 0.05, valAxisLabelFormatCode: "0.00",
    showValAxisTitle: true, valAxisTitle: "Lead over AlphaEarth in severity r", valAxisTitleFontSize: 11, valAxisTitleColor: HEX.ink2,
    showLegend: true, legendPos: "t", legendFontSize: 10.5,
  }));
  takeaways(s, [
    "**The ranking holds at every large forest study fire: no lead changes sign. Where leads move, they move slightly toward AlphaEarth (by at most 0.028), the opposite of the 1 km argument.",
    "Absolute r and AUC fall a little at 240 m for almost every product (fewer pixels per tile, noisier label); AlphaEarth's falls least. Extent AUC and the trained models tell the same story (gaps move by at most 0.012).",
  ], 5.75);
  source(s, "Decision 018 · results/scale_240");
  notes(s, "240 m scale comparison ([[decision 018; ]]training-free run 26 Nov; trained 26–27 Nov). Four large study fires; Marshall shown in the table only (4 blocks, no CI). Training-free severity r, product − AlphaEarth, 480 m → 240 m: TESSERA Camp +0.047 → +0.047, Creek +0.210 → +0.185, Dixie +0.038 → +0.031, Hermits Peak +0.001 → −0.003; Clay +0.062 → +0.062, +0.171 → +0.147, +0.006 → +0.001, −0.064 → −0.092. Change C = lead at 240 − lead at 480: every C whose CI excludes 0 is below 0 (toward AlphaEarth); |C| ≤ 0.028. No difference changes sign where its 480 m CI excludes 0. Absolute r: AlphaEarth Creek 0.687 → 0.701, Dixie 0.840 → 0.841; TESSERA falls 0.005–0.010; Clay 0.004–0.029. Trained (leave one fire out): product − AlphaEarth moves by at most 0.012; AlphaEarth's Δr over ΔNDVI at Creek flips sign (−0.025 → +0.004), the one sign change. R² moves much more than r between levels (cross-fire scale and offset); not summarised.");
}

// ======================= 15b. Which one? Scorecard =======================
function sScorecard() {
  const s = content("Which one when: a scorecard", divider(8));
  const G = "D9EFCB", Y = "FFF3B8", R = "FAD4D4", N = HEX.white;
  const cols = ["", "AlphaEarth", "TESSERA v1.1", "Clay v1.5", "Landsat ΔNDVI"];
  const results = [
    ["Severity, forest (no training)", ["0.84", Y], ["0.88", Y], ["0.87", Y], ["0.97", G]],
    ["Severity, grass", ["0.03–0.58", R], ["0.01–0.58", R], ["−0.07–0.56", R], ["0.12–0.56", R]],
    ["Extent, forest", ["0.98", G], ["0.96", G], ["0.94", G], ["0.99", G]],
    ["Extent, grass", ["0.77–0.97", Y], ["0.81–0.96", Y], ["0.77–0.80", Y], ["0.58–0.91", R]],
    ["Unseen fires: ranks tiles (r)", ["0.93–0.98", G], ["0.96–0.97", G], ["0.99", G], ["0.95–0.99", G]],
    ["Unseen fires: right values (slope)", ["0.65–0.76", Y], ["0.62–0.70", Y], ["0.96–0.99", G], ["0.67–0.78", Y]],
    ["Adds over greenness (forest)", ["no", R], ["1 of 4 fires", Y], ["yes, small", G], ["–", N]],
    ["Severity: adds over S2 ΔNBR (SWIR)", ["no", R], ["no", R], ["no", R], ["–", N]],
    ["Grass extent vs S2 ΔNBR (0.77, Marshall)", ["0.87, above", G], ["0.85, above", G], ["0.77, tie", Y], ["0.58", R]],
    ["Same ranking at 240 m tiles", ["yes", G], ["yes", G], ["yes", G], ["–", N]],
  ];
  const use = [
    ["How you get it", "Earth Engine catalog", "Open stream (geotessera)", "Run the model yourself (GPU)", "Earth Engine, USGS"],
    ["Image dates", "One per calendar year", "One per calendar year", "Any scene you choose", "Any scene"],
    ["Years", "2017–2024 (as used)", "2017–2024 (as used)", "Sentinel-2 era (2015–)", "Landsat era (1984–)"],
    ["Can you read the number?", "No", "No", "No", "Yes: greenness"],
  ];
  const hc = (t, j) => ({ text: t,
    options: { fontFace: "Montserrat Bold", bold: true, color: HEX.white, fill: { color: HEX.teal }, align: j ? "center" : "left" } });
  const grp = (t) => [{ text: t, options: { colspan: 5, fontFace: "Montserrat Bold", bold: true, fontSize: 10, color: HEX.ink2, fill: { color: HEX.white },
    border: [{ type: "none" }, { type: "none" }, { pt: 1, color: HEX.grid }, { type: "none" }] } }];
  const lab = (t) => ({ text: t, options: { fontFace: SEMI, fill: { color: HEX.white } } });
  const rows = [cols.map(hc), grp("RESULTS: seven-fire medians or per-fire ranges.   Green = good · yellow = mixed · red = poor (my reading)")]
    .concat(results.map(r => [lab(r[0])].concat(r.slice(1).map(c => ({ text: c[0], options: { align: "center", fill: { color: c[1] } } })))))
    .concat([grp("USE")])
    .concat(use.map((r, i) => [lab(r[0])].concat(r.slice(1).map(c => ({ text: c, options: { align: "center", fill: { color: i % 2 ? HEX.white : HEX.tint } } })))));
  s.addTable(rows, { x: M, y: 1.25, w: W - 2 * M, colW: [3.45, 2.3, 2.3, 2.3, 1.783], rowH: 0.27,
    fontFace: THEME.bodyFontFace, fontSize: 10, color: HEX.teal, valign: "middle", margin: [0, 0.08, 0, 0.08],
    border: { type: "solid", pt: 1.5, color: HEX.white }, objectName: "scorecard table" });
  takeaways(s, [
    "**No single winner. Use a spectral index where greenness works (forest severity); embeddings where it fails (grass extent); Clay when the image date or the predicted values matter.",
  ], 6.05);
  source(s, "Decisions 009, 013, 014, 015, 018, 019, 023");
  notes(s, "Scorecard: my reading, not a statistical test. Severity / extent forest: seven-fire medians[[ (023)]]. Grass: Marshall, Shovel Creek, Woolsey per fire (never pooled[[; 019]]). Unseen fires: held-out r and OLS slope of predicted on observed[[ (014, #130)]]. Adds over greenness: trained Δr over Landsat ΔNDVI at the four forest study fires, CI above 0[[ (011)]]: Clay 4 of 4, TESSERA 1 (Hermits Peak), AlphaEarth 0. Over S2 ΔNBR[[ (015)]]: none. Grass extent vs S2 ΔNBR: Marshall only (75 burned tiles, no CI[[; #133]]): S2 ΔNBR 0.769, AlphaEarth 0.865, TESSERA 0.853, Clay 0.773, Landsat ΔNDVI 0.584. 240 m[[ (018)]]: no lead changes sign. ΔNDVI not run at 240 m in the ranking test. Use rows: AlphaEarth annual embeddings in the Earth Engine catalog; TESSERA v1.1 streamed with geotessera; Clay v1.5 run on a GPU VM on Sentinel-2 scenes I chose; Landsat ΔNDVI from Earth Engine. Years: those I used (2017–2024).");
}

// ======================= 16. Close: takeaways =======================
// (section added by the deck order at the end)
function sClose() {
  const s = pres.addSlide({ masterName: "DARK_CLOSE", sectionTitle: sec("Close") });
  s.addText("Takeaways", { placeholder: "title" });
  QS.forEach((d, i) => {
    const y = 1.62 + i * 0.6;
    s.addShape(pres.ShapeType.ellipse, { x: M, y: y + 0.12, w: 0.26, h: 0.26, fill: { color: d.c }, line: { type: "none" } });
    s.addText([{ text: d.sec.split(" · ")[1] + "   ", options: { fontFace: "Montserrat Bold", color: HEX.yellow } },
               { text: TAKE[i], options: { color: HEX.white } }],
      { isTextBox: true, x: M + 0.45, y: y, w: 9.45, h: 0.5, fontFace: THEME.bodyFontFace, fontSize: 12, valign: "middle", margin: 0 });
  });
  const qx = 10.75, qy = 4.2, qs = 1.75;
  s.addShape(pres.ShapeType.roundRect, { x: qx, y: qy, w: qs, h: qs, rectRadius: 0.1, fill: { color: HEX.white }, line: { type: "none" }, objectName: "QR card" });
  s.addImage({ path: "img/qr_repo.png", x: qx + 0.08, y: qy + 0.08, w: qs - 0.16, h: qs - 0.16, objectName: "QR code",
    altText: "QR code linking to the project's GitHub repository, github.com/eshanprashar/geo-embeddings." });
  s.addText("CODE AND DATA", { isTextBox: true, x: qx, y: qy + qs + 0.1, w: qs, h: 0.3, align: "center", fontFace: "Montserrat Bold", fontSize: 10, color: HEX.yellow, margin: 0 });
  s.addText("Eshan Prashar  ·  University of Chicago  ·  eshanprashar@uchicago.edu  ·  prashareshan@gmail.com", { isTextBox: true, x: M, y: 6.6, w: 9.9, h: 0.4, fontFace: THEME.bodyFontFace, fontSize: 12, color: HEX.white, margin: 0 });
  notes(s, "Close: the eight short answers again, then the QR code (github.com/eshanprashar/geo-embeddings[[; img/qr_repo.png, made with segno]]). The repository is public (since 8 Dec).");
}

// ======================= A1. Appendix: where greenness fails =======================
// (section added by the deck order at the end)
function sGrassNotes() {
  const s = content("Research notes: where greenness fails", "Appendix");
  const mh = 5.35, mw = mh * 1606 / 1372;
  s.addImage({ path: "img/greenness_fails_map.png", x: M, y: 1.3, w: mw, h: mh, objectName: "grass fires map",
    altText: "Western US map: the three grass and shrub fires highlighted with their extent AUC, Landsat ΔNDVI vs the embeddings; forest fires in grey." });
  const RX = M + mw + 0.35, RW = W - M - RX;
  const hdr = ["Fire", "What burned", "ΔNDVI", "Embeddings"].map((h, j) => ({ text: h,
    options: { fontFace: "Montserrat Bold", bold: true, color: HEX.white, fill: { color: HEX.teal }, align: j > 1 ? "center" : "left" } }));
  const rows = [
    ["Marshall", "Grass and suburbs, 30 Dec 2021; about 1,000 homes", "0.58", "0.77–0.87"],
    ["Shovel Creek", "Grass and sagebrush, Jul 2021", "0.60", "0.77–0.81"],
    ["Woolsey", "Chaparral and homes, Nov 2018", "0.91", "0.80–0.97"],
  ].map((r, i) => r.map((c, j) => ({ text: c, options: { fill: { color: i % 2 ? HEX.white : HEX.tint }, align: j > 1 ? "center" : "left",
    fontFace: j === 0 ? SEMI : THEME.bodyFontFace, color: j === 2 && i < 2 ? HEX.coral : HEX.teal } })));
  s.addTable([hdr].concat(rows), { x: RX, y: 1.3, w: RW, colW: [1.25, RW - 1.25 - 0.8 - 1.15, 0.8, 1.15], rowH: 0.42,
    fontFace: THEME.bodyFontFace, fontSize: 10.5, color: HEX.teal, valign: "middle", margin: [0.02, 0.08, 0.02, 0.08],
    border: { type: "none" }, objectName: "grass fires table" });
  txt(s, "Extent AUC, training-free. All three have MTBS initial assessments (scenes weeks to months after the fire).",
    { x: RX, y: 3.05, w: RW, h: 0.35, fontSize: 9.5, color: HEX.ink2 });
  txt(s, "LIKELY WHY, AND HOW TO TEST IT", { x: RX, y: 3.5, w: RW, h: 0.3, fontFace: "Montserrat Bold", fontSize: 10.5, color: HEX.ink2, charSpacing: 1 });
  const hyp = [
    ["Little green to lose: supported. ", "Marshall burned dormant grass. On MTBS's own March scenes NDVI is 0.18 before and after, burned or not, so ΔNDVI scores 0.46 (chance). The burn shows only in shortwave infrared (ΔNBR 0.97: the label's own index)."],
    ["Regrowth before my summer images: not the main cause. ", "Given the label's dates, ΔNDVI does worse, not better. A July Sentinel-2 scene gets 0.70; adding shortwave infrared, 0.77. Embeddings: 0.77–0.87."],
    ["Losses that are not plants. ", "Homes at Marshall and Woolsey. Test: building-footprint loss per tile."],
    ["Shrubs replaced by grass. ", "Sagebrush does not resprout: cover changes, greenness may not. Test: RAP shrub vs herbaceous cover."],
  ];
  const runs = [];
  hyp.forEach((h, i) => {
    runs.push({ text: h[0], options: { fontFace: SEMI } });
    runs.push({ text: h[1], options: { color: HEX.ink2, breakLine: i < hyp.length - 1 } });
  });
  txt(s, runs, { x: RX, y: 3.82, w: RW, h: 2.9, fontSize: 10.5, paraSpaceAfter: 5 });
  txt(s, "First two tested at Marshall; the last two untested.", { x: RX, y: 6.55, w: RW, h: 0.25, fontSize: 9.5, color: HEX.ink2 });
  source(s, "Decisions 013, 019 · #133 · #118 · Perimeters: MTBS · states: US Census");
  notes(s, "Appendix: research notes. Extent AUC training-free (Shovel Creek and Woolsey from the one-time stress run[[; 013, 019]]). Marshall: study fire, 75 burned tiles, no CI. Woolsey is the counter-case: chaparral regrows slowly, so ΔNDVI still works. Hypotheses are untested unless marked. [[#133 (merged 5 Dec): ]]On the reduced Sentinel-2 tile set, Marshall extent AUC Landsat ΔNDVI 0.584, S2 ΔNDVI (one July scene) 0.695, S2 ΔNBR 0.769, AlphaEarth 0.865, TESSERA 0.853, Clay 0.773. [[#118 (5 Dec, results/marshall_label_date/): ]]458 tiles, 72 burned vs 221 controls. On MTBS's own Sentinel-2 scenes (10 Mar 2019, 14 Mar 2022) label-date ΔNDVI AUC 0.456, severity r −0.29; label-date ΔNBR 0.972, r 0.995 (near-circular: MTBS's own index and scenes, a ceiling); July S2 ΔNDVI 0.685, ΔNBR 0.763; Landsat ΔNDVI 0.565; AlphaEarth 0.864, TESSERA 0.857, Clay 0.765. Median NDVI on the March scenes 0.18 → 0.18 in burned and control tiles (dormant grass); NBR drops 0.086 burned vs 0.003 control. Related: Crennen et al. 2026 (AlphaEarth, prescribed fire) also found detection weaker in marsh and grassland and for growing-season burns, citing fast regrowth.");
}

// ======================= A2. Appendix: Marshall up close =======================
function sMarshall() {
  const s = content("Marshall: greenness misses the burn, embeddings find it", "Appendix");
  const iw = W - 2 * M, ih = iw * 800 / 2647;
  s.addImage({ path: "img/marshall_tiles.png", x: M, y: 1.3, w: iw, h: ih, objectName: "Marshall tile maps",
    altText: "Marshall Fire tiles: MTBS burned and control tiles; then each tile's rank by Landsat ΔNDVI loss (AUC 0.58), Sentinel-2 ΔNBR loss (0.77) and AlphaEarth change (0.86)." });
  txt(s, "Each panel colours the same 299 tiles by that score's rank, dark = most change. A good score makes the burned tiles dark and the ring light. Tiles at the edge (grey) are in neither group.",
    { x: M, y: 1.35 + ih, w: iw, h: 0.4, fontSize: 10, color: HEX.ink2 });
  takeaways(s, GB ? [
    "**Burned grass was as green in summer 2022 as in 2020, so Landsat ΔNDVI barely separates the burn (AUC 0.58). AlphaEarth finds most of it (0.86).",
    "One fire, 75 burned tiles, no confidence interval: a picture of the AUCs, not a separate test.",
  ] : [
    "**Landsat ΔNDVI barely separates the burn: burned grass was as green in summer 2022 as in 2020 (median NDVI 0.39 both years), and its highest-ranked tiles are unburned controls south and west of the fire.",
    "Sentinel-2 ΔNBR (one July scene, with SWIR) picks out more of the burn; AlphaEarth picks out most of it, with fewer dark controls. On MTBS's own March scenes ΔNDVI does worse still (0.46): the grass was dormant on both dates.",
    "One fire, 75 burned tiles, no confidence interval: a picture of the AUCs, not a separate test.",
  ], 5.55);
  source(s, "Decision 013 · #133");
  notes(s, GB ? SAY.marshall : "Marshall (study fire), extent groups on the reduced Sentinel-2 tile set[[ (013, 015, #133)]]: 75 burned, 224 clean controls; colour = percentile rank of each score among those 299 tiles; AUCs 0.584, 0.769, 0.865[[, reproduced from results/extent_a480_s2a_{landsat,nbr}/auc.csv. Figure: greenness_fails.py]]. Why controls lost greenness 2020 → 2022 is not established (drought, grazing, development are candidates).");
}

// ======================= A3. Appendix: limits and caveats =======================
function sLimits() {
  const s = content("Limits and caveats", "Appendix");
  const items = [
    ["MTBS is a reference, not the truth.", "Its dNBR is a Landsat index from summer scenes about a year apart, which favours indices from the same sensor and season, and any index with shortwave infrared."],
    ["Few grass fires.", "Marshall has 75 burned tiles and no confidence interval. Shovel Creek was a partial test; Woolsey did not test the claim (ΔNDVI 0.91)."],
    ["Label dates differ by fire.", "The grass fires have MTBS initial assessments (scenes close to the fire); my pairs are summers a year or more apart."],
    ["Annual embeddings are tied to calendar years.", "A mid-year fire falls inside one year; only Clay lets me pick the image dates."],
    ["Some results rest on one fire.", "Clay's event-timed pair, the responders' maps and the recovery curves are Camp only; the Marshall maps are one fire."],
    ["Which embedding leads is not stable.", "The order changed on the held-out fires, and “TESSERA pays more for the fire year” did not replicate. Read rankings fire by fire, never from medians."],
    ["Registration mattered more than the model.", "Putting every product on one grid moved TESSERA at Dixie from r 0.55 to 0.89."],
    ["Simple models only.", "Trained results use PCA + ridge (or logistic) regression on five study fires; a richer model could rank the products differently."],
    ["The “likely why” panels are hypotheses.", "At Marshall I tested image date, shortwave infrared and dormant grass; the rest are untested."],
    ["Recovery has confounders.", "Salvage logging and a year effect in AlphaEarth's unburned tiles could mimic slow recovery; no independent tree-cover check yet."],
    ["Clouds and coverage.", "Clay uses one clear scene per year; Cameron Peak's NDVI rests on 2–3 clear Landsat observations per pixel."],
  ];
  const per = 6, ih = 0.88;
  items.forEach((it, i) => {
    const col = i < per ? 0 : 1, row = i % per, x = M + col * 6.2, y = 1.35 + row * ih;
    txt(s, [{ text: (i + 1) + ".  " + it[0] + "  ", options: { fontFace: SEMI } }, { text: it[1], options: { color: HEX.ink2 } }],
      { x: x, y: y, w: 5.9, h: ih - 0.08, fontSize: 11, valign: "top" });
  });
  notes(s, "Limits and caveats. 6: at the held-out fires the leader changed (AlphaEarth led at Moose), and the fire-year cost was not larger for TESSERA there. 9: at Marshall I tested image date, shortwave infrared and dormant grass.[[ 6: decision 017 readout (Moose disagrees) and 021 (c). 7: decision 008. 8: decision 004. 9: #133, #118. 10: decision 022. 11: #69 Clay cloud check; Cameron Peak gotcha.]]");
}

// ======================= GeoBurst (5 minutes): slides only in the short deck =======================
// Speaker notes here are what to say, timed: about 2.5 words a second, 295 s in all.

// GB 4. Forest vs grass: severity (top) and extent (bottom) at every fire, the two messages beside them
function sForestGrassCharts() {
  const s = content("Forest fires and grass fires behave differently", "Talk");
  const CW = 8.65, LX = 0.1, LW = 0.88;
  const CH1 = { x: M, y: 1.2, w: CW, h: 2.5 }, LAY1 = { x: LX, y: 0.17, w: LW, h: 0.78 };
  const CH2 = { x: M, y: 3.62, w: CW, h: 2.0 }, LAY2 = { x: LX, y: 0.05, w: LW, h: 0.78 };
  dotChart(s, SEV, CH1, LAY1, Object.assign({ objectName: "severity r chart", valAxisTitle: "Severity r", catAxisLabelColor: HEX.white, catAxisLabelFontSize: 9.5 }, SEV_AXIS), false);
  dotChart(s, EXT, CH2, LAY2, Object.assign({ objectName: "extent AUC chart", valAxisTitle: "Extent AUC", showLegend: false, catAxisLabelFontSize: 9.5 }, EXT_AXIS));
  const RX = M + CW + 0.25, RW = W - M - RX;
  [[1.3, 2.25, GROUP.forest, "FOREST FIRES (7)", "Every input finds the burn (AUC 0.86–1.00) and tracks its severity (r 0.69–0.99). Landsat ΔNDVI tracks severity more closely and finds the burn about as well."],
   [3.75, 2.55, GROUP.grass, "GRASS AND SHRUB FIRES (3)", "ΔNDVI misses the burn at Marshall (AUC 0.58) and Shovel Creek (0.60); the embeddings still find it (0.77–0.87). At Woolsey's chaparral ΔNDVI works (0.91). Nothing ranks severity well (r ≤ 0.58)."],
  ].forEach(([y, h, col, head, body]) => {
    card(s, RX, y, RW, h, head);
    txt(s, head, { x: RX + 0.2, y: y + 0.15, w: RW - 0.4, h: 0.3, fontFace: "Montserrat Bold", fontSize: 11, color: col, charSpacing: 1 });
    txt(s, body, { x: RX + 0.2, y: y + 0.5, w: RW - 0.4, h: h - 0.6, fontSize: 12.5 });
  });
  source(s, "Severity: Pearson r with MTBS dNBR · extent: AUC, burned vs unburned");
  notes(s, "(60 s) Here is every fire: severity on top, extent below. Grey diamonds are the greenness index; the coloured dots are the three embeddings. On the seven forest fires, on the left, everything works: every input finds the burn, with AUCs near one, and tracks severity, with r from about 0.7 to 0.99. But the simple greenness index tracks severity more closely, and finds the burn about as well. On the three grass and shrub fires, on the right, the picture changes. Greenness misses the burn at Marshall and Shovel Creek: an AUC near 0.6, close to a coin flip. The embeddings still find it, at 0.77 to 0.87. Shovel Creek was a test I set up in advance, and the result held. Woolsey's chaparral is the exception: there greenness works. And on grass, nothing ranks severity well.");
}

// GB 6. Fires the models never saw: setup and the two numbers left, the Moose scatter right
function sUnseenShort() {
  const s = content("Unseen fires: all rank the tiles, Clay gets the values", "Talk");
  const LW = 4.75;
  setupBlock(s, M, 1.3, LW, [
    "Target: MTBS dNBR per tile. Predictors: each embedding's change, or Landsat ΔNDVI alone (ridge regression).",
    "Trained on the five study fires; scored once on three forest fires held out in advance: Cameron Peak, Moose, Schneider Springs.",
  ], 1.5, 12);
  [[3.2, HEX.teal, "0.93–0.995", "r: all four rank the tiles"],
   [4.55, PROD.clay, "0.92–0.99", "R²: Clay gets the dNBR values right (the others 0.78–0.94)"],
  ].forEach(([y, col, big, label]) => {
    card(s, M, y, LW, 1.2, "stat " + big);
    txt(s, big, { x: M + 0.25, y: y + 0.12, w: LW - 0.5, h: 0.55, fontFace: THEME.headFontFace, fontSize: 28, color: col, valign: "middle" });
    txt(s, label, { x: M + 0.25, y: y + 0.68, w: LW - 0.5, h: 0.45, fontSize: 12, color: HEX.ink2 });
  });
  const RX = M + LW + 0.4, RW = W - M - RX, IH = RW * 3.35 / 5.9;
  txt(s, "Moose (held out): predicted vs observed dNBR", { x: RX, y: 1.3, w: RW, h: 0.35, fontFace: SEMI, fontSize: 13 });
  txt(s, "Same 2,427 tiles. Dashed: the 1 : 1 line. Solid: the fitted line.", { x: RX, y: 1.65, w: RW, h: 0.3, fontSize: 10.5, color: HEX.ink2 });
  s.addImage({ path: "img/scatter_moose_fire.png", x: RX, y: 2.0, w: RW, h: IH, objectName: "Moose predicted vs observed scatter",
    altText: "Moose Fire, held out: predicted vs observed MTBS dNBR per tile. Landsat ΔNDVI: slope 0.67, R² 0.82, predictions squeezed toward the middle. Clay: slope 0.97, R² 0.97, along the 1:1 line." });
  takeaways(s, [
    "**Only Clay's predictions follow the 1 : 1 line (slope 0.96–0.99). ΔNDVI, AlphaEarth and TESSERA are squeezed toward the middle (0.62–0.78): high severity under-predicted.",
  ], 6.0);
  notes(s, "(45 s) Next I used the embeddings as features. I trained a simple model to predict MTBS severity on my five study fires, then scored it once on three forest fires I had set aside. All four inputs rank the tiles well: r from 0.93 to 0.995. But look at the values. Here at Moose, greenness squeezes its predictions toward the middle: it under-predicts high severity. Clay's predictions sit on the one-to-one line, with R² from 0.92 to 0.99. So all of them rank the tiles; Clay also gets the numbers right.[[ Numbers: decision 014 held-out run; slopes from #130.]]");
}

// GB 7. When you look matters: one setup line, the Moose timeline, the fire-year chart
function sTimingShort() {
  const s = content("When you look matters: skip the fire year", "Talk");
  const LW = 5.1;
  txt(s, "AlphaEarth and TESSERA give one embedding per calendar year. A fire in July sits inside its year: that year's embedding is part before, part after.",
    { x: M, y: 1.35, w: LW, h: 1.2, fontSize: 14 });
  txt(s, "MOOSE FIRE, JULY 2022", { x: M, y: 2.85, w: LW, h: 0.3, fontFace: "Montserrat Bold", fontSize: 10.5, color: HEX.ink2, charSpacing: 1 });
  timeline(s, M, LW, 4.0);
  txt(s, "Δr = r₁ − r₂: the change in severity r when the fire year is “after”.", { x: M, y: 4.75, w: LW, h: 0.5, fontSize: 11.5, color: HEX.ink2 });
  fireYearChart(s, M + LW + 0.35, 1.3);
  takeaways(s, [
    "**Using the fire year as “after” lowers severity r by up to 0.49, more than switching models does (largest gap between two models: 0.21). Skip the fire year.",
  ], 6.0);
  source(s, "Decisions 002, 021");
  notes(s, "(40 s) Last, timing. AlphaEarth and TESSERA give one embedding per calendar year. A fire in July sits inside its year, so that year's embedding is part before, part after. If you use the fire year as 'after', the change tracks severity much worse: r drops by up to 0.49. That is more than the gap between any two models, which is at most 0.21. The fix is simple: skip the fire year. Clay embeds a single image, so with Clay you choose the dates.");
}

// GB 8. Close: four takeaways and the QR code
function sCloseShort() {
  const s = pres.addSlide({ masterName: "DARK_CLOSE", sectionTitle: "Talk" });
  s.addText("Takeaways", { placeholder: "title" });
  [[HEX.blue, "Forest vs grass", "On forest fires, embeddings find the burn and track severity, but Landsat ΔNDVI does as well or better. On grass fires, embeddings find the burn where ΔNDVI misses it."],
   [HEX.green, "Unseen fires", TAKE[2]],
   [HEX.yellow, "Timing", TAKE[4]],
   [HEX.coral, "Which one", TAKE[7]],
  ].forEach(([c, head, body], i) => {
    const y = 1.75 + i * 1.12;
    s.addShape(pres.ShapeType.ellipse, { x: M, y: y + 0.08, w: 0.3, h: 0.3, fill: { color: c }, line: { type: "none" } });
    s.addText([{ text: head, options: { fontFace: "Montserrat Bold", color: HEX.yellow, breakLine: true } },
               { text: body, options: { color: HEX.white } }],
      { isTextBox: true, x: M + 0.5, y: y, w: 9.3, h: 1.0, fontFace: THEME.bodyFontFace, fontSize: 15, valign: "top", margin: 0 });
  });
  const qx = 10.6, qy = 3.9, qs = 2.0;
  s.addShape(pres.ShapeType.roundRect, { x: qx, y: qy, w: qs, h: qs, rectRadius: 0.1, fill: { color: HEX.white }, line: { type: "none" }, objectName: "QR card" });
  s.addImage({ path: "img/qr_repo.png", x: qx + 0.08, y: qy + 0.08, w: qs - 0.16, h: qs - 0.16, objectName: "QR code",
    altText: "QR code linking to the project's GitHub repository, github.com/eshanprashar/geo-embeddings." });
  s.addText("CODE AND DATA", { isTextBox: true, x: qx, y: qy + qs + 0.1, w: qs, h: 0.3, align: "center", fontFace: "Montserrat Bold", fontSize: 11, color: HEX.yellow, margin: 0 });
  s.addText("Eshan Prashar  ·  University of Chicago  ·  eshanprashar@uchicago.edu  ·  prashareshan@gmail.com", { isTextBox: true, x: M, y: 6.6, w: 9.9, h: 0.4, fontFace: THEME.bodyFontFace, fontSize: 12, color: HEX.white, margin: 0 });
  notes(s, "(30 s) To sum up. On forest fires, a simple greenness index is enough. Embeddings earn their place where greenness fails, as on grass. On fires they never saw, all of them rank severity well, and Clay also gets the values right. Skip the fire year. And there is no single winner: pick by the job. The code and data are open; scan the code. Thank you.");
}

// GB divider before the backup slides, so the talk cannot run into them by accident
function sBackupDivider() {
  const s = pres.addSlide({ masterName: "DARK_TITLE", sectionTitle: "Backup" });
  s.addText("Backup slides", { placeholder: "title" });
  s.addText("For questions: glossary, the ten fires, beyond an index, recovery, tile size, the scorecard, limits.", { placeholder: "body" });
  notes(s, "Backup slides for questions. Not part of the 5 minutes.");
}

// What to say on the reused slides of the GeoBurst deck (their master notes stay in the master deck)
const SAY = {
  title: "(15 s) Hi, I'm Eshan Prashar from the University of Chicago. Foundation models now turn satellite imagery into embeddings: a list of numbers for every patch of ground. I asked: do they see wildfire?",
  setup: "(45 s) I took ten US fires from 2018 to 2022: seven in forest, three in grass and shrub. For three embeddings, AlphaEarth from Google DeepMind, TESSERA from Cambridge, and Clay, I measured how much each patch changed from before the fire to after: a cosine distance, where zero means unchanged. Then I tested four things against MTBS, the US burn-severity record. Does the change track severity? Does it separate burned from unburned ground? Trained on some fires, does it predict severity on fires it never saw? And does it matter which year's embedding you use? Throughout, the bar to beat is a simple greenness index, Landsat ΔNDVI.",
  grid: "(30 s) To compare products made at different resolutions, I put everything on one grid: 480-metre tiles on MTBS's own 30-metre pixel lattice, so each tile is exactly 16 by 16 MTBS pixels. Tiles inside the perimeter are burned; a 2-kilometre ring around it gives unburned controls. Every product is averaged per tile, so every comparison is on the same ground.",
  marshall: "(30 s) Here's why, at Colorado's Marshall Fire. It burned on 30 December 2021, through dormant grass and into the suburbs, and destroyed about a thousand homes. By the next summer the grass was as green as before, so greenness barely sees the burn. The embedding still picks out the burned area. This is one fire, so it's a picture, not a separate test.",
};

// ======================= Deck order =======================
const ORDER = GB ? [
  ["Talk", [sTitle, sWhatIDid, sGrid, sForestGrassCharts, sMarshall, sUnseenShort, sTimingShort, sCloseShort]],
  ["Backup", [sBackupDivider, sGlossary, sFires, sBeyond, sRecovery, sTileSize, sScorecard, sLimits]],
] : [
  ["Opening", [sTitle, sAgenda, sGlossary]],
  ["Setup", [sWhatIDid, sShortAnswers, sProducts, sFires, sGrid]],
  ["Results", [sForestGrass, sSevExt, sUnseen, sGreenness, sBeyond, sTimingYear, sTimingClay, sRecovery, sTileSize, sScorecard]],   // dividers add the question sections
  ["Close", [sClose]],
  ["Appendix", [sGrassNotes, sMarshall, sLimits]],
];
for (const [name, slides] of ORDER) {
  CUR = name;
  pres.addSection({ title: name });
  slides.forEach(f => f());
}
const OUT = GB ? "agu26_geoburst.pptx" : "agu26_talk.pptx";
(async () => {
  await pres.writeFile({ fileName: OUT });
  await applyTheme(OUT, THEME);
  console.log("written " + OUT + " (" + pres.slides.length + " slides)");
})();
