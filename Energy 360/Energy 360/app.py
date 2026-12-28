from functools import lru_cache
import os
import html
import json
import io
import re
import base64
import uuid
import hashlib
from urllib.parse import urlencode
import pandas as pd
import numpy as np
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from services.databricks_data import EnergyData, DataAccessError

st.set_page_config(page_title="Energy 360 | Enterprise Energy Management", page_icon="⚡", layout="wide", initial_sidebar_state="expanded")

# ------------------------- Readable labels -------------------------
# Column headers and text values such as "dallas_property" or "energysource" are shown as
# "Dallas Property" / "Energy Source" in every table and chart. Underlying data is not changed.
_LABEL_WORDS = {
    "energy", "source", "sources", "state", "states", "name", "names", "asset", "assets", "health", "score", "type",
    "performance", "id", "availability", "capacity", "utilization", "carbon", "reduction", "target", "consumer",
    "sector", "consumption", "cost", "costs", "record", "records", "emission", "emissions", "generation", "grid",
    "color", "operational", "status", "outage", "count", "peak", "load", "factor", "plant", "plants", "key", "code",
    "table", "transmission", "loss", "variance", "total", "revenue", "date", "time", "month", "year", "latitude",
    "longitude", "property", "properties", "meter", "meters", "account", "accounts", "contract", "contracts",
    "vendor", "supplier", "commodity", "usage", "unit", "number", "budget", "actual", "savings", "initiative",
    "category", "compliance", "standard", "report", "reports", "obligation", "amount", "days", "remaining", "end",
    "start", "description", "city", "address", "line", "postal", "manager", "area", "gross", "fiscal", "quarter",
    "week", "day", "hour", "region", "level", "price", "rate", "rates", "value", "estimated", "annual", "payment",
    "invoice", "order", "purchase", "bill", "reading", "gas", "water", "electricity", "power", "solar", "wind",
    "hydro", "coal", "nuclear", "thermal", "renewable", "intensity", "demand", "supply", "current", "previous",
    "next", "due", "submission", "submitted", "created", "updated", "modified", "net", "avg", "min", "max", "sum",
    "mean", "rank", "tier", "grade", "risk", "alert", "severity", "priority", "owner", "notes", "note", "comment",
    "flag", "active", "inactive", "reference", "ref", "clean", "fossil", "mix", "share", "growth", "forecast",
    "planned", "realized", "approved", "variance", "duration", "expiry", "expiring", "expiration", "renewal",
    "term", "terms", "period", "reporting", "benchmark", "benchmarking", "threshold", "limit", "limits",
    "scope", "kind", "group", "class", "size", "weight", "height", "width", "length", "distance", "speed",
    "temperature", "pressure", "voltage", "current", "frequency", "output", "input", "efficiency", "uptime",
    "downtime", "maintenance", "inspection", "last", "first", "full", "short", "long", "high", "low", "average",
    "median", "percent", "percentage", "ratio", "index", "volume", "quantity", "balance", "tax", "fee", "fees",
    "discount", "credit", "debit", "invoice", "paid", "unpaid", "overdue", "open", "closed", "pending",
    "complete", "completed", "country", "county", "zip", "phone", "email", "website", "contact", "title",
    "label", "tag", "tags", "parent", "child", "child", "sub", "main", "primary", "secondary", "service",
    "services", "site", "sites", "location", "building", "floor", "unit", "units", "tenant", "tenants",
    "load", "demand", "billing", "bills", "bill", "tariff", "schedule", "scheduled", "by", "at", "of", "to",
    "in", "on", "and", "per", "the", "is", "no", "has", "from", "with", "without", "for", "or", "vs",
    "us", "kw", "mw", "inr", "usd", "mwh", "kwh", "ccf", "therm", "pct", "sqft", "co2", "tco2e", "kg",
    "natural", "online", "offline", "dallas", "chicago", "houston", "austin", "denver", "boston", "seattle", "phoenix", "atlanta",
    "miami", "texas", "california", "florida", "york", "angeles", "francisco", "diego", "portland",
}
_LABEL_CASE = {
    "id": "ID", "inr": "INR", "usd": "USD", "mwh": "MWh", "kwh": "kWh", "ccf": "CCF", "pct": "%", "sqft": "Sqft",
    "co2": "CO2", "tco2e": "tCO2e", "us": "US", "gp": "GP", "kpi": "KPI", "url": "URL", "sql": "SQL", "kw": "kW",
    "mw": "MW", "kg": "kg", "ytd": "YTD", "mtd": "MTD", "yoy": "YoY", "vs": "vs", "by": "by", "per": "per",
    "of": "of", "to": "to", "at": "at", "in": "in", "on": "on", "and": "and", "the": "the", "or": "or",
    "for": "for", "from": "from", "with": "with", "no": "No",
}
_SMALL_WORDS = {"by", "per", "of", "to", "at", "in", "on", "and", "the", "or", "for", "from", "with", "vs"}
_SEG_CACHE = {}
_WORD_ENDINGS = {"ation", "tion", "ings", "ment", "ness", "ity", "ance", "ence", "able", "ible", "ious", "ally"}


def _segment_lower(token, allow_unknown=False):
    """Split a run-together lowercase word ('energysource') into known words, or return None.
    With allow_unknown, one unrecognised chunk (e.g. a city name) may sit next to known words:
    'dallasproperty' -> ['dallas', 'property']."""
    key = (token, allow_unknown)
    if key in _SEG_CACHE:
        return _SEG_CACHE[key]
    n = len(token)
    INF = 10 ** 9
    cost = [INF] * (n + 1)
    path = [None] * (n + 1)
    cost[0] = 0
    path[0] = []
    for i in range(1, n + 1):
        for j in range(max(0, i - 14), i):
            if cost[j] >= INF:
                continue
            piece = token[j:i]
            if allow_unknown:
                is_known = piece in _LABEL_WORDS and (len(piece) >= 3 or piece == "id") and piece not in _SMALL_WORDS
            else:
                is_known = piece in _LABEL_WORDS
            if is_known:
                c = cost[j] + 1
            elif allow_unknown and len(piece) >= 4 and piece not in _WORD_ENDINGS:
                c = cost[j] + 12 + 2 * len(piece)
            else:
                continue
            if c < cost[i]:
                cost[i] = c
                path[i] = path[j] + [piece]
    result = path[n] if n and cost[n] < INF else None
    if result and allow_unknown:
        unknown = [w for w in result if w not in _LABEL_WORDS]
        known_len = sum(len(w) for w in result if w in _LABEL_WORDS)
        if len(unknown) > 1 or known_len < 5:
            result = None
    _SEG_CACHE[key] = result
    return result


def _label_word(word, first=False):
    low = word.lower()
    if low in _LABEL_CASE and (word == low or word.isupper()):
        if low in _SMALL_WORDS:
            return _LABEL_CASE[low].capitalize() if first else low
        return _LABEL_CASE[low]
    if word.isalpha() and word.isupper() and len(word) > 3:
        return word.capitalize()         # SYNTHETIC -> Synthetic (short ones like US stay as written)
    if any(ch.isupper() for ch in word):
        return word
    return word.capitalize()


def prettify_label(text, is_header=True):
    """'dallas_property' -> 'Dallas Property'; 'energysource' -> 'Energy Source'; 'statename' -> 'State Name'."""
    if not isinstance(text, str):
        return text
    s = text.strip()
    if not s:
        return text
    if "_" not in s and " " in s:
        if is_header:                    # already readable: just make sure it is in Title Case
            toks = s.split(" ")
            return " ".join(_label_word(t, i == 0) if re.fullmatch(r"[a-z]+", t) else t for i, t in enumerate(toks))
        return text
    if not re.fullmatch(r"[A-Za-z0-9_]+", s):
        return text                      # ids, urls, dates, formulas: leave alone
    if "_" not in s and not is_header:
        # Values: only split long all-lowercase compounds that fully match known words.
        if not re.fullmatch(r"[a-z]{8,}", s):
            return text
        parts = _segment_lower(s)
        if not parts or len(parts) < 2:
            return text
        return " ".join(_label_word(p, i == 0) for i, p in enumerate(parts))
    s = re.sub(r"(?<=[a-z0-9])(?=[A-Z])", "_", s)   # camelCase -> camel_Case
    words = []
    for tok in [t for t in s.split("_") if t]:
        if re.fullmatch(r"[a-z]+", tok) and len(tok) >= 6:
            parts = _segment_lower(tok) or _segment_lower(tok, allow_unknown=True)
            words.extend(parts if parts else [tok])
        else:
            words.append(tok)
    return " ".join(_label_word(w, i == 0) for i, w in enumerate(words))


def prettify_value(value):
    return prettify_label(value, is_header=False) if isinstance(value, str) else value


def _is_text_column(series):
    return series.dtype == object or pd.api.types.is_string_dtype(series.dtype)



_TEST_WORDING = re.compile(r"\s+-\s+Test$|^Example\s+", re.I)


def clean_test_wording(value):
    """Drop 'Example ' and '- Test' wording left over from early sample data."""
    return _TEST_WORDING.sub("", value) if isinstance(value, str) else value


@st.cache_data(ttl=300, show_spinner=False)
def _vendor_name_map():
    try:
        client = data_client()
        df = client.query(f"SELECT vendor_id, vendor_name FROM {client.qschema}.dim_vendor")
        return {str(a).strip(): str(b) for a, b in zip(df["vendor_id"], df["vendor_name"]) if pd.notna(b)}
    except Exception:
        return {}


def vendor_display_name(value):
    """VEND-COMED -> ComEd (falls back to the id without the VEND- prefix)."""
    if not isinstance(value, str) or not value.strip().upper().startswith("VEND-"):
        return value
    name = _vendor_name_map().get(value.strip())
    return name or value.strip()[5:].replace("-", " ").replace("_", " ").title()


_VENDOR_ID_COL = re.compile(r"(^|[ _])(vendor|supplier)([ _]id)?$", re.I)


def _clean_display_values(data):
    """Before a table is shown: vendor ids become vendor names, and Example / Test wording is dropped."""
    from pandas.io.formats.style import Styler
    frame = data.data if isinstance(data, Styler) else data
    if not isinstance(frame, pd.DataFrame) or frame.empty:
        return data
    copied = False
    for col in list(frame.columns):
        if not isinstance(col, str) or not _is_text_column(frame[col]):
            continue
        vals = frame[col].dropna().astype(str)
        if vals.empty:
            continue
        vendor_ids = bool(_VENDOR_ID_COL.search(col.strip())) and vals.str.upper().str.startswith("VEND-").any()
        wording = vals.str.contains(r"\s-\s+Test$|^Example\s", case=False, regex=True).any()
        if not (vendor_ids or wording):
            continue
        if not copied:
            frame = frame.copy()
            if isinstance(data, Styler):
                data.data = frame
            else:
                data = frame
            copied = True
        if vendor_ids:
            frame[col] = frame[col].map(vendor_display_name)
            if col.lower().endswith("vendor_id") and not isinstance(data, Styler):
                new_name = col[:-2] + "name"
                if new_name not in frame.columns:
                    frame.rename(columns={col: new_name}, inplace=True)
        if wording:
            target = col if col in frame.columns else col[:-2] + "name"
            frame[target] = frame[target].map(clean_test_wording)
    return data


def _prettify_table(data):
    from pandas.io.formats.style import Styler
    if isinstance(data, Styler):
        if getattr(data, "_todo", None):
            # Row colouring is already applied, so keep the styling and only relabel the headers.
            try:
                cols = list(data.data.columns)
                new = [prettify_label(c) if isinstance(c, str) else c for c in cols]
                if len(set(new)) == len(new) and not data.columns.nlevels > 1:
                    data.relabel_index(new, axis=1)
            except Exception:
                pass
            return data
        df = data.data
        pretty = _prettify_table(df)
        rebuilt = pretty.style.format(na_rep="—")
        if len(df):
            for j in range(len(df.columns)):
                try:
                    rebuilt = rebuilt.format(data._display_funcs[(0, j)], subset=[pretty.columns[j]])
                except Exception:
                    continue
        return rebuilt
    if isinstance(data, pd.DataFrame):
        df = data.copy()
        new_cols = [prettify_label(c) if isinstance(c, str) else c for c in df.columns]
        if len(set(new_cols)) == len(new_cols):
            df.columns = new_cols
        for c in df.columns:
            if _is_text_column(df[c]):
                df[c] = df[c].map(lambda v: prettify_value(v) if isinstance(v, str) else v)
        return df
    return data


def _prettify_figure(fig):
    if not hasattr(fig, "for_each_xaxis"):
        return fig
    for trace in fig.data:
        try:
            if getattr(trace, "name", None):
                trace.name = prettify_label(trace.name)
            for attr in ("x", "y", "labels"):
                vals = getattr(trace, attr, None)
                if vals is not None and len(vals) and isinstance(vals[0], str):
                    new_vals = [prettify_value(v) for v in vals]
                    if new_vals != list(vals):
                        setattr(trace, attr, new_vals)
            # Hover shows only the value (no "Property Name=..." text).
            kind = getattr(trace, "type", "")
            if getattr(trace, "meta", None) == "custom_hover":
                continue
            if kind == "bar":
                horizontal = getattr(trace, "orientation", None) == "h"
                trace.hovertemplate = ("%{x:,.2f}" if horizontal else "%{y:,.2f}") + "<extra></extra>"
            elif kind in ("scatter", "scattergl"):
                trace.hovertemplate = "%{y:,.2f}<extra></extra>"
            elif kind == "pie":
                trace.hovertemplate = "%{value:,.2f}<extra></extra>"
            elif kind == "scattergeo":
                size = getattr(getattr(trace, "marker", None), "size", None)
                trace.hovertemplate = ("%{marker.size:,.2f}" if size is not None and not isinstance(size, (int, float))
                                       else "%{hovertext}") + "<extra></extra>"
        except Exception:
            continue
    # Bars that each sit alone in their own category (colour = category) must be centred over their label,
    # not offset as if they were grouped side by side.
    bars = [t for t in fig.data if getattr(t, "type", "") == "bar" and getattr(t, "x", None) is not None]
    if len(bars) > 1 and all(getattr(t, "orientation", None) != "h" for t in bars):
        seen = [set(map(str, t.x)) for t in bars]
        if all(not (seen[i] & seen[j]) for i in range(len(seen)) for j in range(i + 1, len(seen))):
            fig.update_layout(barmode="overlay", bargap=0.45)
            fig.update_traces(offsetgroup=None, alignmentgroup=None, selector=dict(type="bar"))
    # One layout for every chart: same height, no axis titles, legend under the title, no toolbar overlap.
    fig.for_each_xaxis(lambda a: a.update(tickfont=dict(size=11)))
    fig.for_each_yaxis(lambda a: a.update(tickfont=dict(size=11)))
    fig.for_each_xaxis(lambda a: a.update(title_text=None, automargin=True))
    fig.for_each_yaxis(lambda a: a.update(title_text=None, automargin=True))
    has_legend = sum(1 for t in fig.data if getattr(t, "showlegend", None) is not False and getattr(t, "name", None)) > 1 \
        or any(getattr(t, "type", "") == "pie" for t in fig.data)
    has_title = bool(getattr(fig.layout.title, "text", None))
    n_entries = sum(1 for t in fig.data if getattr(t, "name", None) and getattr(t, "type", "") != "pie")
    for t in fig.data:
        if getattr(t, "type", "") == "pie" and getattr(t, "labels", None) is not None:
            n_entries += len(t.labels)
    longest = max([len(str(t.name)) for t in fig.data if getattr(t, "name", None)] + [len(str(v)) for t in fig.data if getattr(t, "type", "") == "pie" and getattr(t, "labels", None) is not None for v in t.labels] + [6])
    per_row = 1 if n_entries <= 5 else 2
    legend_rows = -(-n_entries // per_row) if has_legend else 0
    top = (34 + 20 * max(legend_rows, 1)) if has_title and has_legend else (56 if has_title else (24 + 20 * legend_rows if has_legend else 16))
    fig.update_layout(
        margin=dict(l=8, r=24, t=top, b=8),
        title=dict(x=0, xanchor="left", y=0.97, yanchor="top", font=dict(size=15)),
        legend=dict(orientation="h", yanchor="bottom", y=1.0, xanchor="left", x=0, title_text="", font=dict(size=11)),
        hoverlabel=dict(font_size=12),
    )
    if fig.layout.height is None:
        fig.update_layout(height=380)
    labels = [str(t.name) for t in fig.data if getattr(t, "name", None)]
    for t in fig.data:
        if getattr(t, "type", "") == "pie" and getattr(t, "labels", None) is not None:
            labels.extend(str(v) for v in t.labels)
    if labels:   # fixed legend entry width so long names are never clipped
        fig.update_layout(legend=dict(entrywidthmode="pixels", entrywidth=int(40 + 7.5 * max(len(v) for v in labels))))
    return fig



# ------------------------- Supplier badges -------------------------
_SUPPLIER_COLUMNS = {"supplier", "vendor", "vendor id", "supplier id", "utility vendor id", "supplier vendor id", "supplier name", "vendor name", "utility vendor", "utility vendor name",
                     "utility supplier", "supplier vendor", "supplier vendor name"}
_BADGE_COLORS = ["#0B5FA5", "#127C5B", "#B4442C", "#6B3FA0", "#B07A0A", "#0E7C86", "#A3305D", "#3D5A80", "#5A7D1F", "#8A4B14"]


def _supplier_logo_file(name):
    """A logo file the user dropped into assets/vendor_logos wins over the generated badge.
    The file can be named after the short name (comed.png, pseg.png) or the full supplier name."""
    import base64
    folder = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets", "vendor_logos")
    if not os.path.isdir(folder):
        return None
    text = str(name)
    slugs = []
    for candidate in (_supplier_short_label(text), text):
        slug = re.sub(r"[^a-z0-9]+", "", candidate.lower())
        if slug and slug not in slugs:
            slugs.append(slug)
    for slug in slugs:
        for ext, mime in (("svg", "image/svg+xml"), ("png", "image/png"), ("jpg", "image/jpeg"), ("jpeg", "image/jpeg"), ("webp", "image/webp")):
            path = os.path.join(folder, f"{slug}.{ext}")
            if os.path.isfile(path):
                with open(path, "rb") as fh:
                    return f"data:{mime};base64," + base64.b64encode(fh.read()).decode()
    return None


_SUPPLIER_SHORT = {
    "public service electric and gas company (pse&g)": "PSE&G", "arizona public service (aps)": "APS",
    "bge (baltimore gas and electric)": "BGE", "pg&e (pacific gas and electric)": "PG&E",
    "pepco (potomac electric power company)": "Pepco", "atlanta gas light company": "AGL",
    "georgia power company": "Georgia Power", "florida power and light company": "FPL",
    "peco energy company": "PECO", "southern california edison": "SCE",
    "southern california gas company": "SoCalGas", "san diego gas and electric": "SDG&E",
    "washington gas light company": "Washington Gas", "columbia gas of ohio": "Columbia Gas",
    "oncor electric delivery": "Oncor", "centerpoint energy": "CenterPoint", "reliant energy": "Reliant",
    "txu energy": "TXU", "atmos energy": "Atmos", "dte energy": "DTE", "duke energy": "Duke Energy",
    "dominion energy": "Dominion", "eversource energy": "Eversource", "xcel energy": "Xcel Energy",
    "nv energy": "NV Energy", "aep ohio": "AEP Ohio", "nw natural": "NW Natural", "jcp&l": "JCP&L",
    "con edison": "Con Edison", "national grid": "National Grid", "comed": "ComEd", "southwest gas": "Southwest Gas",
    "puget sound energy": "Puget Sound", "portland general electric": "Portland General", "seattle city light": "Seattle City Light",
    "piedmont natural gas": "Piedmont", "nashville electric service": "NES", "peoples gas (chicago)": "Peoples Gas",
    "peoples gas system": "Peoples Gas", "atlanta department of watershed management": "ATL Water",
    "baltimore city department of public works water": "Baltimore Water", "boston water and sewer commission": "Boston Water",
    "buffalo water board": "Buffalo Water", "charlotte water": "Charlotte Water", "chicago department of water management": "Chicago Water",
    "city of houston public works": "Houston Water", "city of phoenix water services": "Phoenix Water",
    "columbus department of public utilities water": "Columbus Water", "dc water": "DC Water", "dallas water utilities": "Dallas Water",
    "denver water": "Denver Water", "detroit water and sewerage department": "Detroit Water", "jersey city municipal utilities authority": "Jersey City MUA",
    "las vegas valley water district": "LVVWD", "los angeles department of water and power": "LADWP",
    "metro water services nashville": "Nashville Water", "metropolitan district hartford water": "MDC Water",
    "miami-dade water and sewer department": "Miami-Dade Water", "minneapolis public works water": "Minneapolis Water",
    "morristown municipal utilities authority": "Morristown MUA", "newark water and sewer utility": "Newark Water",
    "nyc department of environmental protection": "NYC DEP", "philadelphia water department": "Philadelphia Water",
    "portland water bureau": "Portland Water", "richmond department of public utilities water": "Richmond Water",
    "san diego public utilities water": "San Diego Water", "san francisco public utilities commission": "SFPUC",
    "seattle public utilities": "Seattle Public Utilities",
}


def _supplier_short_label(text):
    key = text.strip().lower()
    if key in _SUPPLIER_SHORT:
        return _SUPPLIER_SHORT[key]
    paren = re.search(r"\(([^)]+)\)", text)
    if paren:
        return paren.group(1).strip()
    label = re.sub(r"\s+(Company|Corporation|Corp\.?|Inc\.?|LLC)$", "", text.strip(), flags=re.I)
    if len(label) > 16:
        words = [w for w in re.split(r"\s+", label) if w and w.lower() not in {"of", "the", "and", "&"}]
        label = "".join(w[0] for w in words[:5]).upper() if len(words) > 2 else label[:16]
    return label


@lru_cache(maxsize=512)
def _supplier_badge(name):
    """Logo-style mark for a supplier: the user's own logo file if there is one, otherwise a coloured pill with the short brand name."""
    import base64
    from xml.sax.saxutils import escape
    text = str(name).strip()
    if not text or text.lower() in {"nan", "none", "not assigned", "—", "-"}:
        return None
    logo = _supplier_logo_file(text)
    if logo:
        return logo
    label = _supplier_short_label(text)
    color = _BADGE_COLORS[sum(ord(c) for c in text.lower()) % len(_BADGE_COLORS)]
    width = int(26 + 9.2 * len(label))
    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="34" viewBox="0 0 {width} 34">'
        f'<rect x="1" y="3" width="{width - 2}" height="28" rx="14" fill="{color}"/>'
        f'<text x="{width / 2}" y="22" font-family="Arial, Helvetica, sans-serif" font-size="14" font-weight="700" '
        f'fill="#FFFFFF" text-anchor="middle">{escape(label)}</text>'
        '</svg>'
    )
    return "data:image/svg+xml;base64," + base64.b64encode(svg.encode()).decode()


def _add_supplier_icons(data, kwargs):
    """Swap supplier / vendor name columns for icon badges, so the same icon shows on every page."""
    from pandas.io.formats.style import Styler
    frame = data.data if isinstance(data, Styler) else data
    if not isinstance(frame, pd.DataFrame) or frame.empty:
        return data
    cfg = dict(kwargs.get("column_config") or {})
    changed = False
    for col in list(frame.columns):
        if not isinstance(col, str) or col.strip().lower().replace("_", " ") not in _SUPPLIER_COLUMNS or col in cfg:
            continue
        series = frame[col]
        if pd.api.types.is_numeric_dtype(series) or pd.api.types.is_datetime64_any_dtype(series):
            continue
        values = series.dropna().astype(str)
        if values.empty or values.str.upper().str.startswith("VEND-").any() or values.str.startswith("data:image").any():
            continue
        badges = series.map(lambda v: _supplier_badge(v) if isinstance(v, str) else None)
        if isinstance(data, Styler):
            if not changed:
                frame = frame.copy()
                data.data = frame
            frame[col] = badges
        else:
            if not changed:
                data = frame.copy()
                frame = data
            frame[col] = badges
        cfg[col] = st.column_config.ImageColumn(col, width="medium", help="Supplier")
        changed = True
    if changed:
        kwargs["column_config"] = cfg
    return data


if not getattr(st.dataframe, "_energy360_pretty", False):
    _orig_st_dataframe = st.dataframe
    _orig_st_plotly_chart = st.plotly_chart
    _orig_st_subheader = st.subheader

    def _pretty_dataframe(data=None, *args, **kwargs):
        try:
            data = _clean_display_values(data)
        except Exception:
            pass
        try:
            data = _prettify_table(data)
        except Exception:
            pass
        try:
            data = _add_supplier_icons(data, kwargs)
        except Exception:
            pass
        return _orig_st_dataframe(data, *args, **kwargs)

    def _title_words(text):
        stop = {"by", "the", "and", "of", "vs", "usd", "to", "a", "per", "in"}
        return {w for w in re.findall(r"[a-z]+", str(text).lower()) if w not in stop}

    def _pretty_subheader(body, *args, **kwargs):
        try:
            body = _title_case_heading(body) if isinstance(body, str) else body
            st.session_state["_last_subheader"] = str(body)
        except Exception:
            pass
        return _orig_st_subheader(body, *args, **kwargs)

    def _pretty_plotly_chart(figure_or_data=None, *args, **kwargs):
        try:
            title = getattr(getattr(figure_or_data.layout, "title", None), "text", None)
            if title and not str(title).startswith("<b>"):
                title = _title_case_heading(title)
                figure_or_data.update_layout(title_text=title)
            if title:
                head = st.session_state.get("_last_subheader", "")
                a, b = _title_words(title), _title_words(head)
                if a and b and len(a & b) / min(len(a), len(b)) >= 0.6:
                    figure_or_data.update_layout(title_text=None)   # the section heading already says it
                elif not str(title).startswith("<b>"):
                    figure_or_data.update_layout(title_text=f"<b>{title}</b>")
        except Exception:
            pass
        try:
            _prettify_figure(figure_or_data)
        except Exception:
            pass
        kwargs.setdefault("config", {"displayModeBar": False})
        return _orig_st_plotly_chart(figure_or_data, *args, **kwargs)

    _orig_st_markdown = st.markdown

    def _title_case_heading(text):
        """Title Case for short headings; keeps words that already have capitals and leaves sentences alone."""
        t = re.sub(r"square\s+f(?:oo|ee)t", "Sqft", str(text), flags=re.I)
        words = t.split(" ")
        if len(words) > 12 or t.rstrip().endswith("."):
            return t
        def _one(w, first):
            m = re.fullmatch(r"([^A-Za-z]*)([a-z]+)([^A-Za-z]*)", w)
            return m.group(1) + _label_word(m.group(2), first) + m.group(3) if m else w
        return " ".join(_one(w, i == 0) for i, w in enumerate(words))

    def _pretty_markdown(body=None, *args, **kwargs):
        try:
            if isinstance(body, str) and "\n" not in body and "<" not in body:
                m = re.fullmatch(r"(#{1,6}\s+)(.+)", body) or re.fullmatch(r"(\*\*)([^*]+)(\*\*)", body)
                if m:
                    body = m.group(1) + _title_case_heading(m.group(2)) + (m.group(3) if m.lastindex == 3 else "")
        except Exception:
            pass
        return _orig_st_markdown(body, *args, **kwargs)

    _pretty_dataframe._energy360_pretty = True
    st.markdown = _pretty_markdown
    st.dataframe = _pretty_dataframe
    st.plotly_chart = _pretty_plotly_chart
    st.subheader = _pretty_subheader

# ------------------------- Styling -------------------------
st.markdown("""
<style>

/* Keep the native sidebar toggle visible without reserving a blank header row. */
header[data-testid="stHeader"], [data-testid="stHeader"] {
 display:flex!important;
 visibility:visible!important;
 opacity:1!important;
 position:fixed!important;
 top:0!important; left:0!important; right:0!important;
 width:100%!important;
 height:0!important; min-height:0!important;
 padding:0!important; margin:0!important;
 background:transparent!important;
 border:0!important; box-shadow:none!important; overflow:visible!important;
 z-index:100000!important; pointer-events:none!important;
}
[data-testid="stHeader"] [data-testid="stToolbar"] {
 display:flex!important;
 visibility:visible!important;
 opacity:1!important;
 height:0!important; min-height:0!important;
 pointer-events:none!important;
 background:transparent!important;
}
[data-testid="stSidebarCollapseButton"],
[data-testid="stSidebarExpandButton"],
[data-testid="stSidebarCollapsedControl"]{
 display:flex!important;visibility:visible!important;opacity:1!important;
 pointer-events:auto!important;position:relative!important;z-index:100002!important
}
/* Minimal sidebar toggle: white arrow only, with no button tile. */
[data-testid="stSidebarCollapseButton"] button,
[data-testid="stSidebarExpandButton"] button,
[data-testid="stSidebarCollapsedControl"] button{
 display:flex!important;
 align-items:center!important;
 justify-content:center!important;
 visibility:visible!important;
 opacity:1!important;
 pointer-events:auto!important;
 color:#FFFFFF!important;
 background:transparent!important;
 border:0!important;
 border-radius:0!important;
 box-shadow:none!important;
 padding:0.25rem!important;
 min-width:2rem!important;
 min-height:2rem!important;
}
[data-testid="stSidebarCollapseButton"] button:hover,
[data-testid="stSidebarExpandButton"] button:hover,
[data-testid="stSidebarCollapsedControl"] button:hover,
[data-testid="stSidebarCollapseButton"] button:focus,
[data-testid="stSidebarExpandButton"] button:focus,
[data-testid="stSidebarCollapsedControl"] button:focus{
 color:#FFFFFF!important;
 background:transparent!important;
 border:0!important;
 box-shadow:none!important;
}
[data-testid="stSidebarCollapseButton"] button svg,
[data-testid="stSidebarExpandButton"] button svg,
[data-testid="stSidebarCollapsedControl"] button svg{
 color:#FFFFFF!important;
 fill:none!important;
 stroke:#FFFFFF!important;
}
[data-testid="stAppViewContainer"] .main{padding-top:0!important;margin-top:0!important}
section[data-testid="stMain"]{padding-top:0!important}

@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&display=swap');
html,body,[class*="css"]{font-family:Inter,Arial,sans-serif}
.stApp{background:#F4F7FB;color:#17324D}
.block-container{padding-top:0!important;padding-bottom:2rem;max-width:none!important;width:100%!important;margin-left:0!important;margin-right:0!important;box-sizing:border-box}
[data-testid="stMainBlockContainer"],.stMainBlockContainer,section[data-testid="stMain"] .block-container{width:100%!important;max-width:none!important;margin-left:0!important;margin-right:0!important;padding-left:clamp(1rem,2vw,2rem)!important;padding-right:clamp(1rem,2vw,2rem)!important;box-sizing:border-box!important}
[data-testid="stMain"]{min-width:0!important}
[data-testid="stAppViewContainer"]{width:100%!important}

[data-testid="stSidebar"]{background:linear-gradient(180deg,#031D36 0%,#0B2D4B 55%,#123C5D 100%);border-right:1px solid #D7E2EC}
[data-testid="stSidebar"]>div{padding-top:1rem}
[data-testid="stSidebar"] *{color:#F4F8FC}
.sidebar-brand{padding:2px 0 14px!important;border-bottom:0!important;margin-top:0!important;margin-bottom:12px!important}
.sidebar-brand-name{font-size:1.48rem;font-weight:850;letter-spacing:-.7px;color:#FFFFFF}
.sidebar-brand-name span{color:#22C5D5}
.sidebar-brand-sub{font-size:.78rem;color:#C4D3E0;margin-top:4px}
.sidebar-section{font-size:.74rem;font-weight:850;letter-spacing:1px;color:#FFFFFF;margin:20px 0 10px;padding:7px 10px;border-radius:8px;border-left:4px solid #08AFC2;background:linear-gradient(90deg,rgba(8,175,194,.38),rgba(8,175,194,.06));text-transform:uppercase}
[data-testid="stSidebar"] .stButton>button{width:100%;text-align:left;justify-content:flex-start;background:transparent;color:#F4F8FC;border:1px solid transparent;border-radius:8px;padding:.52rem .68rem;font-size:.88rem;font-weight:600}
[data-testid="stSidebar"] .stButton>button:hover{background:rgba(255,255,255,.12);border-color:rgba(255,255,255,.18);color:#FFFFFF}
[data-testid="stSidebar"] .stButton>button[kind="primary"]{background:linear-gradient(90deg,#0AA6BD,#0794B5);border-color:#27C3D4;color:#FFFFFF}

.utility-item{font-size:1rem;color:#173A59;font-weight:700}
.utility-avatar{background:#0DB7C8;color:#FFFFFF;border-radius:50%;width:30px;height:30px;display:flex;align-items:center;justify-content:center;font-size:.75rem;font-weight:800}
.hero-banner{position:relative;overflow:hidden;background:linear-gradient(90deg,rgba(4,35,65,.98) 0%,rgba(7,49,83,.94) 48%,rgba(8,57,85,.45) 100%),linear-gradient(135deg,#123C5D,#0A2946);padding:22px 26px 22px 28px;margin:0 -1rem 10px;min-height:132px;display:flex;align-items:center;border-left:5px solid #17C2D2}
.hero-banner:after{content:"";position:absolute;inset:0 0 0 42%;background-image:linear-gradient(90deg,rgba(5,35,66,.10),rgba(5,35,66,.04)),url("https://www.acer.europa.eu/sites/default/files/2024-03/ELE_KD_0.jpg");background-size:cover;background-position:center 54%;pointer-events:none}
.hero-banner{min-height:118px;padding:18px 24px;margin:0 calc(-1 * clamp(1rem,2vw,2rem)) 10px;border-left:5px solid #17C2D2;border-radius:0}
.hero-content{max-width:62%;text-shadow:0 1px 2px rgba(0,0,0,.12)}
/* Let Streamlit control sidebar width so the main panel can reclaim space when collapsed. */
[data-testid="stSidebar"] [data-testid="stSidebarContent"]{background:transparent}

@media(max-width:900px){.hero-banner:after{left:30%;opacity:.55}.hero-content{max-width:80%}.hero-title{font-size:1.45rem}.hero-subtitle{font-size:.78rem}}
.hero-content{position:relative;z-index:1}
.hero-title{color:#FFFFFF;font-size:2.05rem;font-weight:850;letter-spacing:-.8px;line-height:1.15}
.hero-subtitle{color:#E1EDF5;font-size:.92rem;margin-top:7px}
.filter-bar{background:#FFFFFF;border:1px solid #DCE6EF;border-radius:13px;padding:10px 14px;margin:0 0 17px;box-shadow:0 2px 10px rgba(22,55,82,.035)}
.filter-heading{font-weight:800;color:#183B59;font-size:.95rem;padding-top:7px}
div[data-testid="stMetric"]{background:#FFFFFF;border:1px solid #DCE6EF;padding:14px 16px;border-radius:13px;box-shadow:0 3px 12px rgba(22,55,82,.045)}
.metric-card{background:#FFFFFF;border:1px solid #DCE6EF;border-radius:13px;padding:13px 12px;min-height:91px;box-shadow:0 3px 12px rgba(22,55,82,.045);display:flex;align-items:center;gap:11px}
.metric-icon{width:46px;height:46px;min-width:46px;border-radius:11px;display:flex;align-items:center;justify-content:center;font-size:1.45rem;background:var(--icon-bg);color:var(--accent)}
.metric-label{font-size:.78rem;color:#526A80;font-weight:650;margin-bottom:4px}
.metric-value{font-size:1.34rem;line-height:1.25;color:#173A59;font-weight:850;white-space:nowrap}
.chart-panel{background:#FFFFFF;border:1px solid #DCE6EF;border-radius:13px;padding:13px 16px 8px;box-shadow:0 3px 12px rgba(22,55,82,.04);height:100%}
.chart-title{font-size:1.12rem;color:#183B59;font-weight:800;padding-bottom:10px;border-bottom:1px solid #E3EBF2;margin-bottom:8px}
h1,h2,h3{color:#183B59;letter-spacing:-.35px}
div[data-testid="stDataFrame"]{border:1px solid #E5EDF4;border-radius:10px}

/* Floating Energy 360 AI launcher stays visible while the page scrolls. */
div[class*="st-key-energy360_ai_launcher"] {
    position: fixed !important; right: 24px !important; bottom: 22px !important;
    width: auto !important; z-index: 1000500 !important; margin: 0 !important; padding: 0 !important;
}
div[class*="st-key-energy360_genie_open_btn"] button {
    background: linear-gradient(135deg,#0B3C75 0%,#1E7FD0 55%,#08AFC2 100%) !important; color: #FFFFFF !important;
    border: 0 !important; border-radius: 999px !important;
    min-height: 52px !important; padding: .5rem 1.35rem !important;
    box-shadow: 0 8px 24px rgba(11,60,117,.38) !important; font-weight: 800 !important; font-size: 1rem !important;
    letter-spacing: .2px; animation: genie-pulse 2.8s ease-out infinite;
}
div[class*="st-key-energy360_genie_open_btn"] button * { color: #FFFFFF !important; }
div[class*="st-key-energy360_genie_open_btn"] button:hover {
    filter: brightness(1.08); transform: translateY(-2px); box-shadow: 0 12px 28px rgba(11,60,117,.45) !important;
}
@keyframes genie-pulse { 0%{box-shadow:0 8px 24px rgba(11,60,117,.38),0 0 0 0 rgba(8,175,194,.55)} 70%{box-shadow:0 8px 24px rgba(11,60,117,.38),0 0 0 16px rgba(8,175,194,0)} 100%{box-shadow:0 8px 24px rgba(11,60,117,.38),0 0 0 0 rgba(8,175,194,0)} }
/* Genie chat window: header on top, answers scroll in the middle, message box stays at the bottom. */
div[class*="st-key-energy360_genie_panel"] {
    width: min(470px, 94vw) !important; height: min(640px, calc(100vh - 48px)) !important; flex: none !important; padding: 0 !important; gap: 0 !important;
    display: flex !important; flex-direction: column !important; position: relative !important;
    border-radius: 20px !important; border: 1px solid #CFE2F5 !important; overflow: hidden !important;
    box-shadow: 0 24px 60px rgba(11,60,117,.30) !important; background: #F5F9FD !important;
}
.genie-header { margin: 0 0 1rem; padding: 18px 108px 16px 20px; color: #fff;
    background: linear-gradient(135deg,#0B3C75 0%,#1E7FD0 60%,#08AFC2 100%); display:flex; gap:13px; align-items:center; }
.genie-avatar { width:46px; height:46px; min-width:46px; border-radius:14px; background:rgba(255,255,255,.18);
    display:flex; align-items:center; justify-content:center; font-size:1.6rem; }
.genie-title { font-size:1.25rem; font-weight:850; line-height:1.15; }
.genie-sub { font-size:.8rem; opacity:.9; margin-top:3px; }
/* New conversation and Close sit in the top-right corner of the header */
[data-testid="stLayoutWrapper"]:has(> div[class*="st-key-energy360_genie_actions"]) { position: static !important; height: 0; margin: 0; overflow: visible; }
div[class*="st-key-energy360_genie_actions"] { position: absolute !important; top: 24px; right: 14px; width: auto !important; z-index: 30;
    display: flex !important; flex-direction: row !important; gap: 8px !important; }
div[class*="st-key-energy360_genie_actions"] button { width: 32px !important; min-width: 32px !important; height: 32px !important; min-height: 32px !important;
    padding: 0 !important; border-radius: 999px !important; background: transparent !important; border: 0 !important; box-shadow: none !important;
    display:flex; align-items:center; justify-content:center; }
div[class*="st-key-energy360_genie_actions"] button, div[class*="st-key-energy360_genie_actions"] button * { color: #FFFFFF !important; }
div[class*="st-key-energy360_genie_actions"] button:hover { background: rgba(255,255,255,.22) !important; transform: none; }
div[class*="st-key-energy360_genie_actions"] button span[data-testid="stIconMaterial"] { font-size: 20px !important; }
/* Middle area: the only part that scrolls. Newest message sits at the bottom, right above the message box. */
[data-testid="stLayoutWrapper"]:has(> div[class*="st-key-energy360_genie_chat"]),
[data-testid="stLayoutWrapper"]:has(> div[class*="st-key-energy360_genie_welcome"]) { flex: 1 1 0 !important; min-height: 0 !important; display: flex !important; flex-direction: column !important; }
div[class*="st-key-energy360_genie_chat"], div[class*="st-key-energy360_genie_welcome"] {
    flex: 1 1 0 !important; min-height: 0 !important; overflow-y: auto !important; padding: 12px 14px !important; gap: .5rem !important; }
/* Turned upside down (and each message turned back) so the list opens at the newest message and scrolls up to older ones. */
div[class*="st-key-energy360_genie_chat"] { transform: rotate(180deg); direction: rtl; }
div[class*="st-key-energy360_genie_chat"] > * { transform: rotate(180deg); direction: ltr; }
div[class*="st-key-energy360_genie_chat"] > *, div[class*="st-key-energy360_genie_welcome"] > * { flex: none !important; }
/* Message box pinned at the bottom */
[data-testid="stLayoutWrapper"]:has(> div[class*="st-key-energy360_genie_bottom"]) { flex: none !important; }
div[class*="st-key-energy360_genie_bottom"] { background: #FFFFFF; padding: 10px 12px 12px !important; border-top: 1px solid #DCE6EF; gap: .4rem !important; }
.genie-thinking { display:flex; align-items:center; justify-content:center; gap:8px; padding:2px 0 0; margin:0;
    color:#1E7FD0; font-weight:600; font-size:.8rem; }
.genie-dots span { display:inline-block; width:7px; height:7px; margin-right:3px; border-radius:50%; background:#1E7FD0; animation: genie-bounce 1.2s infinite ease-in-out; }
.genie-dots span:nth-child(2){animation-delay:.15s} .genie-dots span:nth-child(3){animation-delay:.3s}
@keyframes genie-bounce { 0%,80%,100%{transform:scale(.5);opacity:.4} 40%{transform:scale(1);opacity:1} }
.genie-welcome { background:#FFFFFF; border:1px solid #DCE6EF; border-radius:14px; padding:12px 14px; margin-bottom:10px; color:#244A6B; font-size:.9rem; }
.genie-hint { font-size:.74rem; font-weight:800; color:#526A80; text-transform:uppercase; letter-spacing:.6px; margin:10px 0 12px; padding-bottom:4px; }
div[class*="st-key-energy360_genie_panel"] [data-testid="stChatMessage"] {
    background:#FFFFFF; border:1px solid #DCE6EF; border-radius:14px; padding:.65rem .8rem; margin-bottom:0; box-shadow:0 2px 8px rgba(22,55,82,.05); }
div[class*="st-key-energy360_genie_panel"] [data-testid="stChatMessage"]:has([data-testid="stChatMessageAvatarUser"]) { background:#E8F2FC; border-color:#BFD9F2; }
div[class*="st-key-energy360_genie_welcome"] .stButton { margin-bottom: 6px; }
div[class*="st-key-energy360_genie_welcome"] .stButton > button {
    border-radius: 999px !important; border:1px solid #BFD9F2 !important; background:#FFFFFF !important; color:#0B3C75 !important;
    font-weight:650 !important; font-size:.84rem !important; text-align:left; justify-content:flex-start; min-height:38px; }
div[class*="st-key-energy360_genie_welcome"] .stButton > button:hover { background:#E8F2FC !important; border-color:#1E7FD0 !important; }
/* Message box: one rounded bar with the Send button inside it on the right */
div[class*="st-key-energy360_genie_panel"] [data-testid="stForm"] { border:1.5px solid #BFD9F2 !important; border-radius: 999px !important; padding: 4px 2px 4px 16px !important; background:#fff !important; }
div[class*="st-key-energy360_genie_panel"] [data-testid="stForm"] [data-testid="stTextInputRootElement"],
div[class*="st-key-energy360_genie_panel"] [data-testid="stForm"] [data-baseweb="input"],
div[class*="st-key-energy360_genie_panel"] [data-testid="stForm"] [data-baseweb="base-input"] { border:0 !important; background:transparent !important; box-shadow:none !important; }
div[class*="st-key-energy360_genie_panel"] [data-testid="stForm"] [data-testid="stHorizontalBlock"] { gap: .4rem !important; align-items: center; }
div[class*="st-key-energy360_genie_panel"] [data-testid="stFormSubmitButton"] button {
    width: 40px !important; min-width: 40px !important; height: 40px !important; min-height: 40px !important; padding: 0 !important;
    border-radius: 999px !important; background: transparent !important; border: 0 !important; box-shadow: none !important;
    display:flex; align-items:center; justify-content:center; }
div[class*="st-key-energy360_genie_panel"] [data-testid="stFormSubmitButton"] button, div[class*="st-key-energy360_genie_panel"] [data-testid="stFormSubmitButton"] button * { color:#1E7FD0 !important; }
div[class*="st-key-energy360_genie_panel"] [data-testid="stFormSubmitButton"] button span[data-testid="stIconMaterial"] { font-size: 26px !important; }
div[class*="st-key-energy360_genie_panel"] [data-testid="stFormSubmitButton"] button:hover { background:#E8F2FC !important; }
/* The text box already submits with Enter; hide the hint that overlapped the placeholder. */
div[class*="st-key-energy360_ai_launcher"] [data-testid="InputInstructions"],
div[class*="st-key-energy360_genie_panel"] [data-testid="InputInstructions"] { display: none !important; }
div[class*="st-key-energy360_genie_panel"] [data-testid="stTextInput"] input { padding-right: .75rem !important; }

@media(max-width:1050px){.metric-value{font-size:1.08rem}.hero-title{font-size:1.6rem}.hero-banner:after{width:42%}}

/* Property chart section labels are bold; chart-internal titles remain regular. */
.property-chart-section-heading {
    font-weight: 800 !important;
    text-transform: none !important;
    font-size: 1.15rem;
    color: #183B59;
    margin: 0 0 0.75rem 0;
}
.js-plotly-plot .gtitle,
.js-plotly-plot .gtitle text,
.js-plotly-plot .gtitle tspan {
    font-weight: 700 !important;
    text-transform: none !important;
}
/* Consistent bold Pascal Case headers throughout every app page. */
h1, h2, h3, h4, h5, h6,
[data-testid="stSubheader"],
[data-testid="stMetricLabel"],
[data-testid="stDataFrame"] [role="columnheader"],
[data-testid="stTable"] th,
[data-testid="stTabs"] button[role="tab"],
[data-testid="stSidebar"] .stButton > button,
.chart-title,
.js-plotly-plot .xtitle,
.js-plotly-plot .ytitle,
.js-plotly-plot .legendtitle,
.js-plotly-plot .annotation-text {
    font-weight: 800 !important;
    text-transform: capitalize !important;
}

/* Energy360 typography system: consistent, compact and readable across pages. */
html, body, [class*="css"], .stApp {
    font-family: Inter, "Segoe UI", Arial, sans-serif !important;
    font-size: 14px !important;
    line-height: 1.5 !important;
}
.stMarkdown, .stMarkdown p, .stText, [data-testid="stText"],
[data-testid="stCaptionContainer"], .stCaption, .stAlert,
[data-testid="stAlert"] p, .stExpander p {
    font-size: 0.875rem !important;
    line-height: 1.5 !important;
}
h1, .stTitle, [data-testid="stTitle"] {
    font-size: 1.55rem !important;
    line-height: 1.25 !important;
    font-weight: 700 !important;
    letter-spacing: -0.35px !important;
}
h2, .stSubheader, [data-testid="stSubheader"] {
    font-size: 1.18rem !important;
    line-height: 1.35 !important;
    font-weight: 650 !important;
    letter-spacing: -0.2px !important;
}
h3, h4, h5, h6 {
    font-size: 1rem !important;
    line-height: 1.35 !important;
    font-weight: 650 !important;
}
.hero-title { font-size: 1.85rem !important; line-height: 1.2 !important; font-weight: 750 !important; }
.hero-subtitle { font-size: 0.88rem !important; line-height: 1.45 !important; }
.sidebar-brand-name { font-size: 1.35rem !important; }
.sidebar-brand-sub { font-size: 0.75rem !important; }
.sidebar-section { font-size: 0.72rem !important; letter-spacing: 0.9px !important; }
[data-testid="stSidebar"] .stButton > button {
    font-size: 0.84rem !important;
    line-height: 1.35 !important;
    font-weight: 550 !important;
    padding: 0.48rem 0.65rem !important;
}
label, [data-testid="stWidgetLabel"], [data-testid="stWidgetLabel"] p,
.stSelectbox label, .stTextInput label, .stDateInput label,
.stNumberInput label, .stRadio label, .stMultiSelect label {
    font-size: 0.82rem !important;
    line-height: 1.35 !important;
    font-weight: 600 !important;
}
input, textarea, [data-baseweb="select"] *, [data-baseweb="input"] *,
[data-testid="stDateInput"] input, [data-testid="stNumberInput"] input {
    font-size: 0.86rem !important;
}
.stButton > button, .stDownloadButton > button, [data-testid="stFormSubmitButton"] button {
    font-size: 0.84rem !important;
    line-height: 1.35 !important;
    font-weight: 600 !important;
}
div[data-testid="stMetric"] { padding: 12px 14px !important; }
[data-testid="stMetricLabel"], [data-testid="stMetricLabel"] p {
    font-size: 0.78rem !important;
    line-height: 1.3 !important;
    font-weight: 600 !important;
}
[data-testid="stMetricValue"], [data-testid="stMetricValue"] div {
    font-size: 1.45rem !important;
    line-height: 1.25 !important;
    font-weight: 700 !important;
}
[data-testid="stMetricDelta"], [data-testid="stMetricDelta"] div {
    font-size: 0.75rem !important;
}
.metric-label { font-size: 0.76rem !important; }
.metric-value { font-size: 1.25rem !important; }
.chart-title, .property-chart-section-heading {
    font-size: 0.98rem !important;
    line-height: 1.35 !important;
    font-weight: 650 !important;
}
[data-testid="stTabs"] button[role="tab"] {
    font-size: 0.82rem !important;
    line-height: 1.3 !important;
    font-weight: 600 !important;
    padding: 0.55rem 0.8rem !important;
}
[data-testid="stDataFrame"], [data-testid="stDataFrame"] *,
[data-testid="stTable"], [data-testid="stTable"] * {
    font-size: 0.80rem !important;
    line-height: 1.4 !important;
}
[data-testid="stDataFrame"] [role="columnheader"],
[data-testid="stTable"] th {
    font-size: 0.78rem !important;
    font-weight: 650 !important;
}
[data-testid="stCaptionContainer"] p, .stCaption {
    font-size: 0.76rem !important;
    color: #62778A !important;
}
.filter-heading { font-size: 0.88rem !important; }
.utility-item { font-size: 0.92rem !important; }
.utility-avatar { font-size: 0.72rem !important; }
.js-plotly-plot, .js-plotly-plot text {
    font-family: Inter, "Segoe UI", Arial, sans-serif !important;
}
.js-plotly-plot .xtick text, .js-plotly-plot .ytick text,
.js-plotly-plot .legendtext, .js-plotly-plot .annotation-text {
    font-size: 11px !important;
}
.js-plotly-plot .gtitle, .js-plotly-plot .gtitle text, .js-plotly-plot .gtitle tspan { font-size: 15px !important; font-weight: 700 !important; fill: #0B2A4A !important; }
.js-plotly-plot .xtitle, .js-plotly-plot .ytitle {
    font-size: 12px !important;
    font-weight: 500 !important;
}
@media (max-width: 900px) {
    html, body, [class*="css"], .stApp { font-size: 13px !important; }
    .hero-title { font-size: 1.45rem !important; }
    h1, .stTitle, [data-testid="stTitle"] { font-size: 1.35rem !important; }
    h2, .stSubheader, [data-testid="stSubheader"] { font-size: 1.08rem !important; }
}


/* Keep the complete hero heading and subtitle inside the solid blue area. */
.hero-banner:after {
    left: 58% !important;
    right: 0 !important;
    width: auto !important;
}
.hero-content {
    max-width: 56% !important;
    flex: 0 0 56% !important;
    position: relative !important;
    z-index: 2 !important;
}
.hero-subtitle {
    display: block !important;
    width: fit-content !important;
    max-width: 100% !important;
    color: #E1EDF5 !important;
    background: transparent !important;
    border: 0 !important;
    border-radius: 0 !important;
    box-shadow: none !important;
    padding: 0 !important;
    margin-top: 7px !important;
    overflow-wrap: anywhere !important;
}
@media (max-width: 900px) {
    .hero-banner:after { left: 68% !important; right: 0 !important; width: auto !important; }
    .hero-content { max-width: 65% !important; flex-basis: 65% !important; }
}
@media (max-width: 600px) {
    .hero-banner:after { left: 72% !important; opacity: 0.45 !important; }
    .hero-content { max-width: 70% !important; flex-basis: 70% !important; }
}


/* Hide export controls throughout the app, including page-specific CSV actions. */
[data-testid="stDownloadButton"],
.stDownloadButton,
div[data-testid="stDownloadButton"] {
    display: none !important;
}
/* Remove the Streamlit status/rendering badge from the top chrome. */
[data-testid="stStatusWidget"],
[data-testid="stToolbar"] [data-testid="stStatusWidget"],
.stStatusWidget {
    display: none !important;
}


/* Sidebar arrow: crisp white icon on a transparent hit target. */
[data-testid="stSidebarCollapseButton"],
[data-testid="stSidebarExpandButton"],
[data-testid="stSidebarCollapsedControl"] {
    position: fixed !important;
    top: 8px !important;
    left: calc(var(--sidebar-width, 18rem) - 42px) !important;
    z-index: 100010 !important;
    display: flex !important;
    visibility: visible !important;
    opacity: 1 !important;
}
[data-testid="stSidebarCollapseButton"] button,
[data-testid="stSidebarExpandButton"] button,
[data-testid="stSidebarCollapsedControl"] button {
    width: 30px !important;
    height: 30px !important;
    min-width: 30px !important;
    min-height: 30px !important;
    padding: 0 !important;
    display: flex !important;
    align-items: center !important;
    justify-content: center !important;
    color: #FFFFFF !important;
    background: transparent !important;
    border: 0 !important;
    border-radius: 6px !important;
    box-shadow: none !important;
    pointer-events: auto !important;
}
[data-testid="stSidebarCollapseButton"] button:hover,
[data-testid="stSidebarExpandButton"] button:hover,
[data-testid="stSidebarCollapsedControl"] button:hover {
    background: rgba(255,255,255,0.12) !important;
    color: #FFFFFF !important;
}
[data-testid="stSidebarCollapseButton"] button svg,
[data-testid="stSidebarExpandButton"] button svg,
[data-testid="stSidebarCollapsedControl"] button svg,
[data-testid="stSidebarCollapseButton"] button svg *,
[data-testid="stSidebarExpandButton"] button svg *,
[data-testid="stSidebarCollapsedControl"] button svg * {
    color: #FFFFFF !important;
    fill: #FFFFFF !important;
    stroke: #FFFFFF !important;
    opacity: 1 !important;
}
/* Start the sidebar and hero ribbon at the same top edge. */
[data-testid="stAppViewContainer"],
[data-testid="stMain"],
section[data-testid="stMain"] {
    padding-top: 0 !important;
    margin-top: 0 !important;
}
[data-testid="stSidebar"] {
    top: 0 !important;
}
[data-testid="stSidebar"] > div {
    padding-top: 0.45rem !important;
}
.block-container,
[data-testid="stMainBlockContainer"],
section[data-testid="stMain"] .block-container {
    padding-top: 0 !important;
    margin-top: 0 !important;
}
.hero-banner {
    margin-top: 0 !important;
}


/* Remove Streamlit's white top toolbar strip without losing the sidebar toggle. */
header[data-testid="stHeader"],
[data-testid="stHeader"] {
    height: 0 !important;
    min-height: 0 !important;
    background: transparent !important;
    border: 0 !important;
    box-shadow: none !important;
}
[data-testid="stToolbar"] {
    height: 0 !important;
    min-height: 0 !important;
    padding: 0 !important;
    margin: 0 !important;
    background: transparent !important;
    border: 0 !important;
    box-shadow: none !important;
    overflow: visible !important;
}
/* Do not hide toolbar children: Streamlit places the collapsed-sidebar control here. */
[data-testid="stToolbar"] > div {
    visibility: visible !important;
}
[data-testid="stToolbarActions"],
[data-testid="stStatusWidget"],
[data-testid="stDecoration"],
#MainMenu,
.stDeployButton {
    display: none !important;
}
/* Keep the sidebar control visible and fixed in both expanded and collapsed states. */
[data-testid="stSidebarCollapseButton"],
[data-testid="stSidebarExpandButton"] {
    position: fixed !important;
    top: 8px !important;
    left: calc(var(--sidebar-width, 18rem) - 42px) !important;
    z-index: 100020 !important;
    display: flex !important;
    visibility: visible !important;
    opacity: 1 !important;
    pointer-events: auto !important;
}
[data-testid="stSidebarCollapsedControl"] {
    position: fixed !important;
    top: 8px !important;
    left: 8px !important;
    z-index: 100020 !important;
    display: flex !important;
    visibility: visible !important;
    opacity: 1 !important;
    pointer-events: auto !important;
}
[data-testid="stSidebarCollapseButton"] button,
[data-testid="stSidebarExpandButton"] button,
[data-testid="stSidebarCollapsedControl"] button {
    width: 32px !important;
    height: 32px !important;
    min-width: 32px !important;
    min-height: 32px !important;
    padding: 0 !important;
    display: flex !important;
    align-items: center !important;
    justify-content: center !important;
    color: #FFFFFF !important;
    background: transparent !important;
    border: 0 !important;
    border-radius: 5px !important;
    box-shadow: none !important;
    opacity: 1 !important;
    visibility: visible !important;
    pointer-events: auto !important;
}
[data-testid="stSidebarCollapseButton"] button:hover,
[data-testid="stSidebarExpandButton"] button:hover,
[data-testid="stSidebarCollapsedControl"] button:hover {
    color: #FFFFFF !important;
    background: rgba(255,255,255,0.14) !important;
}
[data-testid="stSidebarCollapseButton"] button svg,
[data-testid="stSidebarExpandButton"] button svg,
[data-testid="stSidebarCollapsedControl"] button svg,
[data-testid="stSidebarCollapseButton"] button svg *,
[data-testid="stSidebarExpandButton"] button svg *,
[data-testid="stSidebarCollapsedControl"] button svg * {
    color: #FFFFFF !important;
    fill: #FFFFFF !important;
    stroke: #FFFFFF !important;
    opacity: 1 !important;
}


/* Crop/zoom the hero artwork so its source-image edges never appear as a frame. */
.hero-banner {
    border-top: 0 !important;
    border-right: 0 !important;
    border-bottom: 0 !important;
    outline: 0 !important;
    box-shadow: none !important;
    background-color: #082D4D !important;
}
.hero-banner:after {
    top: -10px !important;
    right: -14px !important;
    bottom: -10px !important;
    left: 58% !important;
    width: auto !important;
    background-size: cover !important;
    background-position: center 54% !important;
    transform: scale(1.07) !important;
    transform-origin: center center !important;
}
@media (max-width: 900px) {
    .hero-banner:after {
        left: 68% !important;
        right: -12px !important;
        transform: scale(1.08) !important;
    }
}
@media (max-width: 600px) {
    .hero-banner:after {
        left: 72% !important;
        right: -10px !important;
        transform: scale(1.1) !important;
    }
}
/* Eliminate any residual top gap before the banner. */
[data-testid="stMain"],
section[data-testid="stMain"],
[data-testid="stMainBlockContainer"],
section[data-testid="stMain"] .block-container {
    padding-top: 0 !important;
    margin-top: 0 !important;
}


/* Reliable white sidebar toggle in both expanded and collapsed layouts. */
header[data-testid="stHeader"],
[data-testid="stHeader"] {
    position: fixed !important;
    top: 0 !important;
    left: 0 !important;
    right: 0 !important;
    height: 40px !important;
    min-height: 40px !important;
    overflow: visible !important;
    background: transparent !important;
    border: 0 !important;
    box-shadow: none !important;
    pointer-events: none !important;
    z-index: 100100 !important;
}
[data-testid="stToolbar"] {
    height: 40px !important;
    min-height: 40px !important;
    overflow: visible !important;
    background: transparent !important;
    pointer-events: none !important;
}
[data-testid="stSidebarCollapseButton"],
[data-testid="stSidebarExpandButton"] {
    position: fixed !important;
    top: 6px !important;
    left: 248px !important;
    display: flex !important;
    visibility: visible !important;
    opacity: 1 !important;
    z-index: 100200 !important;
    pointer-events: auto !important;
}
[data-testid="stSidebarCollapsedControl"] {
    position: fixed !important;
    top: 6px !important;
    left: 8px !important;
    display: flex !important;
    visibility: visible !important;
    opacity: 1 !important;
    z-index: 100200 !important;
    pointer-events: auto !important;
}
[data-testid="stSidebarCollapseButton"] button,
[data-testid="stSidebarExpandButton"] button,
[data-testid="stSidebarCollapsedControl"] button,
button[aria-label*="sidebar" i],
button[title*="sidebar" i] {
    display: flex !important;
    align-items: center !important;
    justify-content: center !important;
    width: 32px !important;
    height: 32px !important;
    min-width: 32px !important;
    min-height: 32px !important;
    padding: 0 !important;
    color: #FFFFFF !important;
    background: rgba(3, 29, 54, 0.92) !important;
    border: 1px solid rgba(255,255,255,0.55) !important;
    border-radius: 6px !important;
    box-shadow: 0 1px 4px rgba(0,0,0,0.22) !important;
    opacity: 1 !important;
    visibility: visible !important;
    pointer-events: auto !important;
}
[data-testid="stSidebarCollapseButton"] button svg,
[data-testid="stSidebarExpandButton"] button svg,
[data-testid="stSidebarCollapsedControl"] button svg,
button[aria-label*="sidebar" i] svg,
button[title*="sidebar" i] svg,
[data-testid="stSidebarCollapseButton"] button svg *,
[data-testid="stSidebarExpandButton"] button svg *,
[data-testid="stSidebarCollapsedControl"] button svg * {
    color: #FFFFFF !important;
    fill: none !important;
    stroke: #FFFFFF !important;
    opacity: 1 !important;
}


/* Final banner treatment: solid blue only, with no turbine image or image frame. */
.hero-banner {
    position: relative !important;
    overflow: hidden !important;
    background: linear-gradient(110deg, #062744 0%, #0A3558 58%, #10466B 100%) !important;
    border: 0 !important;
    outline: 0 !important;
    box-shadow: none !important;
    margin-top: 0 !important;
}
.hero-banner:after {
    content: none !important;
    display: none !important;
    background: none !important;
}
/* Remove the white Streamlit top strip and its reserved height. */
header[data-testid="stHeader"],
[data-testid="stHeader"],
[data-testid="stToolbar"] {
    background: transparent !important;
    border: 0 !important;
    box-shadow: none !important;
}
[data-testid="stHeader"] {
    height: 0 !important;
    min-height: 0 !important;
}
[data-testid="stToolbar"] {
    height: 0 !important;
    min-height: 0 !important;
    padding: 0 !important;
    margin: 0 !important;
    overflow: visible !important;
}
/* Keep only the native sidebar toggle available above the page. */
[data-testid="stSidebarCollapseButton"],
[data-testid="stSidebarExpandButton"],
[data-testid="stSidebarCollapsedControl"] {
    z-index: 100300 !important;
    visibility: visible !important;
    opacity: 1 !important;
}


/* Restore the original Energy360 hero image treatment. */
.hero-banner {
    position: relative !important;
    overflow: hidden !important;
    background: linear-gradient(90deg, rgba(4,35,65,.98) 0%, rgba(7,49,83,.94) 48%, rgba(8,57,85,.45) 100%), linear-gradient(135deg,#123C5D,#0A2946) !important;
    border-left: 5px solid #17C2D2 !important;
    border-top: 0 !important;
    border-right: 0 !important;
    border-bottom: 0 !important;
}
.hero-banner:after {
    content: "" !important;
    display: block !important;
    position: absolute !important;
    inset: 0 0 0 42% !important;
    background-image: linear-gradient(90deg,rgba(5,35,66,.10),rgba(5,35,66,.04)), url("https://www.acer.europa.eu/sites/default/files/2024-03/ELE_KD_0.jpg") !important;
    background-size: cover !important;
    background-position: center 54% !important;
    transform: none !important;
    pointer-events: none !important;
    z-index: 0 !important;
}
.hero-content { position: relative !important; z-index: 1 !important; }

/* Slim white arrow only: no border, no tile, and visible at either sidebar state. */
[data-testid="stSidebarCollapseButton"],
[data-testid="stSidebarExpandButton"] {
    position: fixed !important;
    top: 7px !important;
    left: 258px !important;
    width: 24px !important;
    height: 28px !important;
    min-width: 24px !important;
    min-height: 28px !important;
    display: flex !important;
    align-items: center !important;
    justify-content: center !important;
    visibility: visible !important;
    opacity: 1 !important;
    z-index: 100500 !important;
    pointer-events: auto !important;
}
[data-testid="stSidebarCollapsedControl"] {
    position: fixed !important;
    top: 7px !important;
    left: 7px !important;
    width: 24px !important;
    height: 28px !important;
    min-width: 24px !important;
    min-height: 28px !important;
    display: flex !important;
    align-items: center !important;
    justify-content: center !important;
    visibility: visible !important;
    opacity: 1 !important;
    z-index: 100500 !important;
    pointer-events: auto !important;
}
[data-testid="stSidebarCollapseButton"] button,
[data-testid="stSidebarExpandButton"] button,
[data-testid="stSidebarCollapsedControl"] button {
    width: 22px !important;
    height: 26px !important;
    min-width: 22px !important;
    min-height: 26px !important;
    padding: 0 !important;
    margin: 0 !important;
    color: #FFFFFF !important;
    background: transparent !important;
    border: none !important;
    outline: none !important;
    box-shadow: none !important;
    border-radius: 0 !important;
    display: flex !important;
    align-items: center !important;
    justify-content: center !important;
    opacity: 1 !important;
    visibility: visible !important;
    pointer-events: auto !important;
}
[data-testid="stSidebarCollapseButton"] button:hover,
[data-testid="stSidebarExpandButton"] button:hover,
[data-testid="stSidebarCollapsedControl"] button:hover,
[data-testid="stSidebarCollapseButton"] button:focus,
[data-testid="stSidebarExpandButton"] button:focus,
[data-testid="stSidebarCollapsedControl"] button:focus {
    color: #FFFFFF !important;
    background: transparent !important;
    border: none !important;
    outline: none !important;
    box-shadow: none !important;
}
[data-testid="stSidebarCollapseButton"] button svg,
[data-testid="stSidebarExpandButton"] button svg,
[data-testid="stSidebarCollapsedControl"] button svg,
[data-testid="stSidebarCollapseButton"] button svg *,
[data-testid="stSidebarExpandButton"] button svg *,
[data-testid="stSidebarCollapsedControl"] button svg * {
    color: #FFFFFF !important;
    fill: none !important;
    stroke: #FFFFFF !important;
    opacity: 1 !important;
}


/* Keep the entire hero heading and subtitle on the solid-blue side. */
.hero-banner {
    position: relative !important;
}
.hero-banner:after {
    left: 62% !important;
    right: 0 !important;
    width: auto !important;
    background-position: center center !important;
}
.hero-content {
    position: relative !important;
    z-index: 2 !important;
    width: 60% !important;
    max-width: 60% !important;
    flex: 0 0 60% !important;
}
.hero-title,
.hero-subtitle {
    display: block !important;
    max-width: 100% !important;
    overflow-wrap: anywhere !important;
    background: transparent !important;
    box-shadow: none !important;
}
.hero-subtitle {
    color: #E1EDF5 !important;
    white-space: normal !important;
}
@media (max-width: 900px) {
    .hero-banner:after { left: 68% !important; }
    .hero-content { width: 65% !important; max-width: 65% !important; flex-basis: 65% !important; }
}
@media (max-width: 600px) {
    .hero-banner:after { left: 72% !important; }
    .hero-content { width: 68% !important; max-width: 68% !important; flex-basis: 68% !important; }
}


/* Improve contrast and hierarchy for selected-property information. */
.property-detail-line {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 4px 8px;
    margin: 7px 0 5px !important;
    color: #29445D !important;
    font-size: 0.88rem !important;
    font-weight: 500 !important;
    line-height: 1.55 !important;
}
.property-detail-line .property-type {
    color: #102F4A !important;
    font-weight: 750 !important;
}
.property-meta-line {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 6px 18px;
    margin: 3px 0 12px !important;
    padding: 8px 11px;
    background: #E8F0F7 !important;
    border: 1px solid #C9D8E6 !important;
    border-radius: 7px;
    color: #29445D !important;
    font-size: 0.82rem !important;
    font-weight: 500 !important;
    line-height: 1.5 !important;
}
.property-meta-line span {
    color: #29445D !important;
}
.property-meta-line strong {
    color: #102F4A !important;
    font-weight: 750 !important;
    margin-right: 4px;
}

</style>
""", unsafe_allow_html=True)

CATALOG = os.getenv("ENERGY360_CATALOG", "energy")
SCHEMA = os.getenv("ENERGY360_SCHEMA", "energy")

PAGES = [
    "Executive Dashboard", "Energy Generation", "Transmission & Distribution",
    "Energy Consumption", "Property Energy Management", "Asset Management", "Forecasting & Analytics",
    "Sustainability", "Energy Cost & Trading", "Geographical Analysis",
    "Reports & Insights",
]

@st.cache_resource(show_spinner=False)
def data_client():
    return EnergyData(CATALOG, SCHEMA)

@st.cache_data(ttl=900, show_spinner=False)
def table_list():
    return data_client().list_tables()

@st.cache_data(ttl=900, show_spinner=False)
def date_bounds():
    return data_client().date_bounds()

@st.cache_data(ttl=900, show_spinner=False)
def get_dashboard_data(start_date, end_date, state):
    return data_client().dashboard_data(start_date, end_date, state)

@st.cache_data(ttl=900, show_spinner=False)
def get_generation_data(start_date, end_date, state):
    return data_client().generation_data(start_date, end_date, state)

@st.cache_data(ttl=900, show_spinner=False)
def get_consumption_data(start_date, end_date, state):
    return data_client().consumption_data(start_date, end_date, state)

@st.cache_data(ttl=900, show_spinner=False)
def get_grid_data(start_date, end_date, state):
    return data_client().grid_data(start_date, end_date, state)

@st.cache_data(ttl=900, show_spinner=False)
def get_asset_data(start_date, end_date, state):
    return data_client().asset_data(start_date, end_date, state)

@st.cache_data(ttl=900, show_spinner=False)
def get_sustainability_data(start_date, end_date, state):
    return data_client().sustainability_data(start_date, end_date, state)

@st.cache_data(ttl=900, show_spinner=False)
def get_cost_data(start_date, end_date, state):
    return data_client().cost_data(start_date, end_date, state)

@st.cache_data(ttl=900, show_spinner=False)
def get_state_data(start_date, end_date):
    return data_client().state_data(start_date, end_date)


@st.cache_data(ttl=900, show_spinner=False)
def get_property_list():
    return data_client().property_list()

@st.cache_data(ttl=900, show_spinner=False)
def _all_property_energy():
    # One query for every property instead of one query per property.
    return data_client().property_energy_data()


@st.cache_data(ttl=900, show_spinner=False)
def _all_compliance_obligations():
    return data_client().property_compliance_obligations()


@st.cache_data(ttl=900, show_spinner=False)
def _all_compliance_reports():
    return data_client().property_compliance_reports()


def _rows_for_property(frame, property_id):
    if frame is None or frame.empty or "property_id" not in frame.columns:
        return pd.DataFrame() if frame is None else frame.iloc[0:0]
    return frame[frame["property_id"].astype(str) == str(property_id)].reset_index(drop=True)


def get_property_energy(property_id):
    return _rows_for_property(_all_property_energy(), property_id)


def get_property_obligations(property_id):
    return _rows_for_property(_all_compliance_obligations(), property_id).drop(columns=["property_id"], errors="ignore")


def get_property_reports(property_id):
    return _rows_for_property(_all_compliance_reports(), property_id).drop(columns=["property_id"], errors="ignore")


get_property_energy.clear = _all_property_energy.clear
get_property_obligations.clear = _all_compliance_obligations.clear
get_property_reports.clear = _all_compliance_reports.clear

@st.cache_data(ttl=900, show_spinner=False)
def get_property_meters(property_id):
    return data_client().property_meter_data(property_id)

@st.cache_data(ttl=900, show_spinner=False)
def get_property_accounts(property_id):
    return data_client().property_account_data(property_id)

@st.cache_data(ttl=900, show_spinner=False)
def get_property_vendors(property_id):
    return data_client().property_vendor_data(property_id)

@st.cache_data(ttl=900, show_spinner=False)
def get_property_rates(property_id):
    return data_client().property_rate_data(property_id)

@st.cache_data(ttl=900, show_spinner=False)
def get_property_contracts(property_id):
    return data_client().property_contract_data(property_id)

@st.cache_data(ttl=900, show_spinner=False)
def get_property_meter_contracts(property_id):
    return data_client().property_meter_contract_data(property_id)

def update_contract_link(scope,link_id,contract_number,contract_name,start_date,end_date):
    return data_client().update_contract_link(scope,link_id,contract_number,contract_name,start_date,end_date)

def delete_contract_link(scope,link_id):
    return data_client().delete_contract_link(scope,link_id)

def _current_user():
    """Signed-in Databricks user (set by Databricks Apps), used to record who asked for or decided an approval."""
    try:
        headers = st.context.headers
        return str(headers.get("X-Forwarded-Email") or headers.get("X-Forwarded-Preferred-Username") or "app user")
    except Exception:
        return "app user"


def get_contract_approvals(property_id=None):
    """Approval requests (not cached, so a decision shows straight away). Creates the table on first use."""
    try:
        return data_client().contract_approvals_data(property_id)
    except DataAccessError:
        data_client().ensure_contract_approval_table()
        return data_client().contract_approvals_data(property_id)


def submit_contract_request(*args, **kwargs):
    try:
        return data_client().submit_contract_request(*args, **kwargs)
    except DataAccessError:
        data_client().ensure_contract_approval_table()
        return data_client().submit_contract_request(*args, **kwargs)


def get_contract_management_options():
    return data_client().contract_management_options()

def get_contract_management_data(property_id, scope):
    return data_client().contract_management_data(property_id, scope)

@st.cache_data(ttl=900, show_spinner=False)
def get_all_contracts():
    return data_client().all_contracts_data()


@st.cache_data(ttl=900, show_spinner=False)
def _all_property_bills():
    return data_client().property_bill_data()


def get_property_bills(property_id):
    return _rows_for_property(_all_property_bills(), property_id).drop(columns=["property_id"], errors="ignore")


get_property_bills.clear = _all_property_bills.clear  # existing code calls get_property_bills.clear()


def _bill_volume_folder(property_id):
    root = (os.getenv("ENERGY360_BILLS_VOLUME_PATH") or "/Volumes/energy/energy/energy360data").rstrip("/")
    safe_property = re.sub(r"[^A-Za-z0-9_-]+", "_", str(property_id))
    return f"{root}/utility_bills/{safe_property}"


def _bill_volume_client():
    from databricks.sdk import WorkspaceClient
    return WorkspaceClient()


_BILL_TABLE_LABELS = {
    "bill number": "bill_number", "invoice number": "bill_number", "invoice no": "bill_number", "invoice #": "bill_number",
    "invoice id": "bill_number", "bill no": "bill_number", "bill id": "bill_number",
    "invoice date": "invoice_date", "bill date": "invoice_date", "statement date": "invoice_date",
    "due date": "due_date", "payment due date": "due_date", "payment due": "due_date",
    "billing period": "period", "service period": "period", "bill period": "period",
    "property id": "property_id",
    "utility account": "account_number", "account number": "account_number", "account no": "account_number",
    "account id": "account_number", "account": "account_number",
    "meter id": "meter_id_text", "meter number": "meter_number", "meter no": "meter_number", "meter": "meter_number",
    "usage quantity": "total_usage_quantity", "usage": "total_usage_quantity", "consumption": "total_usage_quantity",
    "unit": "usage_unit", "uom": "usage_unit", "commodity": "_commodity",
}


def _bill_table_values(text):
    """Bills often print a row of headings and then the row of values; pair them up in order."""
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    key = lambda ln: re.sub(r"\s+", " ", ln.lower().rstrip(":").strip())
    found = {}
    i = 0
    while i < len(lines):
        if key(lines[i]) in _BILL_TABLE_LABELS:
            run = []
            while i < len(lines) and key(lines[i]) in _BILL_TABLE_LABELS:
                run.append(_BILL_TABLE_LABELS[key(lines[i])])
                i += 1
            values = lines[i:i + len(run)]
            if len(values) == len(run) and not any(key(v) in _BILL_TABLE_LABELS for v in values):
                for field, value in zip(run, values):
                    found.setdefault(field, value)
                i += len(run)
            continue
        i += 1
    return found


def _bill_layout_values(layout_text):
    """Some PDFs print headings in a row with the values underneath in matching columns; read them by column position."""
    found = {}
    lines = layout_text.splitlines()
    label_re = re.compile("|".join(sorted((re.escape(k) for k in _BILL_TABLE_LABELS), key=len, reverse=True)), re.I)
    for i, line in enumerate(lines):
        hits = [(m.start(), _BILL_TABLE_LABELS[re.sub(r"\s+", " ", m.group(0).lower())]) for m in label_re.finditer(line)
                if (m.start() == 0 or line[m.start() - 1] == " ") and (m.end() == len(line) or line[m.end()] in " :")]
        if len(hits) < 2 or re.sub(label_re, "", line).strip(" :"):
            continue
        nxt = next((x for x in lines[i + 1:i + 4] if x.strip()), "")
        if not nxt:
            continue
        for n, (pos, field) in enumerate(hits):
            end = hits[n + 1][0] if n + 1 < len(hits) else len(nxt)
            value = nxt[max(pos - 2, 0):end].strip() if n else nxt[:end].strip()
            if value and field not in found and re.sub(r"\s+", " ", value.lower()) not in _BILL_TABLE_LABELS:
                found[field] = value
    return found


def _bill_pdf_extract(pdf_bytes):
    from pypdf import PdfReader
    reader = PdfReader(io.BytesIO(pdf_bytes))
    text = "\n".join((page.extract_text() or "") for page in reader.pages)
    if not text.strip():
        raise ValueError("No selectable text found. This appears to be a scanned PDF; OCR is not enabled.")
    # The plain reading can miss values on some PDFs (for example dates); the layout reading keeps rows and columns together.
    try:
        layout_text = "\n".join((page.extract_text(extraction_mode="layout") or "") for page in reader.pages)
    except Exception:
        layout_text = ""
    flat = " ".join((text + "\n" + layout_text).split())
    def pick(patterns):
        for pattern in patterns:
            m = re.search(pattern, flat, re.I)
            if m:
                return m.group(1).strip()
        return ""
    amt = r"([0-9][0-9,]*(?:\.[0-9]{1,2})?)"
    dt = r"([0-9]{4}-[0-9]{2}-[0-9]{2}|[0-9]{1,2}[/-][0-9]{1,2}[/-][0-9]{2,4})"
    ident = r"((?=[A-Z0-9/_-]*\d)[A-Z0-9/_-]{3,})"      # an identifier always has a digit in it
    table = _bill_table_values(text)
    for field, value in _bill_layout_values(layout_text).items():
        table[field] = value          # column-aligned values are the most reliable when the PDF has them
    out = {
        "account_number": table.get("account_number") or pick([rf"(?:utility\s+)?account\s*(?:number|no\.?|#|id)?\s*[:#-]?\s*{ident}"]),
        "meter_id_text": table.get("meter_id_text", ""),
        "meter_number": table.get("meter_number") or table.get("meter_id_text") or pick([rf"meter\s*(?:number|no\.?|#|id)?\s*[:#-]?\s*{ident}"]),
        "bill_number": table.get("bill_number") or pick([rf"(?:invoice|bill)\s*(?:number|no\.?|#|id)\s*[:#-]?\s*{ident}",
                                                        r"\b((?:INV|BILL)[-_/][A-Z0-9][A-Z0-9/_-]*)"]),
        "invoice_date": table.get("invoice_date") or pick([rf"(?:invoice|bill)\s*date\s*[:#-]?\s*{dt}"]),
        "due_date": table.get("due_date") or pick([rf"(?:payment\s+)?due\s*date\s*[:#-]?\s*{dt}"]),
        "bill_period_start": "", "bill_period_end": "",
        "total_usage_quantity": table.get("total_usage_quantity") or pick([rf"(?:total\s+)?(?:usage|consumption)\s*(?:quantity|used)?\s*[:#-]?\s*{amt}"]),
        "usage_unit": table.get("usage_unit") or pick([r"(?:usage|consumption)\s*(?:unit)?\s*[:#-]?\s*(kwh|mwh|therms?|ccf|gallons?|gal|m3)"]),
        "subtotal_amount": pick([rf"(?:sub\s*total|subtotal)\s*[:#-]?\s*\$?\s*{amt}"]),
        "tax_amount": pick([rf"(?:sales\s+)?tax(?:es)?\s*(?:\([^)]*\))?\s*[:#-]?\s*\$?\s*{amt}"]),
        "total_amount": pick([rf"(?:total\s+amount\s+due|total\s+amount|amount\s+due|current\s+charges|total\s+due)\s*[:#-]?\s*\$?\s*{amt}"]),
        "currency_code": "USD" if "$" in text or re.search(r"\bUSD\b", text, re.I) else "",
    }
    period = table.get("period") or pick([rf"(?:service|billing|bill)\s*period\s*(?:from)?\s*[:#-]?\s*({dt}\s*(?:to|through|-|–)\s*{dt})"])
    parts = re.split(r"\s+(?:to|through|-|–)\s+", period.strip(), maxsplit=1) if period else []
    if len(parts) == 2:
        out["bill_period_start"], out["bill_period_end"] = parts[0].strip(), parts[1].strip()
    if not out["usage_unit"]:
        m = re.search(r"[0-9][0-9,]*(?:\.[0-9]+)?\s*(kwh|mwh|therms?|ccf|gallons?|gal)\b", flat, re.I)
        out["usage_unit"] = m.group(1) if m else ""
    if not out["total_usage_quantity"]:
        m = re.search(r"([0-9][0-9,]*(?:\.[0-9]+)?)\s*(?:kwh|mwh|therms?|ccf|gallons?|gal)\b", flat, re.I)
        out["total_usage_quantity"] = m.group(1) if m else ""
    return out


def _bill_pdf_files(property_id):
    folder = _bill_volume_folder(property_id)
    client = _bill_volume_client()
    client.files.create_directory(directory_path=folder)
    return [x for x in client.files.list_directory_contents(directory_path=folder)
            if not getattr(x, "is_directory", False) and str(x.path).lower().endswith(".pdf")]


def _match_bill_account_meter(property_id, fields):
    client = data_client()
    q = client.qschema
    def lit(v):
        return "'" + str(v).replace("'", "''") + "'"
    match = {"account_id":"","account_number":"","vendor_id":"","vendor_name":"",
             "commodity_id":"","meter_id":"","meter_number":""}
    account_no=(fields.get("account_number") or "").strip()
    meter_cands=[x for x in dict.fromkeys((str(fields.get("meter_number") or "").strip(),
                                           str(fields.get("meter_id_text") or "").strip())) if x]
    meter_no=meter_cands[0] if meter_cands else ""
    if account_no:
        df=client.query(f"""SELECT a.utility_account_id,a.account_number,a.utility_vendor_id,
            v.vendor_name,a.commodity_id FROM {q}.dim_utility_account a
            LEFT JOIN {q}.dim_vendor v ON a.utility_vendor_id=v.vendor_id
            WHERE a.property_id={lit(property_id)}
            AND (lower(a.account_number)=lower({lit(account_no)}) OR lower(a.utility_account_id)=lower({lit(account_no)})) LIMIT 2""")
        if len(df)==1:
            x=df.iloc[0]
            match.update({"account_id":str(x.utility_account_id),"account_number":str(x.account_number),
                "vendor_id":str(x.utility_vendor_id),"vendor_name":str(x.vendor_name) if pd.notna(x.vendor_name) else "",
                "commodity_id":str(x.commodity_id)})
    if meter_cands:
        in_list=",".join(lit(x.lower()) for x in meter_cands)
        df=client.query(f"""SELECT meter_id,meter_number,utility_account_id,commodity_id
            FROM {q}.dim_meter WHERE property_id={lit(property_id)}
            AND (lower(meter_number) IN ({in_list}) OR lower(meter_id) IN ({in_list}))
            ORDER BY CASE WHEN lower(meter_id) IN ({in_list}) THEN 0 ELSE 1 END LIMIT 2""")
        if len(df)==1:
            x=df.iloc[0]
            match.update({"meter_id":str(x.meter_id),"meter_number":str(x.meter_number)})
            if not match["account_id"] and pd.notna(x.utility_account_id):
                match["account_id"]=str(x.utility_account_id)
    if match["account_id"] and not match["vendor_id"]:
        df=client.query(f"""SELECT a.account_number,a.utility_vendor_id,v.vendor_name,a.commodity_id
            FROM {q}.dim_utility_account a LEFT JOIN {q}.dim_vendor v
            ON a.utility_vendor_id=v.vendor_id WHERE a.utility_account_id={lit(match['account_id'])}
            AND a.property_id={lit(property_id)} LIMIT 1""")
        if len(df)==1:
            x=df.iloc[0]
            match.update({"account_number":str(x.account_number),"vendor_id":str(x.utility_vendor_id),
                "vendor_name":str(x.vendor_name) if pd.notna(x.vendor_name) else "",
                "commodity_id":str(x.commodity_id)})
    if match["account_id"] and not match["meter_id"]:
        df=client.query(f"""SELECT meter_id,meter_number FROM {q}.dim_meter
            WHERE property_id={lit(property_id)} AND utility_account_id={lit(match['account_id'])}
            ORDER BY meter_number LIMIT 2""")
        if len(df)==1:
            match.update({"meter_id":str(df.iloc[0].meter_id),"meter_number":str(df.iloc[0].meter_number)})
    return match


def _bill_duplicate_reason(property_id, pdf_bytes=None, fields=None, matches=None, exclude_path=None, pending=None):
    """Detect an already uploaded PDF or an already loaded invoice for this property/account."""
    fields = fields or {}
    matches = matches or {}
    invoice_no = (fields.get("bill_number") or "").strip()
    account_id = (matches.get("account_id") or "").strip()
    q = data_client().qschema
    def lit(value):
        return "'" + str(value).replace("'", "''") + "'"

    # Duplicate: a bill for the same property, utility account and billing period (invoice number only when the period is unknown).
    p_start, p_end = pd.to_datetime(fields.get("bill_period_start"), errors="coerce"), pd.to_datetime(fields.get("bill_period_end"), errors="coerce")
    has_period = pd.notna(p_start) and pd.notna(p_end)
    if account_id and (invoice_no or has_period):
        match_sql = (f"CAST(bill_period_start AS DATE)=DATE'{p_start.date()}' AND CAST(bill_period_end AS DATE)=DATE'{p_end.date()}'"
                     if has_period else f"lower(trim(bill_number))=lower(trim({lit(invoice_no)}))")
        existing = data_client().query(f"""
            SELECT bill_number, utility_account_id
            FROM {q}.fact_energy_bill
            WHERE property_id={lit(property_id)}
              AND utility_account_id={lit(account_id)}
              AND {match_sql}
            LIMIT 1
        """)
        if not existing.empty:
            return (f"Duplicate bill detected: a bill for {p_start.date()} to {p_end.date()} is already loaded for this utility account."
                    if has_period else f"Duplicate bill detected: invoice {invoice_no} is already loaded for this utility account.")

    # Detect duplicate bills waiting for user confirmation in this session.
    for item in (pending or {}).values():
        pf = item.get("fields", {})
        pm = item.get("matches", {})
        same_period = (not has_period) or (str(pf.get("bill_period_start") or "") == str(fields.get("bill_period_start") or "")
                                           and str(pf.get("bill_period_end") or "") == str(fields.get("bill_period_end") or ""))
        if invoice_no and account_id and (pf.get("bill_number") or "").strip().lower() == invoice_no.lower() and (pm.get("account_id") or "").strip() == account_id and same_period:
            return f"Duplicate bill detected: invoice {invoice_no} is already waiting for confirmation."

    # An identical PDF may remain in the Volume after its bill row was deleted.
    # Reuse that stored file during upload; the business-key check above still blocks
    # invoices that are already present in fact_energy_bill.
    return ""


def _find_existing_bill_pdf(property_id, pdf_bytes):
    """Return the existing Volume path for an identical PDF, if one exists."""
    incoming_hash = hashlib.sha256(pdf_bytes).hexdigest()
    try:
        for existing_file in _bill_pdf_files(property_id):
            response = _bill_volume_client().files.download(file_path=existing_file.path)
            stream = response.contents
            existing_bytes = stream.read() if hasattr(stream, "read") else bytes(stream)
            if hashlib.sha256(existing_bytes).hexdigest() == incoming_hash:
                return existing_file.path
    except Exception as exc:
        raise RuntimeError(f"Could not check existing bill PDFs in the Volume: {exc}") from exc
    return ""


@st.cache_data(ttl=900, show_spinner=False)
def get_bill_match_catalog():
    return data_client().property_bill_match_data()


def _bulk_iso_date(value):
    text = str(value or "").strip()
    if not text:
        return None
    try:
        return pd.to_datetime(text, errors="raise").strftime("%Y-%m-%d")
    except Exception:
        return None


def _bulk_number(value):
    text = str(value or "").replace(",", "").replace("$", "").strip()
    return text or None


def _bulk_read_pdfs(uploads, imported=frozenset(), progress=None):
    """Read each uploaded PDF and work out which property, account, meter and commodity it belongs to."""
    from services.bill_matching import match_bill
    from pypdf import PdfReader
    catalog = get_bill_match_catalog()
    properties = get_property_list()
    batch = st.session_state.setdefault("bulk_bill_batch", [])
    known = {item["hash"] for item in batch}
    problems = []
    for number, upload in enumerate(uploads, start=1):
        if progress:
            progress(number, upload.name)
        try:
            raw = upload.getvalue()
            if not raw.startswith(b"%PDF"):
                raise ValueError("Not a valid PDF file.")
            digest = hashlib.sha256(raw).hexdigest()
            if digest in known:
                continue
            text = " ".join((page.extract_text() or "") for page in PdfReader(io.BytesIO(raw)).pages)
            if not text.strip():
                raise ValueError("No selectable text found. This looks like a scanned PDF, so it cannot be matched automatically.")
            fields = _bill_pdf_extract(raw)
            match = match_bill(upload.name, text, fields, catalog, properties)
            batch.append({"id": uuid.uuid4().hex[:10], "name": upload.name, "raw": raw, "hash": digest,
                          "fields": fields, "match": match, "error": "",
                          "source": getattr(upload, "path", ""), "source_root": getattr(upload, "root", ""), "already": digest[:10] in imported})
            known.add(digest)
        except Exception as exc:
            problems.append(f"{upload.name}: {exc}")
    return problems


class _DuplicateSkipped(Exception):
    pass


def _find_existing_bill(property_id, account_id, bill_number, period_start=None, period_end=None):
    """The bill already loaded for the same property, account and billing period, if any.

    A bill counts as a duplicate only when it covers exactly the same period. When the period is not known,
    the invoice number is used instead."""
    table, key = data_client().crud_table("bills")
    def lit(v):
        return "'" + str(v).replace("'", "''") + "'"
    start, end = pd.to_datetime(period_start, errors="coerce"), pd.to_datetime(period_end, errors="coerce")
    if pd.notna(start) and pd.notna(end):
        match = (f"CAST(bill_period_start AS DATE)=DATE'{start.date()}' AND CAST(bill_period_end AS DATE)=DATE'{end.date()}'")
    else:
        match = f"lower(trim(bill_number))=lower(trim({lit(bill_number)}))"
    df = data_client().query(f"""
        SELECT * FROM {data_client().qschema}.{table}
        WHERE property_id={lit(property_id)} AND utility_account_id={lit(account_id)}
          AND {match} LIMIT 5""")
    if df.empty:
        return None
    row = df.iloc[0]
    return {"id": str(row[key]), "matches": len(df), "all_ids": ", ".join(str(v) for v in df[key]), "bill_number": str(row.get("bill_number", "")),
            "invoice_date": "" if pd.isna(row.get("invoice_date")) else str(row.get("invoice_date"))[:10],
            "total_amount": "" if pd.isna(row.get("total_amount")) else str(row.get("total_amount")),
            "period": f"{str(row.get('bill_period_start'))[:10]} to {str(row.get('bill_period_end'))[:10]}"}


def _move_to_bulk_uploaded(client, source_path, raw, digest, source_root=""):
    """After a bill is saved, move its PDF from the BulkUpload folder to the matching BulkUploaded folder.

    Only files that sit under a folder named BulkUpload are moved; the sub-folder layout is kept.
    Returns "" when nothing needed moving or the move worked, otherwise a short problem message."""
    parts = str(source_path or "").split("/")
    if any(part.lower() == "bulkuploaded" for part in parts[:-1]):
        return ""                      # already in the uploaded folder
    index = next((i for i, part in enumerate(parts[:-1]) if part.lower() == "bulkupload"), None)
    if index is not None:
        parts[index] = "BulkUploaded"
    else:
        # Any other source folder: a BulkUploaded folder inside it, keeping the sub-folder layout.
        root = str(source_root or "").rstrip("/")
        if not root or not str(source_path).startswith(root + "/"):
            return ""
        parts = (root + "/BulkUploaded/" + str(source_path)[len(root) + 1:]).split("/")
    target = "/".join(parts)
    try:
        client.files.create_directory(directory_path=target.rsplit("/", 1)[0])
        try:
            client.files.get_metadata(file_path=target)
            parts[-1] = f"{digest[:8]}_{parts[-1]}"  # a different file already has this name there
            target = "/".join(parts)
        except Exception:
            pass
        client.files.upload(file_path=target, contents=io.BytesIO(raw), overwrite=False, use_parallel=False)
        client.files.delete(file_path=source_path)
        return ""
    except Exception as exc:
        return f"Saved, but the PDF could not be moved to BulkUploaded: {exc}"


def _gap_flags_from_bills(df, key_col, label_col=None):
    """Bills of one utility account sorted by period. Notes for every bill that borders a missing period or overlaps another bill.
    Returns {bill_key: text}."""
    flags = {}
    def add(rid, text):
        flags[rid] = (flags[rid] + "; " if rid in flags else "") + text
    cols = [key_col, "bill_period_start", "bill_period_end"] + ([label_col] if label_col and label_col in df.columns else [])
    g = df[cols].copy()
    g["_s"], g["_e"] = pd.to_datetime(g["bill_period_start"], errors="coerce"), pd.to_datetime(g["bill_period_end"], errors="coerce")
    g = g.dropna(subset=["_s", "_e"]).sort_values(["_s", "_e"]).reset_index(drop=True)
    name = lambda r: str(r[label_col]) if label_col in g.columns else str(r[key_col])
    prev = None
    for i, cur in g.iterrows():
        if prev is not None and (cur["_s"] - prev["_e"]).days > 2:
            a, b = (prev["_e"] + pd.Timedelta(days=1)).date(), (cur["_s"] - pd.Timedelta(days=1)).date()
            text = f"Missing bill: no bill covers {a} to {b} on this utility account"
            add(str(prev[key_col]), text)
            add(str(cur[key_col]), text)
        if prev is None or cur["_e"] > prev["_e"]:
            prev = cur
        for j in range(i):
            other = g.iloc[j]
            if cur["_s"] <= other["_e"] and not (cur["_s"] == other["_s"] and cur["_e"] == other["_e"]):
                a, b = cur["_s"].date(), min(cur["_e"], other["_e"]).date()
                add(str(cur[key_col]), f"Overlapping bill: {a} to {b} is also covered by bill {name(other)}")
                add(str(other[key_col]), f"Overlapping bill: {a} to {b} is also covered by bill {name(cur)}")
    return flags


def _bulk_save_bills(items, catalog, overwrite_ids=frozenset()):
    """File each selected PDF under its property, then load the bill and its meter line. Returns a result row per file."""
    results, seen = [], set()
    bill_columns = {c["name"] for c in get_crud_columns("bills")}
    source_column = next((n for n in ("source_document_uri", "source_file_path", "source_document_path", "source_document",
                                      "document_path", "pdf_file_path") if n in bill_columns), None)
    line_columns = {c["name"] for c in get_crud_columns("bill_lines")}
    client = None
    # Load in billing order for each property and utility account, oldest period first.
    items = sorted(items, key=lambda i: (str(i["selection"].get("property_id") or ""), str(i["selection"].get("account_id") or ""),
                                          str(i["selection"].get("meter_id") or ""), _bulk_iso_date(i["fields"].get("bill_period_start")) or "9999"))
    for item in items:
        sel = item["selection"]
        label = item["name"]
        try:
            if not (sel["property_id"] and sel["account_id"] and sel["bill_number"]):
                raise ValueError("Property, utility account and bill number are required.")
            account = catalog[catalog["utility_account_id"].astype(str) == sel["account_id"]]
            if account.empty or not str(account.iloc[0]["vendor_id"] or "").strip() or str(account.iloc[0]["vendor_id"]) == "nan":
                raise ValueError("The selected utility account has no linked vendor.")
            vendor_id = str(account.iloc[0]["vendor_id"])
            commodity_id = str(account.iloc[0]["commodity_id"]) if pd.notna(account.iloc[0]["commodity_id"]) else None
            key = (sel["property_id"], sel["account_id"], sel["bill_number"].lower(),
                   _bulk_iso_date(item["fields"].get("bill_period_start")), _bulk_iso_date(item["fields"].get("bill_period_end")))
            if key in seen:
                raise ValueError("Another file in this upload is the same invoice and billing period for this account.")
            seen.add(key)
            existing = _find_existing_bill(sel["property_id"], sel["account_id"], sel["bill_number"],
                                           item["fields"].get("bill_period_start"), item["fields"].get("bill_period_end"))
            if existing and item["id"] not in overwrite_ids:
                raise _DuplicateSkipped("Invoice already loaded, left unchanged.")
            client = client or _bill_volume_client()
            folder = _bill_volume_folder(sel["property_id"])
            client.files.create_directory(directory_path=folder)
            safe_name = re.sub(r"[^A-Za-z0-9._-]+", "_", os.path.basename(item["name"]))[:150]
            target = f"{folder}/{item['hash'][:10]}_{safe_name}"
            client.files.upload(file_path=target, contents=io.BytesIO(item["raw"]), overwrite=True, use_parallel=False)
            f = item["fields"]
            values = {
                "property_id": sel["property_id"], "bill_number": sel["bill_number"],
                "utility_account_id": sel["account_id"], "vendor_id": vendor_id,
                "invoice_date": _bulk_iso_date(f.get("invoice_date")), "due_date": _bulk_iso_date(f.get("due_date")),
                "bill_period_start": _bulk_iso_date(f.get("bill_period_start")),
                "bill_period_end": _bulk_iso_date(f.get("bill_period_end")),
                "total_usage_quantity": _bulk_number(f.get("total_usage_quantity")),
                "usage_unit": (f.get("usage_unit") or None), "subtotal_amount": _bulk_number(f.get("subtotal_amount")),
                "tax_amount": _bulk_number(f.get("tax_amount")), "total_amount": _bulk_number(f.get("total_amount")),
                "currency_code": f.get("currency_code") or "USD", "bill_status": "Received", "payment_status": "Unpaid",
            }
            if source_column:
                values[source_column] = target
            if existing:
                bill_id = existing["id"]
                save_crud_record("bills", values, record_id=bill_id)
            else:
                bill_id = save_crud_record("bills", values)
            if sel["meter_id"] and values["total_usage_quantity"]:
                line = {"energy_bill_id": bill_id, "property_id": sel["property_id"], "meter_id": sel["meter_id"],
                        "commodity_id": commodity_id, "usage_quantity": values["total_usage_quantity"],
                        "usage_unit": values["usage_unit"], "line_amount": values["total_amount"],
                        "total_amount": values["total_amount"], "description": f"Imported from {item['name']}"}
                line = {k: v for k, v in line.items() if k in line_columns}
                if "energy_bill_id" in line and "meter_id" in line:
                    _save_bill_line(bill_id, line, sel["meter_id"], bool(existing))
            # Only bills that were actually saved get their PDF moved out of BulkUpload.
            move_problem = _move_to_bulk_uploaded(client, item.get("source"), item["raw"], item["hash"], item.get("source_root", ""))
            results.append({"id": item["id"], "File": label, "Result": "Overwritten" if existing else "Saved",
                            "Bill Period": f"{values['bill_period_start'] or '—'} to {values['bill_period_end'] or '—'}", "Flag": "",
                            "_pid": sel["property_id"], "_acct": sel["account_id"], "_bill": str(bill_id),
                            "Detail": move_problem or ("Moved to BulkUploaded" if item.get("source") else "")})
        except _DuplicateSkipped as exc:
            results.append({"id": item["id"], "File": label, "Result": "Skipped", "Detail": str(exc)})
        except Exception as exc:
            results.append({"id": item["id"], "File": label, "Result": "Not saved", "Detail": str(exc)})
    # Check the saved bills of each property and account for missing periods, and flag the bills that border one.
    try:
        table, key = data_client().crud_table("bills")
        lit = lambda v: "'" + str(v).replace("'", "''") + "'"
        for pid, acct in {(r["_pid"], r["_acct"]) for r in results if r.get("_bill")}:
            df = data_client().query(f"""SELECT {key} AS bill_key, bill_number, bill_period_start, bill_period_end FROM {data_client().qschema}.{table}
                                         WHERE property_id={lit(pid)} AND utility_account_id={lit(acct)}""")
            if df is None or df.empty:
                continue
            flags = _gap_flags_from_bills(df, "bill_key", "bill_number")
            for r in results:
                if r.get("_pid") == pid and r.get("_acct") == acct and r.get("_bill") in flags:
                    r["Flag"] = "⚑ " + flags[r["_bill"]]
    except Exception:
        pass
    return results


class _VolumePdf:
    """A PDF that sits in a Unity Catalog Volume folder; it is only downloaded when read."""
    def __init__(self, name, path, root=""):
        self.name, self.path, self.root = name, path, root

    def getvalue(self):
        stream = _bill_volume_client().files.download(file_path=self.path).contents
        return stream.read() if hasattr(stream, "read") else bytes(stream)


def _volume_entries(path):
    folders, pdfs = [], []
    for entry in _bill_volume_client().files.list_directory_contents(directory_path=path):
        name = str(getattr(entry, "name", "") or os.path.basename(str(entry.path)))
        is_dir = getattr(entry, "is_directory", None)
        if is_dir or (is_dir is None and "." not in name):
            folders.append((name.rstrip("/"), str(entry.path).rstrip("/")))
        elif name.lower().endswith(".pdf"):
            pdfs.append((name, str(entry.path)))
    return sorted(folders), sorted(pdfs)


def _volume_pdfs(path, include_subfolders, limit=300):
    found, pending = [], [path]
    while pending and len(found) < limit:
        folders, pdfs = _volume_entries(pending.pop())
        found += [_VolumePdf(n, p, path) for n, p in pdfs]
        if include_subfolders:
            pending += [p for n, p in reversed(folders) if n.lower() != "bulkuploaded"]
    return found[:limit]


def _imported_bill_hashes():
    """Bills already loaded from a PDF: the stored file name starts with the first 10 characters of its hash."""
    table, _ = data_client().crud_table("bills")
    names = {c["name"] for c in get_crud_columns("bills")}
    column = next((n for n in ("source_document_uri", "source_file_path", "source_document_path", "source_document",
                               "document_path", "pdf_file_path") if n in names), None)
    if not column:
        return set()
    df = data_client().query(f"SELECT {column} AS p FROM {data_client().qschema}.{table} WHERE {column} IS NOT NULL")
    found = set()
    for value in df["p"]:
        m = re.search(r"/([0-9a-f]{10})_[^/]*$", str(value))
        if m:
            found.add(m.group(1))
    return found


def _run_bulk_save(chosen, catalog, overwrite_ids):
    with st.spinner("Saving PDFs and loading bills..."):
        results = _bulk_save_bills(chosen, catalog, overwrite_ids)
    done = {r["id"] for r in results if r["Result"] in ("Saved", "Overwritten")}
    st.session_state["bulk_bill_batch"] = [i for i in st.session_state.get("bulk_bill_batch", []) if i["id"] not in done]
    st.session_state["bulk_bill_results"] = results
    clear_property_crud_cache()
    get_property_bills.clear()
    st.rerun()


@st.dialog("Duplicate bills found", width="large")
def _duplicate_bills_dialog(chosen, duplicates, catalog, prop_names):
    st.write(f"{len(duplicates)} of the {len(chosen)} selected bills already exist for the same property, "
             "utility account and billing period. Choose which ones to overwrite with the new PDF and values.")
    picks = {}
    for item in chosen:
        found = duplicates.get(item["id"])
        if not found:
            continue
        sel = item["selection"]
        detail = f"{prop_names.get(sel['property_id'], sel['property_id'])} · invoice {sel['bill_number']}"
        old = " · ".join(x for x in (f"bill {found.get('bill_number','')}", f"period {found.get('period','')}", f"record id {found.get('all_ids','')}",
                                     f"dated {found['invoice_date']}" if found["invoice_date"] else "",
                                     f"amount {found['total_amount']}" if found["total_amount"] else "") if x)
        picks[item["id"]] = st.checkbox(f"Overwrite {item['name']}", value=False, key=f"bb_dup_{item['id']}")
        st.caption(f"{detail}" + (f" (existing bill: {old})" if old else ""))
    c1, c2, c3 = st.columns(3)
    if c1.button("Overwrite all duplicates", type="primary", key="bb_dup_all", use_container_width=True):
        _run_bulk_save(chosen, catalog, frozenset(duplicates))
    if c2.button("Overwrite selected only", key="bb_dup_sel", use_container_width=True):
        _run_bulk_save(chosen, catalog, frozenset(i for i, v in picks.items() if v))
    if c3.button("Skip all duplicates", key="bb_dup_skip", use_container_width=True):
        _run_bulk_save(chosen, catalog, frozenset())


def _keep_dialogs_clear_of_sidebar():
    """Popups centre over the page area only, so they never cover the left menu (which can be resized)."""
    st.markdown('<style>div[data-testid="stDialog"]{padding-left:var(--e360-sidebar-width,0px)!important;box-sizing:border-box!important}</style>',
                unsafe_allow_html=True)
    st.components.v1.html("""<script>
    (function(){
      var doc = window.parent.document;
      function update(){
        var sb = doc.querySelector('[data-testid="stSidebar"]');
        var w = 0;
        if (sb && sb.getAttribute('aria-expanded') !== 'false') { w = sb.getBoundingClientRect().width; }
        doc.documentElement.style.setProperty('--e360-sidebar-width', Math.round(w) + 'px');
      }
      update();
      var sb = doc.querySelector('[data-testid="stSidebar"]');
      if (sb && window.ResizeObserver) { new ResizeObserver(update).observe(sb); }
      new MutationObserver(update).observe(doc.body, {attributes:true, childList:true, subtree:true, attributeFilter:['aria-expanded','style']});
      window.parent.addEventListener('resize', update);
    })();
    </script>""", height=0)


@st.dialog("Bill PDF", width="large")
def _bill_import_pdf_dialog(name, raw):
    st.markdown(f"**{name}**")
    try:
        pages = _bill_pdf_render_pages(raw)
    except Exception as exc:
        pages = []
        st.error(f"Could not display this PDF: {exc}")
    for number, png in enumerate(pages, start=1):
        st.image(png, caption=f"Page {number} of {len(pages)}", use_container_width=True)
    st.download_button("Download PDF", raw, file_name=name, mime="application/pdf", key=f"bb_dl_{abs(hash(name))}")


def _render_bill_import_page():
    root = (os.getenv("ENERGY360_BILLS_VOLUME_PATH") or "/Volumes/energy/energy/energy360data").rstrip("/")
    dir_key = "bill_import_folder"
    st.session_state.setdefault(dir_key, root)
    _keep_dialogs_clear_of_sidebar()

    def _go(path):
        st.session_state[dir_key] = path

    with st.container():
        try:
            catalog = get_bill_match_catalog()
            properties = get_property_list()
        except Exception as exc:
            st.error(f"Could not load properties and accounts: {exc}")
            return

        st.markdown("### Choose Folder")
        current = st.text_input("Databricks folder (Volume path)", key=dir_key).strip().rstrip("/") or root
        folders, here = [], []
        try:
            folders, here = _volume_entries(current)
        except Exception as exc:
            st.error(f"Cannot open this folder: {exc}. The app needs permission to read this Volume.")
        parent = current.rsplit("/", 1)[0] if current.count("/") > 4 else current
        top = st.columns([1, 1, 4])
        top[0].button("⬆ Up", key="bill_import_up", disabled=parent == current, on_click=_go, args=(parent,), use_container_width=True)
        recursive = top[1].checkbox("Include subfolders", value=True, key="bill_import_recursive")
        st.caption(f"{len(folders)} subfolder(s) and {len(here)} PDF file(s) in this folder.")
        if folders:
            for chunk_start in range(0, min(len(folders), 48), 6):
                for slot, (fname, fpath) in zip(st.columns(6), folders[chunk_start:chunk_start + 6]):
                    slot.button(f"📁 {fname}", key=f"bill_import_open_{fpath}", on_click=_go, args=(fpath,), use_container_width=True)
        if st.button("Scan Folder and Match Bills", type="primary", key="bill_import_scan"):
            try:
                files = _volume_pdfs(current, recursive)
                if not files:
                    st.warning("No PDF files were found in this folder.")
                else:
                    bar = st.progress(0.0, text="Reading PDFs…")
                    total = len(files)
                    def _tick(number, name):
                        bar.progress(min(number / total, 1.0), text=f"Reading {number} of {total}: {name}")
                    st.session_state["bulk_bill_batch"] = []
                    st.session_state["bulk_bill_results"] = []
                    for message in _bulk_read_pdfs(files, _imported_bill_hashes(), _tick):
                        st.error(message)
                    bar.empty()
            except Exception as exc:
                st.error(f"Could not scan the folder: {exc}")

        batch = st.session_state.get("bulk_bill_batch", [])
        if st.session_state.get("bulk_bill_results"):
            res_df = pd.DataFrame(st.session_state["bulk_bill_results"])
            res_df = res_df.drop(columns=[c for c in res_df.columns if c == "id" or c.startswith("_")])
            n_flag = int(res_df["Flag"].astype(str).str.len().gt(0).sum()) if "Flag" in res_df.columns else 0
            if n_flag:
                st.warning(f"{n_flag} loaded bill(s) have a missing or overlapping billing period and are marked with ⚑. "
                           "The bills were still loaded. The flag disappears by itself once the missing bill is loaded.")
            st.dataframe(res_df, hide_index=True, use_container_width=True)
        if not batch:
            return

        prop_names = {str(r.property_id): str(r.property_name) for r in properties.itertuples()}
        prop_ids = [""] + list(prop_names)
        st.markdown("### Review and Save")
        head = st.columns([0.45, 2.0, 2.0, 2.0, 2.0, 1.5, 1.3, 0.8])
        for col, title in zip(head, ["", "File", "Property", "Utility Account", "Meter", "Bill Number", "Commodity", "PDF"]):
            col.markdown(f"**{title}**")

        chosen = []
        for item in batch:
            m, f, iid = item["match"], item["fields"], item["id"]
            reasons = list(m["issues"])
            if not f.get("bill_number"):
                reasons.append("Bill number not found, type it in")
            if item.get("already"):
                reasons.append("Already imported earlier")
            ready = bool(m["property_id"] and m["account_id"] and not reasons)
            cols = st.columns([0.45, 2.0, 2.0, 2.0, 2.0, 1.5, 1.3, 0.8])
            include = cols[0].checkbox("Include", value=ready, key=f"bb_inc_{iid}", label_visibility="collapsed")
            cols[1].markdown(item["name"])
            cols[1].caption(("Matched: " + m["how"]) if ready else "Check: " + "; ".join(reasons))
            pid = cols[2].selectbox("Property", prop_ids, key=f"bb_prop_{iid}", label_visibility="collapsed",
                                    index=prop_ids.index(m["property_id"]) if m["property_id"] in prop_ids else 0,
                                    format_func=lambda x: prop_names.get(x, "Select property"))
            at_prop = catalog[catalog["property_id"].astype(str) == pid] if pid else catalog.iloc[0:0]
            accts = at_prop[at_prop["utility_account_id"].notna()].drop_duplicates("utility_account_id")
            acct_labels = {str(r.utility_account_id): f"{r.account_number} · {r.commodity_name}" for r in accts.itertuples()}
            acct_ids = [""] + list(acct_labels)
            default_acct = m["account_id"] if pid == m["property_id"] else ""
            aid = cols[3].selectbox("Account", acct_ids, key=f"bb_acct_{iid}_{pid}", label_visibility="collapsed",
                                    index=acct_ids.index(default_acct) if default_acct in acct_ids else 0,
                                    format_func=lambda x: acct_labels.get(x, "Select account"))
            meters = at_prop[at_prop["meter_id"].notna()]
            if aid:
                meters = meters[meters["utility_account_id"].astype(str) == aid]
            meters = meters.drop_duplicates("meter_id")
            meter_labels = {str(r.meter_id): str(r.meter_number) for r in meters.itertuples()}
            meter_ids = [""] + list(meter_labels)
            default_meter = m["meter_id"] if (pid == m["property_id"] and m["meter_id"] in meter_labels) else ""
            mid = cols[4].selectbox("Meter", meter_ids, key=f"bb_meter_{iid}_{pid}_{aid}", label_visibility="collapsed",
                                    index=meter_ids.index(default_meter) if default_meter in meter_ids else 0,
                                    format_func=lambda x: meter_labels.get(x, "No meter"))
            bill_no = cols[5].text_input("Bill number", value=str(f.get("bill_number") or ""), key=f"bb_bill_{iid}",
                                         label_visibility="collapsed").strip()
            commodity = ""
            if aid and aid in acct_labels:
                commodity = acct_labels[aid].split(" · ", 1)[-1]
            cols[6].markdown(commodity or "—")
            if cols[7].button("View", icon=":material/picture_as_pdf:", key=f"bb_view_{iid}", help="View this PDF"):
                _bill_import_pdf_dialog(item["name"], item["raw"])
            if include:
                chosen.append({**item, "selection": {"property_id": pid, "account_id": aid, "meter_id": mid, "bill_number": bill_no}})

        left, right = st.columns([1.6, 1])
        if left.button(f"Save {len(chosen)} Selected Bills", type="primary", key="bulk_bill_save", disabled=not chosen):
            duplicates = {}
            try:
                for item in chosen:
                    sel = item["selection"]
                    if sel["property_id"] and sel["account_id"] and sel["bill_number"]:
                        found = _find_existing_bill(sel["property_id"], sel["account_id"], sel["bill_number"],
                                                    item["fields"].get("bill_period_start"), item["fields"].get("bill_period_end"))
                        if found:
                            duplicates[item["id"]] = found
            except Exception as exc:
                st.error(f"Could not check for duplicate bills, nothing was saved: {exc}")
                chosen = []
            if duplicates:
                _duplicate_bills_dialog(chosen, duplicates, catalog, prop_names)
            elif chosen:
                _run_bulk_save(chosen, catalog, frozenset())
        if right.button("Clear List", key="bulk_bill_clear"):
            st.session_state["bulk_bill_batch"] = []
            st.session_state["bulk_bill_results"] = []
            st.rerun()


def _save_bill_line(bill_id, line, meter_id, replace_existing):
    """Add the meter line for a bill, or update the one already on that bill and meter."""
    line_id = None
    if replace_existing:
        line_table, line_key = data_client().crud_table("bill_lines")
        q = lambda v: "'" + str(v).replace("'", "''") + "'"
        found = data_client().query(f"SELECT {line_key} AS k FROM {data_client().qschema}.{line_table} "
                                    f"WHERE energy_bill_id={q(bill_id)} AND meter_id={q(meter_id)} LIMIT 1")
        if not found.empty:
            line_id = str(found.iloc[0]["k"])
    if line_id:
        save_crud_record("bill_lines", line, record_id=line_id)
    else:
        save_crud_record("bill_lines", line)


def _bill_gaps(property_id, account_id, bill_id, start, end):
    """Periods with no bill between the new bill and its neighbours on the same utility account."""
    start, end = pd.to_datetime(start, errors="coerce"), pd.to_datetime(end, errors="coerce")
    if not account_id or pd.isna(start) or pd.isna(end):
        return []
    table, key = data_client().crud_table("bills")
    lit = lambda v: "'" + str(v).replace("'", "''") + "'"
    df = data_client().query(f"""
        SELECT {key} AS bill_key, bill_number, bill_period_start, bill_period_end
        FROM {data_client().qschema}.{table}
        WHERE property_id={lit(property_id)} AND utility_account_id={lit(account_id)}
          AND bill_period_start IS NOT NULL AND bill_period_end IS NOT NULL""")
    if df.empty:
        return []
    df = df[df["bill_key"].astype(str) != str(bill_id)].copy()
    df["s"], df["e"] = pd.to_datetime(df["bill_period_start"]), pd.to_datetime(df["bill_period_end"])
    gaps = []
    before = df[df["e"] < start].sort_values("e")
    if len(before):
        prev = before.iloc[-1]
        if (start - prev["e"]).days > 2:
            gaps.append({"from": (prev["e"] + pd.Timedelta(days=1)).date(), "to": (start - pd.Timedelta(days=1)).date(),
                         "after": f"{prev['bill_number']} ({prev['s'].date()} to {prev['e'].date()})"})
    after = df[df["s"] > end].sort_values("s")
    if len(after):
        nxt = after.iloc[0]
        if (nxt["s"] - end).days > 2:
            gaps.append({"from": (end + pd.Timedelta(days=1)).date(), "to": (nxt["s"] - pd.Timedelta(days=1)).date(),
                         "after": f"{nxt['bill_number']} ({nxt['s'].date()} to {nxt['e'].date()})", "next": True})
    over = df[(df["s"] <= end) & (df["e"] >= start) & ~((df["s"] == start) & (df["e"] == end))]
    for _, o in over.iterrows():
        gaps.append({"overlap": True, "from": max(start, o["s"]).date(), "to": min(end, o["e"]).date(),
                     "after": f"{o['bill_number']} ({o['s'].date()} to {o['e'].date()})"})
    return gaps


@st.dialog("Missing bill between these dates", width="large")
def _missing_bill_dialog(info):
    st.write(f"Bill **{info['bill_number']}** ({info['start']} to {info['end']}) was saved. Please check the period notes below:")
    for g in info["gaps"]:
        if g.get("overlap"):
            st.markdown(f"- **Overlap {g['from']} to {g['to']}**: also covered by bill {g['after']}")
        else:
            side = "next bill" if g.get("next") else "previous bill"
            st.markdown(f"- **Missing {g['from']} to {g['to']}** (between this bill and the {side} {g['after']})")
    if st.button("OK", type="primary", key="bill_gap_ok"):
        st.rerun()


def _save_single_bill(overwrite_id, payload):
    """Load (or overwrite) one reviewed bill from the Bills tab and show the outcome."""
    values = dict(payload["bill_values"])
    if overwrite_id:
        bill_id = overwrite_id
        save_crud_record("bills", values, record_id=bill_id)
    else:
        bill_id = save_crud_record("bills", values)
    if payload["meter_id"] and payload["usage"]:
        line_columns = {x["name"] for x in get_crud_columns("bill_lines")}
        line = {"energy_bill_id": bill_id, "property_id": payload["property_id"], "meter_id": payload["meter_id"],
                "commodity_id": payload["commodity_id"] or None, "usage_quantity": payload["usage"],
                "usage_unit": payload["unit"] or None, "line_amount": payload["total"] or None,
                "total_amount": payload["total"] or None, "description": f"Imported from {os.path.basename(payload['path'])}"}
        line = {k: v for k, v in line.items() if k in line_columns}
        if "energy_bill_id" in line and "meter_id" in line:
            _save_bill_line(bill_id, line, payload["meter_id"], bool(overwrite_id))
    st.session_state.get(payload["pending_key"], {}).pop(payload["path"], None)
    clear_property_crud_cache()
    get_property_bills.clear()
    try:
        gaps = _bill_gaps(payload["property_id"], values.get("utility_account_id"), bill_id,
                          values.get("bill_period_start"), values.get("bill_period_end"))
        if gaps:
            st.session_state["bill_gap_info"] = {"bill_number": values.get("bill_number"), "gaps": gaps,
                                                 "start": values.get("bill_period_start"), "end": values.get("bill_period_end")}
    except Exception as exc:  # the gap check is only a heads-up; never block a saved bill
        st.session_state["bill_gap_error"] = f"The bill was saved, but the missing-bill check could not run: {exc}"
    st.session_state["bill_save_notice"] = ("Bill overwritten with the new PDF and values." if overwrite_id
                                            else "Bill, vendor, utility account and meter details loaded successfully.")


@st.dialog("Bill already exists", width="large")
def _overwrite_bill_dialog(existing, payload):
    detail = " · ".join(x for x in (f"invoice {existing['bill_number']}", f"period {existing.get('period','')}", f"record id {existing.get('all_ids','')}",
                                    f"dated {existing['invoice_date']}" if existing["invoice_date"] else "",
                                    f"amount {existing['total_amount']}" if existing["total_amount"] else "") if x)
    st.write(f"A bill for the same billing period already exists for this utility account ({detail}). "
             "Overwrite it with the new PDF and values?")
    c1, c2 = st.columns(2)
    if c1.button("Overwrite existing bill", type="primary", key="single_dup_overwrite", use_container_width=True):
        try:
            _save_single_bill(existing["id"], payload)
        except Exception as exc:
            st.session_state["bill_save_notice"] = f"Bill was not saved: {exc}"
        st.rerun()
    if c2.button("Cancel", key="single_dup_cancel", use_container_width=True):
        st.rerun()


@st.dialog("Bills already exist", width="large")
def _upload_duplicates_dialog(property_id, dups, pending_key):
    st.write(f"{len(dups)} uploaded bill(s) already exist for the same utility account and billing period. "
             "Choose which ones to overwrite with the new PDF.")
    picks = {}
    for i, d in enumerate(dups):
        e = d["existing"]
        picks[i] = st.checkbox(f"Overwrite {d['name']}", value=False, key=f"single_up_dup_{i}")
        st.caption(f"Invoice {e['bill_number']}" + (f" · dated {e['invoice_date']}" if e["invoice_date"] else "")
                   + (f" · amount {e['total_amount']}" if e["total_amount"] else ""))
    def _apply(indexes):
        client = _bill_volume_client()
        folder = _bill_volume_folder(property_id)
        client.files.create_directory(directory_path=folder)
        pending = st.session_state.setdefault(pending_key, {})
        for i in indexes:
            d = dups[i]
            target = f"{folder}/{d['hash'][:10]}_{d['safe_name']}"
            client.files.upload(file_path=target, contents=io.BytesIO(d["raw"]), overwrite=True, use_parallel=False)
            matches = dict(d["matches"], overwrite_bill_id=d["existing"]["id"])
            pending[target] = {"name": os.path.basename(target), "fields": d["fields"], "matches": matches}
        st.rerun()
    c1, c2, c3 = st.columns(3)
    if c1.button("Overwrite all", type="primary", key="single_up_all", use_container_width=True):
        _apply(range(len(dups)))
    if c2.button("Overwrite selected only", key="single_up_sel", use_container_width=True):
        _apply([i for i, v in picks.items() if v])
    if c3.button("Skip all", key="single_up_skip", use_container_width=True):
        st.rerun()


@st.fragment
def _render_bill_pdf_manager(property_id):
    _keep_dialogs_clear_of_sidebar()
    st.markdown("#### Bill PDF Documents")
    with st.expander("＋ Upload bill PDFs", expanded=True):
        uploads = st.file_uploader("Choose PDF bills", type=["pdf"], accept_multiple_files=True,
                                   key=f"bill_pdf_upload_{property_id}")
        if st.button("Upload and Extract", key=f"bill_pdf_process_{property_id}", type="primary", disabled=not uploads):
            pending_key = f"bill_pdf_pending_{property_id}"
            pending = st.session_state.setdefault(pending_key, {})
            client = _bill_volume_client()
            folder = _bill_volume_folder(property_id)
            client.files.create_directory(directory_path=folder)
            duplicate_uploads = []
            for upload in uploads:
                try:
                    raw = upload.getvalue()
                    if not raw.startswith(b"%PDF"):
                        raise ValueError("Not a valid PDF file.")
                    safe_name = re.sub(r"[^A-Za-z0-9._-]+", "_", os.path.basename(upload.name))[:150]
                    fields = _bill_pdf_extract(raw)
                    matches = _match_bill_account_meter(property_id, fields)
                    duplicate_message = _bill_duplicate_reason(
                        property_id, fields=fields, matches=matches, pending=pending
                    )
                    if duplicate_message:
                        existing = None
                        if matches.get("account_id") and fields.get("bill_number"):
                            existing = _find_existing_bill(property_id, matches["account_id"], fields["bill_number"],
                                                           fields.get("bill_period_start"), fields.get("bill_period_end"))
                        if existing:
                            duplicate_uploads.append({"name": upload.name, "raw": raw, "safe_name": safe_name,
                                                      "hash": hashlib.sha256(raw).hexdigest(), "fields": fields,
                                                      "matches": matches, "existing": existing})
                        else:
                            st.error(f"{upload.name}: {duplicate_message}")
                        continue
                    # If the same PDF remains in the Volume but its bill record was deleted,
                    # reuse the existing path instead of treating it as a duplicate upload.
                    target = _find_existing_bill_pdf(property_id, raw)
                    uploaded_now = not target
                    if target:
                        st.info(f"Reusing existing PDF in the Volume: {os.path.basename(target)}")
                    else:
                        target = f"{folder}/{uuid.uuid4().hex[:10]}_{safe_name}"
                        client.files.upload(file_path=target, contents=io.BytesIO(raw), overwrite=False, use_parallel=False)
                    pending[target] = {"name": os.path.basename(target), "fields": fields, "matches": matches, "uploaded_now": uploaded_now}
                    st.success(f"Ready for bill review: {upload.name}")
                except Exception as exc:
                    st.error(f"{upload.name}: {exc}")
            st.session_state[pending_key] = pending
            if duplicate_uploads:
                _upload_duplicates_dialog(property_id, duplicate_uploads, pending_key)

    notice = st.session_state.pop("bill_save_notice", None)
    if notice:
        (st.error if notice.startswith("Bill was not saved") else st.success)(notice)
    gap_error = st.session_state.pop("bill_gap_error", None)
    if gap_error:
        st.warning(gap_error)
    gap_info = st.session_state.pop("bill_gap_info", None)
    if gap_info:
        for g in gap_info["gaps"]:
            st.warning(f"Missing bill: no bill covers {g['from']} to {g['to']} on this utility account.")
        _missing_bill_dialog(gap_info)

    pending_key = f"bill_pdf_pending_{property_id}"
    for path, doc in list(st.session_state.get(pending_key, {}).items()):
        with st.expander(f"Review extracted details: {doc['name']}", expanded=True):
            f = doc["fields"]
            matches = doc.get("matches", {})
            accounts = get_crud_choices("bills", "utility_account_id", property_id)
            meters = get_crud_choices("bill_lines", "meter_id", property_id)
            account_ids = [x[0] for x in accounts]
            meter_ids = [x[0] for x in meters]
            matched_account_id = matches.get("account_id", "")
            matched_meter_id = matches.get("meter_id", "")
            account_index = account_ids.index(matched_account_id)+1 if matched_account_id in account_ids else 0
            meter_index = meter_ids.index(matched_meter_id)+1 if matched_meter_id in meter_ids else 0

            # Derive the vendor directly from the selected utility account master.
            account_vendor_map = {}
            try:
                account_df = data_client().query(f"""
                    SELECT a.utility_account_id,a.utility_vendor_id,v.vendor_name
                    FROM {data_client().qschema}.dim_utility_account a
                    LEFT JOIN {data_client().qschema}.dim_vendor v ON a.utility_vendor_id=v.vendor_id
                    WHERE a.property_id='{str(property_id).replace("'","''")}'
                """)
                for _, row in account_df.iterrows():
                    account_vendor_map[str(row["utility_account_id"])] = (
                        str(row["utility_vendor_id"]) if pd.notna(row["utility_vendor_id"]) else "",
                        str(row["vendor_name"]) if pd.notna(row["vendor_name"]) else "Vendor not linked"
                    )
            except Exception as exc:
                st.warning(f"Unable to resolve account/vendor mapping: {exc}")

            if matched_account_id:
                st.success(f"Automatically matched utility account: {matches.get('account_number','')} · Vendor: {matches.get('vendor_name') or 'Not linked'}")
            elif f.get("account_number"):
                st.warning(f"No exact account match for {f['account_number']}. Select the correct account; its vendor will be populated automatically.")
            if matched_meter_id:
                st.success(f"Automatically matched meter: {matches.get('meter_number','')}")
            elif f.get("meter_number"):
                st.warning(f"No exact meter match for {f['meter_number']}. Select the correct meter below.")

            try:
                if matched_account_id and f.get("bill_period_start") and f.get("bill_period_end"):
                    for g in _bill_gaps(property_id, matched_account_id, matches.get("overwrite_bill_id"),
                                        f.get("bill_period_start"), f.get("bill_period_end")):
                        if g.get("overlap"):
                            st.warning(f"Overlapping bill: {g['from']} to {g['to']} is also covered by bill {g['after']}. You can still load this bill.")
                        else:
                            st.warning(f"Missing bill: no bill covers {g['from']} to {g['to']} on this utility account "
                                       f"(next to {g['after']}). You can still load this bill.")
            except Exception:
                pass

            with st.form(f"bill_pdf_review_{property_id}_{uuid.uuid5(uuid.NAMESPACE_URL, path).hex[:12]}"):
                bill_no = st.text_input("Bill / Invoice Number", value=f.get("bill_number", ""))
                account = st.selectbox("Utility Account", [("", "Select account")] + accounts,
                                       index=account_index, format_func=lambda x: x[1])
                selected_vendor_id, selected_vendor_name = account_vendor_map.get(account[0], ("", "Select an account"))
                st.text_input("Automatically Matched Vendor", value=selected_vendor_name, disabled=True)
                meter = st.selectbox("Meter", [("", "Select meter")] + meters,
                                     index=meter_index, format_func=lambda x: x[1])
                invoice_date = st.text_input("Invoice Date (YYYY-MM-DD)", value=f.get("invoice_date", ""))
                due_date = st.text_input("Due Date (YYYY-MM-DD)", value=f.get("due_date", ""))
                period_start = st.text_input("Bill Period Start", value=f.get("bill_period_start", ""))
                period_end = st.text_input("Bill Period End", value=f.get("bill_period_end", ""))
                usage = st.text_input("Usage Quantity", value=f.get("total_usage_quantity", ""))
                unit = st.text_input("Usage Unit", value=f.get("usage_unit", ""))
                subtotal = st.text_input("Subtotal", value=f.get("subtotal_amount", ""))
                tax = st.text_input("Tax", value=f.get("tax_amount", ""))
                total = st.text_input("Total Amount", value=f.get("total_amount", ""))
                currency = st.text_input("Currency Code", value=f.get("currency_code", "USD"))
                fb1, fb2, _fsp = st.columns([1.3, 1, 3])
                confirmed = fb1.form_submit_button("Confirm and Load Bill", type="primary", use_container_width=True)
                cancelled = fb2.form_submit_button("Cancel upload", icon=":material/close:", use_container_width=True)

            if cancelled:
                # Drop the review. A PDF that was uploaded just for this review and never saved is removed from the folder too.
                if doc.get("uploaded_now"):
                    try:
                        _bill_volume_client().files.delete(file_path=path)
                    except Exception:
                        pass
                st.session_state.get(pending_key, {}).pop(path, None)
                st.session_state["bill_save_notice"] = f"Upload cancelled: {doc['name']} was not loaded."
                st.rerun()

            if confirmed:
                if not bill_no.strip() or not account[0] or not selected_vendor_id:
                    st.error("Bill number, utility account and its linked vendor are required.")
                    continue
                try:
                    bill_values = {
                        "property_id": property_id, "bill_number": bill_no.strip(),
                        "utility_account_id": account[0], "vendor_id": selected_vendor_id,
                        "invoice_date": invoice_date.strip() or None, "due_date": due_date.strip() or None,
                        "bill_period_start": period_start.strip() or None, "bill_period_end": period_end.strip() or None,
                        "total_usage_quantity": usage.replace(",", "").strip() or None,
                        "usage_unit": unit.strip() or None, "subtotal_amount": subtotal.replace(",", "").strip() or None,
                        "tax_amount": tax.replace(",", "").strip() or None, "total_amount": total.replace(",", "").strip() or None,
                        "currency_code": currency.strip() or "USD", "bill_status": "Received",
                        "payment_status": "Unpaid",
                    }
                    # Store the PDF path in the actual source-document column defined by this workspace's table.
                    bill_schema_names = {col["name"] for col in get_crud_columns("bills")}
                    source_column = next((name for name in ("source_document_uri", "source_file_path", "source_document_path", "source_document", "document_path", "pdf_file_path") if name in bill_schema_names), None)
                    if source_column:
                        bill_values[source_column] = path
                    payload = {"property_id": property_id, "path": path, "pending_key": pending_key,
                               "bill_values": bill_values, "meter_id": meter[0],
                               "usage": usage.replace(",", "").strip(), "unit": unit.strip(),
                               "total": total.replace(",", "").strip(),
                               "commodity_id": matches.get("commodity_id") or ""}
                    overwrite_id = matches.get("overwrite_bill_id")
                    existing = None if overwrite_id else _find_existing_bill(property_id, account[0], bill_no.strip(),
                                                                              bill_values["bill_period_start"], bill_values["bill_period_end"])
                    if existing:
                        _overwrite_bill_dialog(existing, payload)
                    else:
                        _save_single_bill(overwrite_id, payload)
                        st.rerun()
                except Exception as exc:
                    st.error(f"Bill was not saved: {exc}")

    st.markdown("**PDF files in this property's folder**")
    try:
        files = _bill_pdf_files(property_id)
        if not files:
            st.info("No bill PDFs uploaded for this property yet.")
            return
        paths = [x.path for x in files]
        labels = {x.path: os.path.basename(x.path) for x in files}
        selected = st.selectbox("Select a bill PDF", paths, format_func=lambda p: labels[p],
                                key=f"bill_pdf_select_{property_id}")
        if st.button("Show PDF", key=f"bill_pdf_show_{property_id}"):
            st.session_state[f"bill_pdf_active_{property_id}"] = selected
        active = st.session_state.get(f"bill_pdf_active_{property_id}")
        if active in paths:
            response = _bill_volume_client().files.download(file_path=active)
            stream = response.contents
            raw = stream.read() if hasattr(stream, "read") else bytes(stream)
            with st.container(border=True):
                with st.container(key=f"e360sticky_folderpdf_{property_id}"):
                    _t, _c = st.columns([9, 1])
                    _t.markdown(f'<div class="bill-panel-title">{html.escape(labels[active])}</div>', unsafe_allow_html=True)
                    if _c.button("✕ Close", key=f"bill_pdf_close_{property_id}"):
                        st.session_state.pop(f"bill_pdf_active_{property_id}", None)
                        st.rerun()
                for page_number, page_png in enumerate(_bill_pdf_render_pages(raw), start=1):
                    st.image(page_png, caption=f"Bill page {page_number}", use_container_width=True)
            st.download_button("Download PDF", raw, file_name=labels[active], mime="application/pdf",
                               key=f"bill_pdf_download_{property_id}")
    except Exception as exc:
        st.error(f"Bill PDF folder unavailable: {exc}")

@st.cache_data(ttl=900, show_spinner=False)
def get_property_procurement(property_id):
    return data_client().property_procurement_data(property_id)


@st.cache_data(ttl=3600, show_spinner=False)
def get_crud_columns(entity):
    return data_client().crud_columns(entity)

@st.cache_data(ttl=120, show_spinner=False)
def get_crud_rows(entity, property_id):
    return data_client().crud_rows(entity, property_id, limit=300)

@st.cache_data(ttl=600, show_spinner=False)
def get_crud_choices(entity, column, property_id):
    return data_client().crud_choices(entity, column, property_id)

def save_crud_record(entity, values, record_id=None):
    return data_client().crud_save(entity, values, record_id)

def delete_crud_record(entity, record_id, cascade=False):
    return data_client().crud_delete(entity, record_id, cascade=cascade)

def clear_property_crud_cache():
    get_crud_rows.clear()
    get_crud_columns.clear()
    get_crud_choices.clear()
    get_property_meters.clear()
    get_property_accounts.clear()
    get_property_vendors.clear()
    get_property_rates.clear()
    get_property_contracts.clear()
    get_property_meter_contracts.clear()
    get_property_bills.clear()
    get_property_procurement.clear()
    get_all_contracts.clear()


@st.cache_data(ttl=3600, show_spinner=False)
def _bill_pdf_render_pages(pdf_bytes):
    """Convert PDF pages to cached PNG images for reliable in-app viewing."""
    import pypdfium2 as pdfium
    document = pdfium.PdfDocument(pdf_bytes)
    rendered = []
    try:
        for page_index in range(len(document)):
            page = document[page_index]
            bitmap = page.render(scale=1.35)
            pil_image = bitmap.to_pil()
            buffer = io.BytesIO()
            pil_image.save(buffer, format="PNG", optimize=True)
            rendered.append(buffer.getvalue())
            page.close()
    finally:
        document.close()
    return rendered


@st.fragment
def render_crud_entity(entity, title, property_id):
    client = data_client()
    try:
        table, key_col = client.crud_table(entity)
        columns = get_crud_columns(entity)
        rows = get_crud_rows(entity, property_id)
    except DataAccessError as exc:
        st.error(f"Unable to load {title.lower()}: {exc}")
        return

    rels = client.CRUD_RELATIONSHIPS.get(table, {})
    editable = [c for c in columns if c["name"] not in
                (key_col, "created_at", "updated_at", "ingestion_timestamp")]
    st.markdown(f"**{title}**")
    with st.expander(f"＋ Add {title.rstrip('s')}", expanded=False):
        with st.form(f"crud_add_{entity}_{property_id}"):
            values = {}
            for col in editable:
                name, dtype = col["name"], col["type"]
                label = name.replace("_", " ").title()
                if name in rels:
                    options = [("", "— Select —")] + get_crud_choices(entity, name, property_id)
                    chosen = st.selectbox(label, options, format_func=lambda x: x[1],
                                          key=f"crud_add_{entity}_{name}_{property_id}")
                    values[name] = chosen[0] or None
                elif dtype == "boolean":
                    values[name] = st.checkbox(label, key=f"crud_add_{entity}_{name}_{property_id}")
                else:
                    values[name] = st.text_input(label, placeholder=f"Enter {label.lower()}",
                                                 key=f"crud_add_{entity}_{name}_{property_id}")
            if st.form_submit_button(f"Save New {title.rstrip('s')}", type="primary"):
                try:
                    save_crud_record(entity, values)
                    clear_property_crud_cache()
                    st.success(f"{title.rstrip('s')} created.")
                    st.rerun()
                except DataAccessError as exc:
                    st.error(f"Could not create record: {exc}")

    if rows.empty:
        st.caption(f"No {title.lower()} records found.")
        return

    # Render each record and its actions in one shared row layout.
    # This keeps Edit/Delete inside the same visual row instead of a detached rail.
    visible = list(rows.columns)
    bill_pdf_paths = {}
    has_pdf_action = entity in ("bills", "bill_lines")
    action_count = 3 if has_pdf_action else 2
    bill_columns = get_crud_columns("bills") if has_pdf_action else []
    source_path_candidates = ("source_document_uri", "source_file_path", "source_document_path", "source_document", "document_path", "pdf_file_path")
    source_path_column = next((name for name in source_path_candidates
                               if any(col["name"] == name for col in bill_columns)), None)
    try:
        if entity == "bills" and source_path_column:
            # Read only the source paths already stored on bill rows. Do not download
            # and parse every Volume PDF during ordinary table rendering.
            for _, bill_row in rows.iterrows():
                value = bill_row.get(source_path_column)
                if pd.notna(value) and str(value).strip():
                    bill_pdf_paths[str(bill_row[key_col])] = str(value)
        elif entity == "bill_lines" and "energy_bill_id" in rows.columns and source_path_column:
            bill_ids = [str(x) for x in rows["energy_bill_id"].dropna().unique()]
            if bill_ids:
                safe_ids = ", ".join("'" + x.replace("'", "''") + "'" for x in bill_ids)
                bill_docs = client.query(f"""
                    SELECT energy_bill_id, {source_path_column} AS pdf_path
                    FROM {client.qschema}.fact_energy_bill
                    WHERE energy_bill_id IN ({safe_ids})
                """)
                if not bill_docs.empty:
                    bill_pdf_paths = {
                        str(row["energy_bill_id"]): str(row["pdf_path"])
                        for _, row in bill_docs.iterrows()
                        if pd.notna(row.get("pdf_path")) and str(row.get("pdf_path")).strip()
                    }
    except Exception as exc:
        st.warning(f"Unable to load linked bill documents: {exc}")

    grid_key = f"crud-inline-grid-{entity}-{property_id}"
    active_edit_key = f"crud_active_edit_{entity}_{property_id}"
    active_delete_key = f"crud_active_delete_{entity}_{property_id}"

    data_width = 170
    action_width = 54
    st.markdown(f"""
    <style>
      .st-key-{grid_key} {{
        width:100% !important; max-width:100% !important;
        overflow-x:auto !important; overflow-y:visible !important;
        scrollbar-width:thin !important; padding-bottom:6px !important;
      }}
      .st-key-{grid_key} > div,
      .st-key-{grid_key} [data-testid="stVerticalBlock"] {{
        width:max-content !important; min-width:100% !important;
        max-width:none !important; gap:0 !important;
      }}
      .st-key-{grid_key} [data-testid="stHorizontalBlock"] {{
        display:flex !important; flex-wrap:nowrap !important;
        align-items:stretch !important; justify-content:flex-start !important;
        width:max-content !important; min-width:100% !important;
        max-width:none !important; gap:0 !important;
        margin:0 !important; padding:0 !important;
      }}
      .st-key-{grid_key} [data-testid="column"] {{
        box-sizing:border-box !important;
        flex:0 0 {data_width}px !important;
        width:{data_width}px !important;
        min-width:{data_width}px !important;
        max-width:{data_width}px !important;
        padding:0 !important; margin:0 !important;
      }}
      .st-key-{grid_key} [data-testid="column"]:nth-last-child(-n+{action_count}) {{
        flex:0 0 {action_width}px !important;
        width:{action_width}px !important;
        min-width:{action_width}px !important;
        max-width:{action_width}px !important;
        padding:0 3px !important;
      }}
      .st-key-{grid_key} .crud-inline-header {{
        height:38px; box-sizing:border-box; display:flex; align-items:center;
        padding:7px 8px; background:#F1F5F9; color:#334155;
        border:1px solid #D9E1EA; border-right:0;
        font-size:12px; font-weight:650; white-space:nowrap;
        overflow:hidden; text-overflow:ellipsis;
      }}
      .st-key-{grid_key} .crud-inline-cell {{
        height:38px; box-sizing:border-box; display:flex; align-items:center;
        padding:7px 8px; background:#FFFFFF; color:#1F2937;
        border:1px solid #E2E8F0; border-top:0; border-right:0;
        font-size:12px; white-space:nowrap; overflow:hidden;
        text-overflow:ellipsis;
      }}
      .st-key-{grid_key} [data-testid="column"]:nth-last-child(1) .crud-inline-header,
      .st-key-{grid_key} [data-testid="column"]:nth-last-child(1) .crud-inline-cell {{
        border-right:1px solid #D9E1EA;
      }}
      .st-key-{grid_key} [data-testid="stButton"] {{
        margin:0 !important; padding:0 !important;
      }}
      .st-key-{grid_key} [data-testid="stButton"] button {{
        min-height:32px !important; height:32px !important;
        width:100% !important; min-width:0 !important;
        padding:2px 4px !important; margin:3px 0 !important;
        border:1px solid #D8DEE7 !important; border-radius:6px !important;
        background:#FFFFFF !important; font-size:14px !important;
      }}
    </style>
    """, unsafe_allow_html=True)

    # ---- Unified table: every CRUD entity uses the same aligned, sticky-header design ----
    def _singular(label):
        if label.endswith("ies"):
            return label[:-3] + "y"
        if label.endswith("sses"):
            return label[:-2]
        return label[:-1] if label.endswith("s") else label

    noun = _singular(title)
    is_bills = entity == "bills"
    page_key = f"crud_table_page_{entity}_{property_id}"
    page_size = 10
    total_rows = len(rows)
    total_pages = max(1, (total_rows + page_size - 1) // page_size)
    current_page = min(max(int(st.session_state.get(page_key, 1)), 1), total_pages)
    page_rows = rows.iloc[(current_page - 1) * page_size: current_page * page_size]

    if is_bills:
        _curated = [
            ("due_date", "Due Date"), ("utility_account_id", "Utility Account"),
            ("vendor_id", "Vendor"), ("total_amount", "Total Amount"),
            ("payment_status", "Payment Status"), ("bill_status", "Bill Status"),
        ]
        present_columns = [(k, lbl) for k, lbl in _curated if k in rows.columns]
        _w = {"due_date": 1.0, "utility_account_id": 1.75, "vendor_id": 1.55,
              "total_amount": 1.15, "payment_status": 1.3, "bill_status": 1.25}
        first_label = "Bill"
    else:
        present_columns = [
            (c, " ".join(part[:1].upper() + part[1:] for part in c.replace("_", " ").split()))
            for c in rows.columns if c != key_col
        ]
        _w = {}
        first_label = "Record"
        # Compact view: skip audit/system columns and the (constant) property id; the full record
        # is always available from the details popup and the edit form.
        _skip = {"created_at", "updated_at", "ingestion_timestamp", "property_id"}
        _candidates = [(c, l) for c, l in present_columns if c not in _skip and not c.startswith("source_")]
        _compact = _candidates[:5]
        _status = next(((c, l) for c, l in _candidates if "status" in c.lower()), None)
        if _status and _status not in _compact:
            _compact = _compact[:4] + [_status]
        if len(present_columns) > len(_compact):
            _show_all = st.toggle(
                f"Show all columns ({len(present_columns)})", key=f"crud_allcols_{entity}_{property_id}",
                help="Off: key columns only (full details are in the first column's popup). On: every column, scroll sideways.")
            if not _show_all:
                present_columns = _compact
    _actions_weight = 2.9 if has_pdf_action else 2.0

    _numeric_cols = {c for c in rows.columns
                     if pd.api.types.is_numeric_dtype(rows[c]) and not pd.api.types.is_bool_dtype(rows[c])}
    _right_cols = {"total_amount"} if is_bills else _numeric_cols
    _badge_cols = {"payment_status", "bill_status"} if is_bills else {
        c for c, _ in present_columns if "status" in c.lower()}
    _badge_tone = {
        "paid": "ok", "posted": "ok", "approved": "ok", "complete": "ok", "completed": "ok", "active": "ok", "true": "ok",
        "unpaid": "warn", "pending": "warn", "partial": "warn", "partially paid": "warn", "draft": "warn",
        "received": "info", "open": "info", "submitted": "info",
        "overdue": "bad", "disputed": "bad", "rejected": "bad", "expired": "bad",
        "void": "mute", "voided": "mute", "cancelled": "mute", "inactive": "mute", "closed": "mute", "false": "mute",
    }

    _table_key = f"bill_table_{entity}_{property_id}"
    _n_data = len(present_columns)
    _wide = (not is_bills) and _n_data > 6
    # Layout order. In wide tables Actions sits right after the first column so it never scrolls away.
    _layout = (["record"] + (["actions"] if _wide else [])
               + [k for k, _ in present_columns] + ([] if _wide else ["actions"]))
    column_weights = [
        1.9 if t == "record" else (_actions_weight if t == "actions" else _w.get(t, 1.2)) for t in _layout]
    if _wide:
        _table_key += "_wide"
        _min_px = 150 * (_n_data + 1) + 280
        st.markdown(f"""
        <style>
          .st-key-{_table_key} {{ overflow: auto !important; max-height: 72vh; border: 1px solid #E3EAF1; border-radius: 10px; }}
          .st-key-{_table_key} > * {{ min-width: {_min_px}px; }}
          .st-key-{_table_key} > *:has(.bill-grid-header) {{ border-radius: 0; }}
        [class*="st-key-crud_edit_row_"] button, [class*="st-key-crud_delete_row_"] button, [class*="st-key-crud_view_bill_pdf_"] button, [class*="st-key-bb_view_"] button {{
            min-height: 34px !important; padding: 0 10px !important; border-radius: 8px !important; border: 0 !important;
            font-size: 12.5px !important; font-weight: 700 !important; color: #FFFFFF !important; gap: 4px !important; }}
          [class*="st-key-crud_edit_row_"] button *, [class*="st-key-crud_delete_row_"] button *, [class*="st-key-crud_view_bill_pdf_"] button *, [class*="st-key-bb_view_"] button * {{ color: #FFFFFF !important; font-size: 12.5px !important; }}
          [class*="st-key-crud_edit_row_"] button {{ background: #1E8E5A !important; }}
          [class*="st-key-crud_edit_row_"] button:hover {{ background: #17734A !important; }}
          [class*="st-key-crud_delete_row_"] button {{ background: #C62828 !important; }}
          [class*="st-key-crud_delete_row_"] button:hover {{ background: #A61F1F !important; }}
          [class*="st-key-crud_view_bill_pdf_"] button, [class*="st-key-bb_view_"] button {{ background: #1565C0 !important; }}
          [class*="st-key-crud_view_bill_pdf_"] button:hover, [class*="st-key-bb_view_"] button:hover {{ background: #0F4C95 !important; }}
          [class*="st-key-crud_view_bill_pdf_"] button:disabled {{ background: #B8C4D0 !important; }}
        </style>
        """, unsafe_allow_html=True)

    st.markdown("""
    <style>
      /* Bill table: keyed container so the sticky header and zero-gap rows are reliable. */
      [class*="st-key-bill_table_"] { gap: 0 !important; }
      [class*="st-key-bill_table_"] > *:has(.bill-grid-header) {
        position: sticky !important; top: 0 !important; z-index: 999 !important;
        background: #EEF3F8 !important; border-radius: 10px 10px 0 0;
        box-shadow: 0 1px 0 #D5DFE9, 0 4px 8px rgba(23,50,77,.08);
      }
      div[data-testid="stHorizontalBlock"]:has(.bill-grid-header),
      div[data-testid="stHorizontalBlock"]:has(.bill-grid-cell) {
        gap: 0 !important; align-items: stretch !important; flex-wrap: nowrap !important;
      }
      div[data-testid="stHorizontalBlock"]:has(.bill-grid-cell) {
        border-bottom: 1px solid #E3EAF1; min-height: 56px; transition: background .12s ease;
      }
      div[data-testid="stHorizontalBlock"]:has(.bill-grid-cell.alt) { background: #F8FAFC; }
      div[data-testid="stHorizontalBlock"]:has(.bill-grid-cell):hover { background: #EEF6FB; }
      div[data-testid="stHorizontalBlock"]:has(.bill-grid-cell) > div,
      div[data-testid="stHorizontalBlock"]:has(.bill-grid-header) > div {
        display: flex !important; flex-direction: column; justify-content: center; min-width: 0 !important;
      }
      div[data-testid="stHorizontalBlock"]:has(.bill-grid-cell) [data-testid="stVerticalBlock"],
      div[data-testid="stHorizontalBlock"]:has(.bill-grid-header) [data-testid="stVerticalBlock"] { gap: 0 !important; justify-content: center !important; height: 100%; }
      div[data-testid="stHorizontalBlock"]:has(.bill-grid-cell) [data-testid="stMarkdownContainer"],
      div[data-testid="stHorizontalBlock"]:has(.bill-grid-header) [data-testid="stMarkdownContainer"] { margin: 0 !important; }
      div[data-testid="stHorizontalBlock"]:has(.bill-grid-cell) [data-testid="stMarkdownContainer"] p,
      div[data-testid="stHorizontalBlock"]:has(.bill-grid-header) [data-testid="stMarkdownContainer"] p { margin: 0 !important; }
      div[data-testid="stHorizontalBlock"]:has(.bill-grid-cell) [data-testid="stElementContainer"],
      div[data-testid="stHorizontalBlock"]:has(.bill-grid-header) [data-testid="stElementContainer"] { width: 100% !important; margin: 0 !important; }
      .bill-grid-header {
        height: 46px; box-sizing: border-box; display: flex; align-items: center;
        padding: 0 12px; color: #17324D; font-size: 11px; font-weight: 750;
        letter-spacing: .01em; text-transform: uppercase; line-height: 1.15;
        white-space: normal; overflow: visible; word-break: normal;
      }
      /* When a header wraps, keep its lines left-aligned with each other so the first letters line up. */
      .bill-grid-header, .bill-grid-header.right, .bill-grid-header.center { text-align: left; }
      .bill-grid-header.right { justify-content: flex-end; }
      .bill-grid-header.center { justify-content: center; }
      .bill-grid-cell {
        height: 55px; box-sizing: border-box; display: flex; align-items: center;
        padding: 0 12px; color: #1F2D3D; font-size: 13px;
        white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
        font-variant-numeric: tabular-nums;
      }
      .bill-grid-cell.right { justify-content: flex-end; }
          .bill-grid-cell.money { font-weight: 650; }
      .bill-badge {
        display: inline-flex; align-items: center; gap: 6px; padding: 3px 10px;
        border-radius: 999px; font-size: 11.5px; font-weight: 650; line-height: 1.4;
      }
      .bill-badge::before { content: ""; width: 6px; height: 6px; border-radius: 50%; background: currentColor; }
      .bill-badge.ok   { background: #E6F6EC; color: #17803D; }
      .bill-badge.warn { background: #FFF3DC; color: #A4600A; }
      .bill-badge.info { background: #E5F0FB; color: #1D5FA8; }
      .bill-badge.bad  { background: #FDE8E8; color: #B42318; }
      .bill-badge.mute { background: #EEF1F4; color: #566474; }
      div[data-testid="stHorizontalBlock"]:has(.bill-grid-cell) [data-testid="stPopover"] > button,
      div[data-testid="stHorizontalBlock"]:has(.bill-grid-cell) [data-testid="stButton"] button {
        height: 34px !important; min-height: 34px !important; padding: 0 10px !important;
        font-size: 12.5px !important; font-weight: 600; white-space: nowrap !important;
        border: 1px solid #D5DEE8 !important; border-radius: 8px !important; background: #FFFFFF !important;
        color: #17324D !important; box-shadow: none !important; margin: 0 !important;
      }
      div[data-testid="stHorizontalBlock"]:has(.bill-grid-cell) [data-testid="stPopover"] { margin-left: 12px; width: calc(100% - 24px); }
      div[data-testid="stHorizontalBlock"]:has(.bill-grid-cell) [data-testid="stPopover"] > button { justify-content: space-between; font-family: ui-monospace, SFMono-Regular, Menlo, monospace; font-size: 11.5px !important; }
      div[data-testid="stHorizontalBlock"]:has(.bill-grid-cell) [data-testid="stButton"] button:hover:not(:disabled),
      div[data-testid="stHorizontalBlock"]:has(.bill-grid-cell) [data-testid="stPopover"] > button:hover { border-color: #1996B5 !important; color: #0F6F8A !important; background: #F2FAFD !important; }
      div[data-testid="stHorizontalBlock"]:has(.bill-grid-cell) [data-testid="stButton"] button:disabled { background: #F3F5F8 !important; color: #A3AEBB !important; }
      /* Nested action-button row: stays on one line, evenly spaced. */
      div[data-testid="stHorizontalBlock"]:has(.bill-grid-cell) [data-testid="stHorizontalBlock"] {
        border-bottom: 0; background: transparent !important; min-height: 0; gap: 6px !important;
        padding: 0 12px 0 6px; align-items: center !important;
      }
      div[data-testid="stHorizontalBlock"]:has(.bill-grid-cell) [data-testid="stHorizontalBlock"] > div {
        display: block !important; flex: 1 1 0 !important; min-width: 0 !important; width: auto !important;
      }
      .bill-panel-title { font-weight: 700; color: #17324D; font-size: 14px; padding-top: 6px; }
    </style>
    """, unsafe_allow_html=True)

    st.markdown('<div style="height:2px"></div>', unsafe_allow_html=True)

    detail_columns = (
        [
            ("bill_number", "Bill Number"), ("property_id", "Property"),
            ("utility_account_id", "Utility Account"), ("vendor_id", "Vendor"),
            ("contract_id", "Contract"), ("bill_period_start", "Bill Period Start"),
            ("bill_period_end", "Bill Period End"), ("invoice_date", "Invoice Date"),
            ("due_date", "Due Date"), ("total_usage_quantity", "Total Usage"),
            ("usage_unit", "Usage Unit"), ("subtotal_amount", "Subtotal Amount"),
            ("tax_amount", "Tax Amount"), ("total_amount", "Total Amount"),
            ("currency_code", "Currency"), ("amount_paid", "Amount Paid"),
            ("balance_amount", "Balance"), ("payment_status", "Payment Status"),
            ("bill_status", "Bill Status"), ("source_document_uri", "Source Document"),
            ("created_at", "Created At"),
        ] if is_bills else
        [(c, " ".join(part[:1].upper() + part[1:] for part in c.replace("_", " ").split())) for c in rows.columns]
    )

    def _cell_text(field, value):
        if value is None or (not isinstance(value, (list, dict, tuple)) and pd.isna(value)):
            return "—"
        if isinstance(value, pd.Timestamp):
            return value.strftime("%Y-%m-%d")
        if field in _right_cols:
            try:
                number = float(value)
                if is_bills:
                    return f"${number:,.2f}"
                return f"{number:,.2f}" if not number.is_integer() else f"{int(number)}"
            except (TypeError, ValueError):
                pass
        return str(clean_test_wording(vendor_display_name(value))) if isinstance(value, str) else str(value)

    # Flag bills that sit next to a period with no bill, or overlap another bill, on the same utility account.
    gap_flags = {}
    if is_bills and {"utility_account_id", "bill_period_start", "bill_period_end"} <= set(rows.columns):
        try:
            for _acct, grp in rows.groupby(rows["utility_account_id"].astype(str)):
                gap_flags.update(_gap_flags_from_bills(grp, key_col, "bill_number" if "bill_number" in rows.columns else None))
        except Exception:
            gap_flags = {}
    _flag_field = "bill_number" if "bill_number" in _layout else next((t for t in _layout if t not in ("record", "actions")), None)

    with st.container(key=_table_key):
        header_cols = st.columns(column_weights, gap=0)
        _lbl_by_key = dict(present_columns)
        for idx, tag in enumerate(_layout):
            label = first_label if tag == "record" else ("Actions" if tag == "actions" else _lbl_by_key[tag])
            _cls = "right" if tag in _right_cols else ("center" if tag == "actions" else "")
            with header_cols[idx]:
                st.markdown(f'<div class="bill-grid-header {_cls}" title="{html.escape(label)}">{html.escape(label)}</div>', unsafe_allow_html=True)

        for _row_pos, (_, bill_row) in enumerate(page_rows.iterrows()):
            record_id = str(bill_row[key_col])
            record_label = str(bill_row.get("bill_number", record_id)) if is_bills else record_id
            row_cols = st.columns(column_weights, gap=0)
            _alt_cls = " alt" if _row_pos % 2 else ""

            with row_cols[0]:
                with st.popover(record_id, use_container_width=True):
                    st.markdown(f"#### {html.escape(noun)} Details — {html.escape(record_label)}")
                    detail_cols = st.columns(2)
                    shown_fields = [(f, lbl) for f, lbl in detail_columns if f in rows.columns]
                    for idx, (field, label) in enumerate(shown_fields):
                        value = bill_row.get(field)
                        shown = "—" if (value is None or (not isinstance(value, (list, dict, tuple)) and pd.isna(value)) or str(value).strip() == "") else str(clean_test_wording(vendor_display_name(value)) if isinstance(value, str) else value)
                        with detail_cols[idx % 2]:
                            st.caption(label)
                            st.write(shown)
                    if has_pdf_action:
                        pass

            for idx, field in enumerate(_layout):
                if field in ("record", "actions"):
                    continue
                display = _cell_text(field, bill_row.get(field))
                _cls = ("right" if field in _right_cols else "") + (" money" if (is_bills and field == "total_amount") else "") + _alt_cls
                if field in _badge_cols and display != "—":
                    _tone = _badge_tone.get(display.strip().lower(), "mute")
                    _inner = f'<span class="bill-badge {_tone}">{html.escape(display)}</span>'
                else:
                    _inner = html.escape(display)
                if field == _flag_field and record_id in gap_flags:
                    _inner = (f'<span title="{html.escape(gap_flags[record_id], quote=True)}" '
                              f'style="color:#C62828;cursor:help;font-weight:700;margin-right:5px">&#9873;</span>' + _inner)
                with row_cols[idx]:
                    st.markdown(f'<div class="bill-grid-cell {_cls}" title="{html.escape(display)}">{_inner}</div>', unsafe_allow_html=True)

            with row_cols[_layout.index("actions")]:
                action_cols = st.columns(3 if has_pdf_action else 2, gap=0)
                pos = 0
                linked_pdf = ""
                if has_pdf_action:
                    linked_pdf = (bill_pdf_paths.get(str(bill_row.get("energy_bill_id", "")), "")
                                  if entity == "bill_lines" else bill_pdf_paths.get(record_id, ""))
                    with action_cols[pos]:
                        if st.button("PDF", icon=":material/picture_as_pdf:", key=f"crud_view_bill_pdf_{property_id}_{record_id}", help="View original bill PDF",
                                     disabled=not bool(linked_pdf), use_container_width=True):
                            st.session_state[f"crud_active_bill_pdf_{property_id}"] = linked_pdf
                            st.session_state[f"crud_active_bill_pdf_rec_{property_id}"] = record_id
                            st.rerun(scope="fragment")
                    pos += 1
                with action_cols[pos]:
                    if st.button("Edit", icon=":material/edit:", key=f"crud_edit_row_{entity}_{property_id}_{record_id}", help=f"Edit this {noun.lower()}", use_container_width=True):
                        st.session_state[active_edit_key] = record_id
                        st.session_state.pop(active_delete_key, None)
                        st.rerun(scope="fragment")
                with action_cols[pos + 1]:
                    if st.button("Delete", icon=":material/delete:", key=f"crud_delete_row_{entity}_{property_id}_{record_id}", help=f"Delete this {noun.lower()}", use_container_width=True):
                        st.session_state[active_delete_key] = record_id
                        st.session_state.pop(active_edit_key, None)
                        st.rerun(scope="fragment")

            # Render the selected action panel directly beneath this row.
            if str(st.session_state.get(active_edit_key, "")) == record_id:
                with st.container(border=True):
                    _edit_box = st.expander("Minimize / expand edit form", expanded=True)
                    with _edit_box, st.form(f"crud_edit_{entity}_{property_id}_{record_id}_inline"):
                        # Title, Save and Close stay pinned at the top while the form scrolls.
                        with st.container(key=f"e360sticky_edit_{entity}_{record_id}"):
                            _t, _s, _c = st.columns([8, 1, 1])
                            _t.markdown(f'<div class="bill-panel-title">Edit {html.escape(noun)} — {html.escape(record_label)}</div>', unsafe_allow_html=True)
                            submitted = _s.form_submit_button("Save", type="primary")
                            cancel = _c.form_submit_button("✕ Close")
                        values = {}

                        def _edit_text(col):
                            """What the field currently shows, used to decide whether it needs a full row."""
                            raw_value = bill_row.get(col["name"])
                            text = "" if raw_value is None or (not isinstance(raw_value, str) and pd.isna(raw_value)) else str(raw_value)
                            if col["name"] in rels and text:
                                for option_id, option_label in get_crud_choices(entity, col["name"], property_id):
                                    if option_id == text:
                                        return str(option_label)
                            return text

                        def _render_edit_field(col):
                            name, dtype = col["name"], col["type"]
                            label = name.replace("_", " ").title()
                            current_value = bill_row.get(name)
                            if name in rels:
                                options = get_crud_choices(entity, name, property_id)
                                option_ids = [x[0] for x in options]
                                current_id = str(current_value) if pd.notna(current_value) else ""
                                if current_id and current_id not in option_ids:
                                    options = [(current_id, current_id)] + options
                                options = [("", "— None —")] + options
                                idx = next((i for i, x in enumerate(options) if x[0] == current_id), 0)
                                chosen = st.selectbox(label, options, index=idx, format_func=lambda x: x[1], key=f"crud_edit_{entity}_{name}_{record_id}_inline")
                                values[name] = chosen[0] or None
                            elif dtype == "boolean":
                                values[name] = st.checkbox(label, value=bool(current_value) if pd.notna(current_value) else False, key=f"crud_edit_{entity}_{name}_{record_id}_inline")
                            else:
                                default = "" if pd.isna(current_value) else str(current_value)
                                values[name] = st.text_input(label, value=default, key=f"crud_edit_{entity}_{name}_{record_id}_inline")

                        # Short fields sit side by side (three to a row); a long value gets a row of its own.
                        def _is_long_field(col):
                            return (len(_edit_text(col)) > 32
                                    or any(w in col["name"] for w in ("description", "notes", "comment", "remark", "address")))

                        _groups, _row = [], []
                        for col in editable:
                            if _is_long_field(col):
                                if _row:
                                    _groups.append(_row)
                                    _row = []
                                _groups.append([col])
                            else:
                                _row.append(col)
                                if len(_row) == 3:
                                    _groups.append(_row)
                                    _row = []
                        if _row:
                            _groups.append(_row)
                        for _group in _groups:
                            if len(_group) == 1 and _is_long_field(_group[0]):
                                _render_edit_field(_group[0])
                            else:
                                for _slot, _col in zip(st.columns(3), _group):
                                    with _slot:
                                        _render_edit_field(_col)
                        if submitted:
                            try:
                                save_crud_record(entity, values, record_id)
                                st.session_state.pop(active_edit_key, None)
                                clear_property_crud_cache()
                                st.success(f"{noun} updated.")
                                st.rerun()
                            except DataAccessError as exc:
                                st.error(f"Update blocked: {exc}")
                        elif cancel:
                            st.session_state.pop(active_edit_key, None)
                            st.rerun(scope="fragment")

            if str(st.session_state.get(active_delete_key, "")) == record_id:
                with st.container(border=True):
                    _lines_note = " Its line items will be deleted too." if entity in ("bills", "purchase_orders", "vendor_invoices") else ""
                    st.warning(f"Delete {noun.lower()} {record_label}? This cannot be undone.{_lines_note}")
                    _table_name = data_client().crud_table(entity)[0]
                    _has_related = bool(data_client().CRUD_CHILDREN.get(_table_name))
                    _cascade = False
                    if _has_related:
                        _cascade = st.checkbox("Also delete all related records (meters, readings, bills and so on that depend on it)",
                                               key=f"crud_cascade_{entity}_{record_id}")
                    confirm_col, cancel_col = st.columns(2)
                    with confirm_col:
                        if st.button("Confirm Delete", key=f"crud_confirm_delete_{entity}_{record_id}_inline", type="primary", use_container_width=True):
                            try:
                                delete_crud_record(entity, record_id, cascade=_cascade)
                                st.session_state.pop(active_delete_key, None)
                                clear_property_crud_cache()
                                st.success(f"{noun} deleted.")
                                st.rerun()
                            except DataAccessError as exc:
                                st.error(f"Deletion blocked: {exc}")
                    with cancel_col:
                        if st.button("Cancel", key=f"crud_cancel_delete_{entity}_{record_id}_inline", use_container_width=True):
                            st.session_state.pop(active_delete_key, None)
                            st.rerun(scope="fragment")

            active_pdf_path = st.session_state.get(f"crud_active_bill_pdf_{property_id}")
            active_pdf_rec = st.session_state.get(f"crud_active_bill_pdf_rec_{property_id}")
            if (has_pdf_action and active_pdf_path and linked_pdf and active_pdf_path == linked_pdf
                    and (active_pdf_rec is None or str(active_pdf_rec) == record_id)):
                with st.container(border=True):
                    with st.container(key=f"e360sticky_pdf_{entity}_{record_id}"):
                        _t, _c = st.columns([9, 1])
                        _t.markdown(f'<div class="bill-panel-title">Original Bill PDF — {html.escape(record_label)}</div>', unsafe_allow_html=True)
                        if _c.button("✕ Close", key=f"crud_close_bill_pdf_{property_id}_{record_id}"):
                            st.session_state.pop(f"crud_active_bill_pdf_{property_id}", None)
                            st.session_state.pop(f"crud_active_bill_pdf_rec_{property_id}", None)
                            st.rerun(scope="fragment")
                    with st.expander("Minimize / expand bill PDF", expanded=True):
                        try:
                            pdf_response = _bill_volume_client().files.download(file_path=active_pdf_path)
                            pdf_stream = pdf_response.contents
                            pdf_bytes = pdf_stream.read() if hasattr(pdf_stream, "read") else bytes(pdf_stream)
                            # Render PDF pages as images to avoid Edge blocking PDF iframes
                            # embedded inside Streamlit's sandboxed component frame.
                            rendered_pages = _bill_pdf_render_pages(pdf_bytes)
                            for page_number, page_png in enumerate(rendered_pages, start=1):
                                st.image(page_png, caption=f"Bill page {page_number}", use_container_width=True)
                            st.download_button("Download Original Bill PDF", pdf_bytes, file_name=os.path.basename(active_pdf_path), mime="application/pdf", key=f"crud_download_bill_pdf_{property_id}_{record_id}_inline")
                        except Exception as exc:
                            st.error(f"Unable to open linked bill PDF: {exc}")

    pager_cols = st.columns([4, 1.3, 1.1])
    with pager_cols[0]:
        st.markdown(f"<div style='padding:.45rem 0;color:#526A80'>Page <b>{current_page}</b> of <b>{total_pages}</b> · {total_rows} {html.escape(title.lower())}</div>", unsafe_allow_html=True)
    with pager_cols[1]:
        if st.button("← Previous", disabled=current_page <= 1, key=f"crud_prev_{entity}_{property_id}", use_container_width=True):
            st.session_state[page_key] = current_page - 1
            st.rerun(scope="fragment")
    with pager_cols[2]:
        if st.button("Next →", disabled=current_page >= total_pages, key=f"crud_next_{entity}_{property_id}", use_container_width=True):
            st.session_state[page_key] = current_page + 1
            st.rerun(scope="fragment")

def fmt_k(v, digits=2):
    """Display values >= 1,000 in thousands (K), with two decimals."""
    if v is None or pd.isna(v):
        return "—"
    number = float(v)
    return f"{number / 1000:,.{digits}f}K" if abs(number) >= 1000 else f"{number:,.{digits}f}"

def fmt_num(v, digits=2):
    return fmt_k(v, digits)

def fmt_usd(v):
    if v is None or pd.isna(v):
        return "—"
    number = float(v)
    amount = f"{number / 1000:,.2f}K" if abs(number) >= 1000 else f"{number:,.2f}"
    return "$" + amount

def page_heading(title, subtitle):
    """The hero banner (render_hero) is the single page header on every page; kept for call-site compatibility."""
    return None

def metric_row(items):
    # A value that lists several units ("2,697,267 kWh · 13,990 therm") cannot fit on one line of a normal
    # metric card, so that row is drawn as equal-height cards with one unit per line.
    if any(isinstance(v, str) and " · " in v for _, v, _ in items):
        cards = []
        for label, value, help_text in items:
            lines = "".join(f'<div class="kpi-line">{html.escape(part)}</div>' for part in str(value).split(" · "))
            tip = f' title="{html.escape(str(help_text), quote=True)}"' if help_text else ""
            mark = f'<span class="kpi-help"{tip}>?</span>' if help_text else ""
            cards.append(f'<div class="kpi-card"><div class="kpi-label">{html.escape(str(label))}{mark}</div>{lines}</div>')
        st.markdown(f'<div class="kpi-grid" style="--kpi-cols:{len(items)}">{"".join(cards)}</div>', unsafe_allow_html=True)
        return
    cols = st.columns(len(items))
    for col, (label, value, help_text) in zip(cols, items):
        with col:
            st.metric(label, value, help=help_text)

def show_df(df, title, limit=500):
    st.subheader(title)
    if df is None or df.empty:
        st.info("No records match the selected filters.")
        return
    number_formats = {col: fmt_k for col in df.select_dtypes(include=["number"]).columns if col.lower() != "datekey"}
    st.dataframe(df.head(limit).style.format(number_formats, na_rep="—"), use_container_width=True, hide_index=True)
    st.download_button(
        f"Download {title} CSV",
        df.to_csv(index=False).encode("utf-8"),
        file_name=f"energy360_{title.lower().replace(' ','_')}.csv",
        mime="text/csv",
        key=f"download_{title.replace(' ','_')}",
    )

@st.fragment(run_every=0.25)
def _page_switch_ticker():
    """Runs right after the loader-only pass finishes, then starts the real page draw."""
    count = st.session_state.get("_e360_tick", 0) + 1
    st.session_state["_e360_tick"] = count
    if count >= 2:  # the first call is the one made while the script runs
        st.session_state["_e360_tick"] = 0
        st.rerun()


def _choose_page(page_name):
    st.session_state["active_energy_page"] = page_name

def filters():
    groups = [
        ("OVERVIEW", ["Executive Dashboard"]),
        ("OPERATIONS", ["Property Energy Management", "Energy Compliance", "Budgets / Savings", "Contract Portfolio", "Service Confirmations", "Bill Import"]),
        ("SUSTAINABILITY & MARKETS", [
            "Energy Generation", "Transmission & Distribution", "Energy Consumption",
            "Asset Management", "Forecasting & Analytics", "Sustainability",
            "Energy Cost & Trading",
        ]),
        ("INSIGHTS", ["Benchmarking", "Geographical Analysis", "Reports & Insights"]),
        ("DASHBOARDS", ["Power BI", "Databricks"]),
    ]
    if "active_energy_page" not in st.session_state:
        st.session_state["active_energy_page"] = "Executive Dashboard"

    with st.sidebar:
        st.markdown("""
        <div class="sidebar-brand">
          <div class="sidebar-brand-name">⚡ ENERGY <span>360</span></div>
          <div class="sidebar-brand-sub">Enterprise Energy Analytics</div>
        </div>
        """, unsafe_allow_html=True)
        for group_name, pages in groups:
            st.markdown(f'<div class="sidebar-section">{group_name}</div>', unsafe_allow_html=True)
            for page_name in pages:
                icon = {
                    "Executive Dashboard":"◉", "Energy Generation":"▥",
                    "Transmission & Distribution":"⚡", "Energy Consumption":"♧",
                    "Property Energy Management":"⌂", "Energy Compliance":"▣", "Budgets / Savings":"▤", "Contract Portfolio":"▤", "Service Confirmations":"✔", "Benchmarking":"≋", "Bill Import":"⇪", "Power BI":"▦", "Databricks":"▦", "Asset Management":"⚙", "Forecasting & Analytics":"⌁",
                    "Sustainability":"❧", "Energy Cost & Trading":"▤",
                    "Geographical Analysis":"⌖", "Reports & Insights":"▣",
                }.get(page_name, "•")
                st.button(
                    f"{icon}   {page_name}",
                    key=f"nav_{page_name}",
                    type="primary" if st.session_state["active_energy_page"] == page_name else "secondary",
                    on_click=_choose_page,
                    args=(page_name,),
                )
        st.markdown('<div class="sidebar-section">DATA</div>', unsafe_allow_html=True)
        if st.button("↻   Refresh data", key="refresh_all_data", help="Clear cached query results and reload from Databricks"):
            st.cache_data.clear()
            st.rerun()
    return st.session_state["active_energy_page"]

def render_utility_bar():
    st.markdown("""
    <div class="utility-bar">
      <span class="utility-item">♧</span>
      <span class="utility-item">ⓘ</span>
      <span class="utility-avatar">PB</span>
      <span class="utility-item">⌄</span>
    </div>
    """, unsafe_allow_html=True)

_HERO_FINAL_CSS = """<style>
/* Final overrides (injected last): flush header at the very top, one header style on every page. */
[data-testid="stMainBlockContainer"] > [data-testid="stVerticalBlock"] > [data-testid="stElementContainer"]:has(> [data-testid="stMarkdown"] style):not(:has(.hero-banner)) { display: none !important; }
[data-testid="stMainBlockContainer"] > [data-testid="stVerticalBlock"] { gap: 0.9rem; }
[data-testid="stMainBlockContainer"] > [data-testid="stVerticalBlock"] > *:has(.hero-banner) { margin-bottom: 0.25rem; }
/* Card-style header: rounded, inset, accent bar, icon + title, photo fading in from the right. */
[data-testid="stMainBlockContainer"] div.hero-banner {
    position: relative; overflow: hidden; display: flex; align-items: center;
    margin: 8px 0 0.25rem !important; min-height: 124px !important; padding: 16px 28px 16px 34px !important;
    border: 0 !important; border-left: 0 !important; border-radius: 16px !important;
    background-color: #0A2F57 !important;
    background-image: linear-gradient(90deg, #072746 0%, #0A3560 54%, rgba(10,53,96,.85) 60%, rgba(10,53,96,.45) 68%, rgba(10,53,96,0) 80%),
                      var(--hero-img, none) !important;
    background-repeat: no-repeat, no-repeat !important;
    background-position: left center, right center !important;
    background-size: 100% 100%, 48% 100% !important;
    box-shadow: 0 6px 18px rgba(8,36,66,.18);
}
[data-testid="stMainBlockContainer"] div.hero-banner:after { display: none !important; background-image: none !important; content: none !important; }
[data-testid="stMainBlockContainer"] div.hero-banner:before {
    content: ""; position: absolute; left: 16px; top: 50%; transform: translateY(-50%);
    width: 4px; height: 56%; border-radius: 4px; background: #22D3EE; display: block !important;
}
[data-testid="stMainBlockContainer"] .hero-banner .hero-content { max-width: 52% !important; text-shadow: none !important; }
[data-testid="stMainBlockContainer"] .hero-banner .hero-content .hero-title {
    display: flex !important; align-items: center; gap: 12px; color: #FFFFFF !important;
    font-size: 1.7rem !important; font-weight: 750 !important; letter-spacing: -.3px !important; line-height: 1.2 !important;
}
.hero-icon { width: 30px; height: 30px; flex: 0 0 auto; stroke: #22D3EE; fill: none; stroke-width: 1.9; stroke-linecap: round; stroke-linejoin: round; }
[data-testid="stMainBlockContainer"] .hero-banner .hero-subtitle { color: #E6F0F8 !important; font-size: .92rem !important; line-height: 1.45 !important; margin-top: 8px !important; }
@media (max-width: 900px) { [data-testid="stMainBlockContainer"] .hero-banner .hero-content { max-width: 80% !important; } [data-testid="stMainBlockContainer"] .hero-banner .hero-title { font-size: 1.3rem !important; } }
/* Sidebar collapse / expand: grey arrow only, no box. */
button[data-testid="stExpandSidebarButton"],
[data-testid="stSidebarCollapseButton"] button,
[data-testid="stSidebarExpandButton"] button,
[data-testid="stSidebarCollapsedControl"] button,
button[aria-label*="sidebar" i],
button[title*="sidebar" i] {
    background: transparent !important; border: 0 !important; box-shadow: none !important;
    border-radius: 0 !important; color: #8A97A8 !important;
    width: 32px !important; height: 32px !important; min-width: 32px !important; min-height: 32px !important;
}
button[data-testid="stExpandSidebarButton"] *,
[data-testid="stSidebarCollapseButton"] button *,
[data-testid="stSidebarExpandButton"] button *,
[data-testid="stSidebarCollapsedControl"] button *,
button[aria-label*="sidebar" i] *, button[title*="sidebar" i] * { color: #8A97A8 !important; }
button[data-testid="stExpandSidebarButton"] svg, button[data-testid="stExpandSidebarButton"] svg *,
[data-testid="stSidebarCollapseButton"] button svg, [data-testid="stSidebarCollapseButton"] button svg *,
[data-testid="stSidebarExpandButton"] button svg, [data-testid="stSidebarExpandButton"] button svg *,
[data-testid="stSidebarCollapsedControl"] button svg, [data-testid="stSidebarCollapsedControl"] button svg * { stroke: #8A97A8 !important; fill: none !important; }
button[data-testid="stExpandSidebarButton"]:hover, [data-testid="stSidebarCollapseButton"] button:hover,
button[aria-label*="sidebar" i]:hover { background: transparent !important; }
button[data-testid="stExpandSidebarButton"]:hover *, [data-testid="stSidebarCollapseButton"] button:hover *,
button[aria-label*="sidebar" i]:hover * { color: #C2CCD9 !important; }
/* Sidebar collapsed: give the expand arrow its own row above the banner instead of sitting on the banner's corner. */
.stApp:has(button[data-testid="stExpandSidebarButton"]) [data-testid="stMainBlockContainer"],
.stApp:has([data-testid="stSidebarCollapsedControl"]) [data-testid="stMainBlockContainer"] {
    padding-top: 3.6rem !important;
}
button[data-testid="stExpandSidebarButton"],
[data-testid="stSidebarCollapsedControl"] button {
    background: #FFFFFF !important; border: 1px solid #D3DFEA !important; border-radius: 10px !important;
    box-shadow: 0 1px 4px rgba(8,36,66,.12) !important;
    width: 34px !important; height: 34px !important; min-width: 34px !important; min-height: 34px !important;
    display: flex !important; align-items: center !important; justify-content: center !important;
}
[data-testid="stSidebarCollapsedControl"] {
    top: 10px !important; left: 14px !important; width: 34px !important; height: 34px !important;
    min-width: 34px !important; min-height: 34px !important;
}
button[data-testid="stExpandSidebarButton"] *,
[data-testid="stSidebarCollapsedControl"] button *,
button[data-testid="stExpandSidebarButton"] svg, button[data-testid="stExpandSidebarButton"] svg *,
[data-testid="stSidebarCollapsedControl"] button svg, [data-testid="stSidebarCollapsedControl"] button svg * {
    color: #0A3560 !important; stroke: #0A3560 !important; fill: none !important;
}
button[data-testid="stExpandSidebarButton"]:hover,
[data-testid="stSidebarCollapsedControl"] button:hover { background: #EAF2F9 !important; border-color: #B7CBDD !important; }
/* KPI cards: show the whole value (no "..."); long values wrap onto a second line and the font scales with the screen. */
[data-testid="stMetric"], [data-testid="stMetric"] > div { min-width: 0 !important; overflow: visible !important; }
[data-testid="stMetricValue"], [data-testid="stMetricValue"] div {
    white-space: normal !important; overflow: visible !important; text-overflow: clip !important;
    overflow-wrap: break-word !important; word-break: normal !important; max-width: 100% !important;
    font-size: clamp(1rem, 1.3vw, 1.45rem) !important; line-height: 1.2 !important;
}
/* Less empty space between the sidebar and the page content. */
.stApp [data-testid="stMain"] [data-testid="stMainBlockContainer"],
.stApp [data-testid="stMain"] .block-container,
.stApp section.main .block-container {
    padding-left: 0.5rem !important; padding-right: 1rem !important;
}
.stApp [data-testid="stMain"] [data-testid="stMainBlockContainer"] div.hero-banner { margin-left: 0 !important; }
/* Sidebar collapse arrow stays attached to the sidebar edge when the sidebar is resized. */
[data-testid="stSidebar"] [data-testid="stSidebarHeader"] {
    position: sticky !important; top: 0 !important; z-index: 1000 !important;
    background: transparent !important; pointer-events: none !important;
}
[data-testid="stSidebar"] [data-testid="stSidebarCollapseButton"],
[data-testid="stSidebar"] [data-testid="stSidebarCollapseButton"] button { pointer-events: auto !important; }
[data-testid="stSidebar"] [data-testid="stSidebarCollapseButton"] {
    position: absolute !important; left: auto !important; right: 10px !important; top: 7px !important;
}
/* One look everywhere: Inter font and the teal action buttons, also inside popups and on new pages. */
.stApp :is(button, input, textarea, select, label, h1, h2, h3, h4, p),
[data-testid="stDialog"] :is(button, input, textarea, select, label, h1, h2, h3, h4, p) {
    font-family: Inter, "Segoe UI", Arial, sans-serif !important;
}
.stApp [data-testid="stMain"] button[kind="primary"],
.stApp [data-testid="stMain"] [data-testid="stBaseButton-primary"],
.stApp [data-testid="stMain"] [data-testid="stBaseLinkButton-primary"],
[data-testid="stDialog"] button[kind="primary"],
[data-testid="stDialog"] [data-testid="stBaseButton-primary"] {
    background: linear-gradient(90deg,#0AA6BD,#0794B5) !important; border: 1px solid #27C3D4 !important;
    color: #FFFFFF !important; font-weight: 600 !important; border-radius: 8px !important; box-shadow: none !important;
}
.stApp [data-testid="stMain"] button[kind="primary"]:hover,
[data-testid="stDialog"] button[kind="primary"]:hover { filter: brightness(1.08); border-color: #7BE0EC !important; }
.stApp [data-testid="stMain"] button[kind="primary"] p, [data-testid="stDialog"] button[kind="primary"] p,
.stApp [data-testid="stMain"] [data-testid="stBaseLinkButton-primary"] p { color: #FFFFFF !important; }
.stApp [data-testid="stMain"] button[kind="secondary"], [data-testid="stDialog"] button[kind="secondary"] {
    border-radius: 8px !important; border-color: #C9D6E3 !important; color: #0A3560 !important; font-weight: 600 !important;
}
[data-testid="stDialog"] [role="dialog"] { border-radius: 14px !important; }
[data-testid="stDialog"] [role="dialog"] h2 { color: #0A3560 !important; font-weight: 800 !important; }
/* Panel title, Save and Close stay pinned below the top bar while a long edit form or a bill PDF scrolls. */
div:has(> [class*="st-key-e360sticky"]) {
    position: sticky !important; top: 3.5rem; z-index: 40; background: #FFFFFF;
    border-bottom: 1px solid #D5DEE8; padding: 0.35rem 0 0.3rem; margin-bottom: 0.4rem;
}
[class*="st-key-e360sticky"] [data-testid="stHorizontalBlock"] { align-items: center; }
/* Compact Save / Close buttons, pushed to the right of the pinned bar. */
[class*="st-key-e360sticky"] [data-testid="stHorizontalBlock"] { gap: 0.4rem !important; flex-wrap: nowrap !important; }
[class*="st-key-e360sticky"] .bill-panel-title { white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
[class*="st-key-e360sticky"] [data-testid="stColumn"]:first-child { flex: 1 1 auto !important; min-width: 0 !important; }
[class*="st-key-e360sticky"] [data-testid="stColumn"]:not(:first-child) { flex: 0 0 auto !important; width: auto !important; min-width: 0 !important; }
[class*="st-key-e360sticky"] button { min-height: 1.9rem !important; height: 1.9rem !important; padding: 0 0.8rem !important; font-size: 12.5px !important; width: auto !important; }
[class*="st-key-e360sticky"] button p { font-size: 12.5px !important; margin: 0 !important; }
/* Inside a wide table the panel scrolls within the table box, so pin to the top of that box. */
[class*="st-key-bill_table_"][class*="_wide"] div:has(> [class*="st-key-e360sticky"]) { top: 0; }
/* Refresh button: readable on the dark sidebar. */
.st-key-refresh_all_data button {
    background: rgba(255,255,255,.10) !important; color: #F4F8FC !important;
    border: 1px solid rgba(255,255,255,.35) !important; border-radius: 8px !important; box-shadow: none !important;
}
.st-key-refresh_all_data button *, .st-key-refresh_all_data button p { color: #F4F8FC !important; }
.st-key-refresh_all_data button:hover { background: #0E9BB0 !important; border-color: #0E9BB0 !important; }
/* Section headings stand out on every page. */
.stApp [data-testid="stMain"] [data-testid="stHeading"] h2,
.stApp [data-testid="stMain"] [data-testid="stHeading"] h3,
.stApp [data-testid="stMain"] [data-testid="stMarkdownContainer"] h2,
.stApp [data-testid="stMain"] [data-testid="stMarkdownContainer"] h3 {
    color: #0A3560 !important; font-weight: 800 !important; font-size: 1.15rem !important;
    border-left: 4px solid #22D3EE; padding: 2px 0 2px 10px !important; margin: 0.4rem 0 0.2rem !important;
    background: linear-gradient(90deg, rgba(34,211,238,.12), rgba(34,211,238,0) 55%); border-radius: 2px;
}
/* Even spacing between every row of cards and charts. */
.stApp [data-testid="stMain"] [data-testid="stHorizontalBlock"] { gap: 1rem !important; }
.stApp [data-testid="stMain"] [data-testid="stMainBlockContainer"] > [data-testid="stVerticalBlock"] { gap: 1rem !important; }
.stApp [data-testid="stMain"] [data-testid="stPlotlyChart"] { background: #FFFFFF; border: 1px solid #DCE6EF; border-radius: 13px; padding: 4px 8px; box-sizing: border-box; }
/* KPI row with multi-unit values: equal-height cards, one unit per line, nothing clipped. */
.kpi-grid { display: grid; grid-template-columns: repeat(var(--kpi-cols, 6), minmax(0, 1fr)); gap: 1rem; align-items: stretch; margin-bottom: 14px; }
.kpi-card { background: #FFFFFF; border: 1px solid #DCE6EF; border-radius: 13px; padding: 12px 14px; box-shadow: 0 3px 12px rgba(22,55,82,.045); min-width: 0; }
.kpi-label { font-size: 0.78rem; font-weight: 600; color: #3A4756; line-height: 1.3; margin-bottom: 4px; display: flex; align-items: center; gap: 6px; }
.kpi-help { display: inline-flex; align-items: center; justify-content: center; width: 14px; height: 14px; border: 1px solid #8A97A8; border-radius: 50%; font-size: 0.6rem; color: #8A97A8; cursor: help; }
.kpi-line { font-size: clamp(1rem, 1.3vw, 1.45rem); font-weight: 700; color: #1B2A3A; line-height: 1.3; white-space: nowrap; font-variant-numeric: tabular-nums; }
@media (max-width: 1100px) { .kpi-grid { grid-template-columns: repeat(3, minmax(0, 1fr)); } }
</style>"""


_HERO_ICONS = {
    "Executive Dashboard": '<rect x="3" y="3" width="7" height="9" rx="1"/><rect x="14" y="3" width="7" height="5" rx="1"/><rect x="14" y="12" width="7" height="9" rx="1"/><rect x="3" y="16" width="7" height="5" rx="1"/>',
    "Property Energy Management": '<path d="M3 10.5 12 3l9 7.5"/><path d="M5 9.5V21h14V9.5"/><path d="M9.5 21v-6h5v6"/>',
    "Energy Compliance": '<path d="M12 3 4 6v6c0 5 3.5 8 8 9 4.5-1 8-4 8-9V6l-8-3z"/><path d="m9 12 2 2 4-4"/>',
    "Budgets / Savings": '<circle cx="12" cy="12" r="9"/><path d="M14.5 9.2c-.4-.8-1.300-1.200-2.500-1.200-1.500 0-2.500.7-2.500 1.800 0 2.400 5 1.200 5 3.600 0 1.100-1.100 1.800-2.500 1.800-1.200 0-2.100-.4-2.500-1.200M12 6.500v1.500M12 16v1.500"/>',
    "Contract Portfolio": '<path d="M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8z"/><path d="M14 3v5h5"/><path d="M9 13h6M9 17h6"/>',
    "Power BI": '<rect x="4" y="12" width="4" height="8" rx="1"/><rect x="10" y="7" width="4" height="13" rx="1"/><rect x="16" y="3" width="4" height="17" rx="1"/>',
    "Databricks": '<rect x="4" y="12" width="4" height="8" rx="1"/><rect x="10" y="7" width="4" height="13" rx="1"/><rect x="16" y="3" width="4" height="17" rx="1"/>',
    "Benchmarking": '<path d="M5 20V10M12 20V4M19 20v-7"/><path d="M3 20h18"/>',
    "Service Confirmations": '<circle cx="12" cy="12" r="9"/><path d="M8 12.5l2.7 2.7L16 9.5"/>',
    "Bill Import": '<path d="M12 16V4M7 9l5-5 5 5"/><path d="M4 16v3a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-3"/>',
    "Energy Generation": '<path d="M13 2 4 14h7l-1 8 9-12h-7l1-8z"/>',
    "Transmission & Distribution": '<path d="M12 2v6M6 8h12M8 8l-3 14M16 8l3 14M9 14h6"/>',
    "Energy Consumption": '<path d="M4 20V10"/><path d="M10 20V4"/><path d="M16 20v-7"/><path d="M22 20H2"/>',
    "Asset Management": '<path d="M14.700 6.300a4 4 0 0 0-5 5L3 18l3 3 6.700-6.700a4 4 0 0 0 5-5l-2.500 2.500-2.400-.6-.6-2.400z"/>',
    "Forecasting & Analytics": '<path d="M3 17l6-6 4 4 8-8"/><path d="M15 7h6v6"/>',
    "Sustainability": '<path d="M5 19c0-9 5-14 15-15 0 10-5 15-14 15"/><path d="M5 19c3-5 6-8 10-10"/>',
    "Energy Cost & Trading": '<circle cx="12" cy="12" r="9"/><path d="M14.500 9.200c-.4-.8-1.300-1.200-2.500-1.200-1.500 0-2.500.7-2.500 1.800 0 2.400 5 1.200 5 3.600 0 1.100-1.100 1.800-2.500 1.800-1.200 0-2.100-.4-2.500-1.200M12 6.500v1.500M12 16v1.500"/>',
    "Geographical Analysis": '<path d="M12 21s7-6 7-11a7 7 0 0 0-14 0c0 5 7 11 7 11z"/><circle cx="12" cy="10" r="2.500"/>',
    "Reports & Insights": '<path d="M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8z"/><path d="M14 3v5h5"/><path d="M9 13h6M9 17h6"/>',
}


@st.cache_resource(show_spinner=False)
def _hero_image_css():
    """Header photo shipped with the app (assets/hero_energy.jpg), inlined once so it never depends on an external site."""
    import base64
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets", "hero_energy.jpg")
    try:
        with open(path, "rb") as fh:
            data = base64.b64encode(fh.read()).decode("ascii")
        return f"<style>:root {{ --hero-img: url('data:image/jpeg;base64,{data}'); }}</style>"
    except OSError:
        return ""


def render_hero(page):
    page_subtitles = {
        "Executive Dashboard": "United States energy generation, consumption, grid, asset and sustainability performance.",
        "Energy Generation": "Monitor power generation, plant output and energy-source performance across the United States.",
        "Transmission & Distribution": "Track grid performance, transmission reliability and distribution availability across the United States.",
        "Energy Consumption": "Analyze energy demand, consumption patterns and usage trends across the United States.",
        "Property Energy Management": "Explore property-level energy usage, meters, utility accounts, suppliers, rates, contracts and procurement.",
        "Energy Compliance": "Track property energy, water and emissions performance against applicable building benchmarking and performance requirements.",
        "Budgets / Savings": "Compare approved property energy budgets with actual costs and monitor planned and realized savings initiatives.",
        "Contract Portfolio": "Complete contract register across all properties and meters, with duration and expiry monitoring.",
        "Power BI": "Interactive Energy 360 Power BI report.",
        "Databricks": "Energy 360 Databricks dashboard.",
        "Benchmarking": "Compare properties on energy, cost and emissions per square foot, against the portfolio median and last year.",
        "Service Confirmations": "Which properties have confirmed your services, which are pending, and which have not been approached.",
        "Bill Import": "Pick a Databricks folder and every bill PDF in it is filed under its property, account, meter and commodity.",
        "Asset Management": "Monitor energy assets, operational health, performance and maintenance indicators.",
        "Forecasting & Analytics": "Explore energy trends, historical performance and analytical insights for better planning.",
        "Sustainability": "Track carbon emissions, clean energy contribution and sustainability performance.",
        "Energy Cost & Trading": "Review energy costs, revenue and trading performance in US dollars.",
        "Geographical Analysis": "Explore energy generation and infrastructure performance across US states.",
        "Reports & Insights": "Review energy performance summaries, detailed records and business insights.",
    }
    subtitle = page_subtitles.get(page, page_subtitles["Executive Dashboard"])
    st.markdown(
        _HERO_FINAL_CSS + _hero_image_css() +
        f'<div class="hero-banner"><div class="hero-content">'
        f'<div class="hero-title"><svg class="hero-icon" viewBox="0 0 24 24" aria-hidden="true">{_HERO_ICONS.get(page, _HERO_ICONS["Executive Dashboard"])}</svg><span>{page}</span></div>'
        f'<div class="hero-subtitle">{subtitle}</div>'
        f'</div></div>',
        unsafe_allow_html=True,
    )


def _nice_ticks(low, high, count=5):
    if not np.isfinite(low) or not np.isfinite(high):
        return []
    if high <= low:
        return [low]
    raw = (high - low) / (count - 1)
    magnitude = 10 ** np.floor(np.log10(raw))
    step = next(m * magnitude for m in (1, 2, 2.5, 5, 10) if m * magnitude >= raw)
    start = np.floor(low / step) * step
    return [float(v) for v in np.arange(start, high + step * 0.999, step)]


def _k_label(value):
    magnitude = abs(value)
    if magnitude >= 1e6:
        text, suffix = f"{value / 1e6:,.2f}", "M"
    elif magnitude >= 1e3:
        text, suffix = f"{value / 1e3:,.2f}", "K"
    else:
        text, suffix = f"{value:,.2f}", ""
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return text + suffix


def format_plotly_numbers(fig):
    """Display chart axes in K/M with round, evenly spaced ticks that cover the whole axis."""
    def _axis_ticks(values, include_zero=False, high_override=None):
        arr = np.asarray(values, dtype=float).ravel()
        arr = arr[np.isfinite(arr)]
        if arr.size == 0:
            return None, None
        low, high = float(arr.min()), float(arr.max())
        if high_override is not None:
            high = max(high, high_override)
        if include_zero:
            low = min(low, 0.0)
            high = max(high, 0.0)
        ticks = _nice_ticks(low, high)
        if not ticks:
            return None, None
        return ticks, [_k_label(v) for v in ticks]

    stacked = getattr(fig.layout, "barmode", None) in (None, "relative", "stack")
    for axis_name, attr, other in (("xaxis", "x", "y"), ("yaxis", "y", "x")):
        values = []
        has_bar = False
        stack_totals = {}
        for trace in fig.data:
            raw = getattr(trace, attr, None)
            if raw is None:
                continue
            try:
                numeric = np.asarray(raw, dtype=float).ravel()
            except (TypeError, ValueError):
                continue
            values.extend(numeric.tolist())
            if getattr(trace, "type", "") == "bar" and getattr(trace, "orientation", None) == ("h" if attr == "x" else None) or \
               (getattr(trace, "type", "") == "bar" and attr == "y" and getattr(trace, "orientation", None) in (None, "v")):
                has_bar = True
                if stacked:
                    keys = getattr(trace, other, None)
                    if keys is not None and len(keys) == len(numeric):
                        for k, v in zip(list(keys), numeric.tolist()):
                            if np.isfinite(v) and v > 0:
                                stack_totals[k] = stack_totals.get(k, 0.0) + v
        tickvals, ticktext = _axis_ticks(values, include_zero=has_bar,
                                         high_override=max(stack_totals.values()) if stack_totals else None)
        if tickvals:
            fig.update_layout(**{axis_name: dict(tickmode="array", tickvals=tickvals, ticktext=ticktext)})

    for trace in fig.data:
        if getattr(trace, "marker", None) is not None:
            try:
                raw_color = trace.marker.color
                if raw_color is not None and not isinstance(raw_color, str):
                    tickvals, ticktext = _axis_ticks(raw_color)
                    if tickvals:
                        trace.marker.colorbar = dict(tickmode="array", tickvals=tickvals, ticktext=ticktext)
            except (TypeError, ValueError, AttributeError):
                pass
        template = getattr(trace, "hovertemplate", None)
        if isinstance(template, str):
            trace.hovertemplate = template.replace("%{y}", "%{y:,.2f}").replace(
                "%{z}", "%{z:,.2f}"
            ).replace("%{marker.color}", "%{marker.color:,.2f}").replace(
                "%{value}", "%{value:,.2f}"
            )
        if getattr(trace, "type", None) == "pie":
            trace.texttemplate = "%{percent:.2%}"
    return fig
    for trace in fig.data:
        if getattr(trace, "marker", None) is not None:
            try:
                trace.marker.colorbar = dict(
                    tickformat=",.2f", exponentformat="none", showexponent="none"
                )
            except (ValueError, AttributeError):
                pass
        template = getattr(trace, "hovertemplate", None)
        if isinstance(template, str):
            template = template.replace("%{y}", "%{y:,.2f}")
            template = template.replace("%{z}", "%{z:,.2f}")
            template = template.replace("%{marker.color}", "%{marker.color:,.2f}")
            template = template.replace("%{value}", "%{value:,.2f}")
            trace.hovertemplate = template
        if getattr(trace, "type", None) == "pie":
            trace.texttemplate = "%{percent:.2%}"
    return fig


def plotly_drilldown(fig, detail_df, key, detail_title, detail_column=None):
    """Clickable Plotly selection with matching underlying rows and CSV export."""
    format_plotly_numbers(fig)
    if detail_df is None or detail_df.empty:
        st.plotly_chart(fig, use_container_width=True, key=key)
        return
    try:
        event = st.plotly_chart(fig, use_container_width=True, key=key,
                                on_select="rerun", selection_mode="points")
        points = event.selection.points if event and hasattr(event, "selection") else []
    except TypeError:
        st.plotly_chart(fig, use_container_width=True, key=key)
        st.caption("Chart drill-through requires Streamlit 1.40 or newer.")
        return
    selected = []
    for point in points:
        custom = point.get("customdata")
        if hasattr(custom, "tolist"):
            custom = custom.tolist()
        value = custom[0] if isinstance(custom, (list, tuple)) and custom else custom
        if value is not None:
            selected.append(str(value))
    if selected and detail_column and detail_column in detail_df.columns:
        matched = detail_df[detail_df[detail_column].astype(str).isin(set(selected))]
        with st.expander(f"Drill-through: {detail_title} ({len(matched):,} records)", expanded=True):
            float_formats = {col: "{:,.2f}" for col in matched.select_dtypes(include=["number"]).columns}
            st.dataframe(matched.style.format(float_formats, na_rep="—"), use_container_width=True, hide_index=True)
            st.download_button(f"Download {detail_title} detail",
                matched.to_csv(index=False).encode("utf-8"),
                file_name=f"energy360_{key}_detail.csv", mime="text/csv",
                key=f"{key}_download")


def render_filter_bar():
    try:
        min_d, max_d = date_bounds()
    except Exception:
        min_d, max_d = None, None
    try:
        states = data_client().state_names()
    except Exception:
        states = []

    if "energy_date_range" not in st.session_state and min_d and max_d:
        st.session_state["energy_date_range"] = (min_d, max_d)
    if "energy_state_filter" not in st.session_state:
        st.session_state["energy_state_filter"] = "All US"

    st.markdown('<div class="filter-bar">', unsafe_allow_html=True)
    cols = st.columns([1.35, 1.9, 1.35, 1.45, .45])
    with cols[0]:
        st.markdown('<div class="filter-heading">⚲ &nbsp; Dashboard filters</div>', unsafe_allow_html=True)
    with cols[1]:
        st.caption("Date range")
        if min_d and max_d:
            selected_range = st.date_input(
                "Date range",
                value=st.session_state["energy_date_range"],
                min_value=min_d,
                max_value=max_d,
                label_visibility="collapsed",
                key="energy_date_picker",
            )
            if isinstance(selected_range, (tuple, list)) and len(selected_range) == 2:
                start_d, end_d = selected_range
            else:
                start_d, end_d = min_d, max_d
        else:
            start_d, end_d = None, None
            st.caption("Date range unavailable")
    with cols[2]:
        st.caption("State")
        state = st.selectbox(
            "State",
            ["All US"] + states,
            index=(["All US"] + states).index(st.session_state["energy_state_filter"])
                if st.session_state["energy_state_filter"] in (["All US"] + states) else 0,
            label_visibility="collapsed",
            key="energy_state_picker",
        )
    with cols[3]:
        st.caption("Apply filters")
        if st.button("⌕  Apply Filters", type="primary", use_container_width=True):
            st.session_state["energy_date_range"] = (start_d, end_d) if start_d and end_d else None
            st.session_state["energy_state_filter"] = state
            st.rerun()
    with cols[4]:
        st.caption(" ")
        if st.button("↻", help="Refresh data", use_container_width=True):
            st.cache_data.clear()
            st.rerun()
    st.markdown('</div>', unsafe_allow_html=True)

    applied_range = st.session_state.get("energy_date_range")
    if applied_range and len(applied_range) == 2:
        start_d, end_d = applied_range
    applied_state = st.session_state.get("energy_state_filter", "All US")
    return start_d, end_d, applied_state

def _horizontal_property_bars(long_df, title_axis, key):
    """Grouped horizontal bars, one row per property, so long property names stay readable with many properties."""
    order = (long_df.groupby("property_name")["Amount"].max().sort_values(ascending=True).index.tolist())
    n = max(len(order), 1)
    fig = px.bar(long_df, y="property_name", x="Amount", color="Measure", barmode="group", orientation="h",
                 category_orders={"property_name": order},
                 color_discrete_sequence=["#0B5FA5", "#8CC4F0"],
                 labels={"property_name": "", "Amount": title_axis})
    fig.update_layout(height=min(max(330, 34 * n + 90), 900), margin=dict(l=8, r=12, t=8, b=8), paper_bgcolor="white",
                      plot_bgcolor="white", legend_title_text="", legend=dict(orientation="h", yanchor="bottom", y=1.0, x=0))
    fig.update_xaxes(tickprefix="$", tickformat="~s", gridcolor="#E7EEF4", title=title_axis, rangemode="tozero")
    fig.update_yaxes(automargin=True, title="")
    fig.update_traces(hovertemplate="%{y}<br>%{fullData.name}: $%{x:,.0f}<extra></extra>")
    st.plotly_chart(fig, use_container_width=True, key=key)


def render_dashboard(start_d, end_d, state):
    """Executive portfolio view sourced only from the four property modules."""
    try:
        properties = get_property_list()
        if properties.empty:
            st.warning("No properties were found in dim_property.")
            return

        property_ids = properties["property_id"].astype(str).tolist()
        property_names = dict(zip(properties["property_id"].astype(str), properties["property_name"].astype(str)))
        labels = ["All Properties"] + property_ids
        def property_label(pid):
            if pid == "All Properties":
                return pid
            row = properties.loc[properties["property_id"].astype(str) == str(pid)].iloc[0]
            place = ", ".join(str(v) for v in [row.get("city"), row.get("state_code")]
                              if pd.notna(v) and str(v).strip())
            return f"{row.get('property_name', pid)} | {place}"

        f1, f2 = st.columns([1, 2])
        with f1:
            selected_year = st.selectbox(
                "Fiscal Year", ["All"] + list(range(pd.Timestamp.now().year, pd.Timestamp.now().year - 5, -1)),
                key="exec_fiscal_year"
            )
        with f2:
            selected_property = st.selectbox(
                "Property", labels, index=0, format_func=property_label,
                key="exec_property_filter"
            )
        selected_ids = property_ids if selected_property == "All Properties" else [selected_property]

        # Property Energy Management: collect usage at the selected property grain.
        energy_frames = []
        for pid in selected_ids:
            frame = get_property_energy(pid)
            if frame is not None and not frame.empty:
                frame = frame.copy()
                frame["property_id"] = pid
                frame["property_name"] = property_names.get(pid, pid)
                energy_frames.append(frame)
        energy = pd.concat(energy_frames, ignore_index=True) if energy_frames else pd.DataFrame()
        if not energy.empty:
            for col in ["usage_quantity", "cost_amount", "emissions_kg_co2e"]:
                energy[col] = pd.to_numeric(energy[col], errors="coerce").fillna(0)
            energy["period_start_date"] = pd.to_datetime(energy["period_start_date"], errors="coerce")
            if selected_year != "All":
                energy = energy[energy["period_start_date"].dt.year == int(selected_year)]

        # Budgets / Savings and Contract Portfolio.
        budgets = data_client().property_budget_portfolio_data()
        savings = data_client().property_savings_portfolio_data()
        contracts = get_all_contracts()
        if not budgets.empty:
            budgets = budgets[budgets["property_id"].astype(str).isin(selected_ids)].copy()
            if selected_year != "All":
                budgets = budgets[pd.to_numeric(budgets["fiscal_year"], errors="coerce") == int(selected_year)]
        if not savings.empty:
            savings = savings[savings["property_id"].astype(str).isin(selected_ids)].copy()
        if contracts is not None and not contracts.empty:
            contracts = contracts[contracts["property_name"].isin([property_names.get(pid, pid) for pid in selected_ids])].copy()
            # A contract linked to a property and to its meters appears once per link; show it once per property.
            contracts = (contracts.sort_values("days_remaining", na_position="last")
                         .drop_duplicates(["property_name", "contract_id"]).copy())

        # Energy Compliance: obligations and reports are property-specific.
        obligation_frames, report_frames = [], []
        for pid in selected_ids:
            obligations = get_property_obligations(pid)
            reports = get_property_reports(pid)
            if obligations is not None and not obligations.empty:
                obligations = obligations.copy()
                obligations["property_id"] = pid
                obligations["property_name"] = property_names.get(pid, pid)
                obligation_frames.append(obligations)
            if reports is not None and not reports.empty:
                reports = reports.copy()
                reports["property_id"] = pid
                reports["property_name"] = property_names.get(pid, pid)
                report_frames.append(reports)
        obligations = pd.concat(obligation_frames, ignore_index=True) if obligation_frames else pd.DataFrame()
        reports = pd.concat(report_frames, ignore_index=True) if report_frames else pd.DataFrame()

    except DataAccessError as exc:
        st.error("Could not load the four property modules for the Executive Dashboard.")
        st.code(str(exc))
        return

    # Portfolio KPI calculations.
    water_mask = energy["commodity_name"].astype(str).str.contains("water", case=False, na=False) if not energy.empty else pd.Series(dtype=bool)
    def usage_by_unit(frame):
        if frame.empty:
            return "No records"
        unit_col = "usage_unit" if "usage_unit" in frame.columns else None
        if not unit_col:
            return f"{len(frame):,} records"
        grouped = (frame.assign(_unit=frame[unit_col].fillna("Unit not specified").astype(str))
                   .groupby("_unit")["usage_quantity"].sum().sort_values(ascending=False))
        parts = [f"{value:,.0f} {unit}" for unit, value in grouped.items()]
        return " · ".join(parts)
    energy_usage_display = usage_by_unit(energy.loc[~water_mask] if not energy.empty else energy)
    water_usage_display = usage_by_unit(energy.loc[water_mask] if not energy.empty else energy)
    energy_cost = float(energy["cost_amount"].sum()) if not energy.empty else 0.0
    emissions_tonnes = float(energy["emissions_kg_co2e"].sum()) / 1000 if not energy.empty else 0.0
    realized_savings = float(pd.to_numeric(savings.get("realized_savings_amount", pd.Series(dtype=float)), errors="coerce").fillna(0).sum()) if not savings.empty else 0.0
    target_savings = float(pd.to_numeric(savings.get("target_savings_amount", pd.Series(dtype=float)), errors="coerce").fillna(0).sum()) if not savings.empty else 0.0
    approved_budgets = budgets[budgets["approval_status"].astype(str).str.lower().eq("approved")] if not budgets.empty else pd.DataFrame()
    approved_budget = float(pd.to_numeric(approved_budgets.get("budget_amount", pd.Series(dtype=float)), errors="coerce").fillna(0).sum()) if not approved_budgets.empty else 0.0
    active_property_count = len(selected_ids)

    cards = [
        ("Energy Consumption", energy_usage_display, "Non-water energy usage, shown by native commodity unit"),
        ("Water Usage", water_usage_display, "Recorded water volume, shown by native unit"),
        ("Energy Cost", fmt_usd(energy_cost), "From property energy records"),
        ("Carbon Emissions", f"{emissions_tonnes:,.2f} tCO₂e", "Converted from kg CO₂e"),
        ("Realized Savings", fmt_usd(realized_savings), f"Target: {fmt_usd(target_savings)}"),
        ("Approved Budget", fmt_usd(approved_budget), "Approved budgets only"),
    ]
    metric_row([(label, value, note) for label, value, note in cards])

    st.markdown("### Energy Performance")
    c1, c2 = st.columns(2)
    with c1:
        st.markdown("**Monthly Energy Consumption by Commodity**")
        if not energy.empty:
            trend = energy.dropna(subset=["period_start_date"]).copy()
            trend["Month"] = trend["period_start_date"].dt.to_period("M").dt.to_timestamp()
            trend = trend.loc[~trend["commodity_name"].astype(str).str.contains("water", case=False, na=False)]
            trend["series"] = trend["commodity_name"].fillna("Unclassified").astype(str) + " (" + trend["usage_unit"].fillna("unit").astype(str) + ")"
            trend = trend.groupby(["Month", "series"], as_index=False)["usage_quantity"].sum()
            if not trend.empty:
                fig = px.line(trend, x="Month", y="usage_quantity", color="series", markers=True,
                              labels={"usage_quantity":"Usage (commodity-specific unit)","Month":"Month","series":"Commodity / Unit"})
                fig.update_layout(height=330, margin=dict(l=8,r=8,t=20,b=8), paper_bgcolor="white", plot_bgcolor="white", legend_title_text="")
                fig.update_yaxes(gridcolor="#E7EEF4")
                fig.update_xaxes(tickformat="%b %Y")
                st.plotly_chart(fig, use_container_width=True, key="exec_energy_monthly")
            else:
                st.info("No monthly energy consumption records for the selected filters.")
        else:
            st.info("No property energy records for the selected filters.")
    with c2:
        st.markdown("**Monthly Energy Cost**")
        if not energy.empty:
            cost_trend = energy.dropna(subset=["period_start_date"]).copy()
            cost_trend["Month"] = cost_trend["period_start_date"].dt.to_period("M").dt.to_timestamp()
            cost_trend = cost_trend.groupby("Month", as_index=False)["cost_amount"].sum()
            if not cost_trend.empty:
                fig = px.line(cost_trend, x="Month", y="cost_amount", markers=True,
                              labels={"cost_amount":"Energy Cost (USD)","Month":"Month"})
                fig.update_layout(height=330, margin=dict(l=8,r=8,t=20,b=8), paper_bgcolor="white", plot_bgcolor="white")
                fig.update_yaxes(gridcolor="#E7EEF4", tickprefix="$")
                fig.update_xaxes(tickformat="%b %Y")
                st.plotly_chart(fig, use_container_width=True, key="exec_cost_monthly")
            else:
                st.info("No monthly energy cost records for the selected filters.")
        else:
            st.info("No energy cost records for the selected filters.")

    st.markdown("### Budget & Savings Performance")
    b1, b2 = st.columns(2)
    with b1:
        st.markdown("**Approved Budget vs Actual Energy Cost by Property**")
        if not approved_budgets.empty:
            budget_chart = approved_budgets.groupby("property_name", as_index=False)["budget_amount"].sum()
            if not energy.empty:
                actual_chart = energy.groupby("property_name", as_index=False)["cost_amount"].sum()
                budget_chart = budget_chart.merge(actual_chart, on="property_name", how="outer").fillna(0)
            else:
                budget_chart["cost_amount"] = 0
            long = budget_chart.melt(id_vars="property_name", value_vars=["budget_amount","cost_amount"], var_name="Measure", value_name="Amount")
            long["Measure"] = long["Measure"].map({"budget_amount":"Approved Budget","cost_amount":"Actual Energy Cost"})
            _horizontal_property_bars(long, "Amount (USD)", "exec_budget_actual")
        else:
            st.info("No approved budget records for the selected filters.")
    with b2:
        st.markdown("**Target vs Realized Savings by Property**")
        if not savings.empty:
            save_chart = savings.groupby("property_name", as_index=False)[["target_savings_amount","realized_savings_amount"]].sum()
            long = save_chart.melt(id_vars="property_name", var_name="Measure", value_name="Amount")
            long["Measure"] = long["Measure"].map({"target_savings_amount":"Target Savings","realized_savings_amount":"Realized Savings"})
            _horizontal_property_bars(long, "Savings (USD)", "exec_savings_comparison")
        else:
            st.info("No savings initiatives for the selected filters.")

    st.markdown("### Compliance Overview")
    if not obligations.empty:
        status = obligations["compliance_status"].fillna("Not Reported").astype(str).str.strip().str.lower()
        noncompliant_mask = status.str.contains(r"non[ -]?compliant|overdue|violation|failed|not compliant", regex=True)
        compliant_mask = status.isin(["compliant", "in compliance", "passed"]) & ~noncompliant_mask
        compliant_count = int(compliant_mask.sum())
        noncompliant_count = int(noncompliant_mask.sum())
        other_count = max(len(status) - compliant_count - noncompliant_count, 0)
        compliance_summary = pd.DataFrame({
            "Status": ["Compliant", "Non-Compliant / Overdue", "Other / Pending"],
            "Obligations": [compliant_count, noncompliant_count, other_count],
        })

        # Full-width KPI row avoids leaving a large unused block beside two cards.
        metric_row([
            ("Total Obligations", f"{len(obligations):,}", "All configured compliance obligations"),
            ("Compliant", f"{compliant_count:,}", "Reported compliant or passed"),
            ("Non-Compliant / Overdue", f"{noncompliant_count:,}", "Reported violations, failures or overdue items"),
            ("Other / Pending", f"{other_count:,}", "Pending or unreported status"),
        ])

        compliance_left, compliance_right = st.columns([1.15, 1.85], gap="medium")
        with compliance_left:
            st.markdown("**Reporting activity & readiness**")
            report_count = len(reports) if reports is not None else 0
            reported_obligations = (
                int(reports["obligation_id"].dropna().astype(str).nunique())
                if report_count and "obligation_id" in reports.columns else 0
            )
            due_dates = pd.to_datetime(obligations.get(
                "next_submission_due_date", pd.Series(index=obligations.index, dtype="datetime64[ns]")
            ), errors="coerce")
            configured_due_dates = int(due_dates.notna().sum())
            r1, r2, r3 = st.columns(3)
            with r1:
                st.metric("Reports on file", f"{report_count:,}")
            with r2:
                st.metric("Obligations reported", f"{reported_obligations:,} / {len(obligations):,}")
            with r3:
                st.metric("Due dates configured", f"{configured_due_dates:,} / {len(obligations):,}")

            if report_count:
                st.success("Compliance reporting records are available.")
                recent_reports = reports.copy()
                if "submission_date" in recent_reports.columns:
                    recent_reports["submission_date"] = pd.to_datetime(recent_reports["submission_date"], errors="coerce")
                    recent_reports = recent_reports.sort_values("submission_date", ascending=False, na_position="last")
                recent_cols = [c for c in ["report_status", "reporting_period_start", "reporting_period_end", "submission_date", "submission_reference"] if c in recent_reports.columns]
                recent_reports = recent_reports[recent_cols].head(5)
                for date_col in ["reporting_period_start", "reporting_period_end", "submission_date"]:
                    if date_col in recent_reports.columns:
                        recent_reports[date_col] = pd.to_datetime(recent_reports[date_col], errors="coerce").dt.strftime("%d %b %Y")
                st.dataframe(recent_reports, use_container_width=True, hide_index=True, height=190)
            else:
                st.info("No compliance reports have been recorded yet. The obligations are configured, but report submissions have not been captured.")
                st.markdown(
                    """
                    <div style="background:#FFFFFF;border:1px solid #DCE7F2;border-radius:10px;padding:14px 16px;margin-top:8px;">
                      <div style="font-weight:650;color:#123B5D;margin-bottom:9px;">Recommended next steps</div>
                      <div style="display:flex;gap:10px;align-items:flex-start;margin:7px 0;color:#42566B;">
                        <span style="color:#D69B25;font-weight:700;">1</span>
                        <span>Assign an owner to each compliance obligation</span>
                      </div>
                      <div style="display:flex;gap:10px;align-items:flex-start;margin:7px 0;color:#42566B;">
                        <span style="color:#D69B25;font-weight:700;">2</span>
                        <span>Configure reporting due dates and frequency</span>
                      </div>
                      <div style="display:flex;gap:10px;align-items:flex-start;margin:7px 0;color:#42566B;">
                        <span style="color:#D69B25;font-weight:700;">3</span>
                        <span>Record submitted reports and supporting references</span>
                      </div>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )

        with compliance_right:
            st.markdown("**Obligations by status**")
            fig = px.bar(
                compliance_summary, x="Obligations", y="Status", orientation="h", color="Status",
                color_discrete_map={
                    "Compliant": "#20A46B",
                    "Non-Compliant / Overdue": "#D94B55",
                    "Other / Pending": "#D69B25",
                },
                text="Obligations",
            )
            fig.update_traces(textposition="outside", cliponaxis=False, hovertemplate="%{y}: %{x} obligations<extra></extra>")
            fig.update_layout(
                height=260, margin=dict(l=8, r=28, t=4, b=8), showlegend=False,
                paper_bgcolor="white", plot_bgcolor="white",
                xaxis_title="Number of obligations", yaxis_title="",
                bargap=0.42,
            )
            fig.update_xaxes(nticks=6, tickformat="d", tickangle=0, rangemode="tozero", gridcolor="#E7EEF4")
            fig.update_yaxes(categoryorder="array", categoryarray=["Other / Pending", "Non-Compliant / Overdue", "Compliant"])
            st.plotly_chart(fig, use_container_width=True, key="exec_compliance_status")
    else:
        st.info("Compliance obligations are not configured for the selected properties. Compliance status is not inferred from energy usage.")

    st.markdown("### Contract Portfolio")
    if contracts is not None and not contracts.empty:
        days = pd.to_numeric(contracts.get("days_remaining", pd.Series(dtype=float)), errors="coerce")
        active = contracts["contract_status"].astype(str).str.lower().isin(["active","approved"])
        expiring = days.between(0,90)
        contract_count = contracts["contract_id"].nunique() if "contract_id" in contracts else len(contracts)
        active_count = contracts.loc[active, "contract_id"].nunique() if "contract_id" in contracts else int(active.sum())
        expiring_count = contracts.loc[expiring, "contract_id"].nunique() if "contract_id" in contracts else int(expiring.sum())
        annual_values = pd.to_numeric(contracts.get("estimated_annual_value", pd.Series(dtype=float)), errors="coerce").fillna(0)
        annual_value = contracts.assign(_annual_value=annual_values).drop_duplicates("contract_id")["_annual_value"].sum() if "contract_id" in contracts else annual_values.sum()
        metric_row([
            ("Contracts", f"{contract_count:,}", "Distinct contracts"),
            ("Active Contracts", f"{active_count:,}", "Distinct active contracts"),
            ("Expiring in 90 Days", f"{expiring_count:,}", "Distinct contracts with 0–90 days remaining"),
            ("Estimated Annual Value", fmt_usd(annual_value), "Distinct contract values"),
        ])
        contract_view = contracts.copy()
        contract_view["days_remaining"] = pd.to_numeric(contract_view["days_remaining"], errors="coerce")
        contract_view = contract_view.sort_values("days_remaining", na_position="last")
        st.dataframe(contract_view[[c for c in ["property_name","contract_number","contract_name","supplier_name","commodity_name","contract_status","contract_end_date","days_remaining","estimated_annual_value"] if c in contract_view.columns]].head(15),
                     use_container_width=True, hide_index=True)
    else:
        st.info("No contract portfolio records are available for the selected properties.")

    st.markdown("### Management Alerts & Actions")
    sections = {"Budgets": [], "Contracts": [], "Compliance": [], "High Usage and Cost": [], "Bills": [], "Green Certifications": [], "Assets and Maintenance": []}
    today = pd.Timestamp.today().normalize()
    sel_names = {property_names.get(str(i), str(i)) for i in selected_ids}

    def _add(section, priority, prop, alert, detail):
        sections[section].append({"Priority": priority, "Property": prop, "Alert": alert, "Detail": detail})

    if not budgets.empty and not energy.empty:
        approved = budgets[budgets["approval_status"].astype(str).str.lower().eq("approved")]
        for _, row in approved.iterrows():
            actual_match = energy[energy["property_id"].astype(str) == str(row["property_id"])]
            start = pd.to_datetime(row.get("period_start_date"), errors="coerce")
            end = pd.to_datetime(row.get("period_end_date"), errors="coerce")
            if pd.notna(start) and pd.notna(end):
                actual_match = actual_match[(actual_match["period_start_date"] >= start) & (actual_match["period_start_date"] <= end)]
            actual_value = float(actual_match["cost_amount"].sum()) if not actual_match.empty else 0.0
            budget_value = float(pd.to_numeric(pd.Series([row.get("budget_amount")]), errors="coerce").fillna(0).iloc[0])
            if budget_value > 0 and actual_value > budget_value:
                _add("Budgets", "High", row.get("property_name"), "Approved energy budget exceeded", f"Actual {fmt_usd(actual_value)} vs budget {fmt_usd(budget_value)}")
            elif budget_value > 0 and actual_value >= 0.9 * budget_value:
                _add("Budgets", "Medium", row.get("property_name"), "Budget 90% used", f"Actual {fmt_usd(actual_value)} vs budget {fmt_usd(budget_value)}")
    if not contracts.empty and "days_remaining" in contracts:
        cdays = pd.to_numeric(contracts["days_remaining"], errors="coerce")
        for _, row in contracts[cdays < 0].iterrows():
            _add("Contracts", "High", row.get("property_name"), "Contract expired", f"{row.get('contract_number','')} – ended {abs(int(row.get('days_remaining')))} days ago")
        for _, row in contracts[cdays.between(0, 90)].iterrows():
            _add("Contracts", "Medium", row.get("property_name"), "Contract expiring within 90 days", f"{row.get('contract_number','')} – {row.get('days_remaining')} days remaining")
    if not obligations.empty and "next_submission_due_date" in obligations:
        due = obligations.copy()
        due["next_submission_due_date"] = pd.to_datetime(due["next_submission_due_date"], errors="coerce")
        for _, row in due[due["next_submission_due_date"] < today].iterrows():
            _add("Compliance", "High", row.get("property_name"), "Compliance submission overdue", f"{row.get('standard_name','')} – was due {row.get('next_submission_due_date').date()}")
        for _, row in due[due["next_submission_due_date"].between(today, today + pd.Timedelta(days=30))].iterrows():
            _add("Compliance", "Medium", row.get("property_name"), "Compliance submission due within 30 days", f"{row.get('standard_name','')} – {row.get('next_submission_due_date').date()}")
    # High usage and cost: the latest full month against the average of the three months before it.
    try:
        if not energy.empty and {"property_name", "period_start_date", "cost_amount"} <= set(energy.columns):
            e = energy.copy()
            e["_m"] = pd.to_datetime(e["period_start_date"], errors="coerce").dt.to_period("M")
            e["_c"] = e["commodity_name"].astype(str) if "commodity_name" in e.columns else "Energy"
            e["usage_quantity"] = pd.to_numeric(e.get("usage_quantity"), errors="coerce")
            e["cost_amount"] = pd.to_numeric(e["cost_amount"], errors="coerce")
            for (prop, com), grp in e.dropna(subset=["_m"]).groupby(["property_name", "_c"]):
                m = grp.groupby("_m").agg(use=("usage_quantity", "sum"), cost=("cost_amount", "sum")).sort_index()
                if len(m) < 4:
                    continue
                last, base = m.iloc[-1], m.iloc[-4:-1].mean()
                if base["use"] > 0 and last["use"] > 1.25 * base["use"]:
                    _add("High Usage and Cost", "Medium", prop, f"High {com} usage", f"{m.index[-1]}: {last['use']:,.0f} vs 3-month average {base['use']:,.0f} (+{(last['use']/base['use']-1)*100:.0f}%)")
                if base["cost"] > 0 and last["cost"] > 1.25 * base["cost"]:
                    _add("High Usage and Cost", "Medium", prop, f"High {com} cost", f"{m.index[-1]}: {fmt_usd(last['cost'])} vs 3-month average {fmt_usd(base['cost'])} (+{(last['cost']/base['cost']-1)*100:.0f}%)")
    except Exception:
        pass
    # Bills: past due and still unpaid.
    try:
        for pid in selected_ids:
            bills = get_property_bills(str(pid))
            if bills is None or bills.empty or "due_date" not in bills:
                continue
            bd = bills.copy()
            bd["_due"] = pd.to_datetime(bd["due_date"], errors="coerce")
            bal = pd.to_numeric(bd.get("balance_amount"), errors="coerce").fillna(0)
            paid = bd.get("payment_status", pd.Series("", index=bd.index)).astype(str).str.lower().eq("paid")
            for _, row in bd[(bd["_due"] < today) & (bal > 0) & ~paid].iterrows():
                _add("Bills", "High", property_names.get(str(pid), str(pid)), "Bill overdue",
                     f"{row.get('bill_number','')} – {fmt_usd(float(pd.to_numeric(pd.Series([row.get('balance_amount')]), errors='coerce').fillna(0).iloc[0]))} due {row['_due'].date()} ({(today-row['_due']).days} days late)")
    except Exception:
        pass
    # Green certifications that are expired or close to expiring.
    try:
        certs = _certification_lifecycle(_get_sus_table("fact_property_certification"))
        if certs is not None and not certs.empty:
            for _, row in certs[certs["property_name"].astype(str).isin(sel_names) & certs["cert_status"].isin(["Expired", "Expiring Soon"])].iterrows():
                _add("Green Certifications", "High" if row["cert_status"] == "Expired" else "Medium", row.get("property_name"),
                     f"Certification {row['cert_status'].lower()}", f"{row.get('certification','')} – {_cert_days_text(row['cert_status'], row.get('days_to_expiry'))}")
    except Exception:
        pass
    # Assets: overdue maintenance, poor condition, end of life.
    try:
        orders = get_asset_work_orders()
        if orders is not None and not orders.empty:
            for _, row in orders[orders["property_name"].astype(str).isin(sel_names) & orders["display_status"].eq("Overdue")].iterrows():
                _add("Assets and Maintenance", "High", row.get("property_name"), "Maintenance overdue", f"{row.get('asset_name','')} – scheduled {pd.to_datetime(row.get('scheduled_date')).date()}")
        register = get_asset_register()
        if register is not None and not register.empty:
            reg = register[register["property_name"].astype(str).isin(sel_names)]
            for _, row in reg[reg["remaining_life_years"] <= 1].iterrows():
                _add("Assets and Maintenance", "Medium", row.get("property_name"), "Asset at end of life", f"{row.get('asset_name','')} – {row.get('remaining_life_years')} years of life left")
            for _, row in reg[reg["condition_score"] <= 40].iterrows():
                _add("Assets and Maintenance", "Medium", row.get("property_name"), "Asset in poor condition", f"{row.get('asset_name','')} – condition score {row.get('condition_score'):.0f}")
    except Exception:
        pass

    total = sum(len(v) for v in sections.values())
    if total:
        high = sum(1 for v in sections.values() for a_ in v if a_["Priority"] == "High")
        metric_row([("Actions Needed", f"{total:,}", "Across all areas"), ("High Priority", f"{high:,}", "Act on these first"),
                    ("Medium Priority", f"{total - high:,}", "Plan and monitor")])
        order = ["High", "Medium", "Low"]
        for name, items in sections.items():
            if not items:
                continue
            st.markdown(f"#### {name} ({len(items)})")
            df_alert = pd.DataFrame(items).drop_duplicates()
            df_alert = df_alert.assign(_p=pd.Categorical(df_alert["Priority"], categories=order, ordered=True)).sort_values("_p").drop(columns="_p")
            st.dataframe(df_alert, use_container_width=True, hide_index=True)
        clear = [n for n, v in sections.items() if not v]
        if clear:
            st.caption("Nothing needs action in: " + ", ".join(clear) + ".")
    else:
        st.success("No budget overruns, contract or certification expiries, overdue bills, high usage, maintenance issues or compliance deadlines were identified in the selected records.")


# ------------------------- Portfolio pages (property data) -------------------------
# Energy Generation, Transmission & Distribution, Energy Consumption, Asset Management,
# Forecasting & Analytics, Sustainability, Energy Cost & Trading, Geographical Analysis and
# Reports & Insights all read the same property energy data as the Executive Dashboard (USD).

@st.cache_data(ttl=900, show_spinner=False)
def get_property_energy_all():
    return data_client().property_energy_all_data()

@st.cache_data(ttl=900, show_spinner=False)
def get_property_meters_all():
    return data_client().property_meters_all_data()

@st.cache_data(ttl=900, show_spinner=False)
def get_property_accounts_all():
    return data_client().property_accounts_all_data()


def _usage_by_unit(frame):
    if frame is None or frame.empty:
        return "No records"
    grouped = (frame.assign(_u=frame["usage_unit"].replace("", "Unit not specified").astype(str))
               .groupby("_u")["usage_quantity"].sum().sort_values(ascending=False))
    return " · ".join(f"{value:,.0f} {unit}" for unit, value in grouped.items())


def _prepare_energy(raw):
    energy = raw.copy()
    for col in ["usage_quantity", "cost_amount", "emissions_kg_co2e"]:
        energy[col] = pd.to_numeric(energy[col], errors="coerce").fillna(0)
    for col in ["load_factor_pct", "peak_demand_quantity", "gross_area_sqft", "latitude", "longitude"]:
        energy[col] = pd.to_numeric(energy[col], errors="coerce")
    energy["period_start_date"] = pd.to_datetime(energy["period_start_date"], errors="coerce")
    energy["period_end_date"] = pd.to_datetime(energy["period_end_date"], errors="coerce")
    energy["month"] = energy["period_start_date"].dt.to_period("M").dt.to_timestamp()
    energy["drill_month"] = energy["month"].dt.strftime("%Y-%m")
    energy["commodity_name"] = energy["commodity_name"].fillna("Unspecified").astype(str)
    energy["vendor_name"] = energy["vendor_name"].fillna("Not assigned").astype(str)
    energy["property_name"] = energy["property_name"].fillna("Unknown property").astype(str)
    energy["usage_unit"] = energy["usage_unit"].fillna("").astype(str)
    energy["commodity_label"] = np.where(energy["usage_unit"] != "",
                                         energy["commodity_name"] + " (" + energy["usage_unit"] + ")",
                                         energy["commodity_name"])
    energy["emissions_tco2e"] = energy["emissions_kg_co2e"] / 1000.0
    return energy


def _filter_columns(*kinds):
    """One filter row used by every portfolio page: filters fill from the left, in the same order and widths."""
    widths = {"year": 1.0, "property": 2.0, "commodity": 1.4}
    used = [widths[k] for k in kinds]
    cols = st.columns(used + [max(0.2, 4.4 - sum(used))])
    return dict(zip(kinds, cols))


@st.cache_data(ttl=900, show_spinner=False)
def get_prepared_energy():
    """The cleaned property energy table, built once instead of on every click."""
    raw = get_property_energy_all()
    if raw is None or raw.empty:
        return None
    return _prepare_energy(raw)


def _portfolio_energy(prefix, year=True, prop=True, commodity=False):
    """Fiscal-year, property and (optionally) commodity filters plus prepared energy data."""
    raw = get_property_energy_all()
    if raw is None or raw.empty:
        st.info("No property energy usage records were found.")
        return None
    energy = get_prepared_energy()
    years = sorted({int(y) for y in energy["period_start_date"].dt.year.dropna().unique()}, reverse=True)
    names = sorted(energy["property_name"].unique())
    kinds = [k for k, on in (("year", year), ("property", prop), ("commodity", commodity)) if on]
    cols = _filter_columns(*kinds)
    selected_year, selected_property, selected_commodity = "All", "All Properties", None
    if year:
        with cols["year"]:
            selected_year = st.selectbox("Fiscal Year", ["All"] + years, key=f"{prefix}_year")
    if prop:
        with cols["property"]:
            selected_property = st.selectbox("Property", ["All Properties"] + names, key=f"{prefix}_property")
    if selected_year != "All":
        energy = energy[energy["period_start_date"].dt.year == int(selected_year)]
    if selected_property != "All Properties":
        energy = energy[energy["property_name"] == selected_property]
    if energy.empty:
        st.info("No records match the selected filters.")
        return None
    if commodity:
        order = energy.groupby("commodity_label")["usage_quantity"].sum().sort_values(ascending=False).index.tolist()
        with cols["commodity"]:
            selected_commodity = st.selectbox("Commodity", order, key=f"{prefix}_commodity")
    energy.attrs["property_filter"] = selected_property
    energy.attrs["year_filter"] = selected_year
    energy.attrs["commodity"] = selected_commodity
    return energy


def _energy_detail(energy):
    cols = ["property_name", "city", "state_code", "meter_number", "commodity_name", "vendor_name",
            "period_start_date", "period_end_date", "usage_quantity", "usage_unit", "cost_amount",
            "emissions_kg_co2e", "load_factor_pct", "drill_month"]
    detail = energy[[c for c in cols if c in energy.columns]].copy()
    for c in ["period_start_date", "period_end_date"]:
        if c in detail.columns:
            detail[c] = detail[c].dt.date
    return detail


def _is_true(series):
    return series.astype(str).str.strip().str.lower().isin(["true", "1", "yes", "y", "t"])


@st.cache_data(ttl=900, show_spinner=False)
def get_property_generation():
    try:
        q = data_client().qschema
        df = data_client().query(f"""
            SELECT g.*, p.property_name FROM {q}.fact_property_generation g
            LEFT JOIN {q}.dim_property p ON g.property_id = p.property_id""")
    except Exception:
        return None
    if df is None or df.empty:
        return None
    df["month"] = pd.to_datetime(df["month_start_date"])
    for c in ["installed_capacity_kw", "generation_kwh", "capacity_factor_pct", "self_consumed_kwh",
              "exported_kwh", "emissions_avoided_tco2e", "availability_pct"]:
        df[c] = pd.to_numeric(df[c], errors="coerce")
    return df


@st.cache_data(ttl=900, show_spinner=False)
def get_grid_reliability():
    try:
        q = data_client().qschema
        df = data_client().query(f"""
            SELECT r.*, p.property_name FROM {q}.fact_property_grid_reliability r
            LEFT JOIN {q}.dim_property p ON r.property_id = p.property_id""")
    except Exception:
        return None
    if df is None or df.empty:
        return None
    df["month"] = pd.to_datetime(df["month_start_date"])
    for c in ["grid_availability_pct", "outage_count", "outage_duration_minutes", "voltage_sag_events", "power_factor",
              "distribution_loss_pct", "peak_demand_kw", "avg_demand_kw", "load_factor_pct"]:
        df[c] = pd.to_numeric(df[c], errors="coerce")
    return df


def _filter_site_data(df, energy):
    """Apply the page's property and year filters to the on-site tables."""
    if df is None:
        return None
    prop = energy.attrs.get("property_filter", "All Properties")
    year = energy.attrs.get("year_filter", "All")
    if prop != "All Properties":
        df = df[df["property_name"].astype(str) == prop]
    if year != "All":
        df = df[df["month"].dt.year == int(year)]
    return df


def _sample_note(df):
    """Kept as a no-op so the sample-data note can be switched back on in one place."""
    return None


def _render_onsite_generation(energy):
    st.markdown("### On-site Generation")
    gen = _filter_site_data(get_property_generation(), energy)
    if gen is None or gen.empty:
        st.info("No on-site generation records are loaded. Run sql/sample_generation_and_grid_data.sql or load your own generation data into fact_property_generation.")
        return
    total = gen["generation_kwh"].sum()
    self_used = gen["self_consumed_kwh"].sum()
    solar_cf = gen.loc[gen["energy_source"].astype(str).str.contains("solar", case=False), "capacity_factor_pct"].mean()
    metric_row([
        ("On-site Generation", f"{total:,.0f} kWh", "Total energy produced on site"),
        ("Self-consumed", f"{self_used / total * 100:,.1f}%" if total else "—", "Share of generation used at the property"),
        ("Solar Capacity Factor", (f"{solar_cf:,.1f}%" if pd.notna(solar_cf) else "—"), "Solar output as a share of what the panels could produce running flat out"),
        ("Emissions Avoided", f"{gen['emissions_avoided_tco2e'].sum():,.1f} tCO₂e", "Compared with buying the same energy from the grid"),
    ])
    a, b = st.columns(2)
    with a:
        by_month = gen.groupby(["month", "energy_source"], as_index=False)["generation_kwh"].sum()
        fig = px.bar(by_month, x="month", y="generation_kwh", color="energy_source", title="Monthly on-site generation by source (kWh)")
        fig.update_layout(barmode="stack", legend_title_text="")
        st.plotly_chart(format_plotly_numbers(fig), use_container_width=True, key="gen_onsite_month")
    with b:
        by_prop = (gen.groupby(["property_name", "energy_source"], as_index=False)["generation_kwh"].sum()
                   .sort_values("generation_kwh", ascending=False))
        fig = px.bar(by_prop, x="property_name", y="generation_kwh", color="energy_source", title="On-site generation by property (kWh)")
        fig.update_layout(barmode="stack", legend_title_text="")
        st.plotly_chart(format_plotly_numbers(fig), use_container_width=True, key="gen_onsite_property")
    _sample_note(gen)
    st.markdown("### Energy Supply and Cost")


def _render_grid_reliability(energy):
    st.markdown("### Grid Reliability and Demand")
    grid = _filter_site_data(get_grid_reliability(), energy)
    if grid is None or grid.empty:
        st.info("No grid reliability records are loaded. Run sql/sample_generation_and_grid_data.sql or load your own data into fact_property_grid_reliability.")
        return
    metric_row([
        ("Grid Availability", f"{grid['grid_availability_pct'].mean():,.3f}%", "Average share of time the supply was on"),
        ("Outages", f"{int(grid['outage_count'].sum()):,}", f"{grid['outage_duration_minutes'].sum():,.0f} minutes without supply in total"),
        ("Avg Distribution Loss", f"{grid['distribution_loss_pct'].mean():,.2f}%", "Energy lost between the meter point and the building"),
        ("Avg Power Factor", f"{grid['power_factor'].mean():,.3f}", "Closer to 1.0 means electricity is used efficiently"),
    ])
    a, b = st.columns(2)
    with a:
        trend = grid.groupby("month", as_index=False).agg(peak=("peak_demand_kw", "sum"), avg=("avg_demand_kw", "sum"))
        fig = px.line(trend.melt("month", var_name="measure", value_name="kw"), x="month", y="kw", color="measure", markers=True,
                      title="Peak and average demand across properties (kW)")
        fig.update_layout(legend_title_text="")
        st.plotly_chart(format_plotly_numbers(fig), use_container_width=True, key="grid_demand_trend")
    with b:
        out = grid.groupby("month", as_index=False).agg(outages=("outage_count", "sum"), minutes=("outage_duration_minutes", "sum"))
        fig = px.bar(out, x="month", y="outages", title="Outages per month")
        st.plotly_chart(format_plotly_numbers(fig), use_container_width=True, key="grid_outages")
    by_prop = (grid.groupby("property_name", as_index=False)
               .agg(availability_pct=("grid_availability_pct", "mean"), outages=("outage_count", "sum"),
                    outage_minutes=("outage_duration_minutes", "sum"), peak_kw=("peak_demand_kw", "max"),
                    load_factor_pct=("load_factor_pct", "mean"), power_factor=("power_factor", "mean"))
               .sort_values("outages", ascending=False))
    show_df(by_prop, "Reliability by property")
    _sample_note(grid)
    st.markdown("### Meters and Accounts")


def render_generation(start_d, end_d, state):
    page_heading("Energy Generation", "On-site generation, energy supply, unit costs, supplier concentration and contract coverage.")
    energy = _portfolio_energy("gen")
    if energy is None:
        return
    _render_onsite_generation(energy)
    nonwater = energy[~energy["commodity_name"].str.contains("water", case=False, na=False)]
    frame = (nonwater if not nonwater.empty else energy).copy()
    has_contract = (frame["contract_id"].notna() & ~frame["contract_id"].astype(str).str.strip().str.lower().isin(["", "none", "nan", "<na>", "null"])) \
        if "contract_id" in frame.columns else pd.Series(False, index=frame.index)
    frame["coverage"] = np.where(has_contract, "Under contract", "No contract")
    total_cost = frame["cost_amount"].sum()
    covered = frame.loc[has_contract, "cost_amount"].sum()
    by_vendor_cost = frame.groupby("vendor_name")["cost_amount"].sum().sort_values(ascending=False)
    top_name = by_vendor_cost.index[0] if len(by_vendor_cost) else "—"
    top_share = (by_vendor_cost.iloc[0] / total_cost * 100) if total_cost > 0 and len(by_vendor_cost) else float("nan")
    by_unit = (frame.assign(_u=frame["usage_unit"].replace("", "Unit not specified"))
               .groupby("_u").agg(cost=("cost_amount", "sum"), usage=("usage_quantity", "sum")))
    unit_costs = " · ".join(f"${r.cost / r.usage:,.2f} per {u}" for u, r in by_unit.iterrows() if r.usage > 0) or "—"
    metric_row([
        ("Energy Supplied", _usage_by_unit(frame), "Non-water usage in each commodity's own unit"),
        ("Average Unit Cost", unit_costs, "Total cost divided by total usage, per unit"),
        ("Contract Coverage", f"{covered / total_cost * 100:,.1f}%" if total_cost > 0 else "—", "Share of energy cost billed under a supply contract"),
        ("Largest Supplier Share", f"{top_share:,.1f}%" if pd.notna(top_share) else "—", f"Share of energy cost with {top_name}"),
    ])
    detail = _energy_detail(frame)
    a, b = st.columns(2)
    with a:
        unit = (frame.groupby(["month", "commodity_label"], as_index=False)
                .agg(cost=("cost_amount", "sum"), usage=("usage_quantity", "sum")))
        unit = unit[unit["usage"] > 0]
        unit["unit_cost"] = unit["cost"] / unit["usage"]
        unit["drill_month"] = unit["month"].dt.strftime("%Y-%m")
        fig = px.line(unit, x="month", y="unit_cost", color="commodity_label", markers=True,
                      custom_data=["drill_month"], title="Unit cost by month (USD per unit)")
        plotly_drilldown(fig, detail, "gen_unitcost_detail", "energy usage by month", "drill_month")
    with b:
        share = by_vendor_cost.reset_index()
        fig = px.pie(share, names="vendor_name", values="cost_amount", hole=.55, custom_data=["vendor_name"],
                     title="Share of energy cost by supplier")
        plotly_drilldown(fig, detail, "gen_supplier_share_detail", "energy usage by supplier", "vendor_name")
    c, d = st.columns(2)
    with c:
        cov = frame.groupby(["commodity_name", "coverage"], as_index=False)["cost_amount"].sum()
        fig = px.bar(cov, x="commodity_name", y="cost_amount", color="coverage", custom_data=["commodity_name"],
                     title="Contracted vs uncontracted spend by commodity (USD)",
                     color_discrete_map={"Under contract": "#0B6BCB", "No contract": "#F59E0B"})
        plotly_drilldown(fig, detail, "gen_coverage_detail", "energy usage by commodity", "commodity_name")
    with d:
        sup = (frame.groupby(["vendor_name", "commodity_label"], as_index=False)
               .agg(cost=("cost_amount", "sum"), usage=("usage_quantity", "sum")))
        sup = sup[sup["usage"] > 0]
        sup["unit_cost"] = sup["cost"] / sup["usage"]
        fig = px.bar(sup, x="vendor_name", y="unit_cost", color="commodity_label", barmode="group",
                     custom_data=["vendor_name"], title="Average unit cost by supplier (USD per unit)")
        plotly_drilldown(fig, detail, "gen_supplier_rate_detail", "energy usage by supplier", "vendor_name")
    summary = (frame.groupby(["vendor_name", "commodity_name", "usage_unit"], as_index=False)
               .agg(usage_quantity=("usage_quantity", "sum"), cost_amount=("cost_amount", "sum")))
    summary["average_unit_cost"] = np.where(summary["usage_quantity"] > 0, summary["cost_amount"] / summary["usage_quantity"], np.nan)
    summary["share_of_cost_pct"] = np.where(total_cost > 0, summary["cost_amount"] / total_cost * 100, np.nan)
    show_df(summary.sort_values("cost_amount", ascending=False), "Supplier summary")


@st.cache_data(ttl=900, show_spinner=False)
def get_weather_monthly():
    try:
        q = data_client().qschema
        df = data_client().query(f"""
            SELECT w.*, p.property_name FROM {q}.fact_property_weather_monthly w
            LEFT JOIN {q}.dim_property p ON w.property_id = p.property_id""")
    except Exception:
        return None
    if df is None or df.empty:
        return None
    df["month"] = pd.to_datetime(df["month_start_date"])
    for c in ["avg_temp_f", "hdd", "cdd"]:
        df[c] = pd.to_numeric(df[c], errors="coerce")
    return df


def _degree_day_grid(monthly, column, scale, title, key):
    """Year-by-month table of degree days with a coloured heat map and a yearly total."""
    pivot = monthly.assign(year=monthly["month"].dt.year, mon=monthly["month"].dt.month).pivot_table(
        index="year", columns="mon", values=column, aggfunc="sum").sort_index(ascending=False)
    months = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
    pivot = pivot.reindex(columns=range(1, 13))
    totals = pivot.sum(axis=1, min_count=1)
    labels = [f"{y}  ({t:,.0f})" for y, t in zip(pivot.index, totals)]
    fig = go.Figure(go.Heatmap(z=pivot.values, x=months, y=labels, colorscale=scale, xgap=2, ygap=2,
                               text=[["" if pd.isna(v) else f"{v:,.0f}" for v in row] for row in pivot.values],
                               texttemplate="%{text}", hovertemplate="%{y} %{x}: %{z:,.0f}<extra></extra>",
                               showscale=False))
    fig.update_layout(title=title + " (yearly total in brackets)", height=60 + 42 * len(pivot) + 40,
                      margin=dict(l=8, r=8, t=48, b=8), yaxis=dict(autorange="reversed", type="category"))
    st.plotly_chart(fig, use_container_width=True, key=key)


def _render_weather_section(energy, frame, label):
    st.markdown("### Weather: Heating and Cooling Degree Days")
    weather = get_weather_monthly()
    if weather is None or weather.empty:
        st.info("No weather records are loaded. Run sql/sample_weather_degree_days.sql, or the real-weather notebook, "
                "to fill fact_property_weather_monthly.")
        return
    prop = energy.attrs.get("property_filter", "All Properties")
    if prop != "All Properties":
        weather = weather[weather["property_name"].astype(str) == prop]
    if weather.empty:
        st.info("No weather records for the selected property.")
        return
    monthly = weather.groupby("month", as_index=False).agg(hdd=("hdd", "mean"), cdd=("cdd", "mean"), avg_temp_f=("avg_temp_f", "mean"))
    latest_year = int(monthly["month"].dt.year.max())
    this_year = monthly[monthly["month"].dt.year == latest_year]
    prev_year = monthly[(monthly["month"].dt.year == latest_year - 1) & (monthly["month"].dt.month.isin(this_year["month"].dt.month))]
    def delta(col):
        a, b = this_year[col].sum(), prev_year[col].sum()
        return f"{(a / b - 1) * 100:+.1f}% vs same months of {latest_year - 1}" if b > 0 else None
    metric_row([
        (f"Heating Degree Days {latest_year}", f"{this_year['hdd'].sum():,.0f}", delta("hdd") or "The colder it is, the higher this number"),
        (f"Cooling Degree Days {latest_year}", f"{this_year['cdd'].sum():,.0f}", delta("cdd") or "The hotter it is, the higher this number"),
        ("Avg Temperature", f"{this_year['avg_temp_f'].mean():,.1f} °F", f"Average for {latest_year} so far"),
        ("Base Temperature", "65 °F", "Degree days count how far each day is from 65 °F"),
    ])
    long = monthly.melt("month", value_vars=["cdd", "hdd"], var_name="Measure", value_name="Degree days")
    long["Measure"] = long["Measure"].str.upper()
    fig = px.line(long, x="month", y="Degree days", color="Measure", title="Historical CDD and HDD (monthly)",
                  color_discrete_map={"CDD": "#1F7FAF", "HDD": "#4FA56B"})
    fig.update_layout(legend_title_text="", xaxis_title="")
    st.plotly_chart(format_plotly_numbers(fig), use_container_width=True, key="wx_history")
    _degree_day_grid(monthly, "cdd", [[0, "#E3F1F8"], [1, "#1F7FAF"]], "Cooling degree days (CDD)", "wx_cdd")
    _degree_day_grid(monthly, "hdd", [[0, "#FDE7E9"], [1, "#D93442"]], "Heating degree days (HDD)", "wx_hdd")

    use = frame.groupby("month", as_index=False)["usage_quantity"].sum()
    joined = use.merge(monthly, on="month").dropna(subset=["usage_quantity"])
    joined["degree_days"] = joined["hdd"] + joined["cdd"]
    if len(joined) >= 6 and joined["degree_days"].nunique() > 1:
        slope, intercept = np.polyfit(joined["degree_days"], joined["usage_quantity"], 1)
        r2 = float(np.corrcoef(joined["degree_days"], joined["usage_quantity"])[0, 1] ** 2)
        fig = px.scatter(joined, x="degree_days", y="usage_quantity", hover_data={"month": "|%b %Y"},
                         title=f"Monthly usage ({label}) against degree days")
        xs = np.array([joined["degree_days"].min(), joined["degree_days"].max()])
        fig.add_scatter(x=xs, y=intercept + slope * xs, mode="lines", name="Trend", line=dict(color="#D69B25", dash="dash"))
        fig.update_layout(xaxis_title="Heating + cooling degree days in the month", yaxis_title="Usage", showlegend=False)
        st.plotly_chart(format_plotly_numbers(fig), use_container_width=True, key="wx_scatter")
    _sample_note(weather)


def render_consumption(start_d, end_d, state):
    page_heading("Energy Consumption", "Usage by property, commodity and month.")
    energy = _portfolio_energy("cons", commodity=True)
    if energy is None:
        return
    label = energy.attrs["commodity"]
    frame = energy[energy["commodity_label"] == label]
    monthly = frame.groupby("month")["usage_quantity"].sum()
    peak = frame["peak_demand_quantity"].max()
    peak_unit = frame.loc[frame["peak_demand_quantity"] == peak, "peak_demand_unit"].dropna().astype(str).head(1)
    metric_row([
        ("Total Usage", _usage_by_unit(frame), None),
        ("Avg Monthly Usage", f"{monthly.mean():,.0f}" if len(monthly) else "—", "Average of monthly totals"),
        ("Properties", f"{frame['property_name'].nunique():,}", None),
        ("Peak Demand", (f"{peak:,.0f} {peak_unit.iloc[0] if len(peak_unit) else ''}".strip() if pd.notna(peak) else "—"), None),
    ])
    detail = _energy_detail(frame)
    a, b = st.columns(2)
    with a:
        by_prop = (frame.groupby("property_name", as_index=False)["usage_quantity"].sum()
                   .sort_values("usage_quantity", ascending=False))
        fig = px.bar(by_prop, x="property_name", y="usage_quantity", custom_data=["property_name"],
                     title=f"Usage by property: {label}")
        plotly_drilldown(fig, detail, "cons_property_detail", "usage by property", "property_name")
    with b:
        trend = frame.groupby("month", as_index=False)["usage_quantity"].sum()
        trend["drill_month"] = trend["month"].dt.strftime("%Y-%m")
        fig = px.line(trend, x="month", y="usage_quantity", markers=True, custom_data=["drill_month"],
                      title=f"Monthly usage: {label}")
        plotly_drilldown(fig, detail, "cons_month_detail", "usage by month", "drill_month")
    show_df(detail.drop(columns=["drill_month"]), "Consumption detail")
    _render_weather_section(energy, frame, label)


def render_grid(start_d, end_d, state):
    page_heading("Transmission & Distribution", "Grid reliability, demand, losses, meters and utility accounts across properties.")
    energy = _portfolio_energy("grid", year=False)
    if energy is None:
        return
    _render_grid_reliability(energy)
    selected = energy.attrs.get("property_filter", "All Properties")
    meters = get_property_meters_all().copy()
    accounts = get_property_accounts_all().copy()
    if selected != "All Properties":
        meters = meters[meters["property_name"].astype(str) == selected]
        accounts = accounts[accounts["property_name"].astype(str) == selected]
    smart_pct = _is_true(meters["is_smart_meter"]).mean() * 100 if len(meters) else float("nan")
    peak = energy["peak_demand_quantity"].max()
    peak_unit = energy.loc[energy["peak_demand_quantity"] == peak, "peak_demand_unit"].dropna().astype(str).head(1)
    metric_row([
        ("Meters", f"{meters['meter_id'].nunique():,}", None),
        ("Utility Accounts", f"{accounts['utility_account_id'].nunique():,}", None),
        ("Smart Meters", f"{smart_pct:,.1f}%" if pd.notna(smart_pct) else "—", "Share of meters flagged as smart meters"),
        ("Avg Load Factor", f"{energy['load_factor_pct'].mean():,.1f}%" if energy["load_factor_pct"].notna().any() else "—", None),
        ("Peak Demand", (f"{peak:,.0f} {peak_unit.iloc[0] if len(peak_unit) else ''}".strip() if pd.notna(peak) else "—"), None),
    ])
    a, b = st.columns(2)
    with a:
        meters["commodity_name"] = meters["commodity_name"].fillna("Unspecified")
        meters["meter_status"] = meters["meter_status"].fillna("Unspecified")
        by_comm = meters.groupby(["commodity_name", "meter_status"], as_index=False).size()
        fig = px.bar(by_comm, x="commodity_name", y="size", color="meter_status", custom_data=["commodity_name"],
                     title="Meters by commodity and status")
        plotly_drilldown(fig, meters, "grid_meter_detail", "meters by commodity", "commodity_name")
    with b:
        lf = (energy.dropna(subset=["load_factor_pct"]).groupby("month", as_index=False)["load_factor_pct"].mean())
        if lf.empty:
            st.info("No load factor values are recorded for this selection.")
        else:
            lf["drill_month"] = lf["month"].dt.strftime("%Y-%m")
            fig = px.line(lf, x="month", y="load_factor_pct", markers=True, custom_data=["drill_month"],
                          title="Average load factor by month (%)")
            plotly_drilldown(fig, _energy_detail(energy), "grid_lf_detail", "usage by month", "drill_month")
    show_df(meters, "Meter detail")


@st.cache_data(ttl=900, show_spinner=False)
def get_asset_register():
    try:
        q = data_client().qschema
        df = data_client().query(f"""
            SELECT a.*, p.property_name FROM {q}.dim_property_asset a
            LEFT JOIN {q}.dim_property p ON a.property_id = p.property_id""")
    except Exception:
        return None
    if df is None or df.empty:
        return None
    for c in ["expected_life_years", "condition_score", "replacement_cost"]:
        df[c] = pd.to_numeric(df[c], errors="coerce")
    df["install_date"] = pd.to_datetime(df["install_date"], errors="coerce")
    age = (pd.Timestamp.today().normalize() - df["install_date"]).dt.days / 365.25
    df["age_years"] = age.round(1)
    df["remaining_life_years"] = (df["expected_life_years"] - age).round(1)
    return df


@st.cache_data(ttl=900, show_spinner=False)
def get_asset_work_orders():
    try:
        q = data_client().qschema
        df = data_client().query(f"""
            SELECT w.*, a.asset_name, a.asset_type, p.property_name FROM {q}.fact_asset_maintenance w
            LEFT JOIN {q}.dim_property_asset a ON w.asset_id = a.asset_id
            LEFT JOIN {q}.dim_property p ON w.property_id = p.property_id""")
    except Exception:
        return None
    if df is None or df.empty:
        return None
    for c in ["cost_amount", "downtime_hours"]:
        df[c] = pd.to_numeric(df[c], errors="coerce")
    for c in ["scheduled_date", "completed_date"]:
        df[c] = pd.to_datetime(df[c], errors="coerce")
    today = pd.Timestamp.today().normalize()
    df["work_status"] = df["work_status"].fillna("Scheduled")
    overdue = df["work_status"].eq("Scheduled") & (df["scheduled_date"] < today)
    df["display_status"] = df["work_status"].where(~overdue, "Overdue")
    return df


def _render_asset_health(selected):
    assets = get_asset_register()
    orders = get_asset_work_orders()
    if assets is None:
        st.info("No equipment records are loaded. Run sql/asset_management_sample_data.sql or load your own equipment into dim_property_asset.")
        return
    if selected != "All Properties":
        assets = assets[assets["property_name"].astype(str) == selected]
        if orders is not None:
            orders = orders[orders["property_name"].astype(str) == selected]
    if assets.empty:
        st.info("No equipment is registered for the selected property.")
        return
    today = pd.Timestamp.today().normalize()
    attention = assets[assets["asset_status"].isin(["Needs Repair", "Replace Soon"])]
    near_end = assets[assets["remaining_life_years"] <= 3]
    overdue_n, spend12 = 0, 0.0
    if orders is not None and not orders.empty:
        overdue_n = int(orders["display_status"].eq("Overdue").sum())
        done = orders[orders["work_status"].eq("Completed") & (orders["completed_date"] >= today - pd.Timedelta(days=365))]
        spend12 = float(done["cost_amount"].sum())
    metric_row([
        ("Equipment", f"{len(assets):,}", "Chillers, boilers, transformers, elevators and other registered equipment"),
        ("Needs Attention", f"{len(attention):,}", "Equipment that needs repair or is due to be replaced"),
        ("Overdue Maintenance", f"{overdue_n:,}", "Scheduled work that has passed its date without being completed"),
        ("Avg Condition", f"{assets['condition_score'].mean():,.0f} / 100", "Higher is better"),
        ("Maintenance Spend (12 mo)", fmt_usd(spend12), "Completed work orders in the last 12 months"),
        ("Replacement Due in 3 Yrs", f"{len(near_end):,}", f"Replacement value {fmt_usd(near_end['replacement_cost'].sum())}"),
    ])
    a, b = st.columns(2)
    with a:
        cond = (assets.groupby("asset_type", as_index=False)["condition_score"].mean()
                .sort_values("condition_score"))
        fig = px.bar(cond, x="condition_score", y="asset_type", orientation="h",
                     title="Average condition by equipment type (0-100)", range_x=[0, 100],
                     color=cond["condition_score"].map(lambda v: "Poor (under 50)" if v < 50 else ("Fair (50-69)" if v < 70 else "Good (70+)")),
                     color_discrete_map={"Poor (under 50)": "#0B3C75", "Fair (50-69)": "#2E6DB4", "Good (70+)": "#9CC5E8"})
        fig.update_layout(legend_title_text="", yaxis_title="", xaxis_title="")
        st.plotly_chart(fig, use_container_width=True, key="asset_condition_type")
    with b:
        stat = assets.groupby("asset_status", as_index=False).size()
        colors = {"Operational": "#9CC5E8", "Under Maintenance": "#5B9BD5", "Needs Repair": "#2E6DB4", "Replace Soon": "#0B3C75"}
        fig = px.pie(stat, names="asset_status", values="size", hole=.55, title="Equipment status",
                     color="asset_status", color_discrete_map=colors)
        st.plotly_chart(fig, use_container_width=True, key="asset_status_pie")
    if orders is not None and not orders.empty:
        c, d = st.columns(2)
        with c:
            wo = orders.groupby(["work_type", "display_status"], as_index=False).size()
            fig = px.bar(wo, x="work_type", y="size", color="display_status", title="Work orders by type and status",
                         color_discrete_map={"Completed": "#5B9BD5", "In Progress": "#2E6DB4", "Scheduled": "#B7D3EE", "Overdue": "#0B3C75"},
                         category_orders={"display_status": ["Completed", "In Progress", "Scheduled", "Overdue"]})
            fig.update_traces(meta="custom_hover", hovertemplate="<b>%{x}</b><br>%{fullData.name}: %{y} work orders<extra></extra>")
            fig.update_layout(barmode="stack", legend_title_text="", xaxis_title="", yaxis_title="Work orders")
            st.plotly_chart(fig, use_container_width=True, key="asset_wo_type")
        with d:
            done = orders[orders["work_status"].eq("Completed")].copy()
            done["month"] = done["completed_date"].dt.to_period("M").dt.to_timestamp()
            cost = done.pivot_table(index="month", columns="work_type", values="cost_amount", aggfunc="sum", fill_value=0)
            if not cost.empty:
                cost = cost.reindex(pd.date_range(cost.index.min(), cost.index.max(), freq="MS"), fill_value=0)
            total = cost.sum(axis=1)
            breakdown = cost.apply(lambda r: "<br>".join(f"{k}: ${v:,.0f}" for k, v in r.items() if v > 0) or "No completed work", axis=1)
            fig = go.Figure(go.Scatter(
                x=total.index, y=total.values, mode="lines+markers", name="Total cost", meta="custom_hover",
                line=dict(color="#2E6DB4", width=2.5), marker=dict(size=7, color="#0B3C75"),
                fill="tozeroy", fillcolor="rgba(91,155,213,0.18)", customdata=breakdown.values,
                hovertemplate="<b>%{x|%B %Y}</b><br>Total: $%{y:,.0f}<br>%{customdata}<extra></extra>"))
            fig.update_layout(title="Maintenance cost by month (USD)", showlegend=False)
            fig.update_xaxes(tickformat="%b %Y", dtick="M3")
            st.plotly_chart(format_plotly_numbers(fig), use_container_width=True, key="asset_cost_month")

    st.markdown("### Needs attention")
    watch = assets[(assets["asset_status"] != "Operational") | (assets["condition_score"] < 60)]
    show_df(watch.sort_values("condition_score")[["property_name", "asset_name", "asset_type", "asset_status", "condition_score",
            "criticality", "age_years", "remaining_life_years", "replacement_cost"]], "Equipment to repair or replace")
    if orders is not None and not orders.empty:
        st.markdown("### Maintenance schedule")
        open_wo = orders[~orders["work_status"].eq("Completed")].sort_values("scheduled_date")
        show_df(open_wo[["property_name", "asset_name", "work_type", "scheduled_date", "display_status", "vendor_name", "cost_amount", "notes"]]
                .assign(scheduled_date=lambda x: x["scheduled_date"].dt.date), "Overdue and upcoming work")
    st.markdown("### Replacement planning")
    plan = assets.sort_values("remaining_life_years")[["property_name", "asset_name", "asset_type", "install_date", "expected_life_years",
           "age_years", "remaining_life_years", "condition_score", "replacement_cost"]].copy()
    plan["install_date"] = plan["install_date"].dt.date
    show_df(plan, "Remaining life, shortest first")


def render_assets(start_d, end_d, state):
    page_heading("Asset Management", "Equipment condition, maintenance and replacement planning for each property.")
    names = sorted(get_property_list()["property_name"].dropna().astype(str).unique())
    with _filter_columns("property")["property"]:
        selected = st.selectbox("Property", ["All Properties"] + names, key="assets_property")
    _render_asset_health(selected)
    meters = get_property_meters_all().copy()
    accounts = get_property_accounts_all().copy()
    if selected != "All Properties":
        meters = meters[meters["property_name"].astype(str) == selected]
        accounts = accounts[accounts["property_name"].astype(str) == selected]
    with st.expander("Meters and utility accounts"):
        meters["meter_status"] = meters["meter_status"].fillna("Unspecified")
        meters["meter_type"] = meters["meter_type"].fillna("Unspecified")
        show_df(meters, "Meter inventory")
        show_df(accounts, "Utility accounts")


def _forecast_months(monthly, periods=6):
    """Linear trend (plus a month-of-year pattern when there are 2+ years of history). Returns None if too little data."""
    s = monthly.dropna().sort_index()
    if len(s) < 6:
        return None
    full = pd.date_range(s.index.min(), s.index.max(), freq="MS")
    s = s.reindex(full).interpolate()
    y = s.to_numpy(dtype=float)
    x = np.arange(len(y))
    slope, intercept = np.polyfit(x, y, 1)
    future = pd.date_range(s.index.max() + pd.offsets.MonthBegin(1), periods=periods, freq="MS")
    pred = intercept + slope * np.arange(len(y), len(y) + periods)
    if len(y) >= 24:
        resid = y - (intercept + slope * x)
        by_month = pd.Series(resid, index=s.index.month).groupby(level=0).mean()
        pred = pred + np.array([by_month.get(m, 0.0) for m in future.month])
    return pd.Series(np.maximum(pred, 0.0), index=future), float(slope)


def _forecast_chart(actual, forecast, title, key):
    fig = go.Figure()
    fig.add_trace(go.Scatter(x=actual.index, y=actual.values, mode="lines+markers", name="Actual"))
    joined_x = [actual.index[-1]] + list(forecast.index)
    joined_y = [actual.values[-1]] + list(forecast.values)
    fig.add_trace(go.Scatter(x=joined_x, y=joined_y, mode="lines+markers", name="Forecast", line=dict(dash="dash")))
    fig.update_layout(title=title, xaxis_title="Month", margin=dict(l=10, r=10, t=50, b=10))
    st.plotly_chart(format_plotly_numbers(fig), use_container_width=True, key=key)


def render_forecasting(start_d, end_d, state):
    page_heading("Forecasting & Analytics", "Monthly cost and usage trends with a simple six-month projection.")
    energy = _portfolio_energy("fc", year=False, commodity=True)
    if energy is None:
        return
    cost_m = energy.groupby("month")["cost_amount"].sum()
    cost_fc = _forecast_months(cost_m)
    label = energy.attrs["commodity"]
    use_m = energy[energy["commodity_label"] == label].groupby("month")["usage_quantity"].sum()
    use_fc = _forecast_months(use_m)
    if cost_fc is None or use_fc is None:
        st.info("At least six months of history are needed to project a trend."); return
    cost_pred, cost_slope = cost_fc
    use_pred, use_slope = use_fc
    last12 = cost_m.tail(12)
    metric_row([
        ("Forecast Cost (6 months)", fmt_usd(cost_pred.sum()), "Sum of the six projected months. Each series continues its linear trend (plus the month-of-year pattern with 2+ years of history); a planning estimate, not a statistical model."),
        ("Avg Monthly Cost (last 12)", fmt_usd(last12.mean()), None),
        ("Cost Trend per Month", ("+" if cost_slope >= 0 else "-") + fmt_usd(abs(cost_slope)), None),
        (f"Forecast Usage (6 months)", f"{use_pred.sum():,.0f} {label.split('(')[-1].rstrip(')') if '(' in label else ''}".strip(), label),
    ])
    a, b = st.columns(2)
    with a:
        _forecast_chart(cost_m, cost_pred, "Monthly energy cost and projection (USD)", "fc_cost_chart")
    with b:
        _forecast_chart(use_m, use_pred, f"Monthly usage and projection: {label}", "fc_usage_chart")
    proj = pd.DataFrame({"Month": cost_pred.index.strftime("%Y-%m"), "Projected Cost": cost_pred.values,
                         f"Projected Usage ({label})": use_pred.reindex(cost_pred.index).values})
    show_df(proj, "Six-month projection")


@st.cache_data(ttl=900, show_spinner=False)
def _get_sus_table(name):
    try:
        q = data_client().qschema
        df = data_client().query(f"""
            SELECT t.*, p.property_name FROM {q}.{name} t
            LEFT JOIN {q}.dim_property p ON t.property_id = p.property_id""")
    except Exception:
        return None
    return None if df is None or df.empty else df


def _certification_lifecycle(certs):
    """Work out each certification's status from its expiry date and today's date, so it never depends on the stored cert_status."""
    if certs is None or certs.empty:
        return certs
    df = certs.copy()
    today = pd.Timestamp.today().normalize()
    expiry = pd.to_datetime(df["expiry_date"], errors="coerce")
    awarded = pd.to_datetime(df["awarded_date"], errors="coerce")
    stored = df["cert_status"].astype(str).str.strip() if "cert_status" in df.columns else pd.Series("", index=df.index)
    days = (expiry - today).dt.days
    status = []
    for i in df.index:
        d, ex, aw, old = days[i], expiry[i], awarded[i], stored[i]
        if pd.isna(ex):
            # No expiry date: keep In Progress / Not Certified, otherwise it is still being worked on.
            status.append(old if old in ("In Progress", "Not Certified") else ("In Progress" if pd.isna(aw) else "Active"))
        elif pd.isna(aw) and old in ("In Progress", "Not Certified"):
            status.append(old)
        elif d < 0:
            status.append("Expired")
        elif d <= 30:
            status.append("Expiring Soon")
        else:
            status.append("Active")
    df["cert_status"] = status
    df["days_to_expiry"] = days
    return df


def _cert_days_text(status, days):
    if pd.isna(days):
        return "—"
    days = int(days)
    if status == "Expired":
        return f"Expired {abs(days):,} day{'s' if abs(days) != 1 else ''} ago"
    if days == 0:
        return "Expires today"
    return f"{days:,} day{'s' if days != 1 else ''} left"


def get_sustainability_monthly():
    df = _get_sus_table("fact_property_sustainability_monthly")
    if df is None:
        return None
    df = df.copy()
    df["month"] = pd.to_datetime(df["month_start_date"])
    for c in ["renewable_electricity_pct", "waste_generated_kg", "waste_diverted_kg"]:
        df[c] = pd.to_numeric(df[c], errors="coerce")
    return df


def render_sustainability(start_d, end_d, state):
    page_heading("Sustainability", "Emissions against targets, renewable energy, waste and green certifications.")
    energy = _portfolio_energy("sus")
    if energy is None:
        return
    prop = energy.attrs.get("property_filter", "All Properties")
    total_t = energy["emissions_tco2e"].sum()
    area = energy.drop_duplicates("property_id")["gross_area_sqft"].sum()
    green = _filter_site_data(get_sustainability_monthly(), energy)
    goals = _get_sus_table("fact_property_sustainability_goal")
    certs = _certification_lifecycle(_get_sus_table("fact_property_certification"))
    if prop != "All Properties":
        if goals is not None: goals = goals[goals["property_name"].astype(str) == prop]
        if certs is not None: certs = certs[certs["property_name"].astype(str) == prop]
    renew = diverted = None
    if green is not None and not green.empty:
        w = green["waste_generated_kg"].sum()
        diverted = green["waste_diverted_kg"].sum() / w * 100 if w else None
        renew = green["renewable_electricity_pct"].mean()
    star = None
    if certs is not None:
        sc = pd.to_numeric(certs.loc[certs["certification"].astype(str).eq("ENERGY STAR"), "score_value"], errors="coerce").dropna()
        star = sc.mean() if len(sc) else None
    metric_row([
        ("Carbon Emissions", f"{total_t:,.1f} tCO₂e", "Converted from recorded kg CO₂e"),
        ("Emissions Intensity", f"{energy['emissions_kg_co2e'].sum() / area:,.2f} kg CO₂e/Sqft" if area and area > 0 else "—", None),
        ("Renewable Electricity", f"{renew:,.1f}%" if renew is not None else "—", "Average share of electricity from renewable sources"),
        ("Waste Diverted", f"{diverted:,.1f}%" if diverted is not None else "—", "Share of waste kept out of landfill (recycled or composted)"),
        ("ENERGY STAR Score", f"{star:,.0f}" if star is not None else "—", "Average of certified properties (75+ is high performing)"),
    ])
    detail = _energy_detail(energy)
    trend = get_prepared_energy()
    if prop != "All Properties":
        trend = trend[trend["property_name"] == prop]
    trend = trend.assign(year=trend["month"].dt.year)
    yearly = trend.groupby("year", as_index=False)["emissions_tco2e"].sum()
    a, b = st.columns(2)
    with a:
        em_goal = None
        if goals is not None:
            g = goals[goals["metric"].astype(str).eq("Emissions reduction")]
            if not g.empty:
                em_goal = g.iloc[0]
        if len(yearly) >= 2:
            fig = go.Figure(go.Bar(x=[f"FY {y}" for y in yearly["year"]], y=yearly["emissions_tco2e"], name="Emissions",
                                   marker_color="#2E6DB4", hovertemplate="<b>%{x}</b><br>%{y:,.1f} tCO₂e<extra></extra>", meta="custom_hover"))
            if em_goal is not None:
                by = int(em_goal["baseline_year"]) if pd.notna(em_goal["baseline_year"]) else int(yearly["year"].min())
                if by not in set(yearly["year"]):
                    by = int(yearly["year"].min())
                base = float(yearly.loc[yearly["year"] == by, "emissions_tco2e"].iloc[0])
                ty, red = int(em_goal["target_year"]), float(em_goal["target_value"])
                path_years = list(range(by, ty + 1))
                path = [base * (1 - red / 100 * (y - by) / max(ty - by, 1)) for y in path_years]
                fig.add_trace(go.Scatter(x=[f"FY {y}" for y in path_years], y=path, mode="lines", name=f"Target path (-{red:.0f}% by {ty})",
                                         line=dict(color="#0B3C75", dash="dash"), hovertemplate="<b>%{x}</b><br>Target %{y:,.1f} tCO₂e<extra></extra>", meta="custom_hover"))
            fig.update_layout(title="Emissions vs reduction target (tCO₂e)", legend_title_text="", xaxis_title="")
        else:
            # Only one year of data: a yearly bar says nothing, so show the months against the target level.
            monthly = trend.groupby("month", as_index=False)["emissions_tco2e"].sum()
            fig = go.Figure(go.Bar(x=monthly["month"], y=monthly["emissions_tco2e"], name="Emissions",
                                   marker_color="#2E6DB4", hovertemplate="<b>%{x|%B %Y}</b><br>%{y:,.1f} tCO₂e<extra></extra>", meta="custom_hover"))
            if em_goal is not None and len(monthly):
                red, ty = float(em_goal["target_value"]), int(em_goal["target_year"])
                level = monthly["emissions_tco2e"].mean() * (1 - red / 100)
                fig.add_trace(go.Scatter(x=monthly["month"], y=[level] * len(monthly), mode="lines",
                                         name=f"Monthly level needed by {ty} (-{red:.0f}%)", line=dict(color="#0B3C75", dash="dash"),
                                         hovertemplate=f"Needed by {ty}: %{{y:,.1f}} tCO₂e a month<extra></extra>", meta="custom_hover"))
            fig.update_layout(title="Monthly emissions vs reduction target (tCO₂e)", legend_title_text="", xaxis_title="")
            fig.update_xaxes(tickformat="%b %Y")
        st.plotly_chart(format_plotly_numbers(fig), use_container_width=True, key="sus_year_target")
    with b:
        if green is not None and not green.empty:
            rm = green.groupby("month", as_index=False)["renewable_electricity_pct"].mean()
            fig = px.line(rm, x="month", y="renewable_electricity_pct", markers=True, title="Renewable electricity share (%)")
            fig.update_traces(line_color="#5B9BD5", marker_color="#5B9BD5")
            fig.update_layout(yaxis_range=[0, 100], xaxis_title="", yaxis_title="")
            st.plotly_chart(fig, use_container_width=True, key="sus_renew")
        else:
            st.info("No renewable electricity records are loaded. Run sql/sustainability_sample_data.sql.")
    c, d = st.columns(2)
    with c:
        if green is not None and not green.empty:
            wp = green.groupby("property_name", as_index=False)[["waste_generated_kg", "waste_diverted_kg"]].sum()
            wp["Landfilled"] = wp["waste_generated_kg"] - wp["waste_diverted_kg"]
            wp = wp.rename(columns={"waste_diverted_kg": "Diverted"})
            fig = px.bar(wp, x="property_name", y=["Diverted", "Landfilled"], title="Waste diverted vs landfilled by property (kg)",
                         color_discrete_map={"Diverted": "#2E6DB4", "Landfilled": "#B7D3EE"})
            fig.update_layout(barmode="stack", legend_title_text="", xaxis_title="", yaxis_title="")
            st.plotly_chart(format_plotly_numbers(fig), use_container_width=True, key="sus_waste")
    with d:
        by_comm = energy.groupby("commodity_name", as_index=False)["emissions_tco2e"].sum()
        fig = px.bar(by_comm, x="commodity_name", y="emissions_tco2e", custom_data=["commodity_name"],
                     title="Emissions by energy source (tCO₂e)")
        fig.update_traces(marker_color="#5B9BD5")
        plotly_drilldown(fig, detail, "sus_commodity_detail", "emissions by commodity", "commodity_name")
    if goals is not None and not goals.empty:
        st.markdown("### Sustainability goals")
        rows = []
        for _, g in goals.iterrows():
            m = str(g["metric"])
            cur = None
            if m == "Renewable electricity" and green is not None and not green.empty:
                cur = green.loc[green["property_name"] == g["property_name"], "renewable_electricity_pct"].tail(3).mean()
            elif m == "Waste diversion" and green is not None and not green.empty:
                gg = green[green["property_name"] == g["property_name"]].tail(3)
                tot = gg["waste_generated_kg"].sum()
                cur = gg["waste_diverted_kg"].sum() / tot * 100 if tot else None
            elif m == "Emissions reduction":
                e = get_prepared_energy()
                e = e[e["property_name"] == g["property_name"]]
                ye = e.assign(y=e["month"].dt.year).groupby("y")["emissions_tco2e"].sum()
                if len(ye) >= 2:
                    by = int(g["baseline_year"]) if pd.notna(g["baseline_year"]) and int(g["baseline_year"]) in ye.index else int(ye.index.min())
                    last = int(ye.index[-2]) if ye.index[-1] == pd.Timestamp.today().year else int(ye.index[-1])
                    cur = (1 - ye[last] / ye[by]) * 100 if ye[by] else None
            tgt = float(g["target_value"])
            rows.append({"Property": g["property_name"], "Goal": g["goal_name"], "Target": f"{tgt:,.0f}%",
                         "Current": f"{cur:,.1f}%" if cur is not None and pd.notna(cur) else "—",
                         "Target year": g["target_year"],
                         "Progress": "On track" if cur is not None and pd.notna(cur) and cur >= tgt * 0.6 else ("Behind" if cur is not None and pd.notna(cur) else "No data")})
        gt = pd.DataFrame(rows)
        st.dataframe(gt.style.map(lambda v: "color:#B8453A;font-weight:600" if v == "Behind" else ("color:#2E7D6B;font-weight:600" if v == "On track" else ""), subset=["Progress"]),
                     use_container_width=True, hide_index=True)
    if certs is not None and not certs.empty:
        st.markdown("### Green certifications")
        n_exp = int((certs["cert_status"] == "Expired").sum())
        n_soon = int((certs["cert_status"] == "Expiring Soon").sum())
        c1, c2, c3 = st.columns(3)
        c1.metric("Expired", f"{n_exp:,}", "Renew now" if n_exp else None, delta_color="inverse")
        c2.metric("Expiring within 30 days", f"{n_soon:,}", "Renewal due" if n_soon else None, delta_color="inverse")
        c3.metric("Active", f"{int((certs['cert_status'] == 'Active').sum()):,}")
        view = st.radio("Show", ["All", "Needs renewal", "Active", "In Progress"], horizontal=True, key="green_cert_view")
        shown = certs
        if view == "Needs renewal":
            shown = certs[certs["cert_status"].isin(["Expired", "Expiring Soon"])]
        elif view != "All":
            shown = certs[certs["cert_status"] == view]
        ct = shown[["property_name", "certification", "level_or_score", "awarded_date", "expiry_date", "cert_status"]].copy()
        for dc in ("awarded_date", "expiry_date"):
            ct[dc] = pd.to_datetime(ct[dc], errors="coerce").dt.strftime("%Y-%m-%d").fillna("—")
        ct["days"] = [_cert_days_text(st_, d) for st_, d in zip(shown["cert_status"], shown["days_to_expiry"])]
        colours = {"Active": "color:#2E7D32;font-weight:600", "Expiring Soon": "color:#E67E22;font-weight:700",
                   "Expired": "color:#C62828;font-weight:700", "In Progress": "color:#1E7FD0;font-weight:600"}
        fills = {"Expiring Soon": "background-color:#FFF3E0", "Expired": "background-color:#FDECEA"}
        def _row_fill(row):
            return [fills.get(row["cert_status"], "")] * len(row)
        if ct.empty:
            st.info("No certifications in this view.")
        else:
            st.dataframe(ct.style.apply(_row_fill, axis=1).map(lambda v: colours.get(v, ""), subset=["cert_status"]),
                         use_container_width=True, hide_index=True)
    with st.expander("Emissions detail by meter and period"):
        show_df(detail.drop(columns=["drill_month"]), "Emissions detail")


def render_costs(start_d, end_d, state):
    page_heading("Energy Cost & Trading", "Energy cost by property, commodity and month, with approved budgets, in US dollars.")
    energy = _portfolio_energy("cost")
    if energy is None:
        return
    total = energy["cost_amount"].sum()
    area = energy.drop_duplicates("property_id")["gross_area_sqft"].sum()
    budgets = data_client().property_budget_portfolio_data()
    budget_total = 0.0
    if budgets is not None and not budgets.empty:
        b = budgets[budgets["approval_status"].astype(str).str.lower().eq("approved")].copy()
        if energy.attrs.get("year_filter", "All") != "All":
            b = b[pd.to_numeric(b["fiscal_year"], errors="coerce") == int(energy.attrs["year_filter"])]
        if energy.attrs.get("property_filter", "All Properties") != "All Properties":
            b = b[b["property_name"].astype(str) == energy.attrs["property_filter"]]
        budget_total = float(pd.to_numeric(b["budget_amount"], errors="coerce").fillna(0).sum())
    metric_row([
        ("Total Energy Cost", fmt_usd(total), "From property energy records"),
        ("Cost per Sqft", f"${total / area:,.2f}" if area and area > 0 else "—", "Cost per gross square foot of the selected properties"),
        ("Approved Budget", fmt_usd(budget_total), "Approved budgets only"),
        ("Budget Used", f"{total / budget_total * 100:,.1f}%" if budget_total > 0 else "—", "Actual cost as a share of approved budget"),
    ])
    detail = _energy_detail(energy)
    a, b2 = st.columns(2)
    with a:
        by_comm = energy.groupby("commodity_name", as_index=False)["cost_amount"].sum()
        fig = px.bar(by_comm, x="commodity_name", y="cost_amount", custom_data=["commodity_name"],
                     title="Cost by commodity (USD)")
        plotly_drilldown(fig, detail, "cost_commodity_detail", "cost by commodity", "commodity_name")
    with b2:
        trend = energy.groupby("month", as_index=False)["cost_amount"].sum()
        trend["drill_month"] = trend["month"].dt.strftime("%Y-%m")
        fig = px.line(trend, x="month", y="cost_amount", markers=True, custom_data=["drill_month"],
                      title="Monthly energy cost (USD)")
        plotly_drilldown(fig, detail, "cost_month_detail", "cost by month", "drill_month")
    by_prop = energy.groupby("property_name", as_index=False)["cost_amount"].sum().sort_values("cost_amount", ascending=False)
    fig = px.bar(by_prop, x="property_name", y="cost_amount", custom_data=["property_name"],
                 title="Cost by property (USD)")
    plotly_drilldown(fig, detail, "cost_property_detail", "cost by property", "property_name")
    show_df(detail.drop(columns=["drill_month"]), "Energy cost detail")


def render_geography(start_d, end_d):
    page_heading("Geographical Analysis", "Property energy cost and emissions by state and location.")
    energy = _portfolio_energy("geo", prop=False)
    if energy is None:
        return
    props = (energy.groupby(["property_id", "property_name", "city", "state_code", "latitude", "longitude"], dropna=False, as_index=False)
             .agg(energy_cost_usd=("cost_amount", "sum"), emissions_tco2e=("emissions_tco2e", "sum")))
    states = (energy.groupby(["state_code"], dropna=False, as_index=False)
              .agg(properties=("property_id", "nunique"), energy_cost_usd=("cost_amount", "sum"),
                   emissions_tco2e=("emissions_tco2e", "sum")))
    metric_row([
        ("States", f"{states['state_code'].nunique():,}", None),
        ("Properties", f"{props['property_id'].nunique():,}", None),
        ("Energy Cost", fmt_usd(props["energy_cost_usd"].sum()), None),
        ("Carbon Emissions", f"{props['emissions_tco2e'].sum():,.2f} tCO₂e", None),
    ])
    mapped = props.dropna(subset=["latitude", "longitude"])
    if not mapped.empty:
        fig = px.scatter_geo(mapped, lat="latitude", lon="longitude", hover_name="property_name",
                             size="energy_cost_usd", color="state_code", scope="usa", custom_data=["property_name"],
                             hover_data=["city", "energy_cost_usd", "emissions_tco2e"],
                             title="Energy cost by property location (USD)")
        fig.update_geos(fitbounds="locations", visible=False, showland=True, landcolor="#F2F7FB")
        fig.update_layout(height=520)
        plotly_drilldown(fig, _energy_detail(energy), "geo_property_detail", "energy usage by property", "property_name")
    else:
        fig = px.bar(states, x="state_code", y="energy_cost_usd", title="Energy cost by state (USD)")
        st.plotly_chart(format_plotly_numbers(fig), use_container_width=True, key="geo_state_cost")
    show_df(states.sort_values("energy_cost_usd", ascending=False), "State summary")
    show_df(props.drop(columns=["property_id"]).sort_values("energy_cost_usd", ascending=False), "Property locations")


def render_reports(start_d, end_d, state):
    page_heading("Reports & Insights", "Download property energy, meter, account, contract, budget and savings data.")
    report = st.selectbox("Select report", ["Energy Usage", "Meters", "Utility Accounts", "Contracts", "Budgets", "Savings Initiatives"],
                          key="reports_choice")
    if report == "Energy Usage":
        df = _energy_detail(get_prepared_energy()).drop(columns=["drill_month"])
    elif report == "Meters":
        df = get_property_meters_all()
    elif report == "Utility Accounts":
        df = get_property_accounts_all()
    elif report == "Contracts":
        df = get_all_contracts()
    elif report == "Budgets":
        df = data_client().property_budget_portfolio_data()
    else:
        df = data_client().property_savings_portfolio_data()
    show_df(df, f"{report} report", 10000)


SERVICE_STATUSES = ["Prospect", "Pending", "Confirmed", "Active", "Declined"]
CONFIRMED_STATUSES = ("Confirmed", "Active")


def render_service_confirmations():
    page_heading("Service Confirmations",
                 "Which properties have confirmed your services, which are pending, and which have not been approached.")
    q = data_client().qschema
    try:
        props = data_client().query(f"SELECT property_id, property_name, city, state_code FROM {q}.dim_property")
    except DataAccessError as exc:
        st.error("Unable to load properties."); st.code(str(exc)); return
    try:
        conf = data_client().query(f"""
            SELECT c.*, p.property_name, p.city, p.state_code
            FROM {q}.fact_property_service_confirmation c
            LEFT JOIN {q}.dim_property p ON c.property_id = p.property_id""")
    except Exception:
        st.info("The service confirmation table does not exist yet. Run sql/service_confirmations.sql in the Databricks SQL Editor, then reload this page.")
        return
    total = props["property_id"].nunique()
    if conf.empty:
        conf = pd.DataFrame(columns=["confirmation_id", "property_id", "property_name", "city", "state_code", "service_name",
                                     "confirmation_status", "confirmed_date", "service_start_date", "contact_name", "notes"])
    conf["confirmation_status"] = conf["confirmation_status"].astype(str).str.title()
    by_prop = conf.groupby("property_id")["confirmation_status"].apply(set)
    confirmed_props = {pid for pid, st_set in by_prop.items() if st_set & set(CONFIRMED_STATUSES)}
    active_props = {pid for pid, st_set in by_prop.items() if "Active" in st_set}
    pending_props = {pid for pid, st_set in by_prop.items() if "Pending" in st_set} - confirmed_props
    approached = set(conf["property_id"].astype(str))
    metric_row([
        ("Properties", f"{total:,}", "All properties in your portfolio"),
        ("Confirmed", f"{len(confirmed_props):,}", "Properties with at least one confirmed or active service"),
        ("Receiving Service", f"{len(active_props):,}", "Properties with at least one active service"),
        ("Pending", f"{len(pending_props):,}", "Properties that are waiting to confirm"),
        ("Not Yet Approached", f"{max(total - len(approached), 0):,}", "Properties with no confirmation record at all"),
        ("Confirmation Rate", f"{len(confirmed_props) / total * 100:,.1f}%" if total else "—", "Confirmed properties as a share of all properties"),
    ])
    a, b = st.columns(2)
    with a:
        status_counts = (conf.groupby("confirmation_status")["property_id"].nunique()
                         .reindex(SERVICE_STATUSES, fill_value=0).reset_index())
        status_counts.columns = ["Status", "Properties"]
        fig = px.bar(status_counts, x="Status", y="Properties", title="Properties by confirmation status")
        st.plotly_chart(format_plotly_numbers(fig), use_container_width=True, key="svc_status_chart")
    with b:
        if conf.empty:
            st.info("No confirmation records yet.")
        else:
            svc = (conf[conf["confirmation_status"].isin(CONFIRMED_STATUSES)].groupby("service_name")["property_id"].nunique()
                   .sort_values(ascending=False).reset_index())
            svc.columns = ["Service", "Confirmed properties"]
            if svc.empty:
                st.info("No services have been confirmed yet.")
            else:
                fig = px.bar(svc, x="Service", y="Confirmed properties", title="Confirmed properties by service")
                st.plotly_chart(format_plotly_numbers(fig), use_container_width=True, key="svc_service_chart")

    c1, c2, c3 = st.columns(3)
    status_pick = c1.multiselect("Status", SERVICE_STATUSES, default=[], key="svc_filter_status")
    service_pick = c2.multiselect("Service", sorted(conf["service_name"].dropna().astype(str).unique()), key="svc_filter_service")
    show_unapproached = c3.checkbox("Also list properties not yet approached", value=False, key="svc_unapproached")
    view = conf.copy()
    if status_pick:
        view = view[view["confirmation_status"].isin(status_pick)]
    if service_pick:
        view = view[view["service_name"].isin(service_pick)]
    cols = ["property_name", "city", "state_code", "service_name", "confirmation_status", "confirmed_date",
            "service_start_date", "contact_name", "contact_email", "notes"]
    show_df(view[[c for c in cols if c in view.columns]].sort_values(["property_name", "service_name"]), "Confirmations")
    if show_unapproached:
        missing = props[~props["property_id"].astype(str).isin(approached)].sort_values("property_name")
        show_df(missing[["property_name", "city", "state_code"]], "Properties not yet approached", 2000)

    st.markdown("### Add, edit or delete confirmations")
    render_crud_entity("service_confirmations", "Service Confirmations", None)


def _benchmark_table(energy, label, prior=None):
    """One row per property: annualised intensity per square foot, ranked against the portfolio median."""
    area = (energy.dropna(subset=["gross_area_sqft"]).loc[lambda d: d["gross_area_sqft"] > 0]
            .groupby("property_name")["gross_area_sqft"].max())
    months = energy.groupby("property_name")["month"].nunique().clip(lower=1)
    cost = energy.groupby("property_name")["cost_amount"].sum()
    emis = energy.groupby("property_name")["emissions_kg_co2e"].sum()
    use = energy[energy["commodity_label"] == label].groupby("property_name")["usage_quantity"].sum()
    out = pd.DataFrame({"area": area}).join([cost.rename("cost"), emis.rename("emis"), use.rename("use"), months.rename("months")], how="left")
    out = out.dropna(subset=["area"])
    scale = 12.0 / out["months"].fillna(12)
    out["Usage per Sqft"] = out["use"].fillna(0) * scale / out["area"]
    out["Cost per Sqft ($)"] = out["cost"].fillna(0) * scale / out["area"]
    out["Emissions per Sqft (kg CO2e)"] = out["emis"].fillna(0) * scale / out["area"]
    out["Floor Area (Sqft)"] = out["area"]
    if prior is not None and not prior.empty:
        out["Cost change vs last year"] = prior.reindex(out.index)
    return out.drop(columns=["area", "cost", "emis", "use", "months"]).reset_index().rename(columns={"index": "property_name"})


def _benchmark_bar(df, column, title, key, unit_note=""):
    d = df.sort_values(column, ascending=False)
    median = d[column].median()
    fig = px.bar(d, x="property_name", y=column, title=title)
    fig.add_hline(y=median, line_dash="dash", line_color="#D69B25",
                  annotation_text=f"Portfolio median {median:,.2f}", annotation_position="top left")
    fig.update_layout(xaxis_title="", yaxis_title=unit_note or column)
    st.plotly_chart(format_plotly_numbers(fig), use_container_width=True, key=key)


def render_benchmarking():
    page_heading("Benchmarking",
                 "Compare properties on energy, cost and emissions per square foot, against the portfolio median and last year.")
    energy = _portfolio_energy("bench", prop=False, commodity=True)
    if energy is None:
        return
    label = energy.attrs["commodity"]
    year = energy.attrs.get("year_filter", "All")
    prior_change = None
    if year != "All":
        full = get_prepared_energy()
        cur = full[full["period_start_date"].dt.year == int(year)]
        prev = full[full["period_start_date"].dt.year == int(year) - 1]
        shared = set(cur["month"].dt.month.unique()) & set(prev["month"].dt.month.unique())
        if shared:
            c = cur[cur["month"].dt.month.isin(shared)].groupby("property_name")["cost_amount"].sum()
            p = prev[prev["month"].dt.month.isin(shared)].groupby("property_name")["cost_amount"].sum()
            prior_change = ((c / p.where(p > 0)) - 1.0) * 100.0
    table = _benchmark_table(energy, label, prior_change)
    if table.empty:
        st.info("No property has a floor area recorded, so per-square-foot comparisons are not possible.")
        return
    skipped = energy["property_name"].nunique() - len(table)
    median_cost = table["Cost per Sqft ($)"].median()
    best = table.loc[table["Cost per Sqft ($)"].idxmin(), "property_name"]
    worst = table.loc[table["Cost per Sqft ($)"].idxmax(), "property_name"]
    metric_row([
        ("Properties Compared", f"{len(table):,}", f"{skipped} property(ies) left out because no floor area is recorded" if skipped > 0 else None),
        ("Median Cost per Sqft", f"${median_cost:,.2f}", "Annualised, all commodities"),
        ("Lowest Cost per Sqft", best, f"${table['Cost per Sqft ($)'].min():,.2f} per Sqft"),
        ("Highest Cost per Sqft", worst, f"${table['Cost per Sqft ($)'].max():,.2f} per Sqft"),
    ])
    a, b = st.columns(2)
    with a:
        _benchmark_bar(table, "Cost per Sqft ($)", "Energy cost per square foot (USD, annualised)", "bench_cost", "USD per Sqft")
    with b:
        _benchmark_bar(table, "Usage per Sqft", f"Usage per square foot: {label} (annualised)", "bench_usage", "per Sqft")
    _benchmark_bar(table, "Emissions per Sqft (kg CO2e)", "Emissions per square foot (kg CO2e, annualised)", "bench_emis", "kg CO2e per Sqft")

    for col in ["Cost per Sqft ($)", "Usage per Sqft", "Emissions per Sqft (kg CO2e)"]:
        med = table[col].median()
        table[col.split(" per")[0] + " vs median"] = np.where(med > 0, (table[col] / med - 1.0) * 100.0, np.nan)
    table["Cost rank (1 = lowest)"] = table["Cost per Sqft ($)"].rank(method="min").astype(int)
    med_cost = table["Cost per Sqft ($)"].median()
    table["Flag"] = np.where(table["Cost per Sqft ($)"] > med_cost * 1.2, "Cost 20%+ above median",
                    np.where(table["Cost per Sqft ($)"] < med_cost * 0.8, "Cost 20%+ below median", "Near median"))
    show = ["property_name", "Floor Area (Sqft)", "Cost per Sqft ($)", "Cost vs median", "Cost rank (1 = lowest)",
            "Usage per Sqft", "Usage vs median", "Emissions per Sqft (kg CO2e)", "Emissions vs median", "Flag"]
    if "Cost change vs last year" in table.columns:
        show.insert(5, "Cost change vs last year")
    st.markdown("**How each property compares**")
    show_df(table[show].sort_values("Cost per Sqft ($)", ascending=False), "Benchmarking table")
    _render_benchmark_targets(table)


def _render_benchmark_targets(table):
    """Targets set per property, compared with the actual (annualised) figures above, with add/edit/delete."""
    st.markdown("### Benchmark targets")
    try:
        targets = data_client().query(f"""
            SELECT t.target_id, p.property_name, t.metric, t.target_value, t.unit, t.target_year
            FROM {data_client().qschema}.fact_property_benchmark_target t
            LEFT JOIN {data_client().qschema}.dim_property p ON t.property_id = p.property_id""")
    except Exception:
        st.info("The benchmark targets table does not exist yet. Run sql/benchmark_targets.sql in the Databricks SQL Editor, then reload this page.")
        return
    if not targets.empty:
        actual_cols = {"cost": "Cost per Sqft ($)", "usage": "Usage per Sqft", "emission": "Emissions per Sqft (kg CO2e)"}
        by_prop = table.set_index("property_name")
        rows = []
        for _, t in targets.iterrows():
            metric = str(t["metric"])
            col = next((c for k, c in actual_cols.items() if k in metric.lower()), None)
            tv = pd.to_numeric(t["target_value"], errors="coerce")
            actual = by_prop[col].get(t["property_name"]) if col and t["property_name"] in by_prop.index else None
            status = "No actual figure" if actual is None or pd.isna(actual) or pd.isna(tv) else ("Above target" if actual > tv else "Within target")
            rows.append({"Property": t["property_name"], "Metric": metric, "Target": tv,
                         "Actual (annualised)": None if actual is None or pd.isna(actual) else round(float(actual), 2),
                         "Status": status, "Target year": t["target_year"]})
        res = pd.DataFrame(rows)
        st.dataframe(res.style.map(lambda v: "color:#B3261E;font-weight:700" if v == "Above target" else ("color:#1E8E5A;font-weight:600" if v == "Within target" else ""), subset=["Status"]),
                     use_container_width=True, hide_index=True)
    render_crud_entity("benchmark_targets", "Benchmark Targets", None)


def _pending_requests_table(property_id):
    """Small table of this property's requests that are still waiting for approval."""
    try:
        requests = get_contract_approvals(property_id)
    except DataAccessError as exc:
        st.warning(f"Could not load approval requests: {exc}")
        return
    pending = requests[requests["approval_status"] == "Pending"] if not requests.empty else requests
    if pending.empty:
        return
    st.markdown(f"**Waiting for approval ({len(pending)})**")
    st.caption("These changes are not saved yet. The current contracts below stay as they are until the request is approved on the Contract Portfolio page.")
    cols = ["request_type", "scope", "meter_number", "contract_number", "contract_name",
            "requested_start_date", "requested_end_date", "requested_by", "requested_at"]
    st.dataframe(pending[[c for c in cols if c in pending.columns]].rename(columns=lambda c: c.replace("_", " ").title()),
                 hide_index=True, use_container_width=True)


@st.fragment
def render_contract_management(property_id, meters, direct=False):
    """direct=True (Contract Portfolio page) saves straight to the database.
    direct=False (Property Energy Management page) sends add/extend changes for approval instead."""
    if not direct:
        st.info("New contracts and extensions made here are sent for approval. They are saved and shown on every page only after "
                "they are approved on the Contract Portfolio page.")
        _pending_requests_table(property_id)
    notice = st.session_state.pop("contract_request_notice", None)
    if notice:
        st.success(notice)
    scope = st.radio(
        "Contract Level", ["Property", "Meter"], horizontal=True,
        key=f"contract_scope_{property_id}{'_d' if direct else ''}",
    )
    expiry_days = st.selectbox(
        "Show Contracts Expiring Within", [30, 60, 90], index=0,
        format_func=lambda value: f"Next {value} Days",
        key=f"contract_expiry_window_{property_id}_{scope}{'_d' if direct else ''}",
    )
    try:
        contracts = get_contract_management_data(property_id, scope)
    except DataAccessError as exc:
        st.error("Could not load contract records. Confirm that the contract tables are deployed.")
        st.code(str(exc))
        contracts = pd.DataFrame()

    if not contracts.empty:
        contracts["days_remaining"] = pd.to_numeric(contracts["days_remaining"], errors="coerce")
        expiring = contracts[contracts["days_remaining"].between(0, expiry_days, inclusive="both")].copy()
        st.markdown(f"**Contracts Expiring Within {expiry_days} Days**")
        if expiring.empty:
            st.success(f"No {scope.lower()} contracts are expiring within the next {expiry_days} days.")
        else:
            expiring = expiring.sort_values("days_remaining")
            number_formats = {col: fmt_k for col in expiring.select_dtypes(include=["number"]).columns
                              if col.lower() != "days_remaining"}
            number_formats["days_remaining"] = "{:.0f}".format
            st.dataframe(expiring.style.format(number_formats, na_rep="—"),
                         use_container_width=True, hide_index=True)

        st.markdown("**Edit or Delete Contract**")
        labels = {
            str(row["link_id"]): (
                f"{row.get('contract_number','')} | {clean_test_wording(row.get('contract_name')) or 'Contract'} "
                f"| {pd.to_datetime(row['contract_start_date']).date()} to "
                f"{pd.to_datetime(row['contract_end_date']).date()}"
            )
            for _, row in contracts.iterrows()
        }
        selected_link = st.selectbox(
            "Select contract to manage", list(labels.keys()),
            format_func=lambda value: labels[value],
            key=f"manage_contract_link_{property_id}_{scope}{'_d' if direct else ''}",
        )
        selected = contracts[contracts["link_id"].astype(str) == str(selected_link)].iloc[0]
        _sfx = "_d" if direct else ""
        edit_state = f"contract_edit_open_{property_id}_{scope}{_sfx}"
        if st.session_state.get(edit_state) not in (None, str(selected_link)):
            st.session_state.pop(edit_state, None)   # a different contract was picked: close the old form
        if st.session_state.get(edit_state) != str(selected_link):
            if st.button("Edit Contract", icon=":material/edit:", type="primary",
                         key=f"open_edit_contract_{property_id}_{scope}_{selected_link}{_sfx}"):
                st.session_state[edit_state] = str(selected_link)
                st.rerun(scope="fragment")
        else:
          with st.container(border=True):
            with st.form(f"edit_contract_form_{property_id}_{scope}_{selected_link}{_sfx}", border=False):
                # Title, Save and Close stay pinned at the top while the page scrolls.
                with st.container(key=f"e360sticky_contractedit_{property_id}_{scope}{_sfx}"):
                    _t, _s, _c = st.columns([8, 2, 1])
                    _t.markdown(f'<div class="bill-panel-title">Edit Contract — {html.escape(str(selected.get("contract_number") or ""))}</div>',
                                unsafe_allow_html=True)
                    save_edit = _s.form_submit_button("Save" if direct else "Submit for Approval", type="primary")
                    close_edit = _c.form_submit_button("✕ Close")
                edit_number = st.text_input("Contract Number", value=str(selected.get("contract_number") or ""))
                edit_name = st.text_input("Contract Name", value=clean_test_wording(str(selected.get("contract_name") or "")))
                date_col1, date_col2 = st.columns(2)
                with date_col1:
                    edit_start = st.date_input(
                        "Contract Start Date",
                        value=pd.to_datetime(selected["contract_start_date"]).date(),
                        key=f"edit_contract_start_{property_id}_{scope}_{selected_link}",
                    )
                with date_col2:
                    edit_end = st.date_input(
                        "Contract End Date",
                        value=pd.to_datetime(selected["contract_end_date"]).date(),
                        key=f"edit_contract_end_{property_id}_{scope}_{selected_link}",
                    )
                if close_edit:
                    st.session_state.pop(edit_state, None)
                    st.rerun(scope="fragment")
                if save_edit:
                    if not edit_number.strip() or not edit_name.strip():
                        st.error("Contract Number and Contract Name are required.")
                    elif edit_end < edit_start:
                        st.error("Contract end date cannot be earlier than its start date.")
                    else:
                        try:
                            if direct:
                                update_contract_link(scope, selected_link, edit_number.strip(),
                                                     edit_name.strip(), edit_start, edit_end)
                                st.cache_data.clear()
                                st.session_state["contract_request_notice"] = "Contract updated successfully."
                            else:
                                submit_contract_request(
                                    "Extend / Edit contract", scope, property_id, selected.get("meter_id"), selected_link,
                                    selected.get("contract_id"), edit_number.strip(), edit_name.strip(), None, None,
                                    pd.to_datetime(selected["contract_start_date"]).date(),
                                    pd.to_datetime(selected["contract_end_date"]).date(), edit_start, edit_end, None, None,
                                    None, _current_user())
                                st.session_state["contract_request_notice"] = (
                                    "Your change was sent for approval. The contract keeps its current dates until it is approved.")
                            st.session_state.pop(edit_state, None)
                            st.rerun() if direct else st.rerun(scope="fragment")
                        except DataAccessError as exc:
                            st.error("Could not save the contract." if direct else "Could not send the request for approval.")
                            st.code(str(exc))

        with st.expander("Delete selected contract"):
            st.warning("This removes the selected property/meter contract link. The shared contract record is deleted only when no other links use it.")
            confirm_delete = st.checkbox(
                "I confirm that I want to delete this contract link.",
                key=f"confirm_delete_contract_{property_id}_{scope}_{selected_link}",
            )
            if st.button("Delete Contract", icon=":material/delete:", type="secondary",
                         disabled=not confirm_delete,
                         key=f"delete_contract_{property_id}_{scope}_{selected_link}"):
                try:
                    delete_contract_link(scope, selected_link)
                    st.cache_data.clear()
                    st.success("Contract link deleted successfully.")
                    st.rerun()
                except DataAccessError as exc:
                    st.error("Could not delete the contract.")
                    st.code(str(exc))
    else:
        st.info(f"No {scope.lower()} contracts are currently linked to this property.")

    st.divider()
    try:
        vendors, commodities = get_contract_management_options()
    except DataAccessError as exc:
        st.error("Could not load supplier and commodity options.")
        st.code(str(exc))
        return
    if vendors.empty or commodities.empty:
        st.warning("Add active suppliers and commodities before creating a contract.")
        return

    vendor_options = dict(zip(vendors["vendor_id"].astype(str), vendors["vendor_name"].astype(str)))
    commodity_options = dict(zip(commodities["commodity_id"].astype(str), commodities["commodity_name"].astype(str)))
    add_state = f"contract_add_open_{property_id}_{scope}{'_d' if direct else ''}"
    if not st.session_state.get(add_state):
        if st.button("＋ Add Contract", type="primary", key=f"open_add_contract_{property_id}_{scope}{'_d' if direct else ''}"):
            st.session_state[add_state] = True
            st.rerun(scope="fragment")
        return
    with st.container(border=True):
        with st.form(f"add_contract_form_{property_id}_{scope}{'_d' if direct else ''}", clear_on_submit=True, border=False):
            with st.container(key=f"e360sticky_contractadd_{property_id}_{scope}{'_d' if direct else ''}"):
                _t, _s, _c = st.columns([8, 3, 1])
                _t.markdown('<div class="bill-panel-title">New Contract</div>', unsafe_allow_html=True)
                submitted = _s.form_submit_button("Add Contract" if direct else "Submit for Approval", type="primary")
                close_add = _c.form_submit_button("✕ Close")
            if close_add:
                st.session_state.pop(add_state, None)
                st.rerun(scope="fragment")
            contract_number = st.text_input("Contract Number")
            contract_name = st.text_input("Contract Name")
            supplier_id = st.selectbox("Supplier", list(vendor_options.keys()),
                                       format_func=lambda value: vendor_options[value])
            commodity_id = st.selectbox("Commodity", list(commodity_options.keys()),
                                         format_func=lambda value: commodity_options[value])
            meter_id = None
            if scope == "Meter":
                if meters.empty:
                    st.warning("No meters are available for this property.")
                else:
                    meter_options = dict(zip(
                        meters["meter_id"].astype(str),
                        meters.apply(lambda row: f"{row.get('meter_number','')} | {row.get('meter_name') or row.get('commodity_name') or ''}", axis=1)
                    ))
                    meter_id = st.selectbox("Meter", list(meter_options.keys()),
                                            format_func=lambda value: meter_options[value])
            start_col, end_col = st.columns(2)
            with start_col:
                start_date = st.date_input("Contract Start Date", value=pd.Timestamp.today().date())
            with end_col:
                end_date = st.date_input("Contract End Date", value=(pd.Timestamp.today() + pd.Timedelta(days=365)).date())
            currency_code = st.selectbox("Currency", ["USD", "INR", "CAD", "GBP", "EUR"], index=0)
            auto_renewal = st.checkbox("Auto Renewal")
            renewal_notice_days = st.number_input("Renewal Notice Days", min_value=0, max_value=365, value=30, step=1)
            if submitted:
                if not contract_number.strip() or not contract_name.strip():
                    st.error("Contract Number and Contract Name are required.")
                elif end_date <= start_date:
                    st.error("Contract End Date must be after Contract Start Date.")
                elif scope == "Meter" and not meter_id:
                    st.error("Select a meter for this contract.")
                else:
                    try:
                        if direct:
                            data_client().create_contract_link(
                                scope, property_id, meter_id, contract_number.strip(),
                                contract_name.strip(), supplier_id, commodity_id,
                                start_date, end_date, currency_code, auto_renewal,
                                int(renewal_notice_days),
                            )
                            st.cache_data.clear()
                            st.success("Contract created and linked successfully.")
                        else:
                            submit_contract_request(
                                "New contract", scope, property_id, meter_id, None, None, contract_number.strip(),
                                contract_name.strip(), supplier_id, commodity_id, None, None, start_date, end_date,
                                currency_code, auto_renewal, int(renewal_notice_days), _current_user())
                            st.session_state["contract_request_notice"] = (
                                "The new contract was sent for approval. It will appear on all pages once it is approved.")
                        st.session_state.pop(add_state, None)
                        st.rerun()
                    except DataAccessError as exc:
                        st.error("Could not create the contract." if direct else "Could not send the request for approval.")
                        st.code(str(exc))


def _powerbi_url_ok(url):
    """Only Microsoft Power BI / Fabric report links may be embedded."""
    from urllib.parse import urlparse
    parts = urlparse(str(url).strip())
    host = (parts.hostname or "").lower()
    return parts.scheme == "https" and (host.endswith(".powerbi.com") or host == "powerbi.com"
                                        or host.endswith(".powerbigov.us") or host.endswith("fabric.microsoft.com"))


def render_powerbi():
    page_heading("Dashboard", "Your Energy 360 dashboard, embedded in the app.")
    url = (os.getenv("ENERGY360_POWERBI_URL") or st.session_state.get("powerbi_url_override") or "").strip()
    if not url:
        st.info("No Power BI report is linked yet. Paste the report's embed link below to show it here for this session. "
                "To keep it for everyone, set it as ENERGY360_POWERBI_URL in the app settings.")
        pasted = st.text_input("Power BI report link", placeholder="https://app.powerbi.com/view?r=...", key="powerbi_url_input").strip()
        if pasted:
            if _powerbi_url_ok(pasted):
                st.session_state["powerbi_url_override"] = pasted
                st.rerun()
            else:
                st.error("Use a link that starts with https:// and points to app.powerbi.com.")
        return
    if not _powerbi_url_ok(url):
        st.error("The configured Power BI link is not a valid Power BI address.")
        return
    top = st.columns([5, 1.4])
    top[1].link_button("Open in Power BI", url, use_container_width=True)
    if st.session_state.get("powerbi_url_override") and not os.getenv("ENERGY360_POWERBI_URL"):
        if top[0].button("Change report link", key="powerbi_change"):
            st.session_state.pop("powerbi_url_override", None)
            st.rerun()
    st.components.v1.iframe(url, height=820, scrolling=True)
    st.caption("If the report stays blank, your organisation may require a Power BI sign-in. Use Open in Power BI.")


POWERBI_REPORT_URL = os.getenv("ENERGY360_POWERBI_URL") or (
    "https://app.powerbi.com/links/s6XQtMuUbG?ctid=6c64a2b9-1ece-4dae-be66-4353ed164835&pbi_source=linkShare")


POWERBI_EMBED_URL = (os.getenv("ENERGY360_POWERBI_EMBED_URL") or
    "https://app.powerbi.com/reportEmbed?reportId=27ebee93-528f-4282-84f3-a4fb4d76514b&autoAuth=true"
    "&ctid=6c64a2b9-1ece-4dae-be66-4353ed164835").strip()


def _powerbi_embed_url(text):
    """Accept an embed link or the whole <iframe ...> snippet that Power BI gives out; return a safe https URL or ''."""
    text = (text or "").strip()
    m = re.search(r'src="([^"]+)"', text)
    url = html.unescape(m.group(1) if m else text).strip()
    return url if re.match(r"^https://[A-Za-z0-9.-]*\.powerbi\.com/", url) else ""


def render_powerbi_report():
    page_heading("Power BI", "Interactive Energy 360 Power BI report.")
    pasted = _powerbi_embed_url(st.session_state.get("powerbi_embed_input", ""))
    embed = POWERBI_EMBED_URL or pasted
    if embed:
        st.components.v1.iframe(embed, height=780, scrolling=True)
        with st.expander("Report not showing?"):
            st.write("Power BI shows a blocked or blank frame when the link is not an embed link. "
                     "Use File, Embed report, Website or portal in Power BI and paste that link here.")
            st.text_input("Power BI embed link", key="powerbi_embed_input")
            st.link_button("Open report in Power BI", POWERBI_REPORT_URL)
        return
    # A share link cannot be displayed inside another page, so the report needs Power BI's embed link.
    with st.container(border=True):
        st.markdown("### Show the report here")
        st.write("In Power BI open the report, then File, Embed report, Website or portal. "
                 "Paste the link it gives you (or the whole iframe code) below.")
        st.text_input("Power BI embed link", key="powerbi_embed_input")
        st.link_button("Open report in Power BI instead", POWERBI_REPORT_URL)


def _databricks_embed_url(text):
    """Turn a dashboard link or <iframe ...> snippet into its embed URL; '' if it is not a Databricks dashboard."""
    text = (text or "").strip()
    m = re.search(r'src="([^"]+)"', text)
    url = html.unescape(m.group(1) if m else text).strip()
    m = re.match(r"^https://([A-Za-z0-9.-]+\.(?:databricks\.com|azuredatabricks\.net))/(?:embed/|sql/)?"
                 r"dashboardsv3/([A-Za-z0-9]+)[^?#]*(\?[^#]*)?", url)
    if not m:
        return ""
    return f"https://{m.group(1)}/embed/dashboardsv3/{m.group(2)}{m.group(3) or ''}"


def render_databricks_dashboard():
    page_heading("Databricks", "Energy 360 Databricks dashboard.")
    configured = _databricks_embed_url(os.getenv("ENERGY360_DATABRICKS_DASHBOARD_URL"))
    embed = configured or _databricks_embed_url(st.session_state.get("databricks_dashboard_input", ""))
    if embed:
        st.components.v1.iframe(embed, height=780, scrolling=True)
        st.link_button("Open in Databricks", embed.replace("/embed/", "/"))
        return
    with st.container(border=True):
        st.markdown("### Show the dashboard here")
        st.text_input("Databricks dashboard link", key="databricks_dashboard_input")
        if st.session_state.get("databricks_dashboard_input"):
            st.error("That is not a Databricks dashboard link.")


def render_bill_import():
    page_heading("Bill Import", "Pick a Databricks folder and every bill PDF in it is filed under its property, account, meter and commodity.")
    _render_bill_import_page()


@st.fragment
def _render_contract_approvals():
    """Requests sent from Property Energy Management. Approving applies the change to the contract tables."""
    notice = st.session_state.pop("contract_decision_notice", None)
    if notice:
        st.success(notice)
    try:
        requests = get_contract_approvals()
    except DataAccessError as exc:
        st.error("Could not load approval requests. Run sql/contract_approvals.sql and give the app MODIFY on the table.")
        st.code(str(exc))
        return
    if requests.empty:
        st.info("No approval requests yet. New or extended contracts from Property Energy Management will show up here.")
        return
    status = requests["approval_status"].astype(str)
    k1, k2, k3 = st.columns(3)
    k1.metric("Waiting for approval", f"{int((status == 'Pending').sum()):,}")
    k2.metric("Approved", f"{int((status == 'Approved').sum()):,}")
    k3.metric("Rejected", f"{int((status == 'Rejected').sum()):,}")
    view = st.radio("Show", ["Pending", "Approved", "Rejected", "All"], horizontal=True, key="contract_approval_filter")
    shown = requests if view == "All" else requests[status == view]
    if shown.empty:
        st.info(f"No {view.lower()} requests.")
        return
    cols = ["approval_status", "request_type", "property_name", "scope", "meter_number", "contract_number", "contract_name",
            "supplier_name", "commodity_name", "current_start_date", "current_end_date", "requested_start_date",
            "requested_end_date", "requested_by", "requested_at", "decided_by", "decided_at", "decision_note"]
    table = shown[[c for c in cols if c in shown.columns]].copy()
    for c in table.columns:
        if "date" in c or c.endswith("_at"):
            table[c] = pd.to_datetime(table[c], errors="coerce").dt.strftime("%Y-%m-%d").fillna("")
    is_pending = (shown["approval_status"].astype(str) == "Pending").values
    table = table.rename(columns=lambda c: c.replace("_", " ").title())
    if not is_pending.any():
        st.dataframe(table, hide_index=True, use_container_width=True)
        return
    table.insert(0, "Select", [False] * len(table))
    # Inside a form, ticking a box does not reload anything; the page only works when a button is pressed.
    with st.form(f"capr_form_{view}", border=False):
        edited = st.data_editor(
            table, hide_index=True, use_container_width=True, key=f"capr_pick_{view}_{len(table)}",
            disabled=[c for c in table.columns if c != "Select"],
            column_config={"Select": st.column_config.CheckboxColumn("Select", width="small")})
        note = st.text_input("Note (optional, saved with each decision)", key="capr_note_bulk")
        b1, b2, _ = st.columns([1.2, 1.2, 3])
        do_ok = b1.form_submit_button("Approve selected", icon=":material/check_circle:", type="primary", use_container_width=True)
        do_no = b2.form_submit_button("Reject selected", icon=":material/cancel:", use_container_width=True)
    if do_ok or do_no:
        flag = bool(do_ok)
        flags = edited["Select"].tolist()
        chosen = shown.iloc[[i for i, v in enumerate(flags) if v and is_pending[i]]]
        if chosen.empty:
            st.warning("Tick at least one waiting request first.")
            return
        if flag:
            key = chosen["contract_number"].astype(str) + " / " + (chosen["meter_number"].fillna("").astype(str) if "meter_number" in chosen.columns else "")
            dup = sorted(set(key[key.duplicated(keep=False)]))
            if dup:
                st.error("Only one change can be approved per contract. You ticked more than one for: " + ", ".join(dup) +
                         ". Untick the extras and approve again.")
                return
        chosen = chosen.sort_values("requested_at") if "requested_at" in chosen.columns else chosen
        done, errors = 0, []
        for _, r in chosen.iterrows():
            try:
                data_client().decide_contract_request(str(r["approval_id"]), flag, _current_user(), note)
                done += 1
            except DataAccessError as exc:
                errors.append(f"{r['contract_number']}: {exc}")
        st.cache_data.clear()
        clear_property_crud_cache()
        if done:
            st.session_state["contract_decision_notice"] = (
                f"{done} request(s) approved and saved to all pages." if flag else f"{done} request(s) rejected. No changes were made.")
        if errors:
            st.error("\n".join(errors))
        else:
            st.rerun()


def _render_contract_direct_edit():
    """Add, edit or extend contracts here and they are saved straight to the database, no approval needed."""
    st.info("Changes made here are saved immediately and show on every page.")
    try:
        properties = get_property_list()
    except DataAccessError as exc:
        st.error(str(exc))
        return
    if properties.empty:
        st.warning("No properties found.")
        return
    names = dict(zip(properties["property_id"].astype(str), properties["property_name"].astype(str)))
    pid = st.selectbox("Property", list(names), format_func=lambda x: names[x], key="contract_direct_property")
    render_contract_management(pid, get_property_meters(pid), direct=True)


def render_contract_portfolio():
    page_heading(
        "Contract Portfolio",
        "Complete contract register across all properties and meters, with duration and expiry monitoring.",
    )
    try:
        waiting = int((get_contract_approvals()["approval_status"].astype(str) == "Pending").sum())
    except Exception:
        waiting = 0
    t_register, t_approvals, t_manage = st.tabs(
        ["Contract Register", f"Approvals ({waiting} waiting)" if waiting else "Approvals", "Add / Edit Contracts"])
    with t_register:
        _render_contract_register()
    with t_approvals:
        _render_contract_approvals()
    with t_manage:
        _render_contract_direct_edit()


def _render_contract_register():
    try:
        contracts = get_all_contracts()
    except DataAccessError as exc:
        st.error("Unable to load the complete contract register.")
        st.code(str(exc))
        return

    if contracts.empty:
        st.info("No contracts are currently available in the contract master.")
        return

    contracts = contracts.copy()
    contracts["contract_duration_days"] = pd.to_numeric(
        contracts["contract_duration_days"], errors="coerce"
    )
    # Recalculate remaining days from the displayed contract end date so that
    # KPI counts, filters and row highlighting all use the same date basis.
    # Use the application business date (India) rather than a potentially
    # different SQL session timezone or stale cached days_remaining value.
    today = pd.Timestamp.now(tz="Asia/Kolkata").date()
    end_dates = pd.to_datetime(contracts["contract_end_date"], errors="coerce").dt.date
    contracts["days_remaining"] = end_dates.apply(
        lambda end_date: (end_date - today).days if pd.notna(end_date) else float("nan")
    )
    contract_level = st.radio(
        "Contract Type",
        ["Property", "Meter"],
        horizontal=True,
        key="contract_portfolio_level",
    )
    if "linked_to" in contracts.columns:
        if contract_level == "Property":
            contracts = contracts[contracts["linked_to"].astype(str).str.lower() == "property"].copy()
        else:
            contracts = contracts[contracts["linked_to"].astype(str).str.lower().str.startswith("meter")].copy()

    if contracts.empty:
        st.info(f"No records are available for {contract_level.lower()}.")
        return

    total = len(contracts)
    expired_or_30 = int((contracts["days_remaining"] <= 30).sum())
    expiring_31_60 = int(contracts["days_remaining"].between(31, 60).sum())
    healthy = int((contracts["days_remaining"] > 60).sum())
    k1, k2, k3, k4 = st.columns(4)
    k1.metric("Total Contracts", f"{total:,}")
    k2.metric("Expired / Expiring Within 30 Days", f"{expired_or_30:,}")
    k3.metric("Expiring In 31–60 Days", f"{expiring_31_60:,}")
    k4.metric("More Than 60 Days", f"{healthy:,}")

    st.markdown("**Expiry Status Legend**")
    st.markdown(
        '<span style="background:#FDE2E2;color:#991B1B;padding:5px 10px;border-radius:6px;">'
        'Red: Expired / 0–30 Days</span> &nbsp; '
        '<span style="background:#FFEDD5;color:#9A3412;padding:5px 10px;border-radius:6px;">'
        'Orange: 31–60 Days</span> &nbsp; '
        '<span style="background:#DCFCE7;color:#166534;padding:5px 10px;border-radius:6px;">'
        'Green: More Than 60 Days</span>',
        unsafe_allow_html=True,
    )

    search_col, status_col = st.columns([2, 1])
    with search_col:
        search = st.text_input("Search Contracts", placeholder="Contract, supplier or property")
    with status_col:
        expiry_filter = st.selectbox(
            "Expiry Filter",
            ["All Contracts", "Expired / 0–30 Days", "31–60 Days", "More Than 60 Days"],
        )

    filtered = contracts.copy()
    if search.strip():
        term = search.strip().lower()
        searchable = ["contract_number", "contract_name", "supplier_name",
                      "commodity_name", "property_name", "linked_to"]
        mask = pd.Series(False, index=filtered.index)
        for col in searchable:
            if col in filtered.columns:
                mask |= filtered[col].fillna("").astype(str).str.lower().str.contains(
                    term, regex=False
                )
        filtered = filtered[mask]
    if expiry_filter == "Expired / 0–30 Days":
        filtered = filtered[filtered["days_remaining"] <= 30]
    elif expiry_filter == "31–60 Days":
        filtered = filtered[filtered["days_remaining"].between(31, 60)]
    elif expiry_filter == "More Than 60 Days":
        filtered = filtered[filtered["days_remaining"] > 60]

    display_cols = [
        "property_name", "contract_number", "contract_name", "supplier_name",
        "commodity_name", "linked_to", "contract_start_date", "contract_end_date",
        "contract_duration_days", "days_remaining", "auto_renewal_flag",
        "contract_status",
    ]
    display_cols = [col for col in display_cols if col in filtered.columns]
    display = filtered[display_cols].copy()
    for col in ["contract_start_date", "contract_end_date"]:
        if col in display.columns:
            display[col] = pd.to_datetime(display[col], errors="coerce").dt.strftime("%Y-%m-%d").fillna("—")

    rename = {
        "contract_number": "Contract Number",
        "contract_name": "Contract Name",
        "supplier_name": "Supplier",
        "commodity_name": "Commodity",
        "property_name": "Property Name",
        "linked_to": "Linked To",
        "contract_start_date": "Start Date",
        "contract_end_date": "End Date",
        "contract_duration_days": "Contract Duration (Days)",
        "days_remaining": "Days Remaining",
        "auto_renewal_flag": "Auto Renewal",
        "contract_status": "Contract Status",
    }
    display = display.rename(columns=rename)

    def property_expiry_style(row):
        days = row.get("Days Remaining")
        if pd.isna(days):
            color = "background-color: #E5E7EB; color: #374151;"
        elif days <= 30:
            color = "background-color: #FDE2E2; color: #991B1B; font-weight: 700;"
        elif days <= 60:
            color = "background-color: #FFEDD5; color: #9A3412; font-weight: 700;"
        else:
            color = "background-color: #DCFCE7; color: #166534; font-weight: 700;"
        return [
            color if col == "Property Name" else ""
            for col in row.index
        ]

    st.markdown(f"**{contract_level} ({len(display):,} Records)**")
    if display.empty:
        st.info("No contracts match the selected search and expiry filter.")
    else:
        formatters = {}
        for col in ["Contract Duration (Days)", "Days Remaining"]:
            if col in display.columns:
                formatters[col] = lambda value: "—" if pd.isna(value) else f"{int(value):,}"
        styled = display.style.apply(property_expiry_style, axis=1).format(
            formatters, na_rep="—"
        )
        st.dataframe(styled, use_container_width=True, hide_index=True)
        st.download_button(
            "Download Complete Contract List CSV",
            filtered.to_csv(index=False).encode("utf-8"),
            file_name=f"energy360_{contract_level.lower().replace(' ', '_')}.csv",
            mime="text/csv",
            key="download_contract_portfolio",
        )


def _property_page_context(page_key):
    """Use the same property master and labels as Property Energy Management."""
    properties = get_property_list()
    if properties.empty:
        st.warning("No properties were found in dim_property.")
        return None, None
    property_ids = properties["property_id"].astype(str).tolist()
    def _label(pid):
        row = properties.loc[properties["property_id"].astype(str) == str(pid)].iloc[0]
        place = ", ".join(str(v) for v in [row.get("city"), row.get("state_code")]
                          if pd.notna(v) and str(v).strip())
        return f"{row.get('property_name', pid)} | {place} | {pid}"
    default_id = st.session_state.get("selected_energy_property", property_ids[0])
    if default_id not in property_ids:
        default_id = property_ids[0]
    selected_id = st.selectbox("Select property", property_ids,
        index=property_ids.index(default_id), format_func=_label,
        key=f"{page_key}_property_selector")
    st.session_state["selected_energy_property"] = selected_id
    prop = properties.loc[properties["property_id"].astype(str) == selected_id].iloc[0]
    st.markdown(
        f'<div class="property-detail-line"><span class="property-type">{html.escape(str(prop.get("property_type") or "Property"))}</span>'
        f'<span>{html.escape(str(prop.get("address_line_1") or ""))}</span>'
        f'<span>{html.escape(str(prop.get("city") or ""))}, {html.escape(str(prop.get("state_code") or ""))} '
        f'{html.escape(str(prop.get("postal_code") or ""))}</span></div>',
        unsafe_allow_html=True)
    return selected_id, prop


def _compliance_actual(metric_name, report):
    """Pick the reported value that matches a standard's metric. Returns (value, unit)."""
    m = str(metric_name or "").lower()
    def num(key):
        v = pd.to_numeric(report.get(key), errors="coerce")
        return None if pd.isna(v) else float(v)
    def unit(key):
        u = report.get(key)
        return "" if u is None or (isinstance(u, float) and pd.isna(u)) else str(u)
    if "water" in m:
        if num("water_use_intensity") is not None:
            return num("water_use_intensity"), unit("water_intensity_unit")
        return num("water_use_value"), unit("water_use_unit")
    if any(k in m for k in ("ghg", "emission", "carbon", "co2")):
        return num("emissions_tco2e"), "tCO2e"
    if "eui" in m or "intensity" in m:
        if num("energy_use_intensity") is not None:
            return num("energy_use_intensity"), unit("energy_intensity_unit")
    if num("energy_use_intensity") is not None and ("eui" in m or "intensity" in m):
        return num("energy_use_intensity"), unit("energy_intensity_unit")
    return num("energy_use_value"), unit("energy_use_unit")


def _compliance_issue_table(obligations, reports):
    """Obligations with the allowed threshold, the latest actual value and the issue (if any)."""
    latest = {}
    if reports is not None and not reports.empty:
        rep = reports.copy()
        rep["reporting_period_end"] = pd.to_datetime(rep["reporting_period_end"], errors="coerce")
        rep = rep.sort_values("reporting_period_end", ascending=False)
        for _, r in rep.iterrows():
            latest.setdefault(str(r["obligation_id"]), r.to_dict())
    ops = {"<=": "\u2264", ">=": "\u2265", "<": "<", ">": ">", "=": "="}
    rows = []
    for _, o in obligations.iterrows():
        op = str(o.get("threshold_operator") or "").strip()
        thr = pd.to_numeric(o.get("threshold_value"), errors="coerce")
        unit = str(o.get("metric_unit") or "").strip()
        unit = "" if unit.lower() == "nan" else unit
        report = latest.get(str(o.get("obligation_id")))
        actual, actual_unit = (None, "")
        if report is not None:
            actual, actual_unit = _compliance_actual(o.get("metric_name"), report)
        unit_txt = unit or actual_unit
        if op.upper() == "DISCLOSE" or not op:
            allowed = "Disclosure only"
        elif pd.isna(thr):
            allowed = "Not set"
        else:
            allowed = f"{ops.get(op, op)} {thr:,.2f}".rstrip("0").rstrip(".") + (f" {unit_txt}" if unit_txt else "")
        breach, issue = False, ""
        if op.upper() == "DISCLOSE" or not op or pd.isna(thr):
            issue = "" if report is not None else "No report submitted yet"
        elif actual is None:
            issue = "No actual value reported yet"
        else:
            t = float(thr)
            breach = {"<=": actual > t, "<": actual >= t, ">=": actual < t, ">": actual <= t,
                      "=": actual != t}.get(op, False)
            if breach:
                diff = abs(actual - t)
                pct = f" ({diff / abs(t) * 100:.1f}%)" if t else ""
                u = f" {unit_txt}" if unit_txt else ""
                if op in ("<=", "<"):
                    issue = f"Actual {actual:,.2f}{u} is above the allowed {t:,.2f} by {diff:,.2f}{pct}"
                elif op in (">=", ">"):
                    issue = f"Actual {actual:,.2f}{u} is below the required {t:,.2f} by {diff:,.2f}{pct}"
                else:
                    issue = f"Actual {actual:,.2f}{u} does not match the required {t:,.2f}"
        rows.append({
            "Standard": o.get("standard_name"), "Jurisdiction": o.get("jurisdiction_name"),
            "Metric": o.get("metric_name"), "Allowed threshold": allowed,
            "Actual value": (f"{actual:,.2f}" + (f" {unit_txt}" if unit_txt else "")) if actual is not None else "\u2014",
            "Issue": issue or ("Within threshold" if actual is not None and not pd.isna(thr) and op.upper() != "DISCLOSE" else issue),
            "Status": o.get("compliance_status"), "Frequency": o.get("reporting_frequency"),
            "Next due": o.get("next_submission_due_date"), "Owner": o.get("responsible_owner"),
            "_breach": breach,
        })
    df = pd.DataFrame(rows)
    flags = df.pop("_breach")

    def style(frame):
        out = pd.DataFrame("", index=frame.index, columns=frame.columns)
        for i in frame.index:
            if flags.loc[i]:
                out.loc[i, "Actual value"] = "color:#c62828;font-weight:700"
                out.loc[i, "Issue"] = "color:#c62828;font-weight:600"
            elif frame.loc[i, "Issue"] == "Within threshold":
                out.loc[i, "Issue"] = "color:#2e7d32"
        return out
    return df.style.apply(style, axis=None)


def render_energy_compliance():
    try:
        property_id, prop = _property_page_context("compliance")
        if property_id is None:
            return
        energy = get_property_energy(property_id)
    except DataAccessError as exc:
        st.error("Could not load property energy data.")
        st.code(str(exc))
        return

    # All compliance visuals below are scoped to the property selected above.
    # Do not show the all-properties portfolio table on this property-level page.
    st.subheader(f"Building Performance Overview — {prop.get('property_name', property_id)}")
    area = pd.to_numeric(pd.Series([prop.get("gross_area_sqft")]), errors="coerce").iloc[0]
    frame = energy.copy()
    if not frame.empty:
        for col in ["usage_quantity", "emissions_kg_co2e", "cost_amount"]:
            frame[col] = pd.to_numeric(frame[col], errors="coerce").fillna(0)
    water_mask = frame["commodity_name"].astype(str).str.contains("water", case=False, na=False) if not frame.empty else pd.Series(dtype=bool)
    water = frame.loc[water_mask] if not frame.empty else frame
    non_water = frame.loc[~water_mask] if not frame.empty else frame
    water_total = float(water["usage_quantity"].sum()) if not water.empty else 0.0
    water_units = ", ".join(sorted(water["usage_unit"].dropna().astype(str).unique())) if not water.empty else "No water records"
    emissions = float(frame["emissions_kg_co2e"].sum()) / 1000 if not frame.empty else 0.0
    metric_row([
        ("Energy Commodities", f"{non_water['commodity_id'].nunique():,}" if not non_water.empty else "0", "Distinct non-water commodities recorded."),
        ("Water Usage", f"{water_total:,.2f}", water_units),
        ("Emissions", f"{emissions:,.2f} tCO2e", "Converted from recorded kg CO2e."),
        ("Gross Building Area", f"{float(area):,.0f} Sqft" if pd.notna(area) else "Not provided", "From dim_property."),
    ])
    st.subheader("Energy and Water Benchmarking Data")
    if frame.empty:
        st.info("No property energy usage is available for this property.")
    else:
        by_commodity = frame.groupby(["commodity_name", "usage_unit"], dropna=False, as_index=False).agg(
            usage=("usage_quantity", "sum"), emissions_kg_co2e=("emissions_kg_co2e", "sum"),
            cost=("cost_amount", "sum"))
        st.dataframe(by_commodity, use_container_width=True, hide_index=True)
        monthly = frame.copy()
        monthly["period_start_date"] = pd.to_datetime(monthly["period_start_date"], errors="coerce")
        monthly["reporting_month"] = monthly["period_start_date"].dt.to_period("M").astype(str)
        trend = monthly.groupby(["reporting_month", "commodity_name"], as_index=False)["usage_quantity"].sum()
        if not trend.empty:
            fig = px.line(trend, x="reporting_month", y="usage_quantity", color="commodity_name",
                          markers=True, title="Monthly Property Usage by Commodity")
            fig.update_layout(height=330, paper_bgcolor="white", plot_bgcolor="white",
                              margin=dict(l=10, r=10, t=45, b=10))
            st.plotly_chart(fig, use_container_width=True, key=f"compliance_usage_{property_id}")

    st.subheader("Compliance Obligations and Reporting")
    try:
        obligations = get_property_obligations(property_id)
        reports = get_property_reports(property_id)
        if obligations.empty:
            st.info("No compliance obligations are configured for this property yet. Deploy the compliance SQL tables and add verified standards and property obligations.")
        else:
            st.dataframe(_compliance_issue_table(obligations, reports), use_container_width=True, hide_index=True)
        if not reports.empty:
            st.markdown("**Submitted / Prepared Reports**")
            st.dataframe(reports, use_container_width=True, hide_index=True)
    except DataAccessError as exc:
        st.warning("Compliance tracking tables are not available yet. Run sql/property_compliance_and_budgeting.sql.")
        st.caption(str(exc))
    st.subheader("Manage Compliance Records")
    t_obl, t_rep, t_std = st.tabs(["Obligations", "Reports", "Standards"])
    with t_obl:
        render_crud_entity("compliance_obligations", "Obligations", property_id)
    with t_rep:
        render_crud_entity("compliance_reports", "Reports", property_id)
    with t_std:
        render_crud_entity("compliance_standards", "Standards", None)
    if pd.isna(area) or float(area) <= 0:
        st.warning("Gross building area is missing. Add it to dim_property before calculating area-normalized performance indicators such as EUI.")


def render_budgets_savings():
    """Budget vs actual and target vs realized savings portfolio dashboard."""
    try:
        properties = get_property_list()
        if properties.empty:
            st.warning("No properties were found in dim_property.")
            return
        property_ids = properties["property_id"].astype(str).tolist()

        def _property_label(pid):
            if pid == "ALL":
                return "All Properties"
            row = properties.loc[properties["property_id"].astype(str) == str(pid)].iloc[0]
            place = ", ".join(str(v) for v in [row.get("city"), row.get("state_code")]
                              if pd.notna(v) and str(v).strip())
            return f"{row.get('property_name', pid)} | {place} | {pid}"

        default_id = st.session_state.get("selected_energy_property", property_ids[0])
        if default_id not in property_ids:
            default_id = property_ids[0]
        selection_options = property_ids
        selected_property = st.selectbox(
            "Select property", selection_options,
            index=selection_options.index(default_id),
            format_func=_property_label, key="budget_savings_property_selector"
        )
        st.session_state["selected_energy_property"] = selected_property
        prop = properties.loc[properties["property_id"].astype(str) == selected_property].iloc[0]
        st.markdown(
            f'<div class="property-detail-line"><span class="property-type">{html.escape(str(prop.get("property_type") or "Property"))}</span>'
            f'<span>{html.escape(str(prop.get("address_line_1") or ""))}</span>'
            f'<span>{html.escape(str(prop.get("city") or ""))}, {html.escape(str(prop.get("state_code") or ""))} '
            f'{html.escape(str(prop.get("postal_code") or ""))}</span></div>',
            unsafe_allow_html=True
        )

        budgets_all = data_client().property_budget_portfolio_data()
        savings_all = data_client().property_savings_portfolio_data()
        actual_frames = []
        for pid in [selected_property]:
            actual_frame = get_property_energy(pid)
            if actual_frame is not None and not actual_frame.empty:
                actual_frame = actual_frame.copy()
                actual_frame["property_id"] = pid
                prop_row = properties.loc[properties["property_id"].astype(str) == pid].iloc[0]
                actual_frame["property_name"] = prop_row.get("property_name", pid)
                actual_frames.append(actual_frame)
        actual_all = pd.concat(actual_frames, ignore_index=True) if actual_frames else pd.DataFrame()
    except DataAccessError as exc:
        st.error("Could not load budget, savings or actual energy data.")
        st.code(str(exc))
        return

    view = st.radio(
        "Budgets / Savings", ["Budgets", "Savings"], horizontal=True,
        key="budget_savings_view"
    )
    property_filter_ids = [selected_property]

    if view == "Budgets":
        st.subheader("Budget vs Actual Energy Cost")

        budget_rows = budgets_all.copy()
        if not budget_rows.empty:
            budget_rows = budget_rows[budget_rows["property_id"].astype(str).isin(property_filter_ids)].copy()
        if not budget_rows.empty:
            budget_rows["fiscal_year"] = pd.to_numeric(budget_rows["fiscal_year"], errors="coerce")
            year_options = sorted(budget_rows["fiscal_year"].dropna().astype(int).unique().tolist())
        else:
            year_options = []
        f1, f2, f3 = st.columns(3)
        with f1:
            selected_year = st.selectbox("Fiscal Year", ["All"] + year_options, key="budget_fiscal_year")
        with f2:
            selected_commodity = st.selectbox(
                "Commodity", ["All"] + (sorted(actual_all["commodity_name"].dropna().astype(str).unique().tolist())
                if not actual_all.empty and "commodity_name" in actual_all else []),
                key="budget_commodity_filter"
            )
        with f3:
            selected_status = st.selectbox(
                "Budget Status", ["All", "Approved", "Submitted", "Draft", "Rejected"],
                key="budget_status_filter"
            )

        if not budget_rows.empty:
            if selected_year != "All":
                budget_rows = budget_rows[budget_rows["fiscal_year"] == int(selected_year)]
            if selected_status != "All":
                budget_rows = budget_rows[budget_rows["approval_status"].astype(str).str.title() == selected_status]
        actual = actual_all.copy()
        if not actual.empty:
            actual["cost_amount"] = pd.to_numeric(actual["cost_amount"], errors="coerce").fillna(0)
            actual["period_start_date"] = pd.to_datetime(actual["period_start_date"], errors="coerce")
            actual["period_end_date"] = pd.to_datetime(actual["period_end_date"], errors="coerce")
            if selected_commodity != "All":
                actual = actual[actual["commodity_name"].astype(str) == selected_commodity]

        comparison_rows = []
        for _, budget in budget_rows.iterrows():
            start_date = pd.to_datetime(budget.get("period_start_date"), errors="coerce")
            end_date = pd.to_datetime(budget.get("period_end_date"), errors="coerce")
            matched = actual[actual["property_id"].astype(str) == str(budget["property_id"])] if not actual.empty else actual
            if pd.notna(start_date) and pd.notna(end_date) and not matched.empty:
                matched = matched[(matched["period_start_date"] >= start_date) & (matched["period_end_date"] <= end_date)]
            if pd.notna(budget.get("commodity_id")) and str(budget.get("commodity_id")).strip():
                matched = matched[matched["commodity_id"].astype(str) == str(budget["commodity_id"])]
            elif selected_commodity != "All" and not matched.empty:
                matched = matched[matched["commodity_name"].astype(str) == selected_commodity]
            actual_cost = float(matched["cost_amount"].sum()) if not matched.empty else 0.0
            budget_amount = float(pd.to_numeric(pd.Series([budget.get("budget_amount")]), errors="coerce").fillna(0).iloc[0])
            row = budget.to_dict()
            row.update({
                "actual_cost": actual_cost,
                "variance_amount": actual_cost - budget_amount,
                "remaining_budget": budget_amount - actual_cost,
                "utilization_pct": actual_cost / budget_amount * 100 if budget_amount > 0 else None,
            })
            comparison_rows.append(row)
        comparison = pd.DataFrame(comparison_rows)

        approved = comparison[
            comparison["approval_status"].astype(str).str.lower().eq("approved")
        ] if not comparison.empty and "approval_status" in comparison else pd.DataFrame()
        total_budget = float(pd.to_numeric(approved.get("budget_amount", pd.Series(dtype=float)), errors="coerce").fillna(0).sum())
        total_actual = float(pd.to_numeric(approved.get("actual_cost", pd.Series(dtype=float)), errors="coerce").fillna(0).sum())
        remaining = total_budget - total_actual
        utilization = total_actual / total_budget * 100 if total_budget > 0 else 0
        metric_row([
            ("Approved Budget", fmt_usd(total_budget), "Approved budgets only"),
            ("Actual Cost", fmt_usd(total_actual), "Matched reporting periods"),
            ("Remaining / (Overrun)", fmt_usd(remaining), "Negative means over budget"),
            ("Budget Utilization", f"{utilization:,.1f}%", "Actual cost / approved budget"),
        ])

        if comparison.empty:
            st.info("No budget records match the selected filters. Add a budget or change the filters.")
        else:
            st.subheader("Monthly Budget vs Actual Cost")
            # Allocate budget evenly over the months in its reporting period.
            monthly_budget_rows = []
            for _, budget_row in budget_rows.iterrows():
                start = pd.to_datetime(budget_row.get("period_start_date"), errors="coerce")
                end = pd.to_datetime(budget_row.get("period_end_date"), errors="coerce")
                amount = pd.to_numeric(pd.Series([budget_row.get("budget_amount")]), errors="coerce").fillna(0).iloc[0]
                if pd.isna(start) or pd.isna(end) or end < start:
                    continue
                months = pd.date_range(start=start.to_period("M").to_timestamp(),
                                       end=end.to_period("M").to_timestamp(), freq="MS")
                if len(months):
                    monthly_share = float(amount) / len(months)
                    monthly_budget_rows.extend({"Month": month, "Budget": monthly_share} for month in months)
            monthly_budget = (pd.DataFrame(monthly_budget_rows).groupby("Month", as_index=False)["Budget"].sum()
                              if monthly_budget_rows else pd.DataFrame(columns=["Month", "Budget"]))
            monthly_actual = pd.DataFrame(columns=["Month", "Actual Cost"])
            if not actual.empty:
                actual_trend = actual.dropna(subset=["period_start_date"]).copy()
                if not actual_trend.empty and not budget_rows.empty:
                    budget_starts = pd.to_datetime(budget_rows["period_start_date"], errors="coerce").dropna()
                    budget_ends = pd.to_datetime(budget_rows["period_end_date"], errors="coerce").dropna()
                    if not budget_starts.empty and not budget_ends.empty:
                        actual_trend = actual_trend[
                            (actual_trend["period_start_date"] >= budget_starts.min())
                            & (actual_trend["period_start_date"] <= budget_ends.max())
                        ]
                if not actual_trend.empty:
                    actual_trend["Month"] = actual_trend["period_start_date"].dt.to_period("M").dt.to_timestamp()
                    monthly_actual = actual_trend.groupby("Month", as_index=False)["cost_amount"].sum()
                    monthly_actual = monthly_actual.rename(columns={"cost_amount": "Actual Cost"})
            monthly_trend = pd.merge(monthly_budget, monthly_actual, on="Month", how="outer").fillna(0).sort_values("Month")
            if not monthly_trend.empty:
                fig = px.line(monthly_trend, x="Month", y=["Budget", "Actual Cost"], markers=True,
                              labels={"value": "Amount (USD)", "Month": "Month", "variable": "Measure"},
                              title=f"Monthly Budget vs Actual Cost — {prop.get('property_name', selected_property)}")
                fig.update_layout(height=370, paper_bgcolor="white", plot_bgcolor="white",
                                  margin=dict(l=10, r=10, t=55, b=10), legend_title_text="")
                fig.update_traces(line_width=3, marker_size=7)
                fig.update_yaxes(title="Amount (USD)", gridcolor="#E7EEF4", tickprefix="$")
                fig.update_xaxes(title="", tickformat="%b %Y")
                st.plotly_chart(format_plotly_numbers(fig), use_container_width=True, key="budget_monthly_trend")
            else:
                st.info("No monthly budget or actual-cost records are available for this property.")

            # Build a true commodity-level comparison. A budget with no
            # commodity_id covers all commodities, so allocate it across
            # commodities in proportion to their actual cost for the same
            # property and budget period. This keeps the allocated budgets
            # additive and avoids assigning the full budget to every commodity.
            commodity_rows = []
            for _, budget_row in budget_rows.iterrows():
                start_date = pd.to_datetime(budget_row.get("period_start_date"), errors="coerce")
                end_date = pd.to_datetime(budget_row.get("period_end_date"), errors="coerce")
                matched_all = actual_all.copy()
                if not matched_all.empty:
                    matched_all["cost_amount"] = pd.to_numeric(matched_all["cost_amount"], errors="coerce").fillna(0)
                    matched_all["period_start_date"] = pd.to_datetime(matched_all["period_start_date"], errors="coerce")
                    matched_all["period_end_date"] = pd.to_datetime(matched_all["period_end_date"], errors="coerce")
                    if pd.notna(start_date) and pd.notna(end_date):
                        matched_all = matched_all[
                            (matched_all["period_start_date"] >= start_date)
                            & (matched_all["period_end_date"] <= end_date)
                        ]
                budget_commodity_id = budget_row.get("commodity_id")
                if pd.notna(budget_commodity_id) and str(budget_commodity_id).strip():
                    matched_all = matched_all[
                        matched_all["commodity_id"].astype(str) == str(budget_commodity_id)
                    ] if not matched_all.empty else matched_all
                if not matched_all.empty:
                    commodity_actual = matched_all.groupby("commodity_name", dropna=False, as_index=False)["cost_amount"].sum()
                    commodity_actual["Commodity"] = commodity_actual["commodity_name"].fillna("Unclassified")
                    if selected_commodity != "All":
                        commodity_actual = commodity_actual[commodity_actual["Commodity"].astype(str) == selected_commodity]
                    total_actual_for_all_commodities = float(matched_all["cost_amount"].sum())
                    budget_amount_for_period = float(pd.to_numeric(
                        pd.Series([budget_row.get("budget_amount")]), errors="coerce"
                    ).fillna(0).iloc[0])
                    for _, commodity_row in commodity_actual.iterrows():
                        commodity_cost = float(commodity_row["cost_amount"])
                        if pd.notna(budget_commodity_id) and str(budget_commodity_id).strip():
                            allocated_budget = budget_amount_for_period
                        elif total_actual_for_all_commodities > 0:
                            allocated_budget = budget_amount_for_period * commodity_cost / total_actual_for_all_commodities
                        else:
                            allocated_budget = 0.0
                        commodity_rows.append({
                            "Commodity": str(commodity_row["Commodity"]),
                            "Budget": allocated_budget,
                            "Actual Cost": commodity_cost,
                        })
                elif pd.notna(budget_commodity_id) and str(budget_commodity_id).strip():
                    label_rows = actual_all.loc[
                        actual_all["commodity_id"].astype(str) == str(budget_commodity_id), "commodity_name"
                    ] if not actual_all.empty else pd.Series(dtype=str)
                    commodity_label = str(label_rows.iloc[0]) if not label_rows.empty else str(budget_commodity_id)
                    if selected_commodity == "All" or selected_commodity == commodity_label:
                        commodity_rows.append({
                            "Commodity": commodity_label,
                            "Budget": float(budget_row.get("budget_amount") or 0),
                            "Actual Cost": 0.0,
                        })
            commodity_df = pd.DataFrame(commodity_rows)
            if not commodity_df.empty:
                commodity_df = commodity_df.groupby("Commodity", as_index=False)[["Budget", "Actual Cost"]].sum()
                st.subheader("Budget vs Actual by Commodity")
                commodity_long = commodity_df.melt(
                    id_vars="Commodity", value_vars=["Budget", "Actual Cost"],
                    var_name="Measure", value_name="Amount"
                )
                fig = px.bar(
                    commodity_long, x="Commodity", y="Amount", color="Measure",
                    barmode="group", category_orders={"Commodity": sorted(commodity_df["Commodity"].astype(str).unique())},
                    labels={"Commodity": "Commodity", "Amount": "Amount (USD)", "Measure": "Comparison"},
                    title="Budget vs Actual Cost by Commodity",
                )
                fig.update_layout(
                    height=370, paper_bgcolor="white", plot_bgcolor="white",
                    margin=dict(l=10, r=10, t=50, b=20), legend_title_text="",
                    xaxis_title="Commodity", yaxis_title="Amount (USD)",
                )
                fig.update_yaxes(gridcolor="#E7EEF4", tickprefix="$")
                st.plotly_chart(
                    format_plotly_numbers(fig), use_container_width=True,
                    key="budget_commodity_comparison",
                )
            else:
                st.info("No commodity-level budget or actual-cost records are available for the selected filters.")

            display = comparison.copy()
            display["status"] = display["utilization_pct"].apply(
                lambda x: "Over Budget" if pd.notna(x) and x > 100 else ("Near Limit" if pd.notna(x) and x >= 90 else "Under Budget")
            )
            display = display.rename(columns={
                "property_name":"Property","budget_name":"Budget Name","fiscal_year":"Fiscal Year",
                "commodity_id":"Commodity ID","period_start_date":"Period Start Date",
                "period_end_date":"Period End Date","budget_amount":"Budget Amount",
                "actual_cost":"Actual Cost","variance_amount":"Variance",
                "remaining_budget":"Remaining Budget","utilization_pct":"Budget Utilization (%)",
                "approval_status":"Approval Status","status":"Performance Status"
            })
            preferred = ["Property","Budget Name","Fiscal Year","Commodity ID","Period Start Date","Period End Date",
                         "Budget Amount","Actual Cost","Variance","Remaining Budget","Budget Utilization (%)",
                         "Approval Status","Performance Status"]
            display = display[[c for c in preferred if c in display.columns]]
            st.subheader("Budget Comparison Details")
            st.dataframe(display, use_container_width=True, hide_index=True)
            st.download_button("Download Budget Comparison CSV", display.to_csv(index=False).encode("utf-8"),
                               file_name="energy360_budget_vs_actual.csv", mime="text/csv",
                               key="download_budget_comparison")

        with st.expander("＋ Add Budget", expanded=False):
            with st.form("add_property_budget_portfolio"):
                add_property_id = selected_property
                st.caption(_property_label(add_property_id))
                left, right = st.columns(2)
                with left:
                    budget_name = st.text_input("Budget Name")
                    fiscal_year = st.number_input("Fiscal Year", min_value=2000, max_value=2100, value=2026, step=1)
                    budget_amount = st.number_input("Budget Amount (USD)", min_value=0.0, value=0.0, step=1000.0)
                with right:
                    commodity_choices = ["All Commodities"] + (sorted(actual_all.loc[actual_all["property_id"].astype(str)==str(add_property_id),"commodity_id"].dropna().astype(str).unique().tolist()) if not actual_all.empty else [])
                    commodity_id = st.selectbox("Commodity", commodity_choices)
                    period_start = st.date_input("Period Start")
                    period_end = st.date_input("Period End")
                submitted = st.form_submit_button("Save Budget", type="primary")
                if submitted:
                    if not budget_name.strip() or period_end < period_start or budget_amount <= 0:
                        st.error("Enter a budget name, valid period and amount greater than zero.")
                    else:
                        try:
                            data_client().create_property_budget(add_property_id,budget_name,int(fiscal_year),
                                None if commodity_id=="All Commodities" else commodity_id,
                                period_start,period_end,budget_amount)
                            st.cache_data.clear()
                            st.success("Budget saved as Draft. Submit and approve it before it contributes to approved-budget KPIs.")
                            st.rerun()
                        except DataAccessError as exc:
                            st.error(str(exc))

    else:
        st.subheader("Target Savings vs Realized Savings")
        initiatives = savings_all.copy()
        if not initiatives.empty:
            initiatives = initiatives[initiatives["property_id"].astype(str).isin(property_filter_ids)].copy()
        f1, f2 = st.columns(2)
        with f1:
            category_options = ["All"] + (sorted(initiatives["initiative_category"].dropna().astype(str).unique().tolist()) if not initiatives.empty else [])
            selected_category = st.selectbox("Initiative Category", category_options, key="savings_category_filter")
        with f2:
            selected_initiative_status = st.selectbox(
                "Initiative Status", ["All","Planned","In Progress","Completed","On Hold"],
                key="savings_status_filter"
            )
        if not initiatives.empty:
            if selected_category != "All":
                initiatives = initiatives[initiatives["initiative_category"].astype(str) == selected_category]
            if selected_initiative_status != "All":
                initiatives = initiatives[initiatives["initiative_status"].astype(str).str.title() == selected_initiative_status]
            for col in ["target_savings_amount","realized_savings_amount"]:
                initiatives[col] = pd.to_numeric(initiatives[col],errors="coerce").fillna(0)
            initiatives["achievement_pct"] = initiatives.apply(
                lambda row: row["realized_savings_amount"]/row["target_savings_amount"]*100
                if row["target_savings_amount"]>0 else 0,axis=1
            )
        target_total = float(initiatives["target_savings_amount"].sum()) if not initiatives.empty else 0.0
        realized_total = float(initiatives["realized_savings_amount"].sum()) if not initiatives.empty else 0.0
        opportunity = target_total-realized_total
        achievement = realized_total/target_total*100 if target_total>0 else 0
        metric_row([
            ("Target Savings",fmt_usd(target_total),"Planned initiative savings"),
            ("Realized Savings",fmt_usd(realized_total),"Recorded achieved savings"),
            ("Remaining Opportunity",fmt_usd(opportunity),"Target minus realized"),
            ("Savings Achievement",f"{achievement:,.1f}%","Realized / target savings"),
        ])
        if initiatives.empty:
            st.info("No savings initiatives match the selected filters.")
        else:
            st.subheader("Monthly Target vs Realized Savings")
            monthly_rows = []
            trend_today = pd.Timestamp.now().normalize()
            for _, initiative in initiatives.iterrows():
                start = pd.to_datetime(initiative.get("start_date"), errors="coerce")
                finish = pd.to_datetime(initiative.get("target_completion_date"), errors="coerce")
                target_amount = float(pd.to_numeric(
                    pd.Series([initiative.get("target_savings_amount")]), errors="coerce"
                ).fillna(0).iloc[0])
                realized_amount = float(pd.to_numeric(
                    pd.Series([initiative.get("realized_savings_amount")]), errors="coerce"
                ).fillna(0).iloc[0])
                if pd.isna(start):
                    continue
                start_month = start.to_period("M").to_timestamp()
                end_month = (finish.to_period("M").to_timestamp()
                             if pd.notna(finish) and finish >= start
                             else trend_today.to_period("M").to_timestamp())
                target_months = pd.date_range(start_month, end_month, freq="MS")
                if len(target_months) == 0:
                    continue
                target_per_month = target_amount / len(target_months)
                elapsed_end = min(end_month, trend_today.to_period("M").to_timestamp())
                realized_months = pd.date_range(start_month, elapsed_end, freq="MS")
                realized_per_month = realized_amount / len(realized_months) if len(realized_months) else 0.0
                for month in target_months:
                    monthly_rows.append({
                        "Month": month,
                        "Target Savings": target_per_month,
                        "Realized Savings": realized_per_month if month in realized_months else 0.0,
                    })
            if monthly_rows:
                monthly_savings = pd.DataFrame(monthly_rows).groupby("Month", as_index=False)[
                    ["Target Savings", "Realized Savings"]
                ].sum().sort_values("Month")
                fig = px.line(
                    monthly_savings, x="Month",
                    y=["Target Savings", "Realized Savings"],
                    markers=True,
                    labels={"value": "Savings (USD)", "Month": "Month", "variable": "Measure"},
                    title="Monthly Target vs Realized Savings",
                )
                fig.update_layout(
                    height=370, paper_bgcolor="white", plot_bgcolor="white",
                    margin=dict(l=10, r=10, t=50, b=15), legend_title_text="",
                )
                fig.update_traces(line_width=3, marker_size=7)
                fig.update_yaxes(title="Savings (USD)", gridcolor="#E7EEF4", tickprefix="$")
                fig.update_xaxes(title="", tickformat="%b %Y")
                st.plotly_chart(
                    format_plotly_numbers(fig), use_container_width=True,
                    key="savings_monthly_trend",
                )
                monthly_display = monthly_savings.copy()
                monthly_display["Month"] = monthly_display["Month"].dt.strftime("%b %Y")
                for amount_col in ["Target Savings", "Realized Savings"]:
                    monthly_display[amount_col] = monthly_display[amount_col].round(2)
                st.dataframe(monthly_display, use_container_width=True, hide_index=True)
                st.download_button(
                    "Download Monthly Savings Trend CSV",
                    monthly_display.to_csv(index=False).encode("utf-8"),
                    file_name="energy360_monthly_savings_trend.csv",
                    mime="text/csv",
                    key="download_monthly_savings_trend",
                )
            else:
                st.info("Monthly savings trend cannot be calculated because initiative start dates are missing.")

            st.subheader("Savings by Initiative Category")
            by_category = initiatives.groupby("initiative_category",as_index=False).agg(
                target_savings=("target_savings_amount","sum"),
                realized_savings=("realized_savings_amount","sum"))
            category_long = by_category.melt(id_vars="initiative_category",
                value_vars=["target_savings","realized_savings"],var_name="measure",value_name="amount")
            category_long["measure"] = category_long["measure"].map(
                {"target_savings":"Target Savings","realized_savings":"Realized Savings"})
            fig = px.bar(category_long,x="initiative_category",y="amount",color="measure",barmode="group",
                labels={"initiative_category":"Initiative Category","amount":"Savings (USD)","measure":"Comparison"},
                title="Target vs Realized Savings by Category")
            fig.update_layout(height=320,paper_bgcolor="white",plot_bgcolor="white",
                margin=dict(l=10,r=10,t=50,b=10),legend_title_text="")
            st.plotly_chart(fig,use_container_width=True,key="savings_category_comparison")

            st.subheader("Initiative Status Distribution")
            status_counts = initiatives.groupby("initiative_status",as_index=False).size()
            fig = px.pie(status_counts,names="initiative_status",values="size",hole=0.55,
                         title="Initiatives by Status")
            fig.update_layout(height=300,paper_bgcolor="white",margin=dict(l=10,r=10,t=45,b=10))
            st.plotly_chart(fig,use_container_width=True,key="savings_status_distribution")

            display = initiatives.rename(columns={
                "property_name":"Property","initiative_id":"Initiative ID","initiative_name":"Initiative Name",
                "initiative_category":"Category","target_savings_amount":"Target Savings",
                "realized_savings_amount":"Realized Savings","achievement_pct":"Achievement (%)",
                "initiative_status":"Status","start_date":"Start Date",
                "target_completion_date":"Target Completion Date","currency_code":"Currency"
            })
            preferred = ["Property","Initiative ID","Initiative Name","Category","Target Savings",
                         "Realized Savings","Achievement (%)","Currency","Status","Start Date","Target Completion Date"]
            display = display[[c for c in preferred if c in display.columns]]
            st.subheader("Savings Initiative Comparison")
            st.dataframe(display,use_container_width=True,hide_index=True)
            st.download_button("Download Savings Comparison CSV",display.to_csv(index=False).encode("utf-8"),
                file_name="energy360_target_vs_realized_savings.csv",mime="text/csv",
                key="download_savings_comparison")

        with st.expander("＋ Add Savings Initiative",expanded=False):
            with st.form("add_savings_initiative_portfolio"):
                add_property_id=selected_property
                st.caption(_property_label(add_property_id))
                initiative_name=st.text_input("Initiative Name")
                category=st.selectbox("Category",["Lighting","HVAC","Controls","Water","Renewables","Operations","Other"])
                target_savings=st.number_input("Target Savings (USD)",min_value=0.0,value=0.0,step=500.0)
                realized_savings=st.number_input("Realized Savings (USD)",min_value=0.0,value=0.0,step=100.0)
                status=st.selectbox("Status",["Planned","In Progress","Completed","On Hold"])
                notes=st.text_area("Notes")
                submitted=st.form_submit_button("Save Initiative",type="primary")
                if submitted:
                    if not initiative_name.strip() or target_savings<=0:
                        st.error("Enter an initiative name and a positive target savings amount.")
                    else:
                        try:
                            data_client().create_savings_initiative(add_property_id,initiative_name,category,
                                target_savings,realized_savings,status,notes)
                            st.cache_data.clear()
                            st.success("Savings initiative saved.")
                            st.rerun()
                        except DataAccessError as exc:
                            st.error(str(exc))


@st.fragment
def _render_property_operations(selected_id, meters):
    """Section switcher for a property. A fragment, so changing section does not reload the whole page."""
    operation_sections = [
        "Meters & Readings", "Meter Contracts", "Utility Accounts", "Vendors",
        "Rate Details", "Property Contracts", "Bills", "Procurement", "Contract Management",
    ]
    active_section = st.radio("Property operations", operation_sections,
                              horizontal=True, label_visibility="collapsed",
                              key=f"property_ops_section_{selected_id}")
    if active_section == "Contract Management":
        render_contract_management(selected_id, meters)
    elif active_section == "Meters & Readings":
        render_crud_entity("meters", "Meters", selected_id)
        render_crud_entity("meter_readings", "Meter Readings", selected_id)
    elif active_section == "Meter Contracts":
        render_crud_entity("meter_contracts", "Meter Contracts", selected_id)
    elif active_section == "Utility Accounts":
        render_crud_entity("accounts", "Utility Accounts", selected_id)
    elif active_section == "Vendors":
        render_crud_entity("vendors", "Vendors", selected_id)
    elif active_section == "Rate Details":
        render_crud_entity("rate_classes", "Rate Classes", selected_id)
        render_crud_entity("rate_schedules", "Rate Schedules", selected_id)
        render_crud_entity("rate_components", "Rate Components", selected_id)
    elif active_section == "Property Contracts":
        render_crud_entity("property_contracts", "Property Contracts", selected_id)
    elif active_section == "Bills":
        _render_bill_pdf_manager(selected_id)
        st.divider()
        render_crud_entity("bills", "Utility Bills", selected_id)
        render_crud_entity("bill_lines", "Bill Line Items", selected_id)
    elif active_section == "Procurement":
        render_crud_entity("purchase_orders", "Purchase Orders", selected_id)
        render_crud_entity("purchase_order_lines", "Purchase Order Lines", selected_id)
        render_crud_entity("vendor_invoices", "Vendor Invoices", selected_id)
        render_crud_entity("vendor_invoice_lines", "Vendor Invoice Lines", selected_id)
        render_crud_entity("vendor_payments", "Vendor Payments", selected_id)


def render_property_energy_management():
    # The global hero banner already displays the page title and description.
    try:
        properties = get_property_list()
    except DataAccessError as exc:
        st.error("Could not load the property master. Confirm that the property SQL script has been deployed.")
        st.code(str(exc))
        return

    if properties.empty:
        st.warning("No properties were found in dim_property.")
        return

    property_ids = properties["property_id"].astype(str).tolist()

    def property_label(pid):
        row = properties.loc[properties["property_id"].astype(str) == str(pid)].iloc[0]
        city_state = ", ".join(
            str(value) for value in [row.get("city"), row.get("state_code")]
            if pd.notna(value) and str(value).strip()
        )
        return f"{row.get('property_name', pid)} | {city_state} | {pid}"

    default_id = st.session_state.get("selected_energy_property", property_ids[0])
    if default_id not in property_ids:
        default_id = property_ids[0]

    # Use Streamlit's native searchable dropdown so search and selection
    # happen in one control (type a property name, city, state or ID).
    selected_id = st.selectbox(
        "Select property",
        property_ids,
        index=property_ids.index(default_id),
        format_func=property_label,
        key="property_energy_selector",
    )
    st.session_state["selected_energy_property"] = selected_id
    prop = properties.loc[properties["property_id"].astype(str) == selected_id].iloc[0]

    # Load only the datasets needed for the property summary. Operational
    # tables are fetched on demand when their section is selected below.
    try:
        energy = get_property_energy(selected_id)
        meters = get_property_meters(selected_id)
        accounts = get_property_accounts(selected_id)
        contracts = get_property_contracts(selected_id)
    except DataAccessError as exc:
        st.error("Could not load this property's summary records.")
        st.code(str(exc))
        return

    area = prop.get("gross_area_sqft")
    area_text = f"{float(area):,.2f} gross Sqft" if pd.notna(area) else "Area not provided"
    st.markdown(
        f'<div class="property-detail-line">'
        f'<span class="property-type">{prop.get("property_type") or "Property"}</span>'
        f'<span>{prop.get("address_line_1") or ""}</span>'
        f'<span>{prop.get("city") or ""}, {prop.get("state_code") or ""} '
        f'{prop.get("postal_code") or ""}</span>'
        f'<span>{area_text}</span>'
        f'</div>',
        unsafe_allow_html=True,
    )
    st.markdown(
        f'<div class="property-meta-line">'
        f'<span><strong>Property ID</strong> {selected_id}</span>'
        f'<span><strong>Status</strong> {prop.get("operating_status") or "Not specified"}</span>'
        f'<span><strong>Manager</strong> {prop.get("property_manager") or "Not assigned"}</span>'
        f'</div>',
        unsafe_allow_html=True,
    )

    total_cost = float(energy["cost_amount"].fillna(0).sum()) if not energy.empty else 0.0
    meter_count = int(meters["meter_id"].nunique()) if not meters.empty else 0
    account_count = int(accounts["utility_account_id"].nunique()) if not accounts.empty else 0
    contract_count = int(contracts["contract_id"].nunique()) if not contracts.empty else 0
    metric_row([
        ("Energy Cost", "$" + fmt_k(total_cost, 0), "Sum of recorded property energy costs."),
        ("Meters", f"{meter_count:,}", None),
        ("Utility Accounts", f"{account_count:,}", None),
        ("Supplier Contracts", f"{contract_count:,}", None),
    ])

    st.subheader("Commodity consumption")
    if energy.empty:
        st.info("No energy usage records exist for this property.")
    else:
        totals = (
            energy.groupby(["commodity_name", "usage_unit"], dropna=False, as_index=False)
            .agg(total_usage=("usage_quantity", "sum"),
                 total_cost=("cost_amount", "sum"),
                 records=("property_energy_usage_id", "count"))
        )
        cols = st.columns(max(1, min(3, len(totals))))
        for col, (_, row) in zip(cols, totals.iterrows()):
            with col:
                st.metric(
                    f"{row['commodity_name']} ({row['usage_unit']})",
                    fmt_num(row["total_usage"], 2),
                    help=f"{int(row['records']):,} usage records | {fmt_usd(row['total_cost'])}",
                )

        view_mode = st.radio(
            "",
            ["By commodity", "Monthly by commodity"],
            horizontal=True,
            key=f"property_chart_view_{selected_id}",
        )

        commodities = totals["commodity_name"].dropna().astype(str).tolist()
        chosen = None
        selected_energy = energy.iloc[0:0].copy()
        if view_mode == "Monthly by commodity":
            st.markdown("**Select commodity**")
            chosen = st.selectbox(
                "Select a commodity", commodities,
                key=f"property_commodity_trend_{selected_id}",
                label_visibility="collapsed",
            )
            selected_energy = energy[energy["commodity_name"] == chosen].copy()

        left, right = st.columns(2, gap="large")
        with left:
            if view_mode == "By commodity":
                st.markdown('<div class="property-chart-section-heading">Energy Usage By Commodity</div>', unsafe_allow_html=True)
                st.session_state["_last_subheader"] = "Energy Usage By Commodity"
                usage_data = totals[["commodity_name", "usage_unit", "total_usage"]].copy()
                usage_data["commodity_label"] = (
                    usage_data["commodity_name"].astype(str)
                    + " (" + usage_data["usage_unit"].astype(str) + ")"
                )
                fig = px.bar(
                    usage_data, x="commodity_label", y="total_usage",
                    color="commodity_name", title="Total Usage By Commodity",
                )
                fig.update_layout(
                    showlegend=False, height=360, margin=dict(l=10, r=10, t=45, b=10),
                    paper_bgcolor="white", plot_bgcolor="white",
                )
                fig.update_yaxes(title="Usage (native unit)", gridcolor="#E7EEF4")
                fig.update_xaxes(title="")
                st.plotly_chart(
                    format_plotly_numbers(fig), use_container_width=True,
                    key=f"property_usage_by_commodity_{selected_id}",
                )
            else:
                st.markdown(f"**Monthly consumption trend — {chosen}**")
                trend = (
                    selected_energy.groupby("period_start_date", as_index=False)["usage_quantity"]
                    .sum().sort_values("period_start_date")
                )
                if not trend.empty:
                    unit_values = selected_energy["usage_unit"].dropna()
                    unit = str(unit_values.iloc[0]) if not unit_values.empty else ""
                    fig = px.line(
                        trend, x="period_start_date", y="usage_quantity", markers=True,
                        title=f"{chosen} usage ({unit})",
                    )
                    fig.update_traces(line_color="#0878D1", line_width=3, marker_size=7)
                    fig.update_layout(
                        height=360, margin=dict(l=10, r=10, t=45, b=10),
                        paper_bgcolor="white", plot_bgcolor="white",
                    )
                    fig.update_yaxes(title=unit, gridcolor="#E7EEF4")
                    fig.update_xaxes(title="")
                    st.plotly_chart(
                        format_plotly_numbers(fig), use_container_width=True,
                        key=f"property_usage_{selected_id}_{chosen}",
                    )
                else:
                    st.info(f"No monthly usage records are available for {chosen}.")

        with right:
            if view_mode == "By commodity":
                st.markdown('<div class="property-chart-section-heading">Energy Cost By Commodity</div>', unsafe_allow_html=True)
                st.session_state["_last_subheader"] = "Energy Cost By Commodity"
                cost_data = totals[["commodity_name", "total_cost"]].copy()
                fig = px.bar(
                    cost_data, x="commodity_name", y="total_cost",
                    color="commodity_name", title="Total Cost By Commodity (USD)",
                )
                fig.update_layout(
                    showlegend=False, height=360, margin=dict(l=10, r=10, t=45, b=10),
                    paper_bgcolor="white", plot_bgcolor="white",
                )
                fig.update_yaxes(title="USD", gridcolor="#E7EEF4")
                fig.update_xaxes(title="")
                st.plotly_chart(
                    format_plotly_numbers(fig), use_container_width=True,
                    key=f"property_cost_by_commodity_{selected_id}",
                )
            else:
                st.markdown(f"**Monthly energy cost — {chosen}**")
                monthly_cost = (
                    selected_energy.groupby("period_start_date", as_index=False)["cost_amount"]
                    .sum().sort_values("period_start_date")
                )
                if not monthly_cost.empty:
                    fig = px.line(
                        monthly_cost, x="period_start_date", y="cost_amount",
                        markers=True, title=f"{chosen} monthly cost (USD)",
                    )
                    fig.update_traces(line_color="#0AA6BD", line_width=3, marker_size=7)
                    fig.update_layout(
                        height=360, margin=dict(l=10, r=10, t=45, b=10),
                        paper_bgcolor="white", plot_bgcolor="white",
                    )
                    fig.update_yaxes(title="USD", gridcolor="#E7EEF4")
                    fig.update_xaxes(title="")
                    st.plotly_chart(
                        format_plotly_numbers(fig), use_container_width=True,
                        key=f"property_cost_{selected_id}_{chosen}",
                    )
                else:
                    st.info(f"No monthly cost records are available for {chosen}.")

    st.subheader("Property Operations")
    _render_property_operations(selected_id, meters)



# ------------------------- Global Energy 360 AI Assistant -------------------------
AI_PAGE_MAP = {
    "Executive Dashboard": "Executive Dashboard",
    "Property Energy Management": "Property Energy Management",
    "Energy Compliance": "Energy Compliance",
    "Budgets / Savings": "Budgets / Savings",
    "Contract Portfolio": "Contract Portfolio",
    "Benchmarking": "Benchmarking",
    "Service Confirmations": "Service Confirmations",
    "Bill Import": "Bill Import",
    "Power BI": "Power BI",
    "Databricks": "Databricks",
    "Energy Generation": "Energy Generation",
    "Transmission & Distribution": "Transmission & Distribution",
    "Energy Consumption": "Energy Consumption",
    "Asset Management": "Asset Management",
    "Forecasting & Analytics": "Forecasting & Analytics",
    "Sustainability": "Sustainability",
    "Energy Cost & Trading": "Energy Cost & Trading",
    "Geographical Analysis": "Geographical Analysis",
    "Reports & Insights": "Reports & Insights",
}


def _ai_frame_snapshot(frame, limit=8):
    """Keep model context compact and grounded in rows returned by SQL."""
    if frame is None:
        return {"row_count": 0, "columns": [], "sample": []}
    if not isinstance(frame, pd.DataFrame):
        return {"value": str(frame)[:1000]}
    if frame.empty:
        return {"row_count": 0, "columns": list(frame.columns), "sample": []}
    sample = json.loads(frame.head(limit).to_json(orient="records", date_format="iso"))
    return {"row_count": int(len(frame)), "columns": list(frame.columns), "sample": sample}


def _ai_safe_load(context, label, loader):
    try:
        context[label] = _ai_frame_snapshot(loader())
    except Exception as exc:
        context[label] = {"unavailable": str(exc)[:300]}


def _build_ai_page_context(page, start_d=None, end_d=None, state="All US"):
    """Fetch only the data relevant to the page the user is viewing."""
    context = {"current_page": page, "business_date": str(pd.Timestamp.now(tz="Asia/Kolkata").date())}
    try:
        properties = get_property_list()
        context["property_master"] = _ai_frame_snapshot(properties, limit=12)
    except Exception as exc:
        properties = pd.DataFrame()
        context["property_master"] = {"unavailable": str(exc)[:300]}

    selected_property = st.session_state.get("selected_energy_property")
    context["selected_property_id"] = selected_property
    if selected_property and not properties.empty:
        selected = properties[properties["property_id"].astype(str) == str(selected_property)]
        if not selected.empty:
            context["selected_property"] = json.loads(selected.head(1).to_json(orient="records", date_format="iso"))[0]

    if page == "Executive Dashboard":
        energy_parts = []
        for pid in (properties["property_id"].astype(str).tolist() if not properties.empty else []):
            try:
                part = get_property_energy(pid)
                if part is not None and not part.empty:
                    part = part.copy()
                    part["property_id"] = pid
                    energy_parts.append(part)
            except Exception:
                continue
        context["property_energy_usage_all"] = _ai_frame_snapshot(
            pd.concat(energy_parts, ignore_index=True) if energy_parts else pd.DataFrame(), limit=16
        )
        _ai_safe_load(context, "budgets_all_properties", lambda: data_client().property_budget_portfolio_data())
        _ai_safe_load(context, "savings_all_properties", lambda: data_client().property_savings_portfolio_data())
        _ai_safe_load(context, "contracts_all_properties", get_all_contracts)
        obligations, reports = [], []
        for pid in (properties["property_id"].astype(str).tolist() if not properties.empty else []):
            try:
                ob = get_property_obligations(pid)
                rp = get_property_reports(pid)
                if ob is not None and not ob.empty:
                    ob = ob.copy()
                    ob["property_id"] = pid
                    obligations.append(ob)
                if rp is not None and not rp.empty:
                    rp = rp.copy()
                    rp["property_id"] = pid
                    reports.append(rp)
            except Exception:
                continue
        context["compliance_obligations_all_properties"] = _ai_frame_snapshot(
            pd.concat(obligations, ignore_index=True) if obligations else pd.DataFrame(), limit=12
        )
        context["compliance_reports_all_properties"] = _ai_frame_snapshot(
            pd.concat(reports, ignore_index=True) if reports else pd.DataFrame(), limit=10
        )

    elif page == "Property Energy Management" and selected_property:
        for label, loader in [
            ("property_energy_usage", lambda: get_property_energy(selected_property)),
            ("meters", lambda: get_property_meters(selected_property)),
            ("utility_accounts", lambda: get_property_accounts(selected_property)),
            ("vendors", lambda: get_property_vendors(selected_property)),
            ("rates", lambda: get_property_rates(selected_property)),
            ("property_contracts", lambda: get_property_contracts(selected_property)),
            ("meter_contracts", lambda: get_property_meter_contracts(selected_property)),
            ("utility_bills", lambda: get_property_bills(selected_property)),
            ("procurement", lambda: get_property_procurement(selected_property)),
        ]:
            _ai_safe_load(context, label, loader)

    elif page == "Energy Compliance" and selected_property:
        _ai_safe_load(context, "property_energy_usage", lambda: get_property_energy(selected_property))
        _ai_safe_load(context, "compliance_obligations", lambda: get_property_obligations(selected_property))
        _ai_safe_load(context, "compliance_reports", lambda: get_property_reports(selected_property))

    elif page == "Budgets / Savings" and selected_property:
        _ai_safe_load(context, "property_energy_usage", lambda: get_property_energy(selected_property))
        try:
            budgets = data_client().property_budget_portfolio_data()
            savings = data_client().property_savings_portfolio_data()
            if not budgets.empty:
                budgets = budgets[budgets["property_id"].astype(str) == str(selected_property)]
            if not savings.empty:
                savings = savings[savings["property_id"].astype(str) == str(selected_property)]
            context["property_budgets"] = _ai_frame_snapshot(budgets)
            context["property_savings_initiatives"] = _ai_frame_snapshot(savings)
        except Exception as exc:
            context["budget_savings_unavailable"] = str(exc)[:300]

    elif page == "Contract Portfolio":
        _ai_safe_load(context, "contract_register", get_all_contracts)
    elif page == "Benchmarking":
        _ai_safe_load(context, "benchmark_note", lambda: "Compares properties on energy, cost and emissions per square foot")
    elif page == "Service Confirmations":
        _ai_safe_load(context, "service_confirmations", lambda: data_client().query(
            f"SELECT * FROM {data_client().qschema}.fact_property_service_confirmation LIMIT 200"))

    else:
        try:
            if start_d is None or end_d is None:
                start_d, end_d = date_bounds()
            if start_d is not None and end_d is not None:
                dashboard = get_dashboard_data(start_d, end_d, state)
                page_keys = {
                    "Energy Generation": ["generation", "by_source", "by_state"],
                    "Transmission & Distribution": ["grid", "grid_by_state"],
                    "Energy Consumption": ["consumption", "trend"],
                    "Asset Management": ["capacity"],
                    "Forecasting & Analytics": ["trend", "generation", "consumption"],
                    "Sustainability": ["emissions", "generation"],
                    "Energy Cost & Trading": ["costs"],
                    "Geographical Analysis": ["by_state", "grid_by_state"],
                    "Reports & Insights": ["generation", "consumption", "grid", "emissions", "costs"],
                }
                for key in page_keys.get(page, ["trend"]):
                    context[key] = _ai_frame_snapshot(dashboard.get(key), limit=10)
                context["reporting_period"] = {"start_date": str(start_d), "end_date": str(end_d), "state": state}
        except Exception as exc:
            context["operational_data_unavailable"] = str(exc)[:300]
    return context


def _ask_energy360_ai(page, question, history, start_d=None, end_d=None, state="All US"):
    """Call a Databricks Model Serving chat endpoint with the app workspace identity."""
    endpoint = (
        os.getenv("ENERGY360_AI_ENDPOINT")
        or os.getenv("DATABRICKS_CHAT_ENDPOINT")
        or os.getenv("DATABRICKS_AI_ENDPOINT")
    )
    if not endpoint:
        raise RuntimeError(
            "AI model endpoint is not configured. Add ENERGY360_AI_ENDPOINT to the Databricks App environment "
            "using the name of an enabled Databricks Model Serving chat endpoint."
        )
    from databricks.sdk import WorkspaceClient
    context = _build_ai_page_context(page, start_d, end_d, state)
    allowed_pages = list(AI_PAGE_MAP.keys())
    system_message = (
        "You are Energy 360 AI Assistant for an enterprise property energy application. "
        "Use only the supplied page context for factual figures, statuses, dates and recommendations. "
        "Never invent missing energy measurements, compliance outcomes, contract values, budgets, savings or deadlines. "
        "Say clearly when records are missing. A sample contains only a subset of rows; distinguish it from total row_count. "
        "Answer questions about the current page directly. If the question clearly belongs to a different app page, "
        "do not answer using unrelated data: set route_to to that exact page and briefly explain why. "
        "If unrelated to all pages, set route_to null and explain the supported Energy 360 topics. "
        "Return ONLY valid JSON with keys answer (string) and route_to (string or null). "
        "Allowed route_to values: " + ", ".join(allowed_pages) + ". "
        "Current page: " + page + ". Current page context JSON: " + json.dumps(context, default=str)[:18000]
    )
    # The Databricks SDK expects ChatMessage objects here, not plain dictionaries.
    # Passing dictionaries can trigger: 'dict' object has no attribute 'as_dict'.
    from databricks.sdk.service.serving import ChatMessage, ChatMessageRole

    messages = [ChatMessage(role=ChatMessageRole.SYSTEM, content=system_message)]
    for item in history[-8:]:
        if item.get("role") in ("user", "assistant"):
            messages.append(
                ChatMessage(
                    role=ChatMessageRole(item["role"].upper()),
                    content=item.get("content", "")[:2500],
                )
            )
    messages.append(ChatMessage(role=ChatMessageRole.USER, content=question[:2500]))
    response = WorkspaceClient().serving_endpoints.query(
        name=endpoint, messages=messages, max_tokens=900
    )
    payload = response.as_dict() if callable(getattr(response, "as_dict", None)) else response
    if not isinstance(payload, dict):
        raise RuntimeError("The model endpoint returned an unsupported response format.")
    choices = payload.get("choices") or []
    if not choices:
        raise RuntimeError("The configured endpoint returned no chat response. Confirm it is a chat-completion endpoint.")
    message = choices[0].get("message", {}) if isinstance(choices[0], dict) else {}
    content = message.get("content", "") if isinstance(message, dict) else ""
    if isinstance(content, list):
        content = " ".join(str(part.get("text", "")) if isinstance(part, dict) else str(part) for part in content)
    raw = str(content).strip()
    fence = chr(96) * 3
    if raw.startswith(fence):
        raw = raw.split("\n", 1)[-1].rsplit(fence, 1)[0].strip()
    try:
        result = json.loads(raw)
    except Exception:
        result = {"answer": raw, "route_to": None}
    route = result.get("route_to")
    if route not in AI_PAGE_MAP:
        route = None
    return {"answer": str(result.get("answer", "I couldn't answer from the available records.")), "route_to": route}


def _genie_space_id():
    return (os.getenv("ENERGY360_GENIE_SPACE_ID") or "").strip()


def _ask_energy360_genie(question):
    """Ask the Databricks Genie space. Follow-up questions continue the same Genie conversation."""
    from databricks.sdk import WorkspaceClient
    space_id = _genie_space_id()
    w = WorkspaceClient()
    conversation_id = st.session_state.get("energy360_genie_conversation")
    if conversation_id:
        msg = w.genie.create_message_and_wait(space_id=space_id, conversation_id=conversation_id, content=question[:4000])
    else:
        msg = w.genie.start_conversation_and_wait(space_id=space_id, content=question[:4000])
        conversation_id = msg.conversation_id
        st.session_state["energy360_genie_conversation"] = conversation_id
    message_id = getattr(msg, "message_id", None) or getattr(msg, "id", None)
    texts, sql, table = [], "", None
    for att in (getattr(msg, "attachments", None) or []):
        if getattr(att, "text", None) and getattr(att.text, "content", None):
            texts.append(att.text.content)
        query = getattr(att, "query", None)
        if query is not None:
            if getattr(query, "description", None):
                texts.append(query.description)
            sql = getattr(query, "query", "") or ""
            try:
                res = w.genie.get_message_attachment_query_result(
                    space_id=space_id, conversation_id=conversation_id, message_id=message_id,
                    attachment_id=att.attachment_id)
                statement = res.statement_response
                cols = [c.name for c in statement.manifest.schema.columns]
                rows = (statement.result.data_array or [])[:50] if statement.result else []
                table = pd.DataFrame(rows, columns=cols)
            except Exception:
                table = None
    if not texts and table is None:
        texts.append("Genie could not answer that from the data in its space. Try rephrasing the question.")
    return {"answer": "\n\n".join(dict.fromkeys(texts)), "sql": sql, "table": table, "route_to": None}


def _genie_chart(df):
    """Build a simple chart from an answer table: first text/date column on the x axis, numeric columns as bars (or lines over time)."""
    try:
        d = df.copy().head(40)
        num = []
        for c in d.columns:
            conv = pd.to_numeric(d[c], errors="coerce")
            if conv.notna().sum() >= max(1, int(len(d) * 0.8)) and not str(c).lower().endswith(("_id", "id", "year")) :
                d[c] = conv
                num.append(c)
        if not num:
            return None
        cats = [c for c in d.columns if c not in num]
        xcol = cats[0] if cats else None
        x = d[xcol].astype(str) if xcol else pd.Series([str(i + 1) for i in range(len(d))])
        is_time = bool(xcol) and (any(w in str(xcol).lower() for w in ("month", "date", "period", "day", "year"))
                                  or pd.to_datetime(d[xcol], errors="coerce").notna().all())
        palette = ["#1E7FD0", "#08AFC2", "#0B3C75", "#6FB1E8", "#7FD6E0", "#3B5B7A"]
        fig = go.Figure()
        for i, c in enumerate(num[:4]):
            if is_time:
                fig.add_trace(go.Scatter(x=x, y=d[c], name=str(c).replace("_", " ").title(), mode="lines+markers", line=dict(color=palette[i % 6])))
            else:
                fig.add_trace(go.Bar(x=x, y=d[c], name=str(c).replace("_", " ").title(), marker_color=palette[i % 6]))
        fig.update_layout(height=300, margin=dict(l=10, r=10, t=10, b=10), paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
                          legend=dict(orientation="h", y=-0.25), barmode="group", font=dict(size=11))
        fig.update_xaxes(showgrid=False)
        fig.update_yaxes(gridcolor="#E3EBF3")
        return fig
    except Exception:
        return None


@st.fragment
def render_energy360_ai_assistant(page, start_d=None, end_d=None, state="All US"):
    """Render the same floating AI assistant on every app page."""
    if "energy360_ai_messages" not in st.session_state:
        st.session_state["energy360_ai_messages"] = []
    use_genie = bool(_genie_space_id())
    _name = "Energy Insights"
    def _set_genie_open(flag):
        st.session_state["energy360_genie_open"] = flag
    if not st.session_state.get("energy360_genie_open", False):
        # Closed: only the floating button shows.
        with st.container(key="energy360_ai_launcher"):
            with st.container(key="energy360_genie_open_btn"):
                st.button("Energy Insights", icon=":material/smart_toy:",
                          help="Ask questions about Energy 360", on_click=_set_genie_open, args=(True,))
        return
    # Open: the chat window replaces the button and has its own close (X) button.
    with st.container(key="energy360_ai_launcher"):
        with st.container(key="energy360_genie_panel"):
            st.markdown(
                f'<div class="genie-header"><div class="genie-avatar">&#10024;</div><div>'
                f'<div class="genie-title">{_name}</div>'
                f'</div></div>',
                unsafe_allow_html=True)
            def _genie_reset():
                st.session_state["energy360_ai_messages"] = []
                st.session_state.pop("energy360_genie_conversation", None)
            # Top-right corner of the header: New conversation (left) and Close (right).
            with st.container(key="energy360_genie_actions"):
                if use_genie and st.session_state["energy360_ai_messages"]:
                    st.button("", key="energy360_genie_reset", icon=":material/refresh:", help="New conversation", on_click=_genie_reset)
                with st.container(key="energy360_genie_close_btn"):
                    st.button("", key="energy360_genie_close_btn_b", icon=":material/close:", help="Close Genie",
                              on_click=_set_genie_open, args=(False,))
            has_messages = bool(st.session_state["energy360_ai_messages"])
            msgs_box = st.container(key="energy360_genie_chat" if has_messages else "energy360_genie_welcome")
            pending = None
            if not has_messages:
                with msgs_box:
                    st.markdown('<div class="genie-hint">Try asking</div>', unsafe_allow_html=True)
                    for i, sug in enumerate([
                        "Which property has the highest energy cost?",
                        "Show monthly electricity usage for the last 12 months",
                        "Which bills are overdue or unpaid?",
                        "What are the top 5 vendors by spend?",
                    ]):
                        if st.button(sug, key=f"genie_sug_{i}", use_container_width=True, icon=":material/bolt:"):
                            pending = sug
            # Message box at the bottom of the window, with the Send button inside it on the right.
            with st.container(key="energy360_genie_bottom"):
                with st.form("energy360_ai_chat_form", clear_on_submit=True, border=False):
                    _c_text, _c_send = st.columns([9, 1], vertical_alignment="center")
                    question = _c_text.text_input("Ask a question", placeholder="Type your question here...", label_visibility="collapsed")
                    submitted = _c_send.form_submit_button("", icon=":material/send:", help="Send")
                status_slot = st.empty()  # "working on it" text shows just below the message box
            if pending:
                question, submitted = pending, True
            if submitted and question.strip():
                history = st.session_state["energy360_ai_messages"][-8:]
                st.session_state["energy360_ai_messages"].append({"role": "user", "content": question.strip()})
                status_slot.markdown(
                    f'<div class="genie-thinking"><span class="genie-dots"><span></span><span></span><span></span></span>'
                    f'Working on your question...</div>', unsafe_allow_html=True)
                try:
                    if use_genie:
                        result = _ask_energy360_genie(question.strip())
                    else:
                        result = _ask_energy360_ai(page, question.strip(), history, start_d, end_d, state)
                    st.session_state["energy360_ai_messages"].append({
                        "role": "assistant", "content": result["answer"], "route_to": result["route_to"],
                        "sql": result.get("sql", ""), "table": result.get("table")
                    })
                    if result["route_to"] and result["route_to"] != page:
                        st.session_state["active_energy_page"] = result["route_to"]
                        st.rerun()
                except Exception as exc:
                    st.session_state["energy360_ai_messages"].append({
                        "role": "assistant", "content": "I couldn't reach the AI service. " + str(exc)
                    })
                st.rerun(scope="fragment")
            # The middle area scrolls. Newest message is at the bottom, right above the message box.
            msgs = st.session_state["energy360_ai_messages"][-12:]
            with msgs_box:
                for idx in reversed(range(len(msgs))):
                    item = msgs[idx]
                    with st.chat_message(item.get("role", "assistant")):
                        st.markdown(item.get("content", ""))
                        if item.get("table") is not None and len(item["table"]):
                            # Table and Chart are buttons; click one to show it, click again to hide it.
                            vkey = f"energy360_genie_view_{idx}"
                            cur_view = st.session_state.get(vkey)
                            def _pick_view(k=vkey, v=None):
                                st.session_state[k] = None if st.session_state.get(k) == v else v
                            vb1, vb2, _vsp = st.columns([1, 1, 2])
                            vb1.button("Table", icon=":material/table_chart:", key=f"{vkey}_t", use_container_width=True,
                                       type="primary" if cur_view == "table" else "secondary", on_click=_pick_view, args=(vkey, "table"))
                            vb2.button("Chart", icon=":material/bar_chart:", key=f"{vkey}_c", use_container_width=True,
                                       type="primary" if cur_view == "chart" else "secondary", on_click=_pick_view, args=(vkey, "chart"))
                            if cur_view == "table":
                                st.dataframe(item["table"], use_container_width=True, hide_index=True)
                            elif cur_view == "chart":
                                fig = _genie_chart(item["table"])
                                if fig is None:
                                    st.caption("This answer has no numbers to chart. Use Table instead.")
                                else:
                                    st.plotly_chart(fig, use_container_width=True, key=f"{vkey}_fig")
                        if item.get("role") == "assistant" and item.get("route_to") and item.get("route_to") != page:
                            target = item["route_to"]
                            st.button(
                                f"Go to {target}",
                                key=f"energy360_ai_route_{idx}_{target}",
                                on_click=_choose_page,
                                args=(target,),
                                use_container_width=True,
                            )


# ------------------------- App entry -------------------------
try:
    # Restore the Property Operations context when a row action link is opened.
    _crud_page = st.query_params.get("crud_page", "")
    _crud_property = st.query_params.get("crud_property", "")
    _crud_section = st.query_params.get("crud_section", "")
    if _crud_page:
        st.session_state["active_energy_page"] = _crud_page
    if _crud_property:
        st.session_state["selected_energy_property"] = _crud_property
    if _crud_property and _crud_section:
        st.session_state[f"property_ops_section_{_crud_property}"] = _crud_section

    with st.spinner("Connecting to Databricks SQL Warehouse..."):
        available=table_list()
    expected = {
        "dim_property","dim_commodity","dim_meter","dim_utility_account","dim_vendor",
        "fact_property_energy_usage"
    }
    missing=sorted(expected-set(available))
    if missing:
        st.warning("Expected tables not found in configured schema: "+", ".join(missing))
    page=filters()
    # Page switch: first show only a loader so the old page is cleared completely, then draw the new page.
    # Otherwise the old page's charts stay on screen, half faded, until the new ones replace them.
    _drawn_page = st.session_state.get("_e360_drawn_page")
    if _drawn_page is not None and _drawn_page != page:
        st.session_state["_e360_drawn_page"] = page
        render_hero(page)
        st.markdown(
            """<style>.e360-page-loader { display:flex; align-items:center; gap:.7rem; margin:2.2rem 0; color:#17324D; font-weight:650; }
            .e360-page-loader i { width:22px; height:22px; border-radius:50%; border:3px solid #CFE6EE; border-top-color:#08AFC2;
                                   animation: e360spin .8s linear infinite; display:inline-block; }
            @keyframes e360spin { to { transform: rotate(360deg); } }</style>
            <div class="e360-page-loader"><i></i> Loading """ + html.escape(str(page)) + """...</div>""",
            unsafe_allow_html=True)
        _page_switch_ticker()
        st.stop()
    st.session_state["_e360_drawn_page"] = page
    st.session_state["_e360_tick"] = 0
    _previous_page = st.session_state.get("_last_rendered_page")
    st.session_state["_last_rendered_page"] = page
    st.session_state["_last_subheader"] = ""
    if _previous_page is not None and _previous_page != page:
        # Switching tabs: hide the previous tab's visuals while the new one loads.
        st.markdown('<style>[data-testid="stMain"] [data-stale="true"]{display:none !important}</style>', unsafe_allow_html=True)
    render_hero(page)
    # When the page changes, hide the previous page straight away and show a loader until the new one is ready.
    _last_page = st.session_state.get("_energy360_last_page")
    _loader = st.empty()
    if _last_page is not None and _last_page != page:
        _loader.markdown(
            """<style>
            [data-testid="stMain"] [data-stale="true"],
            [data-testid="stMain"] .stale-element { display: none !important; }
            /* Boxes, expanders and columns of the old page hold no fresh content, so hide them too. */
            [data-testid="stMain"] [data-testid="stLayoutWrapper"]:not(:has([data-stale="false"])),
            [data-testid="stMain"] [data-testid="stExpander"]:not(:has([data-stale="false"])),
            [data-testid="stMain"] [data-testid="stHorizontalBlock"]:not(:has([data-stale="false"])),
            [data-testid="stMain"] [data-testid="stForm"]:not(:has([data-stale="false"])),
            [data-testid="stMain"] [data-testid="stTabs"]:not(:has([data-stale="false"])) { display: none !important; }
            .e360-page-loader { display:flex; align-items:center; gap:.7rem; margin:2.2rem 0; color:#17324D; font-weight:650; }
            .e360-page-loader i { width:22px; height:22px; border-radius:50%; border:3px solid #CFE6EE; border-top-color:#08AFC2;
                                   animation: e360spin .8s linear infinite; display:inline-block; }
            @keyframes e360spin { to { transform: rotate(360deg); } }
            </style>
            <div class="e360-page-loader"><i></i> Loading """ + html.escape(str(page)) + """...</div>""",
            unsafe_allow_html=True)
    st.session_state["_energy360_last_page"] = page
    # Global filter pane removed: use the full available date range and all US states.
    try:
        start_d, end_d = date_bounds()
    except Exception:
        start_d, end_d = None, None
    state = "All US"
    if page=="Executive Dashboard": render_dashboard(start_d,end_d,state)
    elif page=="Energy Generation": render_generation(start_d,end_d,state)
    elif page=="Transmission & Distribution": render_grid(start_d,end_d,state)
    elif page=="Energy Consumption": render_consumption(start_d,end_d,state)
    elif page=="Property Energy Management": render_property_energy_management()
    elif page=="Energy Compliance": render_energy_compliance()
    elif page=="Budgets / Savings": render_budgets_savings()
    elif page=="Contract Portfolio": render_contract_portfolio()
    elif page=="Benchmarking": render_benchmarking()
    elif page=="Service Confirmations": render_service_confirmations()
    elif page=="Bill Import": render_bill_import()
    elif page=="Power BI": render_powerbi_report()
    elif page=="Databricks": render_databricks_dashboard()
    elif page=="Asset Management": render_assets(start_d,end_d,state)
    elif page=="Forecasting & Analytics": render_forecasting(start_d,end_d,state)
    elif page=="Sustainability": render_sustainability(start_d,end_d,state)
    elif page=="Energy Cost & Trading": render_costs(start_d,end_d,state)
    elif page=="Geographical Analysis": render_geography(start_d,end_d)
    elif page=="Reports & Insights": render_reports(start_d,end_d,state)
    render_energy360_ai_assistant(page, start_d, end_d, state)
    _loader.empty()
except DataAccessError as e:
    _loader.empty()
    st.error("Could not connect to your Energy 360 data.")
    st.code(str(e))
    st.markdown("""
Check:
1. App Resources includes a SQL Warehouse.
2. App service principal has `USE CATALOG`, `USE SCHEMA`, and `SELECT` grants.
3. `ENERGY360_CATALOG` and `ENERGY360_SCHEMA` match the actual Unity Catalog location.
4. The warehouse is running and the app has permission to use it.
""")
except Exception as e:
    st.error("An unexpected application error occurred.")
    st.exception(e)
