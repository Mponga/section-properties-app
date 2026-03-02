# app.py
import streamlit as st
import pandas as pd
import numpy as np
import plotly.graph_objects as go
import math

st.set_page_config(page_title="Section Properties (Profiles + Table)", layout="wide")

# ============================================================
# Formatting helpers
# ============================================================

def fmt_sci(x, sig=4):
    """Return a string like '1.234 × 10^6' for nonzero x, otherwise '0'."""
    if x is None or (isinstance(x, float) and np.isnan(x)):
        return "—"
    if np.isclose(x, 0.0):
        return "0"
    exp = int(np.floor(np.log10(abs(x))))
    mant = x / (10 ** exp)
    # Keep exp small if number is already moderate
    if -3 <= exp <= 3:
        return f"{x:.{sig}g}"
    return f"{mant:.{sig}g} × 10^{exp}"

def small_math_line(label, value, units):
    # HTML small for compact display
    return f"<div style='font-size: 0.9em; line-height: 1.25;'><b>{label}</b> = {value} {units}</div>"

# ============================================================
# Templates (centroid-based rectangles)
# Convention matches your table:
# - (xcg, ycg) is rectangle centroid
# - +y is downward from skin centroid
# ============================================================
def template_T(B=60.0, tf=1.6, tw=0.9, hw=30.0, y_flange=0.0):
    """
    Simple T made of 2 rectangles.
    +y downward.
    y_flange is the flange centroid y-location.
    """
    y_web = y_flange + tf/2.0 + hw/2.0
    rows = [
        {"name":"Skin", "b":B,  "h":tf, "xcg":0.0, "ycg":y_flange, "hole":False, "plate_bc": "pinned-pinned", "is_skin": True},
        {"name":"Stiffener",    "b":tw, "h":hw, "xcg":0.0, "ycg":y_web,    "hole":False, "plate_bc": "pinned-free", "is_skin": False},
    ]
    return pd.DataFrame(rows)
    
def template_Z_nonsym_reinforced_skin(
    skin_b=56.5, t_skin=2.0,
    flange_b=10.0, t_st=1.0,
    web_t=1.0, web_h=30.0,
    flange1_x=5.0, flange2_x=-5.0,
    y_skin=0.0
):
    """
    Non-symmetric Z reinforced skin (exact structure of your table):

      Skin      b=skin_b  h=t_skin   x=0          y=0
      flange_1  b=flange_b h=t_st    x=flange1_x  y=t_skin/2 + t_st/2
      web       b=web_t    h=web_h   x=0          y=t_skin/2 + web_h/2
      flange_2  b=flange_b h=t_st    x=flange2_x  y=t_skin/2 + web_h + t_st/2

    +y downward convention.
    """

    y_skin_bottom = y_skin + t_skin / 2.0

    rows = [
        {"name": "Skin",     "b": skin_b,   "h": t_skin, "xcg": 0.0,       "ycg": y_skin,                     "hole": False, "plate_bc": "pinned-pinned", "is_skin": True},
        {"name": "flange_1", "b": flange_b, "h": t_st,   "xcg": flange1_x, "ycg": y_skin_bottom + t_st/2.0,   "hole": False, "plate_bc": "pinned-free", "is_skin": False},
        {"name": "web",      "b": web_t,    "h": web_h,  "xcg": 0.0,       "ycg": y_skin_bottom + web_h/2.0,  "hole": False, "plate_bc": "pinned-pinned", "is_skin": False},
        {"name": "flange_2", "b": flange_b, "h": t_st,   "xcg": flange2_x, "ycg": y_skin_bottom + web_h + t_st/2.0, "hole": False, "plate_bc": "pinned-free", "is_skin": False},
    ]
    return pd.DataFrame(rows)

