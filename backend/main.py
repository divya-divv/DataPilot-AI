from fastapi import FastAPI, UploadFile, File, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse

import pandas as pd
import numpy as np
import io
import os
import re

from quality_engine import calculate_quality_scores
from auth import router as auth_router, verify_session


app = FastAPI(
    title="DataPilot AI",
    description="AI-Powered Dataset Intelligence and Smart Cleaning Platform",
    version="2.2.0"
)

FRONTEND_ORIGINS = [
    origin.strip()
    for origin in os.getenv(
        "FRONTEND_ORIGINS",
        "http://localhost:5173,http://127.0.0.1:5173"
    ).split(",")
    if origin.strip()
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=FRONTEND_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ==========================================
# AUTHENTICATION ROUTES
# ==========================================

app.include_router(auth_router, prefix="/auth", tags=["Authentication"])


# ==========================================
# DATASET API AUTHENTICATION
# ==========================================

@app.middleware("http")
async def authentication_middleware(request, call_next):

    path = request.url.path

    public_paths = [
        "/",
        "/health",
        "/docs",
        "/openapi.json",
        "/redoc",
        "/auth/register",
        "/auth/login"
    ]

    if request.method == "OPTIONS" or path in public_paths:
        return await call_next(request)

    authorization = request.headers.get("Authorization", "")

    if not authorization.startswith("Bearer "):
        return JSONResponse(
            status_code=401,
            content={"detail": "Please login to access this feature"}
        )

    token = authorization.split(" ", 1)[1]

    if not verify_session(token):
        return JSONResponse(
            status_code=401,
            content={"detail": "Invalid or expired session"}
        )

    return await call_next(request)



BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.getenv("DATA_DIR", BASE_DIR)
os.makedirs(DATA_DIR, exist_ok=True)

UPLOAD_DIR = os.path.join(DATA_DIR, "uploads")
os.makedirs(UPLOAD_DIR, exist_ok=True)

datasets = {}

# Restore uploaded datasets after backend restart
for stored_file in os.listdir(UPLOAD_DIR):
    match = re.fullmatch(r"original_(\d+)\.csv", stored_file)
    if match:
        dataset_id = match.group(1)
        cleaned_path = os.path.join(UPLOAD_DIR, f"cleaned_{dataset_id}.csv")
        original_path = os.path.join(UPLOAD_DIR, stored_file)

        try:
            load_path = cleaned_path if os.path.exists(cleaned_path) else original_path
            datasets[dataset_id] = pd.read_csv(load_path)
        except Exception as e:
            print(f"Could not restore dataset {dataset_id}: {e}")

print(f"DataPilot AI restored {len(datasets)} saved dataset(s)")


# ==========================================
# HELPER: SAFE JSON VALUES
# ==========================================

def safe_value(value):
    if value is None:
        return None

    if isinstance(value, dict):
        return {str(k): safe_value(v) for k, v in value.items()}

    if isinstance(value, (list, tuple)):
        return [safe_value(v) for v in value]

    if pd.isna(value):
        return None

    if isinstance(value, np.generic):
        return value.item()

    return value


# ==========================================
# HOME
# ==========================================

@app.get("/")
def home():
    return {
        "project": "DataPilot AI",
        "message": "Dataset Intelligence Platform is Running",
        "status": "Active",
        "version": "2.2.0"
    }


@app.get("/health")
def health():
    return {
        "status": "healthy",
        "service": "DataPilot AI",
        "version": "2.2.0"
    }


# ==========================================
# UPLOAD DATASET
# ==========================================

@app.post("/upload")
async def upload_dataset(file: UploadFile = File(...)):

    filename = (file.filename or "").lower()

    if not filename.endswith((".csv", ".xlsx", ".xls")):
        raise HTTPException(
            400,
            "Only CSV and Excel files are supported"
        )

    content = await file.read()

    try:
        if filename.endswith(".csv"):
            df = pd.read_csv(io.BytesIO(content))
        else:
            df = pd.read_excel(io.BytesIO(content))

    except Exception as e:
        raise HTTPException(
            400,
            f"Could not read dataset: {str(e)}"
        )

    if df.empty:
        raise HTTPException(400, "The uploaded dataset is empty")

    existing_ids = [int(x) for x in datasets if str(x).isdigit()]
    dataset_id = str(max(existing_ids, default=0) + 1)

    datasets[dataset_id] = df

    original_path = os.path.join(
        UPLOAD_DIR,
        f"original_{dataset_id}.csv"
    )
    df.to_csv(original_path, index=False)

    return {
        "dataset_id": dataset_id,
        "filename": file.filename,
        "rows": int(df.shape[0]),
        "columns": int(df.shape[1]),
        "column_names": df.columns.tolist(),
        "missing_values": int(df.isnull().sum().sum()),
        "duplicate_rows": int(df.duplicated().sum()),
        "preview": [
            safe_value(row)
            for row in df.head(10).to_dict(orient="records")
        ]
    }


# ==========================================
# SMART ERROR DETECTION ENGINE
# ==========================================

def detect_dataset_errors(df):

    issues = []
    issue_counter = 1

    def add_issue(
        row,
        column,
        error,
        severity,
        explanation,
        suggestion,
        actual_value=None
    ):

        nonlocal issue_counter

        issues.append({
            "issue_id": f"ISS-{issue_counter:04d}",
            "row_index": int(row),
            "excel_row": int(row) + 2,
            "column": str(column) if column is not None else None,
            "actual_value": safe_value(actual_value),
            "error_type": error,
            "severity": severity,
            "explanation": explanation,
            "suggestion": suggestion,
            "status": "Unresolved"
        })

        issue_counter += 1

    # --------------------------------------
    # 1. MISSING VALUES
    # --------------------------------------

    for column in df.columns:

        for row in df.index[df[column].isnull()]:

            suggestion = (
                f"Review the missing {column} value and enter "
                "the correct information."
            )

            add_issue(
                row,
                column,
                "Missing Value",
                "Critical",
                f"The value in column '{column}' is empty.",
                suggestion,
                None
            )

    # --------------------------------------
    # 2. DUPLICATE RECORDS
    # --------------------------------------

    duplicate_rows = df.index[df.duplicated(keep=False)]

    for row in duplicate_rows:

        record = df.loc[row].to_dict()

        add_issue(
            row,
            None,
            "Duplicate Record",
            "Warning",
            "This complete record matches another row in the dataset.",
            "Compare both records and remove the duplicate if confirmed.",
            record
        )

    # --------------------------------------
    # 3. INVALID EMAIL
    # --------------------------------------

    email_pattern = (
        r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$"
    )

    for column in df.columns:

        if "email" not in str(column).lower():
            continue

        for row, value in df[column].items():

            if pd.isna(value):
                continue

            if not re.match(email_pattern, str(value).strip()):

                add_issue(
                    row,
                    column,
                    "Invalid Email",
                    "Critical",
                    "The email address does not follow a valid email format.",
                    "Check the spelling, @ symbol and domain name.",
                    value
                )

    # --------------------------------------
    # 4. INVALID PHONE NUMBERS
    # --------------------------------------

    phone_columns = [
        col for col in df.columns
        if any(
            word in str(col).lower()
            for word in ["phone", "mobile", "contact"]
        )
    ]

    for column in phone_columns:

        for row, value in df[column].items():

            if pd.isna(value):
                continue

            digits = re.sub(r"\D", "", str(value))

            if len(digits) != 10:

                add_issue(
                    row,
                    column,
                    "Invalid Phone Number",
                    "Warning",
                    "The phone number does not contain exactly 10 digits.",
                    "Verify the original phone number before correcting it.",
                    value
                )

    # --------------------------------------
    # 5. EXTRA SPACES
    # --------------------------------------

    for column in df.select_dtypes(include="object").columns:

        for row, value in df[column].items():

            if pd.isna(value):
                continue

            if str(value) != str(value).strip():

                add_issue(
                    row,
                    column,
                    "Extra Spaces",
                    "Warning",
                    f"Unnecessary spaces detected in '{column}'.",
                    "Remove leading and trailing spaces from the value.",
                    value
                )

    # --------------------------------------
    # 6. NUMERICAL OUTLIERS
    # --------------------------------------

    numeric_columns = df.select_dtypes(
        include=np.number
    ).columns

    for column in numeric_columns:

        values = df[column].dropna()

        if len(values) < 5:
            continue

        q1 = values.quantile(0.25)
        q3 = values.quantile(0.75)

        iqr = q3 - q1

        if iqr == 0:
            continue

        lower_limit = q1 - (1.5 * iqr)
        upper_limit = q3 + (1.5 * iqr)

        outlier_rows = df.index[
            (df[column] < lower_limit) |
            (df[column] > upper_limit)
        ]

        for row in outlier_rows:

            value = df.at[row, column]

            add_issue(
                row,
                column,
                "Numerical Outlier",
                "Warning",
                (
                    f"Value {value} in '{column}' is outside "
                    f"the statistical range "
                    f"({lower_limit:.2f} to {upper_limit:.2f})."
                ),
                (
                    "Verify the original value. An unusual value "
                    "may be valid and should not be changed automatically."
                ),
                value
            )

    return issues


# ==========================================
# SMART ERROR LOCATOR
# ==========================================

@app.get("/issues/{dataset_id}")
def get_dataset_issues(dataset_id: str):

    if dataset_id not in datasets:
        raise HTTPException(404, "Dataset not found")

    issues = detect_dataset_errors(datasets[dataset_id])

    return {
        "dataset_id": dataset_id,
        "total_issues": len(issues),

        "critical_issues": sum(
            1 for x in issues
            if x["severity"] == "Critical"
        ),

        "warnings": sum(
            1 for x in issues
            if x["severity"] == "Warning"
        ),

        "unresolved_issues": len(issues),

        "issues": issues
    }


# ==========================================
# ADVANCED DATASET ANALYSIS
# ==========================================

@app.get("/analyze/{dataset_id}")
def analyze_dataset(dataset_id: str):

    if dataset_id not in datasets:
        raise HTTPException(404, "Dataset not found")

    df = datasets[dataset_id]

    missing = int(df.isnull().sum().sum())
    duplicates = int(df.duplicated().sum())

    quality = calculate_quality_scores(df)

    issues = detect_dataset_errors(df)

    suggestions = [
        x["suggestion"] for x in issues[:10]
    ]

    if not suggestions:
        suggestions = [
            "No major data quality issues detected."
        ]

    statistics = df.describe(
        include="all"
    ).to_dict()

    return {
        "rows": int(df.shape[0]),
        "columns": int(df.shape[1]),
        "missing_values": missing,
        "duplicate_rows": duplicates,

        "quality_score": quality["overall_score"],

        "quality_breakdown": {
            "completeness": quality["completeness"],
            "consistency": quality["consistency"],
            "validity": quality["validity"],
            "uniqueness": quality["uniqueness"]
        },

        "quality_details": quality["details"],

        "total_detected_issues": len(issues),

        "suggestions": suggestions,

        "column_types": {
            str(k): str(v)
            for k, v in df.dtypes.items()
        },

        "statistics": safe_value(statistics)
    }


# ==========================================
# AUTOMATIC DATA CLEANING
# ==========================================

@app.post("/clean/{dataset_id}")
def clean_dataset(dataset_id: str):

    if dataset_id not in datasets:
        raise HTTPException(404, "Dataset not found")

    df = datasets[dataset_id].copy()

    before_rows = len(df)

    before_missing = int(
        df.isnull().sum().sum()
    )

    before_duplicates = int(
        df.duplicated().sum()
    )

    for column in df.columns:

        if df[column].isnull().any():

            if pd.api.types.is_numeric_dtype(df[column]):

                median = df[column].median()

                if pd.notna(median):
                    df[column] = df[column].fillna(median)

            else:

                mode = df[column].mode()

                if not mode.empty:
                    df[column] = df[column].fillna(
                        mode.iloc[0]
                    )
                else:
                    df[column] = df[column].fillna("Unknown")

    df = df.drop_duplicates().reset_index(drop=True)

    datasets[dataset_id] = df

    output_path = os.path.join(
        UPLOAD_DIR,
        f"cleaned_{dataset_id}.csv"
    )

    df.to_csv(output_path, index=False)

    return {
        "message": "Dataset cleaned successfully",
        "rows_before": before_rows,
        "rows_after": len(df),
        "missing_values_before": before_missing,
        "duplicates_removed": before_duplicates,
        "remaining_missing_values": int(
            df.isnull().sum().sum()
        ),
        "download_url": f"/download/{dataset_id}"
    }


# ==========================================
# DOWNLOAD CLEANED DATASET
# ==========================================

@app.get("/download/{dataset_id}")
def download_dataset(dataset_id: str):

    path = os.path.join(
        UPLOAD_DIR,
        f"cleaned_{dataset_id}.csv"
    )

    if not os.path.exists(path):
        raise HTTPException(
            404,
            "Cleaned file not found. Clean the dataset first."
        )

    return FileResponse(
        path,
        filename=f"datapilot_cleaned_{dataset_id}.csv",
        media_type="text/csv"
    )
# ==========================================
# AI CLEANING RECOMMENDATIONS
# ==========================================

@app.get("/recommendations/{dataset_id}")
async def get_recommendations(dataset_id: str):

    if dataset_id not in datasets:
        raise HTTPException(
            status_code=404,
            detail="Dataset not found"
        )

    df = datasets[dataset_id]
    issues = detect_dataset_errors(df)

    grouped = {}

    for issue in issues:
        error_type = issue.get("error_type", "Unknown")
        column = issue.get("column") or "Dataset"
        suggestion = issue.get(
            "suggestion",
            "Review and correct this data quality issue."
        )

        key = (error_type, column, suggestion)

        if key not in grouped:
            grouped[key] = {
                "column": column,
                "error_type": error_type,
                "severity": issue.get("severity", "Medium"),
                "recommendation": suggestion,
                "status": "Pending",
                "affected_records": 0
            }

        grouped[key]["affected_records"] += 1

    recommendations = list(grouped.values())

    return {
        "dataset_id": dataset_id,
        "total_recommendations": len(recommendations),
        "recommendations": recommendations
    }


# ==========================================
# CLEANING PREVIEW AND APPROVAL SYSTEM
# ==========================================

pending_cleaning_data = {}
original_datasets = {}



@app.post("/cleaning-preview/{dataset_id}")
async def cleaning_preview(dataset_id: str):

    if dataset_id not in datasets:
        raise HTTPException(404, "Dataset not found")

    df = datasets[dataset_id].copy(deep=True)
    preview = df.copy(deep=True)

    missing_before = int(preview.isnull().sum().sum())
    duplicates_before = int(preview.duplicated().sum())

    changes = []
    review_required = []

    # Normalize text safely
    for column in preview.select_dtypes(include=["object", "string"]).columns:

        original = preview[column].copy()

        preview[column] = preview[column].apply(
            lambda value: re.sub(r"\s+", " ", value).strip()
            if isinstance(value, str) else value
        )

        if not original.equals(preview[column]):
            changes.append({
                "column": str(column),
                "action": "Removed unnecessary spaces"
            })

    # Standardize department names
    for column in preview.columns:
        if "department" in str(column).lower():

            def normalize_department(value):
                if not isinstance(value, str):
                    return value

                key = re.sub(r"\s+", "", value).replace("&", "").lower()

                if key in ["aiml", "artificialintelligenceandmachinelearning"]:
                    return "AI & ML"

                return value

            preview[column] = preview[column].apply(normalize_department)

    # Normalize email formatting and identify invalid addresses
    email_pattern = r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$"

    for column in preview.columns:
        if "email" in str(column).lower():

            preview[column] = preview[column].apply(
                lambda value: value.strip().lower()
                if isinstance(value, str) else value
            )

            invalid_count = sum(
                1 for value in preview[column].dropna()
                if not re.match(email_pattern, str(value))
            )

            if invalid_count:
                review_required.append({
                    "column": str(column),
                    "issue": "Invalid email addresses",
                    "count": invalid_count,
                    "action": "Manual correction required"
                })

    # Fill only suitable numeric columns.
    # Never invent attendance, marks, scores, dates or identifiers.
    protected_words = [
        "id", "attendance", "score", "mark",
        "percent", "date", "phone", "contact"
    ]

    for column in preview.columns:

        if not preview[column].isnull().any():
            continue

        column_name = str(column).lower()

        if any(word in column_name for word in protected_words):
            review_required.append({
                "column": str(column),
                "issue": "Missing important values",
                "count": int(preview[column].isnull().sum()),
                "action": "Manual verification required"
            })
            continue

        if pd.api.types.is_numeric_dtype(preview[column]):

            median = preview[column].median()

            if pd.notna(median):
                count = int(preview[column].isnull().sum())
                preview[column] = preview[column].fillna(median)

                changes.append({
                    "column": str(column),
                    "action": "Missing values filled using median",
                    "count": count
                })

        else:
            review_required.append({
                "column": str(column),
                "issue": "Missing text values",
                "count": int(preview[column].isnull().sum()),
                "action": "Manual verification required"
            })

    # Flag invalid percentage values without changing them
    for column in preview.columns:

        column_name = str(column).lower()

        if "attendance" in column_name or "percent" in column_name:
            numeric_values = pd.to_numeric(
                preview[column], errors="coerce"
            )

            invalid_count = int(
                ((numeric_values < 0) | (numeric_values > 100)).sum()
            )

            if invalid_count:
                review_required.append({
                    "column": str(column),
                    "issue": "Values outside the 0-100 range",
                    "count": invalid_count,
                    "action": "Manual verification required"
                })

    # Remove exact duplicate records
    preview = preview.drop_duplicates().reset_index(drop=True)

    pending_cleaning_data[dataset_id] = preview

    return {
        "message": "Intelligent cleaning preview generated",
        "dataset_id": dataset_id,
        "original_rows": len(df),
        "preview_rows": len(preview),
        "missing_values_before": missing_before,
        "missing_values_after": int(preview.isnull().sum().sum()),
        "duplicates_before": duplicates_before,
        "duplicates_after": int(preview.duplicated().sum()),
        "changes": changes,
        "review_required": review_required,
        "preview": [safe_value(row) for row in preview.head(10).to_dict(orient="records")]
    }


@app.post("/approve-cleaning/{dataset_id}")
async def approve_cleaning(dataset_id: str):

    if dataset_id not in pending_cleaning_data:
        raise HTTPException(404, "No pending cleaning preview found")

    original_datasets[dataset_id] = datasets[dataset_id].copy(deep=True)

    recovery_path = os.path.join(
        UPLOAD_DIR,
        f"recovery_{dataset_id}.csv"
    )
    original_datasets[dataset_id].to_csv(recovery_path, index=False)

    datasets[dataset_id] = pending_cleaning_data.pop(dataset_id)

    cleaned_path = os.path.join(
        UPLOAD_DIR,
        f"cleaned_{dataset_id}.csv"
    )
    datasets[dataset_id].to_csv(cleaned_path, index=False)

    return {
        "message": "Cleaning approved successfully",
        "dataset_id": dataset_id,
        "rows": len(datasets[dataset_id]),
        "columns": len(datasets[dataset_id].columns)
    }


@app.delete("/cleaning-preview/{dataset_id}")
async def reject_cleaning(dataset_id: str):

    if dataset_id not in pending_cleaning_data:
        raise HTTPException(404, "No pending preview found")

    del pending_cleaning_data[dataset_id]

    return {
        "message": "Cleaning preview rejected",
        "dataset_id": dataset_id,
        "original_dataset_unchanged": True
    }
# ==========================================
# DATASET UNDO AND RECOVERY SYSTEM
# ==========================================

@app.post("/undo-cleaning/{dataset_id}")
async def undo_cleaning(dataset_id: str):

    recovery_path = os.path.join(
        UPLOAD_DIR,
        f"recovery_{dataset_id}.csv"
    )

    if dataset_id in original_datasets:
        restored_df = original_datasets.pop(dataset_id).copy(deep=True)
    elif os.path.exists(recovery_path):
        restored_df = pd.read_csv(recovery_path)
    else:
        raise HTTPException(
            status_code=404,
            detail="No original dataset available for recovery"
        )

    datasets[dataset_id] = restored_df

    original_path = os.path.join(
        UPLOAD_DIR,
        f"original_{dataset_id}.csv"
    )
    restored_df.to_csv(original_path, index=False)

    cleaned_file = os.path.join(
        UPLOAD_DIR,
        f"cleaned_{dataset_id}.csv"
    )

    if os.path.exists(cleaned_file):
        os.remove(cleaned_file)

    if os.path.exists(recovery_path):
        os.remove(recovery_path)

    return {
        "message": "Dataset restored successfully",
        "dataset_id": dataset_id,
        "rows": len(datasets[dataset_id]),
        "columns": len(datasets[dataset_id].columns),
        "recovery_status": "Successful"
    }
# ==========================================
# DATASET VERSION HISTORY SYSTEM
# ==========================================

from datetime import datetime

version_history = {}


@app.post("/versions/{dataset_id}/snapshot")
async def save_version(dataset_id: str):

    if dataset_id not in datasets:
        raise HTTPException(404, "Dataset not found")

    if dataset_id not in version_history:
        version_history[dataset_id] = []

    versions = version_history[dataset_id]

    version_number = len(versions) + 1

    snapshot = datasets[dataset_id].copy(deep=True)

    version_data = {
        "version": version_number,
        "created_at": datetime.now().isoformat(),
        "rows": len(snapshot),
        "columns": len(snapshot.columns),
        "data": snapshot
    }

    versions.append(version_data)

    return {
        "message": "Dataset version saved successfully",
        "dataset_id": dataset_id,
        "version": version_number,
        "rows": len(snapshot),
        "columns": len(snapshot.columns)
    }


@app.get("/versions/{dataset_id}")
async def get_versions(dataset_id: str):

    if dataset_id not in datasets:
        raise HTTPException(404, "Dataset not found")

    versions = version_history.get(dataset_id, [])

    return {
        "dataset_id": dataset_id,
        "total_versions": len(versions),
        "versions": [
            {
                "version": v["version"],
                "created_at": v["created_at"],
                "rows": v["rows"],
                "columns": v["columns"]
            }
            for v in versions
        ]
    }


@app.post("/versions/{dataset_id}/restore/{version_number}")
async def restore_version(dataset_id: str, version_number: int):

    if dataset_id not in version_history:
        raise HTTPException(404, "Version history not found")

    versions = version_history[dataset_id]

    selected_version = next(
        (v for v in versions if v["version"] == version_number),
        None
    )

    if selected_version is None:
        raise HTTPException(404, "Requested version not found")

    datasets[dataset_id] = selected_version["data"].copy(deep=True)

    return {
        "message": "Dataset version restored successfully",
        "dataset_id": dataset_id,
        "restored_version": version_number,
        "rows": len(datasets[dataset_id]),
        "columns": len(datasets[dataset_id].columns)
    }
# ==========================================
# ADVANCED DATA PROFILING ENGINE
# ==========================================

@app.get("/profile/{dataset_id}")
async def advanced_data_profile(dataset_id: str):

    if dataset_id not in datasets:
        raise HTTPException(404, "Dataset not found")

    df = datasets[dataset_id]

    numerical_profile = {}
    categorical_profile = {}

    for column in df.columns:

        series = df[column]

        if pd.api.types.is_numeric_dtype(series):

            numerical_profile[column] = {
                "mean": round(float(series.mean()), 2)
                    if pd.notna(series.mean()) else None,
                "median": round(float(series.median()), 2)
                    if pd.notna(series.median()) else None,
                "minimum": float(series.min())
                    if pd.notna(series.min()) else None,
                "maximum": float(series.max())
                    if pd.notna(series.max()) else None,
                "standard_deviation": round(float(series.std()), 2)
                    if pd.notna(series.std()) else None,
                "missing_values": int(series.isnull().sum())
            }

        else:

            top_values = series.dropna().astype(str).value_counts().head(5)

            categorical_profile[column] = {
                "unique_values": int(series.nunique()),
                "missing_values": int(series.isnull().sum()),
                "top_values": {
                    str(key): int(value)
                    for key, value in top_values.items()
                }
            }

    correlations = {}

    numeric_df = df.select_dtypes(include=np.number)

    if len(numeric_df.columns) > 1:
        correlations = numeric_df.corr().round(2).fillna(0).to_dict()

    return {
        "message": "Advanced data profiling completed",
        "dataset_id": dataset_id,
        "overview": {
            "total_rows": int(df.shape[0]),
            "total_columns": int(df.shape[1]),
            "total_missing_values": int(df.isnull().sum().sum()),
            "duplicate_rows": int(df.duplicated().sum()),
            "numerical_columns": len(numerical_profile),
            "categorical_columns": len(categorical_profile)
        },
        "numerical_analysis": numerical_profile,
        "categorical_analysis": categorical_profile,
        "correlation_analysis": correlations
    }
# ==========================================
# ML-BASED ANOMALY DETECTION
# ==========================================

@app.get("/anomalies/{dataset_id}")
async def detect_anomalies(dataset_id: str):

    if dataset_id not in datasets:
        raise HTTPException(404, "Dataset not found")

    from sklearn.ensemble import IsolationForest

    df = datasets[dataset_id]

    numeric_df = df.select_dtypes(include=np.number).copy()

    if numeric_df.empty:
        raise HTTPException(
            400,
            "No numerical columns available for anomaly detection"
        )

    if len(df) < 5:
        raise HTTPException(
            400,
            "At least 5 rows are required for anomaly detection"
        )

    # Handle missing and infinite values
    numeric_df = numeric_df.replace([np.inf, -np.inf], np.nan)

    numeric_df = numeric_df.fillna(
        numeric_df.median()
    ).fillna(0)

    # Train Isolation Forest model
    model = IsolationForest(
        n_estimators=100,
        contamination="auto",
        random_state=42
    )

    predictions = model.fit_predict(numeric_df)

    scores = model.decision_function(numeric_df)

    anomalies = []

    for index, prediction in enumerate(predictions):

        if prediction == -1:

            row_data = {}

            for column, value in df.iloc[index].items():

                if pd.isna(value):
                    row_data[column] = None
                elif isinstance(value, np.generic):
                    row_data[column] = value.item()
                else:
                    row_data[column] = value

            anomalies.append({
                "row_number": index + 2,
                "anomaly_score": round(float(scores[index]), 4),
                "record": row_data
            })

    return {
        "message": "Machine learning anomaly detection completed",
        "dataset_id": dataset_id,
        "algorithm": "Isolation Forest",
        "total_records": len(df),
        "anomalies_detected": len(anomalies),
        "normal_records": int(len(df) - len(anomalies)),
        "anomalies": anomalies
    }
# ==========================================
# DATA QUALITY MONITORING ENGINE
# ==========================================

monitoring_history = {}


@app.post("/monitor/{dataset_id}")
async def monitor_dataset(dataset_id: str):

    if dataset_id not in datasets:
        raise HTTPException(404, "Dataset not found")

    df = datasets[dataset_id]

    current_metrics = {
        "total_rows": int(len(df)),
        "total_columns": int(len(df.columns)),
        "missing_values": int(df.isnull().sum().sum()),
        "duplicate_rows": int(df.duplicated().sum()),
        "complete_rows": int(len(df.dropna()))
    }

    previous = monitoring_history.get(dataset_id)

    changes = {}

    if previous:

        for metric, value in current_metrics.items():

            old_value = previous["metrics"][metric]

            if value != old_value:
                changes[metric] = {
                    "previous": old_value,
                    "current": value,
                    "change": value - old_value
                }

    else:
        changes = {
            "message": "Initial monitoring baseline created"
        }

    from datetime import datetime

    monitoring_record = {
        "timestamp": datetime.now().isoformat(),
        "metrics": current_metrics,
        "changes": changes
    }

    if dataset_id not in monitoring_history:
        monitoring_history[dataset_id] = []

    monitoring_history[dataset_id].append(monitoring_record)

    return {
        "message": "Dataset monitoring completed",
        "dataset_id": dataset_id,
        "current_metrics": current_metrics,
        "changes_detected": bool(previous and changes),
        "changes": changes,
        "monitoring_status": "Active"
    }


@app.get("/monitor/{dataset_id}/history")
async def get_monitoring_history(dataset_id: str):

    if dataset_id not in datasets:
        raise HTTPException(404, "Dataset not found")

    history = monitoring_history.get(dataset_id, [])

    return {
        "dataset_id": dataset_id,
        "total_checks": len(history),
        "monitoring_history": history
    }
@app.get("/quality-score/{dataset_id}")
async def calculate_quality_score(dataset_id: str):
    if dataset_id not in datasets:
        raise HTTPException(status_code=404, detail="Dataset not found")

    df = datasets[dataset_id]

    total_cells = max(df.shape[0] * df.shape[1], 1)
    total_rows = max(len(df), 1)

    missing_values = int(df.isnull().sum().sum())
    duplicate_rows = int(df.duplicated().sum())

    blank_values = 0
    for column in df.select_dtypes(include=["object", "string"]).columns:
        blank_values += int(
            df[column].astype("string").str.strip().eq("").sum()
        )

    missing_ratio = missing_values / total_cells
    duplicate_ratio = duplicate_rows / total_rows
    blank_ratio = blank_values / total_cells

    score = 100 - (
        missing_ratio * 40
        + duplicate_ratio * 25
        + blank_ratio * 20
    )

    score = round(max(0, min(100, score)), 2)

    if score >= 90:
        grade = "Excellent"
    elif score >= 75:
        grade = "Good"
    elif score >= 50:
        grade = "Fair"
    else:
        grade = "Poor"

    return {
        "dataset_id": dataset_id,
        "quality_score": score,
        "grade": grade,
        "total_rows": len(df),
        "total_columns": len(df.columns),
        "missing_values": missing_values,
        "duplicate_rows": duplicate_rows,
        "blank_values": blank_values,
        "quality_status": "Analysis completed"
    }


@app.get("/consistency/{dataset_id}")
async def check_data_consistency(dataset_id: str):

    if dataset_id not in datasets:
        raise HTTPException(status_code=404, detail="Dataset not found")

    df = datasets[dataset_id]
    results = []

    for column in df.select_dtypes(include=["object", "string"]).columns:
        series = df[column].dropna().astype(str)

        whitespace_count = int(
            series.ne(series.str.strip()).sum()
        )

        normalized = series.str.strip()
        case_variants = {}
        for value in normalized.unique():
            key = value.casefold()
            case_variants.setdefault(key, set()).add(value)

        casing_groups = [
            sorted(list(values))
            for values in case_variants.values()
            if len(values) > 1
        ]

        numeric_values = pd.to_numeric(series, errors="coerce")
        numeric_count = int(numeric_values.notna().sum())

        mixed_type_count = 0
        if 0 < numeric_count < len(series):
            mixed_type_count = len(series) - numeric_count

        issues = []

        if whitespace_count:
            issues.append({
                "type": "Whitespace inconsistency",
                "count": whitespace_count
            })

        if casing_groups:
            issues.append({
                "type": "Inconsistent letter casing",
                "groups": casing_groups[:10]
            })

        if mixed_type_count:
            issues.append({
                "type": "Mixed numeric and text values",
                "count": mixed_type_count
            })

        if issues:
            results.append({
                "column": column,
                "issues": issues
            })

    return {
        "dataset_id": dataset_id,
        "consistency_status": "Analysis completed",
        "columns_checked": len(df.select_dtypes(include=["object", "string"]).columns),
        "columns_with_issues": len(results),
        "consistency_results": results
    }


@app.post("/transform/{dataset_id}")
async def transform_dataset(dataset_id: str):
    if dataset_id not in datasets:
        raise HTTPException(status_code=404, detail="Dataset not found")

    df = datasets[dataset_id].copy()
    transformations = []

    for column in df.select_dtypes(include=["object", "string"]).columns:
        original = df[column].copy()

        df[column] = df[column].apply(
            lambda value: value.strip() if isinstance(value, str) else value
        )

        if not original.equals(df[column]):
            transformations.append({
                "column": column,
                "transformation": "Whitespace removal"
            })

    for column in df.select_dtypes(include=["object", "string"]).columns:
        converted = pd.to_numeric(df[column], errors="coerce")
        non_null_original = df[column].notna().sum()

        if non_null_original > 0 and converted.notna().sum() == non_null_original:
            df[column] = converted
            transformations.append({
                "column": column,
                "transformation": "Numeric type conversion"
            })

    datasets[dataset_id] = df

    return {
        "message": "Smart transformation completed",
        "dataset_id": dataset_id,
        "transformations_applied": len(transformations),
        "details": transformations,
        "rows": len(df),
        "columns": len(df.columns)
    }


@app.get("/duplicate-intelligence/{dataset_id}")
async def duplicate_intelligence(dataset_id: str):

    if dataset_id not in datasets:
        raise HTTPException(status_code=404, detail="Dataset not found")

    df = datasets[dataset_id]

    duplicate_mask = df.duplicated(keep=False)
    duplicate_df = df[duplicate_mask]

    duplicate_records = []

    for index, row in duplicate_df.iterrows():
        record = {}
        for column, value in row.items():
            if pd.isna(value):
                record[column] = None
            elif isinstance(value, np.generic):
                record[column] = value.item()
            else:
                record[column] = value

        duplicate_records.append({
            "row_number": int(index) + 2,
            "record": record
        })

    return {
        "dataset_id": dataset_id,
        "total_rows": len(df),
        "duplicate_rows": int(df.duplicated().sum()),
        "records_in_duplicate_groups": len(duplicate_df),
        "unique_rows": int(len(df) - df.duplicated().sum()),
        "duplicate_records": duplicate_records,
        "status": "Duplicate analysis completed"
    }


@app.get("/column-insights/{dataset_id}")
async def column_insights(dataset_id: str):

    if dataset_id not in datasets:
        raise HTTPException(status_code=404, detail="Dataset not found")

    df = datasets[dataset_id]
    insights = {}

    for column in df.columns:
        series = df[column]
        non_null = series.dropna()

        column_info = {
            "data_type": str(series.dtype),
            "total_values": int(len(series)),
            "missing_values": int(series.isnull().sum()),
            "unique_values": int(series.nunique()),
            "completeness_percentage": round(
                (len(non_null) / max(len(series), 1)) * 100, 2
            )
        }

        if pd.api.types.is_numeric_dtype(series):
            column_info["numerical_insights"] = {
                "mean": float(series.mean()) if pd.notna(series.mean()) else None,
                "median": float(series.median()) if pd.notna(series.median()) else None,
                "minimum": float(series.min()) if pd.notna(series.min()) else None,
                "maximum": float(series.max()) if pd.notna(series.max()) else None,
                "standard_deviation": float(series.std()) if pd.notna(series.std()) else None
            }
        else:
            top_values = non_null.astype(str).value_counts().head(5)
            column_info["top_values"] = {
                str(key): int(value)
                for key, value in top_values.items()
            }

        insights[column] = column_info

    return {
        "dataset_id": dataset_id,
        "total_columns_analyzed": len(df.columns),
        "column_insights": insights,
        "status": "Column intelligence analysis completed"
    }


@app.get("/compare/{dataset_id_1}/{dataset_id_2}")
async def compare_datasets(dataset_id_1: str, dataset_id_2: str):

    if dataset_id_1 not in datasets:
        raise HTTPException(404, detail="First dataset not found")

    if dataset_id_2 not in datasets:
        raise HTTPException(404, detail="Second dataset not found")

    from collections import Counter

    df1 = datasets[dataset_id_1].copy()
    df2 = datasets[dataset_id_2].copy()

    columns1 = set(df1.columns)
    columns2 = set(df2.columns)

    common_columns = sorted(list(columns1 & columns2))
    added_columns = sorted(list(columns2 - columns1))
    removed_columns = sorted(list(columns1 - columns2))

    def get_row_counts(df):
        if not common_columns:
            return Counter()

        normalized = df[common_columns].astype("string").fillna(
            "__DATAPILOT_NULL__"
        )

        return Counter(
            tuple(row)
            for row in normalized.itertuples(index=False, name=None)
        )

    records1 = get_row_counts(df1)
    records2 = get_row_counts(df2)

    added_records = records2 - records1
    removed_records = records1 - records2

    def format_records(counter, df):
        results = []

        for row, count in counter.items():
            results.append({
                "record": dict(zip(common_columns, row)),
                "occurrences": count
            })

        return results[:100]

    return {
        "message": "Dataset comparison completed",
        "first_dataset": dataset_id_1,
        "second_dataset": dataset_id_2,
        "comparison": {
            "first_dataset_rows": len(df1),
            "second_dataset_rows": len(df2),
            "first_dataset_columns": len(df1.columns),
            "second_dataset_columns": len(df2.columns),
            "common_columns": common_columns,
            "added_columns": added_columns,
            "removed_columns": removed_columns,
            "added_records_count": sum(added_records.values()),
            "removed_records_count": sum(removed_records.values()),
            "added_records": format_records(added_records, df2),
            "removed_records": format_records(removed_records, df1)
        },
        "status": "Comparison successful"
    }



# ==========================================
# DATAPILOT AI - PDF QUALITY REPORT
# ==========================================

@app.get("/quality-report/{dataset_id}")
async def generate_quality_report(dataset_id: str):

    import tempfile
    from reportlab.lib.pagesizes import A4
    from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.lib import colors

    if dataset_id not in datasets:
        raise HTTPException(status_code=404, detail="Dataset not found")

    df = datasets[dataset_id]

    total_cells = max(df.shape[0] * df.shape[1], 1)
    missing = int(df.isnull().sum().sum())
    duplicates = int(df.duplicated().sum())
    blank = int(
        df.select_dtypes(include=["object", "string"])
        .apply(lambda col: col.astype(str).str.strip().eq("").sum())
        .sum()
    )

    score = 100 - (
        (missing / total_cells * 40) +
        (duplicates / max(len(df), 1) * 25) +
        (blank / total_cells * 20)
    )

    score = round(max(0, min(100, score)), 2)

    if score >= 90:
        grade = "Excellent"
    elif score >= 75:
        grade = "Good"
    elif score >= 50:
        grade = "Fair"
    else:
        grade = "Poor"

    temp = tempfile.NamedTemporaryFile(delete=False, suffix=".pdf")
    temp_path = temp.name
    temp.close()

    styles = getSampleStyleSheet()
    document = SimpleDocTemplate(temp_path, pagesize=A4)

    elements = [
        Paragraph("DataPilot AI", styles["Title"]),
        Paragraph("Dataset Quality Intelligence Report", styles["Heading2"]),
        Spacer(1, 20),
        Paragraph(f"Dataset ID: {dataset_id}", styles["Normal"]),
        Paragraph(f"Total Rows: {len(df)}", styles["Normal"]),
        Paragraph(f"Total Columns: {len(df.columns)}", styles["Normal"]),
        Paragraph(f"Quality Score: {score}/100", styles["Heading2"]),
        Paragraph(f"Quality Grade: {grade}", styles["Normal"]),
        Spacer(1, 20)
    ]

    table_data = [
        ["Quality Metric", "Result"],
        ["Missing Values", str(missing)],
        ["Duplicate Rows", str(duplicates)],
        ["Blank Values", str(blank)],
        ["Total Records", str(len(df))],
        ["Total Columns", str(len(df.columns))]
    ]

    table = Table(table_data, hAlign="LEFT")
    table.setStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#243B53")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
        ("PADDING", (0, 0), (-1, -1), 8)
    ])

    elements.append(table)
    elements.append(Spacer(1, 20))
    elements.append(Paragraph("Column Details", styles["Heading2"]))

    for column in df.columns:
        elements.append(
            Paragraph(
                f"{column}: {df[column].dtype} | "
                f"Unique Values: {df[column].nunique()}",
                styles["Normal"]
            )
        )
        elements.append(Spacer(1, 5))

    document.build(elements)

    return FileResponse(
        temp_path,
        media_type="application/pdf",
        filename=f"DataPilot_Quality_Report_{dataset_id}.pdf",
        background=None
    )

