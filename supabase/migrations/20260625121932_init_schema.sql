-- Supabase Auto-Generated Database Schema Initializer
-- Generated on: 2026-06-25 12:19:32

CREATE TABLE tenants (
	id VARCHAR(36) NOT NULL, 
	name VARCHAR(100) NOT NULL, 
	base_currency VARCHAR(3) NOT NULL, 
	tax_name VARCHAR(20) NOT NULL, 
	tax_rate NUMERIC(5, 2) NOT NULL, 
	logo VARCHAR, 
	email VARCHAR(100), 
	phone VARCHAR(50), 
	website VARCHAR(100), 
	address VARCHAR(255), 
	pdf_template VARCHAR(50), 
	pdf_primary_color VARCHAR(7), 
	pdf_font_family VARCHAR(50), 
	pdf_custom_notes VARCHAR(255), 
	pdf_templates_json VARCHAR, 
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id)
);

CREATE TABLE customers (
	id VARCHAR(36) NOT NULL, 
	tenant_id VARCHAR(36) NOT NULL, 
	name VARCHAR(100) NOT NULL, 
	email VARCHAR(120) NOT NULL, 
	currency VARCHAR(3) NOT NULL, 
	customer_type VARCHAR(20), 
	primary_contact_salutation VARCHAR(15), 
	primary_contact_first_name VARCHAR(50), 
	primary_contact_last_name VARCHAR(50), 
	company_name VARCHAR(100), 
	display_name VARCHAR(100), 
	phone_work_code VARCHAR(10), 
	phone_work_number VARCHAR(30), 
	phone_mobile_code VARCHAR(10), 
	phone_mobile_number VARCHAR(30), 
	language VARCHAR(30), 
	tax_rate FLOAT, 
	company_id VARCHAR(50), 
	payment_terms VARCHAR(50), 
	enable_portal BOOLEAN, 
	documents VARCHAR(255), 
	website_url VARCHAR(255), 
	department VARCHAR(100), 
	designation VARCHAR(100), 
	x_url VARCHAR(255), 
	skype VARCHAR(100), 
	facebook_url VARCHAR(255), 
	address_line1 VARCHAR(255), 
	address_line2 VARCHAR(255), 
	city VARCHAR(100), 
	state VARCHAR(100), 
	zip_code VARCHAR(20), 
	country VARCHAR(100), 
	shipping_address_line1 VARCHAR(255), 
	shipping_address_line2 VARCHAR(255), 
	shipping_city VARCHAR(100), 
	shipping_state VARCHAR(100), 
	shipping_zip_code VARCHAR(20), 
	shipping_country VARCHAR(100), 
	remarks TEXT, 
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_tenant_customer_email UNIQUE (tenant_id, email), 
	FOREIGN KEY(tenant_id) REFERENCES tenants (id) ON DELETE CASCADE
);

CREATE INDEX idx_tenant_customer ON customers (tenant_id, id);

CREATE TABLE plans (
	id VARCHAR(36) NOT NULL, 
	tenant_id VARCHAR(36) NOT NULL, 
	name VARCHAR(100) NOT NULL, 
	code VARCHAR(50) NOT NULL, 
	description VARCHAR(255), 
	billing_frequency VARCHAR(20) NOT NULL, 
	pricing_model VARCHAR(20) NOT NULL, 
	price NUMERIC(10, 2) NOT NULL, 
	tiers JSON, 
	tax_rate NUMERIC(5, 2), 
	is_active BOOLEAN NOT NULL, 
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_tenant_plan_code UNIQUE (tenant_id, code), 
	FOREIGN KEY(tenant_id) REFERENCES tenants (id) ON DELETE CASCADE
);

CREATE INDEX idx_tenant_plan ON plans (tenant_id, id);

CREATE TABLE add_ons (
	id VARCHAR(36) NOT NULL, 
	tenant_id VARCHAR(36) NOT NULL, 
	name VARCHAR(100) NOT NULL, 
	code VARCHAR(50) NOT NULL, 
	description VARCHAR(255), 
	pricing_model VARCHAR(20) NOT NULL, 
	price NUMERIC(10, 2) NOT NULL, 
	tax_rate NUMERIC(5, 2), 
	is_active BOOLEAN NOT NULL, 
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_tenant_addon_code UNIQUE (tenant_id, code), 
	FOREIGN KEY(tenant_id) REFERENCES tenants (id) ON DELETE CASCADE
);

CREATE INDEX idx_tenant_addon ON add_ons (tenant_id, id);

CREATE TABLE items (
	id VARCHAR(36) NOT NULL, 
	tenant_id VARCHAR(36) NOT NULL, 
	name VARCHAR(100) NOT NULL, 
	item_type VARCHAR(20) NOT NULL, 
	selling_price NUMERIC(10, 2) NOT NULL, 
	description VARCHAR(255), 
	is_active BOOLEAN NOT NULL, 
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(tenant_id) REFERENCES tenants (id) ON DELETE CASCADE
);

