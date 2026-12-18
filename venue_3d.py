from functools import lru_cache
import json
import math
from pathlib import Path
import tempfile


# Compact Plotly WebGL config (offline-ready, minimal modebar, responsive)
PLOTLY_CONFIG = {
    "responsive": True,
    "displaylogo": False,
    "scrollZoom": True,
    "modeBarButtonsToRemove": [
        "toImage",
        "select2d",
        "lasso2d",
        "resetCameraLastSave3d",
        "hoverClosest3d",
        "tableRotation",
    ],
}

# Precomputed unit-box triangle indices (12 triangles per box)
_BOX_TRIS = (
    (0, 1, 2), (0, 2, 3),  # bottom
    (4, 6, 5), (4, 7, 6),  # top
    (0, 4, 5), (0, 5, 1),  # front (-y)
    (2, 6, 7), (2, 7, 3),  # back (+y)
    (0, 3, 7), (0, 7, 4),  # left (-x)
    (1, 5, 6), (1, 6, 2),  # right (+x)
)

# Matte lighting: crisp flat shading with zero expensive specular/fresnel passes
_FAST_LIGHTING = dict(
    ambient=0.72,
    diffuse=0.68,
    specular=0.0,
    roughness=1.0,
    fresnel=0.0,
)

# Maximum rendered seat meshes before proportional downscaling
_MAX_VISUAL_SEATS = 300
_ULTRA_LITE_THRESHOLD = 500


class MeshBatch:
    """Accumulates strictly low-poly box/prism geometry into a single Mesh3d trace."""

    __slots__ = ("name", "color", "opacity", "showlegend", "x", "y", "z", "i", "j", "k")

    def __init__(self, name, color, opacity=1.0, showlegend=True):
        self.name = name
        self.color = color
        self.opacity = opacity
        self.showlegend = showlegend
        self.x = []
        self.y = []
        self.z = []
        self.i = []
        self.j = []
        self.k = []

    def is_empty(self):
        return not self.x

    def add_box(self, cx, cy, cz, sx, sy, sz, yaw=0.0, pitch=0.0):
        """Add an oriented rectangular prism (8 verts, 12 tris) quantized to 2 decimals."""
        hx, hy, hz = sx * 0.5, sy * 0.5, sz * 0.5
        cp, sp = math.cos(pitch), math.sin(pitch)
        cy_a, sy_a = math.cos(yaw), math.sin(yaw)

        base = len(self.x)
        x_app, y_app, z_app = self.x.append, self.y.append, self.z.append

        for lx, ly, lz in (
            (-hx, -hy, -hz), (hx, -hy, -hz), (hx, hy, -hz), (-hx, hy, -hz),
            (-hx, -hy, hz), (hx, -hy, hz), (hx, hy, hz), (-hx, hy, hz),
        ):
            py = ly * cp - lz * sp
            pz = ly * sp + lz * cp
            x_app(round(lx * cy_a - py * sy_a + cx, 2))
            y_app(round(lx * sy_a + py * cy_a + cy, 2))
            z_app(round(pz + cz, 2))

        i_app, j_app, k_app = self.i.append, self.j.append, self.k.append
        for a, b, c in _BOX_TRIS:
            i_app(base + a)
            j_app(base + b)
            k_app(base + c)

    def to_trace(self, go):
        return go.Mesh3d(
            x=self.x,
            y=self.y,
            z=self.z,
            i=self.i,
            j=self.j,
            k=self.k,
            color=self.color,
            opacity=self.opacity,
            name=self.name,
            showlegend=self.showlegend,
            hoverinfo="skip",
            hovertemplate=None,
            flatshading=True,
            lighting=_FAST_LIGHTING,
        )


