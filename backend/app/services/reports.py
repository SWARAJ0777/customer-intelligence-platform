"""Professional report generation in CSV, Excel and PDF formats."""

from __future__ import annotations

import io
import json
from datetime import datetime
from typing import Any

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd
from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import Image, PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from sqlalchemy.orm import Session

from ..config import settings
from . import analytics, datasets, insights, ml
from .system import get_setting
from .utils import jsonable, pseudonymise_frame

LIMITATIONS = [
    "Clustering is unsupervised: segments describe similarity in the selected feature space, not causal groups.",
    "Assignment distances are not calibrated probabilities and should not be read as likelihoods.",
    "Results reflect the active dataset, reference date and filters recorded in this report.",
    "Profit metrics appear only when genuine profit data was supplied and sufficiently complete.",
]


def _frame(rows: list[dict[str, Any]] | pd.DataFrame | None, columns: list[str] | None = None) -> pd.DataFrame:
    # A DataFrame is falsy-checked ambiguously in recent pandas, so accept both
    # pre-built frames and record lists explicitly.
    frame = rows.copy() if isinstance(rows, pd.DataFrame) else pd.DataFrame(rows or [])
    if columns and not frame.empty:
        frame = frame.reindex(columns=[column for column in columns if column in frame.columns])
    return frame.head(50_000)


def collect(db: Session, kind: str, filters: dict[str, Any], options: dict[str, Any]) -> dict[str, Any]:
    """Assemble report content from live analysis results."""
    dataset = datasets.require_active_dataset(db)
    profile = json.loads(dataset.profile_json)
    quality = json.loads(dataset.quality_json)
    currency = str(get_setting(db, "currency_symbol", "$") or "$")
    dashboard = analytics.dashboard(db, filters)
    context = {
        "title": {
            "segmentation": "Customer Segmentation Report",
            "segment_profile": "Segment Profile Report",
            "customers": "Customer-Level Classification Report",
            "rfm": "RFM & Customer Feature Report",
            "insights": "Business Insights Report",
            "model_evaluation": "Model Evaluation Report",
            "data_quality": "Data Quality Report",
        }.get(kind, "Analytics Report"),
        "generated_at": datetime.now().strftime("%d %b %Y, %H:%M"),
        "dataset": dataset.name,
        "dataset_rows": dataset.row_count,
        "period": dashboard.get("analysis_period", {}),
        "currency": currency,
        "filters": filters,
        "methodology": (
            "Transactions were validated and aggregated to one row per customer. RFM and behavioural "
            "features were log-transformed where skewed and standardised, then clustered with the "
            "saved model. Segment names come from transparent percentile rules, not from a classifier."
        ),
    }
    sections: list[tuple[str, pd.DataFrame]] = []
    notes: list[str] = []

    if kind == "data_quality":
        sections.append(("Validation Summary", pd.DataFrame(
            [{"metric": key, "value": value} for key, value in quality.items() if not isinstance(value, (list, dict))]
        )))
        if quality.get("notes"):
            notes.append("Cleaning notes:")
            notes.extend(str(note) for note in quality["notes"])
    elif kind == "model_evaluation":
        model = ml.get_model(db, options.get("model_id"))
        model_data = ml.model_dict(model)
        metrics = dict(model_data.get("metrics", {}))
        candidates = metrics.pop("selection_candidates", [])
        sections.append(("Model", pd.DataFrame([{
            "version": model_data["version"], "algorithm": model_data["algorithm"],
            "status": model_data["status"], "cluster_count": model_data["cluster_count"],
            "customers": model_data["customer_count"], "training_seconds": model_data["training_seconds"],
            "features": ", ".join(model_data["features"]),
        }])))
        sections.append(("Metrics", pd.DataFrame(
            [{"metric": key, "value": value} for key, value in metrics.items()
             if not isinstance(value, (list, dict))]
        )))
        sections.append(("Candidate Models", _frame(candidates)))
        notes.append("Selection score = 0.40 normalised silhouette + 0.20 inverse Davies-Bouldin + 0.20 normalised Calinski-Harabasz + 0.20 stability, with a small penalty for tiny clusters.")
    elif kind == "insights":
        result = insights.generate_insights(db, filters)
        sections.append(("Insights", _frame(result.get("insights", []), ["title", "evidence", "recommendation", "severity"])))
    else:
        if not dashboard.get("empty"):
            kpis = dashboard["kpis"]
            sections.append(("Key Metrics", pd.DataFrame(
                [{"metric": key, "value": value} for key, value in kpis.items() if not isinstance(value, (dict, list))]
            )))
            sections.append(("Segments", _frame(dashboard["charts"].get("segment_distribution", []),
                                                ["segment", "customers", "revenue", "revenue_share", "avg_frequency", "avg_recency", "avg_aov"])))
            model_profiles = None
            try:
                model_profiles = ml.model_profiles(db, options.get("model_id"))
            except Exception:
                pass
            if kind == "segmentation" and model_profiles:
                sections.append(("Segment Profiles", _frame(
                    [{key: profile.get(key) for key in ("label", "auto_label", "size", "share", "revenue",
                                                       "revenue_share", "avg_frequency", "avg_monetary", "avg_recency",
                                                       "avg_aov", "naming_rule")}
                     for profile in model_profiles["profiles"]]
                )))
            if kind == "segment_profile" and model_profiles:
                wanted = options.get("cluster_id")
                chosen = [p for p in model_profiles["profiles"] if str(p["cluster_id"]) == str(wanted)]
                if chosen:
                    profile = chosen[0]
                    sections.append(("Selected Segment", pd.DataFrame(
                        [{"field": key, "value": value} for key, value in profile.items()
                         if not isinstance(value, (dict, list))]
                    )))
                    sections.append(("Feature Medians", pd.DataFrame(
                        [{"feature": key, "median": value} for key, value in profile["medians"].items()]
                    )))
            if kind in {"rfm", "customers"}:
                _, customers, _, _ = analytics.apply_filters(db, filters)
                if not customers.empty:
                    table = customers.copy()
                    table.insert(0, "customer", table.index.astype(str))
                    table = table.reset_index(drop=True)
                    if bool(get_setting(db, "pseudonymise_customers", False)):
                        table = pseudonymise_frame(table, settings.token_secret)
                    sections.append(("Customers", _frame(table)))
            if kind == "segmentation" and not dashboard.get("empty"):
                sections.append(("Business Recommendations", _frame(
                    insights.generate_insights(db, filters).get("insights", []),
                    ["title", "evidence", "recommendation"]
                )))
    notes.extend(LIMITATIONS)
    notes.append(f"Source: {profile.get('source', 'uploaded dataset')}. Revenue basis: {profile.get('revenue_basis', 'mapped Sales column')}.")
    return {"context": context, "sections": sections, "notes": notes, "dashboard": dashboard}


