import pandas as pd
import re


def calculate_quality_scores(df):

    total_rows = len(df)
    total_columns = len(df.columns)
    total_cells = total_rows * total_columns

    # 1. COMPLETENESS
    missing_values = int(df.isnull().sum().sum())

    completeness = (
        100 if total_cells == 0
        else ((total_cells - missing_values) / total_cells) * 100
    )

    # 2. UNIQUENESS
    duplicate_rows = int(df.duplicated().sum())

    uniqueness = (
        100 if total_rows == 0
        else ((total_rows - duplicate_rows) / total_rows) * 100
    )

    # 3. VALIDITY
    checked_values = 0
    invalid_values = 0

    email_pattern = r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$"

    for column in df.columns:

        column_name = str(column).lower()

        if "email" in column_name:

            for value in df[column].dropna():

                checked_values += 1

                if not re.match(email_pattern, str(value).strip()):
                    invalid_values += 1

        elif any(word in column_name for word in ["phone", "mobile", "contact"]):

            for value in df[column].dropna():

                checked_values += 1
                digits = re.sub(r"\D", "", str(value))

                if len(digits) != 10:
                    invalid_values += 1

    validity = (
        100 if checked_values == 0
        else ((checked_values - invalid_values) / checked_values) * 100
    )

    # 4. CONSISTENCY
    text_cells = 0
    inconsistent_values = 0

    for column in df.select_dtypes(include=["object", "string"]).columns:

        for value in df[column].dropna():

            text_cells += 1

            if str(value) != str(value).strip():
                inconsistent_values += 1

    consistency = (
        100 if text_cells == 0
        else ((text_cells - inconsistent_values) / text_cells) * 100
    )

    # 5. OVERALL SCORE
    overall_score = (
        completeness * 0.30
        + consistency * 0.25
        + validity * 0.25
        + uniqueness * 0.20
    )

    return {
        "overall_score": round(overall_score, 2),
        "completeness": round(completeness, 2),
        "consistency": round(consistency, 2),
        "validity": round(validity, 2),
        "uniqueness": round(uniqueness, 2),

        "details": {
            "total_rows": total_rows,
            "total_columns": total_columns,
            "total_cells": total_cells,
            "missing_values": missing_values,
            "duplicate_rows": duplicate_rows,
            "invalid_values": invalid_values,
            "checked_values": checked_values,
            "inconsistent_values": inconsistent_values
        }
    }