def template_hat(skin_b=56.5, t_skin=1.6, t_st=0.9, Lf=9.5, Hw=31.8, Lt=19.0):
    y_skin = 0.0
    y_skin_bottom = y_skin + t_skin / 2.0  # +y downward

    rows = []
    rows.append({"name": "Skin", "b": skin_b, "h": t_skin, "xcg": 0.0, "ycg": y_skin, "hole": False, "plate_bc": "pinned-pinned", "is_skin": True})

    # bottom flange plates
    y_flange = y_skin_bottom + t_st / 2.0
    x_flange = (Lt / 2.0) + (Lf / 2.0)
    rows.append({"name": "Stiff_plate_1", "b": Lf, "h": t_st, "xcg": -x_flange, "ycg": y_flange, "hole": False, "plate_bc": "pinned-free", "is_skin": False})

    # left web
    y_web = y_skin_bottom + Hw / 2.0
    x_web = Lt / 2.0
    rows.append({"name": "Stiff_plate_2", "b": t_st, "h": Hw, "xcg": -x_web, "ycg": y_web, "hole": False, "plate_bc": "pinned-pinned", "is_skin": False})

    # top plate
    y_cap = y_skin_bottom + Hw
    rows.append({"name": "Stiff_plate_3", "b": Lt, "h": t_st, "xcg": 0.0, "ycg": y_cap, "hole": False, "plate_bc": "pinned-pinned", "is_skin": False})

    # right web
    rows.append({"name": "Stiff_plate_4", "b": t_st, "h": Hw, "xcg": x_web, "ycg": y_web, "hole": False, "plate_bc": "pinned-pinned", "is_skin": False})

    # right flange
    rows.append({"name": "Stiff_plate_5", "b": Lf, "h": t_st, "xcg": x_flange, "ycg": y_flange, "hole": False, "plate_bc": "pinned-free", "is_skin": False})

    return pd.DataFrame(rows)

def template_rectangle(b=50.0, h=5.0, xcg=0.0, ycg=0.0):
    return pd.DataFrame([{"name":"Skin","b":b,"h":h,"xcg":xcg,"ycg":ycg,"hole":False, "plate_bc": "pinned-pinned", "is_skin": True}])

def template_inverted_T(skin_b=60.0, t_skin=1.6, t_st=0.9, web_h=30.0, flange_b=20.0):
    y_skin = 0.0
    y_skin_bottom = y_skin + t_skin/2.0
    rows = [
        {"name":"Skin", "b":skin_b, "h":t_skin, "xcg":0.0, "ycg":y_skin, "hole":False, "plate_bc": "pinned-pinned", "is_skin": True},
        {"name":"Web",  "b":t_st,   "h":web_h,  "xcg":0.0, "ycg":y_skin_bottom + web_h/2.0, "hole":False, "plate_bc": "pinned-pinned", "is_skin": False},
        {"name":"Flange","b":flange_b,"h":t_st, "xcg":0.0, "ycg":y_skin_bottom + web_h + t_st/2.0, "hole":False, "plate_bc": "pinned-free", "is_skin": False},
    ]
    return pd.DataFrame(rows)

def template_Z(skin_b=60.0, t_skin=1.6, t_st=0.9, leg_h=25.0, offset=15.0, connector_y="top"):
    y_skin = 0.0
    y_skin_bottom = y_skin + t_skin/2.0
    y_leg = y_skin_bottom + leg_h/2.0
    y_conn = (y_skin_bottom + leg_h - t_st/2.0) if connector_y == "top" else (y_skin_bottom + t_st/2.0)
    rows = [
        {"name":"Skin", "b":skin_b, "h":t_skin, "xcg":0.0, "ycg":y_skin, "hole":False, "plate_bc": "pinned-pinned", "is_skin": True},
        {"name":"Leg_L", "b":t_st, "h":leg_h, "xcg":-offset, "ycg":y_leg, "hole":False, "plate_bc": "pinned-pinned", "is_skin": False},
        {"name":"Leg_R", "b":t_st, "h":leg_h, "xcg": offset, "ycg":y_leg, "hole":False, "plate_bc": "pinned-pinned", "is_skin": False},
        {"name":"Connector", "b":2*offset, "h":t_st, "xcg":0.0, "ycg":y_conn, "hole":False, "plate_bc": "pinned-pinned", "is_skin": False},
    ]
    return pd.DataFrame(rows)

# ============================================================
# Computations
# ============================================================

def clean_rectangles(df: pd.DataFrame) -> pd.DataFrame:
    d = df.copy()
    for col in ["xcg", "ycg", "b", "h"]:
        d[col] = pd.to_numeric(d[col], errors="coerce")
    d = d.dropna(subset=["xcg", "ycg", "b", "h"])
    d = d[(d["b"] > 0) & (d["h"] > 0)]
    if "hole" not in d.columns:
        d["hole"] = False
    if "name" not in d.columns:
        d["name"] = ""
    d["hole"] = d["hole"].astype(bool)
    return d

