
# AI-Based Smart Navigation System

A Google Maps-inspired navigation system built using Python, Streamlit, and open-source APIs.

## Features

* Real-world map visualization (OpenStreetMap)
* Route calculation using OSRM
* Distance and ETA estimation
* AI-based traffic simulation
* Multiple route options
* Current location detection (IP-based)

## Tech Stack

* Python
* Streamlit
* Folium
* OpenStreetMap (OSM)
* OSRM (Routing API)
* Nominatim (Geocoding API)

## AI Component

Traffic prediction is implemented using rule-based heuristics:

* Peak hours → High traffic
* Off-peak → Low traffic
* Travel time adjusted dynamically

## How to Run

```bash
pip install -r requirements.txt
streamlit run app.py
```

## Limitations

* Traffic is simulated (not real-time)
* Current location is approximate (IP-based)

##  Future Improvements

* Real-time traffic integration
* GPS-based tracking
* ML-based traffic prediction

