"""Synthetic schema for the read-only example in the editor."""
SAMPLE = {
    "orders": {"columns": {"placed_at": "DATE", "customer_id": "NUMBER"},
               "indexes": [["placed_at"]]},
    "customers": {"columns": {"id": "NUMBER"}, "unique": [["id"]]},
}
QUERY = """SELECT o.customer_id, COUNT(*) AS orders_count
FROM orders o
WHERE TRUNC(o.placed_at) = DATE '2024-02-29'
  AND o.customer_id = '42'
GROUP BY o.customer_id"""