def _add_chaise_lounge(seat_batch, frame_batch, x, y, z, yaw, add_side_table=False):
    """
    Ultra-low-poly 3D VIP Chaise Lounge (box/prism only).
    Local -Y faces the stage; +Y is the reclining backrest end.
    """
    cy_a, sy_a = math.cos(yaw), math.sin(yaw)

    def to_world(lx, ly, lz):
        return (
            x + lx * cy_a - ly * sy_a,
            y + lx * sy_a + ly * cy_a,
            z + lz,
        )

    bx, by, bz = to_world(0.0, -0.05, 0.28)
    seat_batch.add_box(bx, by, bz, 0.68, 1.06, 0.16, yaw=yaw)

    rx, ry, rz = to_world(0.0, 0.44, 0.50)
    seat_batch.add_box(rx, ry, rz, 0.68, 0.48, 0.13, yaw=yaw, pitch=0.62)

    for side in (-0.36, 0.36):
        ax, ay, az = to_world(side, 0.04, 0.24)
        frame_batch.add_box(ax, ay, az, 0.06, 0.90, 0.38, yaw=yaw)

    if add_side_table:
        tx, ty, tz = to_world(0.58, -0.18, 0.21)
        frame_batch.add_box(tx, ty, tz, 0.08, 0.08, 0.42, yaw=yaw)
        tx2, ty2, tz2 = to_world(0.58, -0.18, 0.44)
        frame_batch.add_box(tx2, ty2, tz2, 0.32, 0.32, 0.05, yaw=yaw)


def _add_auditorium_chair(seat_batch, frame_batch, x, y, z, yaw, ultra_lite=False):
    """
    Ultra-low-poly 3D Theater / Auditorium Chair (2–3 boxes total).
    Local -Y faces the stage.
    """
    cy_a, sy_a = math.cos(yaw), math.sin(yaw)

    def to_world(lx, ly, lz):
        return (
            x + lx * cy_a - ly * sy_a,
            y + lx * sy_a + ly * cy_a,
            z + lz,
        )

    if not ultra_lite:
        px, py, pz = to_world(0.0, 0.0, 0.15)
        frame_batch.add_box(px, py, pz, 0.20, 0.20, 0.30, yaw=yaw)

    sx, sy, sz = to_world(0.0, -0.02, 0.34)
    seat_batch.add_box(sx, sy, sz, 0.58, 0.50, 0.12, yaw=yaw)

    bx, by, bz = to_world(0.0, 0.24, 0.64)
    seat_batch.add_box(bx, by, bz, 0.58, 0.11, 0.54, yaw=yaw, pitch=0.18)


def _add_kiosk_with_bistro(
    struct_batch,
    frame_batch,
    accent_batch,
    cx,
    cy,
    z0,
    yaw,
    width=4.6,
    depth=2.0,
    height=2.6,
):
    """
    Ultra-low-poly 3D F&B kiosk using strictly box/prism geometry:
    counter, back wall, 2 front pillars, canopy roof, accent strips, and 2 bistro tables.
    """
    cy_a, sy_a = math.cos(yaw), math.sin(yaw)

    def to_world(lx, ly, lz):
        return (
            cx + lx * cy_a - ly * sy_a,
            cy + lx * sy_a + ly * cy_a,
            z0 + lz,
        )

    dx, dy, dz = to_world(0.0, 0.0, 0.55)
    struct_batch.add_box(dx, dy, dz, width * 0.88, depth * 0.68, 1.10, yaw=yaw)

    wx, wy, wz = to_world(0.0, depth * 0.32, height * 0.5)
    struct_batch.add_box(wx, wy, wz, width * 0.90, 0.18, height, yaw=yaw)

    for sx in (-width * 0.44, width * 0.44):
        px, py, pz = to_world(sx, -depth * 0.34, height * 0.5)
        struct_batch.add_box(px, py, pz, 0.16, 0.16, height, yaw=yaw)

    rx, ry, rz = to_world(0.0, -0.05, height + 0.14)
    struct_batch.add_box(rx, ry, rz, width * 1.08, depth * 1.18, 0.24, yaw=yaw)

    fx, fy, fz = to_world(0.0, -depth * 0.62, height + 0.14)
    accent_batch.add_box(fx, fy, fz, width * 1.08, 0.09, 0.18, yaw=yaw)
    tx, ty, tz = to_world(0.0, -depth * 0.35, 1.10)
    accent_batch.add_box(tx, ty, tz, width * 0.90, 0.10, 0.08, yaw=yaw)

    for offset_x in (-width * 0.26, width * 0.26):
        bx, by, bz = to_world(offset_x, -depth * 1.15, 0.36)
        frame_batch.add_box(bx, by, bz, 0.10, 0.10, 0.72, yaw=yaw)
        bx2, by2, bz2 = to_world(offset_x, -depth * 1.15, 0.75)
        frame_batch.add_box(bx2, by2, bz2, 0.68, 0.68, 0.07, yaw=yaw)
        for stool_dx in (-0.54, 0.54):
            sx_w, sy_w, sz_w = to_world(offset_x + stool_dx, -depth * 1.15, 0.24)
            frame_batch.add_box(sx_w, sy_w, sz_w, 0.26, 0.26, 0.48, yaw=yaw)

    return z0 + height + 1.35