def _write_csv(report: dict[str, Any]) -> bytes:
    output = io.StringIO()
    context = report["context"]
    output.write(f"# {context['title']}\n# Generated: {context['generated_at']}\n# Dataset: {context['dataset']}\n")
    for line in report["notes"]:
        output.write(f"# Note: {line}\n")
    for name, frame in report["sections"]:
        output.write(f"\n## {name}\n")
        frame.to_csv(output, index=False)
    return output.getvalue().encode("utf-8-sig")


def _write_excel(report: dict[str, Any]) -> bytes:
    output = io.BytesIO()
    with pd.ExcelWriter(output, engine="xlsxwriter") as writer:
        book = writer.book
        header = book.add_format({"bold": True, "bg_color": "#1E3A5F", "font_color": "white", "border": 1})
        context = report["context"]
        meta = pd.DataFrame(
            [{"field": "Report", "value": context["title"]},
             {"field": "Generated", "value": context["generated_at"]},
             {"field": "Dataset", "value": context["dataset"]},
             {"field": "Rows", "value": context["dataset_rows"]},
             {"field": "Methodology", "value": context["methodology"]}]
            + [{"field": "Limitation", "value": note} for note in report["notes"]]
        )
        meta.to_excel(writer, sheet_name="Report Info", index=False)
        for name, frame in report["sections"]:
            sheet = name[:31]
            frame.to_excel(writer, sheet_name=sheet, index=False)
            worksheet = writer.sheets[sheet]
            for column, value in enumerate(frame.columns):
                worksheet.write(0, column, str(value), header)
                width = min(46, max(12, int(frame[str(value)].astype(str).str.len().max() if len(frame) else 12) + 2))
                worksheet.set_column(column, column, width)
    return output.getvalue()


