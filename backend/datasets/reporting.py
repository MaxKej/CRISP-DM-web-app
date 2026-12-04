from datetime import datetime
from io import BytesIO
from pathlib import Path
from xml.sax.saxutils import escape

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import cm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (
    SimpleDocTemplate,
    Paragraph,
    Spacer,
    Table,
    TableStyle,
    Image,
)

from .profiling import load_prepared_dataset
from .pipeline import get_pipeline_history


# ============================================================
# CZCIONKI
# ============================================================

def register_report_fonts():
    """Rejestruje czcionki obsługujące polskie znaki."""

    font_directory = Path(
        "/usr/share/fonts/truetype/dejavu"
    )

    regular_font = font_directory / "DejaVuSans.ttf"
    bold_font = font_directory / "DejaVuSans-Bold.ttf"

    if not regular_font.exists() or not bold_font.exists():
        raise FileNotFoundError(
            "Nie znaleziono czcionek DejaVuSans w kontenerze."
        )

    registered_fonts = pdfmetrics.getRegisteredFontNames()

    if "ReportFont" not in registered_fonts:
        pdfmetrics.registerFont(
            TTFont("ReportFont", str(regular_font))
        )

    if "ReportFont-Bold" not in registered_fonts:
        pdfmetrics.registerFont(
            TTFont("ReportFont-Bold", str(bold_font))
        )

    pdfmetrics.registerFontFamily(
        "ReportFont",
        normal="ReportFont",
        bold="ReportFont-Bold",
        italic="ReportFont",
        boldItalic="ReportFont-Bold",
    )

    return "ReportFont", "ReportFont-Bold"


# ============================================================
# STYLE RAPORTU
# ============================================================

def create_report_styles():
    regular_font, bold_font = register_report_fonts()

    styles = getSampleStyleSheet()

    styles.add(
        ParagraphStyle(
            name="ReportTitle",
            parent=styles["Title"],
            fontName=bold_font,
            fontSize=21,
            leading=26,
            alignment=TA_CENTER,
            spaceAfter=20,
        )
    )

    styles.add(
        ParagraphStyle(
            name="ReportHeading",
            parent=styles["Heading2"],
            fontName=bold_font,
            fontSize=14,
            leading=18,
            spaceBefore=16,
            spaceAfter=8,
        )
    )

    styles.add(
        ParagraphStyle(
            name="ReportSubheading",
            parent=styles["Heading3"],
            fontName=bold_font,
            fontSize=10,
            leading=13,
            spaceBefore=8,
            spaceAfter=5,
        )
    )

    styles.add(
        ParagraphStyle(
            name="ReportBody",
            parent=styles["BodyText"],
            fontName=regular_font,
            fontSize=9,
            leading=13,
            spaceAfter=5,
        )
    )

    styles.add(
        ParagraphStyle(
            name="ReportSmall",
            parent=styles["BodyText"],
            fontName=regular_font,
            fontSize=8,
            leading=11,
        )
    )

    styles.add(
        ParagraphStyle(
            name="ReportTable",
            parent=styles["BodyText"],
            fontName=regular_font,
            fontSize=8,
            leading=11,
        )
    )

    return styles


# ============================================================
# POMOCNICZE
# ============================================================

def format_value(value):
    """Przygotowuje wartość do wyświetlenia w raporcie."""

    if value is None:
        return "-"

    if isinstance(value, bool):
        return "Tak" if value else "Nie"

    if isinstance(value, float):
        return f"{value:.5f}"

    if isinstance(value, (list, tuple)):
        return ", ".join(
            format_value(item)
            for item in value
        )

    if isinstance(value, dict):
        return "; ".join(
            f"{key}: {format_value(item)}"
            for key, item in value.items()
        )

    return str(value)


def make_paragraph(text, styles):
    return Paragraph(
        escape(str(text)),
        styles["ReportBody"],
    )


