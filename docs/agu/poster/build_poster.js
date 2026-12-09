// AGU26 poster (#34): 36 x 24 in landscape, cut from the master talk deck (#35, docs/agu/talk/build.js).
// Every number is copied from the deck, whose speaker notes give the source of each.
// Run from docs/agu/poster:  node build_poster.js   (needs `npm install` in docs/agu/talk once)
const path = require("path");
const pptxgen = require(path.join(__dirname, "../talk/node_modules/pptxgenjs"));
const { applyTheme } = require("../talk/apply_theme.js");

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
const PROD = { ndvi: "5E6B70", ae: HEX.blue, tessera: HEX.coral, clay: HEX.purple };
const GROUP = { forest: "2F6A20", grass: "C98E0C" };
const BOLD = "Montserrat Bold", SEMI = "Montserrat SemiBold";

const W = 36, H = 24, M = 0.8, GUT = 0.6, CW = (W - 2 * M - 2 * GUT) / 3;
const COL = [0, 1, 2].map(i => M + i * (CW + GUT));
const Y0 = 4.1, Y1 = 20.55;

const pres = new pptxgen();
pres.defineLayout({ name: "POSTER_36x24", width: W, height: H });
pres.layout = "POSTER_36x24";
pres.theme = { headFontFace: THEME.headFontFace, bodyFontFace: THEME.bodyFontFace };
pres.title = "Do Earth embeddings see fire?";
pres.author = "Eshan Prashar";
pres.defineSlideMaster({ title: "POSTER", background: { color: HEX.white }, objects: [] });
pres.addSection({ title: "Poster" });
const s = pres.addSlide({ masterName: "POSTER", sectionTitle: "Poster" });

// ---------- helpers ----------
function txt(text, o) {
  s.addText(text, Object.assign({ isTextBox: true, fontFace: THEME.bodyFontFace, fontSize: 20, color: HEX.teal,
    margin: 0, valign: "top" }, o));
}
function box(x, y, w, h, fill, name, radius) {
  s.addShape(pres.ShapeType.roundRect, { x, y, w, h, rectRadius: radius == null ? 0.18 : radius,
    fill: { color: fill }, line: { type: "none" }, objectName: name });
}
function pill(i, label, y) {
  box(COL[i], y, CW, 0.75, HEX.teal, "header " + label, 0.375);
  txt(label, { x: COL[i] + 0.35, y, w: CW - 0.7, h: 0.75, fontFace: BOLD, fontSize: 24, color: HEX.white, valign: "middle", charSpacing: 1 });
}
function heading(i, t, y, h) {
  txt(t, { x: COL[i], y, w: CW, h: h || 0.45, fontFace: SEMI, fontSize: 22 });
}
function answer(i, t, y, h) {
  txt(t, { x: COL[i], y, w: CW, h, fontFace: BOLD, fontSize: 19, valign: "middle" });
}
const axisFont = { catAxisLabelFontFace: "Montserrat", valAxisLabelFontFace: "Montserrat", legendFontFace: "Montserrat",
  titleFontFace: "Montserrat", valAxisTitleFontFace: "Montserrat",
  catAxisLabelColor: HEX.teal, valAxisLabelColor: HEX.ink2, catAxisLabelFontSize: 15, valAxisLabelFontSize: 15,
  legendFontSize: 16, legendColor: HEX.teal, valGridLine: { color: HEX.grid, size: 1 }, catGridLine: { style: "none" },
  catAxisLineShow: true, catAxisLineColor: "9AAAB0", valAxisLineShow: false };

