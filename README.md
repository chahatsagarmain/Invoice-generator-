# Invoice Generator (Streamlit + MongoDB + PDF + Email)

Single-file Streamlit app to create invoices, save to MongoDB, generate a PDF, and email it as an attachment.

## Setup

1. Create and activate a virtualenv (recommended):
   ```bash
   python -m venv .venv
   source .venv/bin/activate
   ```
2. Install dependencies:
   ```bash
   pip install -r requirements.txt
   ```
3. Create a `.env` file with:
   ```ini
   MONGO_URI=<your mongo connection string>
   MONGO_DB=invoices_db  # optional; defaults to invoices_db
   SMTP_SERVER=<smtp host>
   SMTP_PORT=587
   SMTP_USER=<from email>
   SMTP_PASS=<smtp/app password>
   ```

## Run

```bash
streamlit run main.py
# or if streamlit isn't on PATH
python -m streamlit run main.py
```

## Notes
- For Gmail, use an App Password (with 2FA enabled) instead of your main password.
- If Mongo is not configured, you can still generate and download PDFs; DB list/send features will be disabled.
- The app uses `st.session_state["items"]` to hold line items. Avoid naming conflicts with dict methods like `items()` by using bracket access.
- Line-item inputs are cleared after adding an item via a small `clear_item_fields` flag and a `st.rerun()`.

## Troubleshooting
- `streamlit: command not found`: activate your virtualenv or install with `pip install -r requirements.txt`.
- `StreamlitAPIException: ... can't be used in an st.form()`: only `st.form_submit_button()` is allowed inside forms. This app renders Add/Remove item buttons outside the form.
- `StreamlitAPIException: st.session_state.<key> cannot be modified after the widget is instantiated`: we clear widget values on the next run before widgets render. If you modify keys manually, do it before the widget is created or use a rerun flag.
