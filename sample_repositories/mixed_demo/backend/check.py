from orders import valid_order
from settings import SERVICE_NAME

if not valid_order(42):
    raise ValueError("Invalid sample order")
print(f"{SERVICE_NAME} ready")
