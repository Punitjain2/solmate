BEGIN TRANSACTION;

INSERT INTO shoes (name, brand, gender, price, description) VALUES
('Runner X', 'FastFeet', 'Unisex', 89.99, 'Lightweight running shoe with breathable mesh.'),
('City Casual', 'UrbanStep', 'Men', 69.50, 'Comfortable casual sneaker for everyday wear.'),
('TrailGrip', 'RockTrail', 'Women', 120.00, 'Rugged trail shoe with enhanced grip.');

INSERT INTO inventory (shoe_id, size, quantity) VALUES
(1, 8.0, 10),
(1, 9.0, 5),
(1, 10.0, 2),
(2, 9.0, 12),
(2, 10.0, 8),
(3, 7.5, 4),
(3, 8.5, 6);

COMMIT;