@lru_cache(maxsize=16)
def _build_cached_figure(title, total_cap, vip_cap, vip_sold, gen_sold, height, show_restaurants=True):
    """Build and cache a lightweight Plotly Mesh3d figure keyed by immutable venue parameters."""
    import plotly.graph_objects as go

    fig = go.Figure()

    gen_cap = max(0, total_cap - vip_cap)
    vip_sold = max(0, min(vip_cap, vip_sold))
    gen_sold = max(0, min(gen_cap, gen_sold))
    vip_avail = vip_cap - vip_sold
    gen_avail = gen_cap - gen_sold

    scale = min(1.0, _MAX_VISUAL_SEATS / total_cap)
    ultra_lite = total_cap > _ULTRA_LITE_THRESHOLD

    vis_vip = max(1 if vip_cap > 0 else 0, round(vip_cap * scale))
    vis_gen = max(1 if gen_cap > 0 else 0, round(gen_cap * scale))
    vis_vip_sold = min(vis_vip, round((vip_sold / vip_cap) * vis_vip)) if vip_cap else 0
    vis_gen_sold = min(vis_gen, round((gen_sold / gen_cap) * vis_gen)) if gen_cap else 0

    deck_batch = MeshBatch("Venue Deck", "#0f1a2d", opacity=0.98, showlegend=False)
    struct_batch = MeshBatch("Stage & Kiosks", "#1b2b48", opacity=0.98, showlegend=False)
    frame_batch = MeshBatch("Frames & Tables", "#283c5c", opacity=1.0, showlegend=False)
    accent_batch = MeshBatch("Venue Accents", "#36d6c5", opacity=1.0, showlegend=False)

    vip_avail_batch = MeshBatch(
        f"VIP Chaise Avail ({vip_avail:,})", "#f59e0b", opacity=1.0, showlegend=True
    )
    vip_booked_batch = MeshBatch(
        f"VIP Chaise Booked ({vip_sold:,})", "#8b5cf6", opacity=1.0, showlegend=True
    )
    gen_avail_batch = MeshBatch(
        f"General Chair Avail ({gen_avail:,})", "#36d6c5", opacity=1.0, showlegend=True
    )
    gen_booked_batch = MeshBatch(
        f"General Chair Booked ({gen_sold:,})", "#3b82f6", opacity=1.0, showlegend=True
    )

    hit_x, hit_y, hit_z, hit_txt = [], [], [], []

    stage_center_y = -2.2
    stage_width = 16.0
    stage_depth = 4.6
    struct_batch.add_box(0.0, stage_center_y, 0.55, stage_width, stage_depth, 1.10)
    accent_batch.add_box(0.0, stage_center_y + stage_depth * 0.5 + 0.03, 1.08, stage_width, 0.14, 0.09)
    accent_batch.add_box(0.0, stage_center_y - stage_depth * 0.5 - 0.03, 1.08, stage_width, 0.10, 0.07)

    vip_per_row = max(4, min(12, int(math.sqrt(max(1, vis_vip)) * 1.45) + 2))
    gen_per_row = max(8, min(20, int(math.sqrt(max(1, vis_gen)) * 1.15) + 4))
    vip_rows = math.ceil(vis_vip / vip_per_row) if vis_vip else 0

    max_abs_x = 8.0
    max_y = 6.0
    max_z = 1.0

    vip_scale_note = f" (representing {vip_cap:,} total VIP)" if scale < 1.0 and vip_cap else ""
    for idx in range(vis_vip):
        row = idx // vip_per_row
        col = idx % vip_per_row
        rc = min(vip_per_row, vis_vip - row * vip_per_row)
        half = (rc - 1) * 0.5
        aisle = 1.15 if col >= rc * 0.5 else -1.15
        x = (col - half) * 1.55 + aisle
        y = 3.6 + row * 2.25 + 0.025 * (x * x)
        z = 0.20 + row * 0.48
        yaw = math.atan2(x, stage_center_y - y) + math.pi

        is_sold = idx < vis_vip_sold
        batch = vip_booked_batch if is_sold else vip_avail_batch
        _add_chaise_lounge(
            batch, frame_batch, x, y, z, yaw, add_side_table=(not ultra_lite and col % 2 == 0)
        )
        max_abs_x = max(max_abs_x, abs(x) + 1.2)
        max_y = max(max_y, y + 1.4)
        max_z = max(max_z, z + 0.9)

        status = "Booked" if is_sold else "Available"
        hit_x.append(round(x, 2))
        hit_y.append(round(y, 2))
        hit_z.append(round(z + 0.55, 2))
        hit_txt.append(
            f"<b>VIP Chaise Lounge</b>{vip_scale_note}<br>"
            f"Row {row + 1}, Seat {col + 1}<br>"
            f"Status: {status} ({vip_sold:,}/{vip_cap:,} booked)"
        )

    gen_start_y = (3.6 + vip_rows * 2.25 + 1.8) if vip_rows else 4.2
    gen_start_z = (0.20 + vip_rows * 0.48 + 0.35) if vip_rows else 0.25
    gen_scale_note = f" (representing {gen_cap:,} total)" if scale < 1.0 and gen_cap else ""

    for idx in range(vis_gen):
        row = idx // gen_per_row
        col = idx % gen_per_row
        rc = min(gen_per_row, vis_gen - row * gen_per_row)
        half = (rc - 1) * 0.5
        aisle = 1.15 if col >= rc * 0.5 else -1.15
        x = (col - half) * 1.18 + aisle
        y = gen_start_y + row * 1.42 + 0.028 * (x * x)
        z = gen_start_z + row * 0.46
        yaw = math.atan2(x, stage_center_y - y) + math.pi

        is_sold = idx < vis_gen_sold
        batch = gen_booked_batch if is_sold else gen_avail_batch
        _add_auditorium_chair(batch, frame_batch, x, y, z, yaw, ultra_lite=ultra_lite)
        max_abs_x = max(max_abs_x, abs(x) + 1.0)
        max_y = max(max_y, y + 1.2)
        max_z = max(max_z, z + 0.9)

        status = "Booked" if is_sold else "Available"
        hit_x.append(round(x, 2))
        hit_y.append(round(y, 2))
        hit_z.append(round(z + 0.55, 2))
        hit_txt.append(
            f"<b>General Chair</b>{gen_scale_note}<br>"
            f"Row {row + 1}, Seat {col + 1}<br>"
            f"Status: {status} ({gen_sold:,}/{gen_cap:,} booked)"
        )

    label_x = [0.0]
    label_y = [round(stage_center_y - 0.7, 2)]
    label_z = [1.55]
    label_txt = ["MAIN STAGE"]
    label_size = [14]
    label_col = ["#50e1d0"]

    if show_restaurants:
        wing_x = max_abs_x + 5.6
        wing_y = max(4.5, (3.6 + max_y) * 0.46)
        rear_y = max_y + 5.2
        rear_z = max(0.35, max_z - 0.15)

        lz_top = _add_kiosk_with_bistro(
            struct_batch, frame_batch, accent_batch,
            -wing_x, wing_y, 0.20, yaw=-math.pi * 0.5, width=5.0, depth=2.0, height=2.5,
        )
        rz_top = _add_kiosk_with_bistro(
            struct_batch, frame_batch, accent_batch,
            wing_x, wing_y, 0.20, yaw=math.pi * 0.5, width=5.0, depth=2.0, height=2.5,
        )
        cz_top = _add_kiosk_with_bistro(
            struct_batch, frame_batch, accent_batch,
            0.0, rear_y, rear_z, yaw=0.0, width=7.2, depth=2.2, height=2.7,
        )

        label_x.extend([round(-wing_x, 2), round(wing_x, 2), 0.0])
        label_y.extend([round(wing_y, 2), round(wing_y, 2), round(rear_y, 2)])
        label_z.extend([round(lz_top, 2), round(rz_top, 2), round(cz_top, 2)])
        label_txt.extend(["LOUNGE BAR", "BISTRO & CAFE", "FOOD COURT"])
        label_size.extend([12, 12, 12])
        label_col.extend(["#36d6c5", "#f59e0b", "#a78bfa"])

        deck_w = (wing_x + 4.8) * 2.0
        deck_y_max = rear_y + 4.2
    else:
        rear_y = max_y + 2.0
        rear_z = 0.0
        deck_w = (max_abs_x + 3.2) * 2.0
        deck_y_max = rear_y + 1.8

    deck_y_min = stage_center_y - 4.6
    deck_d = deck_y_max - deck_y_min
    deck_cy = (deck_y_min + deck_y_max) * 0.5
    deck_batch.add_box(0.0, deck_cy, -0.25, deck_w, deck_d, 0.50)

    if show_restaurants and rear_z > 0.25:
        deck_batch.add_box(0.0, rear_y - 0.6, rear_z * 0.5, min(deck_w * 0.55, 16.0), 7.6, rear_z)

    for batch in (
        deck_batch,
        struct_batch,
        frame_batch,
        accent_batch,
        vip_avail_batch,
        vip_booked_batch,
        gen_avail_batch,
        gen_booked_batch,
    ):
        if not batch.is_empty():
            fig.add_trace(batch.to_trace(go))

    if hit_x:
        fig.add_trace(
            go.Scatter3d(
                x=hit_x,
                y=hit_y,
                z=hit_z,
                mode="markers",
                name="Seat Tooltips",
                showlegend=False,
                text=hit_txt,
                hovertemplate="%{text}<extra></extra>",
                marker=dict(size=6, color="#ffffff", opacity=0.01),
            )
        )

    fig.add_trace(
        go.Scatter3d(
            x=label_x,
            y=label_y,
            z=label_z,
            mode="text",
            text=label_txt,
            textfont=dict(
                size=label_size,
                color=label_col,
                family="Segoe UI",
            ),
            showlegend=False,
            hoverinfo="skip",
            hovertemplate=None,
        )
    )

    subtitle_note = (
        f" (scaled preview: {vis_vip + vis_gen:,} of {total_cap:,} seats)"
        if scale < 1.0
        else ""
    )
    fig.update_layout(
        title=dict(
            text=f"3D Venue Hall — {title}{subtitle_note}",
            x=0.5,
            xanchor="center",
            y=0.96,
            yanchor="top",
            font=dict(size=16, color="#f4f7ff", family="Segoe UI"),
        ),
        paper_bgcolor="#0b1322",
        plot_bgcolor="#0b1322",
        font=dict(color="#dbeafe", family="Segoe UI"),
        uirevision="evently-3d",
        transition=dict(duration=0),
        legend=dict(
            orientation="h",
            yanchor="top",
            y=0.90,
            xanchor="center",
            x=0.5,
            bgcolor="rgba(11, 19, 34, 0.78)",
            bordercolor="rgba(54, 214, 197, 0.25)",
            borderwidth=1,
            font=dict(size=11, color="#e8eefb"),
        ),
        margin=dict(t=72, l=0, r=0, b=0),
        **({"height": height} if height else {}),
        scene=dict(
            xaxis=dict(visible=False),
            yaxis=dict(visible=False),
            zaxis=dict(visible=False),
            bgcolor="#0b1322",
            aspectmode="data",
            camera=dict(
                eye=dict(x=1.45, y=-1.65, z=1.15),
                center=dict(x=0.0, y=0.05, z=-0.05),
            ),
        ),
    )
    return fig


