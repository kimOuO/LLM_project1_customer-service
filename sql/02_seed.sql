-- Seed data for testing the 11-item scoring checklist.

INSERT INTO customers (customer_id, name, email) VALUES
    (1, 'Alice Chen',  'alice@example.com'),
    (2, 'Bob Wang',    'bob@example.com'),
    (3, 'Carol Lin',   'carol@example.com');

INSERT INTO orders (order_id, customer_id, product_name, status, order_date, delivery_date) VALUES
    (1001, 1, 'Wireless Mouse',     'shipped',    '2026-05-01 10:00:00', '2026-05-05 14:00:00'),
    (2222, 2, 'Mechanical Keyboard','delivered',  '2026-04-20 09:00:00', '2026-04-25 12:00:00'),
    (5678, 1, 'USB-C Hub',          'delivered',  '2026-04-10 11:00:00', '2026-04-14 16:00:00'),
    (7890, 3, 'Monitor Stand',      'delivered',  '2026-05-02 08:00:00', '2026-05-06 13:00:00'),
    (12345,1, 'Webcam',             'in_transit', '2026-05-12 15:00:00',  NULL);

INSERT INTO complaints (customer_id, order_id, issue, status) VALUES
    (1, 5678, 'Delivery was 2 days late', 'resolved'),
    (1, 1001, 'Item arrived damaged',     'open');

INSERT INTO customer_memory (customer_id, `key`, value) VALUES
    (1, 'preference', 'prefers refunds over replacements'),
    (1, 'issue_pattern', 'repeated late deliveries');