def create_table(data, styles, column_widths=None):
    """Tworzy tabelę z podstawowym formatowaniem."""

    table = Table(
        data,
        colWidths=column_widths,
        repeatRows=1,
    )

    table.setStyle(
        TableStyle([
            (
                "BACKGROUND",
                (0, 0),
                (-1, 0),
                colors.HexColor("#334155"),
            ),
            (
                "TEXTCOLOR",
                (0, 0),
                (-1, 0),
                colors.white,
            ),
            (
                "FONTNAME",
                (0, 0),
                (-1, 0),
                "ReportFont-Bold",
            ),
            (
                "FONTNAME",
                (0, 1),
                (-1, -1),
                "ReportFont",
            ),
            (
                "FONTSIZE",
                (0, 0),
                (-1, -1),
                8,
            ),
            (
                "LEADING",
                (0, 0),
                (-1, -1),
                11,
            ),
            (
                "GRID",
                (0, 0),
                (-1, -1),
                0.4,
                colors.HexColor("#CBD5E1"),
            ),
            (
                "VALIGN",
                (0, 0),
                (-1, -1),
                "MIDDLE",
            ),
            (
                "ROWBACKGROUNDS",
                (0, 1),
                (-1, -1),
                [
                    colors.white,
                    colors.HexColor("#F1F5F9"),
                ],
            ),
            (
                "LEFTPADDING",
                (0, 0),
                (-1, -1),
                6,
            ),
            (
                "RIGHTPADDING",
                (0, 0),
                (-1, -1),
                6,
            ),
            (
                "TOPPADDING",
                (0, 0),
                (-1, -1),
                5,
            ),
            (
                "BOTTOMPADDING",
                (0, 0),
                (-1, -1),
                5,
            ),
        ])
    )

    return table


def add_section(story, title, styles):
    story.append(
        Paragraph(
            escape(str(title)),
            styles["ReportHeading"],
        )
    )


# ============================================================
# PODSUMOWANIE MODELU - POMOCNICZE
# ============================================================

def find_model_summary(model_result):
    """
    Szuka podsumowania modelu w wyniku modelowania.

    Obsługiwane są również zagnieżdżone obiekty wynikowe.
    """

    if not isinstance(model_result, dict):
        return None

    summary_keys = (
        "model_summary",
        "fitted_model_summary",
        "estimator_summary",
        "model_details",
    )

    for key in summary_keys:
        value = model_result.get(key)

        if value not in (None, {}, [], ""):
            return value

    nested_keys = (
        "result",
        "model_result",
        "model",
    )

    for key in nested_keys:
        nested = model_result.get(key)

        if isinstance(nested, dict):
            summary = find_model_summary(nested)

            if summary not in (None, {}, [], ""):
                return summary

    return None


def flatten_summary(value, prefix=""):
    """
    Zamienia zagnieżdżone podsumowanie modelu na wiersze tabeli.

    Przykład:
    {
        "model": {
            "name": "XGBoost",
            "parameters": {
                "max_depth": 5
            }
        }
    }

    Wynik:
    [
        ["model - name", "XGBoost"],
        ["model - parameters - max_depth", "5"]
    ]
    """

    rows = []

    if isinstance(value, dict):
        for key, item in value.items():
            current_name = (
                f"{prefix} - {key}"
                if prefix
                else str(key)
            )

            rows.extend(
                flatten_summary(
                    item,
                    current_name,
                )
            )

    elif isinstance(value, (list, tuple)):
        if not value:
            rows.append([
                prefix or "Informacja",
                "-",
            ])
        else:
            for index, item in enumerate(value, start=1):
                current_name = (
                    f"{prefix} - {index}"
                    if prefix
                    else str(index)
                )

                rows.extend(
                    flatten_summary(
                        item,
                        current_name,
                    )
                )

    else:
        rows.append([
            prefix or "Informacja",
            format_value(value),
        ])

    return rows


# ============================================================
# INFORMACJE O ZBIORZE DANYCH
# ============================================================