CREATE INDEX idx_tenant_item ON items (tenant_id, id);

CREATE TABLE invoices (
	id VARCHAR(36) NOT NULL, 
	tenant_id VARCHAR(36) NOT NULL, 
	customer_id VARCHAR(36) NOT NULL, 
	invoice_number VARCHAR(50) NOT NULL, 
	status VARCHAR(20) NOT NULL, 
	issue_date TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	due_date TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	subtotal NUMERIC(10, 2) NOT NULL, 
	tax_total NUMERIC(10, 2) NOT NULL, 
	total NUMERIC(10, 2) NOT NULL, 
	amount_paid NUMERIC(10, 2) NOT NULL, 
	amount_due NUMERIC(10, 2) NOT NULL, 
	currency VARCHAR(3) NOT NULL, 
	pdf_path VARCHAR(255), 
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_tenant_invoice_number UNIQUE (tenant_id, invoice_number), 
	FOREIGN KEY(tenant_id) REFERENCES tenants (id) ON DELETE CASCADE, 
	FOREIGN KEY(customer_id) REFERENCES customers (id) ON DELETE RESTRICT
);

CREATE INDEX idx_tenant_invoice ON invoices (tenant_id, id);

CREATE INDEX idx_tenant_customer_invoice ON invoices (tenant_id, customer_id);

CREATE TABLE expenses (
	id VARCHAR(36) NOT NULL, 
	tenant_id VARCHAR(36) NOT NULL, 
	amount FLOAT NOT NULL, 
	expense_date TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	category VARCHAR(100) NOT NULL, 
	description VARCHAR(255), 
	payment_mode VARCHAR(50), 
	reference_number VARCHAR(100), 
	vendor VARCHAR(100), 
	tin VARCHAR(100), 
	currency VARCHAR(3) NOT NULL, 
	amount_is VARCHAR(20) NOT NULL, 
	tax_rate FLOAT, 
	reverse_charge BOOLEAN NOT NULL, 
	customer_id VARCHAR(36), 
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(tenant_id) REFERENCES tenants (id) ON DELETE CASCADE, 
	FOREIGN KEY(customer_id) REFERENCES customers (id) ON DELETE SET NULL
);

CREATE INDEX idx_tenant_expense ON expenses (tenant_id, id);

CREATE TABLE recurring_expenses (
	id VARCHAR(36) NOT NULL, 
	tenant_id VARCHAR(36) NOT NULL, 
	amount FLOAT NOT NULL, 
	category VARCHAR(100) NOT NULL, 
	description VARCHAR(255), 
	payment_mode VARCHAR(50), 
	vendor VARCHAR(100), 
	tin VARCHAR(100), 
	frequency VARCHAR(20) NOT NULL, 
	next_expense_date TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	status VARCHAR(20) NOT NULL, 
	currency VARCHAR(3) NOT NULL, 
	amount_is VARCHAR(20) NOT NULL, 
	tax_rate FLOAT, 
	reverse_charge BOOLEAN NOT NULL, 
	customer_id VARCHAR(36), 
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(tenant_id) REFERENCES tenants (id) ON DELETE CASCADE, 
	FOREIGN KEY(customer_id) REFERENCES customers (id) ON DELETE SET NULL
);

CREATE INDEX idx_tenant_recurring_expense ON recurring_expenses (tenant_id, id);

CREATE TABLE invoice_items (
	id VARCHAR(36) NOT NULL, 
	tenant_id VARCHAR(36) NOT NULL, 
	invoice_id VARCHAR(36) NOT NULL, 
	name VARCHAR(100) NOT NULL, 
	description VARCHAR(255), 
	quantity NUMERIC(12, 4) NOT NULL, 
	unit_price NUMERIC(10, 2) NOT NULL, 
	tax_rate NUMERIC(5, 2) NOT NULL, 
	tax_amount NUMERIC(10, 2) NOT NULL, 
	subtotal NUMERIC(10, 2) NOT NULL, 
	total NUMERIC(10, 2) NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(tenant_id) REFERENCES tenants (id) ON DELETE CASCADE, 
	FOREIGN KEY(invoice_id) REFERENCES invoices (id) ON DELETE CASCADE
);

CREATE INDEX idx_tenant_invoice_item ON invoice_items (tenant_id, invoice_id);

CREATE TABLE payment_records (
	id VARCHAR(36) NOT NULL, 
	tenant_id VARCHAR(36) NOT NULL, 
	invoice_id VARCHAR(36) NOT NULL, 
	payment_mode VARCHAR(30) NOT NULL, 
	transaction_reference VARCHAR(100), 
	amount NUMERIC(10, 2) NOT NULL, 
	payment_date TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	notes TEXT, 
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(tenant_id) REFERENCES tenants (id) ON DELETE CASCADE, 
	FOREIGN KEY(invoice_id) REFERENCES invoices (id) ON DELETE CASCADE
);

