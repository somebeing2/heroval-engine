# Feature research: what drives Indian residential prices

This note lists price drivers used by valuers, lenders, researchers, and buyers, and marks which ones this prototype can compute. It is research for feature design. It is not a claim that the current model uses every driver.

## Drivers found

| Driver | Why it matters | Sources | Feasible here? |
| :--- | :--- | :--- | :--- |
| Location / micro-market | Largest price difference across a city | [RBI Mumbai hedonic note](https://www.rbi.org.in/Scripts/bs_viewcontent.aspx?Id=2108); [Knight Frank MMR note](https://content.knightfrank.com/research/1043/documents/en/mumbai-infrastructure-development-analysis-3771.pdf); [Reddit discussion of Bangalore core vs outskirts](https://www.reddit.com/r/indianrealestate/comments/1kc83o3/stop_saying_the_prices_are_high_in_bangalore/) | Yes: city, locality, coordinates |
| Floor area | Price rises with area; rate can fall as rooms rise for a given area | RBI hedonic note above; [NCR quantile study](https://doi.org/10.1108/pm-01-2025-0002) | Yes: listed area, log area, area per BHK |
| Floor level | Higher floors often carry a premium | RBI hedonic note; [Kolkata PLC study](https://www.dpublication.com/wp-content/uploads/2025/02/41-3979.pdf) | No floor field in the listing files |
| Age and condition | Older stock prices differently from new stock | NCR study; [Bangalore buyer discussion](https://www.reddit.com/r/BangaloreRealEstates/comments/1vwvlhw/same_locality_different_price_what_really_changes/) | No age field. Ready-to-move and under-construction are partial proxies |
| Amenities, parking, lift | Project amenities affect price | NCR study; [Pune Balewadi hedonic study](http://um.ase.ro/no144/5.pdf) | Not in the listing files. OSM nearby amenities are a neighbourhood proxy only |
| Metro, rail, employment access | Commute and connectivity | Knight Frank MMR note; [Knight Frank zone method](https://content.knightfrank.com/research/1006/documents/en/report-2016-3583.pdf); [Hyderabad gated-housing study](https://doi.org/10.5958/2231-3915.2015.00012.7) | Yes, from OpenStreetMap where coordinates exist |
| Schools, hospitals, shops, parks, lakes | Social infrastructure and setting | IBBI land-and-building report format asks for connectivity and social infrastructure: [IBBI format PDF](https://ibbi.gov.in/uploads/legalframwork/9d426e3d5c806a7a8f763103960345ea.pdf) | Yes, from OpenStreetMap where coordinates exist |
| Road width, frontage, corner | Access and saleability | IBBI plus/minus factors summarised in [valuer exam notes](https://pritas.in/finance/finance-content/ibbi-valuation-land-building/chapter-11); Bangalore practitioner notes on road width | Road width is not in the listing files. Distance to a mapped highway is a weak proxy |
| RERA, approvals, title | Lawful use and buyer confidence | IBBI format, governance factors; RBI HFC valuation annex requires a realistic realisable value: [RBI Master Direction, Annex XIV](https://rbidocs.rbi.org.in/rdocs/content/pdfs/MD100017022021_A.pdf) | RERA flag only. Title, OC, and khata are not in the files |
| Sale vs resale, ready vs under construction | First sale and completion status | RBI hedonic note; Hyderabad study | Yes |
| Seller type | Dealer, owner, or builder listings can differ | Listing-file field; practitioner comments on developer brand | Yes: posted-by |
| Comparable sales | Market approach used by valuers | RBI HFC annex asks for a reasonably estimated realisable value; bank technical reports use comparables | Yes: nearby training listings, computed inside each fold |
| Construction and land cost, demand-supply | City-level price movement | [Anarock residential report](https://websitemedia.anarock.com/media/ANAROCK_Residential_Annual_Report_2023_2a86a6f1e7.pdf) | Not at listing level. City identity is only a coarse stand-in |

## What this round will test

Computable candidates:

- log area and area per BHK
- posted-by, RERA, resale, ready-to-move, under-construction
- city tier
- OpenStreetMap distances and 1 km / 2 km counts for metro or rail, highways, schools, hospitals, malls, parks, and lakes
- distance to the city listing centroid, used only as a rough centre proxy
- leak-free k-nearest comparable rate from training-fold listings

Not tested, because the fields are absent: floor, age, parking, view, road width, carpet versus super built-up, title, and flood.

OpenStreetMap data is used under the Open Database License. Cached extracts are stored in `data/processed/osm/`.
