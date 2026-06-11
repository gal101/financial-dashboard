#!/usr/bin/env python3
"""Parse SAFE PDF reports to extract Revenue and Net Income."""

import fitz
import json
import re
import sys
import os

PDF_DIR = "/financial-dashboard/scrape_results/SAFE_pdfs"

def extract_text_from_pdf(filepath):
    """Extract all text from a PDF."""
    doc = fitz.open(filepath)
    full_text = []
    for page_num, page in enumerate(doc):
        text = page.get_text()
        full_text.append(f"--- PAGE {page_num+1} ---\n{text}")
    doc.close()
    return "\n".join(full_text)

def find_revenue_and_ni(text):
    """Find revenue and net income from the income statement text."""
    revenue = None
    net_income = None
    
    lines = text.split('\n')
    
    # Strategy: look for the income statement table
    # Romanian labels in SAFE reports
    revenue_keywords_ro = [
        "Venituri din exploatare", "Venituri totale", "Venituri din contractele",
        "Total venituri", "Total revenue", "Operating revenue", "Revenue",
        "Venituri", "Cifra de afaceri"
    ]
    
    ni_keywords_ro = [
        "Rezultat net", "Profit net", "Profit for the period", "Net profit",
        "Net income", "Rezultatul net al exercițiului financiar",
        "Profitul net al perioadei", "Rezultatul perioadei"
    ]
    
    # Try to find revenue
    for i, line in enumerate(lines):
        line_stripped = line.strip()
        
        # Check for revenue
        for kw in revenue_keywords_ro:
            if kw.lower() in line_stripped.lower():
                # Look for numbers on same line or next lines
                # SAFE reports typically have numbers after the label
                # Try to extract all numbers from this and next few lines
                for offset in range(5):
                    if i + offset < len(lines):
                        candidate = lines[i + offset].strip()
                        # Look for large numbers (thousands+)
                        nums = re.findall(r'[\d,]+(?:\s*\d{3})*[\d,]+', candidate)
                        for n in nums:
                            cleaned = n.replace(',', '').replace(' ', '')
                            try:
                                val = int(cleaned)
                                if val > 1000:  # Revenue should be in millions
                                    if revenue is None or abs(val - revenue) > 100000:
                                        # Check it's not in a different section
                                        if offset < 3:
                                            revenue = val
                                            break
                            except:
                                pass
                    if revenue:
                        break
                if revenue:
                    break
        
        # Check for net income
        for kw in ni_keywords_ro:
            if kw.lower() in line_stripped.lower():
                for offset in range(5):
                    if i + offset < len(lines):
                        candidate = lines[i + offset].strip()
                        nums = re.findall(r'-?[\d,]+(?:\s*\d{3})*[\d,]+', candidate)
                        for n in nums:
                            cleaned = n.replace(',', '').replace(' ', '')
                            try:
                                val = int(cleaned)
                                if abs(val) > 100:  # NI should be significant
                                    if net_income is None:
                                        net_income = val
                                        break
                            except:
                                pass
                    if net_income:
                        break
                if net_income:
                    break
    
    return revenue, net_income

def parse_safe_report(filepath):
    """Parse a SAFE report and extract key financials."""
    text = extract_text_from_pdf(filepath)
    rev, ni = find_revenue_and_ni(text)
    
    # For debugging, print the first page to understand layout
    first_page = text.split("--- PAGE 1 ---")[1].split("--- PAGE 2 ---")[0] if "--- PAGE 1 ---" in text else text[:2000]
    
    return {
        "file": os.path.basename(filepath),
        "revenue": rev,
        "net_income": ni,
        "first_page_preview": first_page[:1000]
    }

def main():
    pdfs = sorted([f for f in os.listdir(PDF_DIR) if f.endswith('.pdf')])
    results = {}
    
    for pdf in pdfs:
        filepath = os.path.join(PDF_DIR, pdf)
        print(f"\n{'='*60}")
        print(f"Parsing: {pdf}")
        result = parse_safe_report(filepath)
        print(f"  Revenue: {result['revenue']}")
        print(f"  Net Income: {result['net_income']}")
        results[pdf] = result
    
    print("\n\n=== SUMMARY ===")
    for pdf, r in results.items():
        print(f"{pdf}: Rev={r['revenue']}, NI={r['net_income']}")

if __name__ == "__main__":
    main()
