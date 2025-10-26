"""
Invoice Generator - Streamlit + MongoDB + PDF + Email
Single-file Streamlit app.

Requirements (pip):
streamlit
pymongo
fpdf
python-dotenv

Setup:
1. Install dependencies: pip install streamlit pymongo fpdf python-dotenv
2. Create a .env file with the following variables:
   MONGO_URI=<your mongo connection string>
   MONGO_DB=<database name> (optional; defaults to "invoices_db")
   SMTP_SERVER=<smtp host> (e.g. smtp.gmail.com)
   SMTP_PORT=<smtp port> (e.g. 587)
   SMTP_USER=<email address to send from>
   SMTP_PASS=<smtp password or app password>

Run:
streamlit run main.py

Note: For Gmail, enable App Passwords (if using 2FA). Avoid putting credentials in code; use environment variables.
"""

import streamlit as st
from pymongo import MongoClient
from fpdf import FPDF
from datetime import datetime
import io
import os
from dotenv import load_dotenv
import smtplib
from email.message import EmailMessage
from bson.objectid import ObjectId

load_dotenv()

# --- Configuration ---
MONGO_URI = os.getenv("MONGO_URI")
MONGO_DB = os.getenv("MONGO_DB", "invoices_db")
SMTP_SERVER = os.getenv("SMTP_SERVER")
SMTP_PORT = int(os.getenv("SMTP_PORT", 587))
SMTP_USER = os.getenv("SMTP_USER")
SMTP_PASS = os.getenv("SMTP_PASS")

# --- Database helpers ---
@st.cache_resource
def get_db():
    if not MONGO_URI:
        return None
    client = MongoClient(MONGO_URI)
    return client[MONGO_DB]


def save_invoice_to_db(invoice: dict):
    db = get_db()
    if db is None:
        return None
    invoices = db.invoices
    result = invoices.insert_one(invoice)
    return str(result.inserted_id)


def fetch_invoices(limit=50):
    db = get_db()
    if db is None:
        return []
    invoices = db.invoices
    docs = list(invoices.find().sort("created_at", -1).limit(limit))
    for d in docs:
        d["_id"] = str(d["_id"])
    return docs


def fetch_invoice_by_id(_id):
    db = get_db()
    if db is None:
        return None
    invoices = db.invoices
    try:
        doc = invoices.find_one({"_id": ObjectId(_id)})
        if doc:
            doc["_id"] = str(doc["_id"])
        return doc
    except Exception:
        return None

# --- PDF generation ---
class InvoicePDF(FPDF):
    def header(self):
        # Placeholder header; can be customized
        if hasattr(self, "company_name"):
            self.set_font("Arial", "B", 14)
            self.cell(0, 8, self.company_name, ln=True)
        self.ln(2)

    def footer(self):
        self.set_y(-15)
        self.set_font("Arial", "I", 8)
        self.cell(0, 10, f"Page {self.page_no()}", align="C")


def generate_invoice_pdf_bytes(invoice: dict) -> bytes:
    pdf = InvoicePDF()
    pdf.company_name = invoice.get("company_name", "")
    pdf.add_page()
    pdf.set_auto_page_break(auto=True, margin=15)

    # Company + Customer info
    pdf.set_font("Arial", "B", 12)
    pdf.cell(100, 8, invoice.get("company_name", ""))
    pdf.set_font("Arial", "", 10)
    pdf.cell(0, 8, f"Invoice #: {invoice.get('invoice_number', '')}", ln=True)

    pdf.set_font("Arial", "", 10)
    pdf.cell(100, 6, invoice.get("company_address", ""), ln=True)
    pdf.ln(4)

    pdf.set_font("Arial", "B", 11)
    pdf.cell(0, 6, "Bill To:", ln=True)
    pdf.set_font("Arial", "", 10)
    pdf.multi_cell(0, 6, invoice.get("customer_name", "") + "\n" + invoice.get("customer_email", "") + "\n" + invoice.get("customer_address", ""))
    pdf.ln(4)

    # Items table header
    pdf.set_font("Arial", "B", 10)
    pdf.cell(80, 8, "Description", border=1)
    pdf.cell(25, 8, "Qty", border=1)
    pdf.cell(30, 8, "Unit Price", border=1)
    pdf.cell(35, 8, "Amount", border=1, ln=True)

    pdf.set_font("Arial", "", 10)
    total = 0.0
    for it in invoice.get("items", []):
        desc = it.get("description", "")[:60]
        qty = float(it.get("qty", 0))
        rate = float(it.get("rate", 0))
        amt = qty * rate
        total += amt
        pdf.cell(80, 8, desc, border=1)
        pdf.cell(25, 8, str(qty), border=1)
        pdf.cell(30, 8, f"{rate:.2f}", border=1)
        pdf.cell(35, 8, f"{amt:.2f}", border=1, ln=True)

    pdf.ln(4)
    tax = float(invoice.get("tax", 0.0))
    discount = float(invoice.get("discount", 0.0))
    tax_amount = total * tax / 100.0
    final_total = total + tax_amount - discount

    pdf.cell(0, 6, f"Subtotal: {total:.2f}", ln=True)
    pdf.cell(0, 6, f"Tax ({tax}%): {tax_amount:.2f}", ln=True)
    pdf.cell(0, 6, f"Discount: {discount:.2f}", ln=True)
    pdf.set_font("Arial", "B", 12)
    pdf.cell(0, 8, f"Total: {final_total:.2f}", ln=True)

    # Optional notes
    if invoice.get("notes"):
        pdf.ln(6)
        pdf.set_font("Arial", "I", 9)
        pdf.multi_cell(0, 6, "Notes: " + invoice["notes"])

    bio = pdf.output(dest="S").encode("latin-1")
    return bio