def build_3d_venue_figure(report, height=None, show_restaurants=True):
    """Build an ultra-lightweight, cached 3D amphitheater venue figure using Plotly Mesh3d."""
    if not report:
        import plotly.graph_objects as go

        fig = go.Figure()
        fig.update_layout(
            title=dict(
                text="Select or create an event to view the 3D Venue Hall",
                x=0.5,
                xanchor="center",
                y=0.96,
                yanchor="top",
                font=dict(size=15, color="#e8eefb"),
            ),
            paper_bgcolor="#0b1322",
            plot_bgcolor="#0b1322",
            font=dict(color="#e8eefb"),
            uirevision="evently-3d",
            transition=dict(duration=0),
            margin=dict(t=72, l=0, r=0, b=0),
            **({"height": height} if height else {}),
        )
        return fig

    total_cap = max(1, int(report.get("capacity", 1)))
    vip_cap = max(0, int(report.get("vip_capacity", 0)))
    ticket_types = report.get("ticket_types", {})
    vip_sold = int(ticket_types.get("VIP", {}).get("active_tickets", 0))
    gen_sold = int(ticket_types.get("GENERAL", {}).get("active_tickets", 0))
    title = str(report.get("title", "Event"))

    return _build_cached_figure(title, total_cap, vip_cap, vip_sold, gen_sold, height, bool(show_restaurants))


