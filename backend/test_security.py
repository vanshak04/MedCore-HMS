from app.core.security import create_access_token,verify_access_token,generate_email_verification_token,hash_verification_token
import jwt
from app.core.config import JWT_SECRET
test_data = {
    "sub": "user123",
    "role": "Doctor"
}

token = create_access_token(test_data)

print(token)

decoded = jwt.decode(
    token,
    JWT_SECRET,
    algorithms=["HS256"]
)
invalid_token = "this.is.not.a.valid.token"

print(verify_access_token(invalid_token))
print(verify_access_token(token))

# Generate a secure verification token
token = generate_email_verification_token()

# Hash the generated token
hashed_token = hash_verification_token(token)

# Display both values
print("Generated token:", token)
print("Hashed token:", hashed_token)

# Check the hash length
print("Hash length:", len(hashed_token))

# Verify that both values are different
print("Are they different?", token != hashed_token)

