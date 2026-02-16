-- This SQL script sets up the necessary tables for a transaction reconciliation process, including transactions, orders, payments, and bank settlements. It also includes a query to perform the reconciliation and identify any discrepancies between successful sales and bank settlements, as well as any orphan payments that do not match any orders.
CREATE TABLE transactions (
    transaction_id VARCHAR(20) PRIMARY KEY,
    customer_id VARCHAR(20),
    total_value NUMERIC,
    status VARCHAR(20),
    transaction_time TIMESTAMP
);

-- This table captures the orders placed by customers, including the total value of each order and whether it is a test order or not.
CREATE TABLE orderss (
    order_id VARCHAR(20) PRIMARY KEY,
    customer_id VARCHAR(20),
    order_total_cents INTEGER NOT NULL,
    is_test BOOLEAN DEFAULT FALSE,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- This table captures the payment attempts for each order, allowing us to track successful payments and identify any discrepancies between orders and payments.
CREATE TABLE paymentss (
    payment_id VARCHAR(20) PRIMARY KEY,
    order_id VARCHAR(20),
    amount_cents INTEGER NOT NULL,
    status VARCHAR(20),
    attempted_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (order_id) REFERENCES orderss(order_id)
);

-- This table captures the bank settlement details for each payment, allowing us to track which payments have been settled and the amounts involved.
CREATE TABLE bank_settlements (
    settlement_id SERIAL PRIMARY KEY,
    payment_id VARCHAR(20),
    settled_amount_cents INTEGER,
    status VARCHAR(20),
    settled_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (payment_id) REFERENCES paymentss(payment_id)
);

-- i ran this codein my pgadmin to create the tables and then i ran the copy command to load the data from the csv file into the transactions table.
COPY transactions(transaction_id, customer_id, total_value, status, transaction_time)
FROM 'C:\Users\Public\Documents\clean_transactions.csv'
DELIMITER ','
CSV HEADER;


-- reconciliation.sql

WITH cleaned_payments AS (
    SELECT
        payment_id,
        order_id,
        amount_cents / 100.0 AS amount_usd,
        status,
        ROW_NUMBER() OVER (PARTITION BY order_id ORDER BY attempted_at DESC) AS rn
    FROM payments
    WHERE status = 'SUCCESS'
),

deduped_payments AS (
    SELECT *
    FROM cleaned_payments
    WHERE rn = 1
),

matched_orders AS (
    SELECT
        o.order_id,
        o.order_total_cents / 100.0 AS order_usd,
        p.payment_id,
        p.amount_usd
    FROM orders o
    LEFT JOIN deduped_payments p
    ON o.order_id = p.order_id
    WHERE o.is_test = 0
),

orphan_payments AS (
    SELECT *
    FROM deduped_payments p
    WHERE p.order_id IS NULL
),

bank_summary AS (
    SELECT
        payment_id,
        settled_amount_cents / 100.0 AS settled_usd
    FROM bank_settlements
    WHERE status = 'SETTLED'
),

reconciled AS (
    SELECT
        SUM(m.order_usd) AS total_successful_sales,
        SUM(b.settled_usd) AS bank_total,
        SUM(m.order_usd) - SUM(b.settled_usd) AS discrepancy_gap
    FROM matched_orders m
    LEFT JOIN bank_summary b
    ON m.payment_id = b.payment_id
)

SELECT 
    r.total_successful_sales,
    r.bank_total,
    r.discrepancy_gap,
    op.payment_id AS orphan_payment_id,
    op.amount_usd AS orphan_payment_amount
FROM reconciled r
LEFT JOIN orphan_payments op ON TRUE;



select * from transactions