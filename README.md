# Pulse-Map (Prototype)

A Streamlit prototype for a GDP-driven continuous cartogram. This implements the Stage A requirements from `mapshape.txt`:

- Load a GeoJSON base map (China province/city/county levels).
- If `properties.adcode` is missing, the map still renders with a fallback region key.
- Generate a cartogram (Gastner-Newman if available, fallback if not).
- Support single-year static deformation and multi-year interpolation.
- Render a faint original outline for visual reference.

## Quick Start

1. Create a Python 3.9+ environment.
2. Install dependencies:

```bash
pip install -r requirements.txt
```

3. Run the app:

```bash
streamlit run app.py
```

## Data Requirements

GeoJSON:
- `properties.adcode` is recommended, but not required.
- If `adcode` is missing, the app uses `id`, then `name`, then internal row id as join key.

Single-year mode:
- Edit weights directly in the sidebar table.

Multi-year mode:
- Upload a CSV with columns:
  - `adcode` (string or int)
  - `year` (int)
  - `value` or `gdp` (numeric)

## Cartogram Engine

The app uses a single locked engine:

1. `geopandas-cartogram` (`geopandas_cartogram` module)

If this package is unavailable, the app keeps the original geometry and shows an explicit error.

## Notes

- Default view after upload is always the original geometry (no deformation).
- Simplification can be applied before deformation to avoid heavy geometries.
- Regions with non-positive GDP are clamped to a floor value to prevent collapse.
