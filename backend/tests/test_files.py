import pytest
from openpyxl import Workbook

from app.importing.columns import find_header, headers, suggest
from app.importing.reader import UnreadableFile, read_file

from .workbooks import chart, save, trial_balance


def guess(rows, kind="trial_balance"):
    header = find_header(rows, kind)
    return header, *suggest(kind, headers(rows, *header), rows[header[0] - 1 + header[1] :])


def test_merged_two_row_arabic_header():
    sheet = read_file("tb.xlsx", trial_balance())[0]
    header, mapping, unclear = guess(sheet.rows)
    assert header == (4, 2) and not unclear
    assert mapping == {
        "code": 0, "name": 1, "opening_debit": 2, "opening_credit": 3, "movement_debit": 4, "movement_credit": 5,
        "closing_debit": 6, "closing_credit": 7,
    }  # fmt: skip
    assert sheet.rows[5][0] == "1101" and sheet.rows[5][5] == "322150.25"


def test_english_and_ambiguous_headers():
    assert guess([["Account Code", "Account Name", "Debit", "Credit"], ["1", "a", "1", ""]]) == (
        (1, 1), {"code": 0, "name": 1, "closing_debit": 2, "closing_credit": 3}, ["closing_debit", "closing_credit"],
    )  # fmt: skip
    _, m, unclear = guess([["Code", "Account", "Initial Balance", "Debit", "Credit", "End Balance"], ["1", "a", "1", "2", "2", "1"]])
    assert m == {"code": 0, "name": 1, "opening_balance": 2, "movement_debit": 3, "movement_credit": 4, "closing_balance": 5}
    assert unclear == ["movement_debit", "movement_credit"]


def test_odoo_header_with_a_blank_row_and_two_balance_columns():
    rows = [
        ["", "", "Initial Balance", "01/01/2026 - 30/06/2026", "", "End Balance", ""], [""] * 7,
        ["Code", "Account Name", "Balance", "Debit", "Credit", "Balance", "Annotations"],
        ["1101", "Till", "5", "3", "2", "6", ""], ["", "Total", "0", "3", "3", "0", ""],
    ]  # fmt: skip
    wanted = {"code": 0, "name": 1, "opening_balance": 2, "movement_debit": 3, "movement_credit": 4, "closing_balance": 5}
    assert guess(rows) == ((1, 3), wanted, [])
    # without the upper row nothing says which balance is which: the order is assumed and the user is asked
    _, m, unclear = guess(rows[2:])
    assert m == wanted and {"opening_balance", "closing_balance"} <= set(unclear)


def test_chart_header():
    _, m, _ = guess(read_file("c.xlsx", chart())[0].rows, "chart_of_accounts")
    assert m == {"code": 0, "name_ar": 1, "type": 2, "parent_code": 3}


def test_codes_keep_leading_zeros_and_uncalculated_formulas_show():
    wb = Workbook()
    ws = wb.active
    ws.append([1101, "001102", "=1+1", 0.1 + 0.2, None])
    ws["A1"].number_format = "000000"
    assert read_file("x.xlsx", save(wb))[0].rows == [["001101", "001102", "=1+1", "0.3"]]


@pytest.mark.parametrize("encoding", ["utf-8", "utf-8-sig", "cp1256", "utf-16"])
def test_csv_encodings(encoding):
    text = 'رقم الحساب;اسم الحساب;مدين;دائن\n1101;الصندوق;"1,000.50";0\n'
    assert read_file("x.csv", text.encode(encoding))[0].rows[1] == ["1101", "الصندوق", "1,000.50", "0"]


@pytest.mark.parametrize(
    "name,content,code",
    [
        ("a.xls", b"\xd0\xcf\x11\xe0 broken", "file_unreadable"), ("a.pdf", b"x", "file_type_unsupported"), ("a.xlsx", b"nope", "file_unreadable"),
        ("a.csv", b"\n\n", "file_empty"), ("a.csv", b"a\x00\x01", "file_unreadable"), ("a.csv", b"a,b\n" * 200, "too_many_rows"),
    ],
)  # fmt: skip
def test_bad_files(name, content, code):
    with pytest.raises(UnreadableFile) as e:
        read_file(name, content, max_rows=100)
    assert e.value.code == code