def compute_section_properties(df: pd.DataFrame):
    if df is None or df.empty:
        return None
    d = clean_rectangles(df)
    if d.empty:
        return None

    sign = np.where(d["hole"].values, -1.0, 1.0)
    b = d["b"].values
    h = d["h"].values
    xi = d["xcg"].values
    yi = d["ycg"].values

    Ai = sign * (b * h)
    A = Ai.sum()
    if np.isclose(A, 0.0):
        return {"valid": False, "reason": "Total area is ~0 (solids cancel holes)."}

    xbar = (Ai * xi).sum() / A
    ybar = (Ai * yi).sum() / A

    Ixx_ci = sign * (b * h**3) / 12.0
    Iyy_ci = sign * (h * b**3) / 12.0

    dx = xi - xbar
    dy = yi - ybar

    Ixx = (Ixx_ci + Ai * dy**2).sum()
    Iyy = (Iyy_ci + Ai * dx**2).sum()
    Ixy = (Ai * dx * dy).sum()

    # corners for plot
    d_out = d.copy()
    d_out["x0"] = d_out["xcg"] - d_out["b"]/2.0
    d_out["y0"] = d_out["ycg"] - d_out["h"]/2.0

    return dict(valid=True, clean_df=d_out, A=A, xbar=xbar, ybar=ybar, Ixx_c=Ixx, Iyy_c=Iyy, Ixy_c=Ixy)

def inertias_about_point(props, xref, yref):
    A = props["A"]
    dx = props["xbar"] - xref
    dy = props["ybar"] - yref
    Ixx = props["Ixx_c"] + A * dy**2
    Iyy = props["Iyy_c"] + A * dx**2
    Ixy = props["Ixy_c"] + A * dx * dy
    return Ixx, Iyy, Ixy

def make_plot(d, show_grid=True, show_labels=True, show_centroid=True, xbar=None, ybar=None):
    fig = go.Figure()
    for _, r in d.iterrows():
        x0, y0, b, h = r["x0"], r["y0"], r["b"], r["h"]
        is_hole = bool(r["hole"])
        name = str(r.get("name", ""))

        xs = [x0, x0+b, x0+b, x0, x0]
        ys = [y0, y0, y0+h, y0+h, y0]

        fig.add_trace(go.Scatter(
            x=xs, y=ys, mode="lines",
            name=f"{name} ({'hole' if is_hole else 'solid'})",
            line=dict(width=3, dash="dot" if is_hole else "solid"),
            showlegend=True
        ))

        if not is_hole:
            fig.add_trace(go.Scatter(
                x=[x0, x0+b, x0+b, x0],
                y=[y0, y0, y0+h, y0+h],
                mode="lines", fill="toself",
                line=dict(width=0), opacity=0.15, showlegend=False
            ))

        if show_labels and name.strip():
            fig.add_trace(go.Scatter(
                x=[r["xcg"]], y=[r["ycg"]],
                mode="text", text=[name],
                textposition="middle center", showlegend=False
            ))

    if show_centroid and (xbar is not None) and (ybar is not None):
        fig.add_trace(go.Scatter(
            x=[xbar], y=[ybar],
            mode="markers+text", text=["CG"],
            textposition="top center",
            marker=dict(size=10),
            showlegend=False
        ))

    fig.update_layout(
        xaxis_title="x", yaxis_title="y",
        hovermode="closest", height=520,
        margin=dict(l=20, r=20, t=20, b=20),
    )
    fig.update_yaxes(scaleanchor="x", scaleratio=1)
    fig.update_xaxes(showgrid=show_grid, zeroline=True)
    fig.update_yaxes(showgrid=show_grid, zeroline=True)
    return fig

# ============================================================
# Sidebar controls
# ============================================================

st.sidebar.header("Profiles + Manual mode")

st.sidebar.header("Profiles + Manual mode")

profile = st.sidebar.selectbox(
    "Profile library",
    ["Manual (do not overwrite)", "Hat", "Inverted T", "T", "U-channel", "Rectangle", "Z (non-symmetric reinforced skin)"],
    index=1
)

st.sidebar.subheader("Actions")
apply_profile = st.sidebar.button("Apply selected profile to table", use_container_width=True)
load_hat_example = st.sidebar.button("Load YOUR Hat example (exact)", use_container_width=True)
clear_table = st.sidebar.button("Clear table", use_container_width=True)

units = st.sidebar.selectbox("Units label (display only)", ["mm", "cm", "in", "m"], index=0)

st.sidebar.subheader("Buckling inputs")

E_choice = st.sidebar.selectbox(
    "Material (Elastic modulus E)",
    ["Aluminium (69,000 MPa)", "Al 2024-T4 (73,000 MPa)", "Manual"],
    index=0
)

if E_choice == "Aluminium (69,000 MPa)":
    E_MPa = 69000.0
elif E_choice == "Al 2024-T4 (73,000 MPa)":
    E_MPa = 73000.0
else:
    E_MPa = st.sidebar.number_input("E [MPa]", value=70000.0, step=1000.0)

L = st.sidebar.number_input(
    f"Rib spacing / column length L [{units}]",
    value=500.0, step=10.0
)

# -------------------------------------------------
# Dynamic parameter panels (only show what is needed)
# -------------------------------------------------

