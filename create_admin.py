from pathlib import Path
import getpass
import bcrypt
import pandas as pd

USERS_FILE = Path("data/reference/users.csv")


def hash_password(password):
    return bcrypt.hashpw(
        password.encode("utf-8"),
        bcrypt.gensalt()
    ).decode("utf-8")


password = getpass.getpass("Admin password: ")
if not password:
    raise SystemExit("Password cannot be empty.")

USERS_FILE.parent.mkdir(parents=True, exist_ok=True)

admin = pd.DataFrame(
    [
        {
            "username": "Avilipsa Mahapatra",
            "email": "avilipsamahapatra@gmail.com",
            "phone": "9040239335",
            "password_hash": hash_password(password),
            "role": "admin"
        }
    ]
)

if USERS_FILE.exists():
    users = pd.read_csv(USERS_FILE, dtype=str).fillna("")
    users = users[
        ~users["username"].str.lower().isin(
            ["admin", "avilipsa mahapatra", "astha"]
        )
    ]
    users = pd.concat([users, admin], ignore_index=True)
else:
    users = admin

users.to_csv(USERS_FILE, index=False)
print("Admin account created.")