@lru_cache(maxsize=16)
def _build_cached_payload_json(title, total_cap, vip_cap, vip_sold, gen_sold, height, show_restaurants=True):
    """Return compact cached JSON string for window.updateVenueScene(payload)."""
    fig = _build_cached_figure(title, total_cap, vip_cap, vip_sold, gen_sold, height, bool(show_restaurants))
    fig_dict = fig.to_plotly_json()
    payload = {
        "data": fig_dict.get("data", []),
        "layout": fig_dict.get("layout", {}),
        "config": PLOTLY_CONFIG,
    }
    return json.dumps(payload, separators=(",", ":"))


def build_3d_venue_payload(report, height=None, show_restaurants=True):
    """Return a JSON-serializable payload dict {'data', 'layout', 'config'} for Plotly.react."""
    fig = build_3d_venue_figure(report, height=height, show_restaurants=show_restaurants)
    fig_dict = fig.to_plotly_json()
    return {
        "data": fig_dict.get("data", []),
        "layout": fig_dict.get("layout", {}),
        "config": PLOTLY_CONFIG,
    }


def build_3d_venue_payload_json(report, height=None, show_restaurants=True):
    """Return a compact JSON string payload for fast QWebEngineView.runJavaScript updates."""
    if not report:
        return json.dumps(build_3d_venue_payload(None, height=height, show_restaurants=show_restaurants), separators=(",", ":"))
    total_cap = max(1, int(report.get("capacity", 1)))
    vip_cap = max(0, int(report.get("vip_capacity", 0)))
    ticket_types = report.get("ticket_types", {})
    vip_sold = int(ticket_types.get("VIP", {}).get("active_tickets", 0))
    gen_sold = int(ticket_types.get("GENERAL", {}).get("active_tickets", 0))
    title = str(report.get("title", "Event"))
    return _build_cached_payload_json(title, total_cap, vip_cap, vip_sold, gen_sold, height, bool(show_restaurants))