def _write_pdf(report: dict[str, Any]) -> bytes:
    output = io.BytesIO()
    doc = SimpleDocTemplate(output, pagesize=A4, leftMargin=1.7 * cm, rightMargin=1.7 * cm,
                            topMargin=1.5 * cm, bottomMargin=1.5 * cm)
    styles = getSampleStyleSheet()
    body = ParagraphStyle("body", parent=styles["BodyText"], fontSize=8, leading=11, alignment=TA_LEFT)
    elements = [Paragraph(report["context"]["title"], styles["Title"]),
                Paragraph(f"Generated {report['context']['generated_at']} · Dataset: {report['context']['dataset']}", body),
                Spacer(1, 10)]

    segments = next((frame for name, frame in report["sections"] if name == "Segments"), None)
    if segments is not None and not segments.empty and "revenue" in segments.columns:
        fig, ax = plt.subplots(figsize=(7, 2.8))
        ax.barh(segments["segment"].astype(str).head(10)[::-1], segments["revenue"].head(10)[::-1], color="#2563EB")
        ax.set_xlabel("Revenue")
        ax.set_title("Revenue by segment")
        fig.tight_layout()
        image = io.BytesIO()
        fig.savefig(image, format="png", dpi=130)
        plt.close(fig)
        image.seek(0)
        elements.append(Image(image, width=15 * cm, height=6 * cm))
        elements.append(Spacer(1, 8))

    trend = (report.get("dashboard") or {}).get("charts", {}).get("revenue_trend", [])
    if len(trend) >= 2:
        periods = [str(row.get("Period Label", "")) for row in trend]
        revenues = [float(row.get("Revenue") or 0.0) for row in trend]
        fig, ax = plt.subplots(figsize=(7, 2.8))
        ax.plot(range(len(periods)), revenues, color="#0EA5E9", marker="o", linewidth=1.4)
        ax.set_xticks(range(len(periods)))
        ax.set_xticklabels(periods, rotation=45, ha="right", fontsize=7)
        ax.set_ylabel("Revenue")
        ax.set_title("Monthly revenue trend")
        fig.tight_layout()
        image = io.BytesIO()
        fig.savefig(image, format="png", dpi=130)
        plt.close(fig)
        image.seek(0)
        elements.append(Image(image, width=15 * cm, height=6 * cm))
        elements.append(Spacer(1, 8))

    table_style = TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1E3A5F")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTSIZE", (0, 0), (-1, -1), 7),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#CBD5E1")),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F1F5F9")]),
    ])
    for name, frame in report["sections"]:
        elements.append(Paragraph(name, styles["Heading2"]))
        display = frame.head(40).fillna("")
        data = [[str(column) for column in display.columns]] + [
            [str(value)[:90] for value in row] for row in display.itertuples(index=False, name=None)
        ]
        if not data or len(data[0]) == 0:
            continue
        table = Table(data, repeatRows=1, hAlign="LEFT")
        table.setStyle(table_style)
        elements.append(table)
        elements.append(Spacer(1, 12))
    elements.append(PageBreak())
    elements.append(Paragraph("Methodology", styles["Heading2"]))
    elements.append(Paragraph(report["context"]["methodology"], body))
    elements.append(Paragraph("Limitations", styles["Heading2"]))
    for note in report["notes"]:
        elements.append(Paragraph(f"• {note}", body))
    doc.build(elements)
    return output.getvalue()


def generate(db: Session, kind: str, fmt: str, filters: dict[str, Any], options: dict[str, Any] | None = None) -> dict[str, Any]:
    if kind not in {"segmentation", "segment_profile", "customers", "rfm", "insights", "model_evaluation", "data_quality"}:
        raise ValueError("Unsupported report type.")
    fmt = fmt.lower()
    report = collect(db, kind, filters, options or {})
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    filename = f"{kind}_{stamp}"
    if fmt == "csv":
        payload, mime = _write_csv(report), "text/csv; charset=utf-8"
        filename += ".csv"
    elif fmt == "xlsx":
        payload, mime = _write_excel(report), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        filename += ".xlsx"
    elif fmt == "pdf":
        payload, mime = _write_pdf(report), "application/pdf"
        filename += ".pdf"
    else:
        raise ValueError("Format must be csv, xlsx or pdf.")
    path = settings.report_dir / filename
    path.write_bytes(payload)
    return {"filename": filename, "mime": mime, "bytes": len(payload), "path": str(path)}
