# Sample Data

The dataset is generated programmatically by `notebooks/01_load_bronze`
(no external files or datasets). It contains:

- **8 products** (Electronics and Accessories, prices 300–45,000)
- **10 orders** (9 distinct ids + one null-id row; order 101 appears twice
  to exercise duplicate detection)
- **15 order items**

### Covered scenarios

| Order | Scenario |
|-------|----------|
| 101 | Valid multi-product order |
| 102 | Unknown product (id 999) |
| 103 | Insufficient inventory (20 of 15 in stock) |
| 104 | Zero quantity |
| 105 | Negative quantity |
| 101 (dup) | Duplicate order — rejected |
| 106 | Null customer id |
| 107 | Valid large order (15% discount tier) |
| 108 | Valid small order |
| None | Null order id |

### Expected pipeline outcome (ground truth)

- 3 valid / 7 rejected orders
- Total final amount across valid orders: **71,260.20**
- Final inventory: `{1: 9, 2: 19, 3: 30, 4: 49, 5: 58, 6: 15, 7: 96, 8: 24}`