# --- Email helper ---

def send_email_with_attachment(to_email: str, subject: str, body: str, attachment_bytes: bytes, attachment_filename: str):
    if not SMTP_SERVER or not SMTP_USER or not SMTP_PASS:
        raise RuntimeError("SMTP configuration missing. Set SMTP_SERVER, SMTP_PORT, SMTP_USER, SMTP_PASS in environment.")

    msg = EmailMessage()
    msg["From"] = SMTP_USER
    msg["To"] = to_email
    msg["Subject"] = subject
    msg.set_content(body)

    msg.add_attachment(attachment_bytes, maintype="application", subtype="pdf", filename=attachment_filename)

    with smtplib.SMTP(SMTP_SERVER, SMTP_PORT) as smtp:
        smtp.starttls()
        smtp.login(SMTP_USER, SMTP_PASS)
        smtp.send_message(msg)

# --- Streamlit UI ---

st.set_page_config(page_title="Invoice Generator", layout="wide")
st.title("Invoice Generator — Streamlit + MongoDB + PDF + Email")

if "items" not in st.session_state:
    st.session_state["items"] = []

# Sidebar navigation
mode = st.sidebar.selectbox("Mode", ["Create Invoice", "List & View", "Send Email"]) 

if mode == "Create Invoice":
    st.header("Create a new invoice")
    # If the previous run requested clearing the line-item inputs, do it BEFORE widgets are created
    if st.session_state.get("clear_item_fields"):
        # Set default values before widgets are instantiated to avoid StreamlitAPIException
        st.session_state["desc"] = ""
        st.session_state["qty"] = 1.0
        st.session_state["rate"] = 0.0
        del st.session_state["clear_item_fields"]
    # Line items UI (outside the form so we can use st.button for Add/Remove)
    st.subheader("Line items")
    with st.container():
        desc = st.text_input("Item description", key="desc")
        qty = st.number_input("Qty", min_value=0.0, value=1.0, format="%f", key="qty")
        rate = st.number_input("Rate", min_value=0.0, value=0.0, format="%f", key="rate")
        if st.button("Add item"):
            st.session_state["items"].append({"description": st.session_state["desc"], "qty": st.session_state["qty"], "rate": st.session_state["rate"]})
            # Request clearing fields on next run and rerun immediately
            st.session_state["clear_item_fields"] = True
            st.rerun()

    if st.session_state["items"]:
        st.write("Current items:")
        for i, it in enumerate(st.session_state["items"]):
            st.write(f"{i+1}. {it['description']} — qty: {it['qty']} — rate: {it['rate']}")
            if st.button(f"Remove #{i+1}", key=f"rm_{i}"):
                st.session_state["items"].pop(i)
                st.rerun()

    # Invoice form for company/customer/tax/notes and final submit
    with st.form("invoice_form"):
        col1, col2 = st.columns(2)
        with col1:
            company_name = st.text_input("Your Company Name", "Acme Corp")
            company_address = st.text_area("Company Address", "123, My Street\nCity, Country")
            invoice_number = st.text_input("Invoice Number", datetime.now().strftime("INV-%Y%m%d%H%M%S"))
            created_at = st.date_input("Invoice Date", datetime.now().date())
        with col2:
            customer_name = st.text_input("Customer Name")
            customer_email = st.text_input("Customer Email")
            customer_address = st.text_area("Customer Address")

        st.markdown("---")
        tax = st.number_input("Tax (%)", min_value=0.0, value=0.0, format="%f")
        discount = st.number_input("Discount (absolute)", min_value=0.0, value=0.0, format="%f")
        notes = st.text_area("Notes")

        submitted = st.form_submit_button("Save & Generate PDF")

        if submitted:
            invoice = {
                "company_name": company_name,
                "company_address": company_address,
                "invoice_number": invoice_number,
                "created_at": datetime.combine(created_at, datetime.now().time()),
                "customer_name": customer_name,
                "customer_email": customer_email,
                "customer_address": customer_address,
                "items": st.session_state["items"].copy(),
                "tax": float(tax),
                "discount": float(discount),
                "notes": notes,
            }

            # save to DB
            saved_id = save_invoice_to_db(invoice)
            if saved_id is None:
                st.error("Unable to save to database. Check MONGO_URI environment variable.")
            else:
                st.success(f"Invoice saved with id: {saved_id}")

            # Prepare PDF for download outside the form
            st.session_state["last_pdf"] = generate_invoice_pdf_bytes(invoice)
            st.session_state["last_pdf_filename"] = f"invoice_{invoice_number}.pdf"
            st.session_state["items"] = []

    # Show download button outside the form (forms can't contain download_button)
    if st.session_state.get("last_pdf"):
        st.download_button(
            "Download Invoice PDF",
            data=st.session_state["last_pdf"],
            file_name=st.session_state.get("last_pdf_filename", "invoice.pdf"),
            mime="application/pdf",
            key="download_latest_invoice_pdf",
        )

