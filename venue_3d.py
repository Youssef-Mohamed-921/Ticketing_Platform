import math


def build_3d_venue_figure(report, height=None):
    """Build an interactive 3D amphitheater seating hall using Plotly."""
    import plotly.graph_objects as go

    fig = go.Figure()

    if not report:
        fig.update_layout(
            title="Select or create an event to view the 3D Venue Hall",
            paper_bgcolor="#0b1120",
            font=dict(color="#e8eefb"),
            height=height or 460,
        )
        return fig

    total_cap = max(1, int(report["capacity"]))
    vip_cap = max(0, int(report["vip_capacity"]))
    gen_cap = max(0, total_cap - vip_cap)

    vip_sold = report["ticket_types"].get("VIP", {}).get("active_tickets", 0)
    gen_sold = report["ticket_types"].get("GENERAL", {}).get("active_tickets", 0)

    max_visual = 400
    scale = min(1.0, max_visual / total_cap)
    vis_vip = max(1 if vip_cap > 0 else 0, round(vip_cap * scale))
    vis_gen = max(1 if gen_cap > 0 else 0, round(gen_cap * scale))
    vis_vip_sold = round((vip_sold / vip_cap) * vis_vip) if vip_cap else 0
    vis_gen_sold = round((gen_sold / gen_cap) * vis_gen) if gen_cap else 0

    stage_x = [-8.5, 8.5, 8.5, -8.5, -8.5, 8.5, 8.5, -8.5]
    stage_y = [-4.0, -4.0, 0.2, 0.2, -4.0, -4.0, 0.2, 0.2]
    stage_z = [0.0, 0.0, 0.0, 0.0, 1.1, 1.1, 1.1, 1.1]
    fig.add_trace(
        go.Mesh3d(
            x=stage_x,
            y=stage_y,
            z=stage_z,
            i=[7, 0, 0, 0, 4, 4, 6, 6, 4, 0, 3, 2],
            j=[3, 4, 1, 2, 5, 6, 5, 2, 0, 1, 6, 3],
            k=[0, 7, 2, 3, 6, 7, 1, 1, 5, 5, 7, 6],
            color="#1b3559",
            opacity=0.92,
            name="Stage",
            hovertext="Main Stage",
            hoverinfo="text",
        )
    )
    fig.add_trace(
        go.Scatter3d(
            x=[-8.5, 8.5],
            y=[0.2, 0.2],
            z=[1.12, 1.12],
            mode="lines",
            line=dict(color="#50e1d0", width=6),
            showlegend=False,
            hoverinfo="skip",
        )
    )
    fig.add_trace(
        go.Scatter3d(
            x=[0],
            y=[-1.9],
            z=[1.45],
            mode="text",
            text=["MAIN STAGE"],
            textfont=dict(size=15, color="#50e1d0"),
            showlegend=False,
            hoverinfo="skip",
        )
    )

    def _generate_seats(count, sold_count, start_row, seats_per_row, base_z, tier_name):
        avail_x, avail_y, avail_z, avail_txt = [], [], [], []
        sold_x, sold_y, sold_z, sold_txt = [], [], [], []
        for idx in range(count):
            row = idx // seats_per_row
            col = idx % seats_per_row
            row_count = min(seats_per_row, count - row * seats_per_row)
            half = (row_count - 1) / 2.0
            aisle_gap = 0.9 if col >= row_count / 2 else -0.9
            x = (col - half) * 1.15 + aisle_gap
            y = (start_row + row) * 1.4
            z = base_z + row * 0.5
            y_curved = y + 0.035 * (x ** 2)
            is_sold = idx < sold_count
            status = "Booked" if is_sold else "Available"
            label = f"{tier_name} | Row {row + 1}, Seat {col + 1}<br>Status: {status}"
            if is_sold:
                sold_x.append(x)
                sold_y.append(y_curved)
                sold_z.append(z)
                sold_txt.append(label)
            else:
                avail_x.append(x)
                avail_y.append(y_curved)
                avail_z.append(z)
                avail_txt.append(label)
        return (avail_x, avail_y, avail_z, avail_txt), (sold_x, sold_y, sold_z, sold_txt)

    seats_per_row = max(10, min(22, int(math.sqrt(vis_vip + vis_gen)) + 2))
    vip_avail, vip_sold_pts = _generate_seats(vis_vip, vis_vip_sold, 2, seats_per_row, 0.6, "VIP")
    vip_rows = math.ceil(vis_vip / seats_per_row) if vis_vip else 0
    gen_avail, gen_sold_pts = _generate_seats(
        vis_gen, vis_gen_sold, 2 + vip_rows + 1, seats_per_row, 0.6 + vip_rows * 0.5, "GENERAL"
    )

    traces = [
        ("VIP Available", vip_avail, "#f59e0b", "diamond", 7.5),
        ("VIP Booked", vip_sold_pts, "#a78bfa", "diamond", 7.5),
        ("General Available", gen_avail, "#36d6c5", "circle", 5.5),
        ("General Booked", gen_sold_pts, "#3b82f6", "circle", 5.5),
    ]
    for name, pts, color, symbol, size in traces:
        if pts[0]:
            fig.add_trace(
                go.Scatter3d(
                    x=pts[0],
                    y=pts[1],
                    z=pts[2],
                    mode="markers",
                    name=name,
                    text=pts[3],
                    hoverinfo="text",
                    marker=dict(size=size, color=color, symbol=symbol, opacity=0.95),
                )
            )

    subtitle_note = " (scaled preview)" if scale < 1.0 else ""
    fig.update_layout(
        title=dict(
            text=f"3D Venue Hall — {report['title']}{subtitle_note}",
            font=dict(size=16, color="#f4f7ff"),
        ),
        paper_bgcolor="#0f1a2d",
        plot_bgcolor="#0f1a2d",
        font=dict(color="#dbeafe"),
        legend=dict(
            orientation="h",
            yanchor="bottom",
            y=1.01,
            xanchor="right",
            x=1,
            bgcolor="rgba(16, 26, 45, 0.75)",
        ),
        margin=dict(l=0, r=0, t=50, b=10),
        **({'height': height} if height else {}),
        scene=dict(
            xaxis=dict(visible=False),
            yaxis=dict(visible=False),
            zaxis=dict(visible=False),
            bgcolor="#0f1a2d",
            aspectmode="data",
            camera=dict(
                eye=dict(x=1.45, y=-1.65, z=1.05),
                center=dict(x=0.0, y=0.05, z=-0.05),
            ),
        ),
    )
    return fig
