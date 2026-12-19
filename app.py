from venue_3d import build_3d_venue_figure

import csv
import math
import tempfile
from datetime import datetime, timedelta
from pathlib import Path

import gradio as gr
import pandas as pd
import plotly.graph_objects as go

from database.database_manager import (
    add_attendee,
    add_event,
    add_ticket,
    cancel_ticket,
    check_in_ticket,
    delete_event,
    get_event_report,
    get_events,
    get_ticket_by_code,
    get_ticket_details,
    get_tickets,
    update_event,
)


def _event_choices():
    events = get_events()
    choices = [(f"#{e['event_id']} — {e['title']} ({e['venue']})", e["event_id"]) for e in events]
    default_id = choices[0][1] if choices else None
    return choices, default_id


def build_analytics_chart(report):
    fig = go.Figure()
    if not report:
        fig.update_layout(paper_bgcolor="#0b1120", plot_bgcolor="#0b1120", height=320)
        return fig

    gen = report["ticket_types"].get("GENERAL", {})
    vip = report["ticket_types"].get("VIP", {})
    categories = ["Valid", "Checked In (Used)", "Cancelled", "Remaining"]
    gen_vals = [
        gen.get("valid_tickets", 0),
        gen.get("used_tickets", 0),
        gen.get("cancelled_tickets", 0),
        report["ticket_types"]["GENERAL_REMAINING"],
    ]
    vip_vals = [
        vip.get("valid_tickets", 0),
        vip.get("used_tickets", 0),
        vip.get("cancelled_tickets", 0),
        report["ticket_types"]["VIP_REMAINING"],
    ]
    fig.add_trace(go.Bar(name="GENERAL", x=categories, y=gen_vals, marker_color="#36d6c5"))
    fig.add_trace(go.Bar(name="VIP", x=categories, y=vip_vals, marker_color="#a78bfa"))
    fig.update_layout(
        barmode="group",
        title="Ticket Distribution by Tier",
        paper_bgcolor="#0b1120",
        plot_bgcolor="#101a2d",
        font=dict(color="#e8eefb"),
        height=340,
        margin=dict(l=20, r=20, t=45, b=20),
    )
    return fig


def load_dashboard(event_id):
    choices, default_id = _event_choices()
    target_id = event_id if any(c[1] == event_id for c in choices) else default_id

    if target_id is None:
        empty_md = "### No events found\nCreate an event in the **Events Management** tab to get started."
        return gr.update(choices=choices, value=None), empty_md, build_3d_venue_figure(None, height=560)

    report = get_event_report(target_id)
    active = report["active_tickets"]
    occ = round((active / report["capacity"]) * 100) if report["capacity"] else 0
    gen_rem = report["ticket_types"]["GENERAL_REMAINING"]
    vip_rem = report["ticket_types"]["VIP_REMAINING"]

    summary_md = f"""
### {report['title']}  —  `{report['venue']}`
**Starts:** `{report['start_at']}` &nbsp;|&nbsp; **Capacity:** `{report['capacity']:,}` (`{occ}%` occupied)

| Active Tickets | Total Revenue | Checked In | Remaining | General Left | VIP Left |
| :---: | :---: | :---: | :---: | :---: | :---: |
| **{active:,}** | **${report['revenue_usd']:,.2f}** | **{report['used_tickets']:,}** | **{report['remaining_tickets']:,}** | **{gen_rem:,}** | **{vip_rem:,}** |
"""
    return gr.update(choices=choices, value=target_id), summary_md, build_3d_venue_figure(report, height=560)


def get_events_dataframe():
    events = get_events()
    if not events:
        return pd.DataFrame(columns=["ID", "Title", "Venue", "Start At", "Capacity", "VIP Cap", "General ($)", "VIP ($)"])
    rows = [
        {
            "ID": e["event_id"],
            "Title": e["title"],
            "Venue": e["venue"],
            "Start At": e["start_at"],
            "Capacity": e["capacity"],
            "VIP Cap": e["vip_capacity"],
            "General ($)": round(e["general_price_cents"] / 100, 2),
            "VIP ($)": round(e["vip_price_cents"] / 100, 2),
        }
        for e in events
    ]
    return pd.DataFrame(rows)