def add_dataset_section(
    story,
    dataset,
    dataframe,
    model_result,
    styles,
):
    add_section(
        story,
        "1. Informacje o zbiorze danych",
        styles,
    )

    data = [
        ["Informacja", "Wartość"],
        ["Nazwa zbioru", str(dataset.name)],
        ["Liczba wierszy", str(len(dataframe))],
        ["Liczba kolumn", str(len(dataframe.columns))],
        [
            "Zmienna docelowa",
            str(dataset.target_column or "-"),
        ],
        [
            "Liczba wykorzystanych cech",
            str(len(model_result.get("used_features") or [])),
        ],
        [
            "Liczba wykluczonych cech",
            str(len(model_result.get("excluded_features") or [])),
        ],
    ]

    story.append(
        create_table(
            data,
            styles,
            [7 * cm, 10 * cm],
        )
    )

    story.append(Spacer(1, 10))


# ============================================================
# DATA PREPARATION
# ============================================================

def add_preparation_section(
    story,
    dataset,
    styles,
):
    add_section(
        story,
        "2. Przygotowanie danych",
        styles,
    )

    history = get_pipeline_history(dataset)

    if not history:
        story.append(
            make_paragraph(
                "Nie zapisano żadnych operacji Data Preparation.",
                styles,
            )
        )
        return

    data = [
        ["Lp.", "Operacja", "Szczegóły"]
    ]

    for index, operation in enumerate(history, start=1):
        operation_name = operation.get(
            "operation",
            operation.get("type", "Operacja"),
        )

        summary = operation.get("summary", {})

        if isinstance(summary, dict):
            details = "; ".join(
                f"{key}: {format_value(value)}"
                for key, value in summary.items()
            )
        else:
            details = format_value(summary)

        data.append([
            str(index),
            format_value(operation_name),
            format_value(details),
        ])

    story.append(
        create_table(
            data,
            styles,
            [1.2 * cm, 4 * cm, 11.8 * cm],
        )
    )

    story.append(Spacer(1, 10))


# ============================================================
# MODELING
# ============================================================

def add_modeling_section(
    story,
    model_result,
    styles,
):
    add_section(
        story,
        "3. Modelowanie",
        styles,
    )

    task_type = model_result.get("task_type", "-")
    model_type = model_result.get("model_type", "-")

    task_names = {
        "regression": "Regresja",
        "classification": "Klasyfikacja",
    }

    model_names = {
        "linear_regression": "Regresja liniowa",
        "ridge": "Ridge Regression",
        "lasso": "Lasso Regression",
        "xgboost": "XGBoost",
        "logistic_regression": "Regresja logistyczna",
        "random_forest": "Random Forest",
    }

    data = [
        ["Parametr", "Wartość"],
        [
            "Rodzaj zadania",
            task_names.get(task_type, str(task_type)),
        ],
        [
            "Algorytm",
            model_names.get(model_type, str(model_type)),
        ],
        [
            "Zmienna docelowa",
            str(model_result.get("target_column") or "-"),
        ],
    ]

    parameters = model_result.get("model_parameters") or {}

    if isinstance(parameters, dict):
        for name, value in parameters.items():
            data.append([
                f"Hiperparametr: {name}",
                format_value(value),
            ])

    story.append(
        create_table(
            data,
            styles,
            [7 * cm, 10 * cm],
        )
    )

    story.append(Spacer(1, 10))

    # Wykorzystane cechy.

    used_features = model_result.get("used_features") or []
    excluded_features = model_result.get("excluded_features") or []

    story.append(
        Paragraph(
            "Wykorzystane cechy",
            styles["ReportSubheading"],
        )
    )

    story.append(
        make_paragraph(
            format_value(used_features),
            styles,
        )
    )

    if excluded_features:
        story.append(
            Paragraph(
                "Wykluczone cechy",
                styles["ReportSubheading"],
            )
        )

        story.append(
            make_paragraph(
                format_value(excluded_features),
                styles,
            )
        )

    # Podsumowanie wytrenowanego modelu.

    story.append(
        Paragraph(
            "Podsumowanie wytrenowanego modelu",
            styles["ReportSubheading"],
        )
    )

    model_summary = find_model_summary(model_result)

    if model_summary is None:
        story.append(
            make_paragraph(
                "Wynik modelowania nie zawiera podsumowania wytrenowanego modelu.",
                styles,
            )
        )
        story.append(Spacer(1, 10))
        return

    summary_rows = flatten_summary(model_summary)

    summary_data = [
        ["Parametr", "Wartość"],
        *summary_rows,
    ]

    story.append(
        create_table(
            summary_data,
            styles,
            [7 * cm, 10 * cm],
        )
    )

    story.append(Spacer(1, 10))


