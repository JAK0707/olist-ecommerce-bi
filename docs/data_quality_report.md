# Data Quality Report

_Generated 2026-12-17 19:16 by `etl/data_quality.py`._

## Business-rule checks

| Check | Result |
|---|---:|
| Order statuses | 8 |
| Delivered orders with no delivery date | 8 |
| Delivery timestamp earlier than purchase | 0 |
| Orders with no items | 775 |
| Orders with no payment record | 1 |
| Orders with more than one review | 547 |
| Items whose product is not in products table | 0 |
| Items whose seller is not in sellers table | 0 |
| Orders whose customer is not in customers table | 0 |
| Products with no category | 610 |
| Product categories with no English translation | 2 |
| customer_id values (one per order) | 99,441 |
| customer_unique_id values (real customers) | 96,096 |
| Geolocation rows per zip prefix (avg) | 53 |
| Orders where payments differ from items+freight by > R$1 | 249 |

## Table profiles

### `orders` — 99,441 rows × 8 columns

- Fully duplicated rows: **0**
- Duplicate keys on `order_id`: **0**
- Missing values:
  - `order_approved_at`: 160 (0.2%)
  - `order_delivered_carrier_date`: 1,783 (1.8%)
  - `order_delivered_customer_date`: 2,965 (3.0%)

### `items` — 112,650 rows × 7 columns

- Fully duplicated rows: **0**
- Duplicate keys on `order_id, order_item_id`: **0**
- No missing values

### `payments` — 103,886 rows × 5 columns

- Fully duplicated rows: **0**
- Duplicate keys on `order_id, payment_sequential`: **0**
- No missing values

### `reviews` — 99,224 rows × 7 columns

- Fully duplicated rows: **0**
- Duplicate keys on `review_id`: **814**
- Missing values:
  - `review_comment_title`: 87,656 (88.3%)
  - `review_comment_message`: 58,247 (58.7%)

### `customers` — 99,441 rows × 5 columns

- Fully duplicated rows: **0**
- Duplicate keys on `customer_id`: **0**
- No missing values

### `sellers` — 3,095 rows × 4 columns

- Fully duplicated rows: **0**
- Duplicate keys on `seller_id`: **0**
- No missing values

### `products` — 32,951 rows × 9 columns

- Fully duplicated rows: **0**
- Duplicate keys on `product_id`: **0**
- Missing values:
  - `product_category_name`: 610 (1.9%)
  - `product_name_lenght`: 610 (1.9%)
  - `product_description_lenght`: 610 (1.9%)
  - `product_photos_qty`: 610 (1.9%)
  - `product_weight_g`: 2 (0.0%)
  - `product_length_cm`: 2 (0.0%)
  - `product_height_cm`: 2 (0.0%)
  - `product_width_cm`: 2 (0.0%)

### `geolocation` — 1,000,163 rows × 5 columns

- Fully duplicated rows: **261,831**
- No missing values

### `category_translation` — 71 rows × 2 columns

- Fully duplicated rows: **0**
- Duplicate keys on `product_category_name`: **0**
- No missing values