CREATE INDEX idx_tenant_payment ON payment_records (tenant_id, id);

CREATE INDEX idx_tenant_invoice_payment ON payment_records (tenant_id, invoice_id);

CREATE TABLE quotes (
	id VARCHAR(36) NOT NULL, 
	tenant_id VARCHAR(36) NOT NULL, 
	customer_id VARCHAR(36) NOT NULL, 
	quote_number VARCHAR(50) NOT NULL, 
	status VARCHAR(20) NOT NULL, 
	description VARCHAR(255), 
	notes VARCHAR(1000), 
	terms VARCHAR(1000), 
	payment_terms VARCHAR(50), 
	issue_date TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	valid_until TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	subtotal NUMERIC(10, 2) NOT NULL, 
	tax_total NUMERIC(10, 2) NOT NULL, 
	total NUMERIC(10, 2) NOT NULL, 
	currency VARCHAR(3) NOT NULL, 
	converted_invoice_id VARCHAR(36), 
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_tenant_quote_number UNIQUE (tenant_id, quote_number), 
	FOREIGN KEY(tenant_id) REFERENCES tenants (id) ON DELETE CASCADE, 
	FOREIGN KEY(customer_id) REFERENCES customers (id) ON DELETE RESTRICT, 
	FOREIGN KEY(converted_invoice_id) REFERENCES invoices (id) ON DELETE SET NULL
);

CREATE INDEX idx_tenant_quote ON quotes (tenant_id, id);

CREATE INDEX idx_tenant_customer_quote ON quotes (tenant_id, customer_id);

CREATE TABLE credit_notes (
	id VARCHAR(36) NOT NULL, 
	tenant_id VARCHAR(36) NOT NULL, 
	customer_id VARCHAR(36) NOT NULL, 
	invoice_id VARCHAR(36), 
	credit_note_number VARCHAR(50) NOT NULL, 
	status VARCHAR(20) NOT NULL, 
	issue_date TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	subtotal NUMERIC(10, 2) NOT NULL, 
	tax_total NUMERIC(10, 2) NOT NULL, 
	total NUMERIC(10, 2) NOT NULL, 
	currency VARCHAR(3) NOT NULL, 
	reason VARCHAR(50) NOT NULL, 
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_tenant_credit_note_number UNIQUE (tenant_id, credit_note_number), 
	FOREIGN KEY(tenant_id) REFERENCES tenants (id) ON DELETE CASCADE, 
	FOREIGN KEY(customer_id) REFERENCES customers (id) ON DELETE RESTRICT, 
	FOREIGN KEY(invoice_id) REFERENCES invoices (id) ON DELETE SET NULL
);

CREATE INDEX idx_tenant_credit_note ON credit_notes (tenant_id, id);

CREATE INDEX idx_tenant_customer_credit_note ON credit_notes (tenant_id, customer_id);

CREATE TABLE quote_items (
	id VARCHAR(36) NOT NULL, 
	tenant_id VARCHAR(36) NOT NULL, 
	quote_id VARCHAR(36) NOT NULL, 
	name VARCHAR(100) NOT NULL, 
	description VARCHAR(255), 
	quantity NUMERIC(12, 4) NOT NULL, 
	unit_price NUMERIC(10, 2) NOT NULL, 
	tax_rate NUMERIC(5, 2) NOT NULL, 
	tax_amount NUMERIC(10, 2) NOT NULL, 
	subtotal NUMERIC(10, 2) NOT NULL, 
	total NUMERIC(10, 2) NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(tenant_id) REFERENCES tenants (id) ON DELETE CASCADE, 
	FOREIGN KEY(quote_id) REFERENCES quotes (id) ON DELETE CASCADE
);

CREATE INDEX idx_tenant_quote_item ON quote_items (tenant_id, quote_id);

CREATE TABLE credit_note_items (
	id VARCHAR(36) NOT NULL, 
	tenant_id VARCHAR(36) NOT NULL, 
	credit_note_id VARCHAR(36) NOT NULL, 
	name VARCHAR(100) NOT NULL, 
	description VARCHAR(255), 
	quantity NUMERIC(12, 4) NOT NULL, 
	unit_price NUMERIC(10, 2) NOT NULL, 
	tax_rate NUMERIC(5, 2) NOT NULL, 
	tax_amount NUMERIC(10, 2) NOT NULL, 
	subtotal NUMERIC(10, 2) NOT NULL, 
	total NUMERIC(10, 2) NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(tenant_id) REFERENCES tenants (id) ON DELETE CASCADE, 
	FOREIGN KEY(credit_note_id) REFERENCES credit_notes (id) ON DELETE CASCADE
);

CREATE INDEX idx_tenant_credit_note_item ON credit_note_items (tenant_id, credit_note_id);
