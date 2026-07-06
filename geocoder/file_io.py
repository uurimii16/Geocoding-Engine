from pathlib import Path
from typing import List, Tuple

import pandas as pd

from .exceptions import FileFormatError
from .models import AddressRecord, GeoResult


def read_input(file_path: str, address_column: str) -> Tuple[pd.DataFrame, List[AddressRecord]]:
    """
    Read input file (xlsx or csv) and extract address records.
    Returns the original DataFrame and a list of AddressRecord objects.
    """
    path = Path(file_path)
    if not path.exists():
        raise FileFormatError(f"입력 파일을 찾을 수 없습니다: {file_path}")

    ext = path.suffix.lower()
    if ext == ".xlsx":
        df = pd.read_excel(file_path, engine="openpyxl")
    elif ext == ".csv":
        try:
            df = pd.read_csv(file_path, encoding="utf-8")
        except UnicodeDecodeError:
            df = pd.read_csv(file_path, encoding="cp949")
    else:
        raise FileFormatError(
            f"지원하지 않는 파일 형식입니다: {ext} (.xlsx 또는 .csv만 지원)"
        )

    if address_column not in df.columns:
        available = ", ".join(df.columns.tolist())
        raise FileFormatError(
            f"'{address_column}' 컬럼을 찾을 수 없습니다. "
            f"사용 가능한 컬럼: {available}"
        )

    records = []
    for idx, row in df.iterrows():
        addr = str(row[address_column]).strip()
        if addr and addr.lower() != "nan":
            records.append(AddressRecord(row_index=idx, original_address=addr))

    return df, records


def write_output(
    df: pd.DataFrame,
    records: List[AddressRecord],
    output_path: str,
    include_status: bool = True,
):
    """Write results back to a file, adding lat/lng/status columns."""
    df["위도(latitude)"] = None
    df["경도(longitude)"] = None
    df["매칭된_장소명"] = None
    df["매칭된_주소"] = None
    if include_status:
        df["지오코딩_상태"] = None
        df["정규화된_검색어"] = None

    for record in records:
        r = record.result
        if r:
            df.at[record.row_index, "위도(latitude)"] = r.latitude
            df.at[record.row_index, "경도(longitude)"] = r.longitude
            df.at[record.row_index, "매칭된_장소명"] = r.matched_place_name
            df.at[record.row_index, "매칭된_주소"] = r.matched_address
            if include_status:
                df.at[record.row_index, "지오코딩_상태"] = r.status.value
                df.at[record.row_index, "정규화된_검색어"] = r.normalized_query

    path = Path(output_path)
    ext = path.suffix.lower()
    if ext == ".csv":
        df.to_csv(output_path, index=False, encoding="utf-8-sig")
    else:
        df.to_excel(output_path, index=False, engine="openpyxl")
        _autofit_excel_columns(output_path)

    return output_path


def _autofit_excel_columns(file_path: str):
    """Adjust Excel column widths to fit content."""
    from openpyxl import load_workbook

    wb = load_workbook(file_path)
    ws = wb.active

    for col in ws.columns:
        max_len = 0
        col_letter = col[0].column_letter
        for cell in col:
            val = str(cell.value) if cell.value is not None else ""
            # 한글은 약 2배 폭 차지
            char_len = sum(2 if ord(c) > 127 else 1 for c in val)
            max_len = max(max_len, char_len)
        ws.column_dimensions[col_letter].width = min(max_len + 3, 60)

    wb.save(file_path)
