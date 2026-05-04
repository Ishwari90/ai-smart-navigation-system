import math
from datetime import datetime
from typing import Dict, List, Optional, Tuple

import folium
import requests
import streamlit as st
from streamlit_folium import st_folium


# -----------------------------
# Page setup and custom styling
# -----------------------------
st.set_page_config(page_title="AI-Based Smart Navigation System", page_icon="🗺️", layout="wide")

st.markdown("""
<style>
.block-container {
    padding-top: 2.8rem !important;
}
</style>
""", unsafe_allow_html=True)
st.markdown(
    """
    <style>
    .block-container {
        padding-top: 1.1rem;
        padding-bottom: 0.8rem;
        max-width: 100%;
    }
    .app-title {
        font-size: 2rem;
        font-weight: 700;
        margin-bottom: 0.2rem;
        color: #1f2937;
    }
    .sub-text {
        margin-bottom: 0.9rem;
        color: #6b7280;
    }
    .search-card {
        background: #ffffff;
        border-radius: 16px;
        padding: 0.9rem 1rem 0.4rem;
        box-shadow: 0 8px 24px rgba(17, 24, 39, 0.10);
        border: 1px solid #edf0f2;
        margin-bottom: 0.7rem;
        position: sticky;
        top: 3.2rem;
        z-index: 999;
    }
    .metric-card {
        background: #ffffff;
        padding: 0.75rem 0.9rem;
        border-radius: 12px;
        border: 1px solid #e5e7eb;
        box-shadow: 0 3px 12px rgba(17,24,39,0.06);
    }
    .traffic-pill {
        display: inline-block;
        border-radius: 999px;
        padding: 0.2rem 0.65rem;
        font-size: 0.88rem;
        font-weight: 600;
        margin-top: 0.2rem;
    }
    div[data-testid="stButton"] > button[kind="primary"] {
        background-color: #e53935;
        border-color: #e53935;
        color: white;
    }
    div[data-testid="stButton"] > button[kind="primary"]:hover {
        background-color: #d32f2f;
        border-color: #d32f2f;
    }
    </style>
    """,
    unsafe_allow_html=True,
)


# -----------------------------
# Constants
# -----------------------------
NOMINATIM_URL = "https://nominatim.openstreetmap.org/search"
OSRM_URL = "https://router.project-osrm.org/route/v1/driving"
USER_AGENT = "ai-smart-navigation-system/1.1 (student-project)"

DEFAULT_START = "Bandra, Mumbai"
DEFAULT_DEST = "Andheri, Mumbai"

MAP_STYLES = {
    "CartoDB Positron (Light)": "CartoDB positron",
    "OpenStreetMap": "OpenStreetMap",
    "CartoDB Dark (Dark Mode)": "CartoDB dark_matter",
    "Stamen Toner": "Stamen Toner",
}


def init_state() -> None:
    """Initialize all persistent app state values once."""
    defaults = {
        "start_text": DEFAULT_START,
        "dest_text": DEFAULT_DEST,
        "route_data": None,
        "route_error": "",
        "selected_route_idx": 0,
        "last_query_signature": "",
        "traffic_toggle": True,
        "alternative_toggle": True,
        "map_style_name": "CartoDB Positron (Light)",
    }
    for key, value in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = value


@st.cache_data(show_spinner=False)
def geocode_place(place_name: str) -> Optional[Tuple[float, float, str]]:
    """Convert place text to (lat, lon, display_name) via Nominatim."""
    if not place_name.strip():
        return None

    # Accuracy fix: allow direct "lat,lon" input from IP-based current location.
    # This avoids reverse geocoding errors and uses exact coordinates as route start.
    cleaned = place_name.strip()
    if "," in cleaned:
        parts = [p.strip() for p in cleaned.split(",")]
        if len(parts) == 2:
            try:
                lat = float(parts[0])
                lon = float(parts[1])
                if -90 <= lat <= 90 and -180 <= lon <= 180:
                    return lat, lon, f"{lat:.5f}, {lon:.5f}"
            except ValueError:
                pass

    headers = {"User-Agent": USER_AGENT}
    params = {"q": place_name, "format": "jsonv2", "limit": 1}
    try:
        response = requests.get(NOMINATIM_URL, params=params, headers=headers, timeout=12)
        response.raise_for_status()
        result = response.json()
        if not result:
            return None
        item = result[0]
        return float(item["lat"]), float(item["lon"]), item["display_name"]
    except (requests.RequestException, KeyError, TypeError, ValueError):
        return None


