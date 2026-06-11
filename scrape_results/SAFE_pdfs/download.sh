#!/bin/bash
BASE="https://safetech.ro/wp-content/uploads"
DL="${1:-.}"

download() {
  local path="$1"
  local fname=$(basename "$path")
  echo "Downloading $fname..."
  curl -sL -o "$fname" "${BASE}/${path}" && echo "  OK" || echo "  FAILED"
}

# Q1 2026
download "2026/05/SAFE_20260525143048_EN-SAFE-Q1-2026-Report.pdf"
# FY 2025 Annual
download "2026/03/SAFE_20260324182848_SAFE-EN-2025-Annual-Report.pdf"
# FY 2025 Preliminary
download "2026/02/SAFE_20260223153557_EN-SAFE-Preliminary-Report-24-02-2026.pdf"
# Q3 2025
download "2025/11/SAFE_20251107151342_EN-SAFE-Q3-2025-10-11-2025.pdf"
# H1 2025
download "2025/09/SAFE_20250901143916_EN-SAFE-H1-2025.pdf"
# Q1 2025
download "2025/05/SAFE_20250512213439_EN-SAFE-Q1-2025.pdf"
# FY 2024 Annual
download "2025/04/SAFE_20250425105301_EN-SAFE-2024-Annual-Report.pdf"
# FY 2024 Preliminary
download "2025/02/SAFE_20250221151315_EN-SAFE-Preliminary-2024-Final.pdf"
# Q3 2024
download "2024/11/SAFE_20241112104220_EN-SAFE-Q3-2023-13-11-2024.pdf"
# H1 2024
download "2024/09/EN-SAFE-H1-2024.pdf"
# Q1 2024
download "2024/05/SAFE_20240510182928_EN-SAFE-Q1-2024.pdf"
# FY 2023 Annual
download "2024/04/SAFE_20240418185858_EN-SAFE-Annual-Report-2023.pdf"
# FY 2023 Preliminary
download "2024/02/SAFE_20240226172656_EN-SAFE-Preliminary-results-2023-27022024.pdf"
# Q3 2023
download "2023/11/SAFE_20231106183849_EN-SAFE-Q3-2023-07-11-2023.pdf"
# H1 2023
download "2023/08/SAFE_20230821221610_SAFE-H1-2023-EN.pdf"
# Q1 2023
download "2023/08/Q1-2023-Report-SAFE-.pdf"
# FY 2022 Annual
download "2023/08/SAFE_20230424211026_EN-SAFE-Annual-Report-2022-250423-VF.pdf"
# FY 2022 Preliminary
download "2023/08/SAFE_20230222222816_EN-SAFE-Report-Preliminary-results-2022-230223.pdf"
# T3 2022
download "2023/08/EN-SAFE-T3-2022.pdf"
# H1 2022
download "2023/08/SAFE_20220902144057_EN-SAFE-H1-2022.pdf"
# Q1 2022
download "2023/08/EN-SAFE-Q1-2022.pdf"
# FY 2021 Annual
download "2023/08/SAFE_20220418194639_EN-SAFE-Annual-Report-2021.pdf"
# FY 2021 Preliminary
download "2023/08/SAFE_20220218191231_EN-SAFE-2021-Preliminary.pdf"
# Q3 2021
download "2023/08/SAFE_20211107140550_EN-SAFE-Q3-2021.pdf"
# H1 2021
download "2023/08/EN-SAFE-H1-2021.pdf"
# FY 2020 Annual
download "2023/08/EN-SAFE-Raport-Annual-2020.pdf"

# XLSX files
download "2025/12/SAFE-T3-2025.xlsx"
download "2025/09/SAFE-H1-2025.xlsx"
download "2025/06/SAFE-Q1-2025.xlsx"
download "2025/06/SAFE-2024-Annual.xlsx"
download "2024/11/SAFE-Q3-2024.xlsx"
download "2024/11/SAFE-H1-2024.xlsx"
download "2024/11/SAFE-Q1-2024.xlsx"
download "2024/11/SAFE-2023-Annual.xlsx"
download "2023/10/SAFE-2022-results-EN_excel.xlsx"
download "2023/08/H1_2022_results_excel_EN.xlsx"
download "2023/10/SAFE-2021-results-EN_excel.xlsx"
download "2023/10/SAFE-2020-results-EN_excel.xlsx"

echo "=== DONE ==="
