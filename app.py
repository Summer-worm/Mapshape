import io

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import streamlit as st
import geopandas as gpd


st.set_page_config(page_title="Pulse-Map", layout="wide")

st.title("Pulse-Map")
st.caption("GDP-driven continuous cartogram prototype")


@st.cache_data(show_spinner=False)
def load_geojson(uploaded_file):
    try:
        gdf = gpd.read_file(uploaded_file)
    except Exception:
        data = uploaded_file.getvalue()
        gdf = gpd.read_file(io.BytesIO(data))
    gdf = gdf.copy()
    if "adcode" in gdf.columns:
        gdf["adcode"] = gdf["adcode"].astype(str)
    return gdf


def coerce_weights(values, floor_value):
    out = pd.to_numeric(values, errors="coerce").fillna(floor_value)
    out = out.where(out > 0, floor_value)
    return out.astype(float)


def build_region_key(gdf):
    gdf = gdf.copy()
    if "adcode" in gdf.columns:
        key_col = "adcode"
    elif "id" in gdf.columns:
        key_col = "id"
    elif "name" in gdf.columns:
        key_col = "name"
    else:
        key_col = "_region_id"
        gdf[key_col] = gdf.index.astype(str)
    gdf[key_col] = gdf[key_col].astype(str)
    return gdf, key_col


def compute_cartogram(gdf, weight_col):
    try:
        import cartogram as gp_cartogram

        result = gp_cartogram(gdf, weight_col=weight_col)
        return result
    except Exception as exc:
        raise RuntimeError(
            "Gastner-Newman engine unavailable. Install geopandas-cartogram exactly as required."
        ) from exc


with st.sidebar:
    st.header("Inputs")
    geojson_file = st.file_uploader("GeoJSON", type=["geojson", "json"])

    data_mode = st.radio(
        "Data mode",
        options=["Single year (table)", "Multi-year (CSV)"],
        horizontal=False,
    )

    csv_file = None
    if data_mode == "Multi-year (CSV)":
        csv_file = st.file_uploader("CSV with adcode, year, value or gdp", type=["csv"])

    st.divider()
    st.subheader("Parameters")
    simplify_tol = st.number_input("Simplify tolerance", min_value=0.0, value=0.0, step=0.01)
    floor_value = st.number_input("GDP floor value", min_value=0.0, value=1.0, step=1.0)
    auto_update = st.checkbox("Auto-update cartogram", value=False)


if not geojson_file:
    st.info("Upload a GeoJSON file to start.")
    st.stop()

try:
    base_gdf = load_geojson(geojson_file)
    base_gdf, key_col = build_region_key(base_gdf)
except Exception as exc:
    st.error(f"Failed to load GeoJSON: {exc}")
    st.stop()

work_gdf = base_gdf.copy()
if simplify_tol > 0:
    work_gdf["geometry"] = work_gdf.geometry.simplify(simplify_tol, preserve_topology=True)

# Fix invalid geometries if possible
try:
    work_gdf["geometry"] = work_gdf.geometry.buffer(0)
except Exception:
    pass

left, right = st.columns([1, 2], gap="large")