@st.cache_data(show_spinner=False)
def fetch_routes(
    start_lon: float,
    start_lat: float,
    end_lon: float,
    end_lat: float,
    alternatives: bool,
) -> Optional[Dict]:
    """Fetch route(s) from OSRM using real road network."""
    coords = f"{start_lon},{start_lat};{end_lon},{end_lat}"
    params = {
        "overview": "full",
        "geometries": "geojson",
        "steps": "false",
        # Accuracy fix: request alternatives explicitly (target count ~2).
        "alternatives": "2" if alternatives else "false",
        "annotations": "false",
    }
    try:
        response = requests.get(f"{OSRM_URL}/{coords}", params=params, timeout=15)
        response.raise_for_status()
        data = response.json()
        if data.get("code") != "Ok":
            return None
        return data
    except requests.RequestException:
        return None


def get_traffic_level(hour: int, distance_km: float) -> str:
    """Time-based traffic simulation for realistic ETA adjustment."""
    if 8 <= hour <= 11 or 17 <= hour <= 21:
        return "High"
    elif 12 <= hour <= 16:
        return "Medium"
    return "Low"


def swap_locations() -> None:
    """Swap start and destination via callback-safe state update."""
    st.session_state.start_text, st.session_state.dest_text = (
        st.session_state.dest_text,
        st.session_state.start_text,
    )


def set_start_from_current_location() -> None:
    """Set start input from best-effort current location lookup."""
    approx = get_approx_current_location()
    if approx:
        st.session_state.start_text = approx
        st.session_state.location_status = f"Detected: {approx}"
    else:
        st.session_state.location_status = "Could not detect location right now."


def update_controls_state() -> None:
    """Persist sidebar control values for reruns."""
    st.session_state.traffic_toggle = st.session_state.traffic_widget
    st.session_state.alternative_toggle = st.session_state.alternative_widget
    st.session_state.map_style_name = st.session_state.map_style_widget


def render_default_map(tile_style: str) -> None:
    """Render a default persistent map when no route exists yet."""
    default_map = folium.Map(
        location=[19.0760, 72.8777],  # Mumbai
        zoom_start=11,
        tiles=tile_style,
        control_scale=True,
    )
    st_folium(default_map, use_container_width=True, height=650)


def render_route_legend() -> None:
    """Simple legend for route colors."""
    st.markdown(
        """
        <div style="background:#fff;border:1px solid #e5e7eb;border-radius:10px;padding:0.45rem 0.7rem;margin:0.2rem 0 0.6rem;">
            <span style="color:#1f2937;font-size:0.9rem;"><b>Route legend:</b></span>
            <span style="margin-left:10px;color:#2E7D32;">● Low traffic</span>
            <span style="margin-left:10px;color:#FB8C00;">● Medium traffic</span>
            <span style="margin-left:10px;color:#E53935;">● High traffic</span>
            <span style="margin-left:10px;color:#9CA3AF;">● Alternative routes</span>
        </div>
        """,
        unsafe_allow_html=True,
    )


def get_traffic_level_by_hour(hour: int) -> str:
    """Backward-compatible wrapper for older calls."""
    return get_traffic_level(hour=hour, distance_km=0)


def traffic_multiplier(level: str) -> float:
    """Return ETA multiplier based on traffic intensity."""
    if level == "High":
        return 1.5
    if level == "Medium":
        return 1.20
    return 1.0


def traffic_color(level: str) -> str:
    """Green/orange/red route colors by traffic level."""
    if level == "High":
        return "#E53935"
    if level == "Medium":
        return "#FB8C00"
    return "#2E7D32"