// ======================= header =======================
s.addImage({ path: "img/header.png", x: 0, y: 0, w: W, h: 3.6, objectName: "header band" });
txt("Do Earth embeddings see fire?", { x: M, y: 0.4, w: 27, h: 1.35, fontFace: THEME.headFontFace, fontSize: 84, color: HEX.white, valign: "middle" });
txt("An open benchmark of multi-sensor foundation models for wildfire", { x: M, y: 1.78, w: 27, h: 0.7, fontFace: SEMI, fontSize: 36, color: HEX.white, valign: "middle" });
txt([{ text: "Eshan Prashar  ·  University of Chicago  ·  eshanprashar@uchicago.edu  ·  prashareshan@gmail.com", options: { color: HEX.white } },
     { text: "      NH52D-02  ·  GeoBurst talk, Fri 11 Dec, 10:35 PST, Moscone Center 2 South", options: { color: HEX.yellow } }],
  { x: M, y: 2.62, w: 28.4, h: 0.6, fontSize: 20, valign: "middle" });
{
  const qx = 29.55, qy = 0.3, qs = 2.65;
  box(qx, qy, qs, qs, HEX.white, "QR card", 0.12);
  s.addImage({ path: "../talk/img/qr_repo.png", x: qx + 0.1, y: qy + 0.1, w: qs - 0.2, h: qs - 0.2, objectName: "QR code",
    altText: "QR code linking to the project's GitHub repository, github.com/eshanprashar/geo-embeddings." });
  txt("CODE AND DATA", { x: qx - 0.3, y: qy + qs + 0.08, w: qs + 0.6, h: 0.42, fontFace: BOLD, fontSize: 17, color: HEX.yellow, align: "center", valign: "middle", charSpacing: 1 });
}