with left:
    st.subheader("Data")
    st.caption(f"Region key column: {key_col}")

    if data_mode == "Single year (table)":
        table_cols = [key_col]
        if "name" in work_gdf.columns and key_col != "name":
            table_cols.append("name")
        table_cols.append("weight")

        table_df = work_gdf[[c for c in table_cols if c in work_gdf.columns]].copy()
        if "weight" not in table_df.columns:
            table_df["weight"] = 1.0

        edited = st.data_editor(
            table_df,
            use_container_width=True,
            num_rows="fixed",
        )
        edited[key_col] = edited[key_col].astype(str)
        edited["weight"] = coerce_weights(edited["weight"], floor_value)

        weights_df = edited[[key_col, "weight"]]

        selected_year = None
        interp = False
        interp_t = None
    else:
        if not csv_file:
            st.info("Upload a CSV file to continue.")
            st.stop()

        csv_bytes = csv_file.getvalue()
        csv_stream = io.BytesIO(csv_bytes)
        df = pd.read_csv(csv_stream)
        lower_cols = {c.lower(): c for c in df.columns}

        join_col_candidates = [key_col, "adcode", "id", "name"]
        csv_join_col = None
        for candidate in join_col_candidates:
            if candidate.lower() in lower_cols:
                csv_join_col = lower_cols[candidate.lower()]
                break

        if csv_join_col is None or "year" not in lower_cols:
            st.error("CSV must include year and a join column (adcode/id/name or current region key).")
            st.stop()
        st.caption(f"CSV join column: {csv_join_col}")

        value_col = None
        if "value" in lower_cols:
            value_col = lower_cols["value"]
        elif "gdp" in lower_cols:
            value_col = lower_cols["gdp"]
        else:
            st.error("CSV must include a value or gdp column")
            st.stop()

        df = df.rename(
            columns={
                csv_join_col: "region_key",
                lower_cols["year"]: "year",
                value_col: "value",
            }
        )
        df["region_key"] = df["region_key"].astype(str)
        df["year"] = pd.to_numeric(df["year"], errors="coerce").astype("Int64")
        df = df.dropna(subset=["year"])
        df["year"] = df["year"].astype(int)

        years = sorted(df["year"].unique())
        if len(years) == 0:
            st.error("No valid years found in CSV")
            st.stop()

        if len(years) == 1:
            selected_year = years[0]
            interp = False
        else:
            interp = st.checkbox("Interpolate between years", value=True)
            if interp:
                year_start = st.selectbox("Start year", options=years, index=0)
                year_end = st.selectbox("End year", options=years, index=len(years) - 1)
                interp_t = st.slider("Interpolation t", min_value=0.0, max_value=1.0, value=0.0, step=0.01)
            else:
                selected_year = st.slider("Year", min_value=min(years), max_value=max(years), value=min(years), step=1)

        if interp:
            if year_start == year_end:
                t = 0.0
            else:
                t = interp_t

            df_start = df[df["year"] == year_start][["region_key", "value"]].rename(columns={"value": "value_start"})
            df_end = df[df["year"] == year_end][["region_key", "value"]].rename(columns={"value": "value_end"})
            merged = pd.merge(df_start, df_end, on="region_key", how="outer")
            merged["value_start"] = coerce_weights(merged["value_start"], floor_value)
            merged["value_end"] = coerce_weights(merged["value_end"], floor_value)
            merged["weight"] = (1 - t) * merged["value_start"] + t * merged["value_end"]
            weights_df = merged[["region_key", "weight"]]
        else:
            df_year = df[df["year"] == selected_year][["region_key", "value"]].copy()
            df_year["weight"] = coerce_weights(df_year["value"], floor_value)
            weights_df = df_year[["region_key", "weight"]]

        st.caption("CSV preview")
        st.dataframe(df.head(20), use_container_width=True)


weights_df = weights_df.copy()
weights_df = weights_df.rename(columns={key_col: "region_key"})
weights_df["region_key"] = weights_df["region_key"].astype(str)

work_gdf["region_key"] = work_gdf[key_col].astype(str)
merged_gdf = work_gdf.merge(weights_df, on="region_key", how="left")
merged_gdf["weight"] = coerce_weights(merged_gdf["weight"], floor_value)

run_cartogram = auto_update
button_col, status_col = right.columns([1, 2])
with button_col:
    if st.button("Generate cartogram"):
        run_cartogram = True

if "cartogram_gdf" not in st.session_state:
    st.session_state.cartogram_gdf = None
    st.session_state.cartogram_engine = "original"
    st.session_state.upload_signature = None

upload_signature = f"{geojson_file.name}:{len(geojson_file.getvalue())}"
if st.session_state.upload_signature != upload_signature:
    st.session_state.cartogram_gdf = None
    st.session_state.cartogram_engine = "original"
    st.session_state.upload_signature = upload_signature

if run_cartogram:
    with st.spinner("Computing cartogram..."):
        try:
            result_gdf = compute_cartogram(merged_gdf, "weight")
            st.session_state.cartogram_gdf = result_gdf
            st.session_state.cartogram_engine = "geopandas_cartogram"
        except Exception as exc:
            st.session_state.cartogram_gdf = None
            st.session_state.cartogram_engine = "original"
            st.error(str(exc))

with right:
    st.subheader("Map")

    if st.session_state.cartogram_gdf is None:
        current_gdf = base_gdf.copy()
        current_gdf["weight"] = 1.0
        engine_name = "original"
    else:
        current_gdf = st.session_state.cartogram_gdf
        engine_name = st.session_state.cartogram_engine

    fig, ax = plt.subplots(figsize=(8, 8))
    base_gdf.boundary.plot(ax=ax, color="#111111", linewidth=0.6, alpha=0.15)
    current_gdf.plot(
        ax=ax,
        column="weight",
        cmap="viridis",
        linewidth=0.2,
        edgecolor="#333333",
    )
    ax.set_axis_off()
    st.pyplot(fig, use_container_width=True)

    st.caption(f"Cartogram engine: {engine_name}")

