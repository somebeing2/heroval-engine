# Data sources

Downloaded 1 January 2027. No portal or registration site was scraped.

## Used for training and locality Market Rates

- Dataset: House Price Prediction Challenge, `Train.csv`
- Publisher page: https://www.kaggle.com/datasets/anmolkumar/house-price-prediction-challenge
- Licence stated on that page: GPL-2
- Original competition note: collected across property aggregators in India; prices are listing prices
- Download used: https://github.com/Ankur789453/House-Price-Prediction (`train.csv`), because the Kaggle download endpoint returned HTTP 404 without a login
- Rows downloaded: 29,451
- After dedupe and sanity filters: 28,220
- File: `data/raw/india_house_price_challenge_train.csv`
- SHA-256: `b960388685fd0ce4e1935f4854fdf2256b556b7976b134d82aa4972525faa32b`

The published coordinate columns are swapped. `LONGITUDE` holds latitude and `LATITUDE` holds longitude. Training corrects that.

## Also used for training and locality Market Rates

- Dataset: Bengaluru House Price Data
- Publisher page: https://www.kaggle.com/datasets/amitabhajoy/bengaluru-house-price-data
- Licence: CC0 Public Domain, also recorded by OpenML dataset 46284
- Download used: https://github.com/dphi-official/Datasets/blob/master/Bengaluru_House_Data.csv
- Rows: 13,320
- File: `data/raw/bengaluru_house_price_data.csv`
- SHA-256: `23ddf71be7d79a259b62e125b9d56cb531f9d051b0da650c0fe7cc82365a1015`

This file has locality, area, BHK and price, but no RERA flag and no coordinates. It is combined with the House Price Prediction Challenge listings in `adjust_and_benchmark.py` after the same sanity filters and its own RBI HPI adjustment (treated as 2018 listings, see below).

## Time adjustment

Listing prices are brought to Q2 FY2026-27 (Jul-Sep 2026) with the RBI House Price Index, which is built from registered transactions.

- Old city series, base 2010-11: https://measure.thisindianlife.today/data/housing-rbi-2010.csv citing RBI DBIE, vintage 9 October 2026. File: `data/raw/hpi/housing-rbi-2010.csv`
- All-India old series: https://measure.thisindianlife.today/data/bis-property-10cities.csv citing BIS relay of the RBI 10-city index. File: `data/raw/hpi/bis-property-10cities.csv`
- New city series through April 2026, base 2022-23: https://measure.thisindianlife.today/data/housing-rbi-2022.csv
- Q2 FY2026-27 city values, provisional: RBI press release 30 November 2026 (all-India 120.50) and the city table published by Dataful dataset 17611 and LiveMint on 1 December 2026 citing RBI. Stored in `data/raw/hpi/hpi_q2_fy2026_27.csv`

Chain link: `factor = target_index_Q2_FY27 × mean(old index in FY2022-23) / (100 × old index at the listing quarter)`.

Assumptions:
- House Price Prediction Challenge listings are treated as calendar Q2 2020 (RBI quarter starting April 2020). The contest was September 2020; the file has no listing month.
- Bengaluru House Price Data is treated as calendar 2018. OpenML records collection year 2018. Dated availability stamps are mostly 2018, with smaller counts in 2017 and 2019-2021. Most rows say Ready To Move and have no date.
- A city in the old 10-city index uses that city index. Any other city uses the all-India index and is flagged.

## Not used

- Circular / guidance rates: no bulk Bengaluru guidance-value file with a reusable open licence was downloadable. Circular Rate stays a user input.
- OpenStreetMap: not required once listing coordinates were available.
- NHB RESIDEX: not used. The RBI House Price Index is used for the time adjustment instead.