// ======================= column 1: question and setup =======================
{
  const x = COL[0];
  pill(0, "THE QUESTION AND THE SETUP", Y0);
  txt([
    { text: "Earth foundation models turn satellite imagery into ", options: {} },
    { text: "embeddings", options: { fontFace: SEMI } },
    { text: ": a short list of numbers for every patch of ground. ", options: {} },
    { text: "How well does the change in an embedding, from before a fire to after it, show where the fire burned and how badly? And does it beat a plain greenness index?", options: { fontFace: SEMI } },
  ], { x, y: 5.05, w: CW, h: 2.25, fontSize: 22, lineSpacingMultiple: 1.05 });
  // map + the four inputs
  const my = 7.45, mh = 5.95, mw = mh * 1461 / 1372;
  s.addImage({ path: "img/fire_map.png", x, y: my, w: mw, h: mh, objectName: "fire map",
    altText: "Map of the western US with the ten fire perimeters: seven forest fires (circles) and three grass and shrub fires (squares)." });
  const cx = x + mw + 0.15, cw = COL[0] + CW - cx, ch = 1.39, gap = (mh - 4 * ch) / 3;
  [[PROD.ae, "AlphaEarth", "Google DeepMind. 64 numbers, one per calendar year"],
   [PROD.tessera, "TESSERA v1.1", "Univ. of Cambridge. 128 numbers, one per calendar year"],
   [PROD.clay, "Clay v1.5", "Clay Foundation. 1,024 numbers from one Sentinel-2 scene; I pick the dates"],
   [PROD.ndvi, "Landsat ΔNDVI", "The bar to beat: drop in greenness, Jun–Sep median"],
  ].forEach((p, i) => {
    const y = my + i * (ch + gap);
    box(cx, y, cw, ch, HEX.tint, "input " + p[1]);
    s.addShape(pres.ShapeType.ellipse, { x: cx + 0.2, y: y + 0.155, w: 0.34, h: 0.34, fill: { color: p[0] }, line: { type: "none" } });
    txt(p[1], { x: cx + 0.65, y: y + 0.1, w: cw - 0.8, h: 0.45, fontFace: BOLD, fontSize: 20, valign: "middle" });
    txt(p[2], { x: cx + 0.65, y: y + 0.55, w: cw - 0.8, h: 0.8, fontSize: 15, color: HEX.ink2 });
  });
  txt("Ten western US fires, 2018–2022: seven forest (circles), three grass and shrub (squares). Labels: MTBS.",
    { x, y: my + mh + 0.1, w: CW, h: 0.5, fontSize: 15, color: HEX.ink2 });
  // method flow
  const fy = 14.15;
  txt("FOR EVERY 480 m TILE", { x, y: fy, w: CW, h: 0.4, fontFace: BOLD, fontSize: 18, color: HEX.ink2, charSpacing: 1 });
  const steps = ["Embedding before the fire", "Embedding after the fire", "Cosine distance: how much it changed", "Compared with MTBS"];
  const bw = (CW - 3 * 0.35) / 4, by = fy + 0.5, bh = 1.3;
  steps.forEach((t, i) => {
    const bx = x + i * (bw + 0.35);
    box(bx, by, bw, bh, i === 3 ? HEX.teal : HEX.tint, "step " + (i + 1), 0.12);
    txt(t, { x: bx + 0.12, y: by, w: bw - 0.24, h: bh, fontFace: SEMI, fontSize: 16, align: "center", valign: "middle",
      color: i === 3 ? HEX.white : HEX.teal });
    if (i < 3) s.addShape(pres.ShapeType.line, { x: bx + bw + 0.05, y: by + bh / 2, w: 0.25, h: 0,
      line: { color: HEX.ink2, width: 2.5, endArrowType: "triangle" } });
  });
  // the two scores
  const sy = 16.15, sw = (CW - 0.3) / 2, sh = 1.95;
  [["SEVERITY", "Pearson r of the change with MTBS dNBR, tile by tile, inside the fire"],
   ["EXTENT", "AUC: the chance a burned tile changed more than an unburned one nearby. 0.5 = coin flip, 1 = perfect"],
  ].forEach((c, i) => {
    const bx = x + i * (sw + 0.3);
    box(bx, sy, sw, sh, HEX.white, "score " + c[0]);
    s.addShape(pres.ShapeType.roundRect, { x: bx, y: sy, w: sw, h: sh, rectRadius: 0.18, fill: { type: "none" }, line: { color: HEX.grid, width: 2 } });
    txt(c[0], { x: bx + 0.25, y: sy + 0.15, w: sw - 0.5, h: 0.4, fontFace: BOLD, fontSize: 18, charSpacing: 1 });
    txt(c[1], { x: bx + 0.25, y: sy + 0.6, w: sw - 0.5, h: sh - 0.7, fontSize: 17, color: HEX.ink2 });
  });
  // limits
  const ly = 18.45;
  txt("LIMITS", { x, y: ly, w: CW, h: 0.4, fontFace: BOLD, fontSize: 18, color: HEX.ink2, charSpacing: 1 });
  txt([
    { text: "Ten fires. Grass fires are shown one by one, never pooled; Marshall has too few tiles for a confidence interval.", options: { bullet: true, breakLine: true } },
    { text: "MTBS is itself an estimate; at grass fires it is an initial assessment made close to the fire.", options: { bullet: true, breakLine: true } },
    { text: "Three of many foundation models, at one tile size (480 m; 240 m gives the same ranking).", options: { bullet: true } },
  ], { x, y: ly + 0.42, w: CW, h: Y1 - ly - 0.42, fontSize: 16, color: HEX.ink2, paraSpaceAfter: 4 });
}