def _sync_dropdowns(preferred_id=None):
    choices, default_id = _event_choices()
    val = preferred_id if any(c[1] == preferred_id for c in choices) else default_id
    upd = gr.update(choices=choices, value=val)
    return upd, upd, upd, upd


def create_event_action(title, venue, start_at, capacity, vip_capacity, gen_price, vip_price):
    if None in (capacity, vip_capacity, gen_price, vip_price):
        return (
            "Error: Please fill in all numeric capacity and price fields.",
            get_events_dataframe(),
            *_sync_dropdowns(),
        )
    try:
        new_id = add_event(
            title,
            venue,
            start_at,
            int(capacity),
            int(vip_capacity),
            round(float(gen_price) * 100),
            round(float(vip_price) * 100),
        )
        return (
            f"Event #{new_id} created successfully.",
            get_events_dataframe(),
            *_sync_dropdowns(new_id),
        )
    except Exception as exc:
        return f"Error: {exc}", get_events_dataframe(), *_sync_dropdowns()


def update_event_action(event_id, title, venue, start_at, capacity, vip_capacity, gen_price, vip_price):
    if event_id is None:
        return "Select an event ID to update.", get_events_dataframe(), *_sync_dropdowns()
    if None in (capacity, vip_capacity, gen_price, vip_price):
        return (
            "Error: Please fill in all numeric capacity and price fields.",
            get_events_dataframe(),
            *_sync_dropdowns(int(event_id)),
        )
    try:
        update_event(
            int(event_id),
            title,
            venue,
            start_at,
            int(capacity),
            int(vip_capacity),
            round(float(gen_price) * 100),
            round(float(vip_price) * 100),
        )
        return (
            f"Event #{event_id} updated successfully.",
            get_events_dataframe(),
            *_sync_dropdowns(int(event_id)),
        )
    except Exception as exc:
        return f"Error: {exc}", get_events_dataframe(), *_sync_dropdowns(int(event_id))


def delete_event_action(event_id):
    if event_id is None:
        return "Select an event ID to delete.", get_events_dataframe(), *_sync_dropdowns()
    try:
        delete_event(int(event_id))
        return (
            f"Event #{event_id} and its linked tickets deleted.",
            get_events_dataframe(),
            *_sync_dropdowns(),
        )
    except Exception as exc:
        return f"Error: {exc}", get_events_dataframe(), *_sync_dropdowns()


def load_event_into_form(event_id):
    if event_id is None:
        return "", "", (datetime.now() + timedelta(days=7)).strftime("%Y-%m-%d %H:%M:%S"), 100, 10, 25.0, 60.0
    ev = next((e for e in get_events() if e["event_id"] == int(event_id)), None)
    if not ev:
        return "", "", "", 100, 10, 25.0, 60.0
    return (
        ev["title"],
        ev["venue"],
        ev["start_at"],
        ev["capacity"],
        ev["vip_capacity"],
        round(ev["general_price_cents"] / 100, 2),
        round(ev["vip_price_cents"] / 100, 2),
    )


def get_tickets_dataframe(event_id, status_filter="ALL", search_query=""):
    cols = ["ID", "Code", "Attendee", "Email", "Type", "Status", "Discount (%)", "Final ($)", "Purchased At"]
    if event_id is None:
        return pd.DataFrame(columns=cols)
    tickets = get_tickets(int(event_id))
    q = (search_query or "").strip().casefold()
    rows = []
    for t in tickets:
        if status_filter != "ALL" and t["status"] != status_filter:
            continue
        haystack = f"{t['ticket_code']} {t.get('full_name', '')} {t.get('email', '')} {t['attendee_id']}".casefold()
        if q and q not in haystack:
            continue
        rows.append(
            {
                "ID": t["ticket_id"],
                "Code": t["ticket_code"],
                "Attendee": t.get("full_name", ""),
                "Email": t.get("email", ""),
                "Type": t["ticket_type"],
                "Status": t["status"],
                "Discount (%)": t["discount_percent"],
                "Final ($)": round(t["final_price_cents"] / 100, 2),
                "Purchased At": t["purchased_at"],
            }
        )
    return pd.DataFrame(rows, columns=cols)


