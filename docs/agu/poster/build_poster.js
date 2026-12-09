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

// M = 1 in: the print shop's safe zone (no text, box or image within 1 in of the edge; only the header band bleeds)
const W = 36, H = 24, M = 1.0, GUT = 0.6, CW = (W - 2 * M - 2 * GUT) / 3;
const COL = [0, 1, 2].map(i => M + i * (CW + GUT));
const HB = 3.95, Y0 = 6.85, Y1 = 22.5;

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
s.addImage({ path: "img/header.png", x: 0, y: 0, w: W, h: HB, objectName: "header band" });
txt("Do Earth embeddings see fire?", { x: M, y: 1.08, w: 27.5, h: 1.2, fontFace: THEME.headFontFace, fontSize: 84, color: HEX.white, valign: "middle" });
txt("A comparative analysis of multi-sensor foundation models for wildfire", { x: M, y: 2.27, w: 27.5, h: 0.62, fontFace: SEMI, fontSize: 36, color: HEX.white, valign: "middle" });
txt([{ text: "Eshan Prashar  ·  University of Chicago  ·  eshanprashar@uchicago.edu  ·  prashareshan@gmail.com", options: { color: HEX.white } },
     { text: "      NH52D-02  ·  GeoBurst talk, Fri 11 Dec, 10:35 PST, Moscone Center 2 South", options: { color: HEX.yellow } }],
  { x: M, y: 3.0, w: 28.2, h: 0.5, fontSize: 20, valign: "middle" });
{
  const qx = 29.6, qy = 1.0, qs = 2.3;
  box(qx, qy, qs, qs, HEX.white, "QR card", 0.12);
  s.addImage({ path: "../talk/img/qr_repo.png", x: qx + 0.1, y: qy + 0.1, w: qs - 0.2, h: qs - 0.2, objectName: "QR code",
    altText: "QR code linking to the project's GitHub repository, github.com/eshanprashar/geo-embeddings." });
  txt("CODE AND DATA", { x: qx - 0.3, y: qy + qs + 0.05, w: qs + 0.6, h: 0.4, fontFace: BOLD, fontSize: 17, color: HEX.yellow, align: "center", valign: "middle", charSpacing: 1 });
}

