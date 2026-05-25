# TLL Sell-Through Report — Daily Automation

## What this routine does
Runs daily at 6 AM IST. Pulls live sales + inventory data from the GBL database,
computes sell-through metrics for 454 TLL apparel SKUs, and writes the complete
ST report to Google Sheets.

## Steps

1. Install Python dependencies:
   ```
   pip install gspread google-auth psycopg2-binary
   ```

2. Run the report script:
   ```
   python tll_st_report.py
   ```

3. Verify the output:
   - Open https://docs.google.com/spreadsheets/d/1SfpTsKavdC9LF6oylX1uBuNRUVHAJGk1Rpzn57qqd3E
   - Confirm "ST Report" tab has today's data
   - Confirm "Weekly Trend" tab is updated
   - Print summary: total TY units, total inventory, avg sell-through %

4. If any error occurs:
   - Print the full error traceback
   - Check DB connectivity first (try a simple SELECT 1)
   - Check Google Sheets auth (verify GOOGLE_SA_JSON env var is valid JSON)
   - Retry once after 60 seconds
   - If still failing, stop and report the error clearly

## Success criteria
- "ST Report" tab in the Google Sheet has been updated today
- Row count matches ~454 styles (±5 for new additions)
- No #ERROR or empty cells in the Sell Thru, ROS, WOS columns for active styles
- Print final line: "✅ Done! [N] styles written, TY total: [X] units"
