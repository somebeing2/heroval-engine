# Market Rate loadings and Circular Rate

This note is for the January 2027 jury presentation. It records what changed after the organisers' feedback:

> The jury observed that while teams have used the Circular Rate for valuation, the loading is supposed to be calculated based on the Market Rate, which was not accounted for in the submissions.

The official Problem Statement text is not in this repository. The public challenge summary asks for fair market value using transaction data, government records, and property attributes. It does not define "loading" or "Market Rate" in the files we have. The rules below follow the jury sentence and are flagged for the clarification session.

## Before

* The headline value was a LightGBM estimate.
* Circle Rate was a model feature, a conformal floor, and `Circle Rate × area`.
* Explainability percentages were applied to the synthetic micro-market `base_sqft`.
* There was no Market Rate input, and the word "loading" did not appear in the code.
* Circle Value itself had no property loadings.

## After

```
Loading amount = loading % × Market Rate × area
Loaded Market Value = Market Rate × area × (1 + sum of loading %)
Circular Value = Circular Rate × area
Reported FMV = max(Loaded Market Value, Circular Value)
```

* Loadings are calculated on Market Rate.
* Circular Rate remains the statutory reference / floor.
* `market_rate_sqft` is an explicit input.
* If Market Rate is omitted, the prototype micro-market baseline is used and flagged.
* Circular Rate is never copied into Market Rate as a silent fallback.

## Worked example (Whitefield 3BHK prototype)

Inputs: 1,420 sq.ft, floor 7 of 16, age 2.5 years, 50 ft road, 0.8 km to metro, amenities 9/10, RERA approved.

| Figure | Amount |
| :--- | ---: |
| Previous headline (LightGBM) | ₹141.96 Lakhs |
| Circular Rate | ₹5,800 / sq.ft |
| Circular Value, no loadings | ₹82.36 Lakhs |
| Same prototype loadings wrongly applied to Circular Rate | ₹112.95 Lakhs |
| Prototype Market Rate baseline (synthetic, flagged fallback) | ₹8,200 / sq.ft |
| Unloaded market value | ₹116.44 Lakhs |
| Loadings calculated on Market Rate | ₹43.25 Lakhs |
| Loaded Market Valuation (new headline) | ₹159.69 Lakhs |

The ₹159.69 Lakhs figure uses rooftop grade 5, matching the Whitefield preset. If rooftop grade is left at the engine default of 4, the same case is ₹156.78 Lakhs.

These Market Rate and Circular Rate figures are the synthetic prototype baselines already stored in this repository. They are not live market quotes.

## Questions for the clarification session

1. Should Market Rate mean the unloaded locality rate, with property loadings applied afterwards, or a property-specific market quote that already includes floor and amenities?
2. Should loadings be additive percentages of Market Rate, or multiplicative factors?
3. Which loadings does the problem statement require: floor, amenities, view, age, frontage, corner plot, parking?
4. Should Circular Rate still receive statutory stamp-duty loadings, kept separate from the market valuation?
5. If loaded Market Value is below Circular Value, should the reported figure be raised to the Circular floor?
6. Is a flagged prototype baseline acceptable for the demo, or must every valuation require a supplied Market Rate?