def format_distance_km(distance_m: float) -> str:
    return f"{distance_m / 1000:.2f} km"


def format_duration(duration_s: float) -> str:
    minutes = duration_s / 60
    if minutes < 60:
        return f"{minutes:.0f} min"
    hours = math.floor(minutes / 60)
    rem_min = round(minutes % 60)
    return f"{hours} hr {rem_min} min"


def route_label(index: int) -> str:
    return f"Route {index + 1}"


def get_approx_current_location() -> Optional[str]:
    """Best-effort approximate location from IP using ipinfo.io."""
    try:
        response = requests.get("https://ipinfo.io/json", timeout=10)
        response.raise_for_status()
        data = response.json()
        loc = data.get("loc", "")
        if not loc or "," not in loc:
            return None
        lat_str, lon_str = [x.strip() for x in loc.split(",", 1)]
        lat = float(lat_str)
        lon = float(lon_str)
        if -90 <= lat <= 90 and -180 <= lon <= 180:
            # Return as "lat,lon" so geocode_place can consume exact coordinates.
            return f"{lat:.6f}, {lon:.6f}"
        return None
    except requests.RequestException:
        return None
    except (ValueError, TypeError):
        return None


def get_route(start_text: str, dest_text: str, include_alternatives: bool, traffic_enabled: bool) -> Tuple[bool, str]:
    """
    Calculate route and persist everything needed for future reruns.
    Returns (success, error_message).
    """
    start_geo = geocode_place(start_text)
    if not start_geo:
        return False, "Could not locate the start place. Try a more specific location."

    dest_geo = geocode_place(dest_text)
    if not dest_geo:
        return False, "Could not locate the destination place. Try a more specific location."

    start_lat, start_lon, start_display = start_geo
    dest_lat, dest_lon, dest_display = dest_geo

    osrm_data = fetch_routes(
        start_lon=start_lon,
        start_lat=start_lat,
        end_lon=dest_lon,
        end_lat=dest_lat,
        alternatives=include_alternatives,
    )
    if not osrm_data or not osrm_data.get("routes"):
        return False, "No route found between these locations right now."

    # Accuracy fix: use real API-provided route summary values (road distance/time).
    primary_route_distance_km = float(osrm_data["routes"][0]["distance"]) / 1000
    traffic_level = (
        get_traffic_level(datetime.now().hour, primary_route_distance_km)
        if traffic_enabled
        else "Low"
    )

    st.session_state.route_data = {
        "start": {"text": start_text, "display": start_display, "lat": start_lat, "lon": start_lon},
        "dest": {"text": dest_text, "display": dest_display, "lat": dest_lat, "lon": dest_lon},
        "routes": osrm_data["routes"],
        "include_alternatives": include_alternatives,
        "traffic_level": traffic_level,
    }
    st.session_state.selected_route_idx = 0
    return True, ""

def realistic_travel_time(duration_s, distance_km):
    # Use different speeds based on distance
    if distance_km < 15:
        avg_speed = 25   # city
    elif distance_km < 100:
        avg_speed = 40   # mixed
    else:
        avg_speed = 65   # highway

    realistic_time_s = (distance_km / avg_speed) * 3600

    # Keep the more realistic value
    return max(duration_s, realistic_time_s)
    