def get_plotly_js_path():
    """
    Write plotly.min.js once to a writable temp cache directory and return its Path.
    Works offline both in source mode and inside PyInstaller frozen bundles.
    """
    from plotly.offline import get_plotlyjs

    cache_dir = Path(tempfile.gettempdir()) / "evently_plotly_cache"
    cache_dir.mkdir(parents=True, exist_ok=True)
    js_path = cache_dir / "plotly.min.js"
    if not js_path.exists() or js_path.stat().st_size == 0:
        js_path.write_text(get_plotlyjs(), encoding="utf-8")
    return js_path


def get_plotly_shell_html(plotly_js_uri):
    """
    Lightweight static HTML shell loaded ONCE into QWebEngineView.
    Exposes window.updateVenueScene(payload) for zero-reparse Plotly.react updates.
    """
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<style>
html, body {{
    margin: 0;
    padding: 0;
    width: 100%;
    height: 100%;
    overflow: hidden;
    background: #0b1322;
}}
#venue {{
    width: 100vw;
    height: 100vh;
}}
</style>
<script src="{plotly_js_uri}"></script>
</head>
<body>
<div id="venue"></div>
<script>
window._eventlyPendingPayload = null;
window.updateVenueScene = function(payload) {{
    if (!payload) return;
    if (typeof Plotly === "undefined") {{
        window._eventlyPendingPayload = payload;
        return;
    }}
    Plotly.react("venue", payload.data || [], payload.layout || {{}}, payload.config || {{responsive: true, displaylogo: false}});
}};
window.addEventListener("resize", function() {{
    if (typeof Plotly !== "undefined") {{
        var el = document.getElementById("venue");
        if (el && el.data) Plotly.Plots.resize(el);
    }}
}});
if (window._eventlyPendingPayload) {{
    window.updateVenueScene(window._eventlyPendingPayload);
    window._eventlyPendingPayload = null;
}}
</script>
</body>
</html>"""


def clear_venue_cache():
    """Clear the in-memory LRU caches for 3D venue figures and JSON payloads."""
    _build_cached_figure.cache_clear()
    _build_cached_payload_json.cache_clear()