"""
Helpers for the files opened with a spreadsheet software
"""

from io import BytesIO

import xlsxwriter

# A cell starting with one of these characters may be read as a formula
FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


def escape_csv_formula(text: str) -> str:
    """
    Prevent a spreadsheet software from running a text as a formula.

    All texts written by users should be escaped before being added to a csv.
    Numbers should not be: a negative number would become a text.
    """
    if text.startswith(FORMULA_PREFIXES):
        return f"'{text}"
    return text


def create_excel_workbook(output: BytesIO) -> xlsxwriter.Workbook:
    """
    Create a workbook that writes all texts as texts.

    By default, xlsxwriter converts a text starting with `=` to a formula, and an url to a link.
    """
    return xlsxwriter.Workbook(
        output,
        {"strings_to_formulas": False, "strings_to_urls": False},
    )