params = {}

if profile == "Hat":
    st.sidebar.subheader("Hat parameters")

    params["skin_b"] = st.sidebar.number_input("Skin width", value=56.5, step=0.1)
    params["t_skin"] = st.sidebar.number_input("Skin thickness", value=1.6, step=0.1)
    params["t_st"]   = st.sidebar.number_input("Stiffener thickness", value=0.9, step=0.1)

    params["Lf"] = st.sidebar.number_input("Flange length", value=9.5, step=0.1)
    params["Hw"] = st.sidebar.number_input("Web height", value=31.8, step=0.1)
    params["Lt"] = st.sidebar.number_input("Top plate length", value=19.0, step=0.1)

elif profile == "Inverted T":
    st.sidebar.subheader("Inverted-T parameters")

    params["skin_b"] = st.sidebar.number_input("Skin width", value=60.0, step=0.1)
    params["t_skin"] = st.sidebar.number_input("Skin thickness", value=1.6, step=0.1)
    params["t_st"]   = st.sidebar.number_input("Web/Flange thickness", value=0.9, step=0.1)

    params["web_h"] = st.sidebar.number_input("Web height", value=30.0, step=0.1)
    params["flange_b"] = st.sidebar.number_input("Flange width", value=20.0, step=0.1)

elif profile == "T":
    st.sidebar.subheader("T-section parameters")

    params["B"]  = st.sidebar.number_input("Skin width", value=60.0, step=0.1)
    params["tf"] = st.sidebar.number_input("Skin thickness", value=1.6, step=0.1)
    params["tw"] = st.sidebar.number_input("Stiffener thickness", value=0.9, step=0.1)
    params["hw"] = st.sidebar.number_input("Stiffener height", value=30.0, step=0.1)

elif profile == "U-channel":
    st.sidebar.subheader("U-channel section parameters")

    params["skin_b"] = st.sidebar.number_input("Skin width", value=60.0, step=0.1)
    params["t_skin"] = st.sidebar.number_input("Skin thickness", value=1.6, step=0.1)
    params["t_st"]   = st.sidebar.number_input("Stiffener thickness", value=0.9, step=0.1)

    params["leg_h"] = st.sidebar.number_input("Leg height", value=25.0, step=0.1)
    params["offset"] = st.sidebar.number_input("Horizontal offset", value=15.0, step=0.1)

elif profile == "Rectangle":
    st.sidebar.subheader("Rectangle parameters")

    params["b"] = st.sidebar.number_input("Width", value=50.0, step=0.1)
    params["h"] = st.sidebar.number_input("Height", value=5.0, step=0.1)

elif profile == "Z (non-symmetric reinforced skin)":
    st.sidebar.subheader("Non-symmetric Z reinforced skin parameters")

    params["skin_b"] = st.sidebar.number_input("Skin width", value=56.5, step=0.1)
    params["t_skin"] = st.sidebar.number_input("Skin thickness", value=2.0, step=0.1)

    params["flange_b"] = st.sidebar.number_input("Flange length (both flanges)", value=10.0, step=0.1)
    params["t_st"]     = st.sidebar.number_input("Flange thickness", value=1.0, step=0.1)

    params["web_t"] = st.sidebar.number_input("Web thickness", value=1.0, step=0.1)
    params["web_h"] = st.sidebar.number_input("Web height", value=30.0, step=0.1)

    params["flange1_x"] = st.sidebar.number_input("Flange 1 xcg", value=5.0, step=0.1)
    params["flange2_x"] = st.sidebar.number_input("Flange 2 xcg", value=-5.0, step=0.1)

    # optional: allow manual override of flange y locations
    params["y_skin"] = st.sidebar.number_input("Skin ycg", value=0.0, step=0.1)


st.sidebar.subheader("Plot")
show_grid = st.sidebar.checkbox("Show grid", value=True)
show_labels = st.sidebar.checkbox("Show labels", value=True)
show_centroid = st.sidebar.checkbox("Show centroid", value=True)

st.sidebar.subheader("Reference point")
use_ref = st.sidebar.checkbox("Compute inertias about (x_ref, y_ref)", value=False)
xref = st.sidebar.number_input("x_ref", value=0.0, step=1.0)
yref = st.sidebar.number_input("y_ref", value=0.0, step=1.0)

# ============================================================
# Session init + safe resets (fixes template/edit errors)
# ============================================================

if "rects_df" not in st.session_state:
    st.session_state["rects_df"] = template_hat()

def reset_editor_state_with_df(df):
    st.session_state["rects_df"] = df
    # Key trick: reset data_editor widget state so it doesn't conflict with new rows
    if "rect_editor" in st.session_state:
        del st.session_state["rect_editor"]

