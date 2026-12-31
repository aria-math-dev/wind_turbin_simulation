"""Never let test fixtures clear the developer's real simulation history."""
import os

os.environ["MDP_DB_PATH"] = ":memory:"