# ============================================================
# EVALUATION - METRYKI
# ============================================================

def add_metrics_section(
    story,
    model_result,
    styles,
):
    add_section(
        story,
        "4. Ocena modelu",
        styles,
    )

    metrics = model_result.get("metrics") or {}

    if not isinstance(metrics, dict) or not metrics:
        story.append(
            make_paragraph(
                "Brak dostępnych metryk modelu.",
                styles,
            )
        )
        return

    data = [
        ["Metryka", "Wartość"]
    ]

    metric_names = {
        "mae": "MAE",
        "rmse": "RMSE",
        "r2": "R²",
        "accuracy": "Accuracy",
        "precision": "Precision",
        "recall": "Recall",
        "f1": "F1-score",
        "roc_auc": "ROC AUC",
    }

    for name, value in metrics.items():
        data.append([
            metric_names.get(name, str(name)),
            format_value(value),
        ])

    story.append(
        create_table(
            data,
            styles,
            [7 * cm, 10 * cm],
        )
    )

    story.append(Spacer(1, 10))


# ============================================================
# WYKRESY
# ============================================================

def create_chart_image(
    chart_type,
    chart_data,
):
    """Tworzy obraz wykresu PNG na podstawie danych."""

    if not isinstance(chart_data, dict):
        return None

    buffer = BytesIO()

    fig, ax = plt.subplots(figsize=(7, 4))

    try:
        if chart_type == "actual_vs_predicted":
            data = chart_data.get("data") or []

            valid_data = [
                item
                for item in data
                if isinstance(item, dict)
                and item.get("actual") is not None
                and item.get("predicted") is not None
            ]

            if not valid_data:
                return None

            actual = [
                item["actual"]
                for item in valid_data
            ]

            predicted = [
                item["predicted"]
                for item in valid_data
            ]

            ax.scatter(
                actual,
                predicted,
                alpha=0.5,
                s=18,
            )

            minimum = min(min(actual), min(predicted))
            maximum = max(max(actual), max(predicted))

            ax.plot(
                [minimum, maximum],
                [minimum, maximum],
                linestyle="--",
                linewidth=1.5,
            )

            ax.set_xlabel("Wartości rzeczywiste")
            ax.set_ylabel("Wartości przewidywane")
            ax.set_title("Wartości rzeczywiste i przewidywane")

        elif chart_type == "residuals":
            data = chart_data.get("data") or []

            valid_data = [
                item
                for item in data
                if isinstance(item, dict)
                and item.get("predicted") is not None
                and item.get("residual") is not None
            ]

            if not valid_data:
                return None

            predicted = [
                item["predicted"]
                for item in valid_data
            ]

            residuals = [
                item["residual"]
                for item in valid_data
            ]

            ax.scatter(
                predicted,
                residuals,
                alpha=0.5,
                s=18,
            )

            ax.axhline(
                y=0,
                linestyle="--",
                linewidth=1.5,
            )

            ax.set_xlabel("Wartości przewidywane")
            ax.set_ylabel("Reszty")
            ax.set_title("Wykres reszt")

        elif chart_type == "feature_importance":
            data = chart_data.get("data") or []

            valid_data = [
                item
                for item in data
                if isinstance(item, dict)
                and item.get("feature") is not None
                and item.get("importance") is not None
            ]

            if not valid_data:
                return None

            valid_data = sorted(
                valid_data,
                key=lambda item: abs(item["importance"]),
            )[-15:]

            features = [
                str(item["feature"])
                for item in valid_data
            ]

            importance = [
                item["importance"]
                for item in valid_data
            ]

            ax.barh(features, importance)

            ax.set_xlabel("Ważność")
            ax.set_title("Ważność cech modelu")

        elif chart_type == "roc_curve":
            data = chart_data.get("data") or []

            valid_data = [
                item
                for item in data
                if isinstance(item, dict)
                and item.get("fpr") is not None
                and item.get("tpr") is not None
            ]

            if not valid_data:
                return None

            fpr = [
                item["fpr"]
                for item in valid_data
            ]

            tpr = [
                item["tpr"]
                for item in valid_data
            ]

            ax.plot(
                fpr,
                tpr,
                linewidth=2,
                label="Krzywa ROC",
            )

            ax.plot(
                [0, 1],
                [0, 1],
                linestyle="--",
                label="Losowe klasyfikowanie",
            )

            ax.set_xlabel("False Positive Rate")
            ax.set_ylabel("True Positive Rate")
            ax.set_title("Krzywa ROC")
            ax.legend()

        elif chart_type == "confusion_matrix":
            matrix = chart_data.get("matrix") or []
            labels = chart_data.get("labels") or []

            if not matrix:
                return None

            ax.imshow(
                matrix,
                interpolation="nearest",
                aspect="auto",
            )

            ax.set_xticks(
                range(len(labels)),
                labels=labels,
            )

            ax.set_yticks(
                range(len(labels)),
                labels=labels,
            )

            for row in range(len(matrix)):
                for column in range(len(matrix[row])):
                    ax.text(
                        column,
                        row,
                        str(matrix[row][column]),
                        ha="center",
                        va="center",
                    )

            ax.set_xlabel("Przewidywana klasa")
            ax.set_ylabel("Rzeczywista klasa")
            ax.set_title("Macierz pomyłek")

        else:
            return None

        ax.grid(
            True,
            alpha=0.2,
        )

        fig.tight_layout()

        fig.savefig(
            buffer,
            format="png",
            dpi=150,
            bbox_inches="tight",
        )

        buffer.seek(0)

        return buffer

    finally:
        plt.close(fig)


