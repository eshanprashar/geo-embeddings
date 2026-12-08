# LinkedIn post (#128), draft 3

Image: `marshall_card.png` (1200 × 1500, 4:5), made by `marshall_card.py`.

---

How well can general-purpose AI models of the Earth's surface see wildfire? Google DeepMind's AlphaEarth, Cambridge's TESSERA and the Clay Foundation's model turn satellite imagery into "embeddings": a short list of numbers for every patch of ground. At ten western US fires, I measured how much each patch's embedding changed from before to after the fire (cosine distance). I compared that change with the US burn-severity record (MTBS), side by side with a simple greenness index (Landsat ΔNDVI).

What I found:
• Forest fires: change in all three embeddings separates burned from unburned ground and tracks how severe the burn was, with no training. The simple greenness index does just as well.
• Grass fires: greenness fails; the embeddings don't. I scored how often a burned patch changed more than an unburned one using AUC score (0.5 = coin flip, 1 = perfect). At Colorado's Marshall Fire (grass and suburbs, about 1,000 homes lost), greenness scored 0.58, against AlphaEarth 0.87, TESSERA 0.85 and Clay 0.77. At Idaho's Shovel Creek Fire, a summer fire in grass and sagebrush rather than a winter fire at a town's edge, the pattern held: greenness 0.60, embeddings 0.77–0.81.
• Timing matters. An annual embedding from the year of the fire mixes before and after, and that weakens the match with burn severity more than switching models does.
• No clear winner among the three: which one leads changes from fire to fire. My take: for forest fires a plain index is enough, and embeddings earn their place where greenness fails. AlphaEarth and TESSERA are ready-made yearly layers. Clay takes more work (you run it on images you choose), but it lets you match the image dates and gave the most accurate predictions on fires it had never seen.

I'm presenting this as a 5-minute GeoBurst talk at #AGU26: NH52D-02, Friday 11 Dec, 10:35 PST, Moscone Center, 2 South. Code and data: github.com/eshanprashar/geo-embeddings

#RemoteSensing #Wildfire #FoundationModels #GeoAI #EarthObservation

---

## Sources (every number is in the master deck)
- Forest fires: seven-fire medians, extent AUC 0.94–0.98 for the embeddings vs 0.99 for ΔNDVI; severity r 0.84–0.88 vs 0.97 (decision 023; deck slides 9–13).
- Marshall: extent AUC ΔNDVI 0.584, AlphaEarth 0.865, TESSERA 0.853, Clay 0.774 (013; `results/extent_a480/auc.csv`). One fire, 75 burned tiles, no CI. The image script checks these values.
- Shovel Creek: the pre-registered stress test (019). Every embedding beats ΔNDVI by 0.17–0.20, with all CIs above 0.
- Timing: the fire-year embedding as "after" lowers r by up to 0.49, against a largest gap between two models at any fire of 0.21 (002, 021).
- Shovel Creek's cover: grass 60% by summer NDVI (deck, fires table); ignition July 2021 (Marshall: 30 Dec 2021, grass and suburbs).
- Clay on unseen fires: held-out r 0.987–0.995, slope 0.96–0.99, against 0.62–0.78 for the others (014, #130).
- No clear winner: the product ranking changed on the held-out fires (017).
- Wording rules: grass fires are reported fire by fire, never pooled; ΔNDVI comes first; no product ranking from medians.
