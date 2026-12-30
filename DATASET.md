# Dataset
**UCI Occupancy Detection**, https://archive.ics.uci.edu/dataset/357/occupancy+detection (CC BY 4.0).
Candanedo & Feldheim (2016), *Accurate occupancy detection of an office room from light, temperature, humidity and CO2
measurements using statistical learning models*, Energy and Buildings.
Files in `data/` are the authors' copies from https://github.com/LuisM78/Occupancy-detection-data

- Features used: CO2, Temperature, Humidity. Light is excluded (no light sensor); HumidityRatio is derived.
- Target: Occupancy (0 empty, 1 occupied), labelled from time-stamped pictures.
- Split: train on datatraining; test on datatest (earlier period) and datatest2 (later period).
- Selection: best mean F1 in 5-fold cross-validation grouped by day, on training data only.
- Limits: one room, a few weeks, narrow temperature and humidity ranges. Not a comfort or focus label.