elif mode == "List & View":
    st.header("Saved invoices")
    invoices = fetch_invoices()
    if not invoices:
        st.info("No invoices found or no database configured (check MONGO_URI).")
    else:
        for inv in invoices:
            col1, col2 = st.columns([3,1])
            with col1:
                st.write(f"**{inv.get('invoice_number','-')}** — {inv.get('customer_name','-')} — {inv.get('created_at')}")
            with col2:
                if st.button("View", key=f"view_{inv['_id']}"):
                    st.session_state["view_id"] = inv["_id"]
                    st.rerun()

    if st.session_state.get("view_id"):
        doc = fetch_invoice_by_id(st.session_state.get("view_id"))
        if not doc:
            st.error("Invoice not found")
        else:
            st.subheader(f"Invoice {doc.get('invoice_number')}")
            st.write("**Company:**", doc.get("company_name"))
            st.write("**Bill To:**", doc.get("customer_name"))
            st.write("**Email:**", doc.get("customer_email"))
            st.write("**Address:**", doc.get("customer_address"))
            st.write("---")
            st.write("**Items**")
            for it in doc.get("items", []):
                st.write(f"{it.get('description')} — {it.get('qty')} × {it.get('rate')} = {float(it.get('qty'))*float(it.get('rate'))}")

            pdf_bytes = generate_invoice_pdf_bytes(doc)
            st.download_button("Download PDF", data=pdf_bytes, file_name=f"invoice_{doc.get('invoice_number')}.pdf", mime="application/pdf")

elif mode == "Send Email":
    st.header("Email an invoice (PDF attached)")
    invoices = fetch_invoices()
    id_map = {inv["invoice_number"]: inv["_id"] for inv in invoices}

    if not invoices:
        st.info("No invoices found to email. Create one first or configure MONGO_URI.")
    else:
        sel = st.selectbox("Select invoice", list(id_map.keys()))
        recipient = st.text_input("Recipient Email")
        subject = st.text_input("Subject", "Invoice from " + (invoices[0].get("company_name","")))
        body = st.text_area("Message body", "Please find attached the invoice.")
        if st.button("Send Email"):
            sel_id = id_map[sel]
            doc = fetch_invoice_by_id(sel_id)
            if not doc:
                st.error("Couldn't find invoice in DB")
            elif not recipient:
                st.error("Enter recipient email")
            else:
                try:
                    pdf_bytes = generate_invoice_pdf_bytes(doc)
                    send_email_with_attachment(recipient, subject, body, pdf_bytes, f"invoice_{doc.get('invoice_number')}.pdf")
                    st.success("Email sent")
                except Exception as e:
                    st.error(f"Failed to send email: {e}")

# Footer: show DB + SMTP status
st.sidebar.markdown("---")
if get_db() is None:
    st.sidebar.error("MongoDB not configured. Set MONGO_URI in environment to enable saving and listing invoices.")
else:
    st.sidebar.success("MongoDB connected")

if SMTP_SERVER and SMTP_USER:
    st.sidebar.write(f"Email configured: {SMTP_USER} @ {SMTP_SERVER}:{SMTP_PORT}")
else:
    st.sidebar.warning("SMTP not configured. Set SMTP_SERVER, SMTP_PORT, SMTP_USER, SMTP_PASS to enable emailing.")