def add_charts_section(
    story,
    model_result,
    styles,
):
    add_section(
        story,
        "5. Wykresy ewaluacyjne",
        styles,
    )

    charts = model_result.get("charts") or {}

    if not isinstance(charts, dict) or not charts:
        story.append(
            make_paragraph(
                "Brak wykresów ewaluacyjnych.",
                styles,
            )
        )
        return

    chart_names = {
        "actual_vs_predicted": "Wartości rzeczywiste i przewidywane",
        "residuals": "Wykres reszt",
        "feature_importance": "Ważność cech",
        "confusion_matrix": "Macierz pomyłek",
        "roc_curve": "Krzywa ROC",
    }

    for chart_type, chart_data in charts.items():
        chart_buffer = create_chart_image(
            chart_type,
            chart_data,
        )

        if chart_buffer is None:
            continue

        story.append(
            Paragraph(
                escape(chart_names.get(chart_type, str(chart_type))),
                styles["ReportSubheading"],
            )
        )

        story.append(
            Image(
                chart_buffer,
                width=15 * cm,
                height=8.5 * cm,
                kind="proportional",
            )
        )

        story.append(Spacer(1, 12))


# ============================================================
# GENEROWANIE RAPORTU
# ============================================================

def generate_model_report(
    dataset,
    model_result: dict,
) -> bytes:
    """Generuje raport PDF z procesu modelowania i ewaluacji."""

    if not isinstance(model_result, dict):
        raise ValueError(
            "Nieprawidłowy format wyniku modelowania."
        )

    register_report_fonts()

    try:
        dataframe = load_prepared_dataset(dataset)

    except (ValueError, OSError) as exc:
        raise ValueError(
            f"Nie udało się odczytać zbioru danych: {exc}"
        ) from exc

    buffer = BytesIO()

    styles = create_report_styles()

    document = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        rightMargin=2 * cm,
        leftMargin=2 * cm,
        topMargin=1.8 * cm,
        bottomMargin=1.8 * cm,
        title=f"Raport modelowania - {dataset.name}",
        author="Aplikacja CRISP-DM",
    )

    story = []

    # Tytuł.

    story.append(
        Paragraph(
            "Raport procesu CRISP-DM",
            styles["ReportTitle"],
        )
    )

    story.append(
        Paragraph(
            f"Zbiór danych: {escape(str(dataset.name))}",
            ParagraphStyle(
                name="DatasetName",
                parent=styles["ReportBody"],
                alignment=TA_CENTER,
                fontSize=11,
            ),
        )
    )

    story.append(
        Paragraph(
            f"Data wygenerowania: {datetime.now().strftime('%d.%m.%Y %H:%M')}",
            ParagraphStyle(
                name="ReportSubtitle",
                parent=styles["ReportBody"],
                alignment=TA_CENTER,
                fontSize=8,
            ),
        )
    )

    story.append(
        Paragraph(
            "Raport wygenerowany automatycznie przez aplikację.",
            ParagraphStyle(
                name="ReportDescription",
                parent=styles["ReportBody"],
                alignment=TA_CENTER,
                fontSize=8,
            ),
        )
    )

    story.append(Spacer(1, 20))

    # Sekcja 1: informacje o zbiorze danych.

    add_dataset_section(
        story,
        dataset,
        dataframe,
        model_result,
        styles,
    )

    # Sekcja 2: przygotowanie danych.

    add_preparation_section(
        story,
        dataset,
        styles,
    )

    # Sekcja 3: modelowanie.

    add_modeling_section(
        story,
        model_result,
        styles,
    )

    # Sekcja 4: ocena modelu.

    add_metrics_section(
        story,
        model_result,
        styles,
    )

    # Sekcja 5: wykresy.

    add_charts_section(
        story,
        model_result,
        styles,
    )

    # Stopka z numerem strony.

    def add_page_number(canvas, doc):
        canvas.saveState()

        canvas.setFont("ReportFont", 8)

        canvas.drawRightString(
            A4[0] - 2 * cm,
            1 * cm,
            f"Strona {doc.page}",
        )

        canvas.restoreState()

    # Generowanie dokumentu.

    document.build(
        story,
        onFirstPage=add_page_number,
        onLaterPages=add_page_number,
    )

    buffer.seek(0)

    return buffer.getvalue()


