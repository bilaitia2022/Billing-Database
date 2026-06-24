import os
from pathlib import Path
from flask import render_template_string
from app.models.invoice import Invoice

class InvoiceService:
    def __init__(self, session, tenant_id):
        self.session = session
        self.tenant_id = tenant_id

    def generate_html_invoice_file(self, invoice: Invoice) -> str:
        """Renders invoice details into a beautiful HTML format and saves it locally."""
        tenant = invoice.customer.tenant_id
        # Let's get tenant configuration
        from app.models.tenant import Tenant
        tenant_obj = self.session.get(Tenant, self.tenant_id)
        tenant_name = tenant_obj.name if tenant_obj else "SaaS Local Business"
        tenant_logo = tenant_obj.logo if (tenant_obj and tenant_obj.logo) else None
        tenant_currency = tenant_obj.base_currency if tenant_obj else "USD"
        tax_name = tenant_obj.tax_name if tenant_obj else "VAT"
        tenant_phone = tenant_obj.phone if tenant_obj else ""
        tenant_email = tenant_obj.email if tenant_obj else ""
        tenant_address = tenant_obj.address if tenant_obj else ""
        tenant_website = tenant_obj.website if tenant_obj else ""

        settings = tenant_obj.get_pdf_settings() if tenant_obj else {}
        doc_settings = settings.get("invoice", {})
        pdf_template = doc_settings.get("template", "modern_dark")
        pdf_primary_color = doc_settings.get("primary_color", "#f59e0b")
        pdf_font_family = doc_settings.get("font_family", "Inter")
        pdf_custom_notes = doc_settings.get("custom_notes", "")

        styles = {
            "font_family": pdf_font_family,
            "primary_color": pdf_primary_color,
            "custom_notes": pdf_custom_notes
        }
        if pdf_template == "classic_light":
            styles.update({
                "bg_color": "#f8fafc",
                "card_bg": "#ffffff",
                "text_primary": "#0f172a",
                "text_secondary": "#475569",
                "border_color": "#e2e8f0",
                "badge_bg": "#f1f5f9",
                "table_th_bg": "#f1f5f9",
                "gradient_bg": pdf_primary_color,
                "shadow": "0 4px 6px -1px rgb(0 0 0 / 0.05), 0 2px 4px -2px rgb(0 0 0 / 0.05)"
            })
        elif pdf_template == "minimalist_clean":
            styles.update({
                "bg_color": "#ffffff",
                "card_bg": "#ffffff",
                "text_primary": "#18181b",
                "text_secondary": "#71717a",
                "border_color": "#e4e4e7",
                "badge_bg": "#fafafa",
                "table_th_bg": "#ffffff",
                "gradient_bg": pdf_primary_color,
                "shadow": "none"
            })
        else: # modern_dark
            styles.update({
                "bg_color": "#0d0f12",
                "card_bg": "rgba(30, 41, 59, 0.7)",
                "text_primary": "#e2e8f0",
                "text_secondary": "#94a3b8",
                "border_color": "rgba(255, 255, 255, 0.08)",
                "badge_bg": "rgba(255, 255, 255, 0.03)",
                "table_th_bg": "rgba(255, 255, 255, 0.03)",
                "gradient_bg": f"linear-gradient(135deg, {pdf_primary_color}, #0369a1)",
                "shadow": "0 10px 30px rgba(0, 0, 0, 0.5)"
            })

        html_template = """
        <!DOCTYPE html>
        <html lang="en">
        <head>
            <meta charset="UTF-8">
            <title>Invoice - {{ invoice.invoice_number }}</title>
            <style>
                * {
                    box-sizing: border-box;
                }
                :root {
                    --bg-color: {{ styles.bg_color }};
                    --card-bg: #ffffff;
                    --text-primary: #000000;
                    --text-secondary: #0000ff;
                    --border-color: {{ styles.border_color }};
                    --primary-color: {{ styles.primary_color }};
                    --badge-bg: {{ styles.badge_bg }};
                }
                body {
                    font-family: '{{ styles.font_family }}', -apple-system, sans-serif;
                    background-color: #ffffff;
                    color: var(--text-primary);
                    margin: 0;
                    padding: 40px;
                }
                .invoice-card {
                    max-width: 800px;
                    margin: 0 auto;
                    background: var(--card-bg);
                    border: 1px solid var(--border-color);
                    border-radius: 16px;
                    padding: 40px;
                    box-shadow: {{ styles.shadow }};
                }
                .items-table {
                    width: 100%;
                    border-collapse: collapse;
                    margin-top: 25px;
                    margin-bottom: 25px;
                }
                .items-table th {
                    background-color: #555555;
                    color: #000000;
                    text-align: left;
                    padding: 10px 12px;
                    font-size: 12px;
                    text-transform: uppercase;
                    border-bottom: 1px solid var(--border-color);
                    font-weight: 600;
                }
                .items-table td {
                    padding: 12px;
                    border-bottom: 1px solid var(--border-color);
                    color: #000000;
                    font-size: 13px;
                }
                .items-table tr:last-child td {
                    border-bottom: 2px solid #555555 !important;
                }
                .grand-total {
                    background-color: #555555 !important;
                }
                .grand-total td {
                    color: #000000 !important;
                }
                @media print {
                    :root {
                        --card-bg: #ffffff;
                        --text-primary: #000000;
                        --text-secondary: #0000ff;
                        --border-color: {{ styles.border_color }};
                    }
                    @page {
                        size: A4;
                        margin: 20mm;
                        background-color: #ffffff;
                    }
                    tr, p, .invoice-card {
                        page-break-inside: avoid;
                    }
                    .print-btn {
                        display: none !important;
                    }
                    body {
                        padding: 0 !important;
                        background: #ffffff !important;
                        color: #000000 !important;
                    }
                    .invoice-card {
                        max-width: none !important;
                        width: 100% !important;
                        min-height: 257mm !important;
                        margin: 0 !important;
                        border: none !important;
                        box-shadow: none !important;
                        padding: 0 !important;
                        background: #ffffff !important;
                    }
                    .items-table th {
                        background-color: #555555 !important;
                        color: #000000 !important;
                    }
                    .items-table td {
                        color: #000000 !important;
                    }
                    .items-table tr:last-child td {
                        border-bottom: 2px solid #555555 !important;
                    }
                    .totals-table tr.grand-total {
                        background-color: #555555 !important;
                    }
                    .totals-table tr.grand-total td {
                        color: #000000 !important;
                    }
                }
                .print-btn {
                    box-sizing: border-box;
                }
                .print-btn:hover {
                    transform: translateY(-2px);
                    box-shadow: 0 6px 20px rgba(16,185,129,0.6) !important;
                }
                .status-badge {
                    display: inline-block;
                    padding: 4px 10px;
                    border-radius: 9999px;
                    font-size: 11px;
                    font-weight: bold;
                    text-transform: uppercase;
                    margin-top: 5px;
                }
                .status-paid { background-color: rgba(16, 185, 129, 0.2); color: #10b981; }
                .status-sent { background-color: rgba(59, 130, 246, 0.2); color: #3b82f6; }
                .status-overdue { background-color: rgba(239, 68, 68, 0.2); color: #ef4444; }
                .status-draft { background-color: rgba(107, 114, 128, 0.2); color: #9ca3af; }
            </style>
        </head>
        <body>
            <div class="invoice-card">
                <!-- Header -->
                <div style="margin-bottom: 25px;">
                    <table style="width: 100%; border-collapse: collapse; border: none; margin: 0;">
                        <tr>
                            <td style="vertical-align: top; width: 60%; border: none; padding: 0;">
                                {% if tenant_logo %}
                                <div style="margin-bottom: 15px;">
                                    <img src="{{ tenant_logo }}" style="max-height: 80px; max-width: 180px; object-fit: contain;" />
                                </div>
                                {% endif %}
                                <div style="font-size: 13px; line-height: 1.4; color: var(--text-primary);">
                                    <strong style="font-size: 15px; display: block; margin-bottom: 4px; color: var(--text-primary);">{{ tenant_name }}</strong>
                                    {% if tenant_address %}
                                        {{ tenant_address }}<br/>
                                    {% endif %}
                                    {% if tenant_phone %}
                                        {{ tenant_phone }}<br/>
                                    {% endif %}
                                    {% if tenant_email %}
                                        {{ tenant_email }}<br/>
                                    {% endif %}
                                    {% if tenant_website %}
                                        {{ tenant_website }}
                                    {% endif %}
                                </div>
                            </td>
                            <td style="text-align: right; vertical-align: top; width: 40%; border: none; padding: 0;">
                                <div style="font-size: 38px; font-weight: 300; letter-spacing: 0.05em; color: var(--text-primary); margin: 0; line-height: 1.1;">Invoice</div>
                                <div style="display: none;">INVOICE</div>
                                <div style="font-size: 14px; font-weight: bold; color: var(--text-secondary); margin-top: 5px;"># {{ invoice.invoice_number }}</div>
                                <div style="margin-top: 5px;"><span class="status-badge status-{{ invoice.status }}">{{ invoice.status }}</span></div>
                            </td>
                        </tr>
                    </table>
                </div>

                <!-- Bill To & Meta Section Grid -->
                <table style="width: 100%; border-collapse: collapse; border: none; margin-top: 30px; margin-bottom: 25px;">
                    <tr>
                        <td style="width: 50%; vertical-align: top; padding-right: 20px; border: none;">
                            <div style="font-size: 12px; font-weight: bold; text-transform: uppercase; color: var(--text-secondary); margin-bottom: 6px; letter-spacing: 0.03em;">Bill To</div>
                            <div style="font-size: 13px; color: var(--text-primary); line-height: 1.5;">
                                <strong style="font-size: 14px; color: var(--text-primary);">{{ invoice.customer.name }}</strong><br/>
                                {% if invoice.customer.address_line1 %}
                                    {{ invoice.customer.address_line1 }}<br/>
                                {% endif %}
                                {% if invoice.customer.city %}
                                    {{ invoice.customer.city }}, {{ invoice.customer.state }} {{ invoice.customer.zip_code }}<br/>
                                {% endif %}
                                {% if invoice.customer.country %}
                                    {{ invoice.customer.country }}<br/>
                                {% endif %}
                                {{ invoice.customer.email }}
                            </div>
                        </td>
                        <td style="width: 50%; vertical-align: top; border: none;">
                            <table style="width: 240px; float: right; border-collapse: collapse; border: none; margin-bottom: 0;">
                                <tr>
                                    <td style="padding: 6px 0; text-align: left; font-size: 13px; color: var(--text-secondary); border: none; font-weight: 500;">Invoice Date :</td>
                                    <td style="padding: 6px 0; text-align: right; font-size: 13px; color: var(--text-primary); font-weight: bold; border: none; width: 120px;">{{ invoice.issue_date.strftime('%d %b %Y') }}</td>
                                </tr>
                                <tr>
                                    <td style="padding: 6px 0; text-align: left; font-size: 13px; color: var(--text-secondary); border: none; font-weight: 500;">Due Date :</td>
                                    <td style="padding: 6px 0; text-align: right; font-size: 13px; color: var(--text-primary); font-weight: bold; border: none;">{{ invoice.due_date.strftime('%d %b %Y') }}</td>
                                </tr>
                                <tr>
                                    <td style="padding: 6px 0; text-align: left; font-size: 13px; color: var(--text-secondary); border: none; font-weight: 500;">Reference# :</td>
                                    <td style="padding: 6px 0; text-align: right; font-size: 13px; color: var(--text-primary); font-weight: bold; border: none;">{{ invoice.invoice_number }}</td>
                                </tr>
                            </table>
                        </td>
                    </tr>
                </table>

                <!-- Items Table -->
                <table class="items-table">
                    <thead>
                        <tr>
                            <th style="width: 5%;">#</th>
                            <th style="width: 45%;">Item & Description</th>
                            <th style="width: 12%; text-align: right;">Qty</th>
                            <th style="width: 13%; text-align: right;">Rate</th>
                            <th style="width: 12%; text-align: right;">Tax Rate</th>
                            <th style="width: 13%; text-align: right;">Amount</th>
                        </tr>
                    </thead>
                    <tbody>
                        {% for item in invoice.items %}
                        <tr>
                            <td style="vertical-align: top;">{{ loop.index }}</td>
                            <td style="vertical-align: top;">
                                <strong style="color: var(--text-primary); display: block; margin-bottom: 4px;">{{ item.name }}</strong>
                                {% if item.description %}
                                <span style="font-size: 11px; color: var(--text-secondary); display: block; line-height: 1.4;">{{ item.description }}</span>
                                {% endif %}
                            </td>
                            <td style="text-align: right; vertical-align: top; white-space: nowrap;">
                                {{ "%.2f"|format(item.quantity) }}
                            </td>
                            <td style="text-align: right; vertical-align: top; white-space: nowrap;">{{ invoice.currency }} {{ format_amount(item.unit_price) }}</td>
                            <td style="text-align: right; vertical-align: top; white-space: nowrap;">{{ item.tax_rate }}%</td>
                            <td style="text-align: right; vertical-align: top; white-space: nowrap;">{{ invoice.currency }} {{ format_amount(item.subtotal) }}</td>
                        </tr>
                        {% endfor %}
                    </tbody>
                </table>

                <!-- Totals Section -->
                <table style="width: 100%; border-collapse: collapse; border: none; margin-top: 15px;">
                    <tr>
                        <td style="width: 55%; border: none;"></td>
                        <td style="width: 45%; border: none; text-align: right; vertical-align: top;">
                            <table style="width: 300px; margin-left: auto; border-collapse: collapse; border: none; class: totals-table;">
                                <tr>
                                    <td style="padding: 8px 12px; text-align: left; font-size: 13px; color: var(--text-secondary); border: none;">Sub Total</td>
                                    <td style="padding: 8px 12px; text-align: right; font-size: 13px; color: var(--text-primary); font-weight: bold; border: none; white-space: nowrap;">{{ invoice.currency }} {{ format_amount(invoice.subtotal) }}</td>
                                </tr>
                                {% if invoice.tax_total > 0 %}
                                <tr>
                                    <td style="padding: 8px 12px; text-align: left; font-size: 13px; color: var(--text-secondary); border: none;">{{ tax_name }} Total</td>
                                    <td style="padding: 8px 12px; text-align: right; font-size: 13px; color: var(--text-primary); font-weight: bold; border: none; white-space: nowrap;">{{ invoice.currency }} {{ format_amount(invoice.tax_total) }}</td>
                                </tr>
                                {% endif %}
                                <tr class="grand-total" style="background-color: var(--badge-bg);">
                                    <td style="padding: 10px 12px; text-align: left; font-size: 14px; font-weight: bold; color: var(--text-primary); border: none; border-radius: 4px 0 0 4px;">Total</td>
                                    <td style="padding: 10px 12px; text-align: right; font-size: 14px; font-weight: bold; color: var(--primary-color); border: none; border-radius: 0 4px 4px 0; white-space: nowrap;">{{ invoice.currency }} {{ format_amount(invoice.total) }}</td>
                                </tr>
                                {% if invoice.amount_paid > 0 %}
                                <tr>
                                    <td style="padding: 8px 12px; text-align: left; font-size: 13px; color: #10b981; border: none;">Amount Paid</td>
                                    <td style="padding: 8px 12px; text-align: right; font-size: 13px; color: #10b981; font-weight: bold; border: none; white-space: nowrap;">{{ invoice.currency }} {{ format_amount(invoice.amount_paid) }}</td>
                                </tr>
                                {% endif %}
                                <tr>
                                    <td style="padding: 8px 12px; text-align: left; font-size: 13px; font-weight: bold; color: var(--text-primary); border: none;">Balance Due</td>
                                    <td style="padding: 8px 12px; text-align: right; font-size: 13px; font-weight: bold; color: var(--text-primary); border: none; white-space: nowrap;">{{ invoice.currency }} {{ format_amount(invoice.amount_due) }}</td>
                                </tr>
                            </table>
                        </td>
                    </tr>
                </table>

                <!-- Notes & Footer -->
                <div class="footer" style="margin-top: 40px; text-align: left; border-top: 1px solid var(--border-color); padding-top: 20px;">
                    <div style="margin-bottom: 20px;">
                        <h4 style="font-size: 13px; font-weight: bold; margin: 0 0 6px 0; color: var(--text-primary);">Notes</h4>
                        <p style="font-size: 12px; margin: 0; color: var(--text-secondary); line-height: 1.4;">
                            {% if styles.custom_notes %}
                                {{ styles.custom_notes }}
                            {% else %}
                                Thank you for your business. For bank transfer, please quote reference: {{ invoice.invoice_number }}
                            {% endif %}
                        </p>
                    </div>
                </div>
            </div>

            <!-- Floating PDF / Print Action Button -->
            <button class="print-btn" onclick="window.location.href='/api/v1/invoices/{{ invoice.id }}/download?tenant_id={{ tenant_id if tenant_id else '' }}'" style="position: fixed; bottom: 30px; right: 30px; background-color: #10b981; color: white; border: none; border-radius: 28px; padding: 0 20px; height: 50px; box-shadow: 0 4px 15px rgba(16,185,129,0.4); cursor: pointer; display: flex; align-items: center; justify-content: center; gap: 8px; font-weight: bold; font-size: 14px; transition: all 0.2s ease; z-index: 9999;">
                <svg viewBox="0 0 24 24" width="18" height="18" stroke="currentColor" stroke-width="2.5" fill="none" stroke-linecap="round" stroke-linejoin="round" style="margin: 0;">
                    <path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"></path>
                    <polyline points="14 2 14 8 20 8"></polyline>
                    <line x1="16" y1="13" x2="8" y2="13"></line>
                    <line x1="16" y1="17" x2="8" y2="17"></line>
                    <polyline points="10 9 9 9 8 9"></polyline>
                </svg>
                <span>PDF</span>
            </button>
        </body>
        </html>
        """

        def format_amount(amount):
            return f"{float(amount):,.2f}"

        rendered_html = render_template_string(
            html_template,
            invoice=invoice,
            tenant_name=tenant_name,
            tenant_logo=tenant_logo,
            tenant_phone=tenant_phone,
            tenant_email=tenant_email,
            tenant_address=tenant_address,
            tenant_website=tenant_website,
            tax_name=tax_name,
            format_amount=format_amount,
            styles=styles,
            tenant_id=self.tenant_id
        )

        # Ensure directory setup
        from flask import current_app
        if current_app:
            storage_dir = current_app.config.get("INVOICE_STORAGE_DIR")
        else:
            storage_dir = "/tmp/billing_system/invoices"

        dir_path = Path(storage_dir) / self.tenant_id
        dir_path.mkdir(parents=True, exist_ok=True)

        file_path = dir_path / f"{invoice.id}.html"
        with open(file_path, "w", encoding="utf-8") as f:
            f.write(rendered_html)

        return str(file_path)
