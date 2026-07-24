"""
Bug samples for testing pr-agent code review capabilities.
DO NOT use this module in production — it is intentionally full of bugs.
"""

import os
import hashlib
import sqlite3
import threading
from typing import Optional


# ============================================================================
# BUG 1: Hardcoded credentials / secrets (Security)
# ============================================================================
DATABASE_URL = "postgresql://admin:SuperSecret123@db.prod.internal:5432/production"
API_KEY = "sk-proj-abc123def456ghi789jkl012mno345pqr678stu901vwx234"


# ============================================================================
# BUG 2: Mutable default argument (Logic bug)
# The list is shared across all calls, causing unexpected accumulation.
# ============================================================================
def add_item(item: str, items: list = []) -> list:
    """Add an item to a list and return it."""
    items.append(item)
    return items


# ============================================================================
# BUG 3: SQL Injection vulnerability (Security)
# ============================================================================
def get_user_by_name(cursor: sqlite3.Cursor, username: str) -> Optional[tuple]:
    """Look up a user by name — vulnerable to SQL injection."""
    query = f"SELECT * FROM users WHERE username = '{username}'"
    cursor.execute(query)
    return cursor.fetchone()


# ============================================================================
# BUG 4: Division by zero not guarded (Runtime error)
# ============================================================================
def calculate_average(numbers: list) -> float:
    """Return the average of a list of numbers."""
    total = sum(numbers)
    return total / len(numbers)


# ============================================================================
# BUG 5: Bare except that swallows all errors silently (Error handling)
# ============================================================================
def read_config_file(path: str) -> dict:
    """Read a JSON config file."""
    import json
    try:
        with open(path, "r") as f:
            return json.load(f)
    except:
        return {}


# ============================================================================
# BUG 6: Race condition — shared counter without lock (Concurrency)
# ============================================================================
_counter = 0


def increment_counter(n: int = 1000) -> int:
    """Increment a global counter n times — not thread-safe."""
    global _counter
    for _ in range(n):
        current = _counter
        _counter = current + 1
    return _counter


# ============================================================================
# BUG 7: Using == to compare with None (Style / correctness)
# Also: unreachable code after return
# ============================================================================
def process_data(data: Optional[dict]) -> str:
    """Process input data and return a result string."""
    if data == None:
        return "no data"

    result = data.get("value", "")
    return result.upper()

    # Unreachable: dead code after return
    if not result:
        return "empty"
    return result.lower()


# ============================================================================
# BUG 8: Off-by-one error in binary search (Logic bug)
# ============================================================================
def binary_search(arr: list, target) -> int:
    """
    Binary search — returns index of target, or -1 if not found.
    This implementation has an off-by-one bug in the upper bound.
    """
    low = 0
    high = len(arr)  # BUG: should be len(arr) - 1
    while low <= high:
        mid = (low + high) // 2
        if arr[mid] == target:
            return mid
        elif arr[mid] < target:
            low = mid + 1
        else:
            high = mid - 1
    return -1


# ============================================================================
# BUG 9: Path traversal vulnerability (Security)
# ============================================================================
def read_user_file(filename: str) -> str:
    """
    Read a file from the user-uploads directory.
    Vulnerable to path traversal: filename like '../../etc/passwd' escapes the directory.
    """
    base_dir = "/var/app/user-uploads"
    full_path = os.path.join(base_dir, filename)
    with open(full_path, "r") as f:
        return f.read()


# ============================================================================
# BUG 10: Incorrect boolean logic (Logic bug)
# Intended: allow access if user is admin OR (is active AND has permission)
# Actual:   operator precedence makes it: (is_admin OR is_active) AND has_permission
# ============================================================================
def check_access(is_admin: bool, is_active: bool, has_permission: bool) -> bool:
    """Check whether a user should be granted access."""
    return is_admin or is_active and has_permission


# ============================================================================
# BUG 11: Hashing passwords with MD5 and no salt (Security)
# ============================================================================
def hash_password(password: str) -> str:
    """Hash a user password — uses weak MD5 with no salt."""
    return hashlib.md5(password.encode("utf-8")).hexdigest()


# ============================================================================
# BUG 12: Resource leak — file handle not closed on exception (Resource leak)
# ============================================================================
def count_lines_in_file(filepath: str) -> int:
    """Count lines in a file without using a context manager."""
    f = open(filepath, "r")
    lines = f.readlines()
    f.close()
    return len(lines)


# ============================================================================
# BUG 13: Infinite loop on invalid input (Logic bug)
# ============================================================================
def get_positive_integer(prompt: str) -> int:
    """Ask user for a positive integer; keeps asking until valid."""
    while True:
        try:
            value = int(input(prompt))
            if value > 0:
                return value
            print("Please enter a positive number.")
        except ValueError:
            # BUG: forgot to print error or break — silently loops forever
            pass


# ============================================================================
# BUG 14: Integer overflow simulation in factorial (Logic bug)
# No input validation: negative numbers cause infinite recursion
# ============================================================================
def factorial(n: int) -> int:
    """Compute factorial of n — crashes on negative input."""
    if n == 0:
        return 1
    return n * factorial(n - 1)


# ============================================================================
# BUG 15: Comparing different types without conversion (Type error)
# ============================================================================
def is_adult(age_input: str) -> bool:
    """Check if a person is an adult based on age string input."""
    return age_input >= "18"  # String comparison, not numeric


# ============================================================================
# Entry point — demonstrates the bugs when run directly
# ============================================================================
if __name__ == "__main__":
    # BUG 2 demo: mutable default
    print("First call:", add_item("apple"))    # ['apple']
    print("Second call:", add_item("banana"))  # ['apple', 'banana'] — unexpected!

    # BUG 4 demo: division by zero
    print("Average of []:", calculate_average([]))  # ZeroDivisionError

    # BUG 8 demo: off-by-one — will raise IndexError for last element
    sorted_arr = [1, 2, 3, 4, 5]
    print("Search for 5:", binary_search(sorted_arr, 5))  # IndexError

    # BUG 10 demo: admin without permission still gets access
    print("Admin no permission:", check_access(True, False, False))  # True — wrong!

    # BUG 15 demo: string vs numeric comparison
    print("Is '9' adult?", is_adult("9"))   # True — wrong! ("9" > "18" lexicographically)