def issue_ticket_action(event_id, full_name, email, ticket_type, status_filter, search_query):
    if event_id is None:
        return "Select an event first.", get_tickets_dataframe(None)
    try:
        attendee_id = add_attendee(full_name, email)
        ticket_id = add_ticket(int(event_id), attendee_id, ticket_type)
        details = get_ticket_details(ticket_id)
        msg = (
            f"Ticket issued! Code: `{details['ticket_code']}` | "
            f"Final Price: `${details['final_price_cents'] / 100:.2f}` "
            f"({'Early Bird 20% Off' if details['is_early_bird'] else 'Standard'})"
        )
        return msg, get_tickets_dataframe(event_id, status_filter, search_query)
    except Exception as exc:
        return f"Error: {exc}", get_tickets_dataframe(event_id, status_filter, search_query)


def cancel_ticket_action(event_id, ticket_id, status_filter, search_query):
    if not ticket_id:
        return "Enter a Ticket ID to cancel.", get_tickets_dataframe(event_id, status_filter, search_query)
    try:
        cancel_ticket(int(ticket_id))
        return f"Ticket #{int(ticket_id)} cancelled.", get_tickets_dataframe(event_id, status_filter, search_query)
    except Exception as exc:
        return f"Error: {exc}", get_tickets_dataframe(event_id, status_filter, search_query)


def lookup_checkin_action(ticket_code):
    try:
        t = get_ticket_by_code(ticket_code)
        return (
            f"**Attendee:** {t['full_name']} (`{t['email']}`)  \n"
            f"**Event:** {t['event_title']} — {t['venue']} (`{t['start_at']}`)  \n"
            f"**Type:** `{t['ticket_type']}` | **Status:** `{t['status']}` | "
            f"**Paid:** `${t['final_price_cents'] / 100:.2f}`"
        )
    except Exception as exc:
        return f"Error: {exc}"


def perform_checkin_action(ticket_code):
    try:
        check_in_ticket(ticket_code)
        t = get_ticket_by_code(ticket_code)
        return f"Checked in **{t['full_name']}** (`{t['ticket_code']}` — `{t['ticket_type']}`)."
    except Exception as exc:
        return f"Check-in failed: {exc}"


def load_reports_tab(event_id):
    if event_id is None:
        return "Select an event to view analytics.", build_analytics_chart(None)
    report = get_event_report(int(event_id))
    active = report["active_tickets"]
    att_rate = round((report["used_tickets"] / active) * 100) if active else 0
    md = (
        f"### {report['title']} — Analytics\n"
        f"- **Total Issued:** {report['total_issued']:,} | **Active:** {active:,} | "
        f"**Checked In:** {report['used_tickets']:,} (**{att_rate}%** attendance)\n"
        f"- **Cancelled:** {report['cancelled_tickets']:,} | "
        f"**Early Bird Active:** {report.get('early_bird_tickets', 0):,} | "
        f"**Total Revenue:** **${report['revenue_usd']:,.2f}**"
    )
    return md, build_analytics_chart(report)


