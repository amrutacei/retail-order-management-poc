# Simple Data Processing Pipeline

A basic Python application for processing and analyzing sales data.

## Features
- Load data from various sources
- Clean and deduplicate data
- Calculate sales metrics
- Export summary reports

## Usage
```python
from data_processor import DataProcessor

processor = DataProcessor()
processor.load_data(your_data)
processor.clean_data()
total = processor.calculate_total_sales()
```

## Requirements
- Python 3.8+
- pandas 2.0+