// ======================= key findings, under the header =======================
{
  const KF = [
    [HEX.blue, "Severity", "On forest fires, embedding change tracks MTBS severity (median r 0.84–0.88); Landsat ΔNDVI tracks it more closely (0.97). On grass fires, nothing does well."],
    [HEX.coral, "Extent", "Embedding change separates burned from unburned ground: AUC 0.94–0.98 on forest fires, 0.77–0.97 on grass, where ΔNDVI drops to about 0.6 at two of three."],
    [HEX.green, "Unseen fires", "Trained on five fires and tested on three new ones, all four rank the tiles well (r 0.93–0.99). Clay also gets the dNBR values right (R² 0.92–0.99)."],
    [HEX.purple, "Beyond an index", "Clay adds a little over greenness (Δr 0.01–0.03). Over a shortwave-infrared index, close to the dNBR target itself, nothing adds."],
    [HEX.yellow, "Timing", "Using the fire year's annual embedding as “after” lowers severity r by up to 0.49, more than switching models does. Skip the fire year."],
    [HEX.blue, "Recovery", "At Camp, high-severity tiles closed 38–62% of their 2019 gap in six years (one fire)."],
    [HEX.coral, "Tile size", "The three embeddings rank the same at 240 m as at 480 m."],
    [HEX.green, "Which one", "An index where greenness works; embeddings where it fails; Clay when image dates or predicted values matter."],
  ];
  const fy = HB + 0.25, fh = Y0 - 0.25 - fy, rh = (fh - 0.62) / 2;
  box(M, fy, W - 2 * M, fh, HEX.tint, "key findings", 0.18);
  txt("KEY FINDINGS", { x: M + 0.35, y: fy + 0.14, w: 12, h: 0.38, fontFace: BOLD, fontSize: 17, color: HEX.ink2, charSpacing: 1 });
  const cw = (W - 2 * M - 0.7) / 4;
  KF.forEach((q, k) => {
    const cx = M + 0.35 + (k % 4) * cw, cy = fy + 0.58 + Math.floor(k / 4) * rh;
    s.addShape(pres.ShapeType.ellipse, { x: cx, y: cy + 0.04, w: 0.36, h: 0.36, fill: { color: q[0] }, line: { type: "none" } });
    txt([{ text: q[1] + "  ", options: { fontFace: BOLD } }, { text: q[2], options: { color: HEX.ink2 } }],
      { x: cx + 0.55, y: cy, w: cw - 0.85, h: rh - 0.05, fontSize: 15 });
  });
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
  ], { x, y: Y0 + 0.95, w: CW, h: 2.0, fontSize: 21, lineSpacingMultiple: 1.05 });
  // map + the four inputs
  const my = Y0 + 2.9, mh = 5.6, mw = mh * 1870 / 1756;
  s.addImage({ path: "img/fire_map.png", x, y: my, w: mw, h: mh, objectName: "fire map",
    altText: "Map of the western US with the ten fire perimeters: seven forest fires (circles) and three grass and shrub fires (squares)." });
  const cx = x + mw + 0.15, cw = COL[0] + CW - cx, ch = 1.3, gap = (mh - 4 * ch) / 3;
  [[PROD.ae, "AlphaEarth", "Google DeepMind. 64 numbers, one per calendar year"],
   [PROD.tessera, "TESSERA v1.1", "Univ. of Cambridge. 128 numbers, one per calendar year"],
   [PROD.clay, "Clay v1.5", "Clay Foundation. 1,024 numbers from one Sentinel-2 scene; I pick the dates"],
   [PROD.ndvi, "Landsat ΔNDVI", "The bar to beat: drop in greenness, Jun–Sep median"],
  ].forEach((p, i) => {
    const y = my + i * (ch + gap);
    box(cx, y, cw, ch, HEX.tint, "input " + p[1]);
    s.addShape(pres.ShapeType.ellipse, { x: cx + 0.2, y: y + 0.13, w: 0.32, h: 0.32, fill: { color: p[0] }, line: { type: "none" } });
    txt(p[1], { x: cx + 0.62, y: y + 0.07, w: cw - 0.75, h: 0.44, fontFace: BOLD, fontSize: 19, valign: "middle" });
    txt(p[2], { x: cx + 0.62, y: y + 0.5, w: cw - 0.75, h: 0.72, fontSize: 14, color: HEX.ink2 });
  });
  txt("Ten western US fires, 2018–2022: seven forest (circles), three grass and shrub (squares). Labels: MTBS.",
    { x, y: my + mh + 0.08, w: CW, h: 0.45, fontSize: 15, color: HEX.ink2 });
  // method flow
  const fy = my + mh + 0.7;
  txt("FOR EVERY 480 m TILE", { x, y: fy, w: CW, h: 0.4, fontFace: BOLD, fontSize: 18, color: HEX.ink2, charSpacing: 1 });
  const steps = ["Embedding before the fire", "Embedding after the fire", "Cosine distance: how much it changed", "Compared with MTBS"];
  const bw = (CW - 3 * 0.35) / 4, by = fy + 0.48, bh = 1.2;
  steps.forEach((t, i) => {
    const bx = x + i * (bw + 0.35);
    box(bx, by, bw, bh, i === 3 ? HEX.teal : HEX.tint, "step " + (i + 1), 0.12);
    txt(t, { x: bx + 0.12, y: by, w: bw - 0.24, h: bh, fontFace: SEMI, fontSize: 16, align: "center", valign: "middle",
      color: i === 3 ? HEX.white : HEX.teal });
    if (i < 3) s.addShape(pres.ShapeType.line, { x: bx + bw + 0.05, y: by + bh / 2, w: 0.25, h: 0,
      line: { color: HEX.ink2, width: 2.5, endArrowType: "triangle" } });
  });
  // the two scores
  const sy = by + bh + 0.25, sw = (CW - 0.3) / 2, sh = 1.75;
  [["SEVERITY", "Pearson r of the change with MTBS dNBR, tile by tile, inside the fire"],
   ["EXTENT", "AUC: the chance a burned tile changed more than an unburned one nearby. 0.5 = coin flip, 1 = perfect"],
  ].forEach((c, i) => {
    const bx = x + i * (sw + 0.3);
    box(bx, sy, sw, sh, HEX.white, "score " + c[0]);
    s.addShape(pres.ShapeType.roundRect, { x: bx, y: sy, w: sw, h: sh, rectRadius: 0.18, fill: { type: "none" }, line: { color: HEX.grid, width: 2 } });
    txt(c[0], { x: bx + 0.25, y: sy + 0.13, w: sw - 0.5, h: 0.4, fontFace: BOLD, fontSize: 18, charSpacing: 1 });
    txt(c[1], { x: bx + 0.25, y: sy + 0.55, w: sw - 0.5, h: sh - 0.62, fontSize: 16, color: HEX.ink2 });
  });
  // limits
  const ly = sy + sh + 0.3;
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
  pill(i, "SEVERITY AND EXTENT, NO TRAINING", Y0);
  const cats = ["Camp", "Creek", "Dixie", "Hermits Peak", "Cameron Peak", "Moose", "Schneider Springs", "Marshall", "Shovel Creek", "Woolsey"];
  const N = cats.length, NF = 7;
  function dotChart(y, h, emb, ndvi, o) {
    const CH = { x, y, w: CW, h }, LAY = { x: 0.08, y: 0.13, w: 0.91, h: 0.62 };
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
      s.addShape(pres.ShapeType.roundRect, { x: px + a * cw + 0.05, y: yb, w: (b - a) * cw - 0.1, h: 0.74, rectRadius: 0.08,
        fill: { type: "none" }, line: { color: col, width: 2, dashType: "dash" }, objectName: "group box " + lab });
      txt(lab, { x: px + a * cw + 0.05, y: yb + 0.77, w: (b - a) * cw - 0.1, h: 0.3, fontFace: BOLD, fontSize: 13, align: "center" });
    });
    // fire names, two lines where needed, under each category (the axis labels are hidden: LibreOffice rotates them)
    cats.forEach((c, k) => txt(c.replace(" ", "\n"), { x: px + k * cw, y: yb + 0.05, w: cw, h: 0.64, fontSize: 13,
      align: "center", valign: "middle" }));
    return yb + 1.07;   // bottom of the group labels
  }
  heading(i, "Severity: does more change go with a worse burn?", Y0 + 0.95);
  let yb = dotChart(Y0 + 1.4, 3.45, [
    [0.869, 0.687, 0.840, 0.816, 0.800, 0.935, 0.917, 0.029, 0.368, 0.584],
    [0.916, 0.897, 0.878, 0.817, 0.793, 0.847, 0.914, 0.175, 0.014, 0.582],
    [0.931, 0.858, 0.846, 0.752, 0.868, 0.869, 0.934, -0.066, 0.355, 0.561],
  ], [0.976, 0.980, 0.969, 0.868, 0.954, 0.971, 0.991, 0.118, 0.292, 0.564], {
    objectName: "severity r chart", valAxisMinVal: -0.2, valAxisMaxVal: 1.0, valAxisMajorUnit: 0.2, valAxisLabelFormatCode: "0.0",
    valAxisTitle: "Severity r" });
  answer(i, "Forest fires: every embedding tracks severity (r 0.69–0.94), but Landsat ΔNDVI tracks it more closely (0.87–0.99). Grass fires: nothing ranks severity well.", yb + 0.05, 0.95);
  heading(i, "Extent: does it separate burned from unburned ground?", yb + 1.1);
  yb = dotChart(yb + 1.55, 3.45, [
    [0.989, 0.981, 0.957, 0.964, 0.985, 0.972, 0.997, 0.865, 0.772, 0.968],
    [0.968, 0.962, 0.956, 0.913, 0.986, 0.955, 0.966, 0.853, 0.807, 0.958],
    [0.959, 0.942, 0.945, 0.855, 0.974, 0.934, 0.999, 0.774, 0.804, 0.802],
  ], [0.992, 0.992, 0.986, 0.954, 0.996, 0.985, 1.000, 0.584, 0.603, 0.906], {
    objectName: "extent AUC chart", valAxisMinVal: 0.5, valAxisMaxVal: 1.0, valAxisMajorUnit: 0.1, valAxisLabelFormatCode: "0.0",
    valAxisTitle: "Extent AUC" });
  answer(i, "Grass fires: greenness fails where the embeddings don't. ΔNDVI scores 0.58 at Marshall and 0.60 at Shovel Creek; the embeddings 0.77–0.87. At Shovel Creek, tested once with rules set in advance, all three beat ΔNDVI by 0.17–0.20.", yb + 0.05, 1.25);
  const my = yb + 1.4;
  heading(i, "Marshall Fire up close: a winter fire in grass and suburbs", my);
  const iw = CW, ih = iw * 660 / 2820;
  s.addImage({ path: "img/marshall_extent.png", x, y: my + 0.5, w: iw, h: ih, objectName: "Marshall extent maps",
    altText: "Marshall Fire tiles: MTBS burned and unburned, then each tile's change ranked for Landsat ΔNDVI (AUC 0.58), AlphaEarth (0.87), TESSERA (0.85) and Clay (0.77)." });
  txt("It burned in one day, 30 Dec 2021, when the grass was dormant; by the next summer the grass had grown back, so summer greenness barely changed. Darker = more change, 2020 to 2022. Blue: 225 unburned tiles nearby.",
    { x, y: my + 0.5 + ih + 0.08, w: CW, h: Y1 - (my + 0.5 + ih + 0.08), fontSize: 15, color: HEX.ink2 });
}