if clear_table:
    reset_editor_state_with_df(pd.DataFrame(columns=["name","b","h","xcg","ycg","hole","plate_bc","is_skin"]))

if load_hat_example:
    reset_editor_state_with_df(template_hat(skin_b=56.5, t_skin=1.6, t_st=0.9, Lf=9.5, Hw=31.8, Lt=19.0))


if apply_profile and profile != "Manual (do not overwrite)":

    if profile == "Hat":
        reset_editor_state_with_df(
            template_hat(
                skin_b=params["skin_b"],
                t_skin=params["t_skin"],
                t_st=params["t_st"],
                Lf=params["Lf"],
                Hw=params["Hw"],
                Lt=params["Lt"],
            )
        )

    elif profile == "Inverted T":
        reset_editor_state_with_df(
            template_inverted_T(
                skin_b=params["skin_b"],
                t_skin=params["t_skin"],
                t_st=params["t_st"],
                web_h=params["web_h"],
                flange_b=params["flange_b"],
            )
        )

    elif profile == "T":
        reset_editor_state_with_df(
            template_T(
                B=params["B"],
                tf=params["tf"],
                tw=params["tw"],
                hw=params["hw"],
                y_flange=0.0,
            )
        )

    elif profile == "U-channel":
        reset_editor_state_with_df(
            template_Z(
                skin_b=params["skin_b"],
                t_skin=params["t_skin"],
                t_st=params["t_st"],
                leg_h=params["leg_h"],
                offset=params["offset"],
            )
        )

    elif profile == "Rectangle":
        reset_editor_state_with_df(
            template_rectangle(
                b=params["b"],
                h=params["h"],
                xcg=0.0,
                ycg=0.0,
            )
        )
        
    elif profile == "Z (non-symmetric reinforced skin)":
        reset_editor_state_with_df(
            template_Z_nonsym_reinforced_skin(
                skin_b=params["skin_b"],
                t_skin=params["t_skin"],
                flange_b=params["flange_b"],
                t_st=params["t_st"],
                web_t=params["web_t"],
                web_h=params["web_h"],
                flange1_x=params["flange1_x"],
                flange2_x=params["flange2_x"],
                y_skin=params["y_skin"],
            )
        )




# ============================================================
# Main UI
# ============================================================

st.title("2D Section Properties (Rectangles + Profile Library)")
colL, colR = st.columns([1.2, 1.0], gap="large")

st.header("How it works")

with st.expander("Theory, assumptions, and equations", expanded=False):

    st.markdown("### Geometry model")
    st.markdown(
        "The section is modeled as a sum of axis-aligned rectangles "
        "defined by width $b$, height $h$, and centroid location $(x_i, y_i)$."
    )

    st.markdown("### Area and centroid")
    st.latex(r"A = \sum_i A_i")
    st.latex(r"\bar{x} = \frac{\sum_i A_i x_i}{\sum_i A_i}")
    st.latex(r"\bar{y} = \frac{\sum_i A_i y_i}{\sum_i A_i}")

    st.markdown("Each rectangle contributes:")
    st.latex(r"A_i = \pm b_i h_i")

    st.markdown("### Second moments of area")

    st.markdown("Rectangle centroidal inertias:")
    st.latex(r"I_{xx,c,i} = \frac{b_i h_i^3}{12}")
    st.latex(r"I_{yy,c,i} = \frac{h_i b_i^3}{12}")

    st.markdown("Parallel-axis theorem:")
    st.latex(r"I_{xx} = \sum_i \left( I_{xx,c,i} + A_i (y_i - \bar{y})^2 \right)")
    st.latex(r"I_{yy} = \sum_i \left( I_{yy,c,i} + A_i (x_i - \bar{x})^2 \right)")
    st.latex(r"I_{xy} = \sum_i A_i (x_i - \bar{x})(y_i - \bar{y})")

    st.markdown("### Euler column buckling")
    st.latex(r"\sigma_{cr}^E = \frac{\pi^2 E I_{xx}}{A L^2}")

    st.markdown("### Plate buckling")

    st.markdown("Skin:")
    st.latex(r"\sigma_{cr,skin} = k E \left( \frac{t_{skin}}{b_{skin}} \right)^2")

    st.markdown("Stiffener plate:")
    st.latex(r"\sigma_{cr,stiff} = k E \left( \frac{t}{b} \right)^2")

    st.markdown("Boundary condition factors:")
    st.latex(r"k = 4 \quad \text{(pinned–pinned)}")
    st.latex(r"k = 0.398 \quad \text{(pinned–free)}")

    st.markdown(
        "For each rectangle in the tool, we define:"
    )
    st.latex(r"t = \min(b, h), \quad b = \max(b, h)")
    
    ###########################################
    ####### End of how it works section #######
    ###########################################