// ======================= column 2: severity and extent, no training =======================
{
  const i = 1, x = COL[i];
  pill(i, "1–2  ·  SEVERITY AND EXTENT, NO TRAINING", Y0);
  const cats = ["Camp", "Creek", "Dixie", "Hermits Peak", "Cameron Peak", "Moose", "Schneider Springs", "Marshall", "Shovel Creek", "Woolsey"];
  const N = cats.length, NF = 7, LAY = { x: 0.08, y: 0.13, w: 0.91, h: 0.62 };
  function dotChart(y, h, emb, ndvi, o) {
    const CH = { x, y, w: CW, h };
    s.addChart([
      { type: pres.ChartType.line, data: [{ name: "Landsat ΔNDVI", labels: cats, values: ndvi }],
        options: { chartColors: [PROD.ndvi], lineSize: 0, lineDataSymbol: "diamond", lineDataSymbolSize: 17, lineDataSymbolLineColor: HEX.white, lineDataSymbolLineSize: 1 } },
      { type: pres.ChartType.line, data: [
        { name: "AlphaEarth", labels: cats, values: emb[0] },
        { name: "TESSERA v1.1", labels: cats, values: emb[1] },
        { name: "Clay v1.5", labels: cats, values: emb[2] }],
        // pptxgenjs 3.12 combo: marker fills index chartColors by position in the whole chart (see the deck)
        options: { chartColors: [PROD.ndvi, PROD.ae, PROD.tessera, PROD.clay], lineSize: 0, lineDataSymbol: "circle", lineDataSymbolSize: 15, lineDataSymbolLineColor: HEX.white, lineDataSymbolLineSize: 1 } },
    ], Object.assign({}, axisFont, CH, { layout: LAY, catAxisLabelFontSize: 6, catAxisLabelColor: HEX.white, showLegend: true, legendPos: "t",
      valAxisTitleFontSize: 15, valAxisTitleColor: HEX.ink2, showValAxisTitle: true }, o));
    // forest | grass group boxes under the category labels
    const px = CH.x + LAY.x * CH.w, cw = LAY.w * CH.w / N, yb = CH.y + (LAY.y + LAY.h) * CH.h + 0.05;
    [[0, NF, GROUP.forest, "FOREST FIRES"], [NF, N, GROUP.grass, "GRASS AND SHRUB FIRES"]].forEach(([a, b, col, lab]) => {
      s.addShape(pres.ShapeType.roundRect, { x: px + a * cw + 0.05, y: yb, w: (b - a) * cw - 0.1, h: 0.78, rectRadius: 0.08,
        fill: { type: "none" }, line: { color: col, width: 2, dashType: "dash" }, objectName: "group box " + lab });
      txt(lab, { x: px + a * cw + 0.05, y: yb + 0.82, w: (b - a) * cw - 0.1, h: 0.32, fontFace: BOLD, fontSize: 13, align: "center" });
    });
    // fire names, two lines where needed, under each category (the axis labels are hidden: LibreOffice rotates them)
    cats.forEach((c, k) => txt(c.replace(" ", "\n"), { x: px + k * cw, y: yb + 0.06, w: cw, h: 0.66, fontSize: 13,
      align: "center", valign: "middle" }));
  }
  heading(i, "Severity: does more change go with a worse burn?", 5.05);
  dotChart(5.5, 4.0, [
    [0.869, 0.687, 0.840, 0.816, 0.800, 0.935, 0.917, 0.029, 0.368, 0.584],
    [0.916, 0.897, 0.878, 0.817, 0.793, 0.847, 0.914, 0.175, 0.014, 0.582],
    [0.931, 0.858, 0.846, 0.752, 0.868, 0.869, 0.934, -0.066, 0.355, 0.561],
  ], [0.976, 0.980, 0.969, 0.868, 0.954, 0.971, 0.991, 0.118, 0.292, 0.564], {
    objectName: "severity r chart", valAxisMinVal: -0.2, valAxisMaxVal: 1.0, valAxisMajorUnit: 0.2, valAxisLabelFormatCode: "0.0",
    valAxisTitle: "Severity r" });
  answer(i, "Forest fires: every embedding tracks severity (r 0.69–0.94), but Landsat ΔNDVI tracks it more closely (0.87–0.99). Grass fires: nothing ranks severity well.", 9.6, 1.0);
  heading(i, "Extent: does it separate burned from unburned ground?", 10.75);
  dotChart(11.2, 4.0, [
    [0.989, 0.981, 0.957, 0.964, 0.985, 0.972, 0.997, 0.865, 0.772, 0.968],
    [0.968, 0.962, 0.956, 0.913, 0.986, 0.955, 0.966, 0.853, 0.807, 0.958],
    [0.959, 0.942, 0.945, 0.855, 0.974, 0.934, 0.999, 0.774, 0.804, 0.802],
  ], [0.992, 0.992, 0.986, 0.954, 0.996, 0.985, 1.000, 0.584, 0.603, 0.906], {
    objectName: "extent AUC chart", valAxisMinVal: 0.5, valAxisMaxVal: 1.0, valAxisMajorUnit: 0.1, valAxisLabelFormatCode: "0.0",
    valAxisTitle: "Extent AUC" });
  answer(i, "Grass fires: greenness fails where the embeddings don't. ΔNDVI scores 0.58 at Marshall and 0.60 at Shovel Creek; the embeddings 0.77–0.87. At Shovel Creek, tested once with rules set in advance, all three beat ΔNDVI by 0.17–0.20.", 15.3, 1.25);
  heading(i, "Marshall Fire up close: grass and suburbs, 30 Dec 2021", 16.7);
  const iw = CW, ih = iw * 660 / 2820;
  s.addImage({ path: "img/marshall_extent.png", x, y: 17.2, w: iw, h: ih, objectName: "Marshall extent maps",
    altText: "Marshall Fire tiles: MTBS burned and unburned, then each tile's change ranked for Landsat ΔNDVI (AUC 0.58), AlphaEarth (0.87), TESSERA (0.85) and Clay (0.77)." });
  txt("Blue: 225 unburned tiles nearby. Darker = more change from 2020 to 2022 (rank among these tiles). Burned grass was about as green the next summer, so greenness misses the burn; the embeddings still find it.",
    { x, y: 17.2 + ih + 0.1, w: CW, h: Y1 - (17.2 + ih + 0.1), fontSize: 15, color: HEX.ink2 });
}

