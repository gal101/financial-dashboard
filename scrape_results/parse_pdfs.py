import fitz
import re
import os

PDF_DIR = "/financial-dashboard/scrape_results/SAFE_pdfs"

def parse_number(val):
    if val is None:
        return None
    if isinstance(val, (int, float)):
        if isinstance(val, float) and val != val:
            return None
        return float(val)
    if isinstance(val, str):
        val = val.strip()
        is_neg = False
        if val.startswith('(') and val.endswith(')'):
            val = val[1:-1]
            is_neg = True
        if val.startswith('-'):
            is_neg = True
            val = val[1:]
        val = val.replace(' ', '').replace(',', '')
        if '.' in val:
            parts = val.split('.')
            if len(parts) == 2 and len(parts[1]) == 3:
                try:
                    int(parts[0] + parts[1])
                    val = parts[0] + parts[1]
                except:
                    pass
        try:
            result = float(val)
        except ValueError:
            return None
        return -result if is_neg else result
    return None

def parse_pdf(fname, label=""):
    path = os.path.join(PDF_DIR, fname)
    if not os.path.exists(path):
        print(f"MISSING: {fname}")
        return None
    
    doc = fitz.open(path)
    full_text = ""
    for page in doc:
        full_text += page.get_text() + "\n"
    
    print(f"\n=== {fname} ({label}) === Pages: {len(doc)}, chars: {len(full_text)}")
    
    # Try table extraction first
    turnover = None
    net_income = None
    
    for page in doc:
        tables = page.find_tables()
        for table in tables:
            data = table.extract()
            for row in data:
                row_text = ' '.join([str(c).lower() for c in row if c])
                cells = [c for c in row if c]
                
                if not turnover and ('turnover' in row_text or 'cifra de afaceri' in row_text):
                    for cell in cells:
                        val = parse_number(cell)
                        if val and 100000 < val < 200000000:
                            turnover = val
                            break
                
                if not net_income and ('net result' in row_text or 'rezultat net' in row_text or 
                                        'net profit' in row_text):
                    for cell in cells:
                        val = parse_number(cell)
                        if val and 1000 < abs(val) < 50000000:
                            net_income = val
                            break
    
    # Fallback: line-by-line
    if turnover is None or net_income is None:
        lines = full_text.split('\n')
        for i, line in enumerate(lines):
            lower = line.strip().lower()
            
            if turnover is None and ('turnover' in lower or 'cifra de afaceri' in lower):
                for offset in range(4):
                    idx = i + offset
                    if idx < len(lines):
                        nums = re.findall(r'[\d]+[,\d]*\.?\d{0,3}', lines[idx])
                        for n in nums:
                            val = parse_number(n)
                            if val and 100000 < val < 200000000:
                                turnover = val
                                break
                    if turnover:
                        break
            
            if net_income is None:
                if ('net result' in lower or 'rezultat net' in lower or
                    'net profit' in lower or 'profit net' in lower):
                    for offset in range(4):
                        idx = i + offset
                        if idx < len(lines):
                            nums = re.findall(r'[\d]+[,\d]*\.?\d{0,3}', lines[idx])
                            for n in nums:
                                val = parse_number(n)
                                if val and 1000 < abs(val) < 50000000:
                                    net_income = val
                                    break
                        if net_income:
                            break
    
    print(f"  Turnover: {turnover}, Net Income: {net_income}")
    
    # Print relevant lines for debugging
    if turnover is None or net_income is None:
        for i, line in enumerate(lines):
            lower = line.strip().lower()
            if any(kw in lower for kw in ['turnover', 'cifra de afaceri', 'net result', 
                                           'rezultat net', 'net profit', 'profit net',
                                           'profit for the period', 'profit/(loss)']):
                # Show surrounding context
                for j in range(max(0,i-1), min(len(lines), i+3)):
                    print(f"  L{j}: {lines[j].strip()[:120]}")
                print()
    
    doc.close()
    return {'Turnover': turnover, 'Net Income': net_income}

# Parse key PDFs
parse_pdf("SAFE-Q1-2026.pdf", "Q1 2026")
parse_pdf("SAFE-FY-2025.pdf", "FY 2025 Annual")
parse_pdf("SAFE-FY-2022.pdf", "FY 2022")
parse_pdf("SAFE-FY-2021.pdf", "FY 2021")
parse_pdf("Q1-2023-Report-SAFE-.pdf", "Q1 2023")  # old copy