def render_map(
    route_payload: Dict,
    selected_route_idx: int,
    tile_style: str,
    traffic_enabled: bool,
    show_alternatives: bool,
) -> Dict:
    """Render folium map and return selected route metrics."""
    start = route_payload["start"]
    dest = route_payload["dest"]
    routes = route_payload["routes"]
    selected = routes[selected_route_idx]

    distance_km = float(selected["distance"]) / 1000
    traffic_level = (
        get_traffic_level(datetime.now().hour, distance_km) if traffic_enabled else "Low"
    )
    route_payload["traffic_level"] = traffic_level
    route_color_hex = traffic_color(traffic_level)

    # Accuracy fix: consume routing API duration/distance directly (not geometric approximation).
    distance_km = float(selected["distance"]) / 1000
    base_duration_s = realistic_travel_time(
    float(selected["duration"]),
    distance_km
    )

    adjusted_duration = base_duration_s * traffic_multiplier(traffic_level)
    distance_m = float(selected["distance"])

    center = [(start["lat"] + dest["lat"]) / 2, (start["lon"] + dest["lon"]) / 2]
    fmap = folium.Map(location=center, zoom_start=12, tiles=tile_style, control_scale=True)

    folium.Marker(
        location=[start["lat"], start["lon"]],
        tooltip=f"Start: {start['display']}",
        popup=f"🟢 Start<br>{start['display']}",
        icon=folium.Icon(color="green", icon="play"),
    ).add_to(fmap)
    folium.Marker(
        location=[dest["lat"], dest["lon"]],
        tooltip=f"Destination: {dest['display']}",
        popup=f"🔴 Destination<br>{dest['display']}",
        icon=folium.Icon(color="red", icon="flag"),
    ).add_to(fmap)

    if show_alternatives:
        for idx, route in enumerate(routes):
            if idx == selected_route_idx:
                continue
            folium.PolyLine(
                locations=[[lat, lon] for lon, lat in route["geometry"]["coordinates"]],
                color="#A3A3A3",
                weight=4,
                opacity=0.50,
                tooltip=f"Alternative {idx + 1}",
            ).add_to(fmap)

    folium.PolyLine(
        locations=[[lat, lon] for lon, lat in selected["geometry"]["coordinates"]],
        color=route_color_hex,
        weight=8,
        opacity=0.95,
        tooltip=f"Selected Route ({traffic_level} traffic)",
    ).add_to(fmap)

    map_bounds = [[start["lat"], start["lon"]], [dest["lat"], dest["lon"]]] + [
        [lat, lon] for lon, lat in selected["geometry"]["coordinates"]
    ]
    fmap.fit_bounds(map_bounds)
    st_folium(fmap, use_container_width=True, height=660)

    return {
        "distance_m": distance_m,
        "eta_s": adjusted_duration,
        "traffic_level": traffic_level,
    }


# -----------------------------
# App state and sidebar controls
# -----------------------------
init_state()

with st.sidebar:
    st.header("⚙️ Controls")
    st.selectbox(
        "Map style",
        list(MAP_STYLES.keys()),
        index=list(MAP_STYLES.keys()).index(st.session_state.map_style_name),
        key="map_style_widget",
        on_change=update_controls_state,
    )
    st.toggle(
        "Traffic simulation",
        value=st.session_state.traffic_toggle,
        key="traffic_widget",
        on_change=update_controls_state,
    )
    st.toggle(
        "Show route alternatives",
        value=st.session_state.alternative_toggle,
        key="alternative_widget",
        on_change=update_controls_state,
    )
    st.markdown("---")
    st.button(
        "📍 Use approximate current location",
        on_click=set_start_from_current_location,
    )
    if "location_status" in st.session_state and st.session_state.location_status:
        if st.session_state.location_status.startswith("Detected:"):
            st.success(st.session_state.location_status)
        else:
            st.warning(st.session_state.location_status)
    st.caption("Tip: Use real place names like 'Bandra, Mumbai' or 'Pune Railway Station'.")


# -----------------------------
# Header and search card
# -----------------------------
st.markdown('<div class="app-title">🧭 AI-Based Smart Navigation System</div>', unsafe_allow_html=True)
st.markdown(
    '<div class="sub-text">Google Maps-style navigation with real road routing, interactive map, and smart traffic simulation.</div>',
    unsafe_allow_html=True,
)

st.markdown('<div class="search-card">', unsafe_allow_html=True)
top_col1, top_col2, top_col3, top_col4 = st.columns([4.5, 4.5, 1.2, 1.8], gap="small")

with top_col1:
    start_value = st.text_input(
        "Start location",
        key="start_text",
        placeholder="e.g., Bandra, Mumbai",
        label_visibility="collapsed",
    )