// ======================= column 3: trained, timing, which one =======================
{
  const i = 2, x = COL[i];
  pill(i, "4  ·  BEYOND AN INDEX (TRAINED)", Y0);
  txt([
    { text: "Predict MTBS dNBR per tile, trained on four fires and scored on the fifth. ", options: {} },
    { text: "Model A", options: { fontFace: SEMI } }, { text: ": an index alone. ", options: {} },
    { text: "Model B", options: { fontFace: SEMI } }, { text: ": the index plus the embedding's change. Gain Δr = r(B) − r(A); above 0, the embedding adds something.", options: {} },
  ], { x, y: 5.0, w: CW, h: 1.15, fontSize: 18 });
  const cats = ["Camp", "Creek", "Dixie", "Hermits Pk"];
  const GW = (CW - 0.2) / 2;
  const panel = (px, title, vals) => s.addChart(pres.ChartType.bar, [
    { name: "AlphaEarth", labels: cats, values: vals[0] },
    { name: "TESSERA v1.1", labels: cats, values: vals[1] },
    { name: "Clay v1.5", labels: cats, values: vals[2] },
  ], Object.assign({}, axisFont, {
    x: px, y: 6.25, w: GW, h: 4.4, barDir: "col", barGrouping: "clustered", barGapWidthPct: 55, barOverlapPct: -5,
    objectName: "gain chart " + title, chartColors: [PROD.ae, PROD.tessera, PROD.clay], catAxisLabelPos: "low", catAxisLabelFontSize: 14,
    valAxisMinVal: -0.04, valAxisMaxVal: 0.08, valAxisMajorUnit: 0.02, valAxisLabelFormatCode: "+0.00;-0.00;0", valAxisLabelFontSize: 14,
    showTitle: true, title: title, titleFontSize: 17, titleColor: HEX.teal,
    showValAxisTitle: true, valAxisTitle: "Gain in r (Δr)", valAxisTitleFontSize: 14, valAxisTitleColor: HEX.ink2,
    showLegend: true, legendPos: "b", legendFontSize: 14,
  }));
  panel(x, "Over Landsat ΔNDVI (greenness)", [
    [-0.0075, -0.0246, 0.0003, 0.0128], [-0.0021, -0.0143, -0.0045, 0.0652], [0.0184, 0.0093, 0.0190, 0.0322]]);
  panel(x + GW + 0.2, "Over Sentinel-2 ΔNBR (with SWIR)", [
    [-0.0214, -0.0096, -0.0307, -0.0011], [-0.0209, -0.0174, -0.0077, -0.0021], [-0.0030, -0.0042, -0.0073, -0.0362]]);
  answer(i, "Over greenness, Clay adds a little at all four forest fires (Δr 0.01–0.03). Over a shortwave-infrared index from the same scenes, nothing adds: the gain comes from Clay's input image, not the model.", 10.75, 1.35);

  pill(i, "5  ·  TIMING", 12.35);
  txt("up to −0.49", { x, y: 13.2, w: 4.6, h: 1.1, fontFace: THEME.headFontFace, fontSize: 44, color: HEX.coral, valign: "middle" });
  txt("change in severity r, fire year as “after”",
    { x, y: 14.3, w: 4.6, h: 0.6, fontSize: 15, color: HEX.ink2 });
  txt([
    { text: "An annual embedding of the fire year mixes before and after. Used as “after”, it weakens the match with burn severity more than switching models does (largest gap between two models: 0.21). ", options: {} },
    { text: "Skip the fire year.", options: { fontFace: BOLD } },
  ], { x: x + 4.85, y: 13.2, w: CW - 4.85, h: 1.75, fontSize: 17, valign: "middle" });

  pill(i, "8  ·  WHICH ONE WHEN", 15.25);
  const G = "D9EFCB", Y = "FFF3B8", R = "FAD4D4", Nn = HEX.white;
  const rows = [
    ["Severity, forest", ["0.84", Y], ["0.88", Y], ["0.87", Y], ["0.97", G]],
    ["Extent, forest", ["0.98", G], ["0.96", G], ["0.94", G], ["0.99", G]],
    ["Extent, grass", ["0.77–0.97", Y], ["0.81–0.96", Y], ["0.77–0.80", Y], ["0.58–0.91", R]],
    ["Unseen fires: r", ["0.93–0.98", G], ["0.96–0.97", G], ["0.99", G], ["0.95–0.99", G]],
    ["Unseen fires: slope", ["0.65–0.76", Y], ["0.62–0.70", Y], ["0.96–0.99", G], ["0.67–0.78", Y]],
    ["Adds over greenness", ["no", R], ["1 of 4", Y], ["yes, small", G], ["–", Nn]],
    ["Image dates", ["yearly", Nn], ["yearly", Nn], ["you choose", Nn], ["you choose", Nn]],
  ];
  const hc = (t, j) => ({ text: t, options: { fontFace: BOLD, bold: true, color: HEX.white, fill: { color: HEX.teal }, align: j ? "center" : "left" } });
  const lab = (t) => ({ text: t, options: { fontFace: SEMI, fill: { color: HEX.white } } });
  s.addTable([["", "AlphaEarth", "TESSERA", "Clay", "ΔNDVI"].map(hc)]
    .concat(rows.map(r => [lab(r[0])].concat(r.slice(1).map(c => ({ text: c[0], options: { align: "center", fill: { color: c[1] } } }))))),
    { x, y: 16.15, w: CW, colW: [3.2, 1.967, 1.967, 1.967, 1.966], rowH: 0.4, fontFace: THEME.bodyFontFace, fontSize: 15,
      color: HEX.teal, valign: "middle", margin: [0, 0.08, 0, 0.08], border: { type: "solid", pt: 2, color: HEX.white }, objectName: "scorecard" });
  txt("Forest: median of seven fires; grass: range over three. Unseen fires: trained on five fires, scored on three it never saw; slope 1 = right dNBR values. Green good, yellow mixed, red poor (my reading).",
    { x, y: 19.4, w: CW, h: 0.75, fontSize: 13, color: HEX.ink2 });
}