def add_model_summary_section(story, model_result, styles):
    """Wyświetla czytelne podsumowanie wytrenowanego modelu."""

    story.append(
        Paragraph(
            "Podsumowanie wytrenowanego modelu",
            styles["ReportSubheading"],
        )
    )

    model_summary = find_model_summary(model_result)

    if not isinstance(model_summary, dict) or not model_summary:
        story.append(
            make_paragraph(
                "Brak szczegółowych informacji o wytrenowanym modelu.",
                styles,
            )
        )
        return

    model_info = model_summary.get("model_info") or {}
    dataset_info = model_summary.get("dataset") or {}
    preprocessing = model_summary.get("preprocessing") or {}
    training = model_summary.get("training") or {}

    # Informacje o modelu.

    model_data = [
        ["Informacja", "Wartość"],
        [
            "Klasa modelu",
            format_value(
                model_summary.get("model_class")
                or model_info.get("class_name")
            ),
        ],
        [
            "Liczba cech",
            format_value(model_info.get("number_of_features")),
        ],
        [
            "Liczba iteracji",
            format_value(model_info.get("iterations")),
        ],
    ]

    story.append(
        create_table(
            model_data,
            styles,
            [7 * cm, 10 * cm],
        )
    )

    story.append(Spacer(1, 8))

    # Współczynniki modelu.

    coefficients = model_info.get("coefficients")
    coefficient_features = model_info.get("coefficient_features")

    if coefficients is not None:
        coefficients = (
            coefficients[0]
            if isinstance(coefficients, list)
            and coefficients
            and isinstance(coefficients[0], list)
            else coefficients
        )

        coefficient_features = (
            coefficient_features or []
        )

        if not isinstance(coefficients, list):
            coefficients = [coefficients]

        coefficient_data = [
            ["Cecha", "Współczynnik"]
        ]

        for index, coefficient in enumerate(coefficients):
            feature = (
                coefficient_features[index]
                if index < len(coefficient_features)
                else f"Cecha {index + 1}"
            )

            coefficient_data.append([
                format_value(feature),
                format_value(coefficient),
            ])

        if len(coefficient_data) > 1:
            story.append(
                Paragraph(
                    "Współczynniki modelu",
                    styles["ReportSubheading"],
                )
            )

            story.append(
                create_table(
                    coefficient_data,
                    styles,
                    [10 * cm, 7 * cm],
                )
            )

            story.append(Spacer(1, 8))

    # Wyraz wolny modelu.

    intercept = model_info.get("intercept")

    if intercept is not None:
        story.append(
            make_paragraph(
                f"Wyraz wolny (intercept): {format_value(intercept)}",
                styles,
            )
        )

    # Informacje o zbiorze danych.

    dataset_rows = [
        ["Informacja", "Wartość"],
    ]

    dataset_labels = {
        "rows": "Liczba wszystkich obserwacji",
        "train_rows": "Liczba obserwacji treningowych",
        "test_rows": "Liczba obserwacji testowych",
        "input_features": "Liczba cech wejściowych",
        "encoded_features": "Liczba cech po kodowaniu",
        "numeric_features": "Liczba cech numerycznych",
        "categorical_features": "Liczba cech jakościowych",
        "removed_target_rows": "Usunięte wiersze z brakującą zmienną docelową",
        "removed_empty_columns": "Usunięte puste kolumny",
    }

    for key, label in dataset_labels.items():
        if key in dataset_info:
            dataset_rows.append([
                label,
                format_value(dataset_info[key]),
            ])

    if len(dataset_rows) > 1:
        story.append(
            Paragraph(
                "Informacje o danych",
                styles["ReportSubheading"],
            )
        )

        story.append(
            create_table(
                dataset_rows,
                styles,
                [10 * cm, 7 * cm],
            )
        )

        story.append(Spacer(1, 8))

    # Przetwarzanie danych.

    preprocessing_rows = [
        ["Etap", "Metoda"],
    ]

    if "numeric" in preprocessing:
        preprocessing_rows.append([
            "Cechy numeryczne",
            format_value(preprocessing["numeric"]),
        ])

    if "categorical" in preprocessing:
        preprocessing_rows.append([
            "Cechy jakościowe",
            format_value(preprocessing["categorical"]),
        ])

    if len(preprocessing_rows) > 1:
        story.append(
            Paragraph(
                "Przetwarzanie danych",
                styles["ReportSubheading"],
            )
        )

        story.append(
            create_table(
                preprocessing_rows,
                styles,
                [7 * cm, 10 * cm],
            )
        )

        story.append(Spacer(1, 8))

    # Konfiguracja treningu.

    if training:
        training_data = [
            ["Parametr", "Wartość"],
        ]

        for key, value in training.items():
            training_data.append([
                format_value(key),
                format_value(value),
            ])

        story.append(
            Paragraph(
                "Konfiguracja treningu",
                styles["ReportSubheading"],
            )
        )

        story.append(
            create_table(
                training_data,
                styles,
                [7 * cm, 10 * cm],
            )
        )

    story.append(Spacer(1, 10))
