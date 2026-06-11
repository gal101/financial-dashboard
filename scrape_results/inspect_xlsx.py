import openpyxl

def inspect_xlsx(fname):
    wb = openpyxl.load_workbook(f"/financial-dashboard/scrape_results/SAFE_pdfs/{fname}", data_only=True)
    print(f"\n=== {fname} === Sheets: {wb.sheetnames}")
    
    pnl = None
    for sn in wb.sheetnames:
        if 'P&L' in sn or 'profit' in sn.lower() or 'conso' in sn.lower():
            pnl = wb[sn]
            break
    if pnl is None:
        pnl = wb[wb.sheetnames[0]]
    
    print(f"Sheet: {pnl.title}, rows={pnl.max_row}, cols={pnl.max_column}")
    
    for row_idx in range(min(8, pnl.max_row)):
        vals = []
        for col_idx in range(min(8, pnl.max_column)):
            v = pnl.cell(row=row_idx+1, column=col_idx+1).value
            if v is not None:
                vals.append(f"[C{col_idx}]={repr(v)}")
        if vals:
            print(f"  R{row_idx+1}: {' | '.join(vals)}")
    
    for row in pnl.iter_rows(min_row=1, max_row=min(60, pnl.max_row), values_only=True):
        r0 = str(row[0] or '').strip().lower() if row[0] else ''
        r1 = str(row[1] or '').strip().lower() if len(row) > 1 and row[1] else ''
        
        is_turnover = 'cifra de afaceri' in r0 or r1 == 'turnover'
        is_net = ('rezultat net' in r0 or 'net result' in r1 or 
                  ('net profit' in r1) or 'overall result' in r1)
        
        if is_turnover or is_net:
            label = "TURNOVER" if is_turnover else "NET INCOME"
            vals = [f"C{i}={v}" for i, v in enumerate(row) if v is not None][:7]
            print(f"  {label}: {' | '.join(vals)}")

for f in ["SAFE-Q1-2024.xlsx", "SAFE-H1-2024.xlsx", "SAFE-Q3-2024.xlsx", 
          "SAFE-2024-Annual.xlsx", "SAFE-Q1-2025.xlsx", "SAFE-H1-2025.xlsx",
          "SAFE-T3-2025.xlsx", "SAFE-2023-Annual.xlsx"]:
    inspect_xlsx(f)