// ======================= footer: eight questions, short answers =======================
{
  const QS = [
    [HEX.blue, "Severity", "Yes on forest fires (median r 0.84–0.88), weakly on grass. Landsat ΔNDVI tracks it more closely (0.97)."],
    [HEX.coral, "Extent", "Yes, at every fire: AUC 0.94–0.98 on forest, 0.77–0.97 on grass, where ΔNDVI drops to about 0.6 at two of three."],
    [HEX.green, "Unseen fires", "Yes: r 0.93–0.995 on three held-out fires. Only Clay also gets the dNBR values right."],
    [HEX.purple, "Beyond an index", "Over greenness, yes. Over a SWIR index, barely; on grass extent AlphaEarth and TESSERA still lead (one fire)."],
    [HEX.yellow, "Timing", "Yes: the fire-year embedding as “after” lowers r by up to 0.49. Clay's image dates decide which map it agrees with."],
    [HEX.blue, "Recovery", "Slowly: at Camp, high-severity tiles closed 38–62% of their 2019 gap in six years. One fire."],
    [HEX.coral, "Tile size", "No change: the ranking of the three embeddings holds at 240 m."],
    [HEX.green, "Which one?", "No single winner: an index where greenness works, embeddings where it fails, Clay when dates or values matter."],
  ];
  const fy = 20.85, fh = 2.55;
  box(M, fy, W - 2 * M, fh, HEX.tint, "short answers", 0.18);
  txt("EIGHT QUESTIONS, SHORT ANSWERS", { x: M + 0.35, y: fy + 0.12, w: 12, h: 0.38, fontFace: BOLD, fontSize: 16, color: HEX.ink2, charSpacing: 1 });
  const cw = (W - 2 * M - 0.7) / 4;
  QS.forEach((q, k) => {
    const cx = M + 0.35 + (k % 4) * cw, cy = fy + 0.55 + Math.floor(k / 4) * 0.98;
    s.addShape(pres.ShapeType.ellipse, { x: cx, y: cy + 0.06, w: 0.46, h: 0.46, fill: { color: q[0] }, line: { type: "none" } });
    txt(String(k + 1), { x: cx, y: cy + 0.06, w: 0.46, h: 0.46, fontFace: THEME.headFontFace, fontSize: 16, color: k === 4 ? HEX.teal : HEX.white, align: "center", valign: "middle" });
    txt([{ text: q[1] + "  ", options: { fontFace: BOLD } }, { text: q[2], options: { color: HEX.ink2 } }],
      { x: cx + 0.62, y: cy, w: cw - 0.85, h: 0.95, fontSize: 14 });
  });
  txt("Data: MTBS (USGS, US Forest Service); Landsat 8/9 and Sentinel-2 via Google Earth Engine; AlphaEarth Foundations (Google DeepMind); TESSERA v1.1 (University of Cambridge); Clay v1.5 (Clay Foundation).   Code and every number: github.com/eshanprashar/geo-embeddings",
    { x: M, y: 23.5, w: W - 2 * M, h: 0.35, fontSize: 12, color: HEX.ink2, valign: "middle" });
}

s.addNotes("AGU26 poster, 36 x 24 in, cut from the master talk deck (docs/agu/talk/build.js); every number is the deck's, and its speaker notes give the sources. Marshall figure: marshall_poster.py, checked against results/extent_a480/auc.csv.");

(async () => {
  await pres.writeFile({ fileName: "agu26_poster.pptx" });
  await applyTheme("agu26_poster.pptx", THEME);
  console.log("wrote agu26_poster.pptx");
})();
