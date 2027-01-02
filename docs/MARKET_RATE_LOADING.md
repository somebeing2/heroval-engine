# Market Rate loadings and Circular Rate

This note is for the January 2027 jury presentation. It records what changed after the organisers' feedback:

> The jury observed that while teams have used the Circular Rate for valuation, the loading is supposed to be calculated based on the Market Rate, which was not accounted for in the submissions.

The official PS1 brief asks for fair market value for risk-based lending. It does not define "loading" or "Market Rate". Those terms came from the later jury feedback.

## Current rule

```
Loading amount = loading % × Market Rate × area
Loaded Market Value = Market Rate × area × (1 + sum of loading %)
Reported FMV = Loaded Market Value
Lending / collateral value = Loaded Market Value
Circular Value = Circular Rate × area
```

The reported value is never raised to the Circular Value. Raising a weak market value to the circular rate would inflate collateral exactly when market evidence is weakest.

## Gap flags

Thresholds are configurable on each valuation request:

| Parameter | Default | Flag |
| :--- | ---: | :--- |
| `market_below_circular_ratio` | 1.0 | If Loaded Market Value / Circular Value is below this: `market below circular rate: possible distressed locality or stale circular rate; refer for physical valuation` |
| `market_far_above_circular_ratio` | 1.5 | If the same ratio is above this: flag for review, because a large gap can signal overvaluation or under-declared registration |

## Current demo example

Whitefield, Bangalore, 1,200 sq.ft, with the default lender-policy loadings used by the Streamlit presets: Market Rate ₹9,947/sq.ft from 746 cleaned listings after spelling variants were merged, loading +3%, loaded Market Value ₹122.94 lakhs. Circular Rate is left blank unless a published guidance value is entered.

## Earlier synthetic prototype example

The figures below are from the earlier synthetic prototype. They are not current demo numbers.

## Worked example (Whitefield 3BHK prototype)

Inputs: 1,420 sq.ft, floor 7 of 16, age 2.5 years, 50 ft road, 0.8 km to metro, amenities 9/10, RERA approved, rooftop grade 5.

| Figure | Amount |
| :--- | ---: |
| Previous headline (LightGBM) | ₹141.96 Lakhs |
| Circular Rate | ₹5,800 / sq.ft |
| Circular Value, no loadings | ₹82.36 Lakhs |
| Same prototype loadings wrongly applied to Circular Rate | ₹112.95 Lakhs |
| Prototype Market Rate baseline (synthetic, flagged fallback) | ₹8,200 / sq.ft |
| Unloaded market value | ₹116.44 Lakhs |
| Loadings calculated on Market Rate | ₹43.25 Lakhs |
| Loaded Market Valuation / lending value | ₹159.69 Lakhs |
| Loaded / Circular ratio | 1.94×, flagged for review |

## Electronic City high-risk prototype

Loaded Market Value is ₹53.00 Lakhs with the preset inputs. Circular Value is ₹67.20 Lakhs. The engine does not raise FMV to ₹67.20 Lakhs. It flags: `market below circular rate: possible distressed locality or stale circular rate; refer for physical valuation`.

These Market Rate and Circular Rate figures are the synthetic prototype baselines already stored in this repository. They are not live market quotes.

## Questions for the clarification session

1. Should Market Rate mean the unloaded locality rate, with property loadings applied afterwards, or a property-specific market quote that already includes floor and amenities?
2. Should loadings be additive percentages of Market Rate, or multiplicative factors?
3. Which loadings does the problem statement require: floor, amenities, view, age, frontage, corner plot, parking?
4. Should Circular Rate still receive statutory stamp-duty loadings, kept separate from the market valuation?
5. Are the default gap thresholds of 1.0× and 1.5× the review levels the jury wants?
6. Is a flagged prototype baseline acceptable for the demo, or must every valuation require a supplied Market Rate?