// ======================= column 3: trained, timing, which one =======================
{
  const i = 2, x = COL[i];
  pill(i, "BEYOND AN INDEX (TRAINED)", Y0);
  txt([
    { text: "Predict MTBS dNBR per tile: train on four study fires, score on the fifth. ", options: {} },
    { text: "Model A", options: { fontFace: SEMI } }, { text: ": an index alone. ", options: {} },
    { text: "Model B", options: { fontFace: SEMI } }, { text: ": the index plus the embedding's change. Gain Δr = r(B) − r(A); above 0, the embedding adds something.", options: {} },
  ], { x, y: Y0 + 0.9, w: CW, h: 1.1, fontSize: 17 });
  const cats = ["Camp", "Creek", "Dixie", "Hermits Pk"];
  const GW = (CW - 0.2) / 2, gy = Y0 + 2.05, gh = 3.75;
  const panel = (px, title, vals) => s.addChart(pres.ChartType.bar, [
    { name: "AlphaEarth", labels: cats, values: vals[0] },
    { name: "TESSERA v1.1", labels: cats, values: vals[1] },
    { name: "Clay v1.5", labels: cats, values: vals[2] },
  ], Object.assign({}, axisFont, {
    x: px, y: gy, w: GW, h: gh, barDir: "col", barGrouping: "clustered", barGapWidthPct: 55, barOverlapPct: -5,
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
  const ay = gy + gh + 0.08;
  answer(i, "Over greenness, Clay adds a little at all four forest fires (Δr 0.01–0.03). Over a shortwave-infrared (SWIR) index from the same scenes, nothing adds.", ay, 0.95);
  // the caveat: dNBR is itself a SWIR index, so this test leaves an embedding little room
  const ny = ay + 1.05, nh = 1.55;
  box(x, ny, CW, nh, HEX.tint, "narrow test note", 0.14);
  txt([
    { text: "A narrow test. ", options: { fontFace: BOLD, color: HEX.teal } },
    { text: "The target, MTBS dNBR, is itself a SWIR index, which leaves an embedding little room. To measure what an embedding adds beyond its imagery, I next need targets not built from the same bands: field-plot severity (CBI), building damage, recovery in later years.", options: {} },
  ], { x: x + 0.3, y: ny + 0.12, w: CW - 0.6, h: nh - 0.24, fontSize: 16, color: HEX.ink2, valign: "middle" });

  const ty = ny + nh + 0.25;
  pill(i, "TIMING", ty);
  txt("up to −0.49", { x, y: ty + 0.85, w: 4.6, h: 0.95, fontFace: THEME.headFontFace, fontSize: 44, color: HEX.coral, valign: "middle" });
  txt("change in severity r, fire year as “after”",
    { x, y: ty + 1.8, w: 4.6, h: 0.55, fontSize: 15, color: HEX.ink2 });
  txt([
    { text: "An annual embedding of the fire year mixes before and after. Used as “after”, it weakens the match with burn severity more than switching models does (largest gap between two models: 0.21). ", options: {} },
    { text: "Skip the fire year.", options: { fontFace: BOLD } },
  ], { x: x + 4.85, y: ty + 0.85, w: CW - 4.85, h: 1.55, fontSize: 16, valign: "middle" });

  const wy = ty + 2.55;
  pill(i, "WHICH ONE WHEN", wy);
  const G = "D9EFCB", Y = "FFF3B8", R = "FAD4D4", Nn = HEX.white;
  const rows = [
    ["Severity, forest", ["0.84", Y], ["0.88", Y], ["0.87", Y], ["0.97", G]],
    ["Extent, forest", ["0.98", G], ["0.96", G], ["0.94", G], ["0.99", G]],
    ["Extent, grass", ["0.77–0.97", Y], ["0.81–0.96", Y], ["0.77–0.80", Y], ["0.58–0.91", R]],
    ["Unseen: ranking (r)", ["0.93–0.98", G], ["0.96–0.97", G], ["0.99", G], ["0.95–0.99", G]],
    ["Unseen: values (R²)", ["0.81–0.91", Y], ["0.78–0.82", Y], ["0.92–0.99", G], ["0.82–0.94", Y]],
    ["Adds over greenness", ["no", R], ["1 of 4", Y], ["yes, small", G], ["–", Nn]],
    ["Image dates", ["yearly", Nn], ["yearly", Nn], ["you choose", Nn], ["you choose", Nn]],
  ];
  const hc = (t, j) => ({ text: t, options: { fontFace: BOLD, bold: true, color: HEX.white, fill: { color: HEX.teal }, align: j ? "center" : "left" } });
  const lab = (t) => ({ text: t, options: { fontFace: SEMI, fill: { color: HEX.white } } });
  const c0 = 3.45, cn = (CW - c0) / 4, rh = 0.37;
  s.addTable([["", "AlphaEarth", "TESSERA", "Clay", "ΔNDVI"].map(hc)]
    .concat(rows.map(r => [lab(r[0])].concat(r.slice(1).map(c => ({ text: c[0], options: { align: "center", fill: { color: c[1] } } }))))),
    { x, y: wy + 0.9, w: CW, colW: [c0, cn, cn, cn, cn], rowH: rh, fontFace: THEME.bodyFontFace, fontSize: 15,
      color: HEX.teal, valign: "middle", margin: [0, 0.08, 0, 0.08], border: { type: "solid", pt: 2, color: HEX.white }, objectName: "scorecard" });
  const fy = wy + 0.9 + 8 * rh + 0.08;
  txt("Forest: median of seven fires; grass: range over three. Unseen: trained on the five study fires, scored on three it never saw. Green good, yellow mixed, red poor (my reading).",
    { x, y: fy, w: CW, h: Y1 - fy, fontSize: 13, color: HEX.ink2 });
}

// ======================= footer: data credits =======================
txt("Data: MTBS (USGS, US Forest Service); Landsat 8/9 and Sentinel-2 via Google Earth Engine; AlphaEarth Foundations (Google DeepMind); TESSERA v1.1 (University of Cambridge); Clay v1.5 (Clay Foundation).   Code and every number: github.com/eshanprashar/geo-embeddings",
  { x: M, y: Y1 + 0.12, w: W - 2 * M, h: 0.36, fontSize: 12, color: HEX.ink2, valign: "middle" });

s.addNotes("AGU26 poster, 36 x 24 in, cut from the master talk deck (docs/agu/talk/build.js); every number is the deck's, and its speaker notes give the sources. Marshall figure: marshall_poster.py, checked against results/extent_a480/auc.csv. Safe zone: nothing within 1 in of the edge except the header band's background.");

(async () => {
  await pres.writeFile({ fileName: "agu26_poster.pptx" });
  await applyTheme("agu26_poster.pptx", THEME);
  console.log("wrote agu26_poster.pptx");
})();
