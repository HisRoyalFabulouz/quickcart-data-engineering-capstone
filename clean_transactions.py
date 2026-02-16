from pymongo import MongoClient
from datetime import datetime, UTC

# -------------------------------
# CONNECTION 

# -------------------------------
client = MongoClient("mongodb://localhost:27017/")
db = client["quickcart_archive"]
collection = db["raw_transactions"]


# -------------------------------
# INDEX CREATION (RUN ONCE)
# -------------------------------
collection.create_index("transaction_id", unique=True)
collection.create_index("customer_id")
collection.create_index([("timestamp", -1)])



# -------------------------------
# SAMPLE DATA
# -------------------------------
transactions = [
    {
        "transaction_id": "TXN2001",
        "customer_id": "C002",
        "items": [
            {"product_id": "P300", "quantity": 1, "price": 800}
        ],
        "payment_method": "cash",
        "status": "completed",
        "timestamp": datetime.now(UTC)
    },
    {
        "transaction_id": "TXN2002",
        "customer_id": "C003",
        "items": [
            {"product_id": "P100", "quantity": 3, "price": 500}
        ],
        "payment_method": "card",
        "status": "failed",
        "timestamp": datetime.now(UTC)
    }
]


# -------------------------------
# INGESTION (SAFE)
# -------------------------------
def upsert_transactions(data):
    for tx in data:
        collection.update_one(
            {"transaction_id": tx["transaction_id"]},
            {"$set": tx},
            upsert=True
        )
    print("Transactions upserted successfully.")


# -------------------------------
# AGGREGATION LOGIC
# -------------------------------
def calculate_transaction_totals():
    pipeline = [
        {"$unwind": "$items"},
        {
            "$group": {
                "_id": "$transaction_id",
                "customer_id": {"$first": "$customer_id"},
                "status": {"$first": "$status"},
                "total_value": {
                    "$sum": {
                        "$multiply": ["$items.quantity", "$items.price"]
                    }
                }
            }
        }
    ]

    results = collection.aggregate(pipeline)

    print("\nTransaction Totals:")
    for doc in results:
        print(doc)


# -------------------------------
# EXECUTION
# -------------------------------
upsert_transactions(transactions)
calculate_transaction_totals()

print("\nTotal documents:", collection.count_documents({}))


def get_successful_transaction_totals():
    pipeline = [
        {"$match": {"status": "completed"}},
        {"$unwind": "$items"},
        {
            "$group": {
                "_id": "$transaction_id",
                "customer_id": {"$first": "$customer_id"},
                "status": {"$first": "$status"},
                "transaction_time": {"$first": "$timestamp"},
                "total_value": {
                    "$sum": {
                        "$multiply": ["$items.quantity", "$items.price"]
                    }
                }
            }
        }
    ]

    return list(collection.aggregate(pipeline))



import json
import re
import pandas as pd
from pymongo import MongoClient

# -------------------------------
# CONNECTION
# -------------------------------
client = MongoClient("mongodb://localhost:27017/")
db = client["quickcart_archive"]
collection = db["raw_transactions"]

# -------------------------------
#  FUNCTIONS
# -------------------------------

def normalize_amount(value):
    """
    Convert amount to float in USD
    - "$10.00" → 10.0
    - "10.00" → 10.0
    - 1000 (cents) → 10.0
    """
    if value is None or value == "":
        return None

    # If integer and likely in cents
    if isinstance(value, int):
        return float(value) / 100

    # If string, strip $ and commas
    if isinstance(value, str):
        value = value.replace("$", "").replace(",", "").strip()
        try:
            val = float(value)
            # if val > 1000 assume it was in cents
            if val > 1000:
                val = val / 100
            return val
        except ValueError:
            return None

    return None

def is_valid_transaction(tx):
    """
    Returns True if transaction is valid for reconciliation
    """
    # Remove test transactions
    if tx.get("is_test", False):
        return False

    # Must have a valid transaction_id and customer_id
    if not tx.get("transaction_id") or not tx.get("customer_id"):
        return False

    # Must have at least one item with valid price
    items = tx.get("items", [])
    if not items:
        return False

    total = 0
    for item in items:
        amt = normalize_amount(item.get("price"))
        qty = item.get("quantity", 0)
        if amt is None or qty <= 0:
            return False
        total += amt * qty

    return total > 0

def compute_total_value(tx):
    total = 0
    for item in tx.get("items", []):
        amt = normalize_amount(item.get("price"))
        qty = item.get("quantity", 0)
        total += amt * qty
    return total

# -------------------------------
# FETCH RAW DATA
# -------------------------------
cursor = collection.find({})
cleaned = []

for tx in cursor:
    if not is_valid_transaction(tx):
        continue

    cleaned_tx = {
        "transaction_id": tx["transaction_id"],
        "customer_id": tx["customer_id"],
        "total_value": round(compute_total_value(tx), 2),
        "status": tx.get("status", "unknown"),
        "timestamp": tx.get("timestamp")
    }

    cleaned.append(cleaned_tx)

# -------------------------------
# OUTPUT CLEAN DATA
# -------------------------------
df = pd.DataFrame(cleaned)
df.to_csv("clean_transactions.csv", index=False)
df.to_json("clean_transactions.json", orient="records", lines=True)

print(f"Cleaned {len(df)} transactions saved to CSV and JSON.")