with top_col2:
    dest_value = st.text_input(
        "Destination",
        key="dest_text",
        placeholder="e.g., Andheri, Mumbai",
        label_visibility="collapsed",
    )
with top_col3:
    st.markdown("<div style='height:2px'></div>", unsafe_allow_html=True)
    st.button(
        "🔄",
        use_container_width=True,
        help="Swap start and destination",
        on_click=swap_locations,
    )
with top_col4:
    st.markdown("<div style='height:2px'></div>", unsafe_allow_html=True)
    navigate_clicked = st.button("🚗 Navigate", type="primary", use_container_width=True)

st.markdown("</div>", unsafe_allow_html=True)


# -----------------------------
# Route calculation trigger
# -----------------------------
query_signature = "|".join(
    [
        st.session_state.start_text.strip().lower(),
        st.session_state.dest_text.strip().lower(),
        str(st.session_state.alternative_toggle),
        str(st.session_state.traffic_toggle),
    ]
)

if navigate_clicked:
    with st.spinner("Calculating best route..."):
        success, error_message = get_route(
            start_text=st.session_state.start_text,
            dest_text=st.session_state.dest_text,
            include_alternatives=st.session_state.alternative_toggle,
            traffic_enabled=st.session_state.traffic_toggle,
        )
    if success:
        st.session_state.route_error = ""
        st.session_state.last_query_signature = query_signature
    else:
        st.session_state.route_data = None
        st.session_state.route_error = error_message


# -----------------------------
# Persistent results area
# -----------------------------
if st.session_state.route_error:
    st.error(st.session_state.route_error)

if st.session_state.route_data:
    route_payload = st.session_state.route_data
    routes = route_payload["routes"]
    route_names = [route_label(index) for index in range(len(routes))]
    default_idx = min(st.session_state.selected_route_idx, len(route_names) - 1)

    selector_col, caption_col = st.columns([2.2, 5.8], gap="small")
    with selector_col:
        selected_route_name = st.selectbox("🛣️ Route Options", route_names, index=default_idx)
        st.session_state.selected_route_idx = route_names.index(selected_route_name)
    with caption_col:
        st.markdown(
            f"**From:** {route_payload['start']['display']}  \n"
            f"**To:** {route_payload['dest']['display']}"
        )

    render_route_legend()
    metrics = render_map(
        route_payload=route_payload,
        selected_route_idx=st.session_state.selected_route_idx,
        tile_style=MAP_STYLES[st.session_state.map_style_name],
        traffic_enabled=st.session_state.traffic_toggle,
        show_alternatives=st.session_state.alternative_toggle,
    )

    distance_text = format_distance_km(metrics["distance_m"])
    eta_text = format_duration(metrics["eta_s"])
    traffic_text = metrics["traffic_level"]

    traffic_badge_style = {
        "Low": "background:#dcfce7;color:#166534;",
        "Medium": "background:#ffedd5;color:#9a3412;",
        "High": "background:#fee2e2;color:#991b1b;",
    }[traffic_text]
    traffic_emoji = {"Low": "🟢", "Medium": "🟠", "High": "🔴"}[traffic_text]

    m1, m2, m3 = st.columns(3, gap="small")
    with m1:
        st.markdown(
            f'<div class="metric-card">📏 <b>Distance</b><br>{distance_text}</div>',
            unsafe_allow_html=True,
        )
    with m2:
        st.markdown(
            f'<div class="metric-card">⏱️ <b>Estimated Time</b><br>{eta_text}</div>',
            unsafe_allow_html=True,
        )
    with m3:
        st.markdown(
            (
                '<div class="metric-card">🚦 <b>Traffic Level</b><br>'
                f'<span class="traffic-pill" style="{traffic_badge_style}">'
                f"{traffic_emoji} {traffic_text}</span></div>"
            ),
            unsafe_allow_html=True,
        )
else:
    st.info("Enter start and destination, then click Navigate to view a persistent route map.")
    render_default_map(MAP_STYLES[st.session_state.map_style_name])