def export_report_csv_action(event_id):
    if event_id is None:
        return None
    report = get_event_report(int(event_id))
    tickets = get_tickets(int(event_id))
    tmp_dir = Path(tempfile.gettempdir())
    safe_title = "".join(c if c.isalnum() or c in ("-", "_") else "_" for c in report["title"])
    out_path = tmp_dir / f"{safe_title}_report.csv"
    with open(out_path, "w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(["Event", report["title"]])
        writer.writerow(["Venue", report["venue"]])
        writer.writerow(["Start At", report["start_at"]])
        writer.writerow(["Total Revenue (USD)", f"{report['revenue_usd']:.2f}"])
        writer.writerow([])
        writer.writerow(["Ticket ID", "Code", "Attendee", "Email", "Type", "Status", "Final ($)", "Purchased At"])
        for t in tickets:
            writer.writerow([
                t["ticket_id"], t["ticket_code"], t.get("full_name", ""), t.get("email", ""),
                t["ticket_type"], t["status"], f"{t['final_price_cents']/100:.2f}", t["purchased_at"],
            ])
    return str(out_path)



def export_3d_hall_html(event_id):
    if event_id is None:
        return None
    report = get_event_report(int(event_id))
    fig = build_3d_venue_figure(report)
    tmp_dir = Path(tempfile.gettempdir())
    safe_title = "".join(c if c.isalnum() or c in ("-", "_") else "_" for c in report["title"])
    out_path = tmp_dir / f"{safe_title}_3D_Hall.html"
    fig.write_html(str(out_path), include_plotlyjs="cdn")
    return str(out_path)


def build_app():
    choices, default_id = _event_choices()
    default_start = (datetime.now() + timedelta(days=7)).strftime("%Y-%m-%d %H:%M:%S")

    with gr.Blocks(title="Evently | 3D Event Ticketing System") as demo:
        gr.Markdown("# EVENTLY — 3D Event Ticketing & Operations Platform")

        with gr.Tabs():
            # 1. Dashboard & 3D Venue Map
            with gr.Tab("Dashboard & 3D Venue"):
                with gr.Row():
                    dash_event_dd = gr.Dropdown(
                        choices=choices,
                        value=default_id,
                        label="Select Event",
                        scale=3,
                    )
                    dash_refresh_btn = gr.Button("Refresh Dashboard", variant="secondary", scale=1)
                    dash_export_3d_btn = gr.Button("Export 3D Hall (.html)", variant="primary", scale=1)
                dash_summary = gr.Markdown()
                dash_3d_plot = gr.Plot(label="Interactive 3D Venue Seating Map")
                dash_3d_file = gr.File(label="Download Standalone 3D Hall")

                dash_event_dd.change(
                    load_dashboard, inputs=[dash_event_dd], outputs=[dash_event_dd, dash_summary, dash_3d_plot]
                )
                dash_refresh_btn.click(
                    load_dashboard, inputs=[dash_event_dd], outputs=[dash_event_dd, dash_summary, dash_3d_plot]
                )
                dash_export_3d_btn.click(
                    export_3d_hall_html, inputs=[dash_event_dd], outputs=[dash_3d_file]
                )

            # 2. Events Management
            with gr.Tab("Events Management"):
                ev_table = gr.Dataframe(value=get_events_dataframe(), label="All Events", interactive=False)
                with gr.Row():
                    ev_select_dd = gr.Dropdown(choices=choices, value=default_id, label="Select Event to Edit / Delete")
                    ev_load_btn = gr.Button("Load Selected into Form")
                with gr.Row():
                    ev_title = gr.Textbox(label="Event Title")
                    ev_venue = gr.Textbox(label="Venue")
                    ev_start = gr.Textbox(label="Start At (YYYY-MM-DD HH:MM:SS)", value=default_start)
                with gr.Row():
                    ev_cap = gr.Number(label="Total Capacity", value=100, precision=0)
                    ev_vip_cap = gr.Number(label="VIP Capacity (max 10%)", value=10, precision=0)
                    ev_gen_price = gr.Number(label="General Price ($)", value=25.0)
                    ev_vip_price = gr.Number(label="VIP Price ($)", value=60.0)
                with gr.Row():
                    ev_create_btn = gr.Button("Create New Event", variant="primary")
                    ev_update_btn = gr.Button("Update Selected Event", variant="secondary")
                    ev_delete_btn = gr.Button("Delete Selected Event", variant="stop")
                ev_status = gr.Markdown()

                ev_load_btn.click(
                    load_event_into_form,
                    inputs=[ev_select_dd],
                    outputs=[ev_title, ev_venue, ev_start, ev_cap, ev_vip_cap, ev_gen_price, ev_vip_price],
                )
                ev_create_btn.click(
                    create_event_action,
                    inputs=[ev_title, ev_venue, ev_start, ev_cap, ev_vip_cap, ev_gen_price, ev_vip_price],
                    outputs=[ev_status, ev_table, ev_select_dd, dash_event_dd, tk_event_dd, rp_event_dd],
                )
                ev_update_btn.click(
                    update_event_action,
                    inputs=[ev_select_dd, ev_title, ev_venue, ev_start, ev_cap, ev_vip_cap, ev_gen_price, ev_vip_price],
                    outputs=[ev_status, ev_table, ev_select_dd, dash_event_dd, tk_event_dd, rp_event_dd],
                )
                ev_delete_btn.click(
                    delete_event_action,
                    inputs=[ev_select_dd],
                    outputs=[ev_status, ev_table, ev_select_dd, dash_event_dd, tk_event_dd, rp_event_dd],
                )

            # 3. Tickets Management
            with gr.Tab("Tickets Management"):
                with gr.Row():
                    tk_event_dd = gr.Dropdown(choices=choices, value=default_id, label="Event", scale=2)
                    tk_status_dd = gr.Dropdown(
                        choices=["ALL", "VALID", "USED", "CANCELLED"], value="ALL", label="Status Filter", scale=1
                    )
                    tk_search = gr.Textbox(label="Search (Code / Name / Email)", scale=2)
                    tk_refresh_btn = gr.Button("Refresh", scale=1)
                tk_table = gr.Dataframe(
                    value=get_tickets_dataframe(default_id), label="Ticket Register", interactive=False
                )
                with gr.Row():
                    with gr.Column():
                        gr.Markdown("### Issue New Ticket")
                        tk_name = gr.Textbox(label="Attendee Full Name")
                        tk_email = gr.Textbox(label="Email Address")
                        tk_type = gr.Radio(choices=["GENERAL", "VIP"], value="GENERAL", label="Ticket Type")
                        tk_issue_btn = gr.Button("Issue Ticket", variant="primary")
                    with gr.Column():
                        gr.Markdown("### Cancel Ticket (24h before event)")
                        tk_cancel_id = gr.Number(label="Ticket ID to Cancel", precision=0)
                        tk_cancel_btn = gr.Button("Cancel Ticket", variant="stop")
                tk_msg = gr.Markdown()

                for trigger in (tk_event_dd.change, tk_status_dd.change, tk_search.change, tk_refresh_btn.click):
                    trigger(
                        get_tickets_dataframe,
                        inputs=[tk_event_dd, tk_status_dd, tk_search],
                        outputs=[tk_table],
                    )
                tk_issue_btn.click(
                    issue_ticket_action,
                    inputs=[tk_event_dd, tk_name, tk_email, tk_type, tk_status_dd, tk_search],
                    outputs=[tk_msg, tk_table],
                )
                tk_cancel_btn.click(
                    cancel_ticket_action,
                    inputs=[tk_event_dd, tk_cancel_id, tk_status_dd, tk_search],
                    outputs=[tk_msg, tk_table],
                )

            # 4. Check-in Gate
            with gr.Tab("Check-in Gate"):
                gr.Markdown("Verify a 12-character Ticket Code and admit attendees (opens 2 hours before event start).")
                with gr.Row():
                    ci_code = gr.Textbox(label="Ticket Code", placeholder="e.g. BA8F30FC9FDD", scale=3)
                    ci_lookup_btn = gr.Button("Verify Code", variant="secondary", scale=1)
                    ci_admit_btn = gr.Button("Check In Now", variant="primary", scale=1)
                ci_preview = gr.Markdown()
                ci_lookup_btn.click(lookup_checkin_action, inputs=[ci_code], outputs=[ci_preview])
                ci_admit_btn.click(perform_checkin_action, inputs=[ci_code], outputs=[ci_preview])

            # 5. Reports & CSV Export
            with gr.Tab("Reports & Export"):
                with gr.Row():
                    rp_event_dd = gr.Dropdown(choices=choices, value=default_id, label="Select Event", scale=3)
                    rp_refresh_btn = gr.Button("Load Report", variant="secondary", scale=1)
                    rp_export_btn = gr.Button("Export CSV", variant="primary", scale=1)
                rp_md = gr.Markdown()
                rp_plot = gr.Plot(label="Ticket Distribution")
                rp_file = gr.File(label="Download CSV Report")

                rp_event_dd.change(load_reports_tab, inputs=[rp_event_dd], outputs=[rp_md, rp_plot])
                rp_refresh_btn.click(load_reports_tab, inputs=[rp_event_dd], outputs=[rp_md, rp_plot])
                rp_export_btn.click(export_report_csv_action, inputs=[rp_event_dd], outputs=[rp_file])

        demo.load(load_dashboard, inputs=[dash_event_dd], outputs=[dash_event_dd, dash_summary, dash_3d_plot])

    return demo


if __name__ == "__main__":
    app = build_app()
    app.launch()