with colL:
    st.subheader("Rectangles table (manual editing always allowed)")
    st.write("Rectangles are defined by centroid **(xcg, ycg)** and size **(b, h)**. Set **hole=True** to subtract material.")

    # Ensure required columns exist (so data_editor can show them)
    df = st.session_state["rects_df"].copy()

    if "plate_bc" not in df.columns:
        df["plate_bc"] = "pinned-pinned"  # default
    if "is_skin" not in df.columns:
        df["is_skin"] = False

    # Optional: auto-mark Skin row if present
    if "name" in df.columns:
        df.loc[df["name"].astype(str).str.lower() == "skin", "is_skin"] = True

    st.session_state["rects_df"] = df

    edited_df = st.data_editor(
        st.session_state["rects_df"],
        key="rect_editor",
        num_rows="dynamic",
        use_container_width=True,
        hide_index=True,
        column_config={
            "name": st.column_config.TextColumn("Element"),
            "b": st.column_config.NumberColumn("b", format="%.4f"),
            "h": st.column_config.NumberColumn("h", format="%.4f"),
            "xcg": st.column_config.NumberColumn("x", format="%.4f"),
            "ycg": st.column_config.NumberColumn("y", format="%.4f"),
            "hole": st.column_config.CheckboxColumn("hole"),
            "plate_bc": st.column_config.SelectboxColumn(
                "Plate BC",
                options=["pinned-pinned", "pinned-free"],
                help="Used for plate buckling stress of each rectangle (stiffener plates)."
            ),
            "is_skin": st.column_config.CheckboxColumn(
                "Skin?",
                help="Mark exactly one row as the skin for skin plate buckling."
            ),
        },
    )

    # Persist edits EVERY run (no “edit twice”)
    st.session_state["rects_df"] = edited_df

    st.caption("Tip: after typing, press Enter or click outside the cell to commit the edit.")

with colR:
    st.subheader("Live preview + results")
    props = compute_section_properties(st.session_state["rects_df"])

    if props is None:
        st.warning("Add at least one valid rectangle (b>0, h>0).")
    elif not props.get("valid", True):
        st.error(props.get("reason", "Invalid geometry."))
    else:
        dclean = props["clean_df"]
        st.plotly_chart(
            make_plot(dclean, show_grid, show_labels, show_centroid, props["xbar"], props["ybar"]),
            use_container_width=True
        )

        A = props["A"]
        xbar = props["xbar"]
        ybar = props["ybar"]

        st.markdown("### Section properties")
        c1, c2, c3 = st.columns(3)
        c1.metric(f"Area A [{units}²]", f"{A:.6g}")
        c2.metric(f"x̄ [{units}]", f"{xbar:.6g}")
        c3.metric(f"ȳ [{units}]", f"{ybar:.6g}")

        # Inertias (small + explicit scientific)
        Ixx_c = props["Ixx_c"]
        Iyy_c = props["Iyy_c"]
        Ixy_c = props["Ixy_c"]

        st.markdown("#### Second moments about centroid (clear scientific notation)")
        st.markdown(
            "\n".join([
                small_math_line("Ixx,c", fmt_sci(Ixx_c, sig=5), f"{units}⁴"),
                small_math_line("Iyy,c", fmt_sci(Iyy_c, sig=5), f"{units}⁴"),
                small_math_line("Ixy,c", fmt_sci(Ixy_c, sig=5), f"{units}⁴"),
            ]),
            unsafe_allow_html=True
        )

        if use_ref:
            Ixx_r, Iyy_r, Ixy_r = inertias_about_point(props, xref, yref)
            st.markdown("#### Inertias about reference point")
            st.markdown(
                "\n".join([
                    small_math_line("Ixx,ref", fmt_sci(Ixx_r, sig=5), f"{units}⁴"),
                    small_math_line("Iyy,ref", fmt_sci(Iyy_r, sig=5), f"{units}⁴"),
                    small_math_line("Ixy,ref", fmt_sci(Ixy_r, sig=5), f"{units}⁴"),
                    f"<div style='font-size:0.9em; color: #555;'>Reference: (x_ref, y_ref)=({xref:.6g},{yref:.6g}) {units}</div>"
                ]),
                unsafe_allow_html=True
            )

        # =========================================================
        # INSERT BUCKLING COMPUTATIONS + DISPLAY RIGHT HERE
        # =========================================================
        # Euler column buckling stress (MPa)
        sigma_E = None
        if (L is not None) and (L > 0) and (A > 0) and (Ixx_c > 0):
            sigma_E = (math.pi**2 * E_MPa * Ixx_c) / (A * L**2)

        # Plate buckling stresses
        dcalc = dclean.copy()

        # Find skin row: prefer checkbox is_skin, fallback to name == "Skin"
        skin_rows = pd.DataFrame()
        if "is_skin" in dcalc.columns:
            skin_rows = dcalc[dcalc["is_skin"] == True]
        if skin_rows.empty and "name" in dcalc.columns:
            skin_rows = dcalc[dcalc["name"].astype(str).str.lower() == "skin"]

