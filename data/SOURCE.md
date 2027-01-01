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

## Downloaded, not mixed into the rate table

- Dataset: Bengaluru House Price Data
- Publisher page: https://www.kaggle.com/datasets/amitabhajoy/bengaluru-house-price-data
- Licence: CC0 Public Domain, also recorded by OpenML dataset 46284
- Download used: https://github.com/dphi-official/Datasets/blob/master/Bengaluru_House_Data.csv
- Rows: 13,320
- File: `data/raw/bengaluru_house_price_data.csv`
- SHA-256: `23ddf71be7d79a259b62e125b9d56cb531f9d051b0da650c0fe7cc82365a1015`

This file has locality, area, BHK and price, but no RERA flag and no coordinates. It was kept separate so the Market Rate table has one price definition.

## Not used

- Circular / guidance rates: no bulk Bengaluru guidance-value file with a reusable open licence was downloadable. Circular Rate stays a user input.
- OpenStreetMap: not required once listing coordinates were available.
- RBI HPI / NHB RESIDEX: not applied. The listing file has no transaction date, so a time adjustment would be invented.
