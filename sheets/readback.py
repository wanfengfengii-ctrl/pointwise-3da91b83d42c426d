from sheets.register import find_sheet
from workshop_db import NotFound


def read_sheet(db, number):
    sheet = find_sheet(db, number)
    if sheet is None:
        raise NotFound(f'找不到挂装图 {number}')
    return sheet