#        sigma_skin = None
#        if not skin_rows.empty:
#            skin = skin_rows.iloc[0]
#            b_skin = float(skin["b"])
#            t_skin = float(skin["h"])
#            k_skin = 4.0
#            if b_skin > 0 and t_skin > 0:
#                sigma_skin = k_skin * E_MPa * (t_skin / b_skin) ** 2

        # -------------------------------------------------
        # Skin plate buckling
        # -------------------------------------------------
        sigma_skin = None
        skin_info = None   # <<< ADD THIS LINE (important)

        # Find skin row: first try checkbox "is_skin", otherwise row named "Skin"
        skin_rows = pd.DataFrame()

        if "is_skin" in dcalc.columns:
            skin_rows = dcalc[dcalc["is_skin"] == True]

        if skin_rows.empty and "name" in dcalc.columns:
            skin_rows = dcalc[dcalc["name"].astype(str).str.lower() == "skin"]

        if not skin_rows.empty:
            skin = skin_rows.iloc[0]

            b_skin = float(skin["b"])
            t_skin = float(skin["h"])
            k_skin = 4.0

            if b_skin > 0 and t_skin > 0:
                sigma_skin = k_skin * E_MPa * (t_skin / b_skin) ** 2
                skin_info = (b_skin, t_skin, k_skin)   # <<< STORE INFO FOR DISPLAY

        # k based on boundary condition
        def plate_k_from_bc(bc: str) -> float:
            return 4.0 if bc == "pinned-pinned" else 0.398

        # Stiffener segments: all non-hole rectangles excluding skin
        stiff_rows = dcalc.copy()
        if not skin_rows.empty:
            stiff_rows = stiff_rows.drop(index=skin_rows.index, errors="ignore")
        if "hole" in stiff_rows.columns:
            stiff_rows = stiff_rows[stiff_rows["hole"] == False]

        stiff_results = []
        for _, r in stiff_rows.iterrows():
            b_raw = float(r["b"])
            h_raw = float(r["h"])
            t_plate = min(b_raw, h_raw)     # thickness
            b_plate = max(b_raw, h_raw)     # plate width

            if b_plate <= 0 or t_plate <= 0:
                continue

            bc = "pinned-pinned"
            if "plate_bc" in r and pd.notna(r["plate_bc"]):
                bc = str(r["plate_bc"])
            k = plate_k_from_bc(bc)

            sigma_seg = k * E_MPa * (t_plate / b_plate) ** 2

            stiff_results.append({
                "Element": r.get("name", ""),
                "BC": bc,
                "k": k,
                f"t [{units}]": t_plate,
                f"b [{units}]": b_plate,
                "sigma_cr [MPa]": sigma_seg
            })

        stiff_df = pd.DataFrame(stiff_results)

        # Pick critical (lowest) among Euler/skin/stiffener-min
        candidates = []
        if sigma_E is not None:
            candidates.append(("Euler column", sigma_E))
        if sigma_skin is not None:
            candidates.append(("Skin plate", sigma_skin))
        if not stiff_df.empty:
            candidates.append(("Stiffener plate (min segment)", float(stiff_df["sigma_cr [MPa]"].min())))

        critical_mode, critical_sigma = (None, None)
        if candidates:
            critical_mode, critical_sigma = min(candidates, key=lambda x: x[1])

        # Display buckling summary
        st.markdown("### Buckling checks (MPa)")
        lines = []
        lines.append(f"<div style='font-size:0.95em;'><b>E</b> = {E_MPa:,.0f} MPa</div>")
        lines.append(f"<div style='font-size:0.95em;'><b>L</b> = {L:.6g} {units}</div>")

        if sigma_E is not None:
            lines.append(f"<div style='font-size:0.95em;'><b>σ<sub>cr</sub><sup>E</sup></b> = {sigma_E:,.4g} MPa</div>")
        else:
            lines.append("<div style='font-size:0.95em; color:#a00;'><b>Euler:</b> needs Ixx>0, A>0, L>0</div>")

        if sigma_skin is not None:
            lines.append(f"<div style='font-size:0.95em;'><b>σ<sub>cr,skin</sub></b> = {sigma_skin:,.4g} MPa "
                         f"<span style='color:#666'>(k=4)</span></div>")
        else:
            lines.append("<div style='font-size:0.95em; color:#a00;'><b>Skin plate:</b> tick one row as <i>Skin?</i> (or name it 'Skin')</div>")

        if not stiff_df.empty:
            sig_min = float(stiff_df["sigma_cr [MPa]"].min())
            lines.append(f"<div style='font-size:0.95em;'><b>σ<sub>cr,stiff</sub></b> (min segment) = {sig_min:,.4g} MPa</div>")
        else:
            lines.append("<div style='font-size:0.95em; color:#a00;'><b>Stiffener plates:</b> add non-skin rectangles and set Plate BC</div>")

        if critical_sigma is not None:
            lines.append(
                f"<div style='margin-top:8px; padding:12px; border-radius:10px; "
                f"background:#ffe680; border:1px solid #e6c200; color:#000; "
                f"font-size:1.05em;'>"
                f"<b>Critical (lowest) buckling stress:</b> {critical_sigma:,.4g} MPa "
                f"<span style='color:#222;'>({critical_mode})</span></div>"
            )



        st.markdown("\n".join(lines), unsafe_allow_html=True)

        if not stiff_df.empty:
            with st.expander("Stiffener plate buckling by segment (details)"):
                st.dataframe(stiff_df.sort_values("sigma_cr [MPa]").reset_index(drop=True),
                             use_container_width=True)

        # =========================================================
        # END INSERT
        # =========================================================

        with st.expander("Show cleaned data used for calculations (includes x0,y0 corners)"):
            st.dataframe(dclean, use_container_width=True)
            
        # -------------------------------------------------
        # Display the buckling results
        # -------------------------------------------------
        st.markdown("### Buckling checks (stresses in MPa)")

        lines = []
        lines.append(f"<div style='font-size:0.95em;'><b>E</b> = {E_MPa:,.0f} MPa</div>")
        lines.append(f"<div style='font-size:0.95em;'><b>L</b> = {L:.6g} {units}</div>")

        if sigma_E is not None:
            lines.append(f"<div style='font-size:0.95em;'><b>σ<sub>cr</sub><sup>E</sup></b> = {sigma_E:,.4g} MPa "
                         f"<span style='color:#666'>(Euler: π² E Ixx / (A L²))</span></div>")
        else:
            lines.append("<div style='font-size:0.95em; color:#a00;'><b>Euler:</b> needs Ixx>0, A>0, L>0</div>")

        if sigma_skin is not None and skin_info is not None:
            b_skin, t_skin, k_skin = skin_info
            lines.append(f"<div style='font-size:0.95em;'><b>σ<sub>cr,skin</sub></b> = {sigma_skin:,.4g} MPa "
                         f"<span style='color:#666'>(k={k_skin}, t/b={t_skin:.4g}/{b_skin:.4g})</span></div>")
        else:
            lines.append("<div style='font-size:0.95em; color:#a00;'><b>Skin plate:</b> mark one row as <i>Skin?</i> (or name it 'Skin')</div>")

        if not stiff_df.empty:
            sig_min = float(stiff_df["sigma_cr [MPa]"].min())
            lines.append(f"<div style='font-size:0.95em;'><b>σ<sub>cr,stiff</sub></b> (min segment) = {sig_min:,.4g} MPa</div>")
        else:
            lines.append("<div style='font-size:0.95em; color:#a00;'><b>Stiffener plates:</b> add non-skin rectangles and set their Plate BC</div>")

#        # Critical highlight
#        if critical_sigma is not None:
#            lines.append(
#                f"<div style='margin-top:8px; padding:12px; border-radius:10px; "
#                f"background:#fff4cc; border:1px solid #f0d36b;'>"
#                f"<b>Critical (lowest) buckling stress:</b> {critical_sigma:,.4g} MPa "
#                f"<span style='color:#444;'>({critical_mode})</span></div>"
#            )

        st.markdown("\n".join(lines), unsafe_allow_html=True)

        # Detailed stiffener segment table
        if not stiff_df.empty:
            with st.expander("Stiffener plate buckling by segment (details)"):
                st.dataframe(
                    stiff_df.sort_values("sigma_cr [MPa]").reset_index(drop=True),
                    use_container_width=True
                )
        # -------------------------------------------------
        # End Display the buckling results
        # -------------------------------------------------

st.divider()
st.caption(
    "Notes: axis-aligned rectangles; holes subtract area/inertia; +y downward by convention (to match your stiffener tables)."
)

