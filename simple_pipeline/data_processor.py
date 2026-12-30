"""
Simple Data Processing Pipeline
A basic ETL pipeline for processing sales data
"""

import pandas as pd
from typing import Dict, List
import json


class DataProcessor:
    """Process and analyze sales data"""
    
    def __init__(self):
        self.data = None
    
    def load_data(self, data: List[Dict]) -> pd.DataFrame:
        """Load data from list of dictionaries"""
        self.data = pd.DataFrame(data)
        return self.data
    
    def clean_data(self) -> pd.DataFrame:
        """Remove null values and duplicates"""
        if self.data is None:
            raise ValueError("No data loaded. Call load_data first.")
        
        self.data = self.data.dropna()
        self.data = self.data.drop_duplicates()
        return self.data
    
    def calculate_total_sales(self) -> float:
        """Calculate total sales amount"""
        if self.data is None or 'amount' not in self.data.columns:
            raise ValueError("Data must be loaded and contain 'amount' column")
        
        return float(self.data['amount'].sum())
    
    def get_top_products(self, n: int = 5) -> pd.DataFrame:
        """Get top N products by sales amount"""
        if self.data is None:
            raise ValueError("No data loaded")
        
        if 'product' not in self.data.columns or 'amount' not in self.data.columns:
            raise ValueError("Data must contain 'product' and 'amount' columns")
        
        top_products = (self.data.groupby('product')['amount']
                       .sum()
                       .sort_values(ascending=False)
                       .head(n))
        
        return top_products.reset_index()
    
    def export_summary(self, filepath: str) -> None:
        """Export summary statistics to JSON"""
        if self.data is None:
            raise ValueError("No data loaded")
        
        summary = {
            'total_records': len(self.data),
            'total_sales': self.calculate_total_sales(),
            'unique_products': int(self.data['product'].nunique()) if 'product' in self.data.columns else 0
        }
        
        with open(filepath, 'w') as f:
            json.dump(summary, f, indent=2)


def main():
    """Example usage"""
    # Sample data
    sample_data = [
        {'product': 'Laptop', 'amount': 1200.00, 'date': '2024-01-01'},
        {'product': 'Mouse', 'amount': 25.00, 'date': '2024-01-01'},
        {'product': 'Keyboard', 'amount': 75.00, 'date': '2024-01-02'},
        {'product': 'Laptop', 'amount': 1200.00, 'date': '2024-01-02'},
        {'product': 'Monitor', 'amount': 300.00, 'date': '2024-01-03'},
    ]
    
    processor = DataProcessor()
    processor.load_data(sample_data)
    processor.clean_data()
    
    print(f"Total Sales: ${processor.calculate_total_sales():.2f}")
    print("\nTop Products:")
    print(processor.get_top_products(3))


if __name__ == '__main__':
    main()